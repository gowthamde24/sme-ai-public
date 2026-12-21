-- RC-VISIT1 (migration 20261231998590): the upload, its proof, who is left out and why, its one plan, and that no OTHER call may use the visit. Rolled back. All data is synthetic.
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
select tests.cn_guards_off();
select tests.open_gate('a');
select tests.open_gate('b');
create function pg_temp.p(p_name text, p_phone text, p_day text, p_asked text default 'cotton sarees') returns jsonb language sql as $$ select jsonb_build_object('name', p_name, 'phone', p_phone, 'visited_on', p_day, 'asked_about', p_asked) $$;
create function pg_temp.up(p_user text, p_tenant text, p_list text, p_people jsonb) returns text language sql as $$
  select pg_temp.val(p_user, format($q$select public.visit_list_add(%L, %L, 'These people visited or spoke to us and agreed to a call.', 'visit-2026-12-21', %L::jsonb)::text$q$, tests.tid(p_tenant), tests.rid(p_list), p_people)) $$;
create function pg_temp.who(p_phone text) returns uuid language sql as $$ select id from public.contacts where tenant_id = tests.tid('a') and app.phone_norm(phone) = app.phone_norm(p_phone) limit 1 $$;

-- ============================================================ A. who may upload
select is(pg_temp.up('a_viewer', 'a', 'v0', jsonb_build_array(pg_temp.p('Asha', '9833300001', '2026-11-01'))), 'ERR:42501', 'A1 a Viewer cannot');
select is(pg_temp.up('b_owner', 'a', 'v0', jsonb_build_array(pg_temp.p('Asha', '9833300001', '2026-11-01'))), 'ERR:42501', 'A2 another business cannot');
select is(pg_temp.up('a_owner', 'a', 'v0', '[]'::jsonb), 'ERR:22023', 'A3 an empty list');

-- ============================================================ B. the upload and who is left out
insert into public.contacts (id, tenant_id, company_id, full_name, phone, phone_consent, suppressed_at, suppression_reason) values (tests.rid('stop'), tests.tid('a'), tests.rid('a_company'), 'Stopped One', '+91 98333 00009', 'granted', now(), 'manual');
create temp table r1 as select pg_temp.up('a_sales', 'a', 'v1', jsonb_build_array(
  pg_temp.p('Asha', '9833300001', '2026-11-02'), pg_temp.p('Bala', '9833300002', '2026-10-26'), pg_temp.p('Chitra', '9833300003', '2026-10-25'), pg_temp.p('Devi', '9833300004', '2026-11-03'),
  pg_temp.p('Esha', '9833300005', '2026-11-01', ''), pg_temp.p('Farah', '12', '2026-11-01'), pg_temp.p('Asha again', '+91 98333 00001', '2026-11-01'), pg_temp.p('Gita', '9833300009', '2026-11-01'), pg_temp.p('Hema', '9833300007', 'yesterday')))::jsonb as j;
select is((select j ->> 'added' from r1), '2', 'B1 today and seven days back are in');
select is((select string_agg((x ->> 'row') || ':' || (x ->> 'reason'), ' ' order by (x ->> 'row')::int) from r1, jsonb_array_elements(j -> 'left_out') x),
  '2:visit_too_old 3:visit_in_future 4:asked_about_missing 5:bad_phone 6:duplicate 7:do_not_call 8:visit_in_future', 'B2 everybody else, with the reason and the row');
select is((select j ->> 'call_until' from r1), '2026-11-09', 'B3 the latest last day');
select is(pg_temp.up('a_sales', 'a', 'v1', jsonb_build_array(pg_temp.p('Zoya', '9833300008', '2026-11-01')))::jsonb, (select j from r1), 'B4 the same upload again gets the same answer and adds nobody');
select is(pg_temp.up('b_owner', 'b', 'v1', jsonb_build_array(pg_temp.p('Zoya', '9833300008', '2026-11-01'))), 'ERR:23503', 'B5 an id of another business is not found');

-- ============================================================ C. the proof
select is((select confirmed_by from public.visit_lists where id = tests.rid('v1')), tests.uid('a_sales'), 'C1 who confirmed');
select is((select statement from public.visit_lists where id = tests.rid('v1')), 'These people visited or spoke to us and agreed to a call.', 'C2 the exact words');
select is((select asked_about || ' ' || visited_on from public.visit_list_people where list_id = tests.rid('v1') and contact_id = pg_temp.who('9833300002')), 'cotton sarees 2026-10-26', 'C3 what was asked and when');
select is((select phone_consent::text from public.contacts where id = pg_temp.who('9833300001')), 'granted', 'C4 phone consent is recorded');
select is((select evidence_type::text || ' ' || evidence_ref from public.consent_events where contact_id = pg_temp.who('9833300001') and channel = 'phone' and event_type = 'granted'), 'verbal visit:' || tests.rid('v1'), 'C5 with this upload as its evidence');
select is((select phone_consent::text from public.contacts where id = tests.rid('stop')), 'granted', 'C6 a stopped person is not touched');
select ok((select suppressed_at is not null from public.contacts where id = tests.rid('stop')), 'C7 and stays stopped');

-- ============================================================ D. it is NOT a written request: nothing else may call them
select is(app.call_back_proof(tests.tid('a'), pg_temp.who('9833300001'), 7), null, 'D1 no written request is made up');
select is(app.digital_enquiry_age_days(tests.tid('a'), pg_temp.who('9833300001')), null, 'D2 nor an enquiry date');
select is(pg_temp.val('a_owner', format($q$select public.call_facts(%L, %L, '+919833300001') ->> 'proof'$q$, tests.tid('a'), (select lead_id from public.visit_list_people where contact_id = pg_temp.who('9833300001')))), 'false', 'D3 the gate''s facts say so too');
create function pg_temp.task(p_task text, p_people uuid[]) returns text language sql as $$
  select pg_temp.val('a_sales', format($q$select public.task_save(%L, %L, 'Talk with them', 'en', 'planned', 'custom', null, null, '{"channel": "call", "goal": "x", "questions": [], "script_notes": "", "message_text": null, "window": {"date": "2026-11-02", "from_minute": 600, "to_minute": 1260}, "follow_up": {"kind": "none"}, "contacts_total": 1, "notes": []}'::jsonb,
    '{"contacts": 1, "calls": 1, "messages": 0, "minutes": 2, "cost_paise": 1000, "basis": "x"}'::jsonb, 1000, %L::jsonb) ->> 'status'$q$, tests.tid('a'), tests.rid(p_task),
    (select jsonb_agg(jsonb_build_object('contact_id', c, 'lead_id', coalesce((select l.id from public.leads l where l.contact_id = c limit 1), tests.rid('a_lead')))) from unnest(p_people) c))) $$;
create function pg_temp.visit(p_task text, p_contact uuid, p_user text default 'x5') returns text language sql as $$ select pg_temp.val(p_user, format('select public.call_visit(%L, %L, %L) ->> ''age_days''', tests.tid('a'), tests.rid(p_task), p_contact)) $$;
select is(pg_temp.task('other', array[pg_temp.who('9833300001')]), 'planned', 'D4 another list with the same person');
select is(pg_temp.visit('other', pg_temp.who('9833300001')), null, 'D5 carries no visit');

-- ============================================================ E. the one plan of the upload
select is(pg_temp.val('a_sales', format('select jsonb_array_length(public.visit_list_get(%L, %L) -> ''people'')::text', tests.tid('a'), tests.rid('v1'))), '2', 'E1 the people for the plan');
select is(pg_temp.val('b_owner', format('select public.visit_list_get(%L, %L)::text', tests.tid('b'), tests.rid('v1'))), 'ERR:23503', 'E2 not for another business');
select is(pg_temp.task('mixed', array[pg_temp.who('9833300001'), tests.rid('a_contact')]), 'planned', 'E3 a list with a stranger in it');
select is(pg_temp.val('a_sales', format('select public.visit_list_task(%L, %L, %L)::text', tests.tid('a'), tests.rid('v1'), tests.rid('mixed'))), 'ERR:22023', 'E4 can never become the plan of the upload');
select is(pg_temp.task('mine', array[pg_temp.who('9833300001'), pg_temp.who('9833300002')]), 'planned', 'E5 the plan of exactly these people');
select is(pg_temp.val('a_sales', format('select public.visit_list_task(%L, %L, %L)::text', tests.tid('a'), tests.rid('v1'), tests.rid('mine'))), 'true', 'E6 is tied to the upload');
select is(pg_temp.val('a_sales', format('select public.visit_list_task(%L, %L, %L)::text', tests.tid('a'), tests.rid('v1'), tests.rid('other'))), 'false', 'E7 once');
select is(pg_temp.visit('mine', pg_temp.who('9833300001')), '0', 'E8 its calls carry the visit: today');
select is(pg_temp.visit('mine', pg_temp.who('9833300002')), '7', 'E9 seven days ago');
select pg_temp.pin('2026-11-03T00:30:00+05:30'::timestamptz);
select is(pg_temp.visit('mine', pg_temp.who('9833300002')), '8', 'E10 the days are India days: after midnight it is the eighth, and the gate refuses it');
select is(pg_temp.visit('mine', tests.rid('a_contact')), null, 'E11 nobody else');
select is(pg_temp.visit('mine', pg_temp.who('9833300001'), 'b_owner'), 'ERR:42501', 'E12 another business reads nothing');
select * from finish();
rollback;
