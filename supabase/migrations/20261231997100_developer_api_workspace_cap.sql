-- Developer API: a per-WORKSPACE request cap (5 Dec 2026). Before this the only limit was 60 a minute PER KEY, and up to 10 keys a workspace
-- (600 a minute). Now the workspace as a whole gets 120 a minute. Same function, same answers; the one new refusal is the existing
-- 'rate_limited' word. Counted from the existing per-key counters (index developer_api_usage_tenant on tenant_id, minute): no table change.
create or replace function public.developer_api_auth(p_key_hash text, p_scope text, p_ip text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  k public.developer_api_keys;
  v_ip inet;
  v_n integer;
  v_t integer;
  v_minute timestamptz := date_trunc('minute', now());
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  select * into k from public.developer_api_keys x where x.key_hash = p_key_hash and x.revoked_at is null;
  if k.id is null then
    return jsonb_build_object('ok', false, 'code', 'invalid_key');
  end if;
  if p_scope is not null and not (p_scope = any (k.scopes)) then
    return jsonb_build_object('ok', false, 'code', 'missing_scope');
  end if;
  if cardinality(k.ip_allow) > 0 then
    begin
      v_ip := p_ip::inet;
    exception when others then
      v_ip := null;
    end;
    if v_ip is null or not exists (select 1 from unnest(k.ip_allow) c where v_ip <<= c) then
      return jsonb_build_object('ok', false, 'code', 'ip_not_allowed');
    end if;
  end if;
  insert into integrations.developer_api_usage as u (key_id, tenant_id, minute, n) values (k.id, k.tenant_id, v_minute, 1)
  on conflict (key_id, minute) do update set n = u.n + 1
  returning u.n into v_n;
  if v_n > 60 then
    return jsonb_build_object('ok', false, 'code', 'rate_limited', 'retry_after', greatest(1, 60 - extract(second from now())::integer));
  end if;
  select coalesce(sum(u.n), 0)::integer into v_t from integrations.developer_api_usage u where u.tenant_id = k.tenant_id and u.minute = v_minute;
  if v_t > 120 then
    return jsonb_build_object('ok', false, 'code', 'rate_limited', 'retry_after', greatest(1, 60 - extract(second from now())::integer));
  end if;
  return jsonb_build_object('ok', true, 'tenant_id', k.tenant_id, 'key_id', k.id, 'name', k.name, 'remaining', 60 - v_n);
end;
$$;
