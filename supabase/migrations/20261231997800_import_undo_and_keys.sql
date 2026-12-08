-- The older import and the students import, step two of the import audit (connectors v2, 5 Dec 2026; decisions 8 and 10 of reports/import-audit-decisions-5dec.md).
--   8. An UNDO for the older import (and so for the spreadsheet import of customers, which runs through it): the people a batch CREATED are recorded (the same table the Files import uses,
--      public.lead_intake_created, keyed by the batch id), and public.import_batches_undo archives those nobody has worked on since, exactly the rule of public.lead_import_undo, and counts the rest.
--      (The other half of decision 8, taking back consent on undo, is moot since 997700: an import grants consent only to the people it creates, and undo archives exactly those.)
--   10. The "do not contact" keys are recorded IN THE SAME STEP that creates the person: a row may carry `contact_keys` (and `contact_also`) for the older import and `guardian_keys` (and
--      `guardian_also`) for the students import, and the keys are written inside the function for a contact it CREATES (a crash between the person and the key can no longer leave a person unkeyed).
--      A row without keys is as before (the API keys it afterwards).
-- Patches the CURRENT text of the two functions and refuses to run if it is not what it expects.

alter table public.lead_intake_created add column undone_at timestamptz;
comment on column public.lead_intake_created.undone_at is 'SAFE: when the undo of the older import handled this row (archived or kept). Null: not undone.';

do $$
declare
  v_rows  text := pg_get_functiondef('public.import_lead_rows(uuid, uuid, jsonb, text, boolean)'::regprocedure);
  v_stud  text := pg_get_functiondef('public.students_import(uuid, uuid, jsonb)'::regprocedure);
  m_ct    constant text := E'            values (p_tenant_id, v_company_id, v_cname, v_cemail, v_cphone, v_ctitle)\n            returning id into v_contact_id;\n            v_ct_created := true;\n';
  r_ct    constant text := m_ct
    || E'            -- import audit 5 Dec 2026: the keys of the person are recorded in the same step\n'
    || E'            if jsonb_typeof(v_row -> ''contact_keys'') = ''object'' and app.suppression_keys_ok(v_row -> ''contact_keys'', case when jsonb_typeof(v_row -> ''contact_also'') = ''object'' then v_row -> ''contact_also'' else ''{}''::jsonb end) then\n'
    || E'              perform app.contact_keys_record(v_contact_id, v_row -> ''contact_keys'', case when jsonb_typeof(v_row -> ''contact_also'') = ''object'' then v_row -> ''contact_also'' else ''{}''::jsonb end, v_uid, false);\n'
    || E'            end if;\n';
  m_lead  constant text := E'        insert into public.leads (tenant_id, company_id, contact_id, source)\n        values (p_tenant_id, v_company_id, v_contact_id, v_source)\n        returning id into v_lead_id;\n';
  r_lead  constant text := m_lead
    || E'        -- import audit 5 Dec 2026: a person this batch CREATED is recorded, so the batch can be undone\n'
    || E'        if v_ct_created then\n'
    || E'          insert into public.lead_intake_created (tenant_id, import_id, contact_id, lead_id) values (p_tenant_id, p_batch_id, v_contact_id, v_lead_id) on conflict do nothing;\n'
    || E'        end if;\n';
  m_allow constant text := E'    ''contact_phone'', ''contact_job_title'', ''source'', ''buyer_type'', ''size_band'', ''operating_status'', ''order_scale''];\n';
  r_allow constant text := E'    ''contact_phone'', ''contact_job_title'', ''source'', ''buyer_type'', ''size_band'', ''operating_status'', ''order_scale'', ''contact_keys'', ''contact_also''];\n';
  m_type  constant text := E'            if (v_key = ''categories'' and v_type not in (''array'', ''null'')) or (v_key <> ''categories'' and v_type not in (''string'', ''null'')) then\n';
  r_type  constant text := E'            if (v_key = ''categories'' and v_type not in (''array'', ''null'')) or (v_key in (''contact_keys'', ''contact_also'') and v_type not in (''object'', ''null''))\n'
    || E'               or (v_key not in (''categories'', ''contact_keys'', ''contact_also'') and v_type not in (''string'', ''null'')) then\n';
  m_guard constant text := E'        insert into public.contacts (tenant_id, full_name, phone, created_via) values (p_tenant_id, v_name, v_phone, ''import'') returning id into v_contact;\n        v_made := true;\n';
  r_guard constant text := m_guard
    || E'        -- import audit 5 Dec 2026: the guardian''s keys are recorded in the same step\n'
    || E'        if jsonb_typeof(v_row -> ''guardian_keys'') = ''object'' and app.suppression_keys_ok(v_row -> ''guardian_keys'', case when jsonb_typeof(v_row -> ''guardian_also'') = ''object'' then v_row -> ''guardian_also'' else ''{}''::jsonb end) then\n'
    || E'          perform app.contact_keys_record(v_contact, v_row -> ''guardian_keys'', case when jsonb_typeof(v_row -> ''guardian_also'') = ''object'' then v_row -> ''guardian_also'' else ''{}''::jsonb end, v_uid, false);\n'
    || E'        end if;\n';
begin
  if position(m_ct in v_rows) = 0 or position(m_lead in v_rows) = 0 or position(m_allow in v_rows) = 0 or position(m_type in v_rows) = 0 or position(m_guard in v_stud) = 0 then
    raise exception 'import undo and keys: the import functions are not the ones this migration expects';
  end if;
  execute replace(replace(replace(replace(v_rows, m_ct, r_ct), m_lead, r_lead), m_allow, r_allow), m_type, r_type);
  execute replace(v_stud, m_guard, r_guard);
end;
$$;

-- the undo: Owner or Admin; the batch ids are those the import was sent with (the spreadsheet import has one per part of 500)
create function public.import_batches_undo(p_tenant_id uuid, p_batch_ids uuid[]) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_archived integer := 0;
  v_kept     integer := 0;
  v_already  integer := 0;
  r          record;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.lead_error('deny');
  end if;
  if p_batch_ids is null or cardinality(p_batch_ids) not between 1 and 50 then
    perform app.lead_error('invalid');
  end if;
  -- a Files import has its own undo (public.lead_import_undo): its ids are not accepted here
  if exists (select 1 from public.lead_intakes i where i.tenant_id = p_tenant_id and i.import_id = any (p_batch_ids)) then
    perform app.lead_error('invalid');
  end if;
  if not exists (select 1 from public.lead_intake_created c where c.tenant_id = p_tenant_id and c.import_id = any (p_batch_ids)) then
    perform app.lead_error('reference');
  end if;
  for r in
    select c.id as row_id, c.contact_id, c.lead_id, c.undone_at, l.status, l.archived_at as lead_archived, k.archived_at as contact_archived, k.erased_at
      from public.lead_intake_created c
      join public.leads l on l.tenant_id = c.tenant_id and l.id = c.lead_id
      join public.contacts k on k.tenant_id = c.tenant_id and k.id = c.contact_id
     where c.tenant_id = p_tenant_id and c.import_id = any (p_batch_ids)
     for update of l, k, c
  loop
    if r.undone_at is not null then
      v_already := v_already + 1;
      continue;
    end if;
    update public.lead_intake_created set undone_at = now() where id = r.row_id;
    if r.erased_at is not null or r.lead_archived is not null or r.contact_archived is not null then
      continue;   -- gone already: neither archived by us nor kept
    end if;
    if r.status <> 'new'
       or exists (select 1 from public.lead_touches t where t.tenant_id = p_tenant_id and t.lead_id = r.lead_id)
       or exists (select 1 from public.outbox_messages m where m.tenant_id = p_tenant_id and m.contact_id = r.contact_id)
       or (select count(*) from public.lead_arrivals a where a.tenant_id = p_tenant_id and a.contact_id = r.contact_id) > 1
       or exists (select 1 from public.quotes q where q.tenant_id = p_tenant_id and q.lead_id = r.lead_id)
       or exists (select 1 from public.orders o where o.tenant_id = p_tenant_id and o.lead_id = r.lead_id) then
      v_kept := v_kept + 1;   -- worked on since the import: kept as it is
      continue;
    end if;
    update public.leads l set archived_at = now() where l.tenant_id = p_tenant_id and l.id = r.lead_id;
    update public.contacts k set archived_at = now() where k.tenant_id = p_tenant_id and k.id = r.contact_id;
    v_archived := v_archived + 1;
  end loop;
  return jsonb_build_object('archived', v_archived, 'kept', v_kept, 'already_undone', v_already);
end;
$$;
revoke all on function public.import_batches_undo(uuid, uuid[]) from public, anon;
grant execute on function public.import_batches_undo(uuid, uuid[]) to authenticated;
comment on function public.import_batches_undo(uuid, uuid[]) is 'Import audit 997800: archives the people the older import (and the customers spreadsheet import) CREATED that nobody has worked on since; counts the rest (kept). Owner or Admin. A second call changes nothing (already_undone).';
