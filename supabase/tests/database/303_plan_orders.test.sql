-- A first plan is paid even when the browser never returns (migration 20261231993800, 30 Nov 2026): the order is written down, either route settles it once, open orders can be listed, and money that granted nothing is an alert.
begin;
select no_plan();
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@system.test', now(), '{}'::jsonb, now(), now()
  from unnest(array['hook', 'hook2', 'sched', 'chan', 'staffer']) n;
select app.operator_register_scheduler('sched@system.test');
select app.operator_register_channel_agent('chan@system.test');
select app.operator_register_staff('staffer@system.test', 'Some Staffer', 'support');

create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.j(p_json text, p_key text) returns text language sql as $$ select case when p_json like 'ERR:%' then p_json else (p_json::jsonb) ->> p_key end $$;
create function pg_temp.mk(p_order text) returns text language sql as $$ select pg_temp.j(pg_temp.sc('hook', format($q$select public.pricing_order_create(%L, %L, 'topup', 100000, null, null)::text$q$, tests.tid('a'), p_order)), 'status') $$;
create function pg_temp.settle(p_user text, p_order text, p_pay text) returns text language sql as $$ select pg_temp.sc(p_user, format($q$select public.pricing_order_settle(%L, %L, %L)::text$q$, tests.tid('a'), p_order, p_pay)) $$;

select app.operator_register_billing_webhook('hook@system.test');
create function pg_temp.total(p_plan text) returns bigint language sql as $$ select pricing.price_of(p_plan, 'monthly') + pricing.gst_of(pricing.price_of(p_plan, 'monthly')) $$;
create function pg_temp.rec(p_user text, p_tenant text, p_order text, p_plan text, p_total bigint) returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.pricing_plan_order_record(%L, %L, %L, 'monthly', %s)::text$q$, tests.tid(p_tenant), p_order, p_plan, p_total)) $$;
create function pg_temp.pay(p_tenant text, p_order text, p_ref text) returns text language sql as $$
  select pg_temp.sc('hook', format($q$select public.pricing_order_settle(%L, %L, %L)::text$q$, tests.tid(p_tenant), p_order, p_ref)) $$;
create function pg_temp.browser(p_tenant text, p_order text, p_ref text, p_plan text) returns text language sql as $$
  select pg_temp.sc('hook', format($q$select public.pricing_subscribe(%L, %L, 'monthly', 'cashfree', %L, %L)::text$q$, tests.tid(p_tenant), p_plan, p_order, p_ref)) $$;
create function pg_temp.subs(p_tenant text) returns int language sql as $$ select count(*)::int from pricing.invoices where tenant_id = tests.tid(p_tenant) and kind = 'subscription' $$;

-- A. writing the order down
select is(pg_temp.rec('a_owner', 'a', 'cf_303A', 'sales_assistant', pg_temp.total('sales_assistant')), 'ERR:42501', 'A1 not even the Owner: the billing server account only');
select is(pg_temp.rec('hook', 'a', 'cf_303A', 'sales_assistant', 100), 'ERR:22023', 'A2 the total must be the database''s own sum');
select is(pg_temp.j(pg_temp.rec('hook', 'a', 'cf_303A', 'sales_assistant', pg_temp.total('sales_assistant')), 'recorded'), 'true', 'A3 recorded');
select is(pg_temp.rec('hook', 'b', 'cf_303A', 'sales_assistant', pg_temp.total('sales_assistant')), 'ERR:22023', 'A4 an order belongs to one workspace');

-- B. the provider''s report alone starts the plan
select is(pg_temp.j(pg_temp.pay('a', 'cf_303A', 'cf_303A.111'), 'settled'), 'true', 'B1 settled by the report');
select is((select plan_id || '/' || status from pricing.subscriptions where tenant_id = tests.tid('a')), 'sales_assistant/active', 'B2 the plan is on');
select is(pg_temp.subs('a'), 1, 'B3 with its invoice');
select is(pg_temp.j(pg_temp.browser('a', 'cf_303A', 'cf_303A.111', 'sales_assistant'), 'replayed'), 'true', 'B4 the browser coming back later changes nothing');
select is(pg_temp.j(pg_temp.pay('a', 'cf_303A', 'cf_303A.111'), 'replayed'), 'true', 'B5 nor a second report');
select is(pg_temp.subs('a'), 1, 'B6 still one invoice');

-- C. the browser first, the report second
select pg_temp.rec('hook', 'b', 'cf_303B', 'sales_assistant', pg_temp.total('sales_assistant'));
select is(pg_temp.j(pg_temp.browser('b', 'cf_303B', 'cf_303B.222', 'sales_assistant'), 'replayed'), 'false', 'C1 started by the browser''s return');
select is((select status || '/' || payment_ref from pricing.orders where order_id = 'cf_303B'), 'paid/cf_303B.222', 'C2 and the order is marked paid');
select is(pg_temp.j(pg_temp.pay('b', 'cf_303B', 'cf_303B.222'), 'replayed'), 'true', 'C3 the report afterwards changes nothing');
select is(pg_temp.subs('b'), 1, 'C4 one invoice');

-- D. open orders
select pg_temp.rec('hook', 'a', 'cf_303OPEN', 'sales_lead_finder', pg_temp.total('sales_lead_finder'));
create function pg_temp.open() returns jsonb language sql as $$ select pg_temp.sc('hook', format($q$select public.pricing_orders_open(%L, 50)::text$q$, tests.tid('a')))::jsonb $$;
select is(jsonb_array_length(pg_temp.open()), 0, 'D1 an order of this minute is left to settle by itself');
update pricing.orders set created_at = now() - interval '10 minutes' where order_id in ('cf_303OPEN', 'cf_303A');
select is((select string_agg(o ->> 'order_id', ',') from jsonb_array_elements(pg_temp.open()) o), 'cf_303OPEN', 'D2 an older open one is listed; a paid one is not');
select is(pg_temp.sc('a_owner', $q$select public.pricing_orders_open(null, 5)::text$q$), 'ERR:42501', 'D3 not for a shop');

-- E. money that granted nothing
select is(pg_temp.sc('a_owner', format($q$select public.scheduler_billing_paid_unmatched(%L, 'cf_x.9')::text$q$, tests.tid('a'))), 'ERR:42501', 'E1 only the billing webhook writes it down');
select pg_temp.sc('hook', format($q$select public.scheduler_billing_paid_unmatched(%L, 'cf_303X.9')::text$q$, tests.tid('a')));
select is((select count(*)::int from jsonb_array_elements(admin.payment_alerts('finance')) x where x ->> 'detail' like '%cf_303X.9%'), 1, 'E2 it is an alert');
select pg_temp.sc('hook', format($q$select public.pricing_order_settle(%L, 'cf_303OPEN', 'cf_303OPEN.5', 100)::text$q$, tests.tid('a')));
select is((select count(*)::int from jsonb_array_elements(admin.payment_alerts('owner')) x where x ->> 'detail' like '%cf_303OPEN%'), 1, 'E3 so is a different amount');
select is(admin.payment_alerts('support'), '[]'::jsonb, 'E4 for owner and finance only');

select * from finish();
rollback;
