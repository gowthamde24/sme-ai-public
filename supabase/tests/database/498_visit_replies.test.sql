-- Replies to our own visit messages and the evening reminder (migration 20261231998848). Made-up people. The clock is pinned.
--   A who may   B the owner's test: every reply switch off, "Reschedule" is handed over   C who and what is not   D the answer goes: daily limit, night, STOP   E a number after an offer   F cancel   G reminders   H taken back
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
create function pg_temp.w(p_sql text) returns text language sql as $$ select pg_temp.sc('outsider', p_sql) $$;
create function pg_temp.j(p text, k text) returns text language sql as $$ select case when p like 'ERR:%' then p else p::jsonb ->> k end $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select md5(p) || md5(p || 'x') $$;
create function pg_temp.mk(p_label text) returns void language plpgsql as $$
declare v_phone text := '+0098' || lpad((abs(hashtext(p_label)) % 10000000)::text, 7, '0');
begin
  insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid(p_label || '_c'), tests.tid('a'), tests.rid('a_company'), 'Ravi Test', v_phone);
  insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid(p_label), tests.tid('a'), tests.rid('a_company'), tests.rid(p_label || '_c'));
  perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, tests.rid(p_label || '_c'), jsonb_build_object('version', 1, 'phone', pg_temp.h(p_label))::text));
end $$;
create function pg_temp.says(p_id text, p_lead text, p_at timestamptz, p_body text) returns void language sql as $$
  insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via) values (tests.rid(p_id), tests.tid('a'), tests.rid(p_lead), 'whatsapp', p_at, p_body, 'manual') $$;
create function pg_temp.book(p_visit text, p_lead text, p_slot text, p_date date default '2026-11-04') returns text language sql as $$
  select pg_temp.j(pg_temp.sc('a_owner', format($q$select public.visit_book_choice(%L, %L, %L, %L, %L, 1, null, null, null, 'staff', null, null)::text$q$, tests.rid(p_visit), tests.tid('a'), tests.rid(p_lead), p_date, p_slot)), 'status') $$;
create function pg_temp.sent(p_msg uuid, p_at timestamptz default null) returns void language sql as $$
  update public.outbox_messages set status = 'sent', sent_at = coalesce(p_at, app.outbox_now()), adapter = 'fake', adapter_message_id = p_msg::text where id = p_msg $$;
-- the worker's confirmation, and it went
create function pg_temp.confirm(p_visit text, p_went boolean default true) returns text language plpgsql as $$
declare r text;
begin
  r := pg_temp.j(pg_temp.w(format($q$select public.scheduler_visit_confirmation_send(%L, %L, %L, %L, %L, 'en')::text$q$, tests.tid('a'), tests.rid(p_visit), (select starts_at from public.store_visits where id = tests.rid(p_visit)),
    tests.rid(p_visit || '_m'), 'City Dental' || E'\n' || 'Your visit is confirmed for Wednesday, 4 November at 11:00 am.' || E'\n' || 'To change it reply RESCHEDULE, to cancel reply CANCEL.')), 'result');
  if p_went then perform pg_temp.sent(tests.rid(p_visit || '_m')); end if;
  return r;
end $$;
create function pg_temp.pending() returns jsonb language plpgsql as $$
declare r text;
begin r := pg_temp.w('select public.scheduler_visit_words_pending(50)::text'); return case when r like 'ERR:%' then jsonb_build_array(r) else r::jsonb end; end $$;
create function pg_temp.item(p_id text) returns jsonb language sql as $$ select e from jsonb_array_elements(pg_temp.pending()) e where e ->> 'enquiry_id' = tests.rid(p_id)::text $$;
create function pg_temp.has(p_id text) returns boolean language sql as $$ select pg_temp.item(p_id) is not null $$;
create function pg_temp.answer(p_id text, p_text text default 'These times are free: 1) Thursday, 5 November at 11:00 am', p_user text default 'outsider') returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.scheduler_visit_words_submit(%L, %L, 'en', null, false)::text$q$, tests.rid(p_id), p_text)) $$;
-- the same, and it went
create function pg_temp.answered(p_id text, p_text text) returns void language plpgsql as $$
begin perform pg_temp.answer(p_id, p_text); perform pg_temp.sent(md5('auto-reply:' || tests.rid(p_id)::text)::uuid); end $$;
create function pg_temp.st(p text) returns text language sql as $$ select case when p like 'ERR:%' then p else coalesce(p::jsonb #>> '{message,status}', p::jsonb ->> 'outcome') || '/' || coalesce(p::jsonb #>> '{message,reason}', '') end $$;
create function pg_temp.v(p_visit text) returns public.store_visits language sql as $$ select * from public.store_visits where id = tests.rid(p_visit) $$;
create function pg_temp.remind(p_visit text, p_kind text default 'evening_before') returns boolean language sql as $$
  select exists (select 1 from jsonb_array_elements(pg_temp.w(format('select public.scheduler_due_reminders(%L)::text', tests.tid('a')))::jsonb) e where e ->> 'visit_id' = tests.rid(p_visit)::text and e ->> 'kind' = p_kind) $$;

insert into public.outbox_settings (tenant_id, auto_send_enabled, per_customer_daily_limit, quiet_start_hour, quiet_end_hour, updated_by) values (tests.tid('a'), true, 2, 21, 9, tests.uid('a_owner'))
  on conflict (tenant_id) do update set auto_send_enabled = true, per_customer_daily_limit = 2;
insert into integrations.whatsapp_accounts (tenant_id, waba_id, phone_number_id, token_ref, status) values (tests.tid('a'), '1234567890', '9876543210', 'WA_TOKEN_A', 'active');

-- A. who may
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname in ('scheduler_visit_words_pending', 'scheduler_visit_words_seen', 'scheduler_visit_words_submit', 'scheduler_visit_wish')
  and p.prosecdef and p.proconfig @> array['search_path=""'] and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 4::bigint, 'A1 four security-definer functions, signed-in only, search_path fixed');
select is((select count(*) from information_schema.role_table_grants where table_schema = 'workspace' and table_name in ('visit_words', 'visit_asks') and grantee in ('anon', 'authenticated', 'PUBLIC', 'service_role')), 0::bigint, 'A2 the tables are closed to every client role');
select ok((select bool_and(relrowsecurity and relforcerowsecurity) from pg_class where oid in ('workspace.visit_words'::regclass, 'workspace.visit_asks'::regclass)), 'A3 row security on and forced');
select is(pg_temp.sc('a_owner', 'select public.scheduler_visit_words_pending(5)::text'), 'ERR:42501', 'A4 the Owner is not the worker');
select is(pg_temp.sc('b_owner', 'select public.scheduler_visit_words_pending(5)::text'), 'ERR:42501', 'A5 nor another business');
select is(pg_temp.sc('a_owner', format('select public.scheduler_visit_words_seen(%L)::text', tests.rid('x'))), 'ERR:42501', 'A6 marking is the worker''s');
select is(pg_temp.answer('x', 'Hello there', 'a_owner'), 'ERR:42501', 'A7 answering too');
select is(pg_temp.w('select public.scheduler_visit_words_pending(0)::text'), 'ERR:22023', 'A8 a limit of zero is refused');
select is(has_function_privilege('authenticated', 'app.visit_answer(uuid, uuid)', 'execute') or has_function_privilege('authenticated', 'app.visit_told_lately(public.store_visits, timestamptz)', 'execute'), false, 'A9 the inner rules are nobody''s to call');

select is(pg_temp.sc('a_owner', format($q$select public.scheduler_visit_wish(%L, 'cancel')::text$q$, tests.rid('x'))), 'ERR:42501', 'A10 the Owner cannot use the customer''s door');
select is(pg_temp.sc('b_owner', format($q$select public.scheduler_visit_wish(%L, 'cancel')::text$q$, tests.rid('x'))), 'ERR:42501', 'A11 nor another business');
select is(pg_temp.w(format($q$select public.scheduler_visit_wish(%L, 'cancel')::text$q$, tests.rid('x'))), 'ERR:23503', 'A12 a message that is not there');
select is(pg_temp.w(format($q$select public.scheduler_visit_wish(%L, 'number')::text$q$, tests.rid('x'))), 'ERR:22023', 'A13 a number without a number');

-- B. the owner's test of 27 Dec: booked and confirmed at 17:49, "Reschedule" at 18:07, every reply switch off
select pg_temp.pin('2026-11-03T17:49:00+05:30');
select pg_temp.mk('c1');
select pg_temp.says('c1_hi', 'c1', '2026-11-03T16:00:00+05:30', 'Hello');
select is(pg_temp.book('v1', 'c1', '11:00'), 'booked', 'B1 a visit tomorrow');
select is(pg_temp.confirm('v1'), 'sent', 'B2 the confirmation names RESCHEDULE and CANCEL');
insert into integrations.wa_conversation_state (tenant_id, lead_id, last_read_at, assistant_enabled) values (tests.tid('a'), tests.rid('c1'), '-infinity', false) on conflict (tenant_id, lead_id) do update set assistant_enabled = false;
insert into workspace.customer_checks (tenant_id, contact_id, state) values (tests.tid('a'), tests.rid('c1_c'), 'ask') on conflict (tenant_id, contact_id) do update set state = 'ask';
select pg_temp.pin('2026-11-03T18:00:00+05:30');
select is(pg_temp.remind('v1'), false, 'B3 no evening reminder eleven minutes after the confirmation');
select pg_temp.pin('2026-11-03T18:08:00+05:30');
select pg_temp.says('c1_r', 'c1', '2026-11-03T18:07:00+05:30', 'Reschedule');
select is(exists (select 1 from workspace.auto_reply where workspace_id = tests.tid('a') and enabled), false, 'B4 automatic replies are off');
select is(pg_temp.w('select public.scheduler_auto_reply_pending(20)::text'), '[]', 'B5 the usual reply never sees it (that was the silence)');
select ok(pg_temp.has('c1_r'), 'B6 the answer to our visit message is handed over all the same');
select is((pg_temp.item('c1_r') ->> 'visit_at')::timestamptz, (pg_temp.v('v1')).starts_at, 'B7 with the visit');
select is(pg_temp.item('c1_r') #>> '{history,-1,who}', 'business', 'B8 our own message is the last thing said before it (one word is answered in its language)');
select ok(pg_temp.item('c1_r') #>> '{history,-1,text}' like '%RESCHEDULE%CANCEL%', 'B9 with its last line');
select is((pg_temp.item('c1_r') ->> 'move_offer')::boolean, false, 'B10 no times were offered yet');
select is(pg_temp.has('c1_hi'), false, 'B11 what was written before our message is not an answer to it');

-- C. who and what is not
select pg_temp.w(format('select public.scheduler_visit_words_seen(%L)::text', tests.rid('c1_r')));
select is(pg_temp.has('c1_r'), false, 'C1 looked at once, not again');
delete from workspace.visit_words where enquiry_id = tests.rid('c1_r');
select pg_temp.mk('c2');
select pg_temp.says('c2_r', 'c2', '2026-11-03T18:07:00+05:30', 'Reschedule');
select is(pg_temp.has('c2_r'), false, 'C2 a customer without a visit');
select pg_temp.book('v2', 'c2', '11:30');
select is(pg_temp.has('c2_r'), false, 'C3 a visit nobody wrote to them about');
select is(pg_temp.st(pg_temp.answer('c2_r')), 'not_pending/', 'C4 and the worker cannot answer such a message by this door');
insert into integrations.wa_phone_messages (tenant_id, lead_id, contact_id, phone_hmac, wamid, kind, sent_at, body) values (tests.tid('a'), tests.rid('c1'), tests.rid('c1_c'), pg_temp.h('c1'), 'wamid.t498', 'text', '2026-11-03T16:30:00+05:30', 'See you tomorrow');
select is(pg_temp.has('c1_r'), true, 'C4b a person wrote from the phone app before: still answered');
update integrations.wa_phone_messages set sent_at = '2026-11-03T18:07:30+05:30' where wamid = 'wamid.t498';
select is(pg_temp.has('c1_r'), false, 'C4c a person answered from the phone app after it: nothing is added');
delete from integrations.wa_phone_messages where wamid = 'wamid.t498';
insert into workspace.ignored_numbers (tenant_id, phone_hmac, key_version, last3, request_id, result, seq_before, erased_contacts, stop_before) values (tests.tid('a'), pg_temp.h('c1'), 1, '004', gen_random_uuid(), '{}', 0, '{}', false);
select is(pg_temp.has('c1_r'), false, 'C5 "Not a customer": never');
delete from workspace.ignored_numbers where phone_hmac = pg_temp.h('c1');
select pg_temp.sc('a_owner', format($q$select public.outbox_submit(%L, %L, %L, 'whatsapp', 'We will call you in five minutes.', 'en', 'reply_to_inbound', 'owner')::text$q$, tests.rid('typed'), tests.tid('a'), tests.rid('c1')));
select is((select source from public.outbox_messages where id = tests.rid('typed')), 'owner', 'C6 (a person of the business typed an answer)');
update public.outbox_messages set status = 'queued', reason = 'auto_allowed' where id = tests.rid('typed') and status = 'blocked';
select is(pg_temp.has('c1_r'), false, 'C7 a person answered: nothing is added');

-- D. the answer goes
select pg_temp.mk('d1');
select pg_temp.says('d1_hi', 'd1', '2026-11-03T16:00:00+05:30', 'Hello');
select pg_temp.book('vd', 'd1', '12:00'); select pg_temp.confirm('vd');
select app.outbox_submit_core(tests.uid('outsider'), tests.rid('d_more'), tests.tid('a'), tests.rid('d1'), 'whatsapp', 'Our address is 12 Test Street.', 'en', 'info', 'system');
select pg_temp.sent(tests.rid('d_more'));
select pg_temp.pin('2026-11-03T22:30:00+05:30');
select pg_temp.says('d1_r', 'd1', '2026-11-03T22:29:00+05:30', 'RESCHEDULE');
select is(app.outbox_hard_block(tests.tid('a'), (select c from public.contacts c where c.id = tests.rid('d1_c')), null, app.outbox_now()), 'daily_limit', 'D1 the daily limit (2) is reached');
select is(pg_temp.st(pg_temp.answer('d1_r')), 'queued/auto_allowed', 'D2 the answer goes all the same, at 22:30 too: they are writing now');
select ok((select scheduled_for <= app.outbox_now() from public.outbox_messages where id = md5('auto-reply:' || tests.rid('d1_r')::text)::uuid), 'D3 at once');
select is(app.outbox_hard_block(tests.tid('a'), (select c from public.contacts c where c.id = tests.rid('d1_c')), null, app.outbox_now()), 'daily_limit', 'D4 nothing else gets past the limit after it');
select ok(pg_temp.w(format('select public.scheduler_claim_due(%L, 10)::text', tests.tid('a'))) like '%' || md5('auto-reply:' || tests.rid('d1_r')::text)::uuid::text || '%', 'D5 and it is sent, not stopped at the door');
select is(pg_temp.st(pg_temp.answer('d1_r')), 'not_pending/', 'D6 one message, one answer');
select is((select result from workspace.auto_reply_done where enquiry_id = tests.rid('d1_r')), 'answered', 'D7 the usual reply and the away message leave it alone');
-- STOP: refused as before, and still seen, so that the team can be told
select pg_temp.pin('2026-11-03T17:00:00+05:30');
select pg_temp.mk('d2'); select pg_temp.says('d2_hi', 'd2', '2026-11-03T16:00:00+05:30', 'Hello'); select pg_temp.book('vs', 'd2', '12:30'); select pg_temp.confirm('vs');
select pg_temp.pin('2026-11-03T17:20:00+05:30');
select pg_temp.says('d2_r', 'd2', '2026-11-03T17:10:00+05:30', 'cancel');
insert into suppression.key_events (tenant_id, kind, key_hmac, key_version, event, reason) values (tests.tid('a'), 'phone', pg_temp.h('d2'), 1, 'suppressed', 'opted_out');
select ok(pg_temp.has('d2_r'), 'D8 somebody who said stop and now cancels is read');
select is(pg_temp.st(pg_temp.answer('d2_r')), 'blocked/stopped', 'D9 but gets no message');
select is((select result from workspace.visit_words where enquiry_id = tests.rid('d2_r')), 'not_sent', 'D10 and that is written down');
select is(pg_temp.j(pg_temp.w(format($q$select public.scheduler_auto_reply_note(%L, true, 'follow_up', 'Visit request changed: read the chat. Wants to cancel. Visit: Wed 4 Nov, 12:30 pm', null, null)::text$q$, tests.rid('d2_r'))), 'outcome'), 'recorded', 'D11 the team''s list takes the line with the visit and the wish');
-- automatic sending off: the reply waits for an OK
select pg_temp.mk('d3'); select pg_temp.says('d3_hi', 'd3', '2026-11-03T16:00:00+05:30', 'Hello'); select pg_temp.book('va', 'd3', '13:00'); select pg_temp.confirm('va');
select pg_temp.pin('2026-11-03T17:30:00+05:30');
select pg_temp.says('d3_r', 'd3', '2026-11-03T17:25:00+05:30', 'Reschedule');
update public.outbox_settings set auto_send_enabled = false where tenant_id = tests.tid('a');
select is(pg_temp.st(pg_temp.answer('d3_r')), 'needs_approval/auto_off', 'D12 automatic sending is the business''s own master switch: the answer waits on Today');
update public.outbox_settings set auto_send_enabled = true where tenant_id = tests.tid('a');

-- E. a number answers an offer of new times for a booked visit
select pg_temp.mk('e1'); select pg_temp.says('e1_hi', 'e1', '2026-11-03T16:00:00+05:30', 'Hello'); select pg_temp.book('ve', 'e1', '13:30'); select pg_temp.confirm('ve');
insert into public.booking_offers (id, tenant_id, lead_id, for_visit, language, slots, created_at, expires_at)
values (tests.rid('of1'), tests.tid('a'), tests.rid('e1'), null, 'en', '[{"n": 1, "date": "2026-11-05", "start": "11:00"}]', '2026-11-03T17:31:00+05:30', '2026-11-03T18:01:00+05:30');
select pg_temp.pin('2026-11-03T17:40:00+05:30');
select pg_temp.says('e1_1', 'e1', '2026-11-03T17:35:00+05:30', '1');
select is((pg_temp.item('e1_1') ->> 'move_offer')::boolean, false, 'E1 an offer of a NEW booking stays with the usual reply');
update public.booking_offers set for_visit = tests.rid('ve') where id = tests.rid('of1');
select is((pg_temp.item('e1_1') ->> 'move_offer')::boolean, true, 'E2 an offer to move their visit');
update public.booking_offers set state = 'used' where id = tests.rid('of1');
select is((pg_temp.item('e1_1') ->> 'move_offer')::boolean, false, 'E3 used up');

-- F. after CANCEL the visit is gone, and the answer still goes
select pg_temp.mk('f1'); select pg_temp.says('f1_hi', 'f1', '2026-11-03T16:00:00+05:30', 'Hello'); select pg_temp.book('vf', 'f1', '14:00'); select pg_temp.confirm('vf');
select pg_temp.pin('2026-11-03T17:50:00+05:30');
select pg_temp.says('f1_c', 'f1', '2026-11-03T17:45:00+05:30', 'CANCEL');
select pg_temp.sc('a_owner', format($q$select public.visit_step(%L, %L, 'cancel', null)::text$q$, tests.tid('a'), tests.rid('vf')));
select is(pg_temp.st(pg_temp.answer('f1_c', 'Your visit is cancelled.')), 'queued/auto_allowed', 'F1 "your visit is cancelled" goes');

-- G. the reminders. Visits on Friday 6 November
select pg_temp.pin('2026-11-04T12:00:00+05:30');
select pg_temp.mk(x) from unnest(array['g1', 'g2', 'g3', 'g4', 'g5']) x;
select pg_temp.says(x || '_hi', x, '2026-11-04T11:00:00+05:30', 'Hello') from unnest(array['g1', 'g2', 'g3', 'g4', 'g5']) x;
select pg_temp.book('w1', 'g1', '11:00', '2026-11-06'); select pg_temp.confirm('w1');
select pg_temp.book('w2', 'g2', '11:30', '2026-11-06'); select pg_temp.book('w4', 'g4', '11:30', '2026-11-06'); select pg_temp.book('w5', 'g5', '12:30', '2026-11-06');
select pg_temp.pin('2026-11-05T05:30:00+05:30');
select is(pg_temp.confirm('w2'), 'sent', 'G0 (confirmed the next morning at 05:30, in the open chat)');
select pg_temp.book('w3', 'g3', '12:00', '2026-11-06'); select pg_temp.confirm('w3');
select pg_temp.pin('2026-11-05T18:00:00+05:30');
select is(pg_temp.remind('w1'), true, 'G1 booked and confirmed yesterday: the evening reminder is due');
select is(pg_temp.remind('w2'), false, 'G2 confirmed this morning, 12 and a half hours ago but the same day: none');
select is(pg_temp.remind('w3'), false, 'G3 booked today: none');
select is(app.visit_told_lately(pg_temp.v('w1'), '2026-11-04T23:30:00+05:30') or app.visit_told_lately(pg_temp.v('w1'), '2026-11-05T00:00:30+05:30'), true, 'G4 on the other side of midnight the 12 hours count');
select is(app.visit_told_lately(pg_temp.v('w1'), '2026-11-05T00:01:30+05:30'), false, 'G5 not after 12 hours');
select pg_temp.w(format($q$select public.scheduler_queue_reminder(%L, %L, 'evening_before', %L, 'A reminder: your visit is tomorrow.', 'en')::text$q$, tests.tid('a'), tests.rid('w1'), tests.rid('w1_r')));
select is((select status from public.outbox_messages where id = tests.rid('w1_r')), 'queued', 'G6 it is queued');
select is(pg_temp.j(pg_temp.w(format($q$select public.scheduler_queue_reminder(%L, %L, 'evening_before', %L, 'A reminder: your visit is tomorrow.', 'en')::text$q$, tests.tid('a'), tests.rid('w3'), tests.rid('w3_r'))), 'reason'), 'not_due', 'G7 an old worker that asks for the other one is refused');
-- some hours before (120 minutes): stays, unless confirmed less than 3 hours before it
select pg_temp.says(x || '_again', x, '2026-11-06T06:00:00+05:30', 'Hello') from unnest(array['g4', 'g5']) x;
select pg_temp.pin('2026-11-06T06:31:00+05:30'); select pg_temp.confirm('w4');
select pg_temp.pin('2026-11-06T07:30:00+05:30'); select pg_temp.confirm('w5');
select pg_temp.pin('2026-11-06T09:30:00+05:30');
select is((pg_temp.v('w4')).confirmation_result || (pg_temp.v('w5')).confirmation_result, 'sentsent', 'G8 (two confirmations this morning)');
select is(pg_temp.remind('w2', 'heads_up'), true, 'G9 the reminder two hours before stays');
select is(pg_temp.remind('w4', 'heads_up'), false, 'G10 confirmed 2 hours 59 minutes before it: none');
select pg_temp.pin('2026-11-06T10:30:00+05:30');
select is(pg_temp.remind('w5', 'heads_up'), true, 'G11 three hours: it goes');

-- H. a reminder that has not gone yet is taken back
select pg_temp.sc('a_owner', format($q$select public.visit_change(%L, %L, '2026-11-06', '16:00', null, null, null, null)::text$q$, tests.tid('a'), tests.rid('w1')));
select is((select status from public.outbox_messages where id = tests.rid('w1_r')), 'blocked', 'H1 moved: the reminder with the old time does not go');
select pg_temp.w(format($q$select public.scheduler_queue_reminder(%L, %L, 'heads_up', %L, 'A reminder: your visit is today.', 'en')::text$q$, tests.tid('a'), tests.rid('w2'), tests.rid('w2_r')));
select is((select status from public.outbox_messages where id = tests.rid('w2_r')), 'queued', 'H2 (another one waits)');
select pg_temp.sc('a_owner', format($q$select public.visit_step(%L, %L, 'cancel', null)::text$q$, tests.tid('a'), tests.rid('w2')));
select is((select status from public.outbox_messages where id = tests.rid('w2_r')), 'blocked', 'H3 cancelled: it does not go');
select pg_temp.sc('a_owner', format($q$select public.visit_step(%L, %L, 'cancel', null)::text$q$, tests.tid('a'), tests.rid('w3')));
select is((select status from public.outbox_messages where id = tests.rid('w3_m')), 'sent', 'H4 what went stays as it is');

-- I. a person's confirmation and the automatic one never both go
select pg_temp.pin('2026-11-09T12:00:00+05:30');
select pg_temp.mk(x), pg_temp.says(x || '_hi', x, '2026-11-09T11:00:00+05:30', 'Hello') from unnest(array['i1', 'i2']) x;
select pg_temp.book('x1', 'i1', '11:00', '2026-11-12');
select pg_temp.sc('a_owner', format($q$select public.visit_step(%L, %L, 'confirm', null)::text$q$, tests.tid('a'), tests.rid('x1')));
select pg_temp.pin('2026-11-09T12:01:00+05:30');
select is(pg_temp.w(format('select public.scheduler_visit_confirmations_due(%L)::text', tests.tid('a'))) like '%' || tests.rid('x1')::text || '%', true, 'I1 the worker has it on its list');
select pg_temp.sc('a_owner', format($q$select public.visit_send_message(%L, %L, 'confirmation', %L, 'Your visit is confirmed.', 'en')::text$q$, tests.tid('a'), tests.rid('x1'), tests.rid('x1_hand')));
select is((select confirmation_message_id from public.store_visits where id = tests.rid('x1')), tests.rid('x1_hand'), 'I2 meanwhile a person sends it');
select is(pg_temp.confirm('x1', false), null, 'I3 the worker''s own is refused');
select is((select count(*) from public.outbox_messages where lead_id = tests.rid('i1')), 1::bigint, 'I4 one message');
select pg_temp.pin('2026-11-09T12:05:00+05:30');
select pg_temp.sc('a_owner', format($q$select public.visit_change(%L, %L, '2026-11-12', '15:00', null, null, null, null)::text$q$, tests.tid('a'), tests.rid('x1')));
select is(pg_temp.confirm('x1', false), 'sent', 'I5 moved after it: the new time is confirmed');

-- J. which visit
create function pg_temp.wish(p_id text, p_wish text, p_n integer default null) returns text language sql as $$
  select pg_temp.j(r, 'status') || coalesce('/' || (select x from unnest(array['j1', 'j2', 'k1', 'k2', 'l1', 'n1']) x where tests.rid(x)::text = pg_temp.j(r, 'visit_id')), '')
    from (select pg_temp.w(format('select public.scheduler_visit_wish(%L, %L, %L)::text', tests.rid(p_id), p_wish, p_n)) as r) q $$;
insert into public.assistant_settings (tenant_id, assistant_name, voice_persona, main_language, auto_switch_language, allow_english_mixing, style, speed, may_answer_prices, may_book_visits, may_send_media,
                                      may_talk_dues, max_discount_percent, handover_owner_asked, handover_upset, call_days, call_from_minute, call_to_minute)
values (tests.tid('a'), 'Lakshmi', 'female_warm', 'te', true, true, 'warm', 1.0, false, true, false, false, 0, true, true, array[1, 2, 3, 4, 5, 6]::smallint[], 600, 1140);
update public.outbox_settings set per_customer_daily_limit = 10 where tenant_id = tests.tid('a');
select pg_temp.pin('2026-11-16T10:00:00+05:30');
select pg_temp.mk(x), pg_temp.says(x || '_hi', x, '2026-11-16T09:50:00+05:30', 'Hello') from unnest(array['j', 'k', 'l', 'm', 'n']) x;
-- j: two visits, the last message was about the later one
select pg_temp.book('j1', 'j', '11:00', '2026-11-17'); select pg_temp.confirm('j1');
select pg_temp.pin('2026-11-16T10:01:00+05:30');
select pg_temp.book('j2', 'j', '15:00', '2026-11-18'); select pg_temp.confirm('j2');
select pg_temp.pin('2026-11-16T10:10:00+05:30');
select pg_temp.says('j_a', 'j', '2026-11-16T10:09:50+05:30', 'cancel');
select is(pg_temp.wish('j_a', 'cancel'), 'wait', 'J1 ten seconds old: not yet');
select is((pg_temp.v('j1')).status || (pg_temp.v('j2')).status, 'confirmedconfirmed', 'J2 (nothing happened)');
select pg_temp.pin('2026-11-16T10:10:20+05:30');
select is(pg_temp.wish('j_a', 'cancel'), 'cancelled/j2', 'J3 the visit our last message was about, not the earliest');
select is(pg_temp.wish('j_a', 'cancel'), 'cancelled/j2', 'J4 the same message again (two workers, an answer lost): the same answer');
select ok(pg_temp.has('j_a'), 'J5 and it is offered again until its answer went');
select pg_temp.pin('2026-11-16T10:10:50+05:30');
select pg_temp.says('j_b', 'j', '2026-11-16T10:10:22+05:30', 'cancel please');
select is(pg_temp.has('j_a'), false, 'J6 only the newest message is handed over');
select is(pg_temp.item('j_b') -> 'earlier', '["cancel"]'::jsonb, 'J7 with the unanswered one before it');
select is(pg_temp.wish('j_b', 'cancel'), 'cancelled/j2', 'J8 "cancel please" is about the same visit...');
select is((pg_temp.v('j1')).status, 'confirmed', 'J9 ...the other visit stays');
select pg_temp.answered('j_b', 'Your visit is cancelled.');
select is(pg_temp.has('j_b'), false, 'J10 answered once');
select pg_temp.pin('2026-11-16T10:30:00+05:30');
select pg_temp.says('j_c', 'j', '2026-11-16T10:29:00+05:30', 'cancel');
select is(pg_temp.wish('j_c', 'cancel'), 'visit/j1', 'J11 later: the last message was about a cancelled visit, so the other one is asked about, not cancelled');
select pg_temp.answered('j_c', 'You already have a visit on Tuesday. To change it reply RESCHEDULE, to cancel reply CANCEL.');
select pg_temp.pin('2026-11-16T10:32:00+05:30');
select pg_temp.says('j_d', 'j', '2026-11-16T10:31:00+05:30', 'cancel');
select is(pg_temp.wish('j_d', 'cancel'), 'cancelled/j1', 'J12 and a second CANCEL to that question cancels it');
-- k: two visits and no message of ours says which. (the question, as it went to them: made by hand, the visits were never told)
create function pg_temp.ours(p_id uuid, p_lead text, p_at timestamptz, p_body text) returns void language plpgsql as $$
begin
  insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, company_id, channel, body, language, category, source, status, reason, request_sha256, created_by, created_at)
  values (p_id, tests.tid('a'), tests.rid(p_lead), tests.rid(p_lead || '_c'), tests.rid('a_company'), 'whatsapp', p_body, 'en', 'other', 'system', 'queued', 'auto_allowed', pg_temp.h(p_id::text), tests.uid('a_owner'), p_at);
  perform pg_temp.sent(p_id, p_at);
end $$;
create function pg_temp.asked(p_id text, p_lead text, p_at timestamptz) returns void language sql as $$
  select pg_temp.ours(md5('auto-reply:' || tests.rid(p_id)::text)::uuid, p_lead, p_at, 'You have more than one visit. Reply with the number.') $$;
select pg_temp.pin('2026-11-16T11:00:00+05:30');
select pg_temp.book('k1', 'k', '11:30', '2026-11-17'); select pg_temp.book('k2', 'k', '15:30', '2026-11-18');
select pg_temp.says('k_a', 'k', '2026-11-16T10:59:00+05:30', 'cancel');
select is(pg_temp.wish('k_a', 'cancel_visit'), 'which', 'J13 not clear which: asked');
select is((pg_temp.v('k1')).status || (pg_temp.v('k2')).status, 'bookedbooked', 'J14 nothing is cancelled');
select pg_temp.pin('2026-11-16T11:03:00+05:30');
select pg_temp.asked('k_a', 'k', '2026-11-16T11:00:30+05:30');
select pg_temp.says('k_b', 'k', '2026-11-16T11:02:00+05:30', '7');
select is(pg_temp.wish('k_b', 'number', 7), 'which', 'J15 a number that is not on the list: asked again');
select pg_temp.pin('2026-11-16T11:05:00+05:30');
select pg_temp.asked('k_b', 'k', '2026-11-16T11:03:30+05:30');
select pg_temp.says('k_c', 'k', '2026-11-16T11:04:00+05:30', '2');
select is(pg_temp.wish('k_c', 'number', 2), 'cancelled/k2', 'J16 the number names the visit');
select is((pg_temp.v('k1')).status, 'booked', 'J17 the other one stays');
select pg_temp.pin('2026-11-16T11:07:00+05:30');
select pg_temp.says('k_d', 'k', '2026-11-16T11:06:00+05:30', '1');
select is(pg_temp.wish('k_d', 'number', 1), 'none', 'J18 the question is used up: a number is an ordinary message');
-- l: what they wrote last counts; "tell" changes nothing; move names the same visit
select pg_temp.pin('2026-11-16T12:00:00+05:30');
select pg_temp.book('l1', 'l', '12:00', '2026-11-17'); select pg_temp.confirm('l1');
select pg_temp.pin('2026-11-16T12:10:00+05:30');
select pg_temp.says('l_a', 'l', '2026-11-16T12:09:00+05:30', 'Cancel'); select pg_temp.says('l_b', 'l', '2026-11-16T12:09:10+05:30', 'Sorry, do not cancel, I will come');
select is(pg_temp.wish('l_a', 'cancel'), 'newer', 'J19 a newer message is there: not carried out');
select is(pg_temp.wish('l_b', 'tell'), 'visit/l1', 'J20 they hear which visit they have');
select is(pg_temp.wish('l_b', 'move'), 'visit/l1', 'J21 a move names the visit too');
select is((pg_temp.v('l1')).status, 'confirmed', 'J22 it stays');
create or replace function app.appointment_assistant_may(p_tenant uuid) returns boolean language sql stable security definer set search_path = '' as $$ select false $$;
select is(pg_temp.wish('l_b', 'cancel'), 'off/l1', 'J23 where the assistant may not: nothing is cancelled');
select is((pg_temp.v('l1')).status, 'confirmed', 'J24 (still there)');
create or replace function app.appointment_assistant_may(p_tenant uuid) returns boolean language sql stable security definer set search_path = '' as $$ select true $$;
-- the move, twice the same message
select pg_temp.sc('a_owner', format($q$select public.visit_settings_set(%L, %L::jsonb, '{}'::date[], 30, 8)$q$, tests.tid('a'),
  (select jsonb_object_agg(d, jsonb_build_object('open', '09:00', 'close', '20:00')) from unnest(array['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']) d)::text));
select pg_temp.w(format($q$select public.appointment_offer_slots(%L, %L, 'en', 3, 5, %L)::text$q$, tests.tid('a'), tests.rid('l'), tests.rid('l1')));
select pg_temp.pin('2026-11-16T12:12:00+05:30');
update public.booking_offers set created_at = '2026-11-16T12:10:30+05:30' where lead_id = tests.rid('l');   -- (its clock is the database's own)
select pg_temp.says('l_c', 'l', '2026-11-16T12:11:00+05:30', '1');
create function pg_temp.choose() returns text language sql as $$ select pg_temp.w(format('select public.appointment_book_choice(%L, %L, 1, %L)::text', tests.tid('a'), tests.rid('l'),
  extensions.uuid_generate_v5(extensions.uuid_ns_url(), 'sme-ai-appointment:' || tests.tid('a') || ':' || tests.rid('l') || ':' || tests.rid('l_c')))) $$;
create temp table chose as select pg_temp.choose() as r;
select is(pg_temp.j((select r from chose), 'moved'), 'true', 'J25 moved');
select is((pg_temp.item('l_c') ->> 'move_offer')::boolean, true, 'J26 its answer did not go: the number is still an answer to the offer');
select is(pg_temp.j(pg_temp.choose(), 'replayed') || pg_temp.j(pg_temp.choose(), 'moved') || (pg_temp.j(pg_temp.choose(), 'starts_at') = pg_temp.j((select r from chose), 'starts_at'))::text, 'truetruetrue', 'J27 the same message again: the same time, no new move');
select is((select count(*) from public.store_visits where lead_id = tests.rid('l')), 1::bigint, 'J28 and no second visit');
-- another customer's or another business's visit is never touched
select pg_temp.says('m_a', 'm', '2026-11-16T12:10:00+05:30', 'cancel');
select is(pg_temp.wish('m_a', 'cancel'), 'no_visit', 'J29 a customer without a visit cancels nobody''s');
-- unpaid
select pg_temp.book('n1', 'n', '16:30', '2026-11-18'); select pg_temp.confirm('n1');
select pg_temp.pin('2026-11-16T12:20:00+05:30');
select pg_temp.says('n_a', 'n', '2026-11-16T12:19:00+05:30', 'cancel');
select is((pg_temp.item('n_a') ->> 'unpaid')::boolean, false, 'J30 (paid)');
create or replace function app.billing_read_only(p_tenant uuid) returns boolean language sql stable security definer set search_path = '' as $$ select true $$;
select is((pg_temp.item('n_a') ->> 'unpaid')::boolean, true, 'J31 an unpaid account: the worker is told');
select is(pg_temp.j(pg_temp.answer('n_a'), 'outcome'), 'unpaid', 'J32 and no answer is made that would go days later');
select is((select count(*) from public.outbox_messages where id = md5('auto-reply:' || tests.rid('n_a')::text)::uuid), 0::bigint, 'J33 (none)');
create or replace function app.billing_read_only(p_tenant uuid) returns boolean language sql stable security definer set search_path = '' as $$ select false $$;

-- K. the evening reminder needs a confirmation that goes, else it is the only one
select pg_temp.pin('2026-11-23T10:00:00+05:30');
select pg_temp.mk(x), pg_temp.says(x || '_hi', x, '2026-11-23T09:50:00+05:30', 'Hello') from unnest(array['q1', 'q2', 'q3']) x;
select is(pg_temp.book('r1', 'q1', '09:30', '2026-11-24') || pg_temp.book('r2', 'q2', '09:30', '2026-11-24') || pg_temp.book('r3', 'q3', '09:00', '2026-11-24'), 'bookedbookedbooked', 'K1 (booked today for early tomorrow)');
select pg_temp.sc('a_owner', format($q$select public.visit_step(%L, %L, 'confirm', null)::text$q$, tests.tid('a'), tests.rid(x))) from unnest(array['r1', 'r2', 'r3']) x;
select pg_temp.confirm('r1');
select pg_temp.confirm('r3', false); update public.outbox_messages set status = 'blocked', reason = 'daily_limit', scheduled_for = null where id = tests.rid('r3_m');
select pg_temp.pin('2026-11-23T18:00:00+05:30');
select is(pg_temp.remind('r1'), false, 'K2 confirmed this morning: no evening reminder');
select is(pg_temp.remind('r2'), true, 'K3 no confirmation went: the evening reminder goes, the one two hours before would fall in the night');
select is(pg_temp.remind('r3'), true, 'K4 the confirmation was blocked: it goes too');

-- L. the away message and the usual reply wait for a cancel that is held; a photo is no word; a voice message may be a "no"
select pg_temp.pin('2026-11-30T10:00:00+05:30');
select pg_temp.mk(x), pg_temp.says(x || '_hi', x, '2026-11-30T09:50:00+05:30', 'Hello') from unnest(array['zu1', 'zu2', 'zu3', 'zu4', 'zu5', 'zu6']) x;
select is((select string_agg(pg_temp.book('zz' || n, 'zu' || n, (9 + n)::text || ':30', '2026-12-02'), '') from generate_series(1, 5) n), repeat('booked', 5), 'L0 (five visits)');
select pg_temp.confirm('zz' || n) from generate_series(1, 5) n;
insert into workspace.away_reply (workspace_id, enabled, texts) values (tests.tid('a'), true, '{"en": "We cannot reply right now."}') on conflict (workspace_id) do update set enabled = true;
create function pg_temp.away(p_id text) returns boolean language sql as $$
  select coalesce((select bool_or(e ->> 'enquiry_id' = tests.rid(p_id)::text) from jsonb_array_elements(pg_temp.w('select public.scheduler_away_reply_pending(20)::text')::jsonb) e), false) $$;
select pg_temp.pin('2026-11-30T12:00:10+05:30');
select pg_temp.says('zu1_c', 'zu1', '2026-11-30T12:00:00+05:30', 'Cancel'), pg_temp.says('zu2_q', 'zu2', '2026-11-30T12:00:00+05:30', 'What does it cost?'), pg_temp.says('zu6_q', 'zu6', '2026-11-30T12:00:00+05:30', 'Are you open?');
select is(pg_temp.wish('zu1_c', 'cancel'), 'wait', 'L1 (ten seconds old: the cancel is held)');
select is(pg_temp.away('zu1_c'), false, 'L2 the away message does not answer a cancel that is held');
select is(pg_temp.away('zu2_q'), false, 'L3 nor a message that was not read for visit words yet');
select is(pg_temp.away('zu6_q'), true, 'L4 a customer without a visit gets it at once');
select pg_temp.w(format('select public.scheduler_visit_words_seen(%L)::text', tests.rid('zu2_q')));
select is(pg_temp.away('zu2_q'), true, 'L5 read, and not about the visit: the away message goes');
select pg_temp.pin('2026-11-30T12:16:00+05:30');
select is(pg_temp.away('zu1_c'), true, 'L6 nobody read it for 15 minutes: the away message no longer waits');
select pg_temp.pin('2026-11-30T12:01:00+05:30');
select is(pg_temp.wish('zu1_c', 'cancel'), 'cancelled', 'L7 a minute later it is cancelled');
select pg_temp.answer('zu1_c', 'Your visit is cancelled.');
select is(pg_temp.away('zu1_c'), false, 'L8 and that is the only answer');

select pg_temp.pin('2026-11-30T13:01:00+05:30');
select pg_temp.says('zu3_c', 'zu3', '2026-11-30T13:00:00+05:30', 'Cancel'), pg_temp.says('zu3_p', 'zu3', '2026-11-30T13:00:20+05:30', '[image]');
select is(pg_temp.has('zu3_c'), true, 'L9 "Cancel", then a photo: the word is handed over');
select is((pg_temp.item('zu3_c') ->> 'unread')::boolean, false, 'L10 (a photo says nothing)');
select is(pg_temp.wish('zu3_c', 'cancel'), 'cancelled', 'L11 and carried out');
select pg_temp.says('zu4_c', 'zu4', '2026-11-30T13:00:00+05:30', 'Cancel'), pg_temp.says('zu4_p', 'zu4', '2026-11-30T13:00:20+05:30', 'sorry, not that one');
select is(pg_temp.has('zu4_c')::text || pg_temp.wish('zu4_c', 'cancel'), 'falsenewer', 'L12 words, also under a photo, still count as newer');
select pg_temp.says('zu5_c', 'zu5', '2026-11-30T13:00:00+05:30', 'Cancel'), pg_temp.says('zu5_p', 'zu5', '2026-11-30T13:00:20+05:30', '[audio]');
select is((pg_temp.item('zu5_c') ->> 'unread')::boolean, true, 'L13 "Cancel", then a voice message: handed over, and the worker knows of it');
select is(pg_temp.wish('zu5_c', 'cancel') || (pg_temp.v('zz5')).status, 'visitconfirmed', 'L14 nothing is cancelled: the voice message may say so');

select is((select status::text from public.store_visits where id = tests.rid('zz5')), 'confirmed', 'L15 (the visit stands)');
-- "Cancel", then "thank you": the usual reply does not take the thank-you while the cancel is held
insert into workspace.auto_reply (workspace_id, enabled) values (tests.tid('a'), true) on conflict (workspace_id) do update set enabled = true;
create or replace function app.agent_switches_on(p_tenant uuid, p_agent text) returns boolean language sql stable security definer set search_path = '' as $$ select true $$;
create function pg_temp.usual(p_id text) returns boolean language sql as $$
  select coalesce((select bool_or(e ->> 'enquiry_id' = tests.rid(p_id)::text) from jsonb_array_elements(pg_temp.w('select public.scheduler_auto_reply_pending(20)::text')::jsonb) e), false) $$;
select pg_temp.mk('zu7'), pg_temp.says('zu7_hi', 'zu7', '2026-11-30T13:00:00+05:30', 'Hello');
select is(pg_temp.book('zz7', 'zu7', '15:30', '2026-12-02'), 'booked', 'L16 (another visit)'); select pg_temp.confirm('zz7');
select pg_temp.pin('2026-11-30T14:00:20+05:30');
select pg_temp.says('zu7_c', 'zu7', '2026-11-30T14:00:00+05:30', 'Cancel'), pg_temp.says('zu7_t', 'zu7', '2026-11-30T14:00:10+05:30', 'Thank you'), pg_temp.says('zu6_r', 'zu6', '2026-11-30T14:00:10+05:30', 'Hello?');
select is(pg_temp.usual('zu7_t'), false, 'L17 it waits');
select is(pg_temp.usual('zu6_r'), true, 'L18 other customers do not');
select is(pg_temp.item('zu7_t') -> 'earlier', '["Cancel"]'::jsonb, 'L19 the cancel goes with the thank-you');
select pg_temp.w(format('select public.scheduler_visit_words_seen(%L)::text', tests.rid('zu7_t')));
select is(pg_temp.usual('zu7_t'), true, 'L20 read, and not about the visit: the usual reply goes');


-- M. a cancel is clear only right behind a message about the visit, from our outbox or from the shop's own phone
select pg_temp.pin('2026-12-07T10:00:00+05:30');
create function pg_temp.told(p_n text) returns void language plpgsql as $$   -- customer mN with visit yN, confirmed
declare r text;
begin
  perform pg_temp.mk('zm' || p_n); perform pg_temp.says('zm' || p_n || '_hi', 'zm' || p_n, '2026-12-07T09:50:00+05:30', 'Hello');
  r := pg_temp.book('zy' || p_n, 'zm' || p_n, to_char(time '09:00' + (p_n::integer % 20) * interval '30 minutes', 'HH24:MI'), '2026-12-09');
  if r <> 'booked' then raise exception 'zy%: %', p_n, r; end if;
  perform pg_temp.confirm('zy' || p_n);
end $$;
select pg_temp.told(n::text) from generate_series(1, 15) n;
create function pg_temp.phone(p_lead text, p_at timestamptz, p_body text, p_by_key boolean default false) returns void language sql as $$
  insert into integrations.wa_phone_messages (tenant_id, lead_id, contact_id, phone_hmac, wamid, kind, body, sent_at)
  values (tests.tid('a'), case when not p_by_key then tests.rid(p_lead) end, case when not p_by_key then tests.rid(p_lead || '_c') end, pg_temp.h(p_lead), 'wamid.' || p_lead || p_at::text, 'text', case when not p_by_key then p_body end, p_at) $$;
create function pg_temp.asks(p_n text, p_wish text, p_text text) returns text language plpgsql as $$   -- at 11:00 they write; the visit afterwards
begin
  perform pg_temp.says('zm' || p_n || '_x', 'zm' || p_n, '2026-12-07T11:00:00+05:30', p_text);
  return pg_temp.wish('zm' || p_n || '_x', p_wish) || '/' || (pg_temp.v('zy' || p_n)).status;
end $$;
select pg_temp.pin('2026-12-07T11:01:00+05:30');
select is(pg_temp.asks('1', 'cancel', 'Cancel'), 'cancelled/cancelled', 'M1 right behind the confirmation: cancelled');
select is(pg_temp.asks('2', 'cancel_it', 'cancel it'), 'cancelled/cancelled', 'M2 "cancel it" too');
select pg_temp.phone('zm3', '2026-12-07T10:30:00+05:30', 'Your saree parcel is ready. Shall I send it?');
select is(pg_temp.asks('3', 'cancel', 'Cancel'), 'visit/confirmed', 'M3 the shop wrote from its phone in between: nothing is cancelled');
select is((pg_temp.item('zm3_x') ->> 'about_visit')::boolean, false, 'M4 and the worker is told');
select is(pg_temp.wish('zm3_x', 'cancel_visit') || (pg_temp.v('zy3')).status, 'cancelledcancelled', 'M5 words that name the visit are clear all the same');
select pg_temp.phone('zm4', '2026-12-07T10:30:00+05:30', 'x', true);
select is(pg_temp.asks('4', 'cancel_it', 'cancel it'), 'visit/confirmed', 'M6 a phone message that was filed only under the number counts too');
select pg_temp.ours(tests.rid('zo5'), 'zm5', '2026-12-07T10:30:00+05:30', 'Your saree order is ready.');
select is(pg_temp.asks('5', 'cancel', 'Cancel'), 'visit/confirmed', 'M7 our own message about an order in between: nothing is cancelled');
select pg_temp.says('zm6_p', 'zm6', '2026-12-07T10:30:00+05:30', '[image]');
select is(pg_temp.asks('6', 'cancel_it', 'cancel it'), 'visit/confirmed', 'M8 "cancel it" behind a photo of theirs: it may be the photo');
select pg_temp.says('zm7_p', 'zm7', '2026-12-07T10:30:00+05:30', '[image]');
select is(pg_temp.asks('7', 'cancel', 'Cancel'), 'cancelled/cancelled', 'M9 the bare word is still about the visit');
select pg_temp.ours(tests.rid('zo8'), 'zm8', '2026-12-07T10:30:00+05:30', 'We are not available right now.');
insert into workspace.away_reply_done (enquiry_id, workspace_id, lead_id, result, outbox_message_id) values (tests.rid('zm8_hi'), tests.tid('a'), tests.rid('zm8'), 'sent', tests.rid('zo8'));
select is(pg_temp.asks('8', 'cancel', 'Cancel'), 'cancelled/cancelled', 'M10 the away message has no topic: the visit is still meant');
select pg_temp.phone('zm9', '2026-12-07T10:30:00+05:30', 'Parcel ready'); 
select pg_temp.ours(tests.rid('zo9'), 'zm9', '2026-12-07T10:40:00+05:30', 'We are not available right now.');
insert into workspace.away_reply_done (enquiry_id, workspace_id, lead_id, result, outbox_message_id) values (tests.rid('zm9_hi'), tests.tid('a'), tests.rid('zm9'), 'sent', tests.rid('zo9'));
select is(pg_temp.asks('9', 'cancel', 'Cancel'), 'visit/confirmed', 'M11 nor does it hide the parcel before it');
select pg_temp.answered('zm9_x', 'You already have a visit. To change it reply RESCHEDULE, to cancel reply CANCEL.');
select pg_temp.pin('2026-12-07T11:05:00+05:30');
select pg_temp.says('zm9_d', 'zm9', '2026-12-07T11:04:00+05:30', 'CANCEL');
select is(pg_temp.wish('zm9_d', 'cancel') || (pg_temp.v('zy9')).status, 'cancelledcancelled', 'M12 CANCEL to our answer is clear');
select pg_temp.pin('2026-12-07T11:01:00+05:30');
select pg_temp.phone('zm10', '2026-12-07T10:30:00+05:30', 'Parcel ready');
select is(pg_temp.asks('10', 'move', 'Reschedule'), 'visit/confirmed', 'M13 RESCHEDULE names the visit whatever came between');
select pg_temp.phone('zm11', '2026-12-07T11:00:30+05:30', 'ok');
select is(pg_temp.asks('11', 'cancel', 'Cancel'), 'cancelled/cancelled', 'M14 what the shop wrote after it changes nothing about what they meant');
-- another conversation of the same person is the same WhatsApp chat
insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid('zm12b'), tests.tid('a'), tests.rid('a_company'), tests.rid('zm12_c'));
insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, company_id, channel, body, language, category, source, status, reason, request_sha256, created_by, created_at)
values (tests.rid('zo12'), tests.tid('a'), tests.rid('zm12b'), tests.rid('zm12_c'), tests.rid('a_company'), 'whatsapp', 'Your saree order is ready.', 'en', 'other', 'system', 'queued', 'auto_allowed', pg_temp.h('zo12'), tests.uid('a_owner'), '2026-12-07T10:30:00+05:30');
select pg_temp.sent(tests.rid('zo12'), '2026-12-07T10:30:00+05:30');
select is(pg_temp.asks('12', 'cancel', 'Cancel'), 'visit/confirmed', 'M15 an order message in another conversation with the same person counts');
-- two visits
select pg_temp.phone('zm13', '2026-12-07T10:30:00+05:30', 'Parcel ready');
select pg_temp.pin('2026-12-07T10:20:00+05:30');
select is(pg_temp.book('zy20', 'zm13', '18:30', '2026-12-10'), 'booked', 'M16 (a second visit)');
select pg_temp.pin('2026-12-07T11:01:00+05:30');
update public.store_visits set status = 'cancelled', closed_at = app.outbox_now() where id = tests.rid('zy13');
select is(pg_temp.book('zy21', 'zm13', '18:00', '2026-12-10'), 'booked', 'M17 (and a third; the one we told them about is off)');
select pg_temp.says('zm13_x', 'zm13', '2026-12-07T11:00:00+05:30', 'Cancel');
select is((select r::jsonb ->> 'status' || '/' || (r::jsonb ->> 'wish') from (select pg_temp.w(format('select public.scheduler_visit_wish(%L, %L)::text', tests.rid('zm13_x'), 'cancel')) r) q), 'which/tell', 'M18 two visits behind a parcel: asked which, not to cancel it');
select pg_temp.asked('zm13_x', 'zm13', '2026-12-07T11:01:00+05:30');
select pg_temp.pin('2026-12-07T11:03:00+05:30');
select pg_temp.says('zm13_n', 'zm13', '2026-12-07T11:02:00+05:30', '1');
select is(pg_temp.wish('zm13_n', 'number', 1) || (select count(*) from public.store_visits where lead_id = tests.rid('zm13') and status = 'booked')::text, 'visit2', 'M19 and the number cancels nothing');
-- a number is an answer to "which visit?" only while nobody of the shop asked something else
select pg_temp.pin('2026-12-07T10:20:00+05:30');
select is(pg_temp.book('zy22', 'zm14', '17:00', '2026-12-10'), 'booked', 'M20 (two visits)');
insert into workspace.visit_asks (enquiry_id, workspace_id, lead_id, wish, choices, at) values (tests.rid('zm14_hi'), tests.tid('a'), tests.rid('zm14'), 'cancel', array[tests.rid('zy14'), tests.rid('zy22')], '2026-12-07T10:50:00+05:30');
select pg_temp.asked('zm14_hi', 'zm14', '2026-12-07T10:50:00+05:30');
select pg_temp.phone('zm14', '2026-12-07T10:55:00+05:30', 'Which saree, 1 or 2?');
select pg_temp.pin('2026-12-07T11:01:00+05:30');
select pg_temp.says('zm14_n', 'zm14', '2026-12-07T11:00:00+05:30', '2');
select is(pg_temp.wish('zm14_n', 'number', 2), 'none', 'M21 "1 or 2?" from the shop''s phone: the number is not about the visits');
select is(pg_temp.w(format('select public.scheduler_visit_wish(%L, %L)::text', tests.rid('zm14_n'), 'cancel_all')), 'ERR:22023', 'M22 no other word is taken');

select * from finish();
rollback;
