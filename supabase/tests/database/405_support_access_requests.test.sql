-- Support asks to look (migration 20261231998200): staff ask with a reason when the workspace turned "Require my OK" on; the Owner sees it, allows (the 30-minute approval) or says not now; Today carries it;
-- everything is in the logs; nobody else may see or decide. Real functions, rolled back.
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
create function pg_temp.today_asks(p_user text, p_tenant text) returns text language plpgsql as $$
begin
  return tests.scalar_as(tests.uid(p_user), format($q$select (select count(*) from jsonb_array_elements(public.today_summary(%L) -> 'needs_you') e where e ->> 'kind' = 'support_asks')::text$q$, tests.tid(p_tenant)));
exception when others then return 'ERR:' || sqlstate;
end $$;

-- A. what exists and who can call it
select is((select count(*) from pg_proc p where p.pronamespace = 'public'::regnamespace and p.proname in ('admin_access_request', 'support_access_requests', 'support_access_decide') and p.prosecdef and p.proconfig @> array['search_path=""'] and not has_function_privilege('anon', p.oid, 'execute')), 3::bigint, 'A1 three security-definer functions, closed to a stranger');
select is(has_table_privilege('authenticated', 'admin.access_requests', 'select'), false, 'A2 the table is closed to clients');

-- B. staff ask
select is((pg_temp.page('s_support', format($q$select public.admin_access_request(%L, 'Please look at the billing page')::text$q$, tests.tid('a')))::jsonb) ->> 'requested', 'false', 'B1 the workspace never asked to be asked: nothing is requested');
select is((select count(*) from admin.access_requests), 0::bigint, 'B2 and no row was made');
insert into admin.tenant_support_settings (tenant_id, require_ok) values (tests.tid('a'), true) on conflict (tenant_id) do update set require_ok = true;
select is(pg_temp.page('a_owner', format($q$select public.admin_access_request(%L, 'Please look at the billing page')::text$q$, tests.tid('a'))), 'ERR:SM941', 'B3 a workspace Owner is not staff');
select is(pg_temp.page('s_finance', format($q$select public.admin_access_request(%L, 'Please look at the billing page')::text$q$, tests.tid('a'))), 'ERR:42501', 'B4 finance staff may not ask');
select is(pg_temp.st('s_support', 'aal1', 'sess-s_support-0001', format($q$select public.admin_access_request(%L, 'Please look at the billing page')::text$q$, tests.tid('a'))), 'ERR:SM942', 'B5 staff without the second factor are refused');
select is(pg_temp.page('s_support', format($q$select public.admin_access_request(%L, 'no')::text$q$, tests.tid('a'))), 'ERR:SM946', 'B6 a reason of a few words is needed');
select is(pg_temp.page('s_support', format($q$select public.admin_access_request(%L, 'Please look at the billing page')::text$q$, gen_random_uuid())), 'ERR:23503', 'B7 an unknown workspace is not found');
select is((select count(*) from admin.access_requests), 0::bigint, 'B8 no refusal made a row');
select is((pg_temp.page('s_support', format($q$select public.admin_access_request(%L, 'Please look at the billing page')::text$q$, tests.tid('a')))::jsonb) ->> 'requested', 'true', 'B9 a request is made');
select is((pg_temp.page('s_owner', format($q$select public.admin_access_request(%L, 'A second try')::text$q$, tests.tid('a')))::jsonb) ->> 'id', (select id::text from admin.access_requests), 'B10 asking again while one is open answers the open one');
select is((select count(*) from admin.access_requests), 1::bigint, 'B11 still one row');
select is((select count(*) from admin.audit where action = 'access' and tenant_id = tests.tid('a')), 1::bigint, 'B12 the ask is in the staff log once');
select is((select count(*) from public.audit_events where tenant_id = tests.tid('a') and action = 'support_access.requested'), 1::bigint, 'B13 and in the workspace''s own activity log');

-- C. the Owner sees it
select is(jsonb_array_length(pg_temp.page('a_owner', format($q$select (public.support_access_requests(%L) -> 'items')::text$q$, tests.tid('a')))::jsonb), 1, 'C1 the Owner sees the open request');
select is((pg_temp.page('a_owner', format($q$select (public.support_access_requests(%L) -> 'items' -> 0)::text$q$, tests.tid('a')))::jsonb) ->> 'reason', 'Please look at the billing page', 'C2 with the reason');
select is(pg_temp.page('a_admin', format($q$select public.support_access_requests(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'C3 an Admin does not (the Owner decides who looks at the account)');
select is(pg_temp.page('b_owner', format($q$select public.support_access_requests(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'C4 another workspace''s Owner does not');
select is(pg_temp.today_asks('a_owner', 'a'), '1', 'C5 Today shows the Owner one "support asks" item');
select is(pg_temp.today_asks('a_admin', 'a'), '0', 'C6 and nobody else');

-- D. the Owner decides
select is(pg_temp.page('a_admin', format($q$select public.support_access_decide(%L, %L, true)::text$q$, tests.tid('a'), (select id from admin.access_requests))), 'ERR:42501', 'D1 an Admin cannot decide');
select is(pg_temp.page('b_owner', format($q$select public.support_access_decide(%L, %L, true)::text$q$, tests.tid('a'), (select id from admin.access_requests))), 'ERR:42501', 'D2 neither can another workspace');
select is(pg_temp.page('a_owner', format($q$select public.support_access_decide(%L, %L, true)::text$q$, tests.tid('b'), (select id from admin.access_requests))), 'ERR:42501', 'D3 the Owner of A cannot decide in workspace B (not the Owner there)');
select is(pg_temp.page('a_owner', format($q$select public.support_access_decide(%L, %L, true)::text$q$, tests.tid('a'), gen_random_uuid())), 'ERR:23503', 'D3b an unknown request is not found');
select is((select count(*) from admin.access_approvals where tenant_id = tests.tid('a') and expires_at > now()), 0::bigint, 'D4 nothing is approved yet');
select is((pg_temp.page('a_owner', format($q$select public.support_access_decide(%L, %L, true)::text$q$, tests.tid('a'), (select id from admin.access_requests)))::jsonb) ->> 'decided', 'allowed', 'D5 the Owner allows');
select is((select count(*) from admin.access_approvals where tenant_id = tests.tid('a') and expires_at > now() and expires_at < now() + interval '31 minutes'), 1::bigint, 'D6 the same 30-minute approval support_access_approve writes');
select is(pg_temp.today_asks('a_owner', 'a'), '0', 'D7 the Today item is gone');
select is(pg_temp.page('a_owner', format($q$select public.support_access_decide(%L, %L, true)::text$q$, tests.tid('a'), (select id from admin.access_requests))), 'ERR:23503', 'D8 a request is decided once');
select is((select count(*) from public.audit_events where tenant_id = tests.tid('a') and action = 'support_access.approved'), 1::bigint, 'D9 the Owner''s yes is in the activity log');
select is(jsonb_typeof(pg_temp.page('s_support', format($q$select public.admin_access_open(%L, 'profile', 'customer_asked', 'asked in the app')::text$q$, tests.tid('a')))::jsonb -> 'access_id'), 'string', 'D10 and support can now open the business (no SM945)');

-- E. not now, and a request that runs out
select is((pg_temp.page('s_support', format($q$select public.admin_access_request(%L, 'Another look')::text$q$, tests.tid('a')))::jsonb) ->> 'requested', 'true', 'E1 support asks again after an answer');
select is((pg_temp.page('a_owner', format($q$select public.support_access_decide(%L, %L, false)::text$q$, tests.tid('a'), (select id from admin.access_requests where state = 'open')))::jsonb) ->> 'decided', 'declined', 'E2 the Owner says not now');
select is((select count(*) from admin.access_requests where state = 'declined'), 1::bigint, 'E3 the row says declined');
select is((pg_temp.page('s_support', format($q$select public.admin_access_request(%L, 'One more')::text$q$, tests.tid('a')))::jsonb) ->> 'requested', 'true', 'E4 and support may ask again');
update admin.access_requests set expires_at = now() - interval '1 minute' where state = 'open';
select is(jsonb_array_length(pg_temp.page('a_owner', format($q$select (public.support_access_requests(%L) -> 'items')::text$q$, tests.tid('a')))::jsonb), 0, 'E5 a request that ran out is no longer shown');
select is(pg_temp.today_asks('a_owner', 'a'), '0', 'E6 and not in Today');
select is((pg_temp.page('s_support', format($q$select public.admin_access_request(%L, 'After it ran out')::text$q$, tests.tid('a')))::jsonb) ->> 'requested', 'true', 'E7 asking after it ran out makes a fresh one (the old one is closed)');

select * from finish();
rollback;
