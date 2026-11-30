-- The staff invoice register (migration 20261231993600, 30 Nov 2026): the export carries the tax split, and every document of a period can be read together, by Stack19's owner and finance staff only.
begin;
select no_plan();
select tests.seed_two_tenants();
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


select pricing.invoice(tests.tid('a'), 'subscription', 'pay_301A', 100000);
select pricing.invoice(tests.tid('b'), 'subscription', 'pay_301B', 5000);
create function pg_temp.today() returns text language sql as $$ select (now() at time zone 'Asia/Kolkata')::date::text $$;
create function pg_temp.docs(p_user text, p_max integer) returns text language sql as $$
  select pg_temp.sc(p_user, 10, format($q$select public.admin_invoice_documents(%L, %L, %s)::text$q$, pg_temp.today(), pg_temp.today(), p_max)) $$;

select is(has_function_privilege('anon', 'public.admin_invoice_documents(date, date, integer)', 'execute'), false, 'A1 never anon');
select is(pg_temp.docs('a_owner', 200), 'ERR:SM941', 'A2 a business''s Owner is not Stack19 staff');
select is(pg_temp.docs('s_support', 200), 'ERR:42501', 'A3 nor may support staff take every business''s invoices');
select is(pg_temp.docs('s_finance', 200)::jsonb ->> 'count', '2', 'B1 finance gets the period');
select is(jsonb_array_length(pg_temp.docs('s_finance', 200)::jsonb -> 'items'), 2, 'B2 every document in full');
select ok(pg_temp.docs('s_finance', 200)::jsonb -> 'items' -> 0 ?& array['number', 'total_paise', 'buyer_name', 'seller_name', 'business_name', 'cgst_paise'], 'B3 with what the sheet and the register need');
select is(pg_temp.docs('s_finance', 1)::jsonb ->> 'too_many', 'true', 'B4 more than fit is said');
select is(jsonb_array_length(pg_temp.docs('s_finance', 1)::jsonb -> 'items'), 0, 'B5 and no part is passed off as the whole');
select ok((select count(*) from admin.audit where action = 'read' and target_kind = 'invoice') >= 2, 'B6 the reads are in the staff log');
select ok(pg_temp.sc('s_finance', 10, format($q$select public.admin_money_export(%L, %L)::text$q$, pg_temp.today(), pg_temp.today()))::jsonb -> 'items' -> 0 ?& array['cgst_paise', 'sgst_paise', 'igst_paise', 'buyer_state_code', 'sac', 'against_number'], 'C1 the export carries what a GST return needs');

select * from finish();
rollback;
