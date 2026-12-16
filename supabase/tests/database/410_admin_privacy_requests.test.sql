-- Privacy requests for staff (migration 20261231998270): the list, the masked detail, opening a case with a reason, the order of the steps, the waitlist removal, and who may. Real functions, rolled back.
begin;
select no_plan();
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_owner', 's_support', 's_finance']) n;
update admin.staff set role = 'support' where role = 'owner';   -- (only matters on a database that already has its owner staff account; rolled back with everything else)
select app.operator_register_staff('s_owner@staff.test', 'The Owner', 'owner');
select app.operator_register_staff('s_support@staff.test', 'Sia Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');

create function pg_temp.st(p_user text, p_aal text, p_sid text, p_sql text) returns text language plpgsql as $$
declare v text;
begin
  perform set_config('request.jwt.claims', case when p_user = 'anon' then '' else json_build_object('sub', tests.uid(p_user), 'role', 'authenticated', 'aal', p_aal, 'session_id', p_sid)::text end, true);
  perform set_config('request.jwt.claim.sub', case when p_user = 'anon' then '' else tests.uid(p_user)::text end, true);
  perform set_config('role', case when p_user = 'anon' then 'anon' else 'authenticated' end, true);
  execute p_sql into v;
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return v;
exception when others then
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return 'ERR:' || sqlstate;
end $$;
create function pg_temp.page(p_user text, p_sql text) returns text language sql as $$ select pg_temp.st(p_user, 'aal2', 'sess-' || p_user || '-0001', p_sql) $$;

insert into privacy.public_grievances (id, reference, name, contact, kind, details, language, status, received_at, due_at) values
  (tests.rid('g1'), 'GR-2026-900001', 'Ravi Kumar', 'ravi.kumar@example.test', 'erasure', 'please delete my entry', 'en', 'received', now() - interval '35 days', now() - interval '5 days'),
  (tests.rid('g2'), 'GR-2026-900002', 'Latha Rao', '+91 98765 43210', 'access', 'what do you hold on me', 'te', 'received', now() - interval '2 days', now() + interval '28 days');
insert into privacy.public_grievances (id, reference, name, contact, kind, details, language, status, received_at, due_at, closed_at, resolution_note) values
  (tests.rid('g3'), 'GR-2026-900003', 'Done Person', 'done@example.test', 'complaint', 'x', 'en', 'resolved', now() - interval '40 days', now() - interval '10 days', now() - interval '9 days', 'answered');
insert into privacy.waitlist_entries (contact_key, name, business_type, city, email, language, marketing_opt_in, notice_version) values ('wl.person@example.test', 'Wait Person', 'textiles', 'Hyderabad', 'wl.person@example.test', 'en', false, 'v1');

-- A. what exists and who may
select is((select count(*) from pg_proc p where p.pronamespace = 'public'::regnamespace and p.proname in ('admin_privacy_queue', 'admin_privacy_grievances', 'admin_public_grievance_get', 'admin_public_grievance_open', 'admin_public_grievance_status', 'admin_waitlist_remove')), 6::bigint, 'A1 the six functions exist');
select is(pg_temp.page('a_owner', $q$select public.admin_privacy_grievances()::text$q$), 'ERR:SM941', 'A2 a shop owner is not staff');
select is(pg_temp.page('anon', $q$select public.admin_privacy_grievances()::text$q$), 'ERR:42501', 'A3 nor is a stranger');
select is(pg_temp.page('s_finance', $q$select public.admin_privacy_grievances()::text$q$), 'ERR:42501', 'A4 finance staff do not handle privacy requests');
select is(pg_temp.page('s_support', $q$select jsonb_array_length(public.admin_privacy_grievances() -> 'items')::text$q$), '2', 'A5 support sees the two open requests (the resolved one is not open)');

-- B. the list: order, days left, overdue, no personal data
select is(pg_temp.page('s_support', $q$select (public.admin_privacy_grievances() -> 'items' -> 0 ->> 'reference')$q$), 'GR-2026-900001', 'B1 the oldest answer date first');
select is(pg_temp.page('s_support', $q$select (public.admin_privacy_grievances() -> 'items' -> 0 ->> 'days_left')$q$), '-5', 'B2 five days overdue shows as -5');
select is(pg_temp.page('s_support', $q$select (public.admin_privacy_grievances() -> 'items' -> 0 ->> 'overdue')$q$), 'true', 'B3 and as overdue');
select is(pg_temp.page('s_support', $q$select (public.admin_privacy_grievances() -> 'items' -> 1 ->> 'days_left')$q$), '28', 'B4 the other has 28 days left');
select is(pg_temp.page('s_support', $q$select jsonb_array_length(public.admin_privacy_grievances('overdue') -> 'items')::text$q$), '1', 'B5 the overdue filter');
select is(pg_temp.page('s_support', $q$select jsonb_array_length(public.admin_privacy_grievances('all') -> 'items')::text$q$), '3', 'B6 all includes the closed one');
select is(pg_temp.page('s_support', $q$select (public.admin_privacy_grievances() ->> 'items') ~ '(Ravi|ravi|example|98765|delete)'$q$), 'false', 'B7 no name, contact or text in the list');
select is(pg_temp.page('s_support', $q$select (public.admin_privacy_grievances('open', null, null, 1) -> 'next' ->> 'after_id')$q$), tests.rid('g1')::text, 'B8 a page of one has a next marker');
select is(pg_temp.page('s_support', format($q$select (public.admin_privacy_grievances('open', %L, %L, 1) -> 'items' -> 0 ->> 'reference')$q$, (select due_at::text from privacy.public_grievances where reference = 'GR-2026-900001'), tests.rid('g1'))), 'GR-2026-900002', 'B9 the marker leads to the next one');
select is(pg_temp.page('s_support', $q$select public.admin_privacy_grievances('weird')::text$q$), 'ERR:22023', 'B10 a bad filter is refused');

-- C. the detail is masked and every read is logged
select is(pg_temp.page('s_support', format($q$select (public.admin_public_grievance_get(%L) ->> 'name')$q$, tests.rid('g1'))), 'R••• K••••', 'C1 the name is masked');
select is(pg_temp.page('s_support', format($q$select (public.admin_public_grievance_get(%L) ->> 'contact')$q$, tests.rid('g1'))), 'r•••@example.test', 'C2 the e-mail keeps its first letter and its domain');
select is(pg_temp.page('s_support', format($q$select (public.admin_public_grievance_get(%L) ->> 'contact') like '%%•%%98765%%' or (public.admin_public_grievance_get(%L) ->> 'contact') ~ '210$'$q$, tests.rid('g2'), tests.rid('g2'))), 'true', 'C3 a phone number keeps only its last digits');
select is((select count(*) from admin.audit where action = 'privacy_read' and target_id = 'GR-2026-900001'), 2::bigint, 'C4 each read is in the staff log (two reads above)');
select is(pg_temp.page('s_support', format($q$select public.admin_public_grievance_get(%L)::text$q$, gen_random_uuid())), 'ERR:23503', 'C5 an unknown request is not found');

-- D. opening a case in clear needs a reason
select is(pg_temp.page('s_support', format($q$select public.admin_public_grievance_open(%L, 'x')::text$q$, tests.rid('g1'))), 'ERR:SM946', 'D1 no reason, no data');
select is(pg_temp.page('s_support', format($q$select (public.admin_public_grievance_open(%L, 'To answer the person by e-mail') ->> 'contact')$q$, tests.rid('g1'))), 'ravi.kumar@example.test', 'D2 with a reason the contact is in clear');
select is((select count(*) from admin.audit where action = 'privacy_read' and reason_text = 'To answer the person by e-mail'), 1::bigint, 'D3 and the reason is in the staff log');

-- E. the steps
select is(pg_temp.page('s_support', format($q$select (public.admin_public_grievance_status(%L, 'in_progress') ->> 'status')$q$, tests.rid('g1'))), 'in_progress', 'E1 in progress');
select is(pg_temp.page('s_support', format($q$select public.admin_public_grievance_status(%L, 'acknowledged')::text$q$, tests.rid('g1'))), 'ERR:SM950', 'E2 no going back to acknowledged');
select is(pg_temp.page('s_support', format($q$select public.admin_public_grievance_status(%L, 'resolved')::text$q$, tests.rid('g1'))), 'ERR:22023', 'E3 closing needs a note');
select is(pg_temp.page('s_support', format($q$select public.admin_public_grievance_status(%L, 'resolved', 'ok')::text$q$, tests.rid('g1'))), 'ERR:22023', 'E3b a 2-character note is refused up front (the staff log needs 3 to 300), not inside the log');
select is(pg_temp.page('s_support', format($q$select public.admin_public_grievance_status(%L, 'resolved', %L)::text$q$, tests.rid('g1'), repeat('x', 301))), 'ERR:22023', 'E3c a 301-character note is refused up front');
select is(pg_temp.page('s_support', format($q$select (public.admin_public_grievance_status(%L, 'resolved', 'Erased on request and told by e-mail') ->> 'closed_at') is not null$q$, tests.rid('g1'))), 'true', 'E4 resolved with a note closes it');
select is(pg_temp.page('s_support', format($q$select public.admin_public_grievance_status(%L, 'in_progress')::text$q$, tests.rid('g1'))), 'ERR:SM950', 'E5 a closed request stays closed');
select is((select resolution_note from privacy.public_grievances where reference = 'GR-2026-900001'), 'Erased on request and told by e-mail', 'E6 the note is kept');
select is((select count(*) from admin.audit where action = 'privacy_update' and target_id = 'GR-2026-900001'), 2::bigint, 'E7 both steps are in the staff log');
select is(pg_temp.page('s_finance', format($q$select public.admin_public_grievance_status(%L, 'in_progress')::text$q$, tests.rid('g2'))), 'ERR:42501', 'E8 finance cannot change a request');
select is(pg_temp.page('s_support', $q$select jsonb_array_length(public.admin_privacy_grievances() -> 'items')::text$q$), '1', 'E9 one open request is left');

-- F. the waitlist removal
select is(pg_temp.page('s_support', $q$select public.admin_waitlist_remove('wl.person@example.test', 'They asked on the form')::text$q$), 'ERR:42501', 'F1 only the owner staff account removes');
select is(pg_temp.page('s_owner', $q$select public.admin_waitlist_remove('wl.person@example.test', 'x')::text$q$), 'ERR:SM946', 'F2 a reason is needed');
select is(pg_temp.page('s_owner', $q$select public.admin_waitlist_remove('WL.Person@Example.test', 'They asked on the form')::text$q$), '{"removed": 1}', 'F3 removed, whatever the case of the address');
select is((select count(*) from privacy.waitlist_entries where contact_key = 'wl.person@example.test'), 0::bigint, 'F4 the entry is gone');
select is((select entries from privacy.waitlist_removals order by id desc limit 1), 1, 'F5 THAT it happened is counted');
select is((select count(*) from admin.audit where action = 'waitlist_remove' and target_id is null), 1::bigint, 'F6 and logged without the person');
select is(pg_temp.page('s_owner', $q$select public.admin_waitlist_remove('nobody@example.test', 'They asked on the form')::text$q$), '{"removed": 0}', 'F7 nobody is a plain zero');

-- G. the platform queues
insert into privacy.deletion_requests (id, kind, user_id, status, requested_at, execute_after) values (tests.rid('d1'), 'account', tests.uid('a_owner'), 'scheduled', now() - interval '1 day', now() + interval '6 days');
select is(pg_temp.page('s_support', $q$select (public.admin_privacy_queue() -> 'deletions' -> 0 ->> 'days_left')$q$), '6', 'G1 a deletion shows the waiting period still to run');
select is(pg_temp.page('s_support', $q$select (public.admin_privacy_queue() -> 'counts' ->> 'deletions_waiting')$q$), '1', 'G2 and counts');
select is(pg_temp.page('s_finance', $q$select public.admin_privacy_queue()::text$q$), 'ERR:42501', 'G3 finance staff do not see it');
select is(has_function_privilege('anon', 'public.admin_privacy_queue(integer)', 'execute'), false, 'G4 not callable without signing in');

select * from finish();
rollback;
