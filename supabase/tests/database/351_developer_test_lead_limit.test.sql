-- Migration 20261231997890: a workspace holds a bounded number of TEST leads, by every door.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('x5@test.local');

create function pg_temp.q(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin
  perform tests.as_aal(p_aal);
  return tests.scalar_as(tests.uid(p_user), format(p_sql, tests.tid('a')));
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.h(p text) returns text language sql as $$ select encode(sha256(convert_to(p, 'UTF8')), 'hex') $$;
create function pg_temp.lead(p_name text, p_phone text) returns text language sql as $$
  select jsonb_build_object('name', p_name, 'phone', p_phone, 'consent', jsonb_build_object('given', true, 'text', 'I agree'), 'next_step', 'call')::text
$$;
create function pg_temp.add(p_idem text, p_phone text) returns text language sql as $$
  select pg_temp.q('x5', format($q$select public.developer_sandbox_lead_create(%L, %L, %L, %L::jsonb) ->> 'status'$q$, pg_temp.h('k1'), p_idem, pg_temp.h(p_idem), pg_temp.lead('Test ' || p_idem, p_phone)))
$$;

select is(app.developer_sandbox_lead_limit(), 5000, 'A1 the limit is 5,000');
select is(pg_temp.q('a_owner', format($q$select public.developer_key_create(%%L, 'Website', array['leads:write', 'leads:read', 'campaigns:write'], array[]::text[], %L, 'sk_test_ab12', 'wxyz') ->> 'prefix'$q$, pg_temp.h('k1'))), 'sk_test_ab12', 'A2 a key');

-- a small limit for the rest of this test (rolled back with it)
create or replace function app.developer_sandbox_lead_limit() returns integer language sql immutable set search_path = '' as $$ select 2 $$;
select is(pg_temp.add('i1', '+919800000001'), 'created', 'B1 the first');
select is(pg_temp.add('i2', '+919800000002'), 'created', 'B2 the second');
select is(pg_temp.add('i3', '+919800000003'), 'ERR:DL006', 'B3 one more than the limit: refused');
select is(pg_temp.add('i1', '+919800000001'), 'replayed', 'B4 a repeat of an accepted one still answers');
select is(pg_temp.q('x5', format($q$select public.developer_sandbox_campaign_create(%L, 'c1', %L, %L::jsonb) ->> 'status'$q$, pg_temp.h('k1'), pg_temp.h('c1'),
            jsonb_build_object('name', 'C', 'job_name', 'J', 'contacts', jsonb_build_array(pg_temp.lead('New', '+919800000004')::jsonb))::text)), 'ERR:DL006', 'B5 a campaign cannot add one either');
select is(pg_temp.q('x5', format($q$select public.developer_sandbox_campaign_create(%L, 'c2', %L, %L::jsonb) ->> 'status'$q$, pg_temp.h('k1'), pg_temp.h('c2'),
            jsonb_build_object('name', 'C', 'job_name', 'J', 'contacts', jsonb_build_array(pg_temp.lead('Same', '+919800000001')::jsonb))::text)), 'created', 'B6 a campaign of known numbers still works');
select is((select count(*)::text from public.developer_sandbox_leads where tenant_id = tests.tid('a')), '2', 'B7 two are held');

select * from finish();
rollback;
