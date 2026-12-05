-- Developer LIVE keys, part 1 (5 Dec 2026; design: reports/developer-live-keys-design-5dec.md; legal basis: reports/developer-live-keys-legal-research-5dec.md).
-- A workspace's live access (KYC, contract, operator declaration, the own number), the database kill switch, live keys (sk_live_, data scopes only), and the live checks, caps and anomaly auto-suspend in developer_api_auth.
-- Additive: the test path (sk_test_) answers exactly as before. Off by default: the kill switch row is false and no workspace has live access.

-- ---------------------------------------------------------------------------------------------------------------- the database kill switch
create table integrations.developer_live_switch (
  only_row   boolean primary key default true check (only_row),
  enabled    boolean not null default false,
  updated_at timestamptz not null default now()
);
comment on table integrations.developer_live_switch is 'One row: the database kill switch for ALL live developer keys. false (default): every live key is refused. Changed only by app.operator_developer_live_set (the operator, no signed-in person).';
comment on column integrations.developer_live_switch.only_row is 'SAFE: always true (one row). CLEAN-EXEMPT: boolean';
comment on column integrations.developer_live_switch.enabled is 'SAFE: the switch. CLEAN-EXEMPT: boolean';
comment on column integrations.developer_live_switch.updated_at is 'SAFE: when it last changed. CLEAN-EXEMPT: timestamp';
insert into integrations.developer_live_switch (only_row, enabled) values (true, false);
alter table integrations.developer_live_switch enable row level security;
alter table integrations.developer_live_switch force row level security;
revoke all on integrations.developer_live_switch from public, anon, authenticated, service_role;

create function app.operator_developer_live_set(p_on boolean) returns void
language plpgsql
set search_path = ''
as $$
begin
  if auth.uid() is not null then
    raise exception 'operator only' using errcode = '42501';
  end if;
  update integrations.developer_live_switch set enabled = coalesce(p_on, false), updated_at = now() where only_row;
end;
$$;
revoke all on function app.operator_developer_live_set(boolean) from public, anon, authenticated, service_role;

-- ---------------------------------------------------------------------------------------------------------------- a workspace's live access
create table public.developer_live_access (
  tenant_id            uuid primary key references public.tenants (id),
  status               text not null default 'off' check (status in ('off', 'enabled', 'suspended')),
  kyc_verified_at      timestamptz,
  kyc_note             text check (kyc_note is null or char_length(kyc_note) <= 200),
  contract_version     text check (contract_version is null or contract_version ~ '^[A-Za-z0-9._-]{1,40}$'),
  contract_accepted_at timestamptz,
  contract_accepted_by uuid,
  a2p_declared_on      date,
  a2p_operator         text check (a2p_operator is null or char_length(a2p_operator) between 2 and 80),
  hours_end            time not null default '21:00' check (hours_end between '10:00' and '21:00'),
  rate_per_key         integer not null default 30 check (rate_per_key between 1 and 600),
  rate_per_workspace   integer not null default 60 check (rate_per_workspace between 1 and 1200),
  suspended_at         timestamptz,
  suspended_reason     text check (suspended_reason in ('anomaly_rate', 'anomaly_auth', 'operator')),
  updated_at           timestamptz not null default now(),
  check ((status = 'suspended') = (suspended_at is not null))
);
comment on table public.developer_live_access is 'A workspace''s permission to use live developer keys: KYC (set by the operator), the contract version its Owner accepted, the operator declaration for automated calling, the calling-hours end (never later than 21:00) and the live request caps (the operator may raise them). Written only by the functions below.';
comment on column public.developer_live_access.tenant_id is 'SAFE: the workspace. CLEAN-EXEMPT: uuid';
comment on column public.developer_live_access.status is 'SAFE: off | enabled | suspended. CLEAN-EXEMPT: closed CHECK list';
comment on column public.developer_live_access.kyc_verified_at is 'SAFE: when the operator verified the business. CLEAN-EXEMPT: timestamp';
comment on column public.developer_live_access.kyc_note is 'SAFE: the operator''s short note about the check (no document numbers); shown to nobody outside the operator. CLEAN-EXEMPT: length-limited, written only by app.operator_developer_kyc_set';
comment on column public.developer_live_access.contract_version is 'SAFE: the version string of the contract the Owner accepted. CLEAN-EXEMPT: strict anchored pattern';
comment on column public.developer_live_access.contract_accepted_at is 'SAFE: when. CLEAN-EXEMPT: timestamp';
comment on column public.developer_live_access.contract_accepted_by is 'SAFE: the id of the Owner who accepted. CLEAN-EXEMPT: uuid';
comment on column public.developer_live_access.a2p_declared_on is 'SAFE: the date the business declared automated calling to its telephone operator. CLEAN-EXEMPT: date';
comment on column public.developer_live_access.a2p_operator is 'SAFE: the name of that telephone operator (a company name, not a person). CLEAN-EXEMPT: length-limited';
comment on column public.developer_live_access.hours_end is 'SAFE: the latest time of day a call may be made for this workspace (10:00 to 21:00; shorter is allowed, longer is not). CLEAN-EXEMPT: time with CHECK range';
comment on column public.developer_live_access.rate_per_key is 'SAFE: live requests a minute per key (default 30; the operator may raise it). CLEAN-EXEMPT: integer with CHECK range';
comment on column public.developer_live_access.rate_per_workspace is 'SAFE: live requests a minute for all live keys together (default 60; the operator may raise it). CLEAN-EXEMPT: integer with CHECK range';
comment on column public.developer_live_access.suspended_at is 'SAFE: when live access was suspended. CLEAN-EXEMPT: timestamp';
comment on column public.developer_live_access.suspended_reason is 'SAFE: why. CLEAN-EXEMPT: closed CHECK list';
comment on column public.developer_live_access.updated_at is 'SAFE: last change. CLEAN-EXEMPT: timestamp';
alter table public.developer_live_access enable row level security;
alter table public.developer_live_access force row level security;
revoke all on public.developer_live_access from public, anon, authenticated, service_role;
create trigger developer_live_access_forbid_tenant_id_change before update on public.developer_live_access for each row execute function app.forbid_tenant_id_change();
create trigger audit_developer_live_access after insert or update or delete on public.developer_live_access for each row execute function app.audit_row_change('developer_live_access', '');
grant select (tenant_id, status, kyc_verified_at, contract_version, contract_accepted_at, a2p_declared_on, a2p_operator, hours_end, rate_per_key, rate_per_workspace, suspended_at, suspended_reason, updated_at) on public.developer_live_access to authenticated;
create policy developer_live_access_select on public.developer_live_access for select to authenticated
  using (tenant_id = any (((select app.my_tenant_ids_with_role(array['owner', 'admin']::public.app_role[])))::uuid[]));

-- the refused requests of a live key, a minute at a time (the auto-suspend counts them)
create table integrations.developer_live_refusals (
  key_id uuid not null references public.developer_api_keys (id),
  minute timestamptz not null,
  n      integer not null default 0 check (n >= 0),
  primary key (key_id, minute)
);
comment on table integrations.developer_live_refusals is 'How many requests of a live key were refused for a missing scope or an address outside its allow-list, per minute: twenty in a minute suspend the workspace''s live access. Purged after 40 days.';
comment on column integrations.developer_live_refusals.key_id is 'SAFE: the key. CLEAN-EXEMPT: uuid';
comment on column integrations.developer_live_refusals.minute is 'SAFE: the minute. CLEAN-EXEMPT: timestamp';
comment on column integrations.developer_live_refusals.n is 'SAFE: a count. CLEAN-EXEMPT: integer';
alter table integrations.developer_live_refusals enable row level security;
alter table integrations.developer_live_refusals force row level security;
revoke all on integrations.developer_live_refusals from public, anon, authenticated, service_role;

-- why live use is refused right now, or null when it is allowed: the switch, then the workspace's status
create function app.developer_live_ok(p_tenant uuid) returns text
language sql
stable
security definer
set search_path = ''
as $$
  select case
    when not coalesce((select s.enabled from integrations.developer_live_switch s where s.only_row), false) then 'live_not_available'
    when coalesce((select a.status from public.developer_live_access a where a.tenant_id = p_tenant), 'off') = 'suspended' then 'live_suspended'
    when coalesce((select a.status from public.developer_live_access a where a.tenant_id = p_tenant), 'off') <> 'enabled' then 'live_not_enabled'
    else null
  end
$$;
revoke all on function app.developer_live_ok(uuid) from public;

-- ---------------------------------------------------------------------------------------------------------------- the operator's three moves
create function app.operator_developer_kyc_set(p_tenant_id uuid, p_verified boolean, p_note text) returns void
language plpgsql
set search_path = ''
as $$
begin
  if auth.uid() is not null then
    raise exception 'operator only' using errcode = '42501';
  end if;
  insert into public.developer_live_access as a (tenant_id, kyc_verified_at, kyc_note)
  values (p_tenant_id, case when p_verified then now() end, left(p_note, 200))
  on conflict (tenant_id) do update set kyc_verified_at = case when p_verified then now() end, kyc_note = left(p_note, 200), updated_at = now(),
    status = case when p_verified then a.status else 'off' end,
    suspended_at = case when p_verified then a.suspended_at end, suspended_reason = case when p_verified then a.suspended_reason end;
  if not p_verified then
    update public.developer_api_keys set revoked_at = now() where tenant_id = p_tenant_id and mode = 'live' and revoked_at is null;
  end if;
end;
$$;
revoke all on function app.operator_developer_kyc_set(uuid, boolean, text) from public, anon, authenticated, service_role;

create function app.operator_developer_live_limits_set(p_tenant_id uuid, p_per_key integer, p_per_workspace integer) returns void
language plpgsql
set search_path = ''
as $$
begin
  if auth.uid() is not null then
    raise exception 'operator only' using errcode = '42501';
  end if;
  update public.developer_live_access set rate_per_key = p_per_key, rate_per_workspace = p_per_workspace, updated_at = now() where tenant_id = p_tenant_id;
end;
$$;
revoke all on function app.operator_developer_live_limits_set(uuid, integer, integer) from public, anon, authenticated, service_role;

-- after a suspension the operator clears it: live access goes back to 'off'; the Owner must switch it on again, with the promises
create function app.operator_developer_live_clear(p_tenant_id uuid) returns void
language plpgsql
set search_path = ''
as $$
begin
  if auth.uid() is not null then
    raise exception 'operator only' using errcode = '42501';
  end if;
  update public.developer_live_access set status = 'off', suspended_at = null, suspended_reason = null, updated_at = now() where tenant_id = p_tenant_id and status = 'suspended';
end;
$$;
revoke all on function app.operator_developer_live_clear(uuid) from public, anon, authenticated, service_role;

-- ---------------------------------------------------------------------------------------------------------------- the Owner's moves
-- read (Owner, Admin): what the workspace may do with live keys and what is still missing
create function public.developer_live_get(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  a public.developer_live_access;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  select * into a from public.developer_live_access x where x.tenant_id = p_tenant_id;
  return jsonb_build_object('status', coalesce(a.status, 'off'), 'kyc_verified', a.kyc_verified_at is not null, 'contract_version', a.contract_version, 'contract_accepted_at', a.contract_accepted_at,
    'a2p_declared_on', a.a2p_declared_on, 'a2p_operator', a.a2p_operator, 'hours_end', coalesce(a.hours_end, '21:00'::time), 'suspended_reason', a.suspended_reason, 'suspended_at', a.suspended_at,
    'has_own_number', exists (select 1 from public.phone_numbers n where n.tenant_id = p_tenant_id),
    'available', app.developer_live_ok(p_tenant_id) is distinct from 'live_not_available');
end;
$$;

-- switch live access on (Owner, second factor): needs the operator's KYC, the contract, the declaration to the telephone operator, the own number, and all seven promises
create function public.developer_live_enable(p_tenant_id uuid, p_contract_version text, p_a2p_declared_on date, p_a2p_operator text, p_hours_end time, p_promises jsonb) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  a public.developer_live_access;
  k text;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  perform app.require_aal2();
  if app.developer_live_ok(p_tenant_id) = 'live_not_available' then
    raise exception 'live not available' using errcode = 'DL001';
  end if;
  select * into a from public.developer_live_access x where x.tenant_id = p_tenant_id for update;
  if a.tenant_id is null or a.kyc_verified_at is null then
    raise exception 'business not verified' using errcode = 'DL003';
  end if;
  if a.status = 'suspended' then
    raise exception 'suspended' using errcode = 'DL004';
  end if;
  if p_contract_version is null or p_contract_version !~ '^[A-Za-z0-9._-]{1,40}$' or p_a2p_declared_on is null or p_a2p_declared_on > current_date
     or p_a2p_operator is null or char_length(btrim(p_a2p_operator)) not between 2 and 80 or p_hours_end is null or p_hours_end not between '10:00' and '21:00' or p_promises is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  foreach k in array array['authorised', 'contract_read', 'leads_asked', 'operator_told', 'no_bad_data', 'keys_secret', 'hours_and_stop'] loop
    if coalesce(p_promises ->> k, '') <> 'true' then
      raise exception 'a promise is missing' using errcode = 'DL002';
    end if;
  end loop;
  if not exists (select 1 from public.phone_numbers n where n.tenant_id = p_tenant_id) then
    raise exception 'no own number' using errcode = 'DL005';
  end if;
  update public.developer_live_access set status = 'enabled', contract_version = p_contract_version, contract_accepted_at = now(), contract_accepted_by = auth.uid(),
         a2p_declared_on = p_a2p_declared_on, a2p_operator = btrim(p_a2p_operator), hours_end = p_hours_end, suspended_at = null, suspended_reason = null, updated_at = now()
   where tenant_id = p_tenant_id;
  return public.developer_live_get(p_tenant_id);
end;
$$;

-- switch live access off (Owner or Admin): every live key of the workspace is revoked at once
create function public.developer_live_disable(p_tenant_id uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  perform app.require_aal2();
  update public.developer_live_access set status = 'off', suspended_at = null, suspended_reason = null, updated_at = now() where tenant_id = p_tenant_id and status in ('enabled', 'suspended');
  update public.developer_api_keys set revoked_at = now() where tenant_id = p_tenant_id and mode = 'live' and revoked_at is null;
  return public.developer_live_get(p_tenant_id);
end;
$$;
revoke all on function public.developer_live_get(uuid), public.developer_live_enable(uuid, text, date, text, time, jsonb), public.developer_live_disable(uuid) from public, anon;
grant execute on function public.developer_live_get(uuid), public.developer_live_enable(uuid, text, date, text, time, jsonb), public.developer_live_disable(uuid) to authenticated;

-- ---------------------------------------------------------------------------------------------------------------- live keys in the key table
do $$
declare
  c text;
begin
  for c in select conname from pg_constraint where conrelid = 'public.developer_api_keys'::regclass and contype = 'c'
            and (pg_get_constraintdef(oid) like '%mode = ''test''%' or pg_get_constraintdef(oid) like '%sk_test_%') loop
    execute format('alter table public.developer_api_keys drop constraint %I', c);
  end loop;
end $$;
alter table public.developer_api_keys add constraint developer_api_keys_mode_check check (mode in ('test', 'live'));
alter table public.developer_api_keys add constraint developer_api_keys_prefix_check check (prefix ~ '^sk_(test|live)_[A-Za-z0-9]{4}$' and prefix like 'sk\_' || mode || '\_%');
-- a live key holds data scopes only: it can never place a call or start a campaign
alter table public.developer_api_keys add constraint developer_api_keys_live_scopes_check check (mode = 'test' or scopes <@ array['leads:write', 'leads:read', 'calls:read', 'usage:read']);

drop function public.developer_key_create(uuid, text, text[], text[], text, text, text);
create function public.developer_key_create(p_tenant_id uuid, p_name text, p_scopes text[], p_ip_allow text[], p_key_hash text, p_prefix text, p_last4 text, p_mode text default 'test') returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v public.developer_api_keys;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  perform app.require_aal2();
  if p_mode is null or p_mode not in ('test', 'live') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  if p_mode = 'live' and app.developer_live_ok(p_tenant_id) is not null then
    raise exception 'live not enabled' using errcode = 'DL001';
  end if;
  perform 1 from public.tenants t where t.id = p_tenant_id for update;   -- one create at a time per workspace, so the count holds
  if (select count(*) from public.developer_api_keys k where k.tenant_id = p_tenant_id and k.revoked_at is null) >= 10 then
    return null;
  end if;
  begin
    insert into public.developer_api_keys (tenant_id, name, mode, scopes, ip_allow, key_hash, prefix, last4, created_by)
    values (p_tenant_id, p_name, p_mode, (select array_agg(distinct s order by s) from unnest(p_scopes) s), coalesce(p_ip_allow::cidr[], '{}'), p_key_hash, p_prefix, p_last4, auth.uid())
    returning * into v;
  exception when invalid_text_representation or check_violation or not_null_violation or unique_violation then
    raise exception 'invalid input' using errcode = '22023';
  end;
  return app.developer_key_json(v);
end;
$$;
revoke all on function public.developer_key_create(uuid, text, text[], text[], text, text, text, text) from public, anon;
grant execute on function public.developer_key_create(uuid, text, text[], text[], text, text, text, text) to authenticated;

-- ---------------------------------------------------------------------------------------------------------------- the program door: live checks, caps, anomaly auto-suspend
create or replace function public.developer_api_auth(p_key_hash text, p_scope text, p_ip text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  k public.developer_api_keys;
  a public.developer_live_access;
  v_ip inet;
  v_n integer;
  v_t integer;
  v_why text;
  v_refuse text;
  v_key_cap integer := 60;
  v_ws_cap integer := 120;
  v_avg numeric;
  v_ref integer;
  v_minute timestamptz := date_trunc('minute', now());
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  select * into k from public.developer_api_keys x where x.key_hash = p_key_hash and x.revoked_at is null;
  if k.id is null then
    return jsonb_build_object('ok', false, 'code', 'invalid_key');
  end if;
  if k.mode = 'live' then
    v_why := app.developer_live_ok(k.tenant_id);
    if v_why is not null then
      return jsonb_build_object('ok', false, 'code', v_why);
    end if;
    select * into a from public.developer_live_access x where x.tenant_id = k.tenant_id;
    v_key_cap := a.rate_per_key;
    v_ws_cap := a.rate_per_workspace;
  end if;
  if p_scope is not null and not (p_scope = any (k.scopes)) then
    v_refuse := 'missing_scope';
  elsif cardinality(k.ip_allow) > 0 then
    begin
      v_ip := p_ip::inet;
    exception when others then
      v_ip := null;
    end;
    if v_ip is null or not exists (select 1 from unnest(k.ip_allow) c where v_ip <<= c) then
      v_refuse := 'ip_not_allowed';
    end if;
  end if;
  if v_refuse is not null then
    if k.mode = 'live' then   -- twenty refusals in a minute suspend the workspace's live access
      insert into integrations.developer_live_refusals as r (key_id, minute, n) values (k.id, v_minute, 1) on conflict (key_id, minute) do update set n = r.n + 1 returning r.n into v_ref;
      if v_ref >= 20 then
        update public.developer_live_access set status = 'suspended', suspended_at = now(), suspended_reason = 'anomaly_auth', updated_at = now() where tenant_id = k.tenant_id and status = 'enabled';
        return jsonb_build_object('ok', false, 'code', 'live_suspended');
      end if;
    end if;
    return jsonb_build_object('ok', false, 'code', v_refuse);
  end if;
  insert into integrations.developer_api_usage as u (key_id, tenant_id, minute, n) values (k.id, k.tenant_id, v_minute, 1)
  on conflict (key_id, minute) do update set n = u.n + 1
  returning u.n into v_n;
  if v_n > v_key_cap then
    return jsonb_build_object('ok', false, 'code', 'rate_limited', 'retry_after', greatest(1, 60 - extract(second from now())::integer));
  end if;
  select coalesce(sum(u.n), 0)::integer into v_t from integrations.developer_api_usage u join public.developer_api_keys kk on kk.id = u.key_id
   where u.tenant_id = k.tenant_id and u.minute = v_minute and kk.mode = k.mode;
  if v_t > v_ws_cap then
    return jsonb_build_object('ok', false, 'code', 'rate_limited', 'retry_after', greatest(1, 60 - extract(second from now())::integer));
  end if;
  if k.mode = 'live' and v_n >= (v_key_cap * 4 + 4) / 5 then   -- a burst: at 80% of the key's cap AND at least ten times its average of the last hour (quiet minutes count as zero)
    select coalesce(sum(u.n), 0)::numeric / 60 into v_avg from integrations.developer_api_usage u where u.key_id = k.id and u.minute < v_minute and u.minute >= v_minute - interval '60 minutes';
    if v_n >= 10 * v_avg then
      update public.developer_live_access set status = 'suspended', suspended_at = now(), suspended_reason = 'anomaly_rate', updated_at = now() where tenant_id = k.tenant_id and status = 'enabled';
      return jsonb_build_object('ok', false, 'code', 'live_suspended');
    end if;
  end if;
  return jsonb_build_object('ok', true, 'tenant_id', k.tenant_id, 'key_id', k.id, 'name', k.name, 'mode', k.mode, 'remaining', v_key_cap - v_n);
end;
$$;
