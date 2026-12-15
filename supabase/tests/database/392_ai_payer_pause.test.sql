-- A PAYER's pause (migration 20261231998105): a workspace with a top-up and money left has the pause at 10 times the included allowance (3 times for everyone else); staff see 80 percent and raise one workspace's limit.
begin;
select no_plan();
select tests.seed_two_tenants();


insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_owner', 's_support', 's_finance', 's_viewer']) n;
select app.operator_register_staff('s_owner@staff.test', 'Gowtham R', 'owner');
select app.operator_register_staff('s_support@staff.test', 'Anu Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');
select app.operator_register_staff('s_viewer@staff.test', 'Vee Viewer', 'viewer');

create function pg_temp.sc(p_user text, p_age integer, p_sql text) returns text language plpgsql as $$
declare v text;
begin
  perform set_config('request.jwt.claims', json_build_object('sub', tests.uid(p_user), 'role', 'authenticated', 'aal', 'aal2', 'session_id', 'sess-' || p_user || '-0001',
    'amr', json_build_array(json_build_object('method', 'password', 'timestamp', extract(epoch from now())::bigint - 9000), json_build_object('method', 'totp', 'timestamp', extract(epoch from now())::bigint - p_age)))::text, true);
  perform set_config('request.jwt.claim.sub', tests.uid(p_user)::text, true);
  perform set_config('role', 'authenticated', true);
  execute p_sql into v;
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return v;
exception when others then
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return 'ERR:' || sqlstate;
end $$;
-- ---------------------------------------------------------------------------------------------- the payer's pause (migration 20261231998105)
update public.tenants set plan = 'free_trial', billing_exempt = false, demo = false where id in (tests.tid('a'), tests.tid('b'));
update signup.launch_state set opened_at = null;   -- the plan's own allowance for both: Rs 20 a day, Rs 300 a month (free_trial row)
create function pg_temp.day_cap(p text) returns bigint language sql as $$ select app.agent_base_daily_cap(tests.tid(p)) / 10000 $$;
create function pg_temp.month_cap(p text) returns bigint language sql as $$ select app.ai_month_hard_cap(tests.tid(p)) / 10000 $$;

select is(app.ai_payer(tests.tid('a')), false, 'A1 no top-up: not a payer');
select is(pg_temp.day_cap('a'), (select least(daily_paise * 3::bigint, 50000) from public.plan_ai_allowances where plan = 'free_trial'), 'A2 a non-payer''s pause is 3 times the allowance (unchanged)');
select is(pg_temp.month_cap('a'), (select monthly_paise * 3::bigint from public.plan_ai_allowances where plan = 'free_trial'), 'A3 ... and the month too');

-- after launch, a new workspace on the first allowance and then a payer
update signup.launch_state set opened_at = now() - interval '1 hour';
update public.tenants set created_at = now() where id = tests.tid('a');
update public.tenants set created_at = now() - interval '30 days' where id = tests.tid('b');
select is(pg_temp.day_cap('a'), 1500::bigint, 'B1 the first allowance (Rs 5 a day): the pause is Rs 15 (1,500 paise)');
insert into pricing.wallet_lots (tenant_id, source, ref, amount_paise, remaining_paise, expires_at) values (tests.tid('a'), 'topup', 'order_PAYERTEST1', 10000, 10000, now() + interval '36500 days');
select is(app.ai_payer(tests.tid('a')), true, 'B2 a top-up with money left: a payer');
select is(pg_temp.day_cap('a'), 15000::bigint, 'B3 a payer: the allowance is Rs 15 a day and the pause is 10 times, Rs 150');
select is(pg_temp.month_cap('a'), 300000::bigint, 'B4 ... Rs 3,000 a month');
select is(app.ai_day_allowance(tests.tid('a')) / 10000, 1500::bigint, 'B5 the INCLUDED allowance of a payer is still Rs 15 a day (the light model at 100 percent)');
update pricing.wallet_lots set remaining_paise = 0 where tenant_id = tests.tid('a');
select is(app.ai_payer(tests.tid('a')), false, 'B6 the paid balance used up: no longer a payer');
select is(pg_temp.day_cap('a'), 4500::bigint, 'B7 ... back to 3 times (the pay-per-use allowance, once topped up)');
update pricing.wallet_lots set remaining_paise = 5000 where tenant_id = tests.tid('a');

-- C. pilots, exempt and others: no top-up, unchanged
select is(pg_temp.day_cap('b'), (select least(daily_paise * 3::bigint, 50000) from public.plan_ai_allowances where plan = 'free_trial'), 'C1 a workspace from before launch with no top-up: unchanged');
update public.tenants set plan = 'growth' where id = tests.tid('b');
select is(pg_temp.day_cap('b'), (select least(daily_paise * 3::bigint, 50000) from public.plan_ai_allowances where plan = 'growth'), 'C2 a pilot on another plan: unchanged');

-- D. the flag the API asks, and the ceiling
select is(tests.scalar_as(tests.uid('a_owner'), format('select public.ai_payer_flag(%L)', tests.tid('a'))), 'true', 'D1 a member reads the yes or no');
select is(tests.error_full_as(tests.uid('b_owner'), format('select public.ai_payer_flag(%L)', tests.tid('a'))) like '42501%', true, 'D2 another business cannot');
select is(has_function_privilege('anon', 'public.ai_payer_flag(uuid)', 'execute'), false, 'D3 not for visitors');
select is(has_function_privilege('authenticated', 'app.ai_pause_multiple(uuid)', 'execute'), false, 'D4 the helper is not a client function');

-- E. staff: the watch list and the raise
create function pg_temp.spend(p text, p_micros bigint) returns void language plpgsql as $$
declare v_run uuid := gen_random_uuid();
begin
  insert into public.agent_runs (id, tenant_id, started_by, agent_name, agent_version, company_id, expires_at, input_sha256, input_refs)
  values (v_run, tests.tid(p), tests.uid(p || '_owner'), 'selftest', 'v1', (select id from public.companies where tenant_id = tests.tid(p) limit 1), now() + interval '15 minutes', repeat('0', 64), '{}'::jsonb);
  insert into public.agent_cost_reservations (tenant_id, run_id, step_key, cost_day, max_input_tokens, max_output_tokens, reserved_micros, settled_micros, outcome, settled_at, args_sha256)
  values (tests.tid(p), v_run, 'usage-1', app.agent_utc_today(), 1, 1, p_micros, p_micros, 'used', now(), repeat('0', 64));
end $$;
select tests.seed_crm();
select pg_temp.spend('a', 120000000);   -- Rs 120 today: 80 percent of the payer's Rs 150 pause
select is(pg_temp.sc('s_support', 60, 'select jsonb_array_length(public.admin_ai_watch())::text'), '1', 'E1 staff see the payer at 80 percent before the pause');
select is(pg_temp.sc('s_support', 60, 'select (public.admin_ai_watch()->0->>''day_percent'')'), '80', 'E2 ... with its percent');
select is(pg_temp.sc('s_viewer', 60, 'select public.admin_ai_watch()::text'), 'ERR:42501', 'E3 a viewer cannot read it');
select is(pg_temp.sc('a_owner', 60, 'select public.admin_ai_watch()::text'), 'ERR:SM941', 'E4 a business owner cannot');
select is((select count(*) from public.agent_cost_reservations where tenant_id = tests.tid('b')), 0::bigint, 'E5 other workspaces do not show');
select is(pg_temp.sc('s_support', 60, format('select (public.admin_ai_cap_raise(%L, 30000, %L, %L)->>''day_pause_paise'')', tests.tid('a'), 'other', 'a heavy user who topped up')), '30000', 'E6 raised to Rs 300 a day (30,000 paise) with one action');
select is((select count(*) from admin.audit where action = 'ai_cap_raise' and tenant_id = tests.tid('a')), 1::bigint, 'E7 the audit trail has the action');
select is(pg_temp.sc('s_support', 60, format('select public.admin_ai_cap_raise(%L, 90000, %L, %L)', tests.tid('a'), 'other', 'too much')), 'ERR:22023', 'E8 over the Rs 500 ceiling is refused');
select is(pg_temp.sc('s_support', 60, format('select (public.admin_ai_cap_raise(%L, null, %L, %L)->>''day_pause_paise'')', tests.tid('a'), 'other', 'back to the plan')), '15000', 'E9 null puts the plan''s own pause back');
select is(pg_temp.sc('s_viewer', 60, format('select public.admin_ai_cap_raise(%L, 30000, %L, %L)', tests.tid('a'), 'other', 'x')), 'ERR:42501', 'E10 a viewer cannot raise');

select * from finish();
rollback;
