-- Outbound webhooks (5 Dec 2026): (1) replay of a dead delivery by an Owner or Admin, (2) an endpoint is paused after ten dead deliveries in a row, (3) a per-workspace delivery cap of 600 an hour.
-- Same tables, same states; two existing functions are replaced with the same signatures and the original behaviour plus the new rules; one function is new. Additive.

-- (3) the cap: over 600 deliveries made in the last hour for a workspace, a NEW delivery is recorded as dead with the reason 'blocked' (nothing is sent; the Owner can replay it later)
create or replace function app.webhook_enqueue(p_tenant uuid, p_event text, p_kind text, p_subject uuid) returns void
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_event_id uuid := gen_random_uuid();
  v_over boolean;
begin
  if not exists (select 1 from public.webhook_endpoints e where e.tenant_id = p_tenant and e.active and p_event = any (e.events)) then
    return;
  end if;
  begin
    select (select count(*) from public.webhook_deliveries d where d.tenant_id = p_tenant and d.created_at > now() - interval '1 hour' and d.event <> 'test.ping') >= 600 into v_over;
    insert into public.webhook_deliveries (tenant_id, endpoint_id, event_id, event, subject_kind, subject_id, next_attempt_at, status, attempts, last_error)
    select e.tenant_id, e.id, v_event_id, p_event, p_kind, p_subject, app.outbox_now(), case when v_over then 'dead' else 'pending' end, case when v_over then 1 else 0 end, case when v_over then 'blocked' end
      from public.webhook_endpoints e where e.tenant_id = p_tenant and e.active and p_event = any (e.events);
  exception when others then
    raise warning 'webhook enqueue skipped (%)', sqlstate;
  end;
end;
$$;
revoke all on function app.webhook_enqueue(uuid, text, text, uuid) from public;

-- (2) pausing: after a delivery turns dead, if the endpoint's last ten real deliveries (never a test ping) are all dead, the endpoint is switched off (active = false); the Owner sees it off and turns it on again
create or replace function public.webhook_delivery_record(p_id uuid, p_ok boolean, p_status integer, p_error text, p_retry_in_s integer) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  d public.webhook_deliveries;
  v_now timestamptz := app.outbox_now();
  v_dead integer;
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_ok is null or (p_retry_in_s is not null and p_retry_in_s not between 1 and 86400) or (p_status is not null and p_status not between 100 and 599)
     or (p_error is not null and p_error not in ('timeout', 'refused', 'tls', 'status', 'redirect', 'blocked', 'dns', 'too_large', 'no_secret')) then
    perform app.scheduler_error('invalid');
  end if;
  select * into d from public.webhook_deliveries x where x.id = p_id for update;
  if not found or d.status not in ('pending', 'retrying') then
    return jsonb_build_object('state', 'gone');
  end if;
  if p_ok then
    update public.webhook_deliveries set status = 'delivered', attempts = d.attempts + 1, delivered_at = v_now, claimed_until = null, last_status_code = p_status, last_error = null where id = d.id;
    if d.event <> 'test.ping' then
      update public.webhook_endpoints set failing_since = null where tenant_id = d.tenant_id and id = d.endpoint_id and failing_since is not null;
    end if;
    return jsonb_build_object('state', 'delivered');
  end if;
  if p_retry_in_s is not null then
    update public.webhook_deliveries set status = 'retrying', attempts = d.attempts + 1, next_attempt_at = v_now + make_interval(secs => p_retry_in_s), claimed_until = null,
           last_status_code = p_status, last_error = coalesce(p_error, 'status') where id = d.id;
    return jsonb_build_object('state', 'retrying');
  end if;
  update public.webhook_deliveries set status = 'dead', attempts = d.attempts + 1, claimed_until = null, last_status_code = p_status, last_error = coalesce(p_error, 'status') where id = d.id;
  if d.event <> 'test.ping' then
    update public.webhook_endpoints set failing_since = coalesce(failing_since, v_now) where tenant_id = d.tenant_id and id = d.endpoint_id;
    select count(*) filter (where r.status = 'dead') into v_dead
      from (select x.status from public.webhook_deliveries x where x.tenant_id = d.tenant_id and x.endpoint_id = d.endpoint_id and x.event <> 'test.ping' order by x.created_at desc, x.id desc limit 10) r;
    if v_dead >= 10 then
      update public.webhook_endpoints set active = false, updated_at = v_now where tenant_id = d.tenant_id and id = d.endpoint_id and active;
      return jsonb_build_object('state', 'dead', 'paused', true);
    end if;
  end if;
  return jsonb_build_object('state', 'dead');
end;
$$;

-- (1) replay: an Owner or Admin (second factor) queues a dead delivery of the last 30 days once more, from the start of its retry schedule. Never a test ping; never for an endpoint that is switched off.
create function public.webhook_delivery_replay(p_tenant_id uuid, p_endpoint_id uuid, p_delivery_id uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  d public.webhook_deliveries;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  perform app.require_aal2();
  select * into d from public.webhook_deliveries x where x.id = p_delivery_id and x.tenant_id = p_tenant_id and x.endpoint_id = p_endpoint_id for update;
  if not found or d.status <> 'dead' or d.event = 'test.ping' or d.created_at < now() - interval '30 days' then
    return null;
  end if;
  if not exists (select 1 from public.webhook_endpoints e where e.tenant_id = p_tenant_id and e.id = p_endpoint_id and e.active) then
    raise exception 'endpoint is off' using errcode = '55000';
  end if;
  update public.webhook_deliveries set status = 'pending', attempts = 0, next_attempt_at = app.outbox_now(), claimed_until = null, last_status_code = null, last_error = null where id = d.id;
  return jsonb_build_object('id', d.id, 'status', 'pending');
end;
$$;
revoke all on function public.webhook_delivery_replay(uuid, uuid, uuid) from public, anon;
grant execute on function public.webhook_delivery_replay(uuid, uuid, uuid) to authenticated;
