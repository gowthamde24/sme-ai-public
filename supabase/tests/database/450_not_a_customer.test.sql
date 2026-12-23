-- "Not a customer" and "Is this a customer?" (migration 20261231998730).
begin;
select no_plan();
select tests.seed_two_tenants();
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid('channel'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'channel@staff.test', now(), jsonb_build_object('display_name', 'channel'), now(), now();
select app.operator_register_channel_agent('channel@staff.test');

create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.js(p text, k text) returns text language sql as $$ select case when p like 'ERR:%' then p else (p::jsonb) ->> k end $$;
create function pg_temp.hmac(p_to text) returns text language sql immutable as $$ select encode(sha256(convert_to(p_to, 'UTF8')), 'hex') $$;
create function pg_temp.msg(p_wamid text, p_from text, p_optout boolean default false) returns text language sql as $$
  select pg_temp.q('channel', format($q$select public.wa_ingest_inbound('200000000000001', %L, %L, 'Person', 'text', 'Hello', now(), %L, 1, %L) ->> 'outcome'$q$, p_wamid, p_from, pg_temp.hmac(p_from), p_optout))
$$;
create function pg_temp.phone(p_wamid text, p_to text) returns text language sql as $$
  select pg_temp.q('channel', format($q$select public.wa_ingest_phone_message('200000000000001', %L, %L, 'text', 'Private words', now(), %L) ->> 'outcome'$q$, p_wamid, p_to, pg_temp.hmac(p_to)))
$$;
create function pg_temp.lead_of(p_from text) returns uuid language sql as $$
  select l.id from public.leads l join public.contacts c on c.id = l.contact_id where l.tenant_id = tests.tid('a') and c.phone = '+' || p_from order by l.created_at limit 1
$$;
create function pg_temp.contact_of(p_from text) returns uuid language sql as $$
  select c.id from public.contacts c where c.tenant_id = tests.tid('a') and c.phone = '+' || p_from order by c.created_at limit 1
$$;
create function pg_temp.nac(p_user text, p_from text, p_req text) returns text language sql as $$
  select pg_temp.q(p_user, format($q$select public.not_a_customer(%L, %L, %L)::text$q$, tests.tid('a'), pg_temp.lead_of(p_from), tests.rid(p_req)))
$$;
create function pg_temp.ign_id(p_from text) returns uuid language sql as $$
  select i.id from workspace.ignored_numbers i where i.tenant_id = tests.tid('a') and i.phone_hmac = pg_temp.hmac(p_from)
$$;

insert into integrations.whatsapp_accounts (tenant_id, waba_id, phone_number_id, coexistence, token_ref, status, created_by)
values (tests.tid('a'), '100000000000009', '200000000000001', true, 'default', 'active', tests.uid('a_owner'));

-- A. the number's use: not answered yet, so a new chat is asked about
select is(pg_temp.q('a_owner', format($q$select public.whatsapp_account_get(%L) ->> 'number_use'$q$, tests.tid('a'))), null, 'A1 not answered yet');
select is(pg_temp.msg('w.a1', '0011000001'), 'stored', 'setup: a new person writes');
select is((select state from workspace.customer_checks where contact_id = pg_temp.contact_of('0011000001')), 'ask', 'A2 the new chat is asked about');
select is(pg_temp.q('a_sales', format($q$select public.conversation_thread(%L, %L) ->> 'customer_check'$q$, tests.tid('a'), pg_temp.lead_of('0011000001'))), 'ask', 'A3 the chat shows the question');
select is(pg_temp.q('a_sales', format($q$select x ->> 'customer_check' from jsonb_array_elements(public.conversation_list(%L)) x where x ->> 'lead_id' = %L$q$, tests.tid('a'), pg_temp.lead_of('0011000001'))), 'ask', 'A4 and the list');
select is(app.contact_unconfirmed(tests.tid('a'), pg_temp.lead_of('0011000001')), true, 'A5 the person is unconfirmed');
select is(app.outreach_skip((select c from public.contacts c where c.id = pg_temp.contact_of('0011000001')), 'whatsapp'), 'not_confirmed', 'A6 the follow-up rules skip them');
select ok(position('app.contact_unconfirmed' in pg_get_functiondef('public.scheduler_auto_reply_pending(integer)'::regprocedure)) > 0
      and position('app.contact_unconfirmed' in pg_get_functiondef('public.scheduler_away_reply_pending(integer)'::regprocedure)) > 0
      and position('app.contact_unconfirmed' in pg_get_functiondef('public.scheduler_auto_reply_submit(uuid,text,text,text,boolean)'::regprocedure)) > 0
      and position('app.contact_unconfirmed' in pg_get_functiondef('public.scheduler_away_reply_submit(uuid,text,text)'::regprocedure)) > 0
      and position('app.contact_unconfirmed' in pg_get_functiondef('public.scheduler_send_on_request_submit(uuid,text,text,text,text,uuid[])'::regprocedure)) > 0,
      'A7 the automatic reply, the away reply and a queued "send when they write" all wait for the answer');

-- B. "Yes"
select is(pg_temp.q('a_viewer', format($q$select public.customer_check_yes(%L, %L)::text$q$, tests.tid('a'), pg_temp.lead_of('0011000001'))) like 'ERR:%', true, 'B1 a Viewer cannot answer');
select is(pg_temp.js(pg_temp.q('a_sales', format($q$select public.customer_check_yes(%L, %L)::text$q$, tests.tid('a'), pg_temp.lead_of('0011000001'))), 'customer_check'), 'yes', 'B2 Sales answers Yes');
select is(app.contact_unconfirmed(tests.tid('a'), pg_temp.lead_of('0011000001')), false, 'B3 then nothing is held');
select is(app.outreach_skip((select c from public.contacts c where c.id = pg_temp.contact_of('0011000001')), 'whatsapp'), null, 'B4 and the rules may follow up');
select is((select count(*)::int from public.consent_events e where e.contact_id = pg_temp.contact_of('0011000001') and e.created_at > now() - interval '1 second' and e.recorded_by = tests.uid('a_sales')), 0, 'B5 "Yes" records no consent');

-- C. a number for the business only: no question
select is(pg_temp.js(pg_temp.q('a_sales', format($q$select public.whatsapp_number_use_set(%L, 'business_only')::text$q$, tests.tid('a'))), 'number_use') like 'ERR:%', true, 'C1 Sales cannot set the number''s use');
select is(pg_temp.js(pg_temp.q('a_admin', format($q$select public.whatsapp_number_use_set(%L, 'business_only')::text$q$, tests.tid('a'))), 'number_use'), 'business_only', 'C2 an Admin sets it');
select is(pg_temp.msg('w.c1', '0011000002'), 'stored', 'setup: another new person writes');
select is((select count(*)::int from workspace.customer_checks where contact_id = pg_temp.contact_of('0011000002')), 0, 'C3 not asked');
select is(pg_temp.js(pg_temp.q('a_owner', format($q$select public.whatsapp_number_use_set(%L, 'shared')::text$q$, tests.tid('a'))), 'number_use'), 'shared', 'C4 back to shared');
select is((select count(*)::int from workspace.customer_checks where contact_id = pg_temp.contact_of('0011000002')), 0, 'C5 a change affects new chats only');

-- D. an Admin's "Not a customer": ignored from now on, the removal waits for the Owner
select is(pg_temp.msg('w.d1', '0011000003'), 'stored', 'setup: a private person writes');
select is(pg_temp.nac('a_sales', '0011000003', 'req_d0') like 'ERR:%', true, 'D1 Sales cannot press it');
create temp table d as select pg_temp.nac('a_admin', '0011000003', 'req_d1') as r;
select is(pg_temp.js((select r from d), 'removed'), 'false', 'D2 an Admin''s press does not remove');
select is(pg_temp.js((select r from d), 'removal_waiting'), 'true', 'D3 the removal waits for the Owner');
select is(pg_temp.js((select r from d), 'ignored'), 'true', 'D4 but the person is ignored');
select is(pg_temp.q('a_owner', format($q$select count(*) from jsonb_array_elements(public.conversation_list(%L)) x where x ->> 'lead_id' = %L$q$, tests.tid('a'), pg_temp.lead_of('0011000003'))), '0', 'D5 the chat leaves the list');
select is(pg_temp.msg('w.d2', '0011000003'), 'ignored', 'D6 their next message is not stored');
select is((select count(*)::int from integrations.wa_events where external_id = 'w.d2'), 0, 'D7 not even as an event');
select is(pg_temp.phone('w.d3', '0011000003'), 'ignored', 'D8 nor what the shop''s phone sends them');
select is((select count(*)::int from integrations.wa_phone_messages where wamid = 'w.d3'), 0, 'D9 nothing of it is kept');
select is(pg_temp.js(pg_temp.q('a_owner', format($q$select x::text from jsonb_array_elements(public.ignored_numbers_list(%L)) x where x ->> 'id' = %L$q$, tests.tid('a'), pg_temp.ign_id('0011000003'))), 'last3'), '003', 'D10 Settings lists them by the last three digits');
select is(pg_temp.q('a_sales', format($q$select public.ignored_numbers_list(%L)::text$q$, tests.tid('a'))) like 'ERR:%', true, 'D11 not for Sales');
select is(pg_temp.q('a_admin', format($q$select public.ignored_number_remove_messages(%L, %L, %L)::text$q$, tests.tid('a'), pg_temp.ign_id('0011000003'), tests.rid('req_d2'))) like 'ERR:%', true, 'D12 an Admin cannot remove the messages');
select is(pg_temp.js(pg_temp.q('a_owner', format($q$select public.ignored_number_remove_messages(%L, %L, %L)::text$q$, tests.tid('a'), pg_temp.ign_id('0011000003'), tests.rid('req_d3'))), 'removed'), 'true', 'D13 the Owner removes them');
select ok((select erased_at is not null from public.contacts where id = (select contact_id from workspace.ignored_numbers where id = pg_temp.ign_id('0011000003'))), 'D14 the contact is erased');
select is(pg_temp.msg('w.d4', '0011000003', true), 'ignored', 'D15 a STOP from them is not stored either');
select is(app.key_active(tests.tid('a'), 'phone', pg_temp.hmac('0011000003')), true, 'D16 but the number is stopped, by the hash alone');
select is(pg_temp.js(pg_temp.q('a_admin', format($q$select public.ignored_number_undo(%L, %L)::text$q$, tests.tid('a'), pg_temp.ign_id('0011000003'))), 'can_send'), 'false', 'D17 undo after a later STOP: they can write in, nothing can be sent');

-- E. the Owner's press removes at once; undo after a plain press: Stack19 can write again
select is(pg_temp.msg('w.e1', '0011000004'), 'stored', 'setup: another private person writes');
select is(pg_temp.q('channel', format($q$select public.wa_ingest_phone_message('200000000000001', 'w.e2', '0011000004', 'text', 'Hi', now(), %L) ->> 'outcome'$q$, pg_temp.hmac('0011000004'))), 'stored', 'setup: the shop answers from the phone');
select tests.cn_guards_off();
insert into public.store_visits (id, tenant_id, lead_id, contact_id, company_id, visit_date, starts_at, ends_at, purpose, request_sha256, created_by)
select tests.rid('visit_e'), tests.tid('a'), l.id, l.contact_id, l.company_id, (now() + interval '2 days')::date, now() + interval '2 days', now() + interval '2 days 30 minutes', 'Visit', repeat('6', 64), tests.uid('a_owner')
  from public.leads l where l.id = pg_temp.lead_of('0011000004');
create temp table e as select pg_temp.nac('a_owner', '0011000004', 'req_e1') as r;
select is(pg_temp.js((select r from e), 'visits_cancelled'), '1', 'E0 their upcoming visit is cancelled and counted');
select is((select status from public.store_visits where id = tests.rid('visit_e')), 'cancelled', 'E0b cancelled');
select is(pg_temp.js((select r from e), 'removed'), 'true', 'E1 the Owner''s press removes');
select is(pg_temp.js((select r from e), 'can_send_after_undo'), 'true', 'E2 an undo would let Stack19 write again');
select is((select count(*)::int from integrations.wa_phone_messages where wamid = 'w.e2'), 0, 'E3 their phone messages are gone');
select is((select count(*)::int from public.enquiries q join public.contacts c on c.id = q.contact_id where c.phone = '+0011000004' and q.body = 'Hello'), 0, 'E4 and their text');
select is(pg_temp.js(pg_temp.nac('a_owner', '0011000004', 'req_e2'), 'ignored') like 'ERR:%', true, 'E5 the erased contact cannot be pressed again (the lead''s contact is gone)');
select is(pg_temp.js(pg_temp.q('a_owner', format($q$select public.ignored_number_undo(%L, %L)::text$q$, tests.tid('a'), pg_temp.ign_id('0011000004'))), 'can_send'), 'true', 'E6 undo: Stack19 can write to them again');
select is(app.key_active(tests.tid('a'), 'phone', pg_temp.hmac('0011000004')), false, 'E7 the press''s own marker was lifted');
select is(pg_temp.msg('w.e3', '0011000004'), 'stored', 'E8 their next message makes a new contact');

-- F. undo with an earlier STOP: nothing is lifted
select is(pg_temp.msg('w.f1', '0011000005', true), 'stored', 'setup: a person who asked to stop');
create temp table f as select pg_temp.nac('a_owner', '0011000005', 'req_f1') as r;
select is(pg_temp.js((select r from f), 'can_send_after_undo'), 'false', 'F1 an undo will not let Stack19 write');
select is(pg_temp.js(pg_temp.q('a_owner', format($q$select public.ignored_number_undo(%L, %L)::text$q$, tests.tid('a'), pg_temp.ign_id('0011000005'))), 'can_send'), 'false', 'F2 undo: still stopped');
select is(app.key_active(tests.tid('a'), 'phone', pg_temp.hmac('0011000005')), true, 'F3 the earlier stop stands');

-- G. undo with a later real stop on the number (e.g. a do-not-call entry or another erasure): nothing is lifted
select is(pg_temp.msg('w.g1', '0011000006'), 'stored', 'setup: one more person');
select is(pg_temp.js(pg_temp.nac('a_owner', '0011000006', 'req_g1'), 'removed'), 'true', 'setup: pressed by the Owner');
insert into suppression.key_events (tenant_id, kind, key_hmac, key_version, event, reason) values (tests.tid('a'), 'phone', pg_temp.hmac('0011000006'), 1, 'suppressed', 'manual');
select is(pg_temp.js(pg_temp.q('a_owner', format($q$select public.ignored_number_undo(%L, %L)::text$q$, tests.tid('a'), pg_temp.ign_id('0011000006'))), 'can_send'), 'false', 'G1 undo after a later stop: nothing is lifted');

-- H. a person with money records is refused; a visit is cancelled and counted
select is(pg_temp.msg('w.h1', '0011000007'), 'stored', 'setup: a buyer writes');
select tests.cn_guards_off();   -- the dues module is off for the fixture tenant (proved in 97)
insert into public.customer_credit_limits (tenant_id, company_id, limit_paise, set_by) select tests.tid('a'), c.company_id, 1000, tests.uid('a_owner') from public.contacts c where c.id = pg_temp.contact_of('0011000007');
select is(pg_temp.nac('a_owner', '0011000007', 'req_h1'), 'ERR:SM631', 'H1 a person with money records is not removed');
select is((select count(*)::int from workspace.ignored_numbers where phone_hmac = pg_temp.hmac('0011000007')), 0, 'H2 and not ignored either');

-- I. another workspace is untouched; nobody outside reads the tables
select is(pg_temp.q('b_owner', format($q$select public.ignored_numbers_list(%L)::text$q$, tests.tid('a'))) like 'ERR:%', true, 'I1 another workspace''s Owner reads nothing');
select ok(not has_table_privilege('authenticated', 'workspace.ignored_numbers', 'select') and not has_table_privilege('authenticated', 'workspace.customer_checks', 'select'), 'I2 no client reads the tables');
select is(pg_temp.q('b_owner', format($q$select public.not_a_customer(%L, %L, %L)::text$q$, tests.tid('a'), pg_temp.lead_of('0011000002'), tests.rid('req_i3'))) like 'ERR:%', true, 'I3 nor presses for them');

select * from finish();
rollback;
