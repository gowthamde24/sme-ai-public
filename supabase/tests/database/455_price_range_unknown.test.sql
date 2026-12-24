-- A saree without a price range, and a count that corrects the stock status (migration 20261231998800).
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();

create function pg_temp.save(p_item text, p_band text, p_stock text default 'in_stock', p_user text default 'a_owner', p_fabric text default 'soft_silk') returns text language plpgsql as $$
begin
  perform tests.as_aal('aal2');
  return tests.sqlstate_as(tests.uid(p_user), format($q$select public.catalogue_item_save(%L, %L, 'Red saree', %L, array['red'], 'none', null, '{}'::text[], %L, %L, false, null, false)$q$,
                                                    tests.rid(p_item), tests.tid('a'), p_fabric, p_band, p_stock));
end $$;
create function pg_temp.count(p_item text, p_n text, p_user text default 'a_owner') returns text language plpgsql as $$
begin
  perform tests.as_aal('aal2');
  return tests.scalar_as(tests.uid(p_user), format($q$select x ->> 'stock_status' || '/' || coalesce(x ->> 'quantity', '-') from public.catalogue_quantity_set(%L, %L, %s) x$q$, tests.tid('a'), tests.rid(p_item), p_n));
exception when others then return 'ERR:' || sqlstate;
end $$;

select is(pg_temp.save('p1', null), 'ok', 'A1 a saree is saved without a price range');
select is((select price_band from public.catalogue_items where id = tests.rid('p1')), null, 'A2 ... and none is made up');
select is(pg_temp.save('p1', '5k_10k'), 'ok', 'A3 a range can come later');
select is(pg_temp.save('p1', null), 'ok', 'A4 ... and go again');
select isnt(pg_temp.save('p2', 'cheap'), 'ok', 'A5 a word outside the list is still refused');
select isnt(pg_temp.save('p2', '5k_10k', 'in_stock', 'a_owner', null), 'ok', 'A6 the fabric is still needed');
select is(pg_temp.save('p2', null, 'in_stock', 'a_sales'), '42501', 'A7 Sales still cannot save');
select ok((select prosecdef and 'search_path=""' = any (proconfig) from pg_proc where oid = 'public.catalogue_item_save(uuid, uuid, text, text, text[], text, text, text[], text, text, boolean, bigint, boolean, boolean)'::regprocedure), 'A8 the function runs as before: definer, empty search_path');
select ok(not has_function_privilege('anon', 'public.catalogue_item_save(uuid, uuid, text, text, text[], text, text, text[], text, text, boolean, bigint, boolean, boolean)', 'execute')
          and has_function_privilege('authenticated', 'public.catalogue_item_save(uuid, uuid, text, text, text[], text, text, text[], text, text, boolean, bigint, boolean, boolean)', 'execute')
          and not has_function_privilege('anon', 'public.catalogue_quantity_set(uuid, uuid, integer)', 'execute')
          and has_function_privilege('authenticated', 'public.catalogue_quantity_set(uuid, uuid, integer)', 'execute'), 'A9 the rights are as they were');

select is(pg_temp.count('p1', '4'), 'in_stock/4', 'B1 a count above 0 leaves the status');
select is(pg_temp.count('p1', '0'), 'out_of_stock/0', 'B2 a count of 0 is out of stock');
select is(pg_temp.count('p1', '3'), 'in_stock/3', 'B3 ... and a count above 0 brings it back');
select is(pg_temp.save('p1', null, 'out_of_stock'), 'ok', 'B4 marked out by hand while 3 are counted');
select is(pg_temp.count('p1', '5'), 'out_of_stock/5', 'B5 ... then a count does not bring it back: the owner is asked');
select is(pg_temp.save('p3', null, 'out_of_stock'), 'ok', 'B6 marked out by hand, never counted');
select is(pg_temp.count('p3', '2'), 'out_of_stock/2', 'B7 ... the same');
select is(pg_temp.save('p4', null, 'made_to_order'), 'ok', 'B8 made to order');
select is(pg_temp.count('p4', '2'), 'made_to_order/2', 'B9 ... stays made to order');
select is(pg_temp.count('p4', 'null'), 'made_to_order/-', 'B10 to stop counting changes no status');
select is(pg_temp.count('p4', '1', 'a_sales'), 'ERR:42501', 'B11 Sales still cannot set a count');
select is(pg_temp.count('p4', '0'), 'out_of_stock/0', 'C1 made to order, then a count of 0: out of stock');
select is(pg_temp.count('p4', '0'), 'out_of_stock/0', 'C2 ... also when it is said twice');
select is(pg_temp.count('p4', '6'), 'made_to_order/6', 'C3 ... and a count above 0 makes it made to order again');
select is(pg_temp.save('p4', null, 'out_of_stock'), 'ok', 'C4 the web form saves the status first');
select is(pg_temp.count('p4', '0'), 'out_of_stock/0', 'C5 ... then the count');
select is(pg_temp.save('p4', null, 'out_of_stock'), 'ok', 'C6 another field is saved while it is out');
select is(pg_temp.count('p4', '2'), 'made_to_order/2', 'C7 ... and it still comes back as made to order');
select is(pg_temp.save('p4', null, 'in_stock'), 'ok', 'C8 the owner says in stock');
select is(pg_temp.count('p4', '0') || ' ' || pg_temp.count('p4', '2'), 'out_of_stock/0 in_stock/2', 'C9 ... then it comes back in stock');
-- whoever writes the status (the stock import, the building materials): a plain update stands for them
select is(pg_temp.save('p4', null, 'made_to_order') || ' ' || pg_temp.count('p4', '0'), 'ok out_of_stock/0', 'C10 made to order, out by its count');
update public.catalogue_items set stock_status = 'in_stock' where id = tests.rid('p4');
update public.catalogue_items set stock_status = 'out_of_stock' where id = tests.rid('p4');
select is(pg_temp.count('p4', '2'), 'in_stock/2', 'C11 it was last in stock: it comes back in stock');
update public.catalogue_items set stock_status = 'made_to_order' where id = tests.rid('p4');
update public.catalogue_items set stock_status = 'out_of_stock', quantity = 0 where id = tests.rid('p4');
select is(pg_temp.count('p4', '2'), 'made_to_order/2', 'C12 it was last made to order: it comes back as that');

select * from finish();
rollback;
