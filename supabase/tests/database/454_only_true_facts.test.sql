-- Migration 20261231998799: a customer hears only what the shop saved. No saved opening hours: no visit time is offered on a call or on WhatsApp; a sold property has no price and is named as sold.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select app.operator_register_scheduler('outsider@test.local');

create function pg_temp.w(p_sql text, p_user text default 'outsider') returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.slots(p_tenant text) returns integer language sql as $$
  select jsonb_array_length(pg_temp.w(format('select public.visit_slots_for_call(%L)::text', tests.tid(p_tenant)))::jsonb) $$;
create function pg_temp.pack(p_tenant text) returns jsonb language sql as $$
  select pg_temp.w(format('select public.phone_fact_pack(%L)::text', tests.tid(p_tenant)))::jsonb $$;
create function pg_temp.priced(p_tenant text) returns text language sql as $$
  select coalesce(string_agg(e ->> 'name', ',' order by e ->> 'name'), '') from jsonb_array_elements(app.phone_exact_prices(tests.tid(p_tenant), 100)) e $$;
-- the visits clock: a Monday, 11:00 India time
create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '' as $b$ select timestamptz '2026-11-02T11:00:00+05:30' $b$;

-- A. visit times
select ok(app.module_enabled(tests.tid('a'), 'visits') and app.module_enabled(tests.tid('b'), 'visits'), 'A0: the visits module is on for both');
select is(pg_temp.slots('a'), 0, 'A1: no saved opening hours: no time is offered');
select is(tests.scalar_as(tests.uid('a_owner'), format($q$select public.visit_settings_get(%L) ->> 'is_default'$q$, tests.tid('a'))), 'true', 'A2: the staff screen still starts from the built-in week');
set local session_replication_role = replica;
insert into public.store_settings (tenant_id, weekly_hours) values (tests.tid('a'), app.visit_default_hours());
set local session_replication_role = origin;
select ok(pg_temp.slots('a') > 0, 'A3: once the shop saved its hours, its free times are offered');
select is(pg_temp.slots('b'), 0, 'A4: another workspace without hours still offers none');
select is(pg_temp.w(format('select public.visit_slots_for_call(%L)::text', tests.tid('a')), 'a_owner'), 'ERR:42501', 'A5: the door is unchanged: a person does not use it');

-- B. sold properties
set local session_replication_role = replica;
insert into public.sell_entries (id, tenant_id, style, name, data, created_by) values
  (tests.rid('ot1'), tests.tid('a'), 'properties', 'Flat 301', '{"location": "Main Road", "price_paise": 500000000, "status": "sold"}', tests.uid('a_owner')),
  (tests.rid('ot2'), tests.tid('a'), 'properties', 'Flat 302', '{"location": "Main Road", "price_paise": 510000000, "status": "available"}', tests.uid('a_owner')),
  (tests.rid('ot3'), tests.tid('a'), 'properties', 'Old flat', '{"location": "Main Road", "price_paise": 100000000}', tests.uid('a_owner')),
  (tests.rid('ot4'), tests.tid('b'), 'properties', 'Plot of B', '{"location": "Lake Road", "price_paise": 300000000, "status": "available"}', tests.uid('b_owner'));
set local session_replication_role = origin;
select is(pg_temp.priced('a'), 'Flat 302,Old flat', 'B1: a sold property has no price on a call; one without a status keeps it');
select is(pg_temp.pack('a') -> 'sold', '["Flat 301"]'::jsonb, 'B2: the pack names it as sold');
select is(pg_temp.pack('b') ? 'sold', false, 'B3: another workspace has no such key');
set local session_replication_role = replica;
insert into public.sell_entries (id, tenant_id, style, name, data, created_by) values
  (tests.rid('ot5'), tests.tid('a'), 'properties', 'flat 301', '{"location": "Lake Road", "status": "available"}', tests.uid('a_owner'));
set local session_replication_role = origin;
select is(pg_temp.pack('a') ? 'sold', false, 'B3b: one of the same name is still for sale (it has no price): the name is not called sold');
set local session_replication_role = replica;
update public.sell_entries set removed_at = now() where id = tests.rid('ot5');
update public.sell_entries set removed_at = now() where id = tests.rid('ot1');
set local session_replication_role = origin;
select is(pg_temp.pack('a') ? 'sold', false, 'B4: a removed one is not named');

-- C. the doors are as they were
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace
            where (n.nspname, p.proname) in (('public', 'visit_slots_for_call'), ('public', 'appointment_offer_slots'), ('public', 'phone_fact_pack'), ('app', 'phone_exact_prices'))
              and p.prosecdef and p.proconfig @> array['search_path=""'] and not has_function_privilege('anon', p.oid, 'execute')), 4::bigint, 'C1: SECURITY DEFINER, empty search_path, closed to anon');
select is(has_function_privilege('authenticated', 'app.phone_exact_prices(uuid, integer)', 'execute'), false, 'C2: the price reader stays internal');

select * from finish();
rollback;
