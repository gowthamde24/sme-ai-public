-- The assistant calls back, once, a person who hung up (migration 20261231998839): the Owner's switch, each condition alone, one call in 7 days, the proof on the row. The rule for every other call is unchanged.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.open_gate('a');
select app.operator_register_scheduler('Outsider@test.local');

create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin
  return tests.scalar_as(tests.uid(p_user), format(p_sql, tests.tid('a')));
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.keys(p text) returns jsonb language sql as $$ select jsonb_build_object('version', 1, 'phone', encode(extensions.digest(p, 'sha256'), 'hex')) $$;
create function pg_temp.phone(p text) returns text language sql as $$ select '+91987654321' || right(p, 1) $$;
create function pg_temp.take(p_call text, p_phone text default null, p_user text default 'outsider') returns text language sql as $$
  select pg_temp.q(p_user, format($q$select coalesce(x ->> 'why', x ->> 'taken') from public.return_call_take(%%L, %L, %L, %L, '{}') x$q$, tests.rid(p_call), coalesce(p_phone, pg_temp.phone(p_call)), pg_temp.keys(coalesce(p_phone, pg_temp.phone(p_call))))) $$;
create function pg_temp.fact(p_call text, p_key text, p_phone text default null) returns text language sql as $$
  select pg_temp.q('outsider', format($q$select coalesce(public.return_call_facts(%%L, %L, %L, %L, '{}') ->> %L, 'null')$q$, tests.rid(p_call), coalesce(p_phone, pg_temp.phone(p_call)), pg_temp.keys(coalesce(p_phone, pg_temp.phone(p_call))), p_key)) $$;
create function pg_temp.due() returns text language sql as $$
  select pg_temp.q('outsider', 'select count(*)::text from jsonb_array_elements(public.return_call_due(20)) x') $$;

insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, end_reason, answered_at, ended_at, duration_s)
select tests.rid('r' || n), tests.tid('a'), 'inbound', 'voicelink', true, 'inbound', 'te', true, 'completed', 'caller_hung_up', now() - interval '6 minutes', now() - interval '5 minutes', 5 from generate_series(0, 9) n;
insert into public.call_back_numbers (call_id, tenant_id, caller_phone, why, seconds, calls, created_at)
select tests.rid('r' || n), tests.tid('a'), '+91987654321' || n, 'hung_up', 5, 1, now() - interval '5 minutes' from generate_series(0, 8) n;

-- A. the Owner's own switch, off by default
select is(pg_temp.q('a_owner', $q$select public.return_call_setting_get(%L) ->> 'enabled'$q$), 'false', 'A1 off by default');
select is(pg_temp.take('r1'), 'setting_off', 'A2 off: nobody is taken');
select is(pg_temp.fact('r1', 'return_call_minutes'), 'null', 'A3 off: no proof for the gate');
select is((select count(*)::int from workspace.return_calls), 0, 'A4 and nothing is written');
select is(pg_temp.q('a_admin', 'select public.return_call_setting_set(%L, true)::text'), 'ERR:42501', 'A5 not an Admin');
select is(pg_temp.q('b_owner', 'select public.return_call_setting_set(%L, true)::text'), 'ERR:42501', 'A6 not another workspace');
select is(pg_temp.q('outsider', 'select public.return_call_setting_set(%L, true)::text'), 'ERR:42501', 'A7 not our own server');
select is(pg_temp.q('a_owner', $q$select public.return_call_setting_set(%L, true) ->> 'enabled'$q$), 'true', 'A8 the Owner');
select is(pg_temp.q('a_sales', 'select public.return_call_setting_get(%L)::text'), 'ERR:42501', 'A9 Sales does not read it');
select is(pg_temp.take('r1', null, 'a_owner'), 'ERR:42501', 'A10 only our server takes a person');
select is(pg_temp.q('a_owner', 'select count(*)::text from workspace.return_calls'), 'ERR:42501', 'A11 no client reads the hashes');

-- B. one person, once, with the proof on the row
select is(pg_temp.fact('r1', 'approved'), 'false', 'B1 nobody took them yet: not approved');
select is(pg_temp.take('r1'), 'true', 'B2 taken');
select is(pg_temp.take('r1'), 'taken_before', 'B3 never twice');
select is(pg_temp.fact('r1', 'approved') || pg_temp.fact('r1', 'can_contact') || pg_temp.fact('r1', 'weekly_calls') || pg_temp.fact('r1', 'proof'), 'truetrue0false', 'B4 the gate''s facts: allowed, and still no written request');
select is(pg_temp.fact('r1', 'return_call_minutes')::numeric between 5 and 6, true, 'B5 the minutes since they rang');
select is(pg_temp.fact('r1', 'platform_paused') <> 'null', true, 'B6 the workspace''s facts come from call_facts');
insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state) values (tests.rid('o1'), tests.tid('a'), 'outbound', 'voicelink', true, 'return_call', 'te', true, 'queued'), (tests.rid('o2'), tests.tid('a'), 'outbound', 'voicelink', true, 'sales_followup', 'te', true, 'queued'), (tests.rid('o3'), tests.tid('a'), 'outbound', 'voicelink', true, 'return_call', 'te', true, 'queued');
select is(pg_temp.q('outsider', format('select public.return_call_dialled(%%L, %L, %L)::text', tests.rid('r1'), tests.rid('o2'))), 'false', 'B7 no other kind of call carries this proof');
select is(pg_temp.q('outsider', format('select public.return_call_dialled(%%L, %L, %L)::text', tests.rid('r2'), tests.rid('o1'))), 'false', 'B8 nor for a person nobody took');
select is(pg_temp.q('outsider', format('select public.return_call_dialled(%%L, %L, %L)::text', tests.rid('r1'), tests.rid('o1'))), 'true', 'B9 the call names the incoming call');
select is((select returns_call_id from public.phone_calls where id = tests.rid('o1')), tests.rid('r1'), 'B10 on its row');
select is(pg_temp.q('outsider', format('select public.return_call_dialled(%%L, %L, %L)::text', tests.rid('r1'), tests.rid('o3'))), 'false', 'B11 one incoming call, one call back');

-- C. one call to one person in 7 days, never after a second hang-up
insert into public.call_back_numbers (call_id, tenant_id, caller_phone, why, seconds, calls, created_at) values (tests.rid('r9'), tests.tid('a'), '+919876543211', 'hung_up', 5, 1, now() - interval '5 minutes');
select is(pg_temp.take('r9', '+919876543211'), 'called_before', 'C1 the same person again within 7 days');
select is(pg_temp.fact('r9', 'return_call_minutes', '+919876543211') || pg_temp.fact('r9', 'weekly_calls', '+919876543211'), 'null1', 'C2 and the gate hears it');
delete from workspace.return_calls where call_id = tests.rid('r9');
update workspace.return_calls set created_at = now() - interval '7 days 1 minute' where call_id = tests.rid('r1');
select is(pg_temp.take('r9', '+919876543211'), 'true', 'C3 after 7 days');
update public.call_back_numbers set calls = 2 where call_id = tests.rid('r2');
select is(pg_temp.take('r2'), 'second_hang_up', 'C4 not after a second hang-up');

-- D. each other condition alone
update public.contacts set phone = '+919876543213', suppressed_at = now(), suppression_reason = 'opted_out' where id = (select id from public.contacts where tenant_id = tests.tid('a') and erased_at is null and suppressed_at is null order by id limit 1);
select is(pg_temp.take('r3'), 'stopped', 'D1 a person who said stop');
insert into workspace.ignored_numbers (tenant_id, phone_hmac, key_version, last3, request_id, result, seq_before, erased_contacts, stop_before, created_by)
values (tests.tid('a'), pg_temp.keys('+919876543214') ->> 'phone', 1, '214', gen_random_uuid(), '{}', 0, '{}', false, tests.uid('a_owner'));
select is(pg_temp.take('r4'), 'not_customer', 'D2 "Not a customer"');
insert into public.call_hand_over_settings (tenant_id, phone) values (tests.tid('a'), '+919876543215') on conflict (tenant_id) do update set phone = excluded.phone;
select is(pg_temp.take('r5'), 'staff', 'D3 the business''s own phone');
update public.phone_calls set handled_at = now(), handled_by = tests.uid('a_owner') where id = tests.rid('r6');
select is(pg_temp.take('r6'), 'not_waiting', 'D4 somebody called them already');
select is(pg_temp.q('outsider', $q$select public.phone_hung_up_served(%L, '+919876543217') ->> 'closed'$q$), '1', 'D5 they rang again and were helped');
select is(pg_temp.take('r7'), 'not_waiting', 'D6 so they are not called');
select is(pg_temp.take('r8', '+919876543999'), 'not_waiting', 'D7 only the number that rang');
select is(pg_temp.take('r8'), 'true', 'D8 (the same person is otherwise free to be called)');
select is(pg_temp.q('a_owner', $q$select public.return_call_setting_set(%L, false) ->> 'enabled'$q$), 'false', 'D9 the Owner turns it off');
select is(pg_temp.fact('r8', 'approved') || pg_temp.fact('r8', 'return_call_minutes'), 'falsenull', 'D10 which stops also a person already taken');
select is(pg_temp.q('a_owner', $q$select public.return_call_setting_set(%L, true) ->> 'enabled'$q$), 'true', 'D11 on again');

-- E. let go only when nothing was decided
select is(pg_temp.q('outsider', format('select public.return_call_end(%%L, %L, null)::text', tests.rid('r8'))), '', 'E1 let go');
select is(pg_temp.take('r8'), 'true', 'E2 may be taken again');
select is(pg_temp.q('outsider', format('select public.return_call_end(%%L, %L, %L)::text', tests.rid('r8'), 'outside_window')), '', 'E3 refused');
select is(pg_temp.take('r8'), 'taken_before', 'E4 is final');
select is(pg_temp.fact('r8', 'approved'), 'false', 'E5 and no longer approved');

-- F. who is offered: 3 minutes to 2 hours, in the calling hours, not while staff paused real calls
delete from workspace.return_calls;
delete from public.call_back_numbers where call_id <> tests.rid('r0');
update ops.outbound_controls set paused = false;
select is(extract(hour from now() at time zone 'Asia/Kolkata') between 10 and 20 or pg_temp.due() = '0', true, 'F0 at the real time of this run: nobody is offered at night');
-- the same function with a clock we set (rolled back with the test): only the two readings of the time are replaced
create function pg_temp.at(p_time text, p_open boolean) returns void language plpgsql as $$
declare v text := pg_get_functiondef('public.return_call_due(integer)'::regprocedure);
begin
  v := regexp_replace(v, 'v_local +timestamp := [^;]+;', format('v_local timestamp := timestamp %L;', '2026-12-25 ' || p_time));
  v := regexp_replace(v, 'app\.outreach_in_hours\(n\.tenant_id, now\(\)\)|/\*open\*/ (true|false)', '/*open*/ ' || p_open::text);
  execute v;
end $$;
select pg_temp.at('09:59', true);
select is(pg_temp.due(), '0', 'F1a not at 9:59');
select pg_temp.at('21:00', true);
select is(pg_temp.due(), '0', 'F1b not at 21:00');
select pg_temp.at('12:00', false);
select is(pg_temp.due(), '0', 'F1c not outside the business''s own hours');
select pg_temp.at('12:00', true);
select is(pg_temp.due(), '1', 'F1 at noon that person is offered');
update public.call_back_numbers set created_at = now() - interval '1 minute';
select is(pg_temp.due(), '0', 'F2 not in the first minutes: they may ring again');
update public.call_back_numbers set created_at = now() - interval '121 minutes';
select is(pg_temp.due(), '0', 'F3 not after two hours');
update public.call_back_numbers set created_at = now() - interval '5 minutes';
select is(pg_temp.due(), '1', 'F3b (offered again)');
update workspace.return_call_settings set enabled = false;
select is(pg_temp.due(), '0', 'F3c not for a business that did not turn it on');
update workspace.return_call_settings set enabled = true;
update ops.outbound_controls set paused = true, paused_reason = 'a test', paused_at = now();
select is(pg_temp.due(), '0', 'F4 not while staff paused outgoing calls');
select is(pg_temp.fact('r0', 'platform_paused'), 'true', 'F5 and the gate reads the pause');

-- G. a phone call is still no written request for any other call, and the hashes go
select is((select count(*)::int from pg_proc p where p.oid in ('app.call_back_proof(uuid,uuid,integer)'::regprocedure, 'public.call_facts(uuid,uuid,text)'::regprocedure, 'public.call_approved(uuid,text,uuid,text)'::regprocedure) and p.prosrc like '%return_call%'), 0, 'G1 the rule of every other call knows nothing of this kind');
select is(pg_temp.q('outsider', format($q$select public.call_approved(%%L, 'return_call', %L, '+919876543210')::text$q$, tests.rid('r0'))), 'false', 'G2 nor does the approval');
insert into workspace.return_calls (call_id, tenant_id, phone_hmac, created_at) values (tests.rid('r1'), tests.tid('a'), repeat('a', 64), now() - interval '9 days'), (tests.rid('r2'), tests.tid('a'), repeat('b', 64), now() - interval '7 days');
select lives_ok($q$select tests.scalar_as(tests.uid('outsider'), 'select public.scheduler_purge_caller_numbers()::text')$q$, 'G3 the hourly job');
select is((select count(*)::int from workspace.return_calls), 1, 'G4 deletes a hash after 8 days');

select * from finish();
rollback;
