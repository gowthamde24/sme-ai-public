-- Quotes follow the prices the shop sets (owner-approved scope GST-AND-QUOTES, part 2, 28 Dec 2026). Lists (sell_list rows and their from / up-to ranges) are NOT in the
-- quote store in this part: a list row's price and a list's GST answer write no quote price list and are never named in quotes_missing.
-- B. THE QUOTE STORE FOLLOWS THE ITEMS.
--    * public.price_item_links (tenant, kind 'catalogue' | 'entry', item_id, product_id): which product of the quote store stands for which catalogue item or "What you
--      sell" entry; one link per item and one per product; RLS enabled and forced, every member reads (app.my_tenant_ids), no client writes (only app.quote_prices_follow).
--      The first time an item is quote-ready a product is made for it: sku 'ITEM-' || the first 8 hex of the item id (the whole id when those are taken), name = the item's
--      name, unit = the item's selling unit when it is a quote unit (a material's bag, box, sq ft ...) and the business type allows it, else piece.
--    * ONE GST RULE, app.gst_kind(gst_bps, gst_included): 'none' (gst_bps 0, "we do not charge GST", whatever gst_included says), 'included' (gst_included true),
--      'extra' (gst_included false and gst_bps > 0), 'not_answered' (both null), 'unclear' (anything else). Quote readiness, public.prices_gst_summary and the price
--      reply reader (app.price_reply_sources, patched exact-once with no change of behaviour) all use it, so they can never differ.
--    * QUOTE-READY: a price AND min_qty AND a GST answer with a rate: 'none' (tax_bps 0, tax_included = gst_included or false), 'included' with gst_bps, or 'extra'
--      (998869; a NULL is "not said" and is never defaulted). Missing: 'gst' (no rate), 'gst_included' (a rate above 0 without the answer), 'min_qty', 'price', 'price_from' (a service priced
--      "from": not an exact price, never quoted). A removed entry leaves. A price above
--      Rs 10,00,000 cannot be in the quote store (price_list_items.unit_price_paise): it stays in quotes_missing as 'price_too_high', never dropped silently.
--    * A shop's own price list (CSV import, its own products and SKUs) stays: every new version copies its rows. A linked item always gets its OWN product (sku ITEM-...),
--      even when a product of the same name exists: nothing is merged by name, the two are separate rows of the version (a person picks which one a quote line means).
--    * app.quote_prices_follow(tenant, items[{kind, id}], actor): ONE new price_list_version of the shop's price list (the oldest one; 'Prices' is made when there is none) that
--      copies every row of the latest version (breaks included) and applies the items of the call: a linked quote-ready item gets unit_price_paise = its price,
--      minimum_order_quantity = min_qty, tax_bps = gst_bps and the NEW column price_list_items.tax_included = gst_included; a linked item that is not quote-ready any more
--      leaves (the last one too: the version may be EMPTY, so the old price never stays quotable). The version in force today gets a copy effective TODAY, and every
--    later-dated version (a list typed for 8 January) gets a copy with the same date, so today's price counts today and the later list keeps the newer linked
--    prices. Rows of linked products carry price_list_items.from_item true and are never a source for what the assistant tells (app.phone_exact_prices and the
--    assistant's find_price leave them out: the item's own row with its own flags is the source). content_sha256 = app.quote_content_hash of app.quote_price_version_normalised (which
--      now carries tax_included only where it is true, so every existing version normalises and hashes exactly as before). Nothing changes for the quote store: no version.
--      No version either when the quote or catalogue module is off for the business or past 1000 rows.
--      Called by public.prices_set and public.price_quote_fields_set after a successful save, by public.prices_gst_shop (apply, not preview) with the rows it changed
--      (ONE version for the whole answer), by public.catalogue_price_undo (the undone price follows; its answer stays the item), and by the item, product and material
--      pages after a changed price (public.catalogue_item_save, catalogue_product_save, catalogue_material_save). Every call takes the version lock of
--      app.quote_create_price_version, so two saves at once write version N+1 and N+2, one after the other, and the second copies the first's rows.
--    * Their answers: quotes_updated true when a version was written; quotes_missing [{kind, id, missing: ['gst', 'gst_included', 'min_qty', 'price' | 'price_too_high']}]
--      for the catalogue items and entries of the call that are not quote-ready; when no version is written, quotes_reason (a closed code, never silent):
--      'quotes_off' (the quotes or catalogue module is off), 'none_ready' (no item of the call is in or comes into the quote store), 'unchanged' (the store already
--      says this), 'too_many_rows' (more than 1000 rows). The save itself has succeeded in every case.
--      Every rule of the calling functions is kept.
--    * Every way a price is written or removed (review F2): prices_set, price_quote_fields_set, prices_gst_shop, catalogue_item_save / product / material saves (the
--      assistant's price actions save through them), catalogue_price_undo, sell_entry_put and sell_entry_remove (patched here: a changed entry and a removed one follow)
--      follow into a version. The price-list FILE import (app.quote_create_price_version, patched): ONE PRICE, ONE PLACE: a linked product's row is always the item's
--      own (price, GST, included, minimum); a file row for a linked product is not used and is answered in kept_from_items [{name, sku, file_price_paise,
--      kept_price_paise (null when the item is not quotable)}]; the rest of the file is imported. A price below 1 paisa (a free class) is missing 'price' for quotes:
--      the save succeeds and a linked row leaves. NOT the quote store (documented, pgTAP 518): list rows and lists (sell_list_* writes, the commerce catalogue import into a list),
--      stock and quantity (catalogue_stock_apply, catalogue_quantity_set), photos, categories, the catalogue's active / shown switch (a hidden item is still quotable:
--      quoting is the Owner's own act), and nothing deletes a catalogue item.
--    * A quote keeps its pinned price_list_version for ever (versions are immutable): a sent or saved quote never changes; a new quote uses the newest version.
-- C. QUOTES FOR PRICES THAT INCLUDE GST (engine 1.1.0 is unchanged: it has tax_mode 'inclusive', line net = round(gross / (1 + rate)), tax = gross - net).
--    * app.quote_build (patched): when every line of the quote with a rate above 0 comes from a row with tax_included true (a 0% line fits both modes), the request's policy says tax_mode 'inclusive' and the database's own
--      figures are the engine's inclusive ones (lines and the courier fee); a quote whose lines mix rows with and without GST is refused, SQLSTATE SM219 ("One quote cannot
--      mix prices with and without GST."). Every other quote is built exactly as before (exclusive, the policy's tax_mode).
--    * public.create_quote_draft (patched): a line's net is the build's net (the line subtotal for an exclusive quote, as before); the quote_lines CHECK lets an inclusive line
--      have gross = subtotal (net + tax = gross is still required; every existing row passes both forms).
-- E. The product and material pages save a changed price through app.price_apply (998867), like the item page: a new item keeps its first price in the insert.
-- F. public.prices_gst_summary(tenant): a READ of the shop's GST answers, derived from the rows (nothing stored), the Owner or an Admin (no second factor for reading).
--    Over the catalogue items, the entries (not removed, not a price-list entry) and the live lists with a live price column (lists of people excluded), as
--    public.prices_gst_shop counts them: {included (gst_included true), extra (gst_included false and gst_bps > 0), none (gst_bps 0), not_answered (both null),
--    unclear (anything else), answer}. answer = {kind: included | extra | none, gst_bps} when every answered row (all but not_answered) gives the same answer (extra: the
--    same rate too; included: gst_bps is the one rate they share, else null; none: 0), else null (also when nothing is answered).
-- WAY BACK (a new migration): restore app.price_reply_sources, public.prices_gst_shop and public.catalogue_price_undo from their present texts; drop public.prices_gst_summary
-- and app.gst_kind; put the inline price lines back into catalogue_product_save / catalogue_material_save and drop their price_apply and follow blocks; drop the
-- follow line of catalogue_item_save; put the answers of prices_set ('quotes_updated', false, no quotes_missing) and price_quote_fields_set back; take the two patches of
-- create_quote_draft and quote_build and the tax_included part of quote_price_version_normalised back (only while no quote is inclusive: an inclusive quote's lines need the
-- wider CHECK); restore the quote_lines CHECK; drop app.quote_prices_follow and public.price_item_links (the automatic products and the versions stay: they are quote history);
-- drop price_list_items.tax_included only when no version holds a true (those versions would hash differently).
set local lock_timeout = '5s';

-- B. the store ---------------------------------------------------------------------------------------------------------------------------------------------------
alter table public.price_list_items add column tax_included boolean;
-- the rows of products that stand for a catalogue item or entry (a price_item_links row): the quote store's copy, NEVER a source for what the assistant tells
-- (the item's own row with its own flags is; review F1). Set by app.quote_prices_follow and the price-list import; every row before 998870 is false.
alter table public.price_list_items add column from_item boolean not null default false;
comment on column public.price_list_items.from_item is 'SAFE: true = the row follows a catalogue item or entry (998870); the assistant''s readers leave it out. CLEAN-EXEMPT: a yes/no';
-- a version may be EMPTY when the follow step takes the last quotable price out (the old one must not stay quotable); a file import still needs 1 to 1000 rows
alter table public.price_list_versions drop constraint price_list_versions_item_count_check;
alter table public.price_list_versions add constraint price_list_versions_item_count_check check (item_count between 0 and 1000);
comment on column public.price_list_items.tax_included is 'SAFE: true = the unit price includes GST (the item''s gst_included, 998870); null or false = GST is added on top, as every row before 998870. CLEAN-EXEMPT: a yes/no';

create table public.price_item_links (
  id         uuid primary key default gen_random_uuid(),
  tenant_id  uuid not null references public.tenants (id) on delete restrict,
  kind       text not null check (kind in ('catalogue', 'entry')),
  item_id    uuid not null,
  product_id uuid not null,
  created_by uuid,
  created_at timestamptz not null default now(),
  unique (tenant_id, id),
  unique (tenant_id, kind, item_id),
  unique (tenant_id, product_id),
  foreign key (tenant_id, product_id) references public.products (tenant_id, id)
);
comment on table public.price_item_links is 'SAFE: which quote-store product stands for which catalogue item or "What you sell" entry (998870). Ids only; written only by app.quote_prices_follow.';
comment on column public.price_item_links.kind is 'SAFE: catalogue or entry. CLEAN-EXEMPT: a closed list enforced by a CHECK';
alter table public.price_item_links enable row level security;
alter table public.price_item_links force row level security;
revoke all on public.price_item_links from public, anon, authenticated, service_role;
create policy price_item_links_select on public.price_item_links for select to authenticated using (tenant_id = any (((select app.my_tenant_ids()))::uuid[]));
grant select on public.price_item_links to authenticated;
create trigger price_item_links_forbid_tenant_id_change before update on public.price_item_links for each row execute function app.forbid_tenant_id_change();
create trigger price_item_links_guard_immutable before update on public.price_item_links for each row execute function app.guard_immutable_record();   -- a link never changes
create trigger audit_price_item_links after insert or update or delete on public.price_item_links for each row execute function app.audit_row_change('price_item_link');

-- the one GST rule (the price replies' of 998869): rate 0 is "no GST" whatever gst_included says
create function app.gst_kind(p_gst_bps integer, p_gst_included boolean) returns text
language sql
immutable
set search_path = ''
as $$
  select case when p_gst_bps = 0 then 'none' when p_gst_included then 'included' when p_gst_included is false and p_gst_bps > 0 then 'extra'
              when p_gst_included is null and p_gst_bps is null then 'not_answered' else 'unclear' end
$$;
revoke all on function app.gst_kind(integer, boolean) from public, anon, authenticated, service_role;

create function app.quote_prices_follow(p_tenant uuid, p_items jsonb, p_actor uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  r         record;
  v_name    text;
  v_price   bigint;
  v_bps     integer;
  v_inc     boolean;
  v_min     integer;
  v_unit    text;
  v_kind    text;
  v_gone    boolean;
  v_from    boolean;
  v_miss    text[];
  v_missing jsonb := '[]'::jsonb;
  v_store   boolean;
  v_prod    uuid;
  v_sku     text;
  v_touch   uuid[] := '{}';
  v_ready   jsonb := '[]'::jsonb;
  v_list    uuid;
  b         record;
  v_why     text;
  v_wrote   boolean := false;
  v_no      integer;
  v_rows    jsonb;
  v_norm    jsonb;
  v_version uuid;
  v_item    uuid;
  e         jsonb;
begin
  v_store := app.module_enabled(p_tenant, 'quotes') and app.module_enabled(p_tenant, 'catalogue');
  if v_store then
    perform pg_advisory_xact_lock(hashtextextended('quote_ref:price:' || p_tenant::text, 0));   -- the lock of app.quote_create_price_version: one writer of versions at a time
  end if;
  for r in select distinct x ->> 'kind' as kind, (x ->> 'id')::uuid as id from jsonb_array_elements(coalesce(p_items, '[]'::jsonb)) x
            where x ->> 'kind' in ('catalogue', 'entry') order by 1, 2 loop
    v_name := null; v_price := null; v_bps := null; v_inc := null; v_min := null; v_unit := 'piece'; v_gone := false; v_from := false;
    if r.kind = 'catalogue' then
      select i.name, i.price_paise, i.gst_bps, i.gst_included, i.min_qty,
             case when i.sell_unit in (select unnest(enum_range(null::public.quote_sale_unit))::text) then i.sell_unit else 'piece' end
        into v_name, v_price, v_bps, v_inc, v_min, v_unit
        from public.catalogue_items i where i.tenant_id = p_tenant and i.id = r.id;
    else
      select e2.name, case when (case e2.style when 'courses' then e2.data ->> 'fee_paise' else e2.data ->> 'price_paise' end) ~ '^[0-9]{1,15}$'
                           then (case e2.style when 'courses' then e2.data ->> 'fee_paise' else e2.data ->> 'price_paise' end)::bigint end,
             e2.gst_bps, e2.gst_included, e2.min_qty, e2.removed_at is not null,
             e2.style = 'services' and coalesce((e2.data ->> 'price_from')::boolean, false)
        into v_name, v_price, v_bps, v_inc, v_min, v_gone, v_from
        from public.sell_entries e2 where e2.tenant_id = p_tenant and e2.id = r.id and e2.style <> 'pricelist';
    end if;
    continue when v_name is null;   -- not this shop's, or a price-list entry: the calling save has refused it already
    v_kind := app.gst_kind(v_bps, v_inc);
    v_miss := array_remove(array[case when v_bps is null then 'gst' end, case when v_kind in ('not_answered', 'unclear') and v_inc is null then 'gst_included' end,
                                 case when v_min is null then 'min_qty' end,
                                 case when v_price is null or v_price < 1 then 'price' when v_price > 100000000 then 'price_too_high' when v_from then 'price_from' end], null);
    v_inc := case when v_kind = 'none' then coalesce(v_inc, false) else v_inc end;   -- rate 0: no GST to include or add
    if v_gone then
      v_miss := array['removed'];   -- a removed entry leaves the quote store; it is not named as missing
    elsif cardinality(v_miss) > 0 then
      v_missing := v_missing || jsonb_build_array(jsonb_build_object('kind', r.kind, 'id', r.id, 'missing', to_jsonb(v_miss)));
    end if;
    continue when not v_store;
    select l.product_id into v_prod from public.price_item_links l where l.tenant_id = p_tenant and l.kind = r.kind and l.item_id = r.id;
    if v_prod is null and cardinality(v_miss) = 0 then
      -- the first time this item is quote-ready: its own product (the sku names the item; the whole id when the short one is taken)
      v_sku := 'ITEM-' || left(r.id::text, 8);
      if exists (select 1 from public.products p where p.tenant_id = p_tenant and p.sku = v_sku) then
        v_sku := 'ITEM-' || replace(r.id::text, '-', '');
      end if;
      v_prod := gen_random_uuid();
      insert into public.products (id, tenant_id, sku, name, unit, created_by)
      values (v_prod, p_tenant, v_sku, v_name,
              case when exists (select 1 from packs.workspace_pack w join packs.pack_versions pv on pv.code = w.pack_code and pv.version = w.pack_version
                                 where w.tenant_id = p_tenant and not pv.is_default and not (pv.manifest -> 'units') ? v_unit) then null else v_unit end,
              p_actor);
      insert into public.price_item_links (tenant_id, kind, item_id, product_id, created_by) values (p_tenant, r.kind, r.id, v_prod, p_actor);
    end if;
    continue when v_prod is null;   -- never linked and not ready: nothing in the store to change
    v_touch := v_touch || v_prod;
    if cardinality(v_miss) = 0 then
      v_ready := v_ready || jsonb_build_array(jsonb_build_object(
        'product_id', v_prod, 'sku', (select p.sku from public.products p where p.tenant_id = p_tenant and p.id = v_prod), 'name', v_name, 'sale_unit', v_unit,
        'unit_price_paise', v_price, 'minimum_order_quantity', v_min, 'tax_bps', v_bps, 'tax_included', v_inc, 'breaks', '[]'::jsonb));
    end if;
  end loop;
  if not v_store or cardinality(v_touch) = 0 then
    return jsonb_build_object('quotes_updated', false, 'quotes_missing', v_missing, 'quotes_reason', case when v_store then 'none_ready' else 'quotes_off' end);
  end if;

  -- THE VERSIONS TO FOLLOW (F4 of the review): the version in force today and the newest version of every LATER date (a list typed for 8 January). Each gets a copy
  -- with the change: the copy of today's is effective TODAY, the copy of a later one keeps its date, so today's price counts today and the later list still starts
  -- on its date with the newer linked prices in it.
  for b in
    select x.id, x.price_list_id, x.effective_from from (
      (select v.id, v.price_list_id, v.effective_from from public.price_list_versions v
        where v.tenant_id = p_tenant and v.effective_from <= app.quote_today() order by v.effective_from desc, v.version_no desc limit 1)
      union all
      (select distinct on (v.effective_from) v.id, v.price_list_id, v.effective_from from public.price_list_versions v
        where v.tenant_id = p_tenant and v.effective_from > app.quote_today() order by v.effective_from, v.version_no desc)
      union all
      (select null::uuid, null::uuid, app.quote_today() where not exists (select 1 from public.price_list_versions v where v.tenant_id = p_tenant and v.effective_from <= app.quote_today()))
    ) x order by x.effective_from
  loop
    -- the new rows: every row of the base except the touched products, then the touched ones that are quote-ready (a sku another kept row holds is left out)
    select coalesce(jsonb_agg(jsonb_build_object(
             'product_id', i.product_id, 'sku', i.sku, 'name', i.name, 'sale_unit', i.sale_unit, 'unit_price_paise', i.unit_price_paise,
             'minimum_order_quantity', i.minimum_order_quantity, 'tax_bps', i.tax_bps, 'tax_included', i.tax_included,
             'breaks', coalesce((select jsonb_agg(jsonb_build_object('min_qty', bk.min_qty, 'unit_price_paise', bk.unit_price_paise) order by bk.min_qty)
                                   from public.price_list_breaks bk where bk.tenant_id = i.tenant_id and bk.item_id = i.id), '[]'::jsonb))), '[]'::jsonb)
      into v_rows
      from public.price_list_items i where i.tenant_id = p_tenant and i.version_id = b.id and i.product_id <> all (v_touch);
    select v_rows || coalesce(jsonb_agg(x), '[]'::jsonb) into v_rows
      from jsonb_array_elements(v_ready) x where not exists (select 1 from jsonb_array_elements(v_rows) k where k ->> 'sku' = x ->> 'sku');
    -- normalised exactly as app.quote_price_version_normalised reads a stored version
    select coalesce(jsonb_agg(jsonb_build_object('product_id', (x ->> 'product_id')::uuid, 'sku', x ->> 'sku', 'sale_unit', x ->> 'sale_unit',
                                                 'unit_price_paise', (x ->> 'unit_price_paise')::bigint, 'minimum_order_quantity', (x ->> 'minimum_order_quantity')::integer,
                                                 'tax_bps', (x ->> 'tax_bps')::integer, 'breaks', x -> 'breaks')
                              || case when (x ->> 'tax_included')::boolean then jsonb_build_object('tax_included', true) else '{}'::jsonb end
                              order by (x ->> 'sku') collate "C"), '[]'::jsonb)
      into v_norm from jsonb_array_elements(v_rows) x;
    if (b.id is not null and v_norm = app.quote_price_version_normalised(p_tenant, b.id)) or (b.id is null and jsonb_array_length(v_rows) = 0) then
      continue;   -- nothing changes for this version
    end if;
    if jsonb_array_length(v_rows) > 1000 then
      v_why := 'too_many_rows';   -- a version holds at most 1000 rows
      continue;
    end if;
    -- an EMPTY version is written when the last quotable price leaves (the old one must not stay quotable): a quote of it finds no row and is refused (SM217)
    v_list := b.price_list_id;
    if v_list is null then
      select pl.id into v_list from public.price_lists pl where pl.tenant_id = p_tenant order by pl.created_at, pl.id limit 1;
    end if;
    if v_list is null then
      v_list := gen_random_uuid();
      insert into public.price_lists (id, tenant_id, name, created_by) values (v_list, p_tenant, 'Prices', p_actor);
    end if;
    select coalesce(max(v.version_no), 0) + 1 into v_no from public.price_list_versions v where v.tenant_id = p_tenant and v.price_list_id = v_list;
    v_version := gen_random_uuid();
    insert into public.price_list_versions (id, tenant_id, price_list_id, version_no, effective_from, item_count, content_sha256, created_by)
    values (v_version, p_tenant, v_list, v_no, greatest(b.effective_from, app.quote_today()), jsonb_array_length(v_rows), app.quote_content_hash(v_norm), p_actor);
    for e in select x from jsonb_array_elements(v_rows) x loop
      v_item := gen_random_uuid();
      insert into public.price_list_items (id, tenant_id, version_id, product_id, sku, name, sale_unit, unit_price_paise, minimum_order_quantity, tax_bps, tax_included, from_item, created_by)
      values (v_item, p_tenant, v_version, (e ->> 'product_id')::uuid, e ->> 'sku', e ->> 'name', (e ->> 'sale_unit')::public.quote_sale_unit, (e ->> 'unit_price_paise')::bigint,
              (e ->> 'minimum_order_quantity')::integer, (e ->> 'tax_bps')::integer, (e ->> 'tax_included')::boolean,
              exists (select 1 from public.price_item_links k where k.tenant_id = p_tenant and k.product_id = (e ->> 'product_id')::uuid), p_actor);
      insert into public.price_list_breaks (tenant_id, item_id, min_qty, unit_price_paise, created_by)
      select p_tenant, v_item, (bk ->> 'min_qty')::integer, (bk ->> 'unit_price_paise')::bigint, p_actor from jsonb_array_elements(e -> 'breaks') bk;
    end loop;
    v_wrote := true;
  end loop;
  if v_wrote then
    return jsonb_build_object('quotes_updated', true, 'quotes_missing', v_missing);
  end if;
  return jsonb_build_object('quotes_updated', false, 'quotes_missing', v_missing, 'quotes_reason', coalesce(v_why, 'unchanged'));
end;
$$;
revoke all on function app.quote_prices_follow(uuid, jsonb, uuid) from public, anon, authenticated, service_role;

-- F. the shop's GST answers, read --------------------------------------------------------------------------------------------------------------------------------
create function public.prices_gst_summary(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_out jsonb;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.catalogue_error('deny');
  end if;
  with r as (
    select i.gst_included as inc, i.gst_bps as bps from public.catalogue_items i where i.tenant_id = p_tenant_id
    union all
    select e.gst_included, e.gst_bps from public.sell_entries e where e.tenant_id = p_tenant_id and e.removed_at is null and e.style <> 'pricelist'
    union all
    select l.gst_included, l.gst_bps from public.sell_lists l
     where l.tenant_id = p_tenant_id and l.removed_at is null and l.id <> all ((select app.sell_people_lists(p_tenant_id))::uuid[])
       and exists (select 1 from public.sell_list_columns c where c.tenant_id = l.tenant_id and c.list_id = l.id and c.removed_at is null and c.role = 'price')
  ), k as (
    -- the same three answers as the price replies (998869): rate 0 is "no GST" whatever gst_included says
    select app.gst_kind(bps, inc) as kind, bps
      from r
  )
  select jsonb_build_object(
           'included', count(*) filter (where kind = 'included'), 'extra', count(*) filter (where kind = 'extra'), 'none', count(*) filter (where kind = 'none'),
           'not_answered', count(*) filter (where kind = 'not_answered'), 'unclear', count(*) filter (where kind = 'unclear'),
           'answer', case when count(*) filter (where kind <> 'not_answered') = 0 or count(distinct kind) filter (where kind <> 'not_answered') <> 1
                            or bool_or(kind = 'unclear') then null
                          when bool_or(kind = 'extra') then
                            case when count(distinct bps) filter (where kind = 'extra') = 1 then jsonb_build_object('kind', 'extra', 'gst_bps', min(bps) filter (where kind = 'extra')) end
                          when bool_or(kind = 'none') then jsonb_build_object('kind', 'none', 'gst_bps', 0)
                          else jsonb_build_object('kind', 'included', 'gst_bps',
                                 case when count(distinct coalesce(bps, -1)) filter (where kind = 'included') = 1 then min(bps) filter (where kind = 'included') end) end)
    into v_out from k;
  return v_out;
end;
$$;
revoke all on function public.prices_gst_summary(uuid) from public, anon;
grant execute on function public.prices_gst_summary(uuid) to authenticated;
comment on function public.prices_gst_summary(uuid) is 'The shop''s GST answers, read (998870): counts of included / extra / none / not answered / unclear over the catalogue items, entries and lists with prices, and the one answer every answered row agrees on (else null). Owner or Admin.';

-- every patch below replaces a text that must stand exactly once in the function's present definition, else the migration stops
do $do$
declare
  r record;
  v_def text;
begin
  for r in select * from (values
    -- the normalised content carries tax_included only where it is true: every existing version reads (and hashes) exactly as before
    (1, 'app.quote_price_version_normalised(uuid,uuid)',
     $a$from public.price_list_breaks b where b.tenant_id = i.tenant_id and b.item_id = i.id), '[]'::jsonb)) as item$a$,
     $b$from public.price_list_breaks b where b.tenant_id = i.tenant_id and b.item_id = i.id), '[]'::jsonb))
           || case when i.tax_included then jsonb_build_object('tax_included', true) else '{}'::jsonb end as item$b$),
    -- B: the two saves' answers
    (2, 'public.prices_set(uuid,uuid,jsonb)', $a$  v_out    jsonb;
begin$a$, $b$  v_out    jsonb;
  v_q      jsonb;
begin$b$),
    (3, 'public.prices_set(uuid,uuid,jsonb)',
     $a$  v_out := jsonb_build_object('request_id', p_request_id, 'replayed', false, 'quotes_updated', false, 'ok', true, 'items', v_rows);$a$,
     $b$  v_q := app.quote_prices_follow(p_tenant_id, v_rows, v_uid);   -- 998870: the quote store follows the saved prices
  v_out := jsonb_build_object('request_id', p_request_id, 'replayed', false, 'ok', true, 'items', v_rows) || v_q;   -- quotes_updated, quotes_missing, quotes_reason$b$),
    (4, 'public.price_quote_fields_set(uuid,uuid,jsonb)', $a$  v_out    jsonb;
begin$a$, $b$  v_out    jsonb;
  v_q      jsonb;
begin$b$),
    (5, 'public.price_quote_fields_set(uuid,uuid,jsonb)',
     $a$  v_out := jsonb_build_object('request_id', p_request_id, 'replayed', false, 'ok', true, 'items', v_rows);$a$,
     $b$  v_q := app.quote_prices_follow(p_tenant_id, v_rows, v_uid);   -- 998870: the quote store follows GST, GST included and the minimum quantity
  v_out := jsonb_build_object('request_id', p_request_id, 'replayed', false, 'ok', true, 'items', v_rows) || v_q;   -- quotes_updated, quotes_missing, quotes_reason$b$),
    (6, 'public.price_quote_fields_set(uuid,uuid,jsonb)',
     $a$    return jsonb_build_object('request_id', p_request_id, 'replayed', false, 'ok', false,$a$,
     $b$    return jsonb_build_object('request_id', p_request_id, 'replayed', false, 'quotes_updated', false, 'ok', false,$b$),
    -- B: the item page's changed price
    (7, 'public.catalogue_item_save(uuid,uuid,text,text,text[],text,text,text[],text,text,boolean,bigint,boolean,boolean)',
     $a$    perform app.price_apply(p_tenant_id, 'catalogue', m.id, null, p_price_paise, v_uid);   -- 998867: the one price write
  end if;
$a$,
     $b$    perform app.price_apply(p_tenant_id, 'catalogue', m.id, null, p_price_paise, v_uid);   -- 998867: the one price write
  end if;
  if p_change_price and not v_created then perform app.quote_prices_follow(p_tenant_id, jsonb_build_array(jsonb_build_object('kind', 'catalogue', 'id', m.id)), v_uid); end if;   -- 998870: the quote store follows
$b$),
    -- E: the product page
    (8, 'public.catalogue_product_save(uuid,uuid,text,text,text[],text,text,boolean,bigint,boolean,boolean)',
     $a$             price_paise = case when p_change_price then p_price_paise else price_paise end,
$a$, ''),
    (9, 'public.catalogue_product_save(uuid,uuid,text,text,text[],text,text,boolean,bigint,boolean,boolean)',
     $a$  return jsonb_build_object('id', m.id, 'active', m.active, 'created', v_created);$a$,
     $b$  if p_change_price and not v_created then   -- 998870: a changed price goes through the one price write (a new item keeps its first price in the insert)
    begin
      perform app.price_apply(p_tenant_id, 'catalogue', m.id, null, p_price_paise, v_uid);
    exception when check_violation then
      perform app.catalogue_error('invalid');
    end;
    perform app.quote_prices_follow(p_tenant_id, jsonb_build_array(jsonb_build_object('kind', 'catalogue', 'id', m.id)), v_uid);
  end if;
  return jsonb_build_object('id', m.id, 'active', m.active, 'created', v_created);$b$),
    -- E: the material page
    (10, 'public.catalogue_material_save(uuid,uuid,text,text,text,text,boolean,bigint,boolean,boolean)',
     $a$price_paise = case when p_change_price then p_price_paise else price_paise end, assistant_may_tell$a$, $b$assistant_may_tell$b$),
    (11, 'public.catalogue_material_save(uuid,uuid,text,text,text,text,boolean,bigint,boolean,boolean)',
     $a$  return jsonb_build_object('id', m.id, 'active', m.active, 'created', v_created);$a$,
     $b$  if p_change_price and not v_created then   -- 998870: a changed price goes through the one price write (a new item keeps its first price in the insert)
    begin
      perform app.price_apply(p_tenant_id, 'catalogue', m.id, null, p_price_paise, v_uid);
    exception when check_violation then
      perform app.catalogue_error('invalid');
    end;
    perform app.quote_prices_follow(p_tenant_id, jsonb_build_array(jsonb_build_object('kind', 'catalogue', 'id', m.id)), v_uid);
  end if;
  return jsonb_build_object('id', m.id, 'active', m.active, 'created', v_created);$b$),
    -- C: quotes for prices that include GST
    (12, 'app.quote_build(uuid,uuid,date,text,uuid,uuid)', $a$  v_breaks jsonb;
begin$a$, $b$  v_breaks jsonb;
  v_incl   boolean := false;   -- 998870: every line's row includes GST: the engine's tax_mode 'inclusive'
  v_excl   boolean := false;
begin$b$),
    (13, 'app.quote_build(uuid,uuid,date,text,uuid,uuid)', $a$  v_mode := pol.rounding_mode::text;
$a$, $b$  v_mode := pol.rounding_mode::text;
  -- 998870: the rows of the quote's lines either all include GST (inclusive) or none does (exclusive, as before); a mix is refused
  -- a 0% row fits both modes and never makes a quote mixed (review)
  select coalesce(bool_or(i.tax_included is true and i.tax_bps > 0), false), coalesce(bool_or(i.tax_included is not true and i.tax_bps > 0), false) into v_incl, v_excl
    from public.requirement_line_picks p
    join public.price_list_items i on i.tenant_id = p.tenant_id and i.version_id = p_price_version and i.product_id = p.product_id
   where p.tenant_id = p_tenant and p.requirement_id = p_requirement
     and p.line_no in (select f.line_no from public.requirement_fields f where f.tenant_id = p_tenant and f.requirement_id = p_requirement and f.line_no is not null
                         and f.field_key in ('saree_type', 'quantity') and f.state in ('confirmed', 'corrected'));
  if v_incl and v_excl then
    raise exception 'One quote cannot mix prices with and without GST.' using errcode = 'SM219';
  end if;
$b$),
    (14, 'app.quote_build(uuid,uuid,date,text,uuid,uuid)', $a$    v_tax := app.quote_round(v_sub * it.tax_bps, 10000, v_mode);
    v_net := v_net + v_sub;
$a$, $b$    if v_incl then   -- 998870: the price includes GST: net = round(gross / (1 + rate)), tax = gross - net (the engine's tax.inclusive)
      v_tax := v_sub - app.quote_round(v_sub * 10000, 10000 + it.tax_bps, v_mode);
    else
      v_tax := app.quote_round(v_sub * it.tax_bps, 10000, v_mode);
    end if;
    v_net := v_net + v_sub - case when v_incl then v_tax else 0 end;
$b$),
    (15, 'app.quote_build(uuid,uuid,date,text,uuid,uuid)',
     $a$'line_subtotal', v_sub, 'discount', 0, 'net', v_sub, 'tax', v_tax, 'gross', v_sub + v_tax));$a$,
     $b$'line_subtotal', v_sub, 'discount', 0, 'net', v_sub - case when v_incl then v_tax else 0 end, 'tax', v_tax, 'gross', v_sub + case when v_incl then 0 else v_tax end));$b$),
    (16, 'app.quote_build(uuid,uuid,date,text,uuid,uuid)',
     $a$'subtotal', v_sub, 'tax', v_tax, 'tax_bps', it.tax_bps));$a$,
     $b$'subtotal', v_sub, 'tax', v_tax, 'tax_bps', it.tax_bps) || case when v_incl then jsonb_build_object('net', v_sub - v_tax) else '{}'::jsonb end);$b$),
    (17, 'app.quote_build(uuid,uuid,date,text,uuid,uuid)',
     $a$  v_stax  := app.quote_round(v_ship * pol.shipping_tax_bps, 10000, v_mode);$a$,
     $b$  if v_incl then   -- 998870: the fee includes GST as well (the engine's shipping.tax.inclusive)
    v_stax := v_ship - app.quote_round(v_ship * 10000, 10000 + pol.shipping_tax_bps, v_mode);
    v_ship := v_ship - v_stax;
  else
    v_stax  := app.quote_round(v_ship * pol.shipping_tax_bps, 10000, v_mode);
  end if;$b$),
    (18, 'app.quote_build(uuid,uuid,date,text,uuid,uuid)', $a$'tax_mode', pol.tax_mode::text,$a$, $b$'tax_mode', case when v_incl then 'inclusive' else pol.tax_mode::text end,$b$),
    (19, 'public.create_quote_draft(uuid,uuid,text,text,text,text,text)',
     $a$(l ->> 'subtotal')::bigint, (l ->> 'subtotal')::bigint, (l ->> 'tax')::bigint, (l ->> 'subtotal')::bigint + (l ->> 'tax')::bigint,$a$,
     $b$(l ->> 'subtotal')::bigint, coalesce((l ->> 'net')::bigint, (l ->> 'subtotal')::bigint), (l ->> 'tax')::bigint,
       coalesce((l ->> 'net')::bigint, (l ->> 'subtotal')::bigint) + (l ->> 'tax')::bigint,$b$),
    -- (1) the shop's one GST question follows too: ONE version for the rows it changed (the preview writes nothing)
    (20, 'public.prices_gst_shop(uuid,boolean,boolean,integer,boolean)', $a$  v_list_changed bigint := 0;
begin$a$, $b$  v_list_changed bigint := 0;
  v_follow jsonb := '[]'::jsonb;
  v_q      jsonb := '{}'::jsonb;
begin$b$),
    (21, 'public.prices_gst_shop(uuid,boolean,boolean,integer,boolean)',
     $a$    -- only the two GST fields: a minimum quantity (a wholesale price) is never touched by the shop's question
$a$, $b$    -- only the two GST fields: a minimum quantity (a wholesale price) is never touched by the shop's question
    -- 998870: the items and entries this answer changes (the same rows as the updates below), for the quote store
    select coalesce(jsonb_agg(x), '[]'::jsonb) into v_follow from (
      select jsonb_build_object('kind', 'catalogue', 'id', i.id) as x from public.catalogue_items i
       where i.tenant_id = p_tenant_id and (v_all or (i.gst_included is null and i.gst_bps is null)) and (i.gst_bps, i.gst_included) is distinct from (p_gst_bps, p_gst_included)
      union all
      select jsonb_build_object('kind', 'entry', 'id', e.id) from public.sell_entries e
       where e.tenant_id = p_tenant_id and e.removed_at is null and e.style <> 'pricelist' and (v_all or (e.gst_included is null and e.gst_bps is null))
         and (e.gst_bps, e.gst_included) is distinct from (p_gst_bps, p_gst_included)) f;
$b$),
    (22, 'public.prices_gst_shop(uuid,boolean,boolean,integer,boolean)', $a$    get diagnostics v_list_changed = row_count;
  end if;$a$, $b$    get diagnostics v_list_changed = row_count;
    v_q := app.quote_prices_follow(p_tenant_id, v_follow, v_uid);   -- 998870: one version for the whole answer
  end if;$b$),
    (23, 'public.prices_gst_shop(uuid,boolean,boolean,integer,boolean)',
     $a$else jsonb_build_object('changed', jsonb_build_object('catalogue', v_cat_changed, 'entries', v_ent_changed, 'lists', v_list_changed)) end;$a$,
     $b$else jsonb_build_object('changed', jsonb_build_object('catalogue', v_cat_changed, 'entries', v_ent_changed, 'lists', v_list_changed)) || v_q end;$b$),
    -- the 30-day price undo follows as well (its answer stays the item)
    (24, 'public.catalogue_price_undo(uuid,uuid)', $a$  return app.catalogue_item_json(v_cur);$a$,
     $b$  perform app.quote_prices_follow(p_tenant_id, jsonb_build_array(jsonb_build_object('kind', 'catalogue', 'id', p_item_id)), v_uid);   -- 998870: the quote store follows
  return app.catalogue_item_json(v_cur);$b$),
    -- (2) the price reply reader uses the one GST rule (no change of behaviour: the same five answers)
    (25, 'app.price_reply_sources(uuid)', $a$                when x1.gst_bps = 0 then 'none'                                -- "we do not charge GST"
                when x1.gst_included then 'included'
                when not x1.gst_included and x1.gst_bps > 0 then 'extra' end as gst,$a$,
     $b$                else nullif(nullif(app.gst_kind(x1.gst_bps, x1.gst_included), 'not_answered'), 'unclear') end as gst,   -- 998870: the one GST rule$b$),
    (26, 'app.price_reply_sources(uuid)', $a$                when x1.gst_bps = 0 or x1.gst_included or (not x1.gst_included and x1.gst_bps > 0) then null
                when x1.gst_included is null and x1.gst_bps is null then 'gst_not_said'
                else 'gst_unclear' end as own,$a$,
     $b$                else case app.gst_kind(x1.gst_bps, x1.gst_included) when 'not_answered' then 'gst_not_said' when 'unclear' then 'gst_unclear' end end as own,$b$),
    (27, 'app.price_reply_sources(uuid)', $a$when rg0.gst_bps = 0 then 'none' when rg0.gst_included then 'included'
                when not rg0.gst_included and rg0.gst_bps > 0 then 'extra' end as gst,$a$,
     $b$else nullif(nullif(app.gst_kind(rg0.gst_bps, rg0.gst_included), 'not_answered'), 'unclear') end as gst,   -- 998870: the one GST rule$b$),
    (28, 'app.price_reply_sources(uuid)', $a$                when rg0.gst_bps = 0 or rg0.gst_included or (not rg0.gst_included and rg0.gst_bps > 0) then null
                when rg0.gst_included is null and rg0.gst_bps is null then 'gst_not_said'
                else 'gst_unclear' end as own,$a$,
     $b$                else case app.gst_kind(rg0.gst_bps, rg0.gst_included) when 'not_answered' then 'gst_not_said' when 'unclear' then 'gst_unclear' end end as own,$b$),
    -- review F1: the quote store is never a new source for what the assistant tells: rows that follow an item stay out of the phone's exact prices
    (29, 'app.phone_exact_prices(uuid,integer)', $a$        from public.price_list_items i
       where i.tenant_id = p_tenant_id
$a$, $b$        from public.price_list_items i
       where i.tenant_id = p_tenant_id and not i.from_item   -- 998870: a linked item is told from its own row, with its own flags
$b$),
    -- review F3: the price-list file import keeps the linked rows (with tax_included) unless the file names their product or SKU
    (30, 'app.quote_create_price_version(uuid,uuid,date,jsonb)', $a$  v_item    uuid;
begin$a$, $b$  v_item    uuid;
  v_keep    jsonb;
  v_kept    jsonb := '[]'::jsonb;
  v_newest  uuid;
begin$b$),
    (31, 'app.quote_create_price_version(uuid,uuid,date,jsonb)', $a$  perform pg_advisory_xact_lock(hashtextextended('quote_ref:price:' || p_tenant::text, 0));
$a$, $b$  perform pg_advisory_xact_lock(hashtextextended('quote_ref:price:' || p_tenant::text, 0));
  -- 998870, ONE PRICE, ONE PLACE: a linked product's row is ALWAYS the item's own (price, GST, included, minimum) from the newest version; the file's row for it
  -- is not used and is answered in kept_from_items ("These prices come from What you sell. Change them there."); the rest of the file is imported
  select v.id into v_newest from public.price_list_versions v where v.tenant_id = p_tenant order by v.effective_from desc, v.version_no desc limit 1;
  select coalesce(jsonb_agg(jsonb_build_object('name', p.name, 'sku', p.sku, 'file_price_paise', (f ->> 'unit_price_paise')::bigint,
                                               'kept_price_paise', (select i.unit_price_paise from public.price_list_items i
                                                                     where i.tenant_id = p_tenant and i.version_id = v_newest and i.product_id = p.id and i.from_item))
                            order by p.sku), '[]'::jsonb)
    into v_kept
    from jsonb_array_elements(v_norm) f join public.products p on p.tenant_id = p_tenant and p.id = (f ->> 'product_id')::uuid
   where exists (select 1 from public.price_item_links k where k.tenant_id = p_tenant and k.product_id = p.id);
  select coalesce(jsonb_agg(f order by (f ->> 'sku') collate "C"), '[]'::jsonb) into v_norm
    from jsonb_array_elements(v_norm) f where not exists (select 1 from public.price_item_links k where k.tenant_id = p_tenant and k.product_id = (f ->> 'product_id')::uuid);
  select coalesce(jsonb_agg(jsonb_build_object('product_id', i.product_id, 'sku', i.sku, 'name', i.name, 'sale_unit', i.sale_unit, 'unit_price_paise', i.unit_price_paise,
                                               'minimum_order_quantity', i.minimum_order_quantity, 'tax_bps', i.tax_bps,
                                               'breaks', coalesce((select jsonb_agg(jsonb_build_object('min_qty', bk.min_qty, 'unit_price_paise', bk.unit_price_paise) order by bk.min_qty)
                                                                     from public.price_list_breaks bk where bk.tenant_id = i.tenant_id and bk.item_id = i.id), '[]'::jsonb))
                            || case when i.tax_included then jsonb_build_object('tax_included', true) else '{}'::jsonb end), '[]'::jsonb)
    into v_keep
    from public.price_list_items i
   where i.tenant_id = p_tenant and i.from_item and i.version_id = v_newest
     and not exists (select 1 from jsonb_array_elements(v_norm) f where f ->> 'sku' = i.sku);
  if jsonb_array_length(v_norm) + jsonb_array_length(v_keep) > 1000 then
    perform app.quote_error('value');
  end if;
  select coalesce(jsonb_agg(x order by (x ->> 'sku') collate "C"), '[]'::jsonb) into v_norm
    from jsonb_array_elements(v_norm || coalesce((select jsonb_agg(k - 'name') from jsonb_array_elements(v_keep) k), '[]'::jsonb)) x;
  v_hash := app.quote_content_hash(v_norm);
$b$),
    (32, 'app.quote_create_price_version(uuid,uuid,date,jsonb)', $a$    insert into public.price_list_items (id, tenant_id, version_id, product_id, sku, name, sale_unit, unit_price_paise, minimum_order_quantity, tax_bps)
    select v_item, p_tenant, v_version, (e ->> 'product_id')::uuid, e ->> 'sku', p.name, (e ->> 'sale_unit')::public.quote_sale_unit,
           (e ->> 'unit_price_paise')::bigint, (e ->> 'minimum_order_quantity')::int, (e ->> 'tax_bps')::int$a$,
     $b$    insert into public.price_list_items (id, tenant_id, version_id, product_id, sku, name, sale_unit, unit_price_paise, minimum_order_quantity, tax_bps, tax_included, from_item)
    select v_item, p_tenant, v_version, (e ->> 'product_id')::uuid, e ->> 'sku',
           coalesce((select k ->> 'name' from jsonb_array_elements(v_keep) k where k ->> 'product_id' = e ->> 'product_id'), p.name), (e ->> 'sale_unit')::public.quote_sale_unit,
           (e ->> 'unit_price_paise')::bigint, (e ->> 'minimum_order_quantity')::int, (e ->> 'tax_bps')::int, (e ->> 'tax_included')::boolean,
           exists (select 1 from public.price_item_links k where k.tenant_id = p_tenant and k.product_id = (e ->> 'product_id')::uuid)$b$),
    (35, 'app.quote_create_price_version(uuid,uuid,date,jsonb)', $a$                            'item_count', jsonb_array_length(v_norm), 'replayed', false);$a$,
     $b$                            'item_count', jsonb_array_length(v_norm), 'replayed', false, 'kept_from_items', v_kept);   -- 998870: the file rows the items' own prices replaced$b$),
    -- review F2: "What you sell" entries follow when saved and when removed
    (33, 'public.sell_entry_put(uuid,text,uuid,text,jsonb)', $a$  return jsonb_build_object('item', app.sell_item(e.id, e.name, e.data)$a$,
     $b$  if not v_created and p_style <> 'pricelist' then   -- 998870: a changed entry follows into the quote store (a new one has no GST answer yet)
    perform app.quote_prices_follow(p_tenant_id, jsonb_build_array(jsonb_build_object('kind', 'entry', 'id', e.id)), v_uid);
  end if;
  return jsonb_build_object('item', app.sell_item(e.id, e.name, e.data)$b$),
    (34, 'public.sell_entry_remove(uuid,text,uuid)', $a$  return jsonb_build_object('removed', true);$a$,
     $b$  if e.style <> 'pricelist' then   -- 998870: a removed entry leaves the quote store
    perform app.quote_prices_follow(p_tenant_id, jsonb_build_array(jsonb_build_object('kind', 'entry', 'id', p_id)), auth.uid());
  end if;
  return jsonb_build_object('removed', true);$b$)
  ) as t(n, f, v_old, v_new) order by t.n
  loop
    v_def := pg_get_functiondef(r.f::regprocedure);
    if (char_length(v_def) - char_length(replace(v_def, r.v_old, ''))) / char_length(r.v_old) <> 1 then
      raise exception '% does not read as this migration expects (%)', r.f, r.n;
    end if;
    execute replace(v_def, r.v_old, r.v_new);
  end loop;
end;
$do$;

-- C: an inclusive line's gross is its subtotal (net + tax = gross stays required)
alter table public.quote_lines drop constraint quote_lines_check;
alter table public.quote_lines add constraint quote_lines_check check (
  line_subtotal_paise = qty::bigint * unit_price_applied_paise and gross_paise = net_paise + tax_paise
  and (net_paise = line_subtotal_paise or gross_paise = line_subtotal_paise));
