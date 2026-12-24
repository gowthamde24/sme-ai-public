-- A customer hears only what the shop saved (23 Dec 2026; the owner's rule: "not known" is always better than an invented fact).
--   1. A business that saved no opening hours (no store_settings row) offered callers and WhatsApp customers visit times from a built-in week (app.visit_default_hours, 10:00 to 20:30, no Sunday rule of its own):
--      a caller was told "Tuesday 10:00 is free" at a shop that never said it opens at 10. public.visit_slots_for_call now returns no time for such a business, and public.appointment_offer_slots answers with the
--      reason 'no_hours' instead of 'no_free_slot' ("no free time in the next few days" would be invented too). The assistant then takes the day and time the customer wishes, and a person books it.
--      The staff's own screens (public.visit_settings_get, public.visit_slots, public.visit_book) are untouched: they still start from the built-in week, and a person looks at it.
--   2. A property the owner marked SOLD still gave its price on calls. app.phone_exact_prices leaves it out, and public.phone_fact_pack names it in a NEW key, sold (present only when there is one), so the call says it
--      is no longer available. An older API ignores the key.
--   3. A visit request from WhatsApp at such a business is its own open item with a FIXED text, never the customer's words: 'Visit request: read the chat and confirm the day and time', and after "change" or "cancel"
--      'Visit request changed: read the chat' (written by the API; the card links to the chat). public.scheduler_auto_reply_note kept one open item per customer and kind, so the request replaced "Send photos", and a
--      later promise replaced the request. Now a request updates only an open request and moves it up again (asked_at), any other promise only another promise, and a day named for something else is never put on the
--      request. One customer at a time: an advisory transaction lock with its own key ('auto_reply_note:'), taken before the function's first write; no other function takes this key, so no two functions can wait for
--      each other through it. public.appointment_next_for_customer also says request_open (only when there is one) and no_hours (only at a business whose assistant
--      may book visits and that saved no opening hours), so "change" and "cancel" reach the team there even after the team dealt with the request.
-- PATCHES of live definitions; each stops unless its line is there exactly once. No data is changed. Rights and search_path stay as they are (create or replace keeps them).
-- Any release order works: an older API reads 'no_hours' as no free time and ignores sold; a newer API without this migration behaves as before.
-- Way back: the reverse replaces.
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

  -- 3. a visit request is its own open item
  v_def := pg_get_functiondef('public.scheduler_auto_reply_note(uuid, boolean, text, text, date, text)'::regprocedure);
  -- 3a. one customer at a time
  v_old := $q$  -- the product the customer asks about (never over$q$;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'scheduler_auto_reply_note has changed: the lock patch no longer fits';
  end if;
  v_def := replace(v_def, v_old, $q$  perform pg_advisory_xact_lock(hashtextextended('auto_reply_note:' || e.tenant_id::text || ':' || e.lead_id::text, 0));   -- two messages of one customer at once: one after the other

$q$ || v_old);
  -- 3b. the open item of the same kind
  v_old := $q$and a.kind = p_kind and a.answered_at is null order by$q$;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'scheduler_auto_reply_note has changed: the visit-request patch no longer fits';
  end if;
  v_def := replace(v_def, v_old, $q$and a.kind = p_kind and a.answered_at is null and (a.item ~ '^Visit request( changed)?: ') = (v_item ~ '^Visit request( changed)?: ') order by$q$);
  -- 3c. the open item of the other kind about the same thing
  v_old := $q$and (lower(a.item) = lower(v_item) or$q$;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'scheduler_auto_reply_note has changed: the other-kind patch no longer fits';
  end if;
  v_def := replace(v_def, v_old, $q$and (a.item ~ '^Visit request( changed)?: ') = (v_item ~ '^Visit request( changed)?: ') $q$ || v_old);
  -- 3d. a day named without a promise
  v_old := $q$and answered_at is null and needed_by is distinct from v_by$q$;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'scheduler_auto_reply_note has changed: the deadline patch no longer fits';
  end if;
  v_def := replace(v_def, v_old, $q$and answered_at is null and item !~ '^Visit request( changed)?: ' and needed_by is distinct from v_by$q$);
  -- 3e. an updated request moves up in the list again
  v_old := $q$update public.price_asks set item = v_item, needed_by = coalesce(v_by, needed_by) where id = v_ask;$q$;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'scheduler_auto_reply_note has changed: the move-up patch no longer fits';
  end if;
  execute replace(v_def, v_old, $q$update public.price_asks set item = v_item, needed_by = coalesce(v_by, needed_by), asked_at = case when v_item ~ '^Visit request( changed)?: ' then app.outbox_now() else asked_at end where id = v_ask;$q$);
  -- 3f. "change" and "cancel" need to know that a request is open, or that a person arranges the visits here
  v_def := pg_get_functiondef('public.appointment_next_for_customer(uuid, uuid)'::regprocedure);
  v_old := $q$return jsonb_build_object('visit_id', null);$q$;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'appointment_next_for_customer has changed: the open-request patch no longer fits';
  end if;
  execute replace(v_def, v_old, $q$return jsonb_build_object('visit_id', null)
      || case when exists (select 1 from public.price_asks a where a.tenant_id = p_tenant_id and a.lead_id = p_lead_id and a.answered_at is null and a.item ~ '^Visit request( changed)?: ') then '{"request_open": true}'::jsonb else '{}'::jsonb end
      || case when app.appointment_assistant_may(p_tenant_id) and not exists (select 1 from public.store_settings st where st.tenant_id = p_tenant_id) then '{"no_hours": true}'::jsonb else '{}'::jsonb end;$q$);
end;
$patch$;
