-- The daily limit (migration 20261231998844): 10 where nobody set it, any number or no limit where the shop chose so, a guard against a loop, and a reply that a person typed is not refused for it while the customer's window is open. Everything automatic keeps the limit.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.seed_t008();
select tests.seed_t009();
select app.operator_set_outbox(true);
select app.operator_register_scheduler('outsider@test.local');
select app.operator_enable_assistant((select slug from public.tenants where id = tests.tid('a')));
create function pg_temp.pin(p_instant timestamptz) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant::text);
end $fn$;
create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select md5(p) || md5(p || 'x') $$;
-- a customer: contact + lead + the suppression key + (optionally) the WhatsApp consent
create function pg_temp.mk(p_label text, p_tenant text default 'a', p_consent boolean default true) returns void language plpgsql as $$
begin
  insert into public.contacts (id, tenant_id, company_id, full_name, phone)
  values (tests.rid(p_label || '_c'), tests.tid(p_tenant), tests.rid(p_tenant || '_company'), 'Contact ' || p_label, '+00 9' || lpad((abs(hashtext(p_label)) % 100000)::text, 5, '0'));
  insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid(p_label), tests.tid(p_tenant), tests.rid(p_tenant || '_company'), tests.rid(p_label || '_c'));
  if p_tenant = 'a' then
    perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, tests.rid(p_label || '_c'), jsonb_build_object('version', 1, 'phone', pg_temp.h(p_label || '_p'))::text));
    if p_consent then
      perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_consent(%L, %L, 'whatsapp', 'granted', 'explicit_consent', 'web_form', 'form:cq')$q$, tests.tid(p_tenant), tests.rid(p_label || '_c')));
    end if;
  end if;
end $$;
create function pg_temp.inbound(p_lead text, p_at text, p_body text default 'Is the green saree in stock?') returns uuid language plpgsql as $$
declare v uuid := gen_random_uuid();
begin
  insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via) values (v, tests.tid('a'), tests.rid(p_lead), 'whatsapp', p_at::timestamptz, p_body, 'manual');
  return v;
end $$;
create function pg_temp.see(p_lead text, p_user text default 'a_owner') returns jsonb language plpgsql as $$
declare r text; begin r := pg_temp.sc(p_user, format($q$select public.queued_reply_hello(%L, %L)::text$q$, tests.tid('a'), tests.rid(p_lead))); return case when r like 'ERR:%' then to_jsonb(r) else r::jsonb end; end $$;
-- a press on Send in a page that showed the hello (p_hello null = exactly what the page was told; '-' = an older page, which sends none)
create function pg_temp.q(p_lead text, p_text text, p_client text, p_user text default 'a_owner', p_hello text default null, p_aal text default 'aal2') returns text language sql as $$
  select pg_temp.sc(p_user, case when p_hello = '-' then format($q$select public.queued_reply_create(%L, %L, %L, %L)::text$q$, tests.tid('a'), tests.rid(p_lead), p_text, tests.rid(p_client))
                                 else format($q$select public.queued_reply_create(%L, %L, %L, %L, null, %L)::text$q$, tests.tid('a'), tests.rid(p_lead), p_text, tests.rid(p_client), coalesce(p_hello, pg_temp.see(p_lead, p_user) -> 'next' ->> 'text')) end, p_aal)
$$;
create function pg_temp.sch(p_sql text) returns text language sql as $$ select pg_temp.sc('outsider', p_sql) $$;
create function pg_temp.pending() returns jsonb language plpgsql as $$
declare r text;
begin r := pg_temp.sch('select public.scheduler_auto_reply_pending(10)::text'); return case when r like 'ERR:%' then jsonb_build_array(r) else r::jsonb end; end $$;
create function pg_temp.has(p_enq uuid) returns boolean language sql as $$ select exists (select 1 from jsonb_array_elements(pg_temp.pending()) e where e ->> 'enquiry_id' = p_enq::text) $$;
create function pg_temp.mkt(p_id text, p_name text, p_body text) returns void language plpgsql as $$
begin
  perform pg_temp.sc('a_owner', format($q$select public.wa_template_save(%L, %L, %L, 'en', 'utility', 'followup', %L, null)$q$, tests.rid(p_id), tests.tid('a'), p_name, p_body));
  perform pg_temp.sc('a_owner', format($q$select public.wa_template_set_status(%L, %L, 'submitted')$q$, tests.tid('a'), tests.rid(p_id)));
  perform pg_temp.sc('a_owner', format($q$select public.wa_template_set_status(%L, %L, 'approved')$q$, tests.tid('a'), tests.rid(p_id)));
end $$;
update public.platform_flags set enabled = true where key = 'outbox_enabled';
select pg_temp.sc('a_owner', format($q$select public.whatsapp_account_save(%L, '200000000000001', '100000000000001', '+91 98765 43210', true, 'shop_a')$q$, tests.tid('a')));
select pg_temp.sc('a_owner', format($q$select public.whatsapp_account_set_status(%L, 'active')$q$, tests.tid('a')));
select pg_temp.mkt('dl_tpl', 'continue_chat', 'Hi {{1}}, you contacted {{2}} about {{3}}. Reply here if you would like to continue.');
create function pg_temp.sub(p_id text, p_lead text, p_source text, p_category text default 'reply_to_inbound', p_text text default 'We are open today.') returns text language sql as $$
  select split_part(r, '|', 1) || '/' || split_part(r, '|', 2) from (select (x ->> 'status') || '|' || (x ->> 'reason') as r from (select app.outbox_submit_core(tests.uid('a_owner'), tests.rid(p_id), tests.tid('a'), tests.rid(p_lead), 'whatsapp', p_text, 'en', p_category, p_source) as x) y) z $$;
create function pg_temp.st(p_id text) returns text language sql as $$ select status || '/' || reason from public.outbox_messages where id = tests.rid(p_id) $$;
create function pg_temp.fill(p_lead text, p_n integer, p_source text default 'assistant') returns void language sql as $$
  insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, company_id, channel, body, language, category, source, status, reason, request_sha256, created_by, created_at)
  select gen_random_uuid(), tests.tid('a'), tests.rid(p_lead), tests.rid(p_lead || '_c'), tests.rid('a_company'), 'whatsapp', 'Earlier message.', 'en', 'reply_to_inbound', p_source, 'queued', 'auto_allowed', repeat('0', 64), tests.uid('a_owner'), app.outbox_now()
    from generate_series(1, p_n);
  update public.outbox_messages set status = 'sent', sent_at = app.outbox_now(), adapter = 'whatsapp', adapter_message_id = 'wamid.' || id, attempts = 1 where lead_id = tests.rid(p_lead) and body = 'Earlier message.' and status = 'queued' $$;

-- A. ten where nobody set it
delete from public.outbox_settings where tenant_id in (tests.tid('a'), tests.tid('b'));
select is(app.outbox_limit(tests.tid('a')), 10, 'A1 no saved row: ten a day');
select is((pg_temp.sc('a_owner', format('select public.outbox_settings_get(%L)::text', tests.tid('a')))::jsonb ->> 'per_customer_daily_limit'), '10', 'A2 the settings page says so');
select is((select c ->> 'value' from jsonb_array_elements(app.limits_json(tests.tid('a')) -> 'caps') c where c ->> 'key' = 'messages_per_customer_per_day'), '10', 'A3 and the limits');
insert into public.outbox_settings (tenant_id) values (tests.tid('b'));
select is(app.outbox_limit(tests.tid('b')), 10, 'A4 a new row has ten');
select is(pg_temp.sc('a_owner', format('select public.limits_tighten(%L, %L)::text', tests.tid('a'), '{"message_quiet_hours": {"start_hour": 20}}'))::jsonb ->> 'ok', 'true', 'A5 another limit is made tighter');
select is(app.outbox_limit(tests.tid('a')), 10, 'A6 ... and does not write an old usual into the row');
select is(pg_temp.sc('a_owner', format('select public.outbox_set_settings(%L, true, 3)', tests.tid('a')))::jsonb ->> 'per_customer_daily_limit', '3', 'A7 the Owner may choose 3');
select is(app.outbox_limit(tests.tid('a')), 3, 'A8 ... and it is 3');

-- B. the evening that was seen: hello, two photo messages, and the text that waited (limit 3)
select pg_temp.pin(timestamptz '2026-11-01 14:00:00+05:30');
select pg_temp.mk(x) from unnest(array['d1', 'd2', 'd3', 'd4', 'd5', 'd6', 'd7', 'd8']) x;
select pg_temp.inbound('d1', '2026-10-30 13:00:00+05:30', 'Hello');
select pg_temp.q('d1', 'Thank you, here are the photos.', 'd1_q');
update public.outbox_messages set status = 'sent', sent_at = app.outbox_now(), scheduled_for = null, adapter = 'whatsapp', adapter_message_id = 'wamid.dl', attempts = 1 where id = (select template_message_id from public.queued_replies where client_id = tests.rid('d1_q'));
select pg_temp.fill('d1', 2);
select pg_temp.pin(timestamptz '2026-11-01 14:05:00+05:30');
select pg_temp.inbound('d1', '2026-11-01 14:05:00+05:30', 'Hi');
select is((select m.status || '/' || q.status from public.queued_replies q join public.outbox_messages m on m.id = q.outbox_message_id where q.client_id = tests.rid('d1_q')), 'queued/released', 'B1 the customer answers: the waiting text goes, the limit does not take it');
select is((select count(*)::int from jsonb_array_elements(app.outbox_claim_due_core(tests.tid('a'), 20, false)) x where x ->> 'body' = 'Thank you, here are the photos.'), 1, 'B2 ... and the sender takes it');

-- C. only what a person typed, only as a reply, only in an open window
select pg_temp.inbound('d2', '2026-11-01 13:00:00+05:30');
select pg_temp.fill('d2', 3);
select is(pg_temp.sub('c1', 'd2', 'assistant'), 'blocked/daily_limit', 'C1 the assistant''s reply keeps the limit');
select is(pg_temp.sub('c2', 'd2', 'system'), 'blocked/daily_limit', 'C2 the system''s too');
select is(pg_temp.sub('c3', 'd2', 'owner', 'followup'), 'blocked/daily_limit', 'C3 a follow-up by a person too (a template is one)');
select is(pg_temp.sub('c4', 'd2', 'owner', 'info'), 'blocked/daily_limit', 'C4 and a photo or a detail sent by hand');
select is(pg_temp.sub('c5', 'd2', 'owner'), 'queued/auto_allowed', 'C5 a typed reply goes');
select is((select count(*)::int from public.outbox_messages where lead_id = tests.rid('d2') and status in ('queued', 'sent')), 4, 'C6 it counts');
select is(pg_temp.sub('c7', 'd2', 'assistant', 'reply_to_inbound', 'One more thing.'), 'blocked/daily_limit', 'C7 ... for the assistant, which stays at its limit');
select pg_temp.inbound('d3', '2026-10-30 13:00:00+05:30');
select pg_temp.fill('d3', 3);
select is(pg_temp.sub('c8', 'd3', 'owner'), 'blocked/daily_limit', 'C8 the window is closed: the limit holds');
select is(app.outbox_reply_typed(tests.tid('a'), null, 'owner', 'reply_to_inbound', app.outbox_now()), false, 'C9 no contact: no');

-- D. every other rule is as it was
select pg_temp.inbound(x, '2026-11-01 13:00:00+05:30') from unnest(array['d4', 'd5', 'd6', 'd7', 'd8']) x;
select pg_temp.fill(x, 3) from unnest(array['d4', 'd5', 'd6', 'd7', 'd8']) x;
select is(pg_temp.sub('d4_m', 'd4', 'owner'), 'queued/auto_allowed', 'D0 (a typed reply waits to be sent)');
select pg_temp.sc('a_owner', format($q$select public.record_consent(%L, %L, 'whatsapp', 'withdrawn', 'customer_request', 'whatsapp', 'stop:dl')$q$, tests.tid('a'), tests.rid('d4_c')));
update public.contacts set whatsapp_consent = 'withdrawn' where id = tests.rid('d4_c');
select is(pg_temp.sub('d4_n', 'd4', 'owner'), 'blocked/stopped', 'D1 STOP: a typed reply is refused, over the limit too');
update public.contacts set phone = null where id = tests.rid('d5_c');
select is(pg_temp.sub('d5_m', 'd5', 'owner'), 'blocked/no_phone', 'D2 no number: refused');
select is(pg_temp.sub('d6_m', 'd6', 'owner', 'reply_to_inbound', 'It is Rs 500 for you.'), 'needs_approval/money', 'D3 a price still waits for an OK');
select is(pg_temp.sc('a_owner', format('select public.outbox_decide(%L, %L, ''approve'')', tests.tid('a'), tests.rid('d6_m')))::jsonb ->> 'status', 'queued', 'D4 ... and the OK sends it, over the limit');
update public.outbox_settings set per_customer_daily_limit = 20 where tenant_id = tests.tid('a');
select is(pg_temp.sub('d7_m', 'd7', 'assistant', 'reply_to_inbound', 'It is Rs 700 for you.'), 'needs_approval/money', 'D5 an answer of the assistant waits for an OK');
update public.outbox_settings set per_customer_daily_limit = 3 where tenant_id = tests.tid('a');
select is(pg_temp.sc('a_owner', format('select public.outbox_decide(%L, %L, ''approve'')', tests.tid('a'), tests.rid('d7_m')))::jsonb ->> 'reason', 'daily_limit', 'D6 ... and keeps the limit: a person approved it, but did not type it');
select app.outbox_claim_due_core(tests.tid('a'), 50, false);
select is(pg_temp.st('d4_m'), 'blocked/stopped', 'D7 STOP after the press: the sender refuses it');
select is((select (claimed_at is not null)::text from public.outbox_messages where id = tests.rid('c5')), 'true', 'D8 the sender takes the typed reply, over the limit');
-- the night: as before, a typed reply goes inside the window; outside it nothing changes
select pg_temp.pin(timestamptz '2026-11-01 23:00:00+05:30');
select is(pg_temp.sub('d8_m', 'd8', 'owner'), 'queued/auto_allowed', 'D9 at night a typed reply inside the window goes, as before (998740)');
update public.outbox_settings set auto_send_enabled = false where tenant_id = tests.tid('a');
select is(pg_temp.sub('d8_n', 'd8', 'owner', 'reply_to_inbound', 'See you.'), 'needs_approval/auto_off', 'D10 automatic sending off: the press approves it, as before');
select is((select count(*)::int from unnest(array['anon', 'authenticated', 'service_role']) r where has_function_privilege(r, 'app.outbox_reply_typed(uuid, uuid, text, text, timestamptz)', 'execute')), 0, 'D11 the rule is the database''s own');
-- E. the shop's own number, and no limit
select pg_temp.pin(timestamptz '2026-11-02 11:00:00+05:30');
create function pg_temp.save(p_limit text, p_more text default '') returns text language sql as $$
  select case when r like 'ERR:%' then r else coalesce(r::jsonb ->> 'per_customer_daily_limit', 'none') end from (select pg_temp.sc('a_owner', format('select public.outbox_set_settings(%L, true, %s%s)', tests.tid('a'), p_limit, p_more)) as r) x $$;
create function pg_temp.cap() returns text language sql as $$
  select coalesce(c ->> 'value', 'none') || '/' || (c ->> 'can_tighten') from jsonb_array_elements(app.limits_json(tests.tid('a')) -> 'caps') c where c ->> 'key' = 'messages_per_customer_per_day' $$;
create function pg_temp.lower(p_changes text) returns text language sql as $$
  select case when r like 'ERR:%' then r else coalesce(r::jsonb ->> 'reason', r::jsonb ->> 'ok') end from (select pg_temp.sc('a_owner', format('select public.limits_tighten(%L, %L)::text', tests.tid('a'), p_changes)) as r) x $$;
select is(pg_temp.save('37'), '37', 'E1 a number of their own, above 20');
select is(pg_temp.save('1000000'), '1000000', 'E2 a very large one');
select is(pg_temp.cap(), '1000000/true', 'E3 the limits say it');
select is(pg_temp.save('0') || ' ' || pg_temp.save('-1') || ' ' || pg_temp.save('1000001'), 'ERR:22023 ERR:22023 ERR:22023', 'E4 none, less than none and more than a million are refused');
select is(pg_temp.save('1') || ' ' || pg_temp.cap(), '1 1/false', 'E5 one is the lowest');
select is(pg_temp.save('null'), 'none', 'E6 no limit');
select is(app.outbox_limit(tests.tid('a')), null, 'E7 ... is saved as no limit, not as the usual 10');
select is((select x ? 'per_customer_daily_limit' and x -> 'per_customer_daily_limit' = 'null'::jsonb from (select pg_temp.sc('a_owner', format('select public.outbox_settings_get(%L)::text', tests.tid('a')))::jsonb as x) y), true, 'E8 the settings answer null for it');
select is(pg_temp.cap(), 'none/true', 'E9 and the limits, which can be made tighter');
select is(pg_temp.sc('a_owner', format('select public.task_call_limit_set(%L, 50)', tests.tid('a'))) not like 'ERR:%' and app.outbox_limit(tests.tid('a')) is null, true, 'E10 saving the calls per day keeps no limit');
select is(pg_temp.lower('{"message_quiet_hours": {"start_hour": 19}}') || ' ' || pg_temp.cap(), 'true none/true', 'E11 so does another limit made tighter');
select is(pg_temp.sc('a_admin', format('select public.outbox_set_settings(%L, true, null)', tests.tid('a'))) || ' ' || pg_temp.sc('a_owner', format('select public.outbox_set_settings(%L, true, null)', tests.tid('a')), 'aal1'), 'ERR:42501 ERR:SM306', 'E12 only the Owner with the second factor');
select pg_temp.mk(x) from unnest(array['e1', 'e2', 'e3']) x;
select pg_temp.inbound(x, '2026-11-02 10:30:00+05:30') from unnest(array['e1', 'e2', 'e3']) x;
select pg_temp.fill('e1', 60);
select is(pg_temp.sub('e1_m', 'e1', 'assistant'), 'queued/auto_allowed', 'E13 no limit: the assistant answers for the 61st time');
select is(pg_temp.lower('{"message_daily_limit": 250}') || ' ' || pg_temp.cap(), 'true 250/true', 'E14 from no limit to a number is tighter');
select is(pg_temp.lower('{"message_daily_limit": 251}') || ' ' || pg_temp.lower('{"message_daily_limit": 1000001}') || ' ' || pg_temp.lower('{"message_daily_limit": null}'), 'would_loosen invalid invalid', 'E15 a higher one, a wrong one and no limit are refused there');
select is(pg_temp.lower('{"message_daily_limit": 60}') || ' ' || pg_temp.sub('e1_n', 'e1', 'assistant', 'reply_to_inbound', 'Another answer.'), 'true blocked/daily_limit', 'E16 the shop''s own number holds');

-- F. the guard against a loop: 100 a day to one customer that nobody typed, whatever the shop chose
select is(pg_temp.save('null'), 'none', 'F0 (no limit)');
select pg_temp.fill('e2', 99);
select is(pg_temp.sub('f1', 'e2', 'assistant'), 'queued/auto_allowed', 'F1 the 100th goes');
select is(pg_temp.sub('f2', 'e2', 'assistant', 'reply_to_inbound', 'And one more.'), 'blocked/auto_limit', 'F2 the 101st does not');
select is(pg_temp.sub('f3', 'e2', 'system', 'visit', 'Your visit is tomorrow.'), 'blocked/auto_limit', 'F3 nor one of the system');
select is(pg_temp.sub('f4', 'e2', 'owner'), 'queued/auto_allowed', 'F4 a person''s own reply goes');
select is(pg_temp.sub('f5', 'e2', 'owner', 'followup', 'Shall we keep it for you?'), 'queued/auto_allowed', 'F5 and any other message a person sends: the shop chose no limit');
select is(pg_temp.sub('f6', 'e3', 'assistant'), 'queued/auto_allowed', 'F6 another customer is not touched');
select is(pg_temp.save('500') || ' ' || pg_temp.sub('f7', 'e2', 'assistant', 'reply_to_inbound', 'Still here.'), '500 blocked/auto_limit', 'F7 a large number of the shop does not lift it');
select pg_temp.fill('e3', 100, 'owner');
select is(pg_temp.sub('f8', 'e3', 'assistant', 'reply_to_inbound', 'It counts only its own.'), 'queued/auto_allowed', 'F8 what people sent does not count for the guard');
select pg_temp.pin(timestamptz '2026-11-03 11:00:00+05:30');
select is(app.outbox_auto_spent(tests.tid('a'), tests.rid('e2_c'), 'assistant', app.outbox_now()), false, 'F9 the next day it begins again');
select is((select count(*)::int from unnest(array['anon', 'authenticated', 'service_role']) r where has_function_privilege(r, 'app.outbox_auto_spent(uuid, uuid, text, timestamptz)', 'execute')), 0, 'F10 the guard is the database''s own');

-- G. the closing AI sentence is the plain English one in Telugu, Hindi and Kannada messages too, once, also where the earlier one is already there
select is(app.outbox_disclosure(l), 'This message is from the business''s AI assistant.', 'G1 ' || l) from unnest(array['en', 'te', 'hi', 'kn']) l;
select ok(app.outbox_disclosure(l) ~ 'AI' and app.outbox_disclosure(l) <> app.outbox_disclosure('en'), 'G2 ' || l || ' keeps its own') from unnest(array['ta', 'ml', 'mr']) l;
create temp table old_line (lang text, line text, words text, item text);
insert into old_line values ('te', 'ఈ సందేశం వ్యాపారం యొక్క AI సహాయకుడి నుండి వచ్చింది.', 'ఈ ధర ₹500 మాత్రమే.', 'g_te'), ('hi', 'यह संदेश व्यवसाय के AI सहायक की ओर से है।', 'इसकी कीमत ₹500 है।', 'g_hi'), ('kn', 'ಈ ಸಂದೇಶ ವ್ಯಾಪಾರದ AI ಸಹಾಯಕರಿಂದ ಬಂದಿದೆ.', 'ಇದರ ಬೆಲೆ ₹500.', 'g_kn');
create function pg_temp.body(p_id text) returns text language sql as $$ select body from public.outbox_messages where id = tests.rid(p_id) $$;
create function pg_temp.edit(p_id text, p_text text) returns text language sql as $$ select pg_temp.sc('a_owner', format('select public.outbox_edit(%L, %L, %L)', tests.tid('a'), tests.rid(p_id), p_text)) $$;
select pg_temp.save('null');
select pg_temp.mk(item) from old_line;
select pg_temp.inbound(item, '2026-11-03 10:30:00+05:30') from old_line;
select app.outbox_submit_core(tests.uid('a_owner'), tests.rid(item || '_m'), tests.tid('a'), tests.rid(item), 'whatsapp', words, lang, 'reply_to_inbound', 'assistant') from old_line;
select is(pg_temp.body(item || '_m'), words || E'\n\n' || 'This message is from the business''s AI assistant.', 'G3 ' || lang || ': the words of the message stay, the sentence is English') from old_line;
select pg_temp.edit(item || '_m', words || ' ' || words || E'\n\n' || line) from old_line;
select is(pg_temp.body(item || '_m'), words || ' ' || words || E'\n\n' || line, 'G4 ' || lang || ': a waiting message with the earlier sentence gets no second one when it is edited') from old_line;
select pg_temp.edit(item || '_m', words) from old_line;
select is(pg_temp.body(item || '_m'), words || E'\n\n' || 'This message is from the business''s AI assistant.', 'G5 ' || lang || ': taken out by the edit, it comes back, once') from old_line;
select app.outbox_submit_core(tests.uid('a_owner'), tests.rid(item || '_n'), tests.tid('a'), tests.rid(item), 'whatsapp', words || ' !', lang, 'reply_to_inbound', 'assistant') from old_line;
select is(pg_temp.body(item || '_n'), words || ' !', 'G6 ' || lang || ': only the first message has it, as before') from old_line;
select is(app.outbox_disclosure_in(words || E'\n\n' || line, lang), line, 'G7 ' || lang || ': the earlier one is found whole') from old_line;
select is(app.outbox_disclosure_in('This message is from the business''s AI assistant. ' || line, 'te'), line, 'G8 the one at the end is the one that was added') from old_line where lang = 'te';
select is(app.outbox_disclosure_in('We are open.', 'te'), null, 'G9 none');
select is((select count(*)::int from unnest(array['anon', 'authenticated', 'service_role']) r where has_function_privilege(r, 'app.outbox_disclosure_in(text, text)', 'execute')), 0, 'G10 the database''s own');
-- H. the automatic replies of the whole shop: 5,000 in 24 hours, and the Owner is told
create function pg_temp.handled(p_n integer, p_ago interval default interval '1 hour') returns void language sql as $$
  insert into workspace.auto_reply_done (enquiry_id, workspace_id, result, handled_at) select gen_random_uuid(), tests.tid('a'), 'skipped', now() - p_ago from generate_series(1, p_n) $$;
create function pg_temp.told(p_user text) returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select count(*)::text from jsonb_array_elements(public.today_summary(%L) -> 'needs_you') e
    where e ->> 'kind' = 'auto_replies_paused' and e -> 'target' ->> 'type' = 'whatsapp' and e ->> 'ref' = 'auto_replies'$q$, tests.tid('a'))) $$;
insert into workspace.auto_reply (workspace_id, enabled) values (tests.tid('a'), true) on conflict (workspace_id) do update set enabled = true;
select pg_temp.mk('h1');
create temp table h_enq as select pg_temp.inbound('h1', (app.outbox_now() - interval '10 minutes')::text) as id;
delete from workspace.auto_reply_done where workspace_id = tests.tid('a');
select pg_temp.handled(4999);
select pg_temp.handled(10, interval '25 hours');
select is(pg_temp.has((select id from h_enq)), true, 'H1 far more than 200: the next customer is still answered');
select is(pg_temp.told('a_owner'), '0', 'H2 and nothing is said on Today');
select pg_temp.handled(1);
select is(pg_temp.has((select id from h_enq)), false, 'H3 the 5,000th pauses it');
select is(pg_temp.told('a_owner') || pg_temp.told('a_admin') || pg_temp.told('a_sales'), '110', 'H4 one item on Today, for the Owner and Admin');
select is(pg_temp.sc('b_owner', format($q$select count(*)::text from app.today_auto_replies_paused(%L)$q$, tests.tid('a'))), '0', 'H5 another business is told nothing');
select is(app.auto_reply_json(tests.tid('a')) ->> 'daily_limit', '5000', 'H6 the settings page says 5,000');
select is(pg_temp.sub('h1_own', 'h1', 'owner'), 'queued/auto_allowed', 'H7 a person can answer');
update workspace.auto_reply set enabled = false where workspace_id = tests.tid('a');
select is(pg_temp.told('a_owner'), '0', 'H8 switched off: no notice');
update workspace.auto_reply set enabled = true where workspace_id = tests.tid('a');
update workspace.auto_reply_done set handled_at = now() - interval '25 hours' where enquiry_id = (select enquiry_id from workspace.auto_reply_done where workspace_id = tests.tid('a') and handled_at > now() - interval '2 hours' limit 1);
select is(pg_temp.told('a_owner'), '0', 'H9 it leaves by itself');
select is((select count(*)::int from unnest(array['anon', 'authenticated', 'service_role']) r where has_function_privilege(r, 'app.auto_reply_full(uuid)', 'execute')), 0, 'H10 the count is the database''s own');

-- I. a shop that does not mention the AI (today every shop does): the message goes as it is written, never empty
create or replace function app.outbox_mention_ai(p_tenant uuid) returns boolean language sql stable set search_path = '' as $f$ select false $f$;
create or replace function app.outbox_mention_ai(p_tenant uuid, p_category text) returns boolean language sql stable set search_path = '' as $f$ select false $f$;
select pg_temp.mk('i1');
select pg_temp.inbound('i1', app.outbox_now()::text);
select is(pg_temp.sub('i1_m', 'i1', 'assistant') || ' ' || pg_temp.body('i1_m'), 'queued/auto_allowed We are open today.', 'I1 a reply');
do $do$ begin perform app.campaign_submit(tests.uid('outsider'), tests.rid('i1_c'), tests.tid('a'), tests.rid('i1'), 'Hello, a word from the shop.', 'en', false); end $do$;
select is(pg_temp.body('i1_c'), 'Hello, a word from the shop.', 'I2 a campaign message');
select * from finish();
rollback;
