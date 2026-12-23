-- A call whose row was written but which was never dialled (migration 20261231998775) is a refused row, never a failed one. Without a reason its person waits again at once: no try counted, the list not held, the week not used.
-- The clock is pinned: Monday 2 November 2026, 11:00 India time.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
create function pg_temp.pin(p_instant timestamptz) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant::text);
end $fn$;
select pg_temp.pin('2026-11-02T11:00:00+05:30'::timestamptz);
select app.operator_register_scheduler('x5@test.local');
create function pg_temp.val(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.sch(p_sql text) returns text language sql as $$ select pg_temp.val('x5', p_sql) $$;
select tests.cn_guards_off();
select tests.open_gate('a');

insert into public.companies (id, tenant_id, name) values (tests.rid('co'), tests.tid('a'), 'List Co');
insert into public.contacts (id, tenant_id, company_id, full_name, phone, phone_consent) values
  (tests.rid('k1'), tests.tid('a'), tests.rid('co'), 'Person One', '+91 98333 00001', 'granted'),
  (tests.rid('k2'), tests.tid('a'), tests.rid('co'), 'Person Two', '+91 98333 00002', 'granted'),
  (tests.rid('k3'), tests.tid('a'), tests.rid('co'), 'Person Three', '+91 98333 00003', 'granted'),
  (tests.rid('k4'), tests.tid('a'), tests.rid('co'), 'Person Four', '+91 98333 00004', 'granted');
insert into public.leads (id, tenant_id, company_id, contact_id, source, created_at)
  select tests.rid('l' || n), tests.tid('a'), tests.rid('co'), tests.rid('k' || n), case when n = 4 then 'manual' else 'website_form' end, '2026-11-01T11:00:00+05:30' from generate_series(1, 4) n;
create function pg_temp.list(p_task text, p_people int[], p_channel text default 'call', p_date text default '2026-11-02', p_from int default 600, p_to int default 1260) returns text language plpgsql as $$
declare v_out text;
begin
  v_out := pg_temp.val('a_sales', format($q$select public.task_save(%L, %L, 'Ask about sarees', 'en', 'planned', 'custom', null, null, %L::jsonb, '{"contacts": 3, "calls": 3, "messages": 0, "minutes": 6, "cost_paise": 3000, "basis": "x"}'::jsonb, 3000, %L::jsonb)::text$q$,
    tests.tid('a'), tests.rid(p_task),
    format('{"channel": "%s", "goal": "Ask about sarees", "questions": [], "script_notes": "", "message_text": null, "window": {"date": "%s", "from_minute": %s, "to_minute": %s}, "follow_up": {"kind": "none"}, "contacts_total": %s, "notes": []}', p_channel, p_date, p_from, p_to, cardinality(p_people)),
    (select jsonb_agg(jsonb_build_object('contact_id', tests.rid('k' || n), 'lead_id', tests.rid('l' || n)) order by n) from unnest(p_people) n)));
  if v_out like 'ERR:%' then return v_out; end if;
  return pg_temp.val('a_owner', format('select public.task_approve(%L, %L, %L) ->> ''status''', tests.tid('a'), tests.rid(p_task), (select plan_sha256 from public.tasks where id = tests.rid(p_task))));
end $$;
create function pg_temp.claimed() returns text language sql as $$ select pg_temp.sch('select coalesce(string_agg(x ->> ''name'', '','' order by x ->> ''name''), ''nobody'') from jsonb_array_elements(public.scheduler_task_calls_claim(5)) x') $$;
create function pg_temp.st(p_task text, p_n int) returns text language sql as $$ select status || coalesce(':' || skip_reason, '') || coalesce(':' || outcome, '') from public.task_contacts where task_id = tests.rid(p_task) and contact_id = tests.rid('k' || p_n) $$;
create function pg_temp.begin_call(p_task text, p_n int, p_refuse text default null) returns text language sql as $$
  select pg_temp.sch(format($q$select (public.phone_call_begin(%L, 'outbound', 'sandbox', false, %L, 'sales_followup', 'en', %L, true, %L)) ->> 'id'$q$, tests.tid('a'), tests.rid('k' || p_n), tests.rid(p_task), p_refuse)) $$;
create function pg_temp.collect() returns text language sql as $$ select pg_temp.sch('select public.scheduler_task_calls_collect(50)::text') $$;
create function pg_temp.drop_call(p_user text, p_call text, p_reason text default null) returns text language sql as $$
  select pg_temp.val(p_user, format('select public.phone_call_not_dialled(%L, %L, %L)::text', tests.tid('a'), p_call, p_reason)) $$;
create function pg_temp.person(p_n int) returns uuid language sql as $$ select id from public.task_contacts where task_id = tests.rid('t1') and contact_id = tests.rid('k' || p_n) $$;
create function pg_temp.week(p_n int) returns text language sql as $$ select pg_temp.sch(format($q$select public.call_facts(%L, %L, '+91 98333 0000%s') ->> 'weekly_calls'$q$, tests.tid('a'), tests.rid('l' || p_n), p_n)) $$;
create temp table made (n int, id text);
grant all on made to public;

-- A. no start time was free: the person waits again
select is(pg_temp.list('t1', array[1, 2]), 'approved', 'A1 a list of two');
select is(pg_temp.claimed(), 'Person One', 'A2 the first person is taken');
insert into made select 1, pg_temp.begin_call('t1', 1);
select is(pg_temp.week(1), '1', 'A3 the written row is one of the calls of the week');
select is(pg_temp.drop_call(u, (select id from made where n = 1)), 'ERR:42501', 'A4 not ' || u) from unnest(array['a_owner', 'a_sales', 'a_viewer', 'b_owner', 'outsider']) u;   -- the phone server wrote the row
select ok(pg_temp.drop_call('anon', (select id from made where n = 1)) like 'ERR:%', 'A5 nobody signed out');
select is(pg_temp.drop_call('x5', (select id from made where n = 1)), 'true', 'A6 the phone server closes it');
select is((select state || ':' || refuse_reason || ':' || coalesce(task_id::text, 'no list') from public.phone_calls where id = (select id::uuid from made where n = 1)), 'refused:too_many_calls:no list', 'A7 refused, not failed, and off the list');
select is(pg_temp.week(1), '0', 'A8 it is no call of the week');
select is(pg_temp.sch(format('select public.scheduler_task_call_release(%L)::text', pg_temp.person(1))), 'true', 'A9 the person can be put back at once');
select is((select status || attempts from public.task_contacts where id = pg_temp.person(1)), 'waiting0', 'A10 waiting, no try counted');
select is(pg_temp.claimed(), 'Person One', 'A11 and is taken again at once: the list is not held for half an hour');
select is((select c.direction || ':' || app.phone_call_bucket(c, 'incoming') || ':' || app.phone_call_bucket(c, 'missed') from public.phone_calls c where c.id = (select id::uuid from made where n = 1)), 'outbound:false:false', 'A12 it is no incoming and no missed call');

-- B. a rule said no after the row was written: like any other refusal
insert into made select 2, pg_temp.begin_call('t1', 1);
select is(pg_temp.drop_call('x5', (select id from made where n = 2), 'suppressed'), 'true', 'B1 closed with the word');
select is(pg_temp.collect(), '{"collected": 1, "waiting_again": 0}', 'B2 the sweep takes it');
select is(pg_temp.st('t1', 1), 'skipped:suppressed', 'B3 skipped with the word, not failed');

-- C. only a waiting call that nobody dialled
select is(pg_temp.claimed(), 'Person Two', 'C1 the second person is taken');
insert into made select 3, pg_temp.begin_call('t1', 2);
select is(pg_temp.drop_call('x5', (select id from made where n = 3), 'no such word'), 'ERR:22023', 'C2 only the closed words');
select pg_temp.sch(format($q$select public.phone_call_update(%L, %L, p_state => 'ringing', p_provider_call_sid => 'queue-1')::text$q$, tests.tid('a'), (select id from made where n = 3)));
select is(pg_temp.drop_call('x5', (select id from made where n = 3)), 'false', 'C3 a call the phone company has is left alone');
select is(pg_temp.drop_call('x5', (select id from made where n = 2)), 'false', 'C4 so is a finished one');
select is((select state from public.phone_calls where id = (select id::uuid from made where n = 3)), 'ringing', 'C5 nothing changed');

-- D. a call somebody started by hand is closed by that person only
insert into made select 4, pg_temp.val('a_sales', format($q$select (public.phone_call_begin(%L, 'outbound', 'sandbox', false, %L, 'sales_followup', 'en', null, true, null)) ->> 'id'$q$, tests.tid('a'), tests.rid('k3')));
select ok((select id from made where n = 4) not like 'ERR:%', 'D1 Sales starts a call');
select is(pg_temp.drop_call(u, (select id from made where n = 4)), 'ERR:42501', 'D2 not ' || u) from unnest(array['a_owner', 'x5']) u;
select is(pg_temp.drop_call('a_sales', (select id from made where n = 4)), 'true', 'D3 the one who started it');

select * from finish();
rollback;
