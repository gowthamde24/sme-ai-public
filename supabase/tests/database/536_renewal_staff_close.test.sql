-- The staff close of an unclear VoiceLink renewal (migration 20261231998899, money check 4): owner or finance staff, a reason, a typed confirm and a fresh
-- authenticator code; only an unknown row or a pending one older than 15 minutes; 'paid' writes the payment (it counts in the month) and the own-cost row;
-- a paid row is never reopened; the staff log names the business and the amount. Real functions, rolled back.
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
select app.operator_register_scheduler('outsider@test.local');
insert into public.phone_numbers (id, tenant_id, number, provider) values ('44444444-4444-4444-4444-444444444444', tests.tid('a'), '+918044440701', 'voicelink');
insert into pricing.number_rent (phone_number_id, tenant_id, price_paise, paid_until, status, held_at) values ('44444444-4444-4444-4444-444444444444', tests.tid('a'), 49900, now() - interval '3 days', 'held', now() - interval '1 day');
insert into ops.voicelink_renewal_items (purchase_id, expiry, kind, number, tenant_id, why, amount_inr, unpaid_from, state, created_at)
values (701, current_date + 1, 'did', '+918044440701', tests.tid('a'), 'own_cost', 299, now() - interval '3 days', 'unknown', now() - interval '1 hour'),
       (702, current_date + 1, 'did', '+918044440701', tests.tid('a'), 'paid', 299, null, 'pending', now() - interval '2 minutes'),
       (703, current_date + 1, 'channel', null, null, 'paid', 99, null, 'unknown', now() - interval '1 hour'),
       (704, current_date + 1, 'did', '+918044440701', tests.tid('a'), 'paid', 299, null, 'paid', now() - interval '2 hours');
create function pg_temp.res(p_user text, p_pid bigint, p_kind text, p_result text, p_confirm text) returns text language sql as $$
  select pg_temp.sc(p_user, 10, format($q$select public.admin_voicelink_renewal_resolve(%s, %L, current_date + 1, %L, 'incident', 'checked in the VoiceLink portal', %L)::text$q$, p_pid, p_kind, p_result, p_confirm)) $$;

select is(pg_temp.res('s_support', 701, 'did', 'paid', 'PAID'), 'ERR:42501', 'A1 support staff may not');
select is(pg_temp.res('s_finance', 701, 'did', 'paid', 'NOT PAID'), 'ERR:SM901', 'A2 the typed confirm must match');
select is(pg_temp.res('s_finance', 702, 'did', 'paid', 'PAID'), 'ERR:23503', 'A3 a pending row a pass may still be paying (2 minutes old): never');
select is(pg_temp.res('s_finance', 704, 'did', 'not_paid', 'NOT PAID'), 'ERR:23503', 'A4 a paid row is never reopened');
select is(pg_temp.res('s_finance', 701, 'did', 'paid', 'PAID'), '{"result": "paid"}', 'B1 an unknown own-cost row closed as paid');
select is((select state from ops.voicelink_renewal_items where purchase_id = 701), 'paid', 'B2 the row is paid');
select is(pg_temp.sc('outsider', 0, 'select public.scheduler_voicelink_renewal_month()::text'), '697.00', 'B3 it counts in the month: its payment row (299) plus the rows still pending (299) and unclear (99)');
select is((select count(*)::int from ops.voicelink_own_cost where phone_number_id = '44444444-4444-4444-4444-444444444444'), 1, 'B4 and its own-cost row, so it is never renewed at our cost twice');
select ok((select reason_text like '%701 (did, Rs 299.00)%' and tenant_id = tests.tid('a') from admin.audit where action = 'voicelink_renewal' order by at desc limit 1), 'B5 the staff log names the business and the amount');
select is(pg_temp.res('s_owner', 703, 'channel', 'not_paid', 'NOT PAID'), '{"result": "not_paid"}', 'C1 an unknown channel closed as not paid');
select is((select count(*)::int from ops.voicelink_renewal_items where purchase_id = 703), 0, 'C2 its row goes: a later pass may try again');

select * from finish();
rollback;
