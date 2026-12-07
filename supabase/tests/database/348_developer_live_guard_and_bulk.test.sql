-- Developer live guard softened + bulk reserve (migration 20261231997880).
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


-- Developer API guard softened + bulk reserve (migration 20261231997880). Setup as in 332: live access on for tenant a, two live keys, one test key.
select app.operator_developer_live_set(true);
select app.operator_developer_kyc_set(tests.tid('a'), true, 'checked company papers');
insert into public.phone_numbers (tenant_id, number) values (tests.tid('a'), '+919100000001');
select is(pg_temp.enable('a_owner'), 'enabled', 'S0 live access is on');
select is(pg_temp.mk('lvk1abcdefghij', 'live', '{leads:write,leads:read}'), 'live', 'S1 live key one');
select is(pg_temp.mk('lvk4abcdefghij', 'live', '{usage:read,leads:write}'), 'live', 'S2 live key two');
select is(pg_temp.mk('tstkey0000test', 'test', '{leads:write}'), 'test', 'S3 a test key');
create function pg_temp.status() returns text language sql as $$ select status || ':' || coalesce(suspended_reason, '') from public.developer_live_access where tenant_id = tests.tid('a') $$;
create function pg_temp.limited(p_key text) returns integer language sql as $$ select coalesce(sum(n), 0)::integer from integrations.developer_live_limited l join public.developer_api_keys k on k.id = l.key_id where k.key_hash = pg_temp.h(p_key) $$;

-- ---- A: the catalog
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'developer_bulk_reserve' and p.prosecdef and p.proconfig @> array['search_path=""'] and not has_function_privilege('anon', p.oid, 'execute')), 1::bigint, 'A1 the bulk reservation: security definer, search path locked, not for anon');
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname in ('developer_live_note_limited', 'operator_developer_live_bulk_set') and (has_function_privilege('authenticated', p.oid, 'execute') or has_function_privilege('anon', p.oid, 'execute') or has_function_privilege('service_role', p.oid, 'execute'))), 0::bigint, 'A2 the helper and the operator knob are for nobody who signs in');
select is((select count(*) from information_schema.role_table_grants where table_schema = 'integrations' and table_name = 'developer_live_limited' and grantee in ('anon', 'authenticated', 'public', 'service_role')), 0::bigint, 'A3 the 429 counter is closed to every client');
select is((select column_default from information_schema.columns where table_schema = 'public' and table_name = 'developer_live_access' and column_name = 'bulk_per_minute'), '200', 'A5 the bulk budget starts at 200 a minute');

-- ---- B: the first burst is answered 429, not punished
delete from integrations.developer_api_usage;
select pg_temp.fill('lvk1abcdefghij', 23);
select is(pg_temp.q('x5', pg_temp.auth('lvk1abcdefghij'))::jsonb ->> 'ok', 'true', 'B1 the 24th request after a quiet hour passes (the old rule suspended here)');
select pg_temp.fill('lvk1abcdefghij', 30);
select is(pg_temp.q('x5', pg_temp.auth('lvk1abcdefghij'))::jsonb ->> 'code', 'rate_limited', 'B2 the 31st is answered rate_limited');
select ok((pg_temp.q('x5', pg_temp.auth('lvk1abcdefghij'))::jsonb ->> 'retry_after')::integer between 1 and 60, 'B3 with a retry_after of 1 to 60 seconds');
select is(pg_temp.status(), 'enabled:', 'B4 and the workspace is still enabled');
select is(pg_temp.limited('lvk1abcdefghij'), 3, 'B5 every refused request is counted (three: the 31st, the 32nd and the one that read retry_after)');

-- ---- C: enormous pressure suspends (5 x the cap in one minute)
delete from integrations.developer_api_usage;
delete from integrations.developer_live_limited;
select pg_temp.fill('lvk1abcdefghij', 148);
select is(pg_temp.q('x5', pg_temp.auth('lvk1abcdefghij'))::jsonb ->> 'code', 'rate_limited', 'C1 149 attempts in a minute: still only refused');
select is(pg_temp.q('x5', pg_temp.auth('lvk1abcdefghij'))::jsonb ->> 'code', 'live_suspended', 'C2 the 150th attempt (five times the cap) suspends');
select is(pg_temp.status(), 'suspended:anomaly_rate', 'C3 with the reason anomaly_rate');
select app.operator_developer_live_clear(tests.tid('a'));
select is(pg_temp.enable('a_owner'), 'enabled', 'C4 the operator clears it and the Owner switches it on again');

-- ---- D: sustained pressure suspends (refused in 5 of 10 minutes and 100 refusals), a client that obeys Retry-After does not
delete from integrations.developer_api_usage;
delete from integrations.developer_live_limited;
insert into integrations.developer_live_limited (key_id, minute, n) select k.id, date_trunc('minute', now()) - make_interval(mins => g), 1 from public.developer_api_keys k, generate_series(1, 9) g where k.key_hash = pg_temp.h('lvk1abcdefghij');
select pg_temp.fill('lvk1abcdefghij', 30);
select is(pg_temp.q('x5', pg_temp.auth('lvk1abcdefghij'))::jsonb ->> 'code', 'rate_limited', 'D1 refused in ten different minutes but only about once a minute (a client that waits): never suspended');
select is(pg_temp.status(), 'enabled:', 'D2 still enabled');
delete from integrations.developer_live_limited;
insert into integrations.developer_live_limited (key_id, minute, n) select k.id, date_trunc('minute', now()) - make_interval(mins => g), 20 from public.developer_api_keys k, generate_series(1, 4) g where k.key_hash = pg_temp.h('lvk1abcdefghij');
select is(pg_temp.q('x5', pg_temp.auth('lvk1abcdefghij'))::jsonb ->> 'code', 'rate_limited', 'D3 80 refusals in four earlier minutes plus this one: not yet');
select pg_temp.fill('lvk1abcdefghij', 30);
update integrations.developer_live_limited l set n = 40 from public.developer_api_keys k where k.id = l.key_id and k.key_hash = pg_temp.h('lvk1abcdefghij') and l.minute = (select min(minute) from integrations.developer_live_limited);
select is(pg_temp.q('x5', pg_temp.auth('lvk1abcdefghij'))::jsonb ->> 'code', 'live_suspended', 'D4 five minutes of refusals and over a hundred of them: sustained, suspended');
select is(pg_temp.status(), 'suspended:anomaly_rate', 'D5 the reason is anomaly_rate');
select app.operator_developer_live_clear(tests.tid('a'));
select is(pg_temp.enable('a_owner'), 'enabled', 'D6 cleared and enabled again');

-- ---- E: the workspace cap is a 429 too, and counts as pressure
delete from integrations.developer_api_usage;
delete from integrations.developer_live_limited;
select pg_temp.fill('lvk1abcdefghij', 30);
select pg_temp.fill('lvk4abcdefghij', 30);
select is(pg_temp.q('x5', pg_temp.auth('lvk4abcdefghij', 'usage:read'))::jsonb ->> 'code', 'rate_limited', 'E1 the 61st request of the workspace is refused with 429');
select is(pg_temp.limited('lvk4abcdefghij'), 1, 'E2 and counted for the key that sent it');

create function pg_temp.logit(p_gate text, p_n integer) returns integer language sql as $$
  select count(*)::integer from (select pg_temp.q('x5', format($q$select public.developer_live_log_add(%L, 'lead_refused', 'enquiry_follow_up', %L, null, null)::text$q$, pg_temp.h('lvk1abcdefghij'), p_gate)) from generate_series(1, p_n)) s
$$;
-- ---- F: repeated invalid input suspends (thirty in a minute), a bulk request's own refusals do not
delete from integrations.developer_live_log;
select is(pg_temp.logit('invalid', 29), 29, 'F0 29 refused leads are logged');
select is(pg_temp.status(), 'enabled:', 'F1 twenty-nine invalid leads in a minute: not suspended');
select pg_temp.logit('bulk_invalid', 100);
select is(pg_temp.status(), 'enabled:', 'F2 a hundred refusals inside bulk requests do not count');
select pg_temp.logit('sensitive_field', 1);
select is(pg_temp.status(), 'suspended:anomaly_auth', 'F3 the thirtieth in a minute suspends, with the reason anomaly_auth');
select app.operator_developer_live_clear(tests.tid('a'));
select is(pg_temp.enable('a_owner'), 'enabled', 'F4 cleared and enabled again');
delete from integrations.developer_live_log;

-- ---- G: bulk: all or nothing
delete from integrations.developer_api_usage;
select is(pg_temp.q('x5', format($q$select public.developer_bulk_reserve(%L, 100)::text$q$, pg_temp.h('lvk1abcdefghij')))::jsonb ->> 'items_left', '100', 'G1 a batch of 100 fits a budget of 200');
select is(pg_temp.q('x5', format($q$select public.developer_bulk_reserve(%L, 100)::text$q$, pg_temp.h('lvk1abcdefghij')))::jsonb ->> 'items_left', '0', 'G2 and a second one to the exact limit');
select is(pg_temp.q('x5', format($q$select public.developer_bulk_reserve(%L, 1)::text$q$, pg_temp.h('lvk1abcdefghij')))::jsonb ->> 'code', 'rate_limited', 'G3 one more in the same minute is refused');
select ok((pg_temp.q('x5', format($q$select public.developer_bulk_reserve(%L, 1)::text$q$, pg_temp.h('lvk1abcdefghij')))::jsonb ->> 'retry_after')::integer between 1 and 60, 'G4 with a retry_after');
select is((select items from integrations.developer_api_usage u join public.developer_api_keys k on k.id = u.key_id where k.key_hash = pg_temp.h('lvk1abcdefghij') and u.minute = date_trunc('minute', now())), 200, 'G5 nothing partial was added by the refused one');
select is(pg_temp.status(), 'enabled:', 'G6 a refused batch is not punished once');
delete from integrations.developer_api_usage;
select is(pg_temp.q('x5', format($q$select public.developer_bulk_reserve(%L, 101)::text$q$, pg_temp.h('lvk1abcdefghij')))::jsonb ->> 'code', 'bulk_too_large', 'G7 more than 100 in one batch is refused for good');
select is(pg_temp.q('x5', format($q$select public.developer_bulk_reserve(%L, 0)::text$q$, pg_temp.h('lvk1abcdefghij')))::jsonb ->> 'code', 'bulk_too_large', 'G8 so is an empty one');
select app.operator_developer_live_bulk_set(tests.tid('a'), 50);
select is(pg_temp.q('x5', format($q$select public.developer_bulk_reserve(%L, 60)::text$q$, pg_temp.h('lvk1abcdefghij')))::jsonb ->> 'code', 'bulk_too_large', 'G9 the operator can lower the budget: a batch above it can never fit (not a retry)');
select app.operator_developer_live_bulk_set(tests.tid('a'), 200);
select is(pg_temp.mk('lvk5abcdefghij', 'live', '{leads:write}'), 'live', 'G10a a third live key');
select is(pg_temp.q('x5', format($q$select public.developer_bulk_reserve(%L, 100)::text$q$, pg_temp.h('lvk1abcdefghij')))::jsonb ->> 'ok', 'true', 'G10 back to 200: it fits');
select is(pg_temp.q('x5', format($q$select public.developer_bulk_reserve(%L, 100)::text$q$, pg_temp.h('lvk1abcdefghij')))::jsonb ->> 'ok', 'true', 'G11 key one is at 200');
select is(pg_temp.q('x5', format($q$select public.developer_bulk_reserve(%L, 100)::text$q$, pg_temp.h('lvk4abcdefghij')))::jsonb ->> 'ok', 'true', 'G12 key two has its own budget');
select is(pg_temp.q('x5', format($q$select public.developer_bulk_reserve(%L, 100)::text$q$, pg_temp.h('lvk4abcdefghij')))::jsonb ->> 'ok', 'true', 'G12b key two to 200: the workspace is at 400');
select is(pg_temp.q('x5', format($q$select public.developer_bulk_reserve(%L, 1)::text$q$, pg_temp.h('lvk5abcdefghij')))::jsonb ->> 'code', 'rate_limited', 'G13 the workspace as a whole is capped at twice a key''s budget: key three is refused though it has used nothing');
select is(pg_temp.q('x5', format($q$select public.developer_bulk_reserve(%L, 100)::text$q$, pg_temp.h('tstkey0000test')))::jsonb ->> 'ok', 'true', 'G14 a test key has its own budget and does not eat the live one');
select is(pg_temp.q('x5', format($q$select public.developer_bulk_reserve(%L, 5)::text$q$, pg_temp.h('nosuchkey')))::jsonb ->> 'code', 'invalid_key', 'G15 an unknown key');
update public.developer_live_access set status = 'suspended', suspended_at = now(), suspended_reason = 'operator' where tenant_id = tests.tid('a');
select is(pg_temp.q('x5', format($q$select public.developer_bulk_reserve(%L, 5)::text$q$, pg_temp.h('lvk1abcdefghij')))::jsonb ->> 'code', 'live_suspended', 'G16 a suspended workspace cannot reserve (the same live checks as the door)');
select app.operator_developer_live_clear(tests.tid('a'));
select ok(pg_temp.q('a_owner', format($q$select public.developer_bulk_reserve(%L, 5)::text$q$, pg_temp.h('lvk1abcdefghij'))) like 'ERR:%', 'G17 a signed-in person cannot call it');

-- ---- H: the clean-up knows the new counter
delete from integrations.developer_live_limited;
insert into integrations.developer_live_limited (key_id, minute, n) select k.id, now() - interval '41 days', 3 from public.developer_api_keys k where k.key_hash = pg_temp.h('lvk1abcdefghij');
select pg_temp.q('x5', 'select public.scheduler_developer_live_purge()::text');
select is((select count(*) from integrations.developer_live_limited), 0::bigint, 'H1 the purge removes counters older than 40 days');

select * from finish();
rollback;
