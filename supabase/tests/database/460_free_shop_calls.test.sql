-- A billing-exempt workspace's calls and minutes in billing_usage_by_employee (migration 20261231998798): from its real calls, never a test call; everyone else as before.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.open_gate('a');

create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.u(p_user text, p_days integer, p_path text[]) returns text language sql as $$
  select pg_temp.sc(p_user, format('select public.billing_usage_by_employee(%L, %s) #>> %L', tests.tid('a'), p_days, p_path)) $$;

insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, simulated, state, purpose, created_at, answered_at, ended_at, duration_s, cost_paise) values
  (tests.rid('c1'), tests.tid('a'), 'inbound', 'exotel', false, false, 'completed', 'inbound', now() - interval '2 days', now() - interval '2 days', now() - interval '2 days' + interval '125 seconds', 125, 0),
  (tests.rid('c2'), tests.tid('a'), 'inbound', 'exotel', false, false, 'completed', 'inbound', now() - interval '20 days', now() - interval '20 days', now() - interval '20 days' + interval '10 seconds', 10, 0),
  (tests.rid('c3'), tests.tid('a'), 'inbound', 'exotel', false, false, 'completed', 'inbound', now() - interval '60 days', now() - interval '60 days', now() - interval '60 days' + interval '60 seconds', 60, 0),
  (tests.rid('c4'), tests.tid('a'), 'inbound', 'exotel', false, false, 'no_answer', 'inbound', now() - interval '1 day', null, now() - interval '1 day' + interval '20 seconds', null, 0),
  (tests.rid('c5'), tests.tid('a'), 'outbound', 'sandbox', true, true, 'completed', 'sales_followup', now() - interval '1 day', now() - interval '1 day', now() - interval '1 day' + interval '300 seconds', 300, 0);
insert into pricing.usage (tenant_id, kind, ref, half_minutes, included_half, charged_paise, at) values (tests.tid('a'), 'call', tests.rid('c1'), 5, 0, 1125, now() - interval '2 days');

-- A. a shop that pays: the charged calls, as before
select is(pg_temp.u('a_owner', 30, '{calls_from}'), 'charges', 'A1 a paying shop: from the charges');
select is(pg_temp.u('a_owner', 30, '{employees,0,calls}'), '1', 'A2 only the charged call');
select is(pg_temp.u('a_owner', 30, '{employees,0,minutes}'), '2.5', 'A3 its minutes');
select is(pg_temp.u('a_owner', 30, '{employees,0,avg_paise_per_call}'), '1125', 'A4 its average cost');
select is(pg_temp.u('a_owner', 30, '{calls_30d}'), '1', 'A5 calls in 30 days: the charged one');

-- B. the same shop made free: its real calls
select app.operator_billing_exempt(tests.tid('a'), true);
select is(pg_temp.u('a_owner', 30, '{calls_from}'), 'calls', 'B1 a free shop: from its calls');
select is(pg_temp.u('a_owner', 30, '{employees,0,calls}'), '2', 'B2 two answered calls in 30 days: not the missed one, not the test call');
select is(pg_temp.u('a_owner', 30, '{employees,0,minutes}'), '3.0', 'B3 125 s = 5 half minutes, 10 s = 1: 3 minutes, counted as a paying shop''s');
select is(pg_temp.u('a_owner', 30, '{employees,0,avg_call_seconds}'), '68', 'B4 the average length');
select is(pg_temp.u('a_owner', 30, '{employees,0,avg_paise_per_call}'), null, 'B5 no average cost: free calls cost nothing');
select is(pg_temp.u('a_owner', 30, '{employees,0,spent_paise}'), '1125', 'B6 what was charged before it became free stays');
select is(pg_temp.u('a_owner', 7, '{employees,0,calls}'), '1', 'B7 the period counts');
select is(pg_temp.u('a_owner', 90, '{employees,0,calls}'), '3', 'B8 90 days: three');
select is(pg_temp.u('a_owner', 7, '{calls_30d}'), '2', 'B9 calls in 30 days, whatever the period');

-- C. who may read is unchanged
select is(pg_temp.u('a_sales', 30, '{calls_30d}') like 'ERR:%', true, 'C1 sales may not');
select is(pg_temp.u('b_owner', 30, '{calls_30d}') like 'ERR:%', true, 'C2 another workspace may not');
select is(has_function_privilege('anon', 'public.billing_usage_by_employee(uuid,integer)', 'execute'), false, 'C3 anon may not');

select * from finish();
rollback;
