-- Staff console P1, PR-11 "Staff and the log" (19 Dec 2026; reports/staff-console-p1p2-spec-19dec.md, PR-11):
--   * public.admin_staff_role_set(staff, role, reason, confirm): owner; confirm = the person's name; a fresh code; role support | finance | viewer; never the owner, never yourself;
--     their console sessions end (they sign in again with the new role). Audit word staff_role (staff log only: no business is affected).
--   * public.admin_audit_list gains four optional filters, AFTER its five parameters and all with defaults, so every existing call (positional or by name) answers exactly as before:
--     p_actions text[] (any of these words), p_from / p_to (at >= p_from and at < p_to), p_target_kind. It is dropped and created again (not overloaded: two functions with defaults
--     would make admin_audit_list() ambiguous). public.admin_audit_export: the same filters, up to 5,000 rows for the CSV, one staff-log row per export.
--   * public.admin_topup_refund_release(refund, reason): the stuck-refund button (a refund the provider never saw) now writes the staff-log row it never wrote, with the staff member's reason,
--     in the same transaction as the release itself (it calls public.admin_topup_refund_finish(refund, false, null), which is NOT changed).
-- Way back: drop admin_staff_role_set, admin_audit_export, admin_topup_refund_release; put back admin_audit_list of 20261231610000 (drop the nine-parameter one first). The word stays.

do $do$
declare v_def text; v_name text;
begin
  select c.conname, pg_get_constraintdef(c.oid) into strict v_name, v_def from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%analysis%';
  if position('staff_role' in v_def) > 0 then
    return;
  end if;
  execute format('alter table admin.audit drop constraint %I', v_name);
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''analysis''::text', '''analysis''::text, ''staff_role''::text');
end $do$;

-- ------------------------------------------------------------------------------------------------------------------------------ 1. a staff member's role
create function public.admin_staff_role_set(p_staff_id uuid, p_role text, p_reason_code text, p_reason_text text, p_confirm text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_text text; s admin.staff;
begin
  v_staff := admin.staff_check(array['owner']);
  if p_staff_id is null or p_role is null or p_role not in ('support', 'finance', 'viewer') then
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
    raise exception 'the owner stays the owner' using errcode = 'SM902';
  end if;
  if not s.active then
    raise exception 'not an active staff member' using errcode = 'SM907';
  end if;
  if s.role = p_role then
    raise exception 'nothing to change' using errcode = 'SM904';
  end if;
  update admin.staff set role = p_role where user_id = s.user_id;
  delete from admin.sessions where staff_id = s.user_id;
  perform admin.log(v_staff.user_id, 'staff_role', null, null, p_reason_code, left('Role ' || s.role || ' to ' || p_role || ': ' || v_text, 300), 'staff', s.user_id::text, false);
  return jsonb_build_object('staff_id', s.user_id, 'name', s.name, 'role', p_role, 'active', true);
end $$;
revoke all on function public.admin_staff_role_set(uuid, text, text, text, text) from public, anon;
grant execute on function public.admin_staff_role_set(uuid, text, text, text, text) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ 2. the staff log, filtered
-- the filter words are checked once, here (no client privilege)
create function admin.audit_filter_ok(p_actions text[], p_from timestamptz, p_to timestamptz, p_target_kind text) returns boolean language sql immutable set search_path = '' as
$$
  select (p_actions is null or (cardinality(p_actions) between 1 and 40 and not exists (select 1 from unnest(p_actions) w where w is null or w !~ '^[a-z_]{2,40}$')))
     and (p_target_kind is null or p_target_kind ~ '^[a-z_]{2,40}$')
     and (p_from is null or p_to is null or p_from < p_to)
$$;
revoke all on function admin.audit_filter_ok(text[], timestamptz, timestamptz, text) from public, anon, authenticated, service_role;

drop function public.admin_audit_list(uuid, uuid, integer, timestamptz, uuid);
-- the body of 20261231610000 with the four filters
create function public.admin_audit_list(p_tenant_id uuid default null, p_staff_id uuid default null, p_limit integer default 50, p_before_at timestamptz default null, p_before_id uuid default null,
                                        p_actions text[] default null, p_from timestamptz default null, p_to timestamptz default null, p_target_kind text default null) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_items jsonb;
  v_next  jsonb;
begin
  v_staff := admin.staff_check(array['owner']);
  if p_limit is null or p_limit not between 1 and 100 or ((p_before_at is null) <> (p_before_id is null)) or not admin.audit_filter_ok(p_actions, p_from, p_to, p_target_kind) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  with page as (
    select a.*, row_number() over (order by a.at desc, a.id desc) as rn
      from admin.audit a
     where (p_tenant_id is null or a.tenant_id = p_tenant_id) and (p_staff_id is null or a.staff_id = p_staff_id)
       and (p_actions is null or a.action = any (p_actions)) and (p_from is null or a.at >= p_from) and (p_to is null or a.at < p_to)
       and (p_target_kind is null or a.target_kind = p_target_kind)
       and (p_before_at is null or (a.at, a.id) < (p_before_at, p_before_id))
     order by a.at desc, a.id desc limit p_limit + 1)
  select coalesce(jsonb_agg(jsonb_build_object('id', p.id, 'at', p.at, 'staff', jsonb_build_object('id', p.staff_id, 'name', (select s.name from admin.staff s where s.user_id = p.staff_id)),
                                               'action', p.action, 'tenant_id', p.tenant_id, 'scope', p.scope, 'reason_code', p.reason_code, 'reason_text', p.reason_text,
                                               'target_kind', p.target_kind, 'target_id', p.target_id, 'customer_visible', p.customer_visible) order by p.rn) filter (where p.rn <= p_limit), '[]'::jsonb),
         (select jsonb_build_object('before_at', q.at, 'before_id', q.id) from page q where q.rn = p_limit and exists (select 1 from page z where z.rn = p_limit + 1))
    into v_items, v_next
    from page p;
  perform admin.log(v_staff.user_id, 'audit', p_tenant_id, null, null, null, 'audit', null, false);
  return jsonb_build_object('items', v_items, 'next', v_next);
end $$;
revoke all on function public.admin_audit_list(uuid, uuid, integer, timestamptz, uuid, text[], timestamptz, timestamptz, text) from public, anon;
grant execute on function public.admin_audit_list(uuid, uuid, integer, timestamptz, uuid, text[], timestamptz, timestamptz, text) to authenticated;

-- the CSV export: the same rows and fields as the list (no customer data beyond them), newest first, at most 5,000; `truncated` says there were more
create function public.admin_audit_export(p_tenant_id uuid default null, p_staff_id uuid default null, p_actions text[] default null, p_from timestamptz default null, p_to timestamptz default null,
                                          p_target_kind text default null) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_items jsonb;
  v_n     integer;
begin
  v_staff := admin.staff_check(array['owner']);
  if not admin.audit_filter_ok(p_actions, p_from, p_to, p_target_kind) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  with rows as (
    select a.* from admin.audit a
     where (p_tenant_id is null or a.tenant_id = p_tenant_id) and (p_staff_id is null or a.staff_id = p_staff_id)
       and (p_actions is null or a.action = any (p_actions)) and (p_from is null or a.at >= p_from) and (p_to is null or a.at < p_to)
       and (p_target_kind is null or a.target_kind = p_target_kind)
     order by a.at desc, a.id desc limit 5001)
  select coalesce(jsonb_agg(jsonb_build_object('id', r.id, 'at', r.at, 'staff_id', r.staff_id, 'staff_name', (select s.name from admin.staff s where s.user_id = r.staff_id),
                                               'action', r.action, 'tenant_id', r.tenant_id, 'scope', r.scope, 'reason_code', r.reason_code, 'reason_text', r.reason_text,
                                               'target_kind', r.target_kind, 'target_id', r.target_id, 'customer_visible', r.customer_visible) order by r.at desc, r.id desc), '[]'::jsonb),
         count(*)
    into v_items, v_n
    from rows r;
  if v_n > 5000 then
    v_items := v_items - 5000;
  end if;
  perform admin.log(v_staff.user_id, 'audit', p_tenant_id, null, null, null, 'audit', 'export', false);
  return jsonb_build_object('items', v_items, 'truncated', v_n > 5000);
end $$;
revoke all on function public.admin_audit_export(uuid, uuid, text[], timestamptz, timestamptz, text) from public, anon;
grant execute on function public.admin_audit_export(uuid, uuid, text[], timestamptz, timestamptz, text) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ 3. the stuck-refund release writes its staff-log row
create function public.admin_topup_refund_release(p_refund_id uuid, p_reason_code text, p_reason_text text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff  admin.staff;
  v_text   text;
  v_tenant uuid;
  v_out    jsonb;
begin
  v_staff := admin.staff_check(array['owner', 'finance']);
  if p_refund_id is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  select x.tenant_id into v_tenant from pricing.refunds x where x.id = p_refund_id;
  if v_tenant is null then
    raise exception 'not found' using errcode = '23503';
  end if;
  v_out := public.admin_topup_refund_finish(p_refund_id, false, null);   -- the release itself, unchanged (the provider never saw the refund: the credits go back, the refund is failed)
  if not coalesce((v_out ->> 'replayed')::boolean, false) then
    perform admin.log(v_staff.user_id, 'refund', v_tenant, null, p_reason_code, left('Released a refund the payment provider never saw: ' || v_text, 300), 'invoice', p_refund_id::text, false);
  end if;
  return v_out;
end $$;
revoke all on function public.admin_topup_refund_release(uuid, text, text) from public, anon;
grant execute on function public.admin_topup_refund_release(uuid, text, text) to authenticated;
