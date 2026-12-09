-- Migration 20261231997892: the delivery claim takes workspaces in turns, and gives the worker nothing for an erased workspace.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.open_gate('a');
select tests.open_gate('b');
select app.operator_register_scheduler('Outsider@test.local');
insert into public.crm_connections (id, tenant_id, type, events, created_by) values
  ('00000000-0000-4000-8000-0000000000a1', tests.tid('a'), 'zoho_crm', array['lead.created'], tests.uid('a_owner')),
  ('00000000-0000-4000-8000-0000000000b1', tests.tid('b'), 'zoho_crm', array['lead.created'], tests.uid('b_owner'));
create function pg_temp.w(p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid('outsider'), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.claimed(p_limit int) returns text language sql as $$
  select pg_temp.w(format($q$select coalesce((select string_agg(t, ',' order by t) from (select case x ->> 'tenant_id' when %L then 'a' else 'b' end as t from jsonb_array_elements(public.crm_deliveries_claim(%s)) x) s), '')$q$, tests.tid('a'), p_limit))
$$;

-- workspace a queues five leads, then workspace b one
insert into public.leads (id, tenant_id, source) select ('00000000-0000-4000-8000-0000000e00a' || n)::uuid, tests.tid('a'), 'website_form' from generate_series(1, 5) n;
insert into public.leads (id, tenant_id, source) values ('00000000-0000-4000-8000-0000000e00b1', tests.tid('b'), 'website_form');
update public.crm_deliveries set next_attempt_at = now() - interval '2 minutes' where tenant_id = tests.tid('a');
update public.crm_deliveries set next_attempt_at = now() - interval '1 minute' where tenant_id = tests.tid('b');

select is(pg_temp.claimed(3), 'a,a,b', 'A1 each workspace gets a turn before any gets a second one');
select is(pg_temp.claimed(10), 'a,a,a', 'A2 what is left is claimed as before');

-- B: an erased workspace
update public.crm_deliveries set claimed_until = null, status = 'pending';
insert into public.erasure_requests (id, tenant_id, scope, status, requested_by, execute_after, executed_at)
values ('00000000-0000-4000-8000-0000000000e1', tests.tid('a'), 'tenant', 'executed', tests.uid('a_owner'), now(), now());
select is(pg_temp.claimed(10), 'b', 'B1 nothing is pushed for an erased workspace');
update public.crm_connections set pull_on = true, pull_since = now() - interval '1 day';
select is(pg_temp.w($q$select jsonb_array_length(public.scheduler_crm_pull_due(10))::text$q$), '1', 'B2 and nothing is read for it');
update public.crm_connections set created_at = now() + interval '1 second' where tenant_id = tests.tid('a');
select is(pg_temp.w($q$select jsonb_array_length(public.scheduler_crm_pull_due(10))::text$q$), '2', 'B3 a connection made after the erasure works');

select ok(not has_function_privilege('authenticated', 'app.crm_workspace_erased(uuid, timestamptz)', 'execute'), 'C1 the helper is not for a signed-in person');
select * from finish();
rollback;
