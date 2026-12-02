-- Migration 20261231996600: the task json and the job meta json carry the AI employee that has them.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
insert into public.tasks (id, tenant_id, instruction, language, created_by) values (tests.rid('a_t1'), tests.tid('a'), 'Call the wedding leads', 'en', tests.uid('a_owner'));
insert into public.jobs_meta (id, tenant_id, kind, created_by) values (tests.rid('a_j1'), tests.tid('a'), 'speed_to_lead', tests.uid('a_owner'));
select ok((select app.task_json(t) ? 'employee_id' from public.tasks t where t.id = tests.rid('a_t1')), 'E1 the task json has the key');
select is((select app.task_json(t) ->> 'employee_id' from public.tasks t where t.id = tests.rid('a_t1')), null, 'E2 ... null for the default employee');
select ok((select app.job_meta_json(m) ? 'ai_employee_id' from public.jobs_meta m where m.id = tests.rid('a_j1')), 'E3 the job meta json has the key');
select is((select app.job_meta_json(m) ->> 'ai_employee_id' from public.jobs_meta m where m.id = tests.rid('a_j1')), null, 'E4 ... null for the default employee');
select * from finish();
rollback;
