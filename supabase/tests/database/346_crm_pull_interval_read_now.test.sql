-- Lead pull interval and Read now (migration 20261231997860): who picks the interval, Fast only when the operator allowed it, how often a connection is due (5/15/60 after a good read, 15 after a failed one, at once after Read now),
-- Read now (Owner or Admin, no second factor, one a minute, only when pulling is on), and a rate-limited Fast connection going back to 5. Real functions, rolled back.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.open_gate('a');
select app.operator_register_scheduler('Outsider@test.local');
insert into public.crm_connections (id, tenant_id, type, events, created_by) values ('00000000-0000-4000-8000-0000000000a1', tests.tid('a'), 'zoho_crm', array['lead.created'], tests.uid('a_owner')),
  ('00000000-0000-4000-8000-0000000000b1', tests.tid('b'), 'zoho_crm', array['lead.created'], tests.uid('b_owner'));
create function pg_temp.q(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.w(p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid('outsider'), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.set(p_user text, p_on boolean, p_every integer default null, p_aal text default 'aal2', p_tenant text default 'a') returns text language sql as $$
  select pg_temp.q(p_user, format($q$select public.crm_pull_set(%L, 'zoho_crm', %L, 0, %L)::text$q$, tests.tid(p_tenant), p_on, p_every), p_aal)
$$;
create function pg_temp.now_(p_user text, p_type text default 'zoho_crm', p_tenant text default 'a') returns text language sql as $$
  select pg_temp.q(p_user, format($q$select public.crm_pull_read_now(%L, %L)::text$q$, tests.tid(p_tenant), p_type), 'aal1')
$$;
create function pg_temp.js(p_json text, p_path text) returns text language sql as $$ select (p_json::jsonb) #>> string_to_array(p_path, '.') $$;
-- counts only THIS test's workspace: a staging database also holds real connections that are due (the first version counted them all)
create function pg_temp.due() returns text language sql as $$ select pg_temp.w(format($q$select count(*)::text from jsonb_array_elements(public.scheduler_crm_pull_due(50)) e where e ->> 'tenant_id' = %L$q$, tests.tid('a'))) $$;

-- A. the catalog
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname in ('crm_pull_set', 'crm_pull_read_now') and p.prosecdef
  and p.proconfig @> array['search_path=""'] and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 2::bigint, 'A1 the two shop functions: security definer, search path locked, not for anon');
select is((select not has_function_privilege('authenticated', 'app.operator_crm_pull_fast_set(uuid, text, boolean)'::regprocedure, 'execute')), true, 'A2 the operator function is not for a signed-in person');
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'crm_pull_set'), 1::bigint, 'A3 one crm_pull_set only (the four-argument one is gone)');

-- B. the interval
select is(pg_temp.js(pg_temp.set('a_owner', true), 'pull.every_min'), '5', 'B1 the default is every 5 minutes');
select is(pg_temp.js(pg_temp.set('a_owner', true, 15), 'pull.every_min'), '15', 'B2 an Owner picks 15');
select is(pg_temp.js(pg_temp.set('a_admin', true, 60), 'pull.every_min'), '60', 'B3 an Admin picks 60');
select is(pg_temp.js(pg_temp.set('a_owner', true), 'pull.every_min'), '60', 'B4 no interval given: the choice is kept');
select is(pg_temp.set('a_owner', true, 7), 'ERR:22023', 'B5 7 minutes is not a choice');
select is(pg_temp.set('a_owner', true, 1), 'ERR:55000', 'B6 1 minute is refused while the operator has not allowed it');
select is(pg_temp.set('a_sales', true, 15), 'ERR:42501', 'B7 Sales may not');
select is(pg_temp.set('a_owner', true, 15, 'aal1') like 'ERR:%', true, 'B8 without a fresh second factor: refused');
select is(pg_temp.set('b_owner', true, 15, 'aal2', 'a'), 'ERR:42501', 'B9 another workspace may not');
select is(pg_temp.js(pg_temp.set('a_owner', true, 5), 'pull.fast_allowed'), 'false', 'B10 the card says Fast is not allowed');

-- C. Fast, by the operator
select app.operator_crm_pull_fast_set(tests.tid('a'), 'zoho_crm', true);
select is(pg_temp.js(pg_temp.set('a_owner', true, 1), 'pull.every_min'), '1', 'C1 after the operator allowed it, 1 minute is accepted');
select is(pg_temp.js(pg_temp.set('a_owner', true, 1), 'pull.fast_allowed'), 'true', 'C2 and the card says Fast is allowed');
select is((select pull_every_min from public.crm_connections where tenant_id = tests.tid('b')), 5, 'C3 another workspace is untouched');

-- D. who is due (the connection is on, the cursor set by the switch-on)
update public.crm_connections set pull_every_min = 5, pull_last_at = null, pull_last_error = null where id = '00000000-0000-4000-8000-0000000000a1';
select is(pg_temp.due(), '1', 'D1 never read: due');
update public.crm_connections set pull_last_at = now() - interval '4 minutes' where id = '00000000-0000-4000-8000-0000000000a1';
select is(pg_temp.due(), '0', 'D2 every 5, read 4 minutes ago: not due');
update public.crm_connections set pull_last_at = now() - interval '6 minutes' where id = '00000000-0000-4000-8000-0000000000a1';
select is(pg_temp.due(), '1', 'D3 every 5, read 6 minutes ago: due');
update public.crm_connections set pull_every_min = 15 where id = '00000000-0000-4000-8000-0000000000a1';
select is(pg_temp.due(), '0', 'D4 every 15, read 6 minutes ago: not due');
update public.crm_connections set pull_every_min = 60, pull_last_at = now() - interval '50 minutes' where id = '00000000-0000-4000-8000-0000000000a1';
select is(pg_temp.due(), '0', 'D5 every 60, read 50 minutes ago: not due');
update public.crm_connections set pull_every_min = 1, pull_last_at = now() - interval '90 seconds' where id = '00000000-0000-4000-8000-0000000000a1';
select is(pg_temp.due(), '1', 'D6 every 1, read 90 seconds ago: due');
update public.crm_connections set pull_every_min = 1, pull_last_at = now() - interval '10 minutes', pull_last_error = 'timeout' where id = '00000000-0000-4000-8000-0000000000a1';
select is(pg_temp.due(), '0', 'D7 after a failed read the wait is 15 minutes whatever the interval');
update public.crm_connections set pull_last_at = now() - interval '16 minutes' where id = '00000000-0000-4000-8000-0000000000a1';
select is(pg_temp.due(), '1', 'D8 and 16 minutes later it is due again');

-- E. Read now
update public.crm_connections set pull_every_min = 60, pull_last_at = now() - interval '2 minutes', pull_last_error = null, pull_read_now_at = null where id = '00000000-0000-4000-8000-0000000000a1';
select is(pg_temp.due(), '0', 'E1 every 60, read 2 minutes ago: not due');
select is(pg_temp.js(pg_temp.now_('a_owner'), 'pull.read_now_at') is not null, true, 'E2 an Owner presses Read now (no second factor needed)');
select is(pg_temp.due(), '1', 'E3 and it is due at the next tick');
select is(pg_temp.now_('a_owner'), 'ERR:54000', 'E4 a second press within a minute: wait');
select is(pg_temp.now_('a_sales'), 'ERR:42501', 'E5 Sales may not');
select is(pg_temp.now_('b_owner', 'zoho_crm', 'a'), 'ERR:42501', 'E6 another workspace may not');
select is(pg_temp.now_('a_owner', 'hubspot'), null, 'E7 no connection of that type: nothing (null)');
update public.crm_connections set pull_on = false where id = '00000000-0000-4000-8000-0000000000a1';
update public.crm_connections set pull_read_now_at = null where id = '00000000-0000-4000-8000-0000000000a1';
select is(pg_temp.now_('a_owner'), 'ERR:55000', 'E8 pulling is off: refused');
update public.crm_connections set pull_on = true, pull_last_at = now() - interval '1 minute' where id = '00000000-0000-4000-8000-0000000000a1';
select pg_temp.now_('a_admin');
select is(pg_temp.due(), '1', 'E9 an Admin may too; read after the last read: due');
update public.crm_connections set pull_last_at = now() + interval '1 second' where id = '00000000-0000-4000-8000-0000000000a1';
select is(pg_temp.due(), '0', 'E10 once a read has happened after the press, it is not due again');

-- F. a Fast connection that the CRM rate-limited goes back to 5; other words change nothing
update public.crm_connections set pull_every_min = 1, pull_last_at = now() - interval '10 minutes', pull_last_error = null where id = '00000000-0000-4000-8000-0000000000a1';
select pg_temp.w($q$select public.scheduler_crm_pull_failed('00000000-0000-4000-8000-0000000000a1', 'timeout')::text$q$);
select is((select pull_every_min from public.crm_connections where id = '00000000-0000-4000-8000-0000000000a1'), 1, 'F1 a timeout keeps Fast');
select pg_temp.w($q$select public.scheduler_crm_pull_failed('00000000-0000-4000-8000-0000000000a1', 'rate_limited')::text$q$);
select is((select pull_every_min from public.crm_connections where id = '00000000-0000-4000-8000-0000000000a1'), 5, 'F2 rate_limited puts it back to every 5 minutes');
select is((select pull_last_error from public.crm_connections where id = '00000000-0000-4000-8000-0000000000a1'), 'rate_limited', 'F3 and the card shows the word');

-- G. the operator takes Fast away
update public.crm_connections set pull_every_min = 1 where id = '00000000-0000-4000-8000-0000000000a1';
select app.operator_crm_pull_fast_set(tests.tid('a'), 'zoho_crm', false);
select is((select pull_fast_ok::text || ',' || pull_every_min::text from public.crm_connections where id = '00000000-0000-4000-8000-0000000000a1'), 'false,5', 'G1 taking it away puts the interval back to 5');
select is(pg_temp.q('a_owner', format($q$select app.operator_crm_pull_fast_set(%L, 'zoho_crm', true)::text$q$, tests.tid('a'))) like 'ERR:%', true, 'G2 a signed-in person cannot call the operator function');
-- H. an interval change on a connection that is already on does not move the start or the cursor (no lead is skipped)
update public.crm_connections set pull_on = true, pull_since = now() - interval '2 hours', pull_cursor = now() - interval '30 minutes', pull_last_at = now() - interval '3 minutes', pull_last_error = null, pull_every_min = 5 where id = '00000000-0000-4000-8000-0000000000a1';
select is(pg_temp.js(pg_temp.set('a_owner', true, 15), 'pull.every_min'), '15', 'H1 an interval change on a connection that is on: the interval changes');
select is((select pull_since = now() - interval '2 hours' and pull_cursor = now() - interval '30 minutes' and pull_last_at = now() - interval '3 minutes' from public.crm_connections where id = '00000000-0000-4000-8000-0000000000a1'), true, 'H2 and the start, the cursor and the last read are untouched');
update public.crm_connections set pull_last_error = 'timeout' where id = '00000000-0000-4000-8000-0000000000a1';
select pg_temp.set('a_owner', true);
select is((select pull_last_error from public.crm_connections where id = '00000000-0000-4000-8000-0000000000a1'), 'timeout', 'H3 pressing the switch again while on keeps the last error and the cursor');
-- I. off then on starts again, as before
select pg_temp.set('a_owner', false);
select is((select pull_on from public.crm_connections where id = '00000000-0000-4000-8000-0000000000a1'), false, 'I1 switched off');
select pg_temp.set('a_owner', true);
select is((select pull_cursor is null and pull_last_at is null and pull_last_error is null and pull_since = now() from public.crm_connections where id = '00000000-0000-4000-8000-0000000000a1'), true, 'I2 off then on: the start is now and the cursor is cleared');
-- J. on again with a back-days window while it is on: starts again from there
update public.crm_connections set pull_cursor = now() - interval '5 minutes', pull_last_at = now() - interval '2 minutes' where id = '00000000-0000-4000-8000-0000000000a1';
select is(pg_temp.q('a_owner', format($q$select public.crm_pull_set(%L, 'zoho_crm', true, 30)::text$q$, tests.tid('a'))) like 'ERR:%', false, 'J1 on with 30 days back while on is accepted');
select is((select pull_cursor is null and pull_last_at is null and pull_since = now() - interval '30 days' from public.crm_connections where id = '00000000-0000-4000-8000-0000000000a1'), true, 'J2 and it starts again from 30 days back');
select * from finish();
rollback;
