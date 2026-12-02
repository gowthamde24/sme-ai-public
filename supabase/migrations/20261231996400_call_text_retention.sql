-- An optional setting: "delete the words said on my calls after N days" (2 Dec 2026; planner and owner).
-- The published privacy text says call text is kept while the business uses the product and is deleted with the workspace; that does not change: the setting is OFF by default (no row, or days null) and only the
-- Owner (second factor) turns it on, with one of four values: 30, 90, 180 or 365 days. When it is on, the worker's hourly clean-up empties `phone_calls.transcript` (every line's words and English) of the workspace's
-- FINISHED calls that are older than the chosen days. It deletes nothing else: the call itself, its summary, the answers it captured, its outcome, duration and cost stay (they are the business's own record of what the call was about).
-- A finished call does not change (app.phone_calls_guard); the clean-up is the only door besides an erasure, and it can only be opened by the worker's function (a local setting that function sets for its own update).
create table public.call_text_retention (
  tenant_id  uuid primary key references public.tenants (id) on delete restrict,
  days       smallint check (days is null or days in (30, 90, 180, 365)),
  set_by     uuid,
  updated_at timestamptz not null default now()
);
comment on table public.call_text_retention is '2 Dec 2026: after how many days the words said on a workspace''s calls are deleted (null or no row = never until the workspace is deleted). Written only by call_text_retention_set (Owner, second factor).';
comment on column public.call_text_retention.days is 'SAFE: one of 30, 90, 180, 365 or null. CLEAN-EXEMPT: closed CHECK list';
comment on column public.call_text_retention.set_by is 'SAFE: a user id. CLEAN-EXEMPT: uuid';
alter table public.call_text_retention enable row level security;
alter table public.call_text_retention force row level security;
revoke all on public.call_text_retention from public, anon, authenticated, service_role;
grant select on public.call_text_retention to authenticated;
create policy call_text_retention_select on public.call_text_retention for select to authenticated
  using (tenant_id = any (((select app.my_tenant_ids_with_role(array['owner', 'admin']::public.app_role[])))::uuid[]));
create trigger call_text_retention_forbid_tenant_id_change before update on public.call_text_retention for each row execute function app.forbid_tenant_id_change();
create trigger audit_call_text_retention after insert or update or delete on public.call_text_retention for each row execute function app.audit_row_change('call_text_retention', '');

create function public.call_text_retention_get(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.phone_error('deny');
  end if;
  return coalesce((select jsonb_build_object('days', s.days, 'updated_at', s.updated_at) from public.call_text_retention s where s.tenant_id = p_tenant_id),
                  jsonb_build_object('days', null, 'updated_at', null));
end;
$$;
revoke all on function public.call_text_retention_get(uuid) from public, anon;
grant execute on function public.call_text_retention_get(uuid) to authenticated;

create function public.call_text_retention_set(p_tenant_id uuid, p_days integer) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform app.phone_error('deny');
  end if;
  perform app.require_aal2();
  if p_days is not null and p_days <> all (array[30, 90, 180, 365]) then
    perform app.phone_error('invalid');
  end if;
  insert into public.call_text_retention (tenant_id, days, set_by, updated_at) values (p_tenant_id, p_days::smallint, auth.uid(), now())
  on conflict (tenant_id) do update set days = excluded.days, set_by = excluded.set_by, updated_at = excluded.updated_at;
  return jsonb_build_object('days', p_days, 'updated_at', now());
end;
$$;
revoke all on function public.call_text_retention_set(uuid, integer) from public, anon;
grant execute on function public.call_text_retention_set(uuid, integer) to authenticated;

-- the guard lets the worker's clean-up through (and only the clean-up: the local setting is set inside scheduler_purge_call_text for its one update)
do $patch$
declare
  v_def    text := pg_get_functiondef('app.phone_calls_guard()'::regprocedure);
  v_marker constant text := 'and not app.erasure_running(old.tenant_id)';
begin
  if position(v_marker in v_def) = 0 or position('call_text_purge' in v_def) > 0 then
    raise exception 'call text retention: app.phone_calls_guard is not the function this migration expects';
  end if;
  execute replace(v_def, v_marker, v_marker || E'\n       and coalesce(current_setting(''app.call_text_purge'', true), '''') <> ''on''');
end
$patch$;

create function public.scheduler_purge_call_text() returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  n bigint;
  v_total bigint := 0;
  s record;
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  for s in select r.tenant_id, r.days from public.call_text_retention r where r.days is not null loop
    perform set_config('app.call_text_purge', 'on', true);
    update public.phone_calls c set transcript = null
     where c.tenant_id = s.tenant_id and c.transcript is not null
       and c.state in ('completed', 'no_answer', 'busy', 'voicemail', 'failed', 'refused', 'cancelled')
       and c.created_at < now() - make_interval(days => s.days);
    get diagnostics n = row_count;
    perform set_config('app.call_text_purge', 'off', true);
    v_total := v_total + n;
  end loop;
  return jsonb_build_object('call_text', v_total);
end;
$$;
revoke all on function public.scheduler_purge_call_text() from public, anon;
grant execute on function public.scheduler_purge_call_text() to authenticated;
