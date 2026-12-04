-- Talking time this month (5 Dec 2026, the Usage overview). The shared talking-time ledger already keeps one row per day for 40 days
-- (workspace.browser_voice_days); this reads the month so far (India's calendar month) for any member, like browser_voice_usage_get.
-- READ ONLY: no table, no column and no existing function is changed.
create function public.browser_voice_usage_month(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_start date := date_trunc('month', app.browser_voice_today())::date;
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_tenant_member(p_tenant_id) then
    perform app.workspace_error('deny');
  end if;
  return (select jsonb_build_object('month_start', v_start, 'seconds', coalesce(sum(d.seconds), 0)::integer, 'days_counted', count(*)::integer)
            from workspace.browser_voice_days d
           where d.workspace_id = p_tenant_id and d.day >= v_start and d.day <= app.browser_voice_today());
end;
$$;
revoke all on function public.browser_voice_usage_month(uuid) from public, anon;
grant execute on function public.browser_voice_usage_month(uuid) to authenticated;
