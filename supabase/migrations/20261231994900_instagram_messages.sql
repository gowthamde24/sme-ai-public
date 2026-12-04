-- Instagram messages (docs/contracts/instagram-dm.md; behind INSTAGRAM_CONNECT, off by default).
--   * A message in becomes an ENQUIRY (channel 'instagram') on the person's lead (source 'instagram_dm'), like a WhatsApp message. The words are untrusted content: stored, never obeyed. A phone number or an
--     e-mail address inside the words is taken out (an enquiry holds none).
--   * An Instagram message is NOT permission to phone or to WhatsApp anybody: no consent is recorded, and it is no call-back proof.
--   * "STOP" stops the person in the same transaction.
--   * A message the customer deletes on Instagram is deleted here.
--   * Replies are the OWNER's: a person writes and sends each one, only within 24 hours of the customer's last Instagram message. Nothing is sent by itself. They are kept apart from the WhatsApp outbox, whose
--     rules and functions are unchanged.
--   * Erasing a contact (however it comes about) removes the person's Instagram number and name and the text of what was sent to them.
-- SQLSTATEs: 22023 invalid, 42501 not allowed.

-- ---------------------------------------------------------------------------------------------------------------------------------
-- 1. tables (outside the public schema, RLS forced, no client privileges)
-- ---------------------------------------------------------------------------------------------------------------------------------
create table integrations.instagram_people (
  id              uuid primary key default gen_random_uuid(),
  tenant_id       uuid not null references public.tenants (id),
  ig_id           text not null check (ig_id ~ '^[0-9]{1,32}$'),
  igsid           text not null check (igsid ~ '^[0-9]{1,32}$'),
  contact_id      uuid not null,
  lead_id         uuid not null,
  username        text check (username ~ '^[A-Za-z0-9._]{1,40}$'),
  last_inbound_at timestamptz,
  created_at      timestamptz not null default app.outbox_now(),
  unique (tenant_id, ig_id, igsid),
  foreign key (tenant_id, contact_id) references public.contacts (tenant_id, id),
  foreign key (tenant_id, lead_id) references public.leads (tenant_id, id)
);
create index instagram_people_contact_idx on integrations.instagram_people (tenant_id, contact_id);
create index instagram_people_lead_idx on integrations.instagram_people (tenant_id, lead_id);
comment on table integrations.instagram_people is 'A customer who messaged the business on Instagram: Meta''s id of that person for that account, and the contact and lead they became. Personal data: deleted when the contact is erased.';
comment on column integrations.instagram_people.ig_id is 'SAFE: Meta''s number of the business''s own account. CLEAN-EXEMPT: digits only';
comment on column integrations.instagram_people.igsid is 'PERSONAL: Meta''s id of the customer, scoped to the business''s account. CLEAN-EXEMPT: digits only';
comment on column integrations.instagram_people.username is 'PERSONAL: the customer''s public Instagram name. CLEAN-EXEMPT: strict pattern';

create table integrations.instagram_replies (
  id          uuid primary key default gen_random_uuid(),
  tenant_id   uuid not null references public.tenants (id),
  lead_id     uuid not null,
  contact_id  uuid not null,
  body        text not null check (char_length(body) between 1 and 2000 and app.text_is_clean(body)),
  source      text not null check (source in ('owner', 'instagram_app')),
  status      text not null check (status in ('sending', 'sent', 'failed', 'unknown')),
  failure     text check (failure ~ '^[a-z][a-z_]{1,39}$'),
  request_key uuid,
  created_by  uuid,
  created_at  timestamptz not null default app.outbox_now(),
  sent_at     timestamptz,
  mid         text check (char_length(mid) between 1 and 600),
  foreign key (tenant_id, contact_id) references public.contacts (tenant_id, id),
  foreign key (tenant_id, lead_id) references public.leads (tenant_id, id)
);
create unique index instagram_replies_key_idx on integrations.instagram_replies (tenant_id, request_key) where request_key is not null;
create unique index instagram_replies_mid_idx on integrations.instagram_replies (tenant_id, mid) where mid is not null;
create index instagram_replies_lead_idx on integrations.instagram_replies (tenant_id, lead_id, created_at);
create index instagram_replies_contact_idx on integrations.instagram_replies (tenant_id, contact_id);
comment on table integrations.instagram_replies is 'What the business sent a customer on Instagram: a person''s reply from our screens, or one typed in the Instagram app (Meta''s echo). The text is removed when the contact is erased.';
comment on column integrations.instagram_replies.source is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column integrations.instagram_replies.status is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column integrations.instagram_replies.failure is 'SAFE: a closed word. CLEAN-EXEMPT: strict pattern';
comment on column integrations.instagram_replies.mid is 'SAFE: Meta''s id of the message. CLEAN-EXEMPT: an id';

create table integrations.instagram_events (
  tenant_id  uuid not null references public.tenants (id),
  mid        text not null check (char_length(mid) between 1 and 600),
  enquiry_id uuid,
  reply_id   uuid,
  created_at timestamptz not null default app.outbox_now(),
  primary key (tenant_id, mid)
);
comment on table integrations.instagram_events is 'Meta''s message ids already handled (a delivery may come again), and what each became. No message text. Volume: no audit trigger.';
comment on column integrations.instagram_events.mid is 'SAFE: Meta''s id of the message. CLEAN-EXEMPT: an id';

do $$
declare
  t text;
begin
  foreach t in array array['integrations.instagram_people', 'integrations.instagram_replies', 'integrations.instagram_events'] loop
    execute format('alter table %s enable row level security', t);
    execute format('alter table %s force row level security', t);
    execute format('revoke all on %s from public, anon, authenticated, service_role', t);
    execute format('create trigger %I before update on %s for each row execute function app.forbid_tenant_id_change()', replace(t, '.', '_') || '_forbid_tenant_id_change', t);
  end loop;
end $$;

-- erasure, however it comes about (a person's request, a company, a whole workspace): the contact is marked erased, and with it its Instagram data goes
create function app.instagram_forget_contact() returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  delete from integrations.instagram_events e where e.tenant_id = new.tenant_id
     and (e.reply_id in (select r.id from integrations.instagram_replies r where r.tenant_id = new.tenant_id and r.contact_id = new.id)
       or e.enquiry_id in (select q.id from public.enquiries q where q.tenant_id = new.tenant_id and q.contact_id = new.id and q.channel = 'instagram'));
  update integrations.instagram_replies set body = '[removed]', mid = null, request_key = null where tenant_id = new.tenant_id and contact_id = new.id;
  delete from integrations.instagram_people p where p.tenant_id = new.tenant_id and p.contact_id = new.id;
  return null;
end;
$$;
revoke all on function app.instagram_forget_contact() from public, anon, authenticated, service_role;
create trigger contacts_instagram_forget after update of erased_at on public.contacts for each row when (old.erased_at is null and new.erased_at is not null) execute function app.instagram_forget_contact();

-- one more thing may change an enquiry: a message its sender DELETED on Instagram loses its text (only the body, only to this fixed word, only that row, only from a server function that says which row)
create or replace function app.guard_immutable_record() returns trigger
language plpgsql
set search_path = ''
as $$
begin
  if (to_jsonb(new) - 'archived_at') is distinct from (to_jsonb(old) - 'archived_at') then
    if current_user = 'postgres' then
      if app.erasure_running(new.tenant_id)
         and app.changed_columns(to_jsonb(old), to_jsonb(new)) <@ app.erasure_columns(tg_table_name) then
        return new;
      end if;
      if tg_table_name = 'enquiries' and current_setting('app.unsent_enquiry', true) = to_jsonb(new) ->> 'id'
         and to_jsonb(new) ->> 'body' = '[message deleted]' and app.changed_columns(to_jsonb(old), to_jsonb(new)) <@ array['body'] then
        return new;
      end if;
    end if;
    raise exception '% rows are immutable: archive the row and record a new one', tg_table_name
      using errcode = '42501';
  end if;
  return new;
end;
$$;

-- the words as an enquiry may hold them (the rule of the WhatsApp webhook: contact details are taken out of the words, never the message lost)
create function app.instagram_body(p_text text, p_kind text) returns text
language plpgsql
immutable
set search_path = ''
as $$
declare
  v text := case when p_text is not null and btrim(p_text) <> '' and app.text_is_clean(p_text) then btrim(p_text)
                 when p_kind = 'text' then '[message not shown]'
                 else '[' || replace(p_kind, '_', ' ') || ']' end;
begin
  if app.text_has_contact(v) then
    v := btrim(regexp_replace(regexp_replace(v, '[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+', ' ', 'g'), '\+?[0-9][0-9 ()./-]{5,}[0-9]', ' ', 'g'));
    v := regexp_replace(v, '\s{2,}', ' ', 'g');
    if v = '' or app.text_has_contact(v) then
      v := '[message not shown]';
    end if;
  end if;
  return left(v, 4096);
end;
$$;
revoke all on function app.instagram_body(text, text) from public, anon, authenticated, service_role;

-- ---------------------------------------------------------------------------------------------------------------------------------
-- 2. what the webhook brings (the registered worker account; the API checked Meta's signature)
-- ---------------------------------------------------------------------------------------------------------------------------------
create function public.scheduler_instagram_inbound(p_ig_id text, p_mid text, p_from text, p_kind text, p_text text, p_sent_at timestamptz, p_optout boolean) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  a         integrations.instagram_connections;
  per       integrations.instagram_people;
  c         public.contacts;
  v_lead    uuid;
  v_company uuid;
  v_contact uuid;
  v_enq     uuid := gen_random_uuid();
  v_new     boolean := false;
  v_at      timestamptz := least(coalesce(p_sent_at, app.outbox_now()), app.outbox_now());
  v_ref     text;
begin
  perform app.instagram_scheduler_gate();
  if p_ig_id is null or p_ig_id !~ '^[0-9]{1,32}$' or p_mid is null or char_length(p_mid) not between 1 and 600 or p_from is null or p_from !~ '^[0-9]{1,32}$' or p_from = p_ig_id
     or p_kind is null or p_kind !~ '^[a-z_]{2,30}$' or p_optout is null or char_length(coalesce(p_text, '')) > 4096 then
    perform app.instagram_error('invalid');
  end if;
  select * into a from integrations.instagram_connections x where x.ig_id = p_ig_id and x.status in ('connected', 'needs_attention');
  if not found then
    return jsonb_build_object('outcome', 'unknown_account');
  end if;
  perform pg_advisory_xact_lock(hashtextextended('instagram_person:' || a.tenant_id::text || ':' || p_from, 0));
  if exists (select 1 from integrations.instagram_events e where e.tenant_id = a.tenant_id and e.mid = p_mid) then
    return jsonb_build_object('outcome', 'duplicate');
  end if;
  v_ref := 'instagram:in#' || substr(encode(sha256(convert_to(p_mid, 'UTF8')), 'hex'), 1, 24);
  begin
    select * into per from integrations.instagram_people x where x.tenant_id = a.tenant_id and x.ig_id = p_ig_id and x.igsid = p_from;
    if found then
      select * into c from public.contacts x where x.tenant_id = a.tenant_id and x.id = per.contact_id;
    end if;
    if per.id is null or c.id is null or c.erased_at is not null then
      v_new := true;
      v_company := gen_random_uuid();
      v_contact := gen_random_uuid();
      -- no phone and no e-mail: Instagram gives neither. The company is a generic one named after nothing personal (an erasure never touches a company)
      insert into public.companies (id, tenant_id, name, created_via) values (v_company, a.tenant_id, 'Instagram customer ' || substr(replace(v_company::text, '-', ''), 1, 6), 'agent');
      insert into public.contacts (id, tenant_id, company_id, full_name, created_via) values (v_contact, a.tenant_id, v_company, 'Instagram ' || right(p_from, 4), 'agent') returning * into c;
    end if;
    -- the lead: the contact's newest live one, or a new one
    select l.id into v_lead from public.leads l where l.tenant_id = a.tenant_id and l.contact_id = c.id and l.archived_at is null order by l.created_at desc, l.id desc limit 1;
    if v_lead is null then
      v_lead := gen_random_uuid();
      insert into public.leads (id, tenant_id, company_id, contact_id, source, created_via) values (v_lead, a.tenant_id, c.company_id, c.id, 'instagram_dm', 'agent');
    end if;
    insert into integrations.instagram_people as p (tenant_id, ig_id, igsid, contact_id, lead_id, last_inbound_at) values (a.tenant_id, p_ig_id, p_from, c.id, v_lead, v_at)
    on conflict (tenant_id, ig_id, igsid) do update set contact_id = excluded.contact_id, lead_id = excluded.lead_id, last_inbound_at = greatest(p.last_inbound_at, excluded.last_inbound_at)
    returning * into per;
    insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via) values (v_enq, a.tenant_id, v_lead, 'instagram', v_at, app.instagram_body(p_text, p_kind), 'agent');
    if p_optout then
      perform app.wa_suppress_contact(a.tenant_id, c.id, 'opted_out', v_ref, auth.uid());
    end if;
  exception when sqlstate 'SM401' then
    return jsonb_build_object('outcome', 'gate_closed');
  end;
  insert into integrations.instagram_events (tenant_id, mid, enquiry_id) values (a.tenant_id, p_mid, v_enq);
  update integrations.instagram_connections set last_message_at = greatest(last_message_at, v_at) where tenant_id = a.tenant_id;
  perform app.write_audit_event(a.tenant_id, 'instagram.inbound', 'enquiry', v_enq, null, jsonb_build_object('new_contact', v_new, 'optout', p_optout, 'kind', p_kind));
  return jsonb_build_object('outcome', 'stored', 'tenant_id', a.tenant_id, 'contact_id', c.id, 'lead_id', v_lead, 'enquiry_id', v_enq, 'new_contact', v_new, 'optout', p_optout, 'need_name', per.username is null);
end;
$$;

-- the person's public name, once Meta told it (asked after the message is kept): it replaces only our own placeholder, never a name a person typed
create function public.scheduler_instagram_person_name(p_tenant_id uuid, p_lead_id uuid, p_name text, p_username text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_name    text := nullif(left(btrim(regexp_replace(coalesce(p_name, ''), '[[:cntrl:][:space:]]+', ' ', 'g')), 200), '');
  v_user    text := case when p_username ~ '^[A-Za-z0-9._]{1,40}$' then p_username end;
  v_contact uuid;
begin
  perform app.instagram_scheduler_gate();
  if p_tenant_id is null or p_lead_id is null then
    perform app.instagram_error('invalid');
  end if;
  update integrations.instagram_people set username = coalesce(v_user, username) where tenant_id = p_tenant_id and lead_id = p_lead_id returning contact_id into v_contact;
  if v_contact is null then
    return jsonb_build_object('named', false);
  end if;
  if v_name is null or not app.text_is_clean(v_name) or app.text_has_contact(v_name) then
    v_name := v_user;
  end if;
  update public.contacts set full_name = v_name where tenant_id = p_tenant_id and id = v_contact and erased_at is null and v_name is not null and full_name ~ '^Instagram [0-9]{1,4}$';
  return jsonb_build_object('named', found);
end;
$$;

-- Meta's echo of what the business's account sent: ours from our screen (already known), or typed in the Instagram app (kept, so the conversation is whole)
create function public.scheduler_instagram_echo(p_ig_id text, p_mid text, p_to text, p_kind text, p_text text, p_sent_at timestamptz) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  a      integrations.instagram_connections;
  per    integrations.instagram_people;
  v_id   uuid;
  v_body text;
  v_at   timestamptz := least(coalesce(p_sent_at, app.outbox_now()), app.outbox_now());
begin
  perform app.instagram_scheduler_gate();
  if p_ig_id is null or p_ig_id !~ '^[0-9]{1,32}$' or p_mid is null or char_length(p_mid) not between 1 and 600 or p_to is null or p_to !~ '^[0-9]{1,32}$'
     or p_kind is null or p_kind !~ '^[a-z_]{2,30}$' or char_length(coalesce(p_text, '')) > 4096 then
    perform app.instagram_error('invalid');
  end if;
  select * into a from integrations.instagram_connections x where x.ig_id = p_ig_id and x.status in ('connected', 'needs_attention');
  if not found then
    return jsonb_build_object('outcome', 'unknown_account');
  end if;
  perform pg_advisory_xact_lock(hashtextextended('instagram_person:' || a.tenant_id::text || ':' || p_to, 0));
  if exists (select 1 from integrations.instagram_events e where e.tenant_id = a.tenant_id and e.mid = p_mid)
     or exists (select 1 from integrations.instagram_replies r where r.tenant_id = a.tenant_id and r.mid = p_mid) then
    return jsonb_build_object('outcome', 'duplicate');
  end if;
  select * into per from integrations.instagram_people x where x.tenant_id = a.tenant_id and x.ig_id = p_ig_id and x.igsid = p_to;
  if not found then
    return jsonb_build_object('outcome', 'unknown_person');   -- a message the business started to somebody who never wrote to it: not kept
  end if;
  v_body := left(case when p_text is not null and btrim(p_text) <> '' and app.text_is_clean(p_text) then btrim(p_text) else '[' || replace(p_kind, '_', ' ') || ']' end, 2000);
  -- our own reply, echoed before the send's answer came back
  select r.id into v_id from integrations.instagram_replies r
   where r.tenant_id = a.tenant_id and r.contact_id = per.contact_id and r.source = 'owner' and r.mid is null and r.status in ('sending', 'unknown') and r.body = v_body
     and r.created_at > app.outbox_now() - interval '10 minutes'
   order by r.created_at desc limit 1 for update;
  if v_id is not null then
    update integrations.instagram_replies set status = 'sent', mid = p_mid, sent_at = v_at, failure = null where id = v_id;
    insert into integrations.instagram_events (tenant_id, mid, reply_id) values (a.tenant_id, p_mid, v_id);
    return jsonb_build_object('outcome', 'matched');
  end if;
  v_id := gen_random_uuid();
  insert into integrations.instagram_replies (id, tenant_id, lead_id, contact_id, body, source, status, created_at, sent_at, mid)
  values (v_id, a.tenant_id, per.lead_id, per.contact_id, v_body, 'instagram_app', 'sent', v_at, v_at, p_mid);
  insert into integrations.instagram_events (tenant_id, mid, reply_id) values (a.tenant_id, p_mid, v_id);
  return jsonb_build_object('outcome', 'stored');
end;
$$;

-- a message that was deleted on Instagram is deleted here
create function public.scheduler_instagram_unsent(p_ig_id text, p_mid text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  a integrations.instagram_connections;
  e integrations.instagram_events;
begin
  perform app.instagram_scheduler_gate();
  if p_ig_id is null or p_ig_id !~ '^[0-9]{1,32}$' or p_mid is null or char_length(p_mid) not between 1 and 600 then
    perform app.instagram_error('invalid');
  end if;
  select * into a from integrations.instagram_connections x where x.ig_id = p_ig_id and x.status in ('connected', 'needs_attention');
  if not found then
    return jsonb_build_object('outcome', 'unknown_account');
  end if;
  select * into e from integrations.instagram_events x where x.tenant_id = a.tenant_id and x.mid = p_mid;
  if not found then
    return jsonb_build_object('outcome', 'unknown_message');
  end if;
  if e.enquiry_id is not null then
    perform set_config('app.unsent_enquiry', e.enquiry_id::text, true);
    update public.enquiries set body = '[message deleted]' where tenant_id = a.tenant_id and id = e.enquiry_id and channel = 'instagram' and body <> '[message deleted]';
    perform set_config('app.unsent_enquiry', '', true);
    perform app.write_audit_event(a.tenant_id, 'instagram.unsent', 'enquiry', e.enquiry_id, null, null, '{}'::jsonb);
  end if;
  if e.reply_id is not null then
    update integrations.instagram_replies set body = '[message deleted]' where tenant_id = a.tenant_id and id = e.reply_id;
  end if;
  return jsonb_build_object('outcome', 'deleted');
end;
$$;

-- ---------------------------------------------------------------------------------------------------------------------------------
-- 3. a person's reply: Owner, Admin, Sales. The database decides whether it may go; the server sends it and says how it went.
-- ---------------------------------------------------------------------------------------------------------------------------------
create function public.instagram_reply_begin(p_tenant_id uuid, p_lead_id uuid, p_text text, p_key uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_now  timestamptz := app.outbox_now();
  v_text text := btrim(coalesce(p_text, ''));
  a      integrations.instagram_connections;
  per    integrations.instagram_people;
  c      public.contacts;
  r      integrations.instagram_replies;
  v_last timestamptz;
  v_id   uuid;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.instagram_error('deny');
  end if;
  if p_lead_id is null or p_key is null or v_text = '' or octet_length(v_text) > 1000 or not app.text_is_clean(v_text) then
    perform app.instagram_error('invalid');
  end if;
  select c2.* into c from public.leads l join public.contacts c2 on c2.tenant_id = l.tenant_id and c2.id = l.contact_id where l.tenant_id = p_tenant_id and l.id = p_lead_id;
  if not found then
    return jsonb_build_object('outcome', 'not_found');
  end if;
  perform pg_advisory_xact_lock(hashtextextended('instagram_reply:' || p_tenant_id::text || ':' || c.id::text, 0));
  select * into r from integrations.instagram_replies x where x.tenant_id = p_tenant_id and x.request_key = p_key;
  if found then   -- the same press again: what happened to it, and nothing new is sent
    return jsonb_build_object('outcome', 'replayed', 'reply_id', r.id, 'status', case when r.status = 'sending' and r.created_at < v_now - interval '2 minutes' then 'unknown' else r.status end, 'failure', r.failure);
  end if;
  select * into a from integrations.instagram_connections x where x.tenant_id = p_tenant_id and x.status = 'connected';
  if not found then
    return jsonb_build_object('outcome', 'not_connected');
  end if;
  select * into per from integrations.instagram_people x where x.tenant_id = p_tenant_id and x.ig_id = a.ig_id and x.contact_id = c.id order by x.last_inbound_at desc nulls last limit 1;
  if not found then
    return jsonb_build_object('outcome', 'no_conversation');
  end if;
  if c.erased_at is not null or c.suppressed_at is not null then
    return jsonb_build_object('outcome', 'stopped');
  end if;
  if not app.outbox_switch_on() then
    return jsonb_build_object('outcome', 'switched_off');
  end if;
  if app.billing_read_only(p_tenant_id) then
    return jsonb_build_object('outcome', 'read_only');
  end if;
  v_last := per.last_inbound_at;
  if v_last is null or v_last <= v_now - interval '24 hours' then
    return jsonb_build_object('outcome', 'window_closed');
  end if;
  if (select count(*) from integrations.instagram_replies x where x.tenant_id = p_tenant_id and x.contact_id = c.id and x.source = 'owner' and x.created_at > v_now - interval '10 minutes') >= 30 then
    return jsonb_build_object('outcome', 'too_many');
  end if;
  v_id := gen_random_uuid();
  insert into integrations.instagram_replies (id, tenant_id, lead_id, contact_id, body, source, status, request_key, created_by)
  values (v_id, p_tenant_id, p_lead_id, c.id, v_text, 'owner', 'sending', p_key, auth.uid());
  perform app.write_audit_event(p_tenant_id, 'instagram.reply', 'instagram_reply', v_id, null, null, jsonb_build_object('lead_id', p_lead_id));
  return jsonb_build_object('outcome', 'ready', 'reply_id', v_id, 'ig_id', a.ig_id, 'page_id', a.page_id, 'to', per.igsid, 'text', v_text);
end;
$$;

-- how the send went (the server's step). 'unknown' = Meta may or may not have it: it is never sent again by itself.
create function public.scheduler_instagram_reply_finish(p_reply_id uuid, p_status text, p_mid text, p_failure text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  r integrations.instagram_replies;
begin
  perform app.instagram_scheduler_gate();
  if p_reply_id is null or p_status is null or p_status not in ('sent', 'failed', 'unknown') or char_length(coalesce(p_mid, '')) > 600 or (p_failure is not null and p_failure !~ '^[a-z][a-z_]{1,39}$') then
    perform app.instagram_error('invalid');
  end if;
  select * into r from integrations.instagram_replies x where x.id = p_reply_id for update;
  if not found or r.source <> 'owner' or r.status not in ('sending', 'unknown') then
    return jsonb_build_object('recorded', false);   -- already settled (the echo came first)
  end if;
  if p_status = 'sent' and nullif(p_mid, '') is not null then
    delete from integrations.instagram_replies x where x.tenant_id = r.tenant_id and x.mid = p_mid and x.source = 'instagram_app';   -- our own words, echoed and not matched
  end if;
  update integrations.instagram_replies set status = p_status, failure = p_failure, mid = nullif(p_mid, ''), sent_at = case when p_status = 'sent' then app.outbox_now() end where id = r.id;
  if p_status = 'sent' and nullif(p_mid, '') is not null then
    insert into integrations.instagram_events (tenant_id, mid, reply_id) values (r.tenant_id, p_mid, r.id) on conflict (tenant_id, mid) do update set reply_id = excluded.reply_id;
  end if;
  return jsonb_build_object('recorded', true);
end;
$$;

do $$
declare
  f text;
begin
  foreach f in array array[
    'public.scheduler_instagram_inbound(text, text, text, text, text, timestamptz, boolean)', 'public.scheduler_instagram_person_name(uuid, uuid, text, text)',
    'public.scheduler_instagram_echo(text, text, text, text, text, timestamptz)', 'public.scheduler_instagram_unsent(text, text)',
    'public.instagram_reply_begin(uuid, uuid, text, uuid)', 'public.scheduler_instagram_reply_finish(uuid, text, text, text)'] loop
    execute format('revoke all on function %s from public, anon', f);
    execute format('grant execute on function %s to authenticated', f);
  end loop;
end $$;

-- how many conversations had an Instagram message in the last seven days
create or replace function app.instagram_json(p_tenant uuid) returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  select coalesce(
    (select jsonb_build_object(
       'status', c.status, 'ig_id', c.ig_id, 'page_id', c.page_id, 'username', c.username, 'problem', c.problem,
       'signin', coalesce(c.signin_at > app.outbox_now() - interval '1 hour' and not c.purge_signin, false), 'signin_at', c.signin_at,
       'connected_at', c.connected_at, 'last_message_at', c.last_message_at,
       'conversations_7d', (select count(*) from integrations.instagram_people p where p.tenant_id = c.tenant_id and p.last_inbound_at > app.outbox_now() - interval '7 days'))
       from integrations.instagram_connections c where c.tenant_id = p_tenant),
    jsonb_build_object('status', 'not_connected', 'ig_id', null, 'page_id', null, 'username', null, 'problem', null, 'signin', false, 'signin_at', null, 'connected_at', null, 'last_message_at', null,
                       'conversations_7d', 0))
$$;

-- ---------------------------------------------------------------------------------------------------------------------------------
-- 4. Chats: the same two reads, now with Instagram. Every conversation says its `channel`; a WhatsApp conversation answers exactly what it did before, plus that word.
-- ---------------------------------------------------------------------------------------------------------------------------------
create or replace function public.conversation_list(p_tenant_id uuid, p_limit integer default 50, p_before timestamptz default null) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_now timestamptz := app.outbox_now();
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 100 then
    perform app.wa_error('invalid');
  end if;
  return coalesce((
    select jsonb_agg(x.j order by x.last_at desc, x.lead_id) from (
      select z.lead_id, z.last_at,
             jsonb_build_object(
               'lead_id', z.lead_id, 'contact_id', z.contact_id, 'name', z.name, 'company', z.company, 'phone', z.phone, 'last_at', z.last_at, 'last_direction', z.last_dir,
               'preview', left(z.preview, 120), 'last_inbound_at', z.last_in, 'window_open', coalesce(z.last_in > v_now - interval '24 hours', false),
               'window_expires_at', case when z.last_in > v_now - interval '24 hours' then z.last_in + interval '24 hours' end,
               'unread', z.last_in is not null and z.last_in > coalesce(z.read_at, '-infinity'::timestamptz), 'stopped', z.suppressed,
               'channel', z.channel,
               'assistant_enabled', z.channel <> 'instagram' and z.assistant_enabled,
               'handled_by', case
                 when z.done_at is not null and z.done_at >= z.last_at then 'done'
                 when z.channel = 'instagram' then case when z.last_dir = 'in' then 'needs_you' else 'done' end   -- the assistant sends nothing on Instagram
                 when exists (select 1 from public.outbox_messages w where w.tenant_id = p_tenant_id and w.lead_id = z.lead_id and w.status = 'needs_approval') then 'needs_you'
                 when not z.assistant_enabled and z.last_dir = 'in' then 'needs_you'
                 when not z.assistant_enabled then 'done'
                 else 'assistant' end) as j
        from (
          select l.id as lead_id, c.id as contact_id, c.full_name as name, co.name as company, c.phone, c.suppressed_at is not null as suppressed,
                 li.last_in, lo.last_out, st.last_read_at as read_at, coalesce(st.assistant_enabled, true) as assistant_enabled, st.done_at,
                 greatest(li.last_in, lo.last_out) as last_at,
                 coalesce(li.channel, lo.channel) as channel,
                 case when li.last_in is not null and (lo.last_out is null or li.last_in > lo.last_out) then 'in' else 'out' end as last_dir,
                 case when li.last_in is not null and (lo.last_out is null or li.last_in > lo.last_out) then li.body else lo.body end as preview
            from public.leads l
            join public.contacts c on c.tenant_id = l.tenant_id and c.id = l.contact_id
            left join public.companies co on co.tenant_id = l.tenant_id and co.id = l.company_id
            left join integrations.wa_conversation_state st on st.tenant_id = l.tenant_id and st.lead_id = l.id
            left join lateral (select e.received_at as last_in, e.body, e.channel::text as channel from public.enquiries e
                                where e.tenant_id = l.tenant_id and e.lead_id = l.id and e.channel in ('whatsapp', 'instagram')
                                order by e.received_at desc, e.id desc limit 1) li on true
            left join lateral (select o.last_out, o.body, o.channel from (
                                 (select coalesce(m.sent_at, m.created_at) as last_out, m.body, 'whatsapp' as channel, m.id from public.outbox_messages m
                                   where m.tenant_id = l.tenant_id and m.lead_id = l.id and m.status in ('sent', 'queued', 'needs_approval') order by coalesce(m.sent_at, m.created_at) desc, m.id desc limit 1)
                                 union all
                                 (select coalesce(r.sent_at, r.created_at), r.body, 'instagram', r.id from integrations.instagram_replies r
                                   where r.tenant_id = l.tenant_id and r.lead_id = l.id and r.status <> 'failed' order by coalesce(r.sent_at, r.created_at) desc, r.id desc limit 1)
                               ) o order by o.last_out desc, o.id desc limit 1) lo on true
           where l.tenant_id = p_tenant_id and l.archived_at is null and c.erased_at is null and (li.last_in is not null or lo.last_out is not null)
        ) z
       where p_before is null or z.last_at < p_before
       order by z.last_at desc, z.lead_id
       limit p_limit
    ) x), '[]'::jsonb);
end;
$$;

create or replace function public.conversation_thread(p_tenant_id uuid, p_lead_id uuid, p_limit integer default 50, p_before timestamptz default null) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_now timestamptz := app.outbox_now();
  v_last timestamptz;
  v_channel text;
  v_last_any timestamptz;
  c public.contacts;
  v_items jsonb;
begin
  if auth.uid() is null or p_tenant_id is null or p_lead_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 100 then
    perform app.wa_error('invalid');
  end if;
  select c2.* into c from public.leads l join public.contacts c2 on c2.tenant_id = l.tenant_id and c2.id = l.contact_id where l.tenant_id = p_tenant_id and l.id = p_lead_id;
  if not found then
    perform app.wa_error('reference');
  end if;
  -- the conversation's channel is that of the customer's newest message; with none, Instagram only when something was sent there
  select e.channel::text into v_channel from public.enquiries e where e.tenant_id = p_tenant_id and e.lead_id = p_lead_id and e.channel in ('whatsapp', 'instagram') order by e.received_at desc, e.id desc limit 1;
  if v_channel is null then
    v_channel := case when exists (select 1 from integrations.instagram_replies r where r.tenant_id = p_tenant_id and r.lead_id = p_lead_id) then 'instagram' else 'whatsapp' end;
  end if;
  if v_channel = 'instagram' then
    select max(e.received_at) into v_last from public.enquiries e where e.tenant_id = p_tenant_id and e.lead_id = p_lead_id and e.channel = 'instagram' and e.received_at <= v_now;
  else
    v_last := app.wa_last_inbound(p_tenant_id, p_lead_id, v_now);
  end if;
  select coalesce(jsonb_agg(y.j order by y.at desc, y.dir desc, y.id), '[]'::jsonb) into v_items from (
    select z.at, z.id, z.dir, z.j from (
      select e.received_at as at, e.id, 0 as dir,
             jsonb_build_object('direction', 'in', 'id', e.id, 'at', e.received_at, 'text', e.body, 'channel', e.channel::text) as j
        from public.enquiries e where e.tenant_id = p_tenant_id and e.lead_id = p_lead_id and e.channel in ('whatsapp', 'instagram')
      union all
      select coalesce(m.sent_at, m.created_at), m.id, 1,
             jsonb_build_object('direction', 'out', 'id', m.id, 'at', coalesce(m.sent_at, m.created_at), 'text', m.body, 'status', m.status, 'reason', m.reason, 'source', m.source, 'channel', 'whatsapp',
                                'delivery', (select s.status from integrations.wa_message_status s where s.message_id = m.id),
                                'delivered_at', (select s.delivered_at from integrations.wa_message_status s where s.message_id = m.id),
                                'read_at', (select s.read_at from integrations.wa_message_status s where s.message_id = m.id),
                                'delivery_error', (select s.error_word from integrations.wa_message_status s where s.message_id = m.id),
                                'failure_code', m.failure_code,
                                'photos', (select count(*) from public.outbox_message_media md where md.tenant_id = m.tenant_id and md.message_id = m.id))
        from public.outbox_messages m where m.tenant_id = p_tenant_id and m.lead_id = p_lead_id
      union all
      select coalesce(r.sent_at, r.created_at), r.id, 1,
             jsonb_build_object('direction', 'out', 'id', r.id, 'at', coalesce(r.sent_at, r.created_at), 'text', r.body,
                                'status', case when r.status = 'sending' and r.created_at < v_now - interval '2 minutes' then 'unknown' else r.status end,
                                'reason', r.failure, 'source', r.source, 'channel', 'instagram', 'delivery', null, 'delivered_at', null, 'read_at', null, 'delivery_error', null, 'failure_code', null, 'photos', 0)
        from integrations.instagram_replies r where r.tenant_id = p_tenant_id and r.lead_id = p_lead_id
    ) z
    where p_before is null or z.at < p_before
    order by z.at desc, z.dir desc, z.id   -- at the same instant our message came after theirs
    limit p_limit
  ) y;
  select greatest(v_last,
                  (select max(coalesce(m.sent_at, m.created_at)) from public.outbox_messages m where m.tenant_id = p_tenant_id and m.lead_id = p_lead_id and m.status in ('sent', 'queued', 'needs_approval')),
                  (select max(coalesce(r.sent_at, r.created_at)) from integrations.instagram_replies r where r.tenant_id = p_tenant_id and r.lead_id = p_lead_id and r.status <> 'failed'))
    into v_last_any;
  return jsonb_build_object(
    'lead_id', p_lead_id, 'contact_id', c.id, 'name', c.full_name, 'phone', c.phone, 'stopped', c.suppressed_at is not null, 'whatsapp_consent', c.whatsapp_consent, 'channel', v_channel,
    'window_open', coalesce(v_last > v_now - interval '24 hours', false), 'window_expires_at', case when v_last > v_now - interval '24 hours' then v_last + interval '24 hours' end,
    'assistant_enabled', v_channel <> 'instagram' and coalesce((select s.assistant_enabled from integrations.wa_conversation_state s where s.tenant_id = p_tenant_id and s.lead_id = p_lead_id), true),
    'handled_by', case
      when (select s.done_at from integrations.wa_conversation_state s where s.tenant_id = p_tenant_id and s.lead_id = p_lead_id) >= v_last_any then 'done'
      when v_channel = 'instagram' then case when v_last is not null and v_last >= v_last_any then 'needs_you' else 'done' end
      when exists (select 1 from public.outbox_messages w where w.tenant_id = p_tenant_id and w.lead_id = p_lead_id and w.status = 'needs_approval') then 'needs_you'
      when not coalesce((select s.assistant_enabled from integrations.wa_conversation_state s where s.tenant_id = p_tenant_id and s.lead_id = p_lead_id), true) then 'needs_you'
      else 'assistant' end,
    'items', v_items);
end;
$$;

-- the sidebar's unread chats: Instagram conversations count too (the one line of public.nav_counts that names the channel)
do $$
declare
  v_def text := pg_get_functiondef('public.nav_counts(uuid)'::regprocedure);
  v_old constant text := 'where e.tenant_id = p_tenant_id and e.channel = ''whatsapp'' and e.lead_id is not null group by e.lead_id) x';
  v_new constant text := 'where e.tenant_id = p_tenant_id and e.channel in (''whatsapp'', ''instagram'') and e.lead_id is not null group by e.lead_id) x';
begin
  if position(v_old in v_def) = 0 then
    raise exception 'public.nav_counts no longer has the line this migration changes';
  end if;
  execute replace(v_def, v_old, v_new);
end $$;
