-- One save for prices (migration 20261231998865): catalogue items, sell entries and list rows; only the price; all or nothing; repeatable; the Owner only; another shop never.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.save(p_req text, p_items text, p_user text default 'a_owner', p_tenant text default 'a', p_aal text default 'aal2') returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.prices_set(%L, %L, %L::jsonb)::text$q$, tests.tid(p_tenant), tests.rid(p_req), p_items), p_aal) $$;
create function pg_temp.j(p text, k text) returns text language sql as $$ select case when p like 'ERR:%' then p else (p::jsonb) ->> k end $$;
create function pg_temp.res(p text, i int) returns text language sql as $$ select case when p like 'ERR:%' then p else (p::jsonb) -> 'items' -> i ->> 'result' end $$;
create function pg_temp.why(p text, i int) returns text language sql as $$ select case when p like 'ERR:%' then p else (p::jsonb) -> 'items' -> i ->> 'reason' end $$;

insert into public.catalogue_items (id, tenant_id, name, fabric, colours, price_band, price_paise, active, created_by)
values (tests.rid('c1'), tests.tid('a'), 'Kanchi silk, red', 'kanchi_pattu', array['red'], '10k_25k', 1250000, false, tests.uid('a_owner')),
       (tests.rid('cb'), tests.tid('b'), 'Other shop saree', 'kanchi_pattu', array['red'], '10k_25k', 900000, false, tests.uid('b_owner'));
insert into public.sell_entries (id, tenant_id, style, name, data, created_by) values
  (tests.rid('e1'), tests.tid('a'), 'services', 'Blouse stitching', '{"price_paise": 50000}', tests.uid('a_owner')),
  (tests.rid('e2'), tests.tid('a'), 'courses', 'Saree draping class', '{"fee_paise": 150000}', tests.uid('a_owner')),
  (tests.rid('e3'), tests.tid('a'), 'pricelist', 'Wholesale', '{}', tests.uid('a_owner'));
insert into public.sell_lists (id, tenant_id, name, kind, created_by) values (tests.rid('l1'), tests.tid('a'), 'Sarees', 'products', tests.uid('a_owner'));
insert into public.sell_list_columns (id, tenant_id, list_id, key, label, type, role, billing_period) values
  (tests.rid('col_p'), tests.tid('a'), tests.rid('l1'), 'price', 'Price', 'rupees', 'price', 'one_time'), (tests.rid('col_c'), tests.tid('a'), tests.rid('l1'), 'colour', 'Colour', 'text', null, null);
insert into public.sell_list_rows (id, tenant_id, list_id, name, cells, created_by) values (tests.rid('r1'), tests.tid('a'), tests.rid('l1'), 'Mysore silk', '{"price": "800000", "colour": "green"}', tests.uid('a_owner'));

-- A. one save for all three kinds, only the price
create temp table out1 as select pg_temp.save('q1', format('[{"kind":"catalogue","id":"%s","price_paise":1300000},{"kind":"entry","id":"%s","price_paise":55000},{"kind":"entry","id":"%s","price_paise":150000},{"kind":"list_row","id":"%s","column":"price","price_paise":820000}]',
                                                    tests.rid('c1'), tests.rid('e1'), tests.rid('e2'), tests.rid('r1'))) as v;
select is(pg_temp.j((select v from out1), 'ok'), 'true', 'A1: the save went through');
select is(pg_temp.j((select v from out1), 'quotes_updated'), 'false', 'A2: it says the quotes are not updated yet');
select is(array[pg_temp.res((select v from out1), 0), pg_temp.res((select v from out1), 1), pg_temp.res((select v from out1), 2), pg_temp.res((select v from out1), 3)], array['saved', 'saved', 'unchanged', 'saved'], 'A3: saved, saved, unchanged, saved');
select is((select price_paise from public.catalogue_items where id = tests.rid('c1')), 1300000::bigint, 'A4: the item''s price');
select is((select data ->> 'price_paise' from public.sell_entries where id = tests.rid('e1')), '55000', 'A5: the entry''s price');
select is((select cells from public.sell_list_rows where id = tests.rid('r1')), '{"price": "820000", "colour": "green"}'::jsonb, 'A6: the list row''s price cell; the other cell is untouched');
select is((select name from public.catalogue_items where id = tests.rid('c1')), 'Kanchi silk, red', 'A7: nothing but the price changed');
select ok(exists (select 1 from public.audit_events a where a.entity_id = tests.rid('c1') and a.action = 'catalogue_item.update' and a.new_values ->> 'price_paise' = '1300000'), 'A8: audited as an item update (the 30-day undo keeps working)');

-- B. repeatable
select is(pg_temp.j(pg_temp.save('q1', format('[{"kind":"catalogue","id":"%s","price_paise":1300000},{"kind":"entry","id":"%s","price_paise":55000},{"kind":"entry","id":"%s","price_paise":150000},{"kind":"list_row","id":"%s","column":"price","price_paise":820000}]',
                                          tests.rid('c1'), tests.rid('e1'), tests.rid('e2'), tests.rid('r1'))), 'replayed'), 'true', 'B1: the same request again answers the saved result');
select is(pg_temp.save('q1', format('[{"kind":"catalogue","id":"%s","price_paise":1}]', tests.rid('c1'))), 'ERR:22023', 'B2: the same request id with other rows is refused');

-- C. all or nothing
create temp table out2 as select pg_temp.save('q2', format('[{"kind":"catalogue","id":"%s","price_paise":1400000},{"kind":"entry","id":"%s","price_paise":100}]', tests.rid('c1'), tests.rid('e3'))) as v;
select is(pg_temp.j((select v from out2), 'ok'), 'false', 'C1: one bad row: nothing is saved');
select is(pg_temp.why((select v from out2), 1), 'not_a_price_column', 'C2: it says which row and why (a price-list entry''s rates are the quote''s)');
select is(pg_temp.res((select v from out2), 0), 'not_saved', 'C3: the good row says not_saved');
select is((select price_paise from public.catalogue_items where id = tests.rid('c1')), 1300000::bigint, 'C4: the item''s price did not change');
select is(pg_temp.why(pg_temp.save('q3', format('[{"kind":"list_row","id":"%s","column":"colour","price_paise":5000}]', tests.rid('r1'))), 0), 'not_a_price_column', 'C5: a list column that is not a price');
select is(pg_temp.why(pg_temp.save('q4', format('[{"kind":"catalogue","id":"%s","price_paise":50}]', tests.rid('c1'))), 0), 'invalid_amount', 'C6: an amount under Rs 1');
select is(pg_temp.why(pg_temp.save('q4b', format('[{"kind":"catalogue","id":"%s","price_paise":200000000}]', tests.rid('c1'))), 0), 'invalid_amount', 'C6b: above Rs 10 lakh for a saree item (the table''s limit)');
select is(pg_temp.why(pg_temp.save('q5', format('[{"kind":"catalogue","id":"%s","price_paise":1000}]', tests.rid('cb'))), 0), 'not_found', 'C7: another shop''s item is not found');
select is((select price_paise from public.catalogue_items where id = tests.rid('cb')), 900000::bigint, 'C8: ...and unchanged');

-- D. null removes; who may
select is(pg_temp.j(pg_temp.save('q6', format('[{"kind":"entry","id":"%s","price_paise":null},{"kind":"list_row","id":"%s","column":"price","price_paise":null}]', tests.rid('e1'), tests.rid('r1'))), 'ok'), 'true', 'D1: null removes the price');
select ok((select not (data ? 'price_paise') from public.sell_entries where id = tests.rid('e1')) and (select not (cells ? 'price') from public.sell_list_rows where id = tests.rid('r1')), 'D2: removed in both');
select is(pg_temp.save('q7', format('[{"kind":"catalogue","id":"%s","price_paise":1000}]', tests.rid('c1')), 'a_admin'), 'ERR:42501', 'D3: an Admin cannot (the Owner sets prices)');
select is(pg_temp.save('q7', format('[{"kind":"catalogue","id":"%s","price_paise":1000}]', tests.rid('c1')), 'a_sales'), 'ERR:42501', 'D4: Sales cannot');
select is(pg_temp.save('q7', format('[{"kind":"catalogue","id":"%s","price_paise":1000}]', tests.rid('c1')), 'b_owner', 'a'), 'ERR:42501', 'D5: another shop''s Owner cannot');
select is(pg_temp.save('q8', '[]'), 'ERR:22023', 'D6: an empty save is refused');
select * from finish();
rollback;
