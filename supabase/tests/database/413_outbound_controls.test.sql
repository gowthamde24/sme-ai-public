-- Staff controls for real outbound calls (migration 20261231998310): the state, the instant pause, the platform daily cap; the facts of a call carry both; the call row may hold the new refusal word. Real functions, rolled back.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.open_gate('a');
update admin.staff set role = 'support' where role = 'owner';   -- (only matters on a database that already has its owner staff account; rolled back with everything)
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_owner', 's_support', 's_finance']) n;
select app.operator_register_staff('s_owner@staff.test', 'The Owner', 'owner');
select app.operator_register_staff('s_support@staff.test', 'Sia Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');

create function pg_temp.st(p_user text, p_aal text, p_sid text, p_sql text) returns text language plpgsql as $$
declare v text;
begin
  perform set_config('request.jwt.claims', case when p_user = 'anon' then '' else json_build_object('sub', tests.uid(p_user), 'role', 'authenticated', 'aal', p_aal, 'session_id', p_sid)::text end, true);
  perform set_config('request.jwt.claim.sub', case when p_user = 'anon' then '' else tests.uid(p_user)::text end, true);
  perform set_config('role', case when p_user = 'anon' then 'anon' else 'authenticated' end, true);
  execute p_sql into v;
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return v;
exception when others then
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return 'ERR:' || sqlstate;
end $$;
create function pg_temp.page(p_user text, p_sql text) returns text language sql as $$ select pg_temp.st(p_user, 'aal2', 'sess-' || p_user || '-0001', p_sql) $$;
create function pg_temp.facts() returns jsonb language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid('a_owner'), format($q$select public.call_facts(%L, %L, '+91 98765 43210')::text$q$, tests.tid('a'), tests.rid('a_lead')))::jsonb;
exception when others then return jsonb_build_object('error', sqlstate); end $$;
update public.contacts set phone = '+91 98765 43210' where id = tests.rid('a_contact');

-- A. what exists, and the table is closed to clients
select is((select count(*) from pg_proc p where p.pronamespace = 'public'::regnamespace and p.proname in ('admin_outbound_state', 'admin_outbound_pause', 'admin_outbound_limits_set')), 4::bigint, 'A1 the three functions exist (18 Dec: the pause also has its three-argument form with the typed word, for one release beside the old one)');
select is(has_table_privilege('authenticated', 'ops.outbound_controls', 'select'), false, 'A2 the table is closed to clients');
select is((select count(*) from ops.outbound_controls), 1::bigint, 'A3 one row of controls');
select is((select daily_cap_default from ops.outbound_controls), 20, 'A4 launch week starts at 20 outbound calls per workspace a day');
select is((select paused from ops.outbound_controls), false, 'A5 and nothing is paused');

-- B. the state: owner, support and finance read it; a shop owner and a stranger cannot
select is((pg_temp.page('s_owner', $q$select public.admin_outbound_state()::text$q$)::jsonb) ->> 'paused', 'false', 'B1 staff owner reads the state');
select is((pg_temp.page('s_support', $q$select public.admin_outbound_state()::text$q$)::jsonb) -> 'calls_today' ->> 'placed', '0', 'B2 support reads it too');
select is((pg_temp.page('s_finance', $q$select public.admin_outbound_state()::text$q$)::jsonb) ->> 'daily_cap_default', '20', 'B3 and finance');
select is(pg_temp.page('a_owner', $q$select public.admin_outbound_state()::text$q$), 'ERR:SM941', 'B4 a shop owner is not staff');
select is(pg_temp.page('anon', $q$select public.admin_outbound_state()::text$q$), 'ERR:42501', 'B5 a stranger is refused');

-- C. the instant pause: staff owner only, a reason, the facts carry it
select is((pg_temp.facts() ->> 'platform_paused'), 'false', 'C1 the facts of a call say nothing is paused');
select is(pg_temp.page('s_support', $q$select public.admin_outbound_pause(true, 'A complaint came in')::text$q$), 'ERR:42501', 'C2 support cannot pause');
select is(pg_temp.page('s_owner', $q$select public.admin_outbound_pause(true, '')::text$q$), 'ERR:SM946', 'C3 a reason is required');
select is(pg_temp.page('s_owner', $q$select public.admin_outbound_pause(null, 'A complaint came in')::text$q$), 'ERR:22023', 'C4 a missing answer is refused');
select is(pg_temp.page('s_owner', $q$select public.admin_outbound_pause(true, 'A complaint came in')::text$q$), '{"paused": true}', 'C5 the owner pauses');
select is((pg_temp.facts() ->> 'platform_paused'), 'true', 'C6 the facts of the next call say paused');
select is((pg_temp.page('s_finance', $q$select public.admin_outbound_state()::text$q$)::jsonb) ->> 'paused_reason', 'A complaint came in', 'C7 and the state says why');
select is((select count(*) from admin.audit where action = 'outbound_pause'), 1::bigint, 'C8 one staff-log row');
select is(pg_temp.page('s_owner', $q$select public.admin_outbound_pause(false, 'Checked, fine')::text$q$), '{"paused": false}', 'C9 the owner resumes');
select is((pg_temp.facts() ->> 'platform_paused'), 'false', 'C10 and the facts say running again');

-- D. the platform daily cap
select is((pg_temp.facts() ->> 'daily_cap'), '20', 'D1 the facts carry the default cap');
select is(pg_temp.page('s_support', $q$select public.admin_outbound_limits_set(5, 'launch week')::text$q$), 'ERR:42501', 'D2 support cannot change it');
select is(pg_temp.page('s_owner', $q$select public.admin_outbound_limits_set(0, 'launch week')::text$q$), 'ERR:22023', 'D3 zero is refused (pause instead)');
select is(pg_temp.page('s_owner', $q$select public.admin_outbound_limits_set(5, 'x')::text$q$), 'ERR:SM946', 'D4 a reason is required');
select is(pg_temp.page('s_owner', $q$select public.admin_outbound_limits_set(5, 'launch week')::text$q$), '{"daily_cap_default": 5}', 'D5 the owner sets 5');
select is((pg_temp.facts() ->> 'daily_cap'), '5', 'D6 the facts carry it');
select is(pg_temp.page('s_owner', $q$select public.admin_outbound_limits_set(null, 'launch week over')::text$q$), '{"daily_cap_default": null}', 'D7 null means no platform cap');
select is((pg_temp.facts() -> 'daily_cap')::text, 'null', 'D8 the facts then carry null');
select is((select count(*) from admin.audit where action = 'outbound_limits'), 2::bigint, 'D9 each change is in the staff log');

-- E. the call row accepts the new refusal word and the state counts it
insert into public.phone_calls (tenant_id, direction, state, contact_id, provider, refuse_reason, ended_at, purpose) values (tests.tid('a'), 'outbound', 'refused', tests.rid('a_contact'), 'sandbox', 'outbound_paused_by_staff', now(), 'sales_followup');
select is((pg_temp.page('s_owner', $q$select public.admin_outbound_state()::text$q$)::jsonb) -> 'refusals_by_reason' ->> 'outbound_paused_by_staff', '1', 'E1 a call refused by the pause is counted by its closed word');
select is((pg_temp.page('s_owner', $q$select public.admin_outbound_state()::text$q$)::jsonb) -> 'calls_today' ->> 'refused', '1', 'E2 and in today''s refused');

select * from finish();
rollback;
