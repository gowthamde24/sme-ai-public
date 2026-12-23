-- A saree may have no price range (coordinator's decision, 23 Dec 2026: "Not known" is always better than an invented fact; a price must not become required).
--   1. catalogue_items_saree_shape: price_band may be null. Null = the shop gave none, and nobody makes one up. The other closed words are as they were.
--   2. catalogue_item_save: the newest version (20261110090000), only without "p_price_band is null -> invalid". Rights and search_path as they are.
--   3. catalogue_quantity_set (20261231350000): the count set from the assistant's chat also corrects the stock status, so the assistant never sells what is at 0. 0 = out of stock. Above 0 brings back
--      ONLY an item that was out of stock because of its count (its count was 0); one the owner marked out by hand stays out, and the assistant asks the owner. Null (stop counting) changes no status.
--   4. catalogue_items.made_to_order_before (new, false for every row): the item was made to order when it went out of stock, so a count above 0 makes it made to order again, not "in stock". Kept by ONE
--      trigger on stock_status, whoever writes it (the form, the count, the stock import, the building materials); no reader shows it.
-- No data is changed. Release: this migration, then the API, then the web (only the new web form makes an empty range). An old API or web cannot read a row without a range.
-- WAY BACK: give every row without a range one (update ... set price_band = ... where item_kind = 'saree' and price_band is null: the owner's choice, never ours), then put back the constraint of
-- 20261123090100 and the functions of 20261110090000 and 20261231350000, and drop the trigger, its function and the column made_to_order_before.

alter table public.catalogue_items drop constraint catalogue_items_saree_shape;
alter table public.catalogue_items add constraint catalogue_items_saree_shape check (
  item_kind <> 'saree' or (fabric is not null and colours is not null and sell_unit is null and area_unit is null));
alter table public.catalogue_items add column made_to_order_before boolean not null default false;
comment on column public.catalogue_items.made_to_order_before is 'SAFE: true = the item was made to order when it went out of stock; a count above 0 brings that back';
create function app.catalogue_items_made_to_order_before() returns trigger
language plpgsql
set search_path = ''
as $$
begin
  new.made_to_order_before := new.stock_status = 'out_of_stock' and old.stock_status = 'made_to_order';
  return new;
end;
$$;
revoke all on function app.catalogue_items_made_to_order_before() from public;
create trigger catalogue_items_made_to_order_before before update on public.catalogue_items for each row when (old.stock_status is distinct from new.stock_status) execute function app.catalogue_items_made_to_order_before();
comment on column public.catalogue_items.price_band is 'SAFE: a closed word, or null when the shop gave no range. CLEAN-EXEMPT: closed CHECK list';

create or replace function public.catalogue_item_save(
  p_item_id uuid, p_tenant_id uuid, p_name text, p_fabric text, p_colours text[], p_zari text, p_border text, p_occasions text[], p_price_band text,
  p_stock_status text, p_active boolean, p_price_paise bigint default null, p_change_price boolean default false
) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid     uuid := auth.uid();
  v_name    text := btrim(coalesce(p_name, ''));
  v_border  text := nullif(btrim(coalesce(p_border, '')), '');
  v_colours text[];
  v_occ     text[];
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
  if char_length(v_name) not between 1 and 120 or not app.text_is_clean(v_name)
     or (v_border is not null and (char_length(v_border) > 120 or not app.text_is_clean(v_border)))
     or p_fabric is null or p_zari is null or p_stock_status is null or p_active is null or p_colours is null or p_occasions is null
     or p_change_price is null or (p_price_paise is not null and p_price_paise not between 100 and 100000000) then
    perform app.catalogue_error('invalid');
  end if;
  select coalesce(array_agg(distinct c order by c), '{}') into v_colours from unnest(p_colours) c;
  select coalesce(array_agg(distinct o order by o), '{}') into v_occ from unnest(p_occasions) o;
  select * into v_old from public.catalogue_items x where x.id = p_item_id for update;
  if found and v_old.tenant_id <> p_tenant_id then
    perform app.catalogue_error('conflict');
  end if;
  if not found then
    v_created := true;
    -- fabric, colours, zari, band, stock and occasions are checked by the table (22023 / 23514 are classified as invalid by the API)
    begin
      insert into public.catalogue_items (id, tenant_id, name, fabric, colours, zari, border, occasions, price_band, stock_status, active, created_by, price_paise)
      values (p_item_id, p_tenant_id, v_name, p_fabric, v_colours, p_zari, v_border, v_occ, p_price_band, p_stock_status, false, v_uid, case when p_change_price then p_price_paise else null end)
      returning * into m;
    exception when check_violation then
      perform app.catalogue_error('invalid');
    end;
    if p_active then
      perform app.catalogue_error('needs_photo');
    end if;
  else
    if p_active and not exists (select 1 from public.catalogue_photos p where p.tenant_id = p_tenant_id and p.item_id = p_item_id and p.removed_at is null) then
      perform app.catalogue_error('needs_photo');
    end if;
    begin
      update public.catalogue_items
         set name = v_name, fabric = p_fabric, colours = v_colours, zari = p_zari, border = v_border, occasions = v_occ, price_band = p_price_band,
             stock_status = p_stock_status, active = p_active, updated_by = v_uid, updated_at = now(),
             price_paise = case when p_change_price then p_price_paise else price_paise end
       where id = p_item_id returning * into m;
    exception when check_violation then
      perform app.catalogue_error('invalid');
    end;
  end if;
  return jsonb_build_object('id', m.id, 'active', m.active, 'created', v_created);
end;
$$;

create or replace function public.catalogue_quantity_set(p_tenant_id uuid, p_item_id uuid, p_quantity integer) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  m public.catalogue_items;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_quantity is not null and p_quantity not between 0 and 1000000 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  update public.catalogue_items x
     set quantity = p_quantity, updated_by = auth.uid(),
         stock_status = case when p_quantity = 0 then 'out_of_stock'
                             when p_quantity > 0 and x.quantity = 0 and x.stock_status = 'out_of_stock' then case when x.made_to_order_before then 'made_to_order' else 'in_stock' end
                             else x.stock_status end
   where x.tenant_id = p_tenant_id and x.id = p_item_id returning * into m;
  if not found then
    raise exception 'not found' using errcode = 'P0002';
  end if;
  return app.catalogue_item_json(m);
end;
$$;
