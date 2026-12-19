-- Staff console profile correction (migration 20261231998480): name, town, GSTIN and billing details on the owner's request; the same rows as the shop's own functions. Real functions, rolled back.
begin;
select no_plan();
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_owner', 's_support', 's_finance']) n;
select app.operator_register_staff('s_owner@staff.test', 'Gowtham R', 'owner');
select app.operator_register_staff('s_support@staff.test', 'Anu Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');

-- a call with a second factor entered p_age seconds ago and a recent sign-in (the shop's own functions ask for one); returns the text of the answer or ERR:<state>
create function pg_temp.sc(p_user text, p_age integer, p_sql text) returns text language plpgsql as $$
declare v text;
begin
  perform set_config('request.jwt.claims', json_build_object('sub', tests.uid(p_user), 'role', 'authenticated', 'aal', 'aal2', 'session_id', 'sess-' || p_user || '-0001',
    'amr', json_build_array(json_build_object('method', 'password', 'timestamp', extract(epoch from now())::bigint - 60), json_build_object('method', 'totp', 'timestamp', extract(epoch from now())::bigint - p_age)))::text, true);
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
create function pg_temp.fix(p_user text, p_patch text, p_text text default 'The owner asked us on the phone', p_tenant text default 'a') returns text language sql as $$
  select pg_temp.sc(p_user, 10, format($q$select public.admin_profile_fix(%L, %L::jsonb, 'customer_asked', %L)::text$q$, tests.tid(p_tenant), p_patch, p_text))
$$;
create function pg_temp.state(p_tenant text) returns text language sql as $$
  select t.name || '|' || coalesce(p.town, '-') || '|' || coalesce(b.gstin, '-') || '|' || coalesce(b.legal_name, '-') || '|' || coalesce(b.billing_pin, '-')
    from public.tenants t left join workspace.profiles p on p.tenant_id = t.id left join public.business_profile b on b.tenant_id = t.id where t.id = tests.tid(p_tenant)
$$;
create temp table before_a as select pg_temp.state('a') as s;

-- A. who may, the reason, the closed keys
select is(pg_temp.fix('s_finance', '{"name": "Lakshmi Silks"}'), 'ERR:42501', 'A1: finance may not');
select is(pg_temp.fix('a_owner', '{"name": "Lakshmi Silks"}'), 'ERR:SM941', 'A2: a shop owner uses the shop''s own settings, not this');
select is(pg_temp.fix('s_support', '{"name": "Lakshmi Silks"}', 'x'), 'ERR:SM946', 'A3: a reason');
select is(pg_temp.fix('s_support', '{"type": "salon"}'), 'ERR:22023', 'A4: the business type is not here (P2)');
select is(pg_temp.fix('s_support', '{"name": "Lakshmi Silks", "phone": "+00 90000 20001"}'), 'ERR:22023', 'A5: any other key is refused, with the good ones');
select is(pg_temp.fix('s_support', '{}'), 'ERR:22023', 'A6: nothing to change');
select is(pg_temp.fix('s_support', '{"gstin": "27AAPFU0939F1ZW"}'), 'ERR:22023', 'A7: a GSTIN with a wrong check character is refused');
select is(pg_temp.fix('s_support', '{"gstin": 27}'), 'ERR:22023', 'A8: a GSTIN is text');
select is(pg_temp.fix('s_support', '{"billing": {"legal_name": "Lakshmi Silks Pvt Ltd", "address": "12 Brodipet", "city": "Guntur", "state_code": "37"}}'), 'ERR:22023', 'A9: billing is all five fields at once');
select is(pg_temp.fix('s_support', '{"billing": {"legal_name": "L S", "address": "12 Brodipet", "city": "Guntur", "state_code": "37", "pin": "522002", "gstin": "x"}}'), 'ERR:22023', 'A10: no other billing key');
select is(pg_temp.fix('s_support', '{"billing": "Guntur"}'), 'ERR:22023', 'A11: billing is an object');
select is(pg_temp.fix('s_support', '{"billing": {"legal_name": "L S", "address": "12 Brodipet", "city": "Guntur", "state_code": "40", "pin": "522002"}}'), 'ERR:22023', 'A12: the shop''s own checks apply (state code)');
select is(pg_temp.fix('s_support', '{"name": ""}'), 'ERR:22023', 'A13: an empty name is refused');
select is(pg_temp.fix('s_support', format('{"name": "Lakshmi Silks", "gstin": "%s"}', '27AAPFU0939F1ZW')), 'ERR:22023', 'A14: one bad field refuses the whole correction');
select is(pg_temp.state('a'), (select s from before_a), 'A15: nothing changed on any refusal');
select is((select count(*) from admin.audit where action = 'profile_fix'), 0::bigint, 'A16: no refusal wrote a staff-log row');
select is(has_function_privilege('authenticated', 'app.workspace_business_set_as_staff(uuid, jsonb, uuid)', 'execute'), false, 'A17: the name/town copy is closed to every client role');
select is(has_function_privilege('authenticated', 'app.business_profile_set_as_staff(uuid, text, uuid)', 'execute'), false, 'A18: the GSTIN copy is closed to every client role');
select is(has_function_privilege('authenticated', 'app.business_profile_set_billing_as_staff(uuid, text, text, text, text, text, uuid)', 'execute'), false, 'A19: the billing copy is closed to every client role');
select throws_ok(format($q$select app.business_profile_set_as_staff(%L, null, %L)$q$, tests.tid('a'), tests.uid('a_owner')), '42501', null, 'A20: a copy runs only for an active staff member');

-- B. support corrects; one staff-log row the shop sees, naming the fields and never their values
select is((pg_temp.fix('s_support', '{"name": "Lakshmi Silks", "city": "Guntur"}')::jsonb -> 'changed'), '["name", "town"]'::jsonb, 'B1: support corrects the name and the town');
select is((select t.name || '|' || p.town from public.tenants t join workspace.profiles p on p.tenant_id = t.id where t.id = tests.tid('a')), 'Lakshmi Silks|Guntur', 'B2: the rows really changed');
select is((select new_values -> 'changed' from public.audit_events where tenant_id = tests.tid('a') and action = 'workspace.business_saved' and actor_user_id = tests.uid('s_support')), '["name", "city"]'::jsonb,
          'B3: the shop''s own audit row, by the staff member');
select is((pg_temp.fix('s_owner', '{"gstin": " 27aapfu0939f1zv "}')::jsonb ->> 'gstin'), '27AAPFU0939F1ZV', 'B4: the owner corrects the GSTIN (spaces and case as the shop''s own)');
select is((pg_temp.fix('s_support', '{"billing": {"legal_name": "Lakshmi Silks Pvt Ltd", "address": "12 Brodipet", "city": "Guntur", "state_code": "37", "pin": "522002"}}')::jsonb -> 'billing' ->> 'pin'), '522002',
          'B5: the billing details, all five');
select is((select legal_name || '|' || billing_address || '|' || billing_city || '|' || billing_state_code || '|' || billing_pin || '|' || (updated_by = tests.uid('s_support'))::text from public.business_profile where tenant_id = tests.tid('a')),
          'Lakshmi Silks Pvt Ltd|12 Brodipet|Guntur|37|522002|true', 'B6: the billing row, by the staff member');
select is((select count(*) from admin.audit where action = 'profile_fix' and customer_visible and tenant_id = tests.tid('a')), 3::bigint, 'B7: one staff-log row per correction, seen by the shop');
select is((select reason_text from admin.audit where action = 'profile_fix' and staff_id = tests.uid('s_support') order by at limit 1), 'Corrected the business''s name, town: The owner asked us on the phone', 'B8: the row names the fields');
select is((select count(*) from admin.audit where action = 'profile_fix' and (reason_text like '%Lakshmi%' or reason_text like '%27AAPFU%' or reason_text like '%522002%' or reason_text like '%Brodipet%')), 0::bigint,
          'B9: never their values');
select is(app.support_action_word('profile_fix'), 'profile_fix', 'B10: the shop''s activity log names it');
select is((select jsonb_agg(x ->> 'action') @> '["profile_fix"]' from jsonb_array_elements(pg_temp.sc('a_owner', 10, format($q$select (public.activity_log(%L, 50, null, null, 'support') -> 'items')::text$q$, tests.tid('a')))::jsonb) x),
          true, 'B11: and the shop sees it');
select is(pg_temp.fix('s_support', '{"city": null}')::jsonb ->> 'city', null, 'B12: the town can be cleared, as the shop can');
select is(pg_temp.fix('s_support', '{"gstin": null}')::jsonb ->> 'gstin', null, 'B13: and the GSTIN');

-- C. each copy writes what the shop's own function writes for the same input (tenant b through the shop, tenant a through staff)
select pg_temp.sc('b_owner', 10, format($q$select public.workspace_business_set(%L, '{"name": "Same Shop", "city": "Vijayawada"}'::jsonb)::text$q$, tests.tid('b')));
select pg_temp.sc('b_owner', 10, format($q$select public.business_profile_set(%L, '27AAPFU0939F1ZV')::text$q$, tests.tid('b')));
select pg_temp.sc('b_owner', 10, format($q$select public.business_profile_set_billing(%L, 'Same Shop LLP', '4 MG Road', 'Vijayawada', '37', '520001')::text$q$, tests.tid('b')));
select pg_temp.fix('s_support', '{"name": "Same Shop", "city": "Vijayawada", "gstin": "27AAPFU0939F1ZV", "billing": {"legal_name": "Same Shop LLP", "address": "4 MG Road", "city": "Vijayawada", "state_code": "37", "pin": "520001"}}');
select is((select t.name || '|' || p.town from public.tenants t join workspace.profiles p on p.tenant_id = t.id where t.id = tests.tid('a')),
          (select t.name || '|' || p.town from public.tenants t join workspace.profiles p on p.tenant_id = t.id where t.id = tests.tid('b')), 'C1: the same name and town');
select is((select array[gstin, legal_name, billing_address, billing_city, billing_state_code, billing_pin] from public.business_profile where tenant_id = tests.tid('a')),
          (select array[gstin, legal_name, billing_address, billing_city, billing_state_code, billing_pin] from public.business_profile where tenant_id = tests.tid('b')), 'C2: the same GSTIN and billing columns');
select is((select gstin from public.business_profile where tenant_id = tests.tid('b')), '27AAPFU0939F1ZV', 'C3: (the shop''s own call really wrote)');
select is((select action || ':' || entity_type || ':' || new_values::text from public.audit_events where tenant_id = tests.tid('a') and action = 'workspace.business_saved' order by created_at desc, id desc limit 1),
          (select action || ':' || entity_type || ':' || new_values::text from public.audit_events where tenant_id = tests.tid('b') and action = 'workspace.business_saved' order by created_at desc, id desc limit 1),
          'C4: the same audit row');
select is((select updated_by from workspace.profiles where tenant_id = tests.tid('a')), tests.uid('s_support'), 'C5: recorded as the staff member');
select is((select count(*) from admin.audit where action = 'profile_fix' and reason_text like 'Corrected the business''s name, town, GSTIN, billing details:%'), 1::bigint, 'C6: one row names all four');

-- D. an archived business is not corrected
update public.tenants set archived_at = now() where id = tests.tid('b');
select is(pg_temp.fix('s_support', '{"name": "Other"}', p_tenant => 'b'), 'ERR:23503', 'D1: an archived business is not corrected');

select * from finish();
rollback;
