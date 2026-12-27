-- A caller moves or cancels a visit on the phone (migration 20261231998855). Made-up people and numbers only.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.seed_t008();
select tests.seed_t009();
select app.operator_register_scheduler('outsider@test.local');
create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal1') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.who(p_id text, p_name text, p_phone text, p_tenant text default 'a') returns void language sql as $$
  insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid(p_id), tests.tid(p_tenant), tests.rid(p_tenant || '_company'), p_name, p_phone);
  insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid('l_' || p_id), tests.tid(p_tenant), tests.rid(p_tenant || '_company'), tests.rid(p_id)) $$;
create function pg_temp.at(p_day integer, p_time time) returns timestamptz language sql as $$ select ((app.visit_now() at time zone 'Asia/Kolkata')::date + p_day + p_time) at time zone 'Asia/Kolkata' $$;
create function pg_temp.visit(p_id text, p_who text, p_day integer, p_time time default '11:00', p_tenant text default 'a') returns void language sql as $$
  insert into public.store_visits (id, tenant_id, lead_id, contact_id, visit_date, starts_at, ends_at, status, created_by, request_sha256)
  values (tests.rid(p_id), tests.tid(p_tenant), tests.rid('l_' || p_who), tests.rid(p_who), (app.visit_now() at time zone 'Asia/Kolkata')::date + p_day, pg_temp.at(p_day, p_time), pg_temp.at(p_day, p_time) + interval '30 minutes', 'booked', tests.uid(p_tenant || '_owner'), md5(p_id) || md5(p_id)) $$;
create function pg_temp.call(p_id text, p_ended boolean default false, p_captured jsonb default null, p_ago interval default '1 minute') returns void language sql as $$
  insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, end_reason, captured, answered_at, ended_at, created_at)
  values (tests.rid(p_id), tests.tid('a'), 'inbound', 'voicelink', false, 'inbound', 'te', true, case when p_ended then 'completed' else 'in_progress' end, case when p_ended then 'goodbye' end, p_captured, now() - p_ago, case when p_ended then now() - p_ago end, now() - p_ago) $$;
create function pg_temp.know(p_phone text, p_path text default null, p_user text default 'outsider', p_tenant text default 'a') returns text language sql as $$
  select pg_temp.sc(p_user, format('select %s from (select public.phone_caller_visits(%L, %L) as j) x', case when p_path is null then 'j::text' else 'j #>> ' || quote_literal(p_path) end, tests.tid(p_tenant), p_phone)) $$;
create function pg_temp.change(p_call text, p_phone text, p_visit text, p_wish text, p_from timestamptz, p_to timestamptz default null, p_clear boolean default true, p_user text default 'outsider', p_tenant text default 'a') returns text language sql as $$
  select pg_temp.sc(p_user, format('select public.phone_visit_change(%L, %L, %L, %L, %L, %L, %L, ''te'', %L) ->> ''status''', tests.tid(p_tenant), tests.rid(p_call), p_phone, tests.rid(p_visit), p_wish, p_from, p_to, p_clear)) $$;
create function pg_temp.state(p_visit text) returns text language sql as $$
  select status || ' ' || to_char(starts_at at time zone 'Asia/Kolkata', 'HH24:MI') || ' +' || (visit_date - (app.visit_now() at time zone 'Asia/Kolkata')::date) from public.store_visits where id = tests.rid(p_visit) $$;
create function pg_temp.decide(p_call text, p_decision text, p_user text default 'a_sales', p_tenant text default 'a') returns text language sql as $$
  select pg_temp.sc(p_user, format('select public.visit_change_decide(%L, %L, %L) ->> ''status''', tests.tid(p_tenant), (select id from workspace.visit_change_requests where call_id = tests.rid(p_call)), p_decision)) $$;
create function pg_temp.today(p_user text default 'a_owner') returns text language sql as $$
  select pg_temp.sc(p_user, format('select coalesce(string_agg(x ->> ''ref'', '','' order by x ->> ''ref''), ''-'') from jsonb_array_elements(public.today_summary(%L) -> ''needs_you'') x where x ->> ''kind'' = ''visit_change_requested''', tests.tid('a'))) $$;
create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '' as $b$ select date_trunc('day', now() at time zone 'Asia/Kolkata') at time zone 'Asia/Kolkata' + interval '9 hours' $b$;
-- The pinned clock is one clock for the offer too. In production both are now(), one and the same instant within the transaction in which phone_visit_change makes its offer and chooses it. Here the table's own now() was hours
-- after the pinned 09:00, so the choice came "before" its offer and did not count (app.visit_offer_stands, migration 20261231998859).
alter table public.booking_offers alter column created_at set default app.outbox_now();
select pg_temp.sc('a_owner', format($q$select public.visit_settings_set(%L, %L::jsonb, '{}'::date[], 30, 8)$q$, tests.tid('a'),
  (select jsonb_object_agg(d, jsonb_build_object('open', '09:00', 'close', '20:00')) from unnest(array['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']) d)::text));
insert into public.assistant_settings (tenant_id, assistant_name, voice_persona, main_language, auto_switch_language, allow_english_mixing, style, speed, may_answer_prices, may_book_visits, may_send_media,
                                      may_talk_dues, max_discount_percent, handover_owner_asked, handover_upset, call_days, call_from_minute, call_to_minute)
values (tests.tid('a'), 'Lakshmi', 'female_warm', 'te', true, true, 'warm', 1.0, false, true, false, false, 0, true, true, array[1, 2, 3, 4, 5, 6]::smallint[], 600, 1140);
create function pg_temp.may(p_on boolean) returns void language sql as $$ select set_config('app.assistant_edit', 'on', true); update public.assistant_settings set may_book_visits = p_on where tenant_id = tests.tid('a') $$;
select is(app.phone_may_change_visits(tests.tid('a')), true, 'setup: the assistant may book here');

-- A. what the phone server may read
select is(pg_temp.know('+0092000001'), '{"may": true, "one": true, "name": null, "asked": [], "visits": []}', 'A1 an unknown caller: nothing');
select pg_temp.who('p1', 'Lata Fake', '+0092000001'), pg_temp.visit('v1', 'p1', 1), pg_temp.visit('v2', 'p1', 2);
select is(pg_temp.know('+0092000001', '{name}') || pg_temp.know('+0092000001', '{visits,0,id}') || pg_temp.know('+0092000001', '{visits,1,status}'), 'Lata Fake' || tests.rid('v1') || 'booked', 'A2 the caller''s own visits, the next one first');
select is(pg_temp.know('+0092000001', '{visits}', 'outsider', 'b'), '[]', 'A3 not in another shop');
select pg_temp.who('p2', 'Mother Fake', '+0092000002'), pg_temp.who('p3', 'Son Fake', '+0092000002'), pg_temp.visit('v3', 'p2', 1, '12:00');
select is(pg_temp.know('+0092000002', '{one}') || coalesce(pg_temp.know('+0092000002', '{name}'), '-'), 'false-', 'A4 two people on one number: nobody can say who calls');
select is(pg_temp.know('+0092000001', null, 'a_owner') || pg_temp.know('92000001'), 'ERR:42501ERR:22023', 'A5 the phone server only, and a whole number');
select ok((select bool_and(prosecdef and not has_function_privilege('anon', oid, 'execute') and not has_function_privilege('service_role', oid, 'execute')) from pg_proc where proname in ('phone_caller_visits', 'phone_visit_change', 'phone_visit_ask_close', 'visit_change_list', 'visit_change_decide')), 'A6 no other door');
select ok((select relrowsecurity and relforcerowsecurity from pg_class where oid = 'workspace.visit_change_requests'::regclass) and not has_table_privilege('authenticated', 'workspace.visit_change_requests', 'select') and not has_table_privilege('service_role', 'workspace.visit_change_requests', 'select'), 'A7 the table is closed to every client');

-- B. the assistant may: done at once
select pg_temp.call('k1'), pg_temp.call('k2'), pg_temp.call('k3'), pg_temp.call('k4');
select is(pg_temp.change('k1', '+0092000001', 'v1', 'move', pg_temp.at(1, '11:00'), pg_temp.at(3, '16:00')), 'done', 'B1 moved');
select is(pg_temp.state('v1'), 'booked 16:00 +3', 'B2 the same visit at the new time');
select is((select count(*)::int from public.store_visits where lead_id = tests.rid('l_p1')), 2, 'B3 and never a second one');
select ok((select time_set_at >= app.outbox_now() - interval '1 day' and confirmed_for is distinct from starts_at and language = 'te' from public.store_visits where id = tests.rid('v1')), 'B4 the worker''s one message about the new time is due, in the call''s language');
select is(pg_temp.change('k1', '+0092000001', 'v1', 'move', pg_temp.at(1, '11:00'), pg_temp.at(3, '16:00')), 'done', 'B5 the same call again: the same answer');
select is(pg_temp.change('k1', '+0092000001', 'v1', 'cancel', pg_temp.at(3, '16:00')), 'done', 'B6 one call changes one visit once');
select is(pg_temp.state('v1'), 'booked 16:00 +3', 'B7 it still stands');
select is(pg_temp.change('k2', '+0092000001', 'v2', 'cancel', pg_temp.at(2, '11:00')), 'done', 'B8 cancelled');
select is((select status || '|' || cancel_reason from public.store_visits where id = tests.rid('v2')), 'cancelled|cancelled by the customer', 'B9 in the words of the chat');
select is(pg_temp.change('k3', '+0092000001', 'v1', 'move', pg_temp.at(1, '11:00'), pg_temp.at(4, '10:00')), 'gone', 'B10 a time that is no longer the visit''s: what was agreed was about another one');
select is(pg_temp.change('k3', '+0092000001', 'v1', 'move', pg_temp.at(3, '16:00'), pg_temp.at(3, '16:00')), 'same', 'B11 the same time is no change');
select is(pg_temp.change('k3', '+0092000001', 'v1', 'move', pg_temp.at(3, '16:00'), pg_temp.at(20, '16:00')), 'open', 'B12 a time a caller cannot be told is free: a person decides');
select is(pg_temp.state('v1'), 'booked 16:00 +3', 'B13 and the visit stays');
select is((select count(*)::int from public.booking_offers where tenant_id = tests.tid('a') and state = 'open'), 0, 'B14 no offer is left for a number in the chat');

-- C. not this number, not sure, two people
select is(pg_temp.change('k4', '+0092000002', 'v1', 'cancel', pg_temp.at(3, '16:00')), 'gone', 'C1 another number''s visit: no');
select is(pg_temp.change('k4', '+0092000001', 'v1', 'cancel', pg_temp.at(3, '16:00'), null, true, 'outsider', 'b'), 'gone', 'C2 another shop: no');
select is(pg_temp.change('k4', '+0092000001', 'v1', 'cancel', pg_temp.at(3, '16:00'), null, true, 'a_owner'), 'ERR:42501', 'C3 the phone server only');
select is(pg_temp.change('k4', '+0092000001', 'v1', 'cancel', pg_temp.at(3, '16:00'), pg_temp.at(3, '17:00')), 'ERR:22023', 'C4 a cancel has no new time');
select is(pg_temp.change('k4', '+0092000001', 'v1', 'cancel', pg_temp.at(3, '16:00'), null, false), 'open', 'C5 not a clear yes: a person asks');
select is(pg_temp.state('v1'), 'booked 16:00 +3', 'C6 nothing is cancelled');
select is((select string_agg(status, ',' order by status) from workspace.visit_change_requests where visit_id = tests.rid('v1')), 'done,open,superseded', 'C7 one open request per visit: the last word');
select is(pg_temp.change('k4', '+0092000002', 'v3', 'cancel', pg_temp.at(1, '12:00')), 'open', 'C8 two people on the number: never by itself');
select is(pg_temp.state('v3'), 'booked 12:00 +1', 'C9 it stays');

-- D. the shop confirms by hand
select pg_temp.may(false);
select pg_temp.who('p5', 'Hand Fake', '+0092000005'), pg_temp.visit('v5', 'p5', 1, '11:00'), pg_temp.visit('v6', 'p5', 2, '11:00'), pg_temp.visit('v7', 'p5', 3, '11:00'), pg_temp.call('k5'), pg_temp.call('k6'), pg_temp.call('k7');
select is(pg_temp.know('+0092000005', '{may}'), 'false', 'D1 the phone server knows it');
select is(pg_temp.change('k5', '+0092000005', 'v5', 'move', pg_temp.at(1, '11:00'), pg_temp.at(2, '16:00')), 'open', 'D2 a request');
select is(pg_temp.state('v5'), 'booked 11:00 +1', 'D3 the old visit stays until then');
select ok(pg_temp.today() like '%move|' || to_char(pg_temp.at(1, '11:00') at time zone 'utc', 'YYYY-MM-DD"T"HH24:MI:SS"+00:00"') || '|' || to_char(pg_temp.at(2, '16:00') at time zone 'utc', 'YYYY-MM-DD"T"HH24:MI:SS"+00:00"') || '|clear%', 'D4 on Today, from and to');
select is(pg_temp.decide('k5', 'accept', 'b_owner', 'a') || pg_temp.decide('k5', 'accept', 'b_owner', 'b'), 'ERR:42501ERR:23503', 'D5 another shop cannot decide it');
select is(pg_temp.decide('k5', 'seen') || pg_temp.decide('k5', 'maybe'), 'ERR:SM501ERR:22023', 'D6 closed words');
select is(pg_temp.decide('k5', 'accept'), 'accepted', 'D7 one press');
select is(pg_temp.state('v5'), 'booked 16:00 +2', 'D8 moves it');
select is(pg_temp.decide('k5', 'accept') || pg_temp.decide('k5', 'decline'), 'acceptedERR:SM501', 'D9 a second press changes nothing');
select ok(pg_temp.today() not like '%' || to_char(pg_temp.at(1, '11:00') at time zone 'utc', 'YYYY-MM-DD"T"HH24:MI') || '%', 'D10 gone from Today');
select is(pg_temp.change('k6', '+0092000005', 'v6', 'cancel', pg_temp.at(2, '11:00')) || pg_temp.decide('k6', 'accept') || ' ' || pg_temp.state('v6'), 'openaccepted cancelled 11:00 +2', 'D11 a cancel, by hand');
select is(pg_temp.change('k7', '+0092000005', 'v7', 'move', pg_temp.at(3, '11:00'), null, false), 'open', 'D12 no time was agreed');
select is(pg_temp.decide('k7', 'accept') || pg_temp.decide('k7', 'decline') || ' ' || pg_temp.state('v7'), 'ERR:22023declined booked 11:00 +3', 'D13 then a person picks one, or declines and it stays');
select pg_temp.call('k8');
select is(pg_temp.change('k8', '+0092000005', 'v7', 'cancel', pg_temp.at(3, '11:00')), 'open', 'setup: another wish');
update public.store_visits set status = 'cancelled', closed_at = now() where id = tests.rid('v7');
select is(pg_temp.decide('k8', 'accept'), 'ERR:SM501', 'D14 somebody changed the visit meanwhile');
select ok(pg_temp.sc('a_sales', format('select public.visit_change_list(%L)::text', tests.tid('a'))) not like '%' || (select id from workspace.visit_change_requests where call_id = tests.rid('k8')) || '%', 'D15 and it is not listed any more');

-- E. the list
select is((select string_agg(x ->> 'status', ',' order by x ->> 'status') from jsonb_array_elements(pg_temp.sc('a_admin', format('select public.visit_change_list(%L)::text', tests.tid('a')))::jsonb) x), 'done,done,open,open', 'E1 what waits, and what the assistant did');
select is(pg_temp.decide('k2', 'seen'), 'done', 'E2 seen');
select is((select count(*)::int from jsonb_array_elements(pg_temp.sc('a_admin', format('select public.visit_change_list(%L)::text', tests.tid('a')))::jsonb) x where x ->> 'status' = 'done'), 1, 'E3 and gone');
select is(pg_temp.sc('b_owner', format('select public.visit_change_list(%L)::text', tests.tid('a'))), 'ERR:42501', 'E4 not for another shop');
select is(pg_temp.today('b_owner') , 'ERR:42501', 'E5 nor its Today');

-- app.visit_changes itself, called directly: a signed-in person may execute it (Today runs as the person who asks), so it has to check the role by itself
create function pg_temp.direct(p_uid uuid, p_tenant text default 'a') returns text language sql as $$ select tests.scalar_as(p_uid, format('select count(*) from app.visit_changes(%L)', tests.tid(p_tenant))) $$;
select ok(pg_temp.direct(tests.uid('a_sales'))::int > 0, 'E6 there are rows, and Sales reads them');
select is(pg_temp.direct(tests.uid('b_owner')), '0', 'E7 a member of another business: 0 rows');
select is(pg_temp.direct(tests.uid('a_viewer')), '0', 'E8 a Viewer: 0 rows');
create function pg_temp.nobody() returns text language plpgsql as $$   -- (the grant is there, the person is not)
declare v text; t uuid := tests.tid('a');
begin
  perform set_config('request.jwt.claims', '', true), set_config('request.jwt.claim.sub', '', true), set_config('role', 'authenticated', true);
  select count(*)::text into v from app.visit_changes(t);
  perform set_config('role', 'none', true);
  return v;
end $$;
select is(pg_temp.nobody(), '0', 'E9 a person without a session: 0 rows');
select is(has_function_privilege('anon', 'app.visit_changes(uuid)', 'execute') or has_function_privilege('service_role', 'app.visit_changes(uuid)', 'execute'), false, 'E10 and the roles without a person cannot call it at all');

-- F. a wish of an earlier call that nobody booked yet
create function pg_temp.kept(p_call text, p_phone text) returns void language sql as $$ insert into public.call_back_numbers (tenant_id, call_id, caller_phone) values (tests.tid('a'), tests.rid(p_call), p_phone) $$;
create function pg_temp.close(p_call text, p_phone text, p_old text) returns text language sql as $$ select pg_temp.sc('outsider', format('select public.phone_visit_ask_close(%L, %L, %L, %L) ->> ''status''', tests.tid('a'), tests.rid(p_call), p_phone, tests.rid(p_old))) $$;
select pg_temp.call('q1', true, jsonb_build_object('visit_at', to_char(pg_temp.at(1, '11:00') at time zone 'utc', 'YYYY-MM-DD"T"HH24:MI:SS"+00:00"'), 'name', 'Asha'), '2 hours'), pg_temp.kept('q1', '+0092000009'),
       pg_temp.call('q2', true, jsonb_build_object('visit_at', to_char(pg_temp.at(1, '12:00') at time zone 'utc', 'YYYY-MM-DD"T"HH24:MI:SS"+00:00"'), 'follow_up', 'question'), '1 hour'), pg_temp.kept('q2', '+0092000009'), pg_temp.call('q3');
select is(pg_temp.know('+0092000009', '{asked,1,name}') || pg_temp.know('+0092000009', '{asked,1,id}') || pg_temp.know('+0092000009', '{one}'), 'Asha' || tests.rid('q1') || 'true', 'F1 known by its number, also without a contact');
select is(pg_temp.close('q3', '+0092000001', 'q1'), 'gone', 'F2 not from another number');
select is(pg_temp.close('q3', '+0092000009', 'q1'), 'closed', 'F3 the older wish leaves Today');
select ok((select handled_at is not null from public.phone_calls where id = tests.rid('q1')) and (select caller_phone is null from public.call_back_numbers where call_id = tests.rid('q1')), 'F4 handled, and its number is not kept longer');
select is(pg_temp.close('q3', '+0092000009', 'q1') || pg_temp.close('q3', '+0092000009', 'q2'), 'gonekept', 'F5 once; a call that owes something else stays');

select is(position('workspace.visit_change_requests' in pg_get_functiondef('app.erase_tenant(public.erasure_requests)'::regprocedure)) > 0, true, 'G1 gone with the workspace');
-- a person's erasure takes what they wanted changed, and nobody else's
select ok((select count(*) > 0 from workspace.visit_change_requests q join public.store_visits v on v.id = q.visit_id where v.contact_id = tests.rid('p1')), 'setup: this person has some');
create temp table others as select q.id from workspace.visit_change_requests q join public.store_visits v on v.id = q.visit_id where v.contact_id <> tests.rid('p1');
select ok((select count(*) > 0 from others), 'setup: and others have some');
select tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, tests.rid('p1'), jsonb_build_object('version', 1, 'phone', md5('p1') || md5('1p'))::text));
select ok(pg_temp.sc('a_owner', format($q$select public.request_erasure(%L, %L, 'contact', %L)::text$q$, tests.rid('er1'), tests.tid('a'), tests.rid('p1')), 'aal2') not like 'ERR%', 'setup: an erasure is asked for');
select is(pg_temp.sc('a_owner', format($q$select public.execute_erasure(%L, false) ->> 'status'$q$, tests.rid('er1')), 'aal2'), 'executed', 'setup: and done');
select is((select count(*)::int from workspace.visit_change_requests q join public.store_visits v on v.id = q.visit_id where v.contact_id = tests.rid('p1')), 0, 'G2 gone with the person');
select is((select count(*)::int from workspace.visit_change_requests where id in (select id from others)), (select count(*)::int from others), 'G3 the others'' stay');
-- the workspace's erasure deletes the rows of that workspace only, and counts them
create temp table left_a as select count(*)::int as n from workspace.visit_change_requests where tenant_id = tests.tid('a');
select ok(pg_temp.sc('a_owner', format($q$select public.request_erasure(%L, %L, 'tenant')::text$q$, tests.rid('et'), tests.tid('a')), 'aal2') not like 'ERR%', 'setup: the workspace erasure is asked for');
update public.erasure_requests set execute_after = now() - interval '1 minute' where id = tests.rid('et');
create temp table res as select pg_temp.sc('a_owner', format($q$select public.execute_erasure(%L, false)::text$q$, tests.rid('et')), 'aal2') as r;
select is((select r::jsonb ->> 'status' from res), 'executed', 'setup: and it runs');
select is((select count(*)::int from workspace.visit_change_requests where tenant_id = tests.tid('a')), 0, 'G4 none is left');
select is((select (r::jsonb -> 'counts' ->> 'visit_change_requests.deleted')::int from res), (select n from left_a), 'G5 and they are counted');
select * from finish();
rollback;
