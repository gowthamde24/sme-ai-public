-- Staff console platform defaults (migration 20261231998550): the plan a new workspace starts on is a settings row; the staff owner switches it between EXISTING offered plans. Real functions, rolled back.
--   A nothing changes on release     B who may, and the refusals     C the switch, one staff-log row, a new workspace follows     D the read, the platform settings key, the operator's tool
begin;
select no_plan();
update admin.step_up_settings set required = true;   -- (14 Dec 2026) the step-up is off by default; these tests prove it is asked, so it is on here
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_owner', 's_support', 's_finance']) n;
select app.operator_register_staff('s_owner@staff.test', 'Gowtham R', 'owner');
select app.operator_register_staff('s_support@staff.test', 'Anu Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');

-- a staff call with an authenticator code entered p_age seconds ago; returns the text of the answer or ERR:<state>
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
create function pg_temp.setp(p_user text, p_plan text, p_confirm text default 'PLAN', p_text text default 'The owner decided this today', p_age integer default 10) returns text language sql as $$
  select pg_temp.sc(p_user, p_age, format($q$select public.admin_signup_default_plan_set(%L, 'other', %L, %L)::text$q$, p_plan, p_text, p_confirm))
$$;
create function pg_temp.cur() returns text language sql as $$ select new_tenant_plan from signup.settings $$;

-- A. nothing changes on release: the row holds what the column default said (free_trial on a fresh database), and a new workspace still starts on it
select is(pg_temp.cur(), 'free_trial', 'A1: the settings row holds today''s starting plan');
select is((select column_default from information_schema.columns where table_schema = 'public' and table_name = 'tenants' and column_name = 'plan'), 'app.signup_default_plan()', 'A2: the column default reads the row');
select is(tests.scalar_as(tests.uid('x1'), $q$select (public.create_tenant('Before Silks', 'before-silks')).plan$q$), 'free_trial', 'A3: a new workspace (the normal sign-up call) starts on it, as before');
select is(has_function_privilege('authenticated', 'app.signup_default_plan()', 'execute'), false, 'A4: the row reader is closed to clients');
select is(has_function_privilege('authenticated', 'app.signup_plan_offered(text)', 'execute'), false, 'A5: and so is the offered-plan check');

-- B. who may, and the refusals
select is(pg_temp.setp('s_support', 'early_access'), 'ERR:42501', 'B1: support may not (a pricing decision is the owner''s)');
select is(pg_temp.setp('s_finance', 'early_access'), 'ERR:42501', 'B2: nor finance');
select is(pg_temp.setp('a_owner', 'early_access'), 'ERR:SM941', 'B3: a shop owner is not staff');
select is(has_function_privilege('anon', 'public.admin_signup_default_plan_set(text, text, text, text)', 'execute'), false, 'B4: nor a stranger (closed to anon)');
select is(pg_temp.setp('s_owner', 'early_access', p_confirm => 'plan'), 'ERR:SM901', 'B5: the typed word is PLAN');
select is(pg_temp.setp('s_owner', 'early_access', p_text => 'x'), 'ERR:SM946', 'B6: a reason');
select is(pg_temp.setp('s_owner', 'early_access', p_age => 600), 'ERR:SM948', 'B7: a fresh authenticator code');
select is(pg_temp.setp('s_owner', 'no_such_plan'), 'ERR:23503', 'B8: an unknown plan is refused');
select is(pg_temp.setp('s_owner', 'first_start'), 'ERR:23503', 'B9: a plan id that exists but is not offered (an allowance helper row) is refused');
select is(pg_temp.setp('s_owner', 'Bad Plan'), 'ERR:22023', 'B10: a malformed id is invalid');
select is(pg_temp.setp('s_owner', null), 'ERR:22023', 'B11: no plan');
select is(pg_temp.cur(), 'free_trial', 'B12: no refusal changed the row');
select is((select count(*) from admin.audit where action = 'signup_plan_set'), 0::bigint, 'B13: no refusal wrote a staff-log row');

-- C. the staff owner switches to an existing offered plan; one staff-log row, not shown to any shop; a new workspace follows; prices are untouched
create temp table prices_before as select (select jsonb_agg(to_jsonb(p) order by p.id) from pricing.plans p) as plans, (select jsonb_agg(to_jsonb(o) order by o.plan_id) from billing.plan_overrides o) as overrides;
select is(pg_temp.setp('s_owner', 'early_access')::jsonb, '{"plan": "early_access", "from": "free_trial"}'::jsonb, 'C1: the owner switches new sign-ups to early_access');
select is(pg_temp.cur(), 'early_access', 'C2: the row changed');
select is((select count(*) from admin.audit where action = 'signup_plan_set' and staff_id = tests.uid('s_owner') and not customer_visible and tenant_id is null), 1::bigint, 'C3: one staff-log row, not shown to any shop');
select is((select reason_text from admin.audit where action = 'signup_plan_set'), 'New workspaces start on early_access (was free_trial): The owner decided this today', 'C4: the row says from what to what, and why');
select is(tests.scalar_as(tests.uid('x2'), $q$select (public.create_tenant('After Silks', 'after-silks')).plan$q$), 'early_access', 'C5: a workspace made now starts on early_access');
select is((select billing_exempt from public.tenants where slug = 'after-silks'), true, 'C6: ... with what that plan brings (it never lapses)');
select is((select plan from public.tenants where slug = 'before-silks'), 'free_trial', 'C7: a workspace made before keeps its plan');
select is((select (select jsonb_agg(to_jsonb(p) order by p.id) from pricing.plans p) = plans and (select jsonb_agg(to_jsonb(o) order by o.plan_id) from billing.plan_overrides o) = overrides from prices_before), true,
          'C8: no price and no allowance changed');
select is(pg_temp.setp('s_owner', 'free_trial')::jsonb ->> 'plan', 'free_trial', 'C9: and back (free_trial is a plan of the catalogue)');
select is((select count(*) from admin.audit where action = 'signup_plan_set'), 2::bigint, 'C10: one more row');

-- D. the read, the platform settings key, the operator's tool
select is(pg_temp.sc('s_finance', 10, 'select public.admin_signup_default_plan_get() ->> ''plan'''), 'free_trial', 'D1: staff (even finance) read the current plan');
select is((select (pg_temp.sc('s_support', 10, 'select (public.admin_signup_default_plan_get() -> ''offered'')::text')::jsonb) @> '["early_access", "free_trial"]'::jsonb), true, 'D2: with the offered plans');
select is((select (pg_temp.sc('s_support', 10, 'select (public.admin_signup_default_plan_get() -> ''offered'')::text')::jsonb) ? 'first_start'), false, 'D3: an allowance helper row is not offered');
select is(pg_temp.sc('a_owner', 10, 'select public.admin_signup_default_plan_get()::text'), 'ERR:SM941', 'D4: a shop owner cannot read it');
select is(pg_temp.sc('s_finance', 10, 'select public.admin_platform_settings() -> ''signup'' ->> ''new_tenant_plan'''), 'free_trial', 'D5: the platform settings read shows it');
select is((select count(*) from admin.audit where action <> 'signup_plan_set'), 0::bigint, 'D6: the reads wrote no log row');
select app.operator_set_new_tenant_plan('early_access');
select is(pg_temp.cur(), 'early_access', 'D7: the operator''s terminal tool writes the same row');
select is((select column_default from information_schema.columns where table_schema = 'public' and table_name = 'tenants' and column_name = 'plan'), 'app.signup_default_plan()', 'D8: and no longer alters the column');
select throws_ok($q$select app.operator_set_new_tenant_plan('nope')$q$, '23503', null, 'D9: it still refuses an unknown plan');

select * from finish();
rollback;
