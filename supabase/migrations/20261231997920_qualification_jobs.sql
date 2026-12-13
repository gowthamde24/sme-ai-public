-- Qualification, part 1 (9 Dec 2026): a job's own questions and the rule that decides qualified, rejected or unclear (docs/contracts/qualification.md).
-- jobs_meta gets ONE new column, `qualification` ({} by default = no questions, no rule). The database holds the closed form (app.qualification_ok): at most 8 questions (a choice, a number, yes/no or short text), at most one
-- rule (all of / any of, at most 8 conditions: equals, in, at_least, at_most), the same checks the API makes. Written only by public.job_meta_set_qualification (Owner or Admin). The call's server reads it with
-- public.phone_qualification_for_call (the scheduler account only). Additive: nothing here changes a call, an outcome or a number; the API flag QUALIFICATION decides whether anything uses it.

-- one condition's value against its question: the type decides what a value may be
create function app.qualification_item_ok(p_type text, p_options jsonb, p_item jsonb) returns boolean
language sql
immutable
set search_path = ''
as $$
  select case p_type
    when 'yesno'  then jsonb_typeof(p_item) = 'boolean'
    when 'number' then case when jsonb_typeof(p_item) = 'number' then abs((p_item #>> '{}')::numeric) <= 1000000000 else false end
    when 'choice' then jsonb_typeof(p_item) = 'string' and exists (select 1 from jsonb_array_elements_text(p_options) o where lower(btrim(o)) = lower(btrim(p_item #>> '{}')))
    when 'text'   then jsonb_typeof(p_item) = 'string' and char_length(btrim(p_item #>> '{}')) between 1 and 40 and app.text_is_clean(p_item #>> '{}')
    else false end
$$;
revoke all on function app.qualification_item_ok(text, jsonb, jsonb) from public, anon, authenticated, service_role;

create function app.qualification_ok(p_kind text, p jsonb) returns boolean
language plpgsql
immutable
set search_path = ''
as $$
declare
  q       jsonb;
  c       jsonb;
  o       jsonb;
  v_key   text;
  v_type  text;
  v_keys  text[] := '{}';
  v_types jsonb := '{}'::jsonb;
  v_opts  jsonb := '{}'::jsonb;
  v_seen  text[];
  v_op    text;
  v_val   jsonb;
  v_item  jsonb;
  v_t     text;
  v_min   numeric;
  v_max   numeric;
begin
  if p is null or jsonb_typeof(p) <> 'object' then
    return false;
  end if;
  if p = '{}'::jsonb then
    return true;
  end if;
  if p_kind not in ('speed_to_lead', 'answer_calls') or exists (select 1 from jsonb_object_keys(p) x where x not in ('questions', 'rule')) then
    return false;
  end if;
  if jsonb_typeof(p -> 'questions') is distinct from 'array' or jsonb_array_length(p -> 'questions') > 8 then
    return false;
  end if;
  for q in select e from jsonb_array_elements(p -> 'questions') e loop
    if jsonb_typeof(q) <> 'object' or exists (select 1 from jsonb_object_keys(q) x where x not in ('key', 'text', 'type', 'options', 'unit', 'min', 'max')) then
      return false;
    end if;
    if jsonb_typeof(q -> 'key') is distinct from 'string' or jsonb_typeof(q -> 'text') is distinct from 'string' or jsonb_typeof(q -> 'type') is distinct from 'string' then
      return false;
    end if;
    v_key := q ->> 'key';
    v_type := q ->> 'type';
    if v_key !~ '^[a-z][a-z0-9_]{0,23}$' or v_key = any (v_keys) or char_length(q ->> 'text') not between 2 and 160 or not app.text_is_clean(q ->> 'text')
       or v_type not in ('choice', 'number', 'yesno', 'text') then
      return false;
    end if;
    v_keys := v_keys || v_key;
    v_types := v_types || jsonb_build_object(v_key, v_type);
    if v_type = 'choice' then
      if jsonb_typeof(q -> 'options') is distinct from 'array' or jsonb_array_length(q -> 'options') not between 2 and 8 then
        return false;
      end if;
      v_seen := '{}';
      for o in select e from jsonb_array_elements(q -> 'options') e loop
        if jsonb_typeof(o) <> 'string' or char_length(btrim(o #>> '{}')) not between 1 and 40 or not app.text_is_clean(o #>> '{}') or lower(btrim(o #>> '{}')) = any (v_seen) then
          return false;
        end if;
        v_seen := v_seen || lower(btrim(o #>> '{}'));
      end loop;
      v_opts := v_opts || jsonb_build_object(v_key, q -> 'options');
    elsif q ? 'options' then
      return false;
    end if;
    if v_type <> 'number' and (q ? 'unit' or q ? 'min' or q ? 'max') then
      return false;
    end if;
    if q ? 'unit' and (jsonb_typeof(q -> 'unit') <> 'string' or char_length(btrim(q ->> 'unit')) not between 1 and 12 or not app.text_is_clean(q ->> 'unit')) then
      return false;
    end if;
    v_min := null;
    v_max := null;
    if q ? 'min' then
      if jsonb_typeof(q -> 'min') <> 'number' then return false; end if;
      v_min := (q ->> 'min')::numeric;
      if abs(v_min) > 1000000000 then return false; end if;
    end if;
    if q ? 'max' then
      if jsonb_typeof(q -> 'max') <> 'number' then return false; end if;
      v_max := (q ->> 'max')::numeric;
      if abs(v_max) > 1000000000 then return false; end if;
    end if;
    if v_min is not null and v_max is not null and v_min > v_max then
      return false;
    end if;
  end loop;
  -- the rule: null (or absent) is no rule
  if p ? 'rule' and jsonb_typeof(p -> 'rule') <> 'null' then
    if jsonb_typeof(p -> 'rule') <> 'object' or exists (select 1 from jsonb_object_keys(p -> 'rule') x where x not in ('match', 'conditions')) then
      return false;
    end if;
    if p -> 'rule' ->> 'match' is null or p -> 'rule' ->> 'match' not in ('all', 'any')
       or jsonb_typeof(p -> 'rule' -> 'conditions') is distinct from 'array' or jsonb_array_length(p -> 'rule' -> 'conditions') not between 1 and 8 then
      return false;
    end if;
    for c in select e from jsonb_array_elements(p -> 'rule' -> 'conditions') e loop
      if jsonb_typeof(c) <> 'object' or exists (select 1 from jsonb_object_keys(c) x where x not in ('question', 'op', 'value')) or not (c ? 'value')
         or jsonb_typeof(c -> 'question') is distinct from 'string' or jsonb_typeof(c -> 'op') is distinct from 'string' then
        return false;
      end if;
      v_t := v_types ->> (c ->> 'question');
      v_op := c ->> 'op';
      v_val := c -> 'value';
      if v_t is null or v_op not in ('equals', 'in', 'at_least', 'at_most') then
        return false;
      end if;
      if v_op in ('at_least', 'at_most') then
        if v_t <> 'number' then return false; end if;
        if not app.qualification_item_ok('number', null, v_val) then return false; end if;
      elsif v_op = 'equals' then
        if jsonb_typeof(v_val) = 'array' then return false; end if;
        if not app.qualification_item_ok(v_t, v_opts -> (c ->> 'question'), v_val) then return false; end if;
      else
        if v_t = 'yesno' or jsonb_typeof(v_val) <> 'array' then return false; end if;
        if jsonb_array_length(v_val) not between 1 and 8 then return false; end if;
        for v_item in select e from jsonb_array_elements(v_val) e loop
          if not app.qualification_item_ok(v_t, v_opts -> (c ->> 'question'), v_item) then return false; end if;
        end loop;
      end if;
    end loop;
  end if;
  return true;
end;
$$;
revoke all on function app.qualification_ok(text, jsonb) from public, anon, authenticated, service_role;

alter table public.jobs_meta add column qualification jsonb not null default '{}'::jsonb;
alter table public.jobs_meta add constraint jobs_meta_qualification_ok check (app.qualification_ok(kind, qualification));
comment on column public.jobs_meta.qualification is 'SAFE: the owner''s own questions for the job to ask and the rule that decides qualified, rejected or unclear (docs/contracts/qualification.md). CLEAN-EXEMPT: validated by app.qualification_ok, written only by job_meta_set_qualification';

-- the job as the API reads it now carries the questions and the rule
create or replace function app.job_meta_json(m public.jobs_meta) returns jsonb
language sql
stable
set search_path = ''
as $$
  select jsonb_build_object('id', m.id, 'kind', m.kind, 'custom_name', m.custom_name, 'finds_out', m.finds_out, 'enabled', m.enabled, 'created_at', m.created_at, 'ai_employee_id', m.ai_employee_id,
                            'qualification', m.qualification)
$$;

-- the owner's questions and rule for a job: Owner or Admin; the whole document is replaced ({} clears it)
create function public.job_meta_set_qualification(p_tenant_id uuid, p_id uuid, p_qualification jsonb) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid uuid := auth.uid();
  m     public.jobs_meta;
begin
  if v_uid is null or p_tenant_id is null or p_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.jobs_error('deny');
  end if;
  select * into m from public.jobs_meta x where x.tenant_id = p_tenant_id and x.id = p_id for update;
  if not found then
    perform app.jobs_error('reference');
  end if;
  if p_qualification is null or not app.qualification_ok(m.kind, p_qualification) then
    perform app.jobs_error('invalid');
  end if;
  update public.jobs_meta set qualification = p_qualification, updated_at = app.outbox_now() where id = m.id returning * into m;
  return app.job_meta_json(m);
end;
$$;
revoke all on function public.job_meta_set_qualification(uuid, uuid, jsonb) from public, anon;
grant execute on function public.job_meta_set_qualification(uuid, uuid, jsonb) to authenticated;

-- for a call: the scheduler account (the phone line runs as it) reads the questions of the job the call belongs to. Null when the job has no questions.
create function public.phone_qualification_for_call(p_tenant_id uuid, p_job text) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_tenant_id is null or p_job is null or p_job not in ('speed_to_lead', 'answer_calls') then
    return null;
  end if;
  return (select nullif(m.qualification, '{}'::jsonb) from public.jobs_meta m where m.tenant_id = p_tenant_id and m.kind = p_job and m.enabled);
end;
$$;
revoke all on function public.phone_qualification_for_call(uuid, text) from public, anon;
grant execute on function public.phone_qualification_for_call(uuid, text) to authenticated;
