-- A price list and a quote line keep the product's OWN selling unit (23 Dec 2026, api-web-mismatches case 16).
--
-- The type quote_sale_unit and packs.units have nine units since 20261122090000, but two functions still took only piece and set. A product sold by the bag, the box or the square foot could
-- therefore only be priced "per piece", and that wrong unit was told to customers. Both functions below are the newest bodies, word for word, with ONE line changed each: the unit must be a code
-- of packs.units (the closed list) instead of one of the two old words.
--   app.quote_create_price_version         (20261017090000): the unit of a price-list item
--   public.pick_requirement_line_product   (20261016090100): the unit a person picks; it must still be the price list's own unit, and in the same unit the customer's quantity cannot change
-- NOT changed: a missing unit is still a piece; any other word is still refused; the mapper's default unit (piece or set); saved price lists (they are immutable: the owner loads the file again).
-- Rights stay as they are (create or replace keeps them).

create or replace function app.quote_create_price_version(p_version_id uuid, p_tenant uuid, p_effective date, p_items jsonb) returns jsonb
language plpgsql
set search_path = ''
as $$
declare
  v_norm    jsonb := '[]'::jsonb;
  e         jsonb;
  b         jsonb;
  v_prod    public.products;
  v_seen    uuid[] := '{}';
  v_pid     uuid;
  v_moq     bigint;
  v_price   bigint;
  v_prev_q  bigint;
  v_prev_p  bigint;
  v_q       bigint;
  v_p       bigint;
  v_breaks  jsonb;
  v_unit    text;
  v_list    uuid;
  v_latest  date;
  v_no      integer;
  v_hash    text;
  v_exist   public.price_list_versions;
  v_version uuid;
  v_item    uuid;
begin
  if p_version_id is null or p_tenant is null or p_items is null or jsonb_typeof(p_items) <> 'array' or jsonb_array_length(p_items) not between 1 and 1000 then
    perform app.quote_error('invalid');
  end if;

  for e in select x from jsonb_array_elements(p_items) x loop
    if jsonb_typeof(e) <> 'object' or exists (select 1 from jsonb_object_keys(e) k
         where k <> all (array['product_id', 'sale_unit', 'unit_price_paise', 'minimum_order_quantity', 'tax_bps', 'breaks'])) then
      perform app.quote_error('invalid');
    end if;
    if jsonb_typeof(e -> 'product_id') <> 'string' or (e ->> 'product_id') !~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' then
      perform app.quote_error('invalid');
    end if;
    v_pid := (e ->> 'product_id')::uuid;
    if v_pid = any (v_seen) then
      perform app.quote_error('value');
    end if;
    v_seen := v_seen || v_pid;
    select * into v_prod from public.products p where p.tenant_id = p_tenant and p.id = v_pid and p.active and p.archived_at is null;
    if not found then
      perform app.quote_error('reference');
    end if;
    v_price := app.quote_int(e, 'unit_price_paise', 1, 100000000);
    v_moq   := app.quote_int(e, 'minimum_order_quantity', 1, 10000);
    perform app.quote_int(e, 'tax_bps', 0, 10000);
    v_unit := coalesce(app.quote_text(e, 'sale_unit', 1, 10, false), 'piece');
    if not exists (select 1 from packs.units u where u.code = v_unit) then
      perform app.quote_error('value');
    end if;

    -- breaks: at most 20, quantity strictly increasing and not below the minimum order quantity, price not increasing and not above the base price
    v_breaks := '[]'::jsonb;
    if e ? 'breaks' and jsonb_typeof(e -> 'breaks') <> 'null' then
      if jsonb_typeof(e -> 'breaks') <> 'array' or jsonb_array_length(e -> 'breaks') > 20 then
        perform app.quote_error('invalid');
      end if;
      v_prev_q := v_moq - 1;
      v_prev_p := v_price;
      for b in select x from jsonb_array_elements(e -> 'breaks') x loop
        if jsonb_typeof(b) <> 'object' or exists (select 1 from jsonb_object_keys(b) k where k <> all (array['min_qty', 'unit_price_paise'])) then
          perform app.quote_error('invalid');
        end if;
        v_q := app.quote_int(b, 'min_qty', 1, 10000);
        v_p := app.quote_int(b, 'unit_price_paise', 1, 100000000);
        if v_q <= v_prev_q or v_p > v_prev_p then
          perform app.quote_error('value');
        end if;
        v_prev_q := v_q;
        v_prev_p := v_p;
        v_breaks := v_breaks || jsonb_build_array(jsonb_build_object('min_qty', v_q, 'unit_price_paise', v_p));
      end loop;
    end if;

    v_norm := v_norm || jsonb_build_array(jsonb_build_object(
      'product_id', v_pid, 'sku', v_prod.sku, 'sale_unit', v_unit, 'unit_price_paise', v_price, 'minimum_order_quantity', v_moq,
      'tax_bps', (e ->> 'tax_bps')::int, 'breaks', v_breaks));
  end loop;
  select jsonb_agg(x order by (x ->> 'sku') collate "C") into v_norm from jsonb_array_elements(v_norm) x;
  v_hash := app.quote_content_hash(v_norm);

  -- one writer at a time per tenant and kind: version numbers and "not earlier than the latest" are race-free
  perform pg_advisory_xact_lock(hashtextextended('quote_ref:price:' || p_tenant::text, 0));

  select * into v_exist from public.price_list_versions v where v.id = p_version_id;
  if found then
    if v_exist.tenant_id = p_tenant and v_exist.content_sha256 = v_hash and v_exist.effective_from = p_effective then
      return jsonb_build_object('version_id', v_exist.id, 'version_no', v_exist.version_no, 'effective_from', v_exist.effective_from,
                                'content_sha256', v_exist.content_sha256, 'item_count', v_exist.item_count, 'replayed', true);
    end if;
    perform app.quote_error('conflict');   -- the same answer for another tenant's id and for other content under this tenant's own id
  end if;

  select pl.id into v_list from public.price_lists pl where pl.tenant_id = p_tenant order by pl.created_at, pl.id limit 1;
  if v_list is null then
    v_list := gen_random_uuid();
    insert into public.price_lists (id, tenant_id, name) values (v_list, p_tenant, 'Price list');
  end if;
  select max(v.effective_from), coalesce(max(v.version_no), 0) + 1 into v_latest, v_no from public.price_list_versions v where v.tenant_id = p_tenant and v.price_list_id = v_list;
  perform app.quote_check_effective(p_effective, v_latest);

  insert into public.price_list_versions (id, tenant_id, price_list_id, version_no, effective_from, item_count, content_sha256)
  values (p_version_id, p_tenant, v_list, v_no, p_effective, jsonb_array_length(v_norm), v_hash);
  v_version := p_version_id;
  for e in select x from jsonb_array_elements(v_norm) x loop
    v_item := gen_random_uuid();
    insert into public.price_list_items (id, tenant_id, version_id, product_id, sku, name, sale_unit, unit_price_paise, minimum_order_quantity, tax_bps)
    select v_item, p_tenant, v_version, (e ->> 'product_id')::uuid, e ->> 'sku', p.name, (e ->> 'sale_unit')::public.quote_sale_unit,
           (e ->> 'unit_price_paise')::bigint, (e ->> 'minimum_order_quantity')::int, (e ->> 'tax_bps')::int
      from public.products p where p.tenant_id = p_tenant and p.id = (e ->> 'product_id')::uuid;
    insert into public.price_list_breaks (tenant_id, item_id, min_qty, unit_price_paise)
    select p_tenant, v_item, (x ->> 'min_qty')::int, (x ->> 'unit_price_paise')::bigint from jsonb_array_elements(e -> 'breaks') x;
  end loop;
  return jsonb_build_object('version_id', v_version, 'version_no', v_no, 'effective_from', p_effective, 'content_sha256', v_hash,
                            'item_count', jsonb_array_length(v_norm), 'replayed', false);
end;
$$;

create or replace function public.pick_requirement_line_product(
  p_requirement_id uuid, p_line smallint, p_product_id uuid, p_qty integer, p_sale_unit text,
  p_source text default 'manual', p_suggestion_sha256 text default null
) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid  uuid := auth.uid();
  q      public.requirements;
  v_item public.price_list_items;
  v_ver  uuid;
  v_req_qty bigint;
  v_req_basis text;
  v_pick public.requirement_line_picks;
  v_id   uuid;
begin
  if v_uid is null or p_requirement_id is null then
    perform app.quote_deny();
  end if;
  select * into q from public.requirements x where x.id = p_requirement_id;
  if not found or not app.has_tenant_role(q.tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.quote_deny();
  end if;
  -- lock order: the enquiry row, then the requirement row
  perform 1 from public.enquiries e where e.tenant_id = q.tenant_id and e.id = q.enquiry_id for update;
  select * into q from public.requirements x where x.id = p_requirement_id for update;
  if not found then
    perform app.quote_deny();
  end if;
  if q.status <> 'confirmed' then
    perform app.quote_error('SM213');
  end if;
  if p_line is null or p_line not between 1 and 5 or p_product_id is null or p_qty is null or p_qty not between 1 and 10000
     or p_sale_unit is null or not exists (select 1 from packs.units u where u.code = p_sale_unit) or p_source is null or p_source <> all (array['manual', 'mapper_suggestion'])
     or (p_source = 'manual') <> (p_suggestion_sha256 is null) or (p_suggestion_sha256 is not null and p_suggestion_sha256 !~ '^[0-9a-f]{64}$') then
    perform app.quote_error('invalid');
  end if;
  -- the line must exist and be fully confirmed (a person settled its saree type and quantity)
  select f.value_int, f.basis into v_req_qty, v_req_basis from public.requirement_fields f
   where f.tenant_id = q.tenant_id and f.requirement_id = q.id and f.line_no = p_line and f.field_key = 'quantity' and f.state in ('confirmed', 'corrected');
  if not found or not exists (select 1 from public.requirement_fields f where f.tenant_id = q.tenant_id and f.requirement_id = q.id and f.line_no = p_line
                                and f.field_key = 'saree_type' and f.state in ('confirmed', 'corrected')) then
    perform app.quote_error('reference');
  end if;
  -- the product must be on the price list that is active today, in the unit the person says
  v_ver := app.quote_active_price_version(q.tenant_id, app.quote_today());
  select * into v_item from public.price_list_items i where i.tenant_id = q.tenant_id and i.version_id = v_ver and i.product_id = p_product_id;
  if v_item.id is null then
    perform app.quote_error('reference');
  end if;
  if v_item.sale_unit::text <> p_sale_unit then
    perform app.quote_error('value');
  end if;
  -- nothing silently changes the customer's quantity: in the SAME unit the quantity is the requirement's; in another unit a person enters the converted count
  if v_req_basis = p_sale_unit and p_qty <> v_req_qty then
    perform app.quote_error('value');
  end if;
  -- one product per line: two lines of the same product cannot be quoted in v1 (the engine takes one quantity per sku)
  if exists (select 1 from public.requirement_line_picks p where p.tenant_id = q.tenant_id and p.requirement_id = q.id and p.line_no <> p_line and p.product_id = p_product_id) then
    perform app.quote_error('value');
  end if;

  select * into v_pick from public.requirement_line_picks p where p.tenant_id = q.tenant_id and p.requirement_id = q.id and p.line_no = p_line;
  if found then
    if v_pick.product_id = p_product_id and v_pick.qty = p_qty and v_pick.sale_unit::text = p_sale_unit and v_pick.source::text = p_source
       and v_pick.suggestion_sha256 is not distinct from p_suggestion_sha256 and v_pick.decided_by = v_uid then
      return jsonb_build_object('pick_id', v_pick.id, 'requirement_id', q.id, 'line', p_line, 'product_id', p_product_id, 'qty', p_qty, 'sale_unit', p_sale_unit, 'replayed', true);
    end if;
    update public.requirement_line_picks x set product_id = p_product_id, qty = p_qty, sale_unit = p_sale_unit::public.quote_sale_unit,
           source = p_source::public.quote_pick_source, suggestion_sha256 = p_suggestion_sha256, decided_by = v_uid, decided_at = now()
     where x.id = v_pick.id;
    v_id := v_pick.id;
  else
    v_id := gen_random_uuid();
    insert into public.requirement_line_picks (id, tenant_id, requirement_id, line_no, product_id, qty, sale_unit, source, suggestion_sha256, decided_by)
    values (v_id, q.tenant_id, q.id, p_line, p_product_id, p_qty, p_sale_unit::public.quote_sale_unit, p_source::public.quote_pick_source, p_suggestion_sha256, v_uid);
  end if;
  return jsonb_build_object('pick_id', v_id, 'requirement_id', q.id, 'line', p_line, 'product_id', p_product_id, 'qty', p_qty, 'sale_unit', p_sale_unit, 'replayed', false);
end;
$$;
