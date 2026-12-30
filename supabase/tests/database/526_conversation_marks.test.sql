-- Chat mark (migration 20261231998892): one short string per chat that changes when what the chat SHOWS changes (also when only time changes what it shows). Invented data only.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid('channel'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'channel@staff.test', now(), jsonb_build_object('display_name', 'channel'), now(), now();
select app.operator_register_channel_agent('channel@staff.test');
update public.platform_flags set enabled = true where key = 'outbox_enabled';
insert into integrations.whatsapp_accounts (tenant_id, waba_id, phone_number_id, coexistence, token_ref, status, created_by)
values (tests.tid('a'), '100000000000009', '200000000000001', true, 'default', 'active', tests.uid('a_owner'));

create function pg_temp.pin(p_instant timestamptz) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant::text);
end $fn$;
create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal1'); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select encode(sha256(convert_to(p, 'UTF8')), 'hex') $$;
create function pg_temp.writes(p_from text, p_text text) returns text language sql as $$
  select pg_temp.q('channel', format($q$select public.wa_ingest_inbound('200000000000001', %L, %L, 'Person', 'text', %L, %L::timestamptz, %L, 1, false) ->> 'outcome'$q$,
                                     'w.' || p_from || extract(epoch from app.outbox_now())::text, p_from, p_text, app.outbox_now(), pg_temp.h(p_from))) $$;
create function pg_temp.lead(p_from text) returns uuid language sql as $$
  select l.id from public.leads l join public.contacts c on c.id = l.contact_id where l.tenant_id = tests.tid('a') and c.phone = '+' || p_from order by l.created_at limit 1 $$;
create function pg_temp.contact(p_from text) returns uuid language sql as $$ select contact_id from public.leads where id = pg_temp.lead(p_from) $$;
create function pg_temp.m(p_from text, p_user text default 'a_sales') returns text language sql as $$
  select pg_temp.q(p_user, format('select public.conversation_mark(%L, %L)', tests.tid('a'), pg_temp.lead(p_from))) $$;
create function pg_temp.photo_shown() returns text language plpgsql as $$
declare v text := pg_temp.q('a_sales', format('select public.conversation_customer_photos(%L, %L::uuid[])::text', tests.tid('a'), (select array_agg(enquiry_id) from workspace.customer_photos where workspace_id = tests.tid('a'))::text));
begin return case when v like 'ERR:%' then v else v::jsonb -> 0 ->> 'state' end; end $$;
create temp table seen (k text primary key, chat text, other text);
create function pg_temp.snap(p_k text) returns void language sql as $$
  insert into seen values (p_k, pg_temp.m('0011000001'), pg_temp.m('0011000002')) $$;
-- did the chat / the other chat move since the snapshot? 'chat,other' with y or n
create function pg_temp.moved(p_k text) returns text language sql as $$
  select (case when s.chat = pg_temp.m('0011000001') then 'n' else 'y' end) || ',' || (case when s.other = pg_temp.m('0011000002') then 'n' else 'y' end) from seen s where s.k = p_k $$;

select pg_temp.pin('2026-10-08 10:00:00+05:30');
select is(pg_temp.writes('0011000001', 'Do you have blue?') || pg_temp.writes('0011000002', 'Hello'), 'storedstored', 'setup: two customers write');

-- A. the answer
select is(pg_temp.m('0011000001') ~ '^[0-9a-f]{20}$', true, 'A1 the mark is 20 hex digits: no text, name or number');
select is(pg_temp.m('0011000001', u), pg_temp.m('0011000001'), 'A2 the same for every member who reads the chat: ' || u) from unnest(array['a_owner', 'a_admin']) u;
select is(pg_temp.m('0011000001') = pg_temp.m('0011000002'), false, 'A3 two chats have different marks');

-- B. nothing changed: the same marks
select pg_temp.snap('b');
select is(pg_temp.moved('b'), 'n,n', 'B1 asked again, nothing changed: the same marks');

-- C. every change of the chat moves its mark, never the other chat's
select pg_temp.snap('c1');
select pg_temp.pin('2026-10-08 10:01:00+05:30');
select pg_temp.writes('0011000001', 'And red?');
select is(pg_temp.moved('c1'), 'y,n', 'C1 a new message in');

select pg_temp.snap('c2');
insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, channel, body, language, category, status, reason, request_sha256, created_by, source, created_at)
select tests.rid('o1'), l.tenant_id, l.id, l.contact_id, 'whatsapp', 'Yes, we have blue.', 'en', 'info', 'needs_approval', 'category_other', md5('o1') || md5('o1'), tests.uid('a_owner'), 'assistant', app.outbox_now()
  from public.leads l where l.id = pg_temp.lead('0011000001');
select is(pg_temp.moved('c2'), 'y,n', 'C2 a reply waiting for approval is made');

select pg_temp.snap('c3');
update public.outbox_messages set body = 'Yes, we have blue and red.' where id = tests.rid('o1');
select is(pg_temp.moved('c3'), 'y,n', 'C3 the waiting reply is edited (in the same second)');

select pg_temp.snap('c3b');
update public.outbox_messages set status = 'queued', decided_by = tests.uid('a_owner'), decided_at = app.outbox_now() where id = tests.rid('o1');
select is(pg_temp.moved('c3b'), 'y,n', 'C3b it is approved');
select pg_temp.snap('c4');
update public.outbox_messages set status = 'sent', sent_at = app.outbox_now(), adapter = 'fake', adapter_message_id = 'x1' where id = tests.rid('o1');
select is(pg_temp.moved('c4'), 'y,n', 'C4 it is sent');

insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, channel, body, language, category, status, reason, request_sha256, created_by, source, created_at)
select tests.rid('o2'), l.tenant_id, l.id, l.contact_id, 'whatsapp', 'A second draft.', 'en', 'info', 'needs_approval', 'category_other', md5('o2') || md5('o2'), tests.uid('a_owner'), 'assistant', app.outbox_now()
  from public.leads l where l.id = pg_temp.lead('0011000001');
select pg_temp.snap('c4b');
update public.outbox_messages set status = 'blocked', decided_by = tests.uid('a_owner'), decided_at = app.outbox_now() where id = tests.rid('o2');
select is(pg_temp.moved('c4b'), 'y,n', 'C4b a waiting reply is declined');
select pg_temp.snap('c5');
insert into integrations.wa_message_status (message_id, tenant_id, wamid, status, sent_at, delivered_at) values (tests.rid('o1'), tests.tid('a'), 'wamid.o1', 'delivered', app.outbox_now(), app.outbox_now());
select is(pg_temp.moved('c5'), 'y,n', 'C5 delivered');
select pg_temp.snap('c6');
update integrations.wa_message_status set status = 'read', read_at = app.outbox_now() where message_id = tests.rid('o1');
select is(pg_temp.moved('c6'), 'y,n', 'C6 read by the customer');

select pg_temp.snap('c7');
select pg_temp.q('a_owner', format('select public.conversation_set_assistant(%L, %L, false)::text', tests.tid('a'), pg_temp.lead('0011000001')));
select is(pg_temp.moved('c7'), 'y,n', 'C7 the assistant is switched off for the chat');

select pg_temp.snap('c8');
select pg_temp.q('a_sales', format('select public.conversation_set_done(%L, %L, true)::text', tests.tid('a'), pg_temp.lead('0011000001')));
select is(pg_temp.moved('c8'), 'y,n', 'C8 marked done');

select pg_temp.snap('c9');
insert into workspace.customer_checks (tenant_id, contact_id, state) values (tests.tid('a'), pg_temp.contact('0011000001'), 'ask')
  on conflict (tenant_id, contact_id) do update set state = 'ask', answered_at = null, answered_by = null;
select is(pg_temp.moved('c9'), 'y,n', 'C9 "Is this a customer?" is asked');
select pg_temp.snap('c10');
update workspace.customer_checks set state = 'yes', answered_at = now(), answered_by = tests.uid('a_owner') where tenant_id = tests.tid('a') and contact_id = pg_temp.contact('0011000001');
select is(pg_temp.moved('c10'), 'y,n', 'C10 and answered');

select pg_temp.snap('c11');
insert into workspace.customer_chat_settings (tenant_id, contact_id, assistant_off, updated_by) values (tests.tid('a'), pg_temp.contact('0011000001'), true, tests.uid('a_owner'));
select is(pg_temp.moved('c11'), 'y,n', 'C11 the assistant is switched off for this customer');

select pg_temp.snap('c12');
update public.contacts set full_name = 'Person Renamed' where id = pg_temp.contact('0011000001');
select is(pg_temp.moved('c12'), 'y,n', 'C12 the customer''s name changes');

select pg_temp.snap('c13');
insert into integrations.wa_phone_messages (tenant_id, lead_id, contact_id, phone_hmac, wamid, kind, body, sent_at)
values (tests.tid('a'), pg_temp.lead('0011000001'), pg_temp.contact('0011000001'), pg_temp.h('0011000001'), 'wamid.ph1', 'text', 'Sent from the phone', app.outbox_now());
select is(pg_temp.moved('c13'), 'y,n', 'C13 a message written from the phone');
select pg_temp.snap('c14');
update integrations.wa_phone_messages set body = null, deleted_at = app.outbox_now() where wamid = 'wamid.ph1';
select is(pg_temp.moved('c14'), 'y,n', 'C14 and deleted there');

-- D. reading a chat does not move its own mark (nor another's)
select pg_temp.snap('d1');
select pg_temp.q('a_sales', format('select public.conversation_mark_read(%L, %L)::text', tests.tid('a'), pg_temp.lead(f))) from unnest(array['0011000001', '0011000002']) f;
select is(pg_temp.moved('d1'), 'n,n', 'D1 both chats are read: neither mark moves');

-- G. what time changes in what the chat SHOWS: a customer photo still waiting after 5 minutes is shown as gone
select pg_temp.pin('2026-10-08 10:10:00+05:30');
insert into workspace.customer_photos (enquiry_id, workspace_id, state, media_id, noted_at)
select e.id, e.tenant_id, 'waiting', '1234567', app.outbox_now() from public.enquiries e where e.lead_id = pg_temp.lead('0011000001') order by e.received_at desc limit 1;
select is(pg_temp.photo_shown(), 'waiting', 'setup: the photo is shown as waiting');
select pg_temp.snap('g1');
select pg_temp.pin('2026-10-08 10:13:00+05:30');
select is(pg_temp.moved('g1'), 'n,n', 'G1 3 minutes later it is still waiting: the same mark');
select pg_temp.snap('g2');
select pg_temp.pin('2026-10-08 10:16:00+05:30');
select is(pg_temp.photo_shown(), 'gone', 'setup: after 5 minutes it is shown as gone');
select is(pg_temp.moved('g2'), 'y,n', 'G2 so the mark moves, with nothing stored changed');

-- H. an Instagram reply still sending after 2 minutes is shown as unknown
select pg_temp.pin('2026-10-08 10:20:00+05:30');
insert into integrations.instagram_replies (tenant_id, lead_id, contact_id, body, source, status, created_by)
values (tests.tid('a'), pg_temp.lead('0011000001'), pg_temp.contact('0011000001'), 'Reply on Instagram', 'owner', 'sending', tests.uid('a_owner'));
select pg_temp.snap('h1');
select pg_temp.pin('2026-10-08 10:21:00+05:30');
select is(pg_temp.moved('h1'), 'n,n', 'H1 one minute later it is still sending: the same mark');
select pg_temp.snap('h2');
select pg_temp.pin('2026-10-08 10:23:00+05:30');
select is((select x ->> 'status' from jsonb_array_elements(pg_temp.q('a_sales', format('select public.conversation_thread(%L, %L)::text', tests.tid('a'), pg_temp.lead('0011000001')))::jsonb -> 'items') x where x ->> 'channel' = 'instagram'),
          'unknown', 'setup: after 2 minutes the chat shows it as unknown');
select is(pg_temp.moved('h2'), 'y,n', 'H2 so the mark moves');
select pg_temp.snap('h3');
update integrations.instagram_replies set status = 'failed', failure = 'window_closed' where tenant_id = tests.tid('a') and lead_id = pg_temp.lead('0011000001');
select is(pg_temp.moved('h3'), 'y,n', 'H3 and when it failed');

-- I. a lead touch that moves the window's end
select pg_temp.pin('2026-10-08 10:30:00+05:30');
select pg_temp.snap('i1');
insert into public.lead_touches (id, tenant_id, lead_id, contact_id, direction, channel, occurred_at) values (tests.rid('t1'), tests.tid('a'), pg_temp.lead('0011000001'), pg_temp.contact('0011000001'), 'in', 'whatsapp', timestamptz '2026-10-08 10:25:00+05:30');
select is(pg_temp.q('a_sales', format('select public.conversation_thread(%L, %L) ->> ''window_expires_at''', tests.tid('a'), pg_temp.lead('0011000001')))::timestamptz, timestamptz '2026-10-09 10:25:00+05:30', 'setup: the touch moves the window''s end');
select is(pg_temp.moved('i1'), 'y,n', 'I1 so the mark moves');

-- J. a message written from the phone to this customer's number, with no chat, matched only by the number key
insert into suppression.contact_keys (tenant_id, contact_id, phone_hmac, key_version) values (tests.tid('a'), pg_temp.contact('0011000001'), repeat('a', 64), 1)
  on conflict (tenant_id, contact_id) do update set phone_hmac = excluded.phone_hmac;
select pg_temp.snap('j1');
insert into integrations.wa_phone_messages (tenant_id, phone_hmac, wamid, kind, sent_at) values (tests.tid('a'), repeat('a', 64), 'wamid.key1', 'text', app.outbox_now());
select is(pg_temp.moved('j1'), 'y,n', 'J1 a phone message matched by the number key moves the mark');
select pg_temp.snap('j2');
insert into integrations.wa_phone_messages (tenant_id, phone_hmac, wamid, kind, sent_at) values (tests.tid('a'), repeat('b', 64), 'wamid.key2', 'text', app.outbox_now());
select is(pg_temp.moved('j2'), 'n,n', 'J2 one to another number does not');

-- E. the 24 hour window
select pg_temp.pin('2026-10-09 09:58:00+05:30');
select pg_temp.snap('e1');
select pg_temp.pin('2026-10-09 10:30:00+05:30');
select is(pg_temp.moved('e1'), 'y,y', 'E1 the windows close (24 hours after the last messages): both marks move');
select pg_temp.snap('e2');
select pg_temp.pin('2026-10-09 11:30:00+05:30');
select is(pg_temp.moved('e2'), 'n,n', 'E2 later, nothing else: the same marks');

-- F. the same rights as the chat itself
select is(pg_temp.m('0011000001', u), pg_temp.q(u, format('select public.conversation_thread(%L, %L)::text', tests.tid('a'), pg_temp.lead('0011000001'))), 'F1 refused as the chat is: ' || u)
  from unnest(array['a_viewer', 'b_owner', 'b_admin', 'b_sales']) u;
select is(pg_temp.m('0011000001', 'a_viewer') like 'ERR:%', true, 'F2 and it is a refusal');
select is(pg_temp.q('a_sales', format('select public.conversation_mark(%L, %L)', tests.tid('a'), tests.rid('nobody'))),
          pg_temp.q('a_sales', format('select public.conversation_thread(%L, %L)::text', tests.tid('a'), tests.rid('nobody'))), 'F5 an unknown chat: the same answer as the chat');
select is(pg_temp.q('a_sales', format('select public.conversation_mark(%L, %L)', tests.tid('b'), pg_temp.lead('0011000001'))) like 'ERR:%', true, 'F6 a chat asked under another business: refused');
select is((select count(*) from pg_proc p where p.proname = 'conversation_list_mark'), 0::bigint, 'F8 there is no list mark');
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname in ('conversation_mark')
            and p.prosecdef and p.proconfig @> array['search_path=""'] and p.provolatile = 's' and not has_function_privilege('anon', p.oid, 'execute') and has_function_privilege('authenticated', p.oid, 'execute')), 1::bigint,
          'F7 it is: SECURITY DEFINER, empty search_path, read-only (stable), not for anon');

select * from finish();
rollback;
