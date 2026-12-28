-- Quotes follow the prices the shop sets (migration 20261231998870): links and the automatic product, the quote-ready rule, one version per call that copies the previous
-- rows, an item leaving, no version when nothing changes, quotes_missing, a saved quote that never changes, prices that include GST (inclusive quotes, the mixed refusal),
-- the product and material pages through the one price write, another shop never, who may. All data is invented.
--   A structure   B quote-ready and the first link   C one version per call   D leaving, nothing changes   E the item, product and material pages
--   F a saved quote never changes   G prices that include GST   H another shop, who may
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select app.operator_seed_quote_reference_data('tenant-a');

create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.j(p text, k text) returns text language sql as $$ select case when p like 'ERR:%' then p else (p::jsonb) ->> k end $$;
create function pg_temp.fields(p_items text, p_user text default 'a_owner', p_tenant text default 'a', p_aal text default 'aal2') returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.price_quote_fields_set(%L, %L, %L::jsonb)::text$q$, tests.tid(p_tenant), gen_random_uuid(), p_items), p_aal) $$;
create function pg_temp.prices(p_items text, p_user text default 'a_owner', p_tenant text default 'a') returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.prices_set(%L, %L, %L::jsonb)::text$q$, tests.tid(p_tenant), gen_random_uuid(), p_items)) $$;
create function pg_temp.versions(p_tenant text default 'a') returns int language sql as $$ select count(*)::int from public.price_list_versions where tenant_id = tests.tid(p_tenant) $$;
create function pg_temp.latest(p_tenant text default 'a') returns uuid language sql as $$
  select id from public.price_list_versions where tenant_id = tests.tid(p_tenant) order by version_no desc limit 1 $$;
create function pg_temp.prod(p_item text) returns uuid language sql as $$ select product_id from public.price_item_links where item_id = tests.rid(p_item) $$;
-- the row of an item in the latest version: price/moq/tax/included
create function pg_temp.row(p_item text) returns text language sql as $$
  select coalesce((select i.unit_price_paise || '/' || i.minimum_order_quantity || '/' || i.tax_bps || '/' || coalesce(i.tax_included::text, '-') from public.price_list_items i
                    where i.version_id = pg_temp.latest() and i.product_id = pg_temp.prod(p_item)), 'none') $$;
create function pg_temp.missing(p text, p_item text) returns text language sql as $$
  select case when p like 'ERR:%' then p else coalesce((select string_agg(m, ',') from jsonb_array_elements((p::jsonb) -> 'quotes_missing') x, jsonb_array_elements_text(x -> 'missing') m
                                                         where x ->> 'id' = tests.rid(p_item)::text), '') end $$;
create function pg_temp.c(p_item text) returns text language sql as $$ select format('{"kind": "catalogue", "id": "%s"', tests.rid(p_item)) $$;
create function pg_temp.e(p_item text) returns text language sql as $$ select format('{"kind": "entry", "id": "%s"', tests.rid(p_item)) $$;

insert into public.catalogue_items (id, tenant_id, name, fabric, colours, price_band, price_paise, active, created_by)
values (tests.rid('c1'), tests.tid('a'), 'Kanchi silk, red', 'kanchi_pattu', array['red'], '10k_25k', 1250000, false, tests.uid('a_owner')),
       (tests.rid('c2'), tests.tid('a'), 'Soft silk, green', 'soft_silk', array['green'], '5k_10k', 700000, false, tests.uid('a_owner')),
       (tests.rid('cb'), tests.tid('b'), 'Other shop saree', 'kanchi_pattu', array['red'], '10k_25k', 900000, false, tests.uid('b_owner'));
insert into public.sell_entries (id, tenant_id, style, name, data, created_by) values
  (tests.rid('e1'), tests.tid('a'), 'services', 'Blouse stitching', '{"price_paise": 50000}', tests.uid('a_owner')),
  (tests.rid('e2'), tests.tid('a'), 'courses', 'Saree draping class', '{"fee_paise": 150000}', tests.uid('a_owner')),
  (tests.rid('e3'), tests.tid('a'), 'properties', 'Show flat', '{"price_paise": 250000000}', tests.uid('a_owner'));

-- ===== A. structure =====
select is((select relrowsecurity and relforcerowsecurity from pg_class where oid = 'public.price_item_links'::regclass), true, 'A1 the link table has RLS enabled and forced');
select is(has_table_privilege('authenticated', 'public.price_item_links', 'select') and not has_table_privilege('authenticated', 'public.price_item_links', 'insert, update, delete')
          and not has_table_privilege('anon', 'public.price_item_links', 'select'), true, 'A2 members read the links; no client writes them; anon reads nothing');
select is(has_function_privilege('authenticated', 'app.quote_prices_follow(uuid,jsonb,uuid)', 'execute') or has_function_privilege('anon', 'app.quote_prices_follow(uuid,jsonb,uuid)', 'execute')
          or has_function_privilege('service_role', 'app.quote_prices_follow(uuid,jsonb,uuid)', 'execute'), false, 'A3 the follow function is executable by no client');
select is((select count(*)::int from public.price_list_items where tax_included is not null), 0, 'A4 every existing price-list row keeps tax_included null');
select is((select prosecdef and proconfig::text = '{"search_path=\"\""}' from pg_proc where oid = 'app.quote_prices_follow(uuid,jsonb,uuid)'::regprocedure), true, 'A5 definer, empty search_path');
create temp table v1 as select pg_temp.latest() as id, app.quote_price_version_normalised(tests.tid('a'), pg_temp.latest()) as norm, (select content_sha256 from public.price_list_versions where id = pg_temp.latest()) as sha;
select is((select app.quote_content_hash(norm) from v1), (select sha from v1), 'A6 an existing version still hashes to its stored hash (tax_included adds nothing to it)');

-- ===== B. quote-ready and the first link =====
select is(pg_temp.missing(pg_temp.fields('[' || pg_temp.c('c1') || ', "gst_bps": 500}]'), 'c1'), 'gst_included,min_qty', 'B1 GST rate only: not quote-ready, gst_included and min_qty are missing');
select is(pg_temp.versions() || '|' || (select count(*) from public.price_item_links)::text, '1|0', 'B2 no version and no link yet');
select is(pg_temp.missing(pg_temp.fields('[' || pg_temp.c('c1') || ', "gst_included": false}]'), 'c1'), 'min_qty', 'B3 min_qty is never defaulted');
create temp table r1 as select pg_temp.fields('[' || pg_temp.c('c1') || ', "min_qty": 1}]') as r;
select is(pg_temp.j((select r from r1), 'quotes_updated'), 'true', 'B4 all four said: quotes_updated true');
select is(pg_temp.missing((select r from r1), 'c1'), '', 'B5 and nothing is missing');
select is((select p.sku || '|' || p.name || '|' || p.unit from public.products p where p.id = pg_temp.prod('c1')), 'ITEM-' || left(tests.rid('c1')::text, 8) || '|Kanchi silk, red|piece', 'B6 an automatic product: ITEM- and the first 8 hex of the item id, its name, piece');
select is((select kind || '|' || tenant_id::text from public.price_item_links where item_id = tests.rid('c1')), 'catalogue|' || tests.tid('a')::text, 'B7 one link, of this shop');
select is(pg_temp.versions(), 2, 'B8 one new version');
select is(pg_temp.row('c1'), '1250000/1/500/false', 'B9 the item''s row: the typed price, min_qty, gst_bps, tax_included false');
select is((select version_no || '|' || effective_from::text || '|' || item_count from public.price_list_versions where id = pg_temp.latest()), '2|' || app.quote_today()::text || '|7', 'B10 version 2, effective today in India, 7 rows');
select is((select content_sha256 from public.price_list_versions where id = pg_temp.latest()), app.quote_content_hash(app.quote_price_version_normalised(tests.tid('a'), pg_temp.latest())), 'B11 its hash is computed as every version''s');
select is((select jsonb_agg(x) from jsonb_array_elements(app.quote_price_version_normalised(tests.tid('a'), pg_temp.latest())) x where (x ->> 'product_id')::uuid <> pg_temp.prod('c1')), (select norm from v1),
          'B12 the other six rows are copied from version 1 exactly (breaks included)');
select is((select string_agg(distinct name, ',') from public.price_list_items where version_id = pg_temp.latest() and product_id <> pg_temp.prod('c1')) is not null
          and (select count(*) from public.price_list_breaks b join public.price_list_items i on i.id = b.item_id where i.version_id = pg_temp.latest()) = (select count(*) from public.price_list_breaks b join public.price_list_items i on i.id = b.item_id where i.version_id = (select id from v1)),
          true, 'B13 and so are their quantity breaks');
select is((select count(*)::int from public.price_lists where tenant_id = tests.tid('a')), 1, 'B14 the shop''s one price list is used (no second list)');

-- ===== C. one version per call =====
select is(pg_temp.j(pg_temp.fields('[' || pg_temp.e('e1') || ', "gst_bps": 1800, "gst_included": true, "min_qty": 2}, ' || pg_temp.e('e2') || ', "gst_bps": 0, "gst_included": false, "min_qty": 1}]'), 'quotes_updated'), 'true', 'C1 two entries in one save');
select is(pg_temp.versions(), 3, 'C2 one version for the whole call');
select is(pg_temp.row('e1') || ' ' || pg_temp.row('e2') || ' ' || pg_temp.row('c1'), '50000/2/1800/true 150000/1/0/false 1250000/1/500/false', 'C3 both entries in it (the course''s fee), the item copied');
select is((select array_agg(p.sku order by p.sku) from public.products p where p.id in (pg_temp.prod('e1'), pg_temp.prod('e2'))), (select array_agg(x order by x) from unnest(array['ITEM-' || left(tests.rid('e1')::text, 8), 'ITEM-' || left(tests.rid('e2')::text, 8)]) x), 'C4 each entry got its product');
create temp table r2 as select pg_temp.prices('[' || pg_temp.c('c1') || ', "price_paise": 1300000}, ' || pg_temp.e('e1') || ', "price_paise": 60000}]') as r;
select is(pg_temp.j((select r from r2), 'quotes_updated') || '|' || pg_temp.versions(), 'true|4', 'C5 a price save of two items: quotes_updated, one version');
select is(pg_temp.row('c1') || ' ' || pg_temp.row('e1'), '1300000/1/500/false 60000/2/1800/true', 'C6 the new prices are in it');
select is(pg_temp.j((select r from r2), 'quotes_missing'), '[]', 'C7 nothing missing');

-- ===== D. leaving, nothing changes =====
select is(pg_temp.j(pg_temp.prices('[' || pg_temp.c('c1') || ', "price_paise": 1300000}]'), 'quotes_updated') || '|' || pg_temp.versions(), 'false|4', 'D1 the same price again: no version');
select is(pg_temp.j(pg_temp.fields('[' || pg_temp.c('c1') || ', "gst_bps": 500}]'), 'quotes_updated') || '|' || pg_temp.versions(), 'false|4', 'D2 the same GST again: no version');
select is(pg_temp.j(pg_temp.prices('[' || pg_temp.c('c2') || ', "price_paise": 710000}]'), 'quotes_missing'), format('[{"id": "%s", "kind": "catalogue", "missing": ["gst", "gst_included", "min_qty"]}]', tests.rid('c2')), 'D3 an item that is not quote-ready: named with what it lacks');
select is(pg_temp.versions() || '|' || coalesce(pg_temp.prod('c2')::text, 'no link'), '4|no link', 'D4 and no version, no link');
create temp table r3 as select pg_temp.fields('[' || pg_temp.c('c1') || ', "min_qty": null}]') as r;
select is(pg_temp.missing((select r from r3), 'c1') || '|' || pg_temp.j((select r from r3), 'quotes_updated'), 'min_qty|true', 'D5 min_qty cleared: missing, and a version is written');
select is(pg_temp.row('c1') || '|' || (select item_count from public.price_list_versions where id = pg_temp.latest()), 'none|8', 'D6 the item left the new version (8 rows, was 9)');
select isnt(pg_temp.prod('c1'), null, 'D7 the link stays');
select is(pg_temp.missing(pg_temp.prices('[' || pg_temp.e('e1') || ', "price_paise": null}]'), 'e1') || '|' || pg_temp.row('e1'), 'price|none', 'D8 a price removed: missing price, the entry leaves');
select is(pg_temp.j(pg_temp.fields('[' || pg_temp.c('c1') || ', "min_qty": 3}]'), 'quotes_updated') || '|' || pg_temp.row('c1'), 'true|1300000/3/500/false', 'D9 back: the same product comes back with min_qty 3');
select is((select count(*)::int from public.price_item_links where item_id = tests.rid('c1')) || '|' || (select count(*)::int from public.products where name = 'Kanchi silk, red'), '1|1', 'D10 still one link and one product');
select is(pg_temp.missing(pg_temp.fields('[' || pg_temp.e('e3') || ', "gst_bps": 0, "gst_included": true, "min_qty": 1}]'), 'e3') || '|' || coalesce(pg_temp.prod('e3')::text, 'no link'),
          'price_too_high|no link', 'D11 a price above Rs 10 lakh cannot be in the quote store: price_too_high');
select is(pg_temp.j(pg_temp.prices('[' || pg_temp.e('e1') || ', "price_paise": 99}]'), 'ok') || '|' || pg_temp.versions(), 'false|7', 'D12 a refused save writes no version');

-- ===== E. the item, product and material pages =====
create function pg_temp.save_item(p_item text, p_price bigint) returns text language sql as $$
  select pg_temp.sc('a_owner', format($q$select public.catalogue_item_save(%L, %L, 'Kanchi silk, red', 'kanchi_pattu', array['red'], 'none', null, array[]::text[], '10k_25k', 'in_stock', false, %s, true)::text$q$, tests.rid(p_item), tests.tid('a'), p_price)) $$;
select is(pg_temp.j(pg_temp.save_item('c1', 1350000), 'id'), tests.rid('c1')::text, 'E1 the item page changes the price');
select is(pg_temp.row('c1') || '|' || pg_temp.versions(), '1350000/3/500/false|8', 'E2 and the quote store follows with one version');
select is(pg_temp.j(pg_temp.save_item('c1', 1350000), 'id') || '|' || pg_temp.versions(), tests.rid('c1')::text || '|8', 'E3 the same price again: no version');

-- ===== F. a saved quote never changes =====
create function pg_temp.req(p_enq text) returns uuid language sql as $$ select id from public.requirements where enquiry_id = tests.rid(p_enq) and status in ('draft', 'confirmed') $$;
create function pg_temp.field(p_enq text, p_line int, p_key text, p_code text default null, p_int bigint default null, p_basis text default null) returns text language sql as $$
  select pg_temp.sc('a_owner', format('select public.add_requirement_field(%L, %L::smallint, %L, %L, %L::bigint, null::date, null, %L)::text', tests.rid(p_enq), p_line, p_key, p_code, p_int, p_basis)) $$;
create function pg_temp.enq(p_enq text, p_lines text[], p_qty int) returns void language plpgsql as $$
declare n int := 0; x text;
begin
  insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body) values (tests.rid(p_enq), tests.tid('a'), tests.rid('a_lead'), 'email', now() - interval '1 hour', 'Synthetic enquiry ' || p_enq);
  foreach x in array p_lines loop
    n := n + 1;
    perform pg_temp.field(p_enq, n, 'saree_type', 'kanjivaram');
    perform pg_temp.field(p_enq, n, 'quantity', null, p_qty, 'piece');
  end loop;
  perform pg_temp.sc('a_owner', format('select public.confirm_requirement(%L)::text', pg_temp.req(p_enq)));
  n := 0;
  foreach x in array p_lines loop
    n := n + 1;
    perform pg_temp.sc('a_owner', format('select public.pick_requirement_line_product(%L, %L::smallint, %L, %L::integer, ''piece'')::text', pg_temp.req(p_enq), n,
                                         coalesce(pg_temp.prod(x), (select id from public.products where tenant_id = tests.tid('a') and sku = x)), p_qty));
  end loop;
end $$;
create function pg_temp.build(p_enq text) returns jsonb language sql as $$
  select app.quote_build(tests.tid('a'), pg_temp.req(p_enq), app.quote_today(), 'new', app.quote_active_price_version(tests.tid('a'), app.quote_today()), app.quote_active_policy_version(tests.tid('a'), app.quote_today())) $$;
create function pg_temp.honest(p_build jsonb) returns jsonb language sql as $$
  select (p_build -> 'core') || jsonb_build_object('status', 'draft', 'engine_version', '1.1.0', 'canonical_hash', app.quote_request_hash('1.1.0', (p_build -> 'request')::text), 'trace', '[]'::jsonb,
           'flags', jsonb_build_object('needs_owner_approval', jsonb_array_length(p_build -> 'flags') > 0,
                                       'reasons', (select coalesce(jsonb_agg(jsonb_build_object('code', c)), '[]'::jsonb) from jsonb_array_elements_text(p_build -> 'flags') c))) $$;
create function pg_temp.quote(p_id uuid, p_enq text) returns text language plpgsql as $$
declare b jsonb;
begin
  begin
    b := pg_temp.build(p_enq);
  exception when others then
    return 'ERR:' || sqlstate;
  end;
  return pg_temp.sc('a_sales', format('select public.create_quote_draft(%L, %L, ''new'', ''TS'', ''1.1.0'', %L, %L)::text', p_id, pg_temp.req(p_enq), (b -> 'request')::text, pg_temp.honest(b)::text));
end $$;
create temp table q as select gen_random_uuid() as q1, gen_random_uuid() as q2, gen_random_uuid() as q3, gen_random_uuid() as q4, gen_random_uuid() as q5;
select pg_temp.enq('f1', array['c1'], 4);
select is(pg_temp.j(pg_temp.quote((select q1 from q), 'f1'), 'replayed'), 'false', 'F1 a quote on the item''s row (version N)');
create temp table snap as
  select (select to_jsonb(z) - 'status' from public.quotes z where z.id = (select q1 from q)) as quote,
         (select jsonb_agg(to_jsonb(l) order by l.line_no) from public.quote_lines l where l.quote_id = (select q1 from q)) as lines,
         pg_temp.latest() as n;
select is((select price_list_version_id from public.quotes where id = (select q1 from q)), (select n from snap), 'F2 it points at the newest version');
select is((select unit_price_applied_paise || '|' || tax_paise || '|' || net_paise || '|' || gross_paise from public.quote_lines where quote_id = (select q1 from q)), '1350000|270000|5400000|5670000', 'F3 4 x 13,500.00, GST 5% on top');
select is(pg_temp.j(pg_temp.prices('[' || pg_temp.c('c1') || ', "price_paise": 1400000}]'), 'quotes_updated'), 'true', 'F4 the price changes: version N+1');
select is((select to_jsonb(z) - 'status' from public.quotes z where z.id = (select q1 from q)), (select quote from snap), 'F5 the quote row is the same to the paisa');
select is((select jsonb_agg(to_jsonb(l) order by l.line_no) from public.quote_lines l where l.quote_id = (select q1 from q)), (select lines from snap), 'F6 its lines are the same to the paisa');
select is((select price_list_version_id from public.quotes where id = (select q1 from q)), (select n from snap), 'F7 and it still points at version N');
select pg_temp.enq('f2', array['c1'], 4);
select is(pg_temp.j(pg_temp.quote((select q2 from q), 'f2'), 'replayed'), 'false', 'F8 a new quote');
select is((select (price_list_version_id = pg_temp.latest())::text || '|' || (select version_no from public.price_list_versions v where v.id = z.price_list_version_id) - (select version_no from public.price_list_versions v where v.id = (select n from snap))
             from public.quotes z where z.id = (select q2 from q)), 'true|1', 'F9 uses version N+1');
select is((select unit_price_applied_paise from public.quote_lines where quote_id = (select q2 from q)), 1400000::bigint, 'F10 at the new price');

-- ===== G. prices that include GST =====
select is(pg_temp.j(pg_temp.fields('[' || pg_temp.c('c1') || ', "gst_included": true}]'), 'quotes_updated') || '|' || pg_temp.row('c1'), 'true|1400000/3/500/true', 'G1 GST included: the row says tax_included true');
select is((select content_sha256 from public.price_list_versions where id = pg_temp.latest()), app.quote_content_hash(app.quote_price_version_normalised(tests.tid('a'), pg_temp.latest())), 'G2 the stored hash is the hash of the rows (tax_included in it)');
select isnt((select content_sha256 from public.price_list_versions where id = pg_temp.latest()), (select content_sha256 from public.price_list_versions where tenant_id = tests.tid('a') and version_no = (select version_no - 1 from public.price_list_versions where id = pg_temp.latest())),
            'G3 and it differs from the version before, whose only change is tax_included');
select pg_temp.enq('g1', array['c1'], 4);
select is(pg_temp.build('g1') -> 'request' -> 'policy' ->> 'tax_mode', 'inclusive', 'G4 every line includes GST: the request says tax_mode inclusive');
select is(pg_temp.j(pg_temp.quote((select q3 from q), 'g1'), 'replayed'), 'false', 'G5 the inclusive quote is stored');
-- 4 x 14,000.00 = 56,000.00 includes 5% GST: net = round(5600000 x 10000 / 10500) = 5333333, GST = 266667
select is((select line_subtotal_paise || '|' || net_paise || '|' || tax_paise || '|' || gross_paise from public.quote_lines where quote_id = (select q3 from q)), '5600000|5333333|266667|5600000', 'G6 the GST is inside the price, never on top');
select is((select merchandise_net_paise || '|' || item_tax_paise || '|' || total_paise from public.quotes where id = (select q3 from q)), '5333333|266667|5600000', 'G7 the total is the typed price times the quantity');
select is((select (pg_temp.build('g1') -> 'core' -> 'lines' -> 0) = jsonb_build_object('sku', 'ITEM-' || left(tests.rid('c1')::text, 8), 'name', 'Kanchi silk, red', 'quantity', 4, 'unit_price_applied', 1400000,
            'price_break_applied', null, 'line_subtotal', 5600000, 'discount', 0, 'net', 5333333, 'tax', 266667, 'gross', 5600000)), true, 'G8 the line is the engine''s tax.inclusive line');
select pg_temp.enq('g2', array['c1', 'SYN-BN-RED-01'], 4);
select is(pg_temp.quote((select q4 from q), 'g2'), 'ERR:SM219', 'G9 one quote cannot mix prices with and without GST (SM219)');
select is((select count(*)::int from public.quotes where id = (select q4 from q)), 0, 'G10 nothing stored');
select pg_temp.enq('g3', array['SYN-BN-RED-01'], 4);
select is(pg_temp.build('g3') -> 'request' -> 'policy' ->> 'tax_mode', 'exclusive', 'G11 a quote of rows without GST stays exclusive');
select is(pg_temp.j(pg_temp.quote((select q5 from q), 'g3'), 'replayed'), 'false', 'G12 an exclusive quote is stored');
select is((select (net_paise = line_subtotal_paise and gross_paise = net_paise + tax_paise)::text from public.quote_lines where quote_id = (select q5 from q)), 'true', 'G12b its lines as before: net = subtotal, GST on top');
select is((select count(*)::int from pg_constraint where conrelid = 'public.quote_lines'::regclass and conname = 'quote_lines_check'), 1, 'G13 the line CHECK is there');
select is(pg_temp.sc('a_owner', format($q$select public.approve_quote(%L, %L)::text$q$, (select q3 from q), (select canonical_hash from public.quotes where id = (select q3 from q))))::jsonb ->> 'status', 'approved', 'G14 the inclusive quote can be approved (the database rebuilds it the same)');

-- ===== K. one GST rule, the shop's GST question, two saves, the shop's own price list, undo =====
select is(app.gst_kind(0, null) || ',' || app.gst_kind(0, true) || ',' || app.gst_kind(500, true) || ',' || app.gst_kind(null, true) || ',' || app.gst_kind(1800, false) || ','
          || app.gst_kind(null, null) || ',' || app.gst_kind(500, null) || ',' || app.gst_kind(null, false), 'none,none,included,included,extra,not_answered,unclear,unclear', 'K1 the one GST rule: rate 0 is no GST whatever gst_included says');
select is((select count(*)::int from pg_proc where oid in ('app.quote_prices_follow(uuid,jsonb,uuid)'::regprocedure, 'public.prices_gst_summary(uuid)'::regprocedure, 'app.price_reply_sources(uuid)'::regprocedure)
             and prosrc like '%app.gst_kind(%'), 3, 'K2 quote readiness, the GST summary and the price replies all use it');
insert into public.sell_entries (id, tenant_id, style, name, data, created_by) values (tests.rid('e4'), tests.tid('a'), 'services', 'Fall stitching', '{"price_paise": 20000}', tests.uid('a_owner'));
create temp table r4 as select pg_temp.fields('[' || pg_temp.e('e4') || ', "gst_bps": 0, "min_qty": 1}]') as r;
select is(pg_temp.j((select r from r4), 'quotes_updated') || '|' || pg_temp.missing((select r from r4), 'e4') || '|' || pg_temp.row('e4'), 'true||20000/1/0/false', 'K3 rate 0 without gst_included is answered: in the store at 0%, GST not included');
select is(pg_temp.j(pg_temp.fields('[' || pg_temp.e('e4') || ', "min_qty": 1}]'), 'quotes_reason'), 'unchanged', 'K4 nothing to change: quotes_reason unchanged (never silent)');
select is(pg_temp.j(pg_temp.prices('[' || pg_temp.c('c2') || ', "price_paise": 720000}]'), 'quotes_reason'), 'none_ready', 'K5 no item of the call is in the store: none_ready');
select is(pg_temp.j(pg_temp.prices('[' || pg_temp.e('e3') || ', "price_paise": 260000000}]'), 'quotes_missing'), format('[{"id": "%s", "kind": "entry", "missing": ["price_too_high"]}]', tests.rid('e3')), 'K6 above Rs 10,00,000: named price_too_high, never dropped');
-- the shop's one GST question: one version for the whole answer
create function pg_temp.shop(p_preview boolean, p_inc text, p_bps text, p_replace text) returns text language sql as $$
  select pg_temp.sc('a_owner', format($q$select public.prices_gst_shop(p_tenant_id => %L, p_preview => %L, p_gst_included => %s, p_gst_bps => %s, p_replace_answered => %s)::text$q$, tests.tid('a'), p_preview, p_inc, p_bps, p_replace)) $$;
create temp table vk as select pg_temp.versions() as n;
select is(coalesce(pg_temp.j(pg_temp.shop(true, 'true', '1800', 'true'), 'quotes_updated'), 'none') || '|' || pg_temp.versions(), 'none|' || (select n from vk), 'K7 the preview writes nothing and says nothing about quotes');
create temp table r5 as select pg_temp.shop(false, 'true', '1800', 'true') as r;
select is(pg_temp.j((select r from r5), 'quotes_updated') || '|' || (pg_temp.versions() - (select n from vk)), 'true|1', 'K8 the answer for every price: ONE new version');
select is(pg_temp.row('c1') || ' ' || pg_temp.row('e2') || ' ' || pg_temp.row('e4'), '1400000/3/1800/true 150000/1/1800/true 20000/1/1800/true', 'K9 every changed quote-ready row follows (GST 18% included)');
select is((select string_agg(x ->> 'id', ',' order by x ->> 'id') from jsonb_array_elements(((select r from r5)::jsonb) -> 'quotes_missing') x),
          (select string_agg(i::text, ',' order by i::text) from unnest(array[tests.rid('c2'), tests.rid('e3')]) i), 'K10 and names the changed rows that are not quote-ready (e1 already said 18% included: not changed, not named)');
-- two saves one after the other (the version lock serialises saves at the same moment): N+1 and N+2, nothing lost
create temp table vn as select (select version_no from public.price_list_versions where id = pg_temp.latest()) as n;
select is(pg_temp.j(pg_temp.prices('[' || pg_temp.c('c1') || ', "price_paise": 1450000}]'), 'quotes_updated') || '|' || pg_temp.j(pg_temp.fields('[' || pg_temp.e('e2') || ', "min_qty": 2}]'), 'quotes_updated'), 'true|true', 'K11 two saves');
select is((select version_no - (select n from vn) from public.price_list_versions where id = pg_temp.latest()), 2, 'K12 versions N+1 and N+2');
select is(pg_temp.row('c1') || ' ' || pg_temp.row('e2'), '1450000/3/1800/true 150000/2/1800/true', 'K13 the second version keeps the first one''s change');
select is((select pg_get_functiondef('app.quote_prices_follow(uuid,jsonb,uuid)'::regprocedure) like '%pg_advisory_xact_lock(hashtextextended(''quote_ref:price:''%'), true, 'K14 one writer of versions at a time (the lock of the price-list import)');
-- the shop's own price list stays, and a linked item never merges with a product of the same name
select is((select count(*)::int from public.price_list_items where version_id = pg_temp.latest() and sku like 'SYN-%'), 6, 'K15 the shop''s own six rows are in the newest version');
insert into public.catalogue_items (id, tenant_id, name, fabric, colours, price_band, price_paise, active, created_by)
values (tests.rid('same'), tests.tid('a'), 'SYNTHETIC Kanjivaram silk saree, red', 'kanchi_pattu', array['red'], '5k_10k', 450000, false, tests.uid('a_owner'));
select is(pg_temp.j(pg_temp.fields('[' || pg_temp.c('same') || ', "gst_bps": 500, "gst_included": false, "min_qty": 1}]'), 'quotes_updated'), 'true', 'K16 an item with the name of a product of the price list');
select is((select count(*)::int || '|' || count(distinct sku) || '|' || count(distinct product_id) from public.price_list_items where version_id = pg_temp.latest() and name = 'SYNTHETIC Kanjivaram silk saree, red'), '2|2|2',
          'K17 two separate rows, two SKUs, two products: nothing merged by name');
select is((select count(*)::int from public.price_list_items where version_id = pg_temp.latest()) - (select count(distinct sku)::int from public.price_list_items where version_id = pg_temp.latest()), 0, 'K18 no SKU twice in a version');
-- the 30-day price undo follows
create temp table vu as select pg_temp.versions() as n;
select is(pg_temp.sc('a_owner', format('select (public.catalogue_price_undo(%L, %L) ->> ''price_paise'')', tests.tid('a'), tests.rid('c1'))), '1400000', 'K19 the price undo');
select is(pg_temp.row('c1') || '|' || (pg_temp.versions() - (select n from vu)), '1400000/3/1800/true|1', 'K20 follows into one new version');

-- ===== H. another shop, who may =====
select is(pg_temp.j(pg_temp.fields(format('[{"kind": "catalogue", "id": "%s", "gst_bps": 500, "gst_included": false, "min_qty": 1}]', tests.rid('cb')), 'b_owner', 'b'), 'quotes_updated'), 'true', 'H1 shop B makes its own item quote-ready');
select is((select count(*)::int from public.price_list_items i join public.products p on p.id = i.product_id where i.tenant_id = tests.tid('b') and p.tenant_id = tests.tid('b')) || '|' || (select name from public.price_lists where tenant_id = tests.tid('b')),
          '1|Prices', 'H2 in its own new price list ''Prices'' with one row');
select is(pg_temp.j(pg_temp.fields(format('[{"kind": "catalogue", "id": "%s", "min_qty": null}]', tests.rid('cb')), 'b_owner', 'b'), 'quotes_updated') || '|' || pg_temp.versions('b'), 'true|2', 'H2b its only row leaves: an EMPTY version (the old price does not stay quotable)');
select is(pg_temp.j(pg_temp.fields(format('[{"kind": "catalogue", "id": "%s", "min_qty": 1}]', tests.rid('cb')), 'b_owner', 'b'), 'quotes_updated') || '|' || pg_temp.versions('b'), 'true|3', 'H2c back: a version with it again');
select is((select count(*)::int from public.price_item_links where tenant_id = tests.tid('a') and item_id = tests.rid('cb')), 0, 'H3 shop A has no link to it');
select is(pg_temp.j(pg_temp.prices(format('[{"kind": "catalogue", "id": "%s", "price_paise": 100000}]', tests.rid('cb'))), 'ok') || '|' || pg_temp.versions('b'), 'false|3', 'H4 shop A cannot change it: refused, no version in B');
select is(pg_temp.fields('[' || pg_temp.c('c1') || ', "min_qty": 5}]', 'b_owner', 'a'), 'ERR:42501', 'H5 another shop''s Owner: denied');
select is(pg_temp.fields('[' || pg_temp.c('c1') || ', "min_qty": 5}]', 'a_admin'), 'ERR:42501', 'H6 an Admin: denied (the Owner''s, as every price)');
select is(pg_temp.prices('[' || pg_temp.c('c1') || ', "price_paise": 1500000}]', 'a_sales'), 'ERR:42501', 'H7 Sales: denied');
select is(tests.scalar_as(tests.uid('a_viewer'), format('select count(*)::text from public.price_item_links where tenant_id = %L', tests.tid('a'))) || '|'
          || tests.scalar_as(tests.uid('a_viewer'), format('select count(*)::text from public.price_item_links where tenant_id = %L', tests.tid('b'))), '5|0', 'H8 a member reads the shop''s links, never another shop''s');
select is(pg_temp.sc('a_owner', format('select app.quote_prices_follow(%L, ''[]'', %L)::text', tests.tid('a'), tests.uid('a_owner'))), 'ERR:42501', 'H9 a client cannot call the follow function');
select is(pg_temp.sc('a_owner', format($q$insert into public.price_item_links (tenant_id, kind, item_id, product_id) values (%L, 'catalogue', %L, %L) returning 'x'$q$, tests.tid('a'), tests.rid('c2'), pg_temp.prod('c1'))), 'ERR:42501', 'H10 nor write a link');
select is(pg_temp.fields('[' || pg_temp.c('c1') || ', "min_qty": 5}]', 'a_owner', 'a', 'aal1'), 'ERR:SM306', 'H11 the Owner with a second factor must use it (unchanged)');

-- ===== J. the shop's GST answers, read (public.prices_gst_summary) =====
create function pg_temp.gst(p_user text, p_tenant text, p_aal text default 'aal1') returns text language sql as $$
  select pg_temp.sc(p_user, format('select public.prices_gst_summary(%L)::text', tests.tid(p_tenant)), p_aal) $$;
create function pg_temp.gk(p text, k text) returns text language sql as $$ select case when p like 'ERR:%' then p else (p::jsonb) ->> k end $$;
select is(pg_temp.gst('b_sales', 'b') || ' ' || pg_temp.gst('b_viewer', 'b') || ' ' || pg_temp.gst('a_owner', 'b'), 'ERR:42501 ERR:42501 ERR:42501', 'J1 Sales, a Viewer and another shop''s Owner may not read it');
select is((select prosecdef and proconfig::text = '{"search_path=\"\""}' and has_function_privilege('authenticated', oid, 'execute') and not has_function_privilege('anon', oid, 'execute')
             from pg_proc where oid = 'public.prices_gst_summary(uuid)'::regprocedure), true, 'J2 definer, empty search_path, signed-in people only');
select is(pg_temp.gk(pg_temp.gst('b_admin', 'b'), 'answer'), '{"kind": "extra", "gst_bps": 500}', 'J3 an Admin reads it without a second factor: every answered price says + 5%');
select is(pg_temp.gk(pg_temp.gst('b_owner', 'b'), 'extra') || '|' || pg_temp.gk(pg_temp.gst('b_owner', 'b'), 'included'), '1|0', 'J4 one price with GST extra');
insert into public.sell_entries (id, tenant_id, style, name, data, created_by, gst_bps, gst_included) values
  (tests.rid('jb1'), tests.tid('b'), 'services', 'Fitting', '{"price_paise": 20000}', tests.uid('b_owner'), 500, false),
  (tests.rid('jb2'), tests.tid('b'), 'services', 'Polish', '{"price_paise": 30000}', tests.uid('b_owner'), null, null),
  (tests.rid('jb3'), tests.tid('b'), 'pricelist', 'Wholesale', '{}', tests.uid('b_owner'), 1800, true);
select is(pg_temp.gk(pg_temp.gst('b_owner', 'b'), 'answer') || '|' || pg_temp.gk(pg_temp.gst('b_owner', 'b'), 'extra'), '{"kind": "extra", "gst_bps": 500}|2',
          'J5 another + 5% price agrees; an unanswered one and a price-list entry do not count against it');
update public.sell_entries set gst_included = true, gst_bps = null where id = tests.rid('jb1');
select is(coalesce(pg_temp.gk(pg_temp.gst('b_owner', 'b'), 'answer'), 'null') || '|' || pg_temp.gk(pg_temp.gst('b_owner', 'b'), 'included'), 'null|1', 'J6 a mixed shop (included and extra): no answer');
update public.catalogue_items set gst_included = true, gst_bps = null where id = tests.rid('cb');
select is(pg_temp.gk(pg_temp.gst('b_owner', 'b'), 'answer'), '{"kind": "included", "gst_bps": null}', 'J7 all included: the answer is included');
update public.sell_entries set gst_included = null, gst_bps = 1200 where id = tests.rid('jb2');
select is(coalesce(pg_temp.gk(pg_temp.gst('b_owner', 'b'), 'answer'), 'null') || '|' || pg_temp.gk(pg_temp.gst('b_owner', 'b'), 'unclear'), 'null|1', 'J8 a rate without "included" is unclear: no answer');
update public.sell_entries set gst_included = null, gst_bps = 0 where id = tests.rid('jb2');
update public.sell_entries set gst_included = false, gst_bps = 0 where id = tests.rid('jb1');
update public.catalogue_items set gst_included = true, gst_bps = 0 where id = tests.rid('cb');
select is(pg_temp.gk(pg_temp.gst('b_owner', 'b'), 'answer') || '|' || pg_temp.gk(pg_temp.gst('b_owner', 'b'), 'none'), '{"kind": "none", "gst_bps": 0}|3', 'J9 rate 0 everywhere: we do not charge GST');
select is((select count(*)::int from public.sell_entries where tenant_id = tests.tid('b') and gst_bps = 0) || '|' || (select count(*)::int from public.price_list_versions where tenant_id = tests.tid('b')), '2|3', 'J10 reading wrote nothing');

-- ===== I. the product and material pages (shop B: a furniture shop, then a building-materials shop) =====
create function pg_temp.type(p_tenant text, p_code text, p_version integer default null) returns void language sql as $$
  delete from packs.workspace_pack where tenant_id = tests.tid(p_tenant);
  insert into packs.workspace_pack (tenant_id, pack_code, pack_version, source) select tests.tid(p_tenant), p_code, coalesce(p_version, max(version)), 'operator' from packs.pack_versions where code = p_code $$;
create function pg_temp.rowb(p_item text) returns text language sql as $$
  select coalesce((select i.unit_price_paise || '/' || i.minimum_order_quantity || '/' || i.tax_bps || '/' || coalesce(i.tax_included::text, '-') from public.price_list_items i
                    where i.version_id = pg_temp.latest('b') and i.product_id = pg_temp.prod(p_item)), 'none') $$;
select pg_temp.type('b', 'furniture');
insert into public.catalogue_items (id, tenant_id, name, item_kind, price_paise, active, created_by, gst_bps, gst_included, min_qty)
values (tests.rid('flat'), tests.tid('b'), 'Teak sofa', 'product', 80000000, false, tests.uid('b_owner'), 1800, true, 1);
create function pg_temp.save_flat(p_id text, p_price bigint) returns text language sql as $$
  select pg_temp.sc('b_owner', format($q$select public.catalogue_product_save(%L, %L, 'Teak sofa', null, null, null, 'in_stock', false, %s, true)::text$q$, tests.rid(p_id), tests.tid('b'), p_price)) $$;
select is(pg_temp.j(pg_temp.save_flat('flat', 90000000), 'created'), 'false', 'I1 the product page changes a price');
select is((select price_paise from public.catalogue_items where id = tests.rid('flat')), 90000000::bigint, 'I2 through the one price write');
select is(coalesce(pg_temp.prod('flat')::text, 'no link') || '|' || pg_temp.versions('b'), 'no link|3', 'I3 a business type without quotes (furniture): no product, no version');
select is(pg_temp.j(pg_temp.fields('[' || pg_temp.c('flat') || ', "min_qty": 2}]', 'b_owner', 'b'), 'quotes_reason'), 'quotes_off', 'I3b the save succeeds and says why the quotes did not follow: quotes_off');
select is((select count(*)::int from public.audit_events a where a.entity_id = tests.rid('flat') and a.action = 'catalogue_item.update' and a.old_values ->> 'price_paise' is distinct from a.new_values ->> 'price_paise'), 1, 'I2b the change is audited once (the 30-day undo finds it)');
select is(pg_temp.save_flat('flat', 99), 'ERR:22023', 'I4 an impossible price is still the invalid answer');
select is(pg_temp.j(pg_temp.save_flat('flat2', 500000), 'created'), 'true', 'I5 a new item');
select is((select price_paise from public.catalogue_items where id = tests.rid('flat2')), 500000::bigint, 'I5b keeps its first price in the insert');
select is((select count(*)::int from public.audit_events a where a.entity_id = tests.rid('flat2') and a.action = 'catalogue_item.update'), 0, 'I6 no update for the first price (nothing to undo)');
create function pg_temp.save_mat(p_id text, p_price bigint) returns text language sql as $$
  select pg_temp.sc('b_owner', format($q$select public.catalogue_material_save(%L, %L, 'Cement bag', 'bag', null, 'in_stock', false, %s, true)::text$q$, tests.rid(p_id), tests.tid('b'), p_price)) $$;
select pg_temp.type('b', 'construction_materials');
select is(pg_temp.j(pg_temp.save_mat('m1', 40000), 'created'), 'true', 'I8 a new material');
select is((select price_paise from public.catalogue_items where id = tests.rid('m1')), 40000::bigint, 'I8b keeps its first price in the insert');
select is(pg_temp.j(pg_temp.fields('[' || pg_temp.c('m1') || ', "gst_bps": 2800, "gst_included": false, "min_qty": 10}]', 'b_owner', 'b'), 'quotes_updated'), 'true', 'I9 a material made quote-ready');
select is((select p.unit from public.products p where p.id = pg_temp.prod('m1')) || '|' || (select i.sale_unit::text from public.price_list_items i where i.version_id = pg_temp.latest('b') and i.product_id = pg_temp.prod('m1')), 'bag|bag', 'I10 its unit is the bag');
select is(pg_temp.j(pg_temp.save_mat('m1', 42000), 'created') || '|' || pg_temp.rowb('m1'), 'false|42000/10/2800/false', 'I11 the material page changes the price: the quote store follows');
select is((select count(*)::int from public.audit_events a where a.entity_id = tests.rid('m1') and a.action = 'catalogue_item.update' and a.old_values ->> 'price_paise' is distinct from a.new_values ->> 'price_paise'), 1, 'I12 audited once');


select * from finish();
rollback;
