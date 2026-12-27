-- "Did they ask not to be called?" (migration 20261231998861): no automatic call until the team has marked the call as done, no entry on the do-not-call list, messages untouched. Made-up people and numbers only.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.open_gate('a');
select app.operator_register_scheduler('Outsider@test.local');
create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.may(p_phone text default '+919876543210', p_who text default 'outsider') returns text language sql as $$
  select pg_temp.q(p_who, format($q$select public.call_facts(%L, %L, %L) ->> 'can_contact'$q$, tests.tid('a'), tests.rid('a_lead'), p_phone)) $$;
create function pg_temp.key(p text) returns text language sql as $$ select encode(extensions.digest(p, 'sha256'), 'hex') $$;
create function pg_temp.call(p_id text, p_direction text, p_captured jsonb, p_contact text default null, p_simulated boolean default false) returns void language sql as $$
  insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, simulated, purpose, language, ai_disclosed, state, end_reason, captured, contact_id, answered_at, ended_at)
  values (tests.rid(p_id), tests.tid('a'), p_direction, 'voicelink', not p_simulated, p_simulated, case p_direction when 'inbound' then 'inbound' else 'sales_followup' end, 'te', true, 'completed', 'goodbye', p_captured,
          case when p_contact is not null then tests.rid(p_contact) end, now() - interval '6 minutes', now() - interval '5 minutes') $$;
create function pg_temp.today(p_call text) returns text language sql as $$
  select pg_temp.q('a_owner', format('select coalesce(string_agg(x ->> ''kind'', '','' order by x ->> ''kind''), ''-'') from jsonb_array_elements(public.today_summary(%L) -> ''needs_you'') x where x ->> ''id'' = %L', tests.tid('a'), tests.rid(p_call))) $$;
create function pg_temp.done(p_call text) returns void language sql as $$ select pg_temp.q('a_sales', format('select public.phone_call_handled(%L, %L)::text', tests.tid('a'), tests.rid(p_call))) $$;
update public.contacts set phone = '+91 98765 43210', phone_consent = 'granted' where id = tests.rid('a_contact');
select is(pg_temp.may(), 'true', 'setup: this person may be called');

-- A. an incoming call of a number that is kept for the call back; with a visit too
select pg_temp.call('c1', 'inbound', '{"do_not_call": "check", "follow_up": "question", "visit_at": "2026-12-28T18:00:00+05:30"}');
select is(pg_temp.may(), 'true', 'A1 (its number is not kept: nobody can say whose it is)');
insert into public.call_back_numbers (call_id, tenant_id, caller_phone) values (tests.rid('c1'), tests.tid('a'), '+919876543210');
select is(pg_temp.may(), 'false', 'A2 no automatic call while the team has not looked');
select is(pg_temp.q('outsider', format('select public.suppression_exit_check(%L, ''+919876543210'', %L)::text', tests.tid('a'), jsonb_build_array(pg_temp.key('x')))), 'false', 'A3 not on the do-not-call list: WhatsApp messages still go');
select is((select phone_consent::text || coalesce(suppressed_at::text, '') from public.contacts where id = tests.rid('a_contact')), 'granted', 'A4 and nothing is written about the person');
select is(pg_temp.today('c1'), 'visit_requested', 'A5 on Today, by its visit');
select is(pg_temp.q('a_owner', format('select app.refusal_to_check(%L, ''+919876543210'')::text', tests.tid('a'))), 'ERR:42501', 'A6 asked by our own functions only');
select ok(not app.refusal_to_check(tests.tid('b'), '+919876543210') and not app.refusal_to_check(tests.tid('a'), null) and not app.refusal_to_check(tests.tid('a'), '+919876543211'), 'A7 another shop, no number, another number');
select pg_temp.done('c1');
select is(pg_temp.may(), 'true', 'A8 marked as done: calls may go again');

-- B. an outgoing call: by the person, and on Today by the word written before it ended
select pg_temp.call('c2', 'outbound', '{"do_not_call": "check", "follow_up": "question"}', 'a_contact');
select is(pg_temp.may(), 'false', 'B1 held back');
insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, contact_id, answered_at)
  values (tests.rid('c3'), tests.tid('a'), 'outbound', 'voicelink', true, 'sales_followup', 'te', true, 'in_progress', tests.rid('a_contact'), now());
select is(pg_temp.q('outsider', format('select public.phone_follow_up_record(%L, %L, ''question'') ->> ''recorded''', tests.tid('a'), tests.rid('c3'))), 'true', 'B2 written while the call is open');
update public.phone_calls set state = 'completed', end_reason = 'goodbye', ended_at = now(), captured = '{"do_not_call": "check", "follow_up": "question"}' where id = tests.rid('c3');
select is(pg_temp.today('c3'), 'follow_up_owed', 'B3 the team sees it');
select pg_temp.done('c2'), pg_temp.done('c3');
select is(pg_temp.may(), 'true', 'B4 done');

-- C. what does not hold a call back
select pg_temp.call('c4', 'inbound', '{"follow_up": "question"}', 'a_contact'), pg_temp.call('c5', 'inbound', '{"do_not_call": "check"}', 'a_contact', true);
select is(pg_temp.may(), 'true', 'C1 an ordinary to-do; a rehearsal');

-- D. the one call back after a hang-up
select pg_temp.q('a_owner', format('select public.return_call_setting_set(%L, true)::text', tests.tid('a')));
insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, end_reason, answered_at, ended_at)
select tests.rid(id), tests.tid('a'), 'inbound', 'voicelink', true, 'inbound', 'te', true, 'completed', 'caller_hung_up', now() - interval '6 minutes', now() - interval '5 minutes' from unnest(array['h1', 'h2']) id;
insert into public.call_back_numbers (call_id, tenant_id, caller_phone, why, seconds, calls, created_at) values (tests.rid('h1'), tests.tid('a'), '+919000000001', 'hung_up', 5, 1, now() - interval '5 minutes'),
  (tests.rid('h2'), tests.tid('a'), '+919000000002', 'hung_up', 5, 1, now() - interval '5 minutes');
select pg_temp.call('c6', 'inbound', '{"do_not_call": "check", "follow_up": "question"}');
insert into public.call_back_numbers (call_id, tenant_id, caller_phone) values (tests.rid('c6'), tests.tid('a'), '+919000000001');
create function pg_temp.take(p_call text, p_phone text) returns text language sql as $$
  select pg_temp.q('outsider', format($q$select coalesce(x ->> 'why', x ->> 'taken') from public.return_call_take(%L, %L, %L, %L, '{}') x$q$, tests.tid('a'), tests.rid(p_call), p_phone, jsonb_build_object('version', 1, 'phone', pg_temp.key(p_phone)))) $$;
select is(pg_temp.take('h1', '+919000000001') || ' ' || pg_temp.take('h2', '+919000000002'), 'stopped true', 'D1 not this person; somebody else as before');
select * from finish();
rollback;
