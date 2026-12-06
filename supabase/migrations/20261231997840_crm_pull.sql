-- "Also bring new leads from my CRM" (5 Dec 2026): the other direction over the SAME one-button sign-in. The worker reads the leads that appeared in the shop's CRM since a stored cursor and stores them here. Decided by the planner:
--   * a lead that merely EXISTS in a CRM carries NO consent and NO proof of enquiry: source word `crm_import`, which is in NO proof list (call_back_proof, digital_enquiry_age_days) and maps to instant source 'other';
--     nobody is called or messaged on its account; the shop confirms consent with the existing consent card;
--   * no back-fill: the cursor starts when the shop switches it on (an optional 0 to 30 days back is the shop's own tick);
--   * a record whose phone or e-mail already belongs to a person here (which is every record WE pushed) is skipped, so a pushed lead never comes back (the rule lives HERE, not in the API); a remote id is never imported twice.
-- Additive: columns on public.crm_connections (so no new tenant table), four functions, two exact-text patches (the tag list, the connection JSON). Off in the API by CRM_PULL (default off).

-- 1. the state, on the connection
alter table public.crm_connections
  add column pull_on boolean not null default false,
  add column pull_since timestamptz,
  add column pull_cursor timestamptz,
  add column pull_last_at timestamptz,
  add column pull_last_error text check (pull_last_error is null or pull_last_error in ('auth', 'rejected', 'not_found', 'rate_limited', 'server', 'timeout', 'refused', 'tls', 'redirect', 'blocked', 'bad_answer', 'config', 'no_secret')),
  add column pull_received integer not null default 0 check (pull_received >= 0),
  add column pull_last_received_at timestamptz;
comment on column public.crm_connections.pull_on is 'SAFE: whether new leads are brought in from this CRM. CLEAN-EXEMPT: boolean';
comment on column public.crm_connections.pull_since is 'SAFE: the moment (or up to 30 days before it) the shop switched pulling on. CLEAN-EXEMPT: timestamp';
comment on column public.crm_connections.pull_cursor is 'SAFE: the creation time of the newest lead read so far. CLEAN-EXEMPT: timestamp';
comment on column public.crm_connections.pull_last_at is 'SAFE: when the last read happened. CLEAN-EXEMPT: timestamp';
comment on column public.crm_connections.pull_last_error is 'SAFE: a closed word for why the last read failed. CLEAN-EXEMPT: closed CHECK list';
comment on column public.crm_connections.pull_received is 'SAFE: how many leads were brought in so far. CLEAN-EXEMPT: counter';
comment on column public.crm_connections.pull_last_received_at is 'SAFE: when a lead last arrived this way. CLEAN-EXEMPT: timestamp';

-- 2. the source word (a valid tag; NOT in any proof list)
do $patch$
declare
  v_def text := pg_get_functiondef('app.lead_tag_ok(text)'::regprocedure);
  v_old constant text := $o$'developer_api', 'developer_api_unproven'])$o$;
  v_new constant text := $n$'developer_api', 'developer_api_unproven', 'crm_import'])$n$;
begin
  if position(v_new in v_def) > 0 then
    return;
  end if;
  if position(v_old in v_def) = 0 then
    raise exception 'crm pull: app.lead_tag_ok is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

-- 3. the connection as shown carries the pull state
do $patch$
declare
  v_def text := pg_get_functiondef('app.crm_connection_json(public.crm_connections)'::regprocedure);
  v_old constant text := $o$'created_at', c.created_at, 'updated_at', c.updated_at,$o$;
  v_new constant text := $n$'created_at', c.created_at, 'updated_at', c.updated_at,
                            'pull', jsonb_build_object('on', c.pull_on, 'since', c.pull_since, 'last_at', c.pull_last_at, 'last_error', c.pull_last_error, 'received', c.pull_received, 'last_received_at', c.pull_last_received_at),$n$;
begin
  if position('''pull'', jsonb_build_object' in v_def) > 0 then
    return;
  end if;
  if position(v_old in v_def) = 0 then
    raise exception 'crm pull: app.crm_connection_json is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

-- 4. the shop switches it on or off (Owner or Admin, second factor)
create function public.crm_pull_set(p_tenant_id uuid, p_type text, p_on boolean, p_back_days integer default 0) returns jsonb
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
  if p_type is null or p_type not in ('zoho_crm', 'hubspot', 'pipedrive') or p_on is null or p_back_days is null or p_back_days not between 0 and 30 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  select * into c from public.crm_connections x where x.tenant_id = p_tenant_id and x.type = p_type for update;
  if c.id is null then
    return null;
  end if;
  if p_on then
    update public.crm_connections set pull_on = true, pull_since = now() - make_interval(days => p_back_days), pull_cursor = null, pull_last_at = null, pull_last_error = null, updated_at = now() where id = c.id returning * into c;
  else
    update public.crm_connections set pull_on = false, updated_at = now() where id = c.id returning * into c;
  end if;
  return app.crm_connection_json(c);
end;
$$;
revoke all on function public.crm_pull_set(uuid, text, boolean, integer) from public, anon;
grant execute on function public.crm_pull_set(uuid, text, boolean, integer) to authenticated;

-- 5. the worker: which connections to read now (five minutes after a good read, fifteen after a failed one)
create function public.scheduler_crm_pull_due(p_limit integer default 10) returns jsonb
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
               and (c.pull_last_at is null or c.pull_last_at < now() - case when c.pull_last_error is null then interval '5 minutes' else interval '15 minutes' end)
             order by c.pull_last_at nulls first, c.id limit p_limit) d), '[]'::jsonb);
end;
$$;
revoke all on function public.scheduler_crm_pull_due(integer) from public, anon;
grant execute on function public.scheduler_crm_pull_due(integer) to authenticated;

-- 6. the worker: the leads it read (at most 200: name, phone, e-mail, the remote id, when it was made there). In ONE step: the skip rule, the intake and the cursor.
create function public.scheduler_crm_pull_apply(p_connection_id uuid, p_rows jsonb, p_cursor timestamptz) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  c public.crm_connections;
  e jsonb;
  v_new jsonb := '[]'::jsonb;
  v_phone text;
  v_email text;
  v_here integer := 0;
  v_res jsonb;
  v_created integer := 0;
  v_dup integer := 0;
  v_blocked integer := 0;
  v_invalid integer := 0;
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_rows is null or jsonb_typeof(p_rows) <> 'array' or jsonb_array_length(p_rows) > 200 or octet_length(p_rows::text) > 1048576 or p_cursor is null then
    perform app.scheduler_error('invalid');
  end if;
  select * into c from public.crm_connections x where x.id = p_connection_id and x.active and x.pull_on for update;
  if c.id is null then
    return jsonb_build_object('status', 'gone');
  end if;
  if p_cursor < coalesce(c.pull_cursor, c.pull_since) or p_cursor > now() + interval '5 minutes' then
    perform app.scheduler_error('invalid');   -- the cursor only moves forward, and never into the future
  end if;
  perform pg_advisory_xact_lock(hashtextextended('lead_intake:' || c.tenant_id::text, 0));
  for e in select x from jsonb_array_elements(p_rows) x loop
    if jsonb_typeof(e) <> 'object' or nullif(btrim(coalesce(e ->> 'ext_id', '')), '') is null then
      v_invalid := v_invalid + 1;
      continue;
    end if;
    v_phone := app.lead_e164(nullif(btrim(coalesce(e ->> 'phone', '')), ''));
    v_email := nullif(lower(btrim(coalesce(e ->> 'email', ''))), '');
    -- the loop rule: someone already here (everything we pushed is) is not brought back
    if exists (select 1 from public.contacts k where k.tenant_id = c.tenant_id and k.erased_at is null and k.archived_at is null
                  and ((v_phone is not null and k.phone is not null and app.phone_norm(k.phone) = app.phone_norm(v_phone)) or (v_email is not null and lower(k.email) = v_email))) then
      v_here := v_here + 1;
      continue;
    end if;
    v_new := v_new || jsonb_build_array(jsonb_build_object('name', e ->> 'name', 'phone', nullif(btrim(coalesce(e ->> 'phone', '')), ''), 'email', v_email, 'external_id', left(c.type || ':' || (e ->> 'ext_id'), 100),
                                                          'received_at', coalesce(nullif(e ->> 'created_at', ''), to_char(now(), 'YYYY-MM-DD"T"HH24:MI:SSOF'))));
  end loop;
  if jsonb_array_length(v_new) > 0 then
    v_res := app.lead_intake_core(c.tenant_id, null, 'crm_import', null, v_new, false);
    v_created := coalesce((v_res -> 'counts' ->> 'ready')::int, 0);
    v_dup := coalesce((v_res -> 'counts' ->> 'already_imported')::int, 0);
    v_blocked := coalesce((v_res -> 'counts' ->> 'blocked')::int, 0);
    v_invalid := v_invalid + coalesce((v_res -> 'counts' ->> 'invalid')::int, 0);
  end if;
  update public.crm_connections set pull_cursor = p_cursor, pull_last_at = now(), pull_last_error = null, pull_received = pull_received + v_created,
         pull_last_received_at = case when v_created > 0 then now() else pull_last_received_at end where id = c.id;
  return jsonb_build_object('status', 'ok', 'counts', jsonb_build_object('created', v_created, 'already_here', v_here, 'already_imported', v_dup, 'blocked', v_blocked, 'invalid', v_invalid));
end;
$$;
revoke all on function public.scheduler_crm_pull_apply(uuid, jsonb, timestamptz) from public, anon;
grant execute on function public.scheduler_crm_pull_apply(uuid, jsonb, timestamptz) to authenticated;

-- 7. the worker: a read that failed (a closed word; the next try waits fifteen minutes)
create function public.scheduler_crm_pull_failed(p_connection_id uuid, p_reason text) returns boolean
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
  update public.crm_connections set pull_last_at = now(), pull_last_error = p_reason where id = p_connection_id and active and pull_on;
  return found;
end;
$$;
revoke all on function public.scheduler_crm_pull_failed(uuid, text) from public, anon;
grant execute on function public.scheduler_crm_pull_failed(uuid, text) to authenticated;
