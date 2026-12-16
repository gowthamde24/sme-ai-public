-- Launch settings in the staff console (migration 20261231998260): the owner changes phone_required, the two daily caps and the two free-start amounts, with the typed word LAUNCH-SETTINGS, a reason, range checks and one audit row;
-- finance and support cannot; `open` and the policy versions are refused (the LAUNCH button owns `open`). Real functions, rolled back.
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
create function pg_temp.set(p_user text, p_changes text, p_reason text default 'Launch day settings', p_confirm text default 'LAUNCH-SETTINGS') returns text language sql as $$
  select pg_temp.page(p_user, format($q$select public.admin_launch_settings_set(%L::jsonb, %L, %L)::text$q$, p_changes, p_confirm, p_reason)) $$;

-- A. the function exists; who may call it
select is((select count(*) from pg_proc p where p.pronamespace = 'public'::regnamespace and p.proname = 'admin_launch_settings_set'), 1::bigint, 'A1 the function exists');
select is(pg_temp.set('a_owner', '{"phone_required": false}'), 'ERR:SM941', 'A2 a shop owner is not staff');
select is(pg_temp.set('anon', '{"phone_required": false}'), 'ERR:42501', 'A3 nor is a stranger');
select is(pg_temp.set('s_finance', '{"phone_required": false}'), 'ERR:42501', 'A4 finance cannot change');
select is(pg_temp.set('s_support', '{"phone_required": false}'), 'ERR:42501', 'A5 support cannot change');

-- B. what is refused
select is(pg_temp.set('s_owner', '{"phone_required": false}', ''), 'ERR:SM946', 'B1 a reason is required');
select is(pg_temp.set('s_owner', '{"phone_required": false}', 'Launch day settings', 'launch'), 'ERR:SM901', 'B2 the typed word LAUNCH-SETTINGS is required');
select is(pg_temp.set('s_owner', '{"open": true}'), 'ERR:22023', 'B3 `open` is the LAUNCH button''s, refused here');
select is(pg_temp.set('s_owner', '{"terms_version": "2026-12"}'), 'ERR:22023', 'B4 the policy versions are not changed here');
select is(pg_temp.set('s_owner', '{}'), 'ERR:22023', 'B5 nothing to change is refused');
select is(pg_temp.set('s_owner', '{"phone_required": "no"}'), 'ERR:22023', 'B6 a wrong type is refused');
select is(pg_temp.set('s_owner', '{"email_only_paise": -1}'), 'ERR:22023', 'B7 a negative amount is refused');
select is(pg_temp.set('s_owner', '{"email_only_daily_cap": 100001}'), 'ERR:22023', 'B8 a cap above the range is refused');
select is(pg_temp.set('s_owner', '{"free_start_paise": 50001}'), 'ERR:22023', 'B9 a free start above Rs 500 is refused (a typo cannot give away a fortune)');
select is(pg_temp.set('s_owner', '{"free_start_daily_cap": 5001}'), 'ERR:22023', 'B9b a daily cap above 5,000 is refused');
select is(pg_temp.set('s_owner', '{"email_only_paise": 50001}'), 'ERR:22023', 'B9c an e-mail-only start above Rs 500 is refused');
select is(pg_temp.set('s_owner', '{"colour": "red"}'), 'ERR:22023', 'B10 an unknown setting is refused');
select is((select phone_required from signup.settings), true, 'B11 no refusal changed anything');
select is((select count(*) from admin.audit where action = 'launch_settings_set'), 0::bigint, 'B12 and none wrote an audit row');

-- C. the owner's change: several settings at once, one audit row
select is(pg_temp.page('s_owner', format($q$select (public.admin_launch_settings_set(%L::jsonb, 'LAUNCH-SETTINGS', 'Launch day: no phone step, 30 rupees')::jsonb -> 'changed')::text$q$, '{"phone_required": false, "email_only_paise": 3000, "email_only_daily_cap": 200, "free_start_paise": 10000, "free_start_daily_cap": 150}')), '["email_only_daily_cap", "email_only_paise", "free_start_daily_cap", "free_start_paise", "phone_required"]', 'C1 the owner changes five settings and is told which');
select is((select phone_required from signup.settings), false, 'C2 phone_required is off');
select is((select email_only_daily_cap from signup.settings), 200, 'C3 the e-mail-only daily cap is 200');
select is((select trial_daily_cap from signup.settings), 150, 'C4 free_start_daily_cap is signup.settings.trial_daily_cap');
select is((select count(*) from admin.audit where action = 'launch_settings_set'), 1::bigint, 'C5 one audit row');
select ok((select reason_text from admin.audit where action = 'launch_settings_set') like '%email_only_daily_cap 50>200%phone_required true>false%| Launch day: no phone step, 30 rupees', 'C6 it names each setting with its old and new value, FIRST, then the reason');
select is((select open from signup.settings), false, 'C7 sign-up stays closed: only the LAUNCH button opens it');
select pg_temp.set('s_owner', '{"free_start_paise": 5000}', 'Second change');
select is((select free_start_paise from pricing.settings), 5000::bigint, 'C8 the full free start changes (pricing.settings)');
select is((select count(*) from admin.audit where action = 'launch_settings_set' and staff_id = tests.uid('s_owner')), 2::bigint, 'C9 each change has its own audit row, by the owner');
select pg_temp.set('s_owner', '{"phone_required": true}', repeat('a long reason ', 21));
select ok((select reason_text from admin.audit where action = 'launch_settings_set' order by created_at desc, id desc limit 1) like 'phone_required false>true%', 'C10 a 294-character reason cannot cut the old and new values off the audit row');

select * from finish();
rollback;
