-- Pay per use (migration 20261231997903): the default plan has no monthly fee; the order for a monthly fee is refused; a top-up is not affected; a workspace with no subscription row is on this plan.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('outsider@test.local');
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
values (tests.uid('hook'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'hook@test.local', now(), '{}'::jsonb, now(), now());
select app.operator_register_billing_webhook('hook@test.local');

create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal1'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.j(p_json text, p_key text) returns text language sql as $$ select case when p_json like 'ERR:%' then p_json else (p_json::jsonb) ->> p_key end $$;
create function pg_temp.oc(p_tenant text, p_order text, p_purpose text, p_amount bigint default null) returns text language plpgsql as $$
begin return pg_temp.sc('hook', format('select public.pricing_order_create(%L, %L, %L, %s, null, null)::text', tests.tid(p_tenant), p_order, p_purpose, coalesce(p_amount::text, 'null'))); end $$;

select is((select name || '/' || monthly_paise || '/' || yearly_paise || '/' || rate_paise_per_minute || '/' || included_minutes from pricing.plans where id = 'payg'), 'Pay per use/0/0/500/0', 'A1: the default plan: no monthly fee, Rs 5 a minute');
select is((select string_agg(monthly_paise::text, ' ' order by sort) from pricing.plans), '0 199900 599900', 'A2: Pro and Business are unchanged');
select is((select (pricing.plan_of(tests.tid('a'))).id), 'payg', 'A3: a workspace with no subscription row is on pay per use');
select is(pg_temp.oc('a', 'order_PPU00001', 'payg_fee'), 'ERR:22023', 'B1: an order for a monthly fee that does not exist is refused');
select is((select count(*)::int from pricing.orders where order_id = 'order_PPU00001'), 0, 'B2: and nothing is stored');
select is(pg_temp.j(pg_temp.oc('a', 'order_PPU00002', 'topup', 100000), 'total_paise'), '118000', 'B3: a top-up is not affected (Rs 1,000 + 18 % GST)');
select is((select count(*)::int from pricing.invoices where tenant_id = tests.tid('a') and kind = 'payg_fee'), 0, 'B4: no fee invoice exists');
select is(position($q$'Pay per use'$q$ in pg_get_functiondef('admin.business_row(uuid)'::regprocedure)) > 0, true, 'C1: the admin business row says Pay per use for a workspace without a subscription');

-- the fee path still works when an operator sets a fee again (the way back)
update pricing.plans set monthly_paise = 49900, yearly_paise = 499000 where id = 'payg';
select is(pg_temp.j(pg_temp.oc('a', 'order_PPU00003', 'payg_fee'), 'base_paise'), '49900', 'D1: with a fee set again the order works as before');

select * from finish();
rollback;
