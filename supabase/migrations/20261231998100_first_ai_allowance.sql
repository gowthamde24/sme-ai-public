-- 14 Dec 2026 (owner, "all recommended"): a smaller AI allowance for a workspace that signed up AFTER launch and has not made its first top-up yet: Rs 5 a day and Rs 50 a month (plan row `first_start`);
-- after its first top-up it gets the pay-per-use allowance (Rs 15 a day, Rs 300 a month: plan row `calls_payg`). Workspaces that existed before the launch button was pressed (the pilots, the owner's own, the demos)
-- keep the allowance of their plan: nothing changes for them. Before launch nothing changes for anyone.
--   * who counts: tenants.plan = 'free_trial' (what a new workspace starts on) AND created after signup.launch_state.opened_at AND no wallet lot with source 'topup' AND not billing_exempt.
--   * how: the two allowance functions (app.ai_day_allowance, app.ai_monthly_allowance) join the plan table on the tenant's plan; they now join on app.ai_allowance_plan(tenant, plan), which answers the row to use.
--     Light model at 100 percent and the pause at 300 percent (app.ai_is_light / app.ai_is_paused) follow, because they read these two functions: Rs 15 a day at most before a pause for a new workspace.
-- Additive: one plan row, one pure helper, two exact-text patches that stop by themselves if the text is not found. Way back: update plan_ai_allowances set daily_paise = 200000, monthly_paise = 1000000 where plan = 'first_start'; (the same as free_trial).

insert into billing.plans (id) values ('first_start') on conflict do nothing;
insert into public.plan_ai_allowances (plan, daily_paise, monthly_paise) values ('first_start', 500, 5000) on conflict (plan) do update set daily_paise = excluded.daily_paise, monthly_paise = excluded.monthly_paise;

create function app.ai_allowance_plan(p_tenant uuid, p_plan text) returns text
language sql stable security definer set search_path = '' as
$$
  select case
    when p_plan = 'free_trial'
     and exists (select 1 from public.tenants t, signup.launch_state l where t.id = p_tenant and l.opened_at is not null and t.created_at >= l.opened_at and not coalesce(t.billing_exempt, false) and not coalesce(t.demo, false))
    then case when exists (select 1 from pricing.wallet_lots w where w.tenant_id = p_tenant and w.source = 'topup') then 'calls_payg' else 'first_start' end
    else p_plan
  end
$$;
revoke all on function app.ai_allowance_plan(uuid, text) from public, anon, authenticated, service_role;

do $patch$
declare
  v_sig text;
  v_def text;
  v_old constant text := 'on a.plan = t.plan';
  v_new constant text := 'on a.plan = app.ai_allowance_plan(t.id, t.plan)';
begin
  foreach v_sig in array array['app.ai_day_allowance(uuid)', 'app.ai_monthly_allowance(uuid)'] loop
    v_def := pg_get_functiondef(v_sig::regprocedure);
    if position('ai_allowance_plan' in v_def) = 0 then
      if (length(v_def) - length(replace(v_def, v_old, ''))) <> length(v_old) then
        raise exception 'first allowance: % is not the function this migration expects', v_sig;
      end if;
      execute replace(v_def, v_old, v_new);
    end if;
  end loop;
end $patch$;
