-- Migration 20261231998866: the shop's own categories.  A who may do what   B names, the limit, the order   C many items at once, all or nothing   D the item and entry lists   E lists of the shop (same word)   F remove
--   G what a call may know   H a sheet's import is as before   I the material of the proposals   J rights
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.cp_pack('a', 'textiles');
select app.operator_register_scheduler('outsider@test.local');

create function pg_temp.at(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
-- the function called as this person with these words after the business: pg_temp.go('a_owner', 'sell_category_create', 'a', '...')
create function pg_temp.go(p_user text, p_fn text, p_args text default '', p_tenant text default 'a') returns jsonb language plpgsql as $$
declare v text := pg_temp.at(p_user, format('select public.%I(%L%s)::text', p_fn, tests.tid(p_tenant), case when p_args = '' then '' else ', ' || p_args end));
begin return case when v like 'ERR:%' then to_jsonb(v) else v::jsonb end; end $$;
create function pg_temp.pack(p_tenant text) returns jsonb language plpgsql as $$
begin return tests.scalar_as(tests.uid('outsider'), format('select public.phone_fact_pack(%L)::text', tests.tid(p_tenant)))::jsonb; end $$;

set local session_replication_role = replica;   -- test data
insert into public.catalogue_items (id, tenant_id, name, fabric, colours, price_band, stock_status, active, assistant_may_tell, created_by, updated_at) values
  (tests.rid('i1'), tests.tid('a'), 'Bridal red', 'kanchi_pattu', '{red}', '10k_25k', 'in_stock', false, true, tests.uid('a_owner'), '2026-12-01'),
  (tests.rid('i2'), tests.tid('a'), 'Temple border', 'kanchi_pattu', '{green}', '10k_25k', 'in_stock', false, true, tests.uid('a_owner'), '2026-12-02'),
  (tests.rid('i3'), tests.tid('a'), 'Not for the phone', 'other', '{blue}', '10k_25k', 'in_stock', false, false, tests.uid('a_owner'), '2026-12-03'),
  (tests.rid('ib'), tests.tid('b'), 'Of the other shop', 'other', '{blue}', '10k_25k', 'in_stock', false, true, tests.uid('b_owner'), '2026-12-03');
insert into public.sell_entries (id, tenant_id, style, name, created_by, removed_at) values
  (tests.rid('e1'), tests.tid('a'), 'services', 'Fall and pico', tests.uid('a_owner'), null),
  (tests.rid('e2'), tests.tid('a'), 'services', 'Removed service', tests.uid('a_owner'), now());
insert into public.sell_lists (id, tenant_id, name, kind, sort_order, created_by) values
  (tests.rid('l1'), tests.tid('a'), 'Sarees', 'products', 1, tests.uid('a_owner')), (tests.rid('l2'), tests.tid('a'), 'VIP customers', 'products', 2, tests.uid('a_owner'));
insert into public.sell_list_columns (id, tenant_id, list_id, key, label, type, choices, role, sort_order) values
  (tests.rid('c1'), tests.tid('a'), tests.rid('l1'), 'cat', 'Kind', 'choice', '{kanchipuram  Pattu,Cotton}', 'category', 1), (tests.rid('c2'), tests.tid('a'), tests.rid('l2'), 'cat', 'Kind', 'choice', '{Gold club}', 'category', 1);
insert into public.sell_list_rows (id, tenant_id, list_id, name, cells, active, created_by) values
  (tests.rid('r1'), tests.tid('a'), tests.rid('l1'), 'BRIDAL Red', '{"cat": "kanchipuram  Pattu"}', true, tests.uid('a_owner')),
  (tests.rid('r2'), tests.tid('a'), tests.rid('l1'), 'Plain white', '{"cat": "Cotton"}', true, tests.uid('a_owner')),
  (tests.rid('r3'), tests.tid('a'), tests.rid('l2'), 'Somebody', '{"cat": "Gold club"}', true, tests.uid('a_owner'));
set local session_replication_role = origin;

-- A
select ok(not (pg_temp.pack('a') ? 'categories') and not (pg_temp.pack('a') -> 'catalogue' -> 0 ? 'category'), 'A1: without categories the pack has no new key');
select is(pg_temp.go('a_owner', 'sell_category_create', format('%L, %L', tests.rid('k1'), '  Kanchipuram   pattu ')), jsonb_build_object('created', true, 'item', jsonb_build_object('id', tests.rid('k1'), 'name', 'Kanchipuram pattu', 'order', 1, 'products', 0, 'entries', 0, 'list_items', 1)),
          'A2: the Owner makes one; the list line with the same word is counted with it');
select is(pg_temp.go('a_admin', 'sell_category_create', format('%L, %L', tests.rid('k2'), 'Dharmavaram pattu')) ->> 'created', 'true', 'A3: an Admin too');
select is(pg_temp.go(u, 'sell_category_create', format('%L, %L', gen_random_uuid(), 'X')), '"ERR:42501"'::jsonb, 'A4: not ' || u) from unnest(array['a_sales', 'a_viewer', 'b_owner', 'anon']) u;
select is(pg_temp.go(u, 'sell_category_assign', format('%L, null, %L', tests.rid('k1'), jsonb_build_array(jsonb_build_object('kind', 'product', 'id', tests.rid('i1'))))), '"ERR:42501"'::jsonb, 'A5: nor sort items: ' || u) from unnest(array['a_sales', 'a_viewer', 'b_owner', 'anon']) u;
select is(array[pg_temp.go('a_viewer', 'sell_category_rename', format('%L, %L', tests.rid('k1'), 'X')), pg_temp.go('a_viewer', 'sell_category_remove', format('%L', tests.rid('k1'))), pg_temp.go('a_viewer', 'sell_categories_order', format('array[%L]::uuid[]', tests.rid('k1'))), pg_temp.go('a_viewer', 'sell_category_material')],
          array_fill('"ERR:42501"'::jsonb, array[4]), 'A6: a Viewer may not rename, remove, order or see proposals');
select is(jsonb_array_length(pg_temp.go('a_viewer', 'sell_categories_list') -> 'items'), 2, 'A7: but reads the list');
select is(pg_temp.go('b_owner', 'sell_categories_list'), '"ERR:42501"'::jsonb, 'A8: another business does not');
select is(pg_temp.at('b_owner', 'select count(*)::text from public.sell_categories'), '0', 'A9: also not from the table');
select is(pg_temp.go('b_owner', 'sell_category_rename', format('%L, %L', tests.rid('k1'), 'Mine'), 'b'), '"ERR:23503"'::jsonb, 'A10: nor renames ours through its own');

-- B
select is(pg_temp.go('a_owner', 'sell_category_create', format('%L, %L', tests.rid('k1'), 'kanchipuram pattu')) ->> 'created', 'false', 'B1: the same id again is a retry');
select is(pg_temp.go('a_owner', 'sell_category_create', format('%L, %L', gen_random_uuid(), 'KANCHIPURAMpattu')), '"ERR:SM965"'::jsonb, 'B2: the same name without case and spaces is taken');
select is(pg_temp.go('b_owner', 'sell_category_create', format('%L, %L', gen_random_uuid(), 'Kanchipuram pattu'), 'b') ->> 'created', 'true', 'B3: another business may have the same word');
select is(pg_temp.go('a_owner', 'sell_category_create', format('%L, %L', gen_random_uuid(), n)), '"ERR:22023"'::jsonb, 'B4: refused: ' || left(n, 12)) from unnest(array['', '   ', repeat('a', 61), 'mail me@shop.example', 'a' || chr(8203) || 'b']) n;
select is(pg_temp.go('a_owner', 'sell_categories_order', format('array[%L, %L]::uuid[]', tests.rid('k2'), tests.rid('k1'))) -> 'items' -> 0 ->> 'name', 'Dharmavaram pattu', 'B5: the shop''s own order');
select is(pg_temp.go('a_owner', 'sell_categories_order', format('array[%s]::uuid[]', a)), '"ERR:SM967"'::jsonb, 'B6: a set that is not the present one is refused')
  from unnest(array[quote_literal(tests.rid('k1')), format('%L, %L, %L', tests.rid('k1'), tests.rid('k1'), tests.rid('k2')), format('%L, %L', tests.rid('k1'), gen_random_uuid())]) a;

-- C
select is(pg_temp.go('a_owner', 'sell_category_assign', format('%L, null, %L', tests.rid('k1'), jsonb_build_array(jsonb_build_object('kind', 'product', 'id', tests.rid('i1')), jsonb_build_object('kind', 'product', 'id', tests.rid('ib')), jsonb_build_object('kind', 'entry', 'id', tests.rid('e2'))))),
          jsonb_build_object('refused', jsonb_build_array(jsonb_build_object('kind', 'product', 'id', tests.rid('ib'), 'reason', 'not_found'), jsonb_build_object('kind', 'entry', 'id', tests.rid('e2'), 'reason', 'not_found'))), 'C1: a foreign item and a removed entry are named');
select is((select count(*) from public.catalogue_items where category_id is not null), 0::bigint, 'C2: and nothing was changed, here or there');
select is(pg_temp.go('a_owner', 'sell_category_assign', format('null, %L, %L', 'Made for nothing', jsonb_build_array(jsonb_build_object('kind', 'product', 'id', tests.rid('ib'))))) ? 'refused'
          and not exists (select 1 from public.sell_categories where name = 'Made for nothing'), true, 'C3: a refused call makes no category either');
select is(pg_temp.go('a_admin', 'sell_category_assign', format('%L, null, %L', tests.rid('k1'), jsonb_build_array(jsonb_build_object('kind', 'product', 'id', tests.rid('i1')), jsonb_build_object('kind', 'product', 'id', tests.rid('i2')), jsonb_build_object('kind', 'product', 'id', tests.rid('i2')), jsonb_build_object('kind', 'entry', 'id', tests.rid('e1'))))),
          jsonb_build_object('category', jsonb_build_object('id', tests.rid('k1'), 'name', 'Kanchipuram pattu'), 'changed', 3, 'unchanged', 0, 'created', false), 'C4: several at once, one named twice counts once');
select is((select updated_at from public.catalogue_items where id = tests.rid('i1')), '2026-12-01'::timestamptz, 'C5: the item is not "changed" by it (the newest items of a call stay the newest)');
select is(pg_temp.go('a_owner', 'sell_category_assign', format('null, %L, %L', 'kanchipuram PATTU', jsonb_build_array(jsonb_build_object('kind', 'product', 'id', tests.rid('i1'))))), jsonb_build_object('category', jsonb_build_object('id', tests.rid('k1'), 'name', 'Kanchipuram pattu'), 'changed', 0, 'unchanged', 1, 'created', false), 'C6: by name: the one that is there');
select is((select jsonb_build_object('n', x -> 'category' -> 'name', 'made', x -> 'created') from pg_temp.go('a_owner', 'sell_category_assign', format('null, %L, %L', 'Stitching', jsonb_build_array(jsonb_build_object('kind', 'entry', 'id', tests.rid('e1'))))) x), '{"n": "Stitching", "made": true}'::jsonb, 'C7: or a new one');
select is(pg_temp.go('a_owner', 'sell_category_assign', a), '"ERR:22023"'::jsonb, 'C8: not valid: ' || a)
  from unnest(array['null, null, ''[]''', 'null, '' '', ''[{"kind": "product", "id": "' || tests.rid('i1') || '"}]''', 'null, null, ''[{"kind": "row", "id": "' || tests.rid('i1') || '"}]''', 'null, null, ''[{"kind": "product", "id": "x"}]''', 'null, null, ''{}''']) a;
select is(pg_temp.go('a_owner', 'sell_category_assign', format('%L, null, %L', gen_random_uuid(), jsonb_build_array(jsonb_build_object('kind', 'product', 'id', tests.rid('i1'))))), '"ERR:23503"'::jsonb, 'C9: an unknown category');

update public.catalogue_items set category_id = null, colours = '{red,gold}' where id = tests.rid('i2');
select is((select updated_at from public.catalogue_items where id = tests.rid('i2')), now(), 'C10: with another change in the same write it is a change of the item');
update public.catalogue_items set category_id = tests.rid('k1') where id = tests.rid('i2');

-- D
select is(pg_temp.go('a_viewer', 'catalogue_get', format('%L', tests.rid('i1'))) -> 'category', jsonb_build_object('id', tests.rid('k1'), 'name', 'Kanchipuram pattu'), 'D1: an item carries its category');
select is(pg_temp.go('a_viewer', 'catalogue_get', format('%L', tests.rid('i3'))) -> 'category', 'null'::jsonb, 'D2: or null');
select is((select jsonb_agg(x ->> 'name') from jsonb_array_elements(pg_temp.go('a_owner', 'catalogue_search', format('p_include_inactive => true, p_category => %L', tests.rid('k1')))) x), '["Bridal red", "Temple border"]'::jsonb, 'D3: the items of one category');
select is((select jsonb_agg(x ->> 'name') from jsonb_array_elements(pg_temp.go('a_owner', 'catalogue_search', 'p_include_inactive => true, p_no_category => true')) x), '["Not for the phone"]'::jsonb, 'D4: the ones without');
select is(jsonb_array_length(pg_temp.go('a_owner', 'catalogue_search', 'p_include_inactive => true')), 3, 'D5: all, as before');
select is(pg_temp.go('a_viewer', 'sell_entry_list', format('p_style => %L', 'services')) -> 'items' -> 0 -> 'category' ->> 'name', 'Stitching', 'D6: an entry too');
select is(array[jsonb_array_length(pg_temp.go('a_viewer', 'sell_entry_list', format('p_style => %L, p_category => %L', 'services', tests.rid('k1'))) -> 'items'), jsonb_array_length(pg_temp.go('a_viewer', 'sell_entry_list', format('p_style => %L, p_no_category => true', 'services')) -> 'items')], array[0, 0], 'D7: and its list is filtered');
select is(pg_temp.go('a_owner', 'sell_entry_put', format('%L, %L, %L, %L', 'services', tests.rid('e1'), 'Fall, pico', '{}')) -> 'item' -> 'category' ->> 'name', 'Stitching', 'D8: saving an entry keeps its category');

-- G (before the renames)
select is(pg_temp.pack('a') -> 'categories', '[{"name": "Kanchipuram pattu", "names": ["Bridal red", "Temple border"]}, {"name": "Stitching", "names": ["Fall, pico"]}]'::jsonb, 'G1: the categories that hold something, with names and no number');
select is((select x ->> 'category' from jsonb_array_elements(pg_temp.pack('a') -> 'catalogue') x where x ->> 'name' = 'Bridal red'), 'Kanchipuram pattu', 'G2: an item with its category');
select is(pg_temp.go('a_owner', 'sell_category_assign', format('null, %L, %L', 'Secret kind', jsonb_build_array(jsonb_build_object('kind', 'product', 'id', tests.rid('i3'))))) ->> 'created', 'true', 'G3: (an item the assistant must not tell)');
select ok(position('Secret kind' in pg_temp.pack('a')::text) = 0, 'G4: its category is not told');
update public.catalogue_items set stock_status = 'out_of_stock' where tenant_id = tests.tid('a') and id in (tests.rid('i1'), tests.rid('i2'));
select is(pg_temp.pack('a') -> 'categories' -> 0, '{"name": "Kanchipuram pattu", "names": []}'::jsonb, 'G5: sold-out items are not named; the list line keeps the word');
select ok(not (pg_temp.pack('b') ? 'categories'), 'G6: another shop hears nothing of it');

-- L: a price save, from the item page or the one save for prices (998865, 998867), leaves the category; and a category leaves the price
select is(pg_temp.go('a_owner', 'prices_set', format('gen_random_uuid(), %L', jsonb_build_array(jsonb_build_object('kind', 'catalogue', 'id', tests.rid('i1'), 'price_paise', 1250000), jsonb_build_object('kind', 'entry', 'id', tests.rid('e1'), 'price_paise', 15000)))) ->> 'ok', 'true', 'L1: prices saved for an item and an entry that have a category');
select is(pg_temp.at('a_owner', format('select public.catalogue_item_save(%L, %L, %L, %L, %L, %L, null, %L, %L, %L, false, 1300000, true, null)::text', tests.rid('i1'), tests.tid('a'), 'Bridal red', 'kanchi_pattu', '{red}', 'none', '{}', '10k_25k', 'out_of_stock'))::jsonb
          ->> 'created', 'false', 'L2: and from the item page');
select is((select (x -> 'category' ->> 'name') || '/' || (x ->> 'price_paise') from pg_temp.go('a_viewer', 'catalogue_get', format('%L', tests.rid('i1'))) x), 'Kanchipuram pattu/1300000', 'L3: the item has both');
select is((select (x ->> 'price_paise') || '/' || (x -> 'category' ->> 'name') from pg_temp.go('a_viewer', 'sell_entry_get', format('%L, %L', 'services', tests.rid('e1'))) x), '15000/Stitching', 'L4: the entry too');
select is(pg_temp.go('a_owner', 'sell_category_assign', format('%L, null, %L', tests.rid('k2'), jsonb_build_array(jsonb_build_object('kind', 'product', 'id', tests.rid('i1'))))) ->> 'changed', '1', 'L5: moved to another category');
select is((select price_paise from public.catalogue_items where id = tests.rid('i1')), 1300000::bigint, 'L6: the price stays');
select is(pg_temp.go('a_owner', 'sell_category_assign', format('%L, null, %L', tests.rid('k1'), jsonb_build_array(jsonb_build_object('kind', 'product', 'id', tests.rid('i1'))))) ->> 'changed', '1', 'L7: and back');

-- E
select is(pg_temp.go('a_owner', 'sell_category_rename', format('%L, %L', tests.rid('k1'), 'Kanchi silk')) ->> 'list_items', '1', 'E1: a new name');
select is((select choices from public.sell_list_columns where id = tests.rid('c1')), array['Kanchi silk', 'Cotton'], 'E2: the list''s word went with it, in its place');
select is((select cells ->> 'cat' from public.sell_list_rows where id = tests.rid('r1')) || '/' || (select cells ->> 'cat' from public.sell_list_rows where id = tests.rid('r2')), 'Kanchi silk/Cotton', 'E3: and its lines; the others stay');
select is(pg_temp.go('a_owner', 'sell_category_rename', format('%L, %L', tests.rid('k1'), n)), to_jsonb('ERR:' || c), 'E4: refused: ' || n) from (values ('Cotton', 'SM965'), ('dharmavaram PATTU', 'SM965'), (repeat('Long ', 9), 'SM968'), ('', '22023')) t(n, c);
select is(pg_temp.go('a_owner', 'sell_category_rename', format('%L, %L', tests.rid('k2'), repeat('L', 60))) ->> 'name', repeat('L', 60), 'E5: a word no list uses may be long');
-- a line whose word the column's choices do not hold any more; and a list of people with the same words
set local session_replication_role = replica;
insert into public.sell_categories (id, tenant_id, name, created_by) values (tests.rid('kg'), tests.tid('a'), 'Gold club', tests.uid('a_owner')), (tests.rid('kd'), tests.tid('a'), 'Mysore', tests.uid('a_owner'));
insert into public.sell_list_rows (id, tenant_id, list_id, name, cells, active, created_by) values
  (tests.rid('r4'), tests.tid('a'), tests.rid('l1'), 'Dropped word', '{"cat": "MYSORE"}', true, tests.uid('a_owner')), (tests.rid('r5'), tests.tid('a'), tests.rid('l1'), 'Dropped word, hidden', '{"cat": "Mysore"}', false, tests.uid('a_owner')),
  (tests.rid('r6'), tests.tid('a'), tests.rid('l1'), 'Another dropped word', '{"cat": "Banaras"}', true, tests.uid('a_owner'));
set local session_replication_role = origin;
select is((select x ->> 'list_items' from jsonb_array_elements(pg_temp.go('a_owner', 'sell_categories_list') -> 'items') x where x ->> 'name' = 'Mysore'), '1', 'E6: a dropped word is counted');
select is(pg_temp.go('a_owner', 'sell_category_rename', format('%L, %L', tests.rid('kd'), 'banaras')), '"ERR:SM965"'::jsonb, 'E7: and never made one with another word of the lines');
select is(pg_temp.go('a_owner', 'sell_category_rename', format('%L, %L', tests.rid('kd'), repeat('L', 41))), '"ERR:SM968"'::jsonb, 'E8: nor made too long for a line');
select is(pg_temp.go('a_owner', 'sell_category_rename', format('%L, %L', tests.rid('kd'), 'Mysore silk')) ->> 'list_items', '1', 'E9: renamed, and still counted');
select is((select array_agg(cells ->> 'cat' order by name) from public.sell_list_rows where id in (tests.rid('r4'), tests.rid('r5'))), array['Mysore silk', 'Mysore silk'], 'E10: the lines with it, hidden ones too');
select is((select choices from public.sell_list_columns where id = tests.rid('c1')), array['Kanchi silk', 'Cotton'], 'E11: the choices stay as the shop has them');
select is((select x ->> 'list_items' from jsonb_array_elements(pg_temp.go('a_owner', 'sell_categories_list') -> 'items') x where x ->> 'name' = 'Gold club'), '0', 'E12: a list of people is not counted');
select is(pg_temp.go('a_owner', 'sell_category_rename', format('%L, %L', tests.rid('kg'), 'Silver club')) ->> 'name', 'Silver club', 'E13: the category gets its new name');
select is((select choices[1] from public.sell_list_columns where id = tests.rid('c2')) || '/' || (select cells ->> 'cat' from public.sell_list_rows where id = tests.rid('r3')), 'Gold club/Gold club', 'E14: and the list of people keeps its word');

-- H
select is(pg_temp.go('a_owner', 'sell_rows_import', format('%L, %L', tests.rid('l1'), '[{"name": "Two", "cells": {"cat": "Cotton"}}, {"name": "New one", "cells": {"cat": "Uppada"}}]')), '"ERR:SM848"'::jsonb, 'H1: a word the column does not have refuses the import, as before');
select is((select choices from public.sell_list_columns where id = tests.rid('c1')), array['Kanchi silk', 'Cotton'], 'H2: the choices are untouched');
select is((select count(*) from public.sell_list_rows where tenant_id = tests.tid('a') and name in ('Two', 'New one')), 0::bigint, 'H3: and nothing is written');
select is(pg_temp.go('a_owner', 'sell_rows_import', format('%L, %L', tests.rid('l1'), '[{"name": "Two", "cells": {"cat": "Cotton"}}]')), '{"created": 1, "updated": 0}'::jsonb, 'H4: a word it has goes in');

-- I
select ok(m -> 'lists' = '["Kanchi silk", "Cotton"]'::jsonb and m -> 'starters' ? 'Silk' and position('Gold club' in m::text) = 0, 'I1: the lists'' words and the business type''s; never those of a list of people') from pg_temp.go('a_owner', 'sell_category_material') m;
select is(m -> 'possible_same' -> 0, jsonb_build_object('product', jsonb_build_object('id', tests.rid('i1'), 'name', 'Bridal red'), 'list', jsonb_build_object('id', tests.rid('l1'), 'name', 'Sarees'), 'row', jsonb_build_object('id', tests.rid('r1'), 'name', 'BRIDAL Red')), 'I2: the same name in both places') from pg_temp.go('a_owner', 'sell_category_material') m;
select is(m -> 'items', '[]'::jsonb, 'I3: every item has a category here') from pg_temp.go('a_owner', 'sell_category_material') m;

-- F
select is(pg_temp.go('a_owner', 'sell_category_remove', format('%L', tests.rid('k1'))), '{"removed": true, "products": 2, "entries": 0}'::jsonb, 'F1: removing says how many are now without one');
select is((select count(*) from public.catalogue_items where tenant_id = tests.tid('a') and category_id is null), 2::bigint, 'F2: the items are all still there');
select is((select cells ->> 'cat' from public.sell_list_rows where id = tests.rid('r1')), 'Kanchi silk', 'F3: the list keeps its word');
select is(pg_temp.go('a_owner', 'sell_category_remove', format('%L', tests.rid('k1'))), '{"removed": true, "products": 0, "entries": 0}'::jsonb, 'F4: again is fine');
select is(pg_temp.go('a_owner', 'sell_category_create', format('%L, %L', gen_random_uuid(), 'Kanchi silk')) ->> 'created', 'true', 'F5: the name is free again');
select is(pg_temp.go('a_owner', 'sell_categories_list') -> 'without_category', '{"products": 2, "entries": 0}'::jsonb, 'F6: the count of the ones without');
select ok((select count(*) from public.audit_events where tenant_id = tests.tid('a') and action like 'sell_category.%') > 5, 'F7: every change is in the audit log');

-- the limit (last)
set local session_replication_role = replica;
insert into public.sell_categories (id, tenant_id, name, created_by) select gen_random_uuid(), tests.tid('b'), 'Kind ' || g, tests.uid('b_owner') from generate_series(1, 59) g;
set local session_replication_role = origin;
select is(pg_temp.go('b_owner', 'sell_category_create', format('%L, %L', gen_random_uuid(), 'One more'), 'b'), '"ERR:SM966"'::jsonb, 'K1: at most 60');

-- J
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname in ('category_key', 'category_error', 'category_writer', 'sell_category_ref', 'sell_category_lines', 'sell_categories_json', 'sell_category_one', 'sell_category_add', 'phone_categories')
            and (has_function_privilege('authenticated', p.oid, 'execute') or has_function_privilege('anon', p.oid, 'execute'))), 0::bigint, 'J1: the helpers stay internal');
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and (p.proname like 'sell_categor%' or p.proname in ('catalogue_search', 'sell_entry_list'))
            and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute') and p.proconfig::text like '%search_path=%'), 9::bigint, 'J2: the doors: signed-in only, with a fixed search_path, and one version of each');

select * from finish();
rollback;
