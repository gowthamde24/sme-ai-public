-- Search the words said on calls (2 Dec 2026; docs/contracts/calls-search.md). Owner and Admin only; a body, never a URL; bounded; one audit entry per search (who, when, how long the query was: never the words); a rate limit.
-- HARD DEPENDENCY: migration 20261231996300 (a person's erasure reaches the transcripts) must be applied before this route is enabled in a release.
--   * app.phone_call_text (996300) joins every line's `text` and `text_en`; a GIN index on its 'simple' text-search vector (partial: only calls with a transcript) serves the candidate step;
--   * the words of the query are cut at everything that is not a letter, a digit or an Indic-script character (so no operator or wildcard survives), every word must be at least 2 characters, at most 6 words; they are ALL
--     required (AND) in the same call and each matches a word START (prefix); the lines shown are the lines that contain ANY of them;
--   * at most the newest 2,000 calls that contain the words are considered (`limited` says so), 10 results a page by default (1..25), offset 0..500, 20 searches a minute per person (errcode SM962);
--   * `set statement_timeout = '3s'` on the function: a search never holds the database.
create index phone_calls_transcript_words_idx on public.phone_calls using gin (to_tsvector('simple'::regconfig, app.phone_call_text(transcript))) where transcript is not null;

create function public.phone_calls_search(p_tenant_id uuid, p_q text, p_who text default 'any', p_direction text default 'any', p_limit integer default 10, p_offset integer default 0) returns jsonb
language plpgsql
volatile
security definer
set search_path = ''
set statement_timeout = '3s'
as $$
declare
  v_q      text;
  v_words  text[];
  v_all    tsquery;
  v_any    tsquery;
  v_cap    constant integer := 2000;
  v_result jsonb;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.phone_error('deny');
  end if;
  v_q := btrim(coalesce(p_q, ''));
  if char_length(v_q) not between 2 and 80 or p_who is null or p_who not in ('any', 'caller') or p_direction is null or p_direction not in ('any', 'inbound', 'outbound')
     or p_limit is null or p_limit not between 1 and 25 or p_offset is null or p_offset not between 0 and 500 then
    perform app.phone_error('invalid');
  end if;
  v_words := array(select w from unnest(regexp_split_to_array(lower(normalize(v_q, NFKC)), '[^[:alnum:]ऀ-෿]+')) w where w <> '');
  if cardinality(v_words) not between 1 and 6 or exists (select 1 from unnest(v_words) w where char_length(w) < 2 or char_length(w) > 40) then
    perform app.phone_error('invalid');
  end if;
  if (select count(*) from public.audit_events a where a.tenant_id = p_tenant_id and a.actor_user_id = auth.uid() and a.action = 'calls.search' and a.created_at > now() - interval '1 minute') >= 20 then
    raise exception 'too many searches' using errcode = 'SM962';
  end if;
  v_all := to_tsquery('simple', (select string_agg(quote_literal(w) || ':*', ' & ') from unnest(v_words) w));
  v_any := to_tsquery('simple', (select string_agg(quote_literal(w) || ':*', ' | ') from unnest(v_words) w));

  with cand as materialized (
    select c.id, c.created_at, c.direction, app.phone_call_status(c) as status, c.language, c.duration_s, c.contact_id, c.transcript
      from public.phone_calls c
     where c.tenant_id = p_tenant_id and c.transcript is not null
       and to_tsvector('simple'::regconfig, app.phone_call_text(c.transcript)) @@ v_all
       and (p_direction = 'any' or c.direction = p_direction)
     order by c.created_at desc, c.id desc
     limit v_cap
  ), kept as (
    select k.* from cand k
     where p_who = 'any'
        or to_tsvector('simple'::regconfig, coalesce((select string_agg(coalesce(e ->> 'text', '') || ' ' || coalesce(e ->> 'text_en', ''), ' ')
                                                       from jsonb_array_elements(k.transcript) e where e ->> 'who' = 'caller'), '')) @@ v_all
  ), page as (
    select k.* from kept k order by k.created_at desc, k.id desc offset p_offset limit p_limit + 1
  ), lines as (
    select g.id, e.ord - 1 as i, e.line
      from page g, jsonb_array_elements(g.transcript) with ordinality e(line, ord)
     where (p_who = 'any' or e.line ->> 'who' = 'caller')
       and to_tsvector('simple'::regconfig, coalesce(e.line ->> 'text', '') || ' ' || coalesce(e.line ->> 'text_en', '')) @@ v_any
  ), shown as (
    select p.id, p.created_at, p.direction, p.status, p.language, p.duration_s, p.contact_id,
           (select jsonb_agg(jsonb_build_object('i', l.i, 'who', l.line ->> 'who', 't', l.line -> 't', 'text', left(coalesce(l.line ->> 'text', ''), 300), 'text_en', left(l.line ->> 'text_en', 300)) order by l.i)
              from (select * from lines x where x.id = p.id order by x.i limit 3) l) as matches,
           (select greatest(count(*) - 3, 0) from lines x where x.id = p.id) as more_matches,
           row_number() over (order by p.created_at desc, p.id desc) as rn
      from page p
  )
  select jsonb_build_object(
    'items', coalesce((select jsonb_agg(jsonb_build_object('call_id', s.id, 'created_at', s.created_at, 'direction', s.direction, 'status', s.status, 'language', s.language, 'duration_s', s.duration_s,
                       'contact_id', s.contact_id, 'contact_name', (select x.full_name from public.contacts x where x.tenant_id = p_tenant_id and x.id = s.contact_id),
                       'matches', coalesce(s.matches, '[]'::jsonb), 'more_matches', s.more_matches) order by s.rn)
                         from shown s where s.rn <= p_limit), '[]'::jsonb),
    'has_more', (select count(*) from shown) > p_limit,
    'limited', (select count(*) from cand) >= v_cap,
    'next_offset', case when (select count(*) from shown) > p_limit then p_offset + p_limit end)
    into v_result;

  perform app.write_audit_event(p_tenant_id, 'calls.search', 'phone_call', null, null,
                                jsonb_build_object('q_chars', char_length(v_q), 'words', cardinality(v_words), 'who', p_who, 'direction', p_direction, 'found', jsonb_array_length(v_result -> 'items')));
  return v_result;
end;
$$;
revoke all on function public.phone_calls_search(uuid, text, text, text, integer, integer) from public, anon;
grant execute on function public.phone_calls_search(uuid, text, text, text, integer, integer) to authenticated;
