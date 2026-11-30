-- The professional invoice and the receipt e-mail (migration 20261231992793): the billing details an Owner or Admin enters (checked, second factor), copied onto each invoice, the split by the billing state,
-- the invoice read for the page, the way a payment was made, the receipt bookkeeping (the worker's list, marked once; the Owner's 3 resends).
begin;
select no_plan();
select tests.seed_two_tenants();

-- the billing server account: money functions answer only it (migration 20261231992798); a workspace's own Owner acting through the API is, in the database, this account
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
values (tests.uid('hook'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'hook@test.local', now(), '{}'::jsonb, now(), now());
select app.operator_register_billing_webhook('hook@test.local');

create function pg_temp.sc(p_user text, p_aal text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.bill(p_user text, p_aal text, p_tenant text, p_pin text, p_state text default '37') returns text language sql as $$
  select pg_temp.sc(p_user, p_aal, format($q$select public.business_profile_set_billing(%L, 'Lakshmi Silks Pvt Ltd', E'12 Brodipet\nGuntur', 'Guntur', %L, %L)::text$q$, tests.tid(p_tenant), p_state, p_pin)) $$;

-- A. the billing details
select is(pg_temp.bill('a_owner', 'aal2', 'a', '522002') like '%522002%', true, 'A1: the Owner enters the billing details with a second factor');
select is(pg_temp.bill('a_admin', 'aal2', 'a', '522003') like '%522003%', true, 'A2: an Admin may too');
select is(pg_temp.bill('a_owner', 'aal1', 'a', '522002') like 'ERR:%', true, 'A3: without a second factor it is refused');
select is(pg_temp.bill('a_sales', 'aal2', 'a', '522002'), 'ERR:42501', 'A4: sales may not');
select is(pg_temp.bill('b_owner', 'aal2', 'a', '522002'), 'ERR:42501', 'A5: another business''s Owner may not');
select is(pg_temp.bill('a_owner', 'aal2', 'a', '12345'), 'ERR:22023', 'A6: a PIN is six digits');
select is(pg_temp.bill('a_owner', 'aal2', 'a', '052002'), 'ERR:22023', 'A7: a PIN does not start with 0');
select is(pg_temp.bill('a_owner', 'aal2', 'a', '522002', '40'), 'ERR:22023', 'A8: an unknown state code is refused');
select is((select billing_pin from public.business_profile where tenant_id = tests.tid('a')), '522003', 'A9: the last good entry is what is stored');
select is((select gstin is null from public.business_profile where tenant_id = tests.tid('a')), true, 'A10: the GSTIN was not touched');

-- B. the seller's details and the split by the billing state (seller in Karnataka, 29)
update pricing.settings set seller_name = 'Example Seller Pvt Ltd', seller_gstin = '29AAGCB7383J1Z4', seller_address = E'5 MG Road\nBengaluru', seller_sac = '998439', seller_pan = 'AAGCB7383J', seller_email = 'billing@stack19.com';
select pricing.invoice(tests.tid('a'), 'topup', 'pay_280A', 50000);
select pricing.invoice(tests.tid('b'), 'topup', 'pay_280B', 50000);
select is((select tax_split from pricing.invoices where ref = 'pay_280A'), 'igst', 'B1: a buyer billed in another state (37) pays IGST');
select is((select igst_paise from pricing.invoices where ref = 'pay_280A'), 9000::bigint, 'B2: the whole GST is IGST');
select is((select tax_split from pricing.invoices where ref = 'pay_280B'), 'cgst_sgst', 'B3: a buyer with no state is taken to be in the seller''s state: CGST + SGST');
select is((select buyer_address || '|' || buyer_city || '|' || buyer_pin from pricing.invoices where ref = 'pay_280A'), E'12 Brodipet\nGuntur|Guntur|522003', 'B4: the billing address is copied onto the invoice');
select is((select buyer_name from pricing.invoices where ref = 'pay_280A'), 'Lakshmi Silks Pvt Ltd', 'B5: the legal name is the buyer name');
select is((select buyer_state_code from pricing.invoices where ref = 'pay_280A'), '37', 'B6: the billing state is the buyer state');

-- C. the invoice for the page
create function pg_temp.num(p_ref text) returns text language sql as $$ select number from pricing.invoices where ref = p_ref $$;
select is(pg_temp.sc('a_owner', 'aal1', format($q$select (public.pricing_invoice_detail(%L, %L) ->> 'seller_pan')$q$, tests.tid('a'), pg_temp.num('pay_280A'))), 'AAGCB7383J', 'C1: the Owner reads the seller''s PAN');
select is(pg_temp.sc('a_owner', 'aal1', format($q$select (public.pricing_invoice_detail(%L, %L) ->> 'buyer_pin')$q$, tests.tid('a'), pg_temp.num('pay_280A'))), '522003', 'C2: and the buyer''s PIN');
select is(pg_temp.sc('a_sales', 'aal1', format($q$select public.pricing_invoice_detail(%L, %L)::text$q$, tests.tid('a'), pg_temp.num('pay_280A'))), 'ERR:42501', 'C3: sales does not');
select is(pg_temp.sc('a_owner', 'aal1', format($q$select (public.pricing_invoice_detail(%L, %L) ->> 'no_gstin_document')$q$, tests.tid('a'), pg_temp.num('pay_280A'))), 'draft', 'C4: the no-GSTIN document is a draft until the owner of the product chooses');

-- D. how the payment was made
insert into pricing.orders (order_id, tenant_id, purpose, base_paise, total_paise, status, payment_ref, paid_at) values ('order_280O', tests.tid('a'), 'topup', 50000, 59000, 'paid', 'pay_280A', now());
select is(pg_temp.sc('hook', 'aal1', format($q$select (public.pricing_order_note_method(%L, 'order_280O', 'upi'))::text$q$, tests.tid('a'))) like '%true%', true, 'D1: the server notes the method after the confirmation');
select is((select payment_method from pricing.orders where order_id = 'order_280O'), 'upi', 'D2: stored');
select is(pg_temp.sc('hook', 'aal1', format($q$select (public.pricing_order_note_method(%L, 'order_280O', 'card'))::text$q$, tests.tid('a'))) like '%false%', true, 'D3: it is noted once, never rewritten');
select is(pg_temp.sc('hook', 'aal1', format($q$select (public.pricing_order_note_method(%L, 'order_280O', 'visa 4111'))::text$q$, tests.tid('a'))), 'ERR:22023', 'D4: only a kind of payment, never a number');
select is(pg_temp.sc('b_owner', 'aal1', format($q$select (public.pricing_order_note_method(%L, 'order_280O', 'card'))::text$q$, tests.tid('a'))), 'ERR:42501', 'D5: another business may not');
select is(pg_temp.sc('a_owner', 'aal1', format($q$select (public.pricing_invoice_detail(%L, %L) ->> 'payment_method')$q$, tests.tid('a'), pg_temp.num('pay_280A'))), 'upi', 'D6: the invoice shows the method');

-- E. the receipt bookkeeping
select is(pg_temp.sc('a_owner', 'aal1', 'select public.scheduler_receipts_due(10)::text'), 'ERR:42501', 'E1: only the worker lists receipts due');
select is(pg_temp.sc('a_owner', 'aal1', format($q$select public.scheduler_receipt_mark(%L, %L)::text$q$, tests.tid('a'), pg_temp.num('pay_280A'))), 'ERR:42501', 'E2: only the worker marks one');
select is((select receipt_sends from pricing.invoices where ref = 'pay_280A'), 0, 'E3: nothing was sent yet');
select is(pg_temp.sc('a_owner', 'aal1', format($q$select (public.pricing_invoice_resend_take(%L, %L) ->> 'allowed')$q$, tests.tid('a'), pg_temp.num('pay_280A'))), 'true', 'E4: the Owner may send it again');
update pricing.invoices set receipt_sends = 4 where ref = 'pay_280A';
select is(pg_temp.sc('a_owner', 'aal1', format($q$select (public.pricing_invoice_resend_take(%L, %L) ->> 'allowed')$q$, tests.tid('a'), pg_temp.num('pay_280A'))), 'false', 'E5: after 1 automatic and 3 more it stops');
select is(pg_temp.sc('a_sales', 'aal1', format($q$select public.pricing_invoice_resend_take(%L, %L)::text$q$, tests.tid('a'), pg_temp.num('pay_280A'))), 'ERR:42501', 'E6: sales may not');

-- F. an issued invoice is frozen (migration 20261231992797): later edits of the billing details or the seller's settings change nothing on it
create function pg_temp.doc(p_ref text) returns jsonb language sql as $$ select pricing.invoice_detail_json((select tenant_id from pricing.invoices where ref = p_ref), pg_temp.num(p_ref)) - 'receipt_sends' - 'payment_method' $$;
create temp table _before as select pg_temp.doc('pay_280A') as a, pg_temp.doc('pay_280B') as b;
select is(pg_temp.bill('a_owner', 'aal2', 'a', '560001', '29') like '%560001%', true, 'F1: the Owner later moves the billing address to another state');
select is(pg_temp.sc('b_owner', 'aal2', format($q$select public.business_profile_set_billing(%L, 'New Name', 'New street 1', 'Chennai', '33', '600001')::text$q$, tests.tid('b'))) like '%600001%', true, 'F2: a business with no billing details enters them after its invoice');
update pricing.settings set seller_name = 'Another Name', seller_address = 'Elsewhere 12345', seller_gstin = '27AAPFU0939F1ZV', seller_state_code = '27', seller_sac = '111111', seller_pan = 'AAPFU0939F', seller_email = 'x@example.test', seller_udyam = 'UDYAM-MH-01-0000001', gst_bps = 500;
select is(pg_temp.doc('pay_280A'), (select a from _before), 'F3: nothing on the first invoice changed: buyer, state, split, rate and seller are the stored copy');
select is(pg_temp.doc('pay_280B'), (select b from _before), 'F4: an invoice issued with no buyer state shows none, even after one is entered');
select is(pg_temp.doc('pay_280B') ->> 'buyer_state_code', null, 'F5: no later-entered state appears');
select is(pg_temp.doc('pay_280B') ->> 'tax_split', 'cgst_sgst', 'F6: and it keeps its stored split');
select is(pg_temp.sc('a_owner', 'aal1', format($q$select (public.pricing_invoice_detail(%L, %L) ->> 'seller_name')$q$, tests.tid('a'), pg_temp.num('pay_280A'))), 'Example Seller Pvt Ltd', 'F7: the Owner''s page reads the stored seller');
select pricing.invoice(tests.tid('a'), 'credit_note', 'rf_280A', -50000, -9000, pg_temp.num('pay_280A')) where false;
select pricing.invoice(tests.tid('a'), 'credit_note', 'rf_280A', 50000, 9000, pg_temp.num('pay_280A'));
select is((select buyer_state_code || '|' || buyer_pin || '|' || tax_split from pricing.invoices where ref = 'rf_280A'), '37|522003|igst', 'F8: a credit note mirrors the invoice it reduces, not today''s billing details');

select * from finish();
rollback;
