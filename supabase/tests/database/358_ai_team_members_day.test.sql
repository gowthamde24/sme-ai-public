-- Migration 20261231997900: public.ai_team_members_day, what each AI team member did today. Owner, Admin and Sales read; a Viewer, another workspace and a signed-out caller are refused; the numbers are the rows.
begin;
select no_plan();
select tests.seed_two_tenants();

create function pg_temp.q(p_user text, p_tenant text) returns jsonb language plpgsql as $$
begin
  perform tests.as_aal('aal2');
  return tests.scalar_as(tests.uid(p_user), format($q$select public.ai_team_members_day(%L)::text$q$, tests.tid(p_tenant)))::jsonb;
end $$;
create function pg_temp.err(p_user text, p_tenant text) returns text language plpgsql as $$
begin
  perform tests.as_aal('aal2');
  perform tests.scalar_as(tests.uid(p_user), format($q$select public.ai_team_members_day(%L)::text$q$, tests.tid(p_tenant)));
  return 'ok';
exception when others then return sqlstate;
end $$;

select is(pg_temp.err('a_owner', 'a'), 'ok', 'A1 the Owner reads');
select is(pg_temp.err('a_admin', 'a'), 'ok', 'A2 an Admin reads');
select is(pg_temp.err('a_sales', 'a'), 'ok', 'A3 Sales reads');
select is(pg_temp.err('a_viewer', 'a'), '42501', 'A4 a Viewer is refused');
select is(pg_temp.err('b_owner', 'a'), '42501', 'A5 another workspace is refused');
select ok(not has_function_privilege('anon', 'public.ai_team_members_day(uuid)', 'execute'), 'A6 signed out cannot call it');

select is(jsonb_typeof(pg_temp.q('a_owner', 'a')), 'array', 'B1 a list');
select is(jsonb_array_length(pg_temp.q('a_owner', 'a')), (select count(*)::int from public.ai_employees e where e.tenant_id = tests.tid('a') and e.status <> 'archived'), 'B2 one entry per member that is not archived');
select is(jsonb_array_length(pg_temp.q('b_owner', 'b')), (select count(*)::int from public.ai_employees e where e.tenant_id = tests.tid('b') and e.status <> 'archived'), 'B3 and for the other workspace its own');
select ok(pg_temp.q('a_owner', 'a')::text !~* '"(phone|email|transcript|summary)"', 'B4 no phone, e-mail, transcript or summary field');
select is((select count(*)::int from jsonb_array_elements(pg_temp.q('a_owner', 'a')) m where (m -> 'did_today') is null or (m -> 'last_outcomes') is null), 0, 'B5 every entry has its numbers and its outcomes');
-- the day's calls are counted for the default member when a call names none
select is((select coalesce(sum((m -> 'did_today' ->> 'calls')::int), 0)::int from jsonb_array_elements(pg_temp.q('a_owner', 'a')) m where (m ->> 'is_default')::boolean),
          (select count(*)::int from public.phone_calls c where c.tenant_id = tests.tid('a') and c.ai_employee_id is null and c.created_at >= ((now() at time zone 'Asia/Kolkata')::date)::timestamp at time zone 'Asia/Kolkata'
              and exists (select 1 from public.ai_employees d where d.tenant_id = c.tenant_id and d.is_default and d.status <> 'archived'))
          + (select count(*)::int from public.phone_calls c join public.ai_employees d on d.id = c.ai_employee_id and d.tenant_id = c.tenant_id where c.tenant_id = tests.tid('a') and d.is_default and d.status <> 'archived'
              and c.created_at >= ((now() at time zone 'Asia/Kolkata')::date)::timestamp at time zone 'Asia/Kolkata'), 'C1 the default member counts the calls that name none and its own');

select * from finish();
rollback;
