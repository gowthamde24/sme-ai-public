-- Qualification, part 2 (9 Dec 2026): what a call learned for the job's own questions, and the result the rule gave (docs/contracts/qualification.md).
-- phone_calls gets three new columns (the third, `answers_labelled`, is a snapshot of the question words, type and unit as they were when the call ran, joined with each validated answer, so the call page still reads right after the owner edits the job's questions): `answers` (the checked values by question key: a choice's word, a number, yes/no or a short phrase; PII, erased like `captured`) and `qualification` (qualified, rejected or unclear;
-- null when the job has no rule). They are written ONCE, while the call is still on, by public.phone_call_qualify (the phone server's scheduler account only: a person cannot set it); the finished call never changes. The result is
-- decided by the API's code from the rule, never by a model. The call's own JSON (and so the Calls list, the call page and the call.completed webhook) carries both. Additive.

-- a CHECK cannot hold a subquery: the key count is an immutable helper
create function app.jsonb_object_few_keys(p jsonb, p_max integer) returns boolean
language sql
immutable
set search_path = ''
as $$
  select p is null or (jsonb_typeof(p) = 'object' and (select count(*) from jsonb_object_keys(p)) <= p_max)
$$;
revoke all on function app.jsonb_object_few_keys(jsonb, integer) from public, anon, authenticated, service_role;

alter table public.phone_calls add column answers jsonb check (app.jsonb_object_few_keys(answers, 8));
alter table public.phone_calls add column qualification text check (qualification in ('qualified', 'rejected', 'unclear'));

-- the snapshot: [{key, text, type, value, unit?}], at most 8, written with the answers by the phone server only
create function app.qualification_labelled_ok(p jsonb) returns boolean
language sql
immutable
set search_path = ''
as $$
  select p is null or (case when jsonb_typeof(p) = 'array' then jsonb_array_length(p) <= 8 and not exists (
    select 1 from jsonb_array_elements(p) e
     where not coalesce(case when jsonb_typeof(e) = 'object' then
             not exists (select 1 from jsonb_object_keys(e) k where k not in ('key', 'text', 'type', 'value', 'unit'))
             and e ?& array['key', 'text', 'type', 'value']
             and jsonb_typeof(e -> 'key') = 'string' and (e ->> 'key') ~ '^[a-z][a-z0-9_]{0,23}$'
             and jsonb_typeof(e -> 'text') = 'string' and char_length(e ->> 'text') between 2 and 160 and app.text_is_clean(e ->> 'text')
             and jsonb_typeof(e -> 'type') = 'string' and (e ->> 'type') in ('choice', 'number', 'yesno', 'text')
             and jsonb_typeof(e -> 'value') in ('string', 'number', 'boolean')
             and (jsonb_typeof(e -> 'value') <> 'string' or (char_length(e ->> 'value') between 1 and 120 and app.text_is_clean(e ->> 'value')))
             and (not (e ? 'unit') or (jsonb_typeof(e -> 'unit') = 'string' and char_length(e ->> 'unit') between 1 and 12 and app.text_is_clean(e ->> 'unit')))
           else false end, false)) else false end)
$$;
revoke all on function app.qualification_labelled_ok(jsonb) from public, anon, authenticated, service_role;
alter table public.phone_calls add column answers_labelled jsonb check (app.qualification_labelled_ok(answers_labelled));
comment on column public.phone_calls.answers_labelled is 'PII: the job''s own questions as they were when the call ran (words, type, unit) with what the customer answered to each. Erased with the workspace and with the person. CLEAN-EXEMPT: a validated document, never read by a model';
comment on column public.phone_calls.answers is 'PII: what the customer answered to the job''s own questions (a word of the owner''s list, a number, yes/no or a short phrase), checked by code against the question. Erased with the workspace and with the person. CLEAN-EXEMPT: a validated document, never read by a model';
comment on column public.phone_calls.qualification is 'SAFE: a closed word, the owner''s rule applied by code. CLEAN-EXEMPT: closed CHECK list';

-- the audit log never holds the words of a call
drop trigger audit_phone_calls on public.phone_calls;
create trigger audit_phone_calls after insert or update or delete on public.phone_calls for each row execute function app.audit_row_change('phone_call', 'captured,summary,transcript,summary_corrected,captured_corrected,answers,answers_labelled');

insert into erasure.registry (table_name, column_name, scope, strategy, replacement) values
  ('phone_calls', 'answers', 'tenant',  'null', 'erased:1'),
  ('phone_calls', 'answers', 'contact', 'null', 'erased:1'),
  ('phone_calls', 'answers_labelled', 'tenant',  'null', 'erased:1'),
  ('phone_calls', 'answers_labelled', 'contact', 'null', 'erased:1')
on conflict (table_name, column_name, scope) do nothing;

-- a person's erasure reaches the answers too (the same function as before with `answers` added to the whole-call erasure and to the sweep)
create or replace function app.erase_call_text(p_tenant_id uuid, p_contact_id uuid, p_patterns text[], p_name text, p_phone_digits text) returns jsonb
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
    foreach v_col in array array['transcript', 'summary', 'captured', 'summary_corrected', 'captured_corrected', 'answers', 'answers_labelled'] loop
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
    update public.phone_calls t
       set answers = regexp_replace(t.answers::text, v_pat, 'erased-1', 'gi')::jsonb
     where t.tenant_id = p_tenant_id and t.answers is not null and t.answers::text ~* v_pat;
    get diagnostics n = row_count;
    if n > 0 then v_counts := app.erasure_add(v_counts, 'phone_calls.answers', n); end if;
    update public.phone_calls t
       set answers_labelled = regexp_replace(t.answers_labelled::text, v_pat, 'erased-1', 'gi')::jsonb
     where t.tenant_id = p_tenant_id and t.answers_labelled is not null and t.answers_labelled::text ~* v_pat;
    get diagnostics n = row_count;
    if n > 0 then v_counts := app.erasure_add(v_counts, 'phone_calls.answers_labelled', n); end if;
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

-- the call row: one more pair of keys
create or replace function app.phone_call_json(c public.phone_calls, p_with_transcript boolean) returns jsonb
language sql
stable
set search_path = ''
as $$
  select jsonb_build_object(
    'id', c.id, 'direction', c.direction, 'state', c.state, 'live', app.phone_call_is_live(c), 'refuse_reason', c.refuse_reason, 'purpose', c.purpose, 'language', c.language,
    'contact_id', c.contact_id, 'lead_id', c.lead_id, 'task_id', c.task_id,
    'contact_name', (select x.full_name from public.contacts x where x.tenant_id = c.tenant_id and x.id = c.contact_id),
    'contact_phone', (select x.phone from public.contacts x where x.tenant_id = c.tenant_id and x.id = c.contact_id),
    'assistant_name', c.assistant_name,
    'line', case when app.has_tenant_role(c.tenant_id, array['owner', 'admin']::public.app_role[])
                 then (select p.label from public.phone_numbers p where p.tenant_id = c.tenant_id and p.id = c.line_id) end,
    'line_ending', (select right(p.number, 3) from public.phone_numbers p where p.tenant_id = c.tenant_id and p.id = c.line_id),
    'provider', c.provider, 'sandbox', c.sandbox, 'simulated', c.simulated, 'ai_disclosed', c.ai_disclosed, 'recorded', c.recorded,
    'created_at', c.created_at, 'answered_at', c.answered_at, 'ended_at', c.ended_at, 'duration_s', c.duration_s, 'end_reason', c.end_reason,
    'outcome', c.outcome, 'category', c.category, 'callback_at', c.callback_at, 'captured', c.captured, 'summary', c.summary, 'cost_paise', c.cost_paise,
    'caller_spoke', app.phone_call_caller_spoke(c),
    'answers', c.answers, 'answers_labelled', c.answers_labelled, 'qualification', c.qualification)
    || case when p_with_transcript then jsonb_build_object('transcript', c.transcript) else '{}'::jsonb end
$$;

-- what the call's server (scheduler account only) writes while the call is on: the checked answers and the rule's result. Once: a call that already has them keeps them; a finished call is refused.
create function public.phone_call_qualify(p_tenant_id uuid, p_call_id uuid, p_answers jsonb, p_qualification text, p_labelled jsonb default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  c public.phone_calls;
begin
  -- the result is the code's, never a person's: only the phone server (the scheduler account) writes it, like the questions it reads
  if not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  if p_qualification is not null and p_qualification not in ('qualified', 'rejected', 'unclear') then
    perform app.phone_error('invalid');
  end if;
  if p_answers is not null then
    if jsonb_typeof(p_answers) <> 'object' then
      perform app.phone_error('invalid');
    end if;
    if exists (select 1 from jsonb_each(p_answers) e
                where e.key !~ '^[a-z][a-z0-9_]{0,23}$' or jsonb_typeof(e.value) not in ('string', 'number', 'boolean')
                   or (jsonb_typeof(e.value) = 'string' and (char_length(e.value #>> '{}') not between 1 and 120 or not app.text_is_clean(e.value #>> '{}')))) then
      perform app.phone_error('invalid');
    end if;
  end if;
  if not app.qualification_labelled_ok(p_labelled) then
    perform app.phone_error('invalid');
  end if;
  select * into c from public.phone_calls x where x.tenant_id = p_tenant_id and x.id = p_call_id for update;
  if not found then
    perform app.phone_error('reference');
  end if;
  if c.state not in ('queued', 'ringing', 'in_progress') then
    perform app.phone_error('state');
  end if;
  begin
    update public.phone_calls set answers = coalesce(answers, nullif(p_answers, '{}'::jsonb)), answers_labelled = coalesce(answers_labelled, nullif(p_labelled, '[]'::jsonb)), qualification = coalesce(qualification, p_qualification) where id = c.id returning * into c;
  exception when check_violation then
    perform app.phone_error('invalid');
  end;
  return app.phone_call_json(c, false);
end;
$$;
revoke all on function public.phone_call_qualify(uuid, uuid, jsonb, text, jsonb) from public, anon;
grant execute on function public.phone_call_qualify(uuid, uuid, jsonb, text, jsonb) to authenticated;
