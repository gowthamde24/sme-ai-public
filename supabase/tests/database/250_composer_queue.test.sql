-- The Chats composer queue (migration 20261231985700; owner, 19 Nov 2026): what the owner types while a chat's 24-hour window is CLOSED waits for the customer's reply and is then released into the outbox
-- as an owner-typed reply, which goes AT ONCE (the night rule). The assistant does NOT also answer that reply.
--   A who may use it   B refusals (window open, no WhatsApp, no consent, hello not approved: nothing is queued)   C create, retry, one waiting per chat   D cancel
--   H the hello goes in English when none is approved in the customer's language, and every refusal says what is true (migration 20261231998802)
--   I the Owner's and an Admin's Send approves the hello (Sales' does not), and the page sees it before   J Marathi
--   E it runs out after 7 days   F the customer's reply releases it (at night too)   G the assistant does not answer a released reply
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
select pg_temp.sc('a_owner', format($q$select public.auto_reply_set(%L, true)::text$q$, tests.tid('a')));

-- the customers: each wrote once, long ago (the window is closed unless a test says otherwise)
select pg_temp.pin(timestamptz '2026-10-30 14:00:00+05:30');
select pg_temp.mk('cq1'); select pg_temp.mk('cq2'); select pg_temp.mk('cq3'); select pg_temp.mk('cq4'); select pg_temp.mk('cq5'); select pg_temp.mk('cq6', 'a', false); select pg_temp.mk('cqb', 'b');
select pg_temp.inbound('cq1', '2026-10-30 13:00:00+05:30', 'Hello');
select pg_temp.inbound('cq2', '2026-10-30 13:00:00+05:30', 'Hello');
select pg_temp.inbound('cq3', '2026-10-30 13:00:00+05:30', 'Hello');
select pg_temp.inbound('cq4', '2026-10-30 13:00:00+05:30', 'Hello');
select pg_temp.inbound('cq5', '2026-10-30 13:00:00+05:30', 'Hello');

-- A. who may use it
select pg_temp.pin(timestamptz '2026-11-01 14:00:00+05:30');
select is(pg_temp.q('cq1', 'We have it in stock.', 'cq_c0', 'a_viewer'), 'ERR:42501', 'A1 a viewer cannot queue a message');
select is(pg_temp.q('cq1', 'We have it in stock.', 'cq_c0', 'b_owner'), 'ERR:42501', 'A2 nor another business');
select is(pg_temp.sc('a_viewer', format($q$select public.queued_reply_attention(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'A3 a viewer does not read what needs the owner');
select is(pg_temp.sc('a_sales', format($q$select public.queued_reply_get(%L, %L)::text$q$, tests.tid('a'), tests.rid('cq1')))::jsonb, '{"queued": null}'::jsonb, 'A4 Sales reads the chat: nothing queued yet');
select is(pg_temp.q('cq1', '', 'cq_c0'), 'ERR:22023', 'A5 an empty message is refused');

-- B. refusals: nothing is queued
select is(pg_temp.q('cq1', 'We have it in stock.', 'cq_c1'), 'ERR:SM997', 'B1 the "continue chat" hello is not approved yet: refused at once');
select is((select count(*)::int from public.queued_replies where tenant_id = tests.tid('a')), 0, 'B2 ... and nothing was queued');
select pg_temp.mkt('cq_tpl', 'continue_chat', 'Hi {{1}}, you contacted {{2}} about {{3}}. Reply here if you would like to continue.');
select is(pg_temp.q('cq6', 'We have it in stock.', 'cq_c2'), 'ERR:SM992', 'B3 a customer who never wrote and never agreed to WhatsApp: refused');
select is(pg_temp.sc('b_owner', format($q$select public.queued_reply_create(%L, %L, 'We have it.', %L)::text$q$, tests.tid('b'), tests.rid('cqb'), tests.rid('cq_c3'))), 'ERR:SM994', 'B4 a business without a connected WhatsApp: refused');
select pg_temp.pin(timestamptz '2026-10-30 14:30:00+05:30');
select is(pg_temp.q('cq1', 'We have it in stock.', 'cq_c4'), 'ERR:SM990', 'B5 the customer wrote 30 minutes ago: the window is open, so the owner just sends it');
select pg_temp.pin(timestamptz '2026-11-01 14:00:00+05:30');
select is((select count(*)::int from public.queued_replies where tenant_id = tests.tid('a')), 0, 'B6 still nothing queued');

-- C. create, retry, one waiting per chat
select is(pg_temp.q('cq1', 'We have it in stock.', 'cq_c5')::jsonb ->> 'status', 'waiting_for_reply', 'C1 a message is queued: waiting for the reply');
select is((select continue_chat from public.queued_replies where client_id = tests.rid('cq_c5')), 'sent', 'C2 the hello went with it');
select is((select count(*)::int from public.outbox_messages where id = (select template_message_id from public.queued_replies where client_id = tests.rid('cq_c5'))), 1, 'C3 ... as a message in the outbox');
select is(pg_temp.q('cq1', 'We have it in stock.', 'cq_c5')::jsonb ->> 'id', (select id::text from public.queued_replies where client_id = tests.rid('cq_c5')), 'C4 the same client id is the same message');
select is((select count(*)::int from public.queued_replies where lead_id = tests.rid('cq1')), 1, 'C5 ... not a second row');
select is(pg_temp.q('cq1', 'Something else.', 'cq_c6'), 'ERR:SM995', 'C6 only ONE message can wait in a chat');
select is(pg_temp.sc('a_sales', format($q$select public.queued_reply_get(%L, %L)::text$q$, tests.tid('a'), tests.rid('cq1')))::jsonb -> 'queued' ->> 'text', 'We have it in stock.', 'C7 the chat shows the waiting message');
select is((select expires_at from public.queued_replies where client_id = tests.rid('cq_c5')), timestamptz '2026-11-08 14:00:00+05:30', 'C8 it runs out in 7 days');

-- D. cancel
select is(pg_temp.q('cq2', 'Ready on Friday.', 'cq_d1')::jsonb ->> 'status', 'waiting_for_reply', 'D1 another chat has one waiting');
select is(pg_temp.sc('a_owner', format($q$select public.queued_reply_cancel(%L, %L)::text$q$, tests.tid('a'), (select id from public.queued_replies where client_id = tests.rid('cq_d1'))))::jsonb ->> 'status', 'cancelled', 'D2 the owner cancels it');
select is(pg_temp.sc('a_owner', format($q$select public.queued_reply_cancel(%L, %L)::text$q$, tests.tid('a'), (select id from public.queued_replies where client_id = tests.rid('cq_d1')))), 'ERR:SM996', 'D3 cancelling twice: it is not waiting');
select is((select m.status || '/' || m.reason from public.outbox_messages m where m.id = (select template_message_id from public.queued_replies where client_id = tests.rid('cq_d1'))), 'blocked/owner_rejected', 'D4 its hello had not gone yet: it does not go either');
select is(pg_temp.see('cq2') -> 'last' ->> 'status', 'cancelled', 'D5 ... and the page can say so');
select is(pg_temp.q('cq2', 'Ready on Friday, sorry.', 'cq_d2')::jsonb ->> 'continue_chat', 'sent', 'D6 a NEW message may follow at once, with a hello of its own: the first one never went');
update public.queued_replies set created_at = created_at - interval '1 minute' where client_id = tests.rid('cq_d1');   -- one transaction = one time: without this chance decides which one is the latest
update public.outbox_messages set claimed_at = app.outbox_now() where id = (select template_message_id from public.queued_replies where client_id = tests.rid('cq_d2'));
select pg_temp.sc('a_owner', format($q$select public.queued_reply_cancel(%L, %L)::text$q$, tests.tid('a'), (select id from public.queued_replies where client_id = tests.rid('cq_d2'))));
select is((select m.status from public.outbox_messages m where m.id = (select template_message_id from public.queued_replies where client_id = tests.rid('cq_d2'))), 'queued', 'D7 a hello that is being sent is not touched by Cancel');
select is(pg_temp.see('cq2') -> 'last' ->> 'status', 'sending', 'D8 ... and the page says that it is going');
select is(pg_temp.q('cq2', 'Ready on Friday, really.', 'cq_d3')::jsonb ->> 'continue_chat', 'already', 'D9 ... so the next message needs no second one');
select pg_temp.sc('a_owner', format($q$select public.queued_reply_cancel(%L, %L)::text$q$, tests.tid('a'), (select id from public.queued_replies where client_id = tests.rid('cq_d3'))));

-- E. it runs out after 7 days
select is(pg_temp.q('cq4', 'Your order is ready.', 'cq_e1')::jsonb ->> 'status', 'waiting_for_reply', 'E1 a message waits in another chat');
select pg_temp.pin(timestamptz '2026-11-10 09:00:00+05:30');
select is(pg_temp.sc('a_owner', format($q$select public.queued_reply_get(%L, %L)::text$q$, tests.tid('a'), tests.rid('cq4')))::jsonb -> 'queued' ->> 'status', 'expired', 'E2 9 days later it shows as expired');
select is((select count(*)::int from jsonb_array_elements(pg_temp.sc('a_owner', format($q$select public.queued_reply_attention(%L)::text$q$, tests.tid('a')))::jsonb) x where x ->> 'status' = 'expired'), 2, 'E3 and "Needs you" lists it, and the other one that ran out (Call instead)');
select pg_temp.inbound('cq4', '2026-11-10 08:55:00+05:30', 'Hello?');
select is((select status || '/' || failure_code from public.queued_replies where client_id = tests.rid('cq_e1')), 'failed/expired', 'E4 a reply that comes too late releases nothing');
select is((select count(*)::int from public.outbox_messages where id = (select outbox_message_id from public.queued_replies where client_id = tests.rid('cq_e1'))), 0, 'E5 ... nothing went to the customer');

-- F. the customer's reply releases it, at night too
select pg_temp.pin(timestamptz '2026-11-14 14:00:00+05:30');
select is(pg_temp.q('cq3', 'The blue one is in stock.', 'cq_f1')::jsonb ->> 'status', 'waiting_for_reply', 'F1 a message waits in a third chat (the clock is Saturday 14:00)');
select pg_temp.pin(timestamptz '2026-11-14 23:00:00+05:30');
create temp table qf as select pg_temp.inbound('cq3', '2026-11-14 22:55:00+05:30', 'Yes please') as e;
select is((select status from public.queued_replies where client_id = tests.rid('cq_f1')), 'released', 'F2 the customer wrote back at night: the message is released');
select is((select m.category || '/' || m.source from public.outbox_messages m where m.id = (select outbox_message_id from public.queued_replies where client_id = tests.rid('cq_f1'))), 'reply_to_inbound/owner', 'F3 it is an owner-typed REPLY in the outbox');
select is((select m.scheduled_for from public.outbox_messages m where m.id = (select outbox_message_id from public.queued_replies where client_id = tests.rid('cq_f1'))), timestamptz '2026-11-14 23:00:00+05:30', 'F4 it goes AT ONCE (23:00), not at 09:00 (the night rule), although the workspace''s automatic sending is off: the owner typed it');
select is((select m.status || '/' || m.reason from public.outbox_messages m where m.id = (select outbox_message_id from public.queued_replies where client_id = tests.rid('cq_f1'))), 'queued/owner_approved', 'F4b it is queued as approved by the owner');
select is(pg_temp.sc('a_owner', format($q$select public.queued_reply_get(%L, %L)::text$q$, tests.tid('a'), tests.rid('cq3')))::jsonb -> 'queued' ->> 'status', 'sending', 'F5 the chat shows it as sending');
select is(pg_temp.q('cq3', 'And the red one too.', 'cq_f2'), 'ERR:SM990', 'F6 right after the reply the window is open again: the owner just sends it, nothing is queued');

-- G. the assistant does not also answer the released reply (the hello went before the reply: its row is put back in time so only the released message can hold the assistant back)
update public.outbox_messages set created_at = timestamptz '2026-11-14 14:00:00+05:30' where id = (select template_message_id from public.queued_replies where client_id = tests.rid('cq_f1'));
select is(pg_temp.has((select e from qf)), false, 'G1 the assistant does NOT answer the customer''s reply that released the owner''s message');
create temp table qg as select pg_temp.inbound('cq5', '2026-11-14 22:56:00+05:30', 'Is it still there?') as e;
select is(pg_temp.has((select e from qg)), true, 'G2 (control) a reply in a chat with nothing queued is answered by the assistant');

-- H. the hello's language and the true codes (998802)
create function pg_temp.lang(p_lead text, p_lang text) returns void language sql as $$
  insert into public.lead_profiles (tenant_id, lead_id, language) values (tests.tid('a'), tests.rid(p_lead), p_lang) on conflict (tenant_id, lead_id) do update set language = excluded.language
$$;
create function pg_temp.hello(p_client text) returns text language sql as $$
  select m.language || '/' || m.category || '/' || m.source || '/' || m.status || '/' || m.body from public.outbox_messages m where m.id = (select template_message_id from public.queued_replies where client_id = tests.rid(p_client))
$$;
create function pg_temp.pick(p_lead text, p_msg text, p_tpl text) returns text language sql as $$
  select pg_temp.sc('a_owner', format($q$select public.conversation_template_send(%L, %L, %L, %L)::text$q$, tests.rid(p_msg), tests.tid('a'), tests.rid(p_lead), tests.rid(p_tpl)))
$$;
select pg_temp.pin(timestamptz '2026-11-20 14:00:00+05:30');
select pg_temp.mk('cqh1'); select pg_temp.mk('cqh2'); select pg_temp.mk('cqh3'); select pg_temp.mk('cqh4'); select pg_temp.mk('cqh5', 'a', false); select pg_temp.mk('cqh6'); select pg_temp.mk('cqh7');
select pg_temp.lang(x, 'te') from unnest(array['cqh1', 'cqh2', 'cqh3', 'cqh4', 'cqh5', 'cqh6']) x;
select is(pg_temp.q('cqh1', 'The blue one is in stock.', 'cq_h1')::jsonb ->> 'status', 'waiting_for_reply', 'H1 a Telugu customer, and only the English hello is approved: the message waits');
select is(split_part(pg_temp.hello('cq_h1'), '/', 1) || '/' || split_part(pg_temp.hello('cq_h1'), '/', 2) || '/' || split_part(pg_temp.hello('cq_h1'), '/', 3), 'en/followup/owner', 'H2 ... and the English hello is in the outbox, by the same rules as before');
select is((select language from public.queued_replies where client_id = tests.rid('cq_h1')), 'te', 'H3 ... the typed message keeps the customer''s language');
select is((select app.wa_send_context(m, app.outbox_now()) -> 'template' ->> 'language' from public.outbox_messages m where m.id = (select template_message_id from public.queued_replies where client_id = tests.rid('cq_h1'))), 'en', 'H4 ... and the sender finds the approved English template for it');
select is(pg_temp.pick('cqh2', 'cq_hp1', 'cq_tpl'), 'ERR:23503', 'H5 a person who picks a template in the chat still gets only the customer''s own language');
select is(has_function_privilege('authenticated', 'app.conversation_template_send_in(uuid,uuid,uuid,uuid,text)', 'execute') or has_function_privilege('service_role', 'app.conversation_template_send_in(uuid,uuid,uuid,uuid,text)', 'execute')
       or has_function_privilege('authenticated', 'app.conversation_template_rows_in(uuid,uuid,text)', 'execute'), false, 'H6 ... and nobody can call the send that takes a language');
select is(pg_temp.q('cqh5', 'The blue one is in stock.', 'cq_h5'), 'ERR:SM992', 'H7 no WhatsApp consent: refused, in English too');
select pg_temp.sc('a_owner', format($q$select public.record_consent(%L, %L, 'whatsapp', 'withdrawn', 'customer_request', 'whatsapp', 'stop:cq')$q$, tests.tid('a'), tests.rid('cqh6_c')));
update public.contacts set whatsapp_consent = 'withdrawn' where id = tests.rid('cqh6_c') and whatsapp_consent <> 'withdrawn';
select is(pg_temp.q('cqh6', 'The blue one is in stock.', 'cq_h6'), 'ERR:SM991', 'H8 a customer who said STOP: refused, in English too');
update public.leads set archived_at = timestamptz '2026-11-20 13:00:00+05:30' where id = tests.rid('cqh2');
select is(pg_temp.q('cqh2', 'The blue one is in stock.', 'cq_h2'), 'ERR:22023', 'H9 an archived lead: it cannot go, and that is not "marketing blocked"');
select is((select count(*)::int from public.queued_replies where client_id in (tests.rid('cq_h2'), tests.rid('cq_h5'), tests.rid('cq_h6'))) + (select count(*)::int from public.outbox_messages where lead_id in (tests.rid('cqh2'), tests.rid('cqh5'), tests.rid('cqh6'))), 0, 'H10 ... and nothing was queued or sent for these three');
-- the customer's own language comes first when it is approved
insert into integrations.wa_templates (id, tenant_id, name, language, category, purpose, body, status, created_by)
  select tests.rid('cq_tpl_te'), t.tenant_id, t.name, 'te', t.category, t.purpose, 'Namaste {{1}}, {{2}}, {{3}}.', 'approved', t.created_by from integrations.wa_templates t where t.id = tests.rid('cq_tpl');
select is(pg_temp.q('cqh3', 'The blue one is in stock.', 'cq_h3')::jsonb ->> 'continue_chat', 'sent', 'H11 with a Telugu hello approved the message waits');
select is(split_part(pg_temp.hello('cq_h3'), '/', 1), 'te', 'H12 ... and the hello is the Telugu one');
-- marketing_blocked only when it is that
update integrations.wa_templates set category = 'marketing' where id = tests.rid('cq_tpl_te');
select is(pg_temp.q('cqh4', 'The blue one is in stock.', 'cq_h4'), 'ERR:SM998', 'H13 Meta treats the hello as marketing and the customer has not agreed to marketing: marketing_blocked');
select is((select count(*)::int from public.outbox_messages where lead_id = tests.rid('cqh4')), 0, 'H14 ... and nothing was sent');
select is(pg_temp.q('cqh7', 'The blue one is in stock.', 'cq_h7')::jsonb ->> 'status', 'waiting_for_reply', 'H15 (control) an English customer gets the English hello, as before');

-- I. the Owner's and an Admin's own Send is the approval of the hello, Sales' is not; the page sees the hello before it (998802). Automatic sending is off in this workspace.
create function pg_temp.hrow(p_client text) returns public.outbox_messages language sql as $$ select m.* from public.outbox_messages m where m.id = (select template_message_id from public.queued_replies where client_id = tests.rid(p_client)) $$;
select pg_temp.mk('cqi1'); select pg_temp.mk('cqi2'); select pg_temp.mk('cqi3'); select pg_temp.mk('cqi4'); select pg_temp.mk('cqi5');
select is(coalesce((select auto_send_enabled from public.outbox_settings where tenant_id = tests.tid('a')), false), false, 'I0 (the setup) automatic sending is off');
select is(pg_temp.see('cqi1', 'a_viewer'), to_jsonb('ERR:42501'::text), 'I1 a viewer does not read the hello');
select is(pg_temp.see('cqi1', 'b_owner'), to_jsonb('ERR:42501'::text), 'I2 nor another business');
select is(pg_temp.see('cqi1') -> 'next' ->> 'language', 'en', 'I3 the page sees the hello that would go');
select is(pg_temp.see('cqi1') -> 'last', 'null'::jsonb, 'I4 ... and that none went yet');
create temp table qi as select pg_temp.see('cqi1') -> 'next' ->> 'text' as shown;
select is(pg_temp.q('cqi1', 'The blue one is in stock.', 'cq_i1', 'a_admin')::jsonb ->> 'status', 'waiting_for_reply', 'I5 an Admin presses Send');
select is((pg_temp.hrow('cq_i1')).body, (select shown from qi), 'I6 what went is word for word what was shown');
select is((pg_temp.hrow('cq_i1')).status || '/' || (pg_temp.hrow('cq_i1')).reason, 'queued/owner_approved', 'I7 the press is the approval: the hello does not wait for a second one');
select is((pg_temp.hrow('cq_i1')).decided_by, tests.uid('a_admin'), 'I8 ... and the record says who pressed');
select is((pg_temp.hrow('cq_i1')).scheduled_for, timestamptz '2026-11-20 14:00:00+05:30', 'I9 by day it goes now');
select is(pg_temp.see('cqi1') -> 'last' ->> 'status', 'sending', 'I10 the page sees it going');
select is(pg_temp.see('cqi1') ->> 'why_not', 'already', 'I11 ... and that no second one goes today');
select pg_temp.pin(timestamptz '2026-11-20 23:00:00+05:30');
select is(pg_temp.q('cqi2', 'The blue one is in stock.', 'cq_i2')::jsonb ->> 'status', 'waiting_for_reply', 'I12 at 23:00 the message waits too');
select is((pg_temp.hrow('cq_i2')).scheduled_for > timestamptz '2026-11-21 06:00:00+05:30', true, 'I13 ... but the hello goes in the morning: the hours are as before');
select is(pg_temp.see('cqi2') -> 'last' ->> 'status', 'scheduled', 'I14 ... and the page can say so');
select pg_temp.pin(timestamptz '2026-11-20 14:00:00+05:30');
-- Sales: as in an open chat, their Send approves nothing while automatic sending is off
select pg_temp.mk('cqi6'); select pg_temp.mk('cqi7');
select is((pg_temp.see('cqi6', 'a_sales') -> 'next' ->> 'needs_approval')::boolean, true, 'I22 Sales sees before Send that the hello needs an OK');
select is((pg_temp.see('cqi6', 'a_admin') -> 'next' ->> 'needs_approval')::boolean, false, 'I23 ... an Admin sees that it does not');
select is(pg_temp.q('cqi6', 'The blue one is in stock.', 'cq_i6', 'a_sales')::jsonb ->> 'status', 'waiting_for_reply', 'I24 Sales can queue the message');
select is((pg_temp.hrow('cq_i6')).status || '/' || (pg_temp.hrow('cq_i6')).reason, 'needs_approval/auto_off', 'I25 ... and the hello waits for an OK');
select is(pg_temp.see('cqi6', 'a_sales') -> 'last' ->> 'status', 'needs_approval', 'I26 ... and the page can say so');
insert into public.outbox_settings (tenant_id, auto_send_enabled, per_customer_daily_limit, updated_by) values (tests.tid('a'), true, 3, tests.uid('a_owner')) on conflict (tenant_id) do update set auto_send_enabled = true;
select is((pg_temp.see('cqi7', 'a_sales') -> 'next' ->> 'needs_approval')::boolean, false, 'I27 with automatic sending on no OK is needed, for Sales neither');
select is(pg_temp.q('cqi7', 'The blue one is in stock.', 'cq_i7', 'a_sales')::jsonb ->> 'status', 'waiting_for_reply', 'I28 ... Sales queues');
select is((pg_temp.hrow('cq_i7')).status, 'queued', 'I29 ... and the hello goes');
update public.outbox_settings set auto_send_enabled = false where tenant_id = tests.tid('a');
-- a hello whose own words need a person's OK still waits for it
update integrations.wa_templates set body = 'Hi {{1}}, {{2}} has a discount on {{3}}. Reply here.' where id = tests.rid('cq_tpl');
select is((pg_temp.see('cqi3') -> 'next' ->> 'needs_approval')::boolean, true, 'I15 a hello that mentions money: the page says before Send that it needs an OK');
select is(pg_temp.q('cqi3', 'The blue one is in stock.', 'cq_i3')::jsonb ->> 'status', 'waiting_for_reply', 'I16 it can be queued');
select is((pg_temp.hrow('cq_i3')).status || '/' || (pg_temp.hrow('cq_i3')).reason, 'needs_approval/money', 'I17 ... and the hello waits for a person');
select is(pg_temp.see('cqi3') -> 'last' ->> 'status', 'needs_approval', 'I18 ... and the page can say so');
update integrations.wa_templates set body = 'Hi {{1}}, you contacted {{2}} about {{3}}. Reply here if you would like to continue.' where id = tests.rid('cq_tpl');
-- a template picked in the chat, and an automatic message, wait for their approval as before
select is(pg_temp.pick('cqi4', 'cq_ip1', 'cq_tpl') not like 'ERR:%', true, 'I19 a person picks the template in the chat');
select is((select status || '/' || reason from public.outbox_messages where id = tests.rid('cq_ip1')), 'needs_approval/auto_off', 'I20 ... it waits for an approval, as before');
select app.outbox_submit_core(tests.uid('a_owner'), tests.rid('cq_ip2'), tests.tid('a'), tests.rid('cqi4'), 'whatsapp', 'Hello from the shop.', 'en', 'followup', 'system');
select is((select status || '/' || reason from public.outbox_messages where id = tests.rid('cq_ip2')), 'needs_approval/auto_off', 'I21 ... and an automatic message too');

-- J. Marathi, which the outbox can send since 20261231190000: with only the English hello approved the message waits and goes when the customer answers
select pg_temp.lang('cqi5', 'mr');
select is(pg_temp.see('cqi5') -> 'next' ->> 'language', 'en', 'J1 a Marathi customer gets the English hello');
select is(pg_temp.q('cqi5', 'The blue one is in stock.', 'cq_j1')::jsonb ->> 'status', 'waiting_for_reply', 'J2 the message waits');
select pg_temp.pin(timestamptz '2026-11-20 15:00:00+05:30');
select pg_temp.inbound('cqi5', '2026-11-20 14:59:00+05:30', 'Yes please');
select is((select status from public.queued_replies where client_id = tests.rid('cq_j1')), 'released', 'J3 the customer answers: it is released, not failed');
select is((select m.status || '/' || m.language from public.outbox_messages m where m.id = (select outbox_message_id from public.queued_replies where client_id = tests.rid('cq_j1'))), 'queued/mr', 'J4 ... and goes, as Marathi');
select is((pg_temp.hrow('cq_j1')).status || '/' || (pg_temp.hrow('cq_j1')).reason, 'blocked/owner_rejected', 'J5 the hello had not gone when the customer wrote first: it does not go any more');
select is((pg_temp.hrow('cq_j1')).decided_by, null::uuid, 'J6 ... and no person is named for it');

-- K. what was seen is what is approved, by a person whose second factor is passed (review of cbaff558)
select pg_temp.pin(timestamptz '2026-11-20 14:00:00+05:30');
select pg_temp.mk('cqk1'); select pg_temp.mk('cqk2'); select pg_temp.mk('cqk3'); select pg_temp.mk('cqk4'); select pg_temp.mk('cqk5'); select pg_temp.mk('cqk6'); select pg_temp.mk('cqk7', 'a', false); select pg_temp.mk('cqk8'); select pg_temp.mk('cqk9');
create function pg_temp.st(p_client text) returns text language sql as $$ select (pg_temp.hrow(p_client)).status || '/' || (pg_temp.hrow(p_client)).reason $$;
select is(pg_temp.q('cqk1', 'It is in stock.', 'cq_k1', 'a_owner', '-')::jsonb ->> 'status', 'waiting_for_reply', 'K1 an older page sends no hello back: the message waits');
select is(pg_temp.st('cq_k1'), 'needs_approval/auto_off', 'K2 ... and its hello waits for an OK, as before');
select is(pg_temp.q('cqk2', 'It is in stock.', 'cq_k2', 'a_owner', 'Hi there, another text.')::jsonb ->> 'status', 'waiting_for_reply', 'K3 a page left open shows other words');
select is(pg_temp.st('cq_k2'), 'needs_approval/auto_off', 'K4 ... the hello waits for an OK');
create temp table qk as select pg_temp.see('cqk3') -> 'next' ->> 'text' as shown;
insert into public.lead_profiles (tenant_id, lead_id, language, need) values (tests.tid('a'), tests.rid('cqk3'), 'en', 'Kanjivaram sarees') on conflict (tenant_id, lead_id) do update set need = excluded.need;
select isnt(pg_temp.see('cqk3') -> 'next' ->> 'text', (select shown from qk), 'K5 (the setup) what they asked about changed after the page was opened');
select pg_temp.q('cqk3', 'It is in stock.', 'cq_k3', 'a_owner', (select shown from qk));
select is(pg_temp.st('cq_k3'), 'needs_approval/auto_off', 'K6 ... so the press did not approve the new words');
insert into auth.mfa_factors (id, user_id, factor_type, status, created_at, updated_at) values (gen_random_uuid(), tests.uid('a_owner'), 'totp', 'verified', now(), now());
select is((pg_temp.sc('a_owner', format($q$select public.queued_reply_hello(%L, %L)::text$q$, tests.tid('a'), tests.rid('cqk4')), 'aal1')::jsonb -> 'next' ->> 'needs_approval')::boolean, true, 'K7 an Owner who uses a second factor and has not passed it: the page says before Send that the hello needs an OK');
select is((pg_temp.see('cqk4') -> 'next' ->> 'needs_approval')::boolean, false, 'K8 ... passed: it does not');
select is(pg_temp.q('cqk4', 'It is in stock.', 'cq_k4', 'a_owner', null, 'aal1')::jsonb ->> 'status', 'waiting_for_reply', 'K9 ... not passed: the message can wait');
select is(pg_temp.st('cq_k4'), 'needs_approval/auto_off', 'K10 ... but nothing was approved');
select is(pg_temp.q('cqk5', 'It is in stock.', 'cq_k5')::jsonb ->> 'status', 'waiting_for_reply', 'K11 (control) with the second factor passed');
select is(pg_temp.st('cq_k5'), 'queued/owner_approved', 'K12 ... the press approves');
delete from auth.mfa_factors where user_id = tests.uid('a_owner');
select tests.as_no_factor(true);   -- (without it the test helper gives everybody at aal1 an authenticator)
select is((pg_temp.sc('a_owner', format($q$select public.queued_reply_hello(%L, %L)::text$q$, tests.tid('a'), tests.rid('cqk6')), 'aal1')::jsonb -> 'next' ->> 'needs_approval')::boolean, false, 'K12a an Owner without an authenticator: the page does not say that the hello needs an OK');
select pg_temp.q('cqk6', 'It is in stock.', 'cq_k6', 'a_owner', null, 'aal1');
select is((select count(*)::int from auth.mfa_factors where user_id = tests.uid('a_owner')), 0, 'K12b (the setup) they really have none');
select tests.as_no_factor(false);
select is(pg_temp.st('cq_k6'), 'queued/owner_approved', 'K13 a person who uses no second factor is not asked for one');
select pg_temp.q('cqk8', 'It is in stock.', 'cq_k8', 'a_sales');
select pg_temp.q('cqk9', 'It is in stock.', 'cq_k9');
update public.queued_replies set press_approves = null where client_id = tests.rid('cq_k9');   -- as queued before the migration
select pg_temp.pin(timestamptz '2026-11-20 15:00:00+05:30');
select pg_temp.inbound(x, '2026-11-20 14:59:00+05:30', 'Yes please') from unnest(array['cqk4', 'cqk5', 'cqk8', 'cqk9']) x;
create function pg_temp.rel(p_client text) returns text language sql as $$ select m.status || '/' || m.reason from public.outbox_messages m where m.id = (select outbox_message_id from public.queued_replies where client_id = tests.rid(p_client)) $$;
select is(pg_temp.rel('cq_k4'), 'needs_approval/auto_off', 'K14 the customer replies: words sent without the second factor wait for an OK');
select is(pg_temp.rel('cq_k5'), 'queued/owner_approved', 'K15 ... with it they go');
select is(pg_temp.rel('cq_k8'), 'queued/owner_approved', 'K16 ... those of Sales go, as before');
select is(pg_temp.rel('cq_k9'), 'queued/owner_approved', 'K17 ... and those queued before this migration too');
select is(pg_temp.st('cq_k4'), 'blocked/owner_rejected', 'K18 a hello that waited for an OK is stopped too when the customer writes first');
select pg_temp.pin(timestamptz '2026-11-20 14:00:00+05:30');
-- the preview knows the outbox's own rules
select is(pg_temp.see('cqk7') ->> 'why_not', 'consent', 'K19 no WhatsApp consent: no hello is promised');
select is(pg_temp.see('cqh6') ->> 'why_not', 'stopped', 'K20 STOP: neither');
select is(pg_temp.see('cqh2') ->> 'why_not', 'unavailable', 'K21 an archived lead: neither');
select pg_temp.mk('cqk10');
insert into public.outbox_settings (tenant_id, auto_send_enabled, per_customer_daily_limit, updated_by) values (tests.tid('a'), false, 1, tests.uid('a_owner')) on conflict (tenant_id) do update set per_customer_daily_limit = 1;
select is(pg_temp.see('cqk10') -> 'next' is not null and pg_temp.see('cqk10') ->> 'why_not' is null, true, 'K22 (control) under the daily limit the hello is shown');
select is(pg_temp.see('cqk6') ->> 'why_not', 'daily_limit', 'K23 at the daily limit: neither');
select is(pg_temp.q('cqk6', 'Another one.', 'cq_k10') like 'ERR:SM99%', true, 'K24 ... and Send refuses, as the page said');
select is(has_function_privilege('anon', 'public.queued_reply_create(uuid,uuid,text,uuid,text,text)', 'execute') or has_function_privilege('service_role', 'public.queued_reply_create(uuid,uuid,text,uuid,text,text)', 'execute')
          or not has_function_privilege('authenticated', 'public.queued_reply_create(uuid,uuid,text,uuid,text,text)', 'execute') or to_regprocedure('public.queued_reply_create(uuid,uuid,text,uuid,text)') is not null, false, 'K25 one function, only for signed-in people');

select * from finish();
rollback;
