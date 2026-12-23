-- Migration 20261231998799: a customer hears only what the shop saved. No saved opening hours: no visit time is offered on a call or on WhatsApp; a sold property has no price and is named as sold.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select app.operator_register_scheduler('outsider@test.local');

create function pg_temp.w(p_sql text, p_user text default 'outsider') returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.slots(p_tenant text) returns integer language sql as $$
  select jsonb_array_length(pg_temp.w(format('select public.visit_slots_for_call(%L)::text', tests.tid(p_tenant)))::jsonb) $$;
create function pg_temp.pack(p_tenant text) returns jsonb language sql as $$
  select pg_temp.w(format('select public.phone_fact_pack(%L)::text', tests.tid(p_tenant)))::jsonb $$;
create function pg_temp.priced(p_tenant text) returns text language sql as $$
  select coalesce(string_agg(e ->> 'name', ',' order by e ->> 'name'), '') from jsonb_array_elements(app.phone_exact_prices(tests.tid(p_tenant), 100)) e $$;
-- the visits clock: a Monday, 11:00 India time
create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '' as $b$ select timestamptz '2026-11-02T11:00:00+05:30' $b$;

-- A. visit times
select ok(app.module_enabled(tests.tid('a'), 'visits') and app.module_enabled(tests.tid('b'), 'visits'), 'A0: the visits module is on for both');
select is(pg_temp.slots('a'), 0, 'A1: no saved opening hours: no time is offered');
select is(tests.scalar_as(tests.uid('a_owner'), format($q$select public.visit_settings_get(%L) ->> 'is_default'$q$, tests.tid('a'))), 'true', 'A2: the staff screen still starts from the built-in week');
set local session_replication_role = replica;
insert into public.store_settings (tenant_id, weekly_hours) values (tests.tid('a'), app.visit_default_hours());
set local session_replication_role = origin;
select ok(pg_temp.slots('a') > 0, 'A3: once the shop saved its hours, its free times are offered');
select is(pg_temp.slots('b'), 0, 'A4: another workspace without hours still offers none');
select is(pg_temp.w(format('select public.visit_slots_for_call(%L)::text', tests.tid('a')), 'a_owner'), 'ERR:42501', 'A5: the door is unchanged: a person does not use it');

-- B. sold properties
set local session_replication_role = replica;
insert into public.sell_entries (id, tenant_id, style, name, data, created_by) values
  (tests.rid('ot1'), tests.tid('a'), 'properties', 'Flat 301', '{"location": "Main Road", "price_paise": 500000000, "status": "sold"}', tests.uid('a_owner')),
  (tests.rid('ot2'), tests.tid('a'), 'properties', 'Flat 302', '{"location": "Main Road", "price_paise": 510000000, "status": "available"}', tests.uid('a_owner')),
  (tests.rid('ot3'), tests.tid('a'), 'properties', 'Old flat', '{"location": "Main Road", "price_paise": 100000000}', tests.uid('a_owner')),
  (tests.rid('ot4'), tests.tid('b'), 'properties', 'Plot of B', '{"location": "Lake Road", "price_paise": 300000000, "status": "available"}', tests.uid('b_owner'));
set local session_replication_role = origin;
select is(pg_temp.priced('a'), 'Flat 302,Old flat', 'B1: a sold property has no price on a call; one without a status keeps it');
select is(pg_temp.pack('a') -> 'sold', '["Flat 301"]'::jsonb, 'B2: the pack names it as sold');
select is(pg_temp.pack('b') ? 'sold', false, 'B3: another workspace has no such key');
set local session_replication_role = replica;
insert into public.sell_entries (id, tenant_id, style, name, data, created_by) values
  (tests.rid('ot5'), tests.tid('a'), 'properties', 'flat 301', '{"location": "Lake Road", "status": "available"}', tests.uid('a_owner'));
set local session_replication_role = origin;
select is(pg_temp.pack('a') ? 'sold', false, 'B3b: one of the same name is still for sale (it has no price): the name is not called sold');
set local session_replication_role = replica;
update public.sell_entries set removed_at = now() where id = tests.rid('ot5');
update public.sell_entries set removed_at = now() where id = tests.rid('ot1');
set local session_replication_role = origin;
select is(pg_temp.pack('a') ? 'sold', false, 'B4: a removed one is not named');

-- C. the doors are as they were
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace
            where (n.nspname, p.proname) in (('public', 'visit_slots_for_call'), ('public', 'appointment_offer_slots'), ('public', 'phone_fact_pack'), ('app', 'phone_exact_prices'))
              and p.prosecdef and p.proconfig @> array['search_path=""'] and not has_function_privilege('anon', p.oid, 'execute')), 4::bigint, 'C1: SECURITY DEFINER, empty search_path, closed to anon');
select is(has_function_privilege('authenticated', 'app.phone_exact_prices(uuid, integer)', 'execute'), false, 'C2: the price reader stays internal');

-- D. a visit request is its own open item
create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), p_sql); exception when others then return 'ERR:' || sqlstate; end $$;
select app.operator_register_channel_agent('x6@test.local');
select pg_temp.sc('a_owner', format($q$select public.whatsapp_account_save(%L, '200000000000001', '100000000000001', '+91 98765 43210', true, 'shop_a')$q$, tests.tid('a')));
select pg_temp.sc('a_owner', format($q$select public.whatsapp_account_set_status(%L, 'active')$q$, tests.tid('a')));
create function pg_temp.inb(p_wamid text, p_from text) returns jsonb language sql as $$
  select pg_temp.sc('x6', format($q$select public.wa_ingest_inbound('100000000000001', %L, %L, 'Asha Test', 'text', 'Can I visit?', '2026-11-02T10:30:00+05:30', %L, 1, false)::text$q$, p_wamid, p_from, md5(p_from) || md5(p_from || 'x')))::jsonb $$;
create temp table chat as select 'c1' as c, pg_temp.inb('wamid.V1', '0091234567841') as r union all select 'c2', pg_temp.inb('wamid.V2', '0091234567842');
create function pg_temp.note(p_c text, p_promise boolean, p_kind text, p_item text, p_by text) returns text language sql as $$
  select pg_temp.sc('outsider', format($q$select public.scheduler_auto_reply_note(%L, %L, %L, %L, %L, null) ->> 'outcome'$q$, (select r ->> 'enquiry_id' from chat where c = p_c), p_promise, p_kind, p_item, p_by)) $$;
create function pg_temp.open_items(p_c text) returns text language sql as $$
  select string_agg(a.item || '/' || coalesce(a.needed_by::text, '-'), ' | ' order by a.item) from public.price_asks a where a.lead_id = (select (r ->> 'lead_id')::uuid from chat where c = p_c) and a.answered_at is null $$;

select is(pg_temp.note('c1', true, 'follow_up', 'Send photos', null), 'recorded', 'D1: a promise is written down');
select is(pg_temp.note('c1', true, 'follow_up', 'Visit request: read the chat and confirm the day and time', null), 'recorded', 'D2: a visit request beside it is its own item');
select is(pg_temp.open_items('c1'), 'Send photos/- | Visit request: read the chat and confirm the day and time/-', 'D3: both are complete');
update public.price_asks set asked_at = asked_at - interval '3 hours' where answered_at is null;
select is(pg_temp.note('c1', true, 'follow_up', 'Visit request changed: read the chat', null), 'updated', 'D4: a changed request updates the request');
select is(pg_temp.open_items('c1'), 'Send photos/- | Visit request changed: read the chat/-', 'D5: only the visit line changed');
select is((select string_agg(a.item || '/' || (a.asked_at = app.outbox_now())::text, ' | ' order by a.item) from public.price_asks a where a.lead_id = (select (r ->> 'lead_id')::uuid from chat where c = 'c1')),
          'Send photos/false | Visit request changed: read the chat/true', 'D5b: the changed request moves up again, the promise stays where it was');
select is(pg_temp.note('c1', true, 'follow_up', 'Visit request changed: read the chat', null), 'updated', 'D6: the same request again');
select is(pg_temp.open_items('c1'), 'Send photos/- | Visit request changed: read the chat/-', 'D7: it is there once');
select is(pg_temp.note('c1', true, 'follow_up', 'Send the video', null), 'updated', 'D8: the other way round: a later promise updates the promise');
select is(pg_temp.open_items('c1'), 'Send the video/- | Visit request changed: read the chat/-', 'D9: the request stays');
select is(pg_temp.note('c1', false, null, null, '2026-11-08'), 'deadline', 'D10: a day named without a promise');
select is(pg_temp.open_items('c1'), 'Send the video/2026-11-08 | Visit request changed: read the chat/-', 'D11: it is the promise''s day, never put on the request');
select is(pg_temp.note('c1', true, 'follow_up', 'Visit request changed: read the chat', null), 'updated', 'D12: a cancellation is the same line');
select is(pg_temp.open_items('c1'), 'Send the video/2026-11-08 | Visit request changed: read the chat/-', 'D13: ... and nothing else changed');
select is(pg_temp.note('c2', true, 'follow_up', 'Visit request: read the chat and confirm the day and time', null) || ' ' || pg_temp.note('c2', true, 'price', 'Red saree', null), 'recorded recorded', 'D14: a request first, then a price question: two items');
select is(pg_temp.open_items('c2'), 'Red saree/- | Visit request: read the chat and confirm the day and time/-', 'D15: both are complete');
-- two messages at once: one test session cannot run two transactions, so this shows what makes them wait: the lock of that customer is held until the end of the transaction, and taken before the first write
select is((select count(*) from pg_locks l, chat c, lateral (select hashtextextended('auto_reply_note:' || tests.tid('a')::text || ':' || (c.r ->> 'lead_id'), 0) as k) h
            where l.locktype = 'advisory' and l.granted and l.pid = pg_backend_pid() and l.objsubid = 1 and l.mode = 'ExclusiveLock'
              and l.classid::bigint = ((h.k >> 32) & 4294967295) and l.objid::bigint = (h.k & 4294967295)), 2::bigint, 'D16: the lock of each customer is held');
select ok((select position('pg_advisory_xact_lock' in p.prosrc) between 1 and position('insert into' in p.prosrc) and (length(p.prosrc) - length(replace(p.prosrc, 'pg_advisory_xact_lock', ''))) / length('pg_advisory_xact_lock') = 1
             from pg_proc p where p.oid = 'public.scheduler_auto_reply_note(uuid, boolean, text, text, date, text)'::regprocedure), 'D17: one lock, before the first write');
select is((select count(*) from pg_proc p where p.prosrc like '%''auto_reply_note:''%'), 1::bigint, 'D18: no other function takes this lock');
select ok((select p.prosecdef and p.proconfig @> array['search_path=""'] and not has_function_privilege('anon', p.oid, 'execute') from pg_proc p
            where p.oid = 'public.scheduler_auto_reply_note(uuid, boolean, text, text, date, text)'::regprocedure), 'D19: the door is as it was');

-- E. "change" and "cancel" learn that a request is open
create function pg_temp.next_of(p_c text) returns jsonb language sql as $$
  select pg_temp.sc('outsider', format($q$select public.appointment_next_for_customer(%L, %L)::text$q$, tests.tid('a'), (select r ->> 'lead_id' from chat where c = p_c)))::jsonb $$;
select is(pg_temp.next_of('c1'), '{"visit_id": null, "request_open": true}'::jsonb, 'E1: an open request is said');
update public.price_asks set answered_at = app.outbox_now(), answered_by = tests.uid('a_owner') where lead_id = (select (r ->> 'lead_id')::uuid from chat where c = 'c1') and item like 'Visit request%';
select is(pg_temp.next_of('c1'), '{"visit_id": null}'::jsonb, 'E2: once the team has dealt with it, the answer is as it was');
select is(pg_temp.note('c1', true, 'follow_up', 'Visit request: read the chat and confirm the day and time', null), 'recorded', 'E3: a later request is a new line');
set local session_replication_role = replica;
delete from public.store_settings where tenant_id = tests.tid('a');
set local session_replication_role = origin;
select is(pg_temp.next_of('c2') ? 'no_hours', false, 'E4: no saved hours, but the assistant may not book visits: nothing is said');
insert into public.assistant_settings (tenant_id, assistant_name, voice_persona, main_language, auto_switch_language, allow_english_mixing, style, speed, may_answer_prices, may_book_visits, may_send_media,
                                      may_talk_dues, max_discount_percent, handover_owner_asked, handover_upset, call_days, call_from_minute, call_to_minute)
values (tests.tid('a'), 'Lakshmi', 'female_warm', 'te', true, true, 'warm', 1.0, false, true, false, false, 0, true, true, array[1, 2, 3, 4, 5, 6]::smallint[], 600, 1140);
select is(pg_temp.next_of('c2') -> 'no_hours', 'true'::jsonb, 'E5: it may book visits: a person arranges them, so change and cancel are for the team');

select * from finish();
rollback;
