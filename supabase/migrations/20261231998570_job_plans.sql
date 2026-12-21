-- JOBS, the plan card (jobs contract 1.0 sections 3, 4 and 14, 1.1 part 1 sections 1, 2 and 8; docs/contracts/jobs-plan.md): "New team member".
--   * public.job_plans: what the owner was shown before Start: the kind, the business type's job template it began from, the language of the card and, for a Lead Finder plan, the area, how many results and the fit bar. It lasts
--     30 minutes from its last change. The owner's SENTENCE IS NOT STORED. A plan starts nothing: no other table is written here.
--   * public.job_plan_save / job_plan_get / job_plan_search_set / job_plan_mark_started: Owner and Admin. An expired plan answers {"expired": true}, never its content; a plan of another business is "not found".
--   * public.job_plan_audience: how many people of the workspace a job could reach today and why the others are left out: COUNTS only, with the same words of the database that the calling gate uses (app.call_back_proof, the STOP
--     list, the Lead Finder rule, phone consent, the weekly limit). It is a preview: every call and message is checked again when it is made.
-- Way back: drop the five functions, the erasure.registry rows of job_plans and the table (nothing else reads them).

create table public.job_plans (
  id            uuid primary key default gen_random_uuid(),
  tenant_id     uuid not null references public.tenants (id) on delete restrict,
  kind          text not null check (kind in ('speed_to_lead', 'answer_calls', 'followups', 'store_visits', 'offers', 'researcher')),
  template_id   text check (template_id is null or template_id ~ '^[a-z][a-z0-9_]{2,40}$'),
  language      text not null check (language in ('en', 'te', 'hi', 'kn')),
  search_area   text check (search_area is null or (char_length(search_area) between 1 and 60 and app.text_is_clean(search_area))),
  search_results smallint check (search_results in (5, 10, 20)),
  search_fit_bar smallint check (search_fit_bar in (60, 70, 80, 90)),
  created_by    uuid not null,
  created_at    timestamptz not null default app.outbox_now(),
  updated_at    timestamptz not null default app.outbox_now(),
  expires_at    timestamptz not null default app.outbox_now() + interval '30 minutes',
  started_at    timestamptz,
  unique (tenant_id, id),
  check ((kind = 'researcher') = (search_results is not null and search_fit_bar is not null)),
  check (kind = 'researcher' or search_area is null)
);
create index job_plans_tenant_expires on public.job_plans (tenant_id, expires_at);
comment on table public.job_plans is 'Jobs, the plan card: what the owner was shown before Start. It lasts 30 minutes and starts nothing. Written only by the job_plan_* functions. The owner''s sentence is never stored.';
comment on column public.job_plans.kind is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list, not client-writable';
comment on column public.job_plans.template_id is 'SAFE: the id of a job template of the business type (platform data). CLEAN-EXEMPT: the CHECK allows only a snake_case id';
comment on column public.job_plans.language is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column public.job_plans.search_area is 'PII: the area the owner wants to find new customers in, in the owner''s own words (up to 60 characters). Erased with the workspace.';
comment on column public.job_plans.search_results is 'SAFE: 5, 10 or 20';
comment on column public.job_plans.search_fit_bar is 'SAFE: 60, 70, 80 or 90';
comment on column public.job_plans.created_by is 'SAFE: a user id. CLEAN-EXEMPT: an id';

alter table public.job_plans enable row level security;
alter table public.job_plans force row level security;
revoke all on public.job_plans from public, anon, authenticated, service_role;
grant select on public.job_plans to authenticated;
create policy job_plans_select on public.job_plans for select to authenticated using (tenant_id = any (((select app.my_tenant_ids()))::uuid[]));
create trigger job_plans_forbid_tenant_id_change before update on public.job_plans for each row execute function app.forbid_tenant_id_change();
create trigger audit_job_plans after insert or update or delete on public.job_plans for each row execute function app.audit_row_change('job_plan', 'search_area');
insert into erasure.registry (table_name, column_name, scope, strategy, replacement) values
  ('job_plans', 'search_area', 'tenant', 'tombstone', 'erased:1'),
  ('job_plans', 'search_area', 'sweep',  'substring', 'erased:1');

create function app.job_plan_json(p public.job_plans) returns jsonb
language sql
stable
set search_path = ''
as $$
  select case when p.expires_at <= app.outbox_now() then jsonb_build_object('id', p.id, 'expired', true)
    else jsonb_build_object('id', p.id, 'expired', false, 'kind', p.kind, 'template_id', p.template_id, 'language', p.language, 'search_area', p.search_area, 'search_results', p.search_results,
                            'search_fit_bar', p.search_fit_bar, 'expires_at', p.expires_at, 'started_at', p.started_at) end
$$;
revoke all on function app.job_plan_json(public.job_plans) from public, anon, authenticated, service_role;

create function public.job_plan_save(p_tenant_id uuid, p_id uuid, p_kind text, p_template_id text, p_language text, p_area text default null, p_results integer default null, p_fit_bar integer default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid  uuid := auth.uid();
  v_area text := nullif(btrim(coalesce(p_area, '')), '');
  r      public.job_plans;
begin
  if v_uid is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.jobs_error('deny');
  end if;
  if p_id is null or p_kind is null or p_language is null then
    perform app.jobs_error('invalid');
  end if;
  -- the old cards of this business go when a new one is made (a day is kept, so an expired card can still say that it expired)
  delete from public.job_plans x where x.tenant_id = p_tenant_id and x.expires_at < app.outbox_now() - interval '1 day';
  begin
    insert into public.job_plans (id, tenant_id, kind, template_id, language, search_area, search_results, search_fit_bar, created_by)
    values (p_id, p_tenant_id, p_kind, p_template_id, p_language, v_area, p_results, p_fit_bar, v_uid) returning * into r;
  exception when check_violation or unique_violation or numeric_value_out_of_range then
    perform app.jobs_error('invalid');
  end;
  return app.job_plan_json(r);
end;
$$;
revoke all on function public.job_plan_save(uuid, uuid, text, text, text, text, integer, integer) from public, anon;
grant execute on function public.job_plan_save(uuid, uuid, text, text, text, text, integer, integer) to authenticated;

create function public.job_plan_get(p_tenant_id uuid, p_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  r public.job_plans;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.jobs_error('deny');
  end if;
  select * into r from public.job_plans x where x.tenant_id = p_tenant_id and x.id = p_id;
  if not found then
    perform app.jobs_error('reference');
  end if;
  return app.job_plan_json(r);
end;
$$;
revoke all on function public.job_plan_get(uuid, uuid) from public, anon;
grant execute on function public.job_plan_get(uuid, uuid) to authenticated;

-- the three choices of a Lead Finder card; only what is given changes, and the 30 minutes start again
create function public.job_plan_search_set(p_tenant_id uuid, p_id uuid, p_area text default null, p_results integer default null, p_fit_bar integer default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_area text := nullif(btrim(coalesce(p_area, '')), '');
  r      public.job_plans;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.jobs_error('deny');
  end if;
  select * into r from public.job_plans x where x.tenant_id = p_tenant_id and x.id = p_id for update;
  if not found then
    perform app.jobs_error('reference');
  end if;
  if r.expires_at <= app.outbox_now() then
    return app.job_plan_json(r);
  end if;
  if r.kind <> 'researcher' or (v_area is null and p_results is null and p_fit_bar is null) then
    perform app.jobs_error('invalid');
  end if;
  begin
    update public.job_plans set search_area = coalesce(v_area, search_area), search_results = coalesce(p_results, search_results), search_fit_bar = coalesce(p_fit_bar, search_fit_bar),
           updated_at = app.outbox_now(), expires_at = app.outbox_now() + interval '30 minutes'
     where tenant_id = p_tenant_id and id = p_id returning * into r;
  exception when check_violation or numeric_value_out_of_range then
    perform app.jobs_error('invalid');
  end;
  return app.job_plan_json(r);
end;
$$;
revoke all on function public.job_plan_search_set(uuid, uuid, text, integer, integer) from public, anon;
grant execute on function public.job_plan_search_set(uuid, uuid, text, integer, integer) to authenticated;

-- Start was pressed: a note on the card, for the trail. It switches nothing on.
create function public.job_plan_mark_started(p_tenant_id uuid, p_id uuid) returns jsonb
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
  update public.job_plans set started_at = coalesce(started_at, app.outbox_now()), updated_at = app.outbox_now() where tenant_id = p_tenant_id and id = p_id returning * into r;
  if not found then
    perform app.jobs_error('reference');
  end if;
  return app.job_plan_json(r);
end;
$$;
revoke all on function public.job_plan_mark_started(uuid, uuid) from public, anon;
grant execute on function public.job_plan_mark_started(uuid, uuid) to authenticated;

-- who a job could reach today, in counts. Each person is counted once, under the first reason that keeps them out; total = eligible + every count in `excluded`.
--   enquired_calls      the people with a written request of their own in the last 7 days (the calling gate's own proof)
--   consented_messages  the people who said yes to WhatsApp messages
--   said_yes_offer      the people who said yes to offers
create function public.job_plan_audience(p_tenant_id uuid, p_basis text) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_limit integer;
  v_out   jsonb;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.jobs_error('deny');
  end if;
  if p_basis is null or p_basis not in ('enquired_calls', 'consented_messages', 'said_yes_offer') then
    perform app.jobs_error('invalid');
  end if;
  select case when jsonb_typeof(s.settings -> 'max_calls_per_customer_per_week') = 'number' then greatest(1, (s.settings ->> 'max_calls_per_customer_per_week')::integer) end into v_limit
    from public.call_settings s where s.tenant_id = p_tenant_id and s.campaign_id is null;
  v_limit := coalesce(v_limit, 1);
  with recent as (   -- only these can have a request of the last 7 days: the proof itself is asked for each of them below
    select a.contact_id from public.lead_arrivals a where a.tenant_id = p_tenant_id and a.contact_id is not null and a.received_at > app.outbox_now() - interval '7 days'
    union select l.contact_id from public.leads l where l.tenant_id = p_tenant_id and l.contact_id is not null and l.created_at > app.outbox_now() - interval '7 days'
    union select e.contact_id from public.enquiries e where e.tenant_id = p_tenant_id and e.contact_id is not null and e.received_at > app.outbox_now() - interval '7 days'
  ), people as (
    select c.id, c.phone, c.phone_consent, c.suppressed_at from public.contacts c
     where c.tenant_id = p_tenant_id and c.archived_at is null and c.erased_at is null
       and case p_basis when 'enquired_calls' then c.id in (select r.contact_id from recent r) and app.call_back_proof(p_tenant_id, c.id, 7) is not null
                        when 'consented_messages' then c.whatsapp_consent = 'granted'
                        else c.marketing_consent = 'granted' end
  ), sorted as (
    select case
      when p.suppressed_at is not null then 'stopped'
      when app.phone_tail(p.phone) = '' then 'no_phone'
      when app.prospect_number_blocked(p_tenant_id, p.phone) then 'prospect'
      when p_basis = 'enquired_calls' and p.phone_consent <> 'granted' then 'no_consent'
      when p_basis = 'enquired_calls' and (select count(*) from public.phone_calls k where k.tenant_id = p_tenant_id and k.contact_id = p.id and k.direction = 'outbound' and k.state <> 'refused' and not k.simulated
                                              and k.created_at > app.outbox_now() - interval '7 days') >= v_limit then 'already_contacted_recently'
      end as reason
      from people p
  ), counted as (select s.reason, count(*)::integer as n from sorted s group by s.reason)
  select jsonb_build_object('total', coalesce(sum(n), 0), 'eligible', coalesce(sum(n) filter (where reason is null), 0),
                            'excluded', coalesce(jsonb_agg(jsonb_build_object('code', reason, 'count', n) order by n desc, reason) filter (where reason is not null), '[]'::jsonb)) into v_out from counted;
  return v_out;
end;
$$;
revoke all on function public.job_plan_audience(uuid, text) from public, anon;
grant execute on function public.job_plan_audience(uuid, text) to authenticated;
