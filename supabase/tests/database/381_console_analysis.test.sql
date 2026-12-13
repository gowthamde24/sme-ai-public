-- Admin console analysis (migration 20261231998010): who may read each page, the shapes, the counts, nothing personal.
begin;
select no_plan();
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_owner', 's_support', 's_finance', 's_viewer']) n;
select app.operator_register_staff('s_owner@staff.test', 'Gowtham R', 'owner');
select app.operator_register_staff('s_support@staff.test', 'Anu Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');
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

-- three sign-ups on two days, one reached, one set up
insert into privacy.waitlist_entries (id, contact_key, name, business_type, city, email, language, marketing_opt_in, notice_version, created_at, staff_status)
values (tests.rid('s1'), 'a@example.test', 'Asha', 'textiles', 'Guntur', 'a@example.test', 'te', false, 'v1', '2026-12-10 05:00:00+00', 'reached'),
       (tests.rid('s2'), 'b@example.test', 'Bala', 'textiles', 'Vijayawada', 'b@example.test', 'te', false, 'v1', '2026-12-10 06:00:00+00', 'set_up'),
       (tests.rid('s3'), 'c@example.test', 'Chitra', 'education', 'Nellore', 'c@example.test', 'en', false, 'v1', '2026-12-11 06:00:00+00', 'new');

-- A. sign-ups
select is(pg_temp.st('s_owner', $q$select (public.admin_signups_report('2026-12-01', '2026-12-12') ->> 'total')$q$), '3', 'A1: three sign-ups in the period');
select is(pg_temp.st('s_owner', $q$select (public.admin_signups_report('2026-12-11', '2026-12-12') ->> 'total')$q$), '1', 'A2: the period counts (India days)');
select is(pg_temp.st('s_owner', $q$select (public.admin_signups_report('2026-12-01', '2026-12-12') -> 'reached')::text$q$), '{"no": 0, "yes": 2, "unknown": 1}', 'A3: reached yes, no, unknown');
select is(pg_temp.st('s_owner', $q$select (public.admin_signups_report('2026-12-01', '2026-12-12') -> 'set_up')::text$q$), '{"no": 2, "yes": 1}', 'A4: set up');
select is(pg_temp.st('s_owner', $q$select (public.admin_signups_report('2026-12-01', '2026-12-12') -> 'ad_tick')::text$q$), '{"no": 3, "yes": 0}', 'A5: nobody ticked (the column may not exist yet: all no)');
select is(pg_temp.st('s_owner', $q$select jsonb_array_length(public.admin_signups_report('2026-12-01', '2026-12-12') -> 'by_language')::text$q$), '2', 'A6: two languages');
select is(pg_temp.st('s_owner', $q$select jsonb_array_length(public.admin_signups_report('2026-12-01', '2026-12-12') -> 'items')::text$q$), '3', 'A7: the owner reads the rows');
select is(pg_temp.st('s_owner', $q$select (public.admin_signups_report('2026-12-01', '2026-12-12') -> 'items' -> 0)::text like '%@%'$q$), 'false', 'A8: and never an e-mail address');
select is(pg_temp.st('s_viewer', $q$select jsonb_array_length(public.admin_signups_report('2026-12-01', '2026-12-12') -> 'items')::text$q$), '0', 'A9: a viewer reads the counts, no rows');
select is(pg_temp.st('s_viewer', $q$select (public.admin_signups_report('2026-12-01', '2026-12-12') ->> 'total')$q$), '3', 'A10: the counts are the same');
select is(pg_temp.st('s_support', $q$select public.admin_signups_report('2026-12-01', '2026-12-12')::text$q$), 'ERR:42501', 'A11: support does not read this page');
select is(pg_temp.st('s_owner', $q$select public.admin_signups_report('2026-12-12', '2026-12-01')::text$q$), 'ERR:22023', 'A12: the period must make sense');
select is(pg_temp.st('s_owner', $q$select public.admin_signups_report('2025-01-01', '2026-12-12')::text$q$), 'ERR:22023', 'A13: at most a year');
select is(pg_temp.st('s_owner', $q$select jsonb_array_length(public.admin_signups_export('2026-12-01', '2026-12-12') -> 'items')::text$q$), '3', 'A14: the export, owner only');
select is(pg_temp.st('s_viewer', $q$select public.admin_signups_export('2026-12-01', '2026-12-12')::text$q$), 'ERR:42501', 'A15: not for a viewer');
select is((select count(*) from admin.audit where action = 'analysis'), 11::bigint, 'A16: every successful read is one audit row');

-- B. funnel
select is(pg_temp.st('s_viewer', $q$select jsonb_array_length(public.admin_funnel('2026-12-08', '2026-12-12') -> 'days')::text$q$), '5', 'B1: one row for every day, quiet days too');
select is(pg_temp.st('s_viewer', $q$select (public.admin_funnel('2026-12-08', '2026-12-12') -> 'totals' ->> 'signups')$q$), '3', 'B2: the totals');
select is(pg_temp.st('s_support', $q$select public.admin_funnel('2026-12-08', '2026-12-12')::text$q$), 'ERR:42501', 'B3: support does not read it');

-- C. usage per day (owner and finance only: provider costs are theirs)
select is(pg_temp.st('s_finance', $q$select jsonb_array_length(public.admin_usage_daily('2026-12-08', '2026-12-12') -> 'by_day')::text$q$), '5', 'C1: finance reads five days');
select is(pg_temp.st('s_owner', $q$select (public.admin_usage_daily('2026-12-08', '2026-12-12') -> 'per_minute' ->> 'rate_paise')$q$), '500', 'C2: the Rs 5 rate');
select is(pg_temp.st('s_support', $q$select public.admin_usage_daily('2026-12-08', '2026-12-12')::text$q$), 'ERR:42501', 'C3: support does not');
select is(pg_temp.st('s_viewer', $q$select public.admin_usage_daily('2026-12-08', '2026-12-12')::text$q$), 'ERR:42501', 'C4: a viewer does not');

-- D. health
select is(pg_temp.st('s_support', $q$select (select string_agg(k, ',' order by k) from jsonb_object_keys(public.admin_health()) k)$q$), 'failed_payments,low_credit,paused,quiet_7d', 'D1: four lists');
select is(pg_temp.st('s_viewer', $q$select public.admin_health()::text$q$), 'ERR:42501', 'D2: not for a viewer (business names)');
select is(pg_temp.st('s_finance', $q$select public.admin_health()::text$q$), 'ERR:42501', 'D3: nor finance');

-- E. support numbers
select is(pg_temp.st('s_support', format($q$select (public.admin_ticket_create(%L, 'Printer question', 'phone', 'normal', null) ->> 'status')$q$, tests.tid('a'))), 'open', 'E1: a ticket');
select is(pg_temp.st('s_support', $q$select (public.admin_support_numbers('2026-12-01', '2026-12-31') ->> 'open')$q$), '1', 'E2: one open');
select is(pg_temp.st('s_support', $q$select (public.admin_support_numbers('2026-12-01', '2026-12-31') -> 'first_reply_minutes')::text$q$), 'null', 'E3: no reply yet: no first-reply time');
select is(pg_temp.st('s_viewer', $q$select public.admin_support_numbers('2026-12-01', '2026-12-31')::text$q$), 'ERR:42501', 'E4: not for a viewer');

select * from finish();
rollback;
