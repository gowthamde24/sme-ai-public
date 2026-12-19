-- Staff console P2-B "Correct the business type" (19 Dec 2026; reports/staff-console-p1p2-spec-19dec.md, P2): support corrects a business's type (its pack) on the owner's request.
--   * app.workspace_pack_set_as_staff(tenant, pack, actor): the body of public.workspace_pack_set (newest body: 20261231992660), line for line (the same pack check, the same refusals: 22023 for a
--     malformed code, SM702 for a pack that is not preview or published, 23503 for a business without its pack row; the same update of packs.workspace_pack with source 'owner', the same
--     app.apply_pack_fields, the same audit_events row 'workspace_pack.choose'; the same pack again is the same no-op), WITHOUT its Owner check (a staff member holds no workspace role).
--     chosen_by and the added fields' created_by are the staff member. It answers a small object instead of public.workspace_pack_get (that read is for members only):
--     {changed, pack, version, source, from}. Not callable by any client role. The customer function is NOT changed.
--   * public.admin_business_pack_set(tenant, pack, reason_code, reason_text, confirm): staff owner or support (as admin_profile_fix), a reason, the typed word PACK and a fresh authenticator code
--     (admin.second_confirm): the shop's own change is Owner-only behind a strong sign-in (PUT /v1/tenants/{t}/pack, OwnerStrong), so the staff copy asks the owner-level step-up too.
--     One staff-log row 'pack_fix' the shop sees, only when something changed (the same pack again changes nothing and writes nothing, as the shop's own). The row names the field, never the
--     pack codes (they are in the shop's own audit_events row).
--   * app.support_action_word: every word of 20261231998510 kept, plus pack_fix. NOTE for the merge: another P2 migration may also re-create this function; whichever merges second keeps the UNION.
-- Way back: drop the two functions; put back app.support_action_word of 20261231998510. Rows already written stay.

-- the staff log knows the new action
do $do$
declare v_def text; v_name text;
begin
  select c.conname, pg_get_constraintdef(c.oid) into strict v_name, v_def from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%analysis%';
  if position('pack_fix' in v_def) > 0 then
    return;
  end if;
  execute format('alter table admin.audit drop constraint %I', v_name);
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''analysis''::text', '''analysis''::text, ''pack_fix''::text');
end $do$;

-- the body of public.workspace_pack_set (20261231992660) with p_actor in place of auth.uid() and without the Owner check
create function app.workspace_pack_set_as_staff(p_tenant_id uuid, p_pack text, p_actor uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  w packs.workspace_pack;
  v packs.pack_versions;
begin
  if p_actor is null or p_tenant_id is null or not exists (select 1 from admin.staff s where s.user_id = p_actor and s.active) then
    perform app.pack_error('deny');
  end if;
  if p_pack is null or p_pack !~ '^[a-z][a-z0-9_]{1,30}$' then
    perform app.pack_error('invalid');
  end if;
  select * into v from packs.pack_versions x where x.code = p_pack and x.status in ('preview', 'published') order by x.version desc limit 1;
  if not found then
    perform app.pack_error('unavailable');
  end if;
  select * into w from packs.workspace_pack x where x.tenant_id = p_tenant_id for update;
  if not found then
    perform app.pack_error('reference');
  end if;
  if w.pack_code = v.code and w.pack_version = v.version and w.source not in ('default', 'legacy') then
    return jsonb_build_object('changed', false, 'pack', w.pack_code, 'version', w.pack_version, 'source', w.source, 'from', w.pack_code);
  end if;
  update packs.workspace_pack x
     set pack_code = v.code, pack_version = v.version, source = 'owner', chosen_by = p_actor, chosen_at = now()
   where x.tenant_id = p_tenant_id;
  perform app.apply_pack_fields(p_tenant_id, v.code, v.version, p_actor);
  perform app.write_audit_event(p_tenant_id, 'workspace_pack.choose', 'workspace_pack', p_tenant_id, null,
                                jsonb_build_object('pack', v.code, 'version', v.version, 'source', 'owner', 'from', w.pack_code));
  return jsonb_build_object('changed', true, 'pack', v.code, 'version', v.version, 'source', 'owner', 'from', w.pack_code);
end;
$$;
revoke all on function app.workspace_pack_set_as_staff(uuid, text, uuid) from public, anon, authenticated, service_role;

-- the staff entry: owner or support, a reason, the word PACK, a fresh code; one staff-log row the shop sees when the type changed
create function public.admin_business_pack_set(p_tenant_id uuid, p_pack text, p_reason_code text, p_reason_text text, p_confirm text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_text  text;
  v_out   jsonb;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_tenant_id is null or p_pack is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  perform admin.act_confirm(p_confirm, 'PACK');
  perform admin.second_confirm();
  if not exists (select 1 from public.tenants t where t.id = p_tenant_id and t.archived_at is null) then
    raise exception 'not found' using errcode = '23503';
  end if;
  v_out := app.workspace_pack_set_as_staff(p_tenant_id, p_pack, v_staff.user_id);
  if (v_out ->> 'changed')::boolean then
    perform admin.log(v_staff.user_id, 'pack_fix', p_tenant_id, null, p_reason_code, left('Corrected the business type: ' || v_text, 300), 'business', p_tenant_id::text, true);
  end if;
  return v_out;
end $$;
revoke all on function public.admin_business_pack_set(uuid, text, text, text, text) from public, anon;
grant execute on function public.admin_business_pack_set(uuid, text, text, text, text) to authenticated;

-- the shop's activity log word for each staff action: every word of 20261231998510 kept, plus pack_fix. Whichever P2 migration runs last must hold the FULL union.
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
           when 'pack_fix' then 'pack_fix'
           else 'change' end
$$;
revoke all on function app.support_action_word(text) from public, anon, authenticated, service_role;
