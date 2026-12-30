-- Demo businesses out of the ops totals (migration 20261231998894): the staff Overview counts customers only; a demo stays visible in the lists with its badge. Invented data only.
begin;
select no_plan();
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_owner', 's_support', 's_finance']) n;
select app.operator_register_staff('s_owner@staff.test', 'Gowtham R', 'owner');
select app.operator_register_staff('s_support@staff.test', 'Anu Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');

create function pg_temp.st(p_user text, p_aal text, p_sid text, p_sql text) returns text language plpgsql as $$
declare v text;
begin
  perform set_config('request.jwt.claims', json_build_object('sub', tests.uid(p_user), 'role', 'authenticated', 'aal', p_aal, 'session_id', p_sid)::text, true);
  perform set_config('request.jwt.claim.sub', tests.uid(p_user)::text, true);
  perform set_config('role', 'authenticated', true);
  execute p_sql into v;
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return v;
exception when others then
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return 'ERR:' || sqlstate;
end $$;
create function pg_temp.ov(p_user text) returns jsonb language sql as $$ select pg_temp.st(p_user, 'aal2', 'sess-' || p_user || '-0001', 'select public.admin_overview()::text')::jsonb $$;

-- the world: A and B are customers' businesses (B on the free start), each with one call today; nothing is demo yet
insert into pricing.free_starts (tenant_id) values (tests.tid('b'));
insert into public.phone_calls (tenant_id, direction, provider, state, answered_at, ended_at, created_at)
select tests.tid(x), 'inbound', 'plivo', 'completed', now(), now(), greatest(date_trunc('day', now() at time zone 'Asia/Kolkata') at time zone 'Asia/Kolkata', now() - interval '20 minutes')
  from unnest(array['a', 'b']) x;
create temp table before as select pg_temp.ov('s_owner') as j;
create function pg_temp.n(p jsonb, p_path text[]) returns int language sql as $$ select (p #>> p_path)::int $$;

select app.operator_set_demo(tests.tid('b'), true);
create temp table after as select pg_temp.ov('s_owner') as j;

select is(pg_temp.n((select j from after), '{badges,businesses}'), pg_temp.n((select j from before), '{badges,businesses}') - 1, 'A1 the businesses badge no longer counts the demo');
select is(pg_temp.n((select j from after), '{kpis,active_businesses,added_this_week}'), pg_temp.n((select j from before), '{kpis,active_businesses,added_this_week}') - 1, 'A2 nor added this week');
select is(pg_temp.n((select j from after), '{kpis,active_businesses,on_free_start}'), pg_temp.n((select j from before), '{kpis,active_businesses,on_free_start}') - 1, 'A3 nor on the free start');
select is(pg_temp.n((select j from after), '{kpis,calls_today,count}'), pg_temp.n((select j from before), '{kpis,calls_today,count}') - 1, 'A4 nor its calls today');
select is(pg_temp.n((select j from after), '{health,issues}'), pg_temp.n((select j from before), '{health,issues}'), 'A5 health is unchanged (a failure is a failure)');
select is(exists (select 1 from jsonb_array_elements((select j from after) -> 'businesses') x where x ->> 'tenant_id' = tests.tid('b')::text)
          = exists (select 1 from jsonb_array_elements((select j from before) -> 'businesses') x where x ->> 'tenant_id' = tests.tid('b')::text), true, 'A6 the demo stays in the businesses list as before');
select is((select (x -> 'demo')::text from jsonb_array_elements((select j from after) -> 'businesses') x where x ->> 'tenant_id' = tests.tid('b')::text), 'true', 'A7 and there it carries its demo mark');

select app.operator_set_demo(tests.tid('b'), false);
select is(pg_temp.n(pg_temp.ov('s_owner'), '{badges,businesses}'), pg_temp.n((select j from before), '{badges,businesses}'), 'B1 no longer demo: counted again');

select is((select prosecdef::text || ' ' || proconfig::text || ' ' || pg_get_userbyid(proowner) from pg_proc where oid = 'public.admin_overview()'::regprocedure), 'true {"search_path=\"\""} postgres', 'C1 security, search_path and owner unchanged');
select is(has_function_privilege('anon', 'public.admin_overview()', 'execute'), false, 'C2 not for anon');
select is(pg_temp.st('a_owner', 'aal2', 'sess-a-0001', 'select public.admin_overview()::text') like 'ERR:%', true, 'C3 a business owner is refused as before');

select * from finish();
rollback;
