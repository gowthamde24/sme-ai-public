-- A lead brought IN from a CRM (migration 20261231997840, source word `crm_import`) is NOT sent on (6 Dec 2026).
-- Why: a pulled lead is inserted through the normal intake, so the lead trigger queued `lead.created` for EVERY active connection that ticked "new lead" (including the CRM it came from, an echo) and for the
-- workspace's developer webhooks. The owner's staging workspace showed it with the first pulled lead. Until the "Which leads to send" choice exists (send_which, a later migration), the rule is:
-- a lead whose source is `crm_import` is queued for NO connection and NO webhook endpoint, for any lead event (created or updated). Calls and outcomes of such a person are unchanged (a call note in the CRM the person
-- came from is wanted; it is an upsert by phone or e-mail, never a copy).
-- It patches the CURRENT text of the two functions (the 997400 cap and the 997810 hook stay), does nothing when already patched, and refuses to run when a function is not the one it expects.
-- The lead's own row is read (leads.source): the lead_items row that names the CRM comes a moment AFTER the lead trigger fires, so the CRM's name is not known yet at this point.

do $patch$
declare
  v_def    text := pg_get_functiondef('app.crm_enqueue(uuid, text, text, uuid)'::regprocedure);
  v_marker constant text := E'  if not exists (select 1 from public.crm_connections c where c.tenant_id = p_tenant and c.active and p_event = any (c.events)) then\n    return;\n  end if;\n';
begin
  if position(v_marker in v_def) = 0 then
    raise exception 'crm echo rule: app.crm_enqueue is not the function this migration expects';
  end if;
  if position('crm_import' in v_def) > 0 then
    return;
  end if;
  execute replace(v_def, v_marker, E'  if p_kind = ''lead'' and exists (select 1 from public.leads l where l.id = p_subject and l.tenant_id = p_tenant and l.source = ''crm_import'') then\n    return;   -- brought in from a CRM: never sent back, never fanned out\n  end if;\n' || v_marker);
end
$patch$;

do $patch$
declare
  v_def    text := pg_get_functiondef('app.webhook_enqueue(uuid, text, text, uuid)'::regprocedure);
  v_marker constant text := E'  perform app.crm_enqueue(p_tenant, p_event, p_kind, p_subject);\n';
begin
  if position(v_marker in v_def) = 0 then
    raise exception 'crm echo rule: app.webhook_enqueue is not the function this migration expects';
  end if;
  if position('crm_import' in v_def) > 0 then
    return;
  end if;
  execute replace(v_def, v_marker, v_marker || E'  if p_kind = ''lead'' and exists (select 1 from public.leads l where l.id = p_subject and l.tenant_id = p_tenant and l.source = ''crm_import'') then\n    return;   -- brought in from a CRM: no developer webhook either\n  end if;\n');
end
$patch$;
