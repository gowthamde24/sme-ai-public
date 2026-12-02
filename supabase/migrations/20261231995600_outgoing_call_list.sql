-- An employee that calls people the owner chose (2 Dec 2026; docs/contracts/outgoing-employee.md). Two tables and their functions:
--   * public.employee_call_goals: the employee's outgoing goal in the owner's own words (3 to 300 characters); the refusals of what a goal may ask for are the API's (app/outgoing/goal.py);
--   * public.employee_call_people: the owner's call list for one employee: a name and an Indian mobile number, and the AGREEMENT of that person (how, when, in their words). At most 50 a list.
-- A person is called only with an agreement and never when the number is on the do-not-call list (the API gives the keyed hash of the number; this table never holds a do-not-call decision of its own).
-- Written only through the functions below (Owner, Admin); read by Owner and Admin. Nothing here places a call: the calls are the dialer's, behind the outbound switches (OFF).
-- Personal data (name, number): removed by the owner, erased with the workspace, and removed by the hourly worker 180 days after they were added (scheduler_purge_call_lists).
create table public.employee_call_goals (
  id          uuid not null default gen_random_uuid() unique,
  tenant_id   uuid not null references public.tenants (id) on delete restrict,
  employee_id uuid not null,
  goal        text not null check (char_length(btrim(goal)) between 3 and 300 and app.text_is_clean(goal)),
  updated_by  uuid,
  updated_at  timestamptz not null default now(),
  primary key (tenant_id, employee_id),
  foreign key (tenant_id, employee_id) references public.ai_employees (tenant_id, id)
);
comment on column public.employee_call_goals.goal is 'SAFE: the owner''s instruction to the employee in their own words (what to ask or say); app.text_is_clean checked; the API refuses prices, threats, debt collection, medical or money advice, and any ask for OTP, ID or bank details.';
alter table public.employee_call_goals enable row level security;
alter table public.employee_call_goals force row level security;
revoke all on public.employee_call_goals from public, anon, authenticated, service_role;
grant select on public.employee_call_goals to authenticated;
create policy employee_call_goals_select on public.employee_call_goals for select to authenticated
  using (tenant_id = any (((select app.my_tenant_ids_with_role(array['owner', 'admin']::public.app_role[])))::uuid[]));
create trigger employee_call_goals_forbid_tenant_id_change before update on public.employee_call_goals for each row execute function app.forbid_tenant_id_change();
create trigger audit_employee_call_goals after insert or update or delete on public.employee_call_goals for each row execute function app.audit_row_change('employee_call_goal', '');

create table public.employee_call_people (
  id           uuid primary key default gen_random_uuid(),
  tenant_id    uuid not null references public.tenants (id) on delete restrict,
  employee_id  uuid not null,
  contact_id   uuid,
  name         text check (name is null or (char_length(btrim(name)) between 1 and 80 and app.text_is_clean(name))),
  phone        text check (phone is null or phone ~ '^\+91[6-9][0-9]{9}$' or phone ~ 'erased'),
  phone_key    text check (phone_key is null or phone_key ~ '^[0-9a-f]{64}$'),
  agreed_how   text check (agreed_how is null or agreed_how in ('in_person', 'phone', 'message', 'form')),
  agreed_on    date,
  agreed_words text check (agreed_words is null or (char_length(agreed_words) <= 300 and app.text_is_clean(agreed_words))),
  result_state text check (result_state is null or result_state in ('waiting', 'called', 'no_answer')),
  result_reply text check (result_reply is null or result_reply in ('yes', 'no', 'maybe', 'unclear')),
  result_note  text check (result_note is null or (char_length(result_note) <= 200 and app.text_is_clean(result_note))),
  result_at    timestamptz,
  created_by   uuid,
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now(),
  foreign key (tenant_id, employee_id) references public.ai_employees (tenant_id, id),
  foreign key (tenant_id, contact_id) references public.contacts (tenant_id, id)
);
create unique index employee_call_people_phone_idx on public.employee_call_people (tenant_id, employee_id, phone) where phone is not null;
create index employee_call_people_list_idx on public.employee_call_people (tenant_id, employee_id, created_at, id);
create index employee_call_people_contact_idx on public.employee_call_people (tenant_id, contact_id);
comment on table public.employee_call_people is '2 Dec 2026: the owner''s call list for one employee: a person, their agreement to be phoned, the result of the call. Written only by the functions; removed by the owner, erased with the workspace, removed after 180 days.';
comment on column public.employee_call_people.name is 'PII: the person''s name as the owner typed it or took it from a contact. Erased with the workspace.';
comment on column public.employee_call_people.phone is 'PII: an Indian mobile number, +91 and ten digits. Erased with the workspace. CLEAN-EXEMPT: a strict +91 pattern, written only through the functions';
comment on column public.employee_call_people.phone_key is 'SAFE: a keyed one-way hash of the number (the do-not-call list''s own key), never the number. CLEAN-EXEMPT: a 64-character hash';
comment on column public.employee_call_people.agreed_how is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column public.employee_call_people.agreed_words is 'PII: what the person said when they agreed, as the owner wrote it. Erased with the workspace.';
comment on column public.employee_call_people.result_state is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column public.employee_call_people.result_reply is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column public.employee_call_people.result_note is 'PII: one line the call produced. Erased with the workspace.';
alter table public.employee_call_people enable row level security;
alter table public.employee_call_people force row level security;
revoke all on public.employee_call_people from public, anon, authenticated, service_role;
grant select on public.employee_call_people to authenticated;
create policy employee_call_people_select on public.employee_call_people for select to authenticated
  using (tenant_id = any (((select app.my_tenant_ids_with_role(array['owner', 'admin']::public.app_role[])))::uuid[]));
create trigger employee_call_people_forbid_tenant_id_change before update on public.employee_call_people for each row execute function app.forbid_tenant_id_change();
create trigger audit_employee_call_people after insert or update or delete on public.employee_call_people for each row execute function app.audit_row_change('employee_call_person', 'name,phone,agreed_words,result_note');

insert into erasure.registry (table_name, column_name, scope, strategy, replacement) values
  ('employee_call_people', 'name',         'tenant', 'null', 'erased:1'),
  ('employee_call_people', 'phone',        'tenant', 'null', 'erased:1'),
  ('employee_call_people', 'agreed_words', 'tenant', 'null', 'erased:1'),
  ('employee_call_people', 'result_note',  'tenant', 'null', 'erased:1'),
  ('employee_call_people', 'name',         'sweep',  'substring', 'erased:1'),
  ('employee_call_people', 'phone',        'sweep',  'substring', 'erased:1'),
  ('employee_call_people', 'agreed_words', 'sweep',  'substring', 'erased:1'),
  ('employee_call_people', 'result_note',  'sweep',  'substring', 'erased:1');

-- the goal
create function public.employee_goal_get(p_tenant_id uuid, p_employee_id uuid) returns text
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or p_employee_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return (select g.goal from public.employee_call_goals g where g.tenant_id = p_tenant_id and g.employee_id = p_employee_id);
end;
$$;
revoke all on function public.employee_goal_get(uuid, uuid) from public, anon;
grant execute on function public.employee_goal_get(uuid, uuid) to authenticated;

create function public.employee_goal_set(p_tenant_id uuid, p_employee_id uuid, p_goal text) returns text
language plpgsql
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or p_employee_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if not exists (select 1 from public.ai_employees e where e.tenant_id = p_tenant_id and e.id = p_employee_id) then
    raise exception 'unknown employee' using errcode = '23503';
  end if;
  if p_goal is null then
    delete from public.employee_call_goals where tenant_id = p_tenant_id and employee_id = p_employee_id;
    return null;
  end if;
  begin
    insert into public.employee_call_goals as g (tenant_id, employee_id, goal, updated_by) values (p_tenant_id, p_employee_id, btrim(p_goal), auth.uid())
    on conflict (tenant_id, employee_id) do update set goal = excluded.goal, updated_by = excluded.updated_by, updated_at = now();
  exception when check_violation then
    raise exception 'invalid input' using errcode = '22023';
  end;
  return btrim(p_goal);
end;
$$;
revoke all on function public.employee_goal_set(uuid, uuid, text) from public, anon;
grant execute on function public.employee_goal_set(uuid, uuid, text) to authenticated;

-- the list (the person's number is shown only as its last four digits)
create function app.employee_call_person_json(p public.employee_call_people) returns jsonb
language sql
stable
set search_path = ''
as $$
  select jsonb_build_object(
    'id', p.id, 'contact_id', p.contact_id, 'name', p.name,
    'phone_hint', case when p.phone ~ '^\+91[6-9][0-9]{9}$' then '••••' || right(p.phone, 4) else null end,
    'agreement', case when p.agreed_how is null and p.agreed_on is null and p.agreed_words is null then null
                      else jsonb_build_object('how', p.agreed_how, 'agreed_on', p.agreed_on, 'words', p.agreed_words) end,
    'do_not_call', p.phone_key is not null and app.key_active(p.tenant_id, 'phone', p.phone_key),
    'no_phone', p.phone is null,
    'result', case when p.result_state is null then null else jsonb_build_object('state', p.result_state, 'reply', p.result_reply, 'note', p.result_note, 'at', p.result_at) end);
$$;
revoke all on function app.employee_call_person_json(public.employee_call_people) from public, anon, authenticated;

create function public.employee_call_people_list(p_tenant_id uuid, p_employee_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or p_employee_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return coalesce((select jsonb_agg(app.employee_call_person_json(p) order by p.created_at, p.id) from public.employee_call_people p where p.tenant_id = p_tenant_id and p.employee_id = p_employee_id), '[]'::jsonb);
end;
$$;
revoke all on function public.employee_call_people_list(uuid, uuid) from public, anon;
grant execute on function public.employee_call_people_list(uuid, uuid) to authenticated;

-- add one person (a name and an Indian mobile; `p_phone_key` is the keyed hash of the number, which the API computes; a contact may be named so the person is linked to it)
create function public.employee_call_person_add(p_tenant_id uuid, p_employee_id uuid, p_id uuid, p_contact_id uuid, p_name text, p_phone text, p_phone_key text, p_how text, p_agreed_on date, p_words text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v public.employee_call_people;
begin
  if auth.uid() is null or p_tenant_id is null or p_employee_id is null or p_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if not exists (select 1 from public.ai_employees e where e.tenant_id = p_tenant_id and e.id = p_employee_id) then
    raise exception 'unknown employee' using errcode = '23503';
  end if;
  if p_phone is null or p_phone !~ '^\+91[6-9][0-9]{9}$' then
    raise exception 'not an Indian mobile' using errcode = '22023';
  end if;
  if (select count(*) from public.employee_call_people x where x.tenant_id = p_tenant_id and x.employee_id = p_employee_id) >= 50 then
    raise exception 'too many people' using errcode = '53400';
  end if;
  if p_contact_id is not null and not exists (select 1 from public.contacts c where c.tenant_id = p_tenant_id and c.id = p_contact_id) then
    raise exception 'unknown contact' using errcode = '23503';
  end if;
  begin
    insert into public.employee_call_people (id, tenant_id, employee_id, contact_id, name, phone, phone_key, agreed_how, agreed_on, agreed_words, created_by)
    values (p_id, p_tenant_id, p_employee_id, p_contact_id, btrim(p_name), p_phone, p_phone_key, p_how, p_agreed_on, nullif(btrim(coalesce(p_words, '')), ''), auth.uid())
    returning * into v;
  exception
    when unique_violation then raise exception 'already on the list' using errcode = '23505';
    when check_violation or not_null_violation then raise exception 'invalid input' using errcode = '22023';
  end;
  return app.employee_call_person_json(v);
end;
$$;
revoke all on function public.employee_call_person_add(uuid, uuid, uuid, uuid, text, text, text, text, date, text) from public, anon;
grant execute on function public.employee_call_person_add(uuid, uuid, uuid, uuid, text, text, text, text, date, text) to authenticated;

create function public.employee_call_person_agree(p_tenant_id uuid, p_employee_id uuid, p_id uuid, p_how text, p_agreed_on date, p_words text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v public.employee_call_people;
begin
  if auth.uid() is null or p_tenant_id is null or p_employee_id is null or p_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  begin
    update public.employee_call_people set agreed_how = p_how, agreed_on = p_agreed_on, agreed_words = nullif(btrim(coalesce(p_words, '')), ''), updated_at = now()
     where tenant_id = p_tenant_id and employee_id = p_employee_id and id = p_id returning * into v;
  exception when check_violation then
    raise exception 'invalid input' using errcode = '22023';
  end;
  if not found then
    raise exception 'unknown person' using errcode = '23503';
  end if;
  return app.employee_call_person_json(v);
end;
$$;
revoke all on function public.employee_call_person_agree(uuid, uuid, uuid, text, date, text) from public, anon;
grant execute on function public.employee_call_person_agree(uuid, uuid, uuid, text, date, text) to authenticated;

create function public.employee_call_person_remove(p_tenant_id uuid, p_employee_id uuid, p_id uuid) returns boolean
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_n integer;
begin
  if auth.uid() is null or p_tenant_id is null or p_employee_id is null or p_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  delete from public.employee_call_people where tenant_id = p_tenant_id and employee_id = p_employee_id and id = p_id;
  get diagnostics v_n = row_count;
  return v_n > 0;
end;
$$;
revoke all on function public.employee_call_person_remove(uuid, uuid, uuid) from public, anon;
grant execute on function public.employee_call_person_remove(uuid, uuid, uuid) to authenticated;

-- the worker: nothing stays on a call list past 180 days
create function public.scheduler_purge_call_lists() returns jsonb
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
  delete from public.employee_call_people where created_at < now() - interval '180 days';
  get diagnostics v_n = row_count;
  return jsonb_build_object('call_list_people', v_n);
end;
$$;
revoke all on function public.scheduler_purge_call_lists() from public, anon;
grant execute on function public.scheduler_purge_call_lists() to authenticated;
