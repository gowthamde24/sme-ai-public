-- "Book this visit" from an incoming call (migration 20261231998690, 22 Dec 2026): ONE press by Owner, Admin or Sales finds or makes the contact and the lead from the number kept for the call
-- and saves the visit (every check of visit_book); no consent, no arrival, nothing sent; the call is marked handled only when the visit was all it owed; a finished call still never changes otherwise.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.open_gate('a');
select app.operator_register_scheduler('Outsider@test.local');

-- the visits clock: a Monday, 11:00 India time (default hours 10:00-20:30, 30-minute slots, two at once)
create function pg_temp.pin(p_instant timestamptz) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant::text);
end $fn$;
select pg_temp.pin('2026-11-02T11:00:00+05:30');

create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin
  perform tests.as_aal('aal1');
  return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.priv(p_sql text) returns text language plpgsql as $$
begin execute p_sql; return 'ok'; exception when others then return 'ERR:' || sqlstate; end $$;
-- one press: the answer as JSON text, or 'ERR:<sqlstate>'
create function pg_temp.book(p_user text, p_call text, p_date date, p_slot text, p_name text default null, p_tenant text default 'a', p_keys jsonb default null, p_also jsonb default null) returns text language sql as $$
  select pg_temp.q(p_user, format($q$select public.call_visit_book(%L, %L, %L, %L::time, %L, %L::jsonb, %L::jsonb)::text$q$, tests.tid(p_tenant), tests.rid(p_call), p_date, p_slot, p_name, p_keys::text, p_also::text)) $$;
create function pg_temp.state(p_call text) returns jsonb language sql as $$
  select (select x from jsonb_array_elements(tests.scalar_as(tests.uid('a_owner'), format($q$select public.call_visit_state_for(%L, array[%L]::uuid[])::text$q$, tests.tid('a'), tests.rid(p_call)))::jsonb) x) $$;
create function pg_temp.vid(p_call text) returns uuid language sql as $$
  select extensions.uuid_generate_v5(extensions.uuid_ns_url(), 'sme-ai-appointment-call:' || tests.tid('a')::text || ':' || tests.rid(p_call)::text) $$;
create function pg_temp.j(p_json text, p_key text) returns text language sql as $$ select case when p_json like 'ERR:%' then p_json else (p_json::jsonb) ->> p_key end $$;
create function pg_temp.keep(p_call text, p_phone text) returns text language sql as $$
  select tests.scalar_as(tests.uid('outsider'), format($q$select public.phone_call_back_number_record(%L, %L, %L) ->> 'kept'$q$, tests.tid('a'), tests.rid(p_call), p_phone)) $$;
create function pg_temp.number_of(p_call text) returns text language sql as $$
  select coalesce((select coalesce(caller_phone, 'emptied') from public.call_back_numbers where call_id = tests.rid(p_call)), 'none') $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select md5(p) || md5(p || 'x') $$;

-- the calls (all finished, incoming, real unless said otherwise)
insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, end_reason, category, captured, answered_at, ended_at)
values (tests.rid('k1'), tests.tid('a'), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'completed', 'goodbye', 'visit_booked', '{"name": "Ravi Fake", "visit_day": "Tuesday"}', now() - interval '3 minutes', now() - interval '2 minutes'),
       (tests.rid('k2'), tests.tid('a'), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'completed', 'goodbye', null, '{"name": "Somebody Else", "visit_time": "evening"}', now() - interval '3 minutes', now() - interval '2 minutes'),
       (tests.rid('k3'), tests.tid('a'), 'inbound', 'voicelink', true, 'inbound', 'te', true, 'completed', 'goodbye', null, '{"visit_day": "Tuesday"}', now() - interval '3 minutes', now() - interval '2 minutes'),
       (tests.rid('k4'), tests.tid('a'), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'completed', 'goodbye', null, '{"visit_day": "Tuesday"}', now() - interval '3 minutes', now() - interval '2 minutes'),
       (tests.rid('k5'), tests.tid('a'), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'completed', 'goodbye', null, '{"visit_day": "Tuesday"}', now() - interval '3 minutes', now() - interval '2 minutes'),
       (tests.rid('k6'), tests.tid('a'), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'completed', 'handover', null, '{"visit_time": "after 4"}', now() - interval '3 minutes', now() - interval '2 minutes'),
       (tests.rid('k7'), tests.tid('a'), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'completed', 'goodbye', null, '{"visit_day": "Wednesday"}', now() - interval '3 minutes', now() - interval '2 minutes'),
       (tests.rid('k8'), tests.tid('a'), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'in_progress', null, null, '{}', now() - interval '1 minute', null),
       (tests.rid('k9'), tests.tid('a'), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'completed', 'goodbye', null, '{"visit_day": "Friday"}', now() - interval '3 minutes', now() - interval '2 minutes'),
       (tests.rid('k10'), tests.tid('a'), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'completed', 'goodbye', null, '{"visit_day": "Friday", "follow_up": "asked_to_be_called"}', now() - interval '3 minutes', now() - interval '2 minutes'),
       -- asked for a person and hung up: only captured.handover (end_reason is not handover)
       (tests.rid('k11'), tests.tid('a'), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'completed', 'goodbye', 'call_back_later', '{"visit_day": "Friday", "handover": "asked for a person"}', now() - interval '3 minutes', now() - interval '2 minutes'),
       -- a visit time and "call me later" without a time: only the category
       (tests.rid('k12'), tests.tid('a'), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'completed', 'goodbye', 'call_back_later', '{"visit_at": "2026-11-03T18:00:00+05:30"}', now() - interval '3 minutes', now() - interval '2 minutes'),
       (tests.rid('k14'), tests.tid('a'), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'completed', 'goodbye', 'do_not_call', '{"visit_day": "Friday"}', now() - interval '3 minutes', now() - interval '2 minutes'),
       (tests.rid('k15'), tests.tid('a'), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'completed', 'goodbye', null, '{"visit_day": "Friday"}', now() - interval '3 minutes', now() - interval '2 minutes'),
       (tests.rid('k16'), tests.tid('a'), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'completed', 'goodbye', null, '{"visit_day": "Friday", "name": "Back Again"}', now() - interval '3 minutes', now() - interval '2 minutes'),
       (tests.rid('k17'), tests.tid('a'), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'completed', 'goodbye', null, '{"visit_day": "Friday"}', now() - interval '3 minutes', now() - interval '2 minutes'),
       (tests.rid('k19'), tests.tid('a'), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'completed', 'goodbye', 'visit_booked', '{"visit_at": "2026-11-06T11:00:00+05:30"}', now() - interval '3 minutes', now() - interval '2 minutes'),
       (tests.rid('k20'), tests.tid('a'), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'completed', 'goodbye', 'visit_booked', '{"visit_day": "Saturday"}', now() - interval '3 minutes', now() - interval '2 minutes');
insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, simulated, purpose, language, ai_disclosed, state, end_reason, category, captured, answered_at, ended_at, callback_at)
values (tests.rid('k13'), tests.tid('a'), 'inbound', 'voicelink', false, false, 'inbound', 'te', true, 'completed', 'goodbye', 'visit_booked', '{"visit_day": "Friday"}', now() - interval '3 minutes', now() - interval '2 minutes', now() + interval '1 day'),
       (tests.rid('k18'), tests.tid('a'), 'inbound', 'voicelink', false, true, 'inbound', 'te', true, 'completed', 'goodbye', null, '{"visit_day": "Friday"}', now() - interval '3 minutes', now() - interval '2 minutes', null);
select is(pg_temp.keep('k1', '+00987650001'), 'true', 'setup: k1 number kept');
select is(pg_temp.keep('k2', '+009000000001'), 'true', 'setup: k2 number kept (the number of the seeded contact a)');
select is(pg_temp.keep('k3', '+00987650003'), 'true', 'setup: k3 number kept');
select is(pg_temp.keep('k5', '+00987650005'), 'true', 'setup: k5 number kept');
select is(pg_temp.keep('k6', '+00987650006'), 'true', 'setup: k6 number kept');
select is(pg_temp.keep('k7', '+00987650007'), 'true', 'setup: k7 number kept');
select is(pg_temp.keep('k8', '+00987650008'), 'true', 'setup: k8 number kept');
select is(pg_temp.keep('k9', '+00987650009'), 'true', 'setup: k9 number kept');
select is(pg_temp.keep('k10', '+00987650010'), 'true', 'setup: k10 number kept');
select is(pg_temp.keep('k11', '+00987650011'), 'true', 'setup: k11 number kept');
select is(pg_temp.keep('k12', '+00987650012'), 'true', 'setup: k12 number kept');
select is(pg_temp.keep('k13', '+00987650013'), 'true', 'setup: k13 number kept');
select is(pg_temp.keep('k15', '+00987650015'), 'true', 'setup: k15 number kept');
select is(pg_temp.keep('k16', '+00987650016'), 'true', 'setup: k16 number kept');
select is(pg_temp.keep('k17', '+00987650017'), 'true', 'setup: k17 number kept');
select is(pg_temp.keep('k18', '+00987650018'), 'true', 'setup: k18 number kept');
select is(pg_temp.keep('k19', '+00987650019'), 'true', 'setup: k19 number kept');
select is(pg_temp.keep('k20', '+00987650020'), 'true', 'setup: k20 number kept');
update public.call_back_numbers set on_do_not_call = true where call_id = tests.rid('k5');
update public.call_back_numbers set created_at = now() - interval '15 days' where call_id = tests.rid('k17');
-- a contact who asked us to stop (k15's number); an erased and an archived contact with k16's number
insert into public.contacts (id, tenant_id, company_id, full_name, phone, suppressed_at, suppression_reason) values (tests.rid('stopped_c'), tests.tid('a'), tests.rid('a_company'), 'Stopped Person', '+00 98765 0015', now(), 'opted_out');
insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid('erased_c'), tests.tid('a'), tests.rid('a_company'), 'erased', '+00 98765 0016');
alter table public.contacts disable trigger contacts_guard_erased;   -- as in 114_dm_outcomes: an erased contact can only be made this way (the guard refuses erased_at on insert)
update public.contacts set erased_at = now() where id = tests.rid('erased_c');
alter table public.contacts enable trigger contacts_guard_erased;
insert into public.contacts (id, tenant_id, company_id, full_name, phone, archived_at) values (tests.rid('archived_c'), tests.tid('a'), tests.rid('a_company'), 'Old Card', '+00 98765 0016', now());

-- A. who may press
select is(pg_temp.book('a_viewer', 'k1', '2026-11-03', '15:00'), 'ERR:42501', 'A1 not a Viewer');
select is(pg_temp.book('b_owner', 'k1', '2026-11-03', '15:00'), 'ERR:42501', 'A2 not another workspace''s Owner (with their own workspace id)');
select is(pg_temp.book('b_owner', 'k1', '2026-11-03', '15:00', null, 'b'), 'ERR:23503', 'A3 nor with theirs: the call is not in their workspace');
select is(pg_temp.priv(format($q$select public.call_visit_book(%L, %L, '2026-11-03', '15:00')$q$, tests.tid('a'), tests.rid('k1'))), 'ERR:42501', 'A4 nobody signed in');

-- B. what may not be booked
select is(pg_temp.book('a_owner', 'k3', '2026-11-03', '15:00'), 'ERR:SM516', 'B1 a test call: test_call');
select is(pg_temp.book('a_owner', 'k4', '2026-11-03', '15:00'), 'ERR:SM517', 'B2 no number kept: no_number');
select is(pg_temp.book('a_owner', 'k5', '2026-11-03', '15:00'), 'ERR:SM518', 'B3 a number marked do-not-call: do_not_call');
insert into suppression.key_events (tenant_id, kind, key_hmac, key_version, event, reason) values (tests.tid('a'), 'phone', pg_temp.h('k9-number'), 1, 'suppressed', 'opted_out');
select is(pg_temp.book('a_owner', 'k9', '2026-11-03', '15:00', null, 'a', jsonb_build_object('version', 1, 'phone', pg_temp.h('k9-number'))), 'ERR:SM518', 'B4 a number whose key is on the do-not-call list: do_not_call');
select is(pg_temp.book('a_owner', 'k8', '2026-11-03', '15:00'), 'ERR:SM961', 'B5 a call still on: not yet');
select is(pg_temp.book('a_owner', 'k18', '2026-11-03', '15:00'), 'ERR:SM516', 'B5b a simulated call: test_call');
select is(pg_temp.book('a_owner', 'k14', '2026-11-03', '15:00'), 'ERR:SM518', 'B5c a call that ended with "do not call": do_not_call');
select is(pg_temp.book('a_owner', 'k15', '2026-11-03', '15:00'), 'ERR:SM518', 'B5d the number''s contact asked us to stop: do_not_call');
select is(pg_temp.book('a_owner', 'k17', '2026-11-03', '15:00'), 'ERR:SM517', 'B5e a number older than 14 days: no_number');
insert into suppression.key_events (tenant_id, kind, key_hmac, key_version, event, reason) values (tests.tid('a'), 'phone', pg_temp.h('k9-old-number'), 1, 'suppressed', 'opted_out');
select is(pg_temp.book('a_owner', 'k9', '2026-11-03', '15:00', null, 'a', jsonb_build_object('version', 2, 'phone', pg_temp.h('k9-new')), jsonb_build_object('phone', jsonb_build_array(pg_temp.h('k9-old-number')))), 'ERR:SM518',
          'B5f a stop recorded under the previous key version still counts');
select is(pg_temp.book('a_owner', 'k9', '2026-11-03', '15:00', null, 'a', null, '{"phone": []}'::jsonb), 'ERR:22023', 'B5g previous keys without current ones are refused');
select is(pg_temp.book('a_owner', 'k1', '2026-11-03', '15:00', repeat('x', 121)), 'ERR:22023', 'B6 a name longer than 120 characters');
select is(pg_temp.book('a_owner', 'k1', '2026-11-03', '15:00', null, 'a', '{"version": 1, "email": "x"}'::jsonb), 'ERR:22023', 'B7 keys that are not a phone''s');
select is((select count(*)::text from public.contacts where tenant_id = tests.tid('a') and app.phone_norm(phone) in (app.phone_norm('+00987650003'), app.phone_norm('+00987650005'), app.phone_norm('+00987650009'))), '0',
          'B8 a refusal leaves no contact behind');

-- C. the visit's own checks go through unchanged (and roll everything back)
select is(pg_temp.book('a_sales', 'k7', '2026-11-01', '15:00'), 'ERR:SM514', 'C1 a past date: past');
select is(pg_temp.book('a_sales', 'k7', '2026-11-03', '15:10'), 'ERR:SM512', 'C2 not one of the day''s times: slot');
insert into public.store_settings (tenant_id, weekly_hours, closed_dates, max_parallel) values (tests.tid('a'), app.visit_default_hours(), array['2026-11-04']::date[], 1);
select is(pg_temp.book('a_sales', 'k7', '2026-11-04', '15:00'), 'ERR:SM511', 'C3 a closed date: closed');
select ok(pg_temp.q('a_owner', format($q$select public.visit_book(%L, %L, %L, '2026-11-05', '12:00', 1, null, null, null, 'staff')::text$q$, tests.rid('other_visit'), tests.tid('a'), tests.rid('a_lead'))) not like 'ERR:%', 'C4 setup: the only place at 12:00 on the 5th is taken');
select is(pg_temp.book('a_sales', 'k7', '2026-11-05', '12:00'), 'ERR:SM513', 'C5 the time is full: full');
select is((select count(*)::text from public.contacts where tenant_id = tests.tid('a') and app.phone_norm(phone) = app.phone_norm('+00987650007')), '0', 'C6 nothing of the failed presses stayed (one transaction)');
select is((select (contact_id is null and lead_id is null and handled_at is null)::text from public.phone_calls where id = tests.rid('k7')), 'true', 'C7 the call is as it was');
select is(pg_temp.number_of('k7'), '+00987650007', 'C8 and its number is still kept');
update public.store_settings set max_parallel = 2, closed_dates = '{}' where tenant_id = tests.tid('a');

-- D. a new caller: a contact and a lead are made; no consent, no arrival; the call is done
create temp table t_k1 (j jsonb);
grant all on t_k1 to public;
insert into t_k1 select pg_temp.book('a_sales', 'k1', '2026-11-03', '15:00')::jsonb;
select is((select j ->> 'replayed' from t_k1), 'false', 'D1 booked');
select is((select v.status || '/' || v.source || '/' || to_char(v.starts_at at time zone 'Asia/Kolkata', 'YYYY-MM-DD HH24:MI') from public.store_visits v where v.id = ((select j #>> '{visit,id}' from t_k1))::uuid),
          'booked/staff/2026-11-03 15:00', 'D2 a booked staff visit at that time (booked: no reminder goes)');
select is((select v.id from public.store_visits v where v.id = ((select j #>> '{visit,id}' from t_k1))::uuid),
          extensions.uuid_generate_v5(extensions.uuid_ns_url(), 'sme-ai-appointment-call:' || tests.tid('a')::text || ':' || tests.rid('k1')::text), 'D3 the call''s one stable visit id (the same as the assistant''s)');
select is((select full_name || '|' || phone from public.contacts where id = ((select j ->> 'contact_id' from t_k1))::uuid), 'Ravi Fake|+00987650001', 'D4 a new contact with the name the caller gave and the kept number');
select is((select source from public.leads where id = ((select j ->> 'lead_id' from t_k1))::uuid), 'phone_call', 'D5 its lead says phone_call');
select is((select contact_id::text from public.leads where id = ((select j ->> 'lead_id' from t_k1))::uuid), (select j ->> 'contact_id' from t_k1), 'D6 the lead is the contact''s');
select is((select count(*)::text from public.consent_events where contact_id = ((select j ->> 'contact_id' from t_k1))::uuid), '0', 'D7 NO consent recorded');
select is((select whatsapp_consent::text || '/' || phone_consent::text from public.contacts where id = ((select j ->> 'contact_id' from t_k1))::uuid), 'unknown/unknown', 'D8 the contact''s consent stays unknown');
select is((select count(*)::text from public.lead_arrivals where lead_id = ((select j ->> 'lead_id' from t_k1))::uuid), '0', 'D9 NO lead_arrivals row');
select ok((select notes like '%Booked from an incoming call on %' from public.lead_profiles where lead_id = ((select j ->> 'lead_id' from t_k1))::uuid), 'D10 the lead''s note says where it came from');
select is((select contact_id::text || '|' || lead_id::text from public.phone_calls where id = tests.rid('k1')), (select (j ->> 'contact_id') || '|' || (j ->> 'lead_id') from t_k1), 'D11 the call now points at them');
select is((select (handled_at is not null)::text from public.phone_calls where id = tests.rid('k1')), 'true', 'D12 the visit was all it owed: the call is done');
select is(pg_temp.number_of('k1'), 'emptied', 'D13 and its number is emptied');
select is(coalesce(current_setting('app.call_visit_book', true), ''), '', 'D14 the mark is gone once the press returns');
select is((select count(*)::text from public.outbox_messages where lead_id = ((select j ->> 'lead_id' from t_k1))::uuid), '0', 'D15 nothing queued for the caller');

-- E. the same press again; another time
select is(pg_temp.j(pg_temp.book('a_sales', 'k1', '2026-11-03', '15:00'), 'replayed'), 'true', 'E1 the same press again replays (the number is gone, the visit is there)');
select is(pg_temp.j(pg_temp.book('a_owner', 'k1', '2026-11-03', '15:00'), 'contact_id'), (select j ->> 'contact_id' from t_k1), 'E2 with the same contact');
select is(pg_temp.book('a_owner', 'k1', '2026-11-03', '16:00'), 'ERR:SM519', 'E3 another time once booked: already_booked');
select is((select count(*)::text from public.store_visits where tenant_id = tests.tid('a') and lead_id = ((select j ->> 'lead_id' from t_k1))::uuid), '1', 'E4 still one visit');

-- F. a caller who is already a contact: found by the number; their saved name is never changed
create temp table t_k2 (j jsonb);
grant all on t_k2 to public;
insert into t_k2 select pg_temp.book('a_admin', 'k2', '2026-11-03', '16:00', 'Typed Name')::jsonb;
select is((select j ->> 'contact_id' from t_k2), tests.rid('a_contact')::text, 'F1 the existing contact (same number, other spelling)');
select is((select full_name from public.contacts where id = tests.rid('a_contact')), 'Contact a', 'F2 its name is kept');
select is((select j ->> 'lead_id' from t_k2), tests.rid('a_lead')::text, 'F3 and its open lead is used');
select is((select count(*)::text from public.contacts where tenant_id = tests.tid('a') and app.phone_norm(phone) = app.phone_norm('+009000000001')), '1', 'F4 no second contact');

-- G. the caller ALSO asked for a person or a call back: the call and its number stay open
select ok(pg_temp.book('a_owner', 'k6', '2026-11-03', '17:00') not like 'ERR:%', 'G1 booked (a hand-over call)');
select is((select (handled_at is null)::text from public.phone_calls where id = tests.rid('k6')), 'true', 'G2 the hand-over still needs a person: not done');
select is(pg_temp.number_of('k6'), '+00987650006', 'G3 and its number stays');
select ok(pg_temp.book('a_owner', 'k10', '2026-11-03', '17:30') not like 'ERR:%', 'G4 booked (a call that also asked to be called)');
select is((select (handled_at is null)::text from public.phone_calls where id = tests.rid('k10')), 'true', 'G5 the call back is still owed: not done');
select is(pg_temp.number_of('k10'), '+00987650010', 'G6 and its number stays');
select is((select full_name from public.contacts where id = (select contact_id from public.phone_calls where id = tests.rid('k10'))), 'Caller ending 010', 'G7 a caller who gave no name: "Caller ending" and three digits');

-- G2. everything else that still owes a call back keeps the call open
select ok(pg_temp.book('a_owner', 'k11', '2026-11-03', '18:30') not like 'ERR:%', 'G8 booked (asked for a person, then hung up: only captured.handover)');
select is((select (handled_at is null)::text from public.phone_calls where id = tests.rid('k11')) || '/' || pg_temp.number_of('k11'), 'true/+00987650011', 'G9 not done, the number stays');
select ok(pg_temp.book('a_owner', 'k12', '2026-11-03', '18:00') not like 'ERR:%', 'G10 booked (a visit time and "call me later")');
select is((select (handled_at is null)::text from public.phone_calls where id = tests.rid('k12')) || '/' || pg_temp.number_of('k12'), 'true/+00987650012', 'G11 not done, the number stays');
select ok(pg_temp.book('a_owner', 'k13', '2026-11-03', '19:00') not like 'ERR:%', 'G12 booked (a call back time was asked for)');
select is((select (handled_at is null)::text from public.phone_calls where id = tests.rid('k13')) || '/' || pg_temp.number_of('k13'), 'true/+00987650013', 'G13 not done, the number stays');

-- G3. erased and archived contacts with the number are skipped: a new one is made
select ok(pg_temp.book('a_owner', 'k16', '2026-11-03', '19:30') not like 'ERR:%', 'G14 booked');
select is((select full_name from public.contacts where id = (select contact_id from public.phone_calls where id = tests.rid('k16'))), 'Back Again', 'G15 a new contact, not the erased or the archived one');
select is((select (erased_at is not null)::text || '/' || (archived_at is not null)::text from public.contacts where id = tests.rid('erased_c')) || '|' ||
          (select full_name || '/' || (archived_at is not null)::text from public.contacts where id = tests.rid('archived_c')), 'true/false|Old Card/true', 'G16 they are left as they were');

-- G4. a visit the assistant already made for the call (the same stable id): the press replays it
insert into public.store_visits (id, tenant_id, lead_id, contact_id, visit_date, starts_at, ends_at, request_sha256, created_by, source)
values (pg_temp.vid('k19'), tests.tid('a'), tests.rid('a_lead'), tests.rid('a_contact'), '2026-11-06', '2026-11-06T11:00:00+05:30', '2026-11-06T11:30:00+05:30', repeat('6', 64), tests.uid('a_owner'), 'assistant');
select is(pg_temp.j(pg_temp.book('a_owner', 'k19', '2026-11-06', '11:00'), 'replayed'), 'true', 'G17 the same time: replayed, nothing new');
select is(pg_temp.book('a_owner', 'k19', '2026-11-06', '12:00'), 'ERR:SM519', 'G18 another time: already_booked');
select is(pg_temp.state('k19') ->> 'visit_id', pg_temp.vid('k19')::text, 'G19 the screens see the assistant''s visit as the call''s');

-- G5. a cancelled visit is never "booked", and the press says so
select ok(pg_temp.book('a_owner', 'k20', '2026-11-07', '11:00') not like 'ERR:%', 'G20 booked');
update public.store_visits set status = 'cancelled', closed_at = now(), cancel_reason = 'x' where id = pg_temp.vid('k20');
select is(pg_temp.book('a_owner', 'k20', '2026-11-07', '11:00'), 'ERR:SM520', 'G21 pressed again after it was cancelled: visit_cancelled');
select is(pg_temp.book('a_owner', 'k20', '2026-11-07', '12:00'), 'ERR:SM520', 'G22 also at another time (one visit per call: book again in Visits)');
select is(pg_temp.state('k20') ->> 'visit_status', 'cancelled', 'G23 the screens see it is cancelled');

-- G6. what an alert is told: only an outcome whose source is a phone call says whether the call has a visit
insert into public.outcomes (id, tenant_id, contact_id, lead_id, kind, source_id, outcome, category, recorded_by_kind, ai_outcome, ai_category, occurred_at)
values (tests.rid('o_booked'), tests.tid('a'), tests.rid('a_contact'), tests.rid('a_lead'), 'call', tests.rid('k1'), 'positive', 'visit_booked', 'ai', 'positive', 'visit_booked', now()),
       (tests.rid('o_asked'), tests.tid('a'), tests.rid('a_contact'), tests.rid('a_lead'), 'call', tests.rid('k7'), 'positive', 'visit_booked', 'ai', 'positive', 'visit_booked', now()),
       (tests.rid('o_cancelled'), tests.tid('a'), tests.rid('a_contact'), tests.rid('a_lead'), 'call', tests.rid('k20'), 'positive', 'visit_booked', 'ai', 'positive', 'visit_booked', now()),
       (tests.rid('o_outreach'), tests.tid('a'), tests.rid('a_contact'), tests.rid('a_lead'), 'call', tests.rid('an_outreach_attempt'), 'positive', 'visit_booked', 'ai', 'positive', 'visit_booked', now());
select is(app.notify_event_data('call_outcome', 'outcome', tests.rid('o_booked'), tests.tid('a'), array['outcome']) ->> 'visit_linked', 'true', 'G24 a call with its visit: visit_linked true');
select is(app.notify_event_data('call_outcome', 'outcome', tests.rid('o_asked'), tests.tid('a'), array['outcome']) ->> 'visit_linked', 'false', 'G25 a call without one: false ("Visit asked for")');
select is(app.notify_event_data('call_outcome', 'outcome', tests.rid('o_cancelled'), tests.tid('a'), array['outcome']) ->> 'visit_linked', 'false', 'G26 a cancelled visit: false');
select is(app.notify_event_data('call_outcome', 'outcome', tests.rid('o_outreach'), tests.tid('a'), array['outcome']) ? 'visit_linked', false, 'G27 an outreach outcome (its source is the attempt): no word, the alert keeps today''s words');
select is(app.notify_event_data('call_outcome', 'outcome', tests.rid('o_outreach'), tests.tid('a'), array['outcome']) ->> 'category', 'visit_booked', 'G28 and its category is as before');

-- H. the screens' read
select is(pg_temp.q('a_sales', format($q$select (select x ->> 'visit_id' from jsonb_array_elements(public.call_visit_state_for(%L, array[%L, %L]::uuid[])) x where x ->> 'call_id' = %L)$q$,
                                      tests.tid('a'), tests.rid('k1'), tests.rid('k7'), tests.rid('k1'))), (select j #>> '{visit,id}' from t_k1), 'H1 a booked call shows its visit');
select is(pg_temp.q('a_sales', format($q$select (select (x ->> 'visit_id') is null and (x ->> 'has_number')::boolean from jsonb_array_elements(public.call_visit_state_for(%L, array[%L]::uuid[])) x)::text$q$,
                                      tests.tid('a'), tests.rid('k7'))), 'true', 'H2 an open call: no visit, a number kept');
select is(pg_temp.q('a_sales', format($q$select public.call_visit_state_for(%L, array[%L]::uuid[])::text$q$, tests.tid('a'), tests.rid('k7'))) like '%98765%', false, 'H3 never the number itself');
select is(pg_temp.q('a_viewer', format($q$select public.call_visit_state_for(%L, array[%L]::uuid[])::text$q$, tests.tid('a'), tests.rid('k7'))), 'ERR:42501', 'H4 not a Viewer');
select is(pg_temp.q('b_owner', format($q$select public.call_visit_state_for(%L, array[%L]::uuid[])::text$q$, tests.tid('a'), tests.rid('k7'))), 'ERR:42501', 'H5 not another workspace');

-- I. a finished call still never changes otherwise
select is(pg_temp.priv(format($q$update public.phone_calls set contact_id = %L where id = %L$q$, tests.rid('a_contact'), tests.rid('k4'))), 'ERR:SM961', 'I1 contact_id on a finished call, without the mark: refused');
select is(pg_temp.priv(format($q$update public.phone_calls set lead_id = %L where id = %L$q$, tests.rid('a_lead'), tests.rid('k4'))), 'ERR:SM961', 'I2 lead_id, without the mark: refused');
select is(pg_temp.priv(format($q$update public.phone_calls set summary = 'changed' where id = %L$q$, tests.rid('k4'))), 'ERR:SM961', 'I3 any other column: refused');
select set_config('app.call_visit_book', tests.rid('k4')::text, true);
select is(pg_temp.priv(format($q$update public.phone_calls set summary = 'changed' where id = %L$q$, tests.rid('k4'))), 'ERR:SM961', 'I4 even under the mark, another column is refused');
select is(pg_temp.priv(format($q$update public.phone_calls set lead_id = %L, summary = 'changed' where id = %L$q$, tests.rid('a_lead'), tests.rid('k4'))), 'ERR:SM961', 'I5 and so is the lead with another column');
select is(pg_temp.priv(format($q$update public.phone_calls set contact_id = %L where id = %L$q$, tests.rid('a_contact'), tests.rid('k5'))), 'ERR:SM961', 'I6 the mark of one call does not open another');
select is(pg_temp.priv(format($q$update public.phone_calls set contact_id = %L where id = %L$q$, tests.rid('a_contact'), tests.rid('k4'))), 'ok', 'I7 under the mark of THIS call, an empty contact_id may be filled');
select is(pg_temp.priv(format($q$update public.phone_calls set contact_id = null where id = %L$q$, tests.rid('k4'))), 'ERR:SM961', 'I8 but never emptied or changed again');
select set_config('app.call_visit_book', tests.rid('k1')::text, true);
select is(pg_temp.priv(format($q$update public.phone_calls set contact_id = %L where id = %L$q$, tests.rid('a_contact'), tests.rid('k1'))), 'ERR:SM961', 'I9 under the mark of THAT call, a filled contact_id is still never replaced');
select is(pg_temp.priv(format($q$update public.phone_calls set lead_id = %L where id = %L$q$, tests.rid('a_lead'), tests.rid('k1'))), 'ERR:SM961', 'I9b nor a filled lead_id');
select set_config('app.call_visit_book', '', true);
select ok((select position($q$set_config('app.call_visit_book', p_call_id::text, true)$q$ in prosrc) > 0 and position($q$set_config('app.call_visit_book', '', true)$q$ in prosrc) > 0
             from pg_proc where oid = 'public.call_visit_book(uuid, uuid, date, time, text, jsonb, jsonb)'::regprocedure),
          'I10 the mark is transaction-local (is_local true: it cannot outlive the transaction) and is cleared right after the one update');
select is((select count(*)::text from pg_proc p join pg_namespace s on s.oid = p.pronamespace where s.nspname = 'app' and p.proname = 'phone_calls_guard'
              and position('app.call_visit_book' in p.prosrc) > 0 and position('app.call_text_purge' in p.prosrc) > 0 and position('outreach_collected_at' in p.prosrc) > 0), '1',
          'I11 the guard kept every earlier door and has this one');

select * from finish();
rollback;
