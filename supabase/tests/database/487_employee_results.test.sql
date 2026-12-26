-- Migration 20261231998836: results per AI employee. Only answered incoming calls that are no tests; a call with no employee is the main assistant's; India days; a visit only through its call; another business sees and adds nothing.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();

create function pg_temp.at(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.read(p_user text, p_tenant text) returns text language sql as $$ select pg_temp.at(p_user, format('select public.employee_results(%L)::text', tests.tid(p_tenant))) $$;
create function pg_temp.main(p_tenant text) returns uuid language sql as $$ select id from public.ai_employees where tenant_id = tests.tid(p_tenant) and is_default $$;
-- one number: whose, which period, which key
create function pg_temp.n(p_employee uuid, p_period text, p_key text, p_user text default 'a_owner', p_tenant text default 'a') returns text language sql as $$
  select e -> p_period ->> p_key from jsonb_array_elements(pg_temp.read(p_user, p_tenant)::jsonb -> 'employees') e where e ->> 'employee_id' = p_employee::text $$;
-- noon in India, some days ago
create function pg_temp.noon(p_days integer) returns timestamptz language sql as $$ select (((now() at time zone 'Asia/Kolkata')::date - p_days)::timestamp + interval '12 hours') at time zone 'Asia/Kolkata' $$;
create function pg_temp.call(p_label text, p_tenant text, p_employee uuid, p_at timestamptz, p_seconds integer, p_more jsonb default '{}') returns void language sql as $$
  insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, simulated, purpose, language, state, ai_employee_id, created_at, answered_at, ended_at, duration_s, end_reason, category, captured, follow_up)
  values (tests.rid(p_label), tests.tid(p_tenant), coalesce(p_more ->> 'direction', 'inbound'), 'sandbox', coalesce((p_more ->> 'sandbox')::boolean, false), coalesce((p_more ->> 'simulated')::boolean, false), 'inbound', 'te',
          case when p_more ? 'missed' then 'no_answer' else 'completed' end, p_employee, p_at, case when p_more ? 'missed' then null else p_at end, p_at, p_seconds, p_more ->> 'end', p_more ->> 'category', p_more -> 'captured', p_more ->> 'follow_up') $$;
create function pg_temp.visit(p_call text, p_tenant text, p_status text, p_hour integer) returns void language sql as $$
  insert into public.store_visits (id, tenant_id, lead_id, contact_id, visit_date, starts_at, ends_at, request_sha256, created_by, source)
  select extensions.uuid_generate_v5(extensions.uuid_ns_url(), 'sme-ai-appointment-call:' || tests.tid(p_tenant)::text || ':' || tests.rid(p_call)::text), tests.tid(p_tenant), l.id, l.contact_id, date '2027-03-01',
         timestamptz '2027-03-01 00:00+05:30' + make_interval(hours => p_hour), timestamptz '2027-03-01 00:30+05:30' + make_interval(hours => p_hour), repeat('4', 64), tests.uid(p_tenant || '_owner'), 'assistant'
    from public.leads l where l.id = tests.rid(p_tenant || '_lead');
  update public.store_visits set status = 'cancelled', cancel_reason = 'Not coming', closed_at = now(), updated_by = tests.uid(p_tenant || '_owner')
   where p_status = 'cancelled' and id = extensions.uuid_generate_v5(extensions.uuid_ns_url(), 'sme-ai-appointment-call:' || tests.tid(p_tenant)::text || ':' || tests.rid(p_call)::text) $$;

select pg_temp.at('a_owner', format('select public.employees_list(%L)::text', tests.tid('a')));
select pg_temp.at('b_owner', format('select public.employees_list(%L)::text', tests.tid('b')));
insert into public.ai_employees (id, tenant_id, name, role_code, status, created_by, updated_by) values (tests.rid('k1'), tests.tid('a'), 'Arjun', 'custom', 'on', tests.uid('a_owner'), tests.uid('a_owner'));

-- A. who may read, and an empty business
select is(pg_temp.read('b_owner', 'a'), 'ERR:42501', 'A1: another business cannot read it');
select is(pg_temp.read('anon', 'a'), 'ERR:42501', 'A2: nor somebody who is not signed in');
select is(jsonb_array_length(pg_temp.read('a_viewer', 'a')::jsonb -> 'employees'), 2, 'A3: every member reads both employees');
select is(pg_temp.n(pg_temp.main('a'), 'days_30', 'calls_answered'), '0', 'A4: nothing yet is 0 calls');
select is(pg_temp.n(pg_temp.main('a'), 'days_30', 'average_seconds'), null, 'A5: and no average, not 0');

-- B. whose call, and which calls count
select pg_temp.call('c1', 'a', null, pg_temp.noon(0), 60);
select pg_temp.call('c2', 'a', pg_temp.main('a'), pg_temp.noon(0), 91);
select pg_temp.call('c3', 'a', tests.rid('k1'), pg_temp.noon(0), 200);
select pg_temp.call('x1', 'a', null, pg_temp.noon(0), 500, '{"sandbox": true}');
select pg_temp.call('x2', 'a', null, pg_temp.noon(0), 500, '{"simulated": true}');
select pg_temp.call('x3', 'a', null, pg_temp.noon(0), 500, '{"direction": "outbound"}');
select pg_temp.call('x4', 'a', null, pg_temp.noon(0), null, '{"missed": true}');
select pg_temp.call('b1', 'b', null, pg_temp.noon(0), 500);
select is(pg_temp.n(pg_temp.main('a'), 'today', 'calls_answered'), '2', 'B1: a call with no employee is the main assistant''s; tests, calls we make, missed calls and another business''s calls are not counted');
select is(pg_temp.n(tests.rid('k1'), 'today', 'calls_answered'), '1', 'B2: the copy has its own');
select is(pg_temp.n(pg_temp.main('a'), 'today', 'average_seconds'), '76', 'B3: the average of 60 and 91 seconds');
select pg_temp.call('c4', 'a', null, pg_temp.noon(0), null);
select is(pg_temp.n(pg_temp.main('a'), 'today', 'calls_answered') || '|' || pg_temp.n(pg_temp.main('a'), 'today', 'average_seconds'), '3|76', 'B4: a call without a length counts as a call and not in the average');
select is(pg_temp.n(pg_temp.main('b'), 'today', 'calls_answered', 'b_owner', 'b'), '1', 'B5: the other business has its own one');

-- C. India days
select pg_temp.call('d1', 'a', tests.rid('k1'), pg_temp.noon(0) - interval '12 hours', 10);
select pg_temp.call('d2', 'a', tests.rid('k1'), pg_temp.noon(0) - interval '12 hours 1 second', 10);
select is(pg_temp.n(tests.rid('k1'), 'today', 'calls_answered'), '2', 'C1: midnight in India is today, a second before is not');
select pg_temp.call('d3', 'a', tests.rid('k1'), pg_temp.noon(6), 10);
select pg_temp.call('d4', 'a', tests.rid('k1'), pg_temp.noon(7), 10);
select is(pg_temp.n(tests.rid('k1'), 'days_7', 'calls_answered'), '4', 'C2: 7 days are today and the 6 before');
select pg_temp.call('d5', 'a', tests.rid('k1'), pg_temp.noon(29), 10);
select pg_temp.call('d6', 'a', tests.rid('k1'), pg_temp.noon(30), 10);
select is(pg_temp.n(tests.rid('k1'), 'days_30', 'calls_answered'), '6', 'C3: 30 days are today and the 29 before');

-- D. visits
select pg_temp.visit('c1', 'a', 'booked', 11);
select pg_temp.visit('c3', 'a', 'cancelled', 12);
select pg_temp.visit('x1', 'a', 'booked', 13);
insert into public.store_visits (id, tenant_id, lead_id, contact_id, visit_date, starts_at, ends_at, request_sha256, created_by)
select tests.rid('by_hand'), l.tenant_id, l.id, l.contact_id, date '2027-03-01', timestamptz '2027-03-01 15:00+05:30', timestamptz '2027-03-01 15:30+05:30', repeat('5', 64), tests.uid('a_owner') from public.leads l where l.id = tests.rid('a_lead');
select is(pg_temp.n(pg_temp.main('a'), 'today', 'visits_booked'), '1', 'D1: the visit of its call; not one made by hand, not one of a test call');
select is(pg_temp.n(tests.rid('k1'), 'today', 'visits_booked'), '0', 'D2: a cancelled visit is not counted');

-- E. call backs asked for
select pg_temp.call('e1', 'a', tests.rid('k1'), pg_temp.noon(0), 10, '{"captured": {"follow_up": "asked_to_be_called"}}');
select pg_temp.call('e2', 'a', tests.rid('k1'), pg_temp.noon(0), 10, '{"follow_up": "asked_to_be_called"}');
select pg_temp.call('e3', 'a', tests.rid('k1'), pg_temp.noon(0), 10, '{"category": "call_back_later"}');
select pg_temp.call('e4', 'a', tests.rid('k1'), pg_temp.noon(0), 10, '{"captured": {"follow_up": "question"}}');
select pg_temp.call('e5', 'a', tests.rid('k1'), pg_temp.noon(0), 10, '{"category": "call_back_later", "end": "handover"}');
select is(pg_temp.n(tests.rid('k1'), 'today', 'call_backs'), '3', 'E1: asked during the call, at its end, or by its category; not a question owed, not somebody who asked for a person');
select is(pg_temp.n(pg_temp.main('a'), 'today', 'call_backs'), '0', 'E2: and none on the main assistant');

-- F. questions it could not answer
insert into public.unanswered_questions (tenant_id, question, source, source_id, state, closed_at) values
  (tests.tid('a'), 'Do you have parking?', 'call', tests.rid('c3'), 'open', null), (tests.tid('a'), 'Is there a lift?', 'call', tests.rid('c3'), 'answered', now()), (tests.tid('a'), 'Do you deliver?', 'call', tests.rid('d4'), 'open', null);
select is(pg_temp.n(tests.rid('k1'), 'today', 'not_answered'), '2', 'F1: the questions of its calls, also the ones answered since');
select is(pg_temp.n(tests.rid('k1'), 'days_30', 'not_answered', 'a_admin'), '3', 'F2: by the day of the call; the Admin reads them too');
select is(pg_temp.n(tests.rid('k1'), 'today', 'not_answered', 'a_sales'), null, 'F3: Sales is told nothing, not 0');
select is(pg_temp.n(tests.rid('k1'), 'today', 'calls_answered', 'a_sales'), pg_temp.n(tests.rid('k1'), 'today', 'calls_answered'), 'F4: the other numbers are the same for every member');

-- G. an archived copy keeps its calls
update public.ai_employees set status = 'archived' where id = tests.rid('k1');
select isnt(pg_temp.n(tests.rid('k1'), 'days_30', 'calls_answered'), null, 'G1: they do not move to the main assistant');
select * from finish();
rollback;
