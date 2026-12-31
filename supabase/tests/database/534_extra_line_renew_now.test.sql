-- Number renewal part 4b (migration 20261231998903): "Renew now" for an extra line.
begin;
select no_plan();
select tests.seed_two_tenants();

create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.now_(p_user text default 'a_owner', p_aal text default 'aal2') returns text language sql as $$
  select pg_temp.sc(p_user, format('select public.extra_line_renew_now(%L, %L)::text', tests.tid('a'), tests.rid('xl1')), p_aal) $$;
create function pg_temp.j(p text) returns jsonb language sql as $$ select case when p like 'ERR:%' then jsonb_build_object('status', p) else p::jsonb end $$;
create function pg_temp.line() returns pricing.extra_lines language sql as $$ select * from pricing.extra_lines where id = tests.rid('xl1') $$;

insert into pricing.extra_lines (id, tenant_id, status, price_paise, paid_until, channel_state, channel_ref, buy_key, created_by)
values (tests.rid('xl1'), tests.tid('a'), 'grace', 19900, now() - interval '1 day', 'bought', 'ch-1', 'renew-now-test-1', tests.uid('a_owner'));
update pricing.extra_lines set grace_until = now() + interval '2 days' where id = tests.rid('xl1');

select is(pg_temp.now_('a_admin'), 'ERR:42501', 'A1 an Admin may not');
select is(pg_temp.now_('a_owner', 'aal1'), 'ERR:SM306', 'A2 nor the Owner without the second factor');
select is(pg_temp.sc('b_owner', format('select public.extra_line_renew_now(%L, %L)::text', tests.tid('b'), tests.rid('xl1'))), 'ERR:SM958', 'A3 another business''s line is not found');

select is(pg_temp.now_(), 'ERR:SM957', 'B1 no credits: refused');
select is((pg_temp.line()).status, 'grace', 'B2 and nothing changed');
select pricing.credit(tests.tid('a'), 'topup', 'xl_1', 100000);
select is(pg_temp.j(pg_temp.now_()) ->> 'status', 'active', 'B3 a line in grace works again at once');
select is(pricing.balance_of(tests.tid('a')), 80100::bigint, 'B4 one month (Rs 199) left the credits');
select is(pg_temp.j(pg_temp.now_()) ->> 'status', 'active', 'B5 pressed again (paid a month ahead): nothing more');
select is(pricing.balance_of(tests.tid('a')), 80100::bigint, 'B6 one month only');

update pricing.extra_lines set paid_until = now() + interval '3 days', cancel_at_period_end = true where id = tests.rid('xl1');
create temp table before as select paid_until from pricing.extra_lines where id = tests.rid('xl1');
select is(pg_temp.j(pg_temp.now_()) ->> 'status', 'active', 'C1 due in 3 days: paid early');
select is((pg_temp.line()).paid_until, (select paid_until + interval '1 month' from before), 'C2 from its paid-until date');
select is((pg_temp.line()).cancel_at_period_end, false, 'C3 a line set to end is kept again');

update pricing.extra_lines set status = 'paused', paused_at = now(), paid_until = now() - interval '5 days' where id = tests.rid('xl1');
select is(pg_temp.j(pg_temp.now_()) ->> 'status', 'active', 'D1 a paused line is paid again');
select is((pg_temp.line()).channel_state, 'checking', 'D2 and resumes through checking (its channel was given back), as the monthly pass does');
select is((select count(*)::int from pricing.usage where tenant_id = tests.tid('a') and kind = 'line'), 3, 'D3 three months taken, three statement lines');

update pricing.extra_lines set status = 'ended', ended_at = now() where id = tests.rid('xl1');
select is(pg_temp.now_(), 'ERR:SM958', 'E1 an ended line cannot be renewed');

select * from finish();
rollback;
