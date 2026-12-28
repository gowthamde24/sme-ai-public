-- One price write (owner's line PRICES-AND-CATEGORIES, part 3, second half): the item page's save and the assistant's price change write a price through the same internal
-- function as the one save for prices (998865), so the places can never differ.
--   * app.price_apply(tenant, kind, id, column, paise, actor): the one write of a price (catalogue item, sell entry, list row's price cell). No checks of who: its callers check.
--   * public.prices_set uses it for its writes.
--   * public.catalogue_item_save (the item page; the assistant's price change saves the item through it): the price is no longer written inline; after the item is saved,
--     app.price_apply writes it when p_change_price for an item that existed; a NEW item keeps its price in the insert (its first price, so the undo has nothing to undo). Who may change a price is unchanged (the Owner, second factor if turned on, checked at its start).
--   * The quote price list (price_list_items) is not touched: it follows the item only with 998869 (GST, GST included, minimum quantity), so quotes_updated stays false.
-- Not yet: catalogue_product_save and catalogue_material_save (the product and material pages) still write their price themselves; their way-back tests (470, 483)
-- are tied to their present texts, so they move to the one write in 998869 with their own way back.
-- Each patch refuses to run when the text is not the one it expects. WAY BACK (a new migration): put the three item-save lines back and drop app.price_apply.
set local lock_timeout = '5s';

create function app.price_apply(p_tenant uuid, p_kind text, p_id uuid, p_column text, p_paise bigint, p_actor uuid) returns void
language plpgsql
security definer
set search_path = ''
as $$
begin
  if p_kind = 'catalogue' then
    update public.catalogue_items i set price_paise = p_paise, updated_by = p_actor, updated_at = now() where i.tenant_id = p_tenant and i.id = p_id;
  elsif p_kind = 'entry' then
    update public.sell_entries e
       set data = case when p_paise is null then e.data - (case e.style when 'courses' then 'fee_paise' else 'price_paise' end)
                       else jsonb_set(e.data, array[case e.style when 'courses' then 'fee_paise' else 'price_paise' end], to_jsonb(p_paise)) end,
           updated_by = p_actor, updated_at = now()
     where e.tenant_id = p_tenant and e.id = p_id and e.style <> 'pricelist';
  elsif p_kind = 'list_row' then
    update public.sell_list_rows x
       set cells = case when p_paise is null then x.cells - p_column else jsonb_set(x.cells, array[p_column], to_jsonb(p_paise::text)) end, updated_by = p_actor, updated_at = now()
     where x.tenant_id = p_tenant and x.id = p_id;
  else
    raise exception 'price_apply: unknown kind' using errcode = '22023';
  end if;
  if not found then
    raise exception 'price_apply: no such row' using errcode = '23503';
  end if;
end;
$$;
revoke all on function app.price_apply(uuid, text, uuid, text, bigint, uuid) from public, anon, authenticated, service_role;

do $do$
declare
  r record;
  v_def text;
begin
  for r in select * from (values
    ('public.prices_set(uuid,uuid,jsonb)',
     $a$    if r ->> 'kind' = 'catalogue' then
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
    end if;$a$,
     $b$    perform app.price_apply(p_tenant_id, r ->> 'kind', v_id, v_col, v_new, v_uid);   -- 998867: the one price write$b$),
    ('public.catalogue_item_save(uuid,uuid,text,text,text[],text,text,text[],text,text,boolean,bigint,boolean,boolean)',
     $a$price_paise = case when p_change_price then p_price_paise else price_paise end, $a$,
     $b$$b$),
    ('public.catalogue_item_save(uuid,uuid,text,text,text[],text,text,text[],text,text,boolean,bigint,boolean,boolean)',
     $a$  return jsonb_build_object('id', m.id, 'active', m.active, 'created', v_created);$a$,
     $b$  if p_change_price and not v_created then   -- a new item keeps its price in the insert (its first price, not a change: the undo finds nothing to undo)
    perform app.price_apply(p_tenant_id, 'catalogue', m.id, null, p_price_paise, v_uid);   -- 998867: the one price write
  end if;
  return jsonb_build_object('id', m.id, 'active', m.active, 'created', v_created);$b$)
  ) as t(f, v_old, v_new)
  loop
    v_def := pg_get_functiondef(r.f::regprocedure);
    if (char_length(v_def) - char_length(replace(v_def, r.v_old, ''))) / char_length(r.v_old) <> 1 then
      raise exception '% does not read as this migration expects', r.f;
    end if;
    execute replace(v_def, r.v_old, r.v_new);
  end loop;
end;
$do$;
