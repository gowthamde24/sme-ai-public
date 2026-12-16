-- Staff numbers and channels (migration 20261231998280): read the expiry dates and the channel figure, set and remove an expiry date (owner staff, a reason, one staff log row each). Real functions, rolled back.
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

-- A. what exists, and who may call it
select is((select count(*) from pg_proc p where p.pronamespace = 'public'::regnamespace and p.proname in ('admin_telephony_stock_db', 'admin_provider_expiries_list', 'admin_provider_expiry_set', 'admin_provider_expiry_remove')), 4::bigint, 'A1 the four functions exist');
select is(pg_temp.page('a_owner', $q$select public.admin_telephony_stock_db()::text$q$), 'ERR:SM941', 'A2 a shop Owner cannot read the staff view');
select is(pg_temp.page('anon', $q$select public.admin_provider_expiries_list()::text$q$), 'ERR:42501', 'A3 nor a stranger');

-- B. reading: owner, support and finance; nothing known is null, never a guess
select is(pg_temp.page('s_owner', $q$select jsonb_array_length(public.admin_provider_expiries_list() -> 'items')::text$q$), '0', 'B1 no date yet');
select is(pg_temp.page('s_finance', $q$select (public.admin_telephony_stock_db() -> 'free_channels')::text$q$), 'null', 'B2 finance may read; no channel figure yet is null');
select is(pg_temp.page('s_finance', $q$select (public.admin_telephony_stock_db() -> 'wallet_inr')::text$q$), 'null', 'B2b and no recorded wallet yet is null');
insert into ops.channel_stock (free_channels) values (2);
insert into ops.plivo_balance_checks (day, state, balance_inr) values (current_date, 'ok', 812.50);
select is(pg_temp.page('s_support', $q$select (public.admin_telephony_stock_db() ->> 'free_channels')$q$), '2', 'B3 support reads the channel figure the worker saw');
select is(pg_temp.page('s_support', $q$select (public.admin_telephony_stock_db() ->> 'wallet_inr')$q$), '812.50', 'B4 and the balance the worker recorded');

-- C. setting a date: the owner staff only, a reason is needed, and the log has it
select is(pg_temp.page('s_support', $q$select public.admin_provider_expiry_set('voicelink', 'did', '+919429492464', '2026-12-31', 'Renewal date from the portal')::text$q$), 'ERR:42501', 'C1 support cannot set a date');
select is(pg_temp.page('s_finance', $q$select public.admin_provider_expiry_set('voicelink', 'did', '+919429492464', '2026-12-31', 'Renewal date from the portal')::text$q$), 'ERR:42501', 'C2 nor finance');
select is(pg_temp.page('s_owner', $q$select public.admin_provider_expiry_set('voicelink', 'did', '+919429492464', '2026-12-31', '')::text$q$), 'ERR:SM946', 'C3 a reason in words is required');
select is(pg_temp.page('s_owner', $q$select public.admin_provider_expiry_set('voicelink', 'did', '+919429492464', '2026-12-31', 'Renewal date from the portal') ->> 'label'$q$), '+919429492464', 'C4 the owner sets it');
select is((select count(*) from ops.provider_expiries), 1::bigint, 'C5 one row');
select is((select count(*) from admin.audit where action = 'expiry_set'), 1::bigint, 'C6 and one staff log row');
select is(pg_temp.page('s_owner', $q$select public.admin_provider_expiry_set('voicelink', 'did', '+919429492464', '2027-01-31', 'Renewed for a month') ->> 'id'$q$), (select id::text from ops.provider_expiries), 'C7 setting it again moves the date of the same row');
select is((select count(*) from ops.provider_expiries), 1::bigint, 'C8 still one row');
select is((select expires_on::text from ops.provider_expiries), '2027-01-31', 'C9 with the new date');
select is(pg_temp.page('s_owner', $q$select public.admin_provider_expiry_set('nobody', 'did', 'x', '2026-12-31', 'Renewal date')::text$q$), 'ERR:22023', 'C10 an unknown provider is refused');
select is(pg_temp.page('s_owner', $q$select public.admin_provider_expiry_set('voicelink', 'did', 'x', '2099-12-31', 'Renewal date')::text$q$), 'ERR:22023', 'C11 a date far in the future is refused');
select is(pg_temp.page('s_owner', $q$select jsonb_array_length(public.admin_provider_expiries_list() -> 'items')::text$q$), '1', 'C12 the list shows it');
select ok((pg_temp.page('s_owner', $q$select (public.admin_provider_expiries_list() -> 'items' -> 0 ->> 'days_left')$q$))::int > 0, 'C13 with its days left');
select is(pg_temp.page('s_owner', $q$select (public.admin_provider_expiries_list() -> 'items' -> 0 ->> 'id')$q$), (select id::text from ops.provider_expiries), 'C14 and its id (the remove route takes it)');

-- D. removing it by id
select is(pg_temp.page('s_support', format($q$select public.admin_provider_expiry_remove(%L, 'Not needed')::text$q$, (select id from ops.provider_expiries))), 'ERR:42501', 'D1 support cannot remove');
select is(pg_temp.page('s_owner', format($q$select public.admin_provider_expiry_remove(%L, '')::text$q$, (select id from ops.provider_expiries))), 'ERR:SM946', 'D1b a reason is needed');
create temp table _eid as select id from ops.provider_expiries;
grant select on _eid to public;
select is(pg_temp.page('s_owner', format($q$select public.admin_provider_expiry_remove(%L, 'Not needed any more')::text$q$, (select id from _eid))), '{"removed": true}', 'D2 the owner removes it');
select is(pg_temp.page('s_owner', format($q$select public.admin_provider_expiry_remove(%L, 'Not needed any more')::text$q$, (select id from _eid))), 'ERR:23503', 'D3 removing it twice is a plain not-found');
select is((select count(*) from admin.audit where action = 'expiry_remove'), 1::bigint, 'D4 one staff log row for the removal');

select * from finish();
rollback;
