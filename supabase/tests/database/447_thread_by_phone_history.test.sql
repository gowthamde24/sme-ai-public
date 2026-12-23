-- Who wrote each chat message, and the shop phone's messages in the customer's history (migration 20261231998710).
begin;
select no_plan();
select tests.seed_two_tenants();
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid('channel'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'channel@staff.test', now(), jsonb_build_object('display_name', 'channel'), now(), now();
select app.operator_register_channel_agent('channel@staff.test');

create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.hmac(p_to text) returns text language sql immutable as $$ select encode(sha256(convert_to(p_to, 'UTF8')), 'hex') $$;

insert into integrations.whatsapp_accounts (tenant_id, waba_id, phone_number_id, coexistence, token_ref, status, created_by)
values (tests.tid('a'), '100000000000009', '200000000000001', true, 'default', 'active', tests.uid('a_owner'));

-- a customer writes in, the shop answers from its phone
select is(pg_temp.q('channel', $q$select public.wa_ingest_inbound('200000000000001', 'wamid.in1', '0099887766', 'Test', 'text', 'Are you open?', now() - interval '10 minutes', '$q$ || pg_temp.hmac('0099887766') || $q$', 1, false) ->> 'outcome'$q$), 'stored', 'setup: the customer wrote');
create temp table lead as select e.lead_id, l.contact_id from public.enquiries e join public.leads l on l.id = e.lead_id where e.tenant_id = tests.tid('a') and e.channel = 'whatsapp' order by e.received_at desc limit 1;
select is(pg_temp.q('channel', format($q$select public.wa_ingest_phone_message('200000000000001', 'wamid.e1', '0099887766', 'text', 'Yes, until 8', now() - interval '9 minutes', %L) ->> 'outcome'$q$, pg_temp.hmac('0099887766'))), 'stored', 'setup: the shop answered from the phone');

-- four outbox messages: typed by the Owner, written by the assistant and only approved, written by the assistant and edited by an Admin, written by the system
insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, channel, body, language, category, status, reason, request_sha256, created_by, source, edited_by, edited_at, created_at)
select v.id, tests.tid('a'), l.lead_id, l.contact_id, 'whatsapp', v.body, 'en', 'info', 'queued', 'owner_approved', repeat(v.h, 64), v.created_by, v.source, v.edited_by, case when v.edited_by is not null then now() end, now() - v.ago
  from lead l, (values
    (tests.rid('m_owner'),  'Typed by the owner',      tests.uid('a_owner'), 'owner',     null::uuid,           '1', interval '8 minutes'),
    (tests.rid('m_asst'),   'Written by the assistant', tests.uid('a_owner'), 'assistant', null::uuid,           '2', interval '7 minutes'),
    (tests.rid('m_edited'), 'Edited by the admin',      tests.uid('a_owner'), 'assistant', tests.uid('a_admin'), '3', interval '6 minutes'),
    (tests.rid('m_system'), 'Visit reminder',           tests.uid('a_owner'), 'system',    null::uuid,           '4', interval '5 minutes')) v(id, body, created_by, source, edited_by, h, ago);

create function pg_temp.by_of(p_user text, p_id text) returns text language sql as $$
  select pg_temp.q(p_user, format($q$select x ->> 'by' || '/' || coalesce(x ->> 'by_you', '-') from jsonb_array_elements(public.conversation_thread(%L, %L) -> 'items') x where x ->> 'id' = %L$q$,
                                 tests.tid('a'), (select lead_id from lead), p_id))
$$;

-- A. the thread says who wrote each message
select is(pg_temp.by_of('a_owner', tests.rid('m_owner')::text), 'owner/true', 'A1 typed by a person: owner, and the Owner sees it as their own');
select is(pg_temp.by_of('a_sales', tests.rid('m_owner')::text), 'owner/false', 'A2 another member sees owner, not by them');
select is(pg_temp.by_of('a_owner', tests.rid('m_asst')::text), 'assistant/false', 'A3 written by the assistant and only approved: stays assistant');
select is(pg_temp.by_of('a_admin', tests.rid('m_edited')::text), 'owner/true', 'A4 an assistant draft a person edited: owner, by the editor');
select is(pg_temp.by_of('a_owner', tests.rid('m_edited')::text), 'owner/false', 'A5 and not by the Owner who did not edit it');
select is(pg_temp.by_of('a_owner', tests.rid('m_system')::text), 'system/false', 'A6 the system''s message: system');
select is(pg_temp.q('a_owner', format($q$select x ->> 'by' || '/' || (x ->> 'by_you') from jsonb_array_elements(public.conversation_thread(%L, %L) -> 'items') x where x ->> 'source' = 'phone'$q$, tests.tid('a'), (select lead_id from lead))),
          'phone/false', 'A7 typed in the phone app: phone');
select is(pg_temp.q('a_owner', format($q$select x ->> 'by' from jsonb_array_elements(public.conversation_thread(%L, %L) -> 'items') x where x ->> 'direction' = 'in'$q$, tests.tid('a'), (select lead_id from lead))),
          'customer', 'A8 what the customer wrote: customer');
select is(pg_temp.q('a_owner', format($q$select count(*) from jsonb_array_elements(public.conversation_thread(%L, %L) -> 'items') x where not (x ? 'by') or x ->> 'by' not in ('customer', 'assistant', 'owner', 'phone', 'system')$q$, tests.tid('a'), (select lead_id from lead))),
          '0', 'A9 every item has one of the five words');

-- A10. the chat list's last_by: the newest outgoing message (the system's reminder, 5 minutes ago) is not sent yet
select is(pg_temp.q('a_owner', format($q$select coalesce(x ->> 'last_by', 'none') from jsonb_array_elements(public.conversation_list(%L)) x where x ->> 'lead_id' = %L$q$, tests.tid('a'), (select lead_id from lead))), 'none', 'A10 the newest outgoing message is still queued: no last_by yet (998725: sent messages only)');

-- B. the history shows the phone's message, once, and no raw "whatsapp out" for a message sent from Stack19
insert into public.lead_touches (id, tenant_id, lead_id, contact_id, direction, channel, occurred_at)
select md5('outbox-touch:' || tests.rid('m_owner')::text)::uuid, tests.tid('a'), l.lead_id, l.contact_id, 'out', 'whatsapp', now() - interval '8 minutes' from lead l;
insert into public.lead_touches (id, tenant_id, lead_id, contact_id, direction, channel, occurred_at)
select tests.rid('manual_touch'), tests.tid('a'), l.lead_id, l.contact_id, 'out', 'phone', now() - interval '4 minutes' from lead l;

create function pg_temp.tl(p_user text, p_sql_where text) returns text language sql as $$
  select pg_temp.q(p_user, format($q$select coalesce(string_agg(x ->> 'text', ' | ' order by x ->> 'at'), '') from jsonb_array_elements(public.customer_timeline(%L, %L)) x where %s$q$, tests.tid('a'), (select lead_id from lead), p_sql_where))
$$;
select is(pg_temp.tl('a_sales', $w$x -> 'target' ->> 'type' = 'phone_message'$w$), 'Yes, until 8', 'B1 the history shows what the shop typed on the phone');
select is(pg_temp.tl('a_sales', $w$x -> 'target' ->> 'type' = 'phone_message' and x ->> 'kind' = 'message_out' and x -> 'detail' ->> 'by' = 'phone'$w$), 'Yes, until 8', 'B2 as a message out, by the phone');
select is(pg_temp.tl('a_owner', $w$x ->> 'kind' = 'follow_up'$w$), 'Phone follow-up sent', 'B3 the touch that only mirrors a sent message is gone; a touch recorded by hand reads in plain words');
select is(pg_temp.tl('a_owner', $w$x ->> 'text' ~* 'whatsapp out'$w$), '', 'B4 no raw "whatsapp out" line');
select is(pg_temp.tl('a_owner', $w$x -> 'target' ->> 'id' = '$w$ || tests.rid('m_edited') || $w$' and x -> 'detail' ->> 'by' = 'owner'$w$), 'Edited by the admin', 'B5 an outbox line carries by too');
select is(pg_temp.tl('a_owner', $w$x -> 'target' ->> 'id' = '$w$ || tests.rid('m_asst') || $w$' and x -> 'detail' ->> 'by' = 'assistant'$w$), 'Written by the assistant', 'B6 the assistant''s line says assistant');

-- C. who may read the phone's messages
select is(pg_temp.q('b_owner', format($q$select count(*) from app.timeline_phone_messages(%L, %L)$q$, tests.tid('a'), (select lead_id from lead))), '0', 'C1 another workspace reads none');
select is(pg_temp.q('a_viewer', format($q$select count(*) from app.timeline_phone_messages(%L, %L)$q$, tests.tid('a'), (select lead_id from lead))), '0', 'C2 a Viewer reads none (as in the chat)');
select is((select count(*) from app.timeline_phone_messages(tests.tid('a'), (select lead_id from lead))), 0::bigint, 'C3 nobody signed in reads none');
select ok(not has_function_privilege('anon', 'app.timeline_phone_messages(uuid,uuid)', 'execute'), 'C4 not for anon');
select ok((select prosecdef and proconfig @> array['search_path=""'] from pg_proc where oid = 'app.timeline_phone_messages(uuid,uuid)'::regprocedure), 'C5 security definer with an empty search path');

-- D. an erased contact takes the phone's messages with it, so the history and the chat have nothing left (trigger contacts_wa_phone_forget, migration 20261231998030)
insert into public.erasure_requests (id, tenant_id, scope, status, requested_by, execute_after) values (tests.rid('by_erase'), tests.tid('a'), 'tenant', 'executing', tests.uid('a_owner'), now());
select set_config('app.erasure_request', tests.rid('by_erase')::text, true);
update public.contacts set erased_at = now() where tenant_id = tests.tid('a') and id = (select contact_id from lead);
select set_config('app.erasure_request', '', true);
select is((select count(*)::int from integrations.wa_phone_messages p where p.tenant_id = tests.tid('a')), 0, 'D1 the phone''s messages go with the contact');
select is(pg_temp.tl('a_owner', $w$x -> 'target' ->> 'type' = 'phone_message'$w$), '', 'D2 and the history shows none');

select * from finish();
rollback;
