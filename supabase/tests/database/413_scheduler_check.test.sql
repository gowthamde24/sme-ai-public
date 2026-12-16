-- public.scheduler_check (migration 20261231998320): yes for the registered scheduler account, 42501 for everybody else (an Owner, staff, a stranger, a signed-out caller). Reads and writes nothing. Rolled back.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('Outsider@test.local');

create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$ begin perform tests.as_aal('aal2'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;

select is((select count(*) from pg_proc p where p.pronamespace = 'public'::regnamespace and p.proname = 'scheduler_check'), 1::bigint, 'A1 the function exists');
select is(pg_temp.val('outsider', $q$select public.scheduler_check()::text$q$), '{"scheduler": true}', 'B1 the scheduler account is told yes');
select is(pg_temp.val('a_owner', $q$select public.scheduler_check()::text$q$), 'ERR:42501', 'B2 an Owner is refused');
select is(pg_temp.val('a_admin', $q$select public.scheduler_check()::text$q$), 'ERR:42501', 'B3 so is an Admin');
select is(pg_temp.val('b_owner', $q$select public.scheduler_check()::text$q$), 'ERR:42501', 'B4 and another workspace''s Owner');
select is(pg_temp.val('anon', $q$select public.scheduler_check()::text$q$), 'ERR:42501', 'B5 and a signed-out caller');
select is(has_function_privilege('anon', 'public.scheduler_check()', 'execute'), false, 'C1 anon cannot even execute it');

select * from finish();
rollback;
