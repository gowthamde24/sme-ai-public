-- WhatsApp "coexistence" (11 Dec 2026, docs/contracts/whatsapp-coexistence.md): a shop keeps using the WhatsApp Business app on its phone while the same number is connected here. API switch WHATSAPP_COEXISTENCE (off by default).
-- What the shop sends from the phone (Meta's `smb_message_echoes`) is kept in a table of its own, NOT in the outbox: nothing here was approved, counted or sent by us.
--   * the conversation shows it, and the automatic and away replies stay quiet in a conversation for four hours after the shop wrote from the phone;
--   * for a number with NO conversation here only a keyed hash and the time are kept (never the words, never the number), for two days: enough to keep quiet if that person writes in.
-- Disconnecting (Meta's `account_update`): the account is switched off; a phone that comes back switches an account on again only if that is why it was off.
-- Personal data: the words the shop wrote to a customer who has a conversation here. Removed when the contact is erased.

alter table integrations.whatsapp_accounts add column disconnect_reason text check (disconnect_reason in ('offboarded', 'removed'));
comment on column integrations.whatsapp_accounts.disconnect_reason is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';

-- any other change of the status (an Owner switching it on or off) forgets why Meta had switched it off
create function app.wa_forget_disconnect_reason() returns trigger language plpgsql set search_path = '' as
$$
begin
  if new.disconnect_reason is not distinct from old.disconnect_reason then
    new.disconnect_reason := null;
  end if;
  return new;
end;
$$;
create trigger whatsapp_accounts_forget_disconnect_reason before update of status on integrations.whatsapp_accounts for each row execute function app.wa_forget_disconnect_reason();

create table integrations.wa_phone_messages (
  id          uuid primary key default gen_random_uuid(),
  tenant_id   uuid not null references public.tenants (id),
  lead_id     uuid,
  contact_id  uuid,
  phone_hmac  text not null check (phone_hmac ~ '^[0-9a-f]{64}$'),
  wamid       text not null check (char_length(wamid) between 1 and 200),
  kind        text not null check (kind ~ '^[a-z_]{2,30}$'),
  body        text check (char_length(body) between 1 and 4096 and app.text_is_clean(body)),
  sent_at     timestamptz not null,
  edited_at   timestamptz,
  deleted_at  timestamptz,
  created_at  timestamptz not null default app.outbox_now(),
  unique (tenant_id, wamid),
  foreign key (tenant_id, contact_id) references public.contacts (tenant_id, id),
  foreign key (tenant_id, lead_id) references public.leads (tenant_id, id),
  check (lead_id is null or contact_id is not null),
  check (lead_id is not null or body is null)
);
create index wa_phone_messages_lead_idx on integrations.wa_phone_messages (tenant_id, lead_id, sent_at);
create index wa_phone_messages_key_idx on integrations.wa_phone_messages (tenant_id, phone_hmac, sent_at);
create index wa_phone_messages_contact_idx on integrations.wa_phone_messages (tenant_id, contact_id);
comment on table integrations.wa_phone_messages is 'What the shop sent from the WhatsApp Business app on its phone (Meta''s echo). The words are kept only for a customer with a conversation here; rows go when the contact is erased.';
comment on column integrations.wa_phone_messages.phone_hmac is 'SAFE: a keyed hash of the number the message went to, never the number. CLEAN-EXEMPT: strict pattern';
comment on column integrations.wa_phone_messages.wamid is 'SAFE: Meta''s id of the message. CLEAN-EXEMPT: an id';
comment on column integrations.wa_phone_messages.kind is 'SAFE: a closed word. CLEAN-EXEMPT: strict pattern';
alter table integrations.wa_phone_messages enable row level security;
alter table integrations.wa_phone_messages force row level security;
revoke all on integrations.wa_phone_messages from public, anon, authenticated, service_role;
create trigger integrations_wa_phone_messages_forbid_tenant_id_change before update on integrations.wa_phone_messages for each row execute function app.forbid_tenant_id_change();

create function app.wa_phone_forget_contact() returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  delete from integrations.wa_phone_messages p where p.tenant_id = new.tenant_id
     and (p.contact_id = new.id or p.phone_hmac in (select k.phone_hmac from suppression.contact_keys k where k.tenant_id = new.tenant_id and k.contact_id = new.id));
  return null;
end;
$$;
revoke all on function app.wa_phone_forget_contact() from public, anon, authenticated, service_role;
create trigger contacts_wa_phone_forget after update of erased_at on public.contacts for each row when (old.erased_at is null and new.erased_at is not null) execute function app.wa_phone_forget_contact();

-- the whole workspace is erased: every phone message of it goes, the hash-only rows too (they have no contact to follow)
create function app.wa_phone_forget_workspace() returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  if new.scope = 'tenant' and new.status = 'executed' and old.status is distinct from 'executed' then
    delete from integrations.wa_phone_messages p where p.tenant_id = new.tenant_id;
  end if;
  return new;
end;
$$;
revoke all on function app.wa_phone_forget_workspace() from public, anon, authenticated, service_role;
create trigger erasure_requests_wa_phone_forget after update on public.erasure_requests for each row execute function app.wa_phone_forget_workspace();

-- the hash-and-time rows of a number with no conversation are kept two days: removed every day by the privacy purge, not only when the next echo comes
create function app.wa_phone_purge() returns integer
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_n integer;
begin
  delete from integrations.wa_phone_messages p where p.lead_id is null and p.created_at < app.outbox_now() - interval '2 days';
  get diagnostics v_n = row_count;
  return v_n;
end;
$$;
revoke all on function app.wa_phone_purge() from public, anon, authenticated, service_role;

-- has the shop written to this lead's number from the phone since p_since?
create function app.wa_person_on_phone(p_tenant uuid, p_lead uuid, p_since timestamptz) returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select exists (select 1 from integrations.wa_phone_messages p where p.tenant_id = p_tenant and p.sent_at > p_since and p.lead_id = p_lead)
      or exists (select 1 from integrations.wa_phone_messages p
                   join suppression.contact_keys k on k.tenant_id = p.tenant_id and k.phone_hmac = p.phone_hmac
                   join public.leads l on l.tenant_id = k.tenant_id and l.contact_id = k.contact_id
                  where p.tenant_id = p_tenant and p.sent_at > p_since and l.id = p_lead)
$$;
revoke all on function app.wa_person_on_phone(uuid, uuid, timestamptz) from public, anon, authenticated, service_role;

-- p_waba_id: set when the notification was signed with a business's OWN app secret; the number must then belong to that account.
create function public.wa_ingest_phone_message(p_phone_number_id text, p_wamid text, p_to text, p_kind text, p_text text, p_sent_at timestamptz, p_phone_hmac text, p_original text default null, p_waba_id text default null)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  a         integrations.whatsapp_accounts;
  v_norm    text;
  v_contact uuid;
  v_lead    uuid;
  v_body    text;
  v_at      timestamptz;
begin
  if not app.is_channel_agent() then
    perform app.wa_error('deny');
  end if;
  if p_wamid is null or char_length(p_wamid) not between 1 and 200 or p_kind is null or p_kind !~ '^[a-z_]{2,30}$' or char_length(coalesce(p_text, '')) > 4096
     or char_length(coalesce(p_original, '')) > 200 then
    perform app.wa_error('invalid');
  end if;
  select * into a from integrations.whatsapp_accounts x where x.phone_number_id = coalesce(p_phone_number_id, '') and x.status = 'active' and (p_waba_id is null or x.waba_id = p_waba_id);
  if not found then
    return jsonb_build_object('outcome', 'unknown_account');
  end if;
  v_body := case when p_text is not null and btrim(p_text) <> '' and app.text_is_clean(p_text) then btrim(p_text)
                 when p_kind in ('text', 'edit') then '[message not shown]'
                 else '[' || replace(p_kind, '_', ' ') || ']' end;

  -- a message taken back or changed on the phone: the one we hold changes with it
  if p_kind = 'revoke' then
    update integrations.wa_phone_messages p set body = null, deleted_at = app.outbox_now() where p.tenant_id = a.tenant_id and p.wamid = p_original and p.deleted_at is null;
    return jsonb_build_object('outcome', case when found then 'updated' else 'unknown_message' end);
  end if;
  if p_kind = 'edit' then
    update integrations.wa_phone_messages p set body = v_body, edited_at = app.outbox_now() where p.tenant_id = a.tenant_id and p.wamid = p_original and p.body is not null;
    return jsonb_build_object('outcome', case when found then 'updated' else 'unknown_message' end);
  end if;

  if p_to is null or p_to !~ '^[0-9]{6,15}$' or p_phone_hmac is null or not app.is_hex64(p_phone_hmac) then
    perform app.wa_error('invalid');
  end if;
  if exists (select 1 from integrations.wa_phone_messages p where p.tenant_id = a.tenant_id and p.wamid = p_wamid) then
    return jsonb_build_object('outcome', 'duplicate');
  end if;
  -- the same rule as for what customers write: while the workspace may not hold real data, only the synthetic numbers (+00) are kept
  if not app.real_data_gate_open(a.tenant_id) and p_to !~ '^00' then
    return jsonb_build_object('outcome', 'gate_closed');
  end if;

  v_norm := app.phone_norm('+' || p_to);
  select c.id into v_contact from public.contacts c
   where c.tenant_id = a.tenant_id and c.erased_at is null and c.archived_at is null and c.phone is not null and v_norm is not null and app.phone_norm(c.phone) = v_norm
   order by c.created_at, c.id limit 1;
  if v_contact is not null then
    select l.id into v_lead from public.leads l where l.tenant_id = a.tenant_id and l.contact_id = v_contact and l.archived_at is null order by l.created_at desc, l.id desc limit 1;
  end if;
  v_at := least(coalesce(p_sent_at, app.outbox_now()), app.outbox_now());
  -- words are kept only where there is a conversation here: a lead nobody ever wrote to or from (an imported list) gets the hash and the time, like a stranger
  if v_lead is not null and not exists (select 1 from public.enquiries q where q.tenant_id = a.tenant_id and q.lead_id = v_lead and q.channel = 'whatsapp')
     and not exists (select 1 from public.outbox_messages o where o.tenant_id = a.tenant_id and o.lead_id = v_lead) then
    v_lead := null;
  end if;

  delete from integrations.wa_phone_messages p where p.tenant_id = a.tenant_id and p.lead_id is null and p.created_at < app.outbox_now() - interval '2 days';
  insert into integrations.wa_phone_messages (tenant_id, lead_id, contact_id, phone_hmac, wamid, kind, body, sent_at)
  values (a.tenant_id, v_lead, v_contact, p_phone_hmac, p_wamid, p_kind, case when v_lead is not null then left(v_body, 4096) end, v_at)
  on conflict (tenant_id, wamid) do nothing;
  return jsonb_build_object('outcome', case when v_lead is not null then 'stored' else 'noted' end);
end;
$$;
revoke all on function public.wa_ingest_phone_message(text, text, text, text, text, timestamptz, text, text, text) from public, anon;
grant execute on function public.wa_ingest_phone_message(text, text, text, text, text, timestamptz, text, text, text) to authenticated;

create function public.wa_ingest_account_event(p_waba_id text, p_event text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  a     integrations.whatsapp_accounts;
  v_n   integer := 0;
begin
  if not app.is_channel_agent() then
    perform app.wa_error('deny');
  end if;
  if p_waba_id is null or p_waba_id !~ '^[0-9]{5,30}$' or p_event is null or p_event not in ('PARTNER_REMOVED', 'ACCOUNT_OFFBOARDED', 'ACCOUNT_RECONNECTED') then
    perform app.wa_error('invalid');
  end if;
  for a in select * from integrations.whatsapp_accounts x where x.waba_id = p_waba_id for update loop
    if p_event = 'ACCOUNT_OFFBOARDED' and a.status = 'active' then
      update integrations.whatsapp_accounts set status = 'disabled', disconnect_reason = 'offboarded' where tenant_id = a.tenant_id and phone_number_id = a.phone_number_id;
    elsif p_event = 'ACCOUNT_RECONNECTED' and a.status = 'disabled' and a.disconnect_reason = 'offboarded' then
      update integrations.whatsapp_accounts set status = 'active', disconnect_reason = null where tenant_id = a.tenant_id and phone_number_id = a.phone_number_id;
    elsif p_event = 'PARTNER_REMOVED' and (a.status <> 'disabled' or a.disconnect_reason = 'offboarded') then
      update integrations.whatsapp_accounts set status = 'disabled', disconnect_reason = 'removed' where tenant_id = a.tenant_id and phone_number_id = a.phone_number_id;
    else
      continue;
    end if;
    v_n := v_n + 1;
    perform app.write_audit_event(a.tenant_id, 'whatsapp.account_event', 'workspace', a.tenant_id, null, jsonb_build_object('event', lower(p_event)));
  end loop;
  return jsonb_build_object('outcome', case when v_n > 0 then 'applied' else 'nothing_to_do' end);
end;
$$;
revoke all on function public.wa_ingest_account_event(text, text) from public, anon;
grant execute on function public.wa_ingest_account_event(text, text) to authenticated;

-- The functions that already exist learn about the phone. Each patch names the exact words it replaces and stops if they are not there exactly once.
do $patch$
declare
  v_fn  text;
  v_old text;
  v_new text;
  v_def text;
begin
  for v_fn, v_old, v_new in values
    -- 1. never answer by itself while a person is writing from the phone (four hours)
    ('public.scheduler_auto_reply_pending(integer)',
     $o$and m.lead_id = e.lead_id and m.created_at >= e.received_at)$o$,
     $n$and m.lead_id = e.lead_id and m.created_at >= e.received_at)
       and not app.wa_person_on_phone(e.tenant_id, e.lead_id, e.received_at - interval '4 hours')$n$),
    ('public.scheduler_away_reply_pending(integer)',
     $o$and m.lead_id = e.lead_id and m.created_at >= e.received_at)$o$,
     $n$and m.lead_id = e.lead_id and m.created_at >= e.received_at)
       and not app.wa_person_on_phone(e.tenant_id, e.lead_id, e.received_at - interval '4 hours')$n$),
    ('public.scheduler_auto_reply_submit(uuid,text,text,text,boolean)',
     $o$or e.received_at <= v_now - interval '24 hours' then$o$,
     $n$or app.wa_person_on_phone(e.tenant_id, e.lead_id, e.received_at - interval '4 hours')
     or e.received_at <= v_now - interval '24 hours' then$n$),
    ('public.scheduler_away_reply_submit(uuid,text,text)',
     $o$or e.received_at <= v_now - interval '24 hours' then$o$,
     $n$or app.wa_person_on_phone(e.tenant_id, e.lead_id, e.received_at - interval '4 hours')
     or e.received_at <= v_now - interval '24 hours' then$n$),
    ('public.scheduler_send_on_request_submit(uuid,text,text,text,text,uuid[])',
     $o$or e.received_at <= v_now - interval '24 hours' then$o$,
     $n$or app.wa_person_on_phone(e.tenant_id, e.lead_id, e.received_at - interval '4 hours')
     or e.received_at <= v_now - interval '24 hours' then$n$),
    ('public.nav_counts(uuid)',
     $o$where x.last_in > coalesce(s.last_read_at, '-infinity'::timestamptz))::integer end,$o$,
     $n$where x.last_in > coalesce(greatest(s.last_read_at, (select max(p.sent_at) from integrations.wa_phone_messages p where p.tenant_id = p_tenant_id and p.lead_id = x.lead_id)), '-infinity'::timestamptz))::integer end,$n$),
    -- 2. the model is told what the shop said from the phone
    ('public.scheduler_auto_reply_pending(integer)',
     $o$and m.status = 'sent') u$o$,
     $n$and m.status = 'sent'
                   union all
                   select p.sent_at, jsonb_build_object('who', 'business', 'text', left(p.body, 400))
                     from integrations.wa_phone_messages p where p.tenant_id = r.tenant_id and p.lead_id = r.lead_id and p.body is not null) u$n$),
    -- 3. the conversation shows it
    ('public.conversation_thread(uuid,uuid,integer,timestamptz)',
     $o$      select coalesce(r.sent_at, r.created_at), r.id, 1,$o$,
     $n$      select p.sent_at, p.id, 1,
             jsonb_build_object('direction', 'out', 'id', p.id, 'at', p.sent_at, 'text', coalesce(p.body, '[message deleted]'), 'status', 'sent', 'reason', null, 'source', 'phone', 'channel', 'whatsapp',
                                'delivery', null, 'delivered_at', null, 'read_at', null, 'delivery_error', null, 'failure_code', null, 'photos', 0)
        from integrations.wa_phone_messages p where p.tenant_id = p_tenant_id and p.lead_id = p_lead_id
      union all
      select coalesce(r.sent_at, r.created_at), r.id, 1,$n$),
    ('public.conversation_thread(uuid,uuid,integer,timestamptz)',
     $o$  select greatest(v_last,$o$,
     $n$  select greatest(v_last,
                  (select max(p.sent_at) from integrations.wa_phone_messages p where p.tenant_id = p_tenant_id and p.lead_id = p_lead_id),$n$),
    ('public.conversation_list(uuid,integer,timestamptz)',
     $o$(select coalesce(r.sent_at, r.created_at), r.body, 'instagram', r.id from integrations.instagram_replies r$o$,
     $n$(select p.sent_at, coalesce(p.body, '[message deleted]'), 'whatsapp', p.id from integrations.wa_phone_messages p
                                   where p.tenant_id = l.tenant_id and p.lead_id = l.id order by p.sent_at desc, p.id desc limit 1)
                                 union all
                                 (select coalesce(r.sent_at, r.created_at), r.body, 'instagram', r.id from integrations.instagram_replies r$n$),
    -- what was answered on the phone has been read there; and a person writing there means the assistant is not the one handling it
    ('public.conversation_list(uuid,integer,timestamptz)',
     $o$coalesce(z.read_at, '-infinity'::timestamptz)$o$,
     $n$coalesce(greatest(z.read_at, (select max(p.sent_at) from integrations.wa_phone_messages p where p.tenant_id = p_tenant_id and p.lead_id = z.lead_id)), '-infinity'::timestamptz)$n$),
    ('public.conversation_list(uuid,integer,timestamptz)',
     $o$when not z.assistant_enabled and z.last_dir = 'in' then 'needs_you'$o$,
     $n$when z.last_dir = 'in' and app.wa_person_on_phone(p_tenant_id, z.lead_id, z.last_in - interval '4 hours') then 'needs_you'
                 when not z.assistant_enabled and z.last_dir = 'in' then 'needs_you'$n$),
    ('public.conversation_thread(uuid,uuid,integer,timestamptz)',
     $o$when not coalesce((select s.assistant_enabled from integrations.wa_conversation_state s where s.tenant_id = p_tenant_id and s.lead_id = p_lead_id), true) then 'needs_you'$o$,
     $n$when v_last >= v_last_any and app.wa_person_on_phone(p_tenant_id, p_lead_id, v_last - interval '4 hours') then 'needs_you'
      when not coalesce((select s.assistant_enabled from integrations.wa_conversation_state s where s.tenant_id = p_tenant_id and s.lead_id = p_lead_id), true) then 'needs_you'$n$)
  loop
    v_def := pg_get_functiondef(v_fn::regprocedure);
    if (length(v_def) - length(replace(v_def, v_old, ''))) <> length(v_old) then
      raise exception 'whatsapp phone messages: % is not the function this migration expects (%)', v_fn, left(v_old, 60);
    end if;
    execute replace(v_def, v_old, v_new);
  end loop;
end
$patch$;

-- the daily privacy purge also removes the old hash-only rows
do $patch$
declare
  v_def text := pg_get_functiondef('public.privacy_worker_purge_logs()'::regprocedure);
  v_old constant text := $o$  return jsonb_build_object('audit_events', n_audit$o$;
begin
  if position('wa_phone_purge' in v_def) > 0 then
    return;
  end if;
  if (length(v_def) - length(replace(v_def, v_old, ''))) <> length(v_old) then
    raise exception 'whatsapp phone messages: privacy_worker_purge_logs is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, E'  perform app.wa_phone_purge();\n' || v_old);
end
$patch$;
