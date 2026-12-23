-- The console's "no own limit" keeps a shop's included lines (migration 20261231998805, review of #1756): admin_business_limits_set with lines null deleted the whole
-- ops.line_caps row, so a shop with more included lines fell back to 1 without any audit. Needs a staff owner (a fresh database: CI; staging already has its real owner).
begin;
select no_plan();
update admin.step_up_settings set required = true;
select tests.seed_two_tenants();
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
values (tests.uid('s_owner'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 's_owner@staff.test', now(), '{"display_name": "s_owner"}'::jsonb, now(), now());
select app.operator_register_staff('s_owner@staff.test', 'Gowtham R', 'owner');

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

insert into public.phone_numbers (tenant_id, number) values (tests.tid('a'), '+918044440301'), (tests.tid('b'), '+918044440302');
select app.operator_set_included_lines(tests.tid('a'), 2, 'owner shop keeps two calls until its own account');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_business_limits_set(%L, '{"lines": 8}'::jsonb, 'other', 'raise for the pilot')::text$q$, tests.tid('a'))) is not null, true, 'A1: the console sets an own limit');
select is((select max_lines || '/' || included_lines from ops.line_caps where tenant_id = tests.tid('a')), '8/2', 'A2: the limit and the included lines side by side');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_business_limits_set(%L, '{"lines": null}'::jsonb, 'other', 'back to the default limit')::text$q$, tests.tid('a'))) is not null, true, 'A3: the console clears the own limit');
select is((select coalesce(max_lines::text, 'none') || '/' || included_lines from ops.line_caps where tenant_id = tests.tid('a')), 'none/2', 'A4: the row stays with its two included lines; only the limit is cleared');
select is(app.included_lines(tests.tid('a')), 2, 'A5: the shop still has two included lines');
select is(app.line_cap(tests.tid('a')), (select default_cap from ops.line_settings), 'A6: and the default cap');
select pg_temp.sc('s_owner', 10, format($q$select public.admin_business_limits_set(%L, '{"lines": 6}'::jsonb, 'other', 'raise for the pilot')::text$q$, tests.tid('b')));
select pg_temp.sc('s_owner', 10, format($q$select public.admin_business_limits_set(%L, '{"lines": null}'::jsonb, 'other', 'back to the default limit')::text$q$, tests.tid('b')));
select is((select count(*) from ops.line_caps where tenant_id = tests.tid('b')), 0::bigint, 'A7: a shop without included lines loses its row as before');

select * from finish();
rollback;
