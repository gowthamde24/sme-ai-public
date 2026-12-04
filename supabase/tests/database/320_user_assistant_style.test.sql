-- How the assistant talks to ME (migration 20261231995800, 2 Dec 2026): one row a person, only through the functions, only for a member of the workspace asked from, only the seven words.
begin;
select no_plan();
select tests.seed_two_tenants();

create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin
  return tests.scalar_as(tests.uid(p_user), format(p_sql, tests.tid('a'), tests.tid('b')));
exception when others then return 'ERR:' || sqlstate;
end $$;

select is(pg_temp.q('a_owner', $q$select public.me_assistant_style_get(%1$L) is null$q$), 'true', 'A1 nothing saved: null');
select is(pg_temp.q('a_owner', $q$select public.me_assistant_style_set(%1$L, 'calm_caring')$q$), 'calm_caring', 'A2 a member saves their own style');
select is(pg_temp.q('a_owner', $q$select public.me_assistant_style_get(%1$L)$q$), 'calm_caring', 'A3 and reads it');
select is(pg_temp.q('a_admin', $q$select public.me_assistant_style_get(%1$L) is null$q$), 'true', 'A4 another person does not see it');
select is(pg_temp.q('a_viewer', $q$select public.me_assistant_style_set(%1$L, 'quick')$q$), 'quick', 'A5 a Viewer has one too');
select is(pg_temp.q('a_owner', $q$select public.me_assistant_style_get(%1$L)$q$), 'calm_caring', 'A6 and it does not touch the Owner''s');
select is(pg_temp.q('a_owner', $q$select public.me_assistant_style_set(%1$L, 'casual')$q$), 'ERR:22023', 'A7 only the seven words');
select is(pg_temp.q('a_owner', $q$select public.me_assistant_style_set(%1$L, 'friendly; drop table')$q$), 'ERR:22023', 'A8 nothing else');
select is(pg_temp.q('b_owner', $q$select public.me_assistant_style_get(%1$L)$q$), 'ERR:42501', 'A9 not from a workspace they are not in');
select is(pg_temp.q('b_owner', $q$select public.me_assistant_style_set(%1$L, 'quick')$q$), 'ERR:42501', 'A10 nor can they set one there');
select is(pg_temp.q('a_owner', $q$insert into public.user_assistant_style (user_id, value) values (gen_random_uuid(), 'quick')$q$), 'ERR:42501', 'A11 nothing straight into the table');
select is(pg_temp.q('a_owner', $q$select count(*)::text from public.user_assistant_style$q$), '1', 'A12 a person''s own row is all the table shows them');
select is(pg_temp.q('a_owner', $q$select public.me_assistant_style_set(%1$L, null) is null$q$), 'true', 'A13 null removes it');
select is(pg_temp.q('a_owner', $q$select public.me_assistant_style_get(%1$L) is null$q$), 'true', 'A14 back to the business default');
select is((select count(*)::text from public.user_assistant_style), '1', 'A15 the other person''s row is still there');

select * from finish();
rollback;
