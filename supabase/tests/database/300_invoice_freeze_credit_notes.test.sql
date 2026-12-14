-- The invoice series (migration 20261231993500, 30 Nov 2026): issued documents are frozen, counters only go forward, staff can raise a credit note against any invoice, and a reported refund without a note is an alert.
begin;
select no_plan();
update admin.step_up_settings set required = true;   -- (14 Dec 2026) these tests prove the step-up itself: it is off by default, on here
select tests.seed_two_tenants();

create function pg_temp.err(p_sql text) returns text language plpgsql as $$
begin execute p_sql; return 'done'; exception when others then return 'ERR:' || sqlstate; end $$;

select pg_temp.err(format($q$select pricing.invoice(%L, 'subscription', 'pay_300A', 100000)$q$, tests.tid('a')));
create temp table pg_temp_inv as select number from pricing.invoices where tenant_id = tests.tid('a') and ref = 'pay_300A';

-- A. frozen
select is(pg_temp.err($q$update pricing.invoices set total_paise = 1, subtotal_paise = 1, gst_paise = 0 where ref = 'pay_300A'$q$), 'ERR:23001', 'A1 an amount cannot be changed');
select is(pg_temp.err($q$update pricing.invoices set buyer_name = 'Somebody Else' where ref = 'pay_300A'$q$), 'ERR:23001', 'A2 nor the buyer');
select is(pg_temp.err($q$update pricing.invoices set number = 'S19-2627-999999' where ref = 'pay_300A'$q$), 'ERR:23001', 'A3 nor the number');
select is(pg_temp.err($q$delete from pricing.invoices where ref = 'pay_300A'$q$), 'ERR:23001', 'A4 it cannot be removed');
select is(pg_temp.err($q$truncate pricing.invoices cascade$q$), 'ERR:23001', 'A5 nor the table emptied');
select is(pg_temp.err($q$update pricing.invoices set receipt_sends = receipt_sends + 1, receipt_sent_at = now() where ref = 'pay_300A'$q$), 'done', 'A6 the receipt bookkeeping still moves');
select is(pg_temp.err($q$update pricing.invoice_counters set last_no = last_no - 1$q$), 'ERR:23001', 'A7 a counter never goes back');
select is(pg_temp.err($q$delete from pricing.invoice_counters$q$), 'ERR:23001', 'A8 nor away');
select is(pg_temp.err($q$update pricing.invoice_counters set last_no = last_no + 0$q$), 'done', 'A9 forward is fine');

-- B. the next invoices keep numbering
select pg_temp.err(format($q$select pricing.invoice(%L, 'subscription', 'pay_300B', 5000)$q$, tests.tid('a')));
select is((select (split_part(b.number, '-', 3))::int - (split_part(a.number, '-', 3))::int from pricing.invoices a, pricing.invoices b where a.ref = 'pay_300A' and b.ref = 'pay_300B'), 1, 'B1 no gap, no repeat');

-- C. who may raise a note
select is(has_function_privilege('anon', 'public.admin_invoice_credit_note(uuid, text, bigint, text, text, text)', 'execute'), false, 'C1 never anon');
create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
select is(pg_temp.val('a_owner', format($q$select public.admin_invoice_credit_note(%L, %L, 1000, 'other', 'test reason', 'k_00000001')::text$q$, tests.tid('a'), (select number from pg_temp_inv))), 'ERR:SM941', 'C2 the business''s own Owner is not Stack19 staff');

-- D. the refund report
select is(pg_temp.val('a_owner', $q$select public.scheduler_billing_refund_seen('order_300X', '555300')::text$q$), 'ERR:42501', 'D1 only the billing webhook''s account reports a refund');

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_support', 's_finance']) n;
-- (no 'owner' staff is made here: a database that is in use has one already; owner and finance have the same rights in these actions)
select app.operator_register_staff('s_support@staff.test', 'Anu Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');

-- like st(), but the token also carries the sign-in steps: a password and a code entered `p_age` seconds ago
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

create function pg_temp.cn(p_user text, p_age integer, p_amount bigint, p_key text) returns text language sql as $$
  select pg_temp.sc(p_user, p_age, format($q$select public.admin_invoice_credit_note(%L, %L, %s, 'customer_asked', 'Refunded on request', %L)::text$q$, tests.tid('a'), (select number from pg_temp_inv), p_amount, p_key)) $$;
-- the invoice: 100000 + 18% = 118000
select is(pg_temp.cn('s_support', 10, 1000, 'k_00000001'), 'ERR:42501', 'E1 support staff cannot raise a note');
select is(pg_temp.cn('s_finance', 900, 1000, 'k_00000001'), 'ERR:SM948', 'E2 a fresh authenticator code is needed');
select is(pg_temp.cn('s_finance', 10, 118001, 'k_00000001'), 'ERR:SM963', 'E3 never more than the invoice');
select is(pg_temp.cn('s_finance', 10, 59001, 'k_00000001')::jsonb ->> 'gst_paise', '9000', 'E4 part of it carries its own share of the tax');
select is(pg_temp.cn('s_finance', 10, 59001, 'k_00000001')::jsonb ->> 'replayed', 'true', 'E5 the same request again is the same note');
select is(pg_temp.cn('s_finance', 10, 100, 'k_00000001'), 'ERR:22023', 'E6 a key cannot be reused for another amount');
select is((select count(*)::int from pricing.invoices where tenant_id = tests.tid('a') and kind = 'credit_note'), 1, 'E7 one note');
select is(pg_temp.cn('s_finance', 10, 59000, 'k_00000002'), 'ERR:SM963', 'E8 only what is left');
select is(pg_temp.cn('s_finance', 10, 58999, 'cf555300')::jsonb ->> 'gst_paise', '9000', 'E9 the last note takes exactly the tax that is left');
select is((select sum(total_paise)::bigint || '/' || sum(gst_paise)::bigint from pricing.invoices where tenant_id = tests.tid('a') and kind = 'credit_note'), '118000/18000', 'E10 the notes add up to the invoice, to the paisa');
select is((select count(*)::int from pricing.invoices where tenant_id = tests.tid('a') and kind = 'credit_note' and against_number = (select number from pg_temp_inv) and number like 'C19-%'), 2, 'E11 each names the invoice, in the credit-note series');
select is((select count(*)::int from admin.audit where action = 'credit_note' and tenant_id = tests.tid('a')), 2, 'E12 each is in the staff log');

-- F. a refund the provider reports: an alert until a note exists
insert into pricing.events (tenant_id, event_id, kind) values (tests.tid('a'), 'rf:777001', 'refund_seen'), (tests.tid('a'), 'rf:555300', 'refund_seen');
select is((select jsonb_array_length(admin.refund_note_alerts('finance'))), 1, 'F1 a refund without a note is listed; one raised with its key is not');
select is((select jsonb_array_length(admin.refund_note_alerts('support'))), 0, 'F2 for those who can raise one');
select ok(pg_temp.sc('s_finance', 10, $q$select public.admin_alerts_list(false)::text$q$) like '%refund_without_credit_note%', 'F3 the staff alert list carries it');

select * from finish();
rollback;
