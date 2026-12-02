-- A person's erasure request now reaches what was SAID on their calls (2 Dec 2026; planner: "a person's erasure request MUST sweep phone_calls.transcript and text_en, and the summary, for that person").
-- Until now `erase_contact` anonymised the contact, its leads and opportunities and swept free-text columns for the person's e-mail and phone, but a call's transcript (a jsonb array with `text` and `text_en`),
-- its captured answers and its corrected summary had no 'contact' rule and no sweep: the words of a person who asked to be erased stayed in the calls (and, from release 6, in the search of the words said on calls).
--
-- How a person's calls are FOUND (and what cannot be found; the same words are in docs/contracts/calls-search.md and the privacy text suggestion):
--   1. the calls whose `contact_id` is the person (every call WE placed to them; an incoming call once the call is linked to their contact): their transcript, summary, captured answers and corrections are erased whole;
--   2. the incoming calls whose KEPT call-back number is theirs (a number is kept only while a to-do needs a call-back, at most 14 days: public.call_back_numbers): erased whole too;
--   3. any other call of the workspace whose transcript, captured answers or corrections contain their e-mail address or telephone number as WRITTEN (the sweep: the identifier is replaced inside the text by erased-1);
--   4. a call that merely contains their NAME is not touched (a name is not an identifier): it is LISTED for the Owner to review (table, column, call id; never a word), as the sweep does for every other table.
-- NOT findable: an incoming call that was never linked to a contact, is older than 14 days and where the person said neither their number nor their e-mail: the telephone number of an incoming call is not stored (the
-- last three digits only), so nothing in the database says whose call it was. The privacy text says this; it promises no more.
-- Additive: new registry rows, two new functions, and ONE existing function (app.erase_contact) patched in place by adding one block after its sweep (the patch refuses to run if the function is not the expected one).

-- 1. the registry: what a contact's erasure does to the calls linked to the contact
insert into erasure.registry (table_name, column_name, scope, strategy, replacement) values
  ('phone_calls', 'transcript',         'contact', 'null',      'erased:1'),
  ('phone_calls', 'summary',            'contact', 'tombstone', 'erased:1'),
  ('phone_calls', 'captured',           'contact', 'null',      'erased:1'),
  ('phone_calls', 'summary_corrected',  'contact', 'tombstone', 'erased:1'),
  ('phone_calls', 'captured_corrected', 'contact', 'null',      'erased:1')
on conflict (table_name, column_name, scope) do nothing;

-- 2. the words of a call as one text (also used by the search of the words said on calls): every line's `text` and `text_en`
create function app.phone_call_text(p_transcript jsonb) returns text
language sql
immutable
set search_path = ''
as $$
  select coalesce(string_agg(coalesce(e ->> 'text', '') || ' ' || coalesce(e ->> 'text_en', ''), ' '), '')
    from jsonb_array_elements(case when jsonb_typeof(p_transcript) = 'array' then p_transcript else '[]'::jsonb end) e
$$;
revoke all on function app.phone_call_text(jsonb) from public, anon, authenticated;

-- 3. the calls of ONE contact's erasure: returns {counts, review}
create function app.erase_call_text(p_tenant_id uuid, p_contact_id uuid, p_patterns text[], p_name text, p_phone_digits text) returns jsonb
language plpgsql
set search_path = ''
as $$
declare
  v_ids uuid[];
  v_counts jsonb := '{}'::jsonb;
  v_review jsonb := '[]'::jsonb;
  v_col text;
  v_pat text;
  n bigint;
begin
  -- found by the link to the person, and by the number a call-back to-do kept
  select coalesce(array_agg(distinct c.id), '{}') into v_ids
    from public.phone_calls c
   where c.tenant_id = p_tenant_id
     and (c.contact_id = p_contact_id
          or (p_phone_digits is not null and length(p_phone_digits) >= 7 and exists (
                select 1 from public.call_back_numbers b
                 where b.tenant_id = c.tenant_id and b.call_id = c.id and b.caller_phone ~ '^\+[0-9]+$'
                   and right(regexp_replace(b.caller_phone, '[^0-9]', '', 'g'), 10) = right(p_phone_digits, 10))));
  if cardinality(v_ids) > 0 then
    foreach v_col in array array['transcript', 'summary', 'captured', 'summary_corrected', 'captured_corrected'] loop
      n := app.erase_column(p_tenant_id, 'contact', 'phone_calls', v_col, format('t.id = any (%L::uuid[])', v_ids));
      if n > 0 then
        v_counts := app.erasure_add(v_counts, 'phone_calls.' || v_col, n);
      end if;
    end loop;
  end if;
  -- found by the identifier written in the words: replaced inside the text, whole call otherwise untouched
  foreach v_pat in array coalesce(p_patterns, '{}'::text[]) loop
    update public.phone_calls t
       set transcript = nullif(regexp_replace(t.transcript::text, v_pat, 'erased-1', 'gi'), '')::jsonb
     where t.tenant_id = p_tenant_id and t.transcript is not null and t.transcript::text ~* v_pat;
    get diagnostics n = row_count;
    if n > 0 then v_counts := app.erasure_add(v_counts, 'phone_calls.transcript', n); end if;
    update public.phone_calls t
       set captured = regexp_replace(t.captured::text, v_pat, 'erased-1', 'gi')::jsonb
     where t.tenant_id = p_tenant_id and t.captured is not null and t.captured::text ~* v_pat;
    get diagnostics n = row_count;
    if n > 0 then v_counts := app.erasure_add(v_counts, 'phone_calls.captured', n); end if;
    update public.phone_calls t
       set captured_corrected = regexp_replace(t.captured_corrected::text, v_pat, 'erased-1', 'gi')::jsonb
     where t.tenant_id = p_tenant_id and t.captured_corrected is not null and t.captured_corrected::text ~* v_pat;
    get diagnostics n = row_count;
    if n > 0 then v_counts := app.erasure_add(v_counts, 'phone_calls.captured_corrected', n); end if;
  end loop;
  -- a call that only mentions the NAME: listed, never touched (the id of the call, no word)
  if p_name is not null then
    select coalesce(jsonb_agg(jsonb_build_object('table', 'phone_calls', 'column', 'transcript', 'id', x.id)), '[]'::jsonb) into v_review
      from (select t.id from public.phone_calls t
             where t.tenant_id = p_tenant_id and t.transcript is not null and not (t.id = any (v_ids))
               and position(p_name in app.match_key(app.phone_call_text(t.transcript))) > 0
             order by t.created_at desc, t.id limit 200) x;
  end if;
  return jsonb_build_object('counts', v_counts, 'review', v_review);
end;
$$;
revoke all on function app.erase_call_text(uuid, uuid, text[], text, text) from public, anon, authenticated;

-- 4. app.erase_contact: the calls are found BEFORE the sweep (the sweep also replaces the kept call-back number, which is how a call is found by it) and their counts and review list are added after it
do $patch$
declare
  v_def text := pg_get_functiondef('app.erase_contact(public.erasure_requests)'::regprocedure);
  m1 constant text := E'  c public.contacts;\n';
  m2 constant text := E'  select * into sw from app.erasure_sweep(r.tenant_id, v_patterns, v_name);\n';
  m3 constant text := E'  v_review := sw.o_review;\n  v_truncated := sw.o_truncated;\n';
  b2 constant text := E'  v_calls := app.erase_call_text(r.tenant_id, c.id, v_patterns, v_name, v_phone_digits);\n';
  b3 constant text := E'  for d in select key, value from jsonb_each_text(v_calls -> ''counts'') loop\n    v_counts := app.erasure_add(v_counts, d.key, d.value::bigint);\n  end loop;\n  v_review := v_review || (v_calls -> ''review'');\n';
begin
  if position('app.erase_call_text' in v_def) > 0 or position(m1 in v_def) = 0 or position(m2 in v_def) = 0 or position(m3 in v_def) = 0 then
    raise exception 'call text erasure: app.erase_contact is not the function this migration expects';
  end if;
  v_def := replace(v_def, m1, m1 || E'  v_calls jsonb;\n');
  v_def := replace(v_def, m2, b2 || m2);
  v_def := replace(v_def, m3, m3 || b3);
  execute v_def;
end
$patch$;
