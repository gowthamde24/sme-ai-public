-- ROLLBACK of migration 20261231998897_leads_sorted_by_lead_at.sql. NOT a migration: run by hand on the planner's word, BEFORE 998896's rollback. The
-- Leads list goes back to created_at order (the 998895 body). No API change is needed either way. One transaction.
begin;
set local lock_timeout = '5s';
do $$
declare
  v_def text := pg_get_functiondef('public.lead_desk_page2(uuid, integer, timestamptz, uuid, integer, boolean, text, text, text, timestamptz, timestamptz, text, boolean, text)'::regprocedure);
begin
  if position($q$    select l.id as lead_id, l.lead_at as created_at, l.status::text as status   -- S4: the page and the cursor go by when it became a lead (the column keeps its name below)
$q$ in v_def) = 0 or position($q$jsonb_agg(app.lead_desk_json(l, p, c, v_uid, v_full) order by l.lead_at desc, l.id desc)$q$ in v_def) = 0 or position($q$       and (p_cursor_at is null or (b.created_at, b.lead_id) < (coalesce((select x.lead_at from public.leads x where x.tenant_id = p_tenant_id and x.id = p_cursor_id), p_cursor_at), p_cursor_id))   -- S4: the position of the cursor's own lead$q$ in v_def) = 0 then
    raise exception 'lead_desk_page2 is not the 998897 form: nothing rolled back';
  end if;
  v_def := replace(v_def, $q$    select l.id as lead_id, l.lead_at as created_at, l.status::text as status   -- S4: the page and the cursor go by when it became a lead (the column keeps its name below)
$q$, $q$    select l.id as lead_id, l.created_at, l.status::text as status
$q$);
  v_def := replace(v_def, $q$jsonb_agg(app.lead_desk_json(l, p, c, v_uid, v_full) order by l.lead_at desc, l.id desc)$q$, $q$jsonb_agg(app.lead_desk_json(l, p, c, v_uid, v_full) order by l.created_at desc, l.id desc)$q$);
  v_def := replace(v_def, $q$       and (p_cursor_at is null or (b.created_at, b.lead_id) < (coalesce((select x.lead_at from public.leads x where x.tenant_id = p_tenant_id and x.id = p_cursor_id), p_cursor_at), p_cursor_id))   -- S4: the position of the cursor's own lead$q$, $q$       and (p_cursor_at is null or (b.created_at, b.lead_id) < (p_cursor_at, p_cursor_id))$q$);
  execute v_def;
end $$;
commit;
