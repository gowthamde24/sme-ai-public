-- Admin console inbox (migration 20261231998021): contact messages and early-access entries as working items: status, replies (saved, sent, marked), notes, close, reopen, a ticket for a business,
-- the one audited place with a person's details, and the thread going with the entry.
begin;
select no_plan();
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_owner', 's_support', 's_finance', 's_viewer', 's_other']) n;
select app.operator_register_staff('s_owner@staff.test', 'Gowtham R', 'owner');
select app.operator_register_staff('s_support@staff.test', 'Anu Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');
select app.operator_register_staff('s_viewer@staff.test', 'Vee Viewer', 'viewer');

create function pg_temp.st(p_user text, p_sql text) returns text language plpgsql as $$
declare v text;
begin
  perform set_config('request.jwt.claims', json_build_object('sub', tests.uid(p_user), 'role', 'authenticated', 'aal', 'aal2', 'session_id', 'sess-' || p_user || '-0001')::text, true);
  perform set_config('request.jwt.claim.sub', tests.uid(p_user)::text, true);
  perform set_config('role', 'authenticated', true);
  execute p_sql into v;
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return v;
exception when others then
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return 'ERR:' || sqlstate;
end $$;

insert into privacy.contact_requests (id, reference, name, phone, email, business_kind, good_time, sells, terms_version, notice_version)
values (tests.rid('c1'), 'TQ-0000000A', 'Asha Visitor', '+919800000001', 'asha@example.test', 'textiles', 'evening', 'I sell sarees in Guntur and want the phone assistant to answer calls in Telugu while I am at the loom, so I do not lose customers, can you help me set it up this week and tell me what it costs', 'v1', 'v1'),
       (tests.rid('c2'), 'TQ-0000000B', 'Phone Only', '+919800000002', null, 'other', null, 'Call me', 'v1', 'v1');
insert into privacy.waitlist_entries (id, contact_key, name, business_type, city, email, language, marketing_opt_in, notice_version, created_at)
values (tests.rid('w1'), 'w1@example.test', 'Wala', 'textiles', 'Guntur', 'w1@example.test', 'te', false, 'v1', now());
insert into privacy.waitlist_entries (id, contact_key, name, business_type, city, phone, language, marketing_opt_in, notice_version, created_at)
values (tests.rid('w2'), '+919800000003', 'Phonewala', 'other', 'Nellore', '+919800000003', 'en', false, 'v1', now());

-- A. who may, and the list
select is(pg_temp.st('s_support', $q$select (public.admin_contact_inbox('all', 50) -> 'counts')::text$q$), '{"new": 2, "closed": 0, "replied": 0}', 'A1: support reads the list with counts');
select is(pg_temp.st('s_support', format($q$select (public.admin_contact_get(%L) -> 'request' ->> 'preview') like '%%…'$q$, tests.rid('c1'))), 'true', 'A2: a long message is cut for the preview');
select is(pg_temp.st('s_support', $q$select (public.admin_contact_inbox('all', 1) -> 'next_cursor') is not null$q$), 'true', 'A2b: a page of one has a next marker');
select is(pg_temp.st('s_viewer', $q$select public.admin_contact_inbox('all', 50)::text$q$), 'ERR:42501', 'A3: a viewer does not');
select is(pg_temp.st('s_finance', $q$select public.admin_contact_inbox('all', 50)::text$q$), 'ERR:42501', 'A4: nor finance');
select is(pg_temp.st('s_support', $q$select public.admin_contact_inbox('won', 50)::text$q$), 'ERR:22023', 'A5: a status from the list');
select is(pg_temp.st('a_owner', $q$select public.admin_contact_inbox('all', 50)::text$q$), 'ERR:SM941', 'A6: a shop owner is not staff');
select is(pg_temp.st('s_support', format($q$select (public.admin_contact_get(%L) -> 'request' ->> 'message') like 'I sell sarees%%'$q$, tests.rid('c1'))), 'true', 'A7: the detail has the full message');
select is((select count(*) from admin.audit where action = 'read' and target_id = 'contact:' || tests.rid('c1')::text), 2::bigint, 'A8: every read of a person''s details is audited (A2 and A7 each read it)');

-- B. a reply: saved, sent, marked
select is(pg_temp.st('s_support', format($q$select public.admin_inbox_reply_start('contact', %L, 'About your message', 'Hello Asha, yes we can help.')::text$q$, tests.rid('c2'))), 'ERR:SM908', 'B1: only a phone: no e-mail to write to');
select is(pg_temp.st('s_support', format($q$select public.admin_inbox_reply_start('contact', %L, 'ab', 'Hello')::text$q$, tests.rid('c1'))), 'ERR:22023', 'B2: a subject of 3 characters or more');
select is(pg_temp.st('s_support', format($q$select public.admin_inbox_reply_start('contact', %L, E'About\nBcc: x', 'Hello')::text$q$, tests.rid('c1'))), 'ERR:22023', 'B2b: no line break in a subject');
select is(pg_temp.st('s_viewer', format($q$select public.admin_inbox_reply_start('contact', %L, 'About your message', 'Hello')::text$q$, tests.rid('c1'))), 'ERR:42501', 'B3: a viewer cannot');
create temp table started as select pg_temp.st('s_support', format($q$select public.admin_inbox_reply_start('contact', %L, 'About your message', 'Hello Asha, yes we can help.')::text$q$, tests.rid('c1')))::jsonb as j;
select is((select j ->> 'to' from started), 'asha@example.test', 'B4: the API gets the address to write to');
select is((select status from privacy.contact_requests where id = tests.rid('c1')), 'new', 'B5: not "replied" until it was sent');
select is(pg_temp.st('s_support', format($q$select public.admin_inbox_reply_start('contact', %L, 'Again at once', 'Hello')::text$q$, tests.rid('c1'))), 'ERR:SM904', 'B5b: a second reply while the first is still being sent is refused');
select is(pg_temp.st('s_support', format($q$select (public.admin_inbox_reply_done(%L, false) ->> 'delivered')$q$, (select j ->> 'reply_id' from started))), 'false', 'B6: a failure is kept');
select is((select status from privacy.contact_requests where id = tests.rid('c1')), 'new', 'B7: and the status stays new');
create temp table started2 as select pg_temp.st('s_support', format($q$select public.admin_inbox_reply_start('contact', %L, 'About your message', 'Hello Asha, second try.')::text$q$, tests.rid('c1')))::jsonb as j;
select is(pg_temp.st('s_other', format($q$select public.admin_inbox_reply_done(%L, true)::text$q$, (select j ->> 'reply_id' from started2))), 'ERR:SM941', 'B8: only staff mark it');
select is(pg_temp.st('s_owner', format($q$select public.admin_inbox_reply_done(%L, true)::text$q$, (select j ->> 'reply_id' from started2))), 'ERR:23503', 'B9: and only the one who wrote it');
select is(pg_temp.st('s_support', format($q$select (public.admin_inbox_reply_done(%L, true) ->> 'delivered')$q$, (select j ->> 'reply_id' from started2))), 'true', 'B10: sent');
select is((select status || '|' || (handled_by = tests.uid('s_support'))::text from privacy.contact_requests where id = tests.rid('c1')), 'replied|true', 'B11: replied, and who handled it');
select is(pg_temp.st('s_support', format($q$select (public.admin_inbox_reply_done(%L, false) ->> 'delivered')$q$, (select j ->> 'reply_id' from started2))), 'true', 'B12: marking again changes nothing');
select is(pg_temp.st('s_support', format($q$select jsonb_array_length(public.admin_contact_get(%L) -> 'replies')::text$q$, tests.rid('c1'))), '2', 'B13: both replies are on the item (one failed, one sent)');

-- C. notes, close, reopen
select is(pg_temp.st('s_support', format($q$select public.admin_inbox_note('contact', %L, 'called, no answer')::text$q$, tests.rid('c1'))), '{"ok": true}', 'C1: a note');
select is(pg_temp.st('s_support', format($q$select public.admin_contact_close(%L, '')::text$q$, tests.rid('c1'))), 'ERR:22023', 'C2: closing needs a note');
select is(pg_temp.st('s_support', format($q$select (public.admin_contact_close(%L, 'answered, thanked') ->> 'status')$q$, tests.rid('c1'))), 'closed', 'C3: closed');
select is(pg_temp.st('s_support', format($q$select public.admin_contact_close(%L, 'again')::text$q$, tests.rid('c1'))), 'ERR:SM904', 'C4: not twice');
select is(pg_temp.st('s_support', format($q$select (public.admin_contact_reopen(%L) ->> 'status')$q$, tests.rid('c1'))), 'replied', 'C5: reopened as replied (it has a sent reply)');
select is(pg_temp.st('s_support', format($q$select (public.admin_contact_reopen(%L) ->> 'status')$q$, tests.rid('c2'))), 'ERR:SM904', 'C6: an open one cannot be reopened');

-- D. a ticket for a business
select is(pg_temp.st('s_support', format($q$select public.admin_contact_to_ticket(%L, %L)::text$q$, tests.rid('c1'), gen_random_uuid())), 'ERR:23503', 'D1: the business must exist');
select is(pg_temp.st('s_support', format($q$select (public.admin_contact_to_ticket(%L, %L) -> 'ticket' ->> 'channel')$q$, tests.rid('c1'), tests.tid('a'))), 'email', 'D2: a ticket is made');
select ok((select ticket_id is not null from privacy.contact_requests where id = tests.rid('c1')), 'D3: the message points at it');
select is(pg_temp.st('s_support', format($q$select public.admin_contact_to_ticket(%L, %L)::text$q$, tests.rid('c1'), tests.tid('a'))), 'ERR:SM904', 'D4: only one');
select is((select count(*) from admin.ticket_messages m join privacy.contact_requests c on c.ticket_id = m.ticket_id where c.id = tests.rid('c1') and (m.body like '%sarees%' or m.body like '%Asha%')), 0::bigint, 'D5: the visitor''s words and name are NOT copied into the ticket');
select is((select subject from admin.support_tickets t join privacy.contact_requests c on c.ticket_id = t.id where c.id = tests.rid('c1')), 'Website message TQ-0000000A', 'D6: the ticket names the reference only');

-- E. early access
select is(pg_temp.st('s_support', $q$select (public.admin_early_access_inbox('all', 1) -> 'next_cursor') is not null$q$), 'true', 'E0: a page of one has a next marker');
select is(pg_temp.st('s_support', $q$select (public.admin_early_access_inbox('all', 50) -> 'counts')::text$q$), '{"new": 2, "closed": 0, "set_up": 0, "reached": 0}', 'E1: counts by status');
select is(pg_temp.st('s_support', $q$select (public.admin_early_access_inbox('all', 50))::text like '%@%'$q$), 'false', 'E2: the list has no e-mail address');
select is(pg_temp.st('s_support', $q$select (public.admin_early_access_inbox('all', 50))::text like '%+91%'$q$), 'false', 'E3: no phone number');
select is(pg_temp.st('s_support', format($q$select (public.admin_early_access_get(%L) -> 'request' ->> 'email')$q$, tests.rid('w1'))), 'w1@example.test', 'E4: the detail is the one place with the e-mail');
select is((select count(*) from admin.audit where action = 'read' and target_id = 'early_access:' || tests.rid('w1')::text), 1::bigint, 'E5: and it is audited');
select is(pg_temp.st('s_viewer', format($q$select public.admin_early_access_get(%L)::text$q$, tests.rid('w1'))), 'ERR:42501', 'E6: a viewer cannot');
select is(pg_temp.st('s_support', format($q$select public.admin_inbox_reply_start('early_access', %L, 'Welcome to Stack19', 'Hello')::text$q$, tests.rid('w2'))), 'ERR:SM908', 'E7: a phone-only entry: no e-mail');
create temp table started3 as select pg_temp.st('s_support', format($q$select public.admin_inbox_reply_start('early_access', %L, 'Welcome to Stack19', 'Hello Wala, welcome.')::text$q$, tests.rid('w1')))::jsonb as j;
select is(pg_temp.st('s_support', format($q$select (public.admin_inbox_reply_done(%L, true) ->> 'delivered')$q$, (select j ->> 'reply_id' from started3))), 'true', 'E8: sent');
select is((select staff_status from privacy.waitlist_entries where id = tests.rid('w1')), 'reached', 'E9: a sent reply moves new to reached');
select is(pg_temp.st('s_support', format($q$select public.admin_inbox_note('early_access', %L, 'asked for Telugu')::text$q$, tests.rid('w1'))), '{"ok": true}', 'E10: a note');
select is(pg_temp.st('s_support', format($q$select jsonb_array_length(public.admin_early_access_get(%L) -> 'notes')::text$q$, tests.rid('w1'))), '1', 'E11: on the item');

-- F. the thread goes with the entry
delete from privacy.waitlist_entries where id = tests.rid('w1');
select is((select count(*) from admin.inbox_items where waitlist_entry_id = tests.rid('w1')), 0::bigint, 'F1: deleting an entry removes its thread');
delete from privacy.contact_requests where id = tests.rid('c1');
select is((select count(*) from admin.inbox_items where contact_request_id = tests.rid('c1')), 0::bigint, 'F2: so does the 12-month purge of a contact message');

select * from finish();
rollback;
