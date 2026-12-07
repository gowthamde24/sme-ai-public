-- Developer API, live keys (7 Dec 2026; owner said yes to both points; DRAFT for the planner's review, NOT applied anywhere):
--  1. the guard no longer suspends a workspace on the FIRST burst after a quiet hour. A request over the cap is answered 429 rate_limited with Retry-After, as before the burst rule existed. Live access is suspended only for
--     SUSTAINED or ENORMOUS pressure (reason `anomaly_rate`) or repeated refusals (reason `anomaly_auth`):
--       a. 5 times the cap or more ATTEMPTS in one minute (150 at the default cap of 30), a client that ignores the 429s completely;
--       b. refused with 429 in at least 5 different minutes of the last 10 AND at least 100 refused answers in those 10 minutes (a client that obeys Retry-After is refused about once a minute and never reaches 100);
--       c. twenty missing-scope / address refusals in a minute (unchanged);
--       d. thirty `lead_refused` log rows (invalid or sensitive input) of one key in a minute; leads refused inside a BULK request are logged with a `bulk_` word and do not count (a bad batch is one mistake, not an attack).
--     The state, the reason words and the operator's `operator_developer_live_clear` are unchanged.
--  2. bulk import: `public.developer_bulk_reserve` reserves a batch's budget ATOMICALLY (all or nothing): items a minute per key (`bulk_per_minute`, default 200, operator-tunable 1..2000) and twice that per workspace.
--     The request itself still counts once against the request cap; the items count in a new column `developer_api_usage.items`. A batch that does not fit is refused as a whole with retry_after (nothing partial).
-- Additive: two columns, one table, three functions, one operator function, and exact-text patches of public.developer_api_auth, public.developer_live_log_add and public.scheduler_developer_live_purge, each of which
-- refuses to run when the text is not what it expects and does nothing when already patched. Nothing is switched on: live keys still need DEVELOPER_LIVE=on and a workspace the Owner enabled after our KYC check.

-- ---------------------------------------------------------------------------------------------------------------- 1. columns and the counter table
alter table public.developer_live_access add column bulk_per_minute integer not null default 200 check (bulk_per_minute between 1 and 2000);
comment on column public.developer_live_access.bulk_per_minute is 'SAFE: leads a minute one live key may send in bulk requests (the workspace gets twice that); operator-tunable. CLEAN-EXEMPT: integer with CHECK range';

alter table integrations.developer_api_usage add column items integer not null default 0 check (items >= 0);
comment on column integrations.developer_api_usage.items is 'SAFE: leads sent in bulk requests in this minute (the budget of public.developer_bulk_reserve). CLEAN-EXEMPT: integer with CHECK';

create table integrations.developer_live_limited (
  key_id uuid not null references public.developer_api_keys (id),
  minute timestamptz not null,
  n      integer not null default 0 check (n >= 0),
  primary key (key_id, minute)
);
comment on table integrations.developer_live_limited is 'How many requests of a live key were answered 429 (over the cap), per minute: sustained or enormous pressure suspends the workspace''s live access. Purged after 40 days.';
comment on column integrations.developer_live_limited.key_id is 'SAFE: the key. CLEAN-EXEMPT: uuid';
comment on column integrations.developer_live_limited.minute is 'SAFE: the minute. CLEAN-EXEMPT: timestamp';
comment on column integrations.developer_live_limited.n is 'SAFE: a count. CLEAN-EXEMPT: integer';
alter table integrations.developer_live_limited enable row level security;
alter table integrations.developer_live_limited force row level security;
revoke all on integrations.developer_live_limited from public, anon, authenticated, service_role;

-- ---------------------------------------------------------------------------------------------------------------- 2. one place that decides "too much, too long"
create function app.developer_live_note_limited(p_key uuid, p_tenant uuid, p_minute timestamptz, p_attempts integer, p_cap integer) returns boolean
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_minutes integer;
  v_total integer;
begin
  insert into integrations.developer_live_limited as l (key_id, minute, n) values (p_key, p_minute, 1) on conflict (key_id, minute) do update set n = l.n + 1;
  select count(*), coalesce(sum(l.n), 0) into v_minutes, v_total from integrations.developer_live_limited l
   where l.key_id = p_key and l.minute > p_minute - interval '10 minutes' and l.minute <= p_minute;
  if p_attempts >= p_cap * 5 or (v_minutes >= 5 and v_total >= 100) then
    update public.developer_live_access set status = 'suspended', suspended_at = now(), suspended_reason = 'anomaly_rate', updated_at = now() where tenant_id = p_tenant and status = 'enabled';
    return true;
  end if;
  return false;
end;
$$;
revoke all on function app.developer_live_note_limited(uuid, uuid, timestamptz, integer, integer) from public, anon, authenticated, service_role;

-- ---------------------------------------------------------------------------------------------------------------- 3. the door: 429 first, the first-burst rule is gone
do $patch$
declare
  v_def  text := pg_get_functiondef('public.developer_api_auth(text, text, text)'::regprocedure);
  v_old1 constant text := E'  if v_n > v_key_cap then\n    return jsonb_build_object(''ok'', false, ''code'', ''rate_limited'', ''retry_after'', greatest(1, 60 - extract(second from now())::integer));\n  end if;\n';
  v_new1 constant text := E'  if v_n > v_key_cap then\n    if k.mode = ''live'' then   -- an answer of 429 is normal; only sustained or enormous pressure suspends\n      if app.developer_live_note_limited(k.id, k.tenant_id, v_minute, v_n, v_key_cap) then\n        return jsonb_build_object(''ok'', false, ''code'', ''live_suspended'');\n      end if;\n    end if;\n    return jsonb_build_object(''ok'', false, ''code'', ''rate_limited'', ''retry_after'', greatest(1, 60 - extract(second from now())::integer));\n  end if;\n';
  v_old2 constant text := E'  if v_t > v_ws_cap then\n    return jsonb_build_object(''ok'', false, ''code'', ''rate_limited'', ''retry_after'', greatest(1, 60 - extract(second from now())::integer));\n  end if;\n';
  v_new2 constant text := E'  if v_t > v_ws_cap then\n    if k.mode = ''live'' then\n      if app.developer_live_note_limited(k.id, k.tenant_id, v_minute, v_t, v_ws_cap) then\n        return jsonb_build_object(''ok'', false, ''code'', ''live_suspended'');\n      end if;\n    end if;\n    return jsonb_build_object(''ok'', false, ''code'', ''rate_limited'', ''retry_after'', greatest(1, 60 - extract(second from now())::integer));\n  end if;\n';
  v_old3 constant text := E'  if k.mode = ''live'' and v_n >= (v_key_cap * 4 + 4) / 5 then   -- a burst: at 80% of the key''s cap AND at least ten times its average of the last hour (quiet minutes count as zero)\n    select coalesce(sum(u.n), 0)::numeric / 60 into v_avg from integrations.developer_api_usage u where u.key_id = k.id and u.minute < v_minute and u.minute >= v_minute - interval ''60 minutes'';\n    if v_n >= 10 * v_avg then\n      update public.developer_live_access set status = ''suspended'', suspended_at = now(), suspended_reason = ''anomaly_rate'', updated_at = now() where tenant_id = k.tenant_id and status = ''enabled'';\n      return jsonb_build_object(''ok'', false, ''code'', ''live_suspended'');\n    end if;\n  end if;\n';
begin
  if position('developer_live_note_limited' in v_def) > 0 then
    return;
  end if;
  if position(v_old1 in v_def) = 0 or position(v_old2 in v_def) = 0 or position(v_old3 in v_def) = 0 then
    raise exception 'live guard: public.developer_api_auth is not the function this migration expects';
  end if;
  execute replace(replace(replace(v_def, v_old1, v_new1), v_old2, v_new2), v_old3, E'  -- (the 7 Dec 2026 change: no suspension on a first burst; see app.developer_live_note_limited)\n');
end
$patch$;

-- ---------------------------------------------------------------------------------------------------------------- 4. repeated invalid input suspends too (a bulk request's own refusals do not count)
do $patch$
declare
  v_def  text := pg_get_functiondef('public.developer_live_log_add(text, text, text, text, text, text)'::regprocedure);
  v_old  constant text := E'values (k.tenant_id, k.id, p_action, p_purpose, p_gate_result, p_consent_version, p_number_hash);\n  return true;\n';
  v_new  constant text := E'values (k.tenant_id, k.id, p_action, p_purpose, p_gate_result, p_consent_version, p_number_hash);\n  if p_action = ''lead_refused'' and p_gate_result !~ ''^bulk_'' and (select count(*) from integrations.developer_live_log g where g.key_id = k.id and g.action = ''lead_refused'' and g.gate_result !~ ''^bulk_'' and g.at > now() - interval ''1 minute'') >= 30 then\n    update public.developer_live_access set status = ''suspended'', suspended_at = now(), suspended_reason = ''anomaly_auth'', updated_at = now() where tenant_id = k.tenant_id and status = ''enabled'';\n  end if;\n  return true;\n';
begin
  if position('anomaly_auth' in v_def) > 0 then
    return;
  end if;
  if position(v_old in v_def) = 0 then
    raise exception 'live guard: public.developer_live_log_add is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

-- ---------------------------------------------------------------------------------------------------------------- 5. the clean-up knows the new counter
do $patch$
declare
  v_def  text := pg_get_functiondef('public.scheduler_developer_live_purge()'::regprocedure);
  v_old  constant text := E'  delete from integrations.developer_live_refusals where minute < now() - interval ''40 days'';\n';
  v_new  constant text := E'  delete from integrations.developer_live_limited where minute < now() - interval ''40 days'';\n  delete from integrations.developer_live_refusals where minute < now() - interval ''40 days'';\n';
begin
  if position('developer_live_limited' in v_def) > 0 then
    return;
  end if;
  if position(v_old in v_def) = 0 then
    raise exception 'live guard: public.scheduler_developer_live_purge is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

-- ---------------------------------------------------------------------------------------------------------------- 6. bulk: the budget of a whole batch, all or nothing
-- answers: {ok:true, items_left}, {ok:false, code: invalid_key | live_not_available | live_suspended | bulk_too_large | rate_limited (retry_after)}.
-- The caller (the API) has ALREADY passed public.developer_api_auth for this request (scope leads:write, the request cap, the live checks); this adds the items.
create function public.developer_bulk_reserve(p_key_hash text, p_n integer) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  k public.developer_api_keys;
  a public.developer_live_access;
  v_why text;
  v_cap integer := 200;
  v_minute timestamptz := date_trunc('minute', now());
  v_used integer;
  v_ws_used integer;
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_n is null or p_n not between 1 and 100 then
    return jsonb_build_object('ok', false, 'code', 'bulk_too_large');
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
    v_cap := a.bulk_per_minute;
  end if;
  if p_n > v_cap then
    return jsonb_build_object('ok', false, 'code', 'bulk_too_large', 'limit', v_cap);
  end if;
  perform pg_advisory_xact_lock(hashtextextended('developer_bulk:' || k.tenant_id::text, 0));   -- one reservation at a time per workspace: the check and the add are one step
  select coalesce(u.items, 0) into v_used from integrations.developer_api_usage u where u.key_id = k.id and u.minute = v_minute;
  select coalesce(sum(u.items), 0)::integer into v_ws_used from integrations.developer_api_usage u join public.developer_api_keys kk on kk.id = u.key_id
   where u.tenant_id = k.tenant_id and u.minute = v_minute and kk.mode = k.mode;
  if coalesce(v_used, 0) + p_n > v_cap or v_ws_used + p_n > v_cap * 2 then
    if k.mode = 'live' then
      if app.developer_live_note_limited(k.id, k.tenant_id, v_minute, coalesce(v_used, 0) + p_n, v_cap) then
        return jsonb_build_object('ok', false, 'code', 'live_suspended');
      end if;
    end if;
    return jsonb_build_object('ok', false, 'code', 'rate_limited', 'retry_after', greatest(1, 60 - extract(second from now())::integer));
  end if;
  insert into integrations.developer_api_usage as u (key_id, tenant_id, minute, n, items) values (k.id, k.tenant_id, v_minute, 0, p_n)
  on conflict (key_id, minute) do update set items = u.items + p_n;
  return jsonb_build_object('ok', true, 'items_left', v_cap - coalesce(v_used, 0) - p_n);
end;
$$;
revoke all on function public.developer_bulk_reserve(text, integer) from public, anon;
grant execute on function public.developer_bulk_reserve(text, integer) to authenticated;

-- the operator's knob (the same way as the other live limits: no signed-in person, no tenant-facing call)
create function app.operator_developer_live_bulk_set(p_tenant_id uuid, p_per_minute integer) returns void
language plpgsql
set search_path = ''
as $$
begin
  if auth.uid() is not null then
    raise exception 'operator only' using errcode = '42501';
  end if;
  update public.developer_live_access set bulk_per_minute = p_per_minute, updated_at = now() where tenant_id = p_tenant_id;
end;
$$;
revoke all on function app.operator_developer_live_bulk_set(uuid, integer) from public, anon, authenticated, service_role;
