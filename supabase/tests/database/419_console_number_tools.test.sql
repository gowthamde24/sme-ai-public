-- Staff console number tools (migration 20261231998410): needs_team, retry, ready only with a real call, the verification reset, and stopping one number's renewal. Real functions, rolled back.
begin;
select no_plan();
update admin.step_up_settings set required = true;   -- (14 Dec 2026) these tests prove the step-up itself: it is off by default, on here
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_owner', 's_support', 's_finance']) n;
select app.operator_register_staff('s_owner@staff.test', 'Gowtham R', 'owner');
select app.operator_register_staff('s_support@staff.test', 'Anu Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');

create function pg_temp.try(p_sql text) returns text language plpgsql as $$ begin execute p_sql; return 'ok'; exception when others then return sqlstate; end $$;
-- a staff call with a fresh authenticator code (p_age seconds old); returns the text of the answer or ERR:<state>
create function pg_temp.sc(p_user text, p_age integer, p_sql text) returns text language plpgsql as $$
declare v text;
begin
  perform set_config('request.jwt.claims', json_build_object('sub', tests.uid(p_user), 'role', 'authenticated', 'aal', 'aal2', 'session_id', 'sess-' || p_user || '-0001',
    'amr', json_build_array(json_build_object('method', 'password', 'timestamp', extract(epoch from now())::bigint - 9000), json_build_object('method', 'totp', 'timestamp', extract(epoch from now())::bigint - p_age)))::text, true);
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
-- setup: tenant a has one number being set up (mapped), one attached and waiting for proof, and its rent row; a verification that is stuck
insert into ops.number_purchases (id, tenant_id, requested_by, number, kind, state, created_at, updated_at)
values ('21111111-1111-1111-1111-111111111111', tests.tid('a'), tests.uid('a_owner'), '+919000000061', 'mobile', 'mapped', now() - interval '1 hour', now() - interval '1 hour'),
       ('22222222-2222-2222-2222-222222222222', tests.tid('a'), tests.uid('a_owner'), '+919000000062', 'mobile', 'attached', now() - interval '1 hour', now() - interval '1 hour');
insert into public.phone_numbers (id, tenant_id, number, provider, inbound_on) values ('33333333-3333-3333-3333-333333333333', tests.tid('a'), '+919000000062', 'voicelink', true);
insert into pricing.number_rent (phone_number_id, tenant_id, price_paise, paid_until) values ('33333333-3333-3333-3333-333333333333', tests.tid('a'), 49900, now() + interval '20 days');
insert into telephony.business_clients (tenant_id, client_id, account_type, state, reason, created_by) values (tests.tid('a'), 7001, 'individual', 'stuck', 'pan_rejected', tests.uid('a_owner'));

-- A. needs_team and retry: owner or support, a reason, only from the right step, the shop sees it
select is(pg_temp.sc('s_finance', 10, format($q$select public.admin_number_state_set(%L, '+919000000061', 'needs_team', 'support_ticket', 'set-up stuck for an hour')::text$q$, tests.tid('a'))), 'ERR:42501', 'A1: finance may not');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_number_state_set(%L, '+919000000061', 'needs_team', 'support_ticket', 'x')::text$q$, tests.tid('a'))), 'ERR:SM946', 'A2: a reason');
select is(pg_temp.sc('s_support', 10, format($q$select (public.admin_number_state_set(%L, '+919000000061', 'needs_team', 'support_ticket', 'set-up stuck for an hour') ->> 'state')$q$, tests.tid('a'))), 'needs_team', 'A3: support hands it to the team');
select is((select state || ':' || reason from ops.number_purchases where number = '+919000000061'), 'needs_team:staff_marked', 'A4: the purchase is with the team');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_number_state_set(%L, '+919000000061', 'needs_team', 'support_ticket', 'set-up stuck for an hour')::text$q$, tests.tid('a'))), 'ERR:22023', 'A5: not twice');
select is(pg_temp.sc('s_support', 10, format($q$select (public.admin_number_state_set(%L, '+919000000061', 'retry', 'support_ticket', 'VoiceLink fixed their side')  ->> 'state')$q$, tests.tid('a'))), 'retry', 'A6: and retries it');
select is((select state = 'bought' and last_attempt_at is null and needs_team_since is null from ops.number_purchases where number = '+919000000061'), true, 'A7: back to bought for the finisher, which makes nothing twice');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_number_state_set(%L, '+919000000061', 'retry', 'support_ticket', 'again please')::text$q$, tests.tid('a'))), 'ERR:22023', 'A8: retry only from the team');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_number_state_set(%L, '+919000000061', 'attach', 'support_ticket', 'by hand')::text$q$, tests.tid('a'))), 'ERR:22023', 'A9: there is no attach by hand');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_number_state_set(%L, '+919000000061', 'needs_team', 'support_ticket', 'other business')::text$q$, tests.tid('b'))), 'ERR:22023', 'A10: only the business''s own number');
select is((select count(*) from admin.audit where action = 'number_state' and customer_visible), 2::bigint, 'A11: one row per change, seen by the shop');

-- B. ready: owner only, READY, and only with proof the database finds
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_number_state_set(%L, '+919000000062', 'ready', 'other', 'a test call worked', 'READY')::text$q$, tests.tid('a'))), 'ERR:42501', 'B1: support may not force ready');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_number_state_set(%L, '+919000000062', 'ready', 'other', 'a test call worked', 'ready')::text$q$, tests.tid('a'))), 'ERR:SM901', 'B2: the word READY');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_number_state_set(%L, '+919000000062', 'ready', 'other', 'a test call worked', 'READY')::text$q$, tests.tid('a'))), 'ERR:SM964', 'B3: no call on the line: refused (no_call_evidence)');
insert into public.phone_calls (id, tenant_id, direction, provider, state, line_id, answered_at, ended_at, duration_s, created_at)
values (gen_random_uuid(), tests.tid('a'), 'inbound', 'voicelink', 'completed', '33333333-3333-3333-3333-333333333333', now() - interval '5 minutes', now() - interval '5 minutes', 2, now() - interval '5 minutes');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_number_state_set(%L, '+919000000062', 'ready', 'other', 'a test call worked', 'READY')::text$q$, tests.tid('a'))), 'ERR:SM964', 'B4: a 2-second hang-up is no proof');
insert into public.phone_calls (id, tenant_id, direction, provider, state, line_id, answered_at, ended_at, duration_s, created_at)
values (gen_random_uuid(), tests.tid('a'), 'inbound', 'voicelink', 'completed', '33333333-3333-3333-3333-333333333333', now() - interval '20 days', now() - interval '20 days', 60, now() - interval '20 days');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_number_state_set(%L, '+919000000062', 'ready', 'other', 'a test call worked', 'READY')::text$q$, tests.tid('a'))), 'ERR:SM964', 'B5: an old call (over 14 days) is no proof');
select is((select activated_at is null from public.phone_numbers where number = '+919000000062'), true, 'B6: still waiting after every refusal');
insert into public.phone_calls (id, tenant_id, direction, provider, state, line_id, answered_at, ended_at, duration_s, created_at)
values (gen_random_uuid(), tests.tid('a'), 'outbound', 'voicelink', 'completed', '33333333-3333-3333-3333-333333333333', now() - interval '1 minute', now() - interval '1 minute', 45, now() - interval '2 minutes');
select is(pg_temp.sc('s_owner', 10, format($q$select (public.admin_number_state_set(%L, '+919000000062', 'ready', 'other', 'a 45 s test call worked', 'READY') ->> 'state')$q$, tests.tid('a'))), 'ready', 'B7: with a real answered call it is marked working');
select is((select activated_at is not null from public.phone_numbers where number = '+919000000062'), true, 'B8: activated');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_number_state_set(%L, '+919000000062', 'ready', 'other', 'again', 'READY')::text$q$, tests.tid('a'))), 'ERR:22023', 'B9: not twice');

-- C. the verification reset: never a verified one, never a document
select is(pg_temp.sc('s_finance', 10, format($q$select public.admin_kyc_reset(%L, 'in_progress', 'customer_asked', 'PAN step stuck')::text$q$, tests.tid('a'))), 'ERR:42501', 'C1: finance may not');
select is(pg_temp.sc('s_support', 10, format($q$select (public.admin_kyc_reset(%L, 'in_progress', 'customer_asked', 'PAN step stuck') ->> 'state')$q$, tests.tid('a'))), 'in_progress', 'C2: support moves a stuck one back');
select is((select state || ':' || coalesce(reason, '-') || ':' || client_id from telephony.business_clients where tenant_id = tests.tid('a')), 'in_progress:-:7001', 'C3: reason cleared, the client kept');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_kyc_reset(%L, 'created', 'customer_asked', 'start again')::text$q$, tests.tid('a'))), 'ERR:22023', 'C4: created only from stuck');
update telephony.business_clients set state = 'verified' where tenant_id = tests.tid('a');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_kyc_reset(%L, 'in_progress', 'customer_asked', 'redo it')::text$q$, tests.tid('a'))), 'ERR:22023', 'C5: a verified one is never reset');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_kyc_reset(%L, 'in_progress', 'customer_asked', 'no client')::text$q$, tests.tid('b'))), 'ERR:23503', 'C6: a business with no verification');

-- D. stop renewing one number: owner or finance, STOP / RENEW, a fresh code; the rent pass holds it at paid-until without charging
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_number_renewal_set(%L, '+919000000062', false, 'billing_dispute', 'disputes month two', 'STOP')::text$q$, tests.tid('a'))), 'ERR:42501', 'D1: support may not');
select is(pg_temp.sc('s_finance', 10, format($q$select public.admin_number_renewal_set(%L, '+919000000062', false, 'billing_dispute', 'disputes month two', 'RENEW')::text$q$, tests.tid('a'))), 'ERR:SM901', 'D2: stopping needs STOP');
select is(pg_temp.sc('s_finance', 600, format($q$select public.admin_number_renewal_set(%L, '+919000000062', false, 'billing_dispute', 'disputes month two', 'STOP')::text$q$, tests.tid('a'))), 'ERR:SM948', 'D3: a fresh code');
select is(pg_temp.sc('s_finance', 10, format($q$select (public.admin_number_renewal_set(%L, '+919000000062', false, 'billing_dispute', 'disputes month two', 'STOP') ->> 'renews')$q$, tests.tid('a'))), 'false', 'D4: finance stops it');
select is((select renew from pricing.number_rent where phone_number_id = '33333333-3333-3333-3333-333333333333'), false, 'D5: the rent row says so');
select is(pg_temp.sc('a_owner', 10, format($q$select (select x ->> 'renews' from jsonb_array_elements(public.numbers_list(%L)) x where x ->> 'number' = '+919000000062')$q$, tests.tid('a'))), 'false', 'D6: the shop''s list says it does not renew');
select is(pg_temp.sc('s_finance', 10, format($q$select public.admin_number_renewal_set(%L, '+919000000099', false, 'billing_dispute', 'no such number', 'STOP')::text$q$, tests.tid('a'))), 'ERR:23503', 'D7: an unknown number');
update ops.line_settings set number_rent_enabled = true;
update pricing.number_rent set paid_until = now() - interval '1 minute' where phone_number_id = '33333333-3333-3333-3333-333333333333';
create temp table spent_before as select pricing.balance_of(tests.tid('a')) as b;
select is(app.operator_register_scheduler('outsider@test.local'), tests.uid('outsider'), 'D7b (setup) the worker account is registered');
select is(pg_temp.sc('outsider', 10, $q$select (public.number_rent_renew(50) ->> 'held')$q$), '1', 'D8: the rent pass holds the stopped number');
select is((select status from pricing.number_rent where phone_number_id = '33333333-3333-3333-3333-333333333333'), 'held', 'D9: held, not charged');
select is(pricing.balance_of(tests.tid('a')), (select b from spent_before), 'D10: no money taken');
select is(pg_temp.sc('outsider', 10, $q$select (public.number_rent_renew(50) ->> 'held')$q$), '0', 'D11: and it is not picked again');
select is((select count(*) from admin.audit where action = 'number_renewal' and customer_visible), 1::bigint, 'D12: one row the shop sees');

select * from finish();
rollback;
