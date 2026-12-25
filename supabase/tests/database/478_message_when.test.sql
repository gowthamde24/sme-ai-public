-- "When will my message go?" (migration 20261231998825): the morning is said at once, "send now" never makes two messages and never skips the night, the AI is named once, a deleted message is not a question, a waiting one not an answer.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid('channel'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'channel@staff.test', now(), jsonb_build_object('display_name', 'channel'), now(), now();
select app.operator_register_channel_agent('channel@staff.test');
update public.platform_flags set enabled = true where key = 'outbox_enabled';
insert into integrations.whatsapp_accounts (tenant_id, waba_id, phone_number_id, coexistence, token_ref, status, created_by)
values (tests.tid('a'), '100000000000009', '200000000000001', true, 'default', 'active', tests.uid('a_owner'));

create function pg_temp.pin(p_instant timestamptz) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant::text);
end $fn$;
create function pg_temp.q(p_user text, p_sql text, p_aal text default 'aal1') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.j(p text, k text) returns text language sql as $$ select case when p like 'ERR:%' then p else (p::jsonb) ->> k end $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select encode(sha256(convert_to(p, 'UTF8')), 'hex') $$;
-- a customer writes (or deletes) at the pinned moment
create function pg_temp.writes(p_from text, p_text text, p_kind text default 'text') returns text language sql as $$
  select pg_temp.q('channel', format($q$select public.wa_ingest_inbound('200000000000001', %L, %L, 'Person', %L, %L, %L::timestamptz, %L, 1, false) ->> 'outcome'$q$, 'w.' || p_from || extract(epoch from app.outbox_now())::text || p_kind, p_from, p_kind, p_text, app.outbox_now(), pg_temp.h(p_from)))
$$;
create function pg_temp.lead(p_from text) returns uuid language sql as $$
  select l.id from public.leads l join public.contacts c on c.id = l.contact_id where l.tenant_id = tests.tid('a') and c.phone = '+' || p_from order by l.created_at limit 1 $$;
create function pg_temp.sub(p_msg text, p_from text, p_text text, p_source text default 'assistant', p_cat text default 'followup') returns text language sql as $$
  select pg_temp.q('a_owner', format($q$select public.outbox_submit(%L, %L, %L, 'whatsapp', %L, 'en', %L, %L, false, false, '{}'::uuid[], false, null)$q$, tests.rid(p_msg), tests.tid('a'), pg_temp.lead(p_from), p_text, p_cat, p_source)) $$;
create function pg_temp.say(p_msg text, p_hold int default 30) returns text language sql as $$
  select pg_temp.q('a_owner', format($q$select public.outbox_approve_said(%L, %L, %s)$q$, tests.tid('a'), tests.rid(p_msg), p_hold)) $$;
create function pg_temp.now_(p_msg text, p_user text default 'a_owner') returns text language sql as $$
  select pg_temp.q(p_user, format($q$select public.outbox_send_now(%L, %L)$q$, tests.tid('a'), tests.rid(p_msg))) $$;
create function pg_temp.undo(p_msg text) returns text language sql as $$
  select pg_temp.j(pg_temp.q('a_owner', format($q$select public.outbox_unsend_said(%L, %L)$q$, tests.tid('a'), tests.rid(p_msg))), 'status') $$;
create function pg_temp.at(p_msg text) returns text language sql as $$ select to_char(scheduled_for at time zone 'Asia/Kolkata', 'MM-DD HH24:MI:SS') from public.outbox_messages where id = tests.rid(p_msg) $$;
create function pg_temp.claim() returns int language sql as $$ select jsonb_array_length(app.outbox_claim_due_core(tests.tid('a'), 50, false)) $$;
create function pg_temp.row(p_from text, k text) returns text language sql as $$
  select pg_temp.q('a_sales', format($q$select x ->> %L from jsonb_array_elements(public.conversation_list(%L)) x where x ->> 'lead_id' = %L$q$, k, tests.tid('a'), pg_temp.lead(p_from))) $$;
create function pg_temp.item(p_from text, n int, k text) returns text language sql as $$
  select pg_temp.q('a_sales', format($q$select public.conversation_thread(%L, %L) -> 'items' -> %s ->> %L$q$, tests.tid('a'), pg_temp.lead(p_from), n, k)) $$;

-- six people wrote two days ago (their WhatsApp window is closed)
select pg_temp.pin('2026-10-03 12:00:00+05:30');
select is(pg_temp.writes('001100000' || n, 'Hello'), 'stored', 'setup ' || n) from generate_series(1, 6) n;

-- A. by night the morning is said at once
select pg_temp.pin('2026-10-05 23:44:00+05:30');
select is(pg_temp.j(pg_temp.sub('m1', '0011000001', 'How are you?'), 'status'), 'needs_approval', 'A0 the assistant''s message waits for the owner''s words');
select is((pg_temp.j(pg_temp.say('m1'), 'scheduled_for'))::timestamptz, '2026-10-06 09:00:00+05:30'::timestamptz, 'A1 23:44: it is queued for tomorrow 9:00, and the answer says so');
select is((pg_temp.item('0011000001', 0, 'goes_at'))::timestamptz, '2026-10-06 09:00:00+05:30'::timestamptz, 'A2 the chat says when it goes');
select is((pg_temp.row('0011000001', 'goes_at'))::timestamptz, '2026-10-06 09:00:00+05:30'::timestamptz, 'A3 so does the list');
select is(pg_temp.row('0011000001', 'reply_state'), 'waiting_morning', 'A4 a waiting message is not an answer yet');
select is(pg_temp.claim(), 0, 'A5 nothing goes at night');
select pg_temp.pin('2026-10-06 00:30:00+05:30');
select is(pg_temp.j(pg_temp.now_('m1'), 'status'), 'queued', 'A6 send now at night is no error');
select is(pg_temp.at('m1'), '10-06 09:00:00', 'A7 and does not skip the quiet hours');
select is(pg_temp.claim(), 0, 'A8 still nothing went');
select pg_temp.sub('m2', '0011000002', 'How are you?');
select is((pg_temp.j(pg_temp.say('m2'), 'scheduled_for'))::timestamptz, '2026-10-06 09:00:00+05:30'::timestamptz, 'A9 after midnight it is the same day');
select is(pg_temp.undo('m2'), 'blocked', 'A10 undo works all night, not only 30 seconds');
select is(pg_temp.now_('m2'), 'ERR:SM501', 'A11 a message that was undone is not sent by "send now"');
select is((pg_temp.q('a_owner', format($q$select public.outbox_quiet_until(%L) ->> 'goes_at'$q$, tests.tid('a'))))::timestamptz, '2026-10-06 09:00:00+05:30'::timestamptz, 'A12 the business is in its quiet hours');
insert into public.outbox_settings (tenant_id, quiet_start_hour, quiet_end_hour, updated_by) values (tests.tid('a'), 22, 8, tests.uid('a_owner'))
  on conflict (tenant_id) do update set quiet_start_hour = 22, quiet_end_hour = 8;
select pg_temp.sub('m3', '0011000003', 'How are you?');
select is((pg_temp.j(pg_temp.say('m3'), 'scheduled_for'))::timestamptz, '2026-10-06 08:00:00+05:30'::timestamptz, 'A13 the business''s own hour');
update public.outbox_settings set quiet_start_hour = 21, quiet_end_hour = 9 where tenant_id = tests.tid('a');
select pg_temp.sub('m4', '0011000004', 'How are you?');
select pg_temp.say('m4', 86400);
select is(pg_temp.at('m4'), '10-07 00:30:00', 'A14 a hold for the owner''s own WhatsApp keeps its day');
select is(pg_temp.now_('m4'), 'ERR:SM501', 'A15 and "send now" does not send it');

-- B. by day: 30 seconds, or now; one message whoever is first
select pg_temp.pin('2026-10-06 14:00:00+05:30');
select is(pg_temp.claim(), 2, 'B0 the two that waited went in the morning (m1 and m3)');
select pg_temp.sub('m5', '0011000005', 'How are you?');
select is(pg_temp.now_('m5'), 'ERR:SM501', 'B1 a message nobody approved is not sent');
select pg_temp.say('m5');
select is(pg_temp.at('m5'), '10-06 14:00:30', 'B2 by day: the 30 seconds as before');
select is(pg_temp.item('0011000005', 0, 'goes_at'), null, 'B3 no morning to wait for');
select is(pg_temp.row('0011000005', 'reply_state'), 'waiting', 'B4 it waits its seconds');
select is(pg_temp.claim(), 0, 'B5 not due yet');
select is(pg_temp.now_('m5', 'a_sales'), 'ERR:42501', 'B6 Sales cannot (as for Undo)');
select is(pg_temp.now_('m5', 'b_owner'), 'ERR:42501', 'B7 nor another business');
select is(pg_temp.now_('m5', 'a_viewer'), 'ERR:42501', 'B8 nor a Viewer');
select is(pg_temp.j(pg_temp.now_('m5'), 'status'), 'queued', 'B9 the Owner can');
select is(pg_temp.j(pg_temp.now_('m5'), 'status'), 'queued', 'B10 pressed twice');
select is(pg_temp.claim(), 1, 'B11 it is handed out once');
select is(pg_temp.j(pg_temp.now_('m5'), 'replayed'), 'true', 'B12 pressed while it is being handed over: nothing new');
select is(pg_temp.claim(), 0, 'B13 one message');
select is(pg_temp.undo('m5'), 'ERR:SM501', 'B14 undo is too late');
update public.outbox_messages set status = 'sent', sent_at = app.outbox_now(), adapter = 'fake', adapter_message_id = 'x1' where id = tests.rid('m5');
select is(pg_temp.j(pg_temp.now_('m5'), 'status'), 'sent', 'B15 after it went: it says so');
select is(pg_temp.row('0011000005', 'reply_state'), 'sent', 'B16 now it is an answer');
select is(pg_temp.q('a_owner', format($q$select public.outbox_quiet_until(%L) ->> 'goes_at'$q$, tests.tid('a'))), null, 'B17 no quiet hours by day');
select pg_temp.sub('m6', '0011000006', 'How are you?');
select is(pg_temp.row('0011000006', 'reply_state'), 'waiting_approval', 'B18 waiting for a person');
select pg_temp.pin('2026-10-06 20:59:45+05:30');
select is((pg_temp.j(pg_temp.say('m6'), 'scheduled_for'))::timestamptz, '2026-10-07 09:00:00+05:30'::timestamptz, 'B19 the 30 seconds end inside the quiet hours: the morning');

-- C. a reply inside the customer's open window still goes at night
select pg_temp.pin('2026-10-06 22:00:00+05:30');
select is(pg_temp.writes('0011000001', 'Are you there?'), 'stored', 'C0');
select pg_temp.sub('m7', '0011000001', 'Yes, we are.', 'assistant', 'info');
select pg_temp.say('m7');
select is(pg_temp.at('m7'), '10-06 22:00:30', 'C1 the claim lets it through, so the 30 seconds are true');
select is(pg_temp.item('0011000001', 0, 'goes_at'), null, 'C2 and no morning is said');

-- D. the AI is named once
select is(app.outbox_says_ai(x), w, 'D ' || coalesce(x, 'null')) from (values
  ('Hi Asha, this is the AI assistant from Lakshmi Silks. When will you come?', true),
  ('Hello, this is the AI assistant of Asha Silks. Can we ask you a quick question? Just reply here.', true),
  ('Hi! I''m Asha Silks''s AI assistant. Your saree is ready.', true),
  ('This message is from the business''s AI assistant.', true),
  ('నమస్కారం అండీ, నేను Asha Silks నుంచి AI assistant ని. ఒక చిన్న question అడగొచ్చా? ఇక్కడే reply ఇవ్వండి.', true),
  ('నమస్కారం, నేను ఆశా సిల్క్స్ AI అసిస్టెంట్‌ని. చీర రెడీ.', true),
  ('नमस्ते जी, मैं Asha Silks की AI assistant हूँ। एक छोटा question पूछ सकती हूँ?', true),
  ('नमस्ते, मैं आशा सिल्क्स की एआई सहायक हूँ।', true),
  ('ನಮಸ್ಕಾರ ರೀ, ನಾನು Asha Silks ನಿಂದ AI assistant. ಒಂದು ಚಿಕ್ಕ question ಕೇಳ್ಬಹುದಾ?', true),
  ('ನಮಸ್ಕಾರ, ನಾನು ಆಶಾ ಸಿಲ್ಕ್ಸ್ AI ಅಸಿಸ್ಟೆಂಟ್. ಸೀರೆ ರೆಡಿ.', true),
  ('How are you?', false), ('Our AI assistant will call you tomorrow.', false), ('Is this the AI assistant from your shop?', false), ('This is not the AI assistant from Asha Silks.', false),
  ('I''m not an AI assistant.', false), ('This is the AI assistant software we sell.', false), ('నేను AI assistant ని కాదు.', false), ('AI assistant ని కొనండి.', false), ('मैं AI assistant नहीं हूँ।', false),
  ('हमारी AI assistant आपको कॉल करेगी।', false), ('ನಾನು AI assistant ಅಲ್ಲ.', false), ('ನಮ್ಮ AI assistant ನಿಮಗೆ ಕಾಲ್ ಮಾಡುತ್ತದೆ.', false), (null, false)) t(x, w);
select pg_temp.pin('2026-10-06 15:00:00+05:30');
select is(pg_temp.writes('0011000007', 'Hello'), 'stored', 'D0');
select is(pg_temp.writes('0011000008', 'Hello'), 'stored', 'D0');
select is(pg_temp.j(pg_temp.sub('d1', '0011000007', 'Hi Asha, this is the AI assistant from Lakshmi Silks. When will you come?'), 'disclosure_added'), 'false', 'D1 the text says it: no second line');
select is((select body from public.outbox_messages where id = tests.rid('d1')), 'Hi Asha, this is the AI assistant from Lakshmi Silks. When will you come?', 'D2 the words are the owner''s');
select is(pg_temp.j(pg_temp.sub('d2', '0011000008', 'When will you come?'), 'disclosure_added'), 'true', 'D3 the text does not say it: the line is added');
select ok((select body like '%This message is from the business''s AI assistant.' from public.outbox_messages where id = tests.rid('d2')), 'D4 as today');

-- E. a deleted message
select pg_temp.pin('2026-10-08 10:00:00+05:30');
select is(pg_temp.writes('0011000009', 'Do you have blue?'), 'stored', 'E0');
select is(pg_temp.row('0011000009', 'unread'), 'true', 'E1 a question is unread');
select pg_temp.pin('2026-10-08 10:05:00+05:30');
select pg_temp.q('a_owner', format($q$select public.conversation_set_assistant(%L, %L, false)$q$, tests.tid('a'), pg_temp.lead('0011000009')));
select is(pg_temp.row('0011000009', 'handled_by'), 'needs_you', 'E2 and needs you');
insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, channel, body, language, category, status, reason, request_sha256, created_by, source, created_at, sent_at, adapter, adapter_message_id)
select tests.rid('e1'), l.tenant_id, l.id, l.contact_id, 'whatsapp', 'Yes, we do.', 'en', 'info', 'queued', 'auto_allowed', md5('e1') || md5('e1'), tests.uid('a_owner'), 'owner', app.outbox_now(), null, null, null from public.leads l where l.id = pg_temp.lead('0011000009');
update public.outbox_messages set status = 'sent', sent_at = app.outbox_now(), adapter = 'fake', adapter_message_id = 'x2' where id = tests.rid('e1');
select pg_temp.q('a_sales', format($q$select public.conversation_mark_read(%L, %L)$q$, tests.tid('a'), pg_temp.lead('0011000009')));
select is(pg_temp.row('0011000009', 'handled_by'), 'done', 'E3 answered');
select pg_temp.pin('2026-10-08 10:10:00+05:30');
select is(pg_temp.writes('0011000009', null, 'revoke'), 'stored', 'E4 the customer deletes a message');
select is(pg_temp.row('0011000009', 'preview') || '/' || pg_temp.row('0011000009', 'last_kind'), '[message deleted]/deleted', 'E5 the list says deleted');
select is(pg_temp.item('0011000009', 0, 'text') || '/' || pg_temp.item('0011000009', 0, 'kind'), '[message deleted]/deleted', 'E6 so does the chat');
select is(pg_temp.item('0011000009', 2, 'text') || coalesce(pg_temp.item('0011000009', 2, 'kind'), ''), 'Do you have blue?', 'E7 other messages have no kind');
select is(pg_temp.row('0011000009', 'handled_by'), 'done', 'E8 a deletion alone needs nobody');
select is(pg_temp.row('0011000009', 'unread'), 'false', 'E9 and is not unread');
select pg_temp.pin('2026-10-08 10:12:00+05:30');
select is(pg_temp.writes('0011000009', 'And red?'), 'stored', 'E10');
select pg_temp.pin('2026-10-08 10:13:00+05:30');
select is(pg_temp.writes('0011000009', null, 'revoke'), 'stored', 'E11 they ask, then delete another message');
select is(pg_temp.row('0011000009', 'handled_by') || '/' || pg_temp.row('0011000009', 'unread'), 'needs_you/true', 'E12 the question still needs you');

-- F. who may call what
select ok(not has_function_privilege('anon', 'public.outbox_send_now(uuid, uuid)', 'execute') and not has_function_privilege('anon', 'public.outbox_quiet_until(uuid)', 'execute'), 'F1 nobody without a sign-in');
select ok(not has_function_privilege('authenticated', 'app.outbox_says_ai(text)', 'execute') and not has_function_privilege('authenticated', 'app.outbox_goes_at(text, timestamptz)', 'execute'), 'F2 the helpers stay inside');
select * from finish();
rollback;
