-- Computed alerts can be acknowledged (24 hours) and a provider line, number or client that is about to expire shows in the staff alerts (migration 20261231998180). Real functions, rolled back.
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
-- the provider alert items a person sees (kind, severity, title) as text; include_ack = the second argument of the list
create function pg_temp.items(p_user text, p_include boolean) returns jsonb language sql as $$
  select coalesce(pg_temp.page(p_user, format($q$select (select coalesce(jsonb_agg(e), '[]'::jsonb) from jsonb_array_elements((public.admin_alerts_list(%L) -> 'items')) e where e ->> 'kind' = 'provider_expiring')::text$q$, p_include))::jsonb, '[]'::jsonb)
$$;
create function pg_temp.today() returns date language sql as $$ select (now() at time zone 'Asia/Kolkata')::date $$;

-- A. what exists and who can call it
select is((select count(*) from pg_proc p where p.pronamespace = 'app'::regnamespace and p.proname in ('operator_provider_expiry_set', 'operator_provider_expiry_remove') and not has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 2::bigint, 'A1 the two operator functions are not callable by a client');
select is((select count(*) from pg_proc p where p.pronamespace = 'admin'::regnamespace and p.proname in ('provider_expiry_alerts', 'ack_mark') and not has_function_privilege('authenticated', p.oid, 'execute')), 2::bigint, 'A2 the two helper functions are not callable by a client');
select is(has_table_privilege('authenticated', 'ops.provider_expiries', 'select') or has_table_privilege('authenticated', 'admin.alert_acks', 'select'), false, 'A3 both tables are closed to clients');

-- B. the alert
select is(jsonb_array_length(pg_temp.items('s_owner', false)), 0, 'B1 nothing is expiring: no item');
select app.operator_provider_expiry_set('voicelink', 'did', '+919429492464', pg_temp.today() + 20);
select is(jsonb_array_length(pg_temp.items('s_owner', false)), 0, 'B2 20 days away: no item yet');
select app.operator_provider_expiry_set('voicelink', 'did', '+919429492464', pg_temp.today() + 10);
select is(pg_temp.items('s_owner', false) -> 0 ->> 'severity', 'warn', 'B3 10 days away: a warning');
select is(pg_temp.items('s_owner', false) -> 0 ->> 'title', 'A provider did expires in 10 days', 'B4 and it says how long');
select is(position('Voicelink did +919429492464 expires on' in pg_temp.items('s_owner', false) -> 0 ->> 'detail') > 0, true, 'B5 the detail names the provider and the number');
select app.operator_provider_expiry_set('voicelink', 'did', '+919429492464', pg_temp.today() + 5);
select is(pg_temp.items('s_owner', false) -> 0 ->> 'severity', 'over', 'B6 5 days away: over');
select app.operator_provider_expiry_set('voicelink', 'did', '+919429492464', pg_temp.today() - 1);
select is(pg_temp.items('s_owner', false) -> 0 ->> 'title', 'A provider did has expired', 'B7 past the date: expired');
select is(jsonb_array_length(pg_temp.items('s_support', false)), 1, 'B8 support sees it too');
select is(jsonb_array_length(pg_temp.items('s_finance', false)), 0, 'B9 finance does not (they cannot call the provider)');
select is((select count(*) from ops.provider_expiries), 1::bigint, 'B10 setting the same item again moved the date, not a second row');
select throws_ok($q$select app.operator_provider_expiry_set('nobody', 'did', 'x', current_date)$q$, '23514', null, 'B11 only the known providers');

-- C. acknowledge
select app.operator_provider_expiry_set('voicelink', 'did', '+919429492464', pg_temp.today() + 10);
select is(pg_temp.page('s_finance', format($q$select public.admin_alert_ack(%L)::text$q$, gen_random_uuid())), 'ERR:23503', 'C1 an unknown id is not found for finance either');
select is(pg_temp.page('s_owner', format($q$select (public.admin_alert_ack(%L)::jsonb ->> 'acknowledged')$q$, (pg_temp.items('s_owner', false) -> 0 ->> 'id'))), 'true', 'C2 the Owner acknowledges a computed alert (it was "not found" before)');
select is(jsonb_array_length(pg_temp.items('s_owner', false)), 0, 'C3 it is no longer in the open list');
select is(pg_temp.items('s_owner', true) -> 0 ->> 'acknowledged', 'true', 'C4 and shows as acknowledged when those are asked for');
select is((select count(*) from admin.audit where action = 'status'), 1::bigint, 'C5 the acknowledgement is in the staff log');
select is(pg_temp.page('s_owner', format($q$select public.admin_alert_ack(%L)::text$q$, gen_random_uuid())), 'ERR:23503', 'C6 an id nobody computes is not found');
update admin.alert_acks set acked_at = now() - interval '25 hours';
select is(jsonb_array_length(pg_temp.items('s_owner', false)), 1, 'C7 after 24 hours it shows again while it is still true');
select app.operator_provider_expiry_set('voicelink', 'did', '+919429492464', pg_temp.today() + 10);
select is(pg_temp.page('s_support', format($q$select (public.admin_alert_ack(%L)::jsonb ->> 'acknowledged')$q$, (pg_temp.items('s_owner', false) -> 0 ->> 'id'))), 'true', 'C8 support acknowledges it this time (18 Dec: the Alerts page is support''s too)');
select is((select count(*) from admin.audit where action = 'status'), 2::bigint, 'C8b and that acknowledgement is in the staff log too');
select app.operator_provider_expiry_set('voicelink', 'did', '+919429492464', pg_temp.today() + 5);
select is(jsonb_array_length(pg_temp.items('s_owner', false)), 1, 'C9 the 7-day step is a new alert: the earlier acknowledgement does not hide it');

-- D. removing
select is(app.operator_provider_expiry_remove('voicelink', 'did', '+919429492464'), true, 'D1 renewed and removed');
select is(jsonb_array_length(pg_temp.items('s_owner', false)), 0, 'D2 the alert is gone');
select is(app.operator_provider_expiry_remove('voicelink', 'did', '+919429492464'), false, 'D3 removing again says so');

select * from finish();
rollback;
