-- Migration 20261231997910: performance_summary gains `by_hour` (busiest hours): always 24 rows, India time hour 0 to 23, calls and answered; test calls are left out unless asked for;
-- the roles and every other key are unchanged.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.open_gate('a');

create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;

insert into public.companies (id, tenant_id, name, city) values (tests.rid('co1'), tests.tid('a'), 'Lakshmi Silks', 'Vijayawada');
insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid('k1'), tests.tid('a'), tests.rid('co1'), 'Ravi Kumar', '+91 98765 43210');
insert into public.leads (id, tenant_id, company_id, contact_id, created_at) values (tests.rid('l1'), tests.tid('a'), tests.rid('co1'), tests.rid('k1'), now() - interval '5 days');
-- two days ago at 04:30 UTC = 10:00 India (two calls, one answered), 09:30 UTC = 15:00 India (one answered call), 18:45 UTC = 00:15 India of the NEXT day (one unanswered call), and a sandbox call at 10:00 India
insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, simulated, state, purpose, contact_id, lead_id, created_at, answered_at, ended_at, duration_s, category, outcome, cost_paise) values
  (tests.rid('h1'), tests.tid('a'), 'outbound', 'exotel', false, false, 'completed', 'sales_followup', tests.rid('k1'), tests.rid('l1'), (date_trunc('day', now() at time zone 'UTC') - interval '2 days' + interval '4 hours 30 minutes') at time zone 'UTC',
     (date_trunc('day', now() at time zone 'UTC') - interval '2 days' + interval '4 hours 30 minutes 10 seconds') at time zone 'UTC', (date_trunc('day', now() at time zone 'UTC') - interval '2 days' + interval '4 hours 32 minutes') at time zone 'UTC', 110, 'interested', 'positive', 100),
  (tests.rid('h2'), tests.tid('a'), 'outbound', 'exotel', false, false, 'no_answer', 'sales_followup', tests.rid('k1'), tests.rid('l1'), (date_trunc('day', now() at time zone 'UTC') - interval '2 days' + interval '4 hours 40 minutes') at time zone 'UTC',
     null, (date_trunc('day', now() at time zone 'UTC') - interval '2 days' + interval '4 hours 41 minutes') at time zone 'UTC', null, null, 'no_answer', 0),
  (tests.rid('h3'), tests.tid('a'), 'inbound', 'exotel', false, false, 'completed', 'inbound', tests.rid('k1'), tests.rid('l1'), (date_trunc('day', now() at time zone 'UTC') - interval '2 days' + interval '9 hours 30 minutes') at time zone 'UTC',
     (date_trunc('day', now() at time zone 'UTC') - interval '2 days' + interval '9 hours 30 minutes 5 seconds') at time zone 'UTC', (date_trunc('day', now() at time zone 'UTC') - interval '2 days' + interval '9 hours 31 minutes') at time zone 'UTC', 55, 'interested', 'positive', 80),
  (tests.rid('h4'), tests.tid('a'), 'outbound', 'exotel', false, false, 'no_answer', 'sales_followup', tests.rid('k1'), tests.rid('l1'), (date_trunc('day', now() at time zone 'UTC') - interval '3 days' + interval '18 hours 45 minutes') at time zone 'UTC',
     null, (date_trunc('day', now() at time zone 'UTC') - interval '3 days' + interval '18 hours 46 minutes') at time zone 'UTC', null, null, 'no_answer', 0),
  (tests.rid('h5'), tests.tid('a'), 'outbound', 'sandbox', true, true, 'completed', 'sales_followup', tests.rid('k1'), tests.rid('l1'), (date_trunc('day', now() at time zone 'UTC') - interval '2 days' + interval '4 hours 50 minutes') at time zone 'UTC',
     (date_trunc('day', now() at time zone 'UTC') - interval '2 days' + interval '4 hours 50 minutes 5 seconds') at time zone 'UTC', (date_trunc('day', now() at time zone 'UTC') - interval '2 days' + interval '4 hours 51 minutes') at time zone 'UTC', 50, 'interested', 'positive', 0);

create function pg_temp.hour_cell(p_user text, p_tenant text, p_hour int, p_field text, p_test boolean default false) returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select (select e ->> %L from jsonb_array_elements(public.performance_summary(%L, 30, %L) -> 'by_hour') e where (e ->> 'hour')::int = %s)$q$, p_field, tests.tid(p_tenant), p_test, p_hour))
$$;

select is(pg_temp.sc('a_owner', format($q$select jsonb_array_length(public.performance_summary(%L, 30) -> 'by_hour')::text$q$, tests.tid('a'))), '24', 'A1 always 24 rows, zeros included');
select is(pg_temp.sc('a_owner', format($q$select (public.performance_summary(%L, 30) -> 'by_hour' -> 0 ->> 'hour') || ',' || (public.performance_summary(%L, 30) -> 'by_hour' -> 23 ->> 'hour')$q$, tests.tid('a'), tests.tid('a'))), '0,23', 'A2 hour 0 first, hour 23 last');
select is(pg_temp.hour_cell('a_owner', 'a', 10, 'calls'), '2', 'B1 two calls at 10:00 India (04:30 UTC); the sandbox call is left out');
select is(pg_temp.hour_cell('a_owner', 'a', 10, 'answered'), '1', 'B2 one of them was answered');
select is(pg_temp.hour_cell('a_owner', 'a', 15, 'calls') || ',' || pg_temp.hour_cell('a_owner', 'a', 15, 'answered'), '1,1', 'B3 an incoming answered call at 15:00 India (09:30 UTC)');
select is(pg_temp.hour_cell('a_owner', 'a', 0, 'calls') || ',' || pg_temp.hour_cell('a_owner', 'a', 0, 'answered'), '1,0', 'B4 18:45 UTC is 00:15 India: hour 0, not answered');
select is(pg_temp.hour_cell('a_owner', 'a', 3, 'calls') || ',' || pg_temp.hour_cell('a_owner', 'a', 3, 'answered'), '0,0', 'B5 a quiet hour is a row of zeros');
select is(pg_temp.hour_cell('a_owner', 'a', 10, 'calls', true), '3', 'B6 with include_test the sandbox call counts too');
select is(pg_temp.sc('a_owner', format($q$select (select sum((e ->> 'calls')::int) from jsonb_array_elements(public.performance_summary(%L, 30) -> 'by_hour') e)::text$q$, tests.tid('a'))),
          pg_temp.sc('a_owner', format($q$select (public.performance_summary(%L, 30) -> 'calls' ->> 'total')$q$, tests.tid('a'))), 'B7 the hours add up to the total of calls');
select is(pg_temp.sc('a_owner', format($q$select jsonb_array_length(public.performance_summary(%L, 7) -> 'by_day')::text$q$, tests.tid('a'))), '7', 'C1 the by_day rows are unchanged');
select is(pg_temp.sc('a_owner', format($q$select (public.performance_summary(%L, 30) ? 'funnel')::text$q$, tests.tid('a'))), 'true', 'C2 the other keys are still there');
select is(pg_temp.sc('a_sales', format($q$select jsonb_array_length(public.performance_summary(%L, 30) -> 'by_hour')::text$q$, tests.tid('a'))), '24', 'D1 Sales reads it');
select is(pg_temp.sc('a_viewer', format($q$select public.performance_summary(%L, 30)::text$q$, tests.tid('a'))) like 'ERR:%', true, 'D2 a viewer may not');
select is(pg_temp.sc('b_owner', format($q$select public.performance_summary(%L, 30)::text$q$, tests.tid('a'))) like 'ERR:%', true, 'D3 another workspace may not');
select is(pg_temp.sc('b_owner', format($q$select jsonb_array_length(public.performance_summary(%L, 30) -> 'by_hour')::text$q$, tests.tid('b'))), '24', 'D4 a workspace with no calls still gets 24 rows of zeros');

select * from finish();
rollback;
