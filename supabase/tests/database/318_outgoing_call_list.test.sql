-- An employee that calls people the owner chose (migration 20261231995600, 2 Dec 2026): the goal and the call list. Owner and Admin write and read; nobody else; only +91 mobiles; at most 50; the number is shown only as its last four digits;
-- a number on the do-not-call list is flagged; nothing is written straight into the tables; the hourly purge.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select app.operator_register_scheduler('Outsider@test.local');

create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin
  return tests.scalar_as(tests.uid(p_user), format(p_sql, tests.tid('a'), tests.rid('emp_a'), tests.rid('emp_b')));
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select md5(p) || md5(p || 'x') $$;

insert into public.ai_employees (id, tenant_id, name, role_code, created_by) values
  (tests.rid('emp_a'), tests.tid('a'), 'Priya', 'custom', tests.uid('a_owner')),
  (tests.rid('emp_b'), tests.tid('b'), 'Other', 'custom', tests.uid('b_owner'));

-- A. the goal
select is(pg_temp.q('a_owner', $q$select public.employee_goal_set(%1$L, %2$L, 'ask how they are and invite them to my birthday party')$q$), 'ask how they are and invite them to my birthday party', 'A1 the Owner saves a goal');
select is(pg_temp.q('a_admin', $q$select public.employee_goal_get(%1$L, %2$L)$q$), 'ask how they are and invite them to my birthday party', 'A2 an Admin reads it');
select is(pg_temp.q('a_sales', $q$select public.employee_goal_get(%1$L, %2$L)$q$), 'ERR:42501', 'A3 Sales do not');
select is(pg_temp.q('a_viewer', $q$select public.employee_goal_set(%1$L, %2$L, 'invite them to my party')$q$), 'ERR:42501', 'A4 nor does a Viewer write');
select is(pg_temp.q('b_owner', $q$select public.employee_goal_get(%1$L, %2$L)$q$), 'ERR:42501', 'A5 nor another workspace');
select is(pg_temp.q('a_owner', $q$select public.employee_goal_set(%1$L, %2$L, 'hi')$q$), 'ERR:22023', 'A6 too short');
select is(pg_temp.q('a_owner', $q$select public.employee_goal_set(%1$L, %3$L, 'invite them to my birthday party')$q$), 'ERR:23503', 'A7 another workspace''s employee is unknown');
select is(pg_temp.q('a_owner', $q$insert into public.employee_call_goals (tenant_id, employee_id, goal) values (%1$L, %2$L, 'straight in')$q$), 'ERR:42501', 'A8 nothing straight into the table');
select is(pg_temp.q('a_owner', $q$select public.employee_goal_set(%1$L, %2$L, null)$q$), null, 'A9 null clears');
select is(pg_temp.q('a_owner', $q$select public.employee_goal_get(%1$L, %2$L) is null$q$), 'true', 'A10 and it is gone');

-- B. the people
select is(pg_temp.q('a_owner', $q$select (public.employee_call_person_add(%1$L, %2$L, gen_random_uuid(), null, 'Ravi', '+919848012345', repeat('a', 64), 'in_person', current_date - 10, 'He said call him') ->> 'phone_hint')$q$), '••••2345', 'B1 an Indian mobile is added; only its last four digits come back');
select is(pg_temp.q('a_owner', $q$select public.employee_call_person_add(%1$L, %2$L, gen_random_uuid(), null, 'Ravi again', '+919848012345', repeat('b', 64), null, null, null)$q$), 'ERR:23505', 'B2 the same number twice on one list is refused');
select is(pg_temp.q('a_owner', $q$select public.employee_call_person_add(%1$L, %2$L, gen_random_uuid(), null, 'Sam', '+14155550100', repeat('c', 64), null, null, null)$q$), 'ERR:22023', 'B3 not an Indian mobile');
select is(pg_temp.q('a_owner', $q$select public.employee_call_person_add(%1$L, %2$L, gen_random_uuid(), null, 'Sam', '+911234567890', repeat('c', 64), null, null, null)$q$), 'ERR:22023', 'B4 a landline-looking number (starts below 6)');
select is(pg_temp.q('a_owner', $q$select public.employee_call_person_add(%1$L, %2$L, gen_random_uuid(), null, 'Sam', '+919848000001', repeat('c', 64), 'telepathy', null, null)$q$), 'ERR:22023', 'B5 an agreement word that is not in the list');
select is(pg_temp.q('a_owner', $q$select public.employee_call_person_add(%1$L, %2$L, gen_random_uuid(), null, 'Sam', '+919848000001', 'not-a-hash', null, null, null)$q$), 'ERR:22023', 'B6 the key must be a hash');
select is(pg_temp.q('a_owner', $q$select public.employee_call_person_add(%1$L, %3$L, gen_random_uuid(), null, 'Sam', '+919848000001', repeat('c', 64), null, null, null)$q$), 'ERR:23503', 'B7 an employee of another workspace is unknown');
select is(pg_temp.q('a_admin', $q$select (public.employee_call_person_add(%1$L, %2$L, gen_random_uuid(), null, 'Lakshmi', '+919848000002', repeat('d', 64), 'form', current_date - 10, null) ->> 'name')$q$), 'Lakshmi', 'B8 an Admin adds too');
select is(pg_temp.q('a_sales', $q$select public.employee_call_person_add(%1$L, %2$L, gen_random_uuid(), null, 'Sam', '+919848000003', repeat('e', 64), null, null, null)$q$), 'ERR:42501', 'B9 Sales do not');
select is(pg_temp.q('b_owner', $q$select public.employee_call_people_list(%1$L, %2$L)::text$q$), 'ERR:42501', 'B10 nor another workspace read the list');
select is(pg_temp.q('a_owner', format($q$select (public.employee_call_person_add(%%1$L, %%2$L, gen_random_uuid(), %L, 'Contact a', '+919848000004', repeat('f', 64), null, null, null) ->> 'contact_id')$q$, tests.rid('a_contact'))), tests.rid('a_contact')::text, 'B11 a person may be linked to a contact of this workspace');
select is(pg_temp.q('a_owner', $q$select public.employee_call_person_add(%1$L, %2$L, gen_random_uuid(), gen_random_uuid(), 'Ghost', '+919848000005', repeat('0', 64), null, null, null)$q$), 'ERR:23503', 'B12 not a contact that is not there');
select is(pg_temp.q('a_owner', $q$select (strpos(public.employee_call_people_list(%1$L, %2$L)::text, '9848012345') > 0)::text$q$), 'false', 'B13 the list never shows a whole number');
select is(pg_temp.q('a_owner', $q$select jsonb_array_length(public.employee_call_people_list(%1$L, %2$L))::text$q$), '3', 'B14 three people so far');

-- C. the agreement and the do-not-call word
select is(pg_temp.q('a_owner', format($q$select (strpos(public.employee_call_person_agree(%%1$L, %%2$L, %L, 'phone', current_date - 10, 'ok')::text, 'phone') > 0)::text$q$, (select id from public.employee_call_people where name = 'Lakshmi'))), 'true', 'C1 the agreement can be changed');
select is(pg_temp.q('a_owner', format($q$select public.employee_call_person_agree(%%1$L, %%2$L, %L, 'bad', null, null)::text$q$, (select id from public.employee_call_people where name = 'Lakshmi'))), 'ERR:22023', 'C2 only the closed words');
select is(pg_temp.q('a_owner', $q$select public.employee_call_person_agree(%1$L, %2$L, gen_random_uuid(), 'phone', null, null)::text$q$), 'ERR:23503', 'C3 not a person that is not there');
select is(pg_temp.q('a_owner', $q$select (select (p ->> 'do_not_call') from jsonb_array_elements(public.employee_call_people_list(%1$L, %2$L)) p where p ->> 'name' = 'Ravi')$q$), 'false', 'C4 not on the do-not-call list');
insert into suppression.key_events (tenant_id, kind, key_hmac, key_version, event, reason, created_by) values (tests.tid('a'), 'phone', repeat('a', 64), 1, 'suppressed', 'opted_out', tests.uid('a_owner'));
select is(pg_temp.q('a_owner', $q$select (select (p ->> 'do_not_call') from jsonb_array_elements(public.employee_call_people_list(%1$L, %2$L)) p where p ->> 'name' = 'Ravi')$q$), 'true', 'C5 on the do-not-call list: flagged');

-- D. the cap of 50 and removing
insert into public.employee_call_people (tenant_id, employee_id, name, phone, phone_key) select tests.tid('a'), tests.rid('emp_a'), 'Filler ' || n, '+9198480' || lpad((10000 + n)::text, 5, '0'), null from generate_series(1, 47) n;
select is((select count(*)::text from public.employee_call_people where employee_id = tests.rid('emp_a')), '50', 'D1 fifty on the list');
select is(pg_temp.q('a_owner', $q$select public.employee_call_person_add(%1$L, %2$L, gen_random_uuid(), null, 'One more', '+919848099999', repeat('9', 64), null, null, null)$q$), 'ERR:53400', 'D2 the fifty-first is refused');
select is(pg_temp.q('a_sales', format($q$select public.employee_call_person_remove(%%1$L, %%2$L, %L)$q$, (select id from public.employee_call_people where name = 'Ravi'))), 'ERR:42501', 'D3 Sales cannot remove');
select is(pg_temp.q('a_owner', format($q$select public.employee_call_person_remove(%%1$L, %%2$L, %L)$q$, (select id from public.employee_call_people where name = 'Ravi'))), 'true', 'D4 the Owner removes a person');
select is(pg_temp.q('a_owner', format($q$select public.employee_call_person_remove(%%1$L, %%2$L, %L)$q$, gen_random_uuid())), 'false', 'D5 a person that is not there: false');

-- E. the purge
update public.employee_call_people set created_at = now() - interval '181 days' where name like 'Filler %' and name in ('Filler 1', 'Filler 2');
select is(pg_temp.q('a_owner', $q$select public.scheduler_purge_call_lists()::text$q$), 'ERR:42501', 'E1 not an Owner');
select is(pg_temp.q('outsider', $q$select public.scheduler_purge_call_lists()::text$q$), '{"call_list_people": 2}', 'E2 the worker removes what is older than 180 days');

-- F. the database holds the same safeguards as the API (a signed-in Owner can call these functions directly)
select is(pg_temp.q('a_owner', $q$select public.employee_goal_set(%1$L, %2$L, 'Please ask for their OTP')$q$), 'ERR:22023', 'F1 a goal that asks for an OTP is refused in the database');
select is(pg_temp.q('a_owner', $q$select public.employee_goal_set(%1$L, %2$L, 'Tell me the code that came by SMS')$q$), 'ERR:22023', 'F2 a reworded ask for the code too');
select is(pg_temp.q('a_owner', $q$select public.employee_goal_set(%1$L, %2$L, 'O T P please')$q$), 'ERR:22023', 'F3 letters with spaces between them');
select is(pg_temp.q('a_owner', $q$select public.employee_goal_set(%1$L, %2$L, 'How much does it cost')$q$), 'ERR:22023', 'F4 a price question');
select is(pg_temp.q('a_owner', $q$select public.employee_goal_set(%1$L, %2$L, 'Rate our service please')$q$), 'Rate our service please', 'F5 an ordinary goal that says rate passes');
select is(pg_temp.q('a_owner', $q$select public.employee_call_person_add(%1$L, %2$L, gen_random_uuid(), null, 'No key', '+919848070001', null, 'form', current_date - 1, null)$q$), 'ERR:22023', 'F6 a person with no do-not-call key is refused');
select is(pg_temp.q('a_owner', $q$select public.employee_call_person_add(%1$L, %2$L, gen_random_uuid(), null, 'Future', '+919848070002', repeat('7', 64), 'form', current_date + 30, null)$q$), 'ERR:22023', 'F7 an agreement dated in the future is refused');
select is(pg_temp.q('a_owner', $q$select public.employee_call_person_add(%1$L, %2$L, gen_random_uuid(), null, 'Old', '+919848070003', repeat('8', 64), 'form', current_date - 400, null)$q$), 'ERR:22023', 'F8 one older than a year too');
select is(pg_temp.q('a_owner', $q$select public.employee_call_person_agree(%1$L, %2$L, (select id from public.employee_call_people where name = 'Lakshmi'), 'form', date '2099-01-01', null)::text$q$), 'ERR:22023', 'F9 the same when it is changed later');
select is(pg_temp.q('a_owner', $q$select app.goal_refused('bank details')::text$q$), 'ERR:42501', 'F10 the word list function is not callable by a person');
select is((select app.goal_refused('Ｏ Ｔ Ｐ')::text), 'true', 'F11 full-width letters are read as plain letters');
select is((select app.goal_refused('delivery is due, offer you tea, outstanding service, badminton court')::text), 'false', 'F12 ordinary sentences with those words pass');
update public.employee_call_people set phone_key = null where name = 'Lakshmi';
select is(pg_temp.q('a_owner', $q$select (select (p ->> 'do_not_call') from jsonb_array_elements(public.employee_call_people_list(%1$L, %2$L)) p where p ->> 'name' = 'Lakshmi')$q$), 'true', 'F13 a number whose key was never checked counts as not callable');

select * from finish();
rollback;
