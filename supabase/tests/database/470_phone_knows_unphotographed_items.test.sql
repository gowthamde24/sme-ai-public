-- Migration 20261231998810: a call knows a catalogue item that is active or has NEVER had a photo; an item the owner hid stays unknown, also when its photos were taken off afterwards. The catalogue's own list is unchanged.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('outsider@test.local');

create function pg_temp.pack(p_tenant text, p_user text default 'outsider') returns jsonb language plpgsql as $$
begin return (tests.scalar_as(tests.uid(p_user), format($q$select public.phone_fact_pack(%L)::text$q$, tests.tid(p_tenant))))::jsonb;
exception when others then return to_jsonb('ERR:' || sqlstate); end $$;
create function pg_temp.names(p_tenant text, p_key text) returns text language sql as $$
  select coalesce(string_agg(e ->> 'name', ', ' order by e ->> 'name'), '') from jsonb_array_elements(pg_temp.pack(p_tenant) -> p_key) e $$;

set local session_replication_role = replica;   -- test data
insert into public.catalogue_items (id, tenant_id, name, fabric, colours, zari, occasions, stock_status, active, created_by, price_paise, updated_at) values
  (tests.rid('shown'),   tests.tid('a'), 'Shown with photo',        'soft_silk', '{red}', 'none', '{}', 'in_stock', true,  tests.uid('a_owner'), 1100000, now() - interval '9 days'),
  (tests.rid('hidden'),  tests.tid('a'), 'Hidden with photo',       'soft_silk', '{red}', 'none', '{}', 'in_stock', false, tests.uid('a_owner'), 1200000, now()),
  (tests.rid('emptied'), tests.tid('a'), 'Hidden, photos removed',  'soft_silk', '{red}', 'none', '{}', 'in_stock', false, tests.uid('a_owner'), 1300000, now()),
  (tests.rid('never'),   tests.tid('a'), 'Never photographed',      'soft_silk', '{red}', 'none', '{}', 'in_stock', false, tests.uid('a_owner'), 1500000, now()),
  (tests.rid('noprice'), tests.tid('a'), 'Never, without a price',  'soft_silk', '{red}', 'none', '{}', 'in_stock', false, tests.uid('a_owner'), null,    now()),
  (tests.rid('other'),   tests.tid('b'), 'Never, of the other shop', 'soft_silk', '{red}', 'none', '{}', 'in_stock', false, tests.uid('b_owner'), 1600000, now());
insert into public.catalogue_photos (id, tenant_id, item_id, position, bucket, path, thumb_path, width, height, bytes, thumb_bytes, created_by, removed_at, removed_by)
  select x.id, tests.tid('a'), x.item, 1, app.catalogue_bucket(tests.tid('a')), x.item || '/' || x.id || '.jpg', x.item || '/' || x.id || '_t.jpg', 100, 100, 100, 100, tests.uid('a_owner'), x.gone, case when x.gone is null then null else tests.uid('a_owner') end
    from (values (gen_random_uuid(), tests.rid('shown'), null::timestamptz), (gen_random_uuid(), tests.rid('hidden'), null), (gen_random_uuid(), tests.rid('emptied'), now())) x (id, item, gone);
set local session_replication_role = origin;

select is(pg_temp.names('a', 'catalogue'), 'Never photographed, Never, without a price, Shown with photo', 'A1: shown, and never photographed; not hidden with a photo, not hidden and then emptied');
select is(pg_temp.names('a', 'prices'), 'Never photographed, Shown with photo', 'A2: the same items'' prices, no other');
select is((select count(*)::text from jsonb_array_elements(pg_temp.pack('a') -> 'prices') e where (e ->> 'paise')::bigint in (1200000, 1300000)), '0', 'A3: no hidden price anywhere');
select is(app.phone_assistant_knows_counts(tests.tid('a')) ->> 'catalogue_items', '3', 'A4: the count is the same three');
select is(pg_temp.pack('a') -> 'catalogue' -> 0 ->> 'name', 'Shown with photo', 'A5: a shown item comes first, though it was changed longest ago');
select is(pg_temp.names('b', 'catalogue') || '|' || pg_temp.names('b', 'prices'), 'Never, of the other shop|Never, of the other shop', 'B1: each shop has only its own');
select is(pg_temp.pack('a', 'b_owner'), '"ERR:42501"'::jsonb, 'B2: another shop''s owner is refused');
select is(pg_temp.pack('a', 'a_viewer'), '"ERR:42501"'::jsonb, 'B3: and so is a viewer');

-- a first photo, item not shown yet: from now on it is the owner's choice, so it is unknown until it is shown
set local session_replication_role = replica;
insert into public.catalogue_photos (id, tenant_id, item_id, position, bucket, path, thumb_path, width, height, bytes, thumb_bytes, created_by)
  select x.id, tests.tid('a'), tests.rid('never'), 1, app.catalogue_bucket(tests.tid('a')), tests.rid('never') || '/' || x.id || '.jpg', tests.rid('never') || '/' || x.id || '_t.jpg', 100, 100, 100, 100, tests.uid('a_owner') from (select gen_random_uuid() as id) x;
set local session_replication_role = origin;
select is(pg_temp.names('a', 'catalogue'), 'Never, without a price, Shown with photo', 'C1: photographed and not shown: unknown');
update public.catalogue_items set active = true where id = tests.rid('never');
select is(pg_temp.names('a', 'catalogue'), 'Never photographed, Never, without a price, Shown with photo', 'C2: shown: known again');

-- no line is lost: 20 shown items keep the 20 places
set local session_replication_role = replica;
insert into public.catalogue_items (id, tenant_id, name, fabric, colours, zari, occasions, stock_status, active, created_by, updated_at)
  select gen_random_uuid(), tests.tid('b'), 'Shown ' || g, 'soft_silk', '{red}', 'none', '{}', 'in_stock', true, tests.uid('b_owner'), now() - interval '30 days' from generate_series(1, 20) g;
insert into public.sell_lists (id, tenant_id, name, kind, sort_order, created_by) values (tests.rid('bl'), tests.tid('b'), 'List', 'products', 1, tests.uid('b_owner'));
insert into public.sell_list_columns (id, tenant_id, list_id, key, label, type, choices, role, billing_period, quote_default, sort_order) values (tests.rid('bc'), tests.tid('b'), tests.rid('bl'), 'p', 'Price', 'rupees', '{}', 'price', 'one_time', true, 1);
insert into public.sell_list_rows (id, tenant_id, list_id, name, cells, created_by) select gen_random_uuid(), tests.tid('b'), tests.rid('bl'), 'Row ' || g, '{"p": "50000"}', tests.uid('b_owner') from generate_series(1, 40) g;
set local session_replication_role = origin;
select is(position('Never' in pg_temp.names('b', 'catalogue')), 0, 'D1: twenty shown items keep all twenty lines');
select is(pg_temp.pack('b') -> 'prices' -> -1 ->> 'name', 'Never, of the other shop', 'D2: its price stands after every other price (the API cuts the list from the end)');

select is((select count(*)::int from pg_proc p join pg_namespace n on n.oid = p.pronamespace where (n.nspname, p.proname) in (('public', 'phone_fact_pack'), ('app', 'phone_exact_prices'), ('app', 'phone_assistant_knows_counts')) and p.proconfig::text = '{"search_path=\"\""}'), 3,
          'E1: the three keep their search_path');
select is(has_function_privilege('authenticated', 'app.phone_exact_prices(uuid, integer)', 'execute') or has_function_privilege('anon', 'public.phone_fact_pack(uuid)', 'execute'), false, 'E2: nobody new may read');

select * from finish();
rollback;
