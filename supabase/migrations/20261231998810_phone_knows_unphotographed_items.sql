-- The phone assistant knows a catalogue item that was saved and never photographed (24 Dec 2026). A catalogue item can be shown to customers only once it has a photo, so an item just typed in ("Green Kanchi pattu saree, Rs 15,000")
-- is not active, and the assistant said it did not have it.
-- The rule: the assistant knows an item when it is active OR it has NEVER had a photo. A photo taken off keeps its row (removed_at), so "never" can be read: such an item could never have been shown, so nobody can have hidden it after
-- showing it. An item with a photo that the owner hid stays unknown, and so does one that was hidden and then lost its photos (the last photo can only be taken off once the item is hidden).
-- Alike in the three readers of a call: the catalogue lines of public.phone_fact_pack, the prices of app.phone_exact_prices, the count of app.phone_assistant_knows_counts. The website, the catalogue pages, sharing and sending a photo
-- have their own readers and still ask for an active item.
-- These items come AFTER the active ones (the pack's 20 catalogue lines) and after every other price: the API cuts both lists from the end when they are too long, so no shop loses a line it had.
-- PATCHES of the live definitions: who may read, search_path and every earlier patch stay. Each stops if its line is not there exactly once. No data changes. Any release order works. Way back: the reverse replaces.
do $patch$
declare
  p record;
  v_def text;
begin
  for p in select * from (values
    ('public.phone_fact_pack(uuid)',
     'x.updated_at, x.id from public.catalogue_items x where x.tenant_id = p_tenant_id and x.active order by x.updated_at desc, x.id limit 20',
     'x.updated_at, x.id, x.active from public.catalogue_items x where x.tenant_id = p_tenant_id and (x.active or not exists (select 1 from public.catalogue_photos had where had.tenant_id = x.tenant_id and had.item_id = x.id)) order by x.active desc, x.updated_at desc, x.id limit 20'),
    ('public.phone_fact_pack(uuid)', 'order by c.updated_at desc, c.id)', 'order by c.active desc, c.updated_at desc, c.id)'),
    ('app.phone_exact_prices(uuid,integer)',
     'where c.tenant_id = p_tenant_id and c.active and c.price_paise is not null',
     'where c.tenant_id = p_tenant_id and (c.active or not exists (select 1 from public.catalogue_photos had where had.tenant_id = c.tenant_id and had.item_id = c.id)) and c.price_paise is not null'),
    ('app.phone_exact_prices(uuid,integer)',
     'select 2, c.name, coalesce(c.sell_unit::text',
     'select case when c.active then 2 else 9 end, c.name, coalesce(c.sell_unit::text'),
    ('app.phone_assistant_knows_counts(uuid)',
     'from public.catalogue_items c where c.tenant_id = p_tenant_id and c.active)',
     'from public.catalogue_items c where c.tenant_id = p_tenant_id and (c.active or not exists (select 1 from public.catalogue_photos had where had.tenant_id = c.tenant_id and had.item_id = c.id)))')
  ) t (fn, was, becomes)
  loop
    v_def := pg_get_functiondef(p.fn::regprocedure);
    if (length(v_def) - length(replace(v_def, p.was, ''))) / length(p.was) <> 1 then
      raise exception '% has changed: the never-photographed patch no longer fits', p.fn;
    end if;
    execute replace(v_def, p.was, p.becomes);
  end loop;
end;
$patch$;
