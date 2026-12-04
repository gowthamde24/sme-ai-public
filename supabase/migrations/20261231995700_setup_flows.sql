-- The one easy setup flow, Tell -> Review -> Approve (2 Dec 2026; docs/contracts/setup-flow.md). One table, written only through functions (Owner, Admin; approving and cancelling: Owner):
--   public.setup_flows: the owner's one sentence, the assistant's draft of the QUESTIONS, the photos (catalogue photos of active items, at most four), the people the owner took OFF, and the state.
-- The PEOPLE of a flow are the people on the call list of its employee (public.employee_call_people): each has an agreement and a number that may be called; this table holds only the ids of those taken off.
-- A flow never calls or sends anything: `running` and `done` are not reachable from here (the dialer for chosen people is not wired; the API answers 409 outbound_off).
-- The sentence and the questions are the owner's own words and the model's draft: no customer data. Removed with the workspace; the owner can cancel a flow, and the worker removes finished or cancelled flows after 180 days.
create table public.setup_flows (
  id                 uuid primary key,
  tenant_id          uuid not null references public.tenants (id) on delete restrict,
  employee_id        uuid not null,
  created_by         uuid not null,
  sentence           text not null check (char_length(btrim(sentence)) between 5 and 400 and app.text_is_clean(sentence)),
  channel            text not null default 'call' check (channel in ('call', 'whatsapp', 'either')),
  state              text not null default 'drafted' check (state in ('drafted', 'reviewing', 'approved', 'running', 'done', 'cancelled', 'failed')),
  questions          text[] not null default '{}' check (cardinality(questions) <= 8 and app.text_is_clean(questions)),
  photo_ids          uuid[] not null default '{}' check (cardinality(photo_ids) <= 4),
  removed_person_ids uuid[] not null default '{}' check (cardinality(removed_person_ids) <= 50),
  needs              text check (needs is null or needs = 'more_detail'),
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now(),
  approved_at        timestamptz,
  started_at         timestamptz,
  finished_at        timestamptz,
  foreign key (tenant_id, employee_id) references public.ai_employees (tenant_id, id)
);
create index setup_flows_list_idx on public.setup_flows (tenant_id, created_at desc, id);
create index setup_flows_employee_idx on public.setup_flows (tenant_id, employee_id);
comment on table public.setup_flows is '2 Dec 2026: the owner''s one-sentence setup (Tell, Review, Approve). Holds the owner''s words and the assistant''s draft questions, never a customer''s data. Written only by the functions.';
comment on column public.setup_flows.sentence is 'SAFE: the owner''s own instruction in their words; app.text_is_clean checked; the API refuses prices, threats, debt collection, medical or money advice, and asks for OTP, ID or bank details.';
comment on column public.setup_flows.questions is 'SAFE: the assistant''s draft of what to say or ask, edited by the owner; app.text_is_clean checked and refused by the same word list as a goal.';
comment on column public.setup_flows.channel is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column public.setup_flows.state is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column public.setup_flows.needs is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
alter table public.setup_flows enable row level security;
alter table public.setup_flows force row level security;
revoke all on public.setup_flows from public, anon, authenticated, service_role;
grant select on public.setup_flows to authenticated;
create policy setup_flows_select on public.setup_flows for select to authenticated
  using (tenant_id = any (((select app.my_tenant_ids_with_role(array['owner', 'admin']::public.app_role[])))::uuid[]));
create trigger setup_flows_forbid_tenant_id_change before update on public.setup_flows for each row execute function app.forbid_tenant_id_change();
create trigger audit_setup_flows after insert or update or delete on public.setup_flows for each row execute function app.audit_row_change('setup_flow', '');

create function app.setup_flow_json(f public.setup_flows) returns jsonb
language sql
stable
set search_path = ''
as $$
  select jsonb_build_object('id', f.id, 'employee_id', f.employee_id, 'state', f.state, 'sentence', f.sentence, 'channel', f.channel, 'questions', to_jsonb(f.questions), 'photo_ids', to_jsonb(f.photo_ids),
                            'removed_person_ids', to_jsonb(f.removed_person_ids), 'needs', f.needs, 'created_at', f.created_at, 'approved_at', f.approved_at, 'started_at', f.started_at, 'finished_at', f.finished_at);
$$;
revoke all on function app.setup_flow_json(public.setup_flows) from public, anon, authenticated;

create function public.setup_flow_create(p_tenant_id uuid, p_id uuid, p_employee_id uuid, p_sentence text, p_channel text, p_questions text[], p_needs text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  f public.setup_flows;
begin
  if auth.uid() is null or p_tenant_id is null or p_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if not exists (select 1 from public.ai_employees e where e.tenant_id = p_tenant_id and e.id = p_employee_id) then
    raise exception 'unknown employee' using errcode = '23503';
  end if;
  if app.goal_refused(p_sentence) or exists (select 1 from unnest(coalesce(p_questions, '{}'::text[])) q where app.goal_refused(q)) then
    raise exception 'invalid input' using errcode = '22023';   -- the API's word list, held here too: a person can call this function directly
  end if;
  begin
    insert into public.setup_flows (id, tenant_id, employee_id, created_by, sentence, channel, questions, needs)
    values (p_id, p_tenant_id, p_employee_id, auth.uid(), btrim(p_sentence), coalesce(p_channel, 'call'), coalesce(p_questions, '{}'), p_needs)
    on conflict (id) do nothing
    returning * into f;
  exception when check_violation or not_null_violation then
    raise exception 'invalid input' using errcode = '22023';
  end;
  if f.id is null then
    select * into f from public.setup_flows x where x.id = p_id and x.tenant_id = p_tenant_id;   -- the same id again: the same flow (a repeated request)
    if not found then
      raise exception 'unknown flow' using errcode = '23503';
    end if;
  end if;
  return app.setup_flow_json(f);
end;
$$;
revoke all on function public.setup_flow_create(uuid, uuid, uuid, text, text, text[], text) from public, anon;
grant execute on function public.setup_flow_create(uuid, uuid, uuid, text, text, text[], text) to authenticated;

create function public.setup_flow_get(p_tenant_id uuid, p_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  f public.setup_flows;
begin
  if auth.uid() is null or p_tenant_id is null or p_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  select * into f from public.setup_flows x where x.tenant_id = p_tenant_id and x.id = p_id;
  if not found then
    raise exception 'unknown flow' using errcode = '23503';
  end if;
  return app.setup_flow_json(f);
end;
$$;
revoke all on function public.setup_flow_get(uuid, uuid) from public, anon;
grant execute on function public.setup_flow_get(uuid, uuid) to authenticated;

create function public.setup_flow_list(p_tenant_id uuid, p_limit integer default 25, p_before timestamptz default null, p_before_id uuid default null) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_limit integer := least(greatest(coalesce(p_limit, 25), 1), 100);
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return coalesce((select jsonb_agg(app.setup_flow_json(x) order by x.created_at desc, x.id desc)
                     from (select f.* from public.setup_flows f
                            where f.tenant_id = p_tenant_id and (p_before is null or (f.created_at, f.id) < (p_before, coalesce(p_before_id, 'ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid)))
                            order by f.created_at desc, f.id desc limit v_limit) x), '[]'::jsonb);
end;
$$;
revoke all on function public.setup_flow_list(uuid, integer, timestamptz, uuid) from public, anon;
grant execute on function public.setup_flow_list(uuid, integer, timestamptz, uuid) to authenticated;

-- the review: questions, photos, people taken off (a null argument leaves that part as it was); only while the flow is drafted or being reviewed
create function public.setup_flow_plan_set(p_tenant_id uuid, p_id uuid, p_questions text[], p_photo_ids uuid[], p_remove_person_ids uuid[]) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  f public.setup_flows;
begin
  if auth.uid() is null or p_tenant_id is null or p_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  select * into f from public.setup_flows x where x.tenant_id = p_tenant_id and x.id = p_id for update;
  if not found then
    raise exception 'unknown flow' using errcode = '23503';
  end if;
  if f.state not in ('drafted', 'reviewing') then
    raise exception 'not editable' using errcode = '55000';
  end if;
  if p_questions is not null and exists (select 1 from unnest(p_questions) q where app.goal_refused(q)) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  if p_photo_ids is not null and (cardinality(p_photo_ids) > 4 or cardinality(p_photo_ids) <> (select count(distinct x) from unnest(p_photo_ids) x)
     or (select count(*) from public.catalogue_photos p join public.catalogue_items i on i.tenant_id = p.tenant_id and i.id = p.item_id
          where p.tenant_id = p_tenant_id and p.id = any (p_photo_ids) and p.removed_at is null and i.active) <> cardinality(p_photo_ids)) then
    raise exception 'invalid photos' using errcode = '22023';
  end if;
  begin
    update public.setup_flows set
      questions = coalesce(p_questions, questions),
      photo_ids = coalesce(p_photo_ids, photo_ids),
      removed_person_ids = coalesce((select array_agg(distinct x) from unnest(removed_person_ids || coalesce(p_remove_person_ids, '{}')) x), '{}'),
      state = 'reviewing', needs = case when p_questions is not null and cardinality(p_questions) > 0 then null else needs end, updated_at = now()
     where tenant_id = p_tenant_id and id = p_id returning * into f;
  exception when check_violation then
    raise exception 'invalid input' using errcode = '22023';
  end;
  return app.setup_flow_json(f);
end;
$$;
revoke all on function public.setup_flow_plan_set(uuid, uuid, text[], uuid[], uuid[]) from public, anon;
grant execute on function public.setup_flow_plan_set(uuid, uuid, text[], uuid[], uuid[]) to authenticated;

-- put the removed people back (the owner changed their mind): only those named
create function public.setup_flow_people_restore(p_tenant_id uuid, p_id uuid, p_person_ids uuid[]) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  f public.setup_flows;
begin
  if auth.uid() is null or p_tenant_id is null or p_id is null or p_person_ids is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  update public.setup_flows set removed_person_ids = coalesce((select array_agg(x) from unnest(removed_person_ids) x where x <> all (p_person_ids)), '{}'), state = case when state = 'drafted' then 'reviewing' else state end, updated_at = now()
   where tenant_id = p_tenant_id and id = p_id and state in ('drafted', 'reviewing') returning * into f;
  if not found then
    raise exception 'unknown or not editable' using errcode = '55000';
  end if;
  return app.setup_flow_json(f);
end;
$$;
revoke all on function public.setup_flow_people_restore(uuid, uuid, uuid[]) from public, anon;
grant execute on function public.setup_flow_people_restore(uuid, uuid, uuid[]) to authenticated;

create function public.setup_flow_approve(p_tenant_id uuid, p_id uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  f public.setup_flows;
begin
  if auth.uid() is null or p_tenant_id is null or p_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  select * into f from public.setup_flows x where x.tenant_id = p_tenant_id and x.id = p_id for update;
  if not found then
    raise exception 'unknown flow' using errcode = '23503';
  end if;
  if f.state = 'approved' then
    return app.setup_flow_json(f);   -- approving twice is the same approval
  end if;
  if f.state not in ('drafted', 'reviewing') or cardinality(f.questions) < 1 then
    raise exception 'not approvable' using errcode = '55000';
  end if;
  update public.setup_flows set state = 'approved', approved_at = now(), updated_at = now() where tenant_id = p_tenant_id and id = p_id returning * into f;
  return app.setup_flow_json(f);
end;
$$;
revoke all on function public.setup_flow_approve(uuid, uuid) from public, anon;
grant execute on function public.setup_flow_approve(uuid, uuid) to authenticated;

create function public.setup_flow_cancel(p_tenant_id uuid, p_id uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  f public.setup_flows;
begin
  if auth.uid() is null or p_tenant_id is null or p_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  update public.setup_flows set state = 'cancelled', finished_at = coalesce(finished_at, now()), updated_at = now()
   where tenant_id = p_tenant_id and id = p_id and state in ('drafted', 'reviewing', 'approved') returning * into f;
  if not found then
    if exists (select 1 from public.setup_flows x where x.tenant_id = p_tenant_id and x.id = p_id and x.state = 'cancelled') then
      select * into f from public.setup_flows x where x.tenant_id = p_tenant_id and x.id = p_id;
      return app.setup_flow_json(f);
    end if;
    raise exception 'unknown or not cancellable' using errcode = '55000';
  end if;
  return app.setup_flow_json(f);
end;
$$;
revoke all on function public.setup_flow_cancel(uuid, uuid) from public, anon;
grant execute on function public.setup_flow_cancel(uuid, uuid) to authenticated;

create function public.scheduler_purge_setup_flows() returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_n integer;
begin
  if auth.uid() is null or not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  delete from public.setup_flows where updated_at < now() - interval '180 days' and state in ('cancelled', 'done', 'failed', 'drafted', 'reviewing');
  get diagnostics v_n = row_count;
  return jsonb_build_object('setup_flows', v_n);
end;
$$;
revoke all on function public.scheduler_purge_setup_flows() from public, anon;
grant execute on function public.scheduler_purge_setup_flows() to authenticated;
