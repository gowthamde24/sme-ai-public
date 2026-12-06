-- A linked Google Sheet that could not be read because it was not shared is read again by itself (connectors v2, 5 Dec 2026; found in the owner's unshare test the same day).
-- Until now the first failed read (`sheet_not_public`) put the link in `needs_attention`, and the worker reads only `active` links, so a shop that shared its sheet again had to press a button. Now:
--   * a link in needs_attention whose last error is `sheet_not_public` is read again every 30 minutes (the worker's due list includes it);
--   * a read that works takes it back to `active` and clears the error (scheduler_lead_sheet_apply); a read that fails again keeps it where it is and waits another 30 minutes (scheduler_lead_sheet_failed);
--   * `columns_changed` and `too_large` stay stopped: a person has to look at those; a paused link stays paused.
-- The Owner's "Check again" (resume) still works at once. Patches the CURRENT text of the three functions and refuses to run if it is not what it expects.
do $$
declare
  v_due    text := pg_get_functiondef('public.scheduler_sheet_links_due(integer, integer)'::regprocedure);
  v_failed text := pg_get_functiondef('public.scheduler_lead_sheet_failed(uuid, text)'::regprocedure);
  v_apply  text := pg_get_functiondef('public.scheduler_lead_sheet_apply(uuid, jsonb, text)'::regprocedure);
  m_due    constant text := E'             where l.status = \'active\'\n               and (l.last_synced_at is null\n                    or l.last_synced_at < app.outbox_now() - make_interval(mins => case when l.last_error is not null then least(60, p_every_minutes * 4) else p_every_minutes end))\n';
  r_due    constant text := E'             where ((l.status = \'active\'\n               and (l.last_synced_at is null\n                    or l.last_synced_at < app.outbox_now() - make_interval(mins => case when l.last_error is not null then least(60, p_every_minutes * 4) else p_every_minutes end)))\n               -- 997740: an unshared sheet is looked at again every 30 minutes\n               or (l.status = \'needs_attention\' and l.last_error = \'sheet_not_public\' and l.last_synced_at < app.outbox_now() - interval \'30 minutes\'))\n';
  m_failed constant text := E'   where id = p_link_id and status = \'active\';';
  r_failed constant text := E'   where id = p_link_id and (status = \'active\' or (status = \'needs_attention\' and last_error = \'sheet_not_public\'));   -- 997740: a failed look at an unshared sheet waits another 30 minutes';
  m_sel    constant text := E'  select * into l from public.lead_sheet_links x where x.id = p_link_id and x.status = \'active\' for update;';
  r_sel    constant text := E'  select * into l from public.lead_sheet_links x where x.id = p_link_id and (x.status = \'active\' or (x.status = \'needs_attention\' and x.last_error = \'sheet_not_public\')) for update;   -- 997740';
  m_empty  constant text := E'update public.lead_sheet_links set last_synced_at = app.outbox_now(), last_row_count = 0, last_error = null, updated_at = app.outbox_now() where id = l.id;';
  r_empty  constant text := E'update public.lead_sheet_links set status = \'active\', last_synced_at = app.outbox_now(), last_row_count = 0, last_error = null, updated_at = app.outbox_now() where id = l.id;';
  m_done   constant text := E'update public.lead_sheet_links set last_synced_at = app.outbox_now(), last_row_count = jsonb_array_length(p_rows), last_result = v_result -> \'counts\', last_error = null, updated_at = app.outbox_now() where id = l.id;';
  r_done   constant text := E'update public.lead_sheet_links set status = \'active\', last_synced_at = app.outbox_now(), last_row_count = jsonb_array_length(p_rows), last_result = v_result -> \'counts\', last_error = null, updated_at = app.outbox_now() where id = l.id;';
begin
  if position(m_due in v_due) = 0 or position(m_failed in v_failed) = 0 or position(m_sel in v_apply) = 0 or position(m_empty in v_apply) = 0 or position(m_done in v_apply) = 0 then
    raise exception 'sheet link retry: the sheet functions are not the ones this migration expects';
  end if;
  execute replace(v_due, m_due, r_due);
  execute replace(v_failed, m_failed, r_failed);
  execute replace(replace(replace(v_apply, m_sel, r_sel), m_empty, r_empty), m_done, r_done);
end;
$$;
