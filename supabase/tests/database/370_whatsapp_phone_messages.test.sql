-- WhatsApp coexistence (migration 20261231997970): what the shop sends from its phone is kept and shown, the assistant keeps quiet around it, a stranger's number leaves only a hash, erasure removes the words, and Meta's account events switch the number off and on.
begin;
select no_plan();
select tests.seed_two_tenants();
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid('channel'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'channel@staff.test', now(), jsonb_build_object('display_name', 'channel'), now(), now();
select app.operator_register_channel_agent('channel@staff.test');

create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.js(p_json text, p_path text) returns text language sql as $$ select (p_json::jsonb) #>> string_to_array(p_path, '.') $$;
create function pg_temp.hmac(p_to text) returns text language sql immutable as $$ select encode(sha256(convert_to(p_to, 'UTF8')), 'hex') $$;
create function pg_temp.phone(p_user text, p_wamid text, p_to text, p_kind text, p_text text, p_original text default null) returns text language sql as $$
  select pg_temp.q(p_user, format($q$select public.wa_ingest_phone_message('200000000000001', %L, %L, %L, %L, now(), %L, %L)::text$q$, p_wamid, p_to, p_kind, p_text, case when p_original is null then pg_temp.hmac(p_to) end, p_original))
$$;
create function pg_temp.account(p_user text, p_event text) returns text language sql as $$
  select pg_temp.q(p_user, format($q$select public.wa_ingest_account_event('100000000000009', %L)::text$q$, p_event))
$$;

insert into integrations.whatsapp_accounts (tenant_id, waba_id, phone_number_id, coexistence, token_ref, status, created_by)
values (tests.tid('a'), '100000000000009', '200000000000001', true, 'default', 'active', tests.uid('a_owner'));

-- A. the catalog
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname in ('wa_ingest_phone_message', 'wa_ingest_account_event') and p.prosecdef
  and p.proconfig @> array['search_path=""'] and not has_function_privilege('anon', p.oid, 'execute')), 2::bigint, 'A1 two security-definer functions, not for anon');
select ok(not has_table_privilege('authenticated', 'integrations.wa_phone_messages', 'select'), 'A2 no client reads the table');
select ok(position('wa_person_on_phone' in pg_get_functiondef('public.scheduler_auto_reply_pending(integer)'::regprocedure)) > 0
  and position('wa_person_on_phone' in pg_get_functiondef('public.scheduler_auto_reply_submit(uuid,text,text,text,boolean)'::regprocedure)) > 0
  and position('wa_person_on_phone' in pg_get_functiondef('public.scheduler_away_reply_pending(integer)'::regprocedure)) > 0
  and position('wa_person_on_phone' in pg_get_functiondef('public.scheduler_away_reply_submit(uuid,text,text)'::regprocedure)) > 0
  and position('wa_person_on_phone' in pg_get_functiondef('public.scheduler_send_on_request_submit(uuid,text,text,text,text,uuid[])'::regprocedure)) > 0, 'A3 every automatic reply looks at the phone');
select ok(position('wa_phone_messages' in pg_get_functiondef('public.nav_counts(uuid)'::regprocedure)) > 0, 'A4 the sidebar count knows what was answered on the phone');

-- B. a customer with a conversation
select is(pg_temp.js(pg_temp.q('channel', $q$select public.wa_ingest_inbound('200000000000001', 'wamid.in1', '0099887766', 'Test', 'text', 'Are you open?', now() - interval '1 minute', '$q$ || pg_temp.hmac('0099887766') || $q$', 1, false)::text$q$), 'outcome'), 'stored', 'B1 the customer writes');
create temp table lead as select e.lead_id from public.enquiries e where e.tenant_id = tests.tid('a') and e.channel = 'whatsapp' order by e.received_at desc limit 1;
select is(app.wa_person_on_phone(tests.tid('a'), (select lead_id from lead), now() - interval '4 hours'), false, 'B2 nobody has written from the phone');
select is(pg_temp.phone('a_owner', 'wamid.x', '0099887766', 'text', 'x'), 'ERR:42501', 'B3 only the channel account may hand one over');
select is(pg_temp.js(pg_temp.phone('channel', 'wamid.e1', '0099887766', 'text', 'Yes, until 8'), 'outcome'), 'stored', 'B4 the shop answers from the phone');
select is(pg_temp.js(pg_temp.phone('channel', 'wamid.e1', '0099887766', 'text', 'Yes, until 8'), 'outcome'), 'duplicate', 'B5 once');
select is(app.wa_person_on_phone(tests.tid('a'), (select lead_id from lead), now() - interval '4 hours'), true, 'B6 so a person is in this conversation');
select is(app.wa_person_on_phone(tests.tid('b'), (select lead_id from lead), now() - interval '4 hours'), false, 'B7 not another workspace''s');

create temp table th as select pg_temp.q('a_owner', format($q$select public.conversation_thread(%L, %L)::text$q$, tests.tid('a'), (select lead_id from lead))) as j;
select is((select count(*)::int from jsonb_array_elements((select j::jsonb -> 'items' from th)) x where x ->> 'source' = 'phone' and x ->> 'direction' = 'out' and x ->> 'text' = 'Yes, until 8'), 1, 'B8 the chat shows it as the shop''s');
select is(pg_temp.q('a_owner', format($q$select x ->> 'preview' from jsonb_array_elements(public.conversation_list(%L)) x limit 1$q$, tests.tid('a'))), 'Yes, until 8', 'B9 and the list shows it last');
select is(pg_temp.q('a_owner', format($q$select x ->> 'unread' from jsonb_array_elements(public.conversation_list(%L)) x limit 1$q$, tests.tid('a'))), 'false', 'B10 what was answered on the phone is read');

-- C. changed and taken back on the phone
select is(pg_temp.js(pg_temp.phone('channel', 'wamid.e2', null, 'edit', 'Yes, until 9', 'wamid.e1'), 'outcome'), 'updated', 'C1 an edit');
select is((select body from integrations.wa_phone_messages where wamid = 'wamid.e1'), 'Yes, until 9', 'C2 changes the words');
select is(pg_temp.js(pg_temp.phone('channel', 'wamid.e3', null, 'revoke', null, 'wamid.e1'), 'outcome'), 'updated', 'C3 a take-back');
select ok((select body is null and deleted_at is not null from integrations.wa_phone_messages where wamid = 'wamid.e1'), 'C4 removes them');
select is(pg_temp.js(pg_temp.phone('channel', 'wamid.e4', null, 'revoke', null, 'wamid.unknown'), 'outcome'), 'unknown_message', 'C5 of a message we never had');

-- D. a number with no conversation: a hash and a time, nothing else
select is(pg_temp.js(pg_temp.phone('channel', 'wamid.s1', '0011223344', 'text', 'private words'), 'outcome'), 'noted', 'D1 noted');
select ok((select lead_id is null and contact_id is null and body is null from integrations.wa_phone_messages where wamid = 'wamid.s1'), 'D2 no words, no person');
select is((select count(*)::int from public.contacts c where c.tenant_id = tests.tid('a') and c.phone = '+0011223344'), 0, 'D3 and no contact is made');

-- D4. a lead nobody ever wrote to or from: no words
insert into public.companies (id, tenant_id, name) values (tests.rid('imp_co'), tests.tid('a'), 'Imported');
insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid('imp_c'), tests.tid('a'), tests.rid('imp_co'), 'Imported Person', '+0055667788');
insert into public.leads (id, tenant_id, company_id, contact_id, source) values (tests.rid('imp_l'), tests.tid('a'), tests.rid('imp_co'), tests.rid('imp_c'), 'whatsapp');
select is(pg_temp.js(pg_temp.phone('channel', 'wamid.i1', '0055667788', 'text', 'hello there'), 'outcome'), 'noted', 'D4 only noted');
select ok((select lead_id is null and body is null and contact_id = tests.rid('imp_c') from integrations.wa_phone_messages where wamid = 'wamid.i1'), 'D5 no words kept');
select is(pg_temp.js(pg_temp.q('channel', format($q$select public.wa_ingest_phone_message('200000000000001', 'wamid.o1', '0099887766', 'text', 'x', now(), %L, null, '999999999999999')::text$q$, pg_temp.hmac('0099887766'))), 'outcome'), 'unknown_account', 'D6 an account that signed for itself cannot name another''s number');

-- E. erasure (marked the way a real erasure marks it: the guard allows it only inside one)
create temp table erased as select l.contact_id as id from public.leads l, lead where l.id = lead.lead_id;
insert into public.erasure_requests (id, tenant_id, scope, status, requested_by, execute_after) values (tests.rid('wa_erase'), tests.tid('a'), 'tenant', 'executing', tests.uid('a_owner'), now());
select set_config('app.erasure_request', tests.rid('wa_erase')::text, true);
update public.contacts set erased_at = now() where tenant_id = tests.tid('a') and id = (select id from erased);
select set_config('app.erasure_request', '', true);
select is((select count(*)::int from integrations.wa_phone_messages p, lead where p.lead_id = lead.lead_id), 0, 'E1 the words go with the contact');

-- F. Meta switches the number off and on
select is(pg_temp.account('a_owner', 'ACCOUNT_OFFBOARDED'), 'ERR:42501', 'F1 only the channel account');
select is(pg_temp.js(pg_temp.account('channel', 'ACCOUNT_OFFBOARDED'), 'outcome'), 'applied', 'F2 the phone was changed');
select is((select status || '|' || disconnect_reason from integrations.whatsapp_accounts where tenant_id = tests.tid('a')), 'disabled|offboarded', 'F3 off, and why');
select is(pg_temp.js(pg_temp.phone('channel', 'wamid.e5', '0099887766', 'text', 'x'), 'outcome'), 'unknown_account', 'F4 nothing is stored while off');
select is(pg_temp.js(pg_temp.account('channel', 'ACCOUNT_RECONNECTED'), 'outcome'), 'applied', 'F5 it came back');
select is((select status || '|' || coalesce(disconnect_reason, '-') from integrations.whatsapp_accounts where tenant_id = tests.tid('a')), 'active|-', 'F6 on again');
update integrations.whatsapp_accounts set status = 'disabled' where tenant_id = tests.tid('a');
select is(pg_temp.js(pg_temp.account('channel', 'ACCOUNT_RECONNECTED'), 'outcome'), 'nothing_to_do', 'F7 what an Owner switched off stays off');
update integrations.whatsapp_accounts set status = 'active' where tenant_id = tests.tid('a');
select is(pg_temp.js(pg_temp.account('channel', 'PARTNER_REMOVED'), 'outcome'), 'applied', 'F8 the shop disconnected in the app');
select is(pg_temp.js(pg_temp.account('channel', 'ACCOUNT_RECONNECTED'), 'outcome'), 'nothing_to_do', 'F9 and that is not undone by a reconnect');

-- G. the hash-only rows are removed every day, and with the workspace
update integrations.whatsapp_accounts set status = 'active', disconnect_reason = null where tenant_id = tests.tid('a');   -- F8 left the shop disconnected
select is(pg_temp.js(pg_temp.phone('channel', 'wamid.old1', '0011223399', 'text', 'x'), 'outcome'), 'noted', 'G1 a number with no conversation is noted');
update integrations.wa_phone_messages set created_at = now() - interval '3 days' where wamid = 'wamid.old1';
select is(app.wa_phone_purge(), 1, 'G2 and goes after two days, without waiting for the next echo');
select ok(position('wa_phone_purge' in pg_get_functiondef('public.privacy_worker_purge_logs()'::regprocedure)) > 0, 'G3 the daily privacy purge does it');
select is(pg_temp.js(pg_temp.phone('channel', 'wamid.keep1', '0011223388', 'text', 'x'), 'outcome'), 'noted', 'G4 another one, fresh');
insert into public.erasure_requests (id, tenant_id, scope, status, requested_by, execute_after) values (tests.rid('wa_erase_ws'), tests.tid('a'), 'tenant', 'executing', tests.uid('a_owner'), now());
update public.erasure_requests set status = 'executed', executed_by = tests.uid('a_owner'), executed_at = now() where id = tests.rid('wa_erase_ws');
select is((select count(*)::int from integrations.wa_phone_messages where tenant_id = tests.tid('a')), 0, 'G5 erasing the workspace removes every phone message of it, hash-only rows too');
select * from finish();
rollback;
