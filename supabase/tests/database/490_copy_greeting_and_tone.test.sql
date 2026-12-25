-- A copy's own greeting and tone (migration 20261231998837): the next call has them; without them, and for the main assistant, the record is the same; only the Owner and Admin of the same workspace change them.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select app.operator_register_scheduler('outsider@test.local');

create function pg_temp.at(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.call(p_id uuid) returns jsonb language plpgsql as $$
begin return tests.scalar_as(tests.uid('outsider'), format('select public.employee_runtime(%L, %L, null)::text', tests.tid('a'), p_id))::jsonb;
end $$;
create function pg_temp.main() returns uuid language sql as $$ select id from public.ai_employees where tenant_id = tests.tid('a') and is_default $$;
create function pg_temp.set(p_user text, p_tenant text, p_patch text) returns text language sql as
$$ select pg_temp.at(p_user, format('select public.employee_update(%L, %L, %L)::text', tests.tid(p_tenant), tests.rid('k1'), p_patch)) $$;

select pg_temp.at('a_viewer', format('select public.employees_list(%L)::text', tests.tid('a')));
select pg_temp.at('a_owner', format($q$select public.employee_copy_create(%L, %L, 'Arjun', 'male', '{"te":"te-aman"}', 'Answer wholesale buyers.')::text$q$, tests.tid('a'), tests.rid('k1')));
create temp table before as select pg_temp.call(tests.rid('k1')) as copy, pg_temp.call(pg_temp.main()) as main;

select ok((select not (copy -> 'copy' ? 'greeting') and not (copy -> 'copy' ? 'tone') from before), '1: a copy without its own greeting and tone has neither key');
select is(pg_temp.at('a_viewer', format('select public.employee_get(%L, %L) ->> ''own_talk''', tests.tid('a'), tests.rid('k1'))), 'true', '2: a copy says that it can have them');
select ok(not (pg_temp.at('a_viewer', format('select public.employee_get(%L, %L)::text', tests.tid('a'), pg_temp.main()))::jsonb ? 'own_talk'), '3: the main assistant does not');
select is(pg_temp.set('a_sales', 'a', '{"style":"cheerful"}'), 'ERR:42501', '4: Sales changes nothing');
select is(pg_temp.set('b_owner', 'a', '{"style":"cheerful"}'), 'ERR:42501', '5: nor another workspace in this one');
select is(pg_temp.set('b_owner', 'b', '{"style":"cheerful"}'), 'ERR:23503', '6: nor by naming this employee in its own');
select is(pg_temp.call(tests.rid('k1')), (select copy from before), '7: and the call is as it was');
select is(pg_temp.set('a_admin', 'a', '{"style":"cheerful"}')::jsonb ->> 'style', 'cheerful', '8: an Admin gives it a tone');
select is(pg_temp.set('a_owner', 'a', '{"opening_line":{"te":"Namaste, Arjun here for wholesale."}}')::jsonb -> 'opening_line' ->> 'te', 'Namaste, Arjun here for wholesale.', '9: the Owner gives it a greeting');
select is(pg_temp.call(tests.rid('k1')) -> 'copy' ->> 'tone', 'cheerful', '10: the next call has the tone');
select is(pg_temp.call(tests.rid('k1')) -> 'copy' -> 'greeting' ->> 'te', 'Namaste, Arjun here for wholesale.', '11: and the greeting');
select is(pg_temp.call(pg_temp.main()), (select main from before), '12: the main assistant''s record is the same to the letter');
select is(pg_temp.set('a_owner', 'a', '{"style":"rude"}'), 'ERR:23514', '13: only the known tones');
select pg_temp.set('a_owner', 'a', '{"style":null,"opening_line":{}}');
select is(pg_temp.call(tests.rid('k1')), (select copy from before), '14: taken away: the shop''s again');
select * from finish();
rollback;
