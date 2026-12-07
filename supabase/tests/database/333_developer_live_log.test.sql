-- Developer LIVE keys part 2 (migration 20261231997300): the processing log (12 months, no personal data) and the hourly clean-up.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('x5@test.local');

create function pg_temp.q(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin
  perform tests.as_aal(p_aal);
  return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.h(p text) returns text language sql as $$ select encode(sha256(convert_to(p, 'UTF8')), 'hex') $$;
create function pg_temp.add(p_key text, p_action text default 'lead_received', p_gate text default 'ok', p_hash text default null) returns text language sql as $$
  select pg_temp.q('x5', format($q$select public.developer_live_log_add(%L, %L, 'enquiry_follow_up', %L, 'v1', %L)::text$q$, pg_temp.h(p_key), p_action, p_gate, p_hash))
$$;

insert into public.developer_api_keys (tenant_id, name, mode, key_hash, prefix, last4, scopes, created_by) values
  (tests.tid('a'), 'Live', 'live', pg_temp.h('live1'), 'sk_live_ab12', 'wxyz', array['leads:write'], tests.uid('a_owner')),
  (tests.tid('a'), 'Test', 'test', pg_temp.h('test1'), 'sk_test_cd34', 'wxyz', array['leads:write'], tests.uid('a_owner'));
insert into public.developer_api_keys (tenant_id, name, mode, key_hash, prefix, last4, scopes, created_by, revoked_at) values
  (tests.tid('a'), 'Gone', 'live', pg_temp.h('live2'), 'sk_live_ef56', 'wxyz', array['leads:write'], tests.uid('a_owner'), now());

select is((select count(*) from information_schema.role_table_grants where table_schema = 'integrations' and table_name = 'developer_live_log' and grantee in ('anon', 'authenticated', 'public', 'service_role')), 0::bigint, 'A1 no client reads the log');
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname in ('developer_live_log_add', 'scheduler_developer_live_purge') and p.prosecdef and p.proconfig @> array['search_path=""'] and not has_function_privilege('anon', p.oid, 'execute')), 2::bigint, 'A2 two security-definer functions, search path locked, not for anon');
select is(pg_temp.add('live1'), 'true', 'B1 the program door logs an action of a live key');
select is((select count(*) from integrations.developer_live_log where tenant_id = tests.tid('a') and action = 'lead_received' and gate_result = 'ok' and consent_version = 'v1'), 1::bigint, 'B2 ... with the action, the gate result and the consent version');
select is(pg_temp.add('live1', 'lead_refused', 'consent_required', pg_temp.h('+919800000001')), 'true', 'B3 a refusal is logged with a hash of the number');
select is((select count(*) from integrations.developer_live_log where number_hash = pg_temp.h('+919800000001')), 1::bigint, 'B4 the hash is stored, never the number');
select is(pg_temp.add('test1'), 'false', 'B5 a test key is not logged here');
select is(pg_temp.add('live2'), 'false', 'B6 nor a revoked key');
select is(pg_temp.add('live1', 'delete_everything'), 'false', 'B7 an action outside the closed list is refused');
select is(pg_temp.add('live1', 'lead_received', 'Has Spaces And A Name'), 'false', 'B8 a gate result must be a closed word');
select is(pg_temp.add('live1', 'lead_received', 'ok', '+919800000001'), 'false', 'B9 a number in the hash column is refused');
select ok(pg_temp.q('a_owner', format($q$select public.developer_live_log_add(%L, 'lead_received', 'enquiry_follow_up', 'ok', 'v1', null)::text$q$, pg_temp.h('live1'))) like 'ERR:%', 'B10 a signed-in person cannot write the log');

insert into integrations.developer_live_log (tenant_id, key_id, at, action, purpose, gate_result) select tests.tid('a'), id, now() - interval '13 months', 'lead_received', 'account', 'ok' from public.developer_api_keys where key_hash = pg_temp.h('live1');
insert into integrations.developer_live_log (tenant_id, key_id, at, action, purpose, gate_result) select tests.tid('a'), id, now() - interval '11 months', 'lead_read', 'read_back', 'ok' from public.developer_api_keys where key_hash = pg_temp.h('live1');
insert into integrations.developer_live_refusals (key_id, minute, n) select id, now() - interval '41 days', 3 from public.developer_api_keys where key_hash = pg_temp.h('live1');
insert into integrations.developer_live_refusals (key_id, minute, n) select id, now() - interval '1 day', 3 from public.developer_api_keys where key_hash = pg_temp.h('live1');
select is(pg_temp.q('x5', $q$select public.scheduler_developer_live_purge()::text$q$)::jsonb, '{"live_log": 1, "refusals": 1}'::jsonb, 'C1 the purge removes what is past 12 months and past 40 days');
select is((select count(*) from integrations.developer_live_log where tenant_id in (tests.tid('a'), tests.tid('b'))), 3::bigint, 'C2 the 11-month entry and today''s stay');
select ok(pg_temp.q('a_owner', $q$select public.scheduler_developer_live_purge()::text$q$) like 'ERR:%', 'C3 a person cannot run the purge');
select * from finish();
rollback;
