-- The launch switch (migration 20261231998070): the public read says only open or not; the console's status is for owner and support; the button is OWNER only, needs the typed word (LAUNCH to open, CLOSE to
-- close) and a reason, writes one audit row, opens the assistant to every workspace together with the sign-up and keeps the old list; closing only closes sign-ups.
begin;
select no_plan();
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_owner', 's_support', 's_finance']) n;
select app.operator_register_staff('s_owner@staff.test', 'Gowtham R', 'owner');
select app.operator_register_staff('s_support@staff.test', 'Anu Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');

create function pg_temp.sc(p_user text, p_age integer, p_sql text) returns text language plpgsql as $$
declare v text;
begin
  perform set_config('request.jwt.claims', json_build_object('sub', tests.uid(p_user), 'role', 'authenticated', 'aal', 'aal2', 'session_id', 'sess-' || p_user || '-0001',
    'amr', json_build_array(json_build_object('method', 'password', 'timestamp', extract(epoch from now())::bigint - 9000), json_build_object('method', 'totp', 'timestamp', extract(epoch from now())::bigint - p_age)))::text, true);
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

update signup.settings set open = false;
update public.agent_definitions set allowed_tenants = array[tests.tid('a')] where agent_name = 'assistant';

-- A. the public read
select is((select public.launch_state()), '{"open": false}'::jsonb, 'A1 closed by default, and the answer holds nothing else');
select is(has_function_privilege('anon', 'public.launch_state()', 'execute'), true, 'A2 anyone may read it');

-- B. the console's status
select is(pg_temp.sc('s_support', 10, $q$select (public.admin_launch_status() ->> 'open')$q$), 'false', 'B1 support reads the status');
select is(pg_temp.sc('s_finance', 10, $q$select public.admin_launch_status()::text$q$), 'ERR:42501', 'B2 finance does not');
select is(pg_temp.sc('a_owner', 10, $q$select public.admin_launch_status()::text$q$), 'ERR:SM941', 'B3 a shop owner is not staff');
select is(pg_temp.sc('s_owner', 10, $q$select (public.admin_launch_status() ->> 'assistant_allowed_workspaces')$q$), '1', 'B4 the status counts the allow-listed workspaces');

-- C. the button
select is(pg_temp.sc('s_support', 10, $q$select public.admin_launch_set(true, 'LAUNCH', 'the day has come')::text$q$), 'ERR:42501', 'C1 support cannot press it');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_launch_set(true, 'launch', 'the day has come')::text$q$), 'ERR:SM901', 'C2 the typed word must be exactly LAUNCH');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_launch_set(true, 'CLOSE', 'the day has come')::text$q$), 'ERR:SM901', 'C3 CLOSE does not open');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_launch_set(true, 'LAUNCH', 'ab')::text$q$), 'ERR:SM946', 'C4 a reason of words is required');
select is((select open from signup.settings), false, 'C5 nothing changed on those refusals');
select is(pg_temp.sc('s_owner', 10, $q$select (public.admin_launch_set(true, 'LAUNCH', 'the day has come, the muhurtham') ->> 'assistant_open_to_all')$q$), 'true', 'C6 the owner opens it; the assistant opens to every workspace with it');
select is((select open from signup.settings), true, 'C7 sign-up is open');
select is((select public.launch_state() ->> 'open'), 'true', 'C8 the public read follows at once');
select ok((select (public.launch_state() ->> 'since')::timestamptz > now() - interval '1 minute'), 'C8b ... and says since when');
select is((select allowed_tenants from public.agent_definitions where agent_name = 'assistant'), null, 'C9 the assistant allow-list is off');
select is((select previous_allowed from signup.launch_state), array[tests.tid('a')], 'C10 the old list is kept');
select is((select count(*) from admin.audit where action = 'launch_open'), 1::bigint, 'C11 one audit row with who and when');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_launch_set(true, 'LAUNCH', 'again for the test')::text$q$), 'ERR:SM904', 'C12 opening it again changes nothing');
select is(pg_temp.sc('s_support', 10, $q$select (public.admin_launch_status() ->> 'opened_by')$q$), 'Gowtham R', 'C13 the status says who opened it');

-- D. closing
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_launch_set(false, 'LAUNCH', 'closing for the test')::text$q$), 'ERR:SM901', 'D1 closing needs the word CLOSE');
select is(pg_temp.sc('s_owner', 10, $q$select (public.admin_launch_set(false, 'CLOSE', 'closing for the test') ->> 'open')$q$), 'false', 'D2 the owner closes sign-ups');
select is((select public.launch_state()), '{"open": false}'::jsonb, 'D3 the public read follows');
select is((select allowed_tenants from public.agent_definitions where agent_name = 'assistant'), null, 'D4 the assistant stays open for the people who signed up (closing only closes sign-ups)');
select is((select count(*) from admin.audit where action = 'launch_close'), 1::bigint, 'D5 one audit row');

-- E. nothing for clients
select is(has_table_privilege('authenticated', 'signup.launch_state', 'select'), false, 'E1 no client reads the record');

select * from finish();
rollback;
