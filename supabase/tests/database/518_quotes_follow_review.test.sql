-- 998870 review fixes (each check here failed on 5520c95f): F1 the quote store is never a new source for what the assistant tells, F2 every way a price is written or
-- removed follows (or is documented as not touching the quote store), F3 the price-list file import keeps the linked rows with their tax_included, F4 today's price
-- counts today and a later-dated list keeps the newer linked prices, a 0% line never makes a quote mixed, the last quotable price leaves. All data is invented.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select app.operator_seed_quote_reference_data('tenant-a');
select app.operator_register_scheduler('outsider@test.local');

create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.j(p text, k text) returns text language sql as $$ select case when p like 'ERR:%' then p else (p::jsonb) ->> k end $$;
create function pg_temp.fields(p_items text, p_user text default 'a_owner', p_tenant text default 'a') returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.price_quote_fields_set(%L, %L, %L::jsonb)::text$q$, tests.tid(p_tenant), gen_random_uuid(), p_items)) $$;
create function pg_temp.prices(p_items text, p_user text default 'a_owner', p_tenant text default 'a') returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.prices_set(%L, %L, %L::jsonb)::text$q$, tests.tid(p_tenant), gen_random_uuid(), p_items)) $$;
create function pg_temp.versions(p_tenant text default 'a') returns int language sql as $$ select count(*)::int from public.price_list_versions where tenant_id = tests.tid(p_tenant) $$;
create function pg_temp.prod(p_item text) returns uuid language sql as $$ select product_id from public.price_item_links where item_id = tests.rid(p_item) $$;
-- the row of an item in the version in force on a day (today by default): price/moq/tax/included
create function pg_temp.row_on(p_item text, p_on date default null, p_tenant text default 'a') returns text language sql as $$
  select coalesce((select i.unit_price_paise || '/' || i.minimum_order_quantity || '/' || i.tax_bps || '/' || coalesce(i.tax_included::text, '-') from public.price_list_items i
                    where i.version_id = app.quote_active_price_version(tests.tid(p_tenant), coalesce(p_on, app.quote_today())) and i.product_id = pg_temp.prod(p_item)), 'none') $$;
-- what the assistant knows about prices: the phone's exact prices, the price reply sources, and the whole phone fact pack
create function pg_temp.told(p_tenant text) returns jsonb language sql as $$
  select jsonb_build_object('exact', app.phone_exact_prices(tests.tid(p_tenant), 1000), 'replies', app.price_reply_sources(tests.tid(p_tenant)),
                            'pack', tests.scalar_as(tests.uid('outsider'), format('select public.phone_fact_pack(%L)::text', tests.tid(p_tenant)))::jsonb) $$;

-- ===== F1: the assistant's facts before and after the follow step are the same (GST kind x told or not x "from" price x unit) =====
create temp table grid (label text, kind text, bps integer, inc boolean);
insert into grid values ('n', 'none', 0, null), ('i', 'included', 500, true), ('x', 'extra', 500, false), ('u', 'not answered', null, null);
-- sarees (per piece), told and not told
insert into public.catalogue_items (id, tenant_id, name, fabric, colours, price_band, price_paise, active, created_by, assistant_may_tell, gst_bps, gst_included, min_qty)
select tests.rid('s' || g.label || t), tests.tid('a'), 'Grid saree ' || g.label || t, 'soft_silk', array['red'], '5k_10k', 500000 + (row_number() over ()) * 1000, false, tests.uid('a_owner'), t = 'on', g.bps, g.inc, 1
  from grid g, unnest(array['on', 'off']) t;
-- services, an exact price and a "from" price
insert into public.sell_entries (id, tenant_id, style, name, data, created_by, gst_bps, gst_included, min_qty)
select tests.rid('v' || g.label || f), tests.tid('a'), 'services', 'Grid service ' || g.label || f, jsonb_build_object('price_paise', 50000, 'price_from', f = 'from'), tests.uid('a_owner'), g.bps, g.inc, 1
  from grid g, unnest(array['exact', 'from']) f;
create temp table before_a as select pg_temp.told('a') as t;
create temp table follow_a as select app.quote_prices_follow(tests.tid('a'),
  (select jsonb_agg(jsonb_build_object('kind', 'catalogue', 'id', i.id)) from public.catalogue_items i where i.tenant_id = tests.tid('a') and i.name like 'Grid saree%')
  || (select jsonb_agg(jsonb_build_object('kind', 'entry', 'id', e.id)) from public.sell_entries e where e.tenant_id = tests.tid('a') and e.name like 'Grid service%'), tests.uid('a_owner')) as r;
select is((select r ->> 'quotes_updated' from follow_a) || '|' || (select count(*)::int from public.price_item_links where tenant_id = tests.tid('a')), 'true|9',
          'F1.1 the follow step linked the quote-ready sarees (6) and exact services (3) of the grid');
select is(pg_temp.told('a') -> 'exact', (select t -> 'exact' from before_a), 'F1.2 the phone''s exact prices are the same (no linked row twice, a not-told saree stays untold, a "from" service stays out)');
select is(pg_temp.told('a') -> 'replies', (select t -> 'replies' from before_a), 'F1.3 the WhatsApp price reply sources are the same (no gst_unclear from a second row)');
select is(pg_temp.told('a') -> 'pack', (select t -> 'pack' from before_a), 'F1.4 the whole phone fact pack is the same');
-- materials (per bag) in a building-materials shop
delete from packs.workspace_pack where tenant_id = tests.tid('b');
insert into packs.workspace_pack (tenant_id, pack_code, pack_version, source) select tests.tid('b'), 'construction_materials', max(version), 'operator' from packs.pack_versions where code = 'construction_materials';
insert into public.catalogue_items (id, tenant_id, name, item_kind, sell_unit, price_paise, active, created_by, assistant_may_tell, gst_bps, gst_included, min_qty)
select tests.rid('m' || g.label || t), tests.tid('b'), 'Grid cement ' || g.label || t, 'material', 'bag', 40000 + (row_number() over ()) * 100, false, tests.uid('b_owner'), t = 'on', g.bps, g.inc, 1
  from grid g, unnest(array['on', 'off']) t;
create temp table before_b as select pg_temp.told('b') as t;
select is(app.quote_prices_follow(tests.tid('b'), (select jsonb_agg(jsonb_build_object('kind', 'catalogue', 'id', i.id)) from public.catalogue_items i where i.tenant_id = tests.tid('b')), tests.uid('b_owner')) ->> 'quotes_updated',
          'true', 'F1.5 the materials of the grid follow too');
select is(pg_temp.told('b'), (select t from before_b), 'F1.6 and the assistant''s facts of that shop are the same, per bag');

-- ===== F2: every way a price is written or removed =====
-- an entry saved on "What you sell" follows (Blouse stitching 500 -> 900)
insert into public.sell_entries (id, tenant_id, style, name, data, created_by) values (tests.rid('blouse'), tests.tid('a'), 'services', 'Blouse stitching', '{"price_paise": 50000}', tests.uid('a_owner'));
select pg_temp.fields(format('[{"kind": "entry", "id": "%s", "gst_bps": 500, "gst_included": false, "min_qty": 1}]', tests.rid('blouse')));
select is(pg_temp.row_on('blouse'), '50000/1/500/false', 'F2.1 the entry is quotable at 500');
create temp table vb as select pg_temp.versions() as n;
select is(pg_temp.j(pg_temp.sc('a_owner', format($q$select public.sell_entry_put(%L, 'services', %L, 'Blouse stitching', '{"price_paise": 90000}'::jsonb)::text$q$, tests.tid('a'), tests.rid('blouse'))), 'created'), 'false', 'F2.2 the price is changed on What you sell');
select is(pg_temp.row_on('blouse') || '|' || (pg_temp.versions() - (select n from vb)), '90000/1/500/false|1', 'F2.3 new quotes use 900 (one new version)');
select is(pg_temp.j(pg_temp.sc('a_owner', format($q$select public.sell_entry_put(%L, 'services', %L, 'Blouse stitching', '{"price_paise": 90000, "price_from": true}'::jsonb)::text$q$, tests.tid('a'), tests.rid('blouse'))), 'created') || '|' || pg_temp.row_on('blouse'),
          'false|none', 'F2.4 a "from" price is not an exact price: the entry leaves the quote store');
select pg_temp.sc('a_owner', format($q$select public.sell_entry_put(%L, 'services', %L, 'Blouse stitching', '{"price_paise": 90000}'::jsonb)::text$q$, tests.tid('a'), tests.rid('blouse')));
select is(pg_temp.row_on('blouse'), '90000/1/500/false', 'F2.5 exact again: back');
select is(pg_temp.j(pg_temp.sc('a_owner', format('select public.sell_entry_remove(%L, ''services'', %L)::text', tests.tid('a'), tests.rid('blouse'))), 'removed') || '|' || pg_temp.row_on('blouse'), 'true|none', 'F2.6 a removed service is not quotable any more');
-- the ways that do not touch the quote store (documented in the migration header)
create temp table vn as select pg_temp.versions() as n;
select pg_temp.sc('a_owner', format('select public.catalogue_quantity_set(%L, %L, 5)::text', tests.tid('a'), tests.rid('sion')));
select pg_temp.sc('a_owner', format($q$select public.catalogue_item_save(%L, %L, 'Grid saree ion', 'soft_silk', array['red'], 'none', null, array[]::text[], '5k_10k', 'in_stock', false)::text$q$, tests.rid('sion'), tests.tid('a')));
select is(pg_temp.versions(), (select n from vn), 'F2.7 quantity and the item page without a price change write no version');
insert into public.sell_lists (id, tenant_id, name, kind, created_by) values (tests.rid('lst'), tests.tid('a'), 'Synthetic rates', 'other', tests.uid('a_owner'));
insert into public.sell_list_columns (id, tenant_id, list_id, key, label, type, role, billing_period) values (tests.rid('lcol'), tests.tid('a'), tests.rid('lst'), 'price', 'Price', 'rupees', 'price', 'one_time');
insert into public.sell_list_rows (id, tenant_id, list_id, name, cells, created_by) values (tests.rid('lrow'), tests.tid('a'), tests.rid('lst'), 'Synthetic row', '{"price": "10000"}', tests.uid('a_owner'));
select is(pg_temp.j(pg_temp.prices(format('[{"kind": "list_row", "id": "%s", "column": "price", "price_paise": 12000}]', tests.rid('lrow'))), 'quotes_reason') || '|' || (pg_temp.versions() - (select n from vn)),
          'none_ready|0', 'F2.8 a list row is not in the quote store: it says so (none_ready), no version');

-- ===== amount 0: a free class is no quote price, and nothing fails =====
insert into public.sell_entries (id, tenant_id, style, name, data, created_by) values (tests.rid('demo'), tests.tid('a'), 'courses', 'Free demo class', '{"fee_paise": 0}', tests.uid('a_owner'));
create temp table g0 as select pg_temp.fields(format('[{"kind": "entry", "id": "%s", "gst_bps": 0, "min_qty": 1}]', tests.rid('demo'))) as r;
select is(case when (select r from g0) like 'ERR:%' then (select r from g0) else pg_temp.j((select r from g0), 'ok') || '|' || ((select r from g0)::jsonb -> 'quotes_missing' -> 0 ->> 'missing') end, 'true|["price"]', 'G1 a fee of 0: the save succeeds, the class is missing a price for quotes');
insert into public.sell_entries (id, tenant_id, style, name, data, created_by) values (tests.rid('alter'), tests.tid('a'), 'services', 'Alteration', '{"price_paise": 50000}', tests.uid('a_owner'));
select pg_temp.fields(format('[{"kind": "entry", "id": "%s", "gst_bps": 0, "min_qty": 1}]', tests.rid('alter')));
select is(pg_temp.row_on('alter'), '50000/1/0/false', 'G2 a linked service at 500');
select is(pg_temp.j(pg_temp.sc('a_owner', format($q$select public.sell_entry_put(%L, 'services', %L, 'Alteration', '{"price_paise": 0}'::jsonb)::text$q$, tests.tid('a'), tests.rid('alter'))), 'created') || '|' || pg_temp.row_on('alter'),
          'false|none', 'G3 set to 0 on What you sell: the save succeeds and the row leaves the quote store');
insert into public.sell_entries (id, tenant_id, style, name, data, created_by, min_qty) values (tests.rid('free2'), tests.tid('a'), 'courses', 'Free trial lesson', '{"fee_paise": 0}', tests.uid('a_owner'), 1);
select is(pg_temp.j(pg_temp.sc('a_owner', format('select public.prices_gst_shop(p_tenant_id => %L, p_preview => false, p_gst_included => true, p_gst_bps => 1800, p_replace_answered => false)::text', tests.tid('a'))), 'ok'),
          'true', 'G4 the shop-wide GST answer with free entries among its rows succeeds');

-- ===== a 0% line never makes a quote mixed =====
create function pg_temp.req(p_enq text) returns uuid language sql as $$ select id from public.requirements where enquiry_id = tests.rid(p_enq) and status in ('draft', 'confirmed') $$;
create function pg_temp.enq(p_enq text, p_items text[]) returns void language plpgsql as $$
declare n int := 0; x text;
begin
  insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body) values (tests.rid(p_enq), tests.tid('a'), tests.rid('a_lead'), 'email', now() - interval '1 hour', 'Synthetic enquiry ' || p_enq);
  foreach x in array p_items loop
    n := n + 1;
    perform pg_temp.sc('a_owner', format('select public.add_requirement_field(%L, %L::smallint, ''saree_type'', ''kanjivaram'', null::bigint, null::date, null, null)::text', tests.rid(p_enq), n));
    perform pg_temp.sc('a_owner', format('select public.add_requirement_field(%L, %L::smallint, ''quantity'', null, 2::bigint, null::date, null, ''piece'')::text', tests.rid(p_enq), n));
  end loop;
  perform pg_temp.sc('a_owner', format('select public.confirm_requirement(%L)::text', pg_temp.req(p_enq)));
  n := 0;
  foreach x in array p_items loop
    n := n + 1;
    perform pg_temp.sc('a_owner', format('select public.pick_requirement_line_product(%L, %L::smallint, %L, 2, ''piece'')::text', pg_temp.req(p_enq), n, pg_temp.prod(x)));
  end loop;
end $$;
select pg_temp.enq('z1', array['sion', 'snon']);   -- 5% included, and 0% (no GST)
create function pg_temp.mode(p_enq text) returns text language plpgsql as $$
begin
  return app.quote_build(tests.tid('a'), pg_temp.req(p_enq), app.quote_today(), 'new', app.quote_active_price_version(tests.tid('a'), app.quote_today()),
                         app.quote_active_policy_version(tests.tid('a'), app.quote_today())) -> 'request' -> 'policy' ->> 'tax_mode';
exception when others then return 'ERR:' || sqlstate;
end $$;
select is(pg_temp.mode('z1'), 'inclusive', 'Z1 a 5% included line with a 0% line: inclusive, not mixed');
select pg_temp.enq('z2', array['sion', 'sxon']);
select is(pg_temp.mode('z2'), 'ERR:SM219', 'Z2 included and extra at 5%: still mixed');

-- ===== F3: the price-list file import keeps the linked rows with their tax_included =====
create temp table s_before as select pg_temp.row_on('sion') as r;
select is((select r from s_before) like '%/1/500/true', true, 'F3.1 a linked saree with 5% included');
create temp table imp as select app.quote_create_price_version(gen_random_uuid(), tests.tid('a'), app.quote_today(),
  jsonb_build_array(jsonb_build_object('product_id', (select id from public.products where tenant_id = tests.tid('a') and sku = 'SYN-KJ-RED-01'), 'unit_price_paise', 410000, 'minimum_order_quantity', 4, 'tax_bps', 500))) as r;
select is(pg_temp.row_on('sion'), (select r from s_before), 'F3.2 after a file import it is still there, still GST included');
select is((select count(*)::int from public.price_list_items where version_id = ((select r from imp) ->> 'version_id')::uuid and from_item), 12, 'F3.3 every linked row stayed (none fell out silently: the 9 of the grid and the 3 the shop answer made quotable)');
select is((select unit_price_paise from public.price_list_items where version_id = ((select r from imp) ->> 'version_id')::uuid and sku = 'SYN-KJ-RED-01'), 410000::bigint, 'F3.4 the file''s own row is the file''s');
select is((select content_sha256 from public.price_list_versions where id = ((select r from imp) ->> 'version_id')::uuid), app.quote_content_hash(app.quote_price_version_normalised(tests.tid('a'), ((select r from imp) ->> 'version_id')::uuid)),
          'F3.5 its hash is the hash of all its rows');
create temp table imp2 as select app.quote_create_price_version(gen_random_uuid(), tests.tid('a'), app.quote_today(),
  jsonb_build_array(jsonb_build_object('product_id', pg_temp.prod('sion'), 'unit_price_paise', 490000, 'minimum_order_quantity', 2, 'tax_bps', 1200))) as r;
select is(pg_temp.row_on('sion'), (select r from s_before), 'F3.6 one price, one place: a file that names the linked SKU does not replace the item''s own row');
select is(((select r from imp2) -> 'kept_from_items' -> 0) - 'kept_price_paise', jsonb_build_object('name', 'Grid saree ion', 'sku', (select sku from public.products where id = pg_temp.prod('sion')), 'file_price_paise', 490000),
          'F3.7 the answer names it with the file''s price');
select is(((select r from imp2) -> 'kept_from_items' -> 0 ->> 'kept_price_paise') || '/', split_part((select r from s_before), '/', 1) || '/', 'F3.8 and the price that was kept');

-- ===== F4: today's price counts today; a later-dated list keeps the newer linked prices =====
create temp table fut as select app.quote_create_price_version(gen_random_uuid(), tests.tid('a'), app.quote_today() + 10,
  jsonb_build_array(jsonb_build_object('product_id', (select id from public.products where tenant_id = tests.tid('a') and sku = 'SYN-BN-RED-01'), 'unit_price_paise', 330000, 'minimum_order_quantity', 4, 'tax_bps', 500))) as r;
select is(pg_temp.row_on('sxon', app.quote_today() + 10), pg_temp.row_on('sxon'), 'F4.1 the later list kept the linked rows when it was imported');
select is(pg_temp.j(pg_temp.prices(format('[{"kind": "catalogue", "id": "%s", "price_paise": 515000}]', tests.rid('sxon'))), 'quotes_updated'), 'true', 'F4.2 a price saved today');
select is(pg_temp.row_on('sxon'), '515000/1/500/false', 'F4.3 counts TODAY');
select is(pg_temp.row_on('sxon', app.quote_today() + 10), '515000/1/500/false', 'F4.4 and the later list starts on its date with the newer price');
select is((select unit_price_paise from public.price_list_items where version_id = app.quote_active_price_version(tests.tid('a'), app.quote_today() + 10) and sku = 'SYN-BN-RED-01'), 330000::bigint,
          'F4.5 with its own rows');
select is((select effective_from from public.price_list_versions where id = app.quote_active_price_version(tests.tid('a'), app.quote_today())), app.quote_today(), 'F4.6 the version in force today is effective today');

-- ===== the last quotable price leaves =====
create temp table lr as select pg_temp.fields((select jsonb_agg(jsonb_build_object('kind', 'catalogue', 'id', p.item_id, 'min_qty', null))::text from public.price_item_links p where p.tenant_id = tests.tid('b')), 'b_owner', 'b') as r;
select is(pg_temp.j((select r from lr), 'quotes_updated'), 'true', 'L1 every quotable price of the shop is taken out: a version is written');
select is((select item_count from public.price_list_versions where id = app.quote_active_price_version(tests.tid('b'), app.quote_today())), 0, 'L2 it is empty: the old prices are not quotable any more');

select * from finish();
rollback;
