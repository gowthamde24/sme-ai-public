-- 16 Dec 2026 (owner: C2's number picker, #1476): "Tell me when mobile numbers are available". When VoiceLink has no mobile number for sale a workspace's Owner or Admin can tick this; it is told ONCE when mobile numbers
-- are back, and the tick then turns itself off. This migration is the tick and the one-time "take" (the worker's poll of VoiceLink stock is a later step; until then nothing takes a tick, so nobody is told).
--   * admin.number_stock_alerts: one row per workspace and kind (`mobile` only for now): on or off, who set it and when, when it was last told.
--   * public.number_stock_alerts_get(tenant): {mobile: true|false}, any member of the workspace.   public.number_stock_alert_set(tenant, kind, enabled): Owner or Admin.
--   * public.scheduler_number_stock_alert_take(kind): the worker only; turns every ON tick of that kind off, stamps `told_at`, and answers the workspaces that are to be told (ids only).
-- Additive. Way back: drop the three functions and admin.number_stock_alerts.

create table admin.number_stock_alerts (
  tenant_id uuid not null references public.tenants (id) on delete restrict,
  kind      text not null check (kind in ('mobile')),
  enabled   boolean not null default false,
  set_by    uuid,
  set_at    timestamptz not null default now(),
  told_at   timestamptz,
  primary key (tenant_id, kind)
);
comment on table admin.number_stock_alerts is 'A workspace asked to be told when mobile numbers are for sale again. A flag and dates only.';
comment on column admin.number_stock_alerts.kind is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column admin.number_stock_alerts.set_by is 'SAFE: the user who set it. CLEAN-EXEMPT: a uuid';
alter table admin.number_stock_alerts enable row level security;
alter table admin.number_stock_alerts force row level security;
revoke all on admin.number_stock_alerts from public, anon, authenticated, service_role;

create function public.number_stock_alerts_get(p_tenant_id uuid) returns jsonb language plpgsql stable security definer set search_path = '' as
$$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales', 'viewer']::public.app_role[]) then
    perform app.workspace_error('deny');
  end if;
  return jsonb_build_object('mobile', coalesce((select a.enabled from admin.number_stock_alerts a where a.tenant_id = p_tenant_id and a.kind = 'mobile'), false));
end $$;

create function public.number_stock_alert_set(p_tenant_id uuid, p_kind text, p_enabled boolean) returns jsonb language plpgsql security definer set search_path = '' as
$$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.workspace_error('deny');
  end if;
  if p_kind is distinct from 'mobile' or p_enabled is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  insert into admin.number_stock_alerts (tenant_id, kind, enabled, set_by, set_at) values (p_tenant_id, p_kind, p_enabled, auth.uid(), now())
  on conflict (tenant_id, kind) do update set enabled = excluded.enabled, set_by = excluded.set_by, set_at = excluded.set_at;
  return jsonb_build_object('mobile', p_enabled);
end $$;

create function public.scheduler_number_stock_alert_take(p_kind text) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_ids jsonb;
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.workspace_error('deny');
  end if;
  if p_kind is distinct from 'mobile' then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  with taken as (
    update admin.number_stock_alerts a set enabled = false, told_at = now() where a.kind = p_kind and a.enabled returning a.tenant_id
  )
  select coalesce(jsonb_agg(t.tenant_id), '[]'::jsonb) into v_ids from taken t;
  return jsonb_build_object('tenants', v_ids);
end $$;

revoke all on function public.number_stock_alerts_get(uuid), public.number_stock_alert_set(uuid, text, boolean), public.scheduler_number_stock_alert_take(text) from public, anon;
grant execute on function public.number_stock_alerts_get(uuid), public.number_stock_alert_set(uuid, text, boolean), public.scheduler_number_stock_alert_take(text) to authenticated;
