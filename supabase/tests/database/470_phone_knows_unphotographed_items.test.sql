-- Migration 20261231998810: what the assistant knows is decided by catalogue_items.assistant_may_tell alone. The one fill of existing rows, hiding and showing, the owner's switch, photos that change nothing, the limit of the prices, and the
-- way back. (services/ai-api/tests/test_price_review_two.py keeps the fill statement here the same as the migration's.)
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
-- the migration's fill, on rows that were there before it
update public.catalogue_items c set assistant_may_tell = false where not c.active and exists (select 1 from public.catalogue_photos had where had.tenant_id = c.tenant_id and had.item_id = c.id);

select is((select string_agg(name, ', ' order by name) from public.catalogue_items where not assistant_may_tell and tenant_id = tests.tid('a')), 'Hidden with photo, Hidden, photos removed', 'A0: the fill says no only for items the owner hid');
select is(pg_temp.names('a', 'catalogue'), 'Never photographed, Never, without a price, Shown with photo', 'A1: shown, and never photographed; not hidden with a photo, not hidden and then emptied');
select is(pg_temp.names('a', 'prices'), 'Never photographed, Shown with photo', 'A2: the same items'' prices, no other');
select is((select count(*)::text from jsonb_array_elements(pg_temp.pack('a') -> 'prices') e where (e ->> 'paise')::bigint in (1200000, 1300000)), '0', 'A3: no hidden price anywhere');
select is(app.phone_assistant_knows_counts(tests.tid('a')) ->> 'catalogue_items', '3', 'A4: the count is the same three');
select is(pg_temp.pack('a') -> 'catalogue' -> 0 ->> 'name', 'Shown with photo', 'A5: a shown item comes first, though it was changed longest ago');
select is(pg_temp.names('b', 'catalogue') || '|' || pg_temp.names('b', 'prices'), 'Never, of the other shop|Never, of the other shop', 'B1: each shop has only its own');
select is(pg_temp.pack('a', 'b_owner'), '"ERR:42501"'::jsonb, 'B2: another shop''s owner is refused');
select is(pg_temp.pack('a', 'a_viewer'), '"ERR:42501"'::jsonb, 'B3: and so is a viewer');

-- a first photo, item not shown yet: the assistant does not forget it
set local session_replication_role = replica;
insert into public.catalogue_photos (id, tenant_id, item_id, position, bucket, path, thumb_path, width, height, bytes, thumb_bytes, created_by)
  select x.id, tests.tid('a'), tests.rid('never'), 1, app.catalogue_bucket(tests.tid('a')), tests.rid('never') || '/' || x.id || '.jpg', tests.rid('never') || '/' || x.id || '_t.jpg', 100, 100, 100, 100, tests.uid('a_owner') from (select gen_random_uuid() as id) x;
set local session_replication_role = origin;
select is(pg_temp.names('a', 'catalogue') || '|' || pg_temp.names('a', 'prices'), 'Never photographed, Never, without a price, Shown with photo|Never photographed, Shown with photo', 'C1: a photo changes nothing');
update public.catalogue_photos set removed_at = now(), removed_by = tests.uid('a_owner') where item_id = tests.rid('never');
select is(pg_temp.names('a', 'catalogue'), 'Never photographed, Never, without a price, Shown with photo', 'C2: nor does taking it off');
insert into public.catalogue_photos (id, tenant_id, item_id, position, bucket, path, thumb_path, width, height, bytes, thumb_bytes, created_by)
  select x.id, tests.tid('a'), tests.rid('never'), 1, app.catalogue_bucket(tests.tid('a')), tests.rid('never') || '/' || x.id || '.jpg', tests.rid('never') || '/' || x.id || '_t.jpg', 100, 100, 100, 100, tests.uid('a_owner') from (select gen_random_uuid() as id) x;

-- no line is lost: 20 shown items keep the 20 places
set local session_replication_role = replica;
insert into public.catalogue_items (id, tenant_id, name, fabric, colours, zari, occasions, stock_status, active, created_by, updated_at)
  select gen_random_uuid(), tests.tid('b'), 'Shown ' || g, 'soft_silk', '{red}', 'none', '{}', 'in_stock', true, tests.uid('b_owner'), now() - interval '30 days' from generate_series(1, 20) g;
insert into public.sell_lists (id, tenant_id, name, kind, sort_order, created_by) values (tests.rid('bl'), tests.tid('b'), 'List', 'products', 1, tests.uid('b_owner'));
insert into public.sell_list_columns (id, tenant_id, list_id, key, label, type, choices, role, billing_period, quote_default, sort_order) values (tests.rid('bc'), tests.tid('b'), tests.rid('bl'), 'p', 'Price', 'rupees', '{}', 'price', 'one_time', true, 1);
insert into public.sell_list_rows (id, tenant_id, list_id, name, cells, created_by) select gen_random_uuid(), tests.tid('b'), tests.rid('bl'), 'Row ' || g, '{"p": "50000"}', tests.uid('b_owner') from generate_series(1, 40) g;
set local session_replication_role = origin;
select is(position('Never' in pg_temp.names('b', 'catalogue')), 0, 'D1: twenty shown items keep all twenty lines');
select is(app.phone_exact_prices(tests.tid('b'), 1000) -> -1 ->> 'name', 'Never, of the other shop', 'D2: its price stands after every other price');

-- the limit of the prices is a real one (it stood after the aggregate and cut nothing)
select is(jsonb_array_length(app.phone_exact_prices(tests.tid('b'), 5)) || ' ' || jsonb_array_length(app.phone_exact_prices(tests.tid('b'), 1000)), '5 41', 'D3: five asked for, five read; all when there is room');
select is(jsonb_array_length(pg_temp.pack('b') -> 'prices'), 40, 'D4: a call reads forty prices at most');
select is(app.phone_exact_prices(tests.tid('b'), 40) -> 39 ->> 'name' like 'Row %', true, 'D5: and the never-photographed one, last in order, is the one that is cut');

-- the owner's switch
create function pg_temp.try(p_user text, p_sql text) returns text language sql as $$ select tests.sqlstate_as(tests.uid(p_user), p_sql) $$;
create function pg_temp.save(p_user text, p_item text, p_name text, p_active text, p_more text default '') returns text language sql as $$
  select pg_temp.try(p_user, format('select public.catalogue_item_save(p_item_id => %L, p_tenant_id => %L, p_name => %L, p_fabric => ''soft_silk'', p_colours => array[''red''], p_zari => ''none'', p_border => null, p_occasions => ''{}''::text[], p_price_band => null, p_stock_status => ''in_stock'', p_active => %s%s)',
    tests.rid(p_item), tests.tid('a'), p_name, p_active, p_more)) $$;
select is(pg_temp.save('a_owner', 'shown', 'Shown with photo', 'true', ', p_assistant_may_tell => false'), 'ok', 'F2: the owner switches it off for a shown item');
select is((select active::text || assistant_may_tell::text from public.catalogue_items where id = tests.rid('shown')), 'truefalse', 'F3: it stays shown to customers');
select is(pg_temp.names('a', 'catalogue') || '|' || pg_temp.names('a', 'prices') || '|' || (app.phone_assistant_knows_counts(tests.tid('a')) ->> 'catalogue_items'), 'Never photographed, Never, without a price|Never photographed|2', 'F4: gone from the lines, the prices and the count');
select is(pg_temp.save('a_admin', 'shown', 'Shown with photo', 'true'), 'ok', 'F5: a save without the switch (the old API)');
select is((select assistant_may_tell from public.catalogue_items where id = tests.rid('shown')), false, 'F6: leaves it as it was');
select is(pg_temp.save('a_owner', 'noprice', 'Never, without a price', 'false', ', p_assistant_may_tell => false'), 'ok', 'F7: a never-photographed one too');
select is(pg_temp.names('a', 'catalogue'), 'Never photographed', 'F8: it is not named any more');
select is(pg_temp.save('a_admin', 'shown', 'Shown with photo', 'true', ', p_assistant_may_tell => true'), 'ok', 'F9: an admin switches it on again');
select is(pg_temp.names('a', 'catalogue'), 'Never photographed, Shown with photo', 'F10: known again');
select is(pg_temp.save('a_owner', 'fresh', 'New one', 'false', ', p_assistant_may_tell => false'), 'ok', 'F11a: saved');
select is((select assistant_may_tell::text from public.catalogue_items where id = tests.rid('fresh')), 'false', 'F11: a new item can start switched off');
select is(pg_temp.save('a_owner', 'fresh2', 'New two', 'false'), 'ok', 'F12a: saved');
select is((select assistant_may_tell::text from public.catalogue_items where id = tests.rid('fresh2')), 'true', 'F12: and starts on when nothing is said');
select is(pg_temp.save('a_viewer', 'shown', 'Shown with photo', 'true', ', p_assistant_may_tell => false') || pg_temp.save('b_owner', 'shown', 'Shown with photo', 'true', ', p_assistant_may_tell => false'), '4250142501', 'F13: not a viewer, not another shop');
select is((select app.catalogue_item_json(i) ->> 'assistant_may_tell' from public.catalogue_items i where i.id = tests.rid('fresh')), 'false', 'F14: the item is read with it');
create function pg_temp.may(p_item text) returns text language sql as $$ select active::text || ' ' || assistant_may_tell::text from public.catalogue_items where id = tests.rid(p_item) $$;
select is(pg_temp.save('a_owner', 'shown', 'Shown with photo', 'false'), 'ok', 'H1: the owner hides a shown item');
select is(pg_temp.may('shown'), 'false false', 'H2: the assistant stops mentioning it');
select is(pg_temp.save('a_owner', 'shown', 'Shown again', 'false'), 'ok', 'H3: changed while hidden');
select is(pg_temp.may('shown'), 'false false', 'H4: still no');
select is(pg_temp.save('a_owner', 'shown', 'Shown with photo', 'false', ', p_assistant_may_tell => true'), 'ok', 'H5: the switch, while hidden');
select is(pg_temp.may('shown'), 'false true', 'H6: known though customers do not see it');
select is(pg_temp.save('a_owner', 'shown', 'Shown with photo', 'true', ', p_assistant_may_tell => false'), 'ok', 'H7: shown, with the switch off in the same save');
select is(pg_temp.may('shown'), 'true false', 'H8: the switch wins');
select is(pg_temp.save('a_owner', 'shown', 'Shown with photo', 'false'), 'ok', 'H9: hidden');
select is(pg_temp.save('a_owner', 'shown', 'Shown with photo', 'true'), 'ok', 'H10: and shown again');
select is(pg_temp.may('shown'), 'true true', 'H11: shown means known');
select is(pg_temp.save('a_owner', 'hidden', 'Hidden with photo', 'true'), 'ok', 'H12: an item the fill said no for is shown');
select is(pg_temp.may('hidden'), 'true true', 'H13: and known');

-- the last photo is taken off: an item without a photo cannot be shown, so the app hides it first and sends the value it read; the assistant goes on knowing the item, or not knowing it, as before
create function pg_temp.unphoto(p_item text) returns text language sql as $$
  select pg_temp.try('a_owner', format('select public.catalogue_photo_remove(%L, %L)', tests.tid('a'), (select p.id from public.catalogue_photos p where p.item_id = tests.rid(p_item) and p.removed_at is null))) $$;
select isnt(pg_temp.unphoto('hidden'), 'ok', 'P1: the last photo of a shown item is refused');
select is(pg_temp.save('a_owner', 'hidden', 'Hidden with photo', 'false', ', p_assistant_may_tell => true'), 'ok', 'P2: so it is hidden first, with the value it had');
select is(pg_temp.unphoto('hidden'), 'ok', 'P3: and the photo goes');
select is(pg_temp.may('hidden'), 'false true', 'P4: the assistant still knows it');
select is(pg_temp.save('a_owner', 'shown', 'Shown with photo', 'true', ', p_assistant_may_tell => false'), 'ok', 'P5: an item the assistant must not mention');
select is(pg_temp.save('a_owner', 'shown', 'Shown with photo', 'false', ', p_assistant_may_tell => false') || ' ' || pg_temp.may('shown'), 'ok false false', 'P6: stays unmentioned the same way');
select is(pg_temp.save('a_owner', 'shown', 'Shown with photo', 'true'), 'ok', 'P7: shown again');

select is((select count(*)::int from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname in ('catalogue_item_save', 'catalogue_material_save') and p.prosecdef and p.proconfig::text = '{"search_path=\"\""}'
             and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 2, 'F15: one of each save function, for signed-in people only');

select is((select count(*)::int from pg_proc p join pg_namespace n on n.oid = p.pronamespace where (n.nspname, p.proname) in (('public', 'phone_fact_pack'), ('app', 'phone_exact_prices'), ('app', 'phone_assistant_knows_counts')) and p.proconfig::text = '{"search_path=\"\""}'), 3,
          'E1: the three keep their search_path');
select is(has_function_privilege('authenticated', 'app.phone_exact_prices(uuid, integer)', 'execute') or has_function_privilege('anon', 'public.phone_fact_pack(uuid)', 'execute'), false, 'E2: nobody new may read');


-- G: the way back of 20261231998810, run on this database: the five functions are the old ones again, the column is gone, no item was lost
create temp table before_back as select count(*) as n from public.catalogue_items;
grant select on before_back to public;
drop function public.catalogue_product_save(uuid, uuid, text, text, text[], text, text, boolean, bigint, boolean, boolean);   -- 20261231998831 is taken back first (483, part F)
do $quotes_follow$   -- 20261231998870 is taken back before that: the item page no longer tells the quote store, the material page writes a changed price inline again
declare
  r record;
  v_def text;
begin
  for r in select * from (values
    ('public.catalogue_item_save(uuid,uuid,text,text,text[],text,text,text[],text,text,boolean,bigint,boolean,boolean)',
     $a$  if p_change_price and not v_created then perform app.quote_prices_follow(p_tenant_id, jsonb_build_array(jsonb_build_object('kind', 'catalogue', 'id', m.id)), v_uid); end if;   -- 998870: the quote store follows
$a$, ''),
    ('public.catalogue_material_save(uuid,uuid,text,text,text,text,boolean,bigint,boolean,boolean)',
     $a$  if p_change_price and not v_created then   -- 998870: a changed price goes through the one price write (a new item keeps its first price in the insert)
    begin
      perform app.price_apply(p_tenant_id, 'catalogue', m.id, null, p_price_paise, v_uid);
    exception when check_violation then
      perform app.catalogue_error('invalid');
    end;
    perform app.quote_prices_follow(p_tenant_id, jsonb_build_array(jsonb_build_object('kind', 'catalogue', 'id', m.id)), v_uid);
  end if;
$a$, ''),
    ('public.catalogue_material_save(uuid,uuid,text,text,text,text,boolean,bigint,boolean,boolean)',
     ' assistant_may_tell = coalesce(p_assistant_may_tell, case when active <> p_active then p_active else assistant_may_tell end)',
     ' price_paise = case when p_change_price then p_price_paise else price_paise end, assistant_may_tell = coalesce(p_assistant_may_tell, case when active <> p_active then p_active else assistant_may_tell end)')
  ) as t(fn, becomes, was)
  loop
    v_def := pg_get_functiondef(r.fn::regprocedure);
    if (length(v_def) - length(replace(v_def, r.becomes, ''))) / length(r.becomes) <> 1 then
      raise exception 'way back of 998870: % has changed', r.fn;
    end if;
    execute replace(v_def, r.becomes, r.was);
  end loop;
end;
$quotes_follow$;
do $one_price$   -- 20261231998867 is taken back first: the item page writes a changed price inline again
declare
  v_fn text := 'public.catalogue_item_save(uuid,uuid,text,text,text[],text,text,text[],text,text,boolean,bigint,boolean,boolean)';
  v_def text := pg_get_functiondef(v_fn::regprocedure);
begin
  if v_def not like '% assistant_may_tell = coalesce(p_assistant_may_tell, %' or v_def not like '%perform app.price_apply(%' then
    raise exception 'way back of 998867: % has changed', v_fn;
  end if;
  v_def := replace(v_def, ' assistant_may_tell = coalesce(p_assistant_may_tell, ', ' price_paise = case when p_change_price then p_price_paise else price_paise end, assistant_may_tell = coalesce(p_assistant_may_tell, ');
  v_def := regexp_replace(v_def, '  if p_change_price and not v_created then[^\n]*\n\s+perform app\.price_apply\([^;]*;[^\n]*\n  end if;\n', '');
  execute v_def;
end;
$one_price$;
do $back$
declare
  p record;
  v_def text;
begin
  for p in select t.fn, min(t.n) as first, array_agg(t.was order by t.n desc) as was, array_agg(t.becomes order by t.n desc) as becomes from (values
    (1, 'public.phone_fact_pack(uuid)',
     'x.updated_at, x.id from public.catalogue_items x where x.tenant_id = p_tenant_id and x.active order by x.updated_at desc, x.id limit 20',
     'x.updated_at, x.id, x.active from public.catalogue_items x where x.tenant_id = p_tenant_id and x.assistant_may_tell order by x.active desc, x.updated_at desc, x.id limit 20'),
    (2, 'public.phone_fact_pack(uuid)', 'order by c.updated_at desc, c.id)', 'order by c.active desc, c.updated_at desc, c.id)'),
    (3, 'app.phone_exact_prices(uuid,integer)',
     'where c.tenant_id = p_tenant_id and c.active and c.price_paise is not null',
     'where c.tenant_id = p_tenant_id and c.assistant_may_tell and c.price_paise is not null'),
    (4, 'app.phone_exact_prices(uuid,integer)',
     'select 2, c.name, coalesce(c.sell_unit::text',
     'select case when c.active then 2 else 9 end, c.name, coalesce(c.sell_unit::text'),
    (5, 'app.phone_exact_prices(uuid,integer)', 'from (
      select 1 as rank', 'from (select every.* from (
      select 1 as rank'),
    (6, 'app.phone_exact_prices(uuid,integer)', ') r
   where r.paise is not null and r.paise > 0
   limit greatest(1, least(p_limit, 1000))', ') every
   where every.paise is not null and every.paise > 0
   order by every.rank, every.name, every.k
   limit greatest(1, least(p_limit, 1000))) r'),
    (7, 'app.phone_assistant_knows_counts(uuid)',
     'from public.catalogue_items c where c.tenant_id = p_tenant_id and c.active)',
     'from public.catalogue_items c where c.tenant_id = p_tenant_id and c.assistant_may_tell)'),
    (8, 'app.catalogue_item_json(public.catalogue_items)', '''active'', m.active,', '''active'', m.active, ''assistant_may_tell'', m.assistant_may_tell,'),
    -- the two save functions take one more argument, so each becomes a new function and the old one goes
    (9, 'public.catalogue_item_save(uuid,uuid,text,text,text[],text,text,text[],text,text,boolean,bigint,boolean,boolean)', 'p_change_price boolean DEFAULT false)', 'p_change_price boolean DEFAULT false, p_assistant_may_tell boolean DEFAULT NULL::boolean)'),
    (9, 'public.catalogue_item_save(uuid,uuid,text,text,text[],text,text,text[],text,text,boolean,bigint,boolean,boolean)', 'created_by, price_paise)', 'created_by, price_paise, assistant_may_tell)'),
    (9, 'public.catalogue_item_save(uuid,uuid,text,text,text[],text,text,text[],text,text,boolean,bigint,boolean,boolean)', 'case when p_change_price then p_price_paise else null end)', 'case when p_change_price then p_price_paise else null end, coalesce(p_assistant_may_tell, true))'),
    (9, 'public.catalogue_item_save(uuid,uuid,text,text,text[],text,text,text[],text,text,boolean,bigint,boolean,boolean)', 'case when p_change_price then p_price_paise else price_paise end', 'case when p_change_price then p_price_paise else price_paise end, assistant_may_tell = coalesce(p_assistant_may_tell, case when active <> p_active then p_active else assistant_may_tell end)'),
    (10, 'public.catalogue_material_save(uuid,uuid,text,text,text,text,boolean,bigint,boolean,boolean)', 'p_change_price boolean DEFAULT false)', 'p_change_price boolean DEFAULT false, p_assistant_may_tell boolean DEFAULT NULL::boolean)'),
    (10, 'public.catalogue_material_save(uuid,uuid,text,text,text,text,boolean,bigint,boolean,boolean)', 'created_by, price_paise)', 'created_by, price_paise, assistant_may_tell)'),
    (10, 'public.catalogue_material_save(uuid,uuid,text,text,text,text,boolean,bigint,boolean,boolean)', 'case when p_change_price then p_price_paise else null end)', 'case when p_change_price then p_price_paise else null end, coalesce(p_assistant_may_tell, true))'),
    (10, 'public.catalogue_material_save(uuid,uuid,text,text,text,text,boolean,bigint,boolean,boolean)', 'case when p_change_price then p_price_paise else price_paise end', 'case when p_change_price then p_price_paise else price_paise end, assistant_may_tell = coalesce(p_assistant_may_tell, case when active <> p_active then p_active else assistant_may_tell end)')
  ) t (n, fn, was, becomes) group by t.fn order by min(t.n)
  loop
    v_def := pg_get_functiondef(p.fn::regprocedure);
    for k in 1 .. cardinality(p.was) loop
      if (length(v_def) - length(replace(v_def, p.becomes[k], ''))) / length(p.becomes[k]) <> 1 then
        raise exception 'way back: % has changed, %', p.fn, k;
      end if;
      v_def := replace(v_def, p.becomes[k], p.was[k]);
    end loop;
    if p.first in (9, 10) then
      execute 'drop function ' || p.fn;
    end if;
    execute v_def;
  end loop;
end;
$back$;
-- (the categories of 20261231998866 came later and go back first)
create or replace function app.phone_categories(p_tenant uuid) returns jsonb language sql stable security definer set search_path = '' as $$ select '{}'::jsonb $$;
revoke all on function public.catalogue_item_save(uuid,uuid,text,text,text[],text,text,text[],text,text,boolean,bigint,boolean) from public, anon;
grant execute on function public.catalogue_item_save(uuid,uuid,text,text,text[],text,text,text[],text,text,boolean,bigint,boolean) to authenticated;
revoke all on function public.catalogue_material_save(uuid,uuid,text,text,text,text,boolean,bigint,boolean) from public, anon;
grant execute on function public.catalogue_material_save(uuid,uuid,text,text,text,text,boolean,bigint,boolean) to authenticated;
alter table public.catalogue_items drop column assistant_may_tell;
select is((select count(*) from public.catalogue_items), (select n from before_back), 'G1: every item is still there');
select is(position('Never, without a price' in pg_temp.names('a', 'catalogue')) || '|' || (position('Shown with photo' in pg_temp.names('a', 'catalogue')) > 0)::text, '0|true', 'G2: only shown items are known again');
select is(pg_temp.save('a_owner', 'shown', 'Shown with photo', 'true'), 'ok', 'G3: an item is saved with the old arguments');
select is((select count(*)::int from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname in ('public', 'app') and p.prosrc like '%assistant_may_tell%'
             and p.proname not in ('call_samples_usable', 'scheduler_call_samples_get')), 0, 'G4: nothing reads the column any more (but photos on a call, 20261231998826: off by default, and without the column it sends nothing)');

select * from finish();
rollback;
