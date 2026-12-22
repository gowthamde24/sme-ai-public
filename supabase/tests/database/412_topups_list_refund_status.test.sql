-- The staff top-ups list and the pending refund (migration 20261231998290): per paid top-up the unused credits, what a refund would send back, the refund's state; a pending refund can be given the provider's refund id.
begin;
select no_plan();
update admin.step_up_settings set required = true;   -- (14 Dec 2026) these tests prove the step-up itself: it is off by default, on here
select tests.seed_two_tenants();
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@system.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['hook', 's_support', 's_finance']) n;
select app.operator_register_billing_webhook('hook@system.test');
select app.operator_register_staff('s_support@system.test', 'Anu Support', 'support');
select app.operator_register_staff('s_finance@system.test', 'Fay Finance', 'finance');

create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal1'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.j(p_json text, p_key text) returns text language sql as $$ select case when p_json like 'ERR:%' then p_json else (p_json::jsonb) ->> p_key end $$;
create function pg_temp.oc(p_user text, p_tenant text, p_order text, p_amount bigint) returns text language sql as $$
  select pg_temp.sc(case when p_user = p_tenant || '_owner' then 'hook' else p_user end, format('select public.pricing_order_create(%L, %L, ''topup'', %s, null, null)::text', tests.tid(p_tenant), p_order, p_amount)) $$;
create function pg_temp.os(p_user text, p_tenant text, p_order text, p_pay text, p_paid text default 'null') returns text language sql as $$
  select pg_temp.sc(case when p_user = p_tenant || '_owner' then 'hook' else p_user end, format('select public.pricing_order_settle(%L, %L, %L, %s)::text', tests.tid(p_tenant), p_order, p_pay, p_paid)) $$;
create function pg_temp.of(p_user text, p_order text, p_code text) returns text language sql as $$
  select pg_temp.sc(p_user, format('select public.pricing_order_failed(%L, %L)::text', p_order, p_code)) $$;
-- a staff member's call: a token with the sign-in steps (a code entered p_age seconds ago)
create function pg_temp.st(p_user text, p_age integer, p_sql text) returns text language plpgsql as $$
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

-- A. one paid top-up of Rs 1,000 (+ Rs 180 GST), nothing used
select pg_temp.oc('a_owner', 'a', 'order_TL0000001', 100000);
select pg_temp.os('hook', 'a', 'order_TL0000001', 'pay_TL0000001', '118000');
create function pg_temp.tl(p_user text, p_tenant text default 'a', p_limit integer default 20) returns text language sql as $$
  select pg_temp.st(p_user, 10, format('select public.admin_topups_list(%L, %s)::text', tests.tid(p_tenant), p_limit)) $$;
select is(pg_temp.tl('a_owner'), 'ERR:SM941', 'A1: a shop owner is not staff');
select is(pg_temp.tl('s_support'), 'ERR:42501', 'A2: support does not see refunds');
select is(jsonb_array_length(pg_temp.tl('s_finance')::jsonb), 1, 'A3: finance sees the one top-up');
select is(pg_temp.tl('s_finance', 'a', 0), 'ERR:22023', 'A4: a bad limit is refused');
select is((pg_temp.tl('s_finance')::jsonb -> 0) ->> 'refundable_paise', '118000', 'A5: refundable = the unused Rs 1,000 plus its Rs 180 GST');
select is((pg_temp.tl('s_finance')::jsonb -> 0) ->> 'unused_paise', '100000', 'A6: unused credits');
select is((pg_temp.tl('s_finance')::jsonb -> 0) ->> 'refund_status', null, 'A7: no refund yet');
select is((pg_temp.tl('s_finance')::jsonb -> 0) ->> 'invoice_number', (select number from pricing.invoices where kind = 'topup' and tenant_id = tests.tid('a')), 'A8: the invoice number');
select is((select count(*) from admin.audit where action = 'read' and target_id = tests.tid('a')::text), 5::bigint, 'A9: each successful list is a logged read');

-- B. a refund begins: the credits are out, the list says pending, refundable is 0, and the list carries the settle data for the API
select pg_temp.st('s_finance', 10, format('select public.admin_topup_refund_begin(%L, %L, %L, %L, %L)::text', tests.tid('a'), 'order_TL0000001', 'customer_asked', 'practice top-up', 'tl-refund-key-01'));
select is((pg_temp.tl('s_finance')::jsonb -> 0) ->> 'refund_status', 'pending', 'B1: pending');
select is((pg_temp.tl('s_finance')::jsonb -> 0) ->> 'refundable_paise', '0', 'B2: nothing more to refund while one is pending');
select is((pg_temp.tl('s_finance')::jsonb -> 0) ->> 'unused_paise', '0', 'B3: the unused credits are out of the wallet');
select is((pg_temp.tl('s_finance')::jsonb -> 0 -> 'settle') ->> 'key', 'tl-refund-key-01', 'B4: the settle data holds our refund key');
select is((pg_temp.tl('s_finance')::jsonb -> 0 -> 'settle') ->> 'payment_ref', 'pay_TL0000001', 'B5: and the payment id');

-- C. the provider's refund id is recorded on the pending refund (once), by finance only
create function pg_temp.rp(p_user text, p_ref text) returns text language sql as $$
  select pg_temp.st(p_user, 10, format('select public.admin_topup_refund_pending(%L, %L)::text', (select id from pricing.refunds where idem_key = 'tl-refund-key-01'), p_ref)) $$;
select is(pg_temp.rp('s_support', 'cf_refund_1001'), 'ERR:42501', 'C1: support cannot');
select is(pg_temp.rp('s_finance', 'x'), 'ERR:22023', 'C2: a malformed id is refused');
select is(pg_temp.j(pg_temp.rp('s_finance', 'cf_refund_1001'), 'status'), 'pending', 'C3: recorded, still pending');
select is((select provider_ref from pricing.refunds where idem_key = 'tl-refund-key-01'), 'cf_refund_1001', 'C4: the provider id is stored');
select is(pg_temp.j(pg_temp.rp('s_finance', 'cf_refund_other'), 'status'), 'pending', 'C5: a second id changes nothing');
select is((select provider_ref from pricing.refunds where idem_key = 'tl-refund-key-01'), 'cf_refund_1001', 'C6: the first id stays');
select is((select count(*) from pricing.invoices where kind = 'credit_note'), 0::bigint, 'C7: no credit note while it is pending');

-- D. finishing: done gives the credit note, the list shows done and the number
select pg_temp.st('s_finance', 10, format('select public.admin_topup_refund_finish(%L, true, %L)::text', (select id from pricing.refunds where idem_key = 'tl-refund-key-01'), 'cf_refund_1001'));
select is((pg_temp.tl('s_finance')::jsonb -> 0) ->> 'refund_status', 'done', 'D1: done');
select is((pg_temp.tl('s_finance')::jsonb -> 0) ->> 'refunded', 'true', 'D2: refunded');
select ok(((pg_temp.tl('s_finance')::jsonb -> 0) ->> 'credit_note_number') like 'C19-%', 'D3: the credit note number');
select is((pg_temp.tl('s_finance')::jsonb -> 0) -> 'settle', 'null'::jsonb, 'D4: nothing left to settle');
select is(pg_temp.j(pg_temp.rp('s_finance', 'cf_refund_late'), 'status'), 'done', 'D5: a late id changes nothing on a finished refund');

select * from finish();
rollback;
