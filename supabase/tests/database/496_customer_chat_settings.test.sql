-- One customer in the chat (migration 20261231998852): the calls and visits of the PERSON in the history, and settings for one customer. Made-up people and numbers only.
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
create function pg_temp.who(p_id text, p_name text, p_phone text, p_tenant text default 'a') returns void language sql as $$
  insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid(p_id), tests.tid(p_tenant), tests.rid(p_tenant || '_company'), p_name, p_phone) $$;
create function pg_temp.lead(p_id text, p_contact text, p_tenant text default 'a') returns void language sql as $$
  insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid(p_id), tests.tid(p_tenant), tests.rid(p_tenant || '_company'), tests.rid(p_contact)) $$;
create function pg_temp.call(p_id text, p_ago interval default '1 hour', p_category text default null, p_tenant text default 'a') returns void language sql as $$
  insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, end_reason, category, summary, answered_at, ended_at)
  values (tests.rid(p_id), tests.tid(p_tenant), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'completed', 'goodbye', p_category, 'Asked about ' || p_id, now() - p_ago - interval '2 minutes', now() - p_ago) $$;
create function pg_temp.keep(p_call text, p_phone text, p_tenant text default 'a') returns text language sql as $$
  select pg_temp.sc('outsider', format($q$select public.phone_call_back_number_record(%L, %L, %L) ->> 'kept'$q$, tests.tid(p_tenant), tests.rid(p_call), p_phone)) $$;
create function pg_temp.match(p_call text, p_phone text, p_user text default 'outsider') returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.phone_call_match_person(%L, %L, %L) ->> 'tied'$q$, tests.tid('a'), tests.rid(p_call), p_phone)) $$;
create function pg_temp.of(p_call text) returns uuid language sql as $$ select contact_id from public.phone_calls where id = tests.rid(p_call) $$;
create function pg_temp.history(p_lead text, p_user text default 'a_owner', p_tenant text default 'a') returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select coalesce(string_agg((x ->> 'kind') || ':' || (x ->> 'text'), ', ' order by n), '-') from jsonb_array_elements(public.customer_timeline(%L, %L)) with ordinality t(x, n)
                                      where x ->> 'kind' in ('call', 'visit', 'quote', 'order')$q$, tests.tid(p_tenant), tests.rid(p_lead))) $$;

select app.operator_set_call_history_match(true);   -- off until the privacy text says so: file 499

-- A. the fault: they rang, then wrote on WhatsApp; the chat's history has the call
select pg_temp.call('k1');
select is(pg_temp.keep('k1', '+0091000001'), 'true', 'setup: the call raised a to-do, its number is kept');
select is(pg_temp.of('k1'), null, 'A1 nobody has this number yet: the call stays untied, no contact is made');
select is((select count(*)::int from public.contacts where tenant_id = tests.tid('a') and phone like '%91000001'), 0, 'A2 really none');
select pg_temp.who('p1', 'Lata Fake', '+0091000001');
select pg_temp.lead('l1', 'p1');
select is(pg_temp.history('l1'), 'call:Asked about k1', 'A3 the person writes later: their chat shows the earlier call');
select pg_temp.call('k2', '30 minutes');
select pg_temp.keep('k2', '+0091000001');
select is(pg_temp.history('l1'), 'call:Asked about k2, call:Asked about k1', 'A4 and the next call of the same number');
select is((select count(*)::int from public.leads where contact_id = tests.rid('p1')), 1, 'A5 no lead is made');
select is((select string_agg(coalesce(lead_id::text, 'none'), ',') from public.phone_calls where id in (tests.rid('k1'), tests.rid('k2'))), 'none,none', 'A6 the call gets the person only');
select is((select summary || state from public.phone_calls where id = tests.rid('k1')), 'Asked about k1completed', 'A7 nothing else of a finished call changes');
select throws_ok(format('update public.phone_calls set contact_id = null where id = %L', tests.rid('k1')), 'SM961', null, 'A8 and it is still closed to other changes');

-- a visit booked on another lead of the same person
select pg_temp.lead('l1b', 'p1');
insert into public.store_visits (id, tenant_id, lead_id, contact_id, visit_date, starts_at, ends_at, purpose, status, created_by, request_sha256)
select tests.rid('v1'), tests.tid('a'), tests.rid('l1b'), tests.rid('p1'), d.day, (d.day + time '11:00') at time zone 'Asia/Kolkata', (d.day + time '11:30') at time zone 'Asia/Kolkata', 'See wedding sarees', 'booked', tests.uid('a_owner'), md5('v') || md5('v') from (select (now() at time zone 'Asia/Kolkata')::date + 3 as day) d;
select is(pg_temp.history('l1'), 'visit:See wedding sarees, call:Asked about k2, call:Asked about k1', 'A9 a visit on another lead of the same person is in the chat''s history');

-- B. a number that is not clearly one person
select pg_temp.who('p2', 'Mother Fake', '+0091000002'), pg_temp.lead('l2', 'p2');
select pg_temp.who('p3', 'Son Fake', '+0091000002'), pg_temp.lead('l3', 'p3');
select pg_temp.call('k3');
select pg_temp.keep('k3', '+0091000002');
select is(pg_temp.of('k3'), null, 'B1 two people with different names on one number: the call stays untied');
select is(pg_temp.history('l2') || '|' || pg_temp.history('l3'), '-|-', 'B2 and is shown at neither');
insert into public.phone_calls (id, tenant_id, contact_id, lead_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, end_reason, summary, answered_at, ended_at)
values (tests.rid('k4'), tests.tid('a'), tests.rid('p2'), tests.rid('l2'), 'outbound', 'voicelink', false, 'inbound', 'te', true, 'completed', 'goodbye', 'Call to the mother', now() - interval '5 minutes', now() - interval '4 minutes');
select is(pg_temp.history('l3'), '-', 'B3 one person''s call is not shown at the other');
select pg_temp.who('p4', 'Same Fake', '+0091000004'), pg_temp.lead('l4', 'p4');
select pg_temp.who('p5', ' same  fake ', '+00 91000004'), pg_temp.lead('l5', 'p5');
select pg_temp.call('k5');
select pg_temp.keep('k5', '+0091000004');
select is(pg_temp.history('l4') || '|' || pg_temp.history('l5'), 'call:Asked about k5|call:Asked about k5', 'B4 the same person saved twice (same number, same name): shown at both');
select pg_temp.call('k6', '1 hour', 'do_not_call');
select pg_temp.who('p6', 'Stop Fake', '+0091000006');
select is(pg_temp.match('k6', '+0091000006'), 'false', 'B5 a call that asked us to stop is not tied');
select pg_temp.who('b6', 'Lata Fake', '+0091000001', 'b'), pg_temp.lead('bl6', 'b6', 'b');
select is(pg_temp.history('bl6', 'b_owner', 'b') || '|' || pg_temp.history('l1', 'b_owner', 'a'), '-|-', 'B6 another business with the same person sees nothing');

-- C. a call that raised no to-do: only by the phone server's question, and the number is stored nowhere
select pg_temp.call('k7');
select is(pg_temp.match('k7', '+0091000004', 'a_owner'), 'ERR:42501', 'C1 only the phone server asks');
select is(pg_temp.match('k7', '91000004'), 'ERR:22023', 'C2 a whole number only');
select is(pg_temp.match('k7', '+0091000009'), 'false', 'C3 nobody has it: nothing happens');
select is(pg_temp.match('k7', '+0091000004'), 'true', 'C4 one person has it');
select ok(pg_temp.of('k7') in (tests.rid('p4'), tests.rid('p5')), 'C5 the call is theirs');
select is((select count(*)::int from public.call_back_numbers where call_id = tests.rid('k7')), 0, 'C6 the number is not kept');
select ok(not exists (select 1 from public.audit_events a where a.tenant_id = tests.tid('a') and a.entity_id = tests.rid('k7') and (coalesce(a.old_values::text, '') || coalesce(a.new_values::text, '')) like '%91000004%'), 'C7 nor in the audit log');
select is(pg_temp.match('k7', '+0091000004'), 'false', 'C8 a tied call is not tied again');

-- a contact put away since: a visit booked from its call goes to a new contact, and the call with it
select pg_temp.call('k9'), pg_temp.who('p9', 'Away Fake', '+0091000010');
select pg_temp.keep('k9', '+0091000010');
select is(pg_temp.of('k9'), tests.rid('p9'), 'setup: tied');
update public.contacts set archived_at = now() where id = tests.rid('p9');
select throws_ok(format('update public.phone_calls set contact_id = %L where id = %L', tests.rid('p1'), tests.rid('k9')), 'SM961', null, 'C9 a tied call does not move by itself');
insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state) values (tests.rid('k10'), tests.tid('a'), 'inbound', 'voicelink', true, 'inbound', 'te', true, 'in_progress');
update public.phone_calls set simulated = true where id = tests.rid('k10');
select is(pg_temp.match('k10', '+0091000001'), 'false', 'C10 a pretend call is nobody''s');

-- D. only some kinds
insert into public.lead_arrivals (tenant_id, lead_id, contact_id, source_tag, kind, message, received_at) values (tests.tid('a'), tests.rid('l1'), tests.rid('p1'), 'website_form', 'first', 'Hello there', now());
select is(pg_temp.sc('a_sales', format($q$select string_agg(x ->> 'kind', ',' order by n) from jsonb_array_elements(public.customer_timeline(%L, %L, null, 2, array['call'])) with ordinality t(x, n)$q$, tests.tid('a'), tests.rid('l1'))), 'call,call', 'D1 only the calls');
select is(pg_temp.sc('a_sales', format($q$select x ->> 'kind' from jsonb_array_elements(public.customer_timeline(p_tenant_id => %L, p_lead_id => %L, p_before => %L, p_limit => 1)) x$q$, tests.tid('a'), tests.rid('l1'), now() + interval '1 second')), 'arrival', 'D2 the call of the API of before still works');

-- E. the settings: who may read and change them
create function pg_temp.get(p_lead text, p_user text default 'a_owner') returns text language sql as $$ select pg_temp.sc(p_user, format($q$select public.customer_chat_settings_get(%L, %L)::text$q$, tests.tid('a'), tests.rid(p_lead))) $$;
create function pg_temp.set(p_lead text, p_assistant text, p_mode text default null, p_limit int default null, p_user text default 'a_owner', p_tenant text default 'a') returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.customer_chat_settings_set(%L, %L, %L, %L, %L)::text$q$, tests.tid(p_tenant), tests.rid(p_lead), p_assistant, p_mode, p_limit), 'aal1') $$;
create function pg_temp.short(p text) returns text language sql as $$ select case when p like 'ERR:%' then p else concat_ws('/', p::jsonb ->> 'assistant', p::jsonb -> 'daily_limit' ->> 'mode', p::jsonb -> 'daily_limit' ->> 'value') end $$;
select is(pg_temp.short(pg_temp.get('l1')), 'usual/usual', 'E1 nothing set: the shop''s usual');
select is(pg_temp.get('l1')::jsonb -> 'shop', '{"assistant_on": false, "daily_limit": 10}'::jsonb, 'E2 and what that is');
select is(pg_temp.get('l1', 'a_sales')::jsonb ->> 'can_change', 'false', 'E3 Sales read them and cannot change them');
select is(pg_temp.set('l1', 'off', null, null, 'a_sales'), 'ERR:42501', 'E4 really not');
select is(pg_temp.set('l1', 'off', null, null, 'a_viewer') || pg_temp.get('l1', 'a_viewer'), 'ERR:42501ERR:42501', 'E5 a Viewer does neither');
select is(pg_temp.set('l1', 'off', null, null, 'b_owner') || pg_temp.get('l1', 'b_owner'), 'ERR:42501ERR:42501', 'E6 nor another business');
select is(pg_temp.set('bl6', 'off'), 'ERR:23503', 'E7 a chat of another business does not exist here');
select is(pg_temp.set('l1', 'off', null, null, 'b_owner', 'b'), 'ERR:23503', 'E8 from their side too');
select is(pg_temp.short(pg_temp.set('l1', 'off', null, null, 'a_admin')), 'off/usual', 'E9 an Admin switches it off');
select is(pg_temp.short(pg_temp.set('l1', null, 'own', 25)), 'off/own/25', 'E10 their own number; the switch stays');
select is(pg_temp.short(pg_temp.get('l1b')), 'off/own/25', 'E11 it is the person''s: the same in their other chat');
select is(pg_temp.short(pg_temp.set('l1', 'usual', 'none')), 'usual/none', 'E12 no limit');
select is(pg_temp.short(pg_temp.set('l1', null, 'usual')), 'usual/usual', 'E13 back to the shop''s usual');
select is((select count(*)::int from workspace.customer_chat_settings where contact_id = tests.rid('p1')), 0, 'E14 which is no row');
select is(pg_temp.set('l1', null) || pg_temp.set('l1', 'maybe') || pg_temp.set('l1', null, 'own') || pg_temp.set('l1', null, 'own', 0) || pg_temp.set('l1', null, 'none', 5) || pg_temp.set('l1', 'off', null, 5),
          'ERR:22023ERR:22023ERR:22023ERR:22023ERR:22023ERR:22023', 'E15 nothing, a wrong word, a missing, a zero and a useless number are refused');
select is((select count(*)::int from public.audit_events where tenant_id = tests.tid('a') and action = 'customer.chat_settings' and entity_id = tests.rid('p1')), 4, 'E16 every change is in the audit log');
select pg_temp.set('l1', 'usual');
select is((select count(*)::int from public.audit_events where tenant_id = tests.tid('a') and action = 'customer.chat_settings' and entity_id = tests.rid('p1')), 4, 'E17 a press that changes nothing is not');
select is((select new_values -> 'daily_limit' from public.audit_events where action = 'customer.chat_settings' and old_values -> 'daily_limit' ->> 'mode' = 'usual' and entity_id = tests.rid('p1') and new_values -> 'daily_limit' ->> 'mode' = 'own'), '{"mode": "own", "value": 25}'::jsonb, 'E18 with the value');
select ok(not has_table_privilege('authenticated', 'workspace.customer_chat_settings', 'select') and not has_table_privilege('service_role', 'workspace.customer_chat_settings', 'select')
          and not has_function_privilege('anon', 'public.customer_chat_settings_get(uuid,uuid)', 'execute') and not has_function_privilege('anon', 'public.customer_chat_settings_set(uuid,uuid,text,text,integer)', 'execute')
          and not has_function_privilege('anon', 'public.phone_call_match_person(uuid,uuid,text)', 'execute') and not has_function_privilege('anon', 'public.conversation_media(uuid,uuid,uuid,integer)', 'execute')
          and not has_function_privilege('anon', 'public.customer_timeline(uuid,uuid,timestamptz,integer,text[])', 'execute'), 'E19 no direct access, nothing for people who are not signed in');

-- F. the messages a day
select pg_temp.pin('2026-11-12T14:00:00+05:30');
create function pg_temp.mk(p text) returns void language plpgsql as $$
begin
  perform pg_temp.who(p || '_c', 'Contact ' || p, '+00 9' || lpad((abs(hashtext(p)) % 100000)::text, 5, '0'));
  perform pg_temp.lead(p, p || '_c');
  perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, tests.rid(p || '_c'), jsonb_build_object('version', 1, 'phone', pg_temp.h(p))::text));
  perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_consent(%L, %L, 'whatsapp', 'granted', 'explicit_consent', 'web_form', 'form:cs')$q$, tests.tid('a'), tests.rid(p || '_c')));
end $$;
create function pg_temp.inbound(p_lead text, p_at text default '2026-11-12T13:59:00+05:30') returns uuid language plpgsql as $$
declare v uuid := gen_random_uuid();
begin
  insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via) values (v, tests.tid('a'), tests.rid(p_lead), 'whatsapp', p_at::timestamptz, 'Is the green saree in stock?', 'manual');
  return v;
end $$;
create function pg_temp.send(p_lead text, p_id text, p_source text default 'assistant', p_category text default 'info') returns text language sql as $$
  select pg_temp.sc('a_owner', format($q$select (r ->> 'status') || '/' || (r ->> 'reason') from public.outbox_submit(%L, %L, %L, 'whatsapp', 'Your saree is ready to see.', 'en', %L, %L) r$q$, tests.rid(p_id), tests.tid('a'), tests.rid(p_lead), p_category, p_source)) $$;
create function pg_temp.sent(p_lead text, p_n int) returns void language plpgsql as $$
declare v uuid[] := array(select gen_random_uuid() from generate_series(1, p_n));
begin
  insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, channel, body, language, category, source, status, reason, request_sha256, created_by, created_at)
  select x, tests.tid('a'), tests.rid(p_lead), tests.rid(p_lead || '_c'), 'whatsapp', 'A message', 'en', 'info', 'assistant', 'queued', 'auto_allowed', md5(x::text) || md5(x::text), tests.uid('a_owner'), app.outbox_now() from unnest(v) x;
  update public.outbox_messages set status = 'sent', sent_at = app.outbox_now(), adapter = 'fake', adapter_message_id = 'x' || id where id = any (v);
end $$;
select pg_temp.mk('f1'), pg_temp.mk('f2');
select pg_temp.sent('f1', 2);
select pg_temp.set('f1', null, 'own', 2);
select is(split_part(pg_temp.send('f1', 'm1'), '/', 2), 'daily_limit', 'F1 a lower number for one customer holds');
select isnt(split_part(pg_temp.send('f2', 'm2'), '/', 2), 'daily_limit', 'F2 another customer keeps the shop''s');
select pg_temp.set('f1', null, 'own', 3);
select isnt(split_part(pg_temp.send('f1', 'm3'), '/', 2), 'daily_limit', 'F3 one more: it goes');
select pg_temp.sent('f1', 20);
select is(split_part(pg_temp.send('f1', 'm4'), '/', 2), 'daily_limit', 'F4 past it: refused');
select pg_temp.set('f1', null, 'none');
select isnt(split_part(pg_temp.send('f1', 'm5'), '/', 2), 'daily_limit', 'F5 no limit for this one, above the shop''s 10');
select pg_temp.sent('f1', 100);
select is(split_part(pg_temp.send('f1', 'm6'), '/', 2), 'auto_limit', 'F6 the guard of 100 automatic messages holds above no limit');
select isnt(split_part(pg_temp.send('f1', 'm7', 'owner'), '/', 2), 'daily_limit', 'F7 it does not stop what a person sends');
select tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_consent(%L, %L, 'whatsapp', 'withdrawn', 'explicit_consent', 'web_form', 'form:cs')$q$, tests.tid('a'), tests.rid('f1_c')));
select is(split_part(pg_temp.send('f1', 'm8', 'owner'), '/', 2), 'stopped', 'F8 no limit does not lift a STOP');

-- G. the assistant off for one customer
select pg_temp.sc('a_owner', format($q$select public.auto_reply_set(%L, true)::text$q$, tests.tid('a')));
create function pg_temp.pending(p_enq uuid, p_fn text default 'scheduler_auto_reply_pending') returns boolean language sql as $$
  select exists (select 1 from jsonb_array_elements(pg_temp.sc('outsider', format('select public.%I(10)::text', p_fn))::jsonb) e where e ->> 'enquiry_id' = p_enq::text) $$;
create function pg_temp.reply(p_enq uuid) returns text language sql as $$
  select pg_temp.sc('outsider', format($q$select public.scheduler_auto_reply_submit(%L, 'Yes, it is in stock.', 'en', null, false)::text$q$, p_enq)) $$;
create function pg_temp.thread(p_lead text, k text) returns text language sql as $$ select pg_temp.sc('a_sales', format($q$select public.conversation_thread(%L, %L) ->> %L$q$, tests.tid('a'), tests.rid(p_lead), k)) $$;
create function pg_temp.listed(p_lead text, k text) returns text language sql as $$
  select x ->> k from jsonb_array_elements(pg_temp.sc('a_sales', format($q$select public.conversation_list(%L, 100)::text$q$, tests.tid('a')))::jsonb) x where x ->> 'lead_id' = tests.rid(p_lead)::text $$;
select pg_temp.mk('g1'), pg_temp.mk('g2'), pg_temp.mk('g3');
create temp table q as select pg_temp.inbound('g1') as g1, pg_temp.inbound('g2') as g2, pg_temp.inbound('g3') as g3;
select ok(pg_temp.pending((select g1 from q)) and pg_temp.pending((select g2 from q)), 'G1 both wait for an automatic answer');
select is(pg_temp.get('g1')::jsonb -> 'shop' ->> 'assistant_on', 'true', 'G2 the shop''s usual is on');
select pg_temp.set('g1', 'off');
select ok(not pg_temp.pending((select g1 from q)), 'G3 off: this customer is not answered');
select ok(pg_temp.pending((select g2 from q)), 'G4 the other one is');
select pg_temp.reply((select g1 from q));
select is((select count(*)::int from public.outbox_messages where lead_id = tests.rid('g1')), 0, 'G5 an answer that was being written when it was switched off is not taken either');
select is(pg_temp.thread('g1', 'assistant_enabled') || pg_temp.thread('g1', 'assistant_off_for_customer') || pg_temp.thread('g1', 'handled_by'), 'falsetrueneeds_you', 'G6 the thread says so, and that a person is needed');
select is(pg_temp.listed('g1', 'assistant_enabled') || pg_temp.listed('g1', 'handled_by') || pg_temp.listed('g2', 'assistant_enabled'), 'falseneeds_youtrue', 'G7 the list too, for this chat only');
select is(pg_temp.sc('a_sales', format($q$select public.conversation_set_assistant(%L, %L, true)::text$q$, tests.tid('a'), tests.rid('g1')))::jsonb - 'lead_id', '{"assistant_enabled": false, "assistant_off_for_customer": true}'::jsonb, 'G8 the chat''s own switch cannot switch it on');
select ok(not pg_temp.pending((select g1 from q)), 'G9 really not');
select isnt(split_part(pg_temp.send('g1', 'n1', 'owner', 'reply_to_inbound'), '/', 1), 'blocked', 'G10 a person can write');
-- an answer that waits to go
select pg_temp.sc('a_owner', format($q$select public.outbox_set_settings(%L, true, 10)::text$q$, tests.tid('a')));
select pg_temp.reply((select g2 from q));
select pg_temp.reply((select g3 from q));
select is((select string_agg(status, ',') from public.outbox_messages where lead_id in (tests.rid('g2'), tests.rid('g3'))), 'queued,queued', 'setup: two answers wait to go');
select pg_temp.set('g2', 'off');
select is((select status || '/' || reason from public.outbox_messages where lead_id = tests.rid('g2')), 'blocked/auto_off', 'G11 an answer that waited does not go');
insert into workspace.customer_chat_settings (tenant_id, contact_id, assistant_off, updated_by) values (tests.tid('a'), tests.rid('g3_c'), true, tests.uid('a_owner'));   -- as if the sender held it at that moment
select app.outbox_claim_due_core(tests.tid('a'), 50, false);
select is((select status || '/' || reason from public.outbox_messages where lead_id = tests.rid('g3')), 'blocked/auto_off', 'G12 the sender looks again');
-- the away reply
select pg_temp.sc('a_owner', format($q$select public.auto_reply_set(%L, false)::text$q$, tests.tid('a')));
insert into workspace.away_reply (workspace_id, enabled, texts) values (tests.tid('a'), true, '{"en": "We will reply soon."}') on conflict (workspace_id) do update set enabled = true;
select pg_temp.mk('g4'), pg_temp.mk('g5');
create temp table q2 as select pg_temp.inbound('g4') as g4, pg_temp.inbound('g5') as g5;
select pg_temp.set('g4', 'off');
select is(pg_temp.pending((select g4 from q2), 'scheduler_away_reply_pending')::text || pg_temp.pending((select g5 from q2), 'scheduler_away_reply_pending')::text, 'falsetrue', 'G13 no away reply to them either');
select is(pg_temp.short(pg_temp.set('g4', 'usual')), 'usual/usual', 'setup: back to usual');
select ok(pg_temp.pending((select g4 from q2), 'scheduler_away_reply_pending'), 'G14 and it is again');

-- photos on request, and the message after a missed call
insert into public.catalogue_items (id, tenant_id, name, fabric, colours, price_paise, stock_status, created_by) values (tests.rid('it1'), tests.tid('a'), 'Green Kanchi', 'kanchi_pattu', array['green'], 1200000, 'in_stock', tests.uid('a_owner'));
insert into public.catalogue_photos (id, tenant_id, item_id, position, bucket, path, thumb_path, width, height, bytes, thumb_bytes, created_by)
select tests.rid('ph' || n), tests.tid('a'), tests.rid('it1'), n, app.catalogue_bucket(tests.tid('a')), tests.rid('it1')::text || '/' || tests.rid('ph' || n)::text || '.jpg', tests.rid('it1')::text || '/' || tests.rid('ph' || n)::text || '_t.jpg', 640, 640, 1000, 100, tests.uid('a_owner') from generate_series(1, 3) n;
select pg_temp.sc('a_owner', format($q$select public.auto_reply_set(%L, true)::text$q$, tests.tid('a')));
create function pg_temp.ask_photo(p_enq uuid) returns text language sql as $$
  select pg_temp.sc('outsider', format($q$select public.scheduler_send_on_request_submit(%L, 'photos', 'Here it is.', 'en', null, array[%L]::uuid[]) ->> 'outcome'$q$, p_enq, tests.rid('ph1'))) $$;
create function pg_temp.missed(p_contact text, p_call text) returns text language sql as $$
  select pg_temp.sc('outsider', format($q$select public.scheduler_missed_call(%L, 'fake', %L, %L, '2026-11-12T13:59:30+05:30', %L, 'Thank you for calling. We will get back to you shortly.', 'en') ->> 'outcome'$q$,
                    tests.tid('a'), p_call, (select '+0000' || lpad(right(regexp_replace(phone, '[^0-9]', '', 'g'), 10), 10, '0') from public.contacts where id = tests.rid(p_contact)), tests.rid(p_call))) $$;
select pg_temp.mk('g6'), pg_temp.mk('g7');
update public.contacts set phone = '+00 5550000006' where id = tests.rid('g6_c');
update public.contacts set phone = '+00 5550000007' where id = tests.rid('g7_c');
select tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, tests.rid(x || '_c'), jsonb_build_object('version', 1, 'phone', pg_temp.h(x || '2'))::text)) from unnest(array['g6', 'g7']) x;
create temp table q3 as select pg_temp.inbound('g6') as g6, pg_temp.inbound('g7') as g7;
select pg_temp.set('g6', 'off');
select is(pg_temp.ask_photo((select g6 from q3)), 'not_pending', 'G15 no photos on request to them');
select isnt(pg_temp.ask_photo((select g7 from q3)), 'not_pending', 'G16 the other one gets them');
select is(pg_temp.missed('g6_c', 'missed-0006'), 'needs_owner', 'G17 no message after a missed call: a person looks');
select is(pg_temp.missed('g7_c', 'missed-0007'), 'replied', 'G18 the other one gets it');

-- H. the photos of one chat
select pg_temp.mk('h1'), pg_temp.mk('h2'), pg_temp.sent('h1', 2), pg_temp.sent('h2', 1);
insert into public.outbox_message_media (tenant_id, message_id, photo_id, position)
select tests.tid('a'), m.id, tests.rid('ph' || n), n from public.outbox_messages m, generate_series(1, 3) n where m.lead_id in (tests.rid('h1'), tests.rid('h2'));
create function pg_temp.media(p_user text, p_lead text, p_after text default null, p_limit int default 30) returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.conversation_media(%L, %L, %L, %L)::text$q$, tests.tid('a'), tests.rid(p_lead), p_after, p_limit)) $$;
select is(jsonb_array_length(pg_temp.media('a_sales', 'h1')::jsonb), 6, 'H1 every photo of this chat, not of another');
select is(pg_temp.media('a_sales', 'h1')::jsonb -> 0 ->> 'name', 'Green Kanchi', 'H2 with the item''s name');
create temp table pages as select pg_temp.media('a_sales', 'h1', null, 4)::jsonb as p1;
select is((select count(distinct x ->> 'id')::int from (select jsonb_array_elements(p1) from pages union all select jsonb_array_elements(pg_temp.media('a_sales', 'h1', (select p1 -> 3 ->> 'id' from pages), 4)::jsonb)) t(x)), 6, 'H3 two pages: nothing twice, nothing missing, also inside one message');
select is(jsonb_array_length(pg_temp.media('a_sales', 'h1', (select p1 -> 3 ->> 'id' from pages), 4)::jsonb), 2, 'H4 the second page is the rest');
select is(pg_temp.media('a_sales', 'h2', (select p1 -> 3 ->> 'id' from pages)), 'ERR:22023', 'H5 a mark of another chat is refused');
select is(pg_temp.media('a_viewer', 'h1') || pg_temp.media('b_owner', 'h1') || pg_temp.media('a_owner', 'bl6'), 'ERR:42501ERR:42501ERR:23503', 'H6 not for a Viewer, another business, or another business''s chat');

-- I. the person's erasure
create function pg_temp.erase(p_contact text) returns text language plpgsql as $$
begin
  perform pg_temp.sc('a_owner', format('select public.request_erasure(%L, %L, ''contact'', %L)::text', tests.rid('r_' || p_contact), tests.tid('a'), tests.rid(p_contact)));
  return pg_temp.sc('a_owner', format('select public.execute_erasure(%L, false) ->> ''status''', tests.rid('r_' || p_contact)));
end $$;
select pg_temp.who('i1_c', 'Forget Fake', '+0091000008'), pg_temp.lead('i1', 'i1_c'), pg_temp.call('k8');
select pg_temp.match('k8', '+0091000008');
select pg_temp.set('i1', 'off');
select is((select count(*)::int from workspace.customer_chat_settings where contact_id = tests.rid('i1_c')), 1, 'setup: a row, and a call that is theirs');
select tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, tests.rid('i1_c'), jsonb_build_object('version', 1, 'phone', pg_temp.h('i1'))::text));
select is(pg_temp.erase('i1_c'), 'executed', 'I1 the erasure runs');
select is((select count(*)::int from workspace.customer_chat_settings where contact_id = tests.rid('i1_c')), 0, 'I2 an erased person has no settings');
select ok((select coalesce(summary, '') not like '%k8%' from public.phone_calls where id = tests.rid('k8')), 'I3 and the words of a call that was tied to them are erased with them');

select * from finish();
rollback;
