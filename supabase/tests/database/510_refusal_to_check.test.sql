-- "Did they ask not to be called?" (migration 20261231998861): no automatic call until the Owner or an Admin has answered, "Done" does not answer it, nobody from before is held back, messages untouched. Made-up people and numbers only.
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
-- a call as the phone server ends it: `p_line` is what it hands over (null: no question)
create function pg_temp.call(p_id text, p_direction text, p_line text, p_more jsonb default '{}', p_contact text default null, p_simulated boolean default false, p_phone text default null, p_returns text default null) returns text language plpgsql as $$
declare v text;
begin
  insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, simulated, purpose, language, ai_disclosed, state, contact_id, answered_at, returns_call_id)
  values (tests.rid(p_id), tests.tid('a'), p_direction, 'voicelink', not p_simulated, p_simulated, case p_direction when 'inbound' then 'inbound' else 'sales_followup' end, 'te', true, 'in_progress',
          case when p_contact is not null then tests.rid(p_contact) end, now() - interval '6 minutes', case when p_returns is not null then tests.rid(p_returns) end);
  v := pg_temp.q('outsider', format('select public.phone_call_finish(%L, %L, ''completed'', ''goodbye'', null, null, null, %L::jsonb) ->> ''state''', tests.tid('a'), tests.rid(p_id),
                                    p_more || case when p_line is null then '{}'::jsonb else jsonb_build_object('refusal_to_check', p_line) end));
  if p_phone is not null then
    insert into public.call_back_numbers (call_id, tenant_id, caller_phone) values (tests.rid(p_id), tests.tid('a'), p_phone);
  end if;
  return v;
end $$;
create function pg_temp.today(p_call text, p_who text default 'a_owner') returns text language sql as $$
  select pg_temp.q(p_who, format('select coalesce(string_agg(x ->> ''kind'', '','' order by x ->> ''kind''), ''-'') from jsonb_array_elements(public.today_summary(%L) -> ''needs_you'') x where x ->> ''id'' = %L', tests.tid('a'), tests.rid(p_call))) $$;
create function pg_temp.done(p_call text) returns text language sql as $$ select left(pg_temp.q('a_sales', format('select public.phone_call_handled(%L, %L)::text', tests.tid('a'), tests.rid(p_call))), 3) $$;
create function pg_temp.answer(p_call text, p_answer text, p_who text default 'a_owner', p_phone text default null, p_tenant text default 'a') returns text language sql as $$
  select pg_temp.q(p_who, format('select (x ->> ''answer'') || '' '' || coalesce(x ->> ''on_do_not_call'', ''-'') || '' '' || (x ->> ''replayed'') from public.call_refusal_answer(%L, %L, %L, %L) x', tests.tid(p_tenant), tests.rid(p_call), p_answer,
                                 case when p_phone is not null then jsonb_build_array(jsonb_build_object('number', p_phone, 'keys', jsonb_build_object('version', 1, 'phone', pg_temp.key(p_phone)))) end)) $$;
create function pg_temp.state(p_call text, p_who text default 'a_owner') returns text language sql as $$
  select pg_temp.q(p_who, format('select coalesce((x ->> ''state'') || '' '' || coalesce(x ->> ''line'', ''-'') || '' '' || (x ->> ''holds_calls''), ''none'') from public.call_refusal_state(%L, %L) x', tests.tid('a'), tests.rid(p_call))) $$;
create function pg_temp.now_word(p_call text) returns text language sql as $$ select pg_temp.q('a_owner', format('select public.call_refusal_state(%L, %L) ->> ''calls_now''', tests.tid('a'), tests.rid(p_call))) $$;
create function pg_temp.number(p_call text) returns text language sql as $$ select coalesce((select coalesce(caller_phone, 'cleared') from public.call_back_numbers where call_id = tests.rid(p_call)), 'none') $$;
create function pg_temp.older(p_call text, p_days integer) returns void language plpgsql as $$
begin
  set local session_replication_role = replica;
  update public.phone_calls set created_at = now() - make_interval(days => p_days), ended_at = now() - make_interval(days => p_days) where id = tests.rid(p_call);
  update public.call_back_numbers set created_at = now() - make_interval(days => p_days) where call_id = tests.rid(p_call);
  set local session_replication_role = origin;
end $$;
update public.contacts set phone = '+91 98765 43210', phone_consent = 'granted' where id = tests.rid('a_contact');
select is(pg_temp.may(), 'true', 'setup: this person may be called');

-- A. an unsaved caller's incoming call with a visit
select is(pg_temp.call('c1', 'inbound', '12', '{"visit_at": "2026-12-28T18:00:00+05:30", "name": "Asha"}', p_phone => '+919876543210'), 'completed', 'A1 the call ends');
select is((select captured::text from public.phone_calls where id = tests.rid('c1')), '{"name": "Asha", "visit_at": "2026-12-28T18:00:00+05:30"}', 'A2 the question is no fact of the call');
select is(pg_temp.state('c1') || ' / ' || pg_temp.state('c1', 'a_sales'), 'open 12 true / open 12 true', 'A3 the call''s page');
select is(pg_temp.may(), 'false', 'A4 no automatic call');
select is(pg_temp.q('outsider', format('select public.suppression_exit_check(%L, ''+919876543210'', %L)::text', tests.tid('a'), jsonb_build_array(pg_temp.key('x')))), 'false', 'A5 not on the do-not-call list: WhatsApp messages still go');
select is(pg_temp.today('c1') || ' / ' || pg_temp.today('c1', 'a_sales'), 'refusal_to_check,visit_requested / visit_requested', 'A6 an item of its own beside the visit; Sales, who cannot read the call, has only the visit');
select is(pg_temp.done('c1') || ' ' || pg_temp.today('c1') || ' ' || pg_temp.may() || ' ' || pg_temp.number('c1'), '{"c refusal_to_check false +919876543210', 'A7 Done on the visit''s card ends the visit''s item only');
select is(pg_temp.q('a_owner', format('select app.refusal_to_check(%L, ''+919876543210'')::text', tests.tid('a'))), 'ERR:42501', 'A8 asked by our own functions only');
select ok(not app.refusal_to_check(tests.tid('b'), '+919876543210') and not app.refusal_to_check(tests.tid('a'), null) and not app.refusal_to_check(tests.tid('a'), '+919876543211'), 'A9 another shop, no number, another number');

-- B. who may answer, and what
select is(pg_temp.answer('c1', 'fine', 'a_sales') || ' ' || pg_temp.answer('c1', 'fine', 'a_viewer') || ' ' || pg_temp.answer('c1', 'fine', 'b_owner') || ' ' || pg_temp.answer('c1', 'fine', 'b_owner', p_tenant => 'b') || ' ' || pg_temp.answer('c1', 'open'),
          'ERR:42501 ERR:42501 ERR:42501 ERR:23503 ERR:22023', 'B1 not Sales, a Viewer, another shop; not another word');
select is(pg_temp.may(), 'false', 'B2 nothing has changed');
select is(pg_temp.answer('c1', 'fine') || ', ' || pg_temp.answer('c1', 'fine'), 'fine false false, fine - true', 'B3 "No, calls are fine", and again');
select is(pg_temp.may() || ' ' || pg_temp.today('c1') || ' ' || pg_temp.state('c1') || ' ' || pg_temp.number('c1'), 'true - fine 12 false cleared', 'B4 calls may go again; the number was kept for this only');
select is((select count(*)::text || ' ' || min(new_values::text) from public.audit_events where action = 'calls.refusal_answered' and entity_id = tests.rid('c1')), '1 {"answer": "fine", "on_do_not_call": false}', 'B5 in the audit log, no number');
select throws_ok(format('update public.phone_calls set refusal_check = ''open'' where id = %L', tests.rid('c1')), 'SM961', null, 'B6 an answer is never opened again');

-- C. an outgoing call, by the person; "they asked not to be called"
select pg_temp.call('c2', 'outbound', '?', '{}', 'a_contact');
select is(pg_temp.may() || ' ' || pg_temp.today('c2') || ' ' || pg_temp.state('c2'), 'false refusal_to_check open - true', 'C1 held back, on Today, no line known');
select pg_temp.older('c2', 90);
select is(pg_temp.may() || ' ' || pg_temp.today('c2'), 'false refusal_to_check', 'C2 after 90 days: still held back, and still to be seen');
select is(pg_temp.answer('c2', 'asked', p_phone => '+919876543210'), 'asked true false', 'C3 on the list');
select is((select suppression_reason::text || ' ' || phone_consent::text from public.contacts where id = tests.rid('a_contact')), 'opted_out withdrawn', 'C4 as after a clear "do not call me"');
select is((select e.event || ' ' || e.reason from suppression.key_events e where e.tenant_id = tests.tid('a') and e.key_hmac = pg_temp.key('+919876543210') order by e.seq desc limit 1), 'suppressed opted_out', 'C5 and by the number');
select is(pg_temp.answer('c2', 'fine') || ' ' || pg_temp.today('c2') || ' ' || pg_temp.may(), 'ERR:SM985 - false', 'C6 it cannot be taken back');

-- D. nobody is held back by surprise, and nobody for ever unseen
insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, end_reason, captured, answered_at, ended_at)
  values (tests.rid('old'), tests.tid('a'), 'inbound', 'voicelink', true, 'inbound', 'te', true, 'completed', 'goodbye', '{"do_not_call": "not sure: please check before calling again"}', now() - interval '6 minutes', now() - interval '5 minutes');
insert into public.call_back_numbers (call_id, tenant_id, caller_phone) values (tests.rid('old'), tests.tid('a'), '+919000000009');
select pg_temp.call('d1', 'inbound', null, '{"do_not_call": "check", "follow_up": "question"}', p_phone => '+919000000009'), pg_temp.call('d2', 'inbound', '1', p_phone => '+919000000009', p_simulated => true);
select ok(not app.refusal_to_check(tests.tid('a'), '+919000000009'), 'D1 a call from before the release, an ordinary to-do, a rehearsal');
select is(pg_temp.state('old') || ' ' || pg_temp.answer('old', 'fine'), 'none ERR:SM961', 'D2 it has no question to answer');
select pg_temp.call('d3', 'inbound', '3', p_phone => '+919000000003'), pg_temp.call('d4', 'inbound', '3');
select ok(app.refusal_to_check(tests.tid('a'), '+919000000003'), 'D3 an unsaved caller is held back');
select is(pg_temp.today('d3') || ' ' || pg_temp.today('d4') || ' ' || pg_temp.state('d4'), 'refusal_to_check refusal_to_check open 3 false', 'D4 one without a number is shown too');
select is(pg_temp.answer('d4', 'asked'), 'asked false false', 'D5 with no number nothing is listed, and that is said');
select pg_temp.older('d3', 13);
select is(app.refusal_to_check(tests.tid('a'), '+919000000003')::text || ' ' || pg_temp.today('d3'), 'true refusal_to_check', 'D6 the 13th day');
select pg_temp.older('d3', 15);
select is(app.refusal_to_check(tests.tid('a'), '+919000000003')::text || ' ' || pg_temp.today('d3'), 'false -', 'D7 the 15th: the number is gone, the hold and the item with it');
select is((select count(*)::text from (select pg_temp.call('m' || i, 'inbound', null, '{"follow_up": "question"}') from generate_series(1, 25) i) x), '25', 'setup: many newer things to do');
select pg_temp.call('d5', 'inbound', '3', p_phone => '+919000000005');
select pg_temp.older('d5', 10);
select is(pg_temp.today('d5'), 'refusal_to_check', 'D8 newer work does not push it out of the list');

-- E. "asked" for an unsaved number; a number that somebody still has to call back is kept on "fine"
select pg_temp.call('e1', 'inbound', '3', p_phone => '+919000000011'), pg_temp.call('e2', 'inbound', '3', '{"follow_up": "asked_to_be_called"}', p_phone => '+919000000012');
select is(pg_temp.answer('e1', 'asked') || ' ' || pg_temp.state('e1'), 'ERR:22023 open 3 true', 'E1 a number that cannot be listed is an error, not a silent yes');
select is(pg_temp.answer('e1', 'asked', p_phone => '+919000000011') || ' ' || pg_temp.number('e1'), 'asked true false cleared', 'E2 listed by its number');
select is(pg_temp.answer('e2', 'fine') || ' ' || pg_temp.number('e2') || ' ' || pg_temp.today('e2'), 'fine false false +919000000012 follow_up_owed', 'E3');
select is(pg_temp.answer('e2', 'asked', 'a_admin', '+919000000012') || ' ' || pg_temp.number('e2'), 'asked true false cleared', 'E4 "fine" can still become "asked"');

-- F. the one call back after a hang-up
select pg_temp.q('a_owner', format('select public.return_call_setting_set(%L, true)::text', tests.tid('a')));
insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, end_reason, answered_at, ended_at)
select tests.rid(id), tests.tid('a'), 'inbound', 'voicelink', true, 'inbound', 'te', true, 'completed', 'caller_hung_up', now() - interval '6 minutes', now() - interval '5 minutes' from unnest(array['h1', 'h2', 'h3']) id;
insert into public.call_back_numbers (call_id, tenant_id, caller_phone, why, seconds, calls, created_at) select tests.rid('h' || i), tests.tid('a'), '+91900000010' || i, 'hung_up', 5, 1, now() - interval '5 minutes' from generate_series(1, 3) i;
select pg_temp.call('f1', 'inbound', '1', p_phone => '+919000000101'), pg_temp.call('f3', 'outbound', '1', p_returns => 'h3');
create function pg_temp.take(p_call text, p_phone text) returns text language sql as $$
  select pg_temp.q('outsider', format($q$select coalesce(x ->> 'why', x ->> 'taken') from public.return_call_take(%L, %L, %L, %L, '{}') x$q$, tests.tid('a'), tests.rid(p_call), p_phone, jsonb_build_object('version', 1, 'phone', pg_temp.key(p_phone)))) $$;
select is(pg_temp.take('h1', '+919000000101') || ' ' || pg_temp.take('h2', '+919000000102'), 'stopped true', 'F1 not this person; somebody else as before');
select is(pg_temp.done('h3') || ' ' || pg_temp.q('outsider', format('select public.phone_hung_up_served(%L, ''+919000000103'')::text', tests.tid('a'))) || ' ' || pg_temp.number('f3'), '{"c {"closed": 0} +919000000103', 'F2 their own call is marked as done, and they are helped in another call');
select is(app.refusal_to_check(tests.tid('a'), '+919000000103')::text || ' ' || pg_temp.answer('f3', 'asked', p_phone => '+919000000103') || ' ' || pg_temp.number('f3'), 'true asked true false cleared', 'F3 asked in our call back: still held back until the answer');

select pg_temp.call('f4', 'outbound', '1', p_returns => 'h2');

-- G. another time asked for in a later call takes the older wish off Today, never the question
select pg_temp.call('g1', 'inbound', '2', '{"visit_at": "2027-02-01T18:00:00+05:30"}', p_phone => '+919000000020'), pg_temp.call('g2', 'inbound', null, p_phone => '+919000000020');
select is(pg_temp.q('outsider', format('select public.phone_visit_ask_close(%L, %L, ''+919000000020'', %L) ->> ''status''', tests.tid('a'), tests.rid('g2'), tests.rid('g1'))) || ' ' || pg_temp.today('g1') || ' ' || app.refusal_to_check(tests.tid('a'), '+919000000020')::text, 'closed refusal_to_check true', 'G1');
-- H. a saved person, whose incoming call is tied to nobody (call_history_match is off, as it is by default)
create function pg_temp.save(p_id text, p_name text, p_phone text) returns void language sql as $$ insert into public.contacts (id, tenant_id, full_name, phone) values (tests.rid(p_id), tests.tid('a'), p_name, p_phone) $$;
create function pg_temp.purge() returns text language sql as $$ select left(pg_temp.q('outsider', 'select public.scheduler_purge_caller_numbers()::text'), 2) $$;
create function pg_temp.holds(p_phone text, p_call text) returns text language sql as $$ select app.refusal_to_check(tests.tid('a'), p_phone)::text || ' ' || pg_temp.today(p_call) || ' ' || pg_temp.now_word(p_call) $$;
create function pg_temp.name_of(p_call text) returns text language sql as $$
  select pg_temp.q('a_owner', format('select string_agg(x ->> ''customer'', '','') from jsonb_array_elements(public.today_summary(%L) -> ''needs_you'') x where x ->> ''id'' = %L and x ->> ''kind'' = ''refusal_to_check''', tests.tid('a'), tests.rid(p_call))) $$;
select ok(not app.call_history_match_on(), 'H0 the switch is off');
select pg_temp.save('s1', 'Saved One', '+91 90000 00201'), pg_temp.save('s2', 'Lakshmi', '+919000000202'), pg_temp.save('s2b', 'Ravi', '090000 00202'), pg_temp.save('s3', 'Saved Three', '+919000000203');
select pg_temp.call('h11', 'inbound', '1', p_phone => '+919000000201'), pg_temp.call('h12', 'inbound', '1', p_phone => '+919000000202'), pg_temp.call('h13', 'inbound', '1', p_phone => '+919000000203'),
       pg_temp.call('h14', 'inbound', '1', p_phone => '+919000000204'), pg_temp.call('h15', 'inbound', '1', p_phone => '+919000000205'), pg_temp.call('h16', 'inbound', '1', p_phone => '+919000000206');
select is((select count(contact_id)::text || ' ' || sum(cardinality(refusal_contacts))::text from public.phone_calls where id in (tests.rid('h11'), tests.rid('h12'), tests.rid('h13'))), '0 4', 'H1 tied to nobody; who has the number is written down with the question');
select pg_temp.save('s4', 'Saved Later', '+919000000204'), pg_temp.save('s5', 'Changed Early', '+919000000205');   -- while we have the number
update public.contacts set phone = '+919000000215' where id = tests.rid('s5');
select pg_temp.older('h1' || i, 15) from generate_series(1, 6) i;
select is(pg_temp.purge(), '{"', 'setup: the hourly clean-up');
select is((select count(*)::text from public.call_back_numbers where call_id in (select tests.rid('h1' || i) from generate_series(1, 6) i)), '0', 'H2 day 15: the numbers are deleted');
select is(pg_temp.holds('+919000000201', 'h11') || ' ' || pg_temp.name_of('h11'), 'true refusal_to_check held Saved One', 'H3 a saved person is still held back, and still on Today, with the name');
select is(pg_temp.holds('+919000000202', 'h12') || ' ' || pg_temp.name_of('h12'), 'true refusal_to_check held Lakshmi, Ravi', 'H4 saved twice: too, and both are named');
update public.contacts set phone = '+919000000213' where id = tests.rid('s3');
select is(pg_temp.holds('+919000000213', 'h13'), 'true refusal_to_check held', 'H5 the contact''s number is changed after day 14: the person stays held back');
select is(pg_temp.holds('+919000000204', 'h14') || ', ' || pg_temp.holds('+919000000215', 'h15'), 'true refusal_to_check held, true refusal_to_check held', 'H6 saved while we had the number, also when it was changed again');
select is(pg_temp.holds('+919000000206', 'h16'), 'false - no_number', 'H7 never saved: over');
update public.contacts set phone = null where id = tests.rid('s4');
select is(pg_temp.holds('+919000000204', 'h14'), 'false refusal_to_check no_number', 'H8 a saved person without a number: nothing to hold back, still to be answered');
select is(pg_temp.q('a_owner', format('select (public.call_refusal_state(%L, %L) -> ''numbers'')::text', tests.tid('a'), tests.rid('h12'))) || pg_temp.q('a_sales', format('select (public.call_refusal_state(%L, %L) ? ''numbers'')::text', tests.tid('a'), tests.rid('h12'))), '["+919000000202"]false', 'H9 the numbers are for the API of an Owner or Admin');
select is(pg_temp.answer('h11', 'asked', p_phone => '+919000000201') || ', ' || pg_temp.answer('h12', 'asked') || ', ' || pg_temp.answer('h13', 'asked') || ', ' || pg_temp.answer('h14', 'asked'), 'asked true false, asked true false, asked true false, asked true false', 'H10 "asked" reaches the list after day 14');
select is((select string_agg(suppression_reason::text, ',') from public.contacts where id in (tests.rid('s1'), tests.rid('s2'), tests.rid('s2b'), tests.rid('s3'), tests.rid('s4'))), 'opted_out,opted_out,opted_out,opted_out,opted_out', 'H11 everybody it is about');
select is((select e.event || ' ' || e.reason from suppression.key_events e where e.tenant_id = tests.tid('a') and e.key_hmac = pg_temp.key('+919000000201') order by e.seq desc limit 1), 'suppressed opted_out', 'H12 and by the number');

-- J. what is true after the answer
select pg_temp.call('j1', 'inbound', '1', p_phone => '+919000000301'), pg_temp.call('j2', 'inbound', '1', p_phone => '+919000000301'), pg_temp.call('j3', 'inbound', '1', p_phone => '+919000000302'), pg_temp.call('j4', 'inbound', '1', p_phone => '+919000000302'), pg_temp.call('j5', 'inbound', '1');
select is(pg_temp.answer('j1', 'fine', p_phone => '+919000000301') || ' ' || pg_temp.now_word('j2') || ' ' || app.refusal_to_check(tests.tid('a'), '+919000000301')::text, 'fine false false held true', 'J1 another call of the same number has a question of its own');
select is(pg_temp.answer('j3', 'asked', p_phone => '+919000000302') || ' ' || pg_temp.today('j4') || ' ' || pg_temp.now_word('j4'), 'asked true false - listed', 'J2 on the list by one call: the other one has nothing more to ask');
select is(pg_temp.answer('j4', 'fine', p_phone => '+919000000302') || ' ' || pg_temp.now_word('j3'), 'fine true false listed', 'J3 "fine" there does not take it off, and says so');
select is(pg_temp.answer('j5', 'asked') || ' ' || pg_temp.now_word('j5') || ' ' || pg_temp.answer('j5', 'asked'), 'asked false false no_number asked - true', 'J4 no number left: nothing is on the list');

-- K. an erased person; our call back's copy
select pg_temp.call('k1', 'inbound', '1', p_phone => '+919000000401');
update public.call_back_numbers set caller_phone = 'erased-1' where call_id = tests.rid('k1');
select is((select count(*)::text from app.refusal_numbers(tests.tid('a'), tests.rid('k1'))) || app.refusal_to_check(tests.tid('a'), '1')::text || app.refusal_to_check(tests.tid('a'), '111')::text, '0falsefalse', 'K1 "erased-1" is no number');
select is((select (o.created_at + app.call_back_days(o.why) = n.created_at + app.call_back_days(n.why))::text from public.call_back_numbers o, public.call_back_numbers n where o.call_id = tests.rid('h2') and n.call_id = tests.rid('f4')), 'true', 'K2 the copy ends when theirs ends');
-- L. an answer lists nobody whose name was not shown
create function pg_temp.people(p_call text, p_who text default 'a_owner') returns text language sql as $$ select pg_temp.q(p_who, format('select (public.call_refusal_state(%L, %L) -> ''people'')::text', tests.tid('a'), tests.rid(p_call))) $$;
create function pg_temp.listed(variadic p_ids text[]) returns text language sql as $$ select string_agg((select coalesce(k.suppression_reason::text, '-') from public.contacts k where k.id = tests.rid(i)), ' ' order by n) from unnest(p_ids) with ordinality x(i, n) $$;
select pg_temp.save('t1', 'First', '+919000000501'), pg_temp.save('t3', 'Third', '+919000000503');
select pg_temp.call('l1', 'inbound', '1', p_phone => '+919000000501');
select is(pg_temp.people('l1') || pg_temp.people('l1', 'a_sales') || pg_temp.name_of('l1'), '["First"]["First"]First', 'L1 the name, on the page and on Today');
update public.contacts set phone = '+91 9000000503' where id = tests.rid('t1');
select is(pg_temp.people('l1') || ' ' || pg_temp.holds('+919000000503', 'l1'), '["First"] true refusal_to_check held', 'L2 nobody has the number now: the one written down; not the others who have this person''s new number');
select pg_temp.save('t2', 'Second', '+919000000501');
select is(pg_temp.people('l1') || pg_temp.name_of('l1') || ' ' || app.refusal_to_check(tests.tid('a'), '+919000000503')::text, '["First", "Second"]First, Second true', 'L3 the number is somebody else''s now: the one who had it at the call and the one who has it now, both by name');
select pg_temp.older('l1', 15), pg_temp.purge();
select is(pg_temp.people('l1') || ' ' || pg_temp.number('l1'), '["First", "Second"] none', 'L4 the same when the number is gone');
select is(pg_temp.answer('l1', 'asked', p_phone => '+919000000501') || ' ' || pg_temp.listed('t1', 't2', 't3'), 'asked true false opted_out opted_out -', 'L5 "asked" lists the two that were shown, not the third one, who has the first one''s new number');
select ok(not app.refusal_to_check(tests.tid('a'), '+919000000503') and not app.key_active(tests.tid('a'), 'phone', pg_temp.key('+919000000503')), 'L5b who is not held either');
-- after the number was given up: the stored person has a new number that a third one has too
select pg_temp.save('t4', 'Fourth', '+919000000504'), pg_temp.save('t5', 'Fifth', '+919000000505');
select pg_temp.call('l2', 'inbound', '1', p_phone => '+919000000504');
update public.contacts set phone = '+919000000505' where id = tests.rid('t4');
select is(pg_temp.q('a_owner', format('select public.call_refusal_answer(%L, %L, ''asked'', %L) ->> ''calls_now''', tests.tid('a'), tests.rid('l2'),
  jsonb_build_array(jsonb_build_object('number', '+919000000504', 'keys', jsonb_build_object('version', 1, 'phone', pg_temp.key('+919000000504'))), jsonb_build_object('number', '+919000000505', 'keys', jsonb_build_object('version', 1, 'phone', pg_temp.key('+919000000505')))))) || ' ' || pg_temp.listed('t4', 't5'), 'listed opted_out -', 'L6 the person, not the third one');
select ok(app.key_active(tests.tid('a'), 'phone', pg_temp.key('+919000000504')) and not app.key_active(tests.tid('a'), 'phone', pg_temp.key('+919000000505')), 'L7 nor the third one by the number; the number that called is listed');
-- a call of ours: the one we rang, and who else has that number, by name
select pg_temp.save('t6', 'Sixth', '+919000000506'), pg_temp.save('t7', 'Seventh', '+919000000506');
select pg_temp.call('l3', 'outbound', '1', '{}', 't6');
select is(pg_temp.people('l3'), '["Seventh", "Sixth"]', 'L8 both are named');
-- the named one is erased: the other one, who is held back too, is asked about; never a hold that nobody sees
select pg_temp.save('t8', 'Eighth', '+919000000508');
select pg_temp.call('l4', 'inbound', '1', p_phone => '+919000000508');
update public.contacts set phone = '+919000000518' where id = tests.rid('t8');
select pg_temp.save('t9', 'Ninth', '+919000000508');
select pg_temp.older('l4', 15), pg_temp.purge();
set local session_replication_role = replica;
update public.contacts set erased_at = now(), phone = null where id = tests.rid('t9');
set local session_replication_role = origin;
select is(pg_temp.people('l4') || ' ' || pg_temp.holds('+919000000518', 'l4'), '["Eighth"] true refusal_to_check held', 'L9');
select pg_temp.save('t10', 'Tenth', '+919000000510');
select pg_temp.call('l5', 'inbound', '1', p_phone => '+919000000510'), pg_temp.call('l6', 'inbound', '1', p_phone => '+919000000510');
update public.contacts set phone = '+919000000520' where id = tests.rid('t10');
select pg_temp.save('t11', 'Eleventh', '+919000000510');
select is(pg_temp.answer('l5', 'asked', p_phone => '+919000000510') || ' ' || pg_temp.listed('t10', 't11') || ' ' || pg_temp.holds('+919000000520', 'l6'), 'asked true false opted_out opted_out true - listed', 'L10 both are on the list: the other call has nothing more to ask');
-- saved by mistake with this number after the call, and corrected: held back until the answer, named no more, never listed; and the item stays for as long as they are held
select pg_temp.call('l7', 'inbound', '1', p_phone => '+919000000531'), pg_temp.call('l8', 'inbound', '1', p_phone => '+919000000531');
select pg_temp.save('t12', 'Mistake', '+919000000531');
update public.contacts set phone = '+919000000532' where id = tests.rid('t12');
select pg_temp.save('t13', 'Right', '+919000000531');
select is(pg_temp.people('l7') || ' ' || pg_temp.answer('l7', 'asked', p_phone => '+919000000531') || ' ' || pg_temp.listed('t12', 't13') || ' ' || pg_temp.holds('+919000000532', 'l8'), '["Right"] asked true false - opted_out true refusal_to_check listed', 'L11');
-- a contact whose note was skipped (the call was locked for longer than the save waits): written down by the hourly clean-up, not only when the number goes
select pg_temp.call('l9', 'inbound', '1', p_phone => '+919000000541'), pg_temp.call('l10', 'inbound', '1', p_phone => '+919000000542');
alter table public.contacts disable trigger contacts_refusal_people;
select pg_temp.save('t14', 'Skipped', '+919000000541'), pg_temp.save('t15', 'Skipped Too', '+919000000542');
alter table public.contacts enable trigger contacts_refusal_people;
select pg_temp.purge();
update public.contacts set phone = '+919000000551' where id = tests.rid('t14');
select pg_temp.older('l9', 15), pg_temp.older('l10', 15);
select is(pg_temp.people('l10'), '["Skipped Too"]', 'L12 day 15, before the clean-up');
select pg_temp.purge();
select is(pg_temp.number('l9') || pg_temp.number('l10') || ' ' || pg_temp.holds('+919000000551', 'l9') || ', ' || pg_temp.holds('+919000000542', 'l10'), 'nonenone true refusal_to_check held, true refusal_to_check held', 'L13 and after it, also with a number changed in between');
select pg_temp.call('l12', 'inbound', '1', p_phone => '+919000000543');
alter table public.contacts disable trigger contacts_refusal_people;
select pg_temp.save('t16', 'Skipped Late', '+919000000543');
alter table public.contacts enable trigger contacts_refusal_people;
select pg_temp.older('l12', 15), pg_temp.purge();
select is(pg_temp.holds('+919000000543', 'l12'), 'true refusal_to_check held', 'L14 the first clean-up is the one that takes the number: written down before it goes');

-- M. the page says later what the answer said
create function pg_temp.keyed(p_phone text) returns jsonb language sql as $$ select jsonb_build_array(jsonb_build_object('number', p_phone, 'keys', jsonb_build_object('version', 1, 'phone', pg_temp.key(p_phone)))) $$;
create function pg_temp.says(p_call text, p_phone text) returns text language sql as $$
  select pg_temp.q('a_owner', format('select public.call_refusal_answer(%L, %L, ''fine'', %L) ->> ''calls_now''', tests.tid('a'), tests.rid(p_call), pg_temp.keyed(p_phone))) || ' ' || pg_temp.now_word(p_call) || ' '
         || pg_temp.q('a_sales', format('select public.call_refusal_state(%L, %L) ->> ''calls_now''', tests.tid('a'), tests.rid(p_call))) $$;
insert into suppression.key_events (tenant_id, kind, key_hmac, key_version, event, reason, source_contact_id, created_by, last4) values (tests.tid('a'), 'phone', pg_temp.key('+919000000601'), 1, 'suppressed', 'manual', null, tests.uid('a_owner'), '0601');
select pg_temp.save('u4', 'No Permission', '+919000000604'), pg_temp.save('u5', 'Permission', '+919000000605');
update public.contacts set phone_consent = 'granted' where id = tests.rid('u5');
select pg_temp.call('u' || i || 'c', 'inbound', '1', case when i = 1 then '{"follow_up": "question"}'::jsonb else '{}'::jsonb end, p_phone => '+91900000060' || i) from generate_series(1, 5) i;
select pg_temp.call('u3d', 'inbound', '1', p_phone => '+919000000603');
select is(pg_temp.q('a_owner', format('select public.call_refusal_state(%L, %L, %L) ->> ''calls_now''', tests.tid('a'), tests.rid('u1c'), pg_temp.keyed('+919000000601'))), 'listed', 'M1 listed by the number alone: known while it is open too');
select is(pg_temp.says('u1c', '+919000000601'), 'listed listed listed', 'M2 and after "fine", with the number still kept');
select is(pg_temp.says('u2c', '+919000000602'), 'free free free', 'M3 an unsaved caller whose number is gone with the answer');
select is(pg_temp.says('u3c', '+919000000603'), 'held held held', 'M4 held by the other call');
select is(pg_temp.answer('u3d', 'asked', p_phone => '+919000000603') || ' ' || pg_temp.now_word('u3c'), 'asked true false listed', 'M5 and what became of that one');
select is(pg_temp.says('u4c', '+919000000604'), 'no_consent no_consent no_consent', 'M6 a contact without the permission is not "free"');
select is(pg_temp.says('u5c', '+919000000605'), 'free free free', 'M7 one with it is');
select is(pg_temp.q('a_sales', format('select public.call_refusal_state(%L, %L, %L)::text', tests.tid('a'), tests.rid('u5c'), pg_temp.keyed('+919000000605'))) || ' ' || pg_temp.q('a_owner', format('select public.call_refusal_state(%L, %L, ''[1]'')::text', tests.tid('a'), tests.rid('u5c'))), 'ERR:42501 ERR:22023', 'M8 Sales cannot try numbers against the list; not another shape');
select * from finish();
rollback;
