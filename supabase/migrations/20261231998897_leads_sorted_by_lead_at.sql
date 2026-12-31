-- S4 (package 2, 31 Dec 2026): the Leads list is sorted by WHEN IT BECAME A LEAD (leads.lead_at), so a person from a campaign list who asks today is at the top,
-- not at the place of the day they were put on the list. No new key in the answer: the API's cursor carries (created_at, id) of the last row as today, and the
-- database takes the position from that lead's OWN lead_at (found by the id), so the live API and any later one page correctly. RELEASE ORDER: any; the usual
-- "database first" is safe (no API change is needed).
-- patched-in-place-ok: public.lead_desk_page2 (998895 body, md5(prosrc) 520c38e0139d0cba9400d4e1ee12e28d; exact-once text checks)
-- Rollback: docs/releases/rollback-998897-leads-sorted-by-lead-at.sql (run it BEFORE 998896's); it puts back the 998895 body of lead_desk_page2.

set local lock_timeout = '5s';

do $patch$
declare
  v_def text := pg_get_functiondef('public.lead_desk_page2(uuid, integer, timestamptz, uuid, integer, boolean, text, text, text, timestamptz, timestamptz, text, boolean, text)'::regprocedure);
  v_old1 constant text := $q$    select l.id as lead_id, l.created_at, l.status::text as status
$q$;
  v_new1 constant text := $q$    select l.id as lead_id, l.lead_at as created_at, l.status::text as status   -- S4: the page and the cursor go by when it became a lead (the column keeps its name below)
$q$;
  v_old2 constant text := $q$jsonb_agg(app.lead_desk_json(l, p, c, v_uid, v_full) order by l.created_at desc, l.id desc)$q$;
  v_new2 constant text := $q$jsonb_agg(app.lead_desk_json(l, p, c, v_uid, v_full) order by l.lead_at desc, l.id desc)$q$;
  v_old3 constant text := $q$       and (p_cursor_at is null or (b.created_at, b.lead_id) < (p_cursor_at, p_cursor_id))$q$;
  v_new3 constant text := $q$       and (p_cursor_at is null or (b.created_at, b.lead_id) < (coalesce((select x.lead_at from public.leads x where x.tenant_id = p_tenant_id and x.id = p_cursor_id), p_cursor_at), p_cursor_id))   -- S4: the position of the cursor's own lead$q$;
begin
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'lead_desk_page2') is distinct from '520c38e0139d0cba9400d4e1ee12e28d'
     or (length(v_def) - length(replace(v_def, v_old1, ''))) / length(v_old1) <> 1 or (length(v_def) - length(replace(v_def, v_old2, ''))) / length(v_old2) <> 1
     or (length(v_def) - length(replace(v_def, v_old3, ''))) / length(v_old3) <> 1 then
    raise exception 'S4: public.lead_desk_page2 is not the 998895 function';
  end if;
  execute replace(replace(replace(v_def, v_old1, v_new1), v_old2, v_new2), v_old3, v_new3);
end
$patch$;
