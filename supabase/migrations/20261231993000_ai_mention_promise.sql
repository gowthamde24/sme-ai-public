-- The AI mention in a call's OPENING LINE becomes the Owner's choice (owner, 30 Nov 2026). It is ON for every business. It may be OFF only while a CURRENT written promise stands, accepted by the Owner
-- (with the authenticator's code where the Owner turned it on). The database keeps the promise: a caller of the save function can neither write it, change it nor switch the mention off without it.
-- Unchanged, and not a setting: a person who asks is told it is an AI (in the code of every call). WhatsApp is not part of this: its first message keeps saying it is from an AI assistant.

create function app.ai_mention_promise_version() returns text language sql immutable set search_path = '' as
$$ select 'ai-mention-off-2026-11-30'::text $$;
revoke all on function app.ai_mention_promise_version() from public, anon, authenticated, service_role;

create function app.ai_mention_off_asked(p_doc jsonb) returns boolean language sql immutable set search_path = '' as
$$
  select coalesce(p_doc ->> 'say_ai_when_greeting' = 'false', false)
      or exists (select 1 from jsonb_each_text(case when jsonb_typeof(p_doc -> 'say_ai_by_job') = 'object' then p_doc -> 'say_ai_by_job' else '{}'::jsonb end) j where j.value = 'off')
$$;
revoke all on function app.ai_mention_off_asked(jsonb) from public, anon, authenticated, service_role;

create function app.ai_mention_promise_current(p_doc jsonb) returns boolean language sql stable set search_path = '' as
$$
  select coalesce(p_doc #>> '{ai_off_undertaking,version}' = app.ai_mention_promise_version() and p_doc #>> '{ai_off_undertaking,at}' is not null and p_doc #>> '{ai_off_undertaking,by}' is not null, false)
$$;
revoke all on function app.ai_mention_promise_current(jsonb) from public, anon, authenticated, service_role;

create or replace function public.talk_training_save(p_tenant_id uuid, p_doc jsonb) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  v_stored jsonb;
  v_doc    jsonb;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  perform app.require_aal2();
  if p_doc is null or jsonb_typeof(p_doc) <> 'object' or octet_length(p_doc::text) > 20000 or not app.text_is_clean(p_doc) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  select t.doc into v_stored from public.talk_training t where t.tenant_id = p_tenant_id for update;
  -- the promise is the database's own: whatever the caller sends for it is dropped, and the stored one stays
  v_doc := p_doc - 'ai_off_undertaking';
  if v_stored ? 'ai_off_undertaking' then
    v_doc := v_doc || jsonb_build_object('ai_off_undertaking', v_stored -> 'ai_off_undertaking');
  end if;
  if app.ai_mention_off_asked(v_doc) and not app.ai_mention_promise_current(v_doc) then
    raise exception 'ai_promise_required' using errcode = '42501';
  end if;
  insert into public.talk_training (tenant_id, doc, updated_by) values (p_tenant_id, v_doc, auth.uid())
  on conflict (tenant_id) do update set doc = excluded.doc, updated_by = excluded.updated_by, updated_at = now();
  return (select jsonb_build_object('doc', t.doc, 'updated_at', t.updated_at) from public.talk_training t where t.tenant_id = p_tenant_id);
end $$;

-- the Owner accepts the promise: who, when and which wording are written by the database (the table's audit trigger records the change). `p_default_doc` is the training to keep when none is saved yet.
create function public.talk_training_accept_ai_promise(p_tenant_id uuid, p_version text, p_default_doc jsonb) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  v_promise jsonb;
  v_base    jsonb;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  perform app.require_aal2();
  if p_version is distinct from app.ai_mention_promise_version() then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  if p_default_doc is null or jsonb_typeof(p_default_doc) <> 'object' or octet_length(p_default_doc::text) > 20000 or not app.text_is_clean(p_default_doc) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_promise := jsonb_build_object('at', to_char(now() at time zone 'utc', 'YYYY-MM-DD"T"HH24:MI:SS"+00:00"'), 'by', auth.uid(), 'version', p_version);
  v_base := p_default_doc - 'ai_off_undertaking';
  if app.ai_mention_off_asked(v_base) then   -- accepting changes nothing else: the choice is made afterwards
    raise exception 'invalid input' using errcode = '22023';
  end if;
  insert into public.talk_training (tenant_id, doc, updated_by) values (p_tenant_id, v_base || jsonb_build_object('ai_off_undertaking', v_promise), auth.uid())
  on conflict (tenant_id) do update set doc = public.talk_training.doc || jsonb_build_object('ai_off_undertaking', v_promise), updated_by = auth.uid(), updated_at = now();
  return (select jsonb_build_object('doc', t.doc, 'updated_at', t.updated_at) from public.talk_training t where t.tenant_id = p_tenant_id);
end $$;
revoke all on function public.talk_training_accept_ai_promise(uuid, text, jsonb) from public, anon;
grant execute on function public.talk_training_accept_ai_promise(uuid, text, jsonb) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ every stored "off" without the current promise becomes ON
-- Nobody has accepted the current wording, so no business loses the mention silently when the setting starts to count again. Runs here, and is kept as a function so that it can be tested.
create function app.ai_mention_reset_without_promise() returns integer language plpgsql security definer set search_path = '' as
$$
declare
  v_count integer;
begin
  update public.talk_training t
     set doc = case when t.doc ->> 'say_ai_when_greeting' = 'false' then t.doc - 'say_ai_when_greeting' else t.doc end
               || case when jsonb_typeof(t.doc -> 'say_ai_by_job') = 'object'
                       then jsonb_build_object('say_ai_by_job', coalesce((select jsonb_object_agg(j.key, j.value) from jsonb_each(t.doc -> 'say_ai_by_job') j where j.value is distinct from '"off"'::jsonb), '{}'::jsonb))
                       else '{}'::jsonb end,
         updated_at = now()
   where app.ai_mention_off_asked(t.doc) and not app.ai_mention_promise_current(t.doc);
  get diagnostics v_count = row_count;
  -- the first switch of all (ADR 0116; the code no longer reads it): on too, so that no later reader finds an old "off"
  update workspace.opening_settings set mention_ai = true where mention_ai is false;
  return v_count;
end $$;
revoke all on function app.ai_mention_reset_without_promise() from public, anon, authenticated, service_role;
alter table workspace.opening_settings alter column mention_ai set default true;
select app.ai_mention_reset_without_promise();

-- WhatsApp is not part of the switch: the first message says it is from an AI assistant, whatever the call setting says
create or replace function app.outbox_mention_ai(p_tenant uuid)
returns boolean
language sql
stable
set search_path = ''
as $$
  select true
$$;

create or replace function app.outbox_mention_ai(p_tenant uuid, p_category text)
returns boolean
language sql
stable
set search_path = ''
as $$
  select true
$$;
