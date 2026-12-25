-- Send on request (migration 20261231995300, 1 Dec 2026): the Owner's switches (all off until turned on, a daily limit 1..20), read by Owner and Admin, saved by the Owner only; the log, written only by the
-- scheduler account, read by Owner, Admin and Sales with the customer's name; the count for Today; closed words only; nothing is written straight into the tables.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.open_gate('a');
select app.operator_register_scheduler('Outsider@test.local');

create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin
  return tests.scalar_as(tests.uid(p_user), format(p_sql, tests.tid('a'), tests.rid('a_lead')));
exception when others then return 'ERR:' || sqlstate;
end $$;

-- A. the defaults and who may read the settings
select is(pg_temp.q('a_owner', $q$select public.send_on_request_get(%1$L)::text$q$), '{"types": {"quote": {"on": false}, "photos": {"on": false}, "catalogue": {"on": false}, "booking_details": {"on": false}}, "on_call": {"samples": "todo", "blocked_by": "whatsapp_not_connected"}, "daily_limit_per_customer": 5}', 'A1 nothing saved: everything off, 5 a day, photos asked for on a call are a to-do');
select ok(pg_temp.q('a_admin', $q$select public.send_on_request_get(%1$L)::text$q$) not like 'ERR:%', 'A2 an Admin reads it');
select is(pg_temp.q('a_sales', $q$select public.send_on_request_get(%1$L)::text$q$), 'ERR:42501', 'A3 Sales do not');
select is(pg_temp.q('a_viewer', $q$select public.send_on_request_get(%1$L)::text$q$), 'ERR:42501', 'A4 nor a Viewer');
select is(pg_temp.q('b_owner', $q$select public.send_on_request_get(%1$L)::text$q$), 'ERR:42501', 'A5 nor another workspace');

-- B. who saves, and what is refused
select is(pg_temp.q('a_owner', $q$select (public.send_on_request_set(%1$L, '{"types": {"photos": {"on": true}}}') -> 'types' -> 'photos' ->> 'on')$q$), 'true', 'B1 the Owner turns photos on');
select is(pg_temp.q('a_owner', $q$select public.send_on_request_get(%1$L) -> 'types' -> 'quote' ->> 'on'$q$), 'false', 'B2 the others stay off');
select is(pg_temp.q('a_owner', $q$select public.send_on_request_set(%1$L, '{"daily_limit_per_customer": 3}') ->> 'daily_limit_per_customer'$q$), '3', 'B3 the daily limit');
select is(pg_temp.q('a_owner', $q$select public.send_on_request_get(%1$L) -> 'types' -> 'photos' ->> 'on'$q$), 'true', 'B3b a limit change keeps the switches');
select is(pg_temp.q('a_owner', $q$select public.send_on_request_set(%1$L, '{"daily_limit_per_customer": 0}')::text$q$), 'ERR:22023', 'B4 limit 0 refused');
select is(pg_temp.q('a_owner', $q$select public.send_on_request_set(%1$L, '{"daily_limit_per_customer": 21}')::text$q$), 'ERR:22023', 'B5 limit 21 refused');
select is(pg_temp.q('a_owner', $q$select public.send_on_request_set(%1$L, '{"daily_limit_per_customer": 2.5}')::text$q$), 'ERR:22023', 'B5b nor a fraction');
select is(pg_temp.q('a_owner', $q$select public.send_on_request_set(%1$L, '{"daily_limit_per_customer": "5"}')::text$q$), 'ERR:22023', 'B5c nor a string');
select is(pg_temp.q('a_owner', $q$select public.send_on_request_set(%1$L, '{"types": {"payments": {"on": true}}}')::text$q$), 'ERR:22023', 'B6 no type that is not in the contract (money is never a type)');
select is(pg_temp.q('a_owner', $q$select public.send_on_request_set(%1$L, '{"types": {"photos": {"on": "yes"}}}')::text$q$), 'ERR:22023', 'B7 on is a boolean');
select is(pg_temp.q('a_owner', $q$select public.send_on_request_set(%1$L, '{"types": {"photos": {"on": true, "x": 1}}}')::text$q$), 'ERR:22023', 'B8 no extra key in a type');
select is(pg_temp.q('a_owner', $q$select public.send_on_request_set(%1$L, '{"other": 1}')::text$q$), 'ERR:22023', 'B9 no extra key');
select is(pg_temp.q('a_owner', $q$select public.send_on_request_set(%1$L, '[1]')::text$q$), 'ERR:22023', 'B10 not an object');
select is(pg_temp.q('a_admin', $q$select public.send_on_request_set(%1$L, '{"types": {"quote": {"on": true}}}')::text$q$), 'ERR:42501', 'B11 an Admin cannot save');
select is(pg_temp.q('a_sales', $q$select public.send_on_request_set(%1$L, '{"types": {"quote": {"on": true}}}')::text$q$), 'ERR:42501', 'B12 nor Sales');
select is(pg_temp.q('b_owner', $q$select public.send_on_request_set(%1$L, '{"types": {"quote": {"on": true}}}')::text$q$), 'ERR:42501', 'B13 nor another workspace''s Owner');
select is(pg_temp.q('a_owner', $q$insert into public.send_on_request_settings (tenant_id) values (gen_random_uuid())$q$), 'ERR:42501', 'B14 nothing is written straight into the table');
select is(pg_temp.q('a_owner', $q$select public.send_on_request_get(%1$L) -> 'types' -> 'quote' ->> 'on'$q$), 'false', 'B15 the refused saves changed nothing');

-- C. the worker reads the settings and writes the log
select is(pg_temp.q('outsider', $q$select public.scheduler_send_on_request_settings(%1$L) -> 'types' -> 'photos' ->> 'on'$q$), 'true', 'C1 the worker reads the settings');
select is(pg_temp.q('a_owner', $q$select public.scheduler_send_on_request_settings(%1$L)::text$q$), 'ERR:42501', 'C2 an Owner is not the worker');
select is(pg_temp.q('outsider', $q$select (public.scheduler_send_on_request_log(%1$L, %2$L, 'photos', array['Kanjivaram maroon'], 'sent', null) ->> 'id') is not null$q$), 'true', 'C3 the worker logs a send');
select is(pg_temp.q('outsider', $q$select (public.scheduler_send_on_request_log(%1$L, %2$L, 'quote', array[]::text[], 'asked_you', 'money') ->> 'id') is not null$q$), 'true', 'C4 and a request held for the Owner');
select is(pg_temp.q('outsider', $q$select (public.scheduler_send_on_request_log(%1$L, %2$L, 'catalogue', null, 'queued', null) ->> 'id') is not null$q$), 'true', 'C5 null names become none');
select is(pg_temp.q('outsider', $q$select public.scheduler_send_on_request_log(%1$L, %2$L, 'payments', array[]::text[], 'sent', null)::text$q$), 'ERR:23514', 'C6 a kind that is not in the contract');
select is(pg_temp.q('outsider', $q$select public.scheduler_send_on_request_log(%1$L, %2$L, 'photos', array[]::text[], 'delivered', null)::text$q$), 'ERR:23514', 'C7 nor an outcome');
select is(pg_temp.q('outsider', $q$select public.scheduler_send_on_request_log(%1$L, %2$L, 'photos', array[]::text[], 'not_sent', 'because I felt like it')::text$q$), 'ERR:23514', 'C8 nor a reason: closed words only');
select is(pg_temp.q('outsider', $q$select public.scheduler_send_on_request_log(%1$L, gen_random_uuid(), 'photos', array[]::text[], 'sent', null)::text$q$), 'ERR:22023', 'C9 a lead that is not in this workspace');
select is(pg_temp.q('outsider', format($q$select public.scheduler_send_on_request_log(%%1$L, %L, 'photos', array[]::text[], 'sent', null)::text$q$, tests.rid('b_lead'))), 'ERR:22023', 'C10 nor another workspace''s lead');
select is(pg_temp.q('outsider', $q$select public.scheduler_send_on_request_log(%1$L, %2$L, 'photos', array[repeat('x', 500)], 'sent', null)::text$q$), 'ERR:23514', 'C11 names stay short');
select is(pg_temp.q('a_owner', $q$select public.scheduler_send_on_request_log(%1$L, %2$L, 'photos', array[]::text[], 'sent', null)::text$q$), 'ERR:42501', 'C12 an Owner does not write the log');
select is(pg_temp.q('a_owner', $q$insert into public.send_on_request_log (tenant_id, lead_id, kind, outcome) values (%1$L, %2$L, 'photos', 'sent')$q$), 'ERR:42501', 'C13 nor straight into the table');

-- D. what counts toward the daily limit: sent and queued today, this customer only
select is(pg_temp.q('outsider', $q$select public.scheduler_send_on_request_sent_today(%1$L, %2$L)::text$q$), '2', 'D1 two went today (sent, queued); the held and the refused do not count');
select is(pg_temp.q('a_owner', $q$select public.scheduler_send_on_request_sent_today(%1$L, %2$L)::text$q$), 'ERR:42501', 'D2 only the worker asks');
update public.send_on_request_log set created_at = now() - interval '2 days' where kind = 'photos' and outcome = 'sent';
select is(pg_temp.q('outsider', $q$select public.scheduler_send_on_request_sent_today(%1$L, %2$L)::text$q$), '1', 'D3 an old send does not count');

-- E. who reads the log, and the count for Today
select is(pg_temp.q('a_owner', $q$select jsonb_array_length(public.send_on_request_log_list(%1$L) -> 'items')::text$q$), '3', 'E1 the Owner reads the three');
select is(pg_temp.q('a_sales', $q$select jsonb_array_length(public.send_on_request_log_list(%1$L) -> 'items')::text$q$), '3', 'E2 Sales too');
select is(pg_temp.q('a_admin', $q$select jsonb_array_length(public.send_on_request_log_list(%1$L) -> 'items')::text$q$), '3', 'E3 and an Admin');
select is(pg_temp.q('a_viewer', $q$select public.send_on_request_log_list(%1$L)::text$q$), 'ERR:42501', 'E4 not a Viewer');
select is(pg_temp.q('b_owner', $q$select public.send_on_request_log_list(%1$L)::text$q$), 'ERR:42501', 'E5 not another workspace');
select is(pg_temp.q('a_owner', $q$select public.send_on_request_log_list(%1$L) -> 'items' -> 0 ->> 'name'$q$), 'Contact a', 'E6 with the customer''s name');
select is(pg_temp.q('a_owner', $q$select (public.send_on_request_log_list(%1$L) -> 'items' -> 0) ?& array['id', 'at', 'lead_id', 'name', 'type', 'what', 'outcome', 'reason']$q$), 'true', 'E7 the contract''s fields');
select is(pg_temp.q('a_owner', $q$select count(*)::text from jsonb_array_elements(public.send_on_request_log_list(%1$L, 2) -> 'items')$q$), '2', 'E8 a page of two');
select is(pg_temp.q('a_owner', $q$select (public.send_on_request_log_list(%1$L, 2) -> 'next') is not null$q$), 'true', 'E9 with a cursor');
select is(pg_temp.q('a_owner', $q$select jsonb_array_length(public.send_on_request_log_list(%1$L, 2, (public.send_on_request_log_list(%1$L, 2) -> 'next' ->> 'at')::timestamptz, (public.send_on_request_log_list(%1$L, 2) -> 'next' ->> 'id')::uuid) -> 'items')::text$q$), '1', 'E10 the next page has the last one');
select is(pg_temp.q('a_owner', $q$select jsonb_typeof(public.send_on_request_log_list(%1$L, 100) -> 'next')$q$), 'null', 'E11 no cursor at the end');
select is(pg_temp.q('a_owner', $q$select public.send_on_request_today_count(%1$L)::text$q$), '1', 'E12 Today counts what went today');
select is(pg_temp.q('a_viewer', $q$select public.send_on_request_today_count(%1$L)::text$q$), 'ERR:42501', 'E13 not for a Viewer');
select is(pg_temp.q('a_owner', $q$select count(*)::text from public.send_on_request_log where tenant_id = %1$L$q$), '3', 'E14 the row policy shows an Owner the same rows (the workspace export reads it so)');
select is(pg_temp.q('a_viewer', $q$select count(*)::text from public.send_on_request_log where tenant_id = %1$L$q$), '0', 'E15 a Viewer none');
select is(pg_temp.q('b_owner', $q$select count(*)::text from public.send_on_request_log$q$), '0', 'E16 another workspace none');
select is(pg_temp.q('a_sales', $q$select count(*)::text from public.send_on_request_settings$q$), '0', 'E17 Sales do not see the settings table');

-- F. the audit trail: changes to the settings and the log are recorded (the item names are the business's own, not personal)
select ok((select count(*) from public.audit_events where entity_type = 'send_on_request_settings' and tenant_id = tests.tid('a')) >= 2, 'F1 the settings changes are audited');
select ok((select count(*) from public.audit_events where entity_type = 'send_on_request_log' and tenant_id = tests.tid('a')) >= 3, 'F2 so are the log rows');

select * from finish();
rollback;
