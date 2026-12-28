-- One save for prices (owner, 28 Dec 2026: "one price, one place"; planner's smaller cut). What the Owner types on an item is the price, and one call writes it for many rows at once:
--   public.prices_set(tenant, request_id, items[{kind: catalogue | entry | list_row, id, column (list_row only: the price column's key), price_paise | null}]), 1 to 100 rows.
--   * The Owner only, with the second factor when the Owner turned one on (the rule of every price change today).
--   * ALL OR NOTHING: every row is checked first; if one is refused nothing is written and the answer says which row and why (ok false). A row whose price is already that one is
--     'unchanged'. null removes the price.
--   * REPEATABLE: the same request_id with the same rows answers the saved result again (replayed true); the same request_id with other rows is refused (invalid).
--   * Amounts: from Re 1; up to Rs 10 crore for a product item, an entry or a list row, up to Rs 10 lakh for the other catalogue items (the table's own limit).
--   * It touches ONLY the price: catalogue_items.price_paise, the entry's price_paise (services, properties) or fee_paise (courses), and the list row's cell of a price column.
--     A price-list ENTRY (rates by quantity) is refused here: its rates are a quote's, see 998867. Every write is audited by the tables' own audit triggers (catalogue_item.update
--     keeps the 30-day price undo working, as before).
--   * quotes_updated false: the quote store (price_list_items) is not written until 998867.
-- WAY BACK (a new migration): drop public.prices_set and workspace.price_saves.
set local lock_timeout = '5s';

create table workspace.price_saves (
  tenant_id      uuid not null references public.tenants (id) on delete restrict,
  request_id     uuid not null,
  request_sha256 text not null check (request_sha256 ~ '^[0-9a-f]{64}$'),
  result         jsonb not null,
  created_by     uuid not null,
  created_at     timestamptz not null default now(),
  primary key (tenant_id, request_id)
);
comment on table workspace.price_saves is 'SAFE: one row per completed price save (998865), so a retry with the same request_id answers the same result. Written only by public.prices_set.';
comment on column workspace.price_saves.result is 'SAFE: the per-row results (kind, id, column, result, price_paise). CLEAN-EXEMPT: machine-made JSON';
alter table workspace.price_saves enable row level security;
alter table workspace.price_saves force row level security;
revoke all on workspace.price_saves from public, anon, authenticated, service_role;

create function public.prices_set(p_tenant_id uuid, p_request_id uuid, p_items jsonb) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid    uuid := auth.uid();
  v_sha    text;
  v_old    workspace.price_saves;
  r        jsonb;
  v_kind   text;
  v_id     uuid;
  v_col    text;
  v_new    bigint;
  v_cur    bigint;
  v_style  text;
  v_key    text;
  v_res    text;
  v_why    text;
  v_rows   jsonb := '[]'::jsonb;
  v_bad    boolean := false;
  v_out    jsonb;
begin
  if v_uid is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform app.catalogue_error('deny');
  end if;
  perform app.require_aal2();
  if p_request_id is null or p_items is null or jsonb_typeof(p_items) <> 'array' or jsonb_array_length(p_items) not between 1 and 100 then
    perform app.catalogue_error('invalid');
  end if;
  v_sha := encode(extensions.digest(p_items::text, 'sha256'), 'hex');
  perform pg_advisory_xact_lock(hashtextextended('prices:' || p_tenant_id::text, 0));   -- two saves of one shop at once: one after the other
  select * into v_old from workspace.price_saves s where s.tenant_id = p_tenant_id and s.request_id = p_request_id;
  if found then
    if v_old.request_sha256 <> v_sha then
      perform app.catalogue_error('invalid');   -- the same request id with other rows
    end if;
    return v_old.result || jsonb_build_object('replayed', true);
  end if;

  -- 1. check every row (nothing is written yet)
  for r in select * from jsonb_array_elements(p_items) loop
    v_kind := r ->> 'kind'; v_col := nullif(r ->> 'column', ''); v_res := null; v_why := null; v_cur := null; v_style := null; v_key := null;
    if jsonb_typeof(r) <> 'object' or v_kind is null or v_kind not in ('catalogue', 'entry', 'list_row') or coalesce(r ->> 'id', '') !~ '^[0-9a-fA-F-]{36}$'
       or not (r ? 'price_paise') or (jsonb_typeof(r -> 'price_paise') not in ('number', 'null')) then
      perform app.catalogue_error('invalid');
    end if;
    v_id := (r ->> 'id')::uuid;
    v_new := case when jsonb_typeof(r -> 'price_paise') = 'number' then (r ->> 'price_paise')::numeric::bigint end;
    if v_new is not null and ((r ->> 'price_paise')::numeric <> v_new or v_new not between 100 and 100000000000) then
      v_why := 'invalid_amount';
    elsif v_kind = 'catalogue' then
      select i.price_paise, i.item_kind into v_cur, v_style from public.catalogue_items i where i.tenant_id = p_tenant_id and i.id = v_id;
      if not found then
        v_why := 'not_found';
      elsif v_new > 100000000 and v_style is distinct from 'product' then
        v_why := 'invalid_amount';   -- the table's own limit: up to Rs 10 lakh, a product (a flat, a car, a machine) up to Rs 10 crore
      end if;
    elsif v_kind = 'entry' then
      select e.style, case e.style when 'courses' then e.data ->> 'fee_paise' else e.data ->> 'price_paise' end into v_style, v_key
        from public.sell_entries e where e.tenant_id = p_tenant_id and e.id = v_id and e.removed_at is null;
      if not found then
        v_why := case when exists (select 1 from public.sell_entries e where e.tenant_id = p_tenant_id and e.id = v_id) then 'removed' else 'not_found' end;
      elsif v_style = 'pricelist' then
        v_why := 'not_a_price_column';
      else
        v_cur := case when v_key ~ '^[0-9]+$' then v_key::bigint end;
      end if;
    else
      select x.cells ->> v_col into v_key from public.sell_list_rows x where x.tenant_id = p_tenant_id and x.id = v_id and x.removed_at is null;
      if not found then
        v_why := case when exists (select 1 from public.sell_list_rows x where x.tenant_id = p_tenant_id and x.id = v_id) then 'removed' else 'not_found' end;
      elsif v_col is null or not exists (select 1 from public.sell_list_rows x join public.sell_list_columns c on c.tenant_id = x.tenant_id and c.list_id = x.list_id
                                          where x.tenant_id = p_tenant_id and x.id = v_id and c.key = v_col and c.role = 'price' and c.removed_at is null) then
        v_why := 'not_a_price_column';
      else
        v_cur := case when v_key ~ '^[0-9]+$' then v_key::bigint end;
      end if;
    end if;
    if v_why is not null then
      v_bad := true; v_res := 'refused';
    else
      v_res := case when v_cur is not distinct from v_new then 'unchanged' else 'saved' end;
    end if;
    v_rows := v_rows || jsonb_build_array(jsonb_strip_nulls(jsonb_build_object('kind', v_kind, 'id', v_id, 'column', v_col, 'result', v_res, 'reason', v_why)) || jsonb_build_object('price_paise', to_jsonb(v_new)));
  end loop;
  if v_bad then
    return jsonb_build_object('request_id', p_request_id, 'replayed', false, 'quotes_updated', false, 'ok', false,
                              'items', (select jsonb_agg(case when x ->> 'result' = 'refused' then x else x - 'result' || jsonb_build_object('result', 'not_saved') end) from jsonb_array_elements(v_rows) x));
  end if;

  -- 2. write (only the price)
  for r in select * from jsonb_array_elements(v_rows) loop
    continue when r ->> 'result' <> 'saved';
    v_id := (r ->> 'id')::uuid; v_new := (r ->> 'price_paise')::bigint; v_col := r ->> 'column';
    if r ->> 'kind' = 'catalogue' then
      update public.catalogue_items i set price_paise = v_new, updated_by = v_uid, updated_at = now() where i.tenant_id = p_tenant_id and i.id = v_id;
    elsif r ->> 'kind' = 'entry' then
      update public.sell_entries e
         set data = case when v_new is null then e.data - (case e.style when 'courses' then 'fee_paise' else 'price_paise' end)
                         else jsonb_set(e.data, array[case e.style when 'courses' then 'fee_paise' else 'price_paise' end], to_jsonb(v_new)) end,
             updated_by = v_uid, updated_at = now()
       where e.tenant_id = p_tenant_id and e.id = v_id;
    else
      update public.sell_list_rows x
         set cells = case when v_new is null then x.cells - v_col else jsonb_set(x.cells, array[v_col], to_jsonb(v_new::text)) end, updated_by = v_uid, updated_at = now()
       where x.tenant_id = p_tenant_id and x.id = v_id;
    end if;
  end loop;
  v_out := jsonb_build_object('request_id', p_request_id, 'replayed', false, 'quotes_updated', false, 'ok', true, 'items', v_rows);
  insert into workspace.price_saves (tenant_id, request_id, request_sha256, result, created_by) values (p_tenant_id, p_request_id, v_sha, v_out, v_uid);
  return v_out;
end;
$$;
revoke all on function public.prices_set(uuid, uuid, jsonb) from public, anon;
grant execute on function public.prices_set(uuid, uuid, jsonb) to authenticated;
comment on function public.prices_set(uuid, uuid, jsonb) is 'One save for prices (998865): catalogue items, sell entries and list rows, only the price, all or nothing, repeatable by request_id. Owner (second factor if turned on).';
