-- Lead pull: how often it reads, and "Read now" (6 Dec 2026; owner's request, planner-approved sizing).
--   * every_min per connection: 5 (default), 15 or 60 for any workspace; 1 ("Fast") only where the OPERATOR allowed it for that workspace and tool (pull_fast_ok, off by default); a Fast connection drops back to 5 by itself
--     after a rate_limited answer from the CRM. After a FAILED read the next try stays 15 minutes later.
--   * "Read now": the Owner or Admin asks for a read at the next worker tick (no second factor: it only reads); at most one ask a minute per connection.
-- Additive: three columns on public.crm_connections (no new table), one new public function, one operator function, the pull functions of 997840 re-made with the same names, attributes and grants, one exact-text patch of the connection JSON.

-- 1. the state, on the connection
alter table public.crm_connections
  add column pull_every_min integer not null default 5 check (pull_every_min in (1, 5, 15, 60)),
  add column pull_fast_ok boolean not null default false,
  add column pull_read_now_at timestamptz;
comment on column public.crm_connections.pull_every_min is 'SAFE: minutes between reads of the CRM (1 only when the operator allowed it). CLEAN-EXEMPT: closed CHECK list';
comment on column public.crm_connections.pull_fast_ok is 'SAFE: the operator allows the 1-minute read for this connection. CLEAN-EXEMPT: boolean';
comment on column public.crm_connections.pull_read_now_at is 'SAFE: when the shop last pressed Read now. CLEAN-EXEMPT: timestamp';

-- 2. the connection as shown carries them
do $patch$
declare
  v_def text := pg_get_functiondef('app.crm_connection_json(public.crm_connections)'::regprocedure);
  v_old constant text := $o$'received', c.pull_received, 'last_received_at', c.pull_last_received_at)$o$;
  v_new constant text := $n$'received', c.pull_received, 'last_received_at', c.pull_last_received_at, 'every_min', c.pull_every_min, 'fast_allowed', c.pull_fast_ok, 'read_now_at', c.pull_read_now_at)$n$;
begin
  if position('''every_min'', c.pull_every_min' in v_def) > 0 then
    return;
  end if;
  if position(v_old in v_def) = 0 then
    raise exception 'crm pull interval: app.crm_connection_json is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

-- 3. the shop switches it on or off and picks the interval (Owner or Admin, second factor). p_every_min null = keep what it is. Switching ON when it is already on changes only the interval, unless a back-days window (1 to 30) is asked for: then it starts again from there.
drop function public.crm_pull_set(uuid, text, boolean, integer);
create function public.crm_pull_set(p_tenant_id uuid, p_type text, p_on boolean, p_back_days integer default 0, p_every_min integer default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  c public.crm_connections;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  perform app.require_aal2();
  if p_type is null or p_type not in ('zoho_crm', 'hubspot', 'pipedrive') or p_on is null or p_back_days is null or p_back_days not between 0 and 30
     or (p_every_min is not null and p_every_min not in (1, 5, 15, 60)) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  select * into c from public.crm_connections x where x.tenant_id = p_tenant_id and x.type = p_type for update;
  if c.id is null then
    return null;
  end if;
  if p_every_min = 1 and not c.pull_fast_ok then
    raise exception 'fast reading is not allowed for this connection' using errcode = '55000';
  end if;
  if p_on and c.pull_on and p_back_days = 0 then
    -- already on and no new back-days window asked for (the shop only changed the interval, or pressed the switch again): the start, the cursor, the last read and its error are NOT touched, so no lead is skipped and nothing is read twice
    update public.crm_connections set pull_every_min = coalesce(p_every_min, pull_every_min), updated_at = now() where id = c.id returning * into c;
  elsif p_on then
    update public.crm_connections set pull_on = true, pull_since = now() - make_interval(days => p_back_days), pull_cursor = null, pull_last_at = null, pull_last_error = null,
           pull_every_min = coalesce(p_every_min, pull_every_min), updated_at = now() where id = c.id returning * into c;
  else
    update public.crm_connections set pull_on = false, pull_every_min = coalesce(p_every_min, pull_every_min), updated_at = now() where id = c.id returning * into c;
  end if;
  return app.crm_connection_json(c);
end;
$$;
revoke all on function public.crm_pull_set(uuid, text, boolean, integer, integer) from public, anon;
grant execute on function public.crm_pull_set(uuid, text, boolean, integer, integer) to authenticated;

-- 4. Read now (Owner or Admin; no second factor: it only reads): the next worker tick reads this connection. One ask a minute.
create function public.crm_pull_read_now(p_tenant_id uuid, p_type text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  c public.crm_connections;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_type is null or p_type not in ('zoho_crm', 'hubspot', 'pipedrive') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  select * into c from public.crm_connections x where x.tenant_id = p_tenant_id and x.type = p_type for update;
  if c.id is null then
    return null;
  end if;
  if not (c.active and c.pull_on) then
    raise exception 'pulling is not on' using errcode = '55000';
  end if;
  if c.pull_read_now_at is not null and c.pull_read_now_at > now() - interval '1 minute' then
    raise exception 'wait a minute' using errcode = '54000';
  end if;
  update public.crm_connections set pull_read_now_at = now(), updated_at = now() where id = c.id returning * into c;
  return app.crm_connection_json(c);
end;
$$;
revoke all on function public.crm_pull_read_now(uuid, text) from public, anon;
grant execute on function public.crm_pull_read_now(uuid, text) to authenticated;

-- 5. the operator allows (or takes away) the 1-minute read for one workspace's connection; taking it away puts the interval back to 5
create function app.operator_crm_pull_fast_set(p_tenant_id uuid, p_type text, p_on boolean) returns void
language plpgsql
set search_path = ''
as $$
begin
  if auth.uid() is not null then
    raise exception 'operator only' using errcode = '42501';
  end if;
  update public.crm_connections set pull_fast_ok = coalesce(p_on, false), pull_every_min = case when coalesce(p_on, false) then pull_every_min when pull_every_min = 1 then 5 else pull_every_min end
   where tenant_id = p_tenant_id and type = p_type;
end;
$$;
revoke all on function app.operator_crm_pull_fast_set(uuid, text, boolean) from public, anon, authenticated, service_role;

-- 6. the worker: which connections to read now: every_min after a good read, fifteen after a failed one, or at once after Read now
create or replace function public.scheduler_crm_pull_due(p_limit integer default 10) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 50 then
    perform app.scheduler_error('invalid');
  end if;
  return coalesce((
    select jsonb_agg(jsonb_build_object('id', d.id, 'tenant_id', d.tenant_id, 'type', d.type, 'config', d.config, 'secret_version', d.secret_version, 'cursor', coalesce(d.pull_cursor, d.pull_since)) order by d.pull_last_at nulls first, d.id)
      from (select * from public.crm_connections c
             where c.active and c.pull_on and c.type in ('zoho_crm', 'hubspot', 'pipedrive') and c.pull_since is not null
               and (c.pull_last_at is null
                    or c.pull_last_at < now() - case when c.pull_last_error is null then make_interval(mins => c.pull_every_min) else interval '15 minutes' end
                    or (c.pull_read_now_at is not null and c.pull_read_now_at > c.pull_last_at))
             order by c.pull_last_at nulls first, c.id limit p_limit) d), '[]'::jsonb);
end;
$$;

-- 7. a failed read: the closed word, and a Fast connection that the CRM rate-limited goes back to every 5 minutes
create or replace function public.scheduler_crm_pull_failed(p_connection_id uuid, p_reason text) returns boolean
language plpgsql
security definer
set search_path = ''
as $$
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_reason is null or p_reason not in ('auth', 'rejected', 'not_found', 'rate_limited', 'server', 'timeout', 'refused', 'tls', 'redirect', 'blocked', 'bad_answer', 'config', 'no_secret') then
    perform app.scheduler_error('invalid');
  end if;
  update public.crm_connections set pull_last_at = now(), pull_last_error = p_reason,
         pull_every_min = case when p_reason = 'rate_limited' and pull_every_min = 1 then 5 else pull_every_min end
   where id = p_connection_id and active and pull_on;
  return found;
end;
$$;
