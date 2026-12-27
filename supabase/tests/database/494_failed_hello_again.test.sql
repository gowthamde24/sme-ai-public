-- The chat queue after a hello that did not reach the customer (migration 20261231998843): a person's press sends a new one, also for a message that waits already; never two at once, and three lost ones a day are enough.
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
select pg_temp.mkt('fh_tpl', 'continue_chat', 'Hi {{1}}, you contacted {{2}} about {{3}}. Reply here if you would like to continue.');
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid('channel'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'channel@staff.test', now(), jsonb_build_object('display_name', 'channel'), now(), now();
select app.operator_register_channel_agent('channel@staff.test');

create function pg_temp.hid(p_client text) returns uuid language sql as $$ select template_message_id from public.queued_replies where client_id = tests.rid(p_client) $$;
-- the worker hands it to WhatsApp, and WhatsApp says what became of it, through its own door
create function pg_temp.went(p_msg uuid) returns void language sql as $$
  update public.outbox_messages set status = 'sent', sent_at = app.outbox_now(), scheduled_for = null, adapter = 'whatsapp', adapter_message_id = 'wamid.' || id, attempts = 1 where id = p_msg and status = 'queued' $$;
create function pg_temp.meta(p_msg uuid, p_status text, p_code integer default null) returns text language plpgsql as $$
begin
  perform pg_temp.went(p_msg);
  return pg_temp.sc('channel', format($q$select public.wa_ingest_status('100000000000001', %L, %L, %L, %L, null) ->> 'outcome'$q$, 'wamid.' || p_msg, p_status, app.outbox_now(), p_code));
end $$;
create function pg_temp.more(p_lead text) returns jsonb language sql as $$ select pg_temp.sc('a_owner', format($q$select public.queued_reply_hello(%L, %L, true)::text$q$, tests.tid('a'), tests.rid(p_lead)))::jsonb $$;
create function pg_temp.see(p_lead uuid, p_user text) returns jsonb language sql as $$ select pg_temp.sc(p_user, format($q$select public.queued_reply_hello(%L, %L)::text$q$, tests.tid('a'), p_lead))::jsonb $$;
create function pg_temp.again(p_client text, p_user text default 'a_owner', p_seen text default null) returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.queued_reply_hello_again(%L, %L, %L)::text$q$, tests.tid('a'), (select id from public.queued_replies where client_id = tests.rid(p_client)),
    coalesce(p_seen, (select pg_temp.see(q.lead_id, 'a_owner') -> 'next' ->> 'text' from public.queued_replies q where q.client_id = tests.rid(p_client))))) $$;
create function pg_temp.hellos(p_lead text) returns integer language sql as $$ select count(*)::int from public.outbox_messages where lead_id = tests.rid(p_lead) and wa_template_id is not null $$;
create function pg_temp.cancel(p_client text) returns void language sql as $$ select pg_temp.sc('a_owner', format($q$select public.queued_reply_cancel(%L, %L)::text$q$, tests.tid('a'), (select id from public.queued_replies where client_id = tests.rid(p_client)))) $$;

select pg_temp.pin(timestamptz '2026-10-30 14:00:00+05:30');
select pg_temp.mk(x) from unnest(array['f1', 'f2', 'f3', 'f4', 'f5', 'f6', 'f7']) x;
select pg_temp.inbound(x, '2026-10-30 13:00:00+05:30', 'Hello') from unnest(array['f1', 'f2', 'f3', 'f4', 'f5', 'f6', 'f7']) x;
select pg_temp.pin(timestamptz '2026-11-02 11:00:00+05:30');

-- A. the fault that was seen: the hello failed (131042), the person cancels and writes again
select is(pg_temp.q('f1', 'The blue one is in stock.', 'f1_1')::jsonb ->> 'continue_chat', 'sent', 'A1 the first message sends a hello');
select pg_temp.went(pg_temp.hid('f1_1'));
select is(pg_temp.see('f1') ->> 'why_not', 'already', 'A2 accepted, no final answer yet: it counts');
select is(pg_temp.meta(pg_temp.hid('f1_1'), 'failed', 131042), 'recorded', 'A3 WhatsApp refuses it: no payment method');
select isnt(app.wa_start_refused(tests.tid('a')), null, 'A4 (the business cannot start conversations now)');
select is((pg_temp.see('f1') ->> 'why_not') || '', null, 'A5 it reached nobody: a new one may go, also then');
select is(pg_temp.see('f1') -> 'last' ->> 'status', 'failed', 'A6 and the page is told that the last one failed');
select is((select string_agg(k, ',' order by k) from jsonb_object_keys(pg_temp.see('f1') -> 'last') k), 'status,text', 'A7 an older API gets the fields it knows');
select is(pg_temp.more('f1') -> 'last' ->> 'reason', 'payment_needed', 'A8 a newer one the reason too');
select is(pg_temp.more('f1') -> 'last' ->> 'tries_used', 'false', 'A8b and that another try may go');
select pg_temp.cancel('f1_1');
select pg_temp.pin(timestamptz '2026-11-02 11:05:00+05:30');
select is(pg_temp.q('f1', 'The blue one is in stock.', 'f1_2')::jsonb ->> 'continue_chat', 'sent', 'A9 the next message sends a new hello');
select is((select status || '/' || reason from public.outbox_messages where id = pg_temp.hid('f1_2')), 'queued/owner_approved', 'A10 on its way, approved by the press');
select is(app.wa_start_refused(tests.tid('a')), null, 'A11 a person''s own try ends the refusal');
select is(pg_temp.see('f1') -> 'last' ->> 'status', 'sending', 'A12 the page sees the new one');

-- B. "Try again" for a message that waits
select pg_temp.q('f2', 'Your order is ready.', 'f2_1');
select is(pg_temp.again('f2_1')::jsonb ->> 'status', 'waiting_for_reply', 'B1 its hello is still on its way: the answer is the message as it is');
select is(pg_temp.hellos('f2'), 1, 'B2 ... and nothing more goes');
create temp table b as select pg_temp.hid('f2_1') as first, (select expires_at from public.queued_replies where client_id = tests.rid('f2_1')) as until;
select pg_temp.meta((select first from b), 'failed', 131042);
select is(pg_temp.again('f2_1', 'a_viewer'), 'ERR:42501', 'B3 a viewer cannot');
select is(pg_temp.again('f2_1', 'b_owner'), 'ERR:42501', 'B4 nor another business');
select pg_temp.pin(timestamptz '2026-11-02 11:10:00+05:30');
select is(pg_temp.again('f2_1')::jsonb ->> 'text', 'Your order is ready.', 'B5 the Owner presses "Try again": the words stay');
select is(pg_temp.hellos('f2'), 2, 'B6 a new hello');
select is((select status || '/' || reason from public.outbox_messages where id = pg_temp.hid('f2_1')), 'queued/owner_approved', 'B7 on its way');
select is((select (earlier_hello_ids = array[(select first from b)])::text || '/' || (expires_at = (select until from b))::text from public.queued_replies where client_id = tests.rid('f2_1')), 'true/true', 'B8 the lost one is kept on record, and the message runs out when it would have');
select pg_temp.again('f2_1');
select is(pg_temp.hellos('f2'), 2, 'B9 a second press sends nothing');
select is(pg_temp.see('f2') -> 'last' ->> 'status', 'sending', 'B10 the page sees the new one, not the lost one');
select pg_temp.meta(pg_temp.hid('f2_1'), 'delivered');
select is(pg_temp.see('f2') ->> 'why_not', 'already', 'B11 delivered: no other one today');
select pg_temp.meta(pg_temp.hid('f2_1'), 'failed', 130429);
select is(pg_temp.see('f2') ->> 'why_not', 'already', 'B12 also when a failure is reported as well');

-- C. three lost ones are enough, and they do not hold back the message itself
select pg_temp.q('f3', 'Yes, we open at ten.', 'f3_1'); select pg_temp.meta(pg_temp.hid('f3_1'), 'failed', 131026);
select pg_temp.pin(timestamptz '2026-11-02 11:20:00+05:30');
select pg_temp.again('f3_1'); select pg_temp.meta(pg_temp.hid('f3_1'), 'failed', 131026);
select pg_temp.pin(timestamptz '2026-11-02 11:30:00+05:30');
select pg_temp.again('f3_1'); select pg_temp.meta(pg_temp.hid('f3_1'), 'failed', 131026);
select is(pg_temp.hellos('f3'), 3, 'C1 three were tried');
select is(pg_temp.again('f3_1'), 'ERR:SM993', 'C2 a fourth is refused');
select is(pg_temp.more('f3') -> 'last' ->> 'tries_used', 'true', 'C3 and the page is told why');
select is(pg_temp.see('f3') ->> 'why_not', 'daily_limit', 'C4 with a word that every page knows');
select pg_temp.pin(timestamptz '2026-11-02 11:40:00+05:30');
select pg_temp.inbound('f3', '2026-11-02 11:40:00+05:30', 'Hello, are you open?');
select is((select status from public.queued_replies where client_id = tests.rid('f3_1')) || '/' || (select m.status from public.outbox_messages m join public.queued_replies q on q.outbox_message_id = m.id where q.client_id = tests.rid('f3_1')), 'released/queued', 'C5 the customer writes by themselves: the message goes, the lost hellos do not count for the day');
select is(pg_temp.more('f3') -> 'last', 'null'::jsonb, 'C6 and the lost hello is no news any more');
select pg_temp.pin(timestamptz '2026-11-02 11:45:00+05:30');
select is(pg_temp.again('f3_1'), 'ERR:SM996', 'C7 a message that went cannot get a hello');

-- D. it may have gone: never twice
select pg_temp.q('f4', 'It costs less now.', 'f4_1');
update public.outbox_messages set status = 'failed', failure_code = 'timeout', scheduled_for = null, adapter = 'whatsapp', attempts = 1 where id = pg_temp.hid('f4_1');
select is(pg_temp.see('f4') ->> 'why_not', 'already', 'D1 a time-out at sending: nobody knows, it counts');
select is((pg_temp.more('f4') -> 'last' ->> 'status') || '/' || (pg_temp.more('f4') -> 'last' ->> 'reason'), 'failed/timeout', 'D2 the page can say so');
select pg_temp.again('f4_1');
select is(pg_temp.hellos('f4'), 1, 'D3 and "Try again" sends nothing');
select pg_temp.q('f5', 'It is ready.', 'f5_1');
update public.outbox_messages set status = 'failed', failure_code = 'rejected', scheduled_for = null, adapter = 'whatsapp', attempts = 1 where id = pg_temp.hid('f5_1');
select is(pg_temp.see('f5') ->> 'why_not', null, 'D4 refused at sending: it did not go, a new one may');

-- E. a message that waits longer than a day: its new hello counts for the next 24 hours
select pg_temp.q('f6', 'See you soon.', 'f6_1'); select pg_temp.meta(pg_temp.hid('f6_1'), 'failed', 131042);
select pg_temp.pin(timestamptz '2026-11-04 11:00:00+05:30');
select pg_temp.again('f6_1');
select is(pg_temp.hellos('f6'), 2, 'E1 two days later a new one goes');
select pg_temp.went(pg_temp.hid('f6_1'));
select pg_temp.again('f6_1');
select is(pg_temp.hellos('f6'), 2, 'E2 and only one');
-- Sales' press approves nothing, as at Send
select pg_temp.q('f7', 'We have it.', 'f7_1'); select pg_temp.meta(pg_temp.hid('f7_1'), 'failed', 131042);
select pg_temp.pin(timestamptz '2026-11-04 11:10:00+05:30');
select pg_temp.again('f7_1', 'a_sales');
select is((select status || '/' || reason from public.outbox_messages where id = pg_temp.hid('f7_1')), 'needs_approval/auto_off', 'E3 the press of Sales: the hello waits for an OK');
select is((select count(*)::int from unnest(array['app.queued_hellos(uuid, uuid)', 'app.queued_hello_send(uuid, uuid, jsonb, text)', 'app.queued_hello(uuid, uuid)']) f, unnest(array['anon', 'authenticated', 'service_role']) r where has_function_privilege(r, f, 'execute')), 0, 'E4 the rules are the database''s own');
select * from finish();
rollback;
