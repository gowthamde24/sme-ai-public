-- The sign-up ticket (migration 20261231998160): only the scheduler issues one; the hook lets an e-mail sign-up through only with a valid, unused, unexpired ticket for THAT address, once; Google is not asked.
begin;
select no_plan();
select tests.seed_two_tenants();
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@tk.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['k_sched']) n;
select app.operator_register_scheduler('k_sched@tk.test');
delete from signup.signup_tickets;

create function pg_temp.as_user(p_user text, p_sql text) returns text language plpgsql as $$
declare v text;
begin
  perform set_config('request.jwt.claims', json_build_object('sub', tests.uid(p_user), 'role', 'authenticated', 'aal', 'aal2', 'session_id', 'sess-' || p_user || '-0001')::text, true);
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
create function pg_temp.event(p_email text, p_ticket text, p_provider text default 'email') returns jsonb language sql as
$$ select jsonb_build_object('user', jsonb_build_object('email', p_email, 'app_metadata', jsonb_build_object('provider', p_provider), 'user_metadata', case when p_ticket is null then '{}'::jsonb else jsonb_build_object('signup_ticket', p_ticket) end)) $$;
create function pg_temp.msg(p jsonb) returns text language sql as $$ select coalesce(p -> 'error' ->> 'message', 'OK') $$;

select is(pg_temp.as_user('a_owner', $q$select public.signup_ticket_issue('x@y.co')::text$q$), 'ERR:42501', 'A1: a shop owner cannot issue a ticket');
select is(has_function_privilege('anon', 'public.signup_ticket_issue(text)', 'execute'), false, 'A2: nor can anon');
select is(has_function_privilege('authenticated', 'public.hook_before_user_created(jsonb)', 'execute'), false, 'A3: the hook is not callable by a signed-in client');
select is(has_function_privilege('supabase_auth_admin', 'public.hook_before_user_created(jsonb)', 'execute'), true, 'A4: Supabase auth can call the hook');
select is(has_table_privilege('authenticated', 'signup.signup_tickets', 'select'), false, 'A5: the ticket table is closed to every client');
select is(pg_temp.as_user('k_sched', $q$select public.signup_ticket_issue('not an address')::text$q$), 'ERR:22023', 'B1: a bad address is refused');

create temp table t as select (tests.scalar_as(tests.uid('k_sched'), $q$select public.signup_ticket_issue(' Asha@Example.com ')::text$q$))::jsonb as j;
select is(length(((select j from t) ->> 'ticket')), 64, 'B2: the scheduler gets a 64-character ticket');
select is((select count(*) from signup.signup_tickets where ticket_hash = ((select j ->> 'ticket' from t))), 0::bigint, 'B3: the ticket itself is not stored (only its hash)');
select is((select count(*) from signup.signup_tickets), 1::bigint, 'B4: one row');

select is(pg_temp.msg(public.hook_before_user_created(pg_temp.event('asha@example.com', null))), 'signup_ticket_required', 'C1: no ticket: refused');
select is(pg_temp.msg(public.hook_before_user_created(pg_temp.event('asha@example.com', 'nonsense'))), 'signup_ticket_invalid', 'C2: an unknown ticket: refused');
select is(pg_temp.msg(public.hook_before_user_created(pg_temp.event('other@example.com', (select j ->> 'ticket' from t)))), 'signup_ticket_invalid', 'C3: a ticket for another address: refused');
select is(pg_temp.msg(public.hook_before_user_created(pg_temp.event('ASHA@example.com', (select j ->> 'ticket' from t), 'google'))), 'OK', 'C4: Google is not asked for a ticket');
select is((select used_at is null from signup.signup_tickets), true, 'C5: nothing was used up by the refusals');
select is(pg_temp.msg(public.hook_before_user_created(pg_temp.event('ASHA@example.com', (select j ->> 'ticket' from t)))), 'OK', 'C6: the right ticket for the right address (any case): let through');
select is((select used_at is not null from signup.signup_tickets), true, 'C7: and it is used');
select is(pg_temp.msg(public.hook_before_user_created(pg_temp.event('asha@example.com', (select j ->> 'ticket' from t)))), 'signup_ticket_invalid', 'C8: a replay of the same ticket is refused');
select is(public.hook_before_user_created(pg_temp.event('asha@example.com', (select j ->> 'ticket' from t))) -> 'error' ->> 'http_code', '400', 'C9: the refusal is an HTTP 400');

-- expiry and replacement
create temp table t2 as select (tests.scalar_as(tests.uid('k_sched'), $q$select public.signup_ticket_issue('late@example.com')::text$q$))::jsonb as j;
update signup.signup_tickets set expires_at = now() - interval '1 minute' where email_hash = encode(sha256(convert_to('late@example.com', 'utf8')), 'hex');
select is(pg_temp.msg(public.hook_before_user_created(pg_temp.event('late@example.com', (select j ->> 'ticket' from t2)))), 'signup_ticket_expired', 'D1: an expired ticket is refused as expired');
create temp table t3 as select (tests.scalar_as(tests.uid('k_sched'), $q$select public.signup_ticket_issue('twice@example.com')::text$q$))::jsonb as j;
create temp table t4 as select (tests.scalar_as(tests.uid('k_sched'), $q$select public.signup_ticket_issue('twice@example.com')::text$q$))::jsonb as j;
select is(pg_temp.msg(public.hook_before_user_created(pg_temp.event('twice@example.com', (select j ->> 'ticket' from t3)))), 'signup_ticket_invalid', 'D2: a new ticket replaces the old one for the same address');
select is(pg_temp.msg(public.hook_before_user_created(pg_temp.event('twice@example.com', (select j ->> 'ticket' from t4)))), 'OK', 'D3: the newest one works');

select * from finish();
rollback;
