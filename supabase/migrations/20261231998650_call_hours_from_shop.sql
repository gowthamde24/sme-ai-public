-- A call tells the caller the SHOP's opening hours (22 Dec 2026, Lakshmi Narasimha Silks): public.phone_fact_pack took the hours from assistant_settings (call_days / call_from_minute / call_to_minute), which are the
-- OUTGOING calling hours (Mon to Sat 10:00 to 19:00 there), while the owner had saved the shop's own hours (every day 09:00 to 19:00) in store_settings.weekly_hours. A caller at 09:30 or on a Sunday heard "closed".
-- Now, when the business has saved its own hours (a store_settings row exists only after the owner saved them; app.visit_hours_ok holds their shape: seven days, each null = closed or {open, close}), the pack carries
-- them as {"weekly": ..., "closed_dates": [...]} BESIDE the old keys, and app/telephony/fact_pack.py reads them per day, the closed dates (edited on the same hours form) joining the holidays. Without a saved row nothing
-- changes. Outgoing calling hours are not touched.
-- A PATCH of the live definition: it stops if the hours line is not there exactly once, or if the function already reads store_settings. Way back: the reverse replace.
do $patch$
declare
  v_def text := pg_get_functiondef('public.phone_fact_pack(uuid)'::regprocedure);
  v_old text := $q$    into v_hours from public.assistant_settings s where s.tenant_id = p_tenant_id;$q$;
  v_new text := $q$    into v_hours from public.assistant_settings s where s.tenant_id = p_tenant_id;
  -- the shop's own opening hours win when the owner saved them (a row exists only then); SELECT INTO with no row would empty v_hours, hence the test first
  -- the old keys (days, from_minute, to_minute) STAY beside them, so an API that does not know "weekly" yet keeps saying the hours it said before (any release order works)
  if exists (select 1 from public.store_settings st where st.tenant_id = p_tenant_id) then
    select coalesce(v_hours, '{}'::jsonb) || jsonb_build_object('weekly', st.weekly_hours, 'closed_dates', to_jsonb(st.closed_dates)) into v_hours from public.store_settings st where st.tenant_id = p_tenant_id;
  end if;$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'phone_fact_pack has changed: the shop-hours patch no longer fits';
  end if;
  if position('public.store_settings' in v_def) > 0 then
    raise exception 'phone_fact_pack already reads store_settings: look before patching';
  end if;
  execute replace(v_def, v_old, v_new);
end;
$patch$;
