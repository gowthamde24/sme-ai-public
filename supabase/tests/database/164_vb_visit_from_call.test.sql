-- Visit booking from a call (migration 20261231180000): the scheduler reads the next free slots (only with the visits module); a call whose caller picked one is on Today until marked done.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.open_gate('a');
select app.operator_register_scheduler('x5@test.local');

create function pg_temp.pin(p_instant timestamptz) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant::text);
end $fn$;
select pg_temp.pin('2026-11-02T11:00:00+05:30'::timestamptz);   -- a Monday, 11:00 India time
create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin
  return tests.scalar_as(tests.uid(p_user), format(p_sql, tests.tid('a')));
exception when others then return 'ERR:' || sqlstate;
end $$;

select ok(app.module_enabled(tests.tid('a'), 'visits'), 'S0 (the visits module is on)');
select is(pg_temp.q('x5', $q$select public.visit_slots_for_call(%L)::text$q$), '[]', 'S1 no saved opening hours: no time is offered (migration 20261231998799)');
insert into public.store_settings (tenant_id, weekly_hours) values (tests.tid('a'), app.visit_default_hours());

select ok((pg_temp.q('x5', $q$select jsonb_array_length(public.visit_slots_for_call(%L))::text$q$))::int between 1 and 6, 'A1 the scheduler reads the next free slots (at most 6)');
select ok(pg_temp.q('x5', $q$select (public.visit_slots_for_call(%L) -> 0 ->> 'starts_at')::timestamptz >= timestamptz '2026-11-02T11:30:00+05:30'$q$)::boolean, 'A2 none sooner than 30 minutes from now');
select is(pg_temp.q('a_owner', $q$select public.visit_slots_for_call(%L)::text$q$), 'ERR:42501', 'A3 a person does not use the call door');
select is(pg_temp.q('x5', $q$select public.visit_slots_for_call(%L, 9)::text$q$), 'ERR:22023', 'A4 at most a week ahead');

-- migration 20261231998812: a walk-in shop's call (twelve) is spread over the day; every other call (six) and the WhatsApp offer (five or fewer) are the earliest times as before
create function pg_temp.times(p_limit integer) returns text language sql as $$
  select string_agg(to_char((x ->> 'date')::date, 'DD') || ' ' || (x ->> 'start'), ', ' order by (x ->> 'starts_at')::timestamptz)
    from jsonb_array_elements(pg_temp.q('x5', format('select public.visit_slots_for_call(%%L, 3, %s)::text', p_limit))::jsonb) x $$;
update public.store_settings set weekly_hours = (select jsonb_object_agg(d, '{"open": "10:30", "close": "20:30"}'::jsonb) from unnest(array['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']) d), closed_dates = '{}' where tenant_id = tests.tid('a');
select is(pg_temp.times(12), '02 11:30, 02 12:00, 02 17:00, 02 19:00, 03 10:30, 03 12:00, 03 17:00, 03 19:00, 04 10:30, 04 12:00, 04 17:00, 04 19:00', 'A5 twelve times: each part of three days, the evenings too');
select is(pg_temp.times(6), '02 11:30, 02 12:00, 02 12:30, 02 13:00, 02 13:30, 02 14:00', 'A6 six times are the earliest, as before');
select is(pg_temp.times(3), '02 11:30, 02 12:00, 02 12:30', 'A7 the WhatsApp offer is as before');
update public.store_settings set weekly_hours = (select jsonb_object_agg(d, '{"open": "00:00", "close": "24:00"}'::jsonb) from unnest(array['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']) d) where tenant_id = tests.tid('a');
select ok(pg_temp.times(12) like '%, 03 06:00, 03 12:00, 03 17:00, 03 19:00, %', 'A8 a shop that never closes: the morning starts at 06:00');

-- migration 20261231998820: the whole week (eight days, every free time), a day without a free time named; a practice shop as the owner's: Monday to Saturday 10:00 to 20:30, closed on Sunday
update public.store_settings set weekly_hours = (select jsonb_object_agg(d, '{"open": "10:00", "close": "20:30"}'::jsonb) from unnest(array['mon', 'tue', 'wed', 'thu', 'fri', 'sat']) d) || '{"sun": null}', closed_dates = array['2026-11-12'::date], max_parallel = 1 where tenant_id = tests.tid('a');
-- a day's times as "first-last(how many)"
create function pg_temp.week(p_days integer, p_limit integer) returns text language sql as $$
  select string_agg(d || ' ' || t, '; ' order by o) from (select to_char((x ->> 'date')::date, 'Dy DD') as d, coalesce(min(x ->> 'none'), min(x ->> 'start') || '-' || max(x ->> 'start') || '(' || count(*) || ')') as t, min(n) as o
    from jsonb_array_elements(pg_temp.q('x5', format('select public.visit_slots_for_call(%%L, %s, %s)::text', p_days, p_limit))::jsonb) with ordinality e(x, n) group by 1) z $$;
select pg_temp.pin('2026-11-06T20:45:00+05:30'::timestamptz);   -- a Friday evening, after closing
select is(pg_temp.week(3, 12), 'Sat 07 10:00-19:00(4)', 'A9 three days, as before: Monday is not in the list and nothing says so (what the caller of 25 Dec 2026 met)');
select is(pg_temp.week(8, 800), 'Fri 06 over; Sat 07 10:00-20:00(21); Sun 08 closed; Mon 09 10:00-20:00(21); Tue 10 10:00-20:00(21); Wed 11 10:00-20:00(21); Thu 12 closed; Fri 13 10:00-20:00(21)', 'A10 the whole week: Monday has its times, Sunday and the closed date are closed, today is over, next Friday is in it');
create or replace function app.calendar_busy_overlaps(p_tenant uuid, p_from timestamptz, p_to timestamptz) returns boolean language sql stable security definer set search_path = '' as $b$ select p_from >= timestamptz '2026-11-10T00:00:00+05:30' and p_from < timestamptz '2026-11-11T00:00:00+05:30' $b$;   -- the owner's calendar is busy all Tuesday
select ok(pg_temp.week(8, 800) like '%; Tue 10 full; Wed 11 10:00-%', 'A11 an open day with every place taken is full, not closed');
select is(pg_temp.q('x5', $q$select public.visit_slots_for_call(%L, 8, 801)::text$q$), 'ERR:22023', 'A12 at most 800 times');
select is(pg_temp.q('x5', $q$select (public.visit_slots_for_call(%L, 8, 12)::text like '%%none%%')::text$q$), 'false', 'A13 twelve or fewer never hold a day without a time');
create or replace function app.calendar_busy_overlaps(p_tenant uuid, p_from timestamptz, p_to timestamptz) returns boolean language sql stable security definer set search_path = '' as $b$ select false $b$;
-- a shop that never closes, visits of 15 minutes: every one of its times, and one booked place is out of the list
update public.store_settings set weekly_hours = (select jsonb_object_agg(d, '{"open": "00:00", "close": "24:00"}'::jsonb) from unnest(array['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']) d), closed_dates = '{}', slot_minutes = 15 where tenant_id = tests.tid('a');
select pg_temp.pin('2026-11-01T23:29:00+05:30'::timestamptz);
create temp table t_week as select clock_timestamp() as t0, pg_temp.week(8, 800) as w, null::timestamptz as t1;
update t_week set t1 = clock_timestamp();
select ok((select w like 'Sun 01 over; Mon 02 00:00-23:45(96); %; Sun 08 00:00-23:45(96)' from t_week), 'A14 open day and night, 15 minutes: all 96 times of each day');
select diag('A14 took ' || extract(milliseconds from t1 - t0)::integer || ' ms') from t_week;
select ok((select t1 - t0 < interval '3 seconds' from t_week), 'A15 and it is read while the call is answered');
update public.store_settings set slot_minutes = 30 where tenant_id = tests.tid('a');
select pg_temp.pin('2026-11-02T11:00:00+05:30'::timestamptz);

insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, end_reason, answered_at, ended_at, captured)
values (tests.rid('v1'), tests.tid('a'), 'inbound', 'exotel', true, 'inbound', 'te', true, 'completed', 'goodbye', now() - interval '3 minutes', now() - interval '2 minutes', '{"visit_at": "2026-11-03T10:00:00+05:30"}');
select is(pg_temp.q('a_sales', $q$select (select x ->> 'kind' from jsonb_array_elements(public.today_summary(%L) -> 'needs_you') x where x ->> 'kind' = 'visit_requested')$q$), 'visit_requested', 'B1 the caller''s visit is on Today');
select ok(pg_temp.q('a_owner', format($q$select public.phone_call_handled(%%L, %L) ->> 'handled_at'$q$, tests.rid('v1'))) is not null, 'B2 a member marks it done (after booking it in Visits)');
select is(pg_temp.q('a_owner', $q$select count(*)::text from jsonb_array_elements(public.today_summary(%L) -> 'needs_you') x where x ->> 'kind' = 'visit_requested'$q$), '0', 'B3 ... and it leaves Today');

select * from finish();
rollback;
