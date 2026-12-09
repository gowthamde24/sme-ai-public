-- Payments are checked against what was bought (migration 20261231997896): renewals, an old upgrade order, one workspace per payment.
begin;
select no_plan();
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
values (tests.uid('hook'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'hook@test.local', now(), '{}'::jsonb, now(), now());
select app.operator_register_billing_webhook('hook@test.local');

create function pg_temp.sc(p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal1'); return tests.scalar_as(tests.uid('hook'), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.j(p_json text, p_key text) returns text language sql as $$ select case when p_json like 'ERR:%' then p_json else (p_json::jsonb) ->> p_key end $$;
create function pg_temp.sub(p_tenant text, p_plan text, p_sub text, p_pay text) returns text language sql as
$$ select pg_temp.sc(format('select public.pricing_subscribe(%L, %L, ''monthly'', ''razorpay'', %L, %L)::text', tests.tid(p_tenant), p_plan, p_sub, p_pay)) $$;
create function pg_temp.ev(p_id text, p_amount bigint, p_sub text, p_pay text) returns text language sql as
$$ select pg_temp.sc(format('select public.pricing_provider_event(%L, %L, ''charge_succeeded'', %L, %L, %L)::text', tests.tid('a'), p_id, p_amount, p_sub, p_pay)) $$;

-- A. renewals
select is(pg_temp.j(pg_temp.sub('a', 'sales_assistant', 'sub_TEST0001', 'pay_TEST356a1'), 'plan_id'), 'sales_assistant', 'A1: the workspace subscribes');
update pricing.subscriptions set period_start = now() - interval '29 days', period_end = now() + interval '1 day' where tenant_id = tests.tid('a');
select is(pg_temp.j(pg_temp.ev('evt_356a1', 199900, 'sub_OTHER99', 'pay_356r1'), 'reason'), 'other_subscription', 'A2: a charge of another subscription extends nothing');
select is(pg_temp.j(pg_temp.ev('evt_356a2', 100000, 'sub_TEST0001', 'pay_356r2'), 'reason'), 'below_plan_price', 'A3: a charge below the plan''s price extends nothing');
select is((select period_end < now() + interval '2 days' from pricing.subscriptions where tenant_id = tests.tid('a')), true, 'A4: the period is unchanged');
select is(pg_temp.j(pg_temp.ev('evt_356a3', 199900, 'sub_TEST0001', 'pay_356r3'), 'applied'), 'true', 'A5: the charge of its own subscription at the plan''s price is applied');
select is((select count(*) from pricing.invoices where tenant_id = tests.tid('a') and ref = 'pay_356r3'), 1::bigint, 'A6: invoiced under the payment id');
select is(pg_temp.j(pg_temp.ev('evt_356a4', 199900, 'sub_TEST0001', 'pay_356r3'), 'replayed'), 'true', 'A7: the same payment under another event id changes nothing');
select is((select count(*) from pricing.invoices where tenant_id = tests.tid('a') and ref = 'pay_356r3'), 1::bigint, 'A8: still one invoice');
select is(pg_temp.j(pg_temp.sc(format($q$select public.pricing_provider_event(%L, 'evt_356a5', 'charge_succeeded', 199900)::text$q$, tests.tid('a'))), 'applied'), 'true', 'A9: a provider that sends no references is still applied');

-- B. one workspace per payment and per subscription reference
select is(pg_temp.sub('b', 'sales_assistant', 'sub_TEST0001', 'pay_TEST356b1'), 'ERR:22023', 'B1: a subscription reference another workspace holds is refused');
select is(pg_temp.sub('b', 'sales_assistant', 'sub_TEST356b', 'pay_TEST356a1'), 'ERR:22023', 'B2: a payment another workspace holds is refused');
select is(pg_temp.j(pg_temp.sub('b', 'sales_assistant', 'sub_TEST356b', 'pay_TEST356b1'), 'plan_id'), 'sales_assistant', 'B3: its own references are accepted');

-- C. an old upgrade order
update pricing.subscriptions set plan_id = 'sales_assistant', interval = 'monthly', status = 'active', period_start = now() - interval '25 days', period_end = now() + interval '5 days' where tenant_id = tests.tid('a');
select is(pg_temp.j(pg_temp.sc(format($q$select public.pricing_order_create(%L, 'order_356c1', 'plan_change', null, 'sales_lead_finder', 'monthly')::text$q$, tests.tid('a'))), 'status'), 'created', 'C1: the upgrade order is made at its price then');
update pricing.subscriptions set period_start = now() - interval '1 day', period_end = now() + interval '29 days' where tenant_id = tests.tid('a');
select is(pg_temp.j(pg_temp.sc(format($q$select public.pricing_order_settle(%L, 'order_356c1', 'pay_356c1')::text$q$, tests.tid('a'))), 'reason'), 'quote_changed', 'C2: paid late, when the same change costs more: refused and flagged');
select is((select plan_id from pricing.subscriptions where tenant_id = tests.tid('a')), 'sales_assistant', 'C3: the plan did not change');
select is((select status || '/' || failure_code from pricing.orders where order_id = 'order_356c1'), 'failed/quote_changed', 'C4: the order says why');
select is(pg_temp.j(pg_temp.sc(format($q$select public.pricing_order_create(%L, 'order_356c2', 'plan_change', null, 'sales_lead_finder', 'monthly')::text$q$, tests.tid('a'))), 'status'), 'created', 'C5: an order made now');
select is(pg_temp.j(pg_temp.sc(format($q$select public.pricing_order_settle(%L, 'order_356c2', 'pay_356c2')::text$q$, tests.tid('a'))), 'settled'), 'true', 'C6: is settled at the same value');
select is((select plan_id from pricing.subscriptions where tenant_id = tests.tid('a')), 'sales_lead_finder', 'C7: and the plan changes');

select * from finish();
rollback;
