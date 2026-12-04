-- Find customers (1 Dec 2026): the screen shows the plan's own price for a search after the free ones (docs/contracts/find-customers-labels.md). The allowance read now carries it, from the plan the business is on. Nothing is charged here.
create or replace function public.lead_finder_allowance(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  perform app.lf_gate(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]);
  return jsonb_build_object(
    'entitled', app.lf_limit(p_tenant_id) is null,
    'per_month', app.lf_limit(p_tenant_id),
    'used', app.lf_searches_this_month(p_tenant_id),
    'left', app.lf_free_search_left(p_tenant_id),
    'extra_search_paise', (pricing.plan_of(p_tenant_id)).extra_search_paise);
end;
$$;
