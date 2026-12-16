-- The notice board (migration 20261231998150): staff (owner, support) write and end short notices; the sign-in page reads the live ones with no sign-in; a workspace's members also read the ones addressed to it.
-- Real functions, rolled back.
begin;
select no_plan();
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_owner', 's_support', 's_finance']) n;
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

delete from ops.notices;

-- A. what the functions are
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname in ('admin_notices_list', 'admin_notice_create', 'admin_notice_end', 'public_notices', 'tenant_notices')
  and p.prosecdef and p.proconfig @> array['search_path=""']), 5::bigint, 'A1 five security-definer functions with an empty search path');
select is((select count(*) from pg_proc p where p.proname in ('admin_notices_list', 'admin_notice_create', 'admin_notice_end', 'tenant_notices') and not has_function_privilege('anon', p.oid, 'execute')), 4::bigint, 'A2 the staff and member functions are closed to a stranger');
select is((select has_function_privilege('anon', 'public.public_notices()', 'execute')), true, 'A3 the sign-in page may read the public ones');
select is(has_table_privilege('authenticated', 'ops.notices', 'select') or has_table_privilege('anon', 'ops.notices', 'select'), false, 'A4 the table itself stays closed to every client');
select is((select position('admin.staff_check' in p.prosrc) > 0 from pg_proc p where p.proname = 'admin_notice_create'), true, 'A5 a write checks staff first');

-- B. who may write
select is(pg_temp.page('anon', $q$select public.admin_notices_list()::text$q$), 'ERR:42501', 'B1 a stranger cannot list');
select is(pg_temp.page('a_owner', $q$select public.admin_notices_list()::text$q$), 'ERR:SM941', 'B2 a workspace Owner is not staff');
select is(pg_temp.page('s_finance', $q$select public.admin_notices_list()::text$q$), 'ERR:42501', 'B3 finance staff may not');
select is(pg_temp.st('s_support', 'aal1', 'sess-s_support-0001', $q$select public.admin_notices_list()::text$q$), 'ERR:SM942', 'B4 staff without the second factor are refused');
select is(pg_temp.page('a_owner', format($q$select public.admin_notice_create('info', 'all', null, now(), now() + interval '1 hour', '{"en":"Hello there"}'::jsonb)::text$q$)), 'ERR:SM941', 'B5 a workspace Owner cannot write one');
select is((select count(*) from ops.notices), 0::bigint, 'B6 no refusal made a notice');

-- C. the rules of a notice
select is(pg_temp.page('s_support', $q$select public.admin_notice_create('info', 'all', null, now(), now() - interval '1 hour', '{"en":"Hello there"}'::jsonb)::text$q$), 'ERR:22023', 'C1 it cannot end in the past');
select is(pg_temp.page('s_support', $q$select public.admin_notice_create('info', 'all', null, now(), now() + interval '31 days', '{"en":"Hello there"}'::jsonb)::text$q$), 'ERR:22023', 'C2 it is at most 30 days long');
select is(pg_temp.page('s_support', $q$select public.admin_notice_create('alarm', 'all', null, now(), now() + interval '1 hour', '{"en":"Hello there"}'::jsonb)::text$q$), 'ERR:22023', 'C3 only info, maintenance or incident');
select is(pg_temp.page('s_support', $q$select public.admin_notice_create('info', 'all', null, now(), now() + interval '1 hour', '{"en":"no"}'::jsonb)::text$q$), 'ERR:22023', 'C4 the text is at least 3 characters');
select is(pg_temp.page('s_support', $q$select public.admin_notice_create('info', 'all', null, now(), now() + interval '1 hour', '{"te":"హలో హలో"}'::jsonb)::text$q$), 'ERR:22023', 'C5 English is required');
select is(pg_temp.page('s_support', $q$select public.admin_notice_create('info', 'selected', null, now(), now() + interval '1 hour', '{"en":"Hello there"}'::jsonb)::text$q$), 'ERR:22023', 'C6 a chosen audience names workspaces');
select is(pg_temp.page('s_support', format($q$select public.admin_notice_create('info', 'selected', array[%L]::uuid[], now(), now() + interval '1 hour', '{"en":"Hello there"}'::jsonb)::text$q$, '00000000-0000-4000-8000-0000000000ff')), 'ERR:22023', 'C7 and each one must exist');
select is((select count(*) from ops.notices), 0::bigint, 'C8 none of those made a notice');

-- D. staff write; the staff log has it
select is((pg_temp.page('s_support', $q$select public.admin_notice_create('maintenance', 'all', null, now() - interval '1 minute', now() + interval '1 hour', '{"en":"Planned maintenance tonight","te":"ఈ రాత్రి నిర్వహణ"}'::jsonb)::text$q$)::jsonb) ->> 'state', 'live', 'D1 a notice that has started is live');
select is((pg_temp.page('s_owner', $q$select public.admin_notice_create('info', 'all', null, now() + interval '1 day', now() + interval '2 days', '{"en":"A later notice"}'::jsonb)::text$q$)::jsonb) ->> 'state', 'scheduled', 'D2 one that starts later is scheduled');
select is(pg_temp.page('s_support', format($q$select (public.admin_notice_create('incident', 'selected', array[%L]::uuid[], now() - interval '1 minute', now() + interval '1 hour', '{"en":"A problem for workspace A"}'::jsonb)::jsonb ->> 'audience')$q$, tests.tid('a'))), 'selected', 'D3 an incident for one workspace');
select is((select count(*) from admin.audit where action = 'notice_create'), 3::bigint, 'D4 each write is in the staff log');

-- E. who reads what
select is((pg_temp.page('anon', $q$select public.public_notices()::text$q$)::jsonb -> 'items' -> 0 -> 'text') ->> 'en', 'Planned maintenance tonight', 'E1 the sign-in page sees the live one for everyone');
select is(jsonb_array_length(pg_temp.page('anon', $q$select public.public_notices()::text$q$)::jsonb -> 'items'), 1, 'E2 and only that one: not the later one, not the one for a workspace');
select is(jsonb_array_length(pg_temp.page('a_viewer', format($q$select public.tenant_notices(%L)::text$q$, tests.tid('a')))::jsonb -> 'items'), 2, 'E3 a member of A sees the one for everyone and the one addressed to A');
select is((pg_temp.page('a_viewer', format($q$select public.tenant_notices(%L)::text$q$, tests.tid('a')))::jsonb -> 'items' -> 0) ->> 'kind', 'incident', 'E4 an incident comes first');
select is(jsonb_array_length(pg_temp.page('b_owner', format($q$select public.tenant_notices(%L)::text$q$, tests.tid('b')))::jsonb -> 'items'), 1, 'E5 a member of B sees only the one for everyone');
select is(pg_temp.page('b_owner', format($q$select public.tenant_notices(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'E6 and may not ask for A');
select is(pg_temp.page('anon', format($q$select public.tenant_notices(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'E7 a stranger may not ask for any');
select is(pg_temp.page('a_viewer', $q$select (public.public_notices()::jsonb -> 'items' -> 0)::text$q$) !~ '(tenant_ids|created_by|audience|starts_at)', true, 'E8 a reader never sees the audience, the author or the staff fields');

-- F. end now
select is(pg_temp.page('s_support', format($q$select (public.admin_notice_end(%L)::jsonb ->> 'state')$q$, (select id from ops.notices where text_en = 'Planned maintenance tonight'))), 'ended', 'F1 end now ends it');
select is(jsonb_array_length(pg_temp.page('anon', $q$select public.public_notices()::text$q$)::jsonb -> 'items'), 0, 'F2 and the sign-in page no longer shows it');
select is(pg_temp.page('s_support', format($q$select public.admin_notice_end(%L)::text$q$, (select id from ops.notices where text_en = 'Planned maintenance tonight'))), 'ERR:23503', 'F3 it cannot be ended twice');
select is(pg_temp.page('a_owner', format($q$select public.admin_notice_end(%L)::text$q$, (select id from ops.notices where text_en = 'A later notice'))), 'ERR:SM941', 'F4 a workspace Owner cannot end one');
select is((select count(*) from admin.audit where action = 'notice_end'), 1::bigint, 'F5 the end is in the staff log once');
select is((pg_temp.page('s_owner', $q$select public.admin_notices_list()::text$q$)::jsonb -> 'items' -> 0) ->> 'state' in ('ended', 'live', 'scheduled'), true, 'F6 staff list every notice with its state');

select * from finish();
rollback;
