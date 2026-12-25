-- A WhatsApp confirmation after a booking (migration 20261231998828): for every booking (assistant, call, a person of the business) one truthful message; everything about the person is decided in the database.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.seed_t008();
select tests.seed_t009();
select tests.open_gate('a');
select app.operator_register_scheduler('outsider@test.local');
update public.platform_flags set enabled = true where key = 'outbox_enabled';

create function pg_temp.pin(p_instant timestamptz) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant::text);
end $fn$;
create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.j(p text, k text) returns text language sql as $$ select case when p like 'ERR:%' then p else p::jsonb ->> k end $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select md5(p) || md5(p || 'x') $$;
-- a customer with a number; p_consent: WhatsApp permission on record
create function pg_temp.mk(p_label text, p_phone text, p_consent boolean default true) returns void language plpgsql as $$
begin
  insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid(p_label || '_c'), tests.tid('a'), tests.rid('a_company'), 'Ravi Test', p_phone);
  insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid(p_label), tests.tid('a'), tests.rid('a_company'), tests.rid(p_label || '_c'));
  perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, tests.rid(p_label || '_c'), jsonb_build_object('version', 1, 'phone', pg_temp.h(p_phone))::text));
  if p_consent then
    perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_consent(%L, %L, 'whatsapp', 'granted', 'explicit_consent', 'web_form', 'form:as')$q$, tests.tid('a'), tests.rid(p_label || '_c')));
  end if;
end $$;
create function pg_temp.writes(p_label text, p_at timestamptz) returns void language sql as $$
  insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via) values (gen_random_uuid(), tests.tid('a'), tests.rid(p_label), 'whatsapp', p_at, 'Hello', 'manual') $$;
create function pg_temp.book(p_visit text, p_lead text, p_slot text, p_send boolean default null, p_adv bigint default null, p_date date default '2026-11-04') returns text language sql as $$
  select pg_temp.sc('a_owner', format($q$select public.visit_book_choice(%L, %L, %L, %L, %L, 1, null, null, %L, 'staff', null, %L)::text$q$, tests.rid(p_visit), tests.tid('a'), tests.rid(p_lead), p_date, p_slot, p_adv, p_send)) $$;
create function pg_temp.due() returns jsonb language sql as $$ select pg_temp.sc('outsider', format($q$select public.scheduler_visit_confirmations_due(%L)::text$q$, tests.tid('a')))::jsonb $$;
create function pg_temp.is_due(p_visit text) returns boolean language sql as $$ select exists (select 1 from jsonb_array_elements(pg_temp.due()) x where x ->> 'visit_id' = tests.rid(p_visit)::text) $$;
create function pg_temp.send(p_visit text, p_msg text default null, p_user text default 'outsider') returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.scheduler_visit_confirmation_send(%L, %L, %L, %L, 'Your visit is confirmed for Wednesday. 12 Test Street', 'en')::text$q$,
    tests.tid('a'), tests.rid(p_visit), (select starts_at from public.store_visits where id = tests.rid(p_visit)), tests.rid(coalesce(p_msg, p_visit || '_m')))) $$;
create function pg_temp.v(p_visit text) returns public.store_visits language sql as $$ select * from public.store_visits where id = tests.rid(p_visit) $$;
create function pg_temp.o(p_msg text) returns public.outbox_messages language sql as $$ select * from public.outbox_messages where id = tests.rid(p_msg) $$;
create function pg_temp.preview(p_kind text, p_id uuid, p_user text default 'a_sales') returns text language sql as $$
  select pg_temp.sc(p_user, format('select public.visit_confirmation_preview(p_tenant_id => %L, %I => %L)::text', tests.tid('a'), p_kind, p_id)) $$;
create function pg_temp.ask(p_phone text) returns text language sql as $$
  select pg_temp.sc('outsider', format($q$select public.scheduler_visit_confirmation_ask(%L, %L, %L::jsonb)::text$q$, tests.tid('a'), p_phone, jsonb_build_object('version', 1, 'phone', pg_temp.h(p_phone))::text)) $$;
create function pg_temp.template(p_name text, p_lang text, p_body text, p_status text default 'approved') returns void language sql as $$
  insert into integrations.wa_templates (id, tenant_id, name, language, category, purpose, body, status) values (gen_random_uuid(), tests.tid('a'), p_name, p_lang, 'utility', 'visit', p_body, p_status) $$;

select pg_temp.pin('2026-11-02T11:00:00+05:30');   -- a Monday, 11:00 India time
insert into workspace.profiles (tenant_id, address_line, town) values (tests.tid('a'), '12 Test Street', 'Testville') on conflict (tenant_id) do update set address_line = excluded.address_line, town = excluded.town;

-- A. the setting
select is(pg_temp.sc('a_owner', format($q$select public.visit_confirmation_setting_get(%L)::text$q$, tests.tid('a')))::jsonb, '{"visit_confirmation_enabled": true, "visit_confirmation_blocked_by": "whatsapp_not_connected"}'::jsonb, 'A1 the default is yes, and the screen can say why nothing goes yet');
select is(pg_temp.sc('a_sales', format($q$select public.visit_confirmation_setting_get(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'A2 Owner and Admin read it');
select is(pg_temp.sc('a_admin', format($q$select public.visit_confirmation_setting_set(%L, false)::text$q$, tests.tid('a'))), 'ERR:42501', 'A3 the Owner changes it');
select is(pg_temp.sc('a_owner', format($q$select public.visit_confirmation_setting_set(%L, null)::text$q$, tests.tid('a'))), 'ERR:22023', 'A4 yes or no');
select is(pg_temp.sc('b_owner', format($q$select public.visit_confirmation_setting_set(%L, false)::text$q$, tests.tid('a'))), 'ERR:42501', 'A5 not another business');
select is((pg_temp.sc('a_owner', format($q$select public.scheduler_settings_get(%L)::text$q$, tests.tid('a')))::jsonb) ? 'visit_confirmation_enabled', false, 'A6 the old settings answer has no new field');

-- B. who may
select pg_temp.mk('c1', '+00987651001');
select is(pg_temp.due(), '[]'::jsonb, 'B1 automatic sending off: nothing is due');
insert into public.outbox_settings (tenant_id, auto_send_enabled, per_customer_daily_limit, quiet_start_hour, quiet_end_hour, updated_by) values (tests.tid('a'), true, 5, 21, 9, tests.uid('a_owner')) on conflict (tenant_id) do update set auto_send_enabled = true;
select is(pg_temp.sc('a_owner', format($q$select public.scheduler_visit_confirmations_due(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'B2 only the worker reads the list');
select is(pg_temp.j(pg_temp.book('v1', 'c1', '11:00'), 'status'), 'booked', 'B3 a person of the business books');
select is(pg_temp.send('v1', null, 'a_owner'), 'ERR:42501', 'B4 only the worker sends');

-- C. WhatsApp not connected, no approved first message
select ok(pg_temp.is_due('v1'), 'C1 it is due');
select is(pg_temp.j(pg_temp.preview('p_lead_id', tests.rid('c1')), 'reason'), 'not_connected', 'C2 before saving, the screen says why no message goes');
select is(pg_temp.j(pg_temp.send('v1'), 'reason'), 'not_connected', 'C3 nothing goes');
select is((pg_temp.v('v1')).status, 'booked', 'C4 the visit stays as the person left it: no message, nothing "confirmed"');
select is(pg_temp.is_due('v1'), false, 'C5 and nobody tries again for this time');
select is((select count(*)::int from public.outbox_messages where lead_id = tests.rid('c1')), 0, 'C6 no message row was made');
insert into integrations.whatsapp_accounts (tenant_id, waba_id, phone_number_id, token_ref, status) values (tests.tid('a'), '1234567890', '9876543210', 'WA_TOKEN_A', 'active');
select pg_temp.book('v2', 'c1', '11:30');
select is(pg_temp.j(pg_temp.send('v2'), 'reason'), 'first_message_not_approved', 'C7 outside the 24 hours and no approved template');
select is(pg_temp.j(pg_temp.preview('p_visit_id', tests.rid('v2')), 'reason'), 'first_message_not_approved', 'C8 the visit''s page can say why');

-- D. outside the window: the approved template with THIS visit's time and the address
select pg_temp.template('visit_confirmation', 'en', 'Hello {{1}}, thank you! Your visit to {{2}} on {{3}} is confirmed. We look forward to seeing you.');
select pg_temp.book('v3', 'c1', '15:00');
select is(pg_temp.preview('p_lead_id', tests.rid('c1'))::jsonb, '{"when": "now", "reason": null, "ticked": true, "will_send": true}'::jsonb, 'D1 the screen shows that a message will go');
select is(pg_temp.j(pg_temp.send('v3'), 'by'), 'template', 'D2 it goes as the template');
select is((pg_temp.o('v3_m')).body, 'Hello Ravi, thank you! Your visit to ' || (select name from public.tenants where id = tests.tid('a')) || ', 12 Test Street, Testville on Wed 04 Nov, 03:00 PM is confirmed. We look forward to seeing you.', 'D3 the words: the business, where, and the time of this visit (not of an earlier one)');
select is((pg_temp.o('v3_m')).status || '/' || (pg_temp.o('v3_m')).category || '/' || (pg_temp.o('v3_m')).source, 'queued/visit/system', 'D4 queued');
select is((app.wa_send_context(pg_temp.o('v3_m'), app.outbox_now()) #>> '{template,variables,2}'), 'Wed 04 Nov, 03:00 PM', 'D5 the sender will use exactly these values');
select is((pg_temp.v('v3')).status || '/' || (pg_temp.v('v3')).confirmation_result, 'confirmed/sent', 'D6 the visit is confirmed');
select is(pg_temp.is_due('v3'), false, 'D7 once');
select is(pg_temp.j(pg_temp.send('v3', 'other'), 'status'), 'skipped', 'D8 a second worker sends nothing');
select is(pg_temp.j(pg_temp.preview('p_visit_id', tests.rid('v3')), 'when'), 'done', 'D9 and the visit''s page says it is done');

-- E. unticked, and the business's own setting
select pg_temp.book('v4', 'c1', '15:30', false);
select is(pg_temp.j(pg_temp.send('v4'), 'reason'), 'unticked', 'E1 unticked for this visit: nothing goes');
select pg_temp.sc('a_owner', format($q$select public.visit_confirmation_setting_set(%L, false)::text$q$, tests.tid('a')));
select pg_temp.book('v5', 'c1', '16:00');
select is(pg_temp.j(pg_temp.send('v5'), 'reason'), 'off', 'E2 the setting is off');
select is(pg_temp.j(pg_temp.preview('p_lead_id', tests.rid('c1')), 'ticked') || pg_temp.j(pg_temp.preview('p_lead_id', tests.rid('c1')), 'will_send'), 'falsetrue', 'E3 the box is empty at first, but it could be ticked');
select pg_temp.book('v6', 'c1', '16:30', true);
select is(pg_temp.j(pg_temp.send('v6'), 'result'), 'sent', 'E4 ticked for this one: it goes');
select is(pg_temp.j(pg_temp.ask('+00987651099'), 'reason'), 'off', 'E5 with the setting off the phone does not ask');
select pg_temp.sc('a_owner', format($q$select public.visit_confirmation_setting_set(%L, true)::text$q$, tests.tid('a')));

-- F. people who get nothing
select pg_temp.mk('n1', '+00987651002', false);
select pg_temp.book('f1', 'n1', '11:00');
select is(pg_temp.j(pg_temp.send('f1'), 'reason'), 'no_permission', 'F1 no WhatsApp permission');
select pg_temp.mk('n2', '+914000000000');
select pg_temp.book('f2', 'n2', '11:30');
select is(pg_temp.j(pg_temp.send('f2'), 'reason'), 'no_mobile', 'F2 a landline');
select pg_temp.mk('n3', '+00987651003');
select pg_temp.book('f3', 'n3', '12:00');
insert into suppression.key_events (tenant_id, kind, key_hmac, key_version, event, reason) values (tests.tid('a'), 'phone', pg_temp.h('+00987651003'), 1, 'suppressed', 'opted_out');
select is(pg_temp.j(pg_temp.send('f3'), 'reason'), 'stopped', 'F3 the do-not-contact list');
select pg_temp.mk('n4', '+00987651004');
select pg_temp.book('f4', 'n4', '12:30');
insert into workspace.ignored_numbers (tenant_id, phone_hmac, key_version, last3, request_id, result, seq_before, erased_contacts, stop_before) values (tests.tid('a'), pg_temp.h('+00987651004'), 1, '004', gen_random_uuid(), '{}', 0, '{}', false);
select is(pg_temp.j(pg_temp.send('f4'), 'reason'), 'not_customer', 'F4 "Not a customer"');
select pg_temp.mk('n5', '+00987651005');
select pg_temp.book('f5', 'n5', '13:00', null, 50000);
select is(pg_temp.j(pg_temp.send('f5'), 'reason'), 'advance', 'F5 an advance was asked for: a person writes that message');
select is((select count(*)::int from public.outbox_messages where lead_id in (tests.rid('n1'), tests.rid('n2'), tests.rid('n3'), tests.rid('n4'), tests.rid('n5'))), 0, 'F6 none of them has a message');

-- G. the open window: free words, at night too; outside it the night waits
select pg_temp.mk('w1', '+00987651006', false);
select pg_temp.writes('w1', '2026-11-02T20:30:00+05:30');
select pg_temp.mk('w2', '+00987651007');
select pg_temp.pin('2026-11-02T22:10:00+05:30');
select pg_temp.book('g1', 'w1', '10:00');
select pg_temp.book('g2', 'w2', '10:30');
select is(pg_temp.is_due('g1')::text || pg_temp.is_due('g2')::text, 'truefalse', 'G1 at 22:10 only the customer who wrote today is due');
select is(pg_temp.j(pg_temp.preview('p_lead_id', tests.rid('w2')), 'when'), 'morning', 'G2 the screen says: in the morning');
select is(pg_temp.j(pg_temp.send('g1'), 'by'), 'chat', 'G3 free words in the open chat');
select is((pg_temp.o('g1_m')).status || '/' || (pg_temp.o('g1_m')).category || '/' || ((pg_temp.o('g1_m')).scheduled_for <= app.outbox_now())::text, 'queued/reply_to_inbound/true', 'G4 now, not at nine; the address is no reason to hold it');
select is(pg_temp.j(pg_temp.send('g2'), 'status'), 'skipped', 'G5 the other one waits');
select pg_temp.pin('2026-11-03T09:05:00+05:30');
select is(pg_temp.is_due('g2'), true, 'G6 and is due in the morning');
select is(pg_temp.j(pg_temp.send('g2'), 'by'), 'template', 'G7 as a template');

-- H. moved and cancelled
select pg_temp.sc('a_owner', format($q$select public.visit_change(%L, %L, '2026-11-05', '12:00', null, null, null, null)::text$q$, tests.tid('a'), tests.rid('g2')));
select is((pg_temp.o('g2_m')).status, 'blocked', 'H1 moved before it went: the old time does not go');
select is((pg_temp.v('g2')).status || '/' || coalesce((pg_temp.v('g2')).confirmation_result, 'none'), 'booked/none', 'H2 it is a booking to confirm again');
select is(pg_temp.is_due('g2'), true, 'H3 due again');
select is(pg_temp.j(pg_temp.send('g2', 'g2_m2'), 'result'), 'sent', 'H4 the new time goes');
select ok((pg_temp.o('g2_m2')).body like '%Thu 05 Nov, 12:00 PM%', 'H5 with the new time');
select pg_temp.sc('a_owner', format($q$select public.visit_step(%L, %L, 'cancel', null)::text$q$, tests.tid('a'), tests.rid('g2')));
select is((pg_temp.v('g2')).status || '/' || (pg_temp.o('g2_m2')).status, 'cancelled/blocked', 'H6 cancelled before it went: it does not go');
update public.outbox_messages set status = 'sent', sent_at = app.outbox_now(), adapter = 'fake', adapter_message_id = 'z' where id = tests.rid('g1_m');
select pg_temp.sc('a_owner', format($q$select public.visit_change(%L, %L, '2026-11-05', '12:30', null, null, null, null)::text$q$, tests.tid('a'), tests.rid('g1')));
select is((select x ->> 'moved' from jsonb_array_elements(pg_temp.due()) x where x ->> 'visit_id' = tests.rid('g1')::text), 'true', 'H7 the customer had the old time: the words say it was moved');
select is((pg_temp.o('g1_m')).status, 'sent', 'H8 a message that went stays as it is');

-- I. nobody is written to about old bookings when this is switched on
select pg_temp.mk('o1', '+00987651008');
select pg_temp.book('i1', 'o1', '13:30');
select pg_temp.pin('2026-11-04T09:20:00+05:30');
select is(pg_temp.is_due('i1'), false, 'I1 booked more than a day ago: nothing');

-- J. booked from a call: a yes on the call is the permission; another number is never written to
create function pg_temp.call(p_label text, p_phone text, p_captured text) returns void language plpgsql as $$
begin
  insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, end_reason, category, captured, answered_at, ended_at)
  values (tests.rid(p_label), tests.tid('a'), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'completed', 'goodbye', 'visit_booked', p_captured::jsonb, now() - interval '3 minutes', now() - interval '2 minutes');
  perform tests.scalar_as(tests.uid('outsider'), format($q$select public.phone_call_back_number_record(%L, %L, %L) ->> 'kept'$q$, tests.tid('a'), tests.rid(p_label), p_phone));
end $$;
create function pg_temp.press(p_call text, p_slot text, p_phone text, p_send boolean default null) returns text language sql as $$
  select pg_temp.sc('a_owner', format($q$select public.call_visit_book_choice(%L, %L, '2026-11-06', %L::time, 'Caller Test', %L::jsonb, null, %L)::text$q$, tests.tid('a'), tests.rid(p_call), p_slot, jsonb_build_object('version', 1, 'phone', pg_temp.h(p_phone))::text, p_send)) $$;
create function pg_temp.cv(p_call text) returns uuid language sql as $$ select extensions.uuid_generate_v5(extensions.uuid_ns_url(), 'sme-ai-appointment-call:' || tests.tid('a')::text || ':' || tests.rid(p_call)::text) $$;
create function pg_temp.sendc(p_call text) returns text language sql as $$
  select pg_temp.sc('outsider', format($q$select public.scheduler_visit_confirmation_send(%L, %L, %L, %L, 'Your visit is confirmed.', 'en')::text$q$, tests.tid('a'), pg_temp.cv(p_call), (select starts_at from public.store_visits where id = pg_temp.cv(p_call)), tests.rid(p_call || '_m'))) $$;
select pg_temp.call('k1', '+00987651011', '{"visit_at": "2026-11-06T11:00:00+05:30", "whatsapp": "agreed"}');
select pg_temp.call('k2', '+00987651012', '{"visit_at": "2026-11-06T11:30:00+05:30"}');
select pg_temp.call('k3', '+00987651013', '{"visit_at": "2026-11-06T12:00:00+05:30", "whatsapp": "other_number"}');
select pg_temp.call('k4', '+00987651014', '{"visit_at": "2026-11-06T12:30:00+05:30", "whatsapp": "agreed"}');
select is(pg_temp.j(pg_temp.preview('p_call_id', tests.rid('k1')), 'will_send') || '/' || pg_temp.j(pg_temp.preview('p_call_id', tests.rid('k2')), 'reason') || '/' || pg_temp.j(pg_temp.preview('p_call_id', tests.rid('k3')), 'reason'), 'true/no_permission/other_number', 'J1 before saving: yes, no permission, another number');
select is((select count(*)::int from public.store_visits where id = pg_temp.cv('k1')), 0, 'J2 a wish is no booking: there is no visit, so there can be no "confirmed"');
select pg_temp.press('k1', '11:00', '+00987651011'); select pg_temp.press('k2', '11:30', '+00987651012'); select pg_temp.press('k3', '12:00', '+00987651013'); select pg_temp.press('k4', '12:30', '+00987651014', false);
select is(pg_temp.j(pg_temp.sendc('k1'), 'result'), 'sent', 'J3 the caller said yes: it goes to the caller''s own number');
select is((select k.whatsapp_consent::text || '/' || (coalesce(k.marketing_consent::text, 'none') = 'granted')::text from public.contacts k join public.store_visits v on v.contact_id = k.id where v.id = pg_temp.cv('k1')), 'granted/false', 'J4 the yes is permission for WhatsApp, never for marketing');
select is((select e.evidence_type::text || '/' || e.evidence_ref from public.consent_events e join public.store_visits v on v.contact_id = e.contact_id where v.id = pg_temp.cv('k1')), 'verbal/call:' || tests.rid('k1')::text, 'J5 with the call as evidence, and nothing else (no marketing)');
select is(pg_temp.j(pg_temp.sendc('k2'), 'reason') || '/' || pg_temp.j(pg_temp.sendc('k3'), 'reason') || '/' || pg_temp.j(pg_temp.sendc('k4'), 'reason'), 'no_permission/other_number/unticked', 'J6 the others get nothing');
select is((select count(*)::int from public.consent_events e join public.store_visits v on v.contact_id = e.contact_id where v.id in (pg_temp.cv('k2'), pg_temp.cv('k3'), pg_temp.cv('k4'))), 0, 'J7 and no permission was written for them');

-- K. may the phone ask?
select is(pg_temp.ask('+00987651020')::jsonb, '{"ask": true, "reason": null}'::jsonb, 'K1 an unknown mobile caller: ask');
select is(pg_temp.j(pg_temp.ask('+00987651006'), 'reason'), 'known', 'K2 they have written to the business on WhatsApp: do not ask');
select is(pg_temp.j(pg_temp.ask('+914000000000'), 'reason'), 'no_mobile', 'K3 a landline: do not ask');
select is(pg_temp.j(pg_temp.ask('+00987651003'), 'reason'), 'stopped', 'K4 do-not-contact: do not ask');
select is(pg_temp.j(pg_temp.ask('+00987651004'), 'reason'), 'not_customer', 'K5 "Not a customer": do not ask');
select is(pg_temp.sc('a_owner', format($q$select public.scheduler_visit_confirmation_ask(%L, '+00987651020', '{}'::jsonb)::text$q$, tests.tid('a'))), 'ERR:42501', 'K6 only the phone server asks');
update public.outbox_settings set auto_send_enabled = false where tenant_id = tests.tid('a');
select is(pg_temp.j(pg_temp.ask('+00987651020'), 'reason'), 'automatic_sending_off', 'K7 automatic sending off: do not ask');
update public.outbox_settings set auto_send_enabled = true where tenant_id = tests.tid('a');
update integrations.wa_templates set status = 'paused' where tenant_id = tests.tid('a');
select is(pg_temp.j(pg_temp.ask('+00987651020'), 'reason'), 'first_message_not_approved', 'K8 no approved first message: do not ask');

-- L. the assistant's booking
insert into public.assistant_settings (tenant_id, assistant_name, voice_persona, main_language, auto_switch_language, allow_english_mixing, style, speed, may_answer_prices, may_book_visits, may_send_media,
                                      may_talk_dues, max_discount_percent, handover_owner_asked, handover_upset, call_days, call_from_minute, call_to_minute)
values (tests.tid('a'), 'Lakshmi', 'female_warm', 'te', true, true, 'warm', 1.0, false, true, false, false, 0, true, true, array[1, 2, 3, 4, 5, 6]::smallint[], 600, 1140) on conflict (tenant_id) do update set may_book_visits = true;
select pg_temp.mk('l1', '+00987651015');
insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, lead_id, contact_id, captured, answered_at, ended_at)
values (tests.rid('kl'), tests.tid('a'), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'completed', tests.rid('l1'), tests.rid('l1_c'), '{"visit_at": "2026-11-06T15:00:00+05:30"}', now(), now());
select is(pg_temp.j(pg_temp.sc('outsider', format($q$select public.appointment_book_from_call(%L, %L, %L)::text$q$, tests.tid('a'), tests.rid('kl'), pg_temp.cv('kl'))), 'status'), 'booked', 'L1 booked after the call');
select is((select x ->> 'language' from jsonb_array_elements(pg_temp.due()) x where x ->> 'visit_id' = pg_temp.cv('kl')::text), 'te', 'L2 due, in the call''s language');
select is(pg_temp.j(pg_temp.sendc('kl'), 'reason'), 'first_message_not_approved', 'L3 no message can go');
select is((select status from public.store_visits where id = pg_temp.cv('kl')), 'confirmed', 'L4 the booking still counts as confirmed, as before: the reminders go on');

select * from finish();
rollback;
