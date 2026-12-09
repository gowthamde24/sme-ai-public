-- Migration 20261231997895: a WhatsApp account, a phone-number registration and a phone number are bound by the server's own identity (…_for), on behalf of an Owner; a person calling the old functions
-- directly is refused unless the switch `client_account_saves` is on.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('x5@test.local');
update public.platform_flags set enabled = false where key = 'client_account_saves';

create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin
  perform tests.as_aal('aal2');
  return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;

-- A: a person, directly
select is(pg_temp.q('a_owner', format($q$select public.whatsapp_account_save(%L, '200000000000001', '100000000000001', '+91 98765 43210', true, 'default')::text$q$, tests.tid('a'))), 'ERR:42501', 'A1 an Owner cannot bind a WhatsApp account directly');
select is(pg_temp.q('a_owner', format($q$select public.phone_kyc_save(%L, %L, 'gst', 'abcdef1234', 'ABCDEFGH-1234', 'accepted')::text$q$, tests.tid('a'), gen_random_uuid())), 'ERR:42501', 'A2 nor mark a registration accepted');
select is(pg_temp.q('a_owner', format($q$select public.phone_number_attach(%L, '+919800000999', %L, 'abcdef1234')::text$q$, tests.tid('a'), 'sme-ws-' || tests.tid('a') || '-plivo-token')), 'ERR:42501', 'A3 nor attach a phone number');

-- B: the server, for an Owner
select is(pg_temp.q('x5', format($q$select public.whatsapp_account_save_for(%L, %L, '200000000000001', '100000000000001', '+91 98765 43210', true, 'default') ->> 'configured'$q$, tests.uid('a_owner'), tests.tid('a'))), 'true', 'B1 the server binds the account for the Owner');
select is((select created_by::text from integrations.whatsapp_accounts where tenant_id = tests.tid('a')), tests.uid('a_owner')::text, 'B2 recorded as the Owner''s');
select is(pg_temp.q('x5', format($q$select public.whatsapp_account_save_for(%L, %L, '200000000000002', '100000000000002', '+91 98765 43211', true, 'default')::text$q$, tests.uid('a_viewer'), tests.tid('a'))) like 'ERR:%', true, 'B3 not for a person who is not an Owner of the workspace');
select is(pg_temp.q('x5', format($q$select public.whatsapp_account_save_for(%L, %L, '200000000000003', '100000000000003', '+91 98765 43212', true, 'default')::text$q$, tests.uid('b_owner'), tests.tid('a'))) like 'ERR:%', true, 'B4 nor for the Owner of another workspace');
select is(pg_temp.q('a_owner', format($q$select public.whatsapp_account_save_for(%L, %L, '200000000000004', '100000000000004', '+91 98765 43213', true, 'default')::text$q$, tests.uid('a_owner'), tests.tid('a'))) like 'ERR:%', true, 'B5 a person cannot use the server''s function, even naming themselves');
select is(pg_temp.q('x5', format($q$select public.phone_kyc_save_for(%L, %L, %L, 'gst', 'abcdef1234', 'ABCDEFGH-1234', 'accepted') ->> 'status'$q$, tests.uid('a_owner'), tests.tid('a'), '00000000-0000-4000-8000-0000000000c1')), 'accepted', 'B6 the server records an accepted registration');
select is(pg_temp.q('x5', format($q$select public.phone_number_attach_for(%L, %L, '+919800000999', %L, 'abcdef1234') ->> 'number'$q$, tests.uid('a_owner'), tests.tid('a'), 'sme-ws-' || tests.tid('a') || '-plivo-token')), '+919800000999', 'B7 and attaches the number');
select is(pg_temp.q('x5', format($q$select public.phone_number_attach_for(%L, %L, '+919800000998', %L, 'abcdef1234')::text$q$, tests.uid('b_owner'), tests.tid('b'), 'sme-ws-' || tests.tid('b') || '-plivo-token')) like 'ERR:%', true, 'B8 a workspace without an accepted registration of its own gets none');

-- C: with the switch on the old functions work as before
update public.platform_flags set enabled = true where key = 'client_account_saves';
select is(pg_temp.q('b_owner', format($q$select public.phone_kyc_save(%L, %L, 'gst', null, null, 'preparing') ->> 'status'$q$, tests.tid('b'), '00000000-0000-4000-8000-0000000000c2')), 'preparing', 'C1 switch on: as before');
select is((select enabled::text from public.platform_flags where key = 'client_account_saves'), 'true', 'C2 (the switch is what turned it on)');
select ok(not has_function_privilege('anon', 'public.whatsapp_account_save_for(uuid, uuid, text, text, text, boolean, text)', 'execute'), 'D1 anon cannot call the server functions');

select * from finish();
rollback;
