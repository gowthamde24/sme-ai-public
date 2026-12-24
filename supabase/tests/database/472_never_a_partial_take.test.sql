-- A renewal takes the whole price or nothing (migrations 20261231998813 and 998814). A call's charge that commits between "read the balance" and "take it" is played here by a balance_of
-- that answers too much, as the stale read did; the same with two real connections: tests/integration/test_never_a_partial_take.py.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('outsider@test.local');

create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.left_in_wallet() returns bigint language sql as $$ select coalesce(sum(remaining_paise), 0)::bigint from pricing.wallet_lots where tenant_id = tests.tid('a') $$;
create function pg_temp.kinds(p_kind text) returns integer language sql as $$ select count(*)::integer from pricing.usage where tenant_id = tests.tid('a') and kind = p_kind $$;

create function pg_temp.err(p_sql text) returns text language plpgsql as $$ begin execute p_sql; return 'none'; exception when others then return sqlstate; end $$;
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid('s_finance'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 's_finance@staff.test', now(), '{"display_name": "s_finance"}', now(), now();
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');
create function pg_temp.debit(p_paise bigint, p_key text) returns text language plpgsql as $$   -- a staff member of finance with a fresh second factor (as in 288)
declare v text;
begin
  perform set_config('request.jwt.claims', json_build_object('sub', tests.uid('s_finance'), 'role', 'authenticated', 'aal', 'aal2', 'session_id', 'sess-finance-0001',
    'amr', json_build_array(json_build_object('method', 'totp', 'timestamp', extract(epoch from now())::bigint - 10)))::text, true);
  v := tests.tid('a')::text;
  perform set_config('role', 'authenticated', true);
  v := public.admin_wallet_debit(v::uuid, p_paise, p_paise, 'other', 'agreed on the call', p_key)::text;
  reset role;
  return v;
exception when others then
  reset role;
  return 'ERR:' || sqlstate;
end $$;

insert into public.phone_numbers (tenant_id, number) values (tests.tid('a'), '+918044440401');
select app.operator_set_number_rent(true);
select pg_temp.sc('outsider', 'select public.number_rent_renew(50)::text');

-- A. the helper: all or nothing, over several lots, free credits first as before
select pricing.credit(tests.tid('a'), 'refund', 'part_a_free', 5000), pricing.credit(tests.tid('a'), 'topup', 'part_a_paid', 12500);
select is(pricing.spend_whole(tests.tid('a'), 19900), false, 'A1: Rs 175 for Rs 199: no');
select is(pg_temp.left_in_wallet(), 17500::bigint, 'A2: and nothing was taken from any of the two lots');
select is(pricing.spend_whole(tests.tid('a'), 7500), true, 'A3: Rs 75 is there: yes');
select is((select string_agg(source || ':' || remaining_paise, ',' order by source) from pricing.wallet_lots where tenant_id = tests.tid('a')), 'refund:0,topup:10000', 'A4: taken once, the free credits first');
select is(pricing.spend_whole(tests.tid('a'), 10000), true, 'A5: exactly what is there: yes');
select is(pricing.spend(tests.tid('a'), 100), 100::bigint, 'A6: a call is still charged with what is there and its shortfall told');
select ok(not has_function_privilege('authenticated', 'pricing.spend_whole(uuid,bigint)', 'execute') and not has_function_privilege('anon', 'pricing.spend_whole(uuid,bigint)', 'execute')
          and not has_function_privilege('service_role', 'pricing.spend_whole(uuid,bigint)', 'execute'), 'A7: no client role may call it');

select is(pg_temp.err('select pricing.spend_whole(tests.tid(''a''), 0)'), '22023', 'A8: nothing to take is refused, never "paid"');
select is(pg_temp.err('select pricing.spend_whole(tests.tid(''a''), -100)'), '22023', 'A9: nor less than nothing');
select is(pg_temp.err('select pricing.spend_whole(tests.tid(''a''), null)'), '22023', 'A10: nor an unknown amount');

-- B. the stale read: the balance says enough, the wallet holds less
select pricing.credit(tests.tid('a'), 'topup', 'part_b', 17500);
insert into pricing.extra_lines (tenant_id, buy_key, created_by, price_paise, status, channel_state, paid_until) values (tests.tid('a'), 'part_line_1', tests.uid('a_owner'), 19900, 'active', 'bought', now() - interval '1 hour');
update pricing.number_rent set paid_until = now() - interval '1 hour' where tenant_id = tests.tid('a');
create temp table the_real_one as select pg_get_functiondef('pricing.balance_of(uuid)'::regprocedure) as def;
create or replace function pricing.balance_of(p_tenant uuid) returns bigint language sql stable set search_path = '' as $$ select 100000::bigint $$;
select is(pg_temp.sc('outsider', 'select public.extra_lines_renew(50)::text')::jsonb ->> 'grace', '1', 'B1: the line is not paid: its grace days start');
select is(pg_temp.left_in_wallet(), 17500::bigint, 'B2: and the Rs 175 are still there');
select is(pg_temp.sc('outsider', 'select public.number_rent_renew(50)::text')::jsonb ->> 'grace', '1', 'B3: the same for the number''s rent');
select is(pg_temp.left_in_wallet(), 17500::bigint, 'B4: the Rs 175 are still there');
select is(pg_temp.sc('a_owner', format('select public.line_reserve_place(%L)::text', tests.tid('a')))::jsonb ->> 'reason', 'credits_needed', 'B5: the first number''s reserve: credits needed');
select is(pg_temp.left_in_wallet(), 17500::bigint, 'B6: the Rs 175 are still there');
select is(pg_temp.debit(20000, 'part-debit-1'), 'ERR:22023', 'B8: staff take back more than is there: the balance is lower');
select is(pg_temp.left_in_wallet(), 17500::bigint, 'B9: the Rs 175 are still there');
select is(pg_temp.kinds('line') + pg_temp.kinds('number_rent') + pg_temp.kinds('number_reserved') + pg_temp.kinds('adjustment'), 0, 'B10: no statement row for something that was not paid');
do $$ begin execute (select def from the_real_one); end $$;

-- C. paid in full: once, with its statement row
select pricing.credit(tests.tid('a'), 'topup', 'part_c', 60000);
select is(pg_temp.sc('outsider', 'select public.extra_lines_renew(50)::text')::jsonb ->> 'renewed', '1', 'C1: enough credits: the line is paid');
select is(pg_temp.sc('outsider', 'select public.number_rent_renew(50)::text')::jsonb ->> 'renewed', '1', 'C2: and the number');
select is(pg_temp.left_in_wallet(), 7700::bigint, 'C3: exactly Rs 199 and Rs 499 were taken');
select is(pg_temp.kinds('line') || '/' || pg_temp.kinds('number_rent'), '1/1', 'C4: with one statement row each');

select is(pg_temp.debit(2700, 'part-debit-2')::jsonb ->> 'balance_paise', '5000', 'C5: staff take back what is there');
select is(pg_temp.kinds('adjustment'), 1, 'C6: with its statement row');

-- D. two clicks wait for each other, a call's charge doesn't wait for them (its statement row only refers to the workspace)
select is((select count(*)::int from unnest(array['public.line_reserve_place(uuid)', 'public.number_claim_begin(uuid,text,text)']) f where pg_get_functiondef(f::regprocedure) ~ 'tenants t where t.id = p_tenant_id for no key update;'), 2, 'D1: both take the weaker lock on the workspace');

select * from finish();
rollback;
