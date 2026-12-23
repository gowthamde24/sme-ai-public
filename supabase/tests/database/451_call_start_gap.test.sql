-- 1.2 seconds between two of our own call starts (migration 20261231998770): one row with one time; only the phone server's own account takes a start time; the times are 2.2 seconds apart; a queue of more than 10 seconds takes
-- nobody; an old time never blocks. (Two sessions at once: tests/integration/test_call_start_gap.py.)
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('outsider@test.local');

create function pg_temp.take(p_user text) returns text language plpgsql as $$
begin perform tests.as_aal('aal1'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, 'select public.phone_call_start_reserve()::text');
exception when others then return 'ERR:' || sqlstate;
end $$;

-- A. the table is closed and holds one time only
select is((select count(*) from ops.call_start_gap), 1::bigint, 'A1: one row');
select throws_ok('insert into ops.call_start_gap (only_row) values (false)', '23514', null, 'A2: and never a second one');
select is((select bool_or(has_table_privilege(r, 'ops.call_start_gap', p)) from unnest(array['anon', 'authenticated', 'service_role']) r, unnest(array['select', 'insert', 'update', 'delete']) p), false, 'A3: no client role reads or writes it');
select is((select relrowsecurity and relforcerowsecurity from pg_class where oid = 'ops.call_start_gap'::regclass), true, 'A4: row level security is on and forced');
select is((select string_agg(attname::text, ',' order by attnum) from pg_attribute where attrelid = 'ops.call_start_gap'::regclass and attnum > 0 and not attisdropped), 'only_row,next_start', 'A5: nothing about a business, a person or a call');

-- B. who may take a start time
update ops.call_start_gap set next_start = clock_timestamp() - interval '1 day' where only_row;
select is(pg_temp.take('a_owner'), 'ERR:42501', 'B1: an Owner may not');
select is(pg_temp.take('a_sales'), 'ERR:42501', 'B2: nor anybody else of a business');
select is(pg_temp.take('anon'), 'ERR:42501', 'B3: nor a visitor');
select cmp_ok((select next_start from ops.call_start_gap), '<', clock_timestamp() - interval '23 hours', 'B4: and none of them moved the time');

-- C. the start times
select is(pg_temp.take('outsider'), '0', 'C1: after an old time the call starts now');
select cmp_ok(pg_temp.take('outsider')::integer, '>', 1200, 'C2: the next one waits more than 1.2 seconds');
select cmp_ok((select next_start from ops.call_start_gap), '<=', clock_timestamp() + interval '4.4 seconds', 'C3: each start takes 2.2 seconds and no more, so a process that dies costs one start');
update ops.call_start_gap set next_start = clock_timestamp() + interval '9 seconds' where only_row;
select ok((select w between 7000 and 9000 from (select pg_temp.take('outsider')::integer as w offset 0) t), 'D1: a queue of 9 seconds still takes one');   -- offset 0: BETWEEN names its value twice, and the start time must be taken once
create temp table before_d as select next_start from ops.call_start_gap;
select is(pg_temp.take('outsider'), null::text, 'D2: a queue of more than 10 seconds takes nobody');
select is((select next_start from ops.call_start_gap), (select next_start from before_d), 'D3: and does not grow');

-- E. the clock was set back (migration 20261231998775)
update ops.call_start_gap set next_start = clock_timestamp() + interval '1 hour' where only_row;
select is(pg_temp.take('outsider'), '0', 'E1: a next start an hour ahead cannot be real: the call starts now');
select cmp_ok((select next_start from ops.call_start_gap), '<=', clock_timestamp() + interval '2.2 seconds', 'E2: and the row is right again');

select * from finish();
rollback;
