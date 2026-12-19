-- Staff console P2-C "Platform defaults" (19 Dec 2026; reports/staff-console-p1p2-spec-19dec.md, P2): which plan a NEW workspace starts on, as a settings row the staff owner switches from the console.
-- Until now it was the column default of public.tenants.plan, changed by DDL in the operator's terminal (app.operator_set_new_tenant_plan, 20261231982600), with no staff identity and no log row.
--   * signup.settings.new_tenant_plan (one new column of the existing sign-up settings row, a foreign key to billing.plans). Its first value is READ from the column default as it stands in THIS
--     database when the migration runs (free_trial, or early_access where the operator switched it), so nothing changes on release. The migration stops if the default is not a plain plan id.
--   * public.tenants.plan now defaults to app.signup_default_plan(), which reads that row. Every path that makes a workspace (create_tenant, complete_setup, sign-up) keeps omitting the plan and
--     so follows the row. app.operator_set_new_tenant_plan keeps its name, its operator-only check and its unknown-plan refusal, and now writes the row instead of altering the column.
--   * public.admin_signup_default_plan_set(plan, reason_code, reason_text, confirm): the staff OWNER only, the typed word PLAN, a reason and a fresh authenticator code. The plan must be an EXISTING
--     OFFERED plan (app.signup_plan_offered: a plan of the newest plans catalogue, the one public.billing_plans shows, or a plan with an operator allowance row, billing.plan_overrides). It switches
--     between existing plans only: no price, allowance or balance is created or changed. One staff-log row 'signup_plan_set', not shown to any shop (platform).
--   * public.admin_signup_default_plan_get(): owner, support or finance: {plan, offered: [plan ids]}. No log row (a settings page, like the platform settings read).
--   * public.admin_platform_settings: its `signup` object gains the key new_tenant_plan (an exact-text patch; the rest of the read is unchanged).
-- Which sample calls the public site shows is NOT here: they are a manifest file next to the web (apps/web/lib/site/landing-samples.ts, sample-audio/manifest.json, git-ignored), not database rows.
-- Way back: alter table public.tenants alter column plan set default '<signup.settings.new_tenant_plan>'; then drop the three new functions and app.signup_default_plan / app.signup_plan_offered,
-- put back app.operator_set_new_tenant_plan and admin_platform_settings of 20261231982600 / 20261231998390, and drop the column. Rows already written stay.

-- the staff log knows the new action
do $do$
declare v_def text; v_name text;
begin
  select c.conname, pg_get_constraintdef(c.oid) into strict v_name, v_def from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%analysis%';
  if position('signup_plan_set' in v_def) > 0 then
    return;
  end if;
  execute format('alter table admin.audit drop constraint %I', v_name);
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''analysis''::text', '''analysis''::text, ''signup_plan_set''::text');
end $do$;

-- the settings row: the plan a new workspace starts on, first set to what the column default says today
alter table signup.settings add column new_tenant_plan text references billing.plans (id);
comment on column signup.settings.new_tenant_plan is 'SAFE: the plan id a new workspace starts on (public.tenants.plan defaults to it through app.signup_default_plan). CLEAN-EXEMPT: a foreign key to billing.plans, whose ids have a strict pattern CHECK';
do $do$
declare
  v_def  text;
  v_plan text;
begin
  select pg_get_expr(d.adbin, d.adrelid) into v_def
    from pg_attrdef d join pg_attribute a on a.attrelid = d.adrelid and a.attnum = d.adnum
   where d.adrelid = 'public.tenants'::regclass and a.attname = 'plan';
  v_plan := substring(v_def from '^''([a-z][a-z0-9_]{1,30})''::text$');
  if v_plan is null then
    raise exception 'public.tenants.plan defaults to %, not a plain plan id: look before moving it to signup.settings', coalesce(v_def, 'nothing');
  end if;
  update signup.settings set new_tenant_plan = v_plan;
  if not found then
    raise exception 'the sign-up settings row is missing';
  end if;
end $do$;
alter table signup.settings alter column new_tenant_plan set not null;

create function app.signup_default_plan() returns text
language sql stable security definer set search_path = '' as
$$ select s.new_tenant_plan from signup.settings s limit 1 $$;
revoke all on function app.signup_default_plan() from public, anon, authenticated, service_role;
comment on function app.signup_default_plan() is 'The plan a new workspace starts on: signup.settings.new_tenant_plan (the default of public.tenants.plan).';

alter table public.tenants alter column plan set default app.signup_default_plan();

-- an EXISTING OFFERED plan: one of the newest plans catalogue (what public.billing_plans shows), or one with an operator allowance row (free early access)
create function app.signup_plan_offered(p_plan text) returns boolean
language sql stable security definer set search_path = '' as
$$
  select exists (select 1 from billing.plan_versions v where v.plan_id = p_plan and v.catalogue_version = (select max(c.version) from billing.catalogue_versions c))
      or exists (select 1 from billing.plan_overrides o where o.plan_id = p_plan)
$$;
revoke all on function app.signup_plan_offered(text) from public, anon, authenticated, service_role;

-- the operator's terminal tool keeps working, and now writes the same row (no more DDL)
create or replace function app.operator_set_new_tenant_plan(p_plan text) returns void
language plpgsql
set search_path = ''
as $$
begin
  if auth.uid() is not null then
    raise exception 'operator only' using errcode = '42501';
  end if;
  if not exists (select 1 from billing.plans p where p.id = p_plan) then
    raise exception 'unknown plan' using errcode = '23503';
  end if;
  update signup.settings set new_tenant_plan = p_plan, updated_at = now();
end;
$$;
revoke all on function app.operator_set_new_tenant_plan(text) from public, anon, authenticated, service_role;

-- the staff owner switches it: PLAN, a reason, the step-up; an existing offered plan only; one staff-log row (platform, not shown to a shop)
create function public.admin_signup_default_plan_set(p_plan text, p_reason_code text, p_reason_text text, p_confirm text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_text text; v_from text;
begin
  v_staff := admin.staff_check(array['owner']);
  if p_plan is null or p_plan !~ '^[a-z][a-z0-9_]{1,30}$' then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  perform admin.act_confirm(p_confirm, 'PLAN');
  perform admin.second_confirm();
  if not app.signup_plan_offered(p_plan) then
    raise exception 'unknown plan' using errcode = '23503';
  end if;
  select s.new_tenant_plan into v_from from signup.settings s limit 1 for update;
  update signup.settings set new_tenant_plan = p_plan, updated_at = now();
  if not found then
    raise exception 'the sign-up settings row is missing' using errcode = '23503';   -- never report success for a change that changed nothing
  end if;
  perform admin.log(v_staff.user_id, 'signup_plan_set', null, null, p_reason_code,
                    left('New workspaces start on ' || p_plan || ' (was ' || coalesce(v_from, '-') || '): ' || v_text, 300), 'business', 'signup_plan', false);
  return jsonb_build_object('plan', p_plan, 'from', v_from);
end $$;
comment on function public.admin_signup_default_plan_set(text, text, text, text) is
  'The staff owner chooses which EXISTING offered plan a new workspace starts on (word PLAN, a reason, the step-up, one staff-log row). It never creates or changes a price, an allowance or a balance; which plan new sign-ups get can still be a pricing decision: the owner''s.';

create function public.admin_signup_default_plan_get() returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff;
begin
  v_staff := admin.staff_check(array['owner', 'support', 'finance']);
  return jsonb_build_object(
    'plan', app.signup_default_plan(),
    'offered', coalesce((select jsonb_agg(p.id order by p.id) from billing.plans p where app.signup_plan_offered(p.id)), '[]'::jsonb));
end $$;

revoke all on function public.admin_signup_default_plan_set(text, text, text, text), public.admin_signup_default_plan_get() from public, anon;
grant execute on function public.admin_signup_default_plan_set(text, text, text, text), public.admin_signup_default_plan_get() to authenticated;

-- the platform settings read shows it next to the other sign-up settings
do $patch$
declare
  v_def text := pg_get_functiondef('public.admin_platform_settings()'::regprocedure);
  v_old text := $q$'aup_version', s.aup_version)$q$;
  v_new text := $q$'aup_version', s.aup_version, 'new_tenant_plan', s.new_tenant_plan)$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'admin_platform_settings has changed: the new_tenant_plan key no longer fits';
  end if;
  execute replace(v_def, v_old, v_new);
end $patch$;
