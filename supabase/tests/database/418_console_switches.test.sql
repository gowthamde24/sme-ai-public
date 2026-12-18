-- Staff console switches (migration 20261231998400): the number picker, the WhatsApp brake and the typed word of the outbound pause. Real functions, rolled back.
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

create function pg_temp.try(p_sql text) returns text language plpgsql as $$ begin execute p_sql; return 'ok'; exception when others then return sqlstate; end $$;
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
-- A. the number picker: owner only, the word PICKER, a fresh code, a reason, one staff-log row, the same row the operator's function writes
select is(pg_temp.sc('s_support', 10, $q$select public.admin_picker_set(true, 5, 'other', 'open for launch day', 'PICKER')::text$q$), 'ERR:42501', 'A1: owner only');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_picker_set(true, 5, 'other', 'open for launch day', 'picker')::text$q$), 'ERR:SM901', 'A2: the word PICKER');
select is(pg_temp.sc('s_owner', 600, $q$select public.admin_picker_set(true, 5, 'other', 'open for launch day', 'PICKER')::text$q$), 'ERR:SM948', 'A3: a fresh code');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_picker_set(true, 5, 'other', 'x', 'PICKER')::text$q$), 'ERR:SM946', 'A4: a reason');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_picker_set(true, 51, 'other', 'open for launch day', 'PICKER')::text$q$), 'ERR:22023', 'A5: the cap is 1 to 50');
select is((select count(*) from admin.audit where action = 'picker_set'), 0::bigint, 'A6: no refusal wrote a row');
select is(pg_temp.sc('s_owner', 10, $q$select (public.admin_picker_set(true, 7, 'other', 'open for launch day', 'PICKER') ->> 'daily_cap')$q$), '7', 'A7: the owner switches it');
select is((select enabled and daily_cap = 7 from ops.picker_settings), true, 'A8: the row really changed');
select is((select count(*) from admin.audit where action = 'picker_set' and reason_text like 'On, cap 7:%'), 1::bigint, 'A9: one staff-log row that says what changed');
select is(pg_temp.sc('s_owner', 10, $q$select (public.admin_picker_set(false, 7, 'other', 'closing for the night', 'PICKER') ->> 'enabled')$q$), 'false', 'A10: and off again');

-- B. the WhatsApp brake: owner only, WHATSAPP-OFF / WHATSAPP-ON, a fresh code, a reason, one row
select is(pg_temp.sc('s_support', 10, $q$select public.admin_outbox_set(false, 'incident', 'Meta quality warning', 'WHATSAPP-OFF')::text$q$), 'ERR:42501', 'B1: owner only');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_outbox_set(false, 'incident', 'Meta quality warning', 'WHATSAPP-ON')::text$q$), 'ERR:SM901', 'B2: stopping needs WHATSAPP-OFF');
select is(pg_temp.sc('s_owner', 600, $q$select public.admin_outbox_set(false, 'incident', 'Meta quality warning', 'WHATSAPP-OFF')::text$q$), 'ERR:SM948', 'B3: a fresh code');
select is(pg_temp.sc('s_owner', 10, $q$select (public.admin_outbox_set(false, 'incident', 'Meta quality warning', 'WHATSAPP-OFF') ->> 'enabled')$q$), 'false', 'B4: stopped');
select is((select enabled from public.platform_flags where key = 'outbox_enabled'), false, 'B5: the platform flag really changed');
select is(pg_temp.sc('s_owner', 10, $q$select (public.admin_outbox_set(true, 'incident', 'quality back to green', 'WHATSAPP-ON') ->> 'enabled')$q$), 'true', 'B6: and restarted with WHATSAPP-ON');
select is((select count(*) from admin.audit where action = 'outbox_set'), 2::bigint, 'B7: one row per change');
delete from public.platform_flags where key = 'outbox_enabled';
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_outbox_set(false, 'incident', 'Meta quality warning', 'WHATSAPP-OFF')::text$q$), 'ERR:23503', 'B8: a missing switch is never reported as done');

-- C. the outbound pause: the typed word PAUSE / RESUME in the database too (S14); the two-argument version stays for the running API
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_outbound_pause(true, 'a complaint came in', 'RESUME')::text$q$), 'ERR:SM901', 'C1: pausing needs PAUSE');
select is(pg_temp.sc('s_owner', 10, $q$select (public.admin_outbound_pause(true, 'a complaint came in', 'PAUSE') ->> 'paused')$q$), 'true', 'C2: paused with the word');
select is(pg_temp.sc('s_owner', 10, $q$select (public.admin_outbound_pause(false, 'all clear', 'RESUME') ->> 'paused')$q$), 'false', 'C3: resumed with RESUME');
select is(pg_temp.sc('s_support', 10, $q$select public.admin_outbound_pause(true, 'a complaint came in', 'PAUSE')::text$q$), 'ERR:42501', 'C4: owner only');
select is(pg_temp.sc('s_owner', 10, $q$select (public.admin_outbound_pause(false, 'old call shape') ->> 'paused')$q$), 'false', 'C5: the running API''s two-argument call still works');

select * from finish();
rollback;
