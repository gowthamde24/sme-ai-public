-- A price RANGE in a sell list is said on a call as ONE line, "from Rs 500 up to Rs 1,00,000" (22 Dec 2026, Lakshmi Narasimha Silks: the list's lowest price reached the call as "the usual price"). Agreed with C2:
--   * a price column may now carry billing_period 'up_to' (next to 'from'); "Prices: from and up to" in the web makes a 'from' and an 'up_to' column, neither the quote default;
--   * a row with BOTH a 'from' and an 'up_to' cell (digits, > 0, from <= up to) becomes one range, in a NEW key of the phone pack, price_ranges (present only when there is one), so an older API never reads it as a
--     plain price while this migration is ahead of the API; a lone 'from' or a lone 'up_to' stays out, as a lone 'from' does today;
--   * an 'up_to' column is never an exact price (app.phone_exact_prices leaves it out like 'from').
-- No data is converted (labels are free text). Three PATCHES of live definitions (each stops unless its line is there exactly once) and one new reader. Way back: the reverse replaces; drop app.phone_price_ranges.

alter table public.sell_list_columns drop constraint sell_list_columns_billing_period_check;
alter table public.sell_list_columns add constraint sell_list_columns_billing_period_check check (billing_period in ('one_time', 'per_month', 'per_year', 'per_hour', 'per_day', 'per_unit', 'from', 'up_to'));
comment on column public.sell_list_columns.billing_period is 'SAFE: a closed word (one_time, per_month, per_year, per_hour, per_day, per_unit, from, up_to) on a price column. CLEAN-EXEMPT: closed CHECK list';

do $patch$
declare
  v_def text;
  v_old text;
begin
  -- 1. the column save accepts 'up_to'
  select pg_get_functiondef(p.oid) into v_def from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'sell_list_columns_put';
  v_old := $q$    if v_period is not null and v_period not in ('one_time', 'per_month', 'per_year', 'per_hour', 'per_day', 'per_unit', 'from') then$q$;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'sell_list_columns_put has changed: the up_to patch no longer fits';
  end if;
  execute replace(v_def, v_old, $q$    if v_period is not null and v_period not in ('one_time', 'per_month', 'per_year', 'per_hour', 'per_day', 'per_unit', 'from', 'up_to') then$q$);

  -- 2. an 'up_to' cell is never an exact price on a call
  v_def := pg_get_functiondef('app.phone_exact_prices(uuid, integer)'::regprocedure);
  v_old := $q$and c.role = 'price' and c.billing_period <> 'from'$q$;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'phone_exact_prices has changed: the up_to patch no longer fits';
  end if;
  execute replace(v_def, v_old, $q$and c.role = 'price' and c.billing_period not in ('from', 'up_to')$q$);
end;
$patch$;

-- the ranges of one business: rows of a list that HAS an 'up_to' column, whose 'from' cell is a whole amount > 0 (the first column of each kind, by its order): with an up-to cell (>= from) a full range, without one a
-- range with no top ("from Rs X"; review of 22 Dec: when an owner adds the up-to column to a list of exact prices, the rows without an up-to value must not silently vanish from calls); an up-to below the from is left
-- out, and a list with no 'up_to' column keeps today's rule (a lone 'from' stays out). In the lists' own order, rows by when they were added, at most p_limit.
create function app.phone_price_ranges(p_tenant_id uuid, p_limit integer) returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  select coalesce(jsonb_agg(jsonb_build_object('name', x.name, 'from_paise', x.lo, 'up_to_paise', x.hi) order by x.list_order, x.row_at, x.row_id), '[]'::jsonb)
    from (
      select r.name || coalesce(' (' || (r.cells ->> cat.key) || ')', '') as name, (r.cells ->> f.key)::bigint as lo,
             case when (r.cells ->> u.key) ~ '^[0-9]+$' then (r.cells ->> u.key)::bigint end as hi, l.sort_order as list_order, r.created_at as row_at, r.id as row_id
        from public.sell_list_rows r
        join public.sell_lists l on l.tenant_id = r.tenant_id and l.id = r.list_id and l.removed_at is null
        join lateral (select c.key from public.sell_list_columns c where c.tenant_id = r.tenant_id and c.list_id = r.list_id and c.removed_at is null and c.role = 'price' and c.billing_period = 'from' order by c.sort_order, c.id limit 1) f on true
        join lateral (select c.key from public.sell_list_columns c where c.tenant_id = r.tenant_id and c.list_id = r.list_id and c.removed_at is null and c.role = 'price' and c.billing_period = 'up_to' order by c.sort_order, c.id limit 1) u on true
        left join public.sell_list_columns cat on cat.tenant_id = r.tenant_id and cat.list_id = r.list_id and cat.removed_at is null and cat.role = 'category'
       where r.tenant_id = p_tenant_id and r.removed_at is null and r.active
         and (r.cells ->> f.key) ~ '^[0-9]+$' and (r.cells ->> f.key)::bigint > 0
         and (coalesce(r.cells ->> u.key, '') = '' or ((r.cells ->> u.key) ~ '^[0-9]+$' and (r.cells ->> u.key)::bigint >= (r.cells ->> f.key)::bigint))
       order by l.sort_order, r.created_at, r.id
       limit greatest(1, least(p_limit, 200))
    ) x
$$;
revoke all on function app.phone_price_ranges(uuid, integer) from public, anon, authenticated, service_role;
comment on function app.phone_price_ranges(uuid, integer) is 'The price ranges (a from cell, with or without an up-to cell, in a list that has an up-to column) of one business for the phone pack. Internal: called only by public.phone_fact_pack.';

-- 3. the phone pack carries them, as a new key present only when there is at least one range
do $patch$
declare
  v_def text := pg_get_functiondef('public.phone_fact_pack(uuid)'::regprocedure);
  v_old text := $q$'items', v_items, 'business_type', v_type);$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'phone_fact_pack has changed: the price-range patch no longer fits';
  end if;
  execute replace(v_def, v_old, $q$'items', v_items, 'business_type', v_type)
    || case when jsonb_array_length(app.phone_price_ranges(p_tenant_id, 40)) > 0 then jsonb_build_object('price_ranges', app.phone_price_ranges(p_tenant_id, 40)) else '{}'::jsonb end;$q$);
end;
$patch$;

-- 4. a shop whose list has only ranges is not told to "add a price list" (review of 22 Dec): the "needs prices" check and the knows counts count ranges too
do $patch$
declare
  v_def text;
  v_old text;
begin
  v_def := pg_get_functiondef((select p.oid from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'today_phone_needs_prices'));
  v_old := $q$and jsonb_array_length(app.phone_exact_prices(p_tenant, 1)) = 0$q$;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'today_phone_needs_prices has changed: the range patch no longer fits';
  end if;
  execute replace(v_def, v_old, $q$and jsonb_array_length(app.phone_exact_prices(p_tenant, 1)) = 0 and jsonb_array_length(app.phone_price_ranges(p_tenant, 1)) = 0$q$);

  v_def := pg_get_functiondef((select p.oid from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'phone_assistant_knows_counts'));
  v_old := $q$'price_rows', jsonb_array_length(app.phone_exact_prices(p_tenant_id, 1000)),$q$;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'phone_assistant_knows_counts has changed: the range patch no longer fits';
  end if;
  execute replace(v_def, v_old, $q$'price_rows', jsonb_array_length(app.phone_exact_prices(p_tenant_id, 1000)) + jsonb_array_length(app.phone_price_ranges(p_tenant_id, 200)),$q$);
end;
$patch$;
