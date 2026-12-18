-- Staff console PR-5 (migration 20261231998430): row ids in the support view and the number of a row id, only for that business. Real functions, rolled back.
begin;
select no_plan();
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_owner', 's_support', 's_finance']) n;
select app.operator_register_staff('s_owner@staff.test', 'The Owner', 'owner');
select app.operator_register_staff('s_support@staff.test', 'Sia Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');

create function pg_temp.st(p_user text, p_sql text) returns text language plpgsql as $$
declare v text;
begin
  perform set_config('request.jwt.claims', case when p_user = 'anon' then '' else json_build_object('sub', tests.uid(p_user), 'role', 'authenticated', 'aal', 'aal2', 'session_id', 'sess-' || p_user || '-0001')::text end, true);
  perform set_config('request.jwt.claim.sub', case when p_user = 'anon' then '' else tests.uid(p_user)::text end, true);
  perform set_config('role', case when p_user = 'anon' then 'anon' else 'authenticated' end, true);
  execute p_sql into v;
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return v;
exception when others then
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return 'ERR:' || sqlstate;
end $$;

-- the business's rows: one phone line and one purchase being set up; another business's line
insert into ops.number_purchases (id, tenant_id, requested_by, number, kind, state, created_at, updated_at)
values ('51111111-1111-1111-1111-111111111111', tests.tid('a'), tests.uid('a_owner'), '+919000000071', 'mobile', 'mapped', now() - interval '1 hour', now() - interval '1 hour');
insert into public.phone_numbers (id, tenant_id, number, provider, inbound_on) values
  ('52222222-2222-2222-2222-222222222222', tests.tid('a'), '+919000000072', 'voicelink', true),
  ('53333333-3333-3333-3333-333333333333', tests.tid('b'), '+919000000073', 'voicelink', true);

-- A. the number of a row id: only for that business's own rows
select is(pg_temp.st('s_support', format($q$select public.admin_number_of(%L, '52222222-2222-2222-2222-222222222222') ->> 'number'$q$, tests.tid('a'))), '+919000000072', 'A1: a phone line of the business');
select is(pg_temp.st('s_support', format($q$select public.admin_number_of(%L, '51111111-1111-1111-1111-111111111111') ->> 'number'$q$, tests.tid('a'))), '+919000000071', 'A2: a purchase of the business');
select is(pg_temp.st('s_support', format($q$select public.admin_number_of(%L, '53333333-3333-3333-3333-333333333333') ->> 'number'$q$, tests.tid('a'))), null, 'A3: another business''s line gives no number');
select is(pg_temp.st('s_finance', format($q$select public.admin_number_of(%L, gen_random_uuid()) ->> 'number'$q$, tests.tid('a'))), null, 'A4: an unknown id gives no number (finance may ask)');
select is(pg_temp.st('a_owner', format($q$select public.admin_number_of(%L, '52222222-2222-2222-2222-222222222222')::text$q$, tests.tid('a'))), 'ERR:SM941', 'A5: a shop owner is not staff');

-- B. the support view carries the row ids
create temp table g as select (pg_temp.st('s_support', format($q$select public.admin_access_open(%L, 'profile', 'support_ticket', 'The shop asked about a stuck number')::text$q$, tests.tid('a')))::jsonb ->> 'access_id')::uuid as id;
create temp table r as select pg_temp.st('s_support', format($q$select public.admin_business_settings(%L, %L)::text$q$, tests.tid('a'), (select id from g)))::jsonb as j;
select is((select x ->> 'id' from r, jsonb_array_elements(j -> 'numbers' -> 'items') x where x ->> 'last4' = '0072'), '52222222-2222-2222-2222-222222222222', 'B1: a number row carries its line id');
select is((select x ->> 'id' from r, jsonb_array_elements(j -> 'numbers' -> 'setting_up') x where x ->> 'last4' = '0071'), '51111111-1111-1111-1111-111111111111', 'B2: a setting-up row carries its purchase id');
select is((select count(*) from r, jsonb_array_elements(j -> 'numbers' -> 'items') x where x ->> 'last4' = '0073'), 0::bigint, 'B3: another business''s number is not in the view');
select is((select x ->> 'renews' from r, jsonb_array_elements(j -> 'numbers' -> 'items') x where x ->> 'last4' = '0072'), 'true', 'B4: a number with no rent row yet renews');
insert into pricing.number_rent (phone_number_id, tenant_id, price_paise, paid_until, renew) values ('52222222-2222-2222-2222-222222222222', tests.tid('a'), 49900, now() + interval '20 days', false);
select is((select x ->> 'renews' from jsonb_array_elements(pg_temp.st('s_support', format($q$select public.admin_business_settings(%L, %L)::text$q$, tests.tid('a'), (select id from g)))::jsonb -> 'numbers' -> 'items') x
            where x ->> 'last4' = '0072'), 'false', 'B5: a stopped number says so (the card shows Renew again)');

select * from finish();
rollback;
