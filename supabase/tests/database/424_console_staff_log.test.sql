-- Staff console "Staff and the log" (migration 20261231998500): a staff member's role, the staff log's filters and its CSV export, and the staff-log row of the stuck-refund release.
-- Real functions, rolled back.
begin;
select no_plan();
update admin.step_up_settings set required = true;   -- (14 Dec 2026) these tests prove the step-up itself: it is off by default, on here
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['hook', 's_owner', 's_support', 's_finance', 's_viewer', 's_help']) n;
select app.operator_register_billing_webhook('hook@staff.test');
select app.operator_register_staff('s_owner@staff.test', 'Gowtham R', 'owner');
select app.operator_register_staff('s_support@staff.test', 'Anu Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');
select app.operator_register_staff('s_viewer@staff.test', 'Vik Viewer', 'viewer');
select app.operator_register_staff('s_help@staff.test', 'Hari Help', 'support');

-- a member's or a server's call (as in 412)
create function pg_temp.mc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal1'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
-- a staff call with a fresh authenticator code (p_age seconds old); returns the text of the answer or ERR:<state>
create function pg_temp.sc(p_user text, p_age integer, p_sql text) returns text language plpgsql as $$
declare v text;
begin
  perform set_config('request.jwt.claims', json_build_object('sub', tests.uid(p_user), 'role', 'authenticated', 'aal', 'aal2', 'session_id', 'sess-' || p_user || '-0001',
    'amr', json_build_array(json_build_object('method', 'password', 'timestamp', extract(epoch from now())::bigint - 9000), json_build_object('method', 'totp', 'timestamp', extract(epoch from now())::bigint - p_age)))::text, true);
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
create function pg_temp.n(p_json text) returns text language sql as $$ select case when p_json like 'ERR:%' then p_json else jsonb_array_length((p_json::jsonb) -> 'items')::text end $$;

-- O. what the functions are
select is((select count(*) from pg_proc p where p.pronamespace = 'public'::regnamespace
            and p.proname in ('admin_staff_role_set', 'admin_audit_list', 'admin_audit_export', 'admin_topup_refund_release')
            and p.prosecdef and p.proconfig @> array['search_path=""'] and p.provolatile = 'v'
            and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 4::bigint,
          'O1: four security-definer, volatile functions, signed-in callers only');
select is((select count(*) from pg_proc p where p.pronamespace = 'public'::regnamespace and p.proname = 'admin_audit_list'), 1::bigint, 'O2: one admin_audit_list (no overload: admin_audit_list() stays unambiguous)');

-- A. a staff member's role: owner, the person's name, a fresh code; never the owner, never yourself; their console sessions end
select pg_temp.sc('s_support', 10, 'select public.admin_me()::text');   -- support has a console session
select is((select count(*) from admin.sessions where staff_id = tests.uid('s_support')), 1::bigint, 'A0 (setup) support is signed in to the console');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_staff_role_set(%L, 'finance', 'other', 'moves to billing work', 'Anu Support')::text$q$, tests.uid('s_support'))), 'ERR:42501', 'A1: only the owner');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_staff_role_set(%L, 'finance', 'other', 'moves to billing work', 'anu')::text$q$, tests.uid('s_support'))), 'ERR:SM901', 'A2: the person''s exact name');
select is(pg_temp.sc('s_owner', 600, format($q$select public.admin_staff_role_set(%L, 'finance', 'other', 'moves to billing work', 'Anu Support')::text$q$, tests.uid('s_support'))), 'ERR:SM948', 'A3: a fresh code');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_staff_role_set(%L, 'owner', 'other', 'moves to billing work', 'Anu Support')::text$q$, tests.uid('s_support'))), 'ERR:22023', 'A4: never made the owner');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_staff_role_set(%L, 'viewer', 'other', 'a quieter role', 'Gowtham R')::text$q$, tests.uid('s_owner'))), 'ERR:SM907', 'A5: never yourself');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_staff_role_set(%L, 'finance', 'other', 'moves to billing work', 'x')::text$q$, gen_random_uuid())), 'ERR:23503', 'A6: an unknown staff member');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_staff_role_set(%L, 'finance', 'other', 'x', 'Anu Support')::text$q$, tests.uid('s_support'))), 'ERR:SM946', 'A7: a reason');
select is((select role from admin.staff where user_id = tests.uid('s_support')), 'support', 'A8: no refusal changed the role');
select is(pg_temp.sc('s_owner', 10, format($q$select (public.admin_staff_role_set(%L, 'finance', 'other', 'moves to billing work', 'Anu Support') ->> 'role')$q$, tests.uid('s_support'))), 'finance', 'A9: the owner changes it');
select is((select role from admin.staff where user_id = tests.uid('s_support')), 'finance', 'A10: the role is finance');
select is((select count(*) from admin.sessions where staff_id = tests.uid('s_support')), 0::bigint, 'A11: their console session ended');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_staff_role_set(%L, 'finance', 'other', 'moves to billing work', 'Anu Support')::text$q$, tests.uid('s_support'))), 'ERR:SM904', 'A12: not twice');
select is((select count(*) from admin.audit a where a.action = 'staff_role' and a.target_kind = 'staff' and a.target_id = tests.uid('s_support')::text and not a.customer_visible and a.tenant_id is null), 1::bigint,
          'A13: one staff-log row, no business sees it');
update admin.staff set active = false where user_id = tests.uid('s_viewer');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_staff_role_set(%L, 'support', 'other', 'came back', 'Vik Viewer')::text$q$, tests.uid('s_viewer'))), 'ERR:SM907', 'A14: not a removed staff member');

-- B. the staff log, filtered (the old calls answer as before)
insert into admin.audit (staff_id, action, tenant_id, at, reason_code, reason_text, target_kind, target_id) values
  (tests.uid('s_owner'), 'credit', tests.tid('a'), now() - interval '3 days', 'other', 'goodwill for a dropped call', 'business', tests.tid('a')::text),
  (tests.uid('s_owner'), 'refund', tests.tid('a'), now() - interval '1 day', 'other', 'unused top-up', 'invoice', 'refund-1'),
  (tests.uid('s_owner'), 'pause', tests.tid('b'), now() - interval '2 hours', 'incident', 'calls looping', 'business', tests.tid('b')::text);
select is(pg_temp.n(pg_temp.sc('s_owner', 10, $q$select public.admin_audit_list(null, null, 100, null, null, array['credit'])::text$q$)), '1', 'B1: by action');
select is(pg_temp.n(pg_temp.sc('s_owner', 10, $q$select public.admin_audit_list(p_actions => array['refund', 'pause', 'credit'], p_from => now() - interval '36 hours', p_to => now() - interval '1 hour')::text$q$)), '2',
          'B2: by action and time (from inclusive, to exclusive), called by name');
select is(pg_temp.n(pg_temp.sc('s_owner', 10, $q$select public.admin_audit_list(p_actions => array['refund', 'pause', 'credit'], p_target_kind => 'invoice')::text$q$)), '1', 'B3: by target kind');
select is(pg_temp.n(pg_temp.sc('s_owner', 10, format($q$select public.admin_audit_list(%L, null, 100, null, null, array['refund', 'pause', 'credit'])::text$q$, tests.tid('b')))), '1', 'B4: with the business filter');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_audit_list(p_actions => array['Not A Word'])::text$q$), 'ERR:22023', 'B5: a filter word is a closed word');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_audit_list(p_from => now(), p_to => now() - interval '1 day')::text$q$), 'ERR:22023', 'B6: from before to');
select cmp_ok(pg_temp.n(pg_temp.sc('s_owner', 10, $q$select public.admin_audit_list(null, null, 100)::text$q$))::integer, '>=', 4, 'B7: the old positional call answers as before');
select cmp_ok(pg_temp.n(pg_temp.sc('s_owner', 10, format($q$select public.admin_audit_list(p_tenant_id => %L, p_staff_id => null, p_limit => 50, p_before_at => null, p_before_id => null)::text$q$, tests.tid('b'))))::integer, '>=', 1,
          'B8: and the old call by name (as the API makes it)');
select is(pg_temp.sc('s_support', 10, $q$select public.admin_audit_list(p_actions => array['credit'])::text$q$), 'ERR:42501', 'B9: the owner only');

-- C. the CSV export: the same filters, the owner only, one staff-log row per export
select is(pg_temp.sc('s_finance', 10, $q$select public.admin_audit_export()::text$q$), 'ERR:42501', 'C1: finance may not');
create temp table ex as select pg_temp.sc('s_owner', 10, $q$select public.admin_audit_export(p_actions => array['refund', 'pause', 'credit'])::text$q$) as t;
select is(pg_temp.n((select t from ex)), '3', 'C2: the filtered rows');
select is((select (t::jsonb ->> 'truncated') from ex), 'false', 'C3: not cut short');
select is((select array(select jsonb_object_keys(t::jsonb -> 'items' -> 0) order by 1) from ex),
          array['action', 'at', 'customer_visible', 'id', 'reason_code', 'reason_text', 'scope', 'staff_id', 'staff_name', 'target_id', 'target_kind', 'tenant_id'], 'C4: the fields of the list, nothing more');
select is((select count(*) from admin.audit a where a.action = 'audit' and a.target_id = 'export' and a.staff_id = tests.uid('s_owner')), 1::bigint, 'C5: one staff-log row for the export');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_audit_export(p_target_kind => 'Bad')::text$q$), 'ERR:22023', 'C6: the same closed filter words');

-- D. the stuck-refund release writes the staff-log row, with the reason, in the same transaction as the release
select pg_temp.mc('hook', format('select public.pricing_order_create(%L, %L, ''topup'', %s, null, null)::text', tests.tid('a'), 'order_SL0000001', 100000));
select pg_temp.mc('hook', format('select public.pricing_order_settle(%L, %L, %L, %s)::text', tests.tid('a'), 'order_SL0000001', 'pay_SL0000001', '118000'));
select pg_temp.sc('s_finance', 10, format('select public.admin_topup_refund_begin(%L, %L, %L, %L, %L)::text', tests.tid('a'), 'order_SL0000001', 'customer_asked', 'practice top-up', 'sl-refund-key-01'));
select is((select status from pricing.refunds where idem_key = 'sl-refund-key-01'), 'pending', 'D0 (setup) a pending refund');
create function pg_temp.rel(p_user text, p_text text) returns text language sql as $$
  select pg_temp.sc(p_user, 10, format('select public.admin_topup_refund_release(%L, %L, %L)::text', (select id from pricing.refunds where idem_key = 'sl-refund-key-01'), 'billing_dispute', p_text)) $$;
select is(pg_temp.rel('s_help', 'the provider never saw it'), 'ERR:42501', 'D1: support may not (s_support is finance since A9)');
select is(pg_temp.rel('s_finance', ''), 'ERR:SM946', 'D2: a reason');
select is((select status from pricing.refunds where idem_key = 'sl-refund-key-01'), 'pending', 'D3: no refusal released it');
select is((pg_temp.rel('s_finance', 'Cashfree has no such refund after two hours')::jsonb ->> 'status'), 'failed', 'D4: finance releases it');
select is((select status from pricing.refunds where idem_key = 'sl-refund-key-01'), 'failed', 'D5: the refund is closed as failed (it can be made again)');
select is((select count(*) from admin.audit a where a.action = 'refund' and a.staff_id = tests.uid('s_finance') and a.reason_code = 'billing_dispute' and a.reason_text like 'Released a refund%Cashfree has no such refund after two hours'
            and a.tenant_id = tests.tid('a')), 1::bigint, 'D6: one staff-log row with the reason');
select is((pg_temp.rel('s_finance', 'again by mistake')::jsonb ->> 'replayed'), 'true', 'D7: a second release changes nothing');
select is((select count(*) from admin.audit a where a.action = 'refund' and a.reason_code = 'billing_dispute'), 1::bigint, 'D8: and writes no second row');
select is(pg_temp.sc('s_finance', 10, format('select public.admin_topup_refund_release(%L, %L, %L)::text', gen_random_uuid(), 'billing_dispute', 'no such refund')), 'ERR:23503', 'D9: an unknown refund');

select * from finish();
rollback;
