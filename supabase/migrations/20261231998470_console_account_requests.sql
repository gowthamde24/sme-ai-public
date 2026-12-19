-- Staff console P1, PR-8 "Account requests" (19 Dec 2026; reports/staff-console-p1p2-spec-19dec.md, PR-8). Four staff buttons, each on the shop owner's own request, each seen by the shop:
--   A. public.admin_plan_cancel(tenant, reason, confirm)          owner or finance, the word CANCEL, a fresh code. app.pricing_cancel_as_staff is public.pricing_cancel line for line without the
--      Owner check (cancel_at_period_end = true, the same audit_events row 'billing.cancel_requested'); it answers provider + provider_ref like pricing_cancel, so the API makes THE SAME provider
--      call as the shop's own cancel (cancel_subscription(at_period_end = true)). Nothing is refunded.
--   B. public.admin_deletion_cancel(tenant, request, reason, confirm)   owner, a fresh code; confirm = the business's exact name for a workspace request, the word CANCEL-DELETION for a person's
--      account request. app.deletion_cancel_as_staff and app.cancel_erasure_as_staff are the shop's deletion_cancel and cancel_erasure line for line, with cancelled_by = the staff member.
--   C. public.admin_member_remove(tenant, user, reason, confirm)  owner, confirm = the member's masked e-mail, a fresh code. app.remove_member_as_staff is remove_member line for line (leads and
--      opportunities unassigned, running work cancelled, invitations revoked, the same audit_events row). Never an Owner (the owner change below is the only way), never a staff login. The shop's trail
--      reason word: 'security_concern' when the staff reason is `incident`, else 'other'.
--   D. public.admin_owner_change(tenant, new, old, remove_old, reason, confirm name, confirm word)  owner, the business's exact name AND the word OWNER, a fresh code, a reason of at least 20 characters
--      naming the verification (a ticket id). The new owner must already be a member. Order: promote the new owner, THEN demote the old one to admin (then remove them when asked), so
--      app.protect_last_owner always passes. The shop's audit_events get the role changes (and the removal).
-- Each: a reason, one staff-log row the shop sees (app.support_action_word names it). The customer functions are NOT changed; the app copies are closed to every client role.
-- Way back: drop the four public and four app functions; put back app.support_action_word of 20261231998390. Rows already written stay.

-- the staff log knows the four new actions
do $do$
declare v_def text; v_name text;
begin
  select c.conname, pg_get_constraintdef(c.oid) into strict v_name, v_def from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%analysis%';
  if position('plan_cancel' in v_def) > 0 then
    return;
  end if;
  execute format('alter table admin.audit drop constraint %I', v_name);
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''analysis''::text', '''analysis''::text, ''plan_cancel''::text, ''deletion_cancel''::text, ''member_remove''::text, ''owner_change''::text');
end $do$;

-- the shop's activity log names each staff action as a closed word. Every P1 PR re-creates this with the FULL union of the P1 words, so whichever migration runs last leaves it complete.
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

-- A. ------------------------------------------------------------------------------------------------------------------------------
-- the body of public.pricing_cancel (20261231580000) without pricing.owner_only, for an active staff member; the balance document is pricing.balance_doc, the body of pricing_balance without its member check
create function app.pricing_cancel_as_staff(p_tenant_id uuid, p_actor uuid) returns jsonb
language plpgsql security definer set search_path = '' as
$$
begin
  if p_actor is null or not exists (select 1 from admin.staff s where s.user_id = p_actor and s.active) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  update pricing.subscriptions set cancel_at_period_end = true, updated_at = now() where tenant_id = p_tenant_id and status <> 'cancelled';
  perform app.write_audit_event(p_tenant_id, 'billing.cancel_requested', 'workspace', p_tenant_id, null, '{}'::jsonb);
  -- the API tells the provider too (it needs the reference, which no screen is given)
  return pricing.balance_doc(p_tenant_id) || coalesce((select jsonb_build_object('provider', s.provider, 'provider_ref', s.provider_ref) from pricing.subscriptions s where s.tenant_id = p_tenant_id), '{}'::jsonb);
end $$;
revoke all on function app.pricing_cancel_as_staff(uuid, uuid) from public, anon, authenticated, service_role;

create function public.admin_plan_cancel(p_tenant_id uuid, p_reason_code text, p_reason_text text, p_confirm text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_text  text;
  v_sub   pricing.subscriptions;
  v_out   jsonb;
begin
  v_staff := admin.staff_check(array['owner', 'finance']);
  if p_tenant_id is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  perform admin.act_confirm(p_confirm, 'CANCEL');
  perform admin.second_confirm();
  select * into v_sub from pricing.subscriptions s where s.tenant_id = p_tenant_id for update;
  if not found then
    raise exception 'not found' using errcode = '23503';   -- no plan to cancel (pay per use)
  end if;
  if v_sub.status = 'cancelled' or v_sub.cancel_at_period_end then
    raise exception 'already' using errcode = 'SM904';
  end if;
  v_out := app.pricing_cancel_as_staff(p_tenant_id, v_staff.user_id);
  perform admin.log(v_staff.user_id, 'plan_cancel', p_tenant_id, null, p_reason_code, left('Plan cancelled at the end of the paid period, on the owner''s request (nothing refunded): ' || v_text, 300), 'business', p_tenant_id::text, true);
  return v_out;
end $$;

-- B. ------------------------------------------------------------------------------------------------------------------------------
-- the body of public.cancel_erasure (20261012090000) without the Owner/Admin and second-factor checks (the staff check proved the staff member's own), cancelled_by = the staff member
create function app.cancel_erasure_as_staff(p_request_id uuid, p_actor uuid) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  r public.erasure_requests;
begin
  if p_actor is null or not exists (select 1 from admin.staff s where s.user_id = p_actor and s.active) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  select * into r from public.erasure_requests where id = p_request_id;
  if not found then
    perform app.erasure_deny();
  end if;
  perform pg_advisory_xact_lock(hashtextextended('erasure:' || r.tenant_id::text, 0));
  select * into r from public.erasure_requests where id = p_request_id for update;
  if r.status = 'cancelled' then
    return app.erasure_json(r, true);
  elsif r.status = 'executed' then
    perform app.erasure_state_error('SM303');
  elsif r.status <> 'pending' then
    perform app.erasure_state_error('SM301');
  end if;
  update public.erasure_requests set status = 'cancelled', cancelled_by = p_actor, cancelled_at = now()
   where id = r.id returning * into r;
  return app.erasure_json(r, false);
end $$;
revoke all on function app.cancel_erasure_as_staff(uuid, uuid) from public, anon, authenticated, service_role;

-- the body of public.deletion_cancel (20261116090000) without "the request is the caller's own"
create function app.deletion_cancel_as_staff(p_id uuid, p_actor uuid) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  d privacy.deletion_requests;
begin
  if p_actor is null or not exists (select 1 from admin.staff s where s.user_id = p_actor and s.active) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  select * into d from privacy.deletion_requests x where x.id = p_id for update;
  if not found then
    perform app.privacy_error('reference');
  end if;
  if d.status = 'cancelled' then
    return app.deletion_json(d);
  end if;
  if d.status <> 'scheduled' then
    perform app.privacy_error('state');
  end if;
  if d.kind = 'workspace' then
    perform app.cancel_erasure_as_staff(d.id, p_actor);
    perform app.write_audit_event(d.tenant_id, 'deletion.cancelled', 'deletion_request', d.id, null, '{}'::jsonb);
  else
    perform app.write_audit_event(m.tenant_id, 'deletion.cancelled', 'deletion_request', d.id, null, '{}'::jsonb) from public.memberships m where m.user_id = d.user_id;
  end if;
  update privacy.deletion_requests set status = 'cancelled', cancelled_at = app.outbox_now() where id = d.id returning * into d;
  return app.deletion_json(d);
end $$;
revoke all on function app.deletion_cancel_as_staff(uuid, uuid) from public, anon, authenticated, service_role;

create function public.admin_deletion_cancel(p_tenant_id uuid, p_request_id uuid, p_reason_code text, p_reason_text text, p_confirm text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_text  text;
  d       privacy.deletion_requests;
  v_out   jsonb;
begin
  v_staff := admin.staff_check(array['owner']);
  if p_tenant_id is null or p_request_id is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  select * into d from privacy.deletion_requests x where x.id = p_request_id for update;
  -- only a request of THIS business: its workspace request, or the account request of one of its members
  if not found or (d.kind = 'workspace' and d.tenant_id is distinct from p_tenant_id)
     or (d.kind = 'account' and not exists (select 1 from public.memberships m where m.tenant_id = p_tenant_id and m.user_id = d.user_id)) then
    raise exception 'not found' using errcode = '23503';
  end if;
  perform admin.act_confirm(p_confirm, case when d.kind = 'workspace' then (select t.name from public.tenants t where t.id = p_tenant_id) else 'CANCEL-DELETION' end);
  perform admin.second_confirm();
  if d.status = 'cancelled' then
    raise exception 'already' using errcode = 'SM904';
  end if;
  if d.status <> 'scheduled' then
    raise exception 'not a scheduled deletion' using errcode = '22023';   -- executed or blocked: nothing to cancel
  end if;
  v_out := app.deletion_cancel_as_staff(d.id, v_staff.user_id);
  perform admin.log(v_staff.user_id, 'deletion_cancel', p_tenant_id, null, p_reason_code,
                    left((case when d.kind = 'workspace' then 'Deletion of this workspace cancelled' else 'A member''s account deletion cancelled' end) || ', on the owner''s written request: ' || v_text, 300), 'business', p_tenant_id::text, true);
  return v_out;
end $$;

-- C. ------------------------------------------------------------------------------------------------------------------------------
-- the body of public.remove_member (20261118090000) for an active staff member removing someone else (never "leaving"), with the rights of an Owner: an Owner is never removed this way
create function app.remove_member_as_staff(p_tenant_id uuid, p_user_id uuid, p_reason text, p_actor uuid) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  m public.memberships;
  v_leads integer; v_opps integer; v_runs integer; v_inv integer;
begin
  if p_actor is null or not exists (select 1 from admin.staff s where s.user_id = p_actor and s.active) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_tenant_id is null or p_user_id is null or p_user_id = p_actor then
    perform app.invite_error('deny');
  end if;
  if not app.member_reason_ok(p_reason) or p_reason = 'left' then
    perform app.invite_error('invalid');
  end if;
  select * into m from public.memberships x where x.tenant_id = p_tenant_id and x.user_id = p_user_id for update;
  if not found then
    perform app.invite_error('no_member');
  end if;
  if m.role = 'owner' then
    perform app.invite_error('role');
  end if;

  update public.leads set owner_user_id = null where tenant_id = p_tenant_id and owner_user_id = p_user_id;
  get diagnostics v_leads = row_count;
  update public.opportunities set owner_user_id = null where tenant_id = p_tenant_id and owner_user_id = p_user_id;
  get diagnostics v_opps = row_count;
  update public.agent_runs set status = 'cancelled', cancel_requested_at = now(), cancelled_by = p_actor, finished_at = now(), error_code = 'cancelled'
   where tenant_id = p_tenant_id and started_by = p_user_id and status = 'running';
  get diagnostics v_runs = row_count;
  update team.invitations set status = 'revoked', revoked_by = p_actor, revoked_at = now() where tenant_id = p_tenant_id and created_by = p_user_id and status = 'pending';
  get diagnostics v_inv = row_count;
  delete from public.memberships where id = m.id;
  perform app.write_audit_event(p_tenant_id, 'member.removed', 'membership', m.id, jsonb_build_object('role', m.role::text), null,
                                jsonb_build_object('reason', p_reason, 'leads_unassigned', v_leads, 'opportunities_unassigned', v_opps, 'runs_cancelled', v_runs, 'invitations_revoked', v_inv));
  return jsonb_build_object('user_id', p_user_id, 'removed', true, 'leads_unassigned', v_leads, 'opportunities_unassigned', v_opps, 'runs_cancelled', v_runs, 'invitations_revoked', v_inv);
end $$;
revoke all on function app.remove_member_as_staff(uuid, uuid, text, uuid) from public, anon, authenticated, service_role;

create function public.admin_member_remove(p_tenant_id uuid, p_user_id uuid, p_reason_code text, p_reason_text text, p_confirm text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff  admin.staff;
  v_text   text;
  v_role   public.app_role;
  v_masked text;
  v_out    jsonb;
begin
  v_staff := admin.staff_check(array['owner']);
  if p_tenant_id is null or p_user_id is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  select m.role into v_role from public.memberships m where m.tenant_id = p_tenant_id and m.user_id = p_user_id;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  -- never a staff login, never an Owner (ownership moves only through admin_owner_change, with its verification)
  if v_role = 'owner' or exists (select 1 from admin.staff s where s.user_id = p_user_id) then
    raise exception 'not allowed for this person' using errcode = 'SM907';
  end if;
  v_masked := admin.mask_email((select u.email from auth.users u where u.id = p_user_id));
  if v_masked is null then
    raise exception 'no e-mail to confirm with' using errcode = 'SM908';
  end if;
  perform admin.act_confirm(p_confirm, v_masked);
  perform admin.second_confirm();
  v_out := app.remove_member_as_staff(p_tenant_id, p_user_id, case when p_reason_code = 'incident' then 'security_concern' else 'other' end, v_staff.user_id);
  perform admin.log(v_staff.user_id, 'member_remove', p_tenant_id, null, p_reason_code, left('Removed a member (' || v_masked || '), on the owner''s request: ' || v_text, 300), 'business', p_tenant_id::text, true);
  return v_out;
end $$;

-- D. ------------------------------------------------------------------------------------------------------------------------------
create function public.admin_owner_change(p_tenant_id uuid, p_new_owner uuid, p_old_owner uuid, p_remove_old boolean, p_reason_code text, p_reason_text text, p_confirm_name text, p_confirm_word text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_text  text;
  v_new   public.memberships;
  v_old   public.memberships;
begin
  v_staff := admin.staff_check(array['owner']);
  if p_tenant_id is null or p_new_owner is null or p_old_owner is null or p_remove_old is null or p_new_owner = p_old_owner then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  if char_length(v_text) < 20 then
    raise exception 'the reason must name the verification (a ticket id), in at least 20 characters' using errcode = 'SM946';
  end if;
  perform admin.act_confirm(p_confirm_name, (select t.name from public.tenants t where t.id = p_tenant_id and t.archived_at is null));
  perform admin.act_confirm(p_confirm_word, 'OWNER');
  perform admin.second_confirm();
  if exists (select 1 from admin.staff s where s.user_id in (p_new_owner, p_old_owner)) then
    raise exception 'not allowed for a staff login' using errcode = 'SM907';
  end if;
  perform 1 from public.tenants t where t.id = p_tenant_id for update;
  select * into v_new from public.memberships m where m.tenant_id = p_tenant_id and m.user_id = p_new_owner for update;
  if not found then
    raise exception 'the new owner is not a member' using errcode = '23503';
  end if;
  select * into v_old from public.memberships m where m.tenant_id = p_tenant_id and m.user_id = p_old_owner for update;
  if not found or v_old.role <> 'owner' then
    raise exception 'that person is not an owner of this business' using errcode = '22023';
  end if;
  -- 1. the new owner first (so the business always keeps an owner: app.protect_last_owner)
  if v_new.role <> 'owner' then
    update public.memberships set role = 'owner' where id = v_new.id;
    perform app.write_audit_event(p_tenant_id, 'member.role_changed', 'membership', v_new.id, jsonb_build_object('role', v_new.role::text), jsonb_build_object('role', 'owner'), jsonb_build_object('reason', 'role_changed'));
  end if;
  -- 2. then the old owner becomes an admin
  update public.memberships set role = 'admin' where id = v_old.id;
  perform app.write_audit_event(p_tenant_id, 'member.role_changed', 'membership', v_old.id, jsonb_build_object('role', 'owner'), jsonb_build_object('role', 'admin'), jsonb_build_object('reason', 'role_changed'));
  -- 3. and leaves, when asked (the shop's own removal, with all its side effects)
  if p_remove_old then
    perform app.remove_member_as_staff(p_tenant_id, p_old_owner, 'other', v_staff.user_id);
  end if;
  perform admin.log(v_staff.user_id, 'owner_change', p_tenant_id, null, p_reason_code,
                    left('Owner changed after a verified ownership dispute' || case when p_remove_old then ' (the old owner was removed)' else ' (the old owner is now an admin)' end || ': ' || v_text, 300),
                    'business', p_tenant_id::text, true);
  return jsonb_build_object('new_owner', p_new_owner, 'old_owner', p_old_owner, 'old_owner_now', case when p_remove_old then 'removed' else 'admin' end);
end $$;

revoke all on function public.admin_plan_cancel(uuid, text, text, text), public.admin_deletion_cancel(uuid, uuid, text, text, text), public.admin_member_remove(uuid, uuid, text, text, text),
                       public.admin_owner_change(uuid, uuid, uuid, boolean, text, text, text, text) from public, anon;
grant execute on function public.admin_plan_cancel(uuid, text, text, text), public.admin_deletion_cancel(uuid, uuid, text, text, text), public.admin_member_remove(uuid, uuid, text, text, text),
                          public.admin_owner_change(uuid, uuid, uuid, boolean, text, text, text, text) to authenticated;
