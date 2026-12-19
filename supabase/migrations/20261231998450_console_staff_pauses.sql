-- Staff console P1 PR-6 "Pause what floods" (19 Dec 2026; reports/staff-console-p1p2-spec-19dec.md, PR-6). Owner or support, with a reason. STAFF PAUSE ONLY: the shop resumes, with its own button.
--   * public.admin_pause(tenant, kind, id, reason_code, reason_text): kind is one of lead_source, sheet_link, crm_push (id = crm_connections.id), webhook, campaign, outreach_batch,
--     outreach_rule, task. Each kind writes exactly what the shop's own pause writes (lead_source_set_status 'paused', lead_sheet_link_action 'pause', crm_connection_update p_active false,
--     webhook_endpoint_update p_active false, campaign_set_state 'pause' with its audit_events row, outreach_batch_state / outreach_rule_state / task_set_state 'pause', task_set_state with its
--     audit_events row), the same state rules (a campaign or a task only from approved or running, a batch only while running, a rule only while on), with ONE difference: a batch, a rule and a
--     task carry the new pause word `staff` instead of `owner`. The shop's resume accepts a `staff` pause as it accepts an `owner` one (its resume refuses only a minutes-cap pause and a
--     spending-cap pause that is still over its cap). The customer functions are NOT changed; staff hold no workspace role, so they could not call them.
--   * A row of another business, or no such row: 23503. A row in a state the shop could not pause either: 22023. One staff-log row `staff_pause` that the shop sees.
--   * The three pause-word CHECKs (outreach_batches.paused_reason, outreach_rules.paused_reason, tasks.pause_reason) also allow `staff`; the coupled CHECKs (status/active against the reason) stay.
-- Way back: drop public.admin_pause; set every `staff` pause word to `owner`; put the three CHECKs back without `staff`. The audit word stays (rows were written with it).

-- the staff log knows the new action
do $do$
declare v_def text; v_name text;
begin
  select c.conname, pg_get_constraintdef(c.oid) into strict v_name, v_def from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%analysis%';
  if position('staff_pause' in v_def) > 0 then
    return;
  end if;
  execute format('alter table admin.audit drop constraint %I', v_name);
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''analysis''::text', '''analysis''::text, ''staff_pause''::text');
end $do$;

-- the pause word `staff` (only the closed-list CHECK of each column changes; it is found by its column and its word 'owner')
do $do$
declare
  r      record;
  v_name text;
  v_def  text;
begin
  for r in select * from (values ('public.outreach_batches', 'paused_reason'), ('public.outreach_rules', 'paused_reason'), ('public.tasks', 'pause_reason')) v(tbl, col) loop
    select c.conname, pg_get_constraintdef(c.oid) into strict v_name, v_def from pg_constraint c
     where c.conrelid = r.tbl::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%' || r.col || ' = ANY%' and pg_get_constraintdef(c.oid) like '%''owner''::text%';
    if position('''staff''::text' in v_def) > 0 then
      continue;
    end if;
    execute format('alter table %s drop constraint %I', r.tbl, v_name);
    execute format('alter table %s add constraint %I ', r.tbl, v_name) || replace(v_def, '''owner''::text', '''owner''::text, ''staff''::text');
  end loop;
end $do$;

create function public.admin_pause(p_tenant_id uuid, p_kind text, p_id uuid, p_reason_code text, p_reason_text text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_text  text;
  v_label text;
  v_found boolean;
  l       public.lead_sheet_links;
  c       public.campaigns;
  b       public.outreach_batches;
  r       public.outreach_rules;
  t       public.tasks;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_tenant_id is null or p_id is null or p_kind is null
     or p_kind not in ('lead_source', 'sheet_link', 'crm_push', 'webhook', 'campaign', 'outreach_batch', 'outreach_rule', 'task') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);

  if p_kind = 'lead_source' then
    -- public.lead_source_set_status(tenant, id, 'paused') (20261205090000, 20261231890000)
    update public.lead_sources set status = 'paused', updated_at = app.outbox_now() where tenant_id = p_tenant_id and id = p_id;
    v_found := found;
    v_label := 'Paused a lead source';
  elsif p_kind = 'sheet_link' then
    -- public.lead_sheet_link_action(tenant, id, 'pause') (20261205090000)
    select * into l from public.lead_sheet_links x where x.tenant_id = p_tenant_id and x.id = p_id for update;
    v_found := found;
    if v_found then
      update public.lead_sheet_links set status = 'paused', updated_at = app.outbox_now() where id = p_id;
    end if;
    v_label := 'Paused a Google Sheet link';
  elsif p_kind = 'crm_push' then
    -- public.crm_connection_update(tenant, type, p_active => false) (20261231992330), the connection named by its id
    update public.crm_connections x set active = false, failing_since = x.failing_since, updated_at = now() where x.tenant_id = p_tenant_id and x.id = p_id;
    v_found := found;
    v_label := 'Paused sending leads to a CRM';
  elsif p_kind = 'webhook' then
    -- public.webhook_endpoint_update(tenant, id, p_active => false) (20261231997500)
    update public.webhook_endpoints e set active = false, failing_since = e.failing_since, updated_at = now() where e.tenant_id = p_tenant_id and e.id = p_id;
    v_found := found;
    v_label := 'Paused a webhook';
  elsif p_kind = 'campaign' then
    -- public.campaign_set_state(tenant, id, 'pause') (20261124090100): only from approved or running; its audit_events row
    select * into c from public.campaigns x where x.tenant_id = p_tenant_id and x.id = p_id for update;
    v_found := found;
    if v_found then
      if c.status not in ('approved', 'running') then
        raise exception 'the campaign is not in a state that allows this' using errcode = '22023';
      end if;
      update public.campaigns set status = 'paused', paused_at = now() where id = c.id returning * into c;
      perform app.write_audit_event(p_tenant_id, 'campaign.pause', 'campaign', c.id, null, jsonb_build_object('status', c.status));
    end if;
    v_label := 'Paused a campaign';
  elsif p_kind = 'outreach_batch' then
    -- public.outreach_batch_state(tenant, id, 'pause') (20261206090000, 20261210090200): only while running; the pause word `staff`
    select * into b from public.outreach_batches x where x.tenant_id = p_tenant_id and x.id = p_id for update;
    v_found := found;
    if v_found then
      if b.status <> 'running' then
        raise exception 'not in a state that allows this' using errcode = '22023';
      end if;
      update public.outreach_batches set status = 'paused', paused_reason = 'staff', paused_at = app.outbox_now() where id = b.id;
    end if;
    v_label := 'Paused a calling list';
  elsif p_kind = 'outreach_rule' then
    -- public.outreach_rule_state(tenant, id, 'pause') (20261206090000): only while on; the pause word `staff`
    select * into r from public.outreach_rules x where x.tenant_id = p_tenant_id and x.id = p_id for update;
    v_found := found;
    if v_found then
      if not r.active then
        raise exception 'not in a state that allows this' using errcode = '22023';
      end if;
      update public.outreach_rules set active = false, paused_reason = 'staff', paused_at = app.outbox_now() where id = r.id;
    end if;
    v_label := 'Paused a standing rule';
  else
    -- public.task_set_state(tenant, id, 'pause') (20261207090000): only from approved or running; the pause word `staff`; its audit_events row
    select * into t from public.tasks x where x.id = p_id and x.tenant_id = p_tenant_id for update;
    v_found := found;
    if v_found then
      if t.status not in ('approved', 'running') then
        raise exception 'the task is not in a state that allows this' using errcode = '22023';
      end if;
      update public.tasks set status = 'paused', pause_reason = 'staff' where id = t.id returning * into t;
      perform app.write_audit_event(p_tenant_id, 'task.pause', 'task', t.id, null, '{}'::jsonb);
    end if;
    v_label := 'Paused a plan';
  end if;

  if not v_found then
    raise exception 'not found' using errcode = '23503';
  end if;
  perform admin.log(v_staff.user_id, 'staff_pause', p_tenant_id, null, p_reason_code, v_label || ': ' || v_text, 'business', p_tenant_id::text, true);
  return jsonb_build_object('kind', p_kind, 'id', p_id, 'paused', true);
end $$;
revoke all on function public.admin_pause(uuid, text, uuid, text, text) from public, anon;
grant execute on function public.admin_pause(uuid, text, uuid, text, text) to authenticated;

-- the shop's activity log names every customer-visible staff action with its own word (all the P1 words, so each P1 migration may come in any order)
create or replace function app.support_action_word(p_action text) returns text language sql immutable set search_path = '' as
$$
  select case p_action
           when 'access' then 'view' when 'read' then 'view'
           when 'pause' then 'pause' when 'resume' then 'resume'
           when 'credit' then 'credit' when 'debit' then 'debit' when 'credit_note' then 'credit_note' when 'resend_invoice' then 'resend_invoice'
           when 'unmask' then 'unmask'
           when 'number_state' then 'number_state' when 'kyc_reset' then 'kyc_reset' when 'number_renewal' then 'number_renewal' when 'dnc_add' then 'dnc_add'
           when 'staff_pause' then 'staff_pause' when 'call_hangup' then 'call_hangup' when 'key_revoke' then 'key_revoke' when 'calendar_revoke' then 'calendar_revoke'
           when 'sessions_end' then 'sessions_end' when 'plan_cancel' then 'plan_cancel' when 'deletion_cancel' then 'deletion_cancel' when 'member_remove' then 'member_remove'
           when 'owner_change' then 'owner_change' when 'profile_fix' then 'profile_fix' when 'stock_told' then 'stock_told' when 'number_release' then 'number_release'
           else 'change' end
$$;
revoke all on function app.support_action_word(text) from public, anon, authenticated, service_role;
