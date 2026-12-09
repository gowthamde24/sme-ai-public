-- "The assistant is away" reply (9 Dec 2026). When a customer writes on WhatsApp and NOTHING is going to answer by itself (the assistant's automatic reply is off or paused for the workspace), the workspace
-- may send ONE saved, plain text back so the customer is never met with silence: "we got your message, the shop will reply when it opens". OFF unless the Owner switches it on. The text is the Owner's own words,
-- one per language (en, te, hi, kn, ta, ml, mr); the worker falls back to the workspace's main language and then to English. It is an ordinary outbox message (category reply_to_inbound, source assistant), so
-- EVERY per-message rule still applies (consent, STOP, the 24-hour window, quiet hours, daily limits, the kill switches). At most one per customer in 12 hours and 200 a workspace a day; never for a message the
-- automatic reply is already looking at or has looked at; never when a person has already written since.
--   workspace.away_reply        one row per workspace: the switch and the texts
--   workspace.away_reply_done   one row per message looked at (sent, held for the Owner, or skipped, and why)
--   public.away_reply_get / _set                        any member reads; the Owner (second factor, as for the automatic reply) writes; every change is audited
--   public.scheduler_away_reply_pending(limit)          the registered worker only
--   public.scheduler_away_reply_submit(enquiry, text, language)   the registered worker only
-- SQLSTATEs: 42501 deny, 22023 invalid.
-- Reverse: drop function public.scheduler_away_reply_submit(uuid, text, text); drop function public.scheduler_away_reply_pending(integer); drop function public.away_reply_set(uuid, boolean, jsonb);
--          drop function public.away_reply_get(uuid); drop function app.away_reply_json(uuid); drop table workspace.away_reply_done; drop table workspace.away_reply;

create table workspace.away_reply (
  workspace_id uuid primary key references public.tenants (id) on delete restrict,
  enabled      boolean not null default false,
  texts        jsonb not null default '{}'::jsonb check (jsonb_typeof(texts) = 'object' and octet_length(texts::text) <= 8000),
  changed_by   uuid,
  changed_at   timestamptz not null default now()
);
alter table workspace.away_reply enable row level security;
alter table workspace.away_reply force row level security;
revoke all on workspace.away_reply from public, anon, authenticated, service_role;

create table workspace.away_reply_done (
  enquiry_id        uuid primary key,
  workspace_id      uuid not null references public.tenants (id) on delete restrict,
  lead_id           uuid not null,
  result            text not null check (result in ('sent', 'held_for_owner', 'skipped')),
  note              text check (note is null or char_length(note) <= 60),
  outbox_message_id uuid,
  handled_at        timestamptz not null default now()
);
create index away_reply_done_day_idx on workspace.away_reply_done (workspace_id, handled_at);
create index away_reply_done_lead_idx on workspace.away_reply_done (workspace_id, lead_id, handled_at);
alter table workspace.away_reply_done enable row level security;
alter table workspace.away_reply_done force row level security;
revoke all on workspace.away_reply_done from public, anon, authenticated, service_role;

create function app.away_reply_json(p_tenant uuid) returns jsonb
language sql
stable
set search_path = ''
as $$
  select jsonb_build_object(
    'enabled', coalesce((select a.enabled from workspace.away_reply a where a.workspace_id = p_tenant), false),
    'texts', coalesce((select a.texts from workspace.away_reply a where a.workspace_id = p_tenant), '{}'::jsonb),
    'changed_at', (select a.changed_at from workspace.away_reply a where a.workspace_id = p_tenant),
    'sent_today', (select count(*) from workspace.away_reply_done d where d.workspace_id = p_tenant and d.result = 'sent' and d.handled_at > now() - interval '24 hours'),
    'daily_limit', 200)
$$;
revoke all on function app.away_reply_json(uuid) from public;

create function public.away_reply_get(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_tenant_member(p_tenant_id) then
    perform app.workspace_error('deny');
  end if;
  return app.away_reply_json(p_tenant_id);
end;
$$;
revoke all on function public.away_reply_get(uuid) from public, anon;
grant execute on function public.away_reply_get(uuid) to authenticated;

create function public.away_reply_set(p_tenant_id uuid, p_enabled boolean, p_texts jsonb) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_old workspace.away_reply;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform app.workspace_error('deny');
  end if;
  perform app.require_aal2();
  if p_enabled is null or p_texts is null or jsonb_typeof(p_texts) <> 'object'
     or exists (select 1 from jsonb_each(p_texts) t
                 where t.key not in ('en', 'te', 'hi', 'kn', 'ta', 'ml', 'mr') or jsonb_typeof(t.value) <> 'string'
                    or char_length(btrim(t.value #>> '{}')) not between 1 and 500 or not app.text_is_clean(t.value #>> '{}')) then
    perform app.workspace_error('invalid');
  end if;
  select * into v_old from workspace.away_reply a where a.workspace_id = p_tenant_id;
  insert into workspace.away_reply as a (workspace_id, enabled, texts, changed_by, changed_at) values (p_tenant_id, p_enabled, p_texts, auth.uid(), now())
  on conflict (workspace_id) do update set enabled = excluded.enabled, texts = excluded.texts, changed_by = excluded.changed_by, changed_at = excluded.changed_at;
  perform app.write_audit_event(p_tenant_id, 'assistant.away_reply_changed', 'workspace', p_tenant_id,
    jsonb_build_object('enabled', coalesce(v_old.enabled, false)), jsonb_build_object('enabled', p_enabled, 'languages', (select coalesce(jsonb_agg(k order by k), '[]'::jsonb) from jsonb_object_keys(p_texts) k)));
  return app.away_reply_json(p_tenant_id);
end;
$$;
revoke all on function public.away_reply_set(uuid, boolean, jsonb) from public, anon;
grant execute on function public.away_reply_set(uuid, boolean, jsonb) to authenticated;

-- ---------------------------------------------------------------------------------------------------------------------------------
-- the worker's read and write
-- ---------------------------------------------------------------------------------------------------------------------------------
create function public.scheduler_away_reply_pending(p_limit integer default 5) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_now timestamptz := app.outbox_now();
  v_out jsonb := '[]'::jsonb;
  r     record;
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 20 then
    perform app.scheduler_error('invalid');
  end if;
  if not app.outbox_switch_on() then
    return v_out;
  end if;
  for r in
    select e.id as enquiry_id, e.tenant_id, e.lead_id, w.texts
      from public.enquiries e
      join workspace.away_reply w on w.workspace_id = e.tenant_id and w.enabled
      join public.leads l on l.tenant_id = e.tenant_id and l.id = e.lead_id and l.archived_at is null
     where e.channel = 'whatsapp'
       and e.received_at > v_now - interval '24 hours' and e.received_at <= v_now
       and e.body is not null and left(e.body, 1) <> '[' and char_length(btrim(e.body)) >= 1
       and not exists (select 1 from workspace.away_reply_done d where d.enquiry_id = e.id)
       and not exists (select 1 from workspace.auto_reply_done d3 where d3.enquiry_id = e.id)
       and not exists (select 1 from workspace.away_reply_done d2 where d2.workspace_id = e.tenant_id and d2.lead_id = e.lead_id and d2.result = 'sent' and d2.handled_at > now() - interval '12 hours')
       and e.received_at = (select max(x.received_at) from public.enquiries x where x.tenant_id = e.tenant_id and x.lead_id = e.lead_id and x.channel = 'whatsapp' and x.received_at <= v_now)
       and not exists (select 1 from public.outbox_messages m where m.tenant_id = e.tenant_id and m.lead_id = e.lead_id and m.created_at >= e.received_at)
       -- only when nothing is going to answer by itself: the automatic reply is off, or the assistant is paused, or this chat is handed to a person
       and not (exists (select 1 from workspace.auto_reply a where a.workspace_id = e.tenant_id and a.enabled)
                and app.agent_switches_on(e.tenant_id, 'assistant')
                and not exists (select 1 from integrations.wa_conversation_state cs where cs.tenant_id = e.tenant_id and cs.lead_id = e.lead_id and not cs.assistant_enabled))
       and (select count(*) from workspace.away_reply_done d4 where d4.workspace_id = e.tenant_id and d4.handled_at > now() - interval '24 hours') < 200
     order by e.received_at, e.id
     limit p_limit
  loop
    v_out := v_out || jsonb_build_array(jsonb_build_object(
      'enquiry_id', r.enquiry_id, 'tenant_id', r.tenant_id, 'lead_id', r.lead_id, 'texts', r.texts,
      'main_language', coalesce((select s.main_language from public.assistant_settings s where s.tenant_id = r.tenant_id), 'en')));
  end loop;
  return v_out;
end;
$$;
revoke all on function public.scheduler_away_reply_pending(integer) from public, anon;
grant execute on function public.scheduler_away_reply_pending(integer) to authenticated;

create function public.scheduler_away_reply_submit(p_enquiry_id uuid, p_text text, p_language text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_now timestamptz := app.outbox_now();
  e     public.enquiries;
  v_msg uuid;
  v_row jsonb;
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_enquiry_id is null or p_text is null or p_language is null or char_length(btrim(p_text)) not between 1 and 500
     or p_language not in ('en', 'te', 'hi', 'kn', 'ta', 'ml', 'mr') then
    perform app.scheduler_error('invalid');
  end if;
  select * into e from public.enquiries x where x.id = p_enquiry_id and x.channel = 'whatsapp';
  if not found or not exists (select 1 from workspace.away_reply a where a.workspace_id = e.tenant_id and a.enabled)
     or exists (select 1 from workspace.away_reply_done d where d.enquiry_id = e.id)
     or exists (select 1 from workspace.auto_reply_done d3 where d3.enquiry_id = e.id)
     or e.received_at <= v_now - interval '24 hours' then
    return jsonb_build_object('outcome', 'not_pending');
  end if;
  v_msg := md5('away-reply:' || e.id::text)::uuid;
  begin
    v_row := app.outbox_submit_core(auth.uid(), v_msg, e.tenant_id, e.lead_id, 'whatsapp', btrim(p_text), p_language, 'reply_to_inbound', 'assistant', false, false, '{}'::uuid[], false, null);
  exception when others then
    insert into workspace.away_reply_done (enquiry_id, workspace_id, lead_id, result, note) values (e.id, e.tenant_id, e.lead_id, 'skipped', 'refused ' || sqlstate);
    return jsonb_build_object('outcome', 'skipped', 'sqlstate', sqlstate);
  end;
  insert into workspace.away_reply_done (enquiry_id, workspace_id, lead_id, result, note, outbox_message_id)
  values (e.id, e.tenant_id, e.lead_id, case when v_row ->> 'status' = 'needs_approval' then 'held_for_owner' else 'sent' end, v_row ->> 'reason', v_msg);
  return jsonb_build_object('outcome', 'submitted', 'message', v_row);
end;
$$;
revoke all on function public.scheduler_away_reply_submit(uuid, text, text) from public, anon;
grant execute on function public.scheduler_away_reply_submit(uuid, text, text) to authenticated;
