-- Admin console, buttons for what was terminal-only (owner order 13 Dec 2026, reports/console-by-morning-13dec.md; contract docs/contracts/admin-console-plus.md).
-- Every function proves the staff row, the role, the second factor and the live session FIRST (admin.staff_check), asks for a reason in words, and writes one audit row. The dangerous ones are owner only, ask for the
-- typed confirmation and a fresh authenticator code (admin.second_confirm, 5 minutes). Nothing here is called by a client unless the API switch ADMIN_ACTIONS is on.
-- Also: a fourth staff role `viewer` (read-only, analysis pages only), and a staff status on an early-access entry (new / reached / set_up / closed).

-- ------------------------------------------------------------------------------------------------------------------------------ the viewer role
do $do$
declare v_name text;
begin
  select c.conname into v_name from pg_constraint c where c.conrelid = 'admin.staff'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%finance%';
  if v_name is not null then
    execute format('alter table admin.staff drop constraint %I', v_name);
  end if;
  alter table admin.staff add constraint staff_role_check check (role in ('owner', 'support', 'finance', 'viewer'));
end $do$;

-- the operator's registration accepts it (exact-text patch: stops if the function is not the one this migration expects)
do $patch$
declare
  v_def text := pg_get_functiondef('app.operator_register_staff(text, text, text)'::regprocedure);
  v_old constant text := $o$p_role not in ('owner', 'support', 'finance')$o$;
begin
  if position('''viewer''' in v_def) > 0 then
    return;
  end if;
  if (length(v_def) - length(replace(v_def, v_old, ''))) <> length(v_old) then
    raise exception 'console actions: operator_register_staff is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, $n$p_role not in ('owner', 'support', 'finance', 'viewer')$n$);
end
$patch$;

-- the first call of every staff page: a viewer may ask who they are
do $patch$
declare
  v_def text := pg_get_functiondef('public.admin_me()'::regprocedure);
  v_old constant text := $o$admin.staff_check(array['owner', 'support', 'finance'])$o$;
begin
  if position('''viewer''' in v_def) > 0 then
    return;
  end if;
  if (length(v_def) - length(replace(v_def, v_old, ''))) <> length(v_old) then
    raise exception 'console actions: admin_me is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, $n$admin.staff_check(array['owner', 'support', 'finance', 'viewer'])$n$);
end
$patch$;

-- ------------------------------------------------------------------------------------------------------------------------------ the audit trail knows the new actions
do $do$
declare v_def text; v_name text;
begin
  select c.conname, pg_get_constraintdef(c.oid) into strict v_name, v_def from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%resend_invoice%';
  if position('billing_exempt' in v_def) > 0 then
    return;
  end if;
  execute format('alter table admin.audit drop constraint %I', v_name);
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''credit_note''::text',
    '''credit_note''::text, ''billing_exempt''::text, ''limits''::text, ''number_rent''::text, ''archive''::text, ''restore''::text, ''real_data''::text, ''mfa_reset''::text, ''early_access_delete''::text, ''early_access_status''::text, ''staff_add''::text, ''staff_remove''::text, ''analysis''::text');
end $do$;

-- ------------------------------------------------------------------------------------------------------------------------------ an early-access entry has a staff status (reached? set up?)
alter table privacy.waitlist_entries add column staff_status text not null default 'new' check (staff_status in ('new', 'reached', 'set_up', 'closed')), add column staff_status_at timestamptz;
comment on column privacy.waitlist_entries.staff_status is 'SAFE: a closed word set by staff. CLEAN-EXEMPT: closed CHECK list';
comment on column privacy.waitlist_entries.staff_status_at is 'SAFE: the time staff last set the status';

-- ------------------------------------------------------------------------------------------------------------------------------ helpers (no client privilege)
create function admin.act_reason(p_code text, p_text text) returns text language plpgsql stable set search_path = '' as
$$
declare v text := btrim(coalesce(p_text, ''));
begin
  if p_code is null or p_code not in ('support_ticket', 'customer_asked', 'privacy_request', 'incident', 'billing_dispute', 'other') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  if char_length(v) not between 3 and 300 or not app.text_is_clean(v) then
    raise exception 'a reason is required' using errcode = 'SM946';
  end if;
  return v;
end $$;
revoke all on function admin.act_reason(text, text) from public, anon, authenticated, service_role;

-- the typed confirmation: the exact business name, or the word the screen shows
create function admin.act_confirm(p_given text, p_want text) returns void language plpgsql immutable set search_path = '' as
$$
begin
  if p_given is distinct from p_want then
    raise exception 'the confirmation does not match' using errcode = 'SM901';
  end if;
end $$;
revoke all on function admin.act_confirm(text, text) from public, anon, authenticated, service_role;

create function admin.mask_email(p_email text) returns text language sql immutable set search_path = '' as
$$ select case when p_email is null or position('@' in p_email) < 2 then null else left(p_email, 1) || '***' || substr(p_email, position('@' in p_email)) end $$;
revoke all on function admin.mask_email(text) from public, anon, authenticated, service_role;

-- everything the business page's controls draw, in one object
create function admin.controls_json(p_tenant uuid) returns jsonb language sql stable security definer set search_path = '' as
$$
  select jsonb_build_object(
    'tenant_id', t.id, 'name', t.name, 'demo', t.demo,
    'billing_exempt', t.billing_exempt,
    'limits', jsonb_build_object('call_minutes', t.call_minutes_override,
                                 'lines', (select c.max_lines from ops.line_caps c where c.tenant_id = t.id),
                                 'lead_finder_per_month', (select s.monthly_searches_override from public.lead_finder_settings s where s.tenant_id = t.id)),
    'effective', jsonb_build_object('call_minutes', (app.billing_plan_row(t.id)).call_minutes, 'lines', app.line_cap(t.id), 'lead_finder_per_month', app.lf_limit(t.id)),
    'number_rent_platform_on', coalesce((select l.number_rent_enabled from ops.line_settings l limit 1), false),
    'archived', t.archived_at is not null, 'archived_at', t.archived_at,
    'real_data_on', coalesce((select p.real_data_allowed from public.tenant_data_policy p where p.tenant_id = t.id), false))
    from public.tenants t where t.id = p_tenant
$$;
revoke all on function admin.controls_json(uuid) from public, anon, authenticated, service_role;

-- ------------------------------------------------------------------------------------------------------------------------------ 1. read the controls (and the people with their two-step state)
create function public.admin_business_controls(p_tenant_id uuid) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_c jsonb;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_tenant_id is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_c := admin.controls_json(p_tenant_id);
  if v_c is null then
    raise exception 'not found' using errcode = '23503';
  end if;
  perform admin.log(v_staff.user_id, 'read', p_tenant_id, null, null, null, 'business', p_tenant_id::text, false);
  return jsonb_build_object('controls', v_c, 'people', coalesce((
    select jsonb_agg(jsonb_build_object('user_id', m.user_id, 'name', coalesce(nullif(u.raw_user_meta_data ->> 'display_name', ''), 'Member'), 'role', m.role, 'email_masked', admin.mask_email(u.email),
                                        'two_step_on', exists (select 1 from auth.mfa_factors f where f.user_id = m.user_id and f.status = 'verified')) order by m.created_at, m.user_id)
      from (select * from public.memberships mm where mm.tenant_id = p_tenant_id order by mm.created_at, mm.user_id limit 50) m join auth.users u on u.id = m.user_id), '[]'::jsonb));
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ 2. free for this business (never lapses)
create function public.admin_business_billing_exempt(p_tenant_id uuid, p_exempt boolean, p_reason_code text, p_reason_text text, p_confirm text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_text text; t public.tenants;
begin
  v_staff := admin.staff_check(array['owner']);
  if p_tenant_id is null or p_exempt is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  select * into t from public.tenants x where x.id = p_tenant_id and x.archived_at is null for update;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  perform admin.act_confirm(p_confirm, t.name);
  perform admin.second_confirm();
  if t.billing_exempt = p_exempt then
    raise exception 'nothing to change' using errcode = 'SM904';
  end if;
  update public.tenants set billing_exempt = p_exempt where id = t.id;
  perform admin.log(v_staff.user_id, 'billing_exempt', t.id, null, p_reason_code, v_text, 'business', t.id::text, false);
  return admin.controls_json(t.id);
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ 3. limits: call minutes a month, most lines, Lead Finder searches a month (null = back to the plan's number)
create function public.admin_business_limits_set(p_tenant_id uuid, p_set jsonb, p_reason_code text, p_reason_text text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff; v_text text; k text; v jsonb; v_n integer;
begin
  v_staff := admin.staff_check(array['owner']);
  if p_tenant_id is null or p_set is null or jsonb_typeof(p_set) <> 'object' or p_set = '{}'::jsonb then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  for k in select jsonb_object_keys(p_set) loop
    if k not in ('call_minutes', 'lines', 'lead_finder_per_month') then
      raise exception 'invalid input' using errcode = '22023';
    end if;
    v := p_set -> k;
    if jsonb_typeof(v) not in ('number', 'null') or (jsonb_typeof(v) = 'number' and (v::text !~ '^[0-9]{1,6}$')) then
      raise exception 'invalid input' using errcode = '22023';
    end if;
    if jsonb_typeof(v) = 'number' then
      v_n := (v::text)::integer;
      if (k = 'call_minutes' and v_n > 100000) or (k = 'lines' and v_n not between 2 and 100) or (k = 'lead_finder_per_month' and v_n > 1000) then
        raise exception 'invalid input' using errcode = '22023';
      end if;
    end if;
  end loop;
  if not exists (select 1 from public.tenants x where x.id = p_tenant_id and x.archived_at is null) then
    raise exception 'not found' using errcode = '23503';
  end if;
  perform admin.second_confirm();
  if p_set ? 'call_minutes' then
    update public.tenants set call_minutes_override = case when jsonb_typeof(p_set -> 'call_minutes') = 'null' then null else (p_set ->> 'call_minutes')::integer end where id = p_tenant_id;
  end if;
  if p_set ? 'lines' then
    if jsonb_typeof(p_set -> 'lines') = 'null' then
      delete from ops.line_caps where tenant_id = p_tenant_id;
    else
      insert into ops.line_caps (tenant_id, max_lines) values (p_tenant_id, (p_set ->> 'lines')::integer) on conflict (tenant_id) do update set max_lines = excluded.max_lines, updated_at = now();
    end if;
  end if;
  if p_set ? 'lead_finder_per_month' then
    if jsonb_typeof(p_set -> 'lead_finder_per_month') = 'null' then
      update public.lead_finder_settings set monthly_searches_override = null where tenant_id = p_tenant_id;
    else
      insert into public.lead_finder_settings (tenant_id, monthly_searches_override) values (p_tenant_id, (p_set ->> 'lead_finder_per_month')::integer)
      on conflict (tenant_id) do update set monthly_searches_override = excluded.monthly_searches_override;
    end if;
  end if;
  perform admin.log(v_staff.user_id, 'limits', p_tenant_id, null, p_reason_code, v_text, 'business', p_tenant_id::text, false);
  return admin.controls_json(p_tenant_id);
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ 4. number rent, for the whole platform (there is no per-business flag)
create function public.admin_number_rent_set(p_on boolean, p_reason_code text, p_reason_text text, p_confirm text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_text text;
begin
  v_staff := admin.staff_check(array['owner']);
  if p_on is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  perform admin.act_confirm(p_confirm, 'RENT');
  perform admin.second_confirm();
  update ops.line_settings set number_rent_enabled = p_on, updated_at = now();
  perform admin.log(v_staff.user_id, 'number_rent', null, null, p_reason_code, v_text, 'business', 'platform', false);
  return jsonb_build_object('number_rent_platform_on', p_on);
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ 5. archive / restore a workspace
create function public.admin_business_archive(p_tenant_id uuid, p_archive boolean, p_reason_code text, p_reason_text text, p_confirm text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_text text; t public.tenants; v_name text;
begin
  v_staff := admin.staff_check(array['owner']);
  if p_tenant_id is null or p_archive is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  select * into t from public.tenants x where x.id = p_tenant_id for update;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  perform admin.second_confirm();
  if p_archive then
    if char_length(v_text) < 20 then
      raise exception 'a reason is required' using errcode = 'SM946';
    end if;
    perform admin.act_confirm(p_confirm, t.name);
    if t.archived_at is not null then
      raise exception 'nothing to change' using errcode = 'SM904';
    end if;
    if t.demo then
      raise exception 'a demo workspace is rebuilt by its own seed' using errcode = 'SM906';
    end if;
    if exists (select 1 from public.tenant_data_policy p where p.tenant_id = t.id and p.real_data_allowed) then
      raise exception 'the real-data door is open' using errcode = 'SM905';
    end if;
    v_name := left(btrim(t.name), 120 - char_length(' (archived 2026-01-01)')) || ' (archived ' || to_char((now() at time zone 'Asia/Kolkata')::date, 'YYYY-MM-DD') || ')';
    update public.tenants set archived_at = now(), archived_reason = v_text, name = v_name where id = t.id;
    perform admin.log(v_staff.user_id, 'archive', t.id, null, p_reason_code, v_text, 'business', t.id::text, false);
  else
    if t.archived_at is null then
      raise exception 'nothing to change' using errcode = 'SM904';
    end if;
    update public.tenants set archived_at = null, archived_reason = null, name = regexp_replace(t.name, ' \(archived [0-9]{4}-[0-9]{2}-[0-9]{2}\)$', '') where id = t.id;
    perform admin.log(v_staff.user_id, 'restore', t.id, null, p_reason_code, v_text, 'business', t.id::text, false);
  end if;
  return admin.controls_json(t.id);
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ 6. the real-data door of one business (four typed references)
create function public.admin_business_real_data(p_tenant_id uuid, p_on boolean, p_erasure_ref text, p_hosting_ref text, p_dpdp_review_ref text, p_restore_drill_ref text,
                                                p_reason_code text, p_reason_text text, p_confirm text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  c_ref constant text := '^[a-z][a-z0-9_-]{1,19}:[A-Za-z0-9._#/-]{1,96}$';
  v_staff admin.staff; v_text text; t public.tenants; v_open boolean;
begin
  v_staff := admin.staff_check(array['owner']);
  if p_tenant_id is null or p_on is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  select * into t from public.tenants x where x.id = p_tenant_id and x.archived_at is null for update;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  perform admin.second_confirm();
  select coalesce(p.real_data_allowed, false) into v_open from public.tenant_data_policy p where p.tenant_id = t.id;
  v_open := coalesce(v_open, false);
  if p_on then
    perform admin.act_confirm(p_confirm, t.name);
    if p_erasure_ref is null or p_erasure_ref !~ c_ref or p_hosting_ref is null or p_hosting_ref !~ c_ref
       or p_dpdp_review_ref is null or p_dpdp_review_ref !~ c_ref or p_restore_drill_ref is null or p_restore_drill_ref !~ c_ref then
      raise exception 'every prerequisite needs a typed reference' using errcode = '22023';
    end if;
    if app.module_enabled(t.id, 'programmes') and p_dpdp_review_ref !~ '^dpdp-children:' then
      raise exception 'a workspace with student records opens only after the children''s data review' using errcode = 'SM816';
    end if;
    if to_regprocedure('public.execute_erasure(uuid, boolean)') is null or to_regprocedure('public.request_erasure(uuid, uuid, text, uuid)') is null then
      raise exception 'the erasure workflow is not installed' using errcode = 'SM402';
    end if;
    if v_open then
      raise exception 'nothing to change' using errcode = 'SM904';
    end if;
    insert into public.tenant_data_policy as p (tenant_id, real_data_allowed, erasure_ref, hosting_ref, dpdp_review_ref, restore_drill_ref, opened_at, closed_at, changed_at)
    values (t.id, true, p_erasure_ref, p_hosting_ref, p_dpdp_review_ref, p_restore_drill_ref, now(), null, now())
    on conflict (tenant_id) do update
      set real_data_allowed = true, erasure_ref = excluded.erasure_ref, hosting_ref = excluded.hosting_ref, dpdp_review_ref = excluded.dpdp_review_ref,
          restore_drill_ref = excluded.restore_drill_ref, opened_at = now(), closed_at = null, changed_at = now();
  else
    if not v_open then
      raise exception 'nothing to change' using errcode = 'SM904';
    end if;
    update public.tenant_data_policy set real_data_allowed = false, closed_at = now(), changed_at = now() where tenant_id = t.id and real_data_allowed;
  end if;
  perform admin.log(v_staff.user_id, 'real_data', t.id, null, p_reason_code, v_text, 'business', t.id::text, false);
  return admin.controls_json(t.id);
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ 7. reset one person's two-step sign-in (they set it up again at the next sign-in)
create function public.admin_person_reset_mfa(p_tenant_id uuid, p_user_id uuid, p_reason_code text, p_reason_text text, p_confirm text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_text text; v_factors integer;
begin
  v_staff := admin.staff_check(array['owner']);
  if p_tenant_id is null or p_user_id is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  perform admin.act_confirm(p_confirm, 'RESET');
  perform admin.second_confirm();
  -- only a member of THIS business, and never a staff login (a staff member's own two-step is the operator's to reset)
  if not exists (select 1 from public.memberships m where m.tenant_id = p_tenant_id and m.user_id = p_user_id) then
    raise exception 'not found' using errcode = '23503';
  end if;
  if exists (select 1 from admin.staff s where s.user_id = p_user_id) then
    raise exception 'not allowed for a staff login' using errcode = 'SM907';
  end if;
  select count(*) into v_factors from auth.mfa_factors f where f.user_id = p_user_id;
  delete from auth.mfa_factors where user_id = p_user_id;
  delete from auth.sessions where user_id = p_user_id;
  -- the business's own trail names it as the operator does (a system actor: the staff member's name is in admin.audit, never in the shop's trail)
  insert into public.audit_events (tenant_id, actor_user_id, actor_type, action, entity_type, entity_id, new_values, metadata)
  values (p_tenant_id, null, 'system', 'mfa.operator_reset', 'user', p_user_id, jsonb_build_object('factors_removed', v_factors), jsonb_build_object('reason', v_text));
  perform admin.log(v_staff.user_id, 'mfa_reset', p_tenant_id, null, p_reason_code, v_text, 'business', p_tenant_id::text, false);
  return jsonb_build_object('user_id', p_user_id, 'two_step_on', false);
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ 8. early access: delete an entry on request; mark it reached / set up
create function public.admin_early_access_delete(p_id uuid, p_reason_code text, p_reason_text text, p_confirm text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_text text; v_n integer;
begin
  v_staff := admin.staff_check(array['owner']);
  if p_id is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  perform admin.act_confirm(p_confirm, 'DELETE');
  perform admin.second_confirm();
  delete from privacy.waitlist_entries where id = p_id;
  get diagnostics v_n = row_count;
  if v_n = 0 then
    raise exception 'not found' using errcode = '23503';
  end if;
  insert into privacy.waitlist_removals (entries) values (v_n);
  perform admin.log(v_staff.user_id, 'early_access_delete', null, null, p_reason_code, v_text, 'business', 'early_access', false);
  return jsonb_build_object('deleted', v_n);
end $$;

create function public.admin_early_access_status(p_id uuid, p_status text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_id is null or p_status is null or p_status not in ('new', 'reached', 'set_up', 'closed') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  update privacy.waitlist_entries set staff_status = p_status, staff_status_at = now() where id = p_id;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  perform admin.log(v_staff.user_id, 'early_access_status', null, null, null, null, 'business', 'early_access', false);
  return jsonb_build_object('id', p_id, 'status', p_status);
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ 9. staff: list, add an existing login, remove
create function public.admin_staff_list() returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff;
begin
  v_staff := admin.staff_check(array['owner']);
  perform admin.log(v_staff.user_id, 'read', null, null, null, null, 'staff', null, false);
  return jsonb_build_object('items', coalesce((
    select jsonb_agg(jsonb_build_object('staff_id', s.user_id, 'name', s.name, 'role', s.role, 'email_masked', admin.mask_email(u.email), 'active', s.active,
                                        'two_step_on', exists (select 1 from auth.mfa_factors f where f.user_id = s.user_id and f.status = 'verified'),
                                        'last_seen_at', (select max(x.last_seen_at) from admin.sessions x where x.staff_id = s.user_id)) order by s.active desc, s.created_at, s.user_id)
      from admin.staff s join auth.users u on u.id = s.user_id), '[]'::jsonb));
end $$;

create function public.admin_staff_add(p_email text, p_name text, p_role text, p_reason_code text, p_reason_text text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_text text; v_id uuid; v_name text := btrim(coalesce(p_name, ''));
begin
  v_staff := admin.staff_check(array['owner']);
  if p_role is null or p_role not in ('support', 'finance', 'viewer') or char_length(v_name) not between 2 and 80 or not app.text_is_clean(v_name) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  perform admin.second_confirm();
  select u.id into v_id from auth.users u where lower(u.email) = lower(btrim(coalesce(p_email, '')));
  if v_id is null then
    raise exception 'no login yet' using errcode = 'SM903';
  end if;
  if exists (select 1 from public.memberships m where m.user_id = v_id) then
    raise exception 'a staff account belongs to no workspace' using errcode = 'SM907';
  end if;
  if exists (select 1 from admin.staff s where s.user_id = v_id and s.active) then
    raise exception 'nothing to change' using errcode = 'SM904';
  end if;
  insert into admin.staff (user_id, name, role, active) values (v_id, v_name, p_role, true)
  on conflict (user_id) do update set name = excluded.name, role = excluded.role, active = true where admin.staff.role <> 'owner';
  perform admin.log(v_staff.user_id, 'staff_add', null, null, p_reason_code, v_text, 'staff', v_id::text, false);
  return (select jsonb_build_object('staff_id', s.user_id, 'name', s.name, 'role', s.role, 'active', s.active) from admin.staff s where s.user_id = v_id);
end $$;

create function public.admin_staff_remove(p_staff_id uuid, p_reason_code text, p_reason_text text, p_confirm text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_text text; s admin.staff;
begin
  v_staff := admin.staff_check(array['owner']);
  if p_staff_id is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  select * into s from admin.staff x where x.user_id = p_staff_id for update;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  perform admin.act_confirm(p_confirm, s.name);
  perform admin.second_confirm();
  if s.user_id = v_staff.user_id then
    raise exception 'not allowed for yourself' using errcode = 'SM907';
  end if;
  if s.role = 'owner' then
    raise exception 'the last owner stays' using errcode = 'SM902';
  end if;
  if not s.active then
    raise exception 'nothing to change' using errcode = 'SM904';
  end if;
  update admin.staff set active = false where user_id = s.user_id;
  delete from admin.sessions where staff_id = s.user_id;
  perform admin.log(v_staff.user_id, 'staff_remove', null, null, p_reason_code, v_text, 'staff', s.user_id::text, false);
  return jsonb_build_object('staff_id', s.user_id, 'active', false);
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ who may call what
do $do$
declare f text;
begin
  for f in select unnest(array[
    'public.admin_business_controls(uuid)',
    'public.admin_business_billing_exempt(uuid, boolean, text, text, text)',
    'public.admin_business_limits_set(uuid, jsonb, text, text)',
    'public.admin_number_rent_set(boolean, text, text, text)',
    'public.admin_business_archive(uuid, boolean, text, text, text)',
    'public.admin_business_real_data(uuid, boolean, text, text, text, text, text, text, text)',
    'public.admin_person_reset_mfa(uuid, uuid, text, text, text)',
    'public.admin_early_access_delete(uuid, text, text, text)',
    'public.admin_early_access_status(uuid, text)',
    'public.admin_staff_list()',
    'public.admin_staff_add(text, text, text, text, text)',
    'public.admin_staff_remove(uuid, text, text, text)']) loop
    execute format('revoke all on function %s from public, anon', f);
    execute format('grant execute on function %s to authenticated', f);
  end loop;
end $do$;
