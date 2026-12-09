-- Phone number rent, monthly (migration 20261231997904): off until Stack19 turns it on; a number is paid for a month, then its rent is taken from the credits once; not enough credits gives 3 days of grace and then the
-- number is HELD (never released); a warning shows 3 days before; credits added renew it; an exempt workspace is never charged; only the worker's account runs the pass.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('outsider@test.local');

create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal1'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.renew() returns jsonb language plpgsql as $$
begin return pg_temp.sc('outsider', 'select public.number_rent_renew(50)::text')::jsonb; end $$;
create function pg_temp.item(p_user text) returns text language plpgsql as $$
begin return pg_temp.sc(p_user, format('select count(*)::text from app.today_line_renewal(%L)', tests.tid('a'))); end $$;

insert into public.phone_numbers (tenant_id, number) values (tests.tid('a'), '+918044440201');

-- A. off at the start
select is(pg_temp.renew() ->> 'enabled', 'false', 'A1: the platform switch is off at the start: the pass does nothing');
select is((select count(*)::int from pricing.number_rent), 0, 'A2: and no row is made');
select is(pg_temp.sc('a_owner', 'select public.number_rent_renew(50)::text'), 'ERR:42501', 'A3: only the worker''s account runs the pass');
select is(pg_temp.item('a_owner'), '0', 'A4: no Needs-you item while it is off');

-- B. a number is paid for its first month
select app.operator_set_number_rent(true);
select is(pg_temp.renew() ->> 'seeded', '1', 'B1: switched on: the number gets its rent row');
select ok((select paid_until between now() + interval '27 days' and now() + interval '32 days' from pricing.number_rent), 'B2: paid for about a month');
select is(pg_temp.renew() ->> 'renewed', '0', 'B3: nothing is taken before the month is over');
select is(pricing.balance_of(tests.tid('a')), 0::bigint, 'B4: and the balance is untouched');

-- C. the rent is taken once a month from the credits
select pricing.credit(tests.tid('a'), 'topup', 'rent_1', 100000);
update pricing.number_rent set paid_until = now() - interval '1 hour';
select is(pg_temp.renew() ->> 'renewed', '1', 'C1: the month is over: the rent is taken');
select is(pricing.balance_of(tests.tid('a')), 50100::bigint, 'C2: Rs 499 left the credits');
select is((select kind || '/' || charged_paise from pricing.usage where tenant_id = tests.tid('a') and kind = 'number_rent'), 'number_rent/49900', 'C3: the statement has one rent line');
select ok((select paid_until > now() + interval '27 days' from pricing.number_rent), 'C4: paid for another month');
select is(pg_temp.renew() ->> 'renewed', '0', 'C5: running the pass again takes nothing more');

-- D. no credits: grace, then held (never released)
update pricing.wallet_lots set remaining_paise = 0 where tenant_id = tests.tid('a');
update pricing.number_rent set paid_until = now() - interval '1 hour';
select is(pg_temp.renew() ->> 'grace', '1', 'D1: not enough credits: grace');
select ok((select status = 'grace' and grace_until between now() + interval '2 days 23 hours' and now() + interval '3 days 1 hour' from pricing.number_rent), 'D2: three days of grace');
select is(pg_temp.item('a_owner'), '1', 'D3: the Owner has a Needs-you item');
select is(pg_temp.item('a_viewer'), '0', 'D4: a viewer has none');
select is(pg_temp.renew() ->> 'held', '0', 'D5: nothing is held inside the grace days');
update pricing.number_rent set grace_until = now() - interval '1 minute';
select is(pg_temp.renew() ->> 'held', '1', 'D6: after the grace days the number is held');
select is((select count(*)::int from public.phone_numbers where tenant_id = tests.tid('a')), 1, 'D7: the number is still the business''s (nothing is released)');
select is(pg_temp.item('a_owner'), '1', 'D8: the Needs-you item stays');
select pricing.credit(tests.tid('a'), 'topup', 'rent_2', 100000);
select is(pg_temp.renew() ->> 'renewed', '1', 'D9: credits added: the next pass renews it');
select is((select status from pricing.number_rent), 'active', 'D10: and it is active again');
select is(pg_temp.item('a_owner'), '0', 'D11: the item is gone');

-- E. a warning before the renewal
update pricing.wallet_lots set remaining_paise = 0 where tenant_id = tests.tid('a');
update pricing.number_rent set paid_until = now() + interval '2 days';
select is(pg_temp.item('a_owner'), '1', 'E1: two days before the rent, with too few credits: a warning');
select pricing.credit(tests.tid('a'), 'topup', 'rent_3', 60000);
select is(pg_temp.item('a_owner'), '0', 'E2: enough credits: no warning');
update pricing.number_rent set paid_until = now() + interval '10 days';
update pricing.wallet_lots set remaining_paise = 0 where tenant_id = tests.tid('a');
select is(pg_temp.item('a_owner'), '0', 'E3: ten days before: no warning yet');

-- F. an exempt workspace is never charged
update public.tenants set billing_exempt = true where id = tests.tid('a');
update pricing.number_rent set paid_until = now() - interval '1 hour';
select is(pg_temp.renew() ->> 'renewed', '1', 'F1: its month advances');
select is((select count(*)::int from pricing.usage where tenant_id = tests.tid('a') and kind = 'number_rent'), 1, 'F2: and no new charge (the one line is from C)');
select is(pg_temp.item('a_owner'), '0', 'F3: no Needs-you item for an exempt workspace');

-- G. the switch off again, and the statement words
select app.operator_set_number_rent(false);
select is(pg_temp.renew() ->> 'enabled', 'false', 'G1: switched off: the pass does nothing');
select is(position($q$'Phone number rent'$q$ in pg_get_functiondef('public.pricing_statement(uuid,date,date,integer,timestamptz)'::regprocedure)) > 0, true, 'G2: the statement says Phone number rent');

select * from finish();
rollback;
