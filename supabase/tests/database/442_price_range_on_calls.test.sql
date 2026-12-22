-- Migration 20261231998670: a price column may be 'up_to'; a row with a 'from' AND an 'up_to' cell reaches the phone pack as ONE range (key price_ranges, only when there is one); neither cell is an exact price.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('outsider@test.local');

create function pg_temp.pack(p_tenant text) returns jsonb language plpgsql as $$
begin return (tests.scalar_as(tests.uid('outsider'), format($q$select public.phone_fact_pack(%L)::text$q$, tests.tid(p_tenant))))::jsonb; end $$;

set local session_replication_role = replica;   -- test data
insert into public.sell_lists (id, tenant_id, name, kind, created_by) values (tests.rid('l1'), tests.tid('a'), 'Sarees', 'products', tests.uid('a_owner')), (tests.rid('l2'), tests.tid('b'), 'Only from', 'products', tests.uid('b_owner'));
insert into public.sell_list_columns (id, tenant_id, list_id, key, label, type, role, billing_period, quote_default, sort_order) values
  (tests.rid('c1'), tests.tid('a'), tests.rid('l1'), 'p_from', 'From (Rs)', 'rupees', 'price', 'from', false, 1),
  (tests.rid('c2'), tests.tid('a'), tests.rid('l1'), 'p_upto', 'Up to (Rs)', 'rupees', 'price', 'up_to', false, 2),
  (tests.rid('c3'), tests.tid('b'), tests.rid('l2'), 'p_from', 'From (Rs)', 'rupees', 'price', 'from', false, 1);
insert into public.sell_list_rows (id, tenant_id, list_id, name, cells, created_by) values
  (tests.rid('r1'), tests.tid('a'), tests.rid('l1'), 'All collections', '{"p_from": "50000", "p_upto": "10000000"}', tests.uid('a_owner')),
  (tests.rid('r2'), tests.tid('a'), tests.rid('l1'), 'Only a from',     '{"p_from": "70000"}', tests.uid('a_owner')),
  (tests.rid('r3'), tests.tid('a'), tests.rid('l1'), 'Upside down',     '{"p_from": "900000", "p_upto": "100"}', tests.uid('a_owner')),
  (tests.rid('r4'), tests.tid('b'), tests.rid('l2'), 'B from only',     '{"p_from": "50000"}', tests.uid('b_owner'));
set local session_replication_role = origin;

select lives_ok($q$update public.sell_list_columns set billing_period = 'up_to' where id = tests.rid('c2')$q$, 'A1: a price column may be up_to');
select throws_ok($q$update public.sell_list_columns set billing_period = 'up_too' where id = tests.rid('c2')$q$, '23514', null, 'A2: and no other new word');

select is(pg_temp.pack('a') -> 'price_ranges', '[{"name": "All collections", "from_paise": 50000, "up_to_paise": 10000000}]'::jsonb, 'B1: one range for the row with both cells; a lone from and an upside-down pair are left out');
select is((select count(*)::int from jsonb_array_elements(coalesce(pg_temp.pack('a') -> 'prices', '[]'::jsonb)) p where (p ->> 'paise')::bigint in (50000, 10000000, 70000)), 0, 'B2: neither a from nor an up-to cell is an exact price');
select ok(not (pg_temp.pack('b') ? 'price_ranges'), 'C1: a business with only a from column has no price_ranges key at all');
select is(pg_temp.pack('b') -> 'prices', '[]'::jsonb, 'C2: and its lone from is still not a price');

select * from finish();
rollback;
