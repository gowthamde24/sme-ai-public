-- "Not a customer" and "Is this a customer?" (23 Dec 2026; owner via the planner: the shop's WhatsApp number is used for customers AND private chats). v1, after review
-- (reports/review-notacustomer-23dec.md, planner decisions A to E).
--
-- What changes:
--   * integrations.whatsapp_accounts.number_use: 'business_only' | 'shared' | null (not answered). Asked right after connecting; set by the Owner or an Admin
--     (public.whatsapp_number_use_set; it does not renew updated_at). A NEW number (another phone_number_id saved) starts unanswered again. Not answered or
--     'business_only': everything works as before (no question, no hold).
--   * "Is this a customer?": while the number's use is 'shared', a contact a NEW WhatsApp chat makes (also a sender Meta gives no number for) gets a row in
--     workspace.customer_checks, state 'ask', until a member answers "Yes" (public.customer_check_yes: Owner, Admin, Sales; records the answer only, no consent).
--     While it is 'ask', NOTHING automatic goes to that person:
--       - every outbox message that no person typed and no person decided (source <> 'owner', decided_by null; so also a message a person started that the
--         assistant wrote, said plainly by its reason) is held for a person's approval (status needs_approval, reason not_confirmed: "Answer the question first")
--         by a row trigger on public.outbox_messages: the one place every writer passes (the shared core, campaigns, trip updates, the claim);
--       - the automatic reply, the away reply and "send when they write" do not even draft for them; the AI does not read their messages (lead reads);
--       - the follow-up rules skip them as 'not_confirmed'; "Yes" puts those skipped items back on the rule's steps.
--     Existing contacts, and leads from forms or calls, are never asked. The thread and the chat list carry `customer_check`.
--   * "Not a customer" (public.not_a_customer, the Owner only, one step): every live contact in the workspace with this number is erased through the existing erasure
--     (public.request_erasure + public.execute_erasure: contact, text, phone messages, notes of earlier calls), their upcoming visits are cancelled, and the number goes
--     on workspace.ignored_numbers (a keyed hash, the last three digits, the day). From then on a message from that number, and what the shop's phone sends to it, is
--     not stored at all ('ignored'), a STOP from it is still recorded, incoming calls are answered as before and we never call it (the erasure stops the number).
--     Refused, with nothing done, for a person with business records (SM631: orders, quotes, material quotes, a credit limit, a ledger account, a student or an
--     admission, on ANY of the contacts with this number) and for a sender Meta gives no number for (SM632). The same request id again answers the same.
--     Locks: the press and the two ingest functions take the per-person lock ('wa_person:' tenant hash) before they look, and the press and the undo take the number's
--     suppression lock, so a message or a STOP arriving during the press can never leave text behind or be lifted.
--     public.not_a_customer_check: what a press would do, for the confirm text (refusal, the visits it cancels, how many contacts share the number).
--   * public.ignored_numbers_list (Owner) and public.ignored_number_undo (Owner): undo lifts ONLY the erased markers this press made, and only when nothing else stopped
--     the number before the press or after it (an opt-out, a do-not-call entry, another erasure); `can_send` says honestly whether Stack19 may write to them again.
-- New error codes: SM631 has_business_records, SM632 no_number_to_ignore. No setting.
-- Way back: patch each patched function back (replace v_new with v_old, exactly once); drop trigger outbox_messages_unconfirmed_hold and its function; drop the new
-- public and app functions; drop table workspace.ignored_numbers, workspace.customer_checks; alter table integrations.whatsapp_accounts drop column number_use; put back
-- outreach_items_reason_check and outbox_messages_reason_check without 'not_confirmed' (only once no row uses it). Messages from ignored numbers dropped meanwhile are
-- not recoverable (by design).

-- ------------------------------------------------------------------------------------------------------------------------------ 1. tables and closed lists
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
  id               uuid primary key default gen_random_uuid(),
  tenant_id        uuid not null references public.tenants (id),
  phone_hmac       text not null check (phone_hmac ~ '^[0-9a-f]{64}$'),
  key_version      smallint not null check (key_version between 1 and 32),
  last3            text not null check (last3 ~ '^[0-9]{3}$'),
  request_id       uuid not null,
  result           jsonb not null,          -- the press's own answer, given again to the same request id
  seq_before       bigint not null,         -- the number's last key event before the press (0: none)
  erased_contacts  uuid[] not null,         -- the contacts the press erased (their 'erased' markers are the only ones an undo may lift)
  stop_before      boolean not null,        -- the number was already stopped before the press: an undo never lifts anything then
  created_by       uuid,
  created_at       timestamptz not null default now(),
  unique (tenant_id, phone_hmac)
);
comment on table workspace.ignored_numbers is 'The people the Owner marked "Not a customer": a keyed hash of the number, its last three digits, the day. Messages from and to them are not stored. Read and written only through functions.';
comment on column workspace.ignored_numbers.last3 is 'PII-MINIMAL: the last three digits only, so the Owner can recognise the entry in Settings';
alter table workspace.ignored_numbers enable row level security;
alter table workspace.ignored_numbers force row level security;
revoke all on workspace.ignored_numbers from public, anon, authenticated, service_role;

alter table public.outreach_items drop constraint outreach_items_reason_check;
alter table public.outreach_items add constraint outreach_items_reason_check check (reason = any (array['no_phone', 'no_consent', 'stopped', 'duplicate', 'erased', 'excluded', 'refused', 'wrong_number',
  'already_bought', 'interested', 'attempts_used', 'no_channel', 'prospect_no_ai_call', 'cancelled', 'billing', 'not_confirmed']));
alter table public.outbox_messages drop constraint outbox_messages_reason_check;
alter table public.outbox_messages add constraint outbox_messages_reason_check check (reason = any (array['auto_allowed', 'quiet_hours', 'owner_approved', 'money', 'commitment', 'complaint',
  'model_flagged', 'uncertain', 'category_other', 'no_inbound_window', 'auto_off', 'switch_off', 'no_contact', 'no_phone', 'stopped', 'erased', 'no_opt_in', 'no_key', 'daily_limit',
  'owner_rejected', 'send_failed', 'campaign_approved', 'not_confirmed']));

-- ------------------------------------------------------------------------------------------------------------------------------ 2. helpers
create function app.contact_unconfirmed(p_tenant_id uuid, p_lead_id uuid) returns boolean
language sql stable set search_path = '' as $$
  select exists (select 1 from public.leads l join workspace.customer_checks k on k.tenant_id = l.tenant_id and k.contact_id = l.contact_id
                  where l.tenant_id = p_tenant_id and l.id = p_lead_id and k.state = 'ask')
$$;
revoke all on function app.contact_unconfirmed(uuid, uuid) from public, anon, authenticated, service_role;

create function app.contact_is_unconfirmed(p_tenant_id uuid, p_contact_id uuid) returns boolean
language sql stable set search_path = '' as $$
  select exists (select 1 from workspace.customer_checks k where k.tenant_id = p_tenant_id and k.contact_id = p_contact_id and k.state = 'ask')
$$;
revoke all on function app.contact_is_unconfirmed(uuid, uuid) from public, anon, authenticated, service_role;

-- the business records that keep a person from being erased as "Not a customer" (one place, for the check and the press)
create function app.contact_has_business_records(p_tenant_id uuid, p_contact_id uuid) returns boolean
language sql stable set search_path = '' as $$
  select exists (select 1 from public.leads l where l.tenant_id = p_tenant_id and l.contact_id = p_contact_id
                   and (exists (select 1 from public.orders o where o.tenant_id = l.tenant_id and o.lead_id = l.id)
                     or exists (select 1 from public.quotes q where q.tenant_id = l.tenant_id and q.lead_id = l.id)
                     or exists (select 1 from public.material_quotes m where m.tenant_id = l.tenant_id and m.lead_id = l.id)
                     or exists (select 1 from public.admissions a where a.tenant_id = l.tenant_id and a.lead_id = l.id)))
      or exists (select 1 from public.contacts c where c.tenant_id = p_tenant_id and c.id = p_contact_id and c.company_id is not null
                   and (exists (select 1 from public.customer_credit_limits z where z.tenant_id = c.tenant_id and z.company_id = c.company_id)
                     or exists (select 1 from public.ledger_accounts g where g.tenant_id = c.tenant_id and g.company_id = c.company_id)))
      or exists (select 1 from public.ledger_accounts g where g.tenant_id = p_tenant_id and g.contact_id = p_contact_id)
      or exists (select 1 from public.students s where s.tenant_id = p_tenant_id and (s.contact_id = p_contact_id or s.guardian_contact_id = p_contact_id))
      or exists (select 1 from public.admissions a where a.tenant_id = p_tenant_id and a.contact_id = p_contact_id)
$$;
revoke all on function app.contact_has_business_records(uuid, uuid) from public, anon, authenticated, service_role;

create function app.key_lock(p_tenant_id uuid, p_hmac text) returns void
language sql set search_path = '' as $$
  select pg_advisory_xact_lock(hashtextextended('suppression_key:' || p_tenant_id::text || ':phone:' || p_hmac, 0))
$$;
revoke all on function app.key_lock(uuid, text) from public, anon, authenticated, service_role;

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

-- ------------------------------------------------------------------------------------------------------------------------------ 3. the hold: every automatic outbox message
create function app.outbox_messages_unconfirmed_hold() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  -- a message no person typed and no person decided, to a contact nobody has confirmed as a customer yet: held for a person (998730)
  if new.status = 'queued' and new.source <> 'owner' and new.decided_by is null and new.contact_id is not null
     and app.contact_is_unconfirmed(new.tenant_id, new.contact_id) then
    new.status := 'needs_approval';
    new.reason := 'not_confirmed';
    new.scheduled_for := null;
  end if;
  return new;
end;
$$;
revoke all on function app.outbox_messages_unconfirmed_hold() from public, anon, authenticated, service_role;
create trigger outbox_messages_unconfirmed_hold before insert or update of contact_id, status on public.outbox_messages for each row execute function app.outbox_messages_unconfirmed_hold();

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
select pg_temp.patch_998730('public.scheduler_lead_reads_pending(integer)'::regprocedure, array[
  array[$q$       and app.lead_reader_allowed(l.tenant_id)$q$,
        $q$       and app.lead_reader_allowed(l.tenant_id)
       and not app.contact_unconfirmed(l.tenant_id, l.id)   -- 998730: the AI does not read a chat nobody confirmed as a customer$q$]], 'app.contact_unconfirmed');
select pg_temp.patch_998730('app.outreach_skip(public.contacts,text)'::regprocedure, array[
  array[$q$ IMMUTABLE$q$, $q$ STABLE$q$],
  array[$q$    when c.id is null or c.erased_at is not null then 'erased'$q$,
        $q$    when c.id is null or c.erased_at is not null then 'erased'
    when app.contact_is_unconfirmed(c.tenant_id, c.id) then 'not_confirmed'   -- 998730$q$]],
  'not_confirmed');

-- ------------------------------------------------------------------------------------------------------------------------------ 4. ingest: ask about new chats; ignore ignored numbers
select pg_temp.patch_998730('public.wa_ingest_inbound(text,text,text,text,text,text,timestamptz,text,integer,boolean)'::regprocedure, array[
  array[$q$  perform pg_advisory_xact_lock(hashtextextended('wa_person:' || a.tenant_id::text || ':' || p_phone_hmac, 0));$q$,
        $q$  perform pg_advisory_xact_lock(hashtextextended('wa_person:' || a.tenant_id::text || ':' || p_phone_hmac, 0));
  -- "Not a customer" (998730), looked at under the person's lock (a press takes it too): nothing of this person is stored; a STOP is still recorded, by the hash alone,
  -- appended even when the number is stopped already (an undo must never lift a person's own STOP)
  if exists (select 1 from workspace.ignored_numbers i where i.tenant_id = a.tenant_id and i.phone_hmac = p_phone_hmac) then
    if p_optout then
      perform app.key_lock(a.tenant_id, p_phone_hmac);
      insert into suppression.key_events (tenant_id, kind, key_hmac, key_version, event, reason) values (a.tenant_id, 'phone', p_phone_hmac, p_hmac_version::smallint, 'suppressed', 'opted_out');
    end if;
    return jsonb_build_object('outcome', 'ignored');
  end if;$q$],
  array[$q$      perform app.contact_keys_record(c.id, jsonb_build_object('version', p_hmac_version, 'phone', p_phone_hmac), '{}'::jsonb, v_uid, true);$q$,
        $q$      perform app.contact_keys_record(c.id, jsonb_build_object('version', p_hmac_version, 'phone', p_phone_hmac), '{}'::jsonb, v_uid, true);
      -- "Is this a customer?" (998730): a new chat on a number that is also for private chats is asked about before anything automatic goes to it
      if a.number_use = 'shared' then
        insert into workspace.customer_checks (tenant_id, contact_id, state) values (a.tenant_id, c.id, 'ask') on conflict do nothing;
      end if;$q$]],
  'workspace.ignored_numbers');

select pg_temp.patch_998730('public.wa_ingest_inbound_user(text,text,text,text,text,timestamptz,text,integer,boolean)'::regprocedure, array[
  array[$q$      insert into suppression.contact_keys (tenant_id, contact_id, phone_hmac, key_version, recorded_by) values (a.tenant_id, c.id, p_user_hmac, p_hmac_version, v_uid);$q$,
        $q$      insert into suppression.contact_keys (tenant_id, contact_id, phone_hmac, key_version, recorded_by) values (a.tenant_id, c.id, p_user_hmac, p_hmac_version, v_uid);
      -- "Is this a customer?" (998730): asked about too (nothing automatic, no AI reading); "Not a customer" cannot ignore them yet (Meta gives no number)
      if a.number_use = 'shared' then
        insert into workspace.customer_checks (tenant_id, contact_id, state) values (a.tenant_id, c.id, 'ask') on conflict do nothing;
      end if;$q$]],
  'workspace.customer_checks');

select pg_temp.patch_998730('public.wa_ingest_phone_message(text,text,text,text,text,timestamptz,text,text,text)'::regprocedure, array[
  array[$q$  if not found then
    return jsonb_build_object('outcome', 'unknown_account');
  end if;
  v_body :=$q$,
        $q$  if not found then
    return jsonb_build_object('outcome', 'unknown_account');
  end if;
  -- "Not a customer" (998730): what the shop's phone sends to that person is not stored either; looked at under the person's lock (a press takes it too)
  if p_phone_hmac is not null and app.is_hex64(p_phone_hmac) then
    perform pg_advisory_xact_lock(hashtextextended('wa_person:' || a.tenant_id::text || ':' || p_phone_hmac, 0));
    if exists (select 1 from workspace.ignored_numbers i where i.tenant_id = a.tenant_id and i.phone_hmac = p_phone_hmac) then
      return jsonb_build_object('outcome', 'ignored');
    end if;
  end if;
  v_body :=$q$]],
  'workspace.ignored_numbers');

-- a new number starts with its use unanswered (review 15)
select pg_temp.patch_998730(s, array[
  array[$q$          status = case when x.phone_number_id is distinct from excluded.phone_number_id then 'pending' else x.status end$q$,
        $q$          status = case when x.phone_number_id is distinct from excluded.phone_number_id then 'pending' else x.status end,
          number_use = case when x.phone_number_id is distinct from excluded.phone_number_id then null else x.number_use end   -- 998730$q$]], 'number_use')
  from unnest(array['public.whatsapp_account_save(uuid,text,text,text,boolean,text)'::regprocedure, 'public.whatsapp_account_save_for(uuid,uuid,text,text,text,boolean,text)'::regprocedure]) s;

-- ------------------------------------------------------------------------------------------------------------------------------ 5. the chat shows the question; the account shows the use
select pg_temp.patch_998730('public.conversation_thread(uuid,uuid,integer,timestamptz)'::regprocedure, array[
  array[$q$'lead_id', p_lead_id, 'contact_id', c.id,$q$,
        $q$'lead_id', p_lead_id, 'contact_id', c.id,
    'customer_check', (select k.state from workspace.customer_checks k where k.tenant_id = p_tenant_id and k.contact_id = c.id),$q$]], 'customer_check');
select pg_temp.patch_998730('public.conversation_list(uuid,integer,timestamptz)'::regprocedure, array[
  array[$q$'channel', z.channel, 'last_by', z.last_by,$q$,
        $q$'channel', z.channel, 'last_by', z.last_by,
               'customer_check', (select k.state from workspace.customer_checks k where k.tenant_id = p_tenant_id and k.contact_id = z.contact_id),$q$]], 'customer_check');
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
  -- updated_at is NOT renewed: it is the 15-minute "in the middle of connecting" clock of the takeover (998725)
  update integrations.whatsapp_accounts set number_use = p_use where tenant_id = p_tenant_id returning * into a;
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
  i record;
  s record;
begin
  if auth.uid() is null or p_tenant_id is null or p_lead_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  select l.contact_id into v_contact from public.leads l where l.tenant_id = p_tenant_id and l.id = p_lead_id;
  if v_contact is null then
    perform app.wa_error('reference');
  end if;
  update workspace.customer_checks set state = 'yes', answered_by = auth.uid(), answered_at = now() where tenant_id = p_tenant_id and contact_id = v_contact and state = 'ask';
  if found then
    -- the follow-up rules skipped them while unconfirmed: their items go back on the rule's steps, from now (review 7)
    for i in select x.id, r as rule from public.outreach_items x join public.outreach_rules r on r.id = x.rule_id
              where x.tenant_id = p_tenant_id and x.contact_id = v_contact and x.status = 'skipped' and x.reason = 'not_confirmed' and r.active
                -- a late "Yes" never starts a first call weeks after the person's last message
                and greatest(x.arrival_at, (select max(e.received_at) from public.enquiries e where e.tenant_id = x.tenant_id and e.lead_id = x.lead_id)) >= now() - interval '7 days' loop
      select * into s from app.outreach_rule_step(i.rule, now());
      update public.outreach_items set status = 'waiting', reason = null, next_action = s.next_action, next_at = s.next_at, then_action = s.then_action, then_at = s.then_at
       where id = i.id and s.next_action is not null;
    end loop;
    perform app.write_audit_event(p_tenant_id, 'whatsapp.customer_confirmed', 'contact', v_contact, null, '{}'::jsonb);
  end if;
  return jsonb_build_object('customer_check', (select k.state from workspace.customer_checks k where k.tenant_id = p_tenant_id and k.contact_id = v_contact));
end;
$$;

-- what a press would touch: the person's number and every live contact with it
create function app.nac_people(p_tenant_id uuid, p_lead_id uuid, out phone_hmac text, out key_version smallint, out last3 text, out contacts uuid[])
language plpgsql stable set search_path = '' as $$
declare
  c public.contacts;
begin
  select x.* into c from public.leads l join public.contacts x on x.tenant_id = l.tenant_id and x.id = l.contact_id where l.tenant_id = p_tenant_id and l.id = p_lead_id;
  if not found or c.erased_at is not null then
    perform app.wa_error('reference');
  end if;
  if c.phone is null then
    raise exception 'this person shows no number' using errcode = 'SM632';   -- a sender Meta gave no number for
  end if;
  select k.phone_hmac, k.key_version into phone_hmac, key_version from suppression.contact_keys k where k.tenant_id = p_tenant_id and k.contact_id = c.id;
  if phone_hmac is null then
    perform app.suppression_error('SM221');   -- the API records the keys of every contact with this number first; still none: refused, nothing done
  end if;
  last3 := right(regexp_replace(c.phone, '[^0-9]', '', 'g'), 3);
  -- every live contact with this number: by its recorded key OR by the number itself (a contact whose key was never recorded is not left behind)
  select array_agg(x.id order by x.created_at, x.id) into contacts from public.contacts x
   where x.tenant_id = p_tenant_id and x.erased_at is null
     and (exists (select 1 from suppression.contact_keys k where k.tenant_id = x.tenant_id and k.contact_id = x.id and k.phone_hmac = nac_people.phone_hmac)
          or (x.phone is not null and app.phone_norm(x.phone) = app.phone_norm(c.phone)));
end;
$$;
revoke all on function app.nac_people(uuid, uuid) from public, anon, authenticated, service_role;

-- the contacts a press would erase, for the API to record their suppression keys FIRST (as the erasure route does: erasure/routes.py)
create function public.not_a_customer_people(p_tenant_id uuid, p_lead_id uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare
  c public.contacts;
begin
  if auth.uid() is null or p_tenant_id is null or p_lead_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  select x.* into c from public.leads l join public.contacts x on x.tenant_id = l.tenant_id and x.id = l.contact_id where l.tenant_id = p_tenant_id and l.id = p_lead_id;
  if not found or c.erased_at is not null or c.phone is null then
    return '[]'::jsonb;
  end if;
  return coalesce((select jsonb_agg(jsonb_build_object('id', x.id, 'email', x.email, 'phone', x.phone) order by x.created_at, x.id)
                     from public.contacts x
                    where x.tenant_id = p_tenant_id and x.erased_at is null
                      and (x.id = c.id or (x.phone is not null and app.phone_norm(x.phone) = app.phone_norm(c.phone))
                           or exists (select 1 from suppression.contact_keys k join suppression.contact_keys me on me.tenant_id = k.tenant_id and me.contact_id = c.id
                                       where k.tenant_id = x.tenant_id and k.contact_id = x.id and k.phone_hmac = me.phone_hmac))), '[]'::jsonb);
end;
$$;

create function app.nac_visits(p_tenant_id uuid, p_contacts uuid[]) returns jsonb
language sql stable set search_path = '' as $$
  select coalesce(jsonb_agg(jsonb_build_object('id', s.id, 'starts_at', s.starts_at) order by s.starts_at), '[]'::jsonb)
    from public.store_visits s join public.leads l on l.tenant_id = s.tenant_id and l.id = s.lead_id
   where s.tenant_id = p_tenant_id and l.contact_id = any (p_contacts) and s.status in ('booked', 'confirmed') and s.starts_at > now()
$$;
revoke all on function app.nac_visits(uuid, uuid[]) from public, anon, authenticated, service_role;

create function public.not_a_customer_check(p_tenant_id uuid, p_lead_id uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare
  p record;
begin
  if auth.uid() is null or p_tenant_id is null or p_lead_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  begin
    select * into p from app.nac_people(p_tenant_id, p_lead_id);
  exception when sqlstate 'SM632' then
    return jsonb_build_object('can_press', false, 'refused', 'no_number', 'visits', '[]'::jsonb, 'other_contacts', 0);
  end;
  if exists (select 1 from unnest(p.contacts) x(id) where app.contact_has_business_records(p_tenant_id, x.id)) then
    return jsonb_build_object('can_press', false, 'refused', 'has_business_records', 'visits', '[]'::jsonb, 'other_contacts', cardinality(p.contacts) - 1);
  end if;
  return jsonb_build_object('can_press', true, 'refused', null, 'visits', (select coalesce(jsonb_agg(v - 'id'), '[]'::jsonb) from jsonb_array_elements(app.nac_visits(p_tenant_id, p.contacts)) v),
                            'other_contacts', cardinality(p.contacts) - 1);
end;
$$;

create function public.not_a_customer(p_tenant_id uuid, p_lead_id uuid, p_request_id uuid) returns jsonb
language plpgsql security definer set search_path = '' set statement_timeout = '300s' as $$   -- the erasure inside may take long (execute_erasure: 300 s)
declare
  p record;
  r workspace.ignored_numbers;
  v_visits jsonb;
  v_seq bigint;
  v_stop boolean;
  v_result jsonb;
  v jsonb;
  x uuid;
begin
  if auth.uid() is null or p_tenant_id is null or p_lead_id is null or p_request_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  -- the same press again (a retry) answers the same
  select * into r from workspace.ignored_numbers i where i.tenant_id = p_tenant_id and i.request_id = p_request_id;
  if found then
    return r.result;
  end if;
  select * into p from app.nac_people(p_tenant_id, p_lead_id);
  -- the person's lock (a message being stored now finishes first, a later one sees the list) and the number's suppression lock (no STOP slips in between)
  perform pg_advisory_xact_lock(hashtextextended('wa_person:' || p_tenant_id::text || ':' || p.phone_hmac, 0));
  perform app.key_lock(p_tenant_id, p.phone_hmac);
  -- a retry that waited for the first press: answer what the first one did
  select * into r from workspace.ignored_numbers i where i.tenant_id = p_tenant_id and i.request_id = p_request_id;
  if found then
    return r.result;
  end if;
  select * into p from app.nac_people(p_tenant_id, p_lead_id);   -- again, under the locks
  if exists (select 1 from unnest(p.contacts) c(id) where app.contact_has_business_records(p_tenant_id, c.id)) then
    raise exception 'this person has business records' using errcode = 'SM631';
  end if;
  select coalesce(max(e.seq), 0) into v_seq from suppression.key_events e where e.tenant_id = p_tenant_id and e.kind = 'phone' and e.key_hmac = p.phone_hmac;
  v_stop := app.key_active(p_tenant_id, 'phone', p.phone_hmac);
  v_visits := app.nac_visits(p_tenant_id, p.contacts);
  for v in select * from jsonb_array_elements(v_visits) loop
    perform public.visit_step(p_tenant_id, (v ->> 'id')::uuid, 'cancel', 'Not a customer');
  end loop;
  -- every live contact with this number, through the existing erasure (Owner only), one request each (derived from the press's id, so a retry replays)
  foreach x in array p.contacts loop
    perform public.request_erasure(md5(p_request_id::text || ':' || x::text)::uuid, p_tenant_id, 'contact', x);
    -- the phone company may hold recordings of their calls: the platform's staff get the same item as for any erasure (best effort, never holds the press up)
    begin
      perform public.erasure_recordings_notify(md5(p_request_id::text || ':' || x::text)::uuid);
    exception when others then
      raise warning 'not a customer: the recordings item could not be raised (sqlstate %)', sqlstate;   -- no personal data in the line
    end;
    perform public.execute_erasure(md5(p_request_id::text || ':' || x::text)::uuid, false);
  end loop;
  v_result := jsonb_build_object('ignored', true, 'removed', true, 'contacts_removed', cardinality(p.contacts),
                                 'visits_cancelled', (select coalesce(jsonb_agg(e - 'id'), '[]'::jsonb) from jsonb_array_elements(v_visits) e),
                                 'can_send_after_undo', not v_stop);
  insert into workspace.ignored_numbers (tenant_id, phone_hmac, key_version, last3, request_id, result, seq_before, erased_contacts, stop_before, created_by)
  values (p_tenant_id, p.phone_hmac, p.key_version, p.last3, p_request_id, v_result, v_seq, p.contacts, v_stop, auth.uid())
  on conflict (tenant_id, phone_hmac) do nothing;
  perform app.write_audit_event(p_tenant_id, 'whatsapp.not_a_customer', 'whatsapp_account', p_tenant_id, null,
    jsonb_build_object('contacts_removed', cardinality(p.contacts), 'visits_cancelled', jsonb_array_length(v_visits)));
  return v_result;
end;
$$;

create function public.ignored_numbers_list(p_tenant_id uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  return coalesce((select jsonb_agg(jsonb_build_object('id', i.id, 'last3', i.last3, 'created_at', i.created_at) order by i.created_at desc, i.id)
                     from workspace.ignored_numbers i where i.tenant_id = p_tenant_id), '[]'::jsonb);
end;
$$;

create function public.ignored_number_undo(p_tenant_id uuid, p_id uuid) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  r workspace.ignored_numbers;
begin
  if auth.uid() is null or p_tenant_id is null or p_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  select * into r from workspace.ignored_numbers i where i.tenant_id = p_tenant_id and i.id = p_id;
  if not found then
    perform app.wa_error('reference');
  end if;
  perform app.key_lock(p_tenant_id, r.phone_hmac);   -- under the number's lock: no STOP or other stop can come in between the look and the lift
  select * into r from workspace.ignored_numbers i where i.id = p_id for update;
  if not found then
    perform app.wa_error('reference');
  end if;
  -- lift only when nothing stopped the number before the press, and every event since the press is one of THIS press's erased markers
  if not r.stop_before and app.key_active(r.tenant_id, 'phone', r.phone_hmac)
     and not exists (select 1 from suppression.key_events e where e.tenant_id = r.tenant_id and e.kind = 'phone' and e.key_hmac = r.phone_hmac and e.seq > r.seq_before
                        and not (e.event = 'suppressed' and e.reason = 'erased' and e.source_contact_id = any (r.erased_contacts))) then
    perform app.suppression_key_lift(r.tenant_id, 'phone', r.phone_hmac, r.key_version, null, auth.uid());
  end if;
  delete from workspace.ignored_numbers where id = r.id;
  perform app.write_audit_event(p_tenant_id, 'whatsapp.not_a_customer_undone', 'whatsapp_account', p_tenant_id, null, '{}'::jsonb);
  return jsonb_build_object('can_send', not app.key_active(r.tenant_id, 'phone', r.phone_hmac));
end;
$$;

do $grants$
declare
  s text;
begin
  foreach s in array array['public.whatsapp_number_use_set(uuid,text)', 'public.customer_check_yes(uuid,uuid)', 'public.not_a_customer_check(uuid,uuid)', 'public.not_a_customer(uuid,uuid,uuid)',
                           'public.not_a_customer_people(uuid,uuid)',
                           'public.ignored_numbers_list(uuid)', 'public.ignored_number_undo(uuid,uuid)'] loop
    execute format('revoke all on function %s from public, anon, service_role', s);
    execute format('grant execute on function %s to authenticated', s);
  end loop;
end
$grants$;

drop function pg_temp.patch_998730(regprocedure, text[], text);
