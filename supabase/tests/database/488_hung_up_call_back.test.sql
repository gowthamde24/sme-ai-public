-- Call back people who hung up (migration 20261231998838): one entry per number, 7 days or until done, closed when the person calls again and is helped; never for a number that must not be called; read by Owner, Admin and Sales.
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
create function pg_temp.keys(p text) returns jsonb language sql as $$ select jsonb_build_object('version', 1, 'phone', encode(extensions.digest(p, 'sha256'), 'hex')) $$;
create function pg_temp.rec(p_user text, p_call text, p_phone text, p_why text default 'hung_up') returns text language sql as $$
  select pg_temp.q(p_user, format($q$select coalesce(x ->> 'why', x ->> 'kept') from public.phone_hung_up_record(%%L, %L, %L, %L, '{}', %L, %L) x$q$, tests.rid(p_call), p_phone, pg_temp.keys(p_phone), p_why, case p_call when 'h1' then 8 when 'h2' then 3 end)) $$;
create function pg_temp.today(p_user text) returns text language sql as $$
  select pg_temp.q(p_user, $q$select coalesce(string_agg((x ->> 'customer') || '|' || (x ->> 'ref'), ',' order by x ->> 'ref'), '') from jsonb_array_elements(public.today_summary(%L) -> 'needs_you') x where x ->> 'kind' = 'hung_up'$q$) $$;

insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, end_reason, category, captured, answered_at, ended_at, duration_s)
select tests.rid(v.k), tests.tid('a'), v.dir, 'voicelink', true, case when v.dir = 'inbound' then 'inbound' else 'sales_followup' end, 'te', true, 'completed', v.why, v.cat, v.cap::jsonb, now() - interval '3 minutes', now() - interval '2 minutes', v.s + 60
  from (values ('h1', 'inbound', 'caller_hung_up', null, '{}', 8), ('h2', 'inbound', 'caller_hung_up', null, '{}', 3), ('h3', 'inbound', 'goodbye', 'do_not_call', '{}', 9), ('h4', 'outbound', 'caller_hung_up', null, '{}', 4),
               ('h5', 'inbound', 'handover', null, '{}', 30), ('h6', 'inbound', 'caller_hung_up', null, '{}', 5), ('h7', 'inbound', 'caller_hung_up', null, '{}', 6), ('h8', 'inbound', 'caller_hung_up', null, '{}', 7)) v(k, dir, why, cat, cap, s);

-- A. only the phone server writes, and only what it may
select is(pg_temp.today('a_owner'), '', 'A0 nothing before anything is written: Today as before');
select is(pg_temp.rec('a_owner', 'h1', '+919876543210'), 'ERR:42501', 'A1 not an Owner');
select is(pg_temp.rec('outsider', 'h1', '9876543210'), 'ERR:22023', 'A2 not a bad number');
select is(pg_temp.rec('outsider', 'h1', '+919876543210', 'bored'), 'ERR:22023', 'A3 not another word');
select is(pg_temp.q('outsider', format($q$select public.phone_hung_up_record(%%L, %L, '+919876543210', null, null, 'hung_up', 8)::text$q$, tests.rid('h1'))), 'ERR:22023', 'A4 not without the keys the do-not-call list is asked with');
select is(pg_temp.rec('outsider', 'h3', '+919876543210'), 'not_eligible', 'A5 not a do-not-call');
select is(pg_temp.rec('outsider', 'h4', '+919876543210'), 'not_eligible', 'A6 not a call we placed');
select is((select count(*)::int from public.call_back_numbers), 0, 'A7 nothing was kept');
select is(pg_temp.q('a_owner', $q$select public.phone_hung_up_served(%L, '+919876543210')::text$q$), 'ERR:42501', 'A8 an Owner does not close by the phone server''s door');

-- B. one entry per number
select is(pg_temp.rec('outsider', 'h1', '+919876543210'), 'true', 'B1 kept');
select is(pg_temp.rec('outsider', 'h1', '+919876543210'), 'true', 'B2 told twice');
select is(pg_temp.today('a_owner'), 'A caller|hung_up|8|1', 'B3 one entry on Today, with the seconds, without the number');
select is(pg_temp.rec('outsider', 'h2', '+919876543210', 'not_through'), 'true', 'B4 a second call of the number');
select is(pg_temp.today('a_sales'), 'A caller|not_through|3|2', 'B5 still one entry, the newest call, two calls');
select is(pg_temp.today('a_viewer'), '', 'B6 not for a Viewer');
select is((select count(*)::int from public.call_back_numbers where caller_phone = '+919876543210'), 1, 'B7 and the number is kept once');
select is(pg_temp.q('a_owner', $q$select (public.today_summary(%L)::text like '%%9876543210%%')::text$q$), 'false', 'B8 Today itself never carries the number');
select is(pg_temp.q('a_owner', format($q$select (x ->> 'phone') || (x ->> 'why') || ((x ->> 'expires_at')::timestamptz <= now() + interval '7 days')::text from jsonb_array_elements(public.call_back_numbers_for(%%L, array[%L]::uuid[])) x$q$, tests.rid('h2'))), '+919876543210not_throughtrue', 'B9 the number for the screens: 7 days');
select is(pg_temp.q('a_owner', $q$select count(*)::text from public.call_back_numbers where tenant_id = %L$q$), '1', 'B10 the row policy (the export) shows it to the Owner');
select is(pg_temp.q('b_owner', $q$select count(*)::text from public.call_back_numbers$q$), '0', 'B11 not to another workspace');

-- C. the name, when the number is a contact's
update public.contacts set phone = '+919876543210' where id = (select id from public.contacts where tenant_id = tests.tid('a') and erased_at is null and suppressed_at is null order by id limit 1);
select isnt(split_part(pg_temp.today('a_owner'), '|', 1), 'A caller', 'C1 a known number carries its name');

-- D. closed by itself, and by hand
select is(pg_temp.q('outsider', $q$select public.phone_hung_up_served(%L, '+919876543210') ->> 'closed'$q$), '1', 'D1 they called again and were helped');
select is(pg_temp.today('a_owner'), '', 'D2 the entry is gone');
select is((select count(*)::int from public.call_back_numbers), 0, 'D3 and the number with it');
select is(pg_temp.rec('outsider', 'h6', '+919876543216'), 'true', 'D4 another caller');
select ok(pg_temp.q('a_sales', format($q$select public.phone_call_handled(%%L, %L) ->> 'handled_at'$q$, tests.rid('h6'))) not like 'ERR:%', 'D5 marked done');
select is(pg_temp.today('a_owner'), '', 'D6 off Today');
select ok((select caller_phone is null from public.call_back_numbers where call_id = tests.rid('h6')), 'D7 the number is emptied');
select is(pg_temp.rec('outsider', 'h6', '+919876543216'), 'not_eligible', 'D8 a late repeat does not bring it back');

-- E. who is never kept
select is(tests.scalar_as(tests.uid('outsider'), format($q$select public.phone_call_back_number_record(%L, %L, '+919876543217') ->> 'kept'$q$, tests.tid('a'), tests.rid('h5'))), 'true', 'E1 a caller who asked for a person');
select is(pg_temp.rec('outsider', 'h7', '+919876543217'), 'already_waiting', 'E2 who then hangs up on a second call: one entry, the one that is there');
select is(pg_temp.q('outsider', $q$select public.phone_hung_up_served(%L, '+919876543217') ->> 'closed'$q$), '0', 'E3 and a to-do of the caller''s own is never closed by itself');
insert into workspace.ignored_numbers (tenant_id, phone_hmac, key_version, last3, request_id, result, seq_before, erased_contacts, stop_before, created_by)
values (tests.tid('a'), pg_temp.keys('+919876543218') ->> 'phone', 1, '218', gen_random_uuid(), '{}', 0, '{}', false, tests.uid('a_owner'));
select is(pg_temp.rec('outsider', 'h8', '+919876543218'), 'not_customer', 'E4 somebody marked "Not a customer"');
update public.contacts set suppressed_at = now(), suppression_reason = 'opted_out' where tenant_id = tests.tid('a') and phone = '+919876543210';
select is(pg_temp.rec('outsider', 'h8', '+919876543210'), 'stopped', 'E5 a contact who said stop');

-- F. seven days, and a to-do's fourteen are unchanged
select is(pg_temp.rec('outsider', 'h8', '+919876543219'), 'true', 'F1 kept');
update public.call_back_numbers set created_at = now() - interval '8 days' where call_id in (tests.rid('h8'), tests.rid('h5'));
select is(pg_temp.today('a_owner'), '', 'F2 not shown after 7 days');
select is(pg_temp.q('a_owner', $q$select string_agg(caller_phone, ',') from public.call_back_numbers where tenant_id = %L$q$), '+919876543217', 'F3 nor exported; the to-do''s number is');
select is(tests.scalar_as(tests.uid('outsider'), 'select public.scheduler_purge_caller_numbers() ->> ''call_back_numbers'''), '1', 'F4 the hourly job deletes it');
select is((select count(*)::int from public.call_back_numbers where call_id = tests.rid('h5')), 1, 'F5 and leaves the 14-day one');

select * from finish();
rollback;
