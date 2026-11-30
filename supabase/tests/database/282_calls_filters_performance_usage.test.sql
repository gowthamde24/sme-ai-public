-- IA step 1, part 2 (migration 20261231992795): the Calls list buckets and statuses with their counts, the performance summary (qualified rate, never reached, callbacks, speed to first call, attempts,
-- the funnel, by day; honest nulls) and usage by AI employee with the runway. Row-level security and roles decide who may read.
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
insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid('k1'), tests.tid('a'), tests.rid('co1'), 'Ravi Kumar', '+91 98765 43210'), (tests.rid('k2'), tests.tid('a'), tests.rid('co1'), 'Anitha R', '+91 98765 11111'),
  (tests.rid('k3'), tests.tid('a'), tests.rid('co1'), 'Suresh', '+91 98765 22222');
insert into public.leads (id, tenant_id, company_id, contact_id, created_at) values
  (tests.rid('l1'), tests.tid('a'), tests.rid('co1'), tests.rid('k1'), now() - interval '2 days'),
  (tests.rid('l2'), tests.tid('a'), tests.rid('co1'), tests.rid('k2'), now() - interval '2 days'),
  (tests.rid('l3'), tests.tid('a'), tests.rid('co1'), tests.rid('k3'), now() - interval '2 days');
-- lead 1: dialed 60 s after it arrived, answered, qualified (interested) on the first try, visit booked
-- lead 2: three unanswered dials: never reached
-- lead 3: answered, asked for a call back
-- plus an incoming call nobody answered (missed), a general incoming call (answered) and a sandbox test call
insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, simulated, state, purpose, contact_id, lead_id, created_at, answered_at, ended_at, duration_s, category, outcome, cost_paise) values
  (tests.rid('c1'), tests.tid('a'), 'outbound', 'exotel', false, false, 'completed', 'sales_followup', tests.rid('k1'), tests.rid('l1'), now() - interval '2 days' + interval '60 seconds', now() - interval '2 days' + interval '70 seconds', now() - interval '2 days' + interval '190 seconds', 120, 'visit_booked', 'positive', 300),
  (tests.rid('c2'), tests.tid('a'), 'outbound', 'exotel', false, false, 'no_answer', 'sales_followup', tests.rid('k2'), tests.rid('l2'), now() - interval '2 days' + interval '100 seconds', null, now() - interval '2 days' + interval '130 seconds', null, null, 'no_answer', 0),
  (tests.rid('c3'), tests.tid('a'), 'outbound', 'exotel', false, false, 'no_answer', 'sales_followup', tests.rid('k2'), tests.rid('l2'), now() - interval '1 day', null, now() - interval '1 day' + interval '30 seconds', null, null, 'no_answer', 0),
  (tests.rid('c4'), tests.tid('a'), 'outbound', 'exotel', false, false, 'busy', 'sales_followup', tests.rid('k2'), tests.rid('l2'), now() - interval '3 hours', null, now() - interval '3 hours' + interval '20 seconds', null, null, 'no_answer', 0),
  (tests.rid('c5'), tests.tid('a'), 'outbound', 'exotel', false, false, 'completed', 'sales_followup', tests.rid('k3'), tests.rid('l3'), now() - interval '1 day', now() - interval '1 day' + interval '9 seconds', now() - interval '1 day' + interval '69 seconds', 60, 'call_back_later', 'unclear', 150),
  (tests.rid('c6'), tests.tid('a'), 'inbound', 'exotel', false, false, 'no_answer', 'inbound', tests.rid('k1'), tests.rid('l1'), now() - interval '5 hours', null, now() - interval '5 hours' + interval '20 seconds', null, null, 'no_answer', 0),
  (tests.rid('c7'), tests.tid('a'), 'inbound', 'exotel', false, false, 'completed', null, tests.rid('k1'), tests.rid('l1'), now() - interval '4 hours', now() - interval '4 hours' + interval '5 seconds', now() - interval '4 hours' + interval '65 seconds', 60, 'interested', 'positive', 100),
  (tests.rid('c8'), tests.tid('a'), 'outbound', 'sandbox', true, true, 'completed', 'sales_followup', tests.rid('k1'), tests.rid('l1'), now() - interval '1 hour', now() - interval '1 hour' + interval '5 seconds', now() - interval '1 hour' + interval '35 seconds', 30, 'interested', 'positive', 0);

-- A. the buckets and statuses
select is(pg_temp.sc('a_owner', format($q$select (public.phone_calls_counts(%L)->'buckets'->>'all')$q$, tests.tid('a'))), '8', 'A1 all calls are counted');
select is(pg_temp.sc('a_owner', format($q$select (public.phone_calls_counts(%L)->'buckets'->>'incoming')$q$, tests.tid('a'))), '2', 'A2 incoming');
select is(pg_temp.sc('a_owner', format($q$select (public.phone_calls_counts(%L)->'buckets'->>'outgoing')$q$, tests.tid('a'))), '6', 'A3 outgoing');
select is(pg_temp.sc('a_owner', format($q$select (public.phone_calls_counts(%L)->'buckets'->>'missed')$q$, tests.tid('a'))), '1', 'A4 missed: an incoming call nobody answered');
select is(pg_temp.sc('a_owner', format($q$select (public.phone_calls_counts(%L)->'buckets'->>'test')$q$, tests.tid('a'))), '1', 'A5 test: sandbox or simulated');
select is(pg_temp.sc('a_owner', format($q$select (public.phone_calls_counts(%L)->'buckets'->>'other')$q$, tests.tid('a'))), '2', 'A6 other: no sales or campaign purpose (a general call and an incoming call)');
select is(pg_temp.sc('a_owner', format($q$select (public.phone_calls_counts(%L)->'statuses'->>'no_answer')$q$, tests.tid('a'))), '4', 'A7 status no_answer');
select is(pg_temp.sc('a_owner', format($q$select (public.phone_calls_counts(%L)->'statuses'->>'completed')$q$, tests.tid('a'))), '4', 'A8 status completed');
select is(pg_temp.sc('a_owner', format($q$select jsonb_array_length(public.phone_calls_list(%L, 'all', 50, null, 'missed', null))::text$q$, tests.tid('a'))), '1', 'A9 the list filters by bucket');
select is(pg_temp.sc('a_owner', format($q$select jsonb_array_length(public.phone_calls_list(%L, 'all', 50, null, 'outgoing', 'no_answer'))::text$q$, tests.tid('a'))), '3', 'A10 bucket and status together');
select is(pg_temp.sc('a_owner', format($q$select jsonb_array_length(public.phone_calls_list(%L))::text$q$, tests.tid('a'))), '8', 'A11 no filter: all (the old call still works)');
select is(pg_temp.sc('a_owner', format($q$select public.phone_calls_list(%L, 'all', 50, null, 'weird', null)::text$q$, tests.tid('a'))) like 'ERR:%', true, 'A12 an unknown bucket is refused');
select is(pg_temp.sc('a_viewer', format($q$select public.phone_calls_counts(%L)::text$q$, tests.tid('a'))) like 'ERR:%', true, 'A13 a viewer may not read calls');
select is(pg_temp.sc('b_owner', format($q$select public.phone_calls_counts(%L)::text$q$, tests.tid('a'))) like 'ERR:%', true, 'A14 another workspace may not');

-- B. the performance summary (test calls left out unless asked for)
select is(pg_temp.sc('a_owner', format($q$select (public.performance_summary(%L, 30)->'calls'->>'total')$q$, tests.tid('a'))), '7', 'B1 seven real calls');
select is(pg_temp.sc('a_owner', format($q$select (public.performance_summary(%L, 30, true)->'calls'->>'total')$q$, tests.tid('a'))), '8', 'B2 eight with the test call');
select is(pg_temp.sc('a_owner', format($q$select (public.performance_summary(%L, 30)->'calls'->>'answered')$q$, tests.tid('a'))), '3', 'B3 three answered');
select is(pg_temp.sc('a_owner', format($q$select (public.performance_summary(%L, 30)->'calls'->>'qualified')$q$, tests.tid('a'))), '2', 'B4 two qualified (visit_booked, interested)');
select is(pg_temp.sc('a_owner', format($q$select (public.performance_summary(%L, 30)->'calls'->>'qualified_rate')$q$, tests.tid('a'))), '0.6667', 'B5 qualified rate = qualified / answered');
select is(pg_temp.sc('a_owner', format($q$select (public.performance_summary(%L, 30)->'calls'->>'callbacks')$q$, tests.tid('a'))), '1', 'B6 one callback');
select is(pg_temp.sc('a_owner', format($q$select (public.performance_summary(%L, 30)->>'never_reached')$q$, tests.tid('a'))), '1', 'B7 lead 2: three unanswered dials, never reached');
select is(pg_temp.sc('a_owner', format($q$select (public.performance_summary(%L, 30)->>'speed_to_first_call_median_s')$q$, tests.tid('a'))), '100', 'B8 median seconds from lead to first dial (60, 100, 3 days... the middle one)');
select is(pg_temp.sc('a_owner', format($q$select (public.performance_summary(%L, 30)->>'avg_attempts_to_reach')$q$, tests.tid('a'))), '1.00', 'B9 both reached leads were reached on the first try');
select is(pg_temp.sc('a_owner', format($q$select (public.performance_summary(%L, 30)->'funnel')::text$q$, tests.tid('a')))::jsonb, '{"answered": 2, "dialed": 3, "qualified": 1, "received": 4, "visit_booked": 1}'::jsonb, 'B10 the funnel: 4 received (one fixture lead was never dialed), 3 dialed, 2 answered, 1 qualified, 1 visit booked');
select is(pg_temp.sc('a_owner', format($q$select jsonb_array_length(public.performance_summary(%L, 7)->'by_day')::text$q$, tests.tid('a'))), '7', 'B11 one row per day');
select is(pg_temp.sc('a_owner', format($q$select (public.performance_summary(%L, 30)->'calls'->>'qualified_rate')$q$, tests.tid('b'))) like 'ERR:%', true, 'B12 another workspace may not');
select is(pg_temp.sc('b_owner', format($q$select (public.performance_summary(%L, 30)->'calls'->>'qualified_rate')$q$, tests.tid('b'))), null, 'B13 a workspace with no calls: the rate is null, not zero');
select is(pg_temp.sc('a_owner', format($q$select public.performance_summary(%L, 14)::text$q$, tests.tid('a'))), 'ERR:22023', 'B14 only 7, 30 or 90 days');
select is(pg_temp.sc('a_viewer', format($q$select public.performance_summary(%L, 30)::text$q$, tests.tid('a'))) like 'ERR:%', true, 'B15 a viewer may not');

-- C. usage by employee and the runway
insert into pricing.usage (tenant_id, kind, ref, half_minutes, included_half, charged_paise, at) values
  (tests.tid('a'), 'call', tests.rid('c1'), 4, 0, 300, now() - interval '2 days'),
  (tests.tid('a'), 'call', tests.rid('c5'), 2, 0, 150, now() - interval '1 day'),
  (tests.tid('a'), 'call', tests.rid('c7'), 2, 0, 100, now() - interval '4 hours'),
  (tests.tid('a'), 'search', gen_random_uuid(), 2, 0, 50, now() - interval '3 hours');
insert into pricing.wallet_lots (tenant_id, source, ref, amount_paise, remaining_paise, expires_at) values (tests.tid('a'), 'topup', 'pay_282', 100000, 99400, now() + interval '80 days');
select is(pg_temp.sc('a_owner', format($q$select (public.billing_usage_by_employee(%L, 30)->>'total_spent_paise')$q$, tests.tid('a'))), '600', 'C1 total spent in the window');
select is(pg_temp.sc('a_owner', format($q$select (public.billing_usage_by_employee(%L, 30)->'employees'->0->>'calls')$q$, tests.tid('a'))), '3', 'C2 untagged calls belong to the default employee');
select is(pg_temp.sc('a_owner', format($q$select (public.billing_usage_by_employee(%L, 30)->'employees'->0->>'avg_paise_per_call')$q$, tests.tid('a'))), '183', 'C3 average per call = 550 / 3 rounded');
select is(pg_temp.sc('a_owner', format($q$select (public.billing_usage_by_employee(%L, 30)->'employees'->0->>'avg_call_seconds')$q$, tests.tid('a'))), '80', 'C4 average call length');
select is(pg_temp.sc('a_owner', format($q$select (public.billing_usage_by_employee(%L, 30)->'employees'->0->>'minutes')$q$, tests.tid('a'))), '4.0', 'C5 minutes');
select is(pg_temp.sc('a_owner', format($q$select (public.billing_usage_by_employee(%L, 30)->'employees'->0->>'share')$q$, tests.tid('a'))), '0.9167', 'C6 share of the spend');
select is(pg_temp.sc('a_owner', format($q$select (public.billing_usage_by_employee(%L, 30)->'searches'->>'spent_paise')$q$, tests.tid('a'))), '50', 'C7 searches are their own row');
select is(pg_temp.sc('a_owner', format($q$select (public.billing_usage_by_employee(%L, 7)->>'runway_days')$q$, tests.tid('a'))), '2319', 'C8 runway = balance 99,400 / (14-day spend 600 / 14), rounded down');
select is(pg_temp.sc('a_owner', format($q$select (public.billing_usage_by_employee(%L, 7)->>'spent_24h_paise')$q$, tests.tid('a'))), '300', 'C9 spent in 24 hours (150 + 100 + the 50 search)');
select is(pg_temp.sc('a_owner', format($q$select (public.billing_usage_by_employee(%L, 7)->>'calls_30d')$q$, tests.tid('a'))), '3', 'C10 calls in 30 days');
select is(pg_temp.sc('a_owner', format($q$select (public.billing_usage_by_employee(%L, 7)->'last_top_up'->>'amount_paise')$q$, tests.tid('a'))), '100000', 'C11 the last top-up');
select is(pg_temp.sc('b_owner', format($q$select (public.billing_usage_by_employee(%L, 7)->>'runway_days')$q$, tests.tid('b'))), null, 'C12 no spend: no runway, null');
select is(pg_temp.sc('a_sales', format($q$select public.billing_usage_by_employee(%L, 7)::text$q$, tests.tid('a'))) like 'ERR:%', true, 'C13 sales may not read the spend');
select is(pg_temp.sc('a_owner', format($q$select public.billing_usage_by_employee(%L, 5)::text$q$, tests.tid('a'))), 'ERR:22023', 'C14 only 7, 30 or 90 days');

select * from finish();
rollback;
