-- A call that was written and never dialled is let go after 15 minutes (migration 20261231998785): its person waits again and may be called again. Rolled back. All data is synthetic.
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
create function pg_temp.sweep() returns text language sql as $$ select pg_temp.sch('select public.phone_calls_let_go_queued()::text') $$;
create function pg_temp.age(p_id text, p_minutes int) returns void language plpgsql as $$
begin
  alter table public.phone_calls disable trigger user;
  update public.phone_calls set created_at = now() - make_interval(mins => p_minutes) where id = p_id::uuid;
  alter table public.phone_calls enable trigger user;
end $$;
create function pg_temp.open_calls(p_n int) returns text language sql as $$ select pg_temp.sch(format($q$select public.call_facts(%L, %L, '+91 98333 0000%s') ->> 'active_to_number'$q$, tests.tid('a'), tests.rid('l' || p_n), p_n)) $$;
create function pg_temp.row_of(p_id text) returns text language sql as $$ select state || ':' || coalesce(refuse_reason, '-') || ':' || case when task_id is null then 'free' else 'held' end from public.phone_calls where id = p_id::uuid $$;
create temp table made (n int, id text);
grant all on made to public;

-- A. a list call whose process died before the dial
select is(pg_temp.list('t1', array[1, 2]), 'approved', 'A1 a list of two');
select is(pg_temp.claimed(), 'Person One', 'A2 the first person is taken');
insert into made select 1, pg_temp.begin_call('t1', 1);
select is(pg_temp.open_calls(1), '1', 'A3 the written row counts as an open call to this person');
select pg_temp.age((select id from made where n = 1), 14);
select is(pg_temp.sweep(), '0', 'A4 a young one is kept');
select is(pg_temp.row_of((select id from made where n = 1)), 'queued:-:held', 'A5 as it was');
select pg_temp.age((select id from made where n = 1), 16);
select is(pg_temp.sweep(), '1', 'A6 after 15 minutes it is let go');
select is(pg_temp.row_of((select id from made where n = 1)), 'refused:too_many_calls:free', 'A7 not dialled, not failed, and off the list');
select is((select status || attempts || coalesce(skip_reason, '') from public.task_contacts where task_id = tests.rid('t1') and contact_id = tests.rid('k1')), 'waiting0', 'A8 the person waits, no try counted');
select is(pg_temp.open_calls(1), '0', 'A9 no open call holds them');
select is(pg_temp.sch(format($q$select public.call_facts(%L, %L, '+91 98333 00001') ->> 'weekly_calls'$q$, tests.tid('a'), tests.rid('l1'))), '0', 'A10 and no call of the week');
select is(pg_temp.claimed(), 'Person One', 'A11 they are called again');
select is(pg_temp.sweep(), '0', 'A12 once');

-- B. a call the phone company has is never let go here
insert into made select 2, pg_temp.begin_call('t1', 1);
alter table public.phone_calls disable trigger user;
update public.phone_calls set provider_call_sid = 'queue-2', created_at = now() - interval '40 minutes' where id = (select id::uuid from made where n = 2);
alter table public.phone_calls enable trigger user;
select is(pg_temp.sweep(), '0', 'B1 a queued row with a provider id is kept');
select is(pg_temp.row_of((select id from made where n = 2)), 'queued:-:held', 'B2 as it was');
select is(pg_temp.st('t1', 1), 'in_progress', 'B3 and its person stays taken: never a second call');

-- C. a row that was stuck for days, its list long collected; an incoming one; a simulated one
insert into made select 3, pg_temp.sch(format($q$select (public.phone_call_begin(%L, 'outbound', 'sandbox', false, %L, 'sales_followup', 'en', null, true, null)) ->> 'id'$q$, tests.tid('a'), tests.rid('k4')));
insert into made select 4, pg_temp.sch(format($q$select (public.phone_call_begin(%L, 'inbound', 'sandbox', false, null, 'sales_followup', 'en', null, true, null)) ->> 'id'$q$, tests.tid('a')));
select pg_temp.age(id, 60 * 24 * 9) from made where n in (3, 4);
select is(pg_temp.open_calls(4), '1', 'C1 nine days later the person still counts as being called');
select is(pg_temp.sweep(), '1', 'C2 only the outgoing one is let go');
select is(pg_temp.open_calls(4), '0', 'C3 and the person can be called');
select is((select state from public.phone_calls where id = (select id::uuid from made where n = 4)), 'queued', 'C4 an incoming call is not this clean-up''s');

-- D. another workspace's calls
insert into made select 5, pg_temp.sch(format($q$select (public.phone_call_begin(%L, 'outbound', 'sandbox', false, null, 'sales_followup', 'en', null, true, null)) ->> 'id'$q$, tests.tid('b')));
insert into made select 6, pg_temp.sch(format($q$select (public.phone_call_begin(%L, 'outbound', 'sandbox', false, %L, 'sales_followup', 'en', null, true, null)) ->> 'id'$q$, tests.tid('a'), tests.rid('k3')));
select pg_temp.age((select id from made where n = 6), 20);
select is(pg_temp.sweep(), '1', 'D1 one stuck call in one workspace');
select is((select state from public.phone_calls where id = (select id::uuid from made where n = 5)), 'queued', 'D2 the other workspace''s young call is untouched');
select is(pg_temp.val('a_owner', 'select public.phone_calls_let_go_queued()::text'), 'ERR:42501', 'D3 only the worker');

-- E. to the end of the list
select is(pg_temp.list('t2', array[1, 2, 3]), 'approved', 'E1 a second list');
update public.tasks set status = 'paused', pause_reason = 'owner' where id = tests.rid('t1');
update public.task_contacts set status = 'waiting', claimed_at = null where task_id = tests.rid('t1') and status = 'in_progress';
select is(pg_temp.claimed(), 'Person One', 'E2 the first person is taken');
create function pg_temp.to_end(p_user text, p_n int) returns text language sql as $$ select pg_temp.val(p_user, format('select public.scheduler_task_call_to_end(%L)::text', (select id from public.task_contacts where task_id = tests.rid('t2') and contact_id = tests.rid('k' || p_n)))) $$;
select is(pg_temp.to_end('a_owner', 1), 'ERR:42501', 'E3 only the phone server');
select is(pg_temp.to_end('x5', 1), 'true', 'E4 they go to the end');
select is((select status || attempts from public.task_contacts where task_id = tests.rid('t2') and contact_id = tests.rid('k1')), 'waiting0', 'E5 waiting, no try counted');
select is((select string_agg(right(k.full_name, 5), ',' order by c.seq) from public.task_contacts c join public.contacts k on k.id = c.contact_id where c.task_id = tests.rid('t2')), 'n Two,Three,n One', 'E6 behind the others');
select is(pg_temp.claimed(), 'Person Two', 'E7 the next person gets their turn');
select is(pg_temp.to_end('x5', 3), 'false', 'E8 a person who is not taken is not moved');

-- F. one unreadable person never holds the next list of the business (list A = ta with one person, list B = tb behind it)
update public.tasks set status = 'paused', pause_reason = 'owner' where id = tests.rid('t2');
update public.task_contacts set status = 'waiting', claimed_at = null where task_id = tests.rid('t2') and status = 'in_progress';
create function pg_temp.back(p_function text, p_task text, p_n int) returns text language sql as $$ select pg_temp.sch(format('select public.%I(%L)::text', p_function, (select id from public.task_contacts where task_id = tests.rid(p_task) and contact_id = tests.rid('k' || p_n)))) $$;
select is(pg_temp.list('ta', array[1]), 'approved', 'F1 list A, one person');
select is(pg_temp.list('tb', array[2, 3]), 'approved', 'F2 list B, two people');
update public.tasks set approved_at = approved_at - interval '1 hour' where id = tests.rid('ta');
select is(pg_temp.claimed(), 'Person One', 'F3 A comes first');
select is(pg_temp.back('scheduler_task_call_release', 'ta', 1), 'true', 'F4 a person put back normally');
select is(pg_temp.claimed(), 'Person One', 'F5 is taken again at the next pass');
select is(pg_temp.back('scheduler_task_call_to_end', 'ta', 1), 'true', 'F6 set back to the end');
select is(pg_temp.claimed(), 'Person Two', 'F7 B runs');
select is((select status::text from public.tasks where id = tests.rid('ta')), 'running', 'F8 A is not closed');
select is(pg_temp.back('scheduler_task_call_release', 'tb', 2), 'true', 'F9 B again');
select pg_temp.pin('2026-11-02T11:29:00+05:30'::timestamptz);
select is(pg_temp.claimed(), 'Person Two', 'F10 after 29 minutes A still rests');
select is(pg_temp.back('scheduler_task_call_release', 'tb', 2), 'true', 'F11 B again');
select is((select status::text || ':' || (select status from public.task_contacts where task_id = tests.rid('ta')) from public.tasks where id = tests.rid('ta')), 'running:waiting', 'F12 A is open and its person waits');
select pg_temp.pin('2026-11-02T11:31:00+05:30'::timestamptz);
select is(pg_temp.claimed(), 'Person One', 'F13 after 30 minutes A''s person is asked again');
select is((select attempts from public.task_contacts where task_id = tests.rid('ta')), 1, 'F14 and only this try counts');
-- the same inside one list: a list with somebody else keeps going, and is not closed while one rests
select is(pg_temp.back('scheduler_task_call_to_end', 'ta', 1), 'true', 'F15 A rests again');
select is(pg_temp.claimed(), 'Person Two', 'F16 B goes on');
select is(pg_temp.back('scheduler_task_call_to_end', 'tb', 2), 'true', 'F17 their person rests too');
select is(pg_temp.claimed(), 'Person Three', 'F18 the next one of B');
update public.task_contacts set status = 'done', outcome = 'no_answer', finished_at = app.outbox_now() where task_id = tests.rid('tb') and contact_id = tests.rid('k3');
select is(pg_temp.claimed(), 'nobody', 'F19 everybody who waits rests');
select is((select string_agg(status::text, ',') from public.tasks where id in (tests.rid('ta'), tests.rid('tb'))), 'running,running', 'F20 and both lists stay open');

select * from finish();
rollback;
