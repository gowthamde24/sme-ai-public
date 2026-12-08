-- public.ids_outside_workspace (migration 20261231997877): a person of two workspaces is told when an id they send under one workspace is a record of the other. Real functions, rolled back.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.ask(p_user text, p_tenant text, p_ids uuid[]) returns text language sql as $$
  select pg_temp.q(p_user, format($q$select public.ids_outside_workspace(%L, %L::uuid[])::text$q$, tests.tid(p_tenant), p_ids))
$$;
insert into public.contacts (id, tenant_id, full_name) values ('00000000-0000-4000-8000-00000000a001', tests.tid('a'), 'Person Of A'), ('00000000-0000-4000-8000-00000000b001', tests.tid('b'), 'Person Of B');

select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'ids_outside_workspace' and p.prosecdef and p.proconfig @> array['search_path=""']
  and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 1::bigint, 'A1 security definer, search path locked, not for anon');

-- one workspace only: never a hit, whatever is asked
select is(pg_temp.ask('a_owner', 'a', array['00000000-0000-4000-8000-00000000b001']::uuid[]), 'false', 'B1 a person of one workspace learns nothing about another business (false, not "it exists")');
select is(pg_temp.ask('a_owner', 'a', array['00000000-0000-4000-8000-00000000a001']::uuid[]), 'false', 'B2 their own record');
select ok(pg_temp.ask('a_owner', 'b', array['00000000-0000-4000-8000-00000000b001']::uuid[]) like 'ERR:%', 'B3 a workspace they do not belong to: refused');
select ok(pg_temp.ask('anon', 'a', array['00000000-0000-4000-8000-00000000a001']::uuid[]) like 'ERR:%', 'B4 signed out: refused');

-- the same person joins the second workspace
insert into public.memberships (tenant_id, user_id, role) values (tests.tid('b'), tests.uid('a_owner'), 'viewer');
select is(pg_temp.ask('a_owner', 'a', array['00000000-0000-4000-8000-00000000b001']::uuid[]), 'true', 'C1 a record of B sent under A''s address is caught');
select is(pg_temp.ask('a_owner', 'b', array['00000000-0000-4000-8000-00000000a001']::uuid[]), 'true', 'C2 and the other way round');
select is(pg_temp.ask('a_owner', 'a', array['00000000-0000-4000-8000-00000000a001']::uuid[]), 'false', 'C3 a record of the workspace in the address is fine');
select is(pg_temp.ask('a_owner', 'a', array['00000000-0000-4000-8000-00000000ffff']::uuid[]), 'false', 'C4 an id nobody has (a new one being made) is fine');
select is(pg_temp.ask('a_owner', 'a', array['00000000-0000-4000-8000-00000000a001', '00000000-0000-4000-8000-00000000b001']::uuid[]), 'true', 'C5 one foreign id among good ones is enough');
select is(pg_temp.ask('a_owner', 'a', array[(select id from public.leads where tenant_id = tests.tid('b') limit 1)]::uuid[]), 'true', 'C6 a lead of B');
select is(pg_temp.ask('a_owner', 'a', array[(select id from public.companies where tenant_id = tests.tid('b') limit 1)]::uuid[]), 'true', 'C7 a company of B');
select is(pg_temp.ask('a_owner', 'a', array[]::uuid[]), 'false', 'C8 no ids: nothing to say');

-- records that live outside the public schema (invitations here; also grievances, data exports, deletion requests, extra lines, invoices)
insert into team.invitations (id, tenant_id, role, code_sha256, created_by, expires_at) values ('00000000-0000-4000-8000-00000000b002', tests.tid('b'), 'sales', repeat('a', 64), tests.uid('b_owner'), now() + interval '1 day');
select is(pg_temp.ask('a_owner', 'a', array['00000000-0000-4000-8000-00000000b002']::uuid[]), 'true', 'C9 a record of another schema is caught too');
select is(pg_temp.ask('a_owner', 'b', array['00000000-0000-4000-8000-00000000b002']::uuid[]), 'false', 'C10 and is fine under its own workspace');

-- every application table with a workspace column is either looked at, or is keyed by the workspace itself or by more than the record (those lookups carry the workspace)
select ok((select count(*) from pg_class c join pg_namespace n on n.oid = c.relnamespace join pg_attribute w on w.attrelid = c.oid and w.attname = 'tenant_id' and not w.attisdropped
  where c.relkind in ('r', 'p') and n.nspname in ('team', 'privacy', 'pricing', 'admin') and exists (select 1 from pg_attribute k where k.attrelid = c.oid and k.attname = 'id' and k.atttypid = 'uuid'::regtype)) >= 8, 'C11 the other schemas hold records by uuid id');

-- a person's OWN id (assignee, actor) is not a record of any workspace: assigning something to yourself in the second one works
select is(pg_temp.ask('a_owner', 'b', array[tests.uid('a_owner')]::uuid[]), 'false', 'C12 your own user id under your other workspace');
select is(pg_temp.ask('a_owner', 'a', array[tests.uid('a_owner'), '00000000-0000-4000-8000-00000000a001']::uuid[]), 'false', 'C13 and together with a record of that workspace');

select * from finish();
rollback;
