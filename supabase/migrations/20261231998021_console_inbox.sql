-- Admin console, the inbox: "Talk to us" messages and early-access entries become things staff can work (owner order 13 Dec 2026; contract docs/contracts/admin-console-inbox.md).
-- A contact message gets a status (new, replied, closed), who handled it, a link to a support ticket if one was made, and a thread of replies (e-mails sent from support@) and internal notes.
-- An early-access entry keeps its staff status (migration 998000) and gets the same thread. The thread table holds only words STAFF typed; it goes with the entry (on delete cascade) when the entry is deleted or purged.
-- Rollout: the old Contact requests screen keeps working on the OLD function (admin_contact_requests is untouched); the NEW API calls admin_contact_inbox, so apply this migration BEFORE the API that has ADMIN_ACTIONS on.
-- Every function proves the staff row, the role (owner or support), the second factor and the session first (admin.staff_check) and writes one audit row; a read of a person's details is one too.

-- ------------------------------------------------------------------------------------------------------------------------------ audit knows the new actions
do $do$
declare v_def text; v_name text;
begin
  select c.conname, pg_get_constraintdef(c.oid) into strict v_name, v_def from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%resend_invoice%';
  if position('contact_reply' in v_def) > 0 then
    return;
  end if;
  execute format('alter table admin.audit drop constraint %I', v_name);
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''analysis''::text', '''analysis''::text, ''contact_reply''::text, ''contact_note''::text, ''contact_close''::text, ''contact_reopen''::text, ''contact_ticket''::text');
end $do$;

-- ------------------------------------------------------------------------------------------------------------------------------ the contact message is workable
alter table privacy.contact_requests
  add column status text not null default 'new' check (status in ('new', 'replied', 'closed')),
  add column handled_by uuid references admin.staff (user_id) on delete set null,
  add column handled_at timestamptz,
  add column ticket_id uuid references admin.support_tickets (id) on delete set null;
comment on column privacy.contact_requests.status is 'SAFE: a closed word set by staff. CLEAN-EXEMPT: closed CHECK list';
comment on column privacy.contact_requests.handled_by is 'SAFE: the staff member who last replied to or closed it (an id)';
comment on column privacy.contact_requests.handled_at is 'SAFE: the time of that';
comment on column privacy.contact_requests.ticket_id is 'SAFE: the support ticket made from it (an id), if any';

-- ------------------------------------------------------------------------------------------------------------------------------ the thread: replies and notes
create table admin.inbox_items (
  id                 uuid primary key default gen_random_uuid(),
  contact_request_id uuid references privacy.contact_requests (id) on delete cascade,
  waitlist_entry_id  uuid references privacy.waitlist_entries (id) on delete cascade,
  kind               text not null check (kind in ('reply', 'note')),
  staff_id           uuid not null references admin.staff (user_id) on delete restrict,
  subject            text check (subject is null or (char_length(subject) between 3 and 140 and app.text_is_clean(subject) and subject !~ '[\r\n]')),
  body               text not null check (char_length(body) between 1 and 4000 and app.text_is_clean(body)),
  send_state         text check (send_state in ('queued', 'sent', 'failed')),
  sent_at            timestamptz,
  created_at         timestamptz not null default clock_timestamp(),
  check ((contact_request_id is null) <> (waitlist_entry_id is null)),
  check ((kind = 'reply') = (send_state is not null))
);
comment on table admin.inbox_items is 'The replies (e-mails sent from support@) and internal notes staff wrote on a contact message or an early-access entry. Words typed by Stack19 staff only; removed with the entry (cascade).';
comment on column admin.inbox_items.kind is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column admin.inbox_items.subject is 'SAFE: a subject typed by Stack19 staff';
comment on column admin.inbox_items.body is 'SAFE: words typed by Stack19 staff (a reply to a person, or an internal note); no end-customer data is copied in by the system';
comment on column admin.inbox_items.send_state is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
create index admin_inbox_items_contact on admin.inbox_items (contact_request_id, created_at) where contact_request_id is not null;
create index admin_inbox_items_waitlist on admin.inbox_items (waitlist_entry_id, created_at) where waitlist_entry_id is not null;
alter table admin.inbox_items enable row level security;
alter table admin.inbox_items force row level security;
revoke all on admin.inbox_items from public, anon, authenticated, service_role;

-- the thread of one item as the API shows it
create function admin.inbox_thread(p_contact uuid, p_wait uuid) returns jsonb language sql stable security definer set search_path = '' as
$$
  select jsonb_build_object(
    'replies', coalesce((select jsonb_agg(jsonb_build_object('id', i.id, 'at', i.created_at, 'staff', jsonb_build_object('id', i.staff_id, 'name', s.name), 'subject', i.subject, 'body', i.body, 'delivered', i.send_state = 'sent') order by i.created_at, i.id)
                           from admin.inbox_items i join admin.staff s on s.user_id = i.staff_id where i.kind = 'reply' and i.contact_request_id is not distinct from p_contact and i.waitlist_entry_id is not distinct from p_wait), '[]'::jsonb),
    'notes', coalesce((select jsonb_agg(jsonb_build_object('id', i.id, 'at', i.created_at, 'staff', jsonb_build_object('id', i.staff_id, 'name', s.name), 'body', i.body) order by i.created_at, i.id)
                         from admin.inbox_items i join admin.staff s on s.user_id = i.staff_id where i.kind = 'note' and i.contact_request_id is not distinct from p_contact and i.waitlist_entry_id is not distinct from p_wait), '[]'::jsonb))
$$;
revoke all on function admin.inbox_thread(uuid, uuid) from public, anon, authenticated, service_role;

-- one contact message as a row of the list (and the top of the detail)
create function admin.contact_row(p_id uuid) returns jsonb language sql stable security definer set search_path = '' as
$$
  select jsonb_build_object(
    'id', c.id, 'reference', c.reference, 'name', c.name, 'phone', c.phone, 'email', c.email, 'business_kind', c.business_kind, 'topic', c.business_kind, 'language', null,
    'preview', case when c.sells is null then null when char_length(c.sells) > 140 then regexp_replace(left(c.sells, 140), '\s+\S*$', '') || '…' else c.sells end,
    'status', c.status, 'created_at', c.created_at,
    'last_action_at', greatest(c.created_at, c.handled_at, (select max(i.created_at) from admin.inbox_items i where i.contact_request_id = c.id)),
    'ticket_id', c.ticket_id, 'handled_by', case when c.handled_by is null then null else jsonb_build_object('id', c.handled_by, 'name', (select s.name from admin.staff s where s.user_id = c.handled_by)) end,
    'good_time', c.good_time, 'call_ok', c.call_ok)
    from privacy.contact_requests c where c.id = p_id
$$;
revoke all on function admin.contact_row(uuid) from public, anon, authenticated, service_role;

-- ------------------------------------------------------------------------------------------------------------------------------ the contact list with counts
create function public.admin_contact_inbox(p_status text default 'all', p_limit integer default 50, p_before_at timestamptz default null, p_before_id uuid default null) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_items jsonb; v_next jsonb;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_status is null or p_status not in ('all', 'new', 'replied', 'closed') or p_limit is null or p_limit not between 1 and 200 or ((p_before_at is null) <> (p_before_id is null)) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  perform admin.log(v_staff.user_id, 'list', null, null, null, null, 'business', 'contact_requests', false);
  with page as (
    select c.id, c.created_at, row_number() over (order by c.created_at desc, c.id desc) as rn
      from privacy.contact_requests c
     where (p_status = 'all' or c.status = p_status) and (p_before_at is null or (c.created_at, c.id) < (p_before_at, p_before_id))
     order by c.created_at desc, c.id desc limit p_limit + 1)
  select coalesce(jsonb_agg(admin.contact_row(p.id) order by p.rn) filter (where p.rn <= p_limit), '[]'::jsonb),
         (select jsonb_build_object('before_at', q.created_at, 'before_id', q.id) from page q where q.rn = p_limit and exists (select 1 from page z where z.rn = p_limit + 1))
    into v_items, v_next from page p;
  return jsonb_build_object(
    'items', v_items,
    'counts', jsonb_build_object('new', (select count(*) from privacy.contact_requests where status = 'new'), 'replied', (select count(*) from privacy.contact_requests where status = 'replied'), 'closed', (select count(*) from privacy.contact_requests where status = 'closed')),
    'next_cursor', v_next);
end $$;

create function public.admin_contact_get(p_id uuid) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; c privacy.contact_requests;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  select * into c from privacy.contact_requests x where x.id = p_id;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  perform admin.log(v_staff.user_id, 'read', null, null, null, null, 'business', 'contact:' || c.id::text, false);
  return jsonb_build_object('request', admin.contact_row(c.id) || jsonb_build_object('message', c.sells), 'ticket', case when c.ticket_id is null then null else admin.ticket_row(c.ticket_id) end) || admin.inbox_thread(c.id, null);
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ a reply: saved first (queued), sent by the API, then marked
create function public.admin_inbox_reply_start(p_kind text, p_id uuid, p_subject text, p_body text) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff; v_subject text := btrim(coalesce(p_subject, '')); v_body text := btrim(coalesce(p_body, '')); v_to text; v_ref text; v_reply uuid;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_kind is null or p_kind not in ('contact', 'early_access') or p_id is null or char_length(v_subject) not between 3 and 140 or not app.text_is_clean(v_subject) or v_subject ~ '[\r\n]'
     or char_length(v_body) not between 1 and 4000 or not app.text_is_clean(v_body) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  if p_kind = 'contact' then
    select c.email, c.reference into v_to, v_ref from privacy.contact_requests c where c.id = p_id;
  else
    select w.email, 'early-access' into v_to, v_ref from privacy.waitlist_entries w where w.id = p_id;
  end if;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  if v_to is null then
    raise exception 'there is no e-mail address' using errcode = 'SM908';
  end if;
  -- a reply still being sent (or left unknown by a crash) for the same item blocks another for a minute: a double click or a retry must not mail the person twice
  if exists (select 1 from admin.inbox_items i where i.kind = 'reply' and i.send_state = 'queued' and i.created_at > now() - interval '60 seconds'
             and i.contact_request_id is not distinct from case when p_kind = 'contact' then p_id end and i.waitlist_entry_id is not distinct from case when p_kind = 'early_access' then p_id end) then
    raise exception 'a reply is already being sent' using errcode = 'SM904';
  end if;
  insert into admin.inbox_items (contact_request_id, waitlist_entry_id, kind, staff_id, subject, body, send_state)
  values (case when p_kind = 'contact' then p_id end, case when p_kind = 'early_access' then p_id end, 'reply', v_staff.user_id, v_subject, v_body, 'queued') returning id into v_reply;
  perform admin.log(v_staff.user_id, 'read', null, null, null, null, 'business', p_kind || ':' || p_id::text, false);   -- the address was handed to the API: a read of personal data
  return jsonb_build_object('reply_id', v_reply, 'to', v_to, 'reference', v_ref, 'subject', v_subject, 'body', v_body);
end $$;

create function public.admin_inbox_reply_done(p_reply_id uuid, p_sent boolean) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; i admin.inbox_items;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_reply_id is null or p_sent is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  select * into i from admin.inbox_items x where x.id = p_reply_id and x.kind = 'reply' for update;
  if not found or i.staff_id <> v_staff.user_id then
    raise exception 'not found' using errcode = '23503';
  end if;
  if i.send_state <> 'queued' then
    return jsonb_build_object('reply_id', i.id, 'delivered', i.send_state = 'sent');
  end if;
  update admin.inbox_items set send_state = case when p_sent then 'sent' else 'failed' end, sent_at = case when p_sent then now() end where id = i.id;
  if p_sent then
    if i.contact_request_id is not null then
      update privacy.contact_requests set status = case when status = 'closed' then 'closed' else 'replied' end, handled_by = v_staff.user_id, handled_at = now() where id = i.contact_request_id;
    else
      update privacy.waitlist_entries set staff_status = 'reached', staff_status_at = now() where id = i.waitlist_entry_id and staff_status = 'new';
    end if;
  end if;
  perform admin.log(v_staff.user_id, 'contact_reply', null, null, null, null, 'business', coalesce(i.contact_request_id, i.waitlist_entry_id)::text, false);
  return jsonb_build_object('reply_id', i.id, 'delivered', p_sent);
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ notes, close, reopen, ticket
create function public.admin_inbox_note(p_kind text, p_id uuid, p_body text) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_body text := btrim(coalesce(p_body, ''));
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_kind is null or p_kind not in ('contact', 'early_access') or p_id is null or char_length(v_body) not between 1 and 1000 or not app.text_is_clean(v_body) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  if not exists (select 1 from privacy.contact_requests c where p_kind = 'contact' and c.id = p_id) and not exists (select 1 from privacy.waitlist_entries w where p_kind = 'early_access' and w.id = p_id) then
    raise exception 'not found' using errcode = '23503';
  end if;
  insert into admin.inbox_items (contact_request_id, waitlist_entry_id, kind, staff_id, body)
  values (case when p_kind = 'contact' then p_id end, case when p_kind = 'early_access' then p_id end, 'note', v_staff.user_id, v_body);
  perform admin.log(v_staff.user_id, 'contact_note', null, null, null, null, 'business', p_kind || ':' || p_id::text, false);
  return jsonb_build_object('ok', true);
end $$;

create function public.admin_contact_close(p_id uuid, p_note text) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_note text := btrim(coalesce(p_note, '')); c privacy.contact_requests;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_id is null or char_length(v_note) not between 1 and 1000 or not app.text_is_clean(v_note) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  select * into c from privacy.contact_requests x where x.id = p_id for update;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  if c.status = 'closed' then
    raise exception 'nothing to change' using errcode = 'SM904';
  end if;
  update privacy.contact_requests set status = 'closed', handled_by = v_staff.user_id, handled_at = now() where id = c.id;
  insert into admin.inbox_items (contact_request_id, kind, staff_id, body) values (c.id, 'note', v_staff.user_id, v_note);
  perform admin.log(v_staff.user_id, 'contact_close', null, null, null, null, 'business', 'contact:' || c.id::text, false);
  return jsonb_build_object('status', 'closed');
end $$;

create function public.admin_contact_reopen(p_id uuid) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; c privacy.contact_requests; v_to text;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_id is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  select * into c from privacy.contact_requests x where x.id = p_id for update;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  if c.status <> 'closed' then
    raise exception 'nothing to change' using errcode = 'SM904';
  end if;
  v_to := case when exists (select 1 from admin.inbox_items i where i.contact_request_id = c.id and i.kind = 'reply' and i.send_state = 'sent') then 'replied' else 'new' end;
  update privacy.contact_requests set status = v_to, handled_by = v_staff.user_id, handled_at = now() where id = c.id;
  perform admin.log(v_staff.user_id, 'contact_reopen', null, null, null, null, 'business', 'contact:' || c.id::text, false);
  return jsonb_build_object('status', v_to);
end $$;

-- a support ticket needs a business: staff pick it. The visitor's words are NOT copied into the ticket; the ticket and the message point at each other.
create function public.admin_contact_to_ticket(p_id uuid, p_tenant_id uuid) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; c privacy.contact_requests; v_ticket uuid;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_id is null or p_tenant_id is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  select * into c from privacy.contact_requests x where x.id = p_id for update;
  if not found or not exists (select 1 from public.tenants t where t.id = p_tenant_id and t.archived_at is null) then
    raise exception 'not found' using errcode = '23503';
  end if;
  if c.ticket_id is not null then
    raise exception 'nothing to change' using errcode = 'SM904';
  end if;
  insert into admin.support_tickets (tenant_id, subject, channel, priority, created_by) values (p_tenant_id, 'Website message ' || c.reference, 'email', 'normal', v_staff.user_id) returning id into v_ticket;
  insert into admin.ticket_messages (ticket_id, kind, staff_id, body) values (v_ticket, 'note', v_staff.user_id, 'Made from the website message ' || c.reference || '. The words of the visitor stay on that message in Contact requests.');
  update privacy.contact_requests set ticket_id = v_ticket, handled_by = v_staff.user_id, handled_at = now() where id = c.id;
  perform admin.log(v_staff.user_id, 'contact_ticket', p_tenant_id, null, null, null, 'ticket', v_ticket::text, false);
  return jsonb_build_object('ticket_id', v_ticket, 'ticket', admin.ticket_row(v_ticket));
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ early access: list with counts and status filter, and the one place where the contact details appear
create function public.admin_early_access_inbox(p_status text default 'all', p_limit integer default 50, p_before_at timestamptz default null, p_before_id uuid default null) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_items jsonb; v_next jsonb;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_status is null or p_status not in ('all', 'new', 'reached', 'set_up', 'closed') or p_limit is null or p_limit not between 1 and 200 or ((p_before_at is null) <> (p_before_id is null)) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  perform admin.log(v_staff.user_id, 'list', null, null, null, null, 'business', 'early_access', false);
  with page as (
    select w.*, row_number() over (order by w.created_at desc, w.id desc) as rn
      from privacy.waitlist_entries w
     where (p_status = 'all' or w.staff_status = p_status) and (p_before_at is null or (w.created_at, w.id) < (p_before_at, p_before_id))
     order by w.created_at desc, w.id desc limit p_limit + 1)
  select coalesce(jsonb_agg(jsonb_build_object('id', p.id, 'name', p.name, 'business_type', p.business_type, 'city', p.city, 'language', p.language, 'created_at', p.created_at,
                                               'hello_sent', p.inbox_sent_at is not null, 'status', p.staff_status, 'has_email', p.email is not null, 'has_phone', p.phone is not null,
                                               'last_action_at', greatest(p.created_at, p.staff_status_at, (select max(i.created_at) from admin.inbox_items i where i.waitlist_entry_id = p.id))) order by p.rn) filter (where p.rn <= p_limit), '[]'::jsonb),
         (select jsonb_build_object('before_at', q.created_at, 'before_id', q.id) from page q where q.rn = p_limit and exists (select 1 from page z where z.rn = p_limit + 1))
    into v_items, v_next from page p;
  return jsonb_build_object(
    'items', v_items,
    'counts', jsonb_build_object('new', (select count(*) from privacy.waitlist_entries where staff_status = 'new'), 'reached', (select count(*) from privacy.waitlist_entries where staff_status = 'reached'),
                                 'set_up', (select count(*) from privacy.waitlist_entries where staff_status = 'set_up'), 'closed', (select count(*) from privacy.waitlist_entries where staff_status = 'closed')),
    'next_cursor', v_next);
end $$;

create function public.admin_early_access_get(p_id uuid) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; w privacy.waitlist_entries;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  select * into w from privacy.waitlist_entries x where x.id = p_id;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  perform admin.log(v_staff.user_id, 'read', null, null, null, null, 'business', 'early_access:' || w.id::text, false);
  return jsonb_build_object('request', jsonb_build_object('id', w.id, 'name', w.name, 'business_type', w.business_type, 'city', w.city, 'language', w.language, 'created_at', w.created_at,
                                                          'status', w.staff_status, 'phone', w.phone, 'email', w.email, 'ad_tick', (to_jsonb(w) ->> 'ad_measurement_at') is not null, 'marketing_ok', w.marketing_opt_in)) || admin.inbox_thread(null, w.id);
end $$;

do $do$
declare f text;
begin
  for f in select unnest(array[
    'public.admin_contact_inbox(text, integer, timestamptz, uuid)', 'public.admin_contact_get(uuid)', 'public.admin_inbox_reply_start(text, uuid, text, text)', 'public.admin_inbox_reply_done(uuid, boolean)',
    'public.admin_inbox_note(text, uuid, text)', 'public.admin_contact_close(uuid, text)', 'public.admin_contact_reopen(uuid)', 'public.admin_contact_to_ticket(uuid, uuid)',
    'public.admin_early_access_inbox(text, integer, timestamptz, uuid)', 'public.admin_early_access_get(uuid)']) loop
    execute format('revoke all on function %s from public, anon', f);
    execute format('grant execute on function %s to authenticated', f);
  end loop;
end $do$;
