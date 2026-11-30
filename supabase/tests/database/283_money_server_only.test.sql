-- Money functions answer only the server's billing identity (migration 20261231992798).
begin;
select no_plan();
select tests.seed_two_tenants();
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid('hook'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'hook@system.test', now(), jsonb_build_object('display_name', 'hook'), now(), now();
select app.operator_register_billing_webhook('hook@system.test');

create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.oc(p_user text, p_order text) returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select (public.pricing_order_create(%L, %L, 'topup', 50000, null, null) ->> 'total_paise')$q$, tests.tid('a'), p_order)) $$;
create function pg_temp.os(p_user text, p_order text, p_pay text) returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select (public.pricing_order_settle(%L, %L, %L) ->> 'settled')$q$, tests.tid('a'), p_order, p_pay)) $$;
create function pg_temp.sub(p_user text, p_provider text, p_pay text) returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select (public.pricing_subscribe(%L, 'sales_lead_finder', 'monthly', %L, 'ref_283', %L) ->> 'replayed')$q$, tests.tid('a'), p_provider, p_pay)) $$;

-- A. every other identity is refused
select is(pg_temp.oc('a_owner', 'order_283_0001'), 'ERR:42501', 'A1: an order is made by the server identity only (Owner refused)');
select is(pg_temp.os('a_owner', 'order_283_0001', 'made_up_1'), 'ERR:42501', 'A2: settlement is server only (Owner refused)');
select is(pg_temp.sub('a_owner', 'razorpay', 'made_up_2'), 'ERR:42501', 'A3: a plan start is server only (Owner refused)');
select is(pg_temp.sc('a_owner', format($q$select public.pricing_change_apply(%L, 'sales_assistant', 'monthly', 'made_up_3')::text$q$, tests.tid('a'))), 'ERR:42501', 'A4: a plan change is server only (Owner refused)');
select is(pg_temp.sc('a_owner', format($q$select public.pricing_free_start_grant(%L, null)::text$q$, tests.tid('a'))), 'ERR:42501', 'A5: the free balance grant is server only');
select is(pg_temp.sc('a_owner', format($q$select public.pricing_order_note_method(%L, 'order_283_0001', 'upi')::text$q$, tests.tid('a'))), 'ERR:42501', 'A6: the payment method note is server only');
select is(pg_temp.sc('a_owner', format($q$select public.pricing_topup_credit(%L, 'made_up_4', 100000)::text$q$, tests.tid('a'))) like 'ERR:%', true, 'A7: a top-up credit is server only');
select is(pg_temp.os('a_admin', 'order_283_0001', 'made_up_5'), 'ERR:42501', 'A8: an Admin neither');
select is(pg_temp.os('b_owner', 'order_283_0001', 'made_up_6'), 'ERR:42501', 'A9: another business neither');
select is(pg_temp.os('anon', 'order_283_0001', 'made_up_7') like 'ERR:%', true, 'A10: nor a visitor');
select is(pricing.balance_of(tests.tid('a')), 0::bigint, 'A11: nothing was credited');
select is((select count(*) from pricing.invoices where tenant_id = tests.tid('a')), 0::bigint, 'A12: no invoice number was used');
select is((select count(*) from pricing.subscriptions where tenant_id = tests.tid('a')), 0::bigint, 'A13: no plan was started');
select is(has_function_privilege('authenticated', 'pricing.free_start_grant(uuid,text)', 'execute'), false, 'A14: the inner grant is not callable by anyone signed in');

-- B. the server's billing identity
select is(pg_temp.oc('hook', 'order_283_0002'), '59000', 'B1: the billing account makes the order; the database works out the total');
select is(pg_temp.os('hook', 'order_283_0002', 'pay_283_0002'), 'true', 'B2: and settles it');
select is(pricing.balance_of(tests.tid('a')), 50000::bigint, 'B3: the balance is credited once');
select is(pg_temp.os('hook', 'order_283_0002', 'pay_283_0002'), 'false', 'B4: a replay credits nothing more');
select is(pg_temp.sc('hook', format($q$select public.pricing_change_apply(%L, 'sales_assistant', 'monthly', 'chg_283')::text$q$, tests.tid('a'))) like 'ERR:%', true, 'B5: with no plan there is nothing to change for free');
select is(pg_temp.sub('hook', 'cashfree', 'pay_283_0003'), 'false', 'B6: a paid Cashfree plan starts');
select is((select plan_id || '/' || provider || '/' || status from pricing.subscriptions where tenant_id = tests.tid('a')), 'sales_lead_finder/cashfree/active', 'B7: as Cashfree''s');
select is(pg_temp.sub('hook', 'cashfree', 'pay_283_0003'), 'true', 'B8: once per payment');
select is(pg_temp.sc('hook', format($q$select public.pricing_change_apply(%L, 'sales_assistant', 'monthly', 'chg_283_down')::text$q$, tests.tid('a'))) like 'ERR:%', false, 'B9: a change with nothing due goes through');

-- C. the older billing system's purchase functions answer only while the operator's switch is on (it is off)
create function pg_temp.old(p_sql text) returns text language sql as $$ select pg_temp.sc('a_owner', p_sql) $$;
select is((select enabled from public.platform_flags where key = 'legacy_billing_selfserve'), false, 'C1: the switch is off');
select is(pg_temp.old(format($q$select public.billing_start_trial(%L, 'sales_assistant', 'fake', 'ref_283_t')::text$q$, tests.tid('a'))), 'ERR:42501', 'C2: no trial is started');
select is(pg_temp.old(format($q$select public.billing_resume(%L, 'sales_assistant', 'fake', 'ref_283_r')::text$q$, tests.tid('a'))), 'ERR:42501', 'C3: nothing is resumed');
select is(pg_temp.old(format($q$select public.billing_upgrade(%L, 'sales_lead_finder')::text$q$, tests.tid('a'))), 'ERR:42501', 'C4: nothing is upgraded');
select is(pg_temp.old(format($q$select public.billing_topup_buy(%L, gen_random_uuid(), 'minutes_500')::text$q$, tests.tid('a'))), 'ERR:42501', 'C5: nothing is bought');
select is(pg_temp.old(format($q$select public.billing_topup_settings_set(%L, '{}'::jsonb)::text$q$, tests.tid('a'))), 'ERR:42501', 'C6: no automatic buying is set up');
select is(pg_temp.old($q$with x as (update public.platform_flags set enabled = true where key = 'legacy_billing_selfserve' returning 1) select count(*)::text from x$q$) like 'ERR:%', true, 'C7: a signed-in user cannot turn the switch on');
select is((select count(*) from public.billing_subscriptions where tenant_id = tests.tid('a')), 0::bigint, 'C8: no older subscription exists');
select is((select (pg_get_functiondef('public.extra_line_channel_result(uuid,boolean,text)'::regprocedure) like '%not (app.is_scheduler() or app.is_billing_webhook())%')), true, 'C9: a channel purchase result is taken from a server identity only');

select * from finish();
rollback;
