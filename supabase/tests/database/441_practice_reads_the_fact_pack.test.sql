-- Migration 20261231998660: typed practice reads the same fact pack as a call. public.phone_fact_pack answers the phone server's account AND this workspace's own Owner or Admin; nobody else.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('outsider@test.local');

create function pg_temp.w(p_sql text, p_user text) returns text language plpgsql as $$
begin return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.notes(p_tenant text, p_user text) returns text language sql as $$
  select pg_temp.w(format($q$select coalesce((public.phone_fact_pack(%L)) ->> 'notes', 'none')$q$, tests.tid(p_tenant)), p_user) $$;

set local session_replication_role = replica;   -- test data
insert into public.assistant_context_versions (tenant_id, version, notes, change) values (tests.tid('a'), 1, 'We sell silk sarees.', 'added'), (tests.tid('b'), 1, 'Tenant B only.', 'added');
set local session_replication_role = origin;

select is(pg_temp.notes('a', 'outsider'), 'We sell silk sarees.', 'A1: the phone server''s account still reads it');
select is(pg_temp.notes('a', 'a_owner'), 'We sell silk sarees.', 'A2: the workspace''s own Owner reads it (practice)');
select is(pg_temp.notes('a', 'a_admin'), 'We sell silk sarees.', 'A3: and its Admin');
select is(pg_temp.notes('b', 'a_owner'), 'ERR:42501', 'B1: never another workspace''s pack');
select ok(pg_temp.notes('a', 'a_sales') like 'ERR:%', 'B2: a Sales member is refused');
select ok(pg_temp.notes('a', 'a_viewer') like 'ERR:%', 'B3: a Viewer is refused');
select ok(pg_temp.notes('a', 'anon') like 'ERR:%', 'B4: nobody signed out');

select * from finish();
rollback;
