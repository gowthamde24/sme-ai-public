-- Staff console platform settings (migration 20261231998490): the terms gate, the two billing switches and a plan's allowances. Owner only, a typed word, a fresh code, a reason, one staff-log row,
-- the same row the operator's function writes. Real functions, rolled back.
begin;
select no_plan();
update admin.step_up_settings set required = true;   -- (14 Dec 2026) these tests prove the step-up itself: it is off by default, on here
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_owner', 's_support', 's_finance']) n;
select app.operator_register_staff('s_owner@staff.test', 'Gowtham R', 'owner');
select app.operator_register_staff('s_support@staff.test', 'Anu Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');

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
create function pg_temp.flag(p_key text) returns boolean language sql as $$ select enabled from public.platform_flags where key = p_key $$;
update public.platform_flags set enabled = false where key in ('terms_required_for_workspace', 'billing_enforced', 'lapse_erasure');
create temp table allowance_before as select call_minutes, whatsapp_messages from billing.plan_overrides where plan_id = 'early_access';

-- A. the terms gate: owner only, the word TERMS, a fresh code, a reason, one staff-log row, the same row as app.operator_set_terms_required
select is(pg_temp.sc('s_support', 10, $q$select public.admin_terms_required_set(true, 'other', 'legal asked for the record', 'TERMS')::text$q$), 'ERR:42501', 'A1: support may not');
select is(pg_temp.sc('s_finance', 10, $q$select public.admin_terms_required_set(true, 'other', 'legal asked for the record', 'TERMS')::text$q$), 'ERR:42501', 'A2: finance may not');
select is(pg_temp.sc('a_owner', 10, $q$select public.admin_terms_required_set(true, 'other', 'legal asked for the record', 'TERMS')::text$q$), 'ERR:SM941', 'A3: a shop owner is not staff');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_terms_required_set(true, 'other', 'legal asked for the record', 'terms')::text$q$), 'ERR:SM901', 'A4: the word TERMS');
select is(pg_temp.sc('s_owner', 600, $q$select public.admin_terms_required_set(true, 'other', 'legal asked for the record', 'TERMS')::text$q$), 'ERR:SM948', 'A5: a fresh code');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_terms_required_set(true, 'other', 'x', 'TERMS')::text$q$), 'ERR:SM946', 'A6: a reason');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_terms_required_set(null, 'other', 'legal asked for the record', 'TERMS')::text$q$), 'ERR:22023', 'A7: on or off, never null');
select is(pg_temp.flag('terms_required_for_workspace'), false, 'A8: no refusal changed the switch');
select is((select count(*) from admin.audit where action = 'terms_set'), 0::bigint, 'A9: no refusal wrote a row');
select is(pg_temp.sc('s_owner', 10, $q$select (public.admin_terms_required_set(true, 'other', 'legal asked for the record', 'TERMS') ->> 'enabled')$q$), 'true', 'A10: the owner turns it on');
select is(pg_temp.flag('terms_required_for_workspace'), true, 'A11: the platform flag really changed');
select app.operator_set_terms_required(false);
select is(pg_temp.flag('terms_required_for_workspace'), false, 'A12: (the operator''s function writes the same row)');
select is((select count(*) from admin.audit where action = 'terms_set' and staff_id = tests.uid('s_owner') and not customer_visible and tenant_id is null and reason_text like 'Terms record required%'), 1::bigint,
          'A13: one platform staff-log row, not shown to any shop');
delete from public.platform_flags where key = 'terms_required_for_workspace';
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_terms_required_set(true, 'other', 'legal asked for the record', 'TERMS')::text$q$), 'ERR:23503', 'A14: a missing switch is never reported as done');

-- B. the billing switches: owner only, BILLING_ENFORCED / LAPSE_ERASURE, a fresh code, a reason; only the two keys
select is(pg_temp.sc('s_support', 10, $q$select public.admin_billing_switch_set('billing_enforced', true, 'other', 'the owner decided to charge', 'BILLING_ENFORCED')::text$q$), 'ERR:42501', 'B1: support may not');
select is(pg_temp.sc('s_finance', 10, $q$select public.admin_billing_switch_set('billing_enforced', true, 'other', 'the owner decided to charge', 'BILLING_ENFORCED')::text$q$), 'ERR:42501', 'B2: finance may not');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_billing_switch_set('billing_enforced', true, 'other', 'the owner decided to charge', 'LAPSE_ERASURE')::text$q$), 'ERR:SM901', 'B3: each switch has its own word');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_billing_switch_set('outbox_enabled', false, 'other', 'the owner decided to charge', 'OUTBOX_ENABLED')::text$q$), 'ERR:22023', 'B4: only the two billing switches');
select is(pg_temp.sc('s_owner', 600, $q$select public.admin_billing_switch_set('billing_enforced', true, 'other', 'the owner decided to charge', 'BILLING_ENFORCED')::text$q$), 'ERR:SM948', 'B5: a fresh code');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_billing_switch_set('lapse_erasure', true, 'other', 'ab', 'LAPSE_ERASURE')::text$q$), 'ERR:SM946', 'B6: a reason');
select is(pg_temp.flag('billing_enforced') or pg_temp.flag('lapse_erasure'), false, 'B7: no refusal changed a switch');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_billing_switch_set('billing_enforced', true, 'other', 'the owner decided to charge', 'BILLING_ENFORCED')::text$q$)::jsonb,
          '{"key": "billing_enforced", "enabled": true}'::jsonb, 'B8: the owner turns billing on');
select is(pg_temp.flag('billing_enforced'), true, 'B9: the platform flag really changed');
select is(pg_temp.sc('s_owner', 10, $q$select (public.admin_billing_switch_set('lapse_erasure', true, 'other', 'the owner decided to erase lapsed', 'LAPSE_ERASURE') ->> 'enabled')$q$), 'true', 'B10: and the lapse erasure');
select is(pg_temp.flag('lapse_erasure'), true, 'B11: its own flag');
select app.operator_set_billing_enforced(false);
select app.operator_set_lapse_erasure(false);
select is(pg_temp.flag('billing_enforced') or pg_temp.flag('lapse_erasure'), false, 'B12: (the operator''s functions write the same rows)');
select is((select count(*) from admin.audit where action = 'billing_switch_set' and not customer_visible and tenant_id is null), 2::bigint, 'B13: one platform staff-log row per change');
select is((select string_agg(target_id, ',' order by at) from admin.audit where action = 'billing_switch_set'), 'billing_enforced,lapse_erasure', 'B14: each row names its switch');
select is(obj_description('public.admin_billing_switch_set(text, boolean, text, text, text)'::regprocedure, 'pg_proc') like '%OWNER''S typed decision%', true, 'B15: the function says it is the owner''s typed decision');
delete from public.platform_flags where key = 'lapse_erasure';
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_billing_switch_set('lapse_erasure', false, 'other', 'the owner decided to stop', 'LAPSE_ERASURE')::text$q$), 'ERR:23503', 'B16: a missing switch is never reported as done');

-- C. a plan's allowances: owner only, ALLOWANCE, a fresh code, a reason, the table's own bounds, the same row as app.operator_set_plan_allowance
select is(pg_temp.sc('s_support', 10, $q$select public.admin_plan_allowance_set('early_access', 90, 400, 'other', 'more minutes for the pilot', 'ALLOWANCE')::text$q$), 'ERR:42501', 'C1: support may not');
select is(pg_temp.sc('s_finance', 10, $q$select public.admin_plan_allowance_set('early_access', 90, 400, 'other', 'more minutes for the pilot', 'ALLOWANCE')::text$q$), 'ERR:42501', 'C2: finance may not');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_plan_allowance_set('early_access', 90, 400, 'other', 'more minutes for the pilot', 'allowance')::text$q$), 'ERR:SM901', 'C3: the word ALLOWANCE');
select is(pg_temp.sc('s_owner', 600, $q$select public.admin_plan_allowance_set('early_access', 90, 400, 'other', 'more minutes for the pilot', 'ALLOWANCE')::text$q$), 'ERR:SM948', 'C4: a fresh code');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_plan_allowance_set('early_access', 90, 400, 'other', 'x', 'ALLOWANCE')::text$q$), 'ERR:SM946', 'C5: a reason');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_plan_allowance_set('early_access', 100001, 400, 'other', 'more minutes for the pilot', 'ALLOWANCE')::text$q$), 'ERR:22023', 'C6: call minutes 0 to 100,000');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_plan_allowance_set('early_access', 90, -1, 'other', 'more minutes for the pilot', 'ALLOWANCE')::text$q$), 'ERR:22023', 'C7: messages 0 to 1,000,000');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_plan_allowance_set('early_access', null, 400, 'other', 'more minutes for the pilot', 'ALLOWANCE')::text$q$), 'ERR:22023', 'C8: both numbers are needed');
select is((select call_minutes || '/' || whatsapp_messages from billing.plan_overrides where plan_id = 'early_access'), (select call_minutes || '/' || whatsapp_messages from allowance_before), 'C9: no refusal changed the plan');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_plan_allowance_set('early_access', 90, 400, 'other', 'more minutes for the pilot', 'ALLOWANCE')::text$q$)::jsonb,
          '{"plan": "early_access", "call_minutes": 90, "messages": 400}'::jsonb, 'C10: the owner sets the allowances');
select is((select call_minutes || '/' || whatsapp_messages from billing.plan_overrides where plan_id = 'early_access'), '90/400', 'C11: the row really changed');
select app.operator_set_plan_allowance('early_access', 91, 401);
select is((select call_minutes || '/' || whatsapp_messages from billing.plan_overrides where plan_id = 'early_access'), '91/401', 'C12: (the operator''s function writes the same row)');
select is((select count(*) from admin.audit where action = 'allowance_set' and not customer_visible and tenant_id is null and target_id = 'allowance:early_access' and reason_text like 'early_access: 90 call minutes, 400 messages:%'), 1::bigint,
          'C13: one platform staff-log row that says what changed');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_plan_allowance_set('gold_plan', 90, 400, 'other', 'more minutes for the pilot', 'ALLOWANCE')::text$q$), 'ERR:23503', 'C14: a plan with no allowance row is never reported as done');

-- D. none of these is customer-visible: no shop sees a platform setting
select is((select count(*) from admin.audit where action in ('terms_set', 'billing_switch_set', 'allowance_set') and (customer_visible or tenant_id is not null)), 0::bigint, 'D1: platform rows only');

select * from finish();
rollback;
