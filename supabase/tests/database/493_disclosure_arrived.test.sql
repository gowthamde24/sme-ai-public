-- What a message that WhatsApp did not deliver still counted for (migration 20261231998842): the line that this is an AI assistant, the reminder and the confirmation of a visit (the results of a campaign: 103, F19 and F20).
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
insert into public.outbox_settings (tenant_id, auto_send_enabled, per_customer_daily_limit, quiet_start_hour, quiet_end_hour, updated_by) values (tests.tid('a'), true, 5, 21, 9, tests.uid('a_owner')) on conflict (tenant_id) do update set auto_send_enabled = true, per_customer_daily_limit = 5;
insert into integrations.whatsapp_accounts (tenant_id, waba_id, phone_number_id, token_ref, status) values (tests.tid('a'), '1234567890', '9876543210', 'WA_TOKEN_A', 'active');
select pg_temp.template('visit_confirmation', 'en', 'Hello {{1}}, thank you! Your visit to {{2}} on {{3}} is confirmed. We look forward to seeing you.');

-- what became of a message; p_ago: how long ago WhatsApp said so
create function pg_temp.became(p_msg text, p_status text, p_code integer default null, p_ago interval default '6 minutes') returns void language plpgsql as $$
begin
  update public.outbox_messages set status = 'sent', sent_at = app.outbox_now(), adapter = 'fake', adapter_message_id = 'wamid.' || id, attempts = 1 where id = tests.rid(p_msg) and status in ('queued', 'needs_approval');
  if p_status is null then return; end if;
  insert into integrations.wa_message_status (message_id, tenant_id, wamid, status, delivered_at, failed_at, error_code, error_word)
  values (tests.rid(p_msg), tests.tid('a'), 'wamid.' || p_msg, p_status, case when p_status = 'delivered' then app.outbox_now() - p_ago end, case when p_status = 'failed' then app.outbox_now() - p_ago end, p_code, case when p_status = 'failed' then app.wa_error_word(p_code) end)
  on conflict (message_id) do update set status = excluded.status, delivered_at = excluded.delivered_at, failed_at = excluded.failed_at, error_code = excluded.error_code, error_word = excluded.error_word;
end $$;
create function pg_temp.says(p_msg text, p_lead text, p_text text default 'Thank you for your message.') returns boolean language plpgsql as $$
begin
  perform pg_temp.sc('a_owner', format($q$select public.outbox_submit(%L, %L, %L, 'whatsapp', %L, 'en', 'followup')$q$, tests.rid(p_msg), tests.tid('a'), tests.rid(p_lead), p_text));
  return (select o.disclosure_added and position(app.outbox_disclosure('en') in o.body) > 0 from public.outbox_messages o where o.id = tests.rid(p_msg));
end $$;
create function pg_temp.camp(p_msg text, p_lead text, p_template boolean default false) returns boolean language plpgsql as $$
begin
  perform app.campaign_submit(tests.uid('outsider'), tests.rid(p_msg), tests.tid('a'), tests.rid(p_lead), 'Hello, a word from the shop.', 'en', p_template);
  return (select o.disclosure_added from public.outbox_messages o where o.id = tests.rid(p_msg));
end $$;

-- A. the line that this is an AI assistant
select pg_temp.mk('a1', '+00987652001');
select is(pg_temp.says('a1_1', 'a1'), true, 'A1 the first automatic message carries the line');
select is(pg_temp.says('a1_2', 'a1'), false, 'A2 while it waits to go, it counts as given');
select pg_temp.became('a1_1', null);
select is(pg_temp.says('a1_3', 'a1'), false, 'A3 accepted, no answer yet: it counts as given');
select pg_temp.became('a1_1', 'failed', 131026);
select is(pg_temp.says('a1_4', 'a1'), true, 'A4 not delivered: nobody read it, the next message carries the line');
select is(pg_temp.says('a1_5', 'a1'), false, 'A5 and only the next one');
select pg_temp.mk('a4', '+00987652004');
select pg_temp.says('a4_1', 'a4'); select pg_temp.became('a4_1', 'delivered');
update integrations.wa_message_status set status = 'failed', failed_at = app.outbox_now(), error_code = 130429, error_word = 'throughput' where message_id = tests.rid('a4_1');
select is(pg_temp.says('a4_2', 'a4'), false, 'A6 delivered, and a failure reported as well: it was read, nobody gets the line twice');
select pg_temp.mk('a2', '+00987652002');
select is(pg_temp.camp('a2_1', 'a2'), true, 'A7 a campaign''s first message carries it');
select pg_temp.became('a2_1', 'failed', 131049);
select is(pg_temp.camp('a2_2', 'a2', true), false, 'A8 a template cannot carry it');
select is(pg_temp.camp('a2_3', 'a2'), true, 'A9 the first free text after it does');
select is(pg_temp.camp('a2_4', 'a2'), false, 'A10 once');
select pg_temp.mk('a3', '+00987652003');
select is(pg_temp.says('a3_1', 'a3'), true, 'A11 (another person, first message)');
select pg_temp.became('a3_1', 'sent');
select is(pg_temp.says('a3_2', 'a3'), false, 'A12 the first word from WhatsApp is only "sent": still counts as given');
select is((select string_agg(p.proname, ', ' order by p.proname) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname in ('app', 'public') and p.prosrc like '%x.disclosure_added and%'
             and p.prosrc not like '%x.disclosure_added and x.status in (''queued'', ''needs_approval'', ''sent'') and not app.message_lost(x.tenant_id, x.id)%'), null, 'A13 every place that asks "was it given?" asks for the delivery too (trips as well)');

-- B. one new attempt of a visit's confirmation
create function pg_temp.ready(p_v text, p_phone text, p_slot text, p_code integer default 130429, p_ago interval default '6 minutes') returns void language plpgsql as $$
begin
  perform pg_temp.mk(p_v || 'c', p_phone); perform pg_temp.book(p_v, p_v || 'c', p_slot); perform pg_temp.send(p_v); perform pg_temp.became(p_v || '_m', case when p_code is not null then 'failed' end, p_code, p_ago);
end $$;
select pg_temp.ready('b1', '+00987652011', '11:00', null);
select is(pg_temp.is_due('b1'), false, 'B1 accepted, no answer yet: nothing more goes');
select pg_temp.became('b1_m', 'failed', 130429, '2 minutes');
select is(pg_temp.is_due('b1'), false, 'B2 a passing fault two minutes ago: a little later');
select pg_temp.became('b1_m', 'failed', 130429);
select is((select (x ->> 'attempt') || '/' || (x ->> 'moved') from jsonb_array_elements(pg_temp.due()) x where x ->> 'visit_id' = tests.rid('b1')::text), '2/false', 'B3 due once more, and it is not called "moved"');
select is(pg_temp.j(pg_temp.send('b1'), 'status'), 'skipped', 'B4 an older worker offers the first message''s id: nothing goes');
select is(pg_temp.j(pg_temp.send('b1', 'b1_m2'), 'by'), 'template', 'B5 the second attempt goes');
select is((pg_temp.v('b1')).confirmation_message_id, tests.rid('b1_m2'), 'B6 it is the visit''s confirmation now');
select is(pg_temp.is_due('b1'), false, 'B7 nothing more while it is on its way');
select is(pg_temp.j(pg_temp.send('b1', 'b1_m3'), 'status'), 'skipped', 'B8 a second worker sends nothing');
select pg_temp.became('b1_m2', 'failed', 130429);
select is(pg_temp.is_due('b1'), false, 'B9 there is no third');
select pg_temp.pin('2026-11-02T11:20:00+05:30');
select pg_temp.sc('a_owner', format($q$select public.visit_change(%L, %L, '2026-11-05', '12:00', null, null, null, null)::text$q$, tests.tid('a'), tests.rid('b1')));
select is((select (x ->> 'attempt') || '/' || (x ->> 'moved') from jsonb_array_elements(pg_temp.due()) x where x ->> 'visit_id' = tests.rid('b1')::text), '1/false', 'B10 another time is a new confirmation; the customer never had the old one');
select pg_temp.send('b1', 'b1_m4'); select pg_temp.became('b1_m4', 'failed', 130429);
select is(pg_temp.is_due('b1'), true, 'B11 with its own one new attempt');
select pg_temp.sc('a_owner', format($q$select public.visit_step(%L, %L, 'cancel', null)::text$q$, tests.tid('a'), tests.rid('b1')));
select is(pg_temp.is_due('b1')::text || '/' || pg_temp.j(pg_temp.send('b1', 'b1_m5'), 'status'), 'false/skipped', 'B12 cancelled: no');

select pg_temp.ready('b2', '+00987652012', '11:30', 131026);
select is(pg_temp.is_due('b2'), false, 'B13 WhatsApp cannot reach the number: a new attempt does not help');
select pg_temp.ready('b3', '+00987652013', '12:00');
update public.store_visits set status = 'booked' where id = tests.rid('b3');
select is(pg_temp.is_due('b3'), false, 'B14 back to "booked": it is not confirmed behind a person''s back');
select pg_temp.ready('b4', '+00987652014', '12:30');
select pg_temp.pin('2026-11-02T22:10:00+05:30');
select is(pg_temp.is_due('b4')::text || '/' || pg_temp.j(pg_temp.send('b4', 'b4_m2'), 'status'), 'false/skipped', 'B15 not at night');
select pg_temp.pin('2026-11-03T09:05:00+05:30');
select is(pg_temp.is_due('b4'), true, 'B16 in the morning');
select pg_temp.pin('2026-11-03T11:30:00+05:30');
select is(pg_temp.is_due('b4'), false, 'B17 a day later nobody comes back to it');

-- near and over
select pg_temp.mk('b5c', '+00987652015');
select pg_temp.pin('2026-11-03T09:30:00+05:30');
select pg_temp.book('b5', 'b5c', '13:00', null, null, '2026-11-03'); select pg_temp.send('b5'); select pg_temp.became('b5_m', 'failed', 130429);
select pg_temp.pin('2026-11-03T12:45:00+05:30');
select is(pg_temp.is_due('b5'), true, 'B18 a quarter of an hour before: it still helps');
select pg_temp.pin('2026-11-03T12:55:00+05:30');
select is(pg_temp.is_due('b5')::text || '/' || pg_temp.j(pg_temp.send('b5', 'b5_m2'), 'status'), 'false/skipped', 'B19 five minutes before: no');
select pg_temp.pin('2026-11-03T14:30:00+05:30');
select is(pg_temp.is_due('b5')::text || '/' || pg_temp.j(pg_temp.send('b5', 'b5_m2'), 'status'), 'false/skipped', 'B20 the visit is over: never');

-- C. the reminder
select pg_temp.pin('2026-11-03T18:30:00+05:30');
create function pg_temp.remind(p_v text, p_kind text) returns boolean language sql as $$
  select app.scheduler_reminder_due(pg_temp.v(p_v), p_kind, app.outbox_now(), app.scheduler_settings_json(tests.tid('a')) || '{"reminder_evening_enabled": true, "reminder_evening_hour": 18, "reminder_heads_up_enabled": true, "reminder_heads_up_minutes": 120}'::jsonb) $$;
select pg_temp.ready('c1', '+00987652021', '15:00', null);
select is(pg_temp.remind('c1', 'evening_before'), false, 'C1 confirmed this evening: no reminder of the same evening');
select pg_temp.became('c1_m', 'failed', 131026);
select is(pg_temp.remind('c1', 'evening_before'), true, 'C2 the confirmation was not delivered: the reminder goes');
select pg_temp.became('c1_m', 'delivered');
select is(pg_temp.remind('c1', 'evening_before'), false, 'C3 delivered: no reminder');
select pg_temp.ready('c2', '+00987652022', '15:30');
select is(pg_temp.is_due('c2'), true, 'C4 (a passing fault: a new attempt is due)');
select is(pg_temp.j(pg_temp.sc('outsider', format($q$select public.scheduler_queue_reminder(%L, %L, 'evening_before', %L, 'Your visit is tomorrow at 3:30 pm.', 'en')::text$q$, tests.tid('a'), tests.rid('c2'), tests.rid('c2_r'))), 'status'), 'queued', 'C5 the reminder came first');
select is(pg_temp.is_due('c2'), false, 'C6 it says the time: the confirmation does not come after it');
select pg_temp.became('c2_r', 'failed', 130429);
select is(pg_temp.is_due('c2'), true, 'C7 unless the reminder did not arrive either');
select pg_temp.pin('2026-11-04T13:45:00+05:30');
select pg_temp.mk('c3c', '+00987652023'); select pg_temp.book('c3', 'c3c', '15:00'); select pg_temp.send('c3'); select pg_temp.became('c3_m', null);
select is(pg_temp.remind('c3', 'heads_up'), false, 'C8 confirmed within the last two hours: no reminder');
select pg_temp.became('c3_m', 'failed', 131026);
select is(pg_temp.remind('c3', 'heads_up'), true, 'C9 not delivered: the reminder goes');

-- a fault at the moment of sending: a time-out may have gone out
create function pg_temp.fault(p_msg text, p_code text) returns void language sql as $$
  update public.outbox_messages set status = 'failed', failure_code = p_code, adapter = 'whatsapp', attempts = 1, claimed_at = null, sent_at = null where id = tests.rid(p_msg) $$;
create function pg_temp.became_at_sending(p_v text, p_phone text, p_slot text, p_code text) returns void language plpgsql as $$
begin perform pg_temp.mk(p_v || 'c', p_phone); perform pg_temp.book(p_v, p_v || 'c', p_slot); perform pg_temp.send(p_v); perform pg_temp.fault(p_v || '_m', p_code); end $$;
select pg_temp.became_at_sending('c4', '+00987652024', '15:30', 'timeout');
select pg_temp.became_at_sending('c5', '+00987652025', '14:30', 'adapter_error');
select pg_temp.became_at_sending('c6', '+00987652026', '14:30', 'rate_limited');
select pg_temp.became_at_sending('c7', '+00987652027', '16:00', 'recipient_unreachable');
select pg_temp.pin('2026-11-04T13:55:00+05:30');
select is(pg_temp.is_due('c4')::text || '/' || pg_temp.j(pg_temp.send('c4', 'c4_m2'), 'status') || '/' || pg_temp.remind('c4', 'heads_up')::text, 'false/skipped/false', 'C10 a time-out: nobody knows, so it counts as given, as before');
select is(pg_temp.is_due('c5')::text || '/' || pg_temp.remind('c5', 'heads_up')::text, 'false/false', 'C11 a fault on WhatsApp''s side: the same');
select is(pg_temp.is_due('c6')::text || '/' || pg_temp.remind('c6', 'heads_up')::text, 'true/true', 'C12 refused for too many messages: it did not go');
select pg_temp.pin('2026-11-04T14:05:00+05:30');
select is(pg_temp.is_due('c7')::text || '/' || pg_temp.remind('c7', 'heads_up')::text, 'false/true', 'C13 refused for good: no new attempt, the reminder is not held back');

-- D. a business that cannot start conversations (131042)
select pg_temp.pin('2026-11-04T14:00:00+05:30');
select pg_temp.mk('d1c', '+00987652031'); select pg_temp.book('d1', 'd1c', '11:00', null, null, '2026-11-06'); select pg_temp.send('d1'); select pg_temp.became('d1_m', 'failed', 131042);
select is(pg_temp.is_due('d1'), false, 'D1 no payment method: no new attempt');
select pg_temp.mk('d2c', '+00987652032'); select pg_temp.book('d2', 'd2c', '11:30', null, null, '2026-11-06'); select pg_temp.send('d2'); select pg_temp.became('d2_m', 'failed', 130429, '7 minutes');
select is(pg_temp.is_due('d2'), false, 'D2 nor for the others while that lasts');
select pg_temp.writes('d2c', '2026-11-04T13:58:00+05:30');
select is(pg_temp.j(pg_temp.send('d2', 'd2_m2'), 'by'), 'chat', 'D3 somebody with an open chat gets it there');

select is(has_function_privilege('authenticated', 'app.visit_confirmation_again(public.store_visits, timestamptz)', 'execute'), false, 'E1 the rule is the database''s own');
select * from finish();
rollback;
