-- "Questions I couldn't answer" (25 Dec 2026; switch COULD_NOT_ANSWER in the API and the web, off by default). A caller's or a WhatsApp customer's question the assistant had no answer to is kept here in the customer's own words,
-- so that the shop can answer it once. The ANSWER is not kept here: it goes into the shop's own notes (public.assistant_context_save), which calls, WhatsApp and Talk now already read.
--   * public.unanswered_questions: the words (the API leaves out numbers, addresses and a name as far as it recognises them), a short topic in English for grouping, where and when it was asked. `source_id` is the call or the enquiry it came from; no contact is named.
--   * unanswered_question_record  the phone server's and the reply worker's own account only
--   * unanswered_question_list    Owner, Admin: the rows of the last 90 days, also the closed ones (the API shows an answered one again when its line has left the notes)
--   * unanswered_question_close   Owner, Admin: answered | not_needed
--   * scheduler_purge_unanswered_questions  the worker, every hour (also while the switch is off): deletes the rows of every business that are older than 90 days, open and closed ones
-- A question goes when the words it came from go: the call's transcript is emptied (a person's erasure, the "delete the words of my calls" setting) or the enquiry's text is changed by an erasure.
-- Additive; nothing reads or writes the table while the switch is off. Way back: drop the two triggers, the five functions and the table (the worker does without the purge function).
create table public.unanswered_questions (
  id         uuid primary key default gen_random_uuid(),
  tenant_id  uuid not null references public.tenants (id) on delete restrict,
  question   text not null check (char_length(question) between 2 and 160 and app.text_is_clean(question)),
  topic      text check (topic is null or (char_length(topic) between 2 and 60 and app.text_is_clean(topic))),
  source     text not null check (source in ('call', 'whatsapp')),
  source_id  uuid not null,
  asked_at   timestamptz not null default now(),
  state      text not null default 'open' check (state in ('open', 'answered', 'not_needed')),
  closed_at  timestamptz,
  closed_by  uuid,
  check ((state = 'open') = (closed_at is null))
);
create index unanswered_questions_latest_idx on public.unanswered_questions (tenant_id, asked_at desc);
create index unanswered_questions_age_idx on public.unanswered_questions (asked_at);
create index unanswered_questions_source_idx on public.unanswered_questions (tenant_id, source_id);
comment on table public.unanswered_questions is '25 Dec 2026: questions of customers the assistant could not answer, for the shop to answer once. Written only by the unanswered_question_* functions. The answers are in the notes.';
comment on column public.unanswered_questions.question is 'PII: the customer''s own words (the API leaves out numbers, addresses and names as far as it recognises them). Deleted after 90 days, erased with the workspace, and with the call or message it came from.';
comment on column public.unanswered_questions.topic is 'PII: two to five English words naming what was asked, made from the customer''s words. Erased like the question.';
comment on column public.unanswered_questions.source is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column public.unanswered_questions.source_id is 'SAFE: the id of the call or the enquiry. CLEAN-EXEMPT: uuid';
comment on column public.unanswered_questions.state is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column public.unanswered_questions.closed_by is 'SAFE: a user id. CLEAN-EXEMPT: uuid';
alter table public.unanswered_questions enable row level security;
alter table public.unanswered_questions force row level security;
revoke all on public.unanswered_questions from public, anon, authenticated, service_role;
grant select on public.unanswered_questions to authenticated;
create policy unanswered_questions_select on public.unanswered_questions for select to authenticated
  using (tenant_id = any (((select app.my_tenant_ids_with_role(array['owner', 'admin']::public.app_role[])))::uuid[]));
create trigger unanswered_questions_forbid_tenant_id_change before update on public.unanswered_questions for each row execute function app.forbid_tenant_id_change();
create trigger audit_unanswered_questions after insert or update or delete on public.unanswered_questions for each row execute function app.audit_row_change('unanswered_question', 'question,topic');
insert into erasure.registry (table_name, column_name, scope, strategy, replacement) values
  ('unanswered_questions', 'question', 'tenant', 'tombstone', 'erased:1'),
  ('unanswered_questions', 'question', 'sweep',  'substring', 'erased:1'),
  ('unanswered_questions', 'topic',    'tenant', 'null',      'erased:1'),
  ('unanswered_questions', 'topic',    'sweep',  'substring', 'erased:1');

create function public.unanswered_question_record(p_tenant_id uuid, p_source text, p_source_id uuid, p_items jsonb) returns integer
language plpgsql
security definer
set search_path = ''
as $$
declare
  i          jsonb;
  v_question text;
  v_topic    text;
  n          integer := 0;
begin
  if auth.uid() is null or not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_tenant_id is null or p_source_id is null or p_source is null or p_source not in ('call', 'whatsapp') or p_items is null or jsonb_typeof(p_items) <> 'array' or jsonb_array_length(p_items) > 3 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  if p_source = 'call' and not exists (select 1 from public.phone_calls c where c.tenant_id = p_tenant_id and c.id = p_source_id and c.direction = 'inbound' and not coalesce(c.simulated, false))
     or p_source = 'whatsapp' and not exists (select 1 from public.enquiries e where e.tenant_id = p_tenant_id and e.id = p_source_id and e.channel = 'whatsapp') then
    return 0;
  end if;
  perform pg_advisory_xact_lock(hashtextextended('unanswered_question:' || p_tenant_id::text, 0));
  for i in select value from jsonb_array_elements(p_items) loop
    v_question := btrim(regexp_replace(coalesce(i ->> 'question', ''), '\s+', ' ', 'g'));
    v_topic := nullif(btrim(regexp_replace(coalesce(i ->> 'topic', ''), '\s+', ' ', 'g')), '');
    if char_length(v_question) not between 2 and 160 or not app.text_is_clean(v_question) or app.text_has_contact(v_question)
       or v_topic is not null and (char_length(v_topic) not between 2 and 60 or not app.text_is_clean(v_topic) or app.text_has_contact(v_topic)) then
      continue;
    end if;
    if exists (select 1 from public.unanswered_questions q where q.tenant_id = p_tenant_id and q.source_id = p_source_id and q.question = v_question) then
      continue;   -- the same call or message told twice
    end if;
    insert into public.unanswered_questions (tenant_id, question, topic, source, source_id) values (p_tenant_id, v_question, v_topic, p_source, p_source_id);
    n := n + 1;
  end loop;
  return n;
end;
$$;
revoke all on function public.unanswered_question_record(uuid, text, uuid, jsonb) from public, anon;
grant execute on function public.unanswered_question_record(uuid, text, uuid, jsonb) to authenticated;
comment on function public.unanswered_question_record(uuid, text, uuid, jsonb) is '25 Dec 2026: writes down at most 3 questions of one incoming call or WhatsApp message that had no answer. The scheduler account only. PII.';

create function public.unanswered_question_list(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return coalesce((select jsonb_agg(jsonb_build_object('id', x.id, 'question', x.question, 'topic', x.topic, 'source', x.source, 'asked_at', x.asked_at, 'state', x.state, 'closed_at', x.closed_at) order by x.asked_at desc, x.id)
    from (select * from public.unanswered_questions q where q.tenant_id = p_tenant_id and q.asked_at >= now() - interval '90 days' order by q.asked_at desc, q.id limit 500) x), '[]'::jsonb);
end;
$$;
revoke all on function public.unanswered_question_list(uuid) from public, anon;
grant execute on function public.unanswered_question_list(uuid) to authenticated;

create function public.unanswered_question_close(p_tenant_id uuid, p_ids uuid[], p_state text) returns integer
language plpgsql
security definer
set search_path = ''
as $$
declare
  n integer;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_ids is null or cardinality(p_ids) not between 1 and 500 or p_state is null or p_state not in ('answered', 'not_needed') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  update public.unanswered_questions q set state = p_state, closed_at = now(), closed_by = auth.uid() where q.tenant_id = p_tenant_id and q.id = any (p_ids);
  get diagnostics n = row_count;
  return n;
end;
$$;
revoke all on function public.unanswered_question_close(uuid, uuid[], text) from public, anon;
grant execute on function public.unanswered_question_close(uuid, uuid[], text) to authenticated;

-- after 90 days a question is deleted, whether or not that business ever gets another one
create function public.scheduler_purge_unanswered_questions() returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_n integer;
begin
  if auth.uid() is null or not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  delete from public.unanswered_questions q where q.asked_at < now() - interval '90 days';
  get diagnostics v_n = row_count;
  return jsonb_build_object('unanswered_questions', v_n);
end;
$$;
revoke all on function public.scheduler_purge_unanswered_questions() from public, anon;
grant execute on function public.scheduler_purge_unanswered_questions() to authenticated;
comment on function public.scheduler_purge_unanswered_questions() is '25 Dec 2026: deletes the questions of every business that are older than 90 days. The scheduler account only.';

-- the words it came from are gone: so is the question
create function app.unanswered_questions_follow_source() returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  delete from public.unanswered_questions q where q.tenant_id = new.tenant_id and q.source_id = new.id;
  return null;
end;
$$;
revoke all on function app.unanswered_questions_follow_source() from public, anon, authenticated, service_role;
create trigger phone_calls_unanswered_questions after update of transcript on public.phone_calls for each row
  when (old.transcript is not null and new.transcript is null) execute function app.unanswered_questions_follow_source();
create trigger enquiries_unanswered_questions after update of body on public.enquiries for each row
  when (old.body is distinct from new.body) execute function app.unanswered_questions_follow_source();
