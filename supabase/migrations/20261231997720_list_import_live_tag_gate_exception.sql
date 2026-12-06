-- A list import may carry a live source tag in a workspace whose real-data gate is CLOSED (connectors v2, 5 Dec 2026; found by CI the same day).
-- 997700 refused every live tag on a list import. The demo workspaces and trials (the real-data gate closed: only invented people, nobody real can be called or messaged) are seeded through the same
-- import with the tags of the sources they pretend to have (Meta, IndiaMART, a website form), and the "call-back proof" of such a workspace protects nobody. So the refusal applies only where the gate is
-- open (a real workspace). Patches the CURRENT text of lead_intake_apply and refuses to run if it is not the one 997700 left.
do $$
declare
  v_apply text := pg_get_functiondef('public.lead_intake_apply(uuid, uuid, uuid, integer, text, text, uuid, jsonb, bigint, boolean, boolean)'::regprocedure);
  m_tag   constant text := E'  if p_kind in (\'file\', \'paste\', \'vcard\', \'sheet\') and p_tag not in (\'excel_upload\', \'google_sheet\', \'pasted_list\', \'vcard\') then\n';
  r_tag   constant text := E'  if p_kind in (\'file\', \'paste\', \'vcard\', \'sheet\') and p_tag not in (\'excel_upload\', \'google_sheet\', \'pasted_list\', \'vcard\') and app.real_data_gate_open(p_tenant_id) then\n';
begin
  if position(m_tag in v_apply) = 0 then
    raise exception 'list import live tag gate exception: lead_intake_apply is not the text 997700 left';
  end if;
  execute replace(v_apply, m_tag, r_tag);
end;
$$;
