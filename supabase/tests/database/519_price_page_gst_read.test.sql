-- The price page reads the saved GST answers straight from the tables with the caller's token (998870, no new database function): every member of the shop reads
-- gst_bps, gst_included and min_qty of its catalogue items and entries and gst_bps, gst_included of its lists (null = not answered), nothing of another shop. All data invented.
begin;
select no_plan();
select tests.seed_two_tenants();
insert into public.catalogue_items (id, tenant_id, name, fabric, colours, price_band, price_paise, created_by, gst_bps, gst_included, min_qty) values
  (tests.rid('c1'), tests.tid('a'), 'Kanchi silk, red', 'kanchi_pattu', array['red'], '10k_25k', 1250000, tests.uid('a_owner'), 500, true, 2),
  (tests.rid('c2'), tests.tid('a'), 'Soft silk, green', 'soft_silk', array['green'], '5k_10k', 700000, tests.uid('a_owner'), null, null, null);
insert into public.sell_entries (id, tenant_id, style, name, data, created_by, gst_bps, gst_included, min_qty) values
  (tests.rid('e1'), tests.tid('a'), 'services', 'Blouse stitching', '{"price_paise": 50000}', tests.uid('a_owner'), 0, null, 1);
insert into public.sell_lists (id, tenant_id, name, kind, created_by, gst_bps, gst_included) values (tests.rid('l1'), tests.tid('a'), 'Rates', 'other', tests.uid('a_owner'), 1800, false);
create function pg_temp.read(p_user text, p_sql text) returns text language sql as $$ select tests.scalar_as(tests.uid(p_user), p_sql) $$;
select is(pg_temp.read('a_viewer', format('select string_agg(concat_ws(''/'', coalesce(gst_bps::text, ''-''), coalesce(gst_included::text, ''-''), coalesce(min_qty::text, ''-'')), '','' order by name) from public.catalogue_items where tenant_id = %L', tests.tid('a'))),
          '500/true/2,-/-/-', 'R1 a member reads the items'' rate, included and minimum (null when not answered)');
select is(pg_temp.read('a_sales', format('select concat_ws(''/'', gst_bps, coalesce(gst_included::text, ''-''), min_qty) from public.sell_entries where id = %L', tests.rid('e1'))), '0/-/1', 'R2 and an entry''s');
select is(pg_temp.read('a_viewer', format('select concat_ws(''/'', gst_bps, gst_included::text) from public.sell_lists where id = %L', tests.rid('l1'))), '1800/false', 'R3 and a list''s one answer');
select is(pg_temp.read('b_owner', format('select count(*)::text from public.catalogue_items where tenant_id = %L', tests.tid('a'))) || pg_temp.read('b_owner', format('select count(*)::text from public.sell_entries where tenant_id = %L', tests.tid('a')))
          || pg_temp.read('b_owner', format('select count(*)::text from public.sell_lists where tenant_id = %L', tests.tid('a'))), '000', 'R4 another shop reads none of it');
select is(has_column_privilege('anon', 'public.catalogue_items', 'gst_bps', 'select'), false, 'R5 anon reads nothing');
select * from finish();
rollback;
