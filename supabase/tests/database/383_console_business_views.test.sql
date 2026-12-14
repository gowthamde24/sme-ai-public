-- Admin console business views (migration 20261231998022): the call list and call detail (metadata only), the "why is it not answering?" check, the Customer 360 header and timeline, and respond-by on tickets.
begin;
select no_plan();
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_support', 's_viewer']) n;
select app.operator_register_staff('s_support@staff.test', 'Anu Support', 'support');
select app.operator_register_staff('s_viewer@staff.test', 'Vee Viewer', 'viewer');

create function pg_temp.st(p_user text, p_sql text) returns text language plpgsql as $$
declare v text;
begin
  perform set_config('request.jwt.claims', json_build_object('sub', tests.uid(p_user), 'role', 'authenticated', 'aal', 'aal2', 'session_id', 'sess-' || p_user || '-0001')::text, true);
  perform set_config('request.jwt.claim.sub', tests.uid(p_user)::text, true);
  perform set_config('role', 'authenticated', true);
  execute p_sql into v;
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return v;
exception when others then
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return 'ERR:' || sqlstate;
end $$;

-- calls of business a (and one of b): two finished, one failed, one refused
insert into public.phone_calls (id, tenant_id, direction, state, refuse_reason, provider, language, answered_at, ended_at, duration_s, end_reason, outcome, cost_paise, summary, created_at)
values (tests.rid('k1'), tests.tid('a'), 'inbound', 'completed', null, 'sandbox', 'te', now() - interval '3 hours', now() - interval '3 hours' + interval '125 seconds', 125, 'goodbye', 'positive', 63, 'PRIVATE WORDS ABOUT A SAREE', now() - interval '3 hours'),
       (tests.rid('k2'), tests.tid('a'), 'outbound', 'failed', null, 'sandbox', 'en', null, now() - interval '2 hours', null, 'error', 'failed', 0, null, now() - interval '2 hours'),
       (tests.rid('k3'), tests.tid('a'), 'outbound', 'refused', 'outside_hours', 'sandbox', 'en', null, now() - interval '1 hour', null, null, null, 0, null, now() - interval '1 hour'),
       (tests.rid('k4'), tests.tid('b'), 'inbound', 'completed', null, 'sandbox', 'en', now(), now() + interval '10 seconds', 10, 'goodbye', 'unclear', 5, null, now());

create temp table acc as select pg_temp.st('s_support', format($q$select public.admin_access_open(%L, 'profile', 'support_ticket', 'Checking a missed call the shop reported')::text$q$, tests.tid('a')))::jsonb as j;

-- A. who may and the access
select ok((select j ->> 'access_id' is not null from acc), 'A1: support opens the business with a reason');
select is(pg_temp.st('s_support', format($q$select public.admin_business_calls(%L, %L)::text$q$, tests.tid('a'), gen_random_uuid())), 'ERR:SM944', 'A2: a call list needs an access with a reason');
select is(pg_temp.st('s_support', format($q$select public.admin_business_calls(%L, %L)::text$q$, tests.tid('b'), (select j ->> 'access_id' from acc))), 'ERR:SM944', 'A3: an access for one business does not open another');
select is(pg_temp.st('s_viewer', format($q$select public.admin_business_calls(%L, %L)::text$q$, tests.tid('a'), (select j ->> 'access_id' from acc))), 'ERR:42501', 'A4: a viewer cannot');
select is(pg_temp.st('a_owner', format($q$select public.admin_business_calls(%L, %L)::text$q$, tests.tid('a'), (select j ->> 'access_id' from acc))), 'ERR:SM941', 'A5: a shop owner is not staff');

-- B. the list
select is(pg_temp.st('s_support', format($q$select jsonb_array_length(public.admin_business_calls(%L, %L) -> 'items')::text$q$, tests.tid('a'), (select j ->> 'access_id' from acc))), '3', 'B1: the three calls of this business');
select is(pg_temp.st('s_support', format($q$select (public.admin_business_calls(%L, %L, 2) -> 'next') is not null$q$, tests.tid('a'), (select j ->> 'access_id' from acc))), 'true', 'B2: a page of 2 has a next marker');
select is(pg_temp.st('s_support', format($q$select jsonb_array_length(public.admin_business_calls(%L, %L, 30, null, null, 'failed') -> 'items')::text$q$, tests.tid('a'), (select j ->> 'access_id' from acc))), '1', 'B3: filter by state');
select is(pg_temp.st('s_support', format($q$select (public.admin_business_calls(%L, %L, 30, null, null, null, 'inbound') -> 'items' -> 0 ->> 'cost_paise')$q$, tests.tid('a'), (select j ->> 'access_id' from acc))), '63', 'B4: filter by direction; the cost is there');
select is(pg_temp.st('s_support', format($q$select (public.admin_business_calls(%L, %L))::text like '%%PRIVATE WORDS%%'$q$, tests.tid('a'), (select j ->> 'access_id' from acc))), 'false', 'B5: never the summary or any words');
select is(pg_temp.st('s_support', format($q$select public.admin_business_calls(%L, %L, 30, null, null, 'x; drop')::text$q$, tests.tid('a'), (select j ->> 'access_id' from acc))), 'ERR:22023', 'B6: a state is a word');

-- C. the detail
select is(pg_temp.st('s_support', format($q$select (public.admin_business_call_get(%L, %L, %L) ->> 'end_reason')$q$, tests.tid('a'), (select j ->> 'access_id' from acc), tests.rid('k1'))), 'goodbye', 'C1: the detail has the end reason');
select is(pg_temp.st('s_support', format($q$select public.admin_business_call_get(%L, %L, %L)::text$q$, tests.tid('a'), (select j ->> 'access_id' from acc), tests.rid('k4'))), 'ERR:23503', 'C2: another business''s call is not found');

-- D. why is it not answering?
select is(pg_temp.st('s_support', format($q$select (public.admin_business_diagnosis(%L, %L) ->> 'answering')$q$, tests.tid('a'), (select j ->> 'access_id' from acc))), 'false', 'D1: not answering (no number, not live)');
select ok(pg_temp.st('s_support', format($q$select jsonb_array_length(public.admin_business_diagnosis(%L, %L) -> 'checks')::text$q$, tests.tid('a'), (select j ->> 'access_id' from acc)))::int >= 7, 'D2: the checks are listed');
select is(pg_temp.st('s_support', format($q$select jsonb_array_length(public.admin_business_diagnosis(%L, %L) -> 'last_failures')::text$q$, tests.tid('a'), (select j ->> 'access_id' from acc))), '2', 'D3: the last failures: the failed and the refused call');
select is(pg_temp.st('s_support', format($q$select (public.admin_business_diagnosis(%L, %L) ->> 'verdict_text') <> ''$q$, tests.tid('a'), (select j ->> 'access_id' from acc))), 'true', 'D4: a sentence for the person');

-- E. Customer 360
select is(pg_temp.st('s_support', format($q$select (select string_agg(k, ',' order by k) from jsonb_object_keys(public.admin_business_profile360(%L, %L)) k)$q$, tests.tid('a'), (select j ->> 'access_id' from acc))), 'business,checklist,controls,counts,health', 'E1: the header holds five parts');
select is(pg_temp.st('s_support', format($q$select (public.admin_business_profile360(%L, %L) -> 'counts' ->> 'calls_30d')$q$, tests.tid('a'), (select j ->> 'access_id' from acc))), '3', 'E2: the 30-day call count');
select is(pg_temp.st('s_support', format($q$select jsonb_array_length(public.admin_business_profile360(%L, %L) -> 'checklist')::text$q$, tests.tid('a'), (select j ->> 'access_id' from acc))), '5', 'E3: five checklist lines');

-- F. the timeline
select is(pg_temp.st('s_support', format($q$select (public.admin_note_add(%L, 'asked to be called after 6 pm') ->> 'id') is not null$q$, tests.tid('a'))), 'true', 'F1: a staff note is made');
select is(pg_temp.st('s_support', format($q$select (public.admin_ticket_create(%L, 'Printer question', 'phone', 'urgent', null) ->> 'status')$q$, tests.tid('a'))), 'open', 'F2: a ticket is made');
select is(pg_temp.st('s_support', format($q$select (select string_agg(distinct i ->> 'kind', ',' order by i ->> 'kind') from jsonb_array_elements(public.admin_business_timeline(%L, %L, 50) -> 'items') i)$q$, tests.tid('a'), (select j ->> 'access_id' from acc))), 'call,note,ticket', 'F3: calls, the note and the ticket are on one timeline');
select is(pg_temp.st('s_support', format($q$select (public.admin_business_timeline(%L, %L, 2) -> 'next') is not null$q$, tests.tid('a'), (select j ->> 'access_id' from acc))), 'true', 'F4: paging');
select is(pg_temp.st('s_support', format($q$select (public.admin_business_timeline(%L, %L, 2) -> 'items')::text like '%%PRIVATE WORDS%%'$q$, tests.tid('a'), (select j ->> 'access_id' from acc))), 'false', 'F5: never a call summary');
select is(pg_temp.st('s_support', format($q$select public.admin_business_timeline(%L, %L, 2, now(), 'bogus')::text$q$, tests.tid('a'), (select j ->> 'access_id' from acc))), 'ERR:22023', 'F6: a marker has a shape');

-- G. respond-by
select ok((select respond_by - created_at between interval '59 minutes' and interval '61 minutes' from admin.support_tickets where subject = 'Printer question'), 'G1: an urgent ticket is due in 1 hour');
select ok(pg_temp.st('s_support', format($q$select (public.admin_ticket_get(%L) ->> 'respond_in_minutes')$q$, (select id from admin.support_tickets where subject = 'Printer question')))::int between 55 and 60, 'G2: the thread shows the minutes left');
select is(pg_temp.st('s_support', format($q$select (public.admin_ticket_reply(%L, 'We are looking at it', 'reply') ->> 'respond_in_minutes') is null$q$, (select id from admin.support_tickets where subject = 'Printer question'))), 'true', 'G2b: once we have answered (waiting for the shop) there is no countdown');
update admin.support_tickets set status = 'open' where subject = 'Printer question';
select ok((select respond_by between now() + interval '59 minutes' and now() + interval '61 minutes' from admin.support_tickets where subject = 'Printer question'), 'G2c: when the shop writes again (the ticket is open again) the clock starts again');
select is(pg_temp.st('s_support', format($q$select (public.admin_ticket_status(%L, 'closed') ->> 'respond_in_minutes') is null$q$, (select id from admin.support_tickets where subject = 'Printer question'))), 'true', 'G3: a closed ticket has no deadline');
update admin.support_tickets set priority = 'normal' where subject = 'Printer question';
select ok((select respond_by - created_at between interval '23 hours 59 minutes' and interval '24 hours 1 minute' from admin.support_tickets where subject = 'Printer question'), 'G4: a changed priority moves the time');

select * from finish();
rollback;
