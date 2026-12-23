-- A customer hears only what the shop saved (23 Dec 2026; the owner's rule: "not known" is always better than an invented fact).
--   1. A business that saved no opening hours (no store_settings row) offered callers and WhatsApp customers visit times from a built-in week (app.visit_default_hours, 10:00 to 20:30, no Sunday rule of its own):
--      a caller was told "Tuesday 10:00 is free" at a shop that never said it opens at 10. public.visit_slots_for_call now returns no time for such a business, and public.appointment_offer_slots answers with the
--      reason 'no_hours' instead of 'no_free_slot' ("no free time in the next few days" would be invented too). The assistant then takes the day and time the customer wishes, and a person books it.
--      The staff's own screens (public.visit_settings_get, public.visit_slots, public.visit_book) are untouched: they still start from the built-in week, and a person looks at it.
--   2. A property the owner marked SOLD still gave its price on calls. app.phone_exact_prices leaves it out, and public.phone_fact_pack names it in a NEW key, sold (present only when there is one), so the call says it
--      is no longer available. An older API ignores the key.
-- Four PATCHES of live definitions; each stops unless its line is there exactly once. No data is changed. Rights and search_path stay as they are (create or replace keeps them).
-- Any release order works: an older API reads 'no_hours' as no free time and ignores sold; a newer API without this migration behaves as before.
-- Way back: the four reverse replaces.
do $patch$
declare
  v_def text;
  v_old text;
begin
  -- 1a. no saved week: no time is offered
  v_def := pg_get_functiondef('public.visit_slots_for_call(uuid, integer, integer)'::regprocedure);
  v_old := $q$  v_set := app.visit_settings_json(p_tenant_id);$q$;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'visit_slots_for_call has changed: the saved-hours patch no longer fits';
  end if;
  execute replace(v_def, v_old, $q$  if not exists (select 1 from public.store_settings st where st.tenant_id = p_tenant_id) then
    return '[]'::jsonb;   -- the shop never saved its opening hours: the built-in week is not a fact a customer may hear
  end if;
  v_set := app.visit_settings_json(p_tenant_id);$q$);

  -- 1b. and the reason says so
  v_def := pg_get_functiondef('public.appointment_offer_slots(uuid, uuid, text, integer, integer, uuid)'::regprocedure);
  v_old := $q$'reason', 'no_free_slot')$q$;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'appointment_offer_slots has changed: the saved-hours patch no longer fits';
  end if;
  execute replace(v_def, v_old, $q$'reason', case when exists (select 1 from public.store_settings st where st.tenant_id = p_tenant_id) then 'no_free_slot' else 'no_hours' end)$q$);

  -- 2a. a sold property has no price
  v_def := pg_get_functiondef('app.phone_exact_prices(uuid, integer)'::regprocedure);
  v_old := $q$and e.style in ('services', 'courses', 'properties')$q$;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'phone_exact_prices has changed: the sold patch no longer fits';
  end if;
  execute replace(v_def, v_old, $q$and e.style in ('services', 'courses', 'properties') and not (e.style = 'properties' and coalesce(e.data ->> 'status', '') = 'sold')$q$);

  -- 2b. and the pack says which ones are sold (the newest 20)
  v_def := pg_get_functiondef('public.phone_fact_pack(uuid)'::regprocedure);
  v_old := $q$'items', v_items, 'business_type', v_type)$q$;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'phone_fact_pack has changed: the sold patch no longer fits';
  end if;
  execute replace(v_def, v_old, $q$'items', v_items, 'business_type', v_type)
    || coalesce((select jsonb_build_object('sold', jsonb_agg(s.name order by s.updated_at desc, s.id))
                   from (select e.name, e.updated_at, e.id from public.sell_entries e
                          where e.tenant_id = p_tenant_id and e.removed_at is null and e.style = 'properties' and e.data ->> 'status' = 'sold'
                            and not exists (select 1 from public.sell_entries o where o.tenant_id = e.tenant_id and o.removed_at is null and o.style = 'properties'
                                              and lower(btrim(o.name)) = lower(btrim(e.name)) and coalesce(o.data ->> 'status', '') <> 'sold')   -- the same name is still for sale
                          order by e.updated_at desc, e.id limit 20) s
                 having count(*) > 0), '{}'::jsonb)$q$);
end;
$patch$;
