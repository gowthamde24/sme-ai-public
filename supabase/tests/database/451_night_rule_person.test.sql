-- The night rule for what a PERSON sends (migration 20261231998740). THE CLOCK is pinned (app.outbox_now) to Monday 2026-10-05 23:30 IST, inside quiet hours.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select app.operator_set_outbox(true);

create function pg_temp.pin(p_instant timestamptz) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant::text);
end $fn$;
create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select md5(p) || md5(p || 'x') $$;
create function pg_temp.mk(p_label text) returns void language plpgsql as $$
begin
  insert into public.contacts (id, tenant_id, company_id, full_name, phone)
  values (tests.rid(p_label || '_c'), tests.tid('a'), tests.rid('a_company'), 'Contact ' || p_label, '+00 9' || lpad((abs(hashtext(p_label)) % 100000)::text, 5, '0'));
  insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid(p_label), tests.tid('a'), tests.rid('a_company'), tests.rid(p_label || '_c'));
  perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, tests.rid(p_label || '_c'), jsonb_build_object('version', 1, 'phone', pg_temp.h(p_label || '_p'))::text));
  perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_consent(%L, %L, 'whatsapp', 'granted', 'explicit_consent', 'web_form', 'form:nr')$q$, tests.tid('a'), tests.rid(p_label || '_c')));
end $$;
create function pg_temp.inbound(p_lead text, p_at text) returns void language plpgsql as $$
begin
  insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via)
  values (gen_random_uuid(), tests.tid('a'), tests.rid(p_lead), 'whatsapp', p_at::timestamptz, 'Do you have the green saree?', 'agent');
end $$;
create function pg_temp.sub(p_msg text, p_lead text, p_source text, p_cat text, p_text text default 'Here is the photo of the green saree.') returns text language sql as $$
  select pg_temp.sc('a_sales', format($q$select public.outbox_submit(%L, %L, %L, 'whatsapp', %L, 'en', %L, %L, false, false, '{}'::uuid[], false, null)$q$,
                                      tests.rid(p_msg), tests.tid('a'), tests.rid(p_lead), p_text, p_cat, p_source)) $$;
create function pg_temp.st(p_msg text) returns text language sql as $$ select status || '/' || reason from public.outbox_messages where id = tests.rid(p_msg) $$;
create function pg_temp.at(p_msg text) returns text language sql as $$
  select coalesce(to_char(scheduled_for at time zone 'Asia/Kolkata', 'MM-DD HH24:MI'), '-') from public.outbox_messages where id = tests.rid(p_msg) $$;
create function pg_temp.approve(p_msg text) returns text language sql as $$
  select pg_temp.sc('a_owner', format($q$select public.outbox_decide(%L, %L, 'approve')::text$q$, tests.tid('a'), tests.rid(p_msg))) $$;

select pg_temp.pin(timestamptz '2026-10-05 23:30:00+05:30');
-- the quiet hours are real in this test even where a deployment keeps them open for testing (staging: app.testing_open_hours)
create or replace function app.testing_open_hours() returns boolean language sql stable set search_path = '' as $b$ select false $b$;
select ok(pg_temp.sc('a_owner', format('select public.outbox_set_settings(%L, true, 5)::text', tests.tid('a'))) not like 'ERR:%', 'setup: automatic sending is on');
select pg_temp.mk('n1'); select pg_temp.mk('n2'); select pg_temp.mk('n3'); select pg_temp.mk('n4'); select pg_temp.mk('n5'); select pg_temp.mk('n6');
select pg_temp.inbound('n1', '2026-10-05 21:00:00+05:30');   -- 2.5 hours ago: the 30-minute conversation is over, the 24-hour window is open
select pg_temp.inbound('n2', '2026-10-04 17:00:00+05:30');   -- 30.5 hours ago: the window is closed
select pg_temp.inbound('n3', '2026-10-05 21:00:00+05:30');
select pg_temp.inbound('n4', '2026-10-05 21:00:00+05:30');
select pg_temp.inbound('n5', '2026-10-05 21:00:00+05:30');
select pg_temp.inbound('n6', '2026-10-05 21:00:00+05:30');

-- A. the helper
select is(app.outbox_person_window(tests.tid('a'), tests.rid('n1_c'), 'info', app.outbox_now()), true, 'A1 an info message, window open: may go at night');
select is(app.outbox_person_window(tests.tid('a'), tests.rid('n2_c'), 'info', app.outbox_now()), false, 'A2 window closed: no');
select is(app.outbox_person_window(tests.tid('a'), tests.rid('n1_c'), 'followup', app.outbox_now()), false, 'A3 a follow-up never');
select is(app.outbox_person_window(tests.tid('a'), tests.rid('n1_c'), 'campaign_reminder', app.outbox_now()), false, 'A4 a campaign reminder never');
insert into public.contacts (id, tenant_id, company_id, full_name) values (tests.rid('site_c'), tests.tid('a'), tests.rid('a_company'), 'Site contact');
select is(app.outbox_person_window(tests.tid('a'), tests.rid('site_c'), 'order_status', app.outbox_now()), false, 'A5 another contact of the same company who never wrote: no (each person''s own messages; the trip update itself is in pgTAP 99)');

-- B. typed by a person
select ok(pg_temp.sub('b1', 'n1', 'owner', 'info') not like 'ERR:%', 'setup: a person sends a catalogue photo at 23:30');
select is(pg_temp.st('b1'), 'queued/auto_allowed', 'B1 a typed photo at night, window open: goes at once');
select is(pg_temp.at('b1'), '-', 'B2 not scheduled for the morning');
select ok(pg_temp.sub('b2', 'n2', 'owner', 'info') not like 'ERR:%', 'setup: the same with the window closed');
select is(pg_temp.st('b2'), 'queued/quiet_hours', 'B3 window closed: waits for the morning, as before');
select is(pg_temp.at('b2'), '10-06 09:00', 'B4 at 09:00');

-- C. automatic messages keep today's rule
select ok(pg_temp.sub('c1', 'n3', 'assistant', 'info') not like 'ERR:%', 'setup: the assistant sends an info message at night');
select is(pg_temp.st('c1'), 'queued/quiet_hours', 'C1 an automatic info message at night waits for the morning, window or not');

-- D. approved by a person
select ok(pg_temp.sub('d1', 'n4', 'assistant', 'followup', 'Shall I keep the green saree for you? Price Rs 4,500.') not like 'ERR:%', 'setup: the assistant drafts a follow-up with a price');
select is(split_part(pg_temp.st('d1'), '/', 1), 'needs_approval', 'setup: it waits for a person');
select ok(pg_temp.approve('d1') not like 'ERR:%', 'setup: the Owner approves it at night');
select is(pg_temp.at('d1'), '10-06 09:00', 'D1 an approved follow-up still waits for the morning');
select ok(pg_temp.sub('d2', 'n5', 'assistant', 'info', 'The green saree is Rs 4,500.') not like 'ERR:%', 'setup: the assistant drafts an info message with a price');
select is(split_part(pg_temp.st('d2'), '/', 1), 'needs_approval', 'setup: it waits for a person');
select ok(pg_temp.approve('d2') not like 'ERR:%', 'setup: the Owner approves it at night');
select is(pg_temp.at('d2'), '10-05 23:30', 'D2 an approved info message, window open: goes at once');

-- E. at the moment of sending: blocks first, and a person's message is not held again
-- a1: made in the evening, before the quiet hours, so it is DUE (not scheduled for the morning) when the claim runs at 23:30
select pg_temp.mk('n7');
select pg_temp.inbound('n7', '2026-10-05 19:00:00+05:30');   -- 4.5 hours before the claim: the 24-hour window is open, the 30-minute conversation is over
select pg_temp.pin(timestamptz '2026-10-05 20:30:00+05:30');
select ok(pg_temp.sub('a1', 'n7', 'assistant', 'info') not like 'ERR:%', 'setup: the assistant sends an info message at 20:30');
select is(pg_temp.st('a1') || ' ' || pg_temp.at('a1'), 'queued/auto_allowed 10-05 20:30', 'setup: it is due at once');
select pg_temp.pin(timestamptz '2026-10-05 23:30:00+05:30');
select is(app.outbox_person_window(tests.tid('a'), tests.rid('n7_c'), 'info', app.outbox_now()), true, 'setup: that customer''s window is open at 23:30');
create temp table claimed as select x ->> 'id' as id from jsonb_array_elements(app.outbox_claim_due_core(tests.tid('a'), 50, false)) x;
select is((select count(*)::int from claimed where id in (tests.rid('b1')::text, tests.rid('d2')::text)), 2, 'E1 both person messages are handed to the channel at night');
select is((select count(*)::int from claimed where id = tests.rid('a1')::text), 0, 'E2 an automatic message that is due at night is not, window open or not');
select is(pg_temp.st('a1') || ' ' || pg_temp.at('a1'), 'queued/auto_allowed 10-06 09:00', 'E2b the claim moved it to the morning');
select ok(pg_temp.sub('e1', 'n6', 'assistant', 'info', 'The green saree is Rs 4,600.') not like 'ERR:%', 'setup: another drafted info message');
select ok(pg_temp.approve('e1') not like 'ERR:%', 'setup: approved at night');
select app.wa_suppress_contact(tests.tid('a'), tests.rid('n6_c'), 'opted_out', 'test:stop', tests.uid('a_owner'));
select is((select count(*)::int from jsonb_array_elements(app.outbox_claim_due_core(tests.tid('a'), 50, false)) x where x ->> 'id' = tests.rid('e1')::text), 0, 'E3 the customer said STOP between the approval and the send: not handed over');
select is(pg_temp.st('e1'), 'blocked/stopped', 'E4 blocked, as before');

-- F. the window closes between the approval and the send
select pg_temp.mk('n8');
select pg_temp.inbound('n8', '2026-10-05 00:00:00+05:30');   -- 23.5 hours before the approval, 24.5 before the send
select ok(pg_temp.sub('f1', 'n8', 'assistant', 'info', 'The green saree is Rs 4,700.') not like 'ERR:%', 'setup: a drafted info message');
select ok(pg_temp.approve('f1') not like 'ERR:%', 'setup: approved at 23:30');
select is(pg_temp.st('f1') || ' ' || pg_temp.at('f1'), 'queued/owner_approved 10-05 23:30', 'F1 the window is still open: due at once');
select pg_temp.pin(timestamptz '2026-10-06 00:30:00+05:30');
select is((select count(*)::int from jsonb_array_elements(app.outbox_claim_due_core(tests.tid('a'), 50, false)) x where x ->> 'id' = tests.rid('f1')::text), 0, 'F2 an hour later the window has closed: not handed over');
select is(pg_temp.st('f1') || ' ' || pg_temp.at('f1'), 'queued/owner_approved 10-06 09:00', 'F3 it waits for the morning');
select pg_temp.pin(timestamptz '2026-10-05 23:30:00+05:30');

-- G. a template a person picks in the chat: a utility one goes at once inside the window, a marketing one waits, whatever its purpose
create function pg_temp.tpl(p_id text, p_name text, p_cat text, p_body text) returns void language plpgsql as $$
begin
  perform pg_temp.sc('a_owner', format($q$select public.wa_template_save(%L, %L, %L, 'en', %L, 'info', %L, null)::text$q$, tests.rid(p_id), tests.tid('a'), p_name, p_cat, p_body));
  perform pg_temp.sc('a_owner', format($q$select public.wa_template_set_status(%L, %L, 'submitted')::text$q$, tests.tid('a'), tests.rid(p_id)));
  perform pg_temp.sc('a_owner', format($q$select public.wa_template_set_status(%L, %L, 'approved')::text$q$, tests.tid('a'), tests.rid(p_id)));
end $$;
create function pg_temp.send(p_msg text, p_lead text, p_tpl text) returns text language sql as $$
  select pg_temp.sc('a_sales', format($q$select public.conversation_template_send(%L, %L, %L, %L)::text$q$, tests.rid(p_msg), tests.tid('a'), tests.rid(p_lead), tests.rid(p_tpl))) $$;
select pg_temp.tpl('t_util', 'missed_call_followup', 'utility', 'Hello {{1}}, {{2}} tried to call you but could not reach you. Reply here and we will call back.');
select pg_temp.tpl('t_mark', 'catalogue_share', 'marketing', 'Hello {{1}}, thank you for asking about the collection at {{2}}. Reply with what you are looking for.');
select pg_temp.mk('n9'); select pg_temp.mk('n10');
insert into public.lead_profiles (tenant_id, lead_id, language) select tests.tid('a'), tests.rid(x), 'en' from unnest(array['n9', 'n10']) x on conflict (tenant_id, lead_id) do update set language = 'en';
select pg_temp.sc('a_owner', format($q$select public.marketing_consent_set(%L, %L, 'said yes in shop')::text$q$, tests.tid('a'), tests.rid(x || '_c'))) from unnest(array['n9', 'n10']) x;
select pg_temp.inbound('n9', '2026-10-05 21:00:00+05:30');
select pg_temp.inbound('n10', '2026-10-05 23:20:00+05:30');   -- 10 minutes ago: a conversation under way
select ok(pg_temp.send('g1', 'n9', 't_util') not like 'ERR:%', 'setup: a person picks a utility template at 23:30');
select is(pg_temp.st('g1'), 'queued/auto_allowed', 'G1 a utility template, window open: goes at once');
select ok(pg_temp.send('g2', 'n9', 't_mark') not like 'ERR:%', 'setup: a person picks a marketing template for the same customer');
select is(pg_temp.st('g2') || ' ' || pg_temp.at('g2'), 'queued/quiet_hours 10-06 09:00', 'G2 a marketing template waits for the morning, window open or not');
select ok(pg_temp.send('g3', 'n10', 't_mark') not like 'ERR:%', 'setup: the same in a conversation under way');
select is(pg_temp.st('g3') || ' ' || pg_temp.at('g3'), 'queued/quiet_hours 10-06 09:00', 'G3 and also when the customer wrote ten minutes ago');

select * from finish();
rollback;
