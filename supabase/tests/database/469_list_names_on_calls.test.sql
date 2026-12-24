-- Migration 20261231998809: the names in the owner's lists reach the phone pack (key list_names, only when there is an item): active items of live lists of that shop only, never a price.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('outsider@test.local');

create function pg_temp.pack(p_tenant text, p_user text default 'outsider') returns jsonb language plpgsql as $$
begin return (tests.scalar_as(tests.uid(p_user), format($q$select public.phone_fact_pack(%L)::text$q$, tests.tid(p_tenant))))::jsonb;
exception when others then return to_jsonb('ERR:' || sqlstate); end $$;

select ok(not (pg_temp.pack('a') ? 'list_names'), 'A1: a shop with no list has no key at all');

set local session_replication_role = replica;   -- test data
insert into public.sell_lists (id, tenant_id, name, kind, sort_order, created_by, removed_at) values
  (tests.rid('l1'), tests.tid('a'), 'Sarees', 'products', 1, tests.uid('a_owner'), null),
  (tests.rid('l2'), tests.tid('a'), 'Blouses', 'products', 2, tests.uid('a_owner'), null),
  (tests.rid('l3'), tests.tid('a'), 'Gone list', 'products', 3, tests.uid('a_owner'), now()),
  (tests.rid('l4'), tests.tid('a'), 'Empty list', 'products', 4, tests.uid('a_owner'), null),
  (tests.rid('l5'), tests.tid('b'), 'Other shop', 'products', 1, tests.uid('b_owner'), null);
insert into public.sell_list_columns (id, tenant_id, list_id, key, label, type, choices, role, billing_period, quote_default, sort_order) values
  (tests.rid('c1'), tests.tid('a'), tests.rid('l1'), 'p_from', 'From (Rs)', 'rupees', '{}', 'price', 'from', false, 1),
  (tests.rid('c2'), tests.tid('a'), tests.rid('l2'), 'cat', 'Kind', 'choice', '{Silk}', 'category', null, false, 1);
insert into public.sell_list_rows (id, tenant_id, list_id, name, cells, active, created_at, created_by, removed_at) values
  (tests.rid('r1'), tests.tid('a'), tests.rid('l1'), 'Only a name',  '{}', true, now() - interval '9 hours', tests.uid('a_owner'), null),
  (tests.rid('r2'), tests.tid('a'), tests.rid('l1'), 'A lone from',  '{"p_from": "70000"}', true, now() - interval '8 hours', tests.uid('a_owner'), null),
  (tests.rid('r3'), tests.tid('a'), tests.rid('l1'), 'Hidden',       '{}', false, now() - interval '7 hours', tests.uid('a_owner'), null),
  (tests.rid('r4'), tests.tid('a'), tests.rid('l1'), 'Deleted',      '{}', true, now() - interval '6 hours', tests.uid('a_owner'), now()),
  (tests.rid('r5'), tests.tid('a'), tests.rid('l2'), 'Cut piece',    '{"cat": "Silk"}', true, now(), tests.uid('a_owner'), null),
  (tests.rid('r6'), tests.tid('a'), tests.rid('l3'), 'In a gone list', '{}', true, now(), tests.uid('a_owner'), null),
  (tests.rid('r7'), tests.tid('b'), tests.rid('l5'), 'Of the other shop', '{}', true, now(), tests.uid('b_owner'), null);
set local session_replication_role = origin;

select is(pg_temp.pack('a') -> 'list_names', '[{"list": "Sarees", "total": 2, "names": ["Only a name", "A lone from"]}, {"list": "Blouses", "total": 1, "names": ["Cut piece (Silk)"]}]'::jsonb,
          'B1: names in the owner''s order, the category as the price readers write it; hidden and deleted items, a removed and an empty list stay out');
select is(pg_temp.pack('b') -> 'list_names', '[{"list": "Other shop", "total": 1, "names": ["Of the other shop"]}]'::jsonb, 'B2: each shop has only its own');
select ok(position('70000' in pg_temp.pack('a')::text) = 0, 'B3: a lone from price is nowhere in the pack');
select ok(pg_temp.pack('a') ?& array['notes', 'faqs', 'hours', 'catalogue', 'prices', 'holidays', 'items', 'business_type'], 'B4: every key of before is still there');

set local session_replication_role = replica;
insert into public.sell_list_rows (id, tenant_id, list_id, name, created_at, created_by) select gen_random_uuid(), tests.tid('b'), tests.rid('l5'), 'Item ' || g, now() + g * interval '1 second', tests.uid('b_owner') from generate_series(1, 400) g;
set local session_replication_role = origin;
select is((select (e ->> 'total') || '/' || jsonb_array_length(e -> 'names') from jsonb_array_elements(pg_temp.pack('b') -> 'list_names') e), '401/300', 'C1: at most 300 names a list, and the whole count');

select is(pg_temp.pack('a', 'a_owner') -> 'list_names', pg_temp.pack('a') -> 'list_names', 'D1: the shop''s own Owner reads the same (practice)');
select is(pg_temp.pack('a', 'b_owner'), '"ERR:42501"'::jsonb, 'D2: another shop is refused');
select is(pg_temp.pack('a', 'a_viewer'), '"ERR:42501"'::jsonb, 'D3: and so is a viewer');
select is(has_function_privilege('authenticated', 'app.phone_list_names(uuid, integer)', 'execute') or has_function_privilege('anon', 'app.phone_list_names(uuid, integer)', 'execute'), false, 'D4: the reader stays internal');
select is((select array_agg(p.proconfig::text || p.prosecdef || p.provolatile::text order by p.proname) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where (n.nspname, p.proname) in (('public', 'phone_fact_pack'), ('app', 'phone_list_names'))),
          array['{"search_path=\"\""}trues', '{"search_path=\"\""}trues'], 'D5: both keep their search_path, definer rights and stable');

select * from finish();
rollback;
