-- Free talking minutes per person and for the platform (migration 20261231998750). A closed to everyone but the server's sign-in  B adding and reading  C bounds and the day
begin;
select no_plan();
select tests.seed_two_tenants();
create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql); exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.add(p_user text, p_who text, p_seconds text) returns text language sql as $$ select pg_temp.val(p_user, format('select public.scheduler_free_talk_add(%L, %s)::text', tests.uid(p_who), p_seconds)) $$;
create function pg_temp.get(p_user text, p_who text) returns text language sql as $$ select pg_temp.val(p_user, format('select public.scheduler_free_talk_get(%L)::text', tests.uid(p_who))) $$;
create function pg_temp.today() returns jsonb language sql as $$ select jsonb_build_object('day', to_char(now() at time zone 'Asia/Kolkata', 'YYYY-MM-DD')) $$;   -- every answer says which India day it is for

select is(has_function_privilege('anon', 'public.scheduler_free_talk_add(uuid, integer)', 'execute'), false, 'A1: a stranger cannot add');
select is(has_function_privilege('anon', 'public.scheduler_free_talk_get(uuid)', 'execute'), false, 'A2: nor read');
select is(pg_temp.add('a_owner', 'a_owner', '60'), 'ERR:42501', 'A3: a person cannot fill the count');
select is(pg_temp.get('a_owner', 'a_owner'), 'ERR:42501', 'A4: nor read it');
select is((select count(*) from information_schema.role_table_grants where table_schema = 'ops' and table_name in ('free_talk_people_days', 'free_talk_days') and grantee in ('anon', 'authenticated', 'public', 'service_role')), 0::bigint, 'A5: the tables are closed to every client role');
select is(app.operator_register_scheduler('outsider@test.local'), tests.uid('outsider'), 'A6 (setup) the server''s account is registered');

select is(pg_temp.get('outsider', 'a_owner')::jsonb, '{"person_seconds": 0, "platform_seconds": 0}'::jsonb || pg_temp.today(), 'B1: nothing used yet');
select is(pg_temp.add('outsider', 'a_owner', '100')::jsonb, '{"person_seconds": 100, "platform_seconds": 100}'::jsonb || pg_temp.today(), 'B2: a first talk');
select is(pg_temp.add('outsider', 'a_owner', '50')::jsonb, '{"person_seconds": 150, "platform_seconds": 150}'::jsonb || pg_temp.today(), 'B3: the same person again: added, whichever workspace it was in');
select is(pg_temp.add('outsider', 'b_owner', '30')::jsonb, '{"person_seconds": 30, "platform_seconds": 180}'::jsonb || pg_temp.today(), 'B4: another person has their own count; the platform''s goes on');
select is(pg_temp.get('outsider', 'a_owner')::jsonb, '{"person_seconds": 150, "platform_seconds": 180}'::jsonb || pg_temp.today(), 'B5: reading adds nothing');

select is(pg_temp.add('outsider', 'a_owner', '601'), 'ERR:22023', 'C1: one call adds 600 seconds at most');
select is(pg_temp.add('outsider', 'a_owner', '0'), 'ERR:22023', 'C2: nor nothing');
select is(pg_temp.add('outsider', 'a_owner', '-5'), 'ERR:22023', 'C3: nor less');
select is(pg_temp.add('outsider', 'a_owner', 'null'), 'ERR:22023', 'C4: nor null');
insert into ops.free_talk_people_days (user_id, day, seconds) values (tests.uid('b_owner'), app.browser_voice_today() - 1, 900), (tests.uid('b_owner'), app.browser_voice_today() - 60, 900);
insert into ops.free_talk_days (day, seconds) values (app.browser_voice_today() - 1, 36000);
select is(pg_temp.get('outsider', 'b_owner')::jsonb, '{"person_seconds": 30, "platform_seconds": 180}'::jsonb || pg_temp.today(), 'C5: yesterday does not count today');
select pg_temp.add('outsider', 'b_owner', '1');
select is((select count(*) from ops.free_talk_people_days where user_id = tests.uid('b_owner')), 2::bigint, 'C6: a row older than 40 days is removed on the next add, yesterday''s stays');

select * from finish();
rollback;
