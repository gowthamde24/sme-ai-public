-- A free shop sees its calls (23 Dec 2026): billing_usage_by_employee counted calls and minutes only from pricing.usage, and a call of a billing-exempt workspace is never written there
-- (pricing_charge_call answers "skipped: exempt"), so a free shop with calls read "No calls".
--
-- For a billing-exempt workspace the calls, the minutes, the average length and calls_30d now come from public.phone_calls: answered, ended, with a length, no test call (sandbox or simulated), which is what
-- pricing_uncharged_calls would charge for anyone else, in the same half minutes. Its average cost per call is null (its calls cost nothing). Every other workspace: the answer as before, plus the new key.
-- New key `calls_from`: 'charges' (the ledger) or 'calls' (phone_calls). An API that does not know it ignores it. Nothing is charged, written or changed; who may read is unchanged (Owner, Admin).
--
-- Way back: create or replace public.billing_usage_by_employee with the body of migration 20261231992795.

create or replace function public.billing_usage_by_employee(p_tenant_id uuid, p_days integer) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_from    timestamptz;
  v_total   bigint;
  v_balance bigint;
  v_14      bigint;
  v_default uuid;
  v_rows    jsonb;
  v_search  jsonb;
  v_exempt  boolean;
  v_calls   bigint;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform pricing.deny();
  end if;
  if p_days is null or p_days not in (7, 30, 90) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_from := now() - make_interval(days => p_days);
  v_exempt := exists (select 1 from public.tenants t where t.id = p_tenant_id and t.billing_exempt);
  select e.id into v_default from public.ai_employees e where e.tenant_id = p_tenant_id and e.is_default limit 1;
  select coalesce(sum(u.charged_paise), 0)::bigint into v_total from pricing.usage u where u.tenant_id = p_tenant_id and u.at >= v_from;
  with charged as (
    select coalesce(pc.ai_employee_id, v_default) as emp, count(*) as calls, sum(u.charged_paise)::bigint as spent, sum(u.half_minutes)::bigint as halves,
           round(avg(pc.duration_s))::integer as avg_len
      from pricing.usage u
      left join public.phone_calls pc on pc.tenant_id = u.tenant_id and pc.id = u.ref
     where u.tenant_id = p_tenant_id and u.kind = 'call' and u.at >= v_from
     group by 1
  ), happened as (   -- 998790: a billing-exempt workspace's calls, by the rule of pricing_uncharged_calls (answered, ended, with a length, no test call), in the same half minutes
    select coalesce(pc.ai_employee_id, v_default) as emp, count(*) as calls, sum(pricing.half_minutes_of(pc.duration_s, true))::bigint as halves, round(avg(pc.duration_s))::integer as avg_len
      from public.phone_calls pc
     where v_exempt and pc.tenant_id = p_tenant_id and pc.answered_at is not null and pc.duration_s > 0 and pc.ended_at >= v_from and not pc.sandbox and not pc.simulated
     group by 1
  ), per as (
    select c.emp, c.calls, c.spent, c.halves, c.avg_len from charged c where not v_exempt
    union all
    select coalesce(h.emp, c.emp), coalesce(h.calls, 0), coalesce(c.spent, 0), coalesce(h.halves, 0), h.avg_len from happened h full join charged c on c.emp = h.emp where v_exempt
  )
  select coalesce(jsonb_agg(jsonb_build_object(
           'employee_id', e.id, 'name', e.name, 'role', e.role_code, 'is_default', e.is_default, 'status', e.status,
           'spent_paise', coalesce(p.spent, 0), 'calls', coalesce(p.calls, 0), 'minutes', round(coalesce(p.halves, 0) / 2.0, 1),
           'avg_paise_per_call', case when not v_exempt and coalesce(p.calls, 0) > 0 then round(p.spent::numeric / p.calls)::bigint end, 'avg_call_seconds', p.avg_len,
           'share', case when v_total > 0 then round(coalesce(p.spent, 0)::numeric / v_total, 4) end) order by coalesce(p.spent, 0) desc, e.sort_order, e.name), '[]'::jsonb)
    into v_rows
    from public.ai_employees e left join per p on p.emp = e.id
   where e.tenant_id = p_tenant_id and (e.status <> 'archived' or p.spent is not null);
  select jsonb_build_object('spent_paise', coalesce(sum(u.charged_paise), 0)::bigint, 'searches', count(*), 'share', case when v_total > 0 then round(coalesce(sum(u.charged_paise), 0)::numeric / v_total, 4) end)
    into v_search from pricing.usage u where u.tenant_id = p_tenant_id and u.kind = 'search' and u.at >= v_from;
  v_balance := pricing.balance_of(p_tenant_id);
  if v_exempt then
    select count(*) into v_calls from public.phone_calls pc
     where pc.tenant_id = p_tenant_id and pc.answered_at is not null and pc.duration_s > 0 and pc.ended_at >= now() - interval '30 days' and not pc.sandbox and not pc.simulated;
  else
    select count(*) into v_calls from pricing.usage u where u.tenant_id = p_tenant_id and u.kind = 'call' and u.at >= now() - interval '30 days';
  end if;
  select coalesce(sum(u.charged_paise), 0)::bigint into v_14 from pricing.usage u where u.tenant_id = p_tenant_id and u.at >= now() - interval '14 days';
  return jsonb_build_object(
    'days', p_days, 'total_spent_paise', v_total, 'employees', v_rows, 'searches', v_search,
    'balance_paise', v_balance, 'spent_14d_paise', v_14, 'daily_spend_paise', case when v_14 > 0 then round(v_14::numeric / 14)::bigint end,
    'runway_days', case when v_14 > 0 then floor(v_balance::numeric / (v_14::numeric / 14))::integer end,
    'spent_24h_paise', (select coalesce(sum(u.charged_paise), 0)::bigint from pricing.usage u where u.tenant_id = p_tenant_id and u.at >= now() - interval '24 hours'),
    'calls_30d', v_calls, 'calls_from', case when v_exempt then 'calls' else 'charges' end,
    'last_top_up', (select jsonb_build_object('at', l.created_at, 'amount_paise', l.amount_paise) from pricing.wallet_lots l where l.tenant_id = p_tenant_id and l.source = 'topup' order by l.created_at desc limit 1));
end;
$$;
revoke all on function public.billing_usage_by_employee(uuid, integer) from public, anon;
grant execute on function public.billing_usage_by_employee(uuid, integer) to authenticated;
comment on function public.billing_usage_by_employee(uuid, integer) is 'Spending, calls and minutes per AI employee, and the runway (Owner, Admin). calls_from: charges = charged calls; calls = a billing-exempt workspace, counted from its real calls.';
