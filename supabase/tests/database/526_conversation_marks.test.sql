-- Chat marks (migration 20261231998892): one short string per chat and one for the chat list that change exactly when what the chat or the list shows changes. Invented data only.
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
create function pg_temp.lm(p_user text default 'a_sales', p_tenant text default 'a') returns text language sql as $$
  select pg_temp.q(p_user, format('select public.conversation_list_mark(%L)', tests.tid(p_tenant))) $$;
create temp table seen (k text primary key, chat text, list text, other text);
create function pg_temp.snap(p_k text) returns void language sql as $$
  insert into seen values (p_k, pg_temp.m('0011000001'), pg_temp.lm(), pg_temp.m('0011000002')) $$;
-- did the chat / the list / the other chat move since the snapshot? 'chat,list,other' with y or n
create function pg_temp.moved(p_k text) returns text language sql as $$
  select (case when s.chat = pg_temp.m('0011000001') then 'n' else 'y' end) || ',' || (case when s.list = pg_temp.lm() then 'n' else 'y' end) || ',' ||
         (case when s.other = pg_temp.m('0011000002') then 'n' else 'y' end) from seen s where s.k = p_k $$;

select pg_temp.pin('2026-10-08 10:00:00+05:30');
select is(pg_temp.writes('0011000001', 'Do you have blue?') || pg_temp.writes('0011000002', 'Hello'), 'storedstored', 'setup: two customers write');

-- A. the answer
select is(pg_temp.m('0011000001') ~ '^[0-9a-f]{20}$' and pg_temp.lm() ~ '^[0-9a-f]{20}$', true, 'A1 both marks are 20 hex digits: no text, name or number');
select is(pg_temp.m('0011000001', u), pg_temp.m('0011000001'), 'A2 the same for every member who reads the chat: ' || u) from unnest(array['a_owner', 'a_admin']) u;
select is(pg_temp.m('0011000001') = pg_temp.m('0011000002'), false, 'A3 two chats have different marks');

-- B. nothing changed: the same marks
select pg_temp.snap('b');
select is(pg_temp.moved('b'), 'n,n,n', 'B1 asked again, nothing changed: the same marks');

-- C. every change of the chat moves its mark and the list's, never the other chat's
select pg_temp.snap('c1');
select pg_temp.pin('2026-10-08 10:01:00+05:30');
select pg_temp.writes('0011000001', 'And red?');
select is(pg_temp.moved('c1'), 'y,y,n', 'C1 a new message in');

select pg_temp.snap('c2');
insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, channel, body, language, category, status, reason, request_sha256, created_by, source, created_at)
select tests.rid('o1'), l.tenant_id, l.id, l.contact_id, 'whatsapp', 'Yes, we have blue.', 'en', 'info', 'needs_approval', 'category_other', md5('o1') || md5('o1'), tests.uid('a_owner'), 'assistant', app.outbox_now()
  from public.leads l where l.id = pg_temp.lead('0011000001');
select is(pg_temp.moved('c2'), 'y,y,n', 'C2 a reply waiting for approval is made');

select pg_temp.snap('c3');
update public.outbox_messages set body = 'Yes, we have blue and red.' where id = tests.rid('o1');
select is(pg_temp.moved('c3'), 'y,y,n', 'C3 the waiting reply is edited (in the same second)');

select pg_temp.snap('c3b');
update public.outbox_messages set status = 'queued', decided_by = tests.uid('a_owner'), decided_at = app.outbox_now() where id = tests.rid('o1');
select is(pg_temp.moved('c3b'), 'y,y,n', 'C3b it is approved');
select pg_temp.snap('c4');
update public.outbox_messages set status = 'sent', sent_at = app.outbox_now(), adapter = 'fake', adapter_message_id = 'x1' where id = tests.rid('o1');
select is(pg_temp.moved('c4'), 'y,y,n', 'C4 it is sent');

insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, channel, body, language, category, status, reason, request_sha256, created_by, source, created_at)
select tests.rid('o2'), l.tenant_id, l.id, l.contact_id, 'whatsapp', 'A second draft.', 'en', 'info', 'needs_approval', 'category_other', md5('o2') || md5('o2'), tests.uid('a_owner'), 'assistant', app.outbox_now()
  from public.leads l where l.id = pg_temp.lead('0011000001');
select pg_temp.snap('c4b');
update public.outbox_messages set status = 'blocked', decided_by = tests.uid('a_owner'), decided_at = app.outbox_now() where id = tests.rid('o2');
select is(pg_temp.moved('c4b'), 'y,y,n', 'C4b a waiting reply is declined');
select pg_temp.snap('c5');
insert into integrations.wa_message_status (message_id, tenant_id, wamid, status, sent_at, delivered_at) values (tests.rid('o1'), tests.tid('a'), 'wamid.o1', 'delivered', app.outbox_now(), app.outbox_now());
select is(substr(pg_temp.moved('c5'), 1, 1) || substr(pg_temp.moved('c5'), 5, 1), 'yn', 'C5 delivered: the chat moves (the list shows no ticks)');
select pg_temp.snap('c6');
update integrations.wa_message_status set status = 'read', read_at = app.outbox_now() where message_id = tests.rid('o1');
select is(substr(pg_temp.moved('c6'), 1, 1) || substr(pg_temp.moved('c6'), 5, 1), 'yn', 'C6 read by the customer');

select pg_temp.snap('c7');
select pg_temp.q('a_owner', format('select public.conversation_set_assistant(%L, %L, false)::text', tests.tid('a'), pg_temp.lead('0011000001')));
select is(pg_temp.moved('c7'), 'y,y,n', 'C7 the assistant is switched off for the chat');

select pg_temp.snap('c8');
select pg_temp.q('a_sales', format('select public.conversation_set_done(%L, %L, true)::text', tests.tid('a'), pg_temp.lead('0011000001')));
select is(pg_temp.moved('c8'), 'y,y,n', 'C8 marked done');

select pg_temp.snap('c9');
insert into workspace.customer_checks (tenant_id, contact_id, state) values (tests.tid('a'), pg_temp.contact('0011000001'), 'ask')
  on conflict (tenant_id, contact_id) do update set state = 'ask', answered_at = null, answered_by = null;
select is(pg_temp.moved('c9'), 'y,y,n', 'C9 "Is this a customer?" is asked');
select pg_temp.snap('c10');
update workspace.customer_checks set state = 'yes', answered_at = now(), answered_by = tests.uid('a_owner') where tenant_id = tests.tid('a') and contact_id = pg_temp.contact('0011000001');
select is(pg_temp.moved('c10'), 'y,y,n', 'C10 and answered');

select pg_temp.snap('c11');
insert into workspace.customer_chat_settings (tenant_id, contact_id, assistant_off, updated_by) values (tests.tid('a'), pg_temp.contact('0011000001'), true, tests.uid('a_owner'));
select is(pg_temp.moved('c11'), 'y,y,n', 'C11 the assistant is switched off for this customer');

select pg_temp.snap('c12');
update public.contacts set full_name = 'Person Renamed' where id = pg_temp.contact('0011000001');
select is(pg_temp.moved('c12'), 'y,y,n', 'C12 the customer''s name changes');

select pg_temp.snap('c13');
insert into integrations.wa_phone_messages (tenant_id, lead_id, contact_id, phone_hmac, wamid, kind, body, sent_at)
values (tests.tid('a'), pg_temp.lead('0011000001'), pg_temp.contact('0011000001'), pg_temp.h('0011000001'), 'wamid.ph1', 'text', 'Sent from the phone', app.outbox_now());
select is(pg_temp.moved('c13'), 'y,y,n', 'C13 a message written from the phone');
select pg_temp.snap('c14');
update integrations.wa_phone_messages set body = null, deleted_at = app.outbox_now() where wamid = 'wamid.ph1';
select is(pg_temp.moved('c14'), 'y,y,n', 'C14 and deleted there');

select pg_temp.snap('c15');
insert into integrations.instagram_replies (tenant_id, lead_id, contact_id, body, source, status, created_by)
values (tests.tid('a'), pg_temp.lead('0011000001'), pg_temp.contact('0011000001'), 'Reply on Instagram', 'owner', 'sending', tests.uid('a_owner'));
select is(pg_temp.moved('c15'), 'y,y,n', 'C15 an Instagram reply');
select pg_temp.snap('c16');
update integrations.instagram_replies set status = 'failed', failure = 'window_closed' where tenant_id = tests.tid('a') and lead_id = pg_temp.lead('0011000001');
select is(pg_temp.moved('c16'), 'y,y,n', 'C16 and it failed');

-- D. reading the chat moves the list (unread) but not the open chat itself
select pg_temp.snap('d1');
select pg_temp.q('a_sales', format('select public.conversation_mark_read(%L, %L)::text', tests.tid('a'), pg_temp.lead('0011000002')));
select is(pg_temp.moved('d1'), 'n,y,n', 'D1 the other chat is read: only the list moves');

-- E. the 24 hour window
select pg_temp.pin('2026-10-09 09:59:00+05:30');
select pg_temp.snap('e1');
select pg_temp.pin('2026-10-09 10:02:00+05:30');
select is(pg_temp.moved('e1'), 'y,y,y', 'E1 the windows close (24 hours after the last messages): every mark moves');
select pg_temp.snap('e2');
select pg_temp.pin('2026-10-09 10:30:00+05:30');
select is(pg_temp.moved('e2'), 'n,n,n', 'E2 later, nothing else: the same marks');

-- F. the same rights as the chat itself
select is(pg_temp.m('0011000001', u), pg_temp.q(u, format('select public.conversation_thread(%L, %L)::text', tests.tid('a'), pg_temp.lead('0011000001'))), 'F1 refused as the chat is: ' || u)
  from unnest(array['a_viewer', 'b_owner', 'b_admin', 'b_sales']) u;
select is(pg_temp.m('0011000001', 'a_viewer') like 'ERR:%', true, 'F2 and it is a refusal');
select is(pg_temp.lm(u), pg_temp.q(u, format('select public.conversation_list(%L)::text', tests.tid('a'))), 'F3 the list mark is refused as the list is: ' || u) from unnest(array['a_viewer', 'b_owner']) u;
select is(pg_temp.lm('a_viewer') like 'ERR:%', true, 'F4 and it is a refusal');
select is(pg_temp.q('a_sales', format('select public.conversation_mark(%L, %L)', tests.tid('a'), tests.rid('nobody'))),
          pg_temp.q('a_sales', format('select public.conversation_thread(%L, %L)::text', tests.tid('a'), tests.rid('nobody'))), 'F5 an unknown chat: the same answer as the chat');
select is(pg_temp.q('a_sales', format('select public.conversation_mark(%L, %L)', tests.tid('b'), pg_temp.lead('0011000001'))) like 'ERR:%', true, 'F6 a chat asked under another business: refused');
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname in ('conversation_mark', 'conversation_list_mark')
            and p.prosecdef and p.proconfig @> array['search_path=""'] and p.provolatile = 's' and not has_function_privilege('anon', p.oid, 'execute') and has_function_privilege('authenticated', p.oid, 'execute')), 2::bigint,
          'F7 both: SECURITY DEFINER, empty search_path, read-only (stable), not for anon');

select * from finish();
rollback;
