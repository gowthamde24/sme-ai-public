-- Items with photos for every business (25 Dec 2026). The photo catalogue was written for sarees (fabric, zari, border, occasion) and only two business types had it. Now a business type with the module `photo_items`
-- (beside `catalogue`) keeps its items in the SAME catalogue, as item_kind 'product': a name, a short description, photos, an exact price or a range, the stock and, if the owner wants, colours. One catalogue: photos, sending, the
-- assistant and the search read it as before. The business types and their versions are the next migration (pack data).
--   1. catalogue_items.description (new, products only) and the shape of a product: no fabric, zari, border, occasion or unit. A product's price may go to Rs 100 crore (a car, a house); a saree or a material keeps Rs 10 lakh.
--   2. app.catalogue_kind_guard: a product needs `photo_items`, and a business type with `photo_items` takes products only (it had no catalogue before, so SM701 is the answer it always had to a saree).
--   3. public.catalogue_product_save: like catalogue_item_save (Owner or Admin; the exact price only the Owner with the second factor; "needs a photo" to be shown; the same rule for assistant_may_tell). It never touches an item of another kind.
--   4. Readers: catalogue_search ('saree' = the photo catalogue, everything but materials), app.catalogue_item_json (description), phone_fact_pack and scheduler_send_on_request_items (a product's kind, and its description for a call; a product that is sold out is not sent).
--      FOR A SAREE THE ANSWERS OF THE LAST TWO ARE THE SAME, KEY FOR KEY.
--   5. app.pack_is_deep: `catalogue` alone made a business type "deep" (it cannot be left once there is data). With `photo_items` it does not: those types could always be changed, and still can.
-- NO ROW OF ANY TABLE IS CHANGED. Existing workspaces keep the version of their business type, so nothing changes for them until they are moved to the new one.
-- PATCHES of the live definitions: who may read, search_path and every earlier patch stay. Each stops if its line is not there exactly once.
-- Release: this migration, the pack data, the new API, then the web. The old API and worker work on it unchanged.
-- WAY BACK: the statements of part F of supabase/tests/database/483_photo_items.test.sql, which runs them (only while no product exists).

-- If somebody is saving an item at that moment, give up after 5 seconds with nothing changed instead of making every request wait behind it.
set local lock_timeout = '5s';
alter table public.catalogue_items add column description text;
comment on column public.catalogue_items.description is 'SAFE: a few plain sentences about a product, written by the owner for customers; null for sarees and materials';
alter table public.catalogue_items add constraint catalogue_items_description_check check (char_length(description) between 1 and 500 and app.text_is_clean(description));
alter table public.catalogue_items drop constraint catalogue_items_item_kind_check;
alter table public.catalogue_items add constraint catalogue_items_item_kind_check check (item_kind in ('saree', 'material', 'product'));
alter table public.catalogue_items add constraint catalogue_items_product_shape check (
  case when item_kind = 'product' then fabric is null and zari = 'none' and border is null and cardinality(occasions) = 0 and sell_unit is null and area_unit is null else description is null end);
alter table public.catalogue_items drop constraint catalogue_items_price_paise_check;
alter table public.catalogue_items add constraint catalogue_items_price_paise_check check (price_paise between 100 and case when item_kind = 'product' then 100000000000 else 100000000 end);

create or replace function app.catalogue_kind_guard() returns trigger language plpgsql security definer set search_path = '' as $$
begin
  if tg_op = 'UPDATE' then
    if new.item_kind is distinct from old.item_kind then
      raise exception 'the kind of a catalogue item never changes' using errcode = '42501';
    end if;
  elsif new.item_kind = 'material' and not app.module_enabled(new.tenant_id, 'materials') then
    perform app.pack_error('module_off');
  elsif (new.item_kind = 'product') is distinct from app.module_enabled(new.tenant_id, 'photo_items') then
    perform app.pack_error('module_off');
  end if;
  return new;
end;
$$;

create function public.catalogue_product_save(
  p_item_id uuid, p_tenant_id uuid, p_name text, p_description text, p_colours text[], p_price_band text, p_stock_status text, p_active boolean,
  p_price_paise bigint default null, p_change_price boolean default false, p_assistant_may_tell boolean default null
) returns jsonb language plpgsql security definer set search_path = '' as $$
declare
  v_uid     uuid := auth.uid();
  v_name    text := btrim(coalesce(p_name, ''));
  v_about   text := nullif(btrim(coalesce(p_description, '')), '');
  v_colours text[];
  v_old     public.catalogue_items;
  m         public.catalogue_items;
  v_created boolean := false;
begin
  if v_uid is null or p_tenant_id is null or p_item_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.catalogue_error('deny');
  end if;
  if p_change_price then
    if not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
      perform app.catalogue_error('deny');
    end if;
    perform app.require_aal2();
  end if;
  if char_length(v_name) not between 1 and 120 or p_stock_status is null or p_active is null or p_change_price is null then
    perform app.catalogue_error('invalid');
  end if;
  -- no colour is null, never an empty list
  select array_agg(distinct c order by c) into v_colours from unnest(p_colours) c;
  select * into v_old from public.catalogue_items x where x.id = p_item_id for update;
  if found and (v_old.tenant_id <> p_tenant_id or v_old.item_kind <> 'product') then
    perform app.catalogue_error('conflict');
  end if;
  begin   -- the words, colours, price and range are checked by the table
    if v_old.id is null then
      v_created := true;
      insert into public.catalogue_items (id, tenant_id, item_kind, name, description, colours, price_band, stock_status, active, created_by, price_paise, assistant_may_tell)
      values (p_item_id, p_tenant_id, 'product', v_name, v_about, v_colours, p_price_band, p_stock_status, false, v_uid, case when p_change_price then p_price_paise else null end, coalesce(p_assistant_may_tell, true))
      returning * into m;
    else
      if p_active and not exists (select 1 from public.catalogue_photos p where p.tenant_id = p_tenant_id and p.item_id = p_item_id and p.removed_at is null) then
        perform app.catalogue_error('needs_photo');
      end if;
      update public.catalogue_items
         set name = v_name, description = v_about, colours = v_colours, price_band = p_price_band, stock_status = p_stock_status, active = p_active, updated_by = v_uid, updated_at = now(),
             price_paise = case when p_change_price then p_price_paise else price_paise end,
             assistant_may_tell = coalesce(p_assistant_may_tell, case when active <> p_active then p_active else assistant_may_tell end)
       where id = p_item_id returning * into m;
    end if;
  exception when check_violation then
    perform app.catalogue_error('invalid');
  end;
  if v_created and p_active then
    perform app.catalogue_error('needs_photo');
  end if;
  return jsonb_build_object('id', m.id, 'active', m.active, 'created', v_created);
end;
$$;
comment on function public.catalogue_product_save(uuid, uuid, text, text, text[], text, text, boolean, bigint, boolean, boolean) is 'Creates or changes an item with photos of a business type with the module photo_items. Owner or Admin; the exact price is the Owner''s, with the second factor.';
revoke all on function public.catalogue_product_save(uuid, uuid, text, text, text[], text, text, boolean, bigint, boolean, boolean) from public, anon;
grant execute on function public.catalogue_product_save(uuid, uuid, text, text, text[], text, text, boolean, bigint, boolean, boolean) to authenticated;

do $patch$
declare
  p     record;
  v_def text;
begin
  for p in select * from (values
    (1, 'public.catalogue_search(uuid,text,text[],text[],text[],boolean,boolean,integer,integer,text,uuid,text)', 'p_item_kind not in (''saree'', ''material'')', 'p_item_kind not in (''saree'', ''material'', ''product'')'),
    (2, 'public.catalogue_search(uuid,text,text[],text[],text[],boolean,boolean,integer,integer,text,uuid,text)', 'x.item_kind = p_item_kind)', 'x.item_kind = p_item_kind or (p_item_kind = ''saree'' and x.item_kind = ''product''))'),
    (3, 'app.catalogue_item_json(public.catalogue_items)', '''item_kind'', m.item_kind,', '''item_kind'', m.item_kind, ''description'', m.description,'),
    (4, 'public.phone_fact_pack(uuid)', '''stock'', c.stock_status) order by', '''stock'', c.stock_status) || case when c.item_kind = ''product'' then jsonb_build_object(''kind'', c.item_kind, ''description'', c.description) else ''{}''::jsonb end order by'),
    (5, 'public.phone_fact_pack(uuid)', 'x.occasions, x.stock_status, x.updated_at,', 'x.occasions, x.stock_status, x.item_kind, x.description, x.updated_at,'),
    (6, 'public.scheduler_send_on_request_items(uuid)', '''photos'', x.photos) order by', '''photos'', x.photos) || case when x.item_kind = ''product'' then jsonb_build_object(''kind'', x.item_kind) else ''{}''::jsonb end order by'),
    (7, 'public.scheduler_send_on_request_items(uuid)', 'i.occasions, i.updated_at,', 'i.occasions, i.item_kind, i.updated_at,'),
    (8, 'public.scheduler_send_on_request_items(uuid)', 'where i.tenant_id = p_tenant_id and i.active and exists', 'where i.tenant_id = p_tenant_id and i.active and (i.item_kind <> ''product'' or i.stock_status <> ''out_of_stock'') and exists'),
    (9, 'app.pack_is_deep(text,integer)', 'm.module in (''catalogue'', ''orders'', ''fees''))', '(m.module in (''orders'', ''fees'') or (m.module = ''catalogue'' and not exists (select 1 from packs.pack_modules o where o.code = p_code and o.version = p_version and o.module = ''photo_items''))))')
  ) t (n, fn, was, becomes) order by t.n
  loop
    v_def := pg_get_functiondef(p.fn::regprocedure);
    if (length(v_def) - length(replace(v_def, p.was, ''))) / length(p.was) <> 1 then
      raise exception '% has changed: patch % no longer fits', p.fn, p.n;
    end if;
    execute replace(v_def, p.was, p.becomes);
  end loop;
end;
$patch$;
