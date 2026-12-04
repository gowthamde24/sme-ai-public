-- The caller's number kept for a call-back (migration 20261231995200, 1 Dec 2026): written only by the phone server, for an incoming call that is not a do-not-call; read by Owner, Admin, Sales while it is not done and
-- not older than 14 days; emptied when the call is marked handled; removed by the worker's purge, which also removes old missed-call numbers; nobody writes it directly.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.open_gate('a');
select app.operator_register_scheduler('Outsider@test.local');

create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin
  return tests.scalar_as(tests.uid(p_user), format(p_sql, tests.tid('a')));
exception when others then return 'ERR:' || sqlstate;
end $$;

insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, end_reason, category, captured, answered_at, ended_at)
values (tests.rid('n1'), tests.tid('a'), 'inbound', 'voicelink', true, 'inbound', 'te', true, 'completed', 'handover', null, '{}', now() - interval '3 minutes', now() - interval '2 minutes'),
       (tests.rid('n2'), tests.tid('a'), 'inbound', 'voicelink', true, 'inbound', 'te', true, 'completed', 'goodbye', 'do_not_call', '{}', now() - interval '3 minutes', now() - interval '2 minutes'),
       (tests.rid('n3'), tests.tid('a'), 'outbound', 'voicelink', true, 'sales_followup', 'te', true, 'completed', 'goodbye', null, '{}', now() - interval '3 minutes', now() - interval '2 minutes'),
       (tests.rid('n4'), tests.tid('a'), 'inbound', 'voicelink', true, 'inbound', 'te', true, 'completed', 'goodbye', null, '{"follow_up": "question"}', now() - interval '3 minutes', now() - interval '2 minutes'),
       (tests.rid('n5'), tests.tid('a'), 'inbound', 'voicelink', true, 'inbound', 'te', true, 'in_progress', null, null, '{}', now() - interval '1 minute', null);

create function pg_temp.rec(p_user text, p_call uuid, p_phone text) returns text language sql as $$
  select pg_temp.q(p_user, format($q$select public.phone_call_back_number_record(%%L, %L, %L) ->> 'kept'$q$, p_call, p_phone)) $$;
create function pg_temp.numbers(p_user text) returns text language sql as $$
  select pg_temp.q(p_user, format($q$select coalesce(string_agg(x ->> 'phone', ',' order by x ->> 'phone'), '') from jsonb_array_elements(public.call_back_numbers_for(%%L, array[%L, %L, %L, %L]::uuid[])) x$q$,
                                  tests.rid('n1'), tests.rid('n2'), tests.rid('n3'), tests.rid('n4'))) $$;

-- A. who may write: only the phone server
select ok(pg_temp.rec('a_owner', tests.rid('n1'), '+919876543210') like 'ERR:%', 'A1 not an Owner');
select ok(pg_temp.rec('a_viewer', tests.rid('n1'), '+919876543210') like 'ERR:%', 'A2 not a Viewer');
select ok(pg_temp.rec('b_owner', tests.rid('n1'), '+919876543210') like 'ERR:%', 'A3 not another workspace');
select is(pg_temp.q('a_owner', $q$insert into public.call_back_numbers (call_id, tenant_id, caller_phone) values (gen_random_uuid(), %L, '+919876543210')$q$), 'ERR:42501', 'A4 nor straight into the table');
select is(pg_temp.q('a_owner', $q$update public.call_back_numbers set caller_phone = null where tenant_id = %L$q$), 'ERR:42501', 'A5 nor by an update');

-- B. what the phone server may keep
select is(pg_temp.rec('outsider', tests.rid('n1'), '+919876543210'), 'true', 'B1 an incoming call that asked for a person');
select is(pg_temp.rec('outsider', tests.rid('n1'), '+919876543210'), 'true', 'B2 the same call twice keeps one row');
select is((select count(*)::text from public.call_back_numbers where call_id = tests.rid('n1')), '1', 'B2b one row');
select is(pg_temp.rec('outsider', tests.rid('n2'), '+919876543211'), 'false', 'B3 a do-not-call is not kept');
select is(pg_temp.rec('outsider', tests.rid('n3'), '+919876543212'), 'false', 'B4 nor the number of a call WE placed');
select is(pg_temp.rec('outsider', tests.rid('n4'), 'not a number'), 'ERR:22023', 'B5 a bad number is refused');
select is(pg_temp.rec('outsider', tests.rid('n4'), '9876543213'), 'ERR:22023', 'B5b the number must be +digits');
select is(pg_temp.rec('outsider', gen_random_uuid(), '+919876543214'), 'ERR:23503', 'B6 a call that is not there (or not this workspace''s)');
select is(pg_temp.rec('outsider', tests.rid('n4'), '+919876543213'), 'true', 'B7 a follow-up owed');
select is(pg_temp.rec('outsider', tests.rid('n5'), '+919876543215'), 'true', 'B8 and a call still on (the number is kept the moment the to-do is)');

-- C. who may read it
select is(pg_temp.numbers('a_owner'), '+919876543210,+919876543213', 'C1 an Owner reads the two');
select is(pg_temp.numbers('a_admin'), '+919876543210,+919876543213', 'C2 an Admin too');
select is(pg_temp.numbers('a_sales'), '+919876543210,+919876543213', 'C3 and Sales');
select is(pg_temp.numbers('a_viewer'), 'ERR:42501', 'C4 not a Viewer');
select is(pg_temp.numbers('b_owner'), 'ERR:42501', 'C5 not another workspace');
select is(pg_temp.q('a_owner', $q$select count(*)::text from public.call_back_numbers where tenant_id = %L$q$), '3', 'C6 the row policy shows an Owner the same rows (the workspace export reads it so)');
select is(pg_temp.q('a_viewer', $q$select count(*)::text from public.call_back_numbers where tenant_id = %L$q$), '0', 'C7 and a Viewer none');
select is(pg_temp.q('b_owner', $q$select count(*)::text from public.call_back_numbers$q$), '0', 'C8 nor another workspace');
select is(pg_temp.q('a_owner', format($q$select (public.phone_call_get(%%L, %L)::text like '%%%%9876543210%%%%')::text$q$, tests.rid('n1'))), 'false', 'C9 the call itself never carries the number');
select is(pg_temp.q('a_owner', $q$select (public.today_summary(%L)::text like '%%9876543210%%')::text$q$), 'false', 'C10 nor does the Today summary: the API adds it for the roles allowed');

-- D. marking the call dealt with empties it
select ok(pg_temp.q('a_sales', format($q$select public.phone_call_handled(%%L, %L) ->> 'handled_at'$q$, tests.rid('n1'))) is not null, 'D1 marked handled');
select is(pg_temp.numbers('a_owner'), '+919876543213', 'D2 its number is gone from the screens');
select is((select (caller_phone is null and cleared_at is not null)::text from public.call_back_numbers where call_id = tests.rid('n1')), 'true', 'D3 the row stays for the log, without the number');
select is(pg_temp.rec('outsider', tests.rid('n1'), '+919876543210'), 'true', 'D4 a late repeat cannot bring it back') ;
select is((select caller_phone is null from public.call_back_numbers where call_id = tests.rid('n1'))::text, 'true', 'D4b still empty');

-- E. the caller then said "do not call me": nothing kept
select is(tests.scalar_as(tests.uid('outsider'), format($q$select public.phone_call_back_number_clear(%L, %L) ->> 'removed'$q$, tests.tid('a'), tests.rid('n5'))), '1', 'E1 removed');
select is((select count(*)::text from public.call_back_numbers where call_id = tests.rid('n5')), '0', 'E2 gone');
select ok(pg_temp.q('a_owner', format($q$select public.phone_call_back_number_clear(%%L, %L)::text$q$, tests.rid('n4'))) like 'ERR:%', 'E3 only the phone server clears');

-- F. 14 days: not seen, then purged; the purge also removes old missed-call numbers
update public.call_back_numbers set created_at = now() - interval '15 days' where call_id = tests.rid('n4');
select is(pg_temp.numbers('a_owner'), '', 'F1 older than 14 days is not shown');
insert into integrations.missed_calls (tenant_id, provider, provider_call_id, caller_phone, caller_last4, received_at, outcome, created_at)
values (tests.tid('a'), 'fake', 'old-call-1', '+919876500001', '0001', now() - interval '16 days', 'needs_owner', now() - interval '16 days'),
       (tests.tid('a'), 'fake', 'new-call-1', '+919876500002', '0002', now() - interval '1 day', 'needs_owner', now() - interval '1 day');
select ok(pg_temp.q('a_owner', $q$select public.scheduler_purge_caller_numbers()::text || %L$q$) like 'ERR:%', 'F2 only the worker purges');
select is(tests.scalar_as(tests.uid('outsider'), 'select (public.scheduler_purge_caller_numbers() ->> ''call_back_numbers'')'), '1', 'F3 the old number row is removed');
select is((select count(*)::text from integrations.missed_calls where provider_call_id like '%-call-1'), '1', 'F4 and the old missed call (not the new one)');
select is((select provider_call_id from integrations.missed_calls where provider_call_id like '%-call-1'), 'new-call-1', 'F5 the new one stays');

-- G. erasure covers it
select is((select count(*)::text from erasure.registry where table_name = 'call_back_numbers' and column_name = 'caller_phone'), '2', 'G1 the erasure registry has the column (workspace erasure and a person''s number)');

select * from finish();
rollback;
