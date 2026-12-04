-- Import audit hardening (connectors v2, 5 Dec 2026; reports/import-audit-5dec.md and import-audit-decisions-5dec.md, every recommendation adopted by the planner).
-- Five changes to what a LIST of people may do to a workspace. Each patches the CURRENT definition of a function (eight earlier migrations have patched the intake core), and refuses to run if the text it
-- expects is not there. Nothing else in those functions changes. The first three stop a person being treated as having agreed or as having enquired when they did not; the last two stop one person
-- being made twice or an archived one being revived.
--   1. A Google Sheet kept in sync: the consent chosen when the sheet was linked covers the rows that are there at the FIRST read (the list the Owner saw), not every row anyone adds later
--      (the first 30 minutes after the link was made; a later row is saved with NO consent).
--   2. An import grants consent only to the people it CREATES. Someone already in the workspace keeps the state they have (the counts say how many were already there).
--   3. A list import may only carry a list tag (excel_upload, google_sheet, pasted_list, vcard): the live tags (website form, Meta, IndiaMART, portals, webhook) are what the call-back proof counts as
--      "the person enquired in writing".
--   4. The older import (import_lead_rows) and the students import leave ARCHIVED people alone, as the Files import already does.
--   5. The older import finds a person by phone WITHIN THE COMPANY also when the row has an e-mail address (it used to make a second person sharing the number).
-- Not here (a second migration, 997800): an undo for the older import, one phone reader everywhere, the "do not contact" keys inside the same step.

do $$
declare
  v_core    text := pg_get_functiondef('app.lead_intake_core(uuid, uuid, text, uuid, jsonb, boolean)'::regprocedure);
  v_apply   text := pg_get_functiondef('public.lead_intake_apply(uuid, uuid, uuid, integer, text, text, uuid, jsonb, bigint, boolean, boolean)'::regprocedure);
  v_sheet   text := pg_get_functiondef('public.scheduler_lead_sheet_apply(uuid, jsonb, text)'::regprocedure);
  v_rows    text := pg_get_functiondef('public.import_lead_rows(uuid, uuid, jsonb, text, boolean)'::regprocedure);
  v_stud    text := pg_get_functiondef('public.students_import(uuid, uuid, jsonb)'::regprocedure);

  -- 2: only a person the import created is given the consent
  m_grant   constant text := E'      if p_consent is not null then\n        perform app.lead_consent_grant(p_tenant, v_contact.id, ''whatsapp'', v_basis, v_ref, p_actor);';
  r_grant   constant text := E'      if p_consent is not null and v_outcome = ''created'' then   -- import audit 5 Dec 2026: someone already here keeps the state they have\n        perform app.lead_consent_grant(p_tenant, v_contact.id, ''whatsapp'', v_basis, v_ref, p_actor);';
  -- 3: a list tag only for a list
  m_ref     constant text := E'  if p_consent_id is not null and not exists (select 1 from public.lead_consents c where c.tenant_id = p_tenant_id and c.id = p_consent_id) then\n    perform app.lead_error(''reference'');';
  r_ref     constant text := E'  if p_kind in (''file'', ''paste'', ''vcard'', ''sheet'') and p_tag not in (''excel_upload'', ''google_sheet'', ''pasted_list'', ''vcard'') then\n    perform app.lead_error(''invalid'');   -- import audit 5 Dec 2026: a list is never a live enquiry\n  end if;\n' || m_ref;
  -- 1: the sheet's consent covers the first read only
  m_sheet   constant text := 'v_result := app.lead_intake_core(l.tenant_id, null, l.source_tag, l.consent_id, p_rows, false);';
  r_sheet   constant text := E'-- import audit 5 Dec 2026: the consent chosen at the link covers the list the Owner saw (the first read, within 30 minutes of linking); a row added to the sheet later is saved with no consent\n  v_result := app.lead_intake_core(l.tenant_id, null, l.source_tag, case when l.created_at > app.outbox_now() - interval ''30 minutes'' then l.consent_id end, p_rows, false);';
  -- 4 and 5: the older import
  m_email   constant text := E'            select * into v_contact from public.contacts k\n             where k.tenant_id = p_tenant_id and lower(k.email) = lower(v_cemail);';
  r_email   constant text := E'            select * into v_contact from public.contacts k\n             where k.tenant_id = p_tenant_id and k.erased_at is null and k.archived_at is null and lower(k.email) = lower(v_cemail);';
  m_phone   constant text := E'          if not v_found_contact and v_cemail is null and v_pnorm is not null then\n            -- a number may be shared by two people of one family: the holder in THIS company first, then the oldest\n            select * into v_contact from public.contacts k\n             where k.tenant_id = p_tenant_id and k.erased_at is null and k.phone is not null and app.phone_norm(k.phone) = v_pnorm\n';
  r_phone   constant text := E'          if not v_found_contact and v_pnorm is not null then\n            -- a number may be shared by two people of one family: the holder in THIS company first, then the oldest. A row WITH an e-mail finds the holder only inside this company (import audit 5 Dec 2026: it used to make a second person sharing the number); archived people are left alone\n            select * into v_contact from public.contacts k\n             where k.tenant_id = p_tenant_id and k.erased_at is null and k.archived_at is null and k.phone is not null and app.phone_norm(k.phone) = v_pnorm\n               and (v_cemail is null or k.company_id is not distinct from v_company_id)\n';
  -- 4: the students import
  m_guard   constant text := 'select k.id into v_contact from public.contacts k where k.tenant_id = p_tenant_id and k.erased_at is null and k.phone is not null and app.phone_norm(k.phone) = v_pnorm order by k.created_at, k.id limit 1;';
  r_guard   constant text := 'select k.id into v_contact from public.contacts k where k.tenant_id = p_tenant_id and k.erased_at is null and k.archived_at is null and k.phone is not null and app.phone_norm(k.phone) = v_pnorm order by k.created_at, k.id limit 1;';
begin
  if position(m_grant in v_core) = 0 or position(m_ref in v_apply) = 0 or position(m_sheet in v_sheet) = 0
     or position(m_email in v_rows) = 0 or position(m_phone in v_rows) = 0 or position(m_guard in v_stud) = 0 then
    raise exception 'import audit hardening: the import functions are not the ones this migration expects';
  end if;
  execute replace(v_core, m_grant, r_grant);
  execute replace(v_apply, m_ref, r_ref);
  execute replace(v_sheet, m_sheet, r_sheet);
  execute replace(replace(v_rows, m_email, r_email), m_phone, r_phone);
  execute replace(v_stud, m_guard, r_guard);
end;
$$;
