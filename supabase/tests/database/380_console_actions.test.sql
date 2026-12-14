-- Admin console buttons (migration 20261231998000): the viewer role, the controls read, free for a business, limits, number rent, archive and restore, the real-data door, a person's two-step reset,
-- early-access delete and status, staff add and remove. Each: who may, the typed confirmation, a fresh authenticator code, the reason, nothing changes on a refusal, one audit row on success.
begin;
select no_plan();
update admin.step_up_settings set required = true;   -- (14 Dec 2026) these tests prove the step-up itself: it is off by default, on here
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_owner', 's_support', 's_finance', 's_viewer', 's_new']) n;
select app.operator_register_staff('s_owner@staff.test', 'Gowtham R', 'owner');
select app.operator_register_staff('s_support@staff.test', 'Anu Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');
select app.operator_register_staff('s_viewer@staff.test', 'Vee Viewer', 'viewer');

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
create function pg_temp.nm() returns text language sql as $$ select name from public.tenants where id = tests.tid('a') $$;

-- A. the viewer role
select is((select role from admin.staff where user_id = tests.uid('s_viewer')), 'viewer', 'A1: a viewer can be registered');
select is(pg_temp.try($q$select app.operator_register_staff('s_new@staff.test', 'New Person', 'bogus')$q$), '22023', 'A2: an unknown role is refused');
select is(pg_temp.sc('s_viewer', 10, $q$select (public.admin_me() ->> 'role')$q$), 'viewer', 'A3: a viewer may ask who they are');
select is(pg_temp.sc('s_viewer', 10, format($q$select public.admin_business_controls(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'A4: and nothing else: not a business');
select is(pg_temp.sc('s_viewer', 10, $q$select public.admin_staff_list()::text$q$), 'ERR:42501', 'A5: not the staff list');
select is(pg_temp.sc('a_owner', 10, format($q$select public.admin_business_controls(%L)::text$q$, tests.tid('a'))), 'ERR:SM941', 'A6: a shop owner is not staff');

-- B. the controls
select is(pg_temp.sc('s_support', 10, format($q$select (public.admin_business_controls(%L) -> 'controls' ->> 'name')$q$, tests.tid('a'))), pg_temp.nm(), 'B1: support reads the controls');
select ok(pg_temp.sc('s_support', 10, format($q$select jsonb_array_length(public.admin_business_controls(%L) -> 'people')::text$q$, tests.tid('a')))::int >= 1, 'B2: and the people with their two-step state');
select is(pg_temp.sc('s_finance', 10, format($q$select public.admin_business_controls(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'B3: finance does not');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_business_controls(%L)::text$q$, gen_random_uuid())), 'ERR:23503', 'B4: an unknown business');

-- C. free for a business
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_business_billing_exempt(%L, true, 'other', 'they asked for it', %L)::text$q$, tests.tid('a'), pg_temp.nm())), 'ERR:42501', 'C1: support cannot');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_business_billing_exempt(%L, true, 'other', 'they asked for it', 'wrong name')::text$q$, tests.tid('a'))), 'ERR:SM901', 'C2: the name must be typed exactly');
select is(pg_temp.sc('s_owner', 600, format($q$select public.admin_business_billing_exempt(%L, true, 'other', 'they asked for it', %L)::text$q$, tests.tid('a'), pg_temp.nm())), 'ERR:SM948', 'C3: a code entered ten minutes ago is not fresh');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_business_billing_exempt(%L, true, 'other', 'ab', %L)::text$q$, tests.tid('a'), pg_temp.nm())), 'ERR:SM946', 'C4: words are needed');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_business_billing_exempt(%L, true, 'whim', 'they asked for it', %L)::text$q$, tests.tid('a'), pg_temp.nm())), 'ERR:22023', 'C5: the reason code is from the list');
select is((select billing_exempt from public.tenants where id = tests.tid('a')), false, 'C6: nothing changed by any of those');
select is(pg_temp.sc('s_owner', 10, format($q$select (public.admin_business_billing_exempt(%L, true, 'customer_asked', 'they asked for it', %L) ->> 'billing_exempt')$q$, tests.tid('a'), pg_temp.nm())), 'true', 'C7: the owner does it');
select is((select billing_exempt from public.tenants where id = tests.tid('a')), true, 'C8: it is saved');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_business_billing_exempt(%L, true, 'other', 'they asked for it', %L)::text$q$, tests.tid('a'), pg_temp.nm())), 'ERR:SM904', 'C9: the same again is "nothing to change"');
select is((select count(*) from admin.audit where action = 'billing_exempt' and tenant_id = tests.tid('a') and staff_id = tests.uid('s_owner')), 1::bigint, 'C10: one audit row');

-- D. limits
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_business_limits_set(%L, '{"bogus": 1}'::jsonb, 'other', 'raise for the pilot')::text$q$, tests.tid('a'))), 'ERR:22023', 'D1: an unknown key is refused');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_business_limits_set(%L, '{"lines": 1}'::jsonb, 'other', 'raise for the pilot')::text$q$, tests.tid('a'))), 'ERR:22023', 'D2: one line is not a limit');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_business_limits_set(%L, '{}'::jsonb, 'other', 'raise for the pilot')::text$q$, tests.tid('a'))), 'ERR:22023', 'D3: nothing to set');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_business_limits_set(%L, '{"lines": 5}'::jsonb, 'other', 'raise for the pilot')::text$q$, tests.tid('a'))), 'ERR:42501', 'D4: support cannot');
select is(pg_temp.sc('s_owner', 600, format($q$select public.admin_business_limits_set(%L, '{"lines": 5}'::jsonb, 'other', 'raise for the pilot')::text$q$, tests.tid('a'))), 'ERR:SM948', 'D5: a fresh code');
select is(pg_temp.sc('s_owner', 10, format($q$select (public.admin_business_limits_set(%L, '{"call_minutes": 500, "lines": 5, "lead_finder_per_month": 10}'::jsonb, 'other', 'raise for the pilot') -> 'limits')::text$q$, tests.tid('a'))),
          '{"lines": 5, "call_minutes": 500, "lead_finder_per_month": 10}', 'D6: all three are set and shown');
select is((select call_minutes_override from public.tenants where id = tests.tid('a')), 500, 'D7: the call minutes');
select is((select max_lines from ops.line_caps where tenant_id = tests.tid('a')), 5, 'D8: the lines');
select is((select monthly_searches_override from public.lead_finder_settings where tenant_id = tests.tid('a')), 10, 'D9: the Lead Finder searches');
select is(pg_temp.sc('s_owner', 10, format($q$select (public.admin_business_limits_set(%L, '{"call_minutes": null, "lines": null, "lead_finder_per_month": null}'::jsonb, 'other', 'back to the plan') -> 'limits')::text$q$, tests.tid('a'))),
          '{"lines": null, "call_minutes": null, "lead_finder_per_month": null}', 'D10: null puts each back to the plan''s number');
select is((select count(*) from ops.line_caps where tenant_id = tests.tid('a')), 0::bigint, 'D11: the lines row is gone');

-- E. number rent (the whole platform)
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_number_rent_set(true, 'other', 'start the rent', 'nope')::text$q$), 'ERR:SM901', 'E1: the word RENT');
select is(pg_temp.sc('s_support', 10, $q$select public.admin_number_rent_set(true, 'other', 'start the rent', 'RENT')::text$q$), 'ERR:42501', 'E2: owner only');
select is(pg_temp.sc('s_owner', 10, $q$select (public.admin_number_rent_set(true, 'other', 'start the rent', 'RENT') ->> 'number_rent_platform_on')$q$), 'true', 'E3: on');
select is((select number_rent_enabled from ops.line_settings), true, 'E4: saved');
select pg_temp.sc('s_owner', 10, $q$select public.admin_number_rent_set(false, 'other', 'stop the rent', 'RENT')::text$q$);
select is((select number_rent_enabled from ops.line_settings), false, 'E5: and off again');

-- F. archive, restore, the real-data door
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_business_archive(%L, true, 'other', 'too short a reason', %L)::text$q$, tests.tid('a'), pg_temp.nm())), 'ERR:SM946', 'F1: archiving needs a reason of 20 characters');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_business_archive(%L, true, 'other', 'closing this business at the owner request', 'nope')::text$q$, tests.tid('a'))), 'ERR:SM901', 'F2: the name must be typed');
select is(pg_temp.sc('s_owner', 10, format($q$select (public.admin_business_archive(%L, true, 'customer_asked', 'closing this business at the owner request', %L) ->> 'archived')$q$, tests.tid('a'), pg_temp.nm())), 'true', 'F3: archived');
select ok((select name like '% (archived %)' from public.tenants where id = tests.tid('a')), 'F4: and the name says so');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_business_archive(%L, true, 'customer_asked', 'closing this business at the owner request', %L)::text$q$, tests.tid('a'), (select name from public.tenants where id = tests.tid('a')))), 'ERR:SM904', 'F5: not twice');
select is(pg_temp.sc('s_owner', 10, format($q$select (public.admin_business_archive(%L, false, 'other', 'the owner came back', null) ->> 'archived')$q$, tests.tid('a'))), 'false', 'F6: restored');
select ok((select name not like '%(archived%' from public.tenants where id = tests.tid('a')), 'F7: with its own name back');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_business_archive(%L, false, 'other', 'the owner came back', null)::text$q$, tests.tid('a'))), 'ERR:SM904', 'F8: nothing to restore');
-- the real-data door
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_business_real_data(%L, true, 'adr:0014', 'bad ref', 'doc:dpdp', 'doc:restore', 'other', 'open for the pilot shop', %L)::text$q$, tests.tid('a'), pg_temp.nm())), 'ERR:22023', 'F9: every reference must be typed in its form');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_business_real_data(%L, true, 'adr:0014', 'doc:hosting', 'doc:dpdp', 'doc:restore', 'other', 'open for the pilot shop', 'nope')::text$q$, tests.tid('a'))), 'ERR:SM901', 'F10: and the name');
select is(pg_temp.sc('s_owner', 10, format($q$select (public.admin_business_real_data(%L, true, 'adr:0014', 'doc:hosting', 'doc:dpdp', 'doc:restore', 'other', 'open for the pilot shop', %L) ->> 'real_data_on')$q$, tests.tid('a'), pg_temp.nm())), 'true', 'F11: opened');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_business_archive(%L, true, 'other', 'closing this business at the owner request', %L)::text$q$, tests.tid('a'), pg_temp.nm())), 'ERR:SM905', 'F12: an open door stops the archive');
select is(pg_temp.sc('s_owner', 10, format($q$select (public.admin_business_real_data(%L, false, null, null, null, null, 'other', 'closing the door again', null) ->> 'real_data_on')$q$, tests.tid('a'))), 'false', 'F13: closed without references');

-- G. a person's two-step
insert into auth.mfa_factors (id, user_id, friendly_name, factor_type, status, created_at, updated_at, secret)
values (gen_random_uuid(), tests.uid('a_owner'), 'phone', 'totp', 'verified', now(), now(), 'JBSWY3DPEHPK3PXP');
select is(pg_temp.sc('s_support', 10, format($q$select (public.admin_business_controls(%L) -> 'people')::text like '%%"two_step_on": true%%'$q$, tests.tid('a'))), 'true', 'G1: the controls show who has two-step on');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_person_reset_mfa(%L, %L, 'other', 'lost the phone, verified by video', 'no')::text$q$, tests.tid('a'), tests.uid('a_owner'))), 'ERR:SM901', 'G2: the word RESET');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_person_reset_mfa(%L, %L, 'other', 'lost the phone, verified by video', 'RESET')::text$q$, tests.tid('a'), tests.uid('b_owner'))), 'ERR:23503', 'G3: only a member of that business');
select is(pg_temp.sc('s_owner', 600, format($q$select public.admin_person_reset_mfa(%L, %L, 'other', 'lost the phone, verified by video', 'RESET')::text$q$, tests.tid('a'), tests.uid('a_owner'))), 'ERR:SM948', 'G4: a fresh code');
select is((select count(*) from auth.mfa_factors where user_id = tests.uid('a_owner')), 1::bigint, 'G5: nothing removed by the refusals');
select is(pg_temp.sc('s_owner', 10, format($q$select (public.admin_person_reset_mfa(%L, %L, 'other', 'lost the phone, verified by video', 'RESET') ->> 'two_step_on')$q$, tests.tid('a'), tests.uid('a_owner'))), 'false', 'G6: reset');
select is((select count(*) from auth.mfa_factors where user_id = tests.uid('a_owner')), 0::bigint, 'G7: the factors are gone');
select is((select count(*) from public.audit_events where tenant_id = tests.tid('a') and action = 'mfa.operator_reset' and actor_type = 'system'), 1::bigint, 'G8: the business''s own trail says it');

-- H. early access: status, delete
insert into privacy.waitlist_entries (id, contact_key, name, business_type, city, email, language, marketing_opt_in, notice_version, created_at)
values (tests.rid('wl1'), 'one@example.test', 'One', 'textiles', 'Guntur', 'one@example.test', 'te', false, 'v1', now()), (tests.rid('wl2'), 'two@example.test', 'Two', 'other', 'Vijayawada', 'two@example.test', 'en', false, 'v1', now());
select is(pg_temp.sc('s_support', 10, format($q$select (public.admin_early_access_status(%L, 'reached') ->> 'status')$q$, tests.rid('wl1'))), 'reached', 'H1: support marks an entry reached');
select is((select staff_status from privacy.waitlist_entries where id = tests.rid('wl1')), 'reached', 'H2: saved');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_early_access_status(%L, 'won')::text$q$, tests.rid('wl1'))), 'ERR:22023', 'H3: a status from the list');
select is(pg_temp.sc('s_viewer', 10, format($q$select public.admin_early_access_status(%L, 'reached')::text$q$, tests.rid('wl1'))), 'ERR:42501', 'H4: a viewer cannot');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_early_access_delete(%L, 'privacy_request', 'asked by e-mail to be removed', 'DELETE')::text$q$, tests.rid('wl2'))), 'ERR:42501', 'H5: support cannot delete');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_early_access_delete(%L, 'privacy_request', 'asked by e-mail to be removed', 'delete')::text$q$, tests.rid('wl2'))), 'ERR:SM901', 'H6: the word DELETE');
select is(pg_temp.sc('s_owner', 10, format($q$select (public.admin_early_access_delete(%L, 'privacy_request', 'asked by e-mail to be removed', 'DELETE') ->> 'deleted')$q$, tests.rid('wl2'))), '1', 'H7: deleted');
select is((select count(*) from privacy.waitlist_entries where id = tests.rid('wl2')), 0::bigint, 'H8: the row is gone');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_early_access_delete(%L, 'privacy_request', 'asked by e-mail to be removed', 'DELETE')::text$q$, tests.rid('wl2'))), 'ERR:23503', 'H9: not twice');

-- I. staff
select is(pg_temp.sc('s_support', 10, $q$select public.admin_staff_list()::text$q$), 'ERR:42501', 'I1: only the owner lists staff');
select is(pg_temp.sc('s_owner', 10, $q$select jsonb_array_length(public.admin_staff_list() -> 'items')::text$q$), '4', 'I2: the owner sees the four');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_staff_add('s_new@staff.test', 'New Person', 'owner', 'other', 'a second owner')::text$q$), 'ERR:22023', 'I3: an owner is made in the terminal, never here');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_staff_add('nobody@staff.test', 'No Body', 'viewer', 'other', 'a new colleague')::text$q$), 'ERR:SM903', 'I4: the login must exist first');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_staff_add(%L, 'Shop Person', 'viewer', 'other', 'a new colleague')::text$q$, (select email from auth.users where id = tests.uid('a_owner')))), 'ERR:SM907', 'I5: a shop''s login cannot be staff');
select is(pg_temp.sc('s_owner', 600, $q$select public.admin_staff_add('s_new@staff.test', 'New Person', 'viewer', 'other', 'a new colleague')::text$q$), 'ERR:SM948', 'I6: a fresh code');
select is(pg_temp.sc('s_owner', 10, $q$select (public.admin_staff_add('s_new@staff.test', 'New Person', 'viewer', 'other', 'a new colleague') ->> 'role')$q$), 'viewer', 'I7: added');
select is(pg_temp.sc('s_owner', 10, $q$select public.admin_staff_add('s_new@staff.test', 'New Person', 'viewer', 'other', 'a new colleague')::text$q$), 'ERR:SM904', 'I8: not twice');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_staff_remove(%L, 'other', 'left the team', 'wrong')::text$q$, tests.uid('s_new'))), 'ERR:SM901', 'I9: the name must be typed');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_staff_remove(%L, 'other', 'left the team', 'Gowtham R')::text$q$, tests.uid('s_owner'))), 'ERR:SM907', 'I10: never yourself');
select is(pg_temp.sc('s_owner', 10, format($q$select (public.admin_staff_remove(%L, 'other', 'left the team', 'New Person') ->> 'active')$q$, tests.uid('s_new'))), 'false', 'I12: removed');
select is((select active from admin.staff where user_id = tests.uid('s_new')), false, 'I13: no longer active');
select is(pg_temp.sc('s_new', 10, $q$select public.admin_me()::text$q$), 'ERR:SM941', 'I14: and no longer staff');
select is((select count(*) from admin.audit where action in ('staff_add', 'staff_remove')), 2::bigint, 'I15: both audited');

select * from finish();
rollback;
