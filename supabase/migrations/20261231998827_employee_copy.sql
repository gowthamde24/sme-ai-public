-- "Another assistant like Vijaya" (owner, 25 Dec 2026): a second AI employee is a COPY of the main assistant. It has its own name, voice (man or woman), telephone numbers, job in one sentence and own "never say" rules.
-- Everything else (what the shop knows, prices, opening hours, visit times, how to talk, every rule) is read from the shop on every call, live. Nothing of it is stored here a second time: a price changed once holds for all.
--   ai_employees.copy_of_main, voice_gender, copy_rules        what makes a row a copy, and what is its own
--   employee_runtime (what a call reads)                       a copy: the MAIN assistant's record of this moment with the copy's id and name, plus one key `copy` with what is its own. The main assistant and the older role type: unchanged.
--                                                              A copy that is paused or removed never answers: its numbers are answered by the main assistant (the rule was there already)
--   employee_copy_create / employee_copy_update                Owner/Admin; no limit on how many (the limit of app.employee_cap stays for the older role type only, and copies are not counted in it)
--   number_answered_by_set                                     Owner/Admin: who answers a number. One number has one employee, one employee may answer several, none = the main assistant. The next call goes to the new one: the call path reads it fresh
--   employee_lines                                             any member: the shop's numbers, who answers each, and how many calls the shop can take at once (shared by all its numbers)
-- Nothing changes until a copy is made; the API makes one only with EMPLOYEE_COPY on, and with it off the call path turns a copy back into the main assistant.
-- Way back: drop the four new public functions; run public.employee_runtime of 20261231992760 again (create or replace); archive the copies. The columns can stay.

alter table public.ai_employees
  add column copy_of_main boolean not null default false,
  add column voice_gender text check (voice_gender in ('female', 'male')),
  add column copy_rules   text[] not null default '{}' check (copy_rules <@ array['prices', 'discounts', 'refunds']);
-- a copy is never the main assistant, always says which voice it has, and works on the telephone only (WhatsApp has one number and is answered by the main assistant)
alter table public.ai_employees add constraint ai_employees_copy_check check (
  case when copy_of_main then not is_default and voice_gender is not null and responsibilities = array['channel_phone'] and hours is null
       else voice_gender is null and copy_rules = '{}' end);
comment on column public.ai_employees.copy_of_main is 'SAFE: true = a copy of the main assistant with its own name, voice, numbers and job; everything else is read from the shop. CLEAN-EXEMPT: boolean';
comment on column public.ai_employees.voice_gender is 'SAFE: a closed word, the voice of a copy (not a person''s data). CLEAN-EXEMPT: closed CHECK list';
comment on column public.ai_employees.copy_rules is 'SAFE: closed words: what this copy never says or promises although the main assistant may. CLEAN-EXEMPT: closed CHECK list';

-- what a list shows of a copy (three more keys; nothing for any other employee), and the role type's limit does not count copies
do $patch$
declare
  v_def text := pg_get_functiondef('app.employee_json(uuid,uuid)'::regprocedure);
  v_old text := $q$'created_at', e.created_at, 'updated_at', e.updated_at)$q$;
  v_new text := $q$'created_at', e.created_at, 'updated_at', e.updated_at)
    || case when e.copy_of_main then jsonb_build_object('copy_of_main', true, 'voice_gender', e.voice_gender, 'copy_rules', to_jsonb(e.copy_rules)) else '{}'::jsonb end$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'employee copy: employee_json is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;
do $patch$
declare
  v_def text := pg_get_functiondef('public.employee_create(uuid,uuid,text,text)'::regprocedure);
  v_old text := $q$select count(*) into v_n from public.ai_employees e where e.tenant_id = p_tenant_id and e.status <> 'archived';$q$;
  v_new text := $q$select count(*) into v_n from public.ai_employees e where e.tenant_id = p_tenant_id and e.status <> 'archived' and not e.copy_of_main;$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'employee copy: employee_create is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

-- ------------------------------------------------------------------------------------------------------------------------------ what a call reads
-- patched-in-place-ok: public.employee_runtime (never patched; this is the text of 20261231992760 with the copy added at the end)
create or replace function public.employee_runtime(p_tenant_id uuid, p_employee_id uuid default null, p_line text default null) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_id   uuid := p_employee_id;
  v_main uuid;
  v_json jsonb;
  v_copy public.ai_employees;
  v_now  timestamp := now() at time zone 'Asia/Kolkata';
  v_min  integer := extract(hour from v_now)::integer * 60 + extract(minute from v_now)::integer;
begin
  if auth.uid() is null or not app.is_scheduler() or p_tenant_id is null then
    perform app.employee_error('deny');
  end if;
  if v_id is null and p_line is not null then
    select n.ai_employee_id into v_id from public.phone_numbers n where n.tenant_id = p_tenant_id and n.number = p_line;
  end if;
  -- an employee that is not on never answers; one outside its own (narrower) hours does not either: the default employee does
  if v_id is not null and not exists (
       select 1 from public.ai_employees e
        where e.tenant_id = p_tenant_id and e.id = v_id and e.status = 'on'
          and (e.hours is null
               or (extract(isodow from v_now)::integer in (select jsonb_array_elements_text(e.hours -> 'days')::integer)
                   and v_min >= (e.hours ->> 'from_minute')::integer and v_min < (e.hours ->> 'to_minute')::integer))) then
    v_id := null;
  end if;
  select e.id into v_main from public.ai_employees e where e.tenant_id = p_tenant_id and e.is_default and e.status <> 'archived';
  v_id := coalesce(v_id, v_main);
  if v_id is null then
    return null;
  end if;
  select * into v_copy from public.ai_employees e where e.tenant_id = p_tenant_id and e.id = v_id and e.copy_of_main and v_main is not null;
  if not found then
    v_json := app.employee_json(p_tenant_id, v_id);
    return v_json - 'calls_today' - 'created_at' - 'updated_at';
  end if;
  -- a copy: the main assistant as it is now, under the copy's own id and name
  v_json := app.employee_json(p_tenant_id, v_main) - 'calls_today' - 'created_at' - 'updated_at';
  return v_json || jsonb_build_object('id', v_copy.id, 'name', v_copy.name, 'copy', jsonb_build_object(
    'main_id', v_main, 'main_name', v_json -> 'name', 'voice_gender', v_copy.voice_gender, 'job', v_copy.extra_instructions, 'never_say', to_jsonb(v_copy.never_say), 'rules', to_jsonb(v_copy.copy_rules),
    'voices', coalesce((select jsonb_object_agg(v.language, v.voice_code) from public.ai_employee_voices v where v.tenant_id = p_tenant_id and v.employee_id = v_copy.id), '{}'::jsonb)));
end;
$$;

-- ------------------------------------------------------------------------------------------------------------------------------ making and changing a copy
-- the checks both writes share; `p_voices` = {language: voice id}, one of the catalogue (the API looks), beginning with its language
create function app.employee_copy_check(p_tenant uuid, p_id uuid, p_name text, p_gender text, p_voices jsonb, p_job text, p_never text[], p_rules text[]) returns void
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if p_name is null or char_length(p_name) not between 1 and 24 or not app.text_is_clean(p_name) or p_name ~ '[<>{}@/\\|]'
     or p_gender is null or p_gender not in ('female', 'male')
     or p_voices is null or jsonb_typeof(p_voices) <> 'object'
     or exists (select 1 from jsonb_each_text(p_voices) v where v.key not in ('en', 'te', 'hi', 'kn', 'ta', 'ml', 'mr') or v.value is null or v.value !~ '^[a-z]{2}-[a-z0-9_]{1,40}$' or left(v.value, 2) <> v.key)
     or (p_job is not null and (char_length(p_job) > 500 or not app.text_is_clean(p_job)))
     or p_never is null or cardinality(p_never) > 30 or not app.text_is_clean(p_never) or exists (select 1 from unnest(p_never) w where w is null or char_length(btrim(w)) not between 1 and 60)
     or p_rules is null or not (p_rules <@ array['prices', 'discounts', 'refunds']) then
    perform app.employee_error('invalid');
  end if;
  -- no two employees with one name; the main assistant's real name is the one in the shop's settings
  if exists (select 1 from public.ai_employees e left join public.assistant_settings a on a.tenant_id = e.tenant_id and e.is_default
              where e.tenant_id = p_tenant and e.id <> p_id and e.status <> 'archived' and lower(p_name) in (lower(e.name), lower(btrim(a.assistant_name)))) then
    perform app.employee_error('name_taken');
  end if;
end;
$$;
revoke all on function app.employee_copy_check(uuid, uuid, text, text, jsonb, text, text[], text[]) from public, anon, authenticated, service_role;

create function app.employee_copy_voices(p_tenant uuid, p_id uuid, p_voices jsonb) returns void
language sql
security definer
set search_path = ''
as $$
  delete from public.ai_employee_voices v where v.tenant_id = p_tenant and v.employee_id = p_id and not (p_voices ? v.language);
  insert into public.ai_employee_voices (tenant_id, employee_id, language, voice_code, updated_by)
  select p_tenant, p_id, v.key, v.value, auth.uid() from jsonb_each_text(p_voices) v
  on conflict (tenant_id, employee_id, language) do update set voice_code = excluded.voice_code, updated_by = excluded.updated_by, updated_at = now();
$$;
revoke all on function app.employee_copy_voices(uuid, uuid, jsonb) from public, anon, authenticated, service_role;

create function public.number_answered_by_set(p_tenant_id uuid, p_phone_number_id uuid, p_employee_id uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid uuid := auth.uid();
  v_id  uuid := p_employee_id;
  v_old uuid;
begin
  if v_uid is null or p_tenant_id is null or p_phone_number_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.employee_error('deny');
  end if;
  if v_id is not null then
    -- the main assistant is "nobody else": the number without an employee
    select case when e.is_default then null else e.id end into v_id from public.ai_employees e
     where e.tenant_id = p_tenant_id and e.id = v_id and e.status <> 'archived' for update;
    if not found then
      perform app.employee_error('reference');
    end if;
  end if;
  select n.ai_employee_id into v_old from public.phone_numbers n where n.tenant_id = p_tenant_id and n.id = p_phone_number_id for update;
  if not found then
    perform app.employee_error('reference');
  end if;
  if v_old is distinct from v_id then
    update public.phone_numbers set ai_employee_id = v_id where tenant_id = p_tenant_id and id = p_phone_number_id;
    -- the older role type also remembers one number on its own row: kept true
    update public.ai_employees set phone_number_id = null where tenant_id = p_tenant_id and phone_number_id = p_phone_number_id and id is distinct from v_id;
    update public.ai_employees set phone_number_id = p_phone_number_id where tenant_id = p_tenant_id and id = v_id and phone_number_id is null and not copy_of_main;
  end if;
  return public.employee_lines(p_tenant_id);
end;
$$;

create function public.employee_lines(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_tenant_member(p_tenant_id) then
    perform app.employee_error('deny');
  end if;
  return jsonb_build_object(
    'lines', coalesce((select jsonb_agg(jsonb_build_object('id', n.id, 'number', n.number, 'employee_id', n.ai_employee_id, 'answering', coalesce(e.status = 'on', false),
                                                                       'calls_on', n.inbound_on and not (n.activated_at is null and exists (select 1 from ops.number_purchases x where x.number = n.number and x.state = 'attached'))) order by n.created_at, n.id)
                         from public.phone_numbers n left join public.ai_employees e on e.tenant_id = n.tenant_id and e.id = n.ai_employee_id
                        where n.tenant_id = p_tenant_id), '[]'::jsonb),
    'calls_at_once', app.workspace_lines(p_tenant_id));
end;
$$;

create function public.employee_copy_create(p_tenant_id uuid, p_id uuid, p_name text, p_voice_gender text, p_voices jsonb, p_job text default null, p_never_say text[] default '{}', p_rules text[] default '{}',
                                            p_phone_number_id uuid default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid  uuid := auth.uid();
  v_name text := btrim(coalesce(p_name, ''));
  v_job  text := nullif(btrim(coalesce(p_job, '')), '');
  v_old  public.ai_employees;
begin
  if v_uid is null or p_tenant_id is null or p_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.employee_error('deny');
  end if;
  perform app.employees_ensure_default(p_tenant_id);
  select * into v_old from public.ai_employees e where e.tenant_id = p_tenant_id and e.id = p_id for update;
  if found then   -- the same id again is a retry of the same employee: nothing is changed a second time
    if v_old.status = 'archived' or not v_old.copy_of_main or lower(v_old.name) <> lower(v_name) then
      perform app.employee_error('invalid');
    end if;
    return app.employee_json(p_tenant_id, p_id);
  end if;
  perform app.employee_copy_check(p_tenant_id, p_id, v_name, p_voice_gender, p_voices, v_job, p_never_say, p_rules);
  begin
    insert into public.ai_employees (id, tenant_id, name, role_code, status, sort_order, responsibilities, languages, extra_instructions, never_say, copy_of_main, voice_gender, copy_rules, created_by, updated_by)
    values (p_id, p_tenant_id, v_name, 'custom', 'on', (select count(*) from public.ai_employees e where e.tenant_id = p_tenant_id), array['channel_phone'], array['en', 'te', 'hi', 'kn', 'ta', 'ml', 'mr'],
            v_job, p_never_say, true, p_voice_gender, p_rules, v_uid, v_uid);
  exception when unique_violation then   -- two people pressed Create in the same second
    perform app.employee_error('name_taken');
  end;
  perform app.employee_copy_voices(p_tenant_id, p_id, p_voices);
  if p_phone_number_id is not null then
    perform public.number_answered_by_set(p_tenant_id, p_phone_number_id, p_id);
  end if;
  return app.employee_json(p_tenant_id, p_id);
end;
$$;

create function public.employee_copy_update(p_tenant_id uuid, p_id uuid, p_name text, p_voice_gender text, p_voices jsonb, p_job text, p_never_say text[], p_rules text[]) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid  uuid := auth.uid();
  v_name text := btrim(coalesce(p_name, ''));
  v_job  text := nullif(btrim(coalesce(p_job, '')), '');
begin
  if v_uid is null or p_tenant_id is null or p_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.employee_error('deny');
  end if;
  perform 1 from public.ai_employees e where e.tenant_id = p_tenant_id and e.id = p_id and e.copy_of_main and e.status <> 'archived' for update;
  if not found then
    perform app.employee_error('reference');
  end if;
  perform app.employee_copy_check(p_tenant_id, p_id, v_name, p_voice_gender, p_voices, v_job, p_never_say, p_rules);
  begin
    update public.ai_employees set name = v_name, voice_gender = p_voice_gender, extra_instructions = v_job, never_say = p_never_say, copy_rules = p_rules, updated_by = v_uid, updated_at = now()
     where tenant_id = p_tenant_id and id = p_id;
  exception when unique_violation then
    perform app.employee_error('name_taken');
  end;
  perform app.employee_copy_voices(p_tenant_id, p_id, p_voices);
  return app.employee_json(p_tenant_id, p_id);
end;
$$;

revoke all on function public.number_answered_by_set(uuid, uuid, uuid) from public, anon;
revoke all on function public.employee_lines(uuid) from public, anon;
revoke all on function public.employee_copy_create(uuid, uuid, text, text, jsonb, text, text[], text[], uuid) from public, anon;
revoke all on function public.employee_copy_update(uuid, uuid, text, text, jsonb, text, text[], text[]) from public, anon;
grant execute on function public.number_answered_by_set(uuid, uuid, uuid) to authenticated;
grant execute on function public.employee_lines(uuid) to authenticated;
grant execute on function public.employee_copy_create(uuid, uuid, text, text, jsonb, text, text[], text[], uuid) to authenticated;
grant execute on function public.employee_copy_update(uuid, uuid, text, text, jsonb, text, text[], text[]) to authenticated;
comment on function public.employee_copy_create(uuid, uuid, text, text, jsonb, text, text[], text[], uuid) is 'Owner/Admin: a copy of the main assistant with its own name, voice, job and never-say rules, on at once; no limit on how many. The same id again is a retry.';
comment on function public.employee_copy_update(uuid, uuid, text, text, jsonb, text, text[], text[]) is 'Owner/Admin: what is a copy''s own, all of it together.';
comment on function public.number_answered_by_set(uuid, uuid, uuid) is 'Owner/Admin: which AI employee answers a number of the shop; null or the main assistant''s id = the main assistant.';
comment on function public.employee_lines(uuid) is 'Any member: the shop''s numbers, which employee answers each (null = the main assistant), whether its calls are on, and how many calls the shop takes at once over all its numbers.';
