-- "Not a customer" and "Is this a customer?" (23 Dec 2026; owner via the planner: the shop's WhatsApp number is used for customers AND private chats, so a private person must be
-- removable, and a new chat on such a number must be asked about before anything automatic goes to it).
--
-- What changes:
--   * integrations.whatsapp_accounts.number_use: 'business_only' | 'shared' | null (not answered yet). Asked right after connecting; set by the Owner or an Admin
--     (public.whatsapp_number_use_set). Shown on the account as `number_use`. A change affects NEW chats only.
--   * workspace.customer_checks: one row per contact a NEW WhatsApp chat made while the number's use is not 'business_only': state 'ask' until a member answers "Yes" (state 'yes';
--     public.customer_check_yes, Owner / Admin / Sales). "Yes" records the answer only: no consent. Existing contacts and leads from forms or calls are never asked.
--     While a contact is 'ask', NOTHING automatic goes to them: the automatic reply, the away reply and a queued "send when they write" stay quiet (their pending reads and their
--     submits), and the follow-up rules skip them (app.outreach_skip says 'not_confirmed'). A person's own typed reply still goes.
--     The thread and the chat list carry `customer_check`: 'ask' | 'yes' | null.
--   * workspace.ignored_numbers: the people pressed "Not a customer": a keyed hash of the number (the same hash the API already sends with every message), its last three digits and
--     the day, for the Settings list. From then on a message from that number, and a message the shop's phone sends to it, is NOT stored at all ('ignored': no text, no contact, no
--     lead, no event row, so no notification and no automatic answer); a STOP from them is still recorded, by the hash alone. Their chat leaves the chat list.
--     public.not_a_customer(tenant, lead, request id):
--       - refuses (SM631 has_business_records) when the person has orders, quotes, material quotes, invoices, payments, a credit limit or a ledger account;
--       - cancels their upcoming visits (public.visit_step 'cancel') and says how many;
--       - Owner: the person's contact is erased at once through the existing erasure (public.request_erasure + public.execute_erasure: Owner only), so their text is removed;
--         Admin: ignored from now on only; the removal waits for the Owner (`removal_waiting`), who finds the person under ignored numbers in Settings (Remove messages, Undo);
--       - answers what really happened: {ignored, removed, removal_waiting, visits_cancelled, can_send_after_undo}.
--     public.ignored_numbers_list(tenant) (Owner, Admin): [{id, last3, created_at, removal_waiting}]; public.ignored_number_remove_messages(tenant, id) (Owner): the waiting removal;
--     public.ignored_number_undo(tenant, id) (Owner, Admin): the person is no longer ignored. It lifts ONLY the "erased" marker this press made, and only when nothing else stopped the
--     number before the press or after it (an opt-out, a do-not-call entry, a real erasure request): then Stack19 can write to them again (`can_send`); otherwise they can write in, but
--     nothing can be sent. Old text stays gone; a new message makes a new contact.
--   * Calls are unchanged (an incoming call from an ignored number is handled as today).
-- New error code: SM631 has_business_records. No setting.
-- Way back: patch each patched function back (replace v_new with v_old, exactly once); drop the six new public functions and app.contact_unconfirmed / app.contact_ignored;
-- drop table workspace.ignored_numbers, workspace.customer_checks; alter table integrations.whatsapp_accounts drop column number_use; put back outreach_items_reason_check without
-- 'not_confirmed' (only once no row uses it). WhatsApp messages from ignored numbers that were dropped meanwhile are not recoverable (by design).

-- ------------------------------------------------------------------------------------------------------------------------------ 1. tables
alter table integrations.whatsapp_accounts add column number_use text check (number_use in ('business_only', 'shared'));
comment on column integrations.whatsapp_accounts.number_use is 'SAFE: a closed word (business_only | shared; null = not answered). CLEAN-EXEMPT: closed CHECK list';

create table workspace.customer_checks (
  tenant_id   uuid not null references public.tenants (id),
  contact_id  uuid not null,
  state       text not null check (state in ('ask', 'yes')),
  asked_at    timestamptz not null default now(),
  answered_by uuid,
  answered_at timestamptz,
  primary key (tenant_id, contact_id),
  foreign key (tenant_id, contact_id) references public.contacts (tenant_id, id),
  check ((state = 'yes') = (answered_at is not null))
);
comment on table workspace.customer_checks is 'Whether a member confirmed that a new WhatsApp chat is a customer ("Is this a customer?"). No personal data. Read and written only through functions.';
alter table workspace.customer_checks enable row level security;
alter table workspace.customer_checks force row level security;
revoke all on workspace.customer_checks from public, anon, authenticated, service_role;

create table workspace.ignored_numbers (
  id                 uuid primary key default gen_random_uuid(),
  tenant_id          uuid not null references public.tenants (id),
  phone_hmac         text not null check (phone_hmac ~ '^[0-9a-f]{64}$'),
  key_version        smallint not null check (key_version between 1 and 32),
  last3              text not null check (last3 ~ '^[0-9]{3}$'),
  contact_id         uuid,                 -- the contact the press was made on (kept for the Owner's waiting removal; the contact itself is erased by then or soon)
  erased_event_id    uuid,                 -- the 'erased' key event the press's erasure made (the only marker an undo may lift)
  stop_before        boolean not null,     -- the number was already stopped (opt-out, do-not-call, erasure) before the press: an undo never lifts anything then
  created_by         uuid,
  created_at         timestamptz not null default now(),
  unique (tenant_id, phone_hmac),
  foreign key (tenant_id, contact_id) references public.contacts (tenant_id, id)
);
comment on table workspace.ignored_numbers is 'The people a member marked "Not a customer": a keyed hash of the number, its last three digits, the day. Messages from and to them are not stored. Read and written only through functions.';
comment on column workspace.ignored_numbers.last3 is 'PII-MINIMAL: the last three digits only, so the Owner can recognise the entry in Settings';
alter table workspace.ignored_numbers enable row level security;
alter table workspace.ignored_numbers force row level security;
revoke all on workspace.ignored_numbers from public, anon, authenticated, service_role;

alter table public.outreach_items drop constraint outreach_items_reason_check;
alter table public.outreach_items add constraint outreach_items_reason_check check (reason = any (array['no_phone', 'no_consent', 'stopped', 'duplicate', 'erased', 'excluded', 'refused', 'wrong_number',
  'already_bought', 'interested', 'attempts_used', 'no_channel', 'prospect_no_ai_call', 'cancelled', 'billing', 'not_confirmed']));

-- ------------------------------------------------------------------------------------------------------------------------------ 2. helpers
create function app.contact_unconfirmed(p_tenant_id uuid, p_lead_id uuid) returns boolean
language sql stable set search_path = '' as $$
  select exists (select 1 from public.leads l join workspace.customer_checks k on k.tenant_id = l.tenant_id and k.contact_id = l.contact_id
                  where l.tenant_id = p_tenant_id and l.id = p_lead_id and k.state = 'ask')
$$;
revoke all on function app.contact_unconfirmed(uuid, uuid) from public, anon, authenticated, service_role;

create function app.contact_ignored(p_tenant_id uuid, p_contact_id uuid) returns boolean
language sql stable set search_path = '' as $$
  select exists (select 1 from workspace.ignored_numbers i where i.tenant_id = p_tenant_id and i.contact_id = p_contact_id)
      or exists (select 1 from workspace.ignored_numbers i join suppression.contact_keys k on k.tenant_id = i.tenant_id and k.phone_hmac = i.phone_hmac
                  where i.tenant_id = p_tenant_id and k.contact_id = p_contact_id)
$$;
revoke all on function app.contact_ignored(uuid, uuid) from public, anon, authenticated, service_role;

create function pg_temp.patch_998730(p_sig regprocedure, p_pairs text[][], p_mark text) returns void language plpgsql as $$
declare
  v_def text := pg_get_functiondef(p_sig);
  i int;
begin
  if position(p_mark in v_def) > 0 then
    raise exception 'not a customer: % already has the change', p_sig;
  end if;
  for i in 1 .. array_length(p_pairs, 1) loop
    if (length(v_def) - length(replace(v_def, p_pairs[i][1], ''))) / length(p_pairs[i][1]) <> 1 then
      raise exception 'not a customer: % is not the function this migration expects (anchor %)', p_sig, i;
    end if;
    v_def := replace(v_def, p_pairs[i][1], p_pairs[i][2]);
  end loop;
  execute v_def;
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ 3. the messages that come in and go out on the phone
select pg_temp.patch_998730('public.wa_ingest_inbound(text,text,text,text,text,text,timestamptz,text,integer,boolean)'::regprocedure, array[
  array[$q$  if not found then
    return jsonb_build_object('outcome', 'unknown_account');
  end if;
  -- one person at a time: two messages of the same NEW number$q$,
        $q$  if not found then
    return jsonb_build_object('outcome', 'unknown_account');
  end if;
  -- "Not a customer" (998730): nothing of this person is stored; a STOP is still recorded, by the hash alone
  if exists (select 1 from workspace.ignored_numbers i where i.tenant_id = a.tenant_id and i.phone_hmac = p_phone_hmac) then
    if p_optout then   -- appended even when the number is stopped already (by this press's erasure): an undo must never lift a person's own STOP
      perform pg_advisory_xact_lock(hashtextextended('suppression_key:' || a.tenant_id::text || ':phone:' || p_phone_hmac, 0));
      insert into suppression.key_events (tenant_id, kind, key_hmac, key_version, event, reason) values (a.tenant_id, 'phone', p_phone_hmac, p_hmac_version::smallint, 'suppressed', 'opted_out');
    end if;
    return jsonb_build_object('outcome', 'ignored');
  end if;
  -- one person at a time: two messages of the same NEW number$q$],
  array[$q$      perform app.contact_keys_record(c.id, jsonb_build_object('version', p_hmac_version, 'phone', p_phone_hmac), '{}'::jsonb, v_uid, true);$q$,
        $q$      perform app.contact_keys_record(c.id, jsonb_build_object('version', p_hmac_version, 'phone', p_phone_hmac), '{}'::jsonb, v_uid, true);
      -- "Is this a customer?" (998730): a new chat on a number that is not for the business only is asked about before anything automatic goes to it
      if a.number_use is distinct from 'business_only' then
        insert into workspace.customer_checks (tenant_id, contact_id, state) values (a.tenant_id, c.id, 'ask') on conflict do nothing;
      end if;$q$]],
  'workspace.ignored_numbers');

select pg_temp.patch_998730('public.wa_ingest_phone_message(text,text,text,text,text,timestamptz,text,text,text)'::regprocedure, array[
  array[$q$  if not found then
    return jsonb_build_object('outcome', 'unknown_account');
  end if;
  v_body :=$q$,
        $q$  if not found then
    return jsonb_build_object('outcome', 'unknown_account');
  end if;
  -- "Not a customer" (998730): what the shop's phone sends to that person is not stored either
  if p_phone_hmac is not null and exists (select 1 from workspace.ignored_numbers i where i.tenant_id = a.tenant_id and i.phone_hmac = p_phone_hmac) then
    return jsonb_build_object('outcome', 'ignored');
  end if;
  v_body :=$q$]],
  'workspace.ignored_numbers');

-- ------------------------------------------------------------------------------------------------------------------------------ 4. nothing automatic to an unconfirmed person
select pg_temp.patch_998730('public.scheduler_auto_reply_pending(integer)'::regprocedure, array[
  array[$q$       and not app.wa_person_on_phone(e.tenant_id, e.lead_id, e.received_at - interval '4 hours')$q$,
        $q$       and not app.wa_person_on_phone(e.tenant_id, e.lead_id, e.received_at - interval '4 hours')
       and not app.contact_unconfirmed(e.tenant_id, e.lead_id)$q$]], 'app.contact_unconfirmed');
select pg_temp.patch_998730('public.scheduler_away_reply_pending(integer)'::regprocedure, array[
  array[$q$       and not app.wa_person_on_phone(e.tenant_id, e.lead_id, e.received_at - interval '4 hours')$q$,
        $q$       and not app.wa_person_on_phone(e.tenant_id, e.lead_id, e.received_at - interval '4 hours')
       and not app.contact_unconfirmed(e.tenant_id, e.lead_id)$q$]], 'app.contact_unconfirmed');
select pg_temp.patch_998730(s, array[
  array[$q$or app.wa_person_on_phone(e.tenant_id, e.lead_id, e.received_at - interval '4 hours')$q$,
        $q$or app.wa_person_on_phone(e.tenant_id, e.lead_id, e.received_at - interval '4 hours')
     or app.contact_unconfirmed(e.tenant_id, e.lead_id)$q$]], 'app.contact_unconfirmed')
  from unnest(array['public.scheduler_auto_reply_submit(uuid,text,text,text,boolean)'::regprocedure, 'public.scheduler_away_reply_submit(uuid,text,text)'::regprocedure,
                    'public.scheduler_send_on_request_submit(uuid,text,text,text,text,uuid[])'::regprocedure]) s;

select pg_temp.patch_998730('app.outreach_skip(public.contacts,text)'::regprocedure, array[
  array[$q$ IMMUTABLE$q$, $q$ STABLE$q$],
  array[$q$    when c.id is null or c.erased_at is not null then 'erased'$q$,
        $q$    when c.id is null or c.erased_at is not null then 'erased'
    when exists (select 1 from workspace.customer_checks k where k.tenant_id = c.tenant_id and k.contact_id = c.id and k.state = 'ask') then 'not_confirmed'   -- 998730$q$]],
  'not_confirmed');

-- ------------------------------------------------------------------------------------------------------------------------------ 5. the chat shows the question; an ignored person leaves the list
select pg_temp.patch_998730('public.conversation_thread(uuid,uuid,integer,timestamptz)'::regprocedure, array[
  array[$q$'lead_id', p_lead_id, 'contact_id', c.id,$q$,
        $q$'lead_id', p_lead_id, 'contact_id', c.id,
    'customer_check', (select k.state from workspace.customer_checks k where k.tenant_id = p_tenant_id and k.contact_id = c.id),
    'ignored', app.contact_ignored(p_tenant_id, c.id),$q$]], 'customer_check');
select pg_temp.patch_998730('public.conversation_list(uuid,integer,timestamptz)'::regprocedure, array[
  array[$q$'channel', z.channel, 'last_by', z.last_by,$q$,
        $q$'channel', z.channel, 'last_by', z.last_by,
               'customer_check', (select k.state from workspace.customer_checks k where k.tenant_id = p_tenant_id and k.contact_id = z.contact_id),$q$],
  array[$q$where l.tenant_id = p_tenant_id and l.archived_at is null and c.erased_at is null and (li.last_in is not null or lo.last_out is not null)$q$,
        $q$where l.tenant_id = p_tenant_id and l.archived_at is null and c.erased_at is null and (li.last_in is not null or lo.last_out is not null)
             and not app.contact_ignored(l.tenant_id, c.id)$q$]], 'customer_check');
select pg_temp.patch_998730('app.wa_account_json(integrations.whatsapp_accounts)'::regprocedure, array[
  array[$q$'number_moved', coalesce(a.phone_number_id like '0%', false))$q$,
        $q$'number_moved', coalesce(a.phone_number_id like '0%', false), 'number_use', a.number_use)$q$]], 'number_use');

-- ------------------------------------------------------------------------------------------------------------------------------ 6. the calls
create function public.whatsapp_number_use_set(p_tenant_id uuid, p_use text) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  a integrations.whatsapp_accounts;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  if p_use is null or p_use not in ('business_only', 'shared') then
    perform app.wa_error('invalid');
  end if;
  update integrations.whatsapp_accounts set number_use = p_use, updated_at = now() where tenant_id = p_tenant_id returning * into a;
  if not found then
    perform app.wa_error('reference');
  end if;
  perform app.write_audit_event(p_tenant_id, 'whatsapp.number_use', 'whatsapp_account', p_tenant_id, null, jsonb_build_object('number_use', p_use));
  return app.wa_account_json(a);
end;
$$;

create function public.customer_check_yes(p_tenant_id uuid, p_lead_id uuid) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  v_contact uuid;
begin
  if auth.uid() is null or p_tenant_id is null or p_lead_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  select l.contact_id into v_contact from public.leads l where l.tenant_id = p_tenant_id and l.id = p_lead_id;
  if v_contact is null then
    perform app.wa_error('reference');
  end if;
  update workspace.customer_checks set state = 'yes', answered_by = auth.uid(), answered_at = now() where tenant_id = p_tenant_id and contact_id = v_contact and state = 'ask';
  perform app.write_audit_event(p_tenant_id, 'whatsapp.customer_confirmed', 'contact', v_contact, null, '{}'::jsonb);
  return jsonb_build_object('customer_check', (select k.state from workspace.customer_checks k where k.tenant_id = p_tenant_id and k.contact_id = v_contact));
end;
$$;

-- the Owner's erasure of one ignored person (the existing path: request + execute, Owner only); records the marker it made
create function app.ignored_erase(r workspace.ignored_numbers, p_request_id uuid) returns void
language plpgsql set search_path = '' as $$
declare
  v_marker uuid;
begin
  if r.contact_id is null or exists (select 1 from public.contacts c where c.tenant_id = r.tenant_id and c.id = r.contact_id and c.erased_at is not null) then
    return;
  end if;
  perform public.request_erasure(p_request_id, r.tenant_id, 'contact', r.contact_id);
  perform public.execute_erasure(p_request_id, false);
  select e.id into v_marker from suppression.key_events e
   where e.tenant_id = r.tenant_id and e.kind = 'phone' and e.key_hmac = r.phone_hmac and e.event = 'suppressed' and e.reason = 'erased' and e.source_contact_id = r.contact_id
   order by e.seq desc limit 1;
  update workspace.ignored_numbers set erased_event_id = v_marker where id = r.id;
end;
$$;
revoke all on function app.ignored_erase(workspace.ignored_numbers, uuid) from public, anon, authenticated, service_role;

create function public.not_a_customer(p_tenant_id uuid, p_lead_id uuid, p_request_id uuid) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  c public.contacts;
  k suppression.contact_keys;
  r workspace.ignored_numbers;
  v_owner boolean;
  v_visits int := 0;
  v record;
begin
  if auth.uid() is null or p_tenant_id is null or p_lead_id is null or p_request_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  v_owner := app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]);
  select x.* into c from public.leads l join public.contacts x on x.tenant_id = l.tenant_id and x.id = l.contact_id where l.tenant_id = p_tenant_id and l.id = p_lead_id for update of x;
  if not found or c.erased_at is not null then
    perform app.wa_error('reference');
  end if;
  select * into k from suppression.contact_keys x where x.tenant_id = p_tenant_id and x.contact_id = c.id;
  if k.phone_hmac is null or c.phone is null then
    perform app.wa_error('invalid');   -- no number to ignore
  end if;
  -- a person with business records is not removed (the money records stay whole)
  if exists (select 1 from public.leads l where l.tenant_id = p_tenant_id and l.contact_id = c.id
               and (exists (select 1 from public.orders o where o.tenant_id = l.tenant_id and o.lead_id = l.id)
                 or exists (select 1 from public.quotes q where q.tenant_id = l.tenant_id and q.lead_id = l.id)
                 or exists (select 1 from public.material_quotes m where m.tenant_id = l.tenant_id and m.lead_id = l.id)))
     or exists (select 1 from public.customer_invoices i where i.tenant_id = p_tenant_id and i.company_id = c.company_id)
     or exists (select 1 from public.customer_payments y where y.tenant_id = p_tenant_id and y.company_id = c.company_id)
     or exists (select 1 from public.customer_credit_limits z where z.tenant_id = p_tenant_id and z.company_id = c.company_id)
     or exists (select 1 from public.ledger_accounts g where g.tenant_id = p_tenant_id and (g.contact_id = c.id or g.company_id = c.company_id)) then
    raise exception 'this person has orders, quotes or money records' using errcode = 'SM631';
  end if;
  -- idempotent: the same press again (or a second member) answers what is true now
  select * into r from workspace.ignored_numbers i where i.tenant_id = p_tenant_id and i.phone_hmac = k.phone_hmac;
  if not found then
    for v in select s.id from public.store_visits s join public.leads l on l.tenant_id = s.tenant_id and l.id = s.lead_id
              where s.tenant_id = p_tenant_id and l.contact_id = c.id and s.status in ('booked', 'confirmed') and s.starts_at > now() loop
      perform public.visit_step(p_tenant_id, v.id, 'cancel', 'Not a customer');
      v_visits := v_visits + 1;
    end loop;
    insert into workspace.ignored_numbers (tenant_id, phone_hmac, key_version, last3, contact_id, stop_before, created_by)
    values (p_tenant_id, k.phone_hmac, k.key_version, right(regexp_replace(c.phone, '[^0-9]', '', 'g'), 3), c.id, app.key_active(p_tenant_id, 'phone', k.phone_hmac), auth.uid())
    returning * into r;
    perform app.write_audit_event(p_tenant_id, 'whatsapp.not_a_customer', 'contact', c.id, null, jsonb_build_object('visits_cancelled', v_visits));
  end if;
  if v_owner then
    perform app.ignored_erase(r, p_request_id);
  end if;
  select * into r from workspace.ignored_numbers i where i.id = r.id;
  return jsonb_build_object('ignored', true, 'removed', exists (select 1 from public.contacts x where x.id = c.id and x.erased_at is not null),
                            'removal_waiting', not exists (select 1 from public.contacts x where x.id = c.id and x.erased_at is not null),
                            'visits_cancelled', v_visits, 'can_send_after_undo', not r.stop_before);
end;
$$;

create function public.ignored_numbers_list(p_tenant_id uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  return coalesce((select jsonb_agg(jsonb_build_object('id', i.id, 'last3', i.last3, 'created_at', i.created_at,
                                                       'removal_waiting', i.contact_id is not null and exists (select 1 from public.contacts c where c.tenant_id = i.tenant_id and c.id = i.contact_id and c.erased_at is null))
                                    order by i.created_at desc, i.id)
                     from workspace.ignored_numbers i where i.tenant_id = p_tenant_id), '[]'::jsonb);
end;
$$;

create function public.ignored_number_remove_messages(p_tenant_id uuid, p_id uuid, p_request_id uuid) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  r workspace.ignored_numbers;
begin
  if auth.uid() is null or p_tenant_id is null or p_id is null or p_request_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  select * into r from workspace.ignored_numbers i where i.tenant_id = p_tenant_id and i.id = p_id for update;
  if not found then
    perform app.wa_error('reference');
  end if;
  perform app.ignored_erase(r, p_request_id);
  return jsonb_build_object('removed', true);
end;
$$;

create function public.ignored_number_undo(p_tenant_id uuid, p_id uuid) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  r workspace.ignored_numbers;
  v_seq bigint;
begin
  if auth.uid() is null or p_tenant_id is null or p_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  select * into r from workspace.ignored_numbers i where i.tenant_id = p_tenant_id and i.id = p_id for update;
  if not found then
    perform app.wa_error('reference');
  end if;
  -- lift ONLY the marker this press made, and only when nothing stopped the number before it or after it
  select e.seq into v_seq from suppression.key_events e where e.id = r.erased_event_id;
  if v_seq is not null and not r.stop_before
     and not exists (select 1 from suppression.key_events e where e.tenant_id = r.tenant_id and e.kind = 'phone' and e.key_hmac = r.phone_hmac and e.seq > v_seq) then
    perform app.suppression_key_lift(r.tenant_id, 'phone', r.phone_hmac, r.key_version, null, auth.uid());
  end if;
  delete from workspace.ignored_numbers where id = r.id;
  perform app.write_audit_event(p_tenant_id, 'whatsapp.not_a_customer_undone', 'contact', r.contact_id, null, '{}'::jsonb);
  return jsonb_build_object('can_send', not app.key_active(r.tenant_id, 'phone', r.phone_hmac));
end;
$$;

do $grants$
declare
  s text;
begin
  foreach s in array array['public.whatsapp_number_use_set(uuid,text)', 'public.customer_check_yes(uuid,uuid)', 'public.not_a_customer(uuid,uuid,uuid)', 'public.ignored_numbers_list(uuid)',
                           'public.ignored_number_remove_messages(uuid,uuid,uuid)', 'public.ignored_number_undo(uuid,uuid)'] loop
    execute format('revoke all on function %s from public, anon, service_role', s);
    execute format('grant execute on function %s to authenticated', s);
  end loop;
end
$grants$;

drop function pg_temp.patch_998730(regprocedure, text[], text);
