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
create function pg_temp.st(p text) returns text language sql as $$ select case when p like 'ERR:%' then p else coalesce(p::jsonb #>> '{message,status}', p::jsonb ->> 'outcome') || '/' || coalesce(p::jsonb #>> '{message,reason}', '') end $$;
create function pg_temp.v(p_visit text) returns public.store_visits language sql as $$ select * from public.store_visits where id = tests.rid(p_visit) $$;
create function pg_temp.remind(p_visit text, p_kind text default 'evening_before') returns boolean language sql as $$
  select exists (select 1 from jsonb_array_elements(pg_temp.w(format('select public.scheduler_due_reminders(%L)::text', tests.tid('a')))::jsonb) e where e ->> 'visit_id' = tests.rid(p_visit)::text and e ->> 'kind' = p_kind) $$;

insert into public.outbox_settings (tenant_id, auto_send_enabled, per_customer_daily_limit, quiet_start_hour, quiet_end_hour, updated_by) values (tests.tid('a'), true, 2, 21, 9, tests.uid('a_owner'))
  on conflict (tenant_id) do update set auto_send_enabled = true, per_customer_daily_limit = 2;
insert into integrations.whatsapp_accounts (tenant_id, waba_id, phone_number_id, token_ref, status) values (tests.tid('a'), '1234567890', '9876543210', 'WA_TOKEN_A', 'active');

-- A. who may
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname in ('scheduler_visit_words_pending', 'scheduler_visit_words_seen', 'scheduler_visit_words_submit')
  and p.prosecdef and p.proconfig @> array['search_path=""'] and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 3::bigint, 'A1 three security-definer functions, signed-in only, search_path fixed');
select is((select count(*) from information_schema.role_table_grants where table_schema = 'workspace' and table_name = 'visit_words' and grantee in ('anon', 'authenticated', 'PUBLIC', 'service_role')), 0::bigint, 'A2 the table is closed to every client role');
select ok((select relrowsecurity and relforcerowsecurity from pg_class where oid = 'workspace.visit_words'::regclass), 'A3 row security on and forced');
select is(pg_temp.sc('a_owner', 'select public.scheduler_visit_words_pending(5)::text'), 'ERR:42501', 'A4 the Owner is not the worker');
select is(pg_temp.sc('b_owner', 'select public.scheduler_visit_words_pending(5)::text'), 'ERR:42501', 'A5 nor another business');
select is(pg_temp.sc('a_owner', format('select public.scheduler_visit_words_seen(%L)::text', tests.rid('x'))), 'ERR:42501', 'A6 marking is the worker''s');
select is(pg_temp.answer('x', 'Hello there', 'a_owner'), 'ERR:42501', 'A7 answering too');
select is(pg_temp.w('select public.scheduler_visit_words_pending(0)::text'), 'ERR:22023', 'A8 a limit of zero is refused');
select is(has_function_privilege('authenticated', 'app.visit_answer(uuid, uuid)', 'execute') or has_function_privilege('authenticated', 'app.visit_told_lately(public.store_visits, timestamptz)', 'execute'), false, 'A9 the inner rules are nobody''s to call');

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

select * from finish();
rollback;
