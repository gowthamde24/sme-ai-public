-- Staff console P1, PR-9 "Correct the profile" (19 Dec 2026; reports/staff-console-p1p2-spec-19dec.md, PR-9): support corrects a business's name, town, GSTIN and billing details on the owner's request.
--   * app.workspace_business_set_as_staff(tenant, patch, actor): the name and city parts of public.workspace_business_set (20261231640000), line for line (same validation, same tenants / workspace.profiles
--     columns, the same audit_events row 'workspace.business_saved'), WITHOUT its workspace-role check (a staff member holds no workspace role). Only the keys name and city: the business type (pack) is P2.
--   * app.business_profile_set_as_staff(tenant, gstin, actor): public.business_profile_set (20261121090000), the GSTIN checked by app.gstin_is_valid.
--   * app.business_profile_set_billing_as_staff(tenant, five fields, actor): public.business_profile_set_billing (20261231992793), all five fields at once, as the original.
--     The customer's app.require_aal2() (a recent sign-in of a SHOP login) is part of the role check that is replaced: staff_check already demands aal2 and a live staff session.
--     The three customer functions are NOT changed. The three copies are not callable by any client role.
--   * public.admin_profile_fix(tenant, patch, reason_code, reason_text): owner or support, a reason; keys name, city, gstin, billing ({legal_name, address, city, state_code, pin}, all five); any other key is
--     refused (22023). One staff-log row 'profile_fix' the shop sees, naming the fields changed, never their values.
--   * app.support_action_word: every existing word kept, plus the words of all staff console P1 actions (PR-6 to PR-12), each its own word.
-- Way back: drop the four functions; put back app.support_action_word of 20261231998390. Rows already written stay.

do $do$
declare v_def text; v_name text;
begin
  select c.conname, pg_get_constraintdef(c.oid) into strict v_name, v_def from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%analysis%';
  if position('profile_fix' in v_def) > 0 then
    return;
  end if;
  execute format('alter table admin.audit drop constraint %I', v_name);
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''analysis''::text', '''analysis''::text, ''profile_fix''::text');
end $do$;

-- the name and city parts of public.workspace_business_set (20261231640000) with p_actor in place of auth.uid() and without the workspace-role check
create function app.workspace_business_set_as_staff(p_tenant_id uuid, p_patch jsonb, p_actor uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid     uuid := p_actor;
  v_name    text;
  v_city    text;
  v_changed text[] := '{}';
begin
  if v_uid is null or p_tenant_id is null or not exists (select 1 from admin.staff s where s.user_id = v_uid and s.active) then
    perform app.workspace_error('deny');
  end if;
  if p_patch is null or jsonb_typeof(p_patch) <> 'object' or p_patch = '{}'::jsonb
     or exists (select 1 from jsonb_object_keys(p_patch) k where k not in ('name', 'city')) then
    perform app.workspace_error('invalid');
  end if;
  insert into workspace.profiles (tenant_id) values (p_tenant_id) on conflict (tenant_id) do nothing;

  -- the name (the workspace's own)
  if p_patch ? 'name' then
    v_name := btrim(coalesce(p_patch ->> 'name', ''));
    if jsonb_typeof(p_patch -> 'name') <> 'string' or char_length(v_name) not between 1 and 120 or not app.text_is_clean(v_name) then
      perform app.workspace_error('invalid');
    end if;
    update public.tenants set name = v_name where id = p_tenant_id;
    v_changed := array_append(v_changed, 'name');
  end if;

  if p_patch ? 'city' then
    v_city := nullif(btrim(coalesce(p_patch ->> 'city', '')), '');
    if p_patch -> 'city' <> 'null'::jsonb and (jsonb_typeof(p_patch -> 'city') <> 'string' or v_city is null or char_length(v_city) not between 2 and 80 or not app.text_is_clean(v_city)) then
      perform app.workspace_error('invalid');
    end if;
    update workspace.profiles set town = v_city where tenant_id = p_tenant_id;
    v_changed := array_append(v_changed, 'city');
  end if;

  update workspace.profiles set updated_by = v_uid, updated_at = now() where tenant_id = p_tenant_id;
  perform app.write_audit_event(p_tenant_id, 'workspace.business_saved', 'workspace', p_tenant_id, null, jsonb_build_object('changed', to_jsonb(v_changed)));
  return app.workspace_business_json(p_tenant_id);
end;
$$;
revoke all on function app.workspace_business_set_as_staff(uuid, jsonb, uuid) from public, anon, authenticated, service_role;

-- the body of public.business_profile_set (20261121090000) with p_actor in place of auth.uid() and without the workspace-role check
create function app.business_profile_set_as_staff(p_tenant_id uuid, p_gstin text, p_actor uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_g text := nullif(upper(regexp_replace(coalesce(p_gstin, ''), '\s', '', 'g')), '');
begin
  if p_actor is null or p_tenant_id is null or not exists (select 1 from admin.staff s where s.user_id = p_actor and s.active) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if v_g is not null and not app.gstin_is_valid(v_g) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  insert into public.business_profile (tenant_id, gstin, updated_by) values (p_tenant_id, v_g, p_actor)
  on conflict (tenant_id) do update set gstin = excluded.gstin, updated_by = excluded.updated_by, updated_at = now();
  return jsonb_build_object('gstin', v_g);
end;
$$;
revoke all on function app.business_profile_set_as_staff(uuid, text, uuid) from public, anon, authenticated, service_role;

-- the body of public.business_profile_set_billing (20261231992793) with p_actor in place of auth.uid() and without the workspace-role check
create function app.business_profile_set_billing_as_staff(p_tenant_id uuid, p_legal_name text, p_address text, p_city text, p_state_code text, p_pin text, p_actor uuid) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_name  text := nullif(btrim(coalesce(p_legal_name, '')), '');
  v_addr  text := nullif(btrim(coalesce(p_address, '')), '');
  v_city  text := nullif(btrim(coalesce(p_city, '')), '');
  v_state text := nullif(btrim(coalesce(p_state_code, '')), '');
  v_pin   text := nullif(regexp_replace(coalesce(p_pin, ''), '\s', '', 'g'), '');
begin
  if p_actor is null or p_tenant_id is null or not exists (select 1 from admin.staff s where s.user_id = p_actor and s.active) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if (v_name is not null and (char_length(v_name) not between 2 and 200 or not app.text_is_clean(v_name)))
     or (v_addr is not null and (char_length(v_addr) not between 5 and 300 or not app.text_is_clean(v_addr)))
     or (v_city is not null and (char_length(v_city) not between 2 and 80 or not app.text_is_clean(v_city)))
     or (v_state is not null and v_state !~ '^(0[1-9]|[12][0-9]|3[0-8]|97|99)$')
     or (v_pin is not null and v_pin !~ '^[1-9][0-9]{5}$') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  insert into public.business_profile (tenant_id, legal_name, billing_address, billing_city, billing_state_code, billing_pin, updated_by)
  values (p_tenant_id, v_name, v_addr, v_city, v_state, v_pin, p_actor)
  on conflict (tenant_id) do update
    set legal_name = excluded.legal_name, billing_address = excluded.billing_address, billing_city = excluded.billing_city,
        billing_state_code = excluded.billing_state_code, billing_pin = excluded.billing_pin, updated_by = excluded.updated_by, updated_at = now();
  return jsonb_build_object('legal_name', v_name, 'billing_address', v_addr, 'billing_city', v_city, 'billing_state_code', v_state, 'billing_pin', v_pin);
end $$;
revoke all on function app.business_profile_set_billing_as_staff(uuid, text, text, text, text, text, uuid) from public, anon, authenticated, service_role;

-- the staff entry: owner or support, a reason, the four closed keys; one staff-log row the shop sees, naming the fields (never their values)
create function public.admin_profile_fix(p_tenant_id uuid, p_patch jsonb, p_reason_code text, p_reason_text text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff  admin.staff;
  v_text   text;
  v_b      jsonb := p_patch -> 'billing';
  v_fields text[] := '{}';
  v_bp     public.business_profile;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  -- (nested, so that no key function ever runs on a value that is not an object)
  if p_tenant_id is null or p_patch is null or jsonb_typeof(p_patch) <> 'object' or p_patch = '{}'::jsonb then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  if exists (select 1 from jsonb_object_keys(p_patch) k where k not in ('name', 'city', 'gstin', 'billing'))
     or (p_patch ? 'gstin' and jsonb_typeof(p_patch -> 'gstin') not in ('string', 'null'))
     or (p_patch ? 'billing' and jsonb_typeof(v_b) <> 'object') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  -- the billing details are all five at once, as the shop's own form sends them (a missing one would silently clear it)
  if p_patch ? 'billing' then
    if (select count(*) from jsonb_object_keys(v_b) k where k in ('legal_name', 'address', 'city', 'state_code', 'pin')) <> 5
       or exists (select 1 from jsonb_object_keys(v_b) k where k not in ('legal_name', 'address', 'city', 'state_code', 'pin'))
       or exists (select 1 from jsonb_each(v_b) e where jsonb_typeof(e.value) not in ('string', 'null')) then
      raise exception 'invalid input' using errcode = '22023';
    end if;
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  if not exists (select 1 from public.tenants t where t.id = p_tenant_id and t.archived_at is null) then
    raise exception 'not found' using errcode = '23503';
  end if;

  if p_patch ? 'name' or p_patch ? 'city' then
    perform app.workspace_business_set_as_staff(p_tenant_id, p_patch - 'gstin' - 'billing', v_staff.user_id);
    if p_patch ? 'name' then
      v_fields := array_append(v_fields, 'name');
    end if;
    if p_patch ? 'city' then
      v_fields := array_append(v_fields, 'town');
    end if;
  end if;
  if p_patch ? 'gstin' then
    perform app.business_profile_set_as_staff(p_tenant_id, p_patch ->> 'gstin', v_staff.user_id);
    v_fields := array_append(v_fields, 'GSTIN');
  end if;
  if p_patch ? 'billing' then
    perform app.business_profile_set_billing_as_staff(p_tenant_id, v_b ->> 'legal_name', v_b ->> 'address', v_b ->> 'city', v_b ->> 'state_code', v_b ->> 'pin', v_staff.user_id);
    v_fields := array_append(v_fields, 'billing details');
  end if;

  perform admin.log(v_staff.user_id, 'profile_fix', p_tenant_id, null, p_reason_code, left('Corrected the business''s ' || array_to_string(v_fields, ', ') || ': ' || v_text, 300), 'business', p_tenant_id::text, true);
  select * into v_bp from public.business_profile b where b.tenant_id = p_tenant_id;
  return jsonb_build_object(
    'changed', to_jsonb(v_fields),
    'name', (select t.name from public.tenants t where t.id = p_tenant_id),
    'city', (select p.town from workspace.profiles p where p.tenant_id = p_tenant_id),
    'gstin', v_bp.gstin,
    'billing', jsonb_build_object('legal_name', v_bp.legal_name, 'address', v_bp.billing_address, 'city', v_bp.billing_city, 'state_code', v_bp.billing_state_code, 'pin', v_bp.billing_pin));
end $$;
revoke all on function public.admin_profile_fix(uuid, jsonb, text, text) from public, anon;
grant execute on function public.admin_profile_fix(uuid, jsonb, text, text) to authenticated;

-- the shop's activity log word for each staff action: every word of 20261231998390 kept, plus the staff console P1 actions (PR-6 to PR-12), each its own word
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
