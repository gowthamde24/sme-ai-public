-- A first WhatsApp message that was accepted and then not delivered (migration 20261231998841): it is no greeting; one new attempt only where that can help; a business without a payment method at Meta (131042) promises
-- nothing on calls and is told once on Today, until a first message is delivered or the Owner tries again.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.seed_t008();
select tests.seed_t009();
select app.operator_set_outbox(true);
select app.operator_register_scheduler('outsider@test.local');
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid('channel'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'channel@staff.test', now(), jsonb_build_object('display_name', 'channel'), now(), now();
select app.operator_register_channel_agent('channel@staff.test');

create function pg_temp.pin(p_instant timestamptz) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant::text);
end $fn$;
create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select md5(p) || md5(p || 'x') $$;
create function pg_temp.call(p_label text, p_simulated boolean default false, p_direction text default 'inbound') returns void language sql as $$
  insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, simulated, purpose, language, ai_disclosed, state, answered_at)
  values (tests.rid(p_label), tests.tid('a'), p_direction, 'voicelink', false, p_simulated, 'inbound', 'te', true, 'in_progress', now()) $$;
create function pg_temp.send(p_call text, p_phone text, p_photos text[] default array['ph1'], p_lang text default 'en', p_tenant text default 'a', p_user text default 'outsider') returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.scheduler_call_samples_send(%L, %L, %L, %L::jsonb, '{}'::jsonb, %L::uuid[], 'Here are the photos you asked for on the phone:', %L)::text$q$,
    tests.tid(p_tenant), tests.rid(p_call), p_phone, jsonb_build_object('version', 1, 'phone', pg_temp.h(p_phone))::text, (select array_agg(tests.rid(x)) from unnest(p_photos) x)::text, p_lang)) $$;
create function pg_temp.j(p text, k text) returns text language sql as $$ select case when p like 'ERR:%' then p else p::jsonb ->> k end $$;
create function pg_temp.who(p_phone text) returns uuid language sql as $$ select id from public.contacts where tenant_id = tests.tid('a') and app.phone_norm(phone) = app.phone_norm(p_phone) and erased_at is null limit 1 $$;
create function pg_temp.lead(p_phone text) returns uuid language sql as $$ select id from public.leads where tenant_id = tests.tid('a') and contact_id = pg_temp.who(p_phone) limit 1 $$;
create function pg_temp.writes(p_phone text, p_at timestamptz, p_body text) returns uuid language plpgsql as $$
declare v uuid := gen_random_uuid();
begin insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via) values (v, tests.tid('a'), pg_temp.lead(p_phone), 'whatsapp', p_at, p_body, 'manual'); return v; end $$;
create function pg_temp.known(p_phone text, p_wrote timestamptz) returns void language plpgsql as $$
declare v_c uuid := gen_random_uuid();
begin
  insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (v_c, tests.tid('a'), tests.rid('a_company'), 'Synthetic Person', p_phone);
  insert into public.leads (tenant_id, company_id, contact_id) values (tests.tid('a'), tests.rid('a_company'), v_c);
  if p_wrote is not null then perform pg_temp.writes(p_phone, p_wrote, 'Hello'); end if;
end $$;
create function pg_temp.set(p_patch text, p_user text default 'a_owner') returns text language sql as $$ select pg_temp.sc(p_user, format($q$select public.send_on_request_set(%L, %L::jsonb)::text$q$, tests.tid('a'), p_patch)) $$;

-- noon of a day from today; yesterday's is the usual one (nothing may be received in the future)
create function pg_temp.noon(p_days integer) returns void language sql as $$ select pg_temp.pin((((now() at time zone 'Asia/Kolkata')::date + p_days) + time '12:00') at time zone 'Asia/Kolkata') $$;
select pg_temp.noon(-1);
insert into public.catalogue_items (id, tenant_id, name, fabric, colours, price_paise, stock_status, assistant_may_tell, created_by) values
  (tests.rid('it1'), tests.tid('a'), 'Kanjivaram Maroon', 'kanchi_pattu', array['maroon'], 1200000, 'in_stock', true, tests.uid('a_owner')),
  (tests.rid('it2'), tests.tid('a'), 'Banarasi Green', 'banarasi', array['green'], 800000, 'few_left', true, tests.uid('a_owner')),
  (tests.rid('it3'), tests.tid('a'), 'Hidden Blue', 'soft_silk', array['blue'], 500000, 'in_stock', true, tests.uid('a_owner')),
  (tests.rid('it4'), tests.tid('a'), 'Secret Pink', 'uppada', array['pink'], 500000, 'in_stock', false, tests.uid('a_owner')),
  (tests.rid('it5'), tests.tid('a'), 'Sold Red', 'soft_silk', array['red'], 500000, 'out_of_stock', true, tests.uid('a_owner')),
  (tests.rid('it6'), tests.tid('b'), 'Other Business', 'soft_silk', array['red'], 500000, 'in_stock', true, tests.uid('b_owner'));
insert into public.catalogue_photos (id, tenant_id, item_id, position, bucket, path, thumb_path, width, height, bytes, thumb_bytes, created_by)
select tests.rid('ph' || n), tests.tid(t), tests.rid('it' || n), 1, app.catalogue_bucket(tests.tid(t)), tests.rid('it' || n)::text || '/' || tests.rid('ph' || n)::text || '.jpg', tests.rid('it' || n)::text || '/' || tests.rid('ph' || n)::text || '_t.jpg', 640, 640, 1000, 100, tests.uid(t || '_owner')
  from (values ('1', 'a'), ('2', 'a'), ('3', 'a'), ('4', 'a'), ('5', 'a'), ('6', 'b')) v(n, t);
insert into public.catalogue_photos (id, tenant_id, item_id, position, bucket, path, thumb_path, width, height, bytes, thumb_bytes, created_by)
select tests.rid('ph1b'), tests.tid('a'), tests.rid('it1'), 2, app.catalogue_bucket(tests.tid('a')), tests.rid('it1')::text || '/' || tests.rid('ph1b')::text || '.jpg', tests.rid('it1')::text || '/' || tests.rid('ph1b')::text || '_t.jpg', 640, 640, 1000, 100, tests.uid('a_owner');
update public.catalogue_items set active = true where id in (select tests.rid(x) from unnest(array['it1', 'it2', 'it4', 'it5', 'it6']) x);
select pg_temp.call(x) from unnest(array['c1', 'c2', 'c3', 'c4', 'c5', 'c6', 'c7', 'c8', 'c9', 'c10', 'c11', 'c12', 'c13']) x;


insert into integrations.whatsapp_accounts (tenant_id, waba_id, phone_number_id, token_ref, status) values (tests.tid('a'), '1234567890', '9876543210', 'WA_TOKEN_A', 'active');
insert into public.outbox_settings (tenant_id, auto_send_enabled) values (tests.tid('a'), true) on conflict (tenant_id) do update set auto_send_enabled = true;
insert into integrations.wa_templates (id, tenant_id, name, language, category, purpose, body, status) values
  (tests.rid('t_cc'), tests.tid('a'), 'continue_chat', 'en', 'utility', 'followup', 'Hi {{1}}, you contacted {{2}} about {{3}}. Reply here if you would like to continue.', 'approved');
select pg_temp.set('{"on_call": {"samples": "whatsapp"}}');

-- the newest first message of this caller: accepted by WhatsApp, and what became of it
create function pg_temp.hello(p_phone text) returns uuid language sql as $$
  select s.hello_message_id from workspace.call_samples s where s.lead_id = pg_temp.lead(p_phone) and s.hello_message_id is not null order by (select m.status = 'queued' from public.outbox_messages m where m.id = s.hello_message_id) desc, s.asked_at desc limit 1 $$;
create function pg_temp.became(p_msg uuid, p_status text, p_code integer default null, p_at timestamptz default app.outbox_now() - interval '1 hour') returns void language plpgsql as $$
begin
  update public.outbox_messages set status = 'sent', sent_at = app.outbox_now(), adapter = 'fake', adapter_message_id = 'wamid.' || p_msg, attempts = 1 where id = p_msg and status = 'queued';
  insert into integrations.wa_message_status (message_id, tenant_id, wamid, status, delivered_at, failed_at, error_code, error_word)
  values (p_msg, tests.tid('a'), 'wamid.' || p_msg, p_status, case when p_status = 'delivered' then p_at end, case when p_status = 'failed' then p_at end, p_code, case when p_status = 'failed' then app.wa_error_word(p_code) end)
  on conflict (message_id) do update set status = excluded.status, delivered_at = excluded.delivered_at, failed_at = excluded.failed_at, error_code = excluded.error_code, error_word = excluded.error_word;
end $$;
create function pg_temp.hellos(p_phone text) returns integer language sql as $$ select count(*)::int from public.outbox_messages where lead_id = pg_temp.lead(p_phone) and category = 'followup' $$;
create function pg_temp.today_item(p_user text) returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select count(*)::text from jsonb_array_elements(public.today_summary(%L) -> 'needs_you') e where e ->> 'kind' = 'whatsapp_payment_needed' and e -> 'target' ->> 'type' = 'whatsapp'$q$, tests.tid('a'))) $$;
create function pg_temp.starts() returns text language sql as $$ select pg_temp.sc('outsider', format($q$select coalesce(public.scheduler_call_samples_get(%L) ->> 'starts', 'yes')$q$, tests.tid('a'))) $$;
create function pg_temp.ask(p_phone text) returns text language sql as $$
  select pg_temp.sc('outsider', format($q$select public.scheduler_visit_confirmation_ask(%L, %L, %L::jsonb) ->> 'reason'$q$, tests.tid('a'), p_phone, jsonb_build_object('version', 1, 'phone', pg_temp.h(p_phone))::text)) $$;

select is(app.wa_error_word(131042) || '/' || app.wa_error_word(131026) || '/' || app.wa_error_word(1), 'payment_needed/unreachable/other_error', 'A1 the payment word, and the others as before');

-- B. it arrived, or nobody knows yet: as before
select is(pg_temp.j(pg_temp.send('c1', '+00987650001'), 'outcome'), 'greeting', 'B1 the first message goes');
update public.outbox_messages set status = 'sent', sent_at = app.outbox_now(), adapter = 'fake', adapter_message_id = 'x', attempts = 1 where id = pg_temp.hello('+00987650001');
select is(pg_temp.j(pg_temp.send('c2', '+00987650001', array['ph2']), 'outcome'), 'greeted', 'B2 accepted, and no word from WhatsApp yet');
select pg_temp.became(pg_temp.hello('+00987650001'), 'delivered');
select is(pg_temp.j(pg_temp.send('c3', '+00987650001', array['ph1b']), 'outcome'), 'greeted', 'B3 delivered: they are asked to answer it');
select is(pg_temp.hellos('+00987650001'), 1, 'B4 one first message a day');

-- C. it failed for a reason a new attempt can change: one new attempt, then the to-do
select pg_temp.send('c4', '+00987650002', array['ph1']);
select pg_temp.became(pg_temp.hello('+00987650002'), 'failed', 130429);
select is(pg_temp.j(pg_temp.send('c4', '+00987650002', array['ph1']), 'outcome'), 'greeting', 'C1 the same photos, on the same call: a new first message, not "already"');
select is(pg_temp.hellos('+00987650002'), 2, 'C2 one new attempt');
select is((select string_agg(state, ',' order by asked_at, state) from workspace.call_samples where lead_id = pg_temp.lead('+00987650002')), 'cancelled,waiting', 'C3 the photos wait once');
select pg_temp.became(pg_temp.hello('+00987650002'), 'failed', 130429);
select is(pg_temp.send('c5', '+00987650002', array['ph1', 'ph2'])::jsonb, '{"outcome": "no", "reason": "cannot_start"}'::jsonb, 'C4 failed twice: no third, the call says the to-do line');
select is(pg_temp.hellos('+00987650002'), 2, 'C5 nothing more was sent');
select is((select count(*)::int from workspace.call_samples where call_id = tests.rid('c5')), 0, 'C6 and the refusal kept nothing');
select pg_temp.writes('+00987650002', app.outbox_now(), 'Hi');
select is((select count(*)::int from public.outbox_message_media m join public.outbox_messages o on o.id = m.message_id where o.lead_id = pg_temp.lead('+00987650002')), 1, 'C7 they write by themselves: the photo goes, once');

-- D. a new attempt changes nothing: none
select pg_temp.send('c6', '+00987650003', array['ph1', 'ph2']);
select pg_temp.became(pg_temp.hello('+00987650003'), 'failed', 131026);
select is(pg_temp.j(pg_temp.send('c7', '+00987650003', array['ph1']), 'reason'), 'cannot_start', 'D1 WhatsApp cannot reach this number: no second attempt');
select pg_temp.noon(1);
select is(pg_temp.j(pg_temp.send('c7', '+00987650003', array['ph1']), 'reason'), 'cannot_start', 'D2 nor two days later');
select pg_temp.noon(8);
select is(pg_temp.j(pg_temp.send('c7', '+00987650003', array['ph1']), 'outcome'), 'greeting', 'D3 after a week it is tried again');
select is((select string_agg(state || cardinality(photo_ids), ',' order by cardinality(photo_ids), state, asked_at) from workspace.call_samples where lead_id = pg_temp.lead('+00987650003')), 'waiting1,waiting1', 'D4 of the older request only the other photo still waits behind the old one');
select pg_temp.noon(-1);
select is(pg_temp.starts(), 'yes', 'D5 one person''s number says nothing about the business');
select is(pg_temp.today_item('a_owner'), '0', 'D6 and is nothing for Today');

-- E. no payment method at Meta: the whole business, until a first message is delivered or the Owner tries again
select pg_temp.send('c8', '+00987650004', array['ph1']);
insert into integrations.wa_templates (id, tenant_id, name, language, category, purpose, body, status) values
  (tests.rid('t_vb'), tests.tid('a'), 'visit_booked', 'en', 'utility', 'visit', 'Hello {{1}}, your visit to {{2}} on {{3}} is booked.', 'approved');
select isnt(pg_temp.ask('+00987650020'), 'cannot_start', 'E0 before: nothing speaks against asking about the details of the visit');
select pg_temp.became(pg_temp.hello('+00987650004'), 'failed', 131042, app.outbox_now() - interval '30 minutes');
select is(pg_temp.j(pg_temp.send('c9', '+00987650004', array['ph1']), 'reason'), 'cannot_start', 'E1 the same caller: the to-do line');
select is(pg_temp.j(pg_temp.send('c10', '+00987650005', array['ph1']), 'reason'), 'cannot_start', 'E2 another caller: nothing is promised either');
select is(pg_temp.who('+00987650005'), null, 'E3 and the refusal leaves no contact');
select is(pg_temp.starts(), 'false', 'E4 the call offers no photos on WhatsApp');
select is(pg_temp.today_item('a_owner') || pg_temp.today_item('a_admin') || pg_temp.today_item('a_sales'), '110', 'E5 one item on Today, for the Owner and Admin');
select is(pg_temp.ask('+00987650020'), 'cannot_start', 'E5b nor does the call ask about the details of a visit');
select pg_temp.known('+00987650006', app.outbox_now() - interval '1 hour');
select is(pg_temp.j(pg_temp.send('c11', '+00987650006', array['ph1']), 'outcome'), 'sending', 'E6 someone inside their 24 hours still gets the photos');
select pg_temp.became((select id from public.outbox_messages where lead_id = pg_temp.lead('+00987650006')), 'delivered', null, app.outbox_now());
select is(pg_temp.starts(), 'false', 'E7 a delivered reply is free: it proves nothing');
update integrations.wa_message_status set error_word = 'other_error' where error_code = 131042;
select is(pg_temp.starts(), 'false', 'E8 a failure stored before this migration counts too');
select is(pg_temp.sc('b_owner', format($q$select count(*)::text from app.today_whatsapp_payment_needed(%L)$q$, tests.tid('a'))), '0', 'E9 another business is told nothing');

-- a message of the business into an open chat is free, whatever its category: it ends nothing
create function pg_temp.owner_sends(p_phone text, p_category text) returns uuid language plpgsql as $$
declare v uuid := gen_random_uuid();
begin perform app.outbox_submit_core(tests.uid('a_owner'), v, tests.tid('a'), pg_temp.lead(p_phone), 'whatsapp', 'Hi Synthetic, here is what you asked for.', 'en', p_category, 'owner', false, false); return v; end $$;
create temp table e1 as select pg_temp.owner_sends('+00987650006', 'info') as info, pg_temp.owner_sends('+00987650006', 'followup') as lead;
select is((select string_agg(status || '/' || category, ',' order by category) from public.outbox_messages where id in (select info from e1 union select lead from e1)), 'queued/followup,queued/info', 'E10 the Owner sends photos and a line from the lead page to a customer with an open chat');
select is(pg_temp.starts() || pg_temp.today_item('a_owner'), 'false1', 'E11 the state stays');
select pg_temp.became((select info from e1), 'delivered', null, app.outbox_now());
select is(pg_temp.starts() || pg_temp.today_item('a_owner'), 'false1', 'E12 also when they are delivered');
select is(pg_temp.j(pg_temp.send('c10', '+00987650005', array['ph1']), 'reason'), 'cannot_start', 'E13 so another caller is still promised nothing');

-- F. "Try again" of the Owner ends it, and a new refusal brings it back; a delivery ends it for good
create temp table f1 as select gen_random_uuid() as id;
select pg_temp.known('+00987650007', null);   -- no open chat, but the permission is on record
select pg_temp.sc('a_owner', format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, pg_temp.who('+00987650007'), jsonb_build_object('version', 1, 'phone', pg_temp.h('+00987650007'))::text));
select pg_temp.sc('a_owner', format($q$select public.record_consent(%L, %L, 'whatsapp', 'granted', 'explicit_consent', 'web_form', 'form:492')$q$, tests.tid('a'), pg_temp.who('+00987650007')));
select app.outbox_submit_core(tests.uid('a_owner'), (select id from f1), tests.tid('a'), pg_temp.lead('+00987650007'), 'whatsapp', 'Hi Synthetic, shall we continue here?', 'en', 'followup', 'owner', false, false);
select is((select status || '/' || source from public.outbox_messages where id = (select id from f1)), 'queued/owner', 'F1 the Owner sends one');
select is(pg_temp.starts() || pg_temp.today_item('a_owner'), 'yes0', 'F2 the state ends');
select pg_temp.became((select id from f1), 'failed', 131042, app.outbox_now() + interval '1 minute');
select is(pg_temp.starts() || pg_temp.today_item('a_owner'), 'false1', 'F3 refused again: it is back, still one item');
select pg_temp.became((select id from f1), 'delivered', null, app.outbox_now() + interval '2 minutes');
select is(pg_temp.starts() || pg_temp.today_item('a_owner'), 'yes0', 'F4 delivered: over');
select is(pg_temp.j(pg_temp.send('c10', '+00987650005', array['ph1']), 'outcome'), 'greeting', 'F5 and callers get the first message again');
select is(pg_temp.j(pg_temp.send('c12', '+00987650004', array['ph1']), 'outcome'), 'greeting', 'F6 also the one whose message was refused for payment');

-- G. the screens: accepted is not arrived
insert into public.store_visits (id, tenant_id, lead_id, contact_id, company_id, visit_date, starts_at, ends_at, status, source, confirmation_message_id, confirmation_result, created_by, request_sha256)
select tests.rid('gv'), tests.tid('a'), l.id, l.contact_id, l.company_id, (now() at time zone 'Asia/Kolkata')::date + 3, (((now() at time zone 'Asia/Kolkata')::date + 3) + time '11:00') at time zone 'Asia/Kolkata',
       (((now() at time zone 'Asia/Kolkata')::date + 3) + time '11:30') at time zone 'Asia/Kolkata', 'booked', 'staff', (select id from f1), 'sent', tests.uid('a_owner'), repeat('a', 64) from public.leads l where l.id = pg_temp.lead('+00987650006');
create function pg_temp.visit() returns text language sql as $$ select pg_temp.sc('a_owner', format($q$select (x ->> 'confirmation_sent') || '/' || (x ->> 'reminder_sent') from jsonb_array_elements(public.visit_list(p_tenant_id => %L, p_visit_id => %L) -> 'items') x$q$, tests.tid('a'), tests.rid('gv'))) $$;
create function pg_temp.preview() returns text language sql as $$ select pg_temp.sc('a_owner', format($q$select concat_ws('/', x ->> 'will_send', x ->> 'when', x ->> 'reason') from public.visit_confirmation_preview(p_tenant_id => %L, p_visit_id => %L) x$q$, tests.tid('a'), tests.rid('gv'))) $$;
create function pg_temp.counted() returns text language sql as $$ select app.today_morning_numbers(tests.tid('a'), app.outbox_now() - interval '1 day', app.outbox_now() + interval '1 day') ->> 'whatsapp_sent' $$;
select is(pg_temp.visit(), 'true/false', 'G1 delivered: the confirmation counts as sent');
select is(pg_temp.preview(), 'true/done', 'G2 and the visit''s page says so');
create temp table g as select pg_temp.counted()::int as n;
select pg_temp.became((select id from f1), 'failed', 131026, app.outbox_now());
select is(pg_temp.visit(), 'false/false', 'G3 not delivered: not sent');
select is(pg_temp.preview(), 'false/failed', 'G4 and the page says it failed');
select is(pg_temp.counted()::int, (select n - 1 from g), 'G5 the morning''s count leaves it out');

-- I. WhatsApp's own word, through its door: "delivered" and "failed" for one message, in either order, is a message that arrived
create function pg_temp.meta(p_msg uuid, p_status text, p_code integer default null) returns text language plpgsql as $$
begin
  update public.outbox_messages set status = 'sent', sent_at = app.outbox_now(), adapter = 'whatsapp', adapter_message_id = 'wamid.' || id, attempts = 1 where id = p_msg and status = 'queued';
  return pg_temp.sc('channel', format($q$select public.wa_ingest_status('9876543210', %L, %L, %L, %L, null) ->> 'outcome'$q$, 'wamid.' || p_msg, p_status, app.outbox_now(), p_code));
end $$;
select pg_temp.call(x) from unnest(array['i1', 'i2', 'i3', 'i4', 'i5', 'i6', 'i7', 'i8', 'i9']) x;
select pg_temp.send('i1', '+00987650031', array['ph1']);
select is(pg_temp.meta(pg_temp.hello('+00987650031'), 'delivered') || '/' || pg_temp.meta(pg_temp.hello('+00987650031'), 'failed', 130429), 'recorded/recorded', 'I1 delivered, then failed');
select is(pg_temp.j(pg_temp.send('i2', '+00987650031', array['ph2']), 'outcome') || pg_temp.hellos('+00987650031'), 'greeted1', 'I2 they have the message: no second one');
select pg_temp.send('i3', '+00987650032', array['ph1']);
select is(pg_temp.meta(pg_temp.hello('+00987650032'), 'failed', 130429) || '/' || pg_temp.meta(pg_temp.hello('+00987650032'), 'delivered'), 'recorded/recorded', 'I3 failed, then delivered');
select is(pg_temp.j(pg_temp.send('i4', '+00987650032', array['ph2']), 'outcome') || pg_temp.hellos('+00987650032'), 'greeted1', 'I4 the same');
select pg_temp.send('i5', '+00987650033', array['ph1']);
select pg_temp.meta(pg_temp.hello('+00987650033'), 'failed', 130429);
select is(pg_temp.j(pg_temp.send('i6', '+00987650033', array['ph2']), 'outcome') || pg_temp.hellos('+00987650033'), 'greeting2', 'I5 only failed: one new attempt');
create temp table i1 as select pg_temp.counted()::int as n;
insert into public.store_visits (id, tenant_id, lead_id, contact_id, company_id, visit_date, starts_at, ends_at, status, source, confirmation_message_id, reminder_message_id, confirmation_result, created_by, request_sha256)
select tests.rid('gw'), v.tenant_id, v.lead_id, v.contact_id, v.company_id, v.visit_date + 1, v.starts_at + interval '1 day', v.ends_at + interval '1 day', 'booked', 'staff', pg_temp.hello('+00987650031'), pg_temp.hello('+00987650032'), 'sent', v.created_by, repeat('b', 64)
  from public.store_visits v where v.id = tests.rid('gv');
select is(pg_temp.sc('a_owner', format($q$select (x ->> 'confirmation_sent') || '/' || (x ->> 'reminder_sent') from jsonb_array_elements(public.visit_list(p_tenant_id => %L, p_visit_id => %L) -> 'items') x$q$, tests.tid('a'), tests.rid('gw'))), 'true/true', 'I6 the visit list counts both orders as sent');
select is(pg_temp.sc('a_owner', format($q$select public.visit_confirmation_preview(p_tenant_id => %L, p_visit_id => %L) ->> 'when'$q$, tests.tid('a'), tests.rid('gw'))), 'done', 'I7 the visit''s page too');
select pg_temp.send('i7', '+00987650034', array['ph1']);
select pg_temp.meta(pg_temp.hello('+00987650034'), null);
select is(pg_temp.counted()::int, (select n + 1 from i1), 'I8 (the morning''s count: one more was accepted)');
select pg_temp.meta(pg_temp.hello('+00987650034'), 'failed', 131042);
select is(pg_temp.counted()::int || pg_temp.starts(), (select n from i1) || 'false', 'I9 refused for payment: out of the count, and the business cannot start conversations');
select pg_temp.meta(pg_temp.hello('+00987650034'), 'delivered');
select is(pg_temp.counted()::int || pg_temp.starts(), (select n + 1 from i1) || 'yes', 'I10 and yet delivered: it counts, and nothing is refused');

-- J. 131042, and after it a failure of another kind: the stop stays
insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, company_id, channel, body, language, category, source, status, reason, request_sha256, created_by, created_at)
select tests.rid(x.id), l.tenant_id, l.id, l.contact_id, l.company_id, 'whatsapp', 'Hello', 'en', 'followup', 'system', 'queued', 'auto_allowed', repeat(x.d, 64), tests.uid('outsider'), app.outbox_now()
  from (values ('j1', '+00987650007', '1'), ('j2', '+00987650033', '2')) x(id, phone, d) join public.leads l on l.id = pg_temp.lead(x.phone);
select pg_temp.meta(tests.rid('j1'), 'failed', 131042);
select is(pg_temp.starts(), 'false', 'J1 the first of two is refused for payment');
select pg_temp.pin(app.outbox_now() + interval '1 minute');
select pg_temp.meta(tests.rid('j2'), 'failed', 131026);
select is(pg_temp.starts() || pg_temp.today_item('a_owner'), 'false1', 'J2 the second cannot be reached: that is no payment method either');

-- K. replies inside the 24 hours are refused for payment too (migration 20261231998886), by the webhook or at the send: one item on Today with its own words
create function pg_temp.item() returns text language sql as $$
  select pg_temp.sc('a_owner', format($q$select coalesce(string_agg(e ->> 'ref', ','), 'none') from jsonb_array_elements(public.today_summary(%L) -> 'needs_you') e where e ->> 'kind' = 'whatsapp_payment_needed'$q$, tests.tid('a'))) $$;
create function pg_temp.reply(p_id text, p_phone text) returns void language sql as $$   -- an automatic answer to the customer
  insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, company_id, channel, body, language, category, source, status, reason, request_sha256, created_by, created_at)
  select tests.rid(p_id), l.tenant_id, l.id, l.contact_id, l.company_id, 'whatsapp', 'We are open until nine.', 'en', 'reply_to_inbound', 'system', 'queued', 'auto_allowed', repeat('c', 64), tests.uid('outsider'), app.outbox_now()
    from public.leads l where l.id = pg_temp.lead(p_phone) $$;
create function pg_temp.at_once(p_msg uuid) returns text language sql as $$   -- Meta refuses the send itself: claimed, then the worker's door
  update public.outbox_messages set claimed_at = app.outbox_now() where id = p_msg;
  select app.outbox_mark_core(tests.tid('a'), p_msg, 'failed', 'whatsapp', null, 'payment_needed') ->> 'status' $$;
select pg_temp.known('+00987650041', app.outbox_now() - interval '1 hour');
select pg_temp.sc('a_owner', format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, pg_temp.who('+00987650041'), jsonb_build_object('version', 1, 'phone', pg_temp.h('+00987650041'))::text));
select is(pg_temp.item(), 'payment', 'K1 so far only first messages are refused');
select pg_temp.pin(app.outbox_now() + interval '1 minute');
select pg_temp.reply('k1', '+00987650041');
select pg_temp.at_once(tests.rid('k1'));
select is((select m.status || '/' || m.failure_code from public.outbox_messages m where m.id = tests.rid('k1')), 'failed/payment_needed', 'K2 a reply refused at the send: its own word is kept');
select is(pg_temp.item(), 'payment_replies', 'K3 still one item, now about the replies');
select pg_temp.pin(app.outbox_now() + interval '1 minute');
select pg_temp.reply('k2', '+00987650041');
select pg_temp.meta(tests.rid('k2'), 'failed', 131042);
select is(pg_temp.item(), 'payment_replies', 'K4 the next one refused by the webhook: one item');
select pg_temp.pin(app.outbox_now() + interval '1 minute');
select pg_temp.reply('k3', '+00987650041');
select pg_temp.meta(tests.rid('k3'), 'failed', 131026);
select is(pg_temp.item(), 'payment_replies', 'K5 a failure of another kind ends nothing');
select pg_temp.pin(app.outbox_now() + interval '1 minute');
create temp table k as select pg_temp.owner_sends('+00987650041', 'info') as id;
select is(pg_temp.item(), 'payment', 'K6 a person writes again: that one counts now; the first messages are as before');
select pg_temp.at_once((select id from k));
select is(pg_temp.item(), 'payment_replies', 'K7 refused again: back');
select pg_temp.pin(app.outbox_now() + interval '1 minute');
select pg_temp.reply('k4', '+00987650041');
select pg_temp.meta(tests.rid('k4'), 'delivered');
select is(pg_temp.item(), 'payment', 'K8 a later reply arrives: over for replies; first messages may still be refused');
select pg_temp.known('+00987650042', null);
create temp table k2 as select gen_random_uuid() as id;
insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, company_id, channel, body, language, category, source, status, reason, request_sha256, created_by, created_at)
select k2.id, l.tenant_id, l.id, l.contact_id, l.company_id, 'whatsapp', 'Hello', 'en', 'followup', 'system', 'queued', 'auto_allowed', repeat('d', 64), tests.uid('outsider'), app.outbox_now() from k2, public.leads l where l.id = pg_temp.lead('+00987650042');
select pg_temp.meta(tests.rid('j1'), 'delivered');
select is(pg_temp.item() || pg_temp.starts(), 'noneyes', 'K9 a first message arrives: nothing is left on Today');
select pg_temp.at_once((select id from k2));
select is(pg_temp.item() || pg_temp.starts(), 'paymentfalse', 'K10 a first message refused at the send counts like one refused by the webhook');
select throws_ok(format($q$select app.outbox_mark_core(%L, %L, 'failed', 'whatsapp', null, 'no_money')$q$, tests.tid('a'), tests.rid('k4')), '22023', null, 'K11 the words of a failure stay a closed list');

-- H. closed to everybody else
select is((select count(*)::int from unnest(array['app.message_lost(uuid, uuid)', 'app.wa_start_refused(uuid)', 'app.wa_replies_refused(uuid)', 'app.wa_payment_refusals(uuid)', 'app.call_samples_hello(uuid, uuid, timestamptz)', 'app.call_samples_hello_spent(uuid, uuid, timestamptz)']) f, unnest(array['anon', 'authenticated', 'service_role']) r
            where has_function_privilege(r, f, 'execute')), 0, 'H1 the rules are the database''s own');

select * from finish();
rollback;
