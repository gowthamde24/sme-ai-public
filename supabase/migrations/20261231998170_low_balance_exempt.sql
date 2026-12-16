-- 16 Dec 2026: a billing-exempt workspace (Customer Zero, the demos, a business paid for by other means) is never "low on credits". The "Needs you" card, the low-balance notification and the balance
-- flag all read pricing.is_low; with a wallet that is never topped up they showed a warning that has no meaning for it. Same body as migration 20261231992210, plus the one early exit. Additive;
-- way back: create or replace the function again without the exempt check.
create or replace function pricing.is_low(p_tenant uuid) returns boolean language plpgsql stable set search_path = '' as
$$
declare
  v_plan pricing.plans;
  v_sub  pricing.subscriptions;
  v_used integer;
begin
  if exists (select 1 from public.tenants t where t.id = p_tenant and t.billing_exempt) then
    return false;
  end if;
  v_plan := pricing.plan_of(p_tenant);
  if v_plan.rate_paise_per_minute <= 0 then
    return false;
  end if;
  select * into v_sub from pricing.subscriptions s where s.tenant_id = p_tenant and s.status <> 'cancelled';
  select coalesce(sum(u.included_half), 0) into v_used from pricing.usage u where u.tenant_id = p_tenant and u.kind = 'call' and u.at >= coalesce(v_sub.period_start, date_trunc('month', now()));
  if v_plan.included_minutes * 2 - v_used > 0 then
    return false;
  end if;
  return pricing.balance_of(p_tenant) < (select s.low_balance_minutes from pricing.settings s)::bigint * v_plan.rate_paise_per_minute;
end $$;
revoke all on function pricing.is_low(uuid) from public, anon, authenticated, service_role;
