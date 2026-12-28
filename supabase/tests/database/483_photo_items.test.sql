-- Migration 20261231998833: items with photos for every business. A furniture shop keeps its items in the one catalogue, and NOTHING changes for a saree shop: the same rows, the same answers, the same refusals.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('outsider@test.local');
create function pg_temp.scheduler(p_fn text, p_tenant text) returns jsonb language sql as $$ select tests.scalar_as(tests.uid('outsider'), format('select public.%I(%L)::text', p_fn, tests.tid(p_tenant)))::jsonb $$;
create function pg_temp.type(p_tenant text, p_code text, p_version integer default null) returns void language sql as $$
  delete from packs.workspace_pack where tenant_id = tests.tid(p_tenant);
  insert into packs.workspace_pack (tenant_id, pack_code, pack_version, source) select tests.tid(p_tenant), p_code, coalesce(p_version, max(version)), 'operator' from packs.pack_versions where code = p_code $$;
create function pg_temp.save(p_user text, p_tenant text, p_item text, p_name text, p_about text default null, p_colours text default null, p_band text default null, p_active boolean default false, p_more text default '') returns text language sql as $$
  select tests.sqlstate_as(tests.uid(p_user), format('select public.catalogue_product_save(%L, %L, %L, %L, %L, %L, ''in_stock'', %L%s)', tests.rid(p_item), tests.tid(p_tenant), p_name, p_about, p_colours, p_band, p_active, p_more)) $$;
create function pg_temp.saree(p_user text, p_tenant text, p_item text, p_active boolean default false, p_more text default '') returns text language sql as $$
  select tests.sqlstate_as(tests.uid(p_user), format('select public.catalogue_item_save(%L, %L, ''Maroon Kanchi pattu'', ''kanchi_pattu'', ''{maroon}'', ''rich'', ''Temple border'', ''{wedding}'', ''10k_25k'', ''in_stock'', %L%s)', tests.rid(p_item), tests.tid(p_tenant), p_active, p_more)) $$;
create function pg_temp.photo(p_tenant text, p_item text) returns void language sql as $$
  insert into public.catalogue_photos (id, tenant_id, item_id, position, bucket, path, thumb_path, width, height, bytes, thumb_bytes, created_by)
  select x.i, tests.tid(p_tenant), tests.rid(p_item), 1, app.catalogue_bucket(tests.tid(p_tenant)), tests.rid(p_item) || '/' || x.i || '.jpg', tests.rid(p_item) || '/' || x.i || '_t.jpg', 100, 100, 100, 100, tests.uid(p_tenant || '_owner') from (select gen_random_uuid() as i) x $$;

-- A. the business types
select pg_temp.type('a', 'textiles'), pg_temp.type('b', 'furniture');
select is(app.module_enabled(tests.tid('b'), 'catalogue') and app.module_enabled(tests.tid('b'), 'photo_items'), true, 'A1 a furniture shop has the catalogue with items of its own');
select is(app.module_enabled(tests.tid('a'), 'photo_items'), false, 'A2 a saree shop does not get it');
select is((select max(version) from packs.pack_versions where code = 'textiles'), 2, 'A3 and its business type has no new version');
select is((select count(*) from packs.pack_modules where module = 'photo_items'), 20::bigint, 'A4 twenty business types have it, each in one version');
select is((select count(*) from packs.pack_modules p where p.module = 'photo_items' and (exists (select 1 from packs.pack_modules o where o.code = p.code and o.version = p.version and o.module = 'materials')
             or not exists (select 1 from packs.pack_modules o where o.code = p.code and o.version = p.version and o.module = 'catalogue'))), 0::bigint, 'A5 always beside the catalogue, never beside the building materials');
select is((select count(*) from packs.pack_modules p where p.module = 'photo_items' and (app.pack_is_deep(p.code, p.version) or not exists (select 1 from packs.pack_modules o where o.code = p.code and o.version = p.version - 1)
             or exists (select 1 from packs.pack_modules o where o.code = p.code and o.version = p.version - 1 and not exists (select 1 from packs.pack_modules n where n.code = p.code and n.version = p.version and n.module = o.module)))), 0::bigint,
          'A6 none of them became a type that cannot be left, and none lost a module it had');
select is(app.pack_is_deep('textiles', 2)::text || app.pack_is_deep('construction_materials', 2)::text || app.pack_is_deep('education', 3)::text || app.pack_is_deep('clinic', 2)::text, 'truetruetruefalse', 'A7 the others are as deep as they were');

-- B. a furniture shop saves an item
select is(pg_temp.save('b_owner', 'b', 'sofa', 'Teak sofa, 3 seats', 'Solid teak. Delivery in 10 days.'), 'ok', 'B1 a name and a description are enough: no colour, no range, no price, no photo');
select is((select concat_ws('|', item_kind, name, description, coalesce(colours::text, 'none'), coalesce(price_band, 'none'), active, assistant_may_tell, coalesce(fabric, 'none'), zari) from public.catalogue_items where id = tests.rid('sofa')),
  'product|Teak sofa, 3 seats|Solid teak. Delivery in 10 days.|none|none|f|t|none|none', 'B2 and that is what is kept');
select is(pg_temp.save('b_owner', 'b', 'sofa', 'Teak sofa, 3 seats', 'Solid teak.', '{}', 'above_50k', false, ', p_price_paise => 6500000, p_change_price => true'), 'ok', 'B3 changed: an exact price; an empty list of colours is none');
select is((select price_paise || coalesce(colours::text, ' none') || price_band from public.catalogue_items where id = tests.rid('sofa')), '6500000 noneabove_50k', 'B4 kept');
select is(pg_temp.save('b_admin', 'b', 'sofa', 'Teak sofa, 3 seats', 'Solid teak.', '{brown}', 'above_50k'), 'ok', 'B5 an Admin changes it');
select is((select price_paise::text || colours::text from public.catalogue_items where id = tests.rid('sofa')), '6500000{brown}', 'B6 and the exact price stays');
select is(pg_temp.save('b_admin', 'b', 'sofa', 'Teak sofa', null, null, null, false, ', p_price_paise => 1, p_change_price => true'), '42501', 'B7 the exact price is the Owner''s');
select is(pg_temp.save('b_owner', 'b', 'sofa', 'Teak sofa, 3 seats', 'Solid teak.', '{brown}', 'above_50k', true), 'SM521', 'B8 it is shown only with a photo');
select is(pg_temp.save('b_owner', 'b', 'new', 'New', null, null, null, true), 'SM521', 'B9 a new one too');
select is((select count(*) from public.catalogue_items where id = tests.rid('new')), 0::bigint, 'B10 and then nothing is kept');
select pg_temp.photo('b', 'sofa');
select is(pg_temp.save('b_owner', 'b', 'sofa', 'Teak sofa, 3 seats', 'Solid teak.', '{brown}', 'above_50k', true), 'ok', 'B11 with a photo it is shown');
select is(pg_temp.save('b_owner', 'b', 'villa', 'Villa', null, null, null, false, ', p_price_paise => 2500000000, p_change_price => true'), 'ok', 'B12 a price of Rs 2.5 crore');
select is(pg_temp.save('b_owner', 'b', 'villa', 'Villa', null, null, null, false, ', p_price_paise => 100000000001, p_change_price => true') || pg_temp.save('b_owner', 'b', 'villa', 'Villa', null, null, null, false, ', p_price_paise => 99, p_change_price => true'), '2202322023', 'B13 not over Rs 100 crore and not under Rs 1');
select is(pg_temp.save('b_owner', 'b', 'x', ' ') || pg_temp.save('b_owner', 'b', 'x', repeat('x', 121)) || pg_temp.save('b_owner', 'b', 'x', 'X', repeat('x', 501)) || pg_temp.save('b_owner', 'b', 'x', 'X', null, '{pinkish}') || pg_temp.save('b_owner', 'b', 'x', 'X', null, null, 'cheap'),
  repeat('22023', 5), 'B14 no name, too long a name or description, an unknown colour or range');
select is(pg_temp.save('b_sales', 'b', 'sofa', 'X') || pg_temp.save('b_viewer', 'b', 'sofa', 'X') || pg_temp.save('a_owner', 'b', 'sofa', 'X') || tests.sqlstate_as(null, format('select public.catalogue_product_save(%L, %L, ''X'', null, null, null, ''in_stock'', false)', tests.rid('sofa'), tests.tid('b'))),
  repeat('42501', 4), 'B15 not Sales, not a viewer, not another shop''s owner, not a stranger');
select is(pg_temp.saree('b_owner', 'b', 'x'), 'SM701', 'B16 a saree is refused there, as it always was');

-- C. a saree shop, and items of the other kinds
select is(pg_temp.save('a_owner', 'a', 'x', 'Chair'), 'SM701', 'C1 no product in a saree shop');
select is(pg_temp.saree('a_owner', 'a', 'saree', false, ', p_price_paise => 1850000, p_change_price => true'), 'ok', 'C2 a saree is saved as before');
select is(pg_temp.save('a_owner', 'a', 'saree', 'X'), '23505', 'C3 the product form never touches a saree');
select is(pg_temp.save('b_owner', 'b', 'saree', 'X'), '23505', 'C4 nor an item of another shop');
select is(pg_temp.saree('a_owner', 'a', 'saree', false, ', p_price_paise => 100000001, p_change_price => true'), '22023', 'C5 a saree''s price limit is what it was');
select throws_ok(format('update public.catalogue_items set description = ''x'' where id = %L', tests.rid('saree')), '23514', null, 'C6 a saree has no description');
select throws_ok(format('update public.catalogue_items set fabric = ''other'' where id = %L', tests.rid('sofa')), '23514', null, 'C7 a product has no fabric');
select throws_ok(format('update public.catalogue_items set item_kind = ''saree'' where id = %L', tests.rid('sofa')), '42501', null, 'C8 the kind never changes');
select pg_temp.type('b', 'clinic');
select is(pg_temp.save('b_owner', 'b', 'y', 'X') || pg_temp.saree('b_owner', 'b', 'y'), 'SM701SM701', 'C9 a clinic has neither');
select pg_temp.type('b', 'furniture', 1);
select is(pg_temp.save('b_owner', 'b', 'y', 'X'), 'SM701', 'C10 a furniture shop on the old version has none until it is moved');
select pg_temp.type('b', 'furniture');

-- D. what is read
select pg_temp.photo('a', 'saree');
select is(pg_temp.saree('a_owner', 'a', 'saree', true), 'ok', 'D0 the saree is shown');
select is(pg_temp.scheduler('phone_fact_pack', 'a') -> 'catalogue', '[{"name": "Maroon Kanchi pattu", "stock": "in_stock", "fabric": "kanchi_pattu", "colours": ["maroon"], "occasions": ["wedding"]}]'::jsonb, 'D1 a call reads a saree with the same five words as before');
select is(pg_temp.scheduler('scheduler_send_on_request_items', 'a') -> 0 #- '{photos}' #- '{item_id}', '{"name": "Maroon Kanchi pattu", "fabric": "kanchi_pattu", "colours": ["maroon"], "occasions": ["wedding"]}'::jsonb, 'D2 and so does the sending of photos');
select is((select e from jsonb_array_elements(pg_temp.scheduler('phone_fact_pack', 'b') -> 'catalogue') e where e ->> 'name' like 'Teak%'),
  '{"kind": "product", "name": "Teak sofa, 3 seats", "stock": "in_stock", "fabric": null, "colours": ["brown"], "occasions": [], "description": "Solid teak."}'::jsonb, 'D3 a call reads a product with its description');
select is((select count(*) from jsonb_array_elements(pg_temp.scheduler('phone_fact_pack', 'b') -> 'prices') e where (e ->> 'paise')::bigint in (6500000, 2500000000)), 2::bigint, 'D4 and its exact price');
select is(jsonb_array_length(pg_temp.scheduler('scheduler_send_on_request_items', 'b')), 1, 'D5 only the item with a photo that is shown can be sent');
select is(pg_temp.scheduler('scheduler_send_on_request_items', 'b') -> 0 ->> 'kind', 'product', 'D6 and it says that it is a product');
update public.catalogue_items set stock_status = 'out_of_stock' where id = tests.rid('sofa');
select is(pg_temp.scheduler('scheduler_send_on_request_items', 'b'), '[]'::jsonb, 'D6b a sold-out product is not sent');
update public.catalogue_items set stock_status = 'in_stock' where id = tests.rid('sofa');
create function pg_temp.found(p_user text, p_tenant text, p_more text) returns text language sql as $$
  select coalesce((select string_agg(e ->> 'name' || coalesce(' (' || (e ->> 'description') || ')', ''), ', ' order by e ->> 'name') from jsonb_array_elements(tests.scalar_as(tests.uid(p_user), format('select public.catalogue_search(%L, p_include_inactive => true%s)::text', tests.tid(p_tenant), p_more))::jsonb) e), '') $$;
select is(pg_temp.found('b_owner', 'b', ', p_item_kind => ''saree'''), 'Teak sofa, 3 seats (Solid teak.), Villa', 'D7 the photo catalogue lists products');
select is(pg_temp.found('b_owner', 'b', ', p_item_kind => ''product''') || pg_temp.found('b_owner', 'b', ', p_item_kind => ''material'''), 'Teak sofa, 3 seats (Solid teak.), Villa', 'D8 no product among the materials');
select is(pg_temp.found('a_owner', 'a', ', p_item_kind => ''saree'''), 'Maroon Kanchi pattu', 'D9 a saree shop sees its sarees');
select is(pg_temp.found('b_sales', 'b', ', p_item_kind => ''saree'''), 'Teak sofa, 3 seats (Solid teak.)', 'D10 Sales sees what is shown');

-- E. rights
select is((select count(*)::int from pg_proc p where p.pronamespace = 'public'::regnamespace and p.proname = 'catalogue_product_save' and p.prosecdef and p.proconfig::text = '{"search_path=\"\""}'
             and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 1, 'E1 the new function: definer, empty search_path, signed-in people only');
select is((select count(*)::int from pg_proc p where p.oid in ('public.phone_fact_pack(uuid)'::regprocedure, 'public.scheduler_send_on_request_items(uuid)'::regprocedure) and p.prosecdef and p.proconfig::text = '{"search_path=\"\""}' and not has_function_privilege('anon', p.oid, 'execute')), 2, 'E2 the patched ones keep theirs');
select is((select relrowsecurity and relforcerowsecurity from pg_class where oid = 'public.catalogue_items'::regclass) and not has_table_privilege('authenticated', 'public.catalogue_items', 'insert, update, delete'), true, 'E3 the table is read under its rule and written by nobody directly');

-- F. THE WAY BACK (only while no product exists): the pack versions stay, unused; workspaces on them are moved back first
select pg_temp.type('b', 'furniture', 1);
set local session_replication_role = replica;
delete from public.catalogue_photos where item_id in (select id from public.catalogue_items where item_kind = 'product');
delete from public.catalogue_items where item_kind = 'product';
set local session_replication_role = origin;
create temp table before_back as select to_jsonb(c) - 'description' as j from public.catalogue_items c;
do $back$
declare
  p     record;
  v_def text;
begin
  for p in select * from (values
    (1, 'public.catalogue_search(uuid,text,text[],text[],text[],boolean,boolean,integer,integer,text,uuid,text,uuid,boolean)', 'p_item_kind not in (''saree'', ''material'')', 'p_item_kind not in (''saree'', ''material'', ''product'')'),
    (2, 'public.catalogue_search(uuid,text,text[],text[],text[],boolean,boolean,integer,integer,text,uuid,text,uuid,boolean)', 'x.item_kind = p_item_kind)', 'x.item_kind = p_item_kind or (p_item_kind = ''saree'' and x.item_kind = ''product''))'),
    (3, 'app.catalogue_item_json(public.catalogue_items)', '''item_kind'', m.item_kind,', '''item_kind'', m.item_kind, ''description'', m.description,'),
    (4, 'public.phone_fact_pack(uuid)', '''stock'', c.stock_status) order by', '''stock'', c.stock_status) || case when c.item_kind = ''product'' then jsonb_build_object(''kind'', c.item_kind, ''description'', c.description) else ''{}''::jsonb end order by'),
    (5, 'public.phone_fact_pack(uuid)', 'x.occasions, x.stock_status, x.updated_at,', 'x.occasions, x.stock_status, x.item_kind, x.description, x.updated_at,'),
    (6, 'public.scheduler_send_on_request_items(uuid)', '''photos'', x.photos) order by', '''photos'', x.photos) || case when x.item_kind = ''product'' then jsonb_build_object(''kind'', x.item_kind) else ''{}''::jsonb end order by'),
    (7, 'public.scheduler_send_on_request_items(uuid)', 'i.occasions, i.updated_at,', 'i.occasions, i.item_kind, i.updated_at,'),
    (8, 'public.scheduler_send_on_request_items(uuid)', 'where i.tenant_id = p_tenant_id and i.active and exists', 'where i.tenant_id = p_tenant_id and i.active and (i.item_kind <> ''product'' or i.stock_status <> ''out_of_stock'') and exists'),
    (9, 'app.pack_is_deep(text,integer)', 'm.module in (''catalogue'', ''orders'', ''fees''))', '(m.module in (''orders'', ''fees'') or (m.module = ''catalogue'' and not exists (select 1 from packs.pack_modules o where o.code = p_code and o.version = p_version and o.module = ''photo_items''))))')
  ) t (n, fn, was, becomes) order by t.n desc
  loop
    v_def := pg_get_functiondef(p.fn::regprocedure);
    if (length(v_def) - length(replace(v_def, p.becomes, ''))) / length(p.becomes) <> 1 then
      raise exception 'way back: % has changed, %', p.fn, p.n;
    end if;
    execute replace(v_def, p.becomes, p.was);
  end loop;
end;
$back$;
drop function public.catalogue_product_save(uuid, uuid, text, text, text[], text, text, boolean, bigint, boolean, boolean);
create or replace function app.catalogue_kind_guard() returns trigger language plpgsql security definer set search_path = '' as $$
begin
  if tg_op = 'UPDATE' then
    if new.item_kind is distinct from old.item_kind then
      raise exception 'the kind of a catalogue item never changes' using errcode = '42501';
    end if;
  elsif new.item_kind = 'material' and not app.module_enabled(new.tenant_id, 'materials') then
    perform app.pack_error('module_off');
  end if;
  return new;
end;
$$;
alter table public.catalogue_items drop constraint catalogue_items_product_shape;
alter table public.catalogue_items drop constraint catalogue_items_price_paise_check;
alter table public.catalogue_items add constraint catalogue_items_price_paise_check check (price_paise between 100 and 100000000);
alter table public.catalogue_items drop constraint catalogue_items_item_kind_check;
alter table public.catalogue_items add constraint catalogue_items_item_kind_check check (item_kind in ('saree', 'material'));
alter table public.catalogue_items drop column description;
select is((select count(*)::int from public.catalogue_items c join before_back b on b.j = to_jsonb(c)), (select count(*)::int from before_back), 'F1 every item is as it was');
select is(pg_temp.saree('a_owner', 'a', 'saree', true) || pg_temp.saree('a_owner', 'a', 'another'), 'okok', 'F2 a saree is saved as before');
select is((select count(*)::int from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname in ('public', 'app') and p.prosrc like '%''product''%' and p.prosrc like '%catalogue_items%'
            and p.proname not in ('prices_set', 'sell_category_assign', 'sell_category_material')), 0, 'F3 nothing reads a product any more (the one save for prices, 998865, knows the product limit; in the categories, 998866, "product" is any item of the catalogue; each is taken back with its own migration)');
select is(pg_temp.scheduler('phone_fact_pack', 'a') -> 'catalogue' -> 0 ->> 'name', 'Maroon Kanchi pattu', 'F4 a call reads the shop');

select * from finish();
rollback;
