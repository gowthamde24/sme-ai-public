-- Staff console business-type correction (migration 20261231998540): the staff copy of public.workspace_pack_set writes the same rows and refuses the same way as the shop's own call. Real functions, rolled back.
--   A who may and the refusals     B the same rows as the shop's own change of a twin business     C the staff-log row and the shop's activity log     D the same pack again, an archived business
begin;
select no_plan();
update admin.step_up_settings set required = true;   -- (14 Dec 2026) the step-up is off by default; these tests prove it is asked, so it is on here
select tests.seed_two_tenants();
-- twins: both on the same pack, nobody typed it (the first-run state of a real sign-up)
select tests.cp_pack('a', 'textiles');
select tests.cp_pack('b', 'textiles');
update packs.workspace_pack set source = 'default' where tenant_id in (tests.tid('a'), tests.tid('b'));

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_owner', 's_support', 's_finance']) n;
select app.operator_register_staff('s_owner@staff.test', 'Gowtham R', 'owner');
select app.operator_register_staff('s_support@staff.test', 'Anu Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');

-- a call with a second factor entered p_age seconds ago; returns the text of the answer or ERR:<state>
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
-- the staff change (word PACK, a code entered 10 seconds ago unless p_age says otherwise)
create function pg_temp.fix(p_user text, p_pack text, p_tenant text default 'a', p_confirm text default 'PACK', p_text text default 'The owner asked us on the phone', p_age integer default 10) returns text language sql as $$
  select pg_temp.sc(p_user, p_age, format($q$select public.admin_business_pack_set(%L, %L, 'customer_asked', %L, %L)::text$q$, tests.tid(p_tenant), p_pack, p_text, p_confirm))
$$;
-- the shop's own change by the Owner of the business
create function pg_temp.own(p_tenant text, p_pack text) returns text language sql as $$
  select pg_temp.sc(p_tenant || '_owner', 10, format($q$select (public.workspace_pack_set(%L, %L) ->> 'pack_id')$q$, tests.tid(p_tenant), p_pack))
$$;
create function pg_temp.state(p_tenant text) returns text language sql as $$
  select w.pack_code || '|' || w.pack_version || '|' || w.source || '|' || (select count(*) from public.custom_field_defs d where d.tenant_id = w.tenant_id)
    from packs.workspace_pack w where w.tenant_id = tests.tid(p_tenant)
$$;
create temp table before_a as select pg_temp.state('a') as s;

-- A. who may, and the refusals
select is(pg_temp.fix('s_finance', 'clinic'), 'ERR:42501', 'A1: finance may not');
select is(pg_temp.fix('a_owner', 'clinic'), 'ERR:SM941', 'A2: a shop owner uses the shop''s own settings, not this');
select is(pg_temp.fix('s_support', 'clinic', p_text => 'x'), 'ERR:SM946', 'A3: a reason');
select is(pg_temp.fix('s_support', 'clinic', p_confirm => 'pack'), 'ERR:SM901', 'A4: the typed word is PACK');
select is(pg_temp.fix('s_support', 'clinic', p_confirm => null), 'ERR:SM901', 'A5: no word, no change');
select is(pg_temp.fix('s_support', 'clinic', p_age => 600), 'ERR:SM948', 'A6: a fresh authenticator code (the shop''s own change is Owner-only)');
select is(pg_temp.fix('s_support', 'no_such_pack'), pg_temp.own('b', 'no_such_pack'), 'A7: a pack that does not exist: the same refusal as the shop''s own');
select is(pg_temp.fix('s_support', 'no_such_pack'), 'ERR:SM702', 'A8: (which is SM702)');
select is(pg_temp.fix('s_support', 'Bad Code'), pg_temp.own('b', 'Bad Code'), 'A9: a malformed code: the same refusal as the shop''s own');
select is(pg_temp.fix('s_support', 'Bad Code'), 'ERR:22023', 'A10: (which is 22023)');
select is(pg_temp.fix('s_support', null), 'ERR:22023', 'A11: no pack');
-- a business without its pack row: both refuse with 23503 (the row is put back afterwards)
create temp table wp_b as select * from packs.workspace_pack where tenant_id = tests.tid('b');
create temp table wp_a as select * from packs.workspace_pack where tenant_id = tests.tid('a');
delete from packs.workspace_pack where tenant_id in (tests.tid('a'), tests.tid('b'));
select is(pg_temp.fix('s_support', 'clinic'), pg_temp.own('b', 'clinic'), 'A12: a business without its pack row: the same refusal as the shop''s own');
select is(pg_temp.fix('s_support', 'clinic'), 'ERR:23503', 'A13: (which is 23503)');
insert into packs.workspace_pack select * from wp_a;
insert into packs.workspace_pack select * from wp_b;
select is(pg_temp.state('a'), (select s from before_a), 'A14: nothing changed on any refusal');
select is((select count(*) from admin.audit where action = 'pack_fix'), 0::bigint, 'A15: no refusal wrote a staff-log row');
select is((select count(*) from public.audit_events where tenant_id = tests.tid('a') and action = 'workspace_pack.choose'), 0::bigint, 'A16: nor a shop audit row');
select is(has_function_privilege('authenticated', 'app.workspace_pack_set_as_staff(uuid, text, uuid)', 'execute'), false, 'A17: the copy is closed to every client role');
select is(has_function_privilege('anon', 'public.admin_business_pack_set(uuid, text, text, text, text)', 'execute'), false, 'A18: the staff entry is closed to anon');
select throws_ok(format($q$select app.workspace_pack_set_as_staff(%L, 'clinic', %L)$q$, tests.tid('a'), tests.uid('a_owner')), '42501', null, 'A19: the copy runs only for an active staff member');
select is(pg_temp.sc('a_owner', 10, format($q$select public.admin_business_pack_set(%L, 'clinic', 'customer_asked', 'The owner asked us', 'PACK')::text$q$, tests.tid('a'))), 'ERR:SM941',
          'A20: the shop cannot call it, even for its own business');

-- B. the staff change of a writes what the shop's own change of b writes (b through the shop, a through staff)
select is(pg_temp.own('b', 'clinic'), 'clinic', 'B1: (the shop''s own change of b)');
select is(pg_temp.fix('s_support', 'clinic')::jsonb,
          jsonb_build_object('changed', true, 'pack', 'clinic', 'version', (select pack_version from packs.workspace_pack where tenant_id = tests.tid('b')), 'source', 'owner', 'from', 'textiles'),
          'B2: support changes a to the same type; the answer names it and where it came from');
select is(pg_temp.state('a'), pg_temp.state('b'), 'B3: the same pack row (code, version, source) and the same number of fields');
select is((select array_agg(d.entity || ':' || d.code || ':' || d.kind || ':' || d.source || ':' || d.label::text order by d.entity, d.code) from public.custom_field_defs d where d.tenant_id = tests.tid('a')),
          (select array_agg(d.entity || ':' || d.code || ':' || d.kind || ':' || d.source || ':' || d.label::text order by d.entity, d.code) from public.custom_field_defs d where d.tenant_id = tests.tid('b')),
          'B4: the same custom fields were added');
select is((select action || ':' || entity_type || ':' || new_values::text from public.audit_events where tenant_id = tests.tid('a') and action = 'workspace_pack.choose'),
          (select action || ':' || entity_type || ':' || new_values::text from public.audit_events where tenant_id = tests.tid('b') and action = 'workspace_pack.choose'),
          'B5: the same shop audit row');
select is((select chosen_by from packs.workspace_pack where tenant_id = tests.tid('a')), tests.uid('s_support'), 'B6: recorded as chosen by the staff member');
select is((select chosen_by from packs.workspace_pack where tenant_id = tests.tid('b')), tests.uid('b_owner'), 'B7: (and b as chosen by its Owner)');
select is((select actor_user_id from public.audit_events where tenant_id = tests.tid('a') and action = 'workspace_pack.choose'), tests.uid('s_support'), 'B8: the shop audit row names the staff member');

-- C. one staff-log row the shop sees
select is((select count(*) from admin.audit where action = 'pack_fix'), 1::bigint, 'C1: one staff-log row');
select is((select count(*) from admin.audit where action = 'pack_fix' and customer_visible and tenant_id = tests.tid('a') and staff_id = tests.uid('s_support')), 1::bigint, 'C2: seen by the shop, by the staff member');
select is((select reason_text from admin.audit where action = 'pack_fix'), 'Corrected the business type: The owner asked us on the phone', 'C3: the row names the field and the reason');
select is(app.support_action_word('pack_fix'), 'pack_fix', 'C4: the shop''s activity log names it');
select is(app.support_action_word('profile_fix'), 'profile_fix', 'C5: every earlier word is kept (profile_fix)');
select is(app.support_action_word('number_release'), 'number_release', 'C6: every earlier word is kept (number_release)');
select is((select jsonb_agg(x ->> 'action') @> '["pack_fix"]' from jsonb_array_elements(pg_temp.sc('a_owner', 10, format($q$select (public.activity_log(%L, 50, null, null, 'support') -> 'items')::text$q$, tests.tid('a')))::jsonb) x),
          true, 'C7: and the shop sees it');
select is(pg_temp.fix('s_owner', 'coaching')::jsonb ->> 'pack', 'coaching', 'C8: the staff owner may change it too');
select is((select count(*) from admin.audit where action = 'pack_fix'), 2::bigint, 'C9: one more row');

-- D. the same pack again changes nothing and writes nothing (as the shop's own); an archived business is not corrected
select is(pg_temp.fix('s_support', 'coaching')::jsonb ->> 'changed', 'false', 'D1: the same pack again: nothing changed');
select is((select count(*) from admin.audit where action = 'pack_fix'), 2::bigint, 'D2: and no staff-log row');
select is((select count(*) from public.audit_events where tenant_id = tests.tid('a') and action = 'workspace_pack.choose'), 2::bigint, 'D3: nor a shop audit row');
update public.tenants set archived_at = now() where id = tests.tid('b');
select is(pg_temp.fix('s_support', 'coaching', p_tenant => 'b'), 'ERR:23503', 'D4: an archived business is not corrected');

select * from finish();
rollback;
