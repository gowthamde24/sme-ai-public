-- 14 Dec 2026 (owner concern): a PAYING workspace that uses the assistant a lot must not hit the pause while money is in the wallet. Definition: a PAYER = a workspace with a wallet lot from a top-up that still has a positive balance.
--   * the INCLUDED allowance numbers do not change (pay-per-use: Rs 15 a day, Rs 300 a month, the light model at 100 percent: migration 998100);
--   * the HARD PAUSE of a payer is 10 times the allowance (Rs 150 a day, Rs 3,000 a month) instead of 3 times (Rs 45, Rs 900): a runaway guard, not a normal limit (the daily ceiling of Rs 500 per workspace still applies);
--   * staff see, before the customer notices, every workspace that has used 80 percent of its pause level today (public.admin_ai_watch) and raise one workspace's daily limit with one action (public.admin_ai_cap_raise: the per-workspace
--     daily cap that the Owner can also set; the audit trail records who and why). Raising never touches a balance.
--   * the API tells a payer's refusal with the calm sentence (extra.payer = true).
-- Additive: two helpers, two exact-text patches that stop by themselves if the text is not found, two staff functions, one audit-action word. Way back: select the 3 back: drop function app.ai_pause_multiple(uuid) and restore the two functions from migration 20261105090000 (the helper names stay).

create function app.ai_payer(p_tenant uuid) returns boolean
language sql stable security definer set search_path = '' as
$$ select exists (select 1 from pricing.wallet_lots w where w.tenant_id = p_tenant and w.source = 'topup' and w.remaining_paise > 0) $$;
revoke all on function app.ai_payer(uuid) from public, anon, authenticated, service_role;

create function app.ai_pause_multiple(p_tenant uuid) returns integer
language sql stable security definer set search_path = '' as
$$ select case when app.ai_payer(p_tenant) then 10 else app.ai_pause_multiple() end $$;
revoke all on function app.ai_pause_multiple(uuid) from public, anon, authenticated, service_role;

do $patch$
declare
  v_sig text;
  v_def text;
  v_old constant text := 'app.ai_pause_multiple()';
  v_new constant text := 'app.ai_pause_multiple(p_tenant)';
begin
  foreach v_sig in array array['app.agent_base_daily_cap(uuid)', 'app.ai_month_hard_cap(uuid)'] loop
    v_def := pg_get_functiondef(v_sig::regprocedure);
    if position('ai_pause_multiple(p_tenant)' in v_def) = 0 then
      if (length(v_def) - length(replace(v_def, v_old, ''))) <> length(v_old) then
        raise exception 'payer pause: % is not the function this migration expects', v_sig;
      end if;
      execute replace(v_def, v_old, v_new);
    end if;
  end loop;
end $patch$;

-- the API words a payer's refusal differently: any member may ask whether the workspace is a payer (a yes or no, nothing else)
create function public.ai_payer_flag(p_tenant_id uuid) returns boolean
language plpgsql stable security definer set search_path = '' as
$$
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_tenant_member(p_tenant_id) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return app.ai_payer(p_tenant_id);
end $$;
revoke all on function public.ai_payer_flag(uuid) from public, anon;
grant execute on function public.ai_payer_flag(uuid) to authenticated;

-- the audit trail knows the action
do $do$
declare v_def text; v_name text;
begin
  select c.conname, pg_get_constraintdef(c.oid) into strict v_name, v_def from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%analysis%';
  if position('ai_cap_raise' in v_def) > 0 then
    return;
  end if;
  execute format('alter table admin.audit drop constraint %I', v_name);
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''analysis''::text', '''analysis''::text, ''ai_cap_raise''::text');
end $do$;

-- staff: who is close to the pause today (80 percent or more of today's pause level, or of the month's), worst first; counts and money only, no names beyond the workspace name
create function public.admin_ai_watch() returns jsonb
language plpgsql stable security definer set search_path = '' as
$$
declare v_out jsonb;
begin
  perform admin.staff_check(array['owner', 'support']);
  select coalesce(jsonb_agg(to_jsonb(x) order by x.day_percent desc), '[]'::jsonb) into v_out from (
    select t.id as tenant_id, t.name, app.ai_payer(t.id) as payer,
           round(s.spend / 10000.0)::bigint as day_spend_paise,
           round(app.agent_base_daily_cap(t.id) / 10000.0)::bigint as day_pause_paise,
           round(100.0 * s.spend / nullif(app.agent_base_daily_cap(t.id), 0))::integer as day_percent,
           (app.agent_day_spend(t.id, app.agent_utc_today()) >= app.agent_base_daily_cap(t.id)) as paused,
           exists (select 1 from public.tenant_agent_settings g where g.tenant_id = t.id and g.daily_cost_cap_micros is not null) as has_override
      from (select r.tenant_id, sum(coalesce(r.settled_micros, r.reserved_micros)) as spend from public.agent_cost_reservations r where r.cost_day = app.agent_utc_today() group by r.tenant_id) s
      join public.tenants t on t.id = s.tenant_id and t.archived_at is null
     where s.spend * 10 >= app.agent_base_daily_cap(t.id) * 8
     order by 6 desc limit 50) x;
  return v_out;
end $$;
revoke all on function public.admin_ai_watch() from public, anon;
grant execute on function public.admin_ai_watch() to authenticated;

-- staff: raise one workspace's daily limit (paise a day, up to the Rs 500 ceiling); a reason is recorded; null puts the plan's own limit back
create function public.admin_ai_cap_raise(p_tenant_id uuid, p_cap_paise integer, p_reason_code text, p_reason_text text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_text text; v_micros bigint;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_tenant_id is null or (p_cap_paise is not null and p_cap_paise not between 0 and 50000) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  if not exists (select 1 from public.tenants t where t.id = p_tenant_id and t.archived_at is null) then
    raise exception 'not found' using errcode = '23503';
  end if;
  v_micros := case when p_cap_paise is null then null else p_cap_paise::bigint * 10000 end;
  insert into public.tenant_agent_settings as s (tenant_id, daily_cost_cap_micros, updated_by, updated_at)
  values (p_tenant_id, v_micros, v_staff.user_id, now())
  on conflict (tenant_id) do update set daily_cost_cap_micros = excluded.daily_cost_cap_micros, updated_by = v_staff.user_id, updated_at = now();
  perform admin.log(v_staff.user_id, 'ai_cap_raise', p_tenant_id, null, p_reason_code, v_text, 'business', p_tenant_id::text, false);
  return jsonb_build_object('tenant_id', p_tenant_id, 'day_pause_paise', round(app.agent_daily_cap(p_tenant_id) / 10000.0)::bigint);
end $$;
revoke all on function public.admin_ai_cap_raise(uuid, integer, text, text) from public, anon;
grant execute on function public.admin_ai_cap_raise(uuid, integer, text, text) to authenticated;
