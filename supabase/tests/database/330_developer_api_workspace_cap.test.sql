-- Developer API, a per-workspace request cap (migration 20261231997100): 60 a minute per key AND 120 a minute for the whole workspace. A catalog, the per-key limit, the workspace limit, another workspace, the answer shape.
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
create function pg_temp.auth(p_key text) returns text language sql as $$ select format($q$select public.developer_api_auth(%L, 'leads:write', null)::text$q$, pg_temp.h(p_key)) $$;
create function pg_temp.fill(p_key text, p_n integer) returns void language sql as $$
  insert into integrations.developer_api_usage (key_id, tenant_id, minute, n)
  select id, tenant_id, date_trunc('minute', now()), p_n from public.developer_api_keys where key_hash = pg_temp.h(p_key)
  on conflict (key_id, minute) do update set n = excluded.n
$$;

insert into public.developer_api_keys (tenant_id, name, key_hash, prefix, last4, scopes, created_by) values
  (tests.tid('a'), 'A1', pg_temp.h('ka1'), 'sk_test_aa01', 'wxyz', array['leads:write'], tests.uid('a_owner')),
  (tests.tid('a'), 'A2', pg_temp.h('ka2'), 'sk_test_aa02', 'wxyz', array['leads:write'], tests.uid('a_owner')),
  (tests.tid('a'), 'A3', pg_temp.h('ka3'), 'sk_test_aa03', 'wxyz', array['leads:write'], tests.uid('a_owner')),
  (tests.tid('b'), 'B1', pg_temp.h('kb1'), 'sk_test_bb01', 'wxyz', array['leads:write'], tests.uid('b_owner'));

-- ---- A: the answer for a key under both limits keeps its shape
select is((pg_temp.q('x5', pg_temp.auth('kb1'))::jsonb - 'tenant_id' - 'key_id')::text, '{"ok": true, "mode": "test", "name": "B1", "remaining": 59}', 'A1 the answer of a key under both limits has the same shape as before (plus the key''s mode since 997200)');
select is(pg_temp.q('x5', pg_temp.auth('ka1'))::jsonb ->> 'remaining', '59', 'A2 ... and counts down per key');
delete from integrations.developer_api_usage;

-- ---- B: the per-key limit is unchanged
select pg_temp.fill('ka1', 60);
select is(pg_temp.q('x5', pg_temp.auth('ka1'))::jsonb ->> 'code', 'rate_limited', 'B1 the 61st call on one key in a minute is refused');
select ok((pg_temp.q('x5', pg_temp.auth('ka1'))::jsonb ->> 'retry_after')::integer between 1 and 60, 'B2 ... with a wait of 1 to 60 seconds');
delete from integrations.developer_api_usage;

-- ---- C: the workspace limit: two keys at 60 each is 120, the next call from a THIRD key of the same workspace is the 121st
select pg_temp.fill('ka1', 60);
select pg_temp.fill('ka2', 59);
select is(pg_temp.q('x5', pg_temp.auth('ka2'))::jsonb ->> 'ok', 'true', 'C1 the 120th call of the workspace in a minute still passes');
select is(pg_temp.q('x5', pg_temp.auth('ka3'))::jsonb ->> 'code', 'rate_limited', 'C2 the 121st, from another key of the same workspace, is refused');
select ok((pg_temp.q('x5', pg_temp.auth('ka3'))::jsonb ->> 'retry_after')::integer between 1 and 60, 'C3 ... with a wait of 1 to 60 seconds');

-- ---- D: another workspace is not affected, and an invalid key still says so
select is(pg_temp.q('x5', pg_temp.auth('kb1'))::jsonb ->> 'ok', 'true', 'D1 another workspace is not affected by the first one''s minute');
select is(pg_temp.q('x5', pg_temp.auth('nope'))::jsonb ->> 'code', 'invalid_key', 'D2 an unknown key is still invalid_key');
select is(pg_temp.q('a_owner', pg_temp.auth('ka3')), 'ERR:42501', 'D3 a signed-in person still does not use the program door');

-- ---- E: the next minute starts clean
delete from integrations.developer_api_usage;
select is(pg_temp.q('x5', pg_temp.auth('ka3'))::jsonb ->> 'ok', 'true', 'E1 with the minute''s counters gone the same key passes');
select * from finish();
rollback;
