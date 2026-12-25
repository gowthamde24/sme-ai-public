-- The phone assistant knows an item because the owner says so, no longer because customers can see it (24 Dec 2026). An item can be shown to customers only once it has a photo, so an item just typed in ("Green Kanchi pattu saree,
-- Rs 15,000") was not known to the assistant.
--   1. catalogue_items.assistant_may_tell (new): true = the assistant knows the item, false = it never mentions it. This column ALONE decides; photos and "shown to customers" do not.
--      * Existing rows, filled once here: true for a shown item and for one that never had a photo (a photo taken off keeps its row); false for a hidden item that ever had one: the owner hid it. New items: true.
--      * Saving: hiding a shown item sets false, showing it sets true. p_assistant_may_tell (new last argument of catalogue_item_save and catalogue_material_save) sets it at any time and wins over both; null or left out = by that rule.
--        Owner and Admin, like the rest of the item. Adding or removing a photo never changes it. app.catalogue_item_json returns it.
--   2. Alike in the three readers of a call: the catalogue lines of public.phone_fact_pack, the prices of app.phone_exact_prices, the count of app.phone_assistant_knows_counts. The website, the catalogue pages, sharing and sending a photo
--      have their own readers: they still ask for a shown item and do not look at the column.
--   3. app.phone_exact_prices: its limit stood after the aggregate and never cut anything: a call read EVERY price of the shop (653 KB for 4,500). Now the first p_limit rows, in the order they had.
-- Items not shown come AFTER the shown ones (the pack's 20 catalogue lines) and after every other price, so no shop loses a line it had.
-- PATCHES of the live definitions: who may read, search_path and every earlier patch stay. Each stops if its line is not there exactly once.
-- Release: this migration, then the new API, then the web with the switch: a value the web sends reaches the save functions as p_assistant_may_tell, which only this migration adds. The old API works on it unchanged (hiding and showing
-- still set the column). An item that loses its last photo is hidden by the app first, with the value it had: a value sent always wins, nothing is guessed here.
-- WAY BACK: the statements of part G of supabase/tests/database/470_phone_knows_unphotographed_items.test.sql, which runs them.

alter table public.catalogue_items add column assistant_may_tell boolean not null default true;
comment on column public.catalogue_items.assistant_may_tell is 'SAFE: true = the assistant knows this item, false = it never mentions it; the owner decides, photos do not';
-- the one fill. It is no change by a person: no line in the change history, and "last changed" stays
alter table public.catalogue_items disable trigger catalogue_items_set_updated_at;
alter table public.catalogue_items disable trigger audit_catalogue_items;
update public.catalogue_items c set assistant_may_tell = false where not c.active and exists (select 1 from public.catalogue_photos had where had.tenant_id = c.tenant_id and had.item_id = c.id);
alter table public.catalogue_items enable trigger audit_catalogue_items;
alter table public.catalogue_items enable trigger catalogue_items_set_updated_at;

do $patch$
declare
  p record;
  v_def text;
begin
  for p in select t.fn, min(t.n) as first, array_agg(t.was order by t.n) as was, array_agg(t.becomes order by t.n) as becomes from (values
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
    (9, 'public.catalogue_item_save(uuid,uuid,text,text,text[],text,text,text[],text,text,boolean,bigint,boolean)', 'p_change_price boolean DEFAULT false)', 'p_change_price boolean DEFAULT false, p_assistant_may_tell boolean DEFAULT NULL::boolean)'),
    (9, 'public.catalogue_item_save(uuid,uuid,text,text,text[],text,text,text[],text,text,boolean,bigint,boolean)', 'created_by, price_paise)', 'created_by, price_paise, assistant_may_tell)'),
    (9, 'public.catalogue_item_save(uuid,uuid,text,text,text[],text,text,text[],text,text,boolean,bigint,boolean)', 'case when p_change_price then p_price_paise else null end)', 'case when p_change_price then p_price_paise else null end, coalesce(p_assistant_may_tell, true))'),
    (9, 'public.catalogue_item_save(uuid,uuid,text,text,text[],text,text,text[],text,text,boolean,bigint,boolean)', 'case when p_change_price then p_price_paise else price_paise end', 'case when p_change_price then p_price_paise else price_paise end, assistant_may_tell = coalesce(p_assistant_may_tell, case when active <> p_active then p_active else assistant_may_tell end)'),
    (10, 'public.catalogue_material_save(uuid,uuid,text,text,text,text,boolean,bigint,boolean)', 'p_change_price boolean DEFAULT false)', 'p_change_price boolean DEFAULT false, p_assistant_may_tell boolean DEFAULT NULL::boolean)'),
    (10, 'public.catalogue_material_save(uuid,uuid,text,text,text,text,boolean,bigint,boolean)', 'created_by, price_paise)', 'created_by, price_paise, assistant_may_tell)'),
    (10, 'public.catalogue_material_save(uuid,uuid,text,text,text,text,boolean,bigint,boolean)', 'case when p_change_price then p_price_paise else null end)', 'case when p_change_price then p_price_paise else null end, coalesce(p_assistant_may_tell, true))'),
    (10, 'public.catalogue_material_save(uuid,uuid,text,text,text,text,boolean,bigint,boolean)', 'case when p_change_price then p_price_paise else price_paise end', 'case when p_change_price then p_price_paise else price_paise end, assistant_may_tell = coalesce(p_assistant_may_tell, case when active <> p_active then p_active else assistant_may_tell end)')
  ) t (n, fn, was, becomes) group by t.fn order by min(t.n)
  loop
    v_def := pg_get_functiondef(p.fn::regprocedure);
    for k in 1 .. cardinality(p.was) loop
      if (length(v_def) - length(replace(v_def, p.was[k], ''))) / length(p.was[k]) <> 1 then
        raise exception '% has changed: patch % no longer fits', p.fn, k;
      end if;
      v_def := replace(v_def, p.was[k], p.becomes[k]);
    end loop;
    if p.first in (9, 10) then
      execute 'drop function ' || p.fn;
    end if;
    execute v_def;
  end loop;
end;
$patch$;

revoke all on function public.catalogue_item_save(uuid, uuid, text, text, text[], text, text, text[], text, text, boolean, bigint, boolean, boolean) from public, anon;
grant execute on function public.catalogue_item_save(uuid, uuid, text, text, text[], text, text, text[], text, text, boolean, bigint, boolean, boolean) to authenticated;
revoke all on function public.catalogue_material_save(uuid, uuid, text, text, text, text, boolean, bigint, boolean, boolean) from public, anon;
grant execute on function public.catalogue_material_save(uuid, uuid, text, text, text, text, boolean, bigint, boolean, boolean) to authenticated;
