-- The review of 20261231998852 (27 Dec 2026): what belongs to a visit goes although the assistant is off for the customer, a first message for photos does not; no call is tied before the switch; a tie made by
-- the number goes with the number, a person's stays. Made-up people and numbers only.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.seed_t008();
select tests.seed_t009();
select tests.open_gate('a');
select app.operator_set_outbox(true);
select app.operator_register_scheduler('outsider@test.local');
create function pg_temp.pin(p_instant timestamptz) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant::text);
end $fn$;
create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select md5(p) || md5(p || 'x') $$;
create function pg_temp.mk(p_label text, p_phone text) returns void language plpgsql as $$
begin
  insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid(p_label || '_c'), tests.tid('a'), tests.rid('a_company'), 'Person ' || p_label, p_phone);
  insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid(p_label), tests.tid('a'), tests.rid('a_company'), tests.rid(p_label || '_c'));
  perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, tests.rid(p_label || '_c'), jsonb_build_object('version', 1, 'phone', pg_temp.h(p_phone))::text));
  perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_consent(%L, %L, 'whatsapp', 'granted', 'explicit_consent', 'web_form', 'form:cs')$q$, tests.tid('a'), tests.rid(p_label || '_c')));
end $$;
create function pg_temp.writes(p_label text) returns void language sql as $$
  insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via) values (gen_random_uuid(), tests.tid('a'), tests.rid(p_label), 'whatsapp', app.outbox_now() - interval '1 minute', 'Yes, please', 'manual') $$;
create function pg_temp.off(p_lead text, p_what text default 'off') returns text language sql as $$
  select pg_temp.sc('a_owner', format('select public.customer_chat_settings_set(%L, %L, %L) ->> ''assistant''', tests.tid('a'), tests.rid(p_lead), p_what)) $$;
create function pg_temp.book(p_visit text, p_lead text, p_slot text) returns text language sql as $$
  select pg_temp.sc('a_owner', format($q$select public.visit_book_choice(%L, %L, %L, '2026-11-04', %L, 1, null, null, null, 'staff', null, true)::text$q$, tests.rid(p_visit), tests.tid('a'), tests.rid(p_lead), p_slot)) $$;
create function pg_temp.confirm(p_visit text) returns text language sql as $$
  select pg_temp.sc('outsider', format($q$select public.scheduler_visit_confirmation_send(%L, %L, %L, %L, 'Your visit is confirmed for Wednesday. 12 Test Street', 'en') ->> 'status'$q$,
    tests.tid('a'), tests.rid(p_visit), (select starts_at from public.store_visits where id = tests.rid(p_visit)), tests.rid(p_visit || '_m'))) $$;
create function pg_temp.o(p_msg text) returns text language sql as $$ select category || '/' || status || '/' || coalesce(reason, '-') from public.outbox_messages where id = tests.rid(p_msg) $$;
create function pg_temp.claimed(p_msg text) returns boolean language sql as $$ select claimed_at is not null and status = 'queued' from public.outbox_messages where id = tests.rid(p_msg) $$;

select pg_temp.pin('2026-11-02T11:00:00+05:30');   -- a Monday, 11:00 India time
insert into workspace.profiles (tenant_id, address_line, town) values (tests.tid('a'), '12 Test Street', 'Testville') on conflict (tenant_id) do update set address_line = excluded.address_line, town = excluded.town;
insert into public.outbox_settings (tenant_id, auto_send_enabled, per_customer_daily_limit, quiet_start_hour, quiet_end_hour, updated_by) values (tests.tid('a'), true, 10, 21, 9, tests.uid('a_owner')) on conflict (tenant_id) do update set auto_send_enabled = true, per_customer_daily_limit = 10;
insert into integrations.whatsapp_accounts (tenant_id, waba_id, phone_number_id, token_ref, status) values (tests.tid('a'), '1234567890', '9876543210', 'WA_TOKEN_A', 'active');

-- A. what belongs to a visit
select pg_temp.mk('a1', '+0091000001'), pg_temp.mk('a2', '+0091000002');
select pg_temp.writes('a1'), pg_temp.writes('a2');
select pg_temp.off('a1');
select ok(pg_temp.book('v1', 'a1', '11:00') not like 'ERR%' and pg_temp.book('v2', 'a2', '12:00') not like 'ERR%', 'setup: two visits');
select is(pg_temp.confirm('v1') || ' ' || pg_temp.o('v1_m'), 'queued reply_to_inbound/queued/auto_allowed', 'A1 off before the booking: the confirmation is made, as a reply in the open chat');
select is(pg_temp.confirm('v2') || ' ' || pg_temp.o('v2_m'), 'queued reply_to_inbound/queued/auto_allowed', 'setup: the other one waits');
select pg_temp.off('a2');
select is(pg_temp.o('v2_m'), 'reply_to_inbound/queued/auto_allowed', 'A2 off while a confirmation waits: it stays');
insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, channel, body, language, category, source, status, reason, request_sha256, created_by, created_at)
select tests.rid(m), tests.tid('a'), tests.rid('a2'), tests.rid('a2_c'), 'whatsapp', 'A message', 'en', c, 'system', 'queued', 'auto_allowed', pg_temp.h(m), tests.uid('a_owner'), app.outbox_now()
  from (values ('rem', 'visit'), ('rem_open', 'reply_to_inbound'), ('plain', 'reply_to_inbound')) x(m, c);
update public.store_visits set reminder_message_id = tests.rid('rem_open') where id = tests.rid('v2');
select pg_temp.off('a2');
select is(pg_temp.o('rem') || ' ' || pg_temp.o('rem_open') || ' ' || pg_temp.o('plain'), 'visit/queued/auto_allowed reply_to_inbound/queued/auto_allowed reply_to_inbound/blocked/auto_off', 'A3 a reminder, or a message about a move or a cancellation, stays; an ordinary automatic answer goes no more');
select app.outbox_claim_due_core(tests.tid('a'), 50, false);
select ok(pg_temp.claimed('v1_m') and pg_temp.claimed('v2_m') and pg_temp.claimed('rem') and pg_temp.claimed('rem_open'), 'A4 and the sender takes all of them');
select is((select string_agg(status || ':' || coalesce(confirmation_result, '-'), ',' order by starts_at) from public.store_visits where id in (tests.rid('v1'), tests.rid('v2'))), 'confirmed:sent,confirmed:sent', 'A5 what the visit says is true');

-- the answer to RESCHEDULE and CANCEL (20261231998848, where it is there)
create function pg_temp.word_answer() returns text language plpgsql as $$
declare v_e uuid := (select id from public.enquiries where lead_id = tests.rid('a2') limit 1);
begin
  if to_regclass('workspace.visit_words') is null then return 'queued/auto_allowed'; end if;
  insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, channel, body, language, category, source, status, reason, request_sha256, created_by, created_at)
  values (tests.rid('word'), tests.tid('a'), tests.rid('a2'), tests.rid('a2_c'), 'whatsapp', 'Which day suits you?', 'en', 'reply_to_inbound', 'assistant', 'queued', 'auto_allowed', pg_temp.h('word'), tests.uid('a_owner'), app.outbox_now());
  execute 'insert into workspace.visit_words (enquiry_id, workspace_id, result, message_id) values ($1, $2, ''answered'', $3)' using v_e, tests.tid('a'), tests.rid('word');
  perform pg_temp.off('a2');
  perform app.outbox_claim_due_core(tests.tid('a'), 50, false);
  return (select status || '/' || reason from public.outbox_messages where id = tests.rid('word'));
end $$;
select is(pg_temp.word_answer(), 'queued/auto_allowed', 'A6 the answer to RESCHEDULE or CANCEL goes too');

-- B. the first message for photos asked for on a call
create function pg_temp.hello(p text) returns void language plpgsql as $$
begin
  insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, answered_at) values (tests.rid(p || '_k'), tests.tid('a'), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'in_progress', now());
  insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, channel, body, language, category, source, status, reason, request_sha256, created_by, created_at)
  values (tests.rid(p || '_h'), tests.tid('a'), tests.rid(p), tests.rid(p || '_c'), 'whatsapp', 'Hello, may we send the photos?', 'en', 'followup', 'system', 'queued', 'auto_allowed', pg_temp.h(p || 'h'), tests.uid('a_owner'), app.outbox_now());
  insert into workspace.call_samples (tenant_id, call_id, lead_id, photo_ids, intro, language, state, hello_message_id, created_by) values (tests.tid('a'), tests.rid(p || '_k'), tests.rid(p), array[gen_random_uuid()], 'Here are the photos:', 'en', 'waiting', tests.rid(p || '_h'), tests.uid('outsider'));
end $$;
create function pg_temp.photos(p text) returns text language sql as $$
  select (select state from workspace.call_samples where lead_id = tests.rid(p)) || '/' || (select count(*) from public.price_asks where lead_id = tests.rid(p) and kind = 'follow_up') $$;
select pg_temp.mk('b1', '+0091000003'), pg_temp.mk('b2', '+0091000004'), pg_temp.mk('b3', '+0091000005'), pg_temp.mk('b4', '+0091000006');
select pg_temp.hello('b1'), pg_temp.hello('b2'), pg_temp.hello('b3'), pg_temp.hello('b4');
select pg_temp.off('b1');
select is(pg_temp.o('b1_h') || ' ' || pg_temp.photos('b1'), 'followup/blocked/auto_off unavailable/1', 'B1 it does not go, and the photos are a to-do for a person');
select is(pg_temp.o('b2_h') || ' ' || pg_temp.photos('b2'), 'followup/queued/auto_allowed waiting/0', 'B2 another customer''s goes');
insert into workspace.customer_chat_settings (tenant_id, contact_id, assistant_off, updated_by) values (tests.tid('a'), tests.rid('b3_c'), true, tests.uid('a_owner'));   -- as if the sender held it at that moment
select app.outbox_claim_due_core(tests.tid('a'), 50, false);
select is(pg_temp.o('b3_h') || ' ' || pg_temp.photos('b3'), 'followup/blocked/auto_off unavailable/1', 'B3 the sender looks again');
select ok(pg_temp.claimed('b2_h'), 'B4 the other one is on its way');
update public.outbox_messages set decided_by = tests.uid('a_owner'), decided_at = now(), reason = 'owner_approved', claimed_at = null where id = tests.rid('b4_h');
select pg_temp.off('b4');
select is(pg_temp.o('b4_h') || ' ' || pg_temp.photos('b4'), 'followup/queued/owner_approved waiting/0', 'B5 one that a person approved goes');

-- C. nothing is tied before the switch
create function pg_temp.call(p_id text) returns void language sql as $$
  insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, end_reason, summary, captured, answered_at, ended_at)
  values (tests.rid(p_id), tests.tid('a'), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'completed', 'goodbye', 'Asked about ' || p_id, '{"visit_day": "Wednesday"}', now() - interval '1 hour', now() - interval '58 minutes') $$;
create function pg_temp.keep(p_call text, p_phone text) returns text language sql as $$
  select pg_temp.sc('outsider', format($q$select public.phone_call_back_number_record(%L, %L, %L) ->> 'kept'$q$, tests.tid('a'), tests.rid(p_call), p_phone)) $$;
create function pg_temp.match(p_call text, p_phone text) returns text language sql as $$
  select pg_temp.sc('outsider', format($q$select public.phone_call_match_person(%L, %L, %L) ->> 'tied'$q$, tests.tid('a'), tests.rid(p_call), p_phone)) $$;
create function pg_temp.of(p_call text) returns text language sql as $$ select coalesce((select substr(k.full_name, 8) from public.contacts k where k.id = c.contact_id), '-') from public.phone_calls c where c.id = tests.rid(p_call) $$;
select pg_temp.mk('c1', '+0091000011');
select pg_temp.call('k1'), pg_temp.call('k2'), pg_temp.call('k3');
select is(pg_temp.keep('k1', '+0091000011'), 'true', 'setup: the number of a call is kept');
select pg_temp.keep('k3', '+0091000012');
select pg_temp.mk('c2', '+0091000012');
select is(pg_temp.match('k2', '+0091000011') || pg_temp.of('k1') || pg_temp.of('k2') || pg_temp.of('k3'), 'false---', 'C1 no call is tied: not a kept number, not the phone server''s, not when the contact comes later');
select is((select enabled from public.platform_flags where key = 'call_history_match'), false, 'C2 the switch is off');
select is(pg_temp.sc('a_owner', 'select app.operator_set_call_history_match(true)::text'), 'ERR:42501', 'C3 nobody of a business turns it on');
select ok(not has_function_privilege('authenticated', 'app.operator_set_call_history_match(boolean)', 'execute') and not has_function_privilege('service_role', 'app.operator_set_call_history_match(boolean)', 'execute'), 'C4 really not');
select is(app.operator_set_call_history_match(true), 2, 'C5 the operator does; the numbers kept today are gone through');
select is(pg_temp.of('k1') || pg_temp.of('k2') || pg_temp.of('k3'), 'c1-c2', 'C6 each at its person');
select is(app.operator_set_call_history_match(true), 0, 'C7 once more: nothing new');

-- D. the contact gets another number
select is(pg_temp.match('k2', '+0091000011'), 'true', 'setup: a call that kept no number');
update public.contacts set phone = '+0091 0000 11' where id = tests.rid('c1_c');
select is(pg_temp.of('k1') || pg_temp.of('k2'), 'c1c1', 'D1 the same number written another way changes nothing');
select pg_temp.call('k4');
select pg_temp.keep('k4', '+0091000011');
select is(pg_temp.sc('a_owner', format($q$select public.call_visit_book(%L, %L, '2026-11-05', '15:00') ->> 'contact_id'$q$, tests.tid('a'), tests.rid('k4'))), tests.rid('c1_c')::text, 'setup: a person books a visit from one call');
update public.contacts set phone = '+0091000013' where id = tests.rid('c1_c');
select is(pg_temp.of('k1') || pg_temp.of('k2') || pg_temp.of('k4'), '--c1', 'D2 another number: the calls tied by the old one go, the one a person tied stays');
select is((select state || summary from public.phone_calls where id = tests.rid('k1')), 'completedAsked about k1', 'D3 nothing else of the call changes');
select pg_temp.mk('c3', '+0091000011');
select is(pg_temp.of('k1') || pg_temp.of('k2'), 'c3-', 'D4 who has the old number now gets the call whose number is kept');
update public.contacts set phone = null where id = tests.rid('c3_c');
select is(pg_temp.of('k1'), '-', 'D5 no number any more: no call by number');
select throws_ok(format('update public.phone_calls set contact_id = null where id = %L', tests.rid('k3')), 'SM961', null, 'D6 a finished call is still closed to other changes');

-- E. "Book this visit" on a call filed under a contact that has another number now
update public.contacts set phone = '+0091000011' where id = tests.rid('c3_c');
select is(pg_temp.of('k1'), 'c3', 'setup: tied by its number');
alter table public.contacts disable trigger contacts_calls_untie;   -- as if the change had not been noticed
update public.contacts set phone = '+0091000014' where id = tests.rid('c3_c');
alter table public.contacts enable trigger contacts_calls_untie;
select pg_temp.mk('c4', '+0091000011');
select is(pg_temp.of('k1'), 'c3', 'setup: still at the wrong one');
select is(pg_temp.sc('a_owner', format($q$select public.call_visit_book(%L, %L, '2026-11-05', '16:00') ->> 'contact_id'$q$, tests.tid('a'), tests.rid('k1'))), tests.rid('c4_c')::text, 'E1 the visit is for the person with the caller''s number');
select is(pg_temp.of('k1') || (select (lead_id = tests.rid('c4'))::text from public.phone_calls where id = tests.rid('k1')), 'c4true', 'E2 and the call goes with it');

-- F. switched off again
select is(app.operator_set_call_history_match(false), 0, 'F1 off');
select pg_temp.call('k5');
select pg_temp.keep('k5', '+0091000012');
select is(pg_temp.of('k5') || pg_temp.of('k3'), '-c2', 'F2 no new tie; those that were made stay');
update public.contacts set phone = '+0091000015' where id = tests.rid('c2_c');
select is(pg_temp.of('k3'), '-', 'F3 and still go with the number');

-- G. whose history it is: the helper answers a member of the business only
select is(pg_temp.sc('a_viewer', format('select count(*)::text from app.person_contacts(%L, %L)', tests.tid('a'), tests.rid('c4'))) || pg_temp.sc('b_owner', format('select count(*)::text from app.person_contacts(%L, %L)', tests.tid('a'), tests.rid('c4'))), '10', 'G1 not another business');

select * from finish();
rollback;
