-- 21 Dec 2026 (the owner on production: "between 10 am and 6 pm" was dropped, and "waiting for your OK" led to an empty page): a plan card keeps the TIMES of the owner's sentence, so the calling rule can be filled in from it.
--   * public.job_plans.said: only numbers in a closed set of keys: within_minutes (how soon to call), from_minute and to_minute (the hours asked for). The sentence itself is still never stored.
--   * public.job_plan_said_set: Owner and Admin, on a card that has not expired. app.job_plan_json shows it only when there is one: every other card reads as before.
-- Additive. Way back: drop the function, put back job_plan_json of 20261231998570, drop the column.
alter table public.job_plans add column said jsonb check (said is null or (jsonb_typeof(said) = 'object' and said - array['within_minutes', 'from_minute', 'to_minute'] = '{}'::jsonb and octet_length(said::text) <= 200));
comment on column public.job_plans.said is 'SAFE: the times of the owner''s sentence as minutes (how soon, from, to). CLEAN-EXEMPT: a closed set of number keys, written only by job_plan_said_set';

create or replace function app.job_plan_json(p public.job_plans) returns jsonb
language sql
stable
set search_path = ''
as $$
  select case when p.expires_at <= app.outbox_now() then jsonb_build_object('id', p.id, 'expired', true)
    else jsonb_build_object('id', p.id, 'expired', false, 'kind', p.kind, 'template_id', p.template_id, 'language', p.language, 'search_area', p.search_area, 'search_results', p.search_results,
                            'search_fit_bar', p.search_fit_bar, 'expires_at', p.expires_at, 'started_at', p.started_at)
         || case when p.said is null then '{}'::jsonb else jsonb_build_object('said', p.said) end end
$$;

create function public.job_plan_said_set(p_tenant_id uuid, p_id uuid, p_within integer default null, p_from integer default null, p_to integer default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  r public.job_plans;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.jobs_error('deny');
  end if;
  if (p_within is not null and p_within not between 0 and 120) or (p_from is null) <> (p_to is null) or (p_from is not null and (p_from not between 0 and 1439 or p_to not between 1 and 1440 or p_from >= p_to)) then
    perform app.jobs_error('invalid');
  end if;
  update public.job_plans x set said = nullif(jsonb_strip_nulls(jsonb_build_object('within_minutes', p_within, 'from_minute', p_from, 'to_minute', p_to)), '{}'::jsonb)
   where x.tenant_id = p_tenant_id and x.id = p_id and x.expires_at > app.outbox_now() returning * into r;
  if not found then
    perform app.jobs_error('reference');
  end if;
  return app.job_plan_json(r);
end;
$$;
revoke all on function public.job_plan_said_set(uuid, uuid, integer, integer, integer) from public, anon;
grant execute on function public.job_plan_said_set(uuid, uuid, integer, integer, integer) to authenticated;
