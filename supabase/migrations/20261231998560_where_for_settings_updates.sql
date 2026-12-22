-- 21 Dec 2026: seven console buttons answered 502 on production, the LAUNCH button and "pause outgoing calls" among them. Every request that comes through the API runs with the `safeupdate` library on
-- (Supabase: role authenticator, session_preload_libraries), which refuses an UPDATE or a DELETE without a WHERE (SQLSTATE 21000), also inside a SECURITY DEFINER function. These functions change a
-- ONE-ROW settings table and had no WHERE. pgTAP runs as the database owner, without that library, so its tests passed.
--   * each statement below gets `where true`: the same one row, the same change, and safeupdate lets it through;
--   * the operator's own functions (run by hand as the database owner, where the library is off) get it too, so that ONE rule holds everywhere: pgTAP 433 fails on any function with such a statement.
-- No data, table, grant or answer changes. The migration stops when a function is not the text it expects. Way back: the same functions without `where true` (the buttons then fail again).
do $patch$
declare
  r record;
  v_oid oid;
  v_def text;
  v_found integer;
begin
  for r in
    select x.fn, x.stmt from (values
      ('public.ops_signup_set', $q$update signup.settings set
    open = coalesce(p_open, open),
    trial_daily_cap = coalesce(p_daily_cap, trial_daily_cap),
    terms_version = coalesce(p_terms_version, terms_version),
    privacy_version = coalesce(p_privacy_version, privacy_version),
    aup_version = coalesce(p_aup_version, aup_version),
    phone_required = coalesce(p_phone_required, phone_required),
    email_only_paise = coalesce(p_email_only_paise, email_only_paise),
    email_only_daily_cap = coalesce(p_email_only_daily_cap, email_only_daily_cap),
    updated_at = now()$q$),
      ('public.admin_signup_default_plan_set', $q$update signup.settings set new_tenant_plan = p_plan, updated_at = now()$q$),
      ('public.admin_picker_set', $q$update ops.picker_settings set enabled = p_enabled, daily_cap = p_daily_cap, updated_at = now()$q$),
      ('public.admin_outbound_pause', $q$update ops.outbound_controls set paused = p_paused, paused_reason = case when p_paused then v_text else null end, paused_by = case when p_paused then v_staff.user_id else null end,
         paused_at = case when p_paused then now() else null end, updated_at = now()$q$),
      ('public.admin_outbound_limits_set', $q$update ops.outbound_controls set daily_cap_default = p_daily_cap_default, updated_at = now()$q$),
      ('public.admin_number_rent_set', $q$update ops.line_settings set number_rent_enabled = p_on, updated_at = now()$q$),
      ('public.admin_launch_settings_set', $q$update signup.settings set phone_required = n_s.phone_required, trial_daily_cap = n_s.trial_daily_cap, email_only_paise = n_s.email_only_paise, email_only_daily_cap = n_s.email_only_daily_cap, updated_at = now()$q$),
      ('public.admin_launch_settings_set', $q$update pricing.settings set free_start_paise = n_free$q$),
      ('public.admin_launch_set', $q$update signup.settings set open = p_open, updated_at = now()$q$),
      ('public.admin_launch_set', $q$update signup.launch_state set opened_at = now(), opened_by = v_staff.user_id, closed_at = null, previous_allowed = coalesce(previous_allowed, v_prev), assistant_opened = true$q$),
      ('public.admin_launch_set', $q$update signup.launch_state set closed_at = now()$q$),
      ('app.operator_set_number_rent', $q$update ops.line_settings set number_rent_enabled = coalesce(p_enabled, false), updated_at = now()$q$),
      ('app.operator_set_number_picker', $q$update ops.picker_settings set enabled = p_enabled, daily_cap = p_daily_cap, updated_at = now()$q$),
      ('app.operator_set_number_max', $q$update ops.picker_settings set max_per_workspace = p_max, updated_at = now()$q$),
      ('app.operator_set_new_tenant_plan', $q$update signup.settings set new_tenant_plan = p_plan, updated_at = now()$q$),
      ('app.operator_set_extra_lines', $q$update ops.line_settings set enabled = p_enabled, price_paise = coalesce(p_price_paise, price_paise), default_cap = coalesce(p_default_cap, default_cap), updated_at = now()$q$),
      ('app.operator_clear_platform_door', $q$delete from signup.platform_door$q$)
    ) as x (fn, stmt)
  loop
    v_found := 0;
    for v_oid in   -- a name may have two versions (admin_outbound_pause, with and without the typed word): both are patched
      select p.oid from pg_catalog.pg_proc p join pg_catalog.pg_namespace n on n.oid = p.pronamespace where n.nspname || '.' || p.proname = r.fn
    loop
      v_def := pg_catalog.pg_get_functiondef(v_oid);
      if (length(v_def) - length(replace(v_def, r.stmt, ''))) / length(r.stmt) <> 1 or position(r.stmt || ' where' in v_def) > 0 then
        raise exception '% is not the text this migration expects: its WHERE was not added', r.fn;
      end if;
      execute replace(v_def, r.stmt, r.stmt || ' where true');
      v_found := v_found + 1;
    end loop;
    if v_found = 0 then
      raise exception '% was not found', r.fn;
    end if;
  end loop;
end;
$patch$;
