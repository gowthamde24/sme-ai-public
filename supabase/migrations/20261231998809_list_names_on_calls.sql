-- The names in the owner's own lists reach a call (24 Dec 2026). A shop had 19 items in its list "Sarees", 18 of them with only a name: public.phone_fact_pack reads a list item only when it has an exact price, a price range or a
-- category, availability or description cell, so the phone assistant never heard of those 18.
-- One new internal reader, app.phone_list_names: per live list its name, how many active items it has, and their names in the owner's order (at most p_limit a list), written as the price readers write them ("<name> (<category>)"), so
-- the API knows which ones another line already says. No price, no stock and no other cell is read: a lone "from" price stays out, as before.
-- The pack carries it as a NEW key, list_names, present only when there is an item: an API that does not know the key says what it said before, and a new API without the key does too (any release order works).
-- A PATCH of the live definition: who may read, search_path and every earlier patch stay. It stops if the line is not there exactly once, or if the key is there already. Way back: the reverse replace; drop app.phone_list_names.
create function app.phone_list_names(p_tenant_id uuid, p_limit integer) returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  select coalesce(jsonb_agg(jsonb_build_object('list', x.list_name, 'total', x.total, 'names', x.names) order by x.list_order, x.list_id), '[]'::jsonb)
    from (
      select r.list_id, r.list_name, r.list_order, r.total, jsonb_agg(r.name order by r.place) as names
        from (
          select i.list_id, l.name as list_name, l.sort_order as list_order, i.name || coalesce(' (' || (i.cells ->> cat.key) || ')', '') as name,
                 count(*) over (partition by i.list_id) as total, row_number() over (partition by i.list_id order by i.created_at, i.id) as place
            from public.sell_list_rows i
            join public.sell_lists l on l.tenant_id = i.tenant_id and l.id = i.list_id and l.removed_at is null
            left join public.sell_list_columns cat on cat.tenant_id = i.tenant_id and cat.list_id = i.list_id and cat.removed_at is null and cat.role = 'category'
           where i.tenant_id = p_tenant_id and i.removed_at is null and i.active
        ) r
       where r.place <= greatest(1, least(p_limit, 300))
       group by r.list_id, r.list_name, r.list_order, r.total
    ) x
$$;
revoke all on function app.phone_list_names(uuid, integer) from public, anon, authenticated, service_role;
comment on function app.phone_list_names(uuid, integer) is 'The names of the active items in the live lists of one business, per list and with the count, for the phone pack. Internal: called only by public.phone_fact_pack.';

do $patch$
declare
  v_def text := pg_get_functiondef('public.phone_fact_pack(uuid)'::regprocedure);
  v_old text := $q$'items', v_items, 'business_type', v_type)$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'phone_fact_pack has changed: the list-names patch no longer fits';
  end if;
  if position('list_names' in v_def) > 0 then
    raise exception 'phone_fact_pack already carries list_names: look before patching';
  end if;
  execute replace(v_def, v_old, $q$'items', v_items, 'business_type', v_type)
    || (select case when jsonb_array_length(n.lists) > 0 then jsonb_build_object('list_names', n.lists) else '{}'::jsonb end from (select app.phone_list_names(p_tenant_id, 300) as lists) n)$q$);
end;
$patch$;
