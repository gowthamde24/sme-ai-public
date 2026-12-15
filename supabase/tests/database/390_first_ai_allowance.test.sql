-- The first AI allowance (migration 20261231998100): a workspace on the new-workspace plan that signed up after launch and has made no top-up has Rs 5 a day and Rs 50 a month; after a top-up the pay-per-use
-- numbers; workspaces from before launch, other plans, exempt and demo workspaces keep their plan's numbers; before launch nothing changes for anyone.
begin;
select no_plan();
select tests.seed_two_tenants();

update public.tenants set plan = 'free_trial', billing_exempt = false, demo = false where id in (tests.tid('a'), tests.tid('b'));
create function pg_temp.day(p text) returns bigint language sql as $$ select app.ai_day_allowance(tests.tid(p)) / 10000 $$;
create function pg_temp.month(p text) returns bigint language sql as $$ select app.ai_monthly_allowance(tests.tid(p)) / 10000 $$;
create function pg_temp.plan_of(p text) returns text language sql as $$ select app.ai_allowance_plan(tests.tid(p), 'free_trial') $$;

-- A. before the launch button: nothing changes
update signup.launch_state set opened_at = null;
select is(pg_temp.day('a'), (select daily_paise::bigint from public.plan_ai_allowances where plan = 'free_trial'), 'A1 before launch: the plan''s own daily allowance');
select is(pg_temp.plan_of('a'), 'free_trial', 'A2 ... and the plan row is the plan''s own');

-- B. after launch: a new workspace
update signup.launch_state set opened_at = now() - interval '1 hour';
update public.tenants set created_at = now() where id = tests.tid('a');
update public.tenants set created_at = now() - interval '30 days' where id = tests.tid('b');
select is(pg_temp.plan_of('a'), 'first_start', 'B1 new after launch, no top-up: the first allowance');
select is(pg_temp.day('a'), 500::bigint, 'B2 Rs 5 a day');
select is(pg_temp.month('a'), 5000::bigint, 'B3 Rs 50 a month');
select is(pg_temp.plan_of('b'), 'free_trial', 'B4 a workspace from before launch keeps its plan''s allowance');
select is(pg_temp.day('b'), (select daily_paise::bigint from public.plan_ai_allowances where plan = 'free_trial'), 'B5 ... daily');

-- C. the first top-up switches it to pay-per-use
insert into pricing.wallet_lots (tenant_id, source, ref, amount_paise, remaining_paise, expires_at) values (tests.tid('a'), 'topup', 'order_FIRSTALLOW1', 10000, 10000, now() + interval '36500 days');
select is(pg_temp.plan_of('a'), 'calls_payg', 'C1 after a top-up: the pay-per-use row');
select is(pg_temp.day('a'), (select daily_paise::bigint from public.plan_ai_allowances where plan = 'calls_payg'), 'C2 Rs 15 a day (the pay-per-use allowance)');
select is(pg_temp.month('a'), (select monthly_paise::bigint from public.plan_ai_allowances where plan = 'calls_payg'), 'C3 Rs 300 a month');

-- D. free credit is not a top-up; exempt and demo workspaces and other plans are untouched
delete from pricing.wallet_lots where tenant_id = tests.tid('a');
insert into pricing.wallet_lots (tenant_id, source, ref, amount_paise, remaining_paise, expires_at) values (tests.tid('a'), 'promo', 'promo:TESTCODE:x', 5000, 5000, now() + interval '36500 days'), (tests.tid('a'), 'free_start', 'free-start-1', 5000, 5000, now() + interval '36500 days');
select is(pg_temp.plan_of('a'), 'first_start', 'D1 a promo or the free start is not a top-up: still the first allowance');
update public.tenants set billing_exempt = true where id = tests.tid('a');
select is(pg_temp.plan_of('a'), 'free_trial', 'D2 a free-for-ever (exempt) workspace keeps its plan''s numbers');
update public.tenants set billing_exempt = false, demo = true where id = tests.tid('a');
select is(pg_temp.plan_of('a'), 'free_trial', 'D3 a demo workspace too');
update public.tenants set demo = false, plan = 'growth' where id = tests.tid('a');
select is(pg_temp.day('a'), (select daily_paise::bigint from public.plan_ai_allowances where plan = 'growth'), 'D4 another plan: its own numbers');

-- E. nothing for clients
select is(has_function_privilege('authenticated', 'app.ai_allowance_plan(uuid,text)', 'execute'), false, 'E1 not a client function');
select is((select daily_paise || '/' || monthly_paise from public.plan_ai_allowances where plan = 'first_start'), '500/5000', 'E2 the plan row says Rs 5 a day, Rs 50 a month');

select * from finish();
rollback;
