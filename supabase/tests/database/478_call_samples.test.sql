-- Photos on WhatsApp while the caller is on the phone (migration 20261231998826): nothing without the Owner's choice; inside the open 24-hour window the photos go at once, also at night; outside it an approved first
-- message goes and the photos wait for the answer, at most 7 days; every refusal leaves nothing behind; the caller's request is WhatsApp consent, never marketing.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.seed_t008();
select tests.seed_t009();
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

select pg_temp.pin('2026-10-05T14:00:00+05:30');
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

-- A. the choice
select is(pg_temp.sc('a_owner', format($q$select (public.send_on_request_get(%L) -> 'on_call')::text$q$, tests.tid('a')))::jsonb, '{"samples": "todo", "blocked_by": "whatsapp_not_connected"}'::jsonb, 'A1 the default is a to-do, and the screen can say why photos could not go');
select is(pg_temp.sc('outsider', format($q$select public.scheduler_call_samples_get(%L)::text$q$, tests.tid('a')))::jsonb, '{"samples": "todo", "items": []}'::jsonb, 'A2 the phone server gets no photos while the choice is a to-do');
select is(pg_temp.send('c1', '+00987650001'), '{"reason": "todo", "outcome": "no"}', 'A3 and nothing is sent');
select is(pg_temp.who('+00987650001'), null, 'A4 and nobody becomes a contact');
select is(pg_temp.set('{"on_call": {"samples": "always"}}'), 'ERR:22023', 'A5 only the two words');
select is(pg_temp.set('{"on_call": {"samples": "whatsapp", "x": 1}}'), 'ERR:22023', 'A6 nothing else inside');
select is(pg_temp.set('{"on_call": "whatsapp"}'), 'ERR:22023', 'A7 an object');
select is(pg_temp.set('{"on_call": {"samples": "whatsapp"}}', 'a_admin'), 'ERR:42501', 'A8 the Owner only');
select is((pg_temp.set('{"on_call": {"samples": "whatsapp"}}')::jsonb) #>> '{on_call,samples}', 'whatsapp', 'A9 the Owner turns it on');
select is((pg_temp.set('{"types": {"photos": {"on": true}}}')::jsonb) #>> '{on_call,samples}', 'whatsapp', 'A10 another setting leaves it as it is');
select is(pg_temp.sc('a_owner', format($q$select public.scheduler_call_samples_get(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'A11 only the phone server reads the list');
select is((select string_agg(x ->> 'name', ', ' order by x ->> 'name') from jsonb_array_elements(pg_temp.sc('outsider', format($q$select (public.scheduler_call_samples_get(%L) -> 'items')::text$q$, tests.tid('a')))::jsonb) x), 'Banarasi Green, Kanjivaram Maroon', 'A12 only items that are shown, may be told and are not sold out, one photo each');
select is((select count(*)::int from jsonb_array_elements(pg_temp.sc('outsider', format($q$select (public.scheduler_call_samples_get(%L) -> 'items')::text$q$, tests.tid('a')))::jsonb) x where x ? 'price_paise'), 0, 'A13 no price in the list');

-- B. refusals leave nothing behind
select is(pg_temp.j(pg_temp.send('c1', '+00987650001'), 'reason'), 'not_connected', 'B1 WhatsApp not connected');
insert into integrations.whatsapp_accounts (tenant_id, waba_id, phone_number_id, token_ref, status) values (tests.tid('a'), '1234567890', '9876543210', 'WA_TOKEN_A', 'active');
select is(pg_temp.j(pg_temp.send('c1', '+00987650001'), 'reason'), 'first_message_not_approved', 'B2 never wrote, and no approved first message');
select is(pg_temp.who('+00987650001'), null, 'B3 the refusal took the new contact back');
select is(pg_temp.j(pg_temp.send('c1', 'anonymous'), 'reason'), 'no_mobile', 'B4 a hidden number');
select is(pg_temp.j(pg_temp.send('c1', '+918000000000'), 'reason'), 'not_ready', 'B5 a real number while the workspace holds test data only');
select is(pg_temp.j(pg_temp.send('c1', '+914000000000'), 'reason'), 'no_mobile', 'B6 a landline');
select is(pg_temp.j(pg_temp.send('c1', '+00987650001', array['ph3', 'ph4', 'ph5']), 'reason'), 'nothing', 'B7 hidden, not to be told, sold out: nothing');
select is(pg_temp.j(pg_temp.send('c1', '+00987650001', array['ph6']), 'reason'), 'nothing', 'B8 not another business''s photo');
select is(pg_temp.send('c1', '+00987650001', array['ph1'], 'en', 'a', 'a_owner'), 'ERR:42501', 'B9 only the phone server');
select is(pg_temp.j(pg_temp.send('c1', '+00987650001', array['ph1'], 'en', 'b'), 'reason'), 'todo', 'B10 another workspace has its own choice');
select pg_temp.call('sim', true);
select is(pg_temp.j(pg_temp.send('sim', '+00987650001'), 'reason'), 'call_over', 'B11 a rehearsal sends nothing');
select pg_temp.call('out', false, 'outbound');
select is(pg_temp.j(pg_temp.send('out', '+00987650001'), 'reason'), 'call_over', 'B12 only a call that came in');
insert into suppression.key_events (tenant_id, kind, key_hmac, key_version, event, reason) values (tests.tid('a'), 'phone', pg_temp.h('+00987650011'), 1, 'suppressed', 'opted_out');
select is(pg_temp.j(pg_temp.send('c1', '+00987650011'), 'reason'), 'stopped', 'B13 on the do-not-contact list');
insert into workspace.ignored_numbers (tenant_id, phone_hmac, key_version, last3, request_id, result, seq_before, erased_contacts, stop_before) values (tests.tid('a'), pg_temp.h('+00987650012'), 1, '012', gen_random_uuid(), '{}', 0, '{}', false);
select is(pg_temp.j(pg_temp.send('c1', '+00987650012'), 'reason'), 'not_customer', 'B14 marked "Not a customer"');
select is((select count(*)::int from workspace.call_samples), 0, 'B15 no row was kept');

-- C. the open window: the photos go at once, by night too
select pg_temp.known('+00987650002', '2026-10-05T13:00:00+05:30');
select is(pg_temp.j(pg_temp.send('c2', '+00987650002'), 'outcome'), 'held', 'C1 automatic sending is off: a person approves');
select is((select status || '/' || reason from public.outbox_messages where lead_id = pg_temp.lead('+00987650002')), 'needs_approval/auto_off', 'C2 it waits with the usual reason');
insert into public.outbox_settings (tenant_id, auto_send_enabled) values (tests.tid('a'), true) on conflict (tenant_id) do update set auto_send_enabled = true;
select pg_temp.pin('2026-10-05T23:10:00+05:30');
select pg_temp.known('+00987650003', '2026-10-05T22:00:00+05:30');
select is(pg_temp.j(pg_temp.send('c3', '+00987650003', array['ph1', 'ph1b', 'ph2'], 'te'), 'outcome'), 'sending', 'C3 at 23:10, inside the window: now');
select is((select body from public.outbox_messages where lead_id = pg_temp.lead('+00987650003')) like E'Here are the photos you asked for on the phone:\nKanjivaram Maroon, Banarasi Green%', true, 'C4 the item names, each once');
select ok((select body from public.outbox_messages where lead_id = pg_temp.lead('+00987650003')) !~ '12,?000|₹|Rs', 'C5 and no price');
select is((select count(*)::int from public.outbox_message_media m join public.outbox_messages o on o.id = m.message_id where o.lead_id = pg_temp.lead('+00987650003')), 3, 'C6 with its photos');
select is((select category || '/' || (scheduled_for <= app.outbox_now())::text from public.outbox_messages where lead_id = pg_temp.lead('+00987650003')), 'reply_to_inbound/true', 'C7 due now, not at nine');
select is(pg_temp.j(pg_temp.send('c3', '+00987650003', array['ph1']), 'outcome'), 'already', 'C8 the same photo again on this call');
select is((select count(*)::int from public.outbox_messages where lead_id = pg_temp.lead('+00987650003')), 1, 'C9 no second message');
select is((select whatsapp_consent::text || '/' || coalesce(marketing_consent::text, 'none') from public.contacts where id = pg_temp.who('+00987650003')) like 'granted/%', true, 'C10 their request is WhatsApp consent');
select isnt((select marketing_consent::text from public.contacts where id = pg_temp.who('+00987650003')), 'granted', 'C11 never marketing');
select is((select evidence_type::text || '/' || evidence_ref from public.consent_events where contact_id = pg_temp.who('+00987650003')), 'verbal/call:' || tests.rid('c3')::text, 'C12 with the call as evidence');
select is((select notes from public.lead_profiles where lead_id = pg_temp.lead('+00987650003')), 'Asked for photos on a call on 05 Oct 2026', 'C13 the lead says so');

-- D. never wrote: an approved first message, then the answer opens the window
insert into integrations.wa_templates (id, tenant_id, name, language, category, purpose, body, status) values
  (tests.rid('t_cc'), tests.tid('a'), 'continue_chat', 'en', 'utility', 'followup', 'Hi {{1}}, you contacted {{2}} about {{3}}. Reply here if you would like to continue.', 'approved');
select is(pg_temp.sc('a_owner', format($q$select public.send_on_request_get(%L) #>> '{on_call,blocked_by}'$q$, tests.tid('a'))), null, 'D1 nothing blocks it now');
select is(pg_temp.j(pg_temp.send('c4', '+00987650004', array['ph1', 'ph2']), 'outcome'), 'greeting_later', 'D2 at night the first message waits for the morning');
select is((select to_char(scheduled_for at time zone 'Asia/Kolkata', 'DD HH24:MI') from public.outbox_messages where lead_id = pg_temp.lead('+00987650004')), '06 09:00', 'D3 at nine');
select is((select full_name from public.contacts where id = pg_temp.who('+00987650004')), 'Caller ending 004', 'D4 an unknown caller becomes a contact');
select is((select notes from public.lead_profiles where lead_id = pg_temp.lead('+00987650004')), 'Asked for photos on a call on 05 Oct 2026', 'D5 and it is visible why');
select pg_temp.pin('2026-10-06T10:00:00+05:30');
select is(pg_temp.j(pg_temp.send('c5', '+00987650005', array['ph1', 'ph2']), 'outcome'), 'greeting', 'D6 by day it goes now');
select is((select (wa_template_id = tests.rid('t_cc'))::text || '/' || source || '/' || category from public.outbox_messages where lead_id = pg_temp.lead('+00987650005')), 'true/system/followup', 'D7 exactly that template');
select ok((select jsonb_array_length(app.wa_send_context(m, app.outbox_now()) #> '{template,variables}') = 3 from public.outbox_messages m where lead_id = pg_temp.lead('+00987650005')), 'D8 the sender finds the template and its three values');
select is((select count(*)::int from public.outbox_message_media m join public.outbox_messages o on o.id = m.message_id where o.lead_id = pg_temp.lead('+00987650005')), 0, 'D9 no photo goes before the answer');
select is(pg_temp.j(pg_temp.send('c5', '+00987650005', array['ph1b']), 'outcome'), 'greeted', 'D10 another item: no second first message');
select is(pg_temp.j(pg_temp.send('c5', '+00987650005', array['ph1b', 'ph1']), 'outcome'), 'already', 'D11 all of them asked for before');
create temp table e5 as select pg_temp.writes('+00987650005', '2026-10-06T10:00:00+05:30', 'Yes') as id;
select is((select string_agg(state, ',') from workspace.call_samples where call_id = tests.rid('c5')), 'released,released', 'D12 the answer releases them');
select is((select count(*)::int from public.outbox_message_media m join public.outbox_messages o on o.id = m.message_id where o.lead_id = pg_temp.lead('+00987650005') and o.status = 'queued'), 3, 'D13 the photos are on their way');
select is((select result from workspace.auto_reply_done where enquiry_id = (select id from e5)), 'answered', 'D14 a bare "Yes" is not answered twice');
select pg_temp.writes('+00987650005', '2026-10-06T10:00:00+05:30', 'And another thing');
select is((select count(*)::int from public.outbox_messages where lead_id = pg_temp.lead('+00987650005')), 3, 'D15 once only');
select is((select status from public.outbox_messages where lead_id = pg_temp.lead('+00987650004') and wa_template_id is not null), 'queued', 'D16 the other caller''s first message still waits');
create temp table e4 as select pg_temp.writes('+00987650004', '2026-10-06T08:00:00+05:30', 'Where is your shop?') as id;
select is((select status from public.outbox_messages where lead_id = pg_temp.lead('+00987650004') and wa_template_id is not null), 'blocked', 'D17 who writes first gets no first message any more');
select is((select count(*)::int from workspace.auto_reply_done where enquiry_id = (select id from e4)), 0, 'D18 a real question is still answered by the assistant');

-- E. the answer comes late, or is a no
select pg_temp.send('c6', '+00987650006', array['ph1']);
select pg_temp.send('c7', '+00987650007', array['ph2']);
select pg_temp.send('c8', '+00987650008', array['ph1', 'ph2']);
select pg_temp.send('c9', '+00987650009', array['ph1']);
select pg_temp.writes('+00987650009', '2026-10-06T10:00:00+05:30', 'No, thank you');
select is((select state from workspace.call_samples where call_id = tests.rid('c9')), 'unwanted', 'E1 "no": nothing goes');
select is((select count(*)::int from public.price_asks where lead_id = pg_temp.lead('+00987650009')), 0, 'E2 and nobody has to do anything');
update public.catalogue_items set active = false where id = tests.rid('it2');
select pg_temp.writes('+00987650007', '2026-10-06T10:00:00+05:30', 'Yes');
select is((select state from workspace.call_samples where call_id = tests.rid('c7')), 'unavailable', 'E3 the item is not shown any more');
select is((select item || '/' || kind || '/' || source from public.price_asks where lead_id = pg_temp.lead('+00987650007')), 'Photos: Banarasi Green/follow_up/call', 'E4 a to-do for the business');
select pg_temp.writes('+00987650008', '2026-10-06T10:00:00+05:30', 'Yes');
select is((select body from public.outbox_messages where lead_id = pg_temp.lead('+00987650008') and category = 'reply_to_inbound') like '%Banarasi%', false, 'E5 what is still shown goes, and only its name');
select pg_temp.pin('2026-10-13T10:01:00+05:30');
select pg_temp.writes('+00987650006', '2026-10-13T10:01:00+05:30', 'Yes');
select is((select state from workspace.call_samples where call_id = tests.rid('c6')), 'expired', 'E6 more than seven days: not sent');
select is((select count(*)::int from public.price_asks where lead_id = pg_temp.lead('+00987650006')), 1, 'E7 but a to-do');
select is((select count(*)::int from public.outbox_messages where lead_id = pg_temp.lead('+00987650006') and category = 'reply_to_inbound'), 0, 'E8 no photo');

-- F. people who must not get one
select pg_temp.known('+00987650010', null);
update public.contacts set suppressed_at = now(), suppression_reason = 'opted_out' where id = pg_temp.who('+00987650010');
select is(pg_temp.j(pg_temp.send('c10', '+00987650010'), 'reason'), 'stopped', 'F1 a contact who said stop');
select pg_temp.known('+00987650013', '2026-10-13T09:00:00+05:30');
insert into workspace.customer_checks (tenant_id, contact_id, state) values (tests.tid('a'), pg_temp.who('+00987650013'), 'ask') on conflict (tenant_id, contact_id) do update set state = 'ask', answered_at = null, answered_by = null;
select is(pg_temp.j(pg_temp.send('c11', '+00987650013'), 'reason'), 'not_confirmed', 'F2 a chat nobody confirmed as a customer');
select is((select whatsapp_consent::text from public.contacts where id = pg_temp.who('+00987650013')) = 'granted', false, 'F3 no consent stays from a refusal');
select pg_temp.known('+00987650014', '2026-10-13T09:00:00+05:30');
update public.contacts set whatsapp_consent = 'withdrawn' where id = pg_temp.who('+00987650014');
select is(pg_temp.j(pg_temp.send('c12', '+00987650014'), 'reason'), 'stopped', 'F4 a stop on WhatsApp is not lifted by a call');
update public.phone_calls set state = 'completed', ended_at = now(), end_reason = 'goodbye' where id = tests.rid('c13');
select is(pg_temp.j(pg_temp.send('c13', '+00987650015'), 'reason'), 'call_over', 'F5 the call has ended');

-- G. closed to everybody else
select ok(not has_table_privilege('authenticated', 'workspace.call_samples', 'select'), 'G1 nobody reads the table');
select ok(not has_function_privilege('anon', 'public.scheduler_call_samples_send(uuid, uuid, text, jsonb, jsonb, uuid[], text, text)', 'execute'), 'G2 not without a sign-in');
select ok(not has_function_privilege('authenticated', 'app.call_samples_release()', 'execute'), 'G3 the release is the database''s own');

-- H. what the customer's answer says: a "no" or a stop word ANYWHERE sends nothing (every form the reply worker's own check knows, mentions_opt_out)
select is((select string_agg(x, ' | ') from unnest(array[
  'Please don''t send me anything', 'Who is this? please stop messaging me', 'STOP', 's.t.o.p', 'S T O P', 'stop', 'and please stop', 'unsubscribe me', 'opt-out', 'I want to quit', 'remove me from your list', 'delete my number', 'block this',
  'i will block you', 'don’t call', 'DON''T TEXT ME', 'do not contact me', 'never call me', 'no more messages', 'leave me alone', 'DND', 'call mat karo', 'mat bhejo', 'photo mat bhejna', 'band karo', 'aapandi', 'message aapu', 'pampakandi', 'photos pampoddu',
  'cheyyakandi', 'vaddu', 'photos vaddu andi', 'nillisi', 'kalisabedi', 'beda', 'మెసేజ్ చేయకండి', 'ఫోటోలు పంపకండి', 'పంపొద్దు', 'నాకు వద్దు', 'ఆపండి', 'స్టాప్', 'దయచేసి ఇబ్బంది పెట్టకండి', 'मुझे मत भेजो', 'कृपया बंद करो', 'नहीं चाहिए', 'रुको', 'स्टॉप', 'परेशान मत करो',
  'ಕಳಿಸಬೇಡಿ', 'ನಿಲ್ಲಿಸಿ', 'ನನಗೆ ಬೇಡ', 'ಮೆಸೇಜ್ ಮಾಡಬೇಡಿ', 'No', 'no thanks', 'I do not need them now', 'cancel it', 'Wrong number', 'who are you?', 'ఎవరు మీరు?', 'कौन है ये?', 'ಯಾರು ಇದು?', 'not that one, the other flat', '🚫', '👎', '', '[audio]']) x
   where app.call_samples_answer(x) = 'go'), null, 'H1 none of these lets the photos go');
select is((select string_agg(x || ' -> ' || app.call_samples_answer(x), ' | ') from unnest(array[
  'Yes', 'Send photos', 'ok 👍', 'Hi', 'Where is your shop?', 'Yes please send me the photos of the 3 BHK flat', 'No problem, send them', 'why not', 'I have not received the photos', 'avunu pampandi', 'అవును, పంపండి', 'सरे', 'हाँ भेज दो', 'ಹೌದು, ಕಳಿಸಿ', 'What is the price of the paneer tikka?', 'stock?', 'Is the noon slot open?']) x
   where app.call_samples_answer(x) <> 'go'), null, 'H2 these do');
select is((select string_agg(x || ' -> ' || app.call_samples_answer(x), ' | ') from unnest(array['No', 'No, thank you', 'STOP', 'Please don''t send me anything', 'Who is this? please stop messaging me', 'వద్దు అండీ', 'नहीं चाहिए', 'ಬೇಡ', 'unsubscribe', 'wrong number']) x
   where app.call_samples_answer(x) <> 'no'), null, 'H3 a clear refusal is nobody''s work');
select is((select string_agg(x || ' -> ' || app.call_samples_answer(x), ' | ') from unnest(array['who are you?', 'not that one, the other flat', '[audio]', 'I will look at them later', 'when does the bus stop there']) x
   where app.call_samples_answer(x) <> 'doubt'), null, 'H4 in doubt the business looks');
select is((select string_agg(x, ' | ') from unnest(array['Yes', 'send photos', 'ok 👍', 'Yes please send me the photos of maroon kanjivaram', 'maroon photos please', 'అవును, పంపండి', 'हाँ भेज दो', 'ಹೌದು ಕಳಿಸಿ']) x where not app.call_samples_only_photos(x, array['Kanjivaram Maroon', 'kanchi_pattu', 'maroon'])), null, 'H5 only the photos are asked for');
select is((select string_agg(x, ' | ') from unnest(array['Yes, and what is the price?', 'send the green one too', 'Where is your shop?', 'yes, are you open on Sunday', '']) x where app.call_samples_only_photos(x, array['Kanjivaram Maroon', 'maroon'])), null, 'H6 something else is asked as well');
select ok(not has_function_privilege('authenticated', 'app.call_samples_answer(text)', 'execute'), 'H7 the reading is the database''s own');

-- I. the same through a real message, and the reply worker behind it (a restaurant and a builder here: any business)
select pg_temp.pin('2026-10-14T11:00:00+05:30');
insert into public.catalogue_items (id, tenant_id, name, fabric, colours, price_paise, stock_status, assistant_may_tell, created_by) values
  (tests.rid('it7'), tests.tid('a'), 'Paneer Tikka', 'other', array['orange'], 25000, 'in_stock', true, tests.uid('a_owner')), (tests.rid('it8'), tests.tid('a'), '3 BHK Flat Lake View', 'other', array['white'], 500000, 'in_stock', true, tests.uid('a_owner'));
insert into public.catalogue_photos (id, tenant_id, item_id, position, bucket, path, thumb_path, width, height, bytes, thumb_bytes, created_by)
select tests.rid('ph' || n), tests.tid('a'), tests.rid('it' || n), 1, app.catalogue_bucket(tests.tid('a')), tests.rid('it' || n)::text || '/' || tests.rid('ph' || n)::text || '.jpg', tests.rid('it' || n)::text || '/' || tests.rid('ph' || n)::text || '_t.jpg', 640, 640, 1000, 100, tests.uid('a_owner')
  from unnest(array['7', '8']) n;
update public.catalogue_items set active = true where id in (tests.rid('it7'), tests.rid('it8'));
select pg_temp.call(x) from unnest(array['i1', 'i2', 'i3', 'i4', 'i5', 'i6']) x;
select pg_temp.send('i1', '+00987650021', array['ph7']);
select pg_temp.writes('+00987650021', '2026-10-14T11:00:00+05:30', 'Please don''t send me anything');
select is((select state from workspace.call_samples where call_id = tests.rid('i1')) || '/' || (select count(*) from public.outbox_messages where lead_id = pg_temp.lead('+00987650021') and category = 'reply_to_inbound')::text, 'unwanted/0', 'I1 a "don''t" in the middle: no photo goes');
select pg_temp.send('i2', '+00987650022', array['ph7']);
select pg_temp.writes('+00987650022', '2026-10-14T11:00:00+05:30', 'Who are you?');
select is((select state from workspace.call_samples where call_id = tests.rid('i2')) || '/' || (select count(*) from public.outbox_messages where lead_id = pg_temp.lead('+00987650022') and category = 'reply_to_inbound')::text, 'unsure/0', 'I2 in doubt nothing goes');
select is((select item from public.price_asks where lead_id = pg_temp.lead('+00987650022')), 'Photos: Paneer Tikka', 'I3 and the business has a to-do');

update public.platform_flags set enabled = true where key in ('agents_enabled', (select requires_flag from public.agent_definitions where agent_name = 'assistant'));
update public.agent_definitions set allowed_tenants = array[tests.tid('a')] where agent_name = 'assistant';
insert into public.tenant_agent_settings (tenant_id, enabled) values (tests.tid('a'), true) on conflict (tenant_id) do update set enabled = true;
insert into workspace.auto_reply (workspace_id, enabled) values (tests.tid('a'), true) on conflict (workspace_id) do update set enabled = true;
create function pg_temp.door(p_enquiry uuid, p_photos text[]) returns text language sql as $$
  select pg_temp.sc('outsider', format($q$select public.scheduler_send_on_request_submit(%L, 'photos', 'Here you go.', 'en', null, %L::uuid[])::text$q$, p_enquiry, (select array_agg(tests.rid(x)) from unnest(p_photos) x)::text)) $$;
create function pg_temp.pending(p_enquiry uuid) returns boolean language sql as $$
  select coalesce((select bool_or(x ->> 'enquiry_id' = p_enquiry::text) from jsonb_array_elements(pg_temp.sc('outsider', 'select public.scheduler_auto_reply_pending(20)::text')::jsonb) x), false) $$;
select pg_temp.send('i3', '+00987650023', array['ph8']);
create temp table i3 as select pg_temp.writes('+00987650023', '2026-10-14T10:59:30+05:30', 'Yes please send me the photos of 3 BHK flat') as id;
select is((select result || '/' || note from workspace.auto_reply_done where enquiry_id = (select id from i3)), 'answered/call_samples', 'I4 only the photos were asked for: answered by them');
select is(pg_temp.j(pg_temp.door((select id from i3), array['ph8']), 'outcome'), 'not_pending', 'I5 the reply worker cannot answer it again');
select ok(not pg_temp.pending((select id from i3)), 'I6 nor sees it');
create temp table i3b as select pg_temp.writes('+00987650023', '2026-10-14T11:00:00+05:30', 'flat photos') as id;
select is(pg_temp.j(pg_temp.door((select id from i3b), array['ph8']), 'outcome'), 'already', 'I7 the same photo a moment later is refused');
select is((select result from workspace.auto_reply_done where enquiry_id = (select id from i3b)), 'answered', 'I8 and that message is answered');
select is((select count(*)::int from public.outbox_message_media m join public.outbox_messages o on o.id = m.message_id where o.lead_id = pg_temp.lead('+00987650023')), 1, 'I9 the photo goes once');
create temp table i3c as select pg_temp.writes('+00987650023', '2026-10-14T11:00:00+05:30', 'and the paneer tikka photo') as id;
select is(pg_temp.j(pg_temp.door((select id from i3c), array['ph8', 'ph7']), 'outcome'), 'submitted', 'I10 another photo still goes');
select is((select string_agg(m.photo_id::text, ',') from public.outbox_message_media m where m.message_id = (select outbox_message_id from workspace.auto_reply_done where enquiry_id = (select id from i3c))), tests.rid('ph7')::text, 'I11 without the one that went before');
select pg_temp.send('i4', '+00987650024', array['ph7']);
create temp table i4 as select pg_temp.writes('+00987650024', '2026-10-14T10:59:30+05:30', 'Yes. Where are you?') as id;
select is((select state from workspace.call_samples where call_id = tests.rid('i4')), 'released', 'I12 a yes with a question: the photos go');
-- (the test's clock is pinned, created_at is not: the first message is put before the answer, as it is in life)
alter table public.outbox_messages disable trigger outbox_messages_guard_update;
update public.outbox_messages set created_at = '2026-10-14T10:58:00+05:30' where id = (select hello_message_id from workspace.call_samples where call_id = tests.rid('i4'));
alter table public.outbox_messages enable trigger outbox_messages_guard_update;
select ok(pg_temp.pending((select id from i4)), 'I13 and the question is still answered');

-- J. a first message that waits for approval has not gone
update public.outbox_settings set auto_send_enabled = false where tenant_id = tests.tid('a');
select is(pg_temp.j(pg_temp.send('i5', '+00987650025', array['ph7']), 'outcome'), 'held', 'J1 the first message waits for a person');
select is(pg_temp.j(pg_temp.send('i5', '+00987650025', array['ph8']), 'outcome'), 'held', 'J2 another item: still held, never "reply to our message"');
select is((select string_agg(outcome || '/' || coalesce(reason, '-'), ',') from public.send_on_request_log where lead_id = pg_temp.lead('+00987650025')), 'asked_you/-,asked_you/-', 'J3 and logged so');
update public.outbox_settings set auto_send_enabled = true where tenant_id = tests.tid('a');
select pg_temp.pin('2026-10-14T22:00:00+05:30');
select pg_temp.send('i6', '+00987650026', array['ph7']);
select is(pg_temp.j(pg_temp.send('i6', '+00987650026', array['ph8']), 'outcome'), 'greeting_later', 'J4 one that goes in the morning has not gone either');

-- K. the caller who became "Caller ending 004" for the photos gave their name on the same call (migration 20261231998840)
select ok((select c.contact_id is null and c.ended_at is null from public.phone_calls c where c.id = (select s.call_id from workspace.call_samples s where s.lead_id = pg_temp.lead('+00987650004') order by s.asked_at limit 1)), 'K1 the call goes on and has no contact of its own');
select pg_temp.sc('outsider', format($q$select public.phone_call_finish(%L, %L, 'completed', 'goodbye', 'positive', 'interested', null, '{"name": "Gowtham Reddy"}'::jsonb, 'Asked for photos')::text$q$, tests.tid('a'),
  (select s.call_id from workspace.call_samples s where s.lead_id = pg_temp.lead('+00987650004') order by s.asked_at limit 1)));
select is((select full_name from public.contacts where id = pg_temp.who('+00987650004')), 'Gowtham Reddy', 'K2 the name is on the contact when the call is over');

select * from finish();
rollback;
