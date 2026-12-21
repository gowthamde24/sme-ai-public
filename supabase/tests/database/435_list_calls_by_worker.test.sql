-- "Call people" by the worker (migration 20261231998580): who is taken, when nobody is, what each ending of a call does to the person, and that nothing is called twice. Rolled back. All data is synthetic.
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

-- ============================================================ A. who may ask
select is(pg_temp.val(u, 'select public.scheduler_task_calls_claim(5)::text'), 'ERR:42501', 'A1 ' || u || ' cannot take people') from unnest(array['a_owner', 'a_sales', 'outsider']) u;
select is(pg_temp.val('a_owner', 'select public.scheduler_task_calls_collect(5)::text'), 'ERR:42501', 'A2 an Owner cannot run the sweep');
select is(pg_temp.val('a_owner', format('select public.scheduler_task_call_release(%L)::text', gen_random_uuid())), 'ERR:42501', 'A3 an Owner cannot release a person');
select ok(pg_temp.val('anon', 'select public.scheduler_task_calls_claim(5)::text') like 'ERR:%', 'A4 nobody signed out');

-- ============================================================ B. when nobody is taken
select is(pg_temp.claimed(), 'nobody', 'B1 no list');
select is(pg_temp.list('t1', array[1, 2, 3]), 'approved', 'B2 the Owner approves a list of three');
select pg_temp.pin('2026-11-02T09:59:00+05:30'::timestamptz);
select is(pg_temp.claimed(), 'nobody', 'B3 before 10:00 nobody is taken');
select pg_temp.pin('2026-11-02T21:00:00+05:30'::timestamptz);
select is(pg_temp.claimed(), 'nobody', 'B4 from 21:00 nobody is taken');
select pg_temp.pin('2026-11-02T11:00:00+05:30'::timestamptz);
update ops.outbound_controls set paused = true where true;
select is(pg_temp.claimed(), 'nobody', 'B5 while staff have paused outgoing calls nobody is taken');
update ops.outbound_controls set paused = false, daily_cap_default = 20 where true;
update public.tasks set status = 'paused', pause_reason = 'owner' where id = tests.rid('t1');
select is(pg_temp.claimed(), 'nobody', 'B6 a paused list');
update public.tasks set status = 'approved', pause_reason = null where id = tests.rid('t1');
select is(pg_temp.st('t1', 1), 'waiting', 'B7 everybody still waits');

-- ============================================================ C. one person at a time; an ended call writes the result once
select is(pg_temp.claimed(), 'Person One', 'C1 one person is taken');
select is(pg_temp.claimed(), 'nobody', 'C2 nobody else while that call is open');
select ok(pg_temp.begin_call('t1', 1) not like 'ERR:%', 'C3 the call row carries the task and the person');
select is(pg_temp.collect(), '{"collected": 0, "waiting_again": 0}', 'C4 an open call is left alone');
update public.phone_calls set state = 'completed', ended_at = app.outbox_now(), answered_at = app.outbox_now(), duration_s = 95, outcome = 'positive', category = 'interested', summary = 'Wants to visit' where task_id = tests.rid('t1');
select is(pg_temp.collect(), '{"collected": 1, "waiting_again": 0}', 'C5 the ended call is collected');
select is(pg_temp.st('t1', 1), 'done:positive', 'C6 and the person has the result');
select is((select cost_paise from public.task_contacts where task_id = tests.rid('t1') and contact_id = tests.rid('k1')), 1000::bigint, 'C7 95 seconds are four half minutes: Rs 10');
select is((select simulated from public.task_contacts where task_id = tests.rid('t1') and contact_id = tests.rid('k1')), false, 'C8 a real call is never called simulated');
select is(pg_temp.collect(), '{"collected": 0, "waiting_again": 0}', 'C9 once');

-- ============================================================ D. a refusal about the person is a skip with its word; about the moment it is a wait
select is(pg_temp.claimed(), 'Person Two', 'D1 the next person');
select pg_temp.begin_call('t1', 2, 'daily_cap');
select is(pg_temp.collect(), '{"collected": 0, "waiting_again": 1}', 'D2 the day''s limit: the person waits again');
select is(pg_temp.st('t1', 2) || (select ':' || attempts from public.task_contacts where task_id = tests.rid('t1') and contact_id = tests.rid('k2')), 'waiting:0', 'D3 and no try is counted');
select is(pg_temp.claimed(), 'nobody', 'D4 not asked again at once');
alter table public.phone_calls disable trigger user;
update public.phone_calls set created_at = app.outbox_now() - interval '31 minutes' where task_id = tests.rid('t1') and state = 'refused';
alter table public.phone_calls enable trigger user;
select is(pg_temp.claimed(), 'Person Two', 'D5 after half an hour the person is taken again');
select pg_temp.begin_call('t1', 2, 'no_proof_of_request');
select is(pg_temp.collect(), '{"collected": 1, "waiting_again": 0}', 'D6 the gate said the person never asked in writing');
select is(pg_temp.st('t1', 2), 'skipped:no_proof_of_request', 'D7 skipped, with the word; not a failed call');

-- ============================================================ E. contact rules at the claim; the list ends
update public.contacts set phone_consent = 'withdrawn' where id = tests.rid('k3');
select is(pg_temp.claimed(), 'nobody', 'E1 a person who withdrew is not taken');
select is(pg_temp.st('t1', 3), 'skipped:opted_out', 'E2 and is marked');
select is((select status from public.tasks where id = tests.rid('t1')), 'done', 'E3 the list is done');

-- ============================================================ F. a person taken and never called comes back; a held person costs no try
update public.contacts set phone_consent = 'granted' where id = tests.rid('k3');
select is(pg_temp.list('t2', array[3]), 'approved', 'F1 a second list');
select is(pg_temp.claimed(), 'Person Three', 'F2 taken');
select is(pg_temp.sch(format('select public.scheduler_task_call_release(%L)::text', (select id from public.task_contacts where task_id = tests.rid('t2')))), 'true', 'F3 put back by hand');
select is((select status || attempts from public.task_contacts where task_id = tests.rid('t2')), 'waiting0', 'F4 no try counted');
select is(pg_temp.claimed(), 'Person Three', 'F5 taken again');
select is(pg_temp.collect(), '{"collected": 0, "waiting_again": 0}', 'F6 not yet given up');
select pg_temp.pin('2026-11-02T11:11:00+05:30'::timestamptz);
select is(pg_temp.collect(), '{"collected": 0, "waiting_again": 1}', 'F7 after ten minutes with no call row the person waits again');
select is(pg_temp.claimed(), 'Person Three', 'F8 taken');
select pg_temp.begin_call('t2', 3);
select is(pg_temp.sch(format('select public.scheduler_task_call_release(%L)::text', (select id from public.task_contacts where task_id = tests.rid('t2')))), 'false', 'F9 a person with an open call is never put back');
select pg_temp.pin('2026-11-02T11:30:00+05:30'::timestamptz);
select is(pg_temp.collect(), '{"collected": 0, "waiting_again": 0}', 'F10 an open call keeps the person: never a second call');

-- ============================================================ G. the facts for the card are the gate's own
select is(pg_temp.val('a_sales', format($q$select jsonb_array_length(public.task_call_facts(%L, array[%L, %L]::uuid[]))::text$q$, tests.tid('a'), tests.rid('l1'), tests.rid('l4'))), '2', 'G1 facts for each person');
select is(pg_temp.val('a_sales', format($q$select (public.task_call_facts(%L, array[%L]::uuid[]) -> 0 -> 'facts') = public.call_facts(%L, %L, '+91 98333 00001')$q$, tests.tid('a'), tests.rid('l1'), tests.tid('a'), tests.rid('l1'))), 'true', 'G2 the same answer the gate reads');
select is(pg_temp.val('a_sales', format($q$select (public.task_call_facts(%L, array[%L]::uuid[]) -> 0 -> 'facts' ->> 'proof')$q$, tests.tid('a'), tests.rid('l4'))), 'false', 'G3 a lead typed in by the business is no written request');
select is(pg_temp.val('a_viewer', format($q$select public.task_call_facts(%L, array[%L]::uuid[])::text$q$, tests.tid('a'), tests.rid('l1'))), 'ERR:42501', 'G4 not a Viewer');
select is(pg_temp.val('b_owner', format($q$select public.task_call_facts(%L, array[%L]::uuid[])::text$q$, tests.tid('a'), tests.rid('l1'))), 'ERR:42501', 'G5 not another business');
select is(pg_temp.val('b_owner', format($q$select public.task_call_facts(%L, array[%L]::uuid[])::text$q$, tests.tid('b'), tests.rid('l1'))), '[]', 'G6 a stranger''s lead is not found');

-- ============================================================ H. the sample on the card holds only people the plan is for (migration 20261231998585)
update public.contacts set phone_consent = 'granted' where tenant_id = tests.tid('a');
select is(pg_temp.list('t3', array[1, 2]), 'approved', 'H1 a list of two');
update public.task_contacts set status = 'skipped', skip_reason = 'no_consent' where task_id = tests.rid('t3') and contact_id = tests.rid('k1');
select is(pg_temp.val('a_sales', format($q$select string_agg(x ->> 'name', ',') from jsonb_array_elements(public.task_get(%L, %L) -> 'contacts_sample') x$q$, tests.tid('a'), tests.rid('t3'))), 'Person Two', 'H2 a person who is left out is not in the sample');
select * from finish();
rollback;
