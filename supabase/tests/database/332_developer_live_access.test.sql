-- Developer LIVE keys (migration 20261231997200): the kill switch, who may enable live access and on what conditions, live keys (data scopes only), the live caps, the refusal and burst auto-suspend, the operator's moves. The test path keeps its answers.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('x5@test.local');
-- a shared database (staging) may have the live switch ON for real use: this test starts from the factory state (rolled back with the rest)
select app.operator_developer_live_set(false);

create function pg_temp.q(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin
  perform tests.as_aal(p_aal);
  return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.h(p text) returns text language sql as $$ select encode(sha256(convert_to(p, 'UTF8')), 'hex') $$;
create function pg_temp.auth(p_key text, p_scope text default 'leads:write', p_ip text default null) returns text language sql as $$ select format($q$select public.developer_api_auth(%L, %L, %L)::text$q$, pg_temp.h(p_key), p_scope, p_ip) $$;
create function pg_temp.fill(p_key text, p_n integer, p_ago integer default 0) returns void language sql as $$
  insert into integrations.developer_api_usage (key_id, tenant_id, minute, n)
  select id, tenant_id, date_trunc('minute', now()) - make_interval(mins => p_ago), p_n from public.developer_api_keys where key_hash = pg_temp.h(p_key)
  on conflict (key_id, minute) do update set n = excluded.n
$$;
create function pg_temp.history(p_key text, p_n integer) returns void language sql as $$
  insert into integrations.developer_api_usage (key_id, tenant_id, minute, n)
  select k.id, k.tenant_id, date_trunc('minute', now()) - make_interval(mins => g), p_n from public.developer_api_keys k, generate_series(1, 60) g where k.key_hash = pg_temp.h(p_key)
  on conflict (key_id, minute) do nothing
$$;
create function pg_temp.mk(p_key text, p_mode text, p_scopes text) returns text language sql as $$
  select pg_temp.q('a_owner', format($q$select public.developer_key_create(%L, %L, %L::text[], array[]::text[], %L, %L, %L, %L) ->> 'mode'$q$, tests.tid('a'), 'K-' || p_key, p_scopes, pg_temp.h(p_key), 'sk_' || p_mode || '_' || substr(p_key, 1, 4), 'wxyz', p_mode))
$$;
create function pg_temp.promises(p_all boolean default true) returns text language sql as $$
  select jsonb_build_object('authorised', true, 'contract_read', true, 'leads_asked', true, 'operator_told', true, 'no_bad_data', true, 'keys_secret', true, 'hours_and_stop', p_all)::text
$$;
create function pg_temp.enable(p_user text, p_promises text default null, p_aal text default 'aal2') returns text language sql as $$
  select pg_temp.q(p_user, format($q$select public.developer_live_enable(%L, 'v1', current_date, 'Test Telecom', '20:00', %L::jsonb) ->> 'status'$q$, tests.tid('a'), coalesce(p_promises, pg_temp.promises())), p_aal)
$$;

-- ---- A: the catalog
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname in ('developer_live_get', 'developer_live_enable', 'developer_live_disable') and p.prosecdef
  and p.proconfig @> array['search_path=""'] and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 3::bigint, 'A1 three security-definer functions, search path locked, authenticated only');
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname like 'operator\_developer\_%' and (has_function_privilege('authenticated', p.oid, 'execute') or has_function_privilege('anon', p.oid, 'execute'))), 0::bigint, 'A2 the operator functions are for nobody who signs in');
select is((select count(*) from information_schema.role_table_grants where table_schema = 'integrations' and table_name in ('developer_live_switch', 'developer_live_refusals') and grantee in ('anon', 'authenticated', 'public', 'service_role')), 0::bigint, 'A3 the switch and the refusal counters are closed to every client');
select is((select count(*) from information_schema.role_table_grants where table_schema = 'public' and table_name = 'developer_live_access' and grantee in ('anon', 'public', 'service_role')) + (select count(*) from information_schema.column_privileges where table_schema = 'public' and table_name = 'developer_live_access' and grantee = 'authenticated' and column_name in ('kyc_note', 'contract_accepted_by')), 0::bigint, 'A4 no client reads the operator''s note or who accepted');

-- ---- B: off by default
select is(app.developer_live_ok(tests.tid('a')), 'live_not_available', 'B1 the database switch is off: no live use');
select is(pg_temp.q('a_owner', format($q$select public.developer_live_get(%L) ->> 'status'$q$, tests.tid('a'))), 'off', 'B2 a workspace starts with live access off');
select is(pg_temp.mk('lvk1abcdefghij', 'live', '{leads:write}'), 'ERR:DL001', 'B3 a live key cannot be made while the switch is off');
select is(pg_temp.mk('tstkey0000test', 'test', '{leads:write,calls:write}'), 'test', 'B4 test keys are made as before');
select is(pg_temp.q('x5', pg_temp.auth('tstkey0000test'))::jsonb ->> 'mode', 'test', 'B5 a test key still passes and says it is a test key');

-- ---- C: switching on, and what it needs
select app.operator_developer_live_set(true);
select is(app.developer_live_ok(tests.tid('a')), 'live_not_enabled', 'C1 with the switch on a workspace still needs its own access');
select is(pg_temp.enable('a_owner'), 'ERR:DL003', 'C2 not verified by the operator: refused');
select app.operator_developer_kyc_set(tests.tid('a'), true, 'checked company papers');
select is(pg_temp.enable('a_admin'), 'ERR:42501', 'C3 only the Owner switches it on');
select is(pg_temp.enable('a_owner', pg_temp.promises(false)), 'ERR:DL002', 'C4 all seven promises are needed');
select ok(pg_temp.enable('a_owner', null, 'aal1') like 'ERR:%', 'C5 the second factor is needed');
select is(pg_temp.q('a_owner', format($q$select public.developer_live_enable(%L, 'v1', current_date + 1, 'Test Telecom', '20:00', %L::jsonb) ->> 'status'$q$, tests.tid('a'), pg_temp.promises())), 'ERR:22023', 'C6 a declaration dated in the future is refused');
select is(pg_temp.q('a_owner', format($q$select public.developer_live_enable(%L, 'v1', current_date, 'Test Telecom', '22:00', %L::jsonb) ->> 'status'$q$, tests.tid('a'), pg_temp.promises())), 'ERR:22023', 'C7 calling hours cannot be extended past 21:00');
delete from public.phone_numbers where tenant_id = tests.tid('a');
select is(pg_temp.enable('a_owner'), 'ERR:DL005', 'C8 no own calling number: refused');
insert into public.phone_numbers (tenant_id, number) values (tests.tid('a'), '+919100000001');
select is(pg_temp.enable('a_owner'), 'enabled', 'C9 everything in place: live access is on');
select is(pg_temp.q('a_owner', format($q$select public.developer_live_get(%L) ->> 'a2p_operator'$q$, tests.tid('a'))), 'Test Telecom', 'C10 the declaration is stored');
select is(pg_temp.q('b_owner', format($q$select public.developer_live_get(%L) ->> 'status'$q$, tests.tid('a'))), 'ERR:42501', 'C11 another business reads nothing of it');

-- ---- D: live keys hold data scopes only
select is(pg_temp.mk('lvk1abcdefghij', 'live', '{leads:write,leads:read}'), 'live', 'D1 a live key can be made once live access is on');
select is(pg_temp.mk('lvk2abcdefghij', 'live', '{calls:write}'), 'ERR:22023', 'D2 a live key can never place a call');
select is(pg_temp.mk('lvk3abcdefghij', 'live', '{campaigns:write}'), 'ERR:22023', 'D3 nor start a campaign');
select is(pg_temp.q('a_owner', format($q$select public.developer_key_create(%L, 'X', array['leads:read'], array[]::text[], %L, 'sk_live_abcd', 'wxyz') ->> 'mode'$q$, tests.tid('a'), pg_temp.h('mismatch1'))), 'ERR:22023', 'D4 the prefix must match the mode (a test key cannot wear a live prefix)');
select is(pg_temp.mk('lvk4abcdefghij', 'live', '{usage:read,calls:read}'), 'live', 'D5 reading calls and usage is allowed');

-- ---- E: the door
select is(pg_temp.q('x5', pg_temp.auth('lvk1abcdefghij'))::jsonb ->> 'mode', 'live', 'E1 a live key passes and says it is live');
select is(pg_temp.q('x5', pg_temp.auth('lvk1abcdefghij', 'calls:read'))::jsonb ->> 'code', 'missing_scope', 'E2 a scope it lacks');
delete from integrations.developer_api_usage;
select pg_temp.fill('lvk1abcdefghij', 30);
select is(pg_temp.q('x5', pg_temp.auth('lvk1abcdefghij'))::jsonb ->> 'code', 'rate_limited', 'E3 the 31st live request in a minute is refused (the live cap is 30)');
delete from integrations.developer_api_usage;
select pg_temp.history('lvk1abcdefghij', 25);
select pg_temp.history('lvk4abcdefghij', 25);
select pg_temp.fill('lvk1abcdefghij', 30, 0);
select pg_temp.fill('lvk4abcdefghij', 29, 0);
select is(pg_temp.q('x5', pg_temp.auth('lvk4abcdefghij', 'usage:read'))::jsonb ->> 'ok', 'true', 'E4 the 60th live request of the workspace still passes');
select is(pg_temp.q('x5', pg_temp.auth('lvk4abcdefghij', 'usage:read'))::jsonb ->> 'code', 'rate_limited', 'E5 the 61st across live keys is refused');
select is(pg_temp.q('x5', pg_temp.auth('tstkey0000test'))::jsonb ->> 'ok', 'true', 'E6 the live minute does not eat the test keys'' allowance');
delete from integrations.developer_api_usage;
select app.operator_developer_live_limits_set(tests.tid('a'), 5, 8);
select pg_temp.history('lvk1abcdefghij', 5);
select pg_temp.fill('lvk1abcdefghij', 5);
select is(pg_temp.q('x5', pg_temp.auth('lvk1abcdefghij'))::jsonb ->> 'code', 'rate_limited', 'E7 the operator can lower or raise a workspace''s live caps (here the 6th is refused)');
select app.operator_developer_live_limits_set(tests.tid('a'), 30, 60);
delete from integrations.developer_api_usage;

-- ---- F: enormous pressure suspends live access (7 Dec 2026: a first burst after a quiet hour no longer does; it is answered 429 first, see pgTAP 348)
select pg_temp.fill('lvk1abcdefghij', 23);
select is(pg_temp.q('x5', pg_temp.auth('lvk1abcdefghij'))::jsonb ->> 'ok', 'true', 'F0 a jump to 80% of the cap from a quiet hour is answered, not punished');
delete from integrations.developer_api_usage;
select pg_temp.history('lvk1abcdefghij', 25);
select pg_temp.fill('lvk1abcdefghij', 149);
select is(pg_temp.q('x5', pg_temp.auth('lvk1abcdefghij'))::jsonb ->> 'code', 'live_suspended', 'F1 five times the cap in one minute suspends live access');
select is((select status from public.developer_live_access where tenant_id = tests.tid('a')), 'suspended', 'F2 the workspace is suspended, with its reason');
select is((select suspended_reason from public.developer_live_access where tenant_id = tests.tid('a')), 'anomaly_rate', 'F3 ... the reason is stored');
select is(pg_temp.q('x5', pg_temp.auth('lvk4abcdefghij', 'usage:read'))::jsonb ->> 'code', 'live_suspended', 'F4 every live key of the workspace is refused');
select is(pg_temp.q('x5', pg_temp.auth('tstkey0000test'))::jsonb ->> 'ok', 'true', 'F5 test keys keep working');
select is(pg_temp.enable('a_owner'), 'ERR:DL004', 'F6 the Owner cannot switch it on again while suspended');
select app.operator_developer_live_clear(tests.tid('a'));
select is((select status from public.developer_live_access where tenant_id = tests.tid('a')), 'off', 'F7 the operator clears it: back to off, not on');
select is(pg_temp.enable('a_owner'), 'enabled', 'F8 the Owner switches it on again, with the promises');
delete from integrations.developer_api_usage;
select pg_temp.history('lvk1abcdefghij', 24);
select pg_temp.fill('lvk1abcdefghij', 24, 0);
select is(pg_temp.q('x5', pg_temp.auth('lvk1abcdefghij'))::jsonb ->> 'ok', 'true', 'F9 a steady load is not a burst (the hour''s average is high)');

-- ---- G: refused requests suspend too
delete from integrations.developer_api_usage;
select is((select count(*) from (select pg_temp.q('x5', pg_temp.auth('lvk4abcdefghij', 'calls:write')) as r from generate_series(1, 19)) s where r::jsonb ->> 'code' = 'missing_scope'), 19::bigint, 'G1 nineteen refused requests are answered, not punished');
select is(pg_temp.q('x5', pg_temp.auth('lvk4abcdefghij', 'calls:write'))::jsonb ->> 'code', 'live_suspended', 'G2 the twentieth suspends live access');

-- ---- H: switching off
select app.operator_developer_live_clear(tests.tid('a'));
select is(pg_temp.enable('a_owner'), 'enabled', 'H1 enabled again');
select is(pg_temp.q('a_owner', format($q$select public.developer_live_disable(%L) ->> 'status'$q$, tests.tid('a'))), 'off', 'H2 the Owner switches live access off');
select is((select count(*) from public.developer_api_keys where tenant_id = tests.tid('a') and mode = 'live' and revoked_at is null), 0::bigint, 'H3 every live key is revoked with it');
select is(pg_temp.q('x5', pg_temp.auth('tstkey0000test'))::jsonb ->> 'ok', 'true', 'H4 test keys are not touched');
select app.operator_developer_kyc_set(tests.tid('a'), false, null);
select is(pg_temp.enable('a_owner'), 'ERR:DL003', 'H5 taking the verification back stops a new switch-on');
select app.operator_developer_live_set(false);
select is(app.developer_live_ok(tests.tid('a')), 'live_not_available', 'H6 the kill switch off again: nothing live');
select * from finish();
rollback;
