-- Pushes to a CRM or sheet were never queued after migration 20261231997400 (found 5 Dec 2026 in the owner's first HubSpot write test on staging).
-- 20261231992330 hooked `app.crm_enqueue(...)` into the first line of `app.webhook_enqueue`; 997400 replaced that function (the hourly cap) from the ORIGINAL text and so dropped the hook:
-- a new lead, a finished call or an outcome stopped reaching a connected CRM or results sheet, with no error anywhere. This puts the hook back, in the same place, exactly as 992330 did.
-- It patches the CURRENT text of the function (so the 997400 cap stays), does nothing when the hook is already there, and refuses to run if the function is not the one it expects.
do $patch$
declare
  v_def    text := pg_get_functiondef('app.webhook_enqueue(uuid, text, text, uuid)'::regprocedure);
  v_marker constant text := E'begin\n  if not exists (select 1 from public.webhook_endpoints e where e.tenant_id = p_tenant and e.active and p_event = any (e.events)) then';
begin
  if position(v_marker in v_def) = 0 then
    raise exception 'crm push: app.webhook_enqueue is not the function this migration expects';
  end if;
  if position('app.crm_enqueue' in v_def) > 0 then
    return;
  end if;
  execute replace(v_def, v_marker, E'begin\n  perform app.crm_enqueue(p_tenant, p_event, p_kind, p_subject);\n  if not exists (select 1 from public.webhook_endpoints e where e.tenant_id = p_tenant and e.active and p_event = any (e.events)) then');
end
$patch$;
