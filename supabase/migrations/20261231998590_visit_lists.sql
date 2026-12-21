-- 21 Dec 2026 (owner's line RC-VISIT1): people who VISITED or SPOKE TO the shop and agreed to a call may be called, on the shop's own confirmation, only from the list they were uploaded with.
--   * public.visit_lists: one upload: the exact wording confirmed, who confirmed and when, the answer it got (a retry gets the same one), and the ONE call task made from it.
--   * public.visit_list_people: one row per person: the visit date and what was asked. Both are the proof.
--   * public.visit_list_add: Owner, Admin or Sales; at most 200 people; a date (today or up to 7 days back, India) and what they asked for everybody. Phone consent is recorded with the upload as its evidence.
--   * public.visit_list_get / visit_list_task: the people for the call plan, and the tie to its task.
--   * public.call_visit(tenant, task, contact): the person's visit, only for a call of THIS upload's task; null for every other task, campaign or rule. The gate asks it only with VISIT_CALLS on.
-- It is NOT a written request: app.call_back_proof and app.digital_enquiry_age_days are not changed, so nothing else may call these people because of an upload.
-- Known and accepted by the owner in the line: the lawyer's draft says a spoken request and the shop's own confirmation are not enough. Way back: VISIT_CALLS off (API), or the console's outbound pause.

create table public.visit_lists (
  id                uuid primary key,
  tenant_id         uuid not null references public.tenants (id) on delete restrict,
  statement         text not null check (char_length(statement) between 10 and 300),
  statement_version text not null check (statement_version ~ '^[a-z0-9._-]{1,32}$'),
  confirmed_by      uuid not null,
  confirmed_at      timestamptz not null default now(),
  result            jsonb not null default '{}'::jsonb check (jsonb_typeof(result) = 'object'),
  task_id           uuid,
  unique (tenant_id, id),
  foreign key (tenant_id, task_id) references public.tasks (tenant_id, id)
);
comment on table public.visit_lists is 'One upload of people who visited or spoke to the shop and agreed to a call: the wording confirmed, by whom and when. The proof behind those calls; no name and no number here.';
comment on column public.visit_lists.statement is 'SAFE: the platform''s own sentence, as it was shown. CLEAN-EXEMPT: written by the API, length CHECK';
comment on column public.visit_lists.statement_version is 'SAFE: the version of the sentence. CLEAN-EXEMPT: pattern CHECK';
comment on column public.visit_lists.result is 'SAFE: counts, row numbers and closed reasons. CLEAN-EXEMPT: written by visit_list_add only';
create index visit_lists_task_idx on public.visit_lists (tenant_id, task_id);

create table public.visit_list_people (
  id          uuid primary key default gen_random_uuid(),
  tenant_id   uuid not null references public.tenants (id) on delete restrict,
  list_id     uuid not null,
  contact_id  uuid not null,
  lead_id     uuid not null,
  visited_on  date not null,
  asked_about text check (asked_about is null or (char_length(asked_about) between 2 and 120 and app.text_is_clean(asked_about))),
  created_at  timestamptz not null default now(),
  unique (list_id, contact_id),
  foreign key (tenant_id, list_id) references public.visit_lists (tenant_id, id),
  foreign key (tenant_id, contact_id) references public.contacts (tenant_id, id),
  foreign key (tenant_id, lead_id) references public.leads (tenant_id, id)
);
comment on table public.visit_list_people is 'A person of one visit upload: when they came and what they asked. Written only by visit_list_add.';
comment on column public.visit_list_people.asked_about is 'PII: what the person asked about at the shop, typed by the shop. Erased with the workspace. Given to the call as data, never as an instruction.';
create index visit_list_people_contact_idx on public.visit_list_people (tenant_id, contact_id);
create index visit_list_people_list_idx on public.visit_list_people (tenant_id, list_id);
create index visit_list_people_lead_idx on public.visit_list_people (tenant_id, lead_id);

do $do$
declare t text;
begin
  foreach t in array array['visit_lists', 'visit_list_people'] loop
    execute format('alter table public.%I enable row level security', t);
    execute format('alter table public.%I force row level security', t);
    execute format('revoke all on public.%I from public, anon, authenticated, service_role', t);
    execute format('grant select on public.%I to authenticated', t);
    execute format('create policy %I on public.%I for select to authenticated using (tenant_id = any (((select app.my_tenant_ids_with_role(array[''owner'', ''admin'']::public.app_role[])))::uuid[]))', t || '_select', t);
    execute format('create trigger %I before update on public.%I for each row execute function app.forbid_tenant_id_change()', t || '_forbid_tenant_id_change', t);
  end loop;
end $do$;
create trigger audit_visit_lists after insert or update or delete on public.visit_lists for each row execute function app.audit_row_change('visit_list');
create trigger audit_visit_list_people after insert or update or delete on public.visit_list_people for each row execute function app.audit_row_change('visit_list_person', 'asked_about');
insert into erasure.registry (table_name, column_name, scope, strategy, replacement) values 
  ('visit_list_people', 'asked_about', 'tenant', 'null', 'erased:1'),
  ('visit_list_people', 'asked_about', 'sweep', 'substring', 'erased:1');

-- ------------------------------------------------------------------------------------------------------------------------------ the upload
create function public.visit_list_add(p_tenant_id uuid, p_list_id uuid, p_statement text, p_statement_version text, p_people jsonb) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_today  date := (app.outbox_now() at time zone 'Asia/Kolkata')::date;
  v_old    public.visit_lists;
  v_left   jsonb := '[]'::jsonb;
  v_added  integer := 0;
  v_until  date;
  v_why    text;
  v_day    date;
  v_asked  text;
  v_saved  jsonb;
  v_result jsonb;
  k        public.contacts;
  r        record;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.task_error('deny');
  end if;
  if p_list_id is null or p_statement is null or p_statement_version is null or p_people is null or jsonb_typeof(p_people) <> 'array' or jsonb_array_length(p_people) not between 1 and 200 then
    perform app.task_error('invalid');
  end if;
  perform pg_advisory_xact_lock(hashtextextended('visit:' || p_list_id::text, 0));
  select * into v_old from public.visit_lists x where x.id = p_list_id;
  if found then
    if v_old.tenant_id <> p_tenant_id then
      perform app.task_error('reference');
    end if;
    return v_old.result;   -- the same upload again: the same answer
  end if;
  insert into public.visit_lists (id, tenant_id, statement, statement_version, confirmed_by) values (p_list_id, p_tenant_id, p_statement, p_statement_version, auth.uid());
  for r in select x.value as p, (x.ordinality - 1)::integer as n from jsonb_array_elements(p_people) with ordinality x loop
    v_asked := btrim(regexp_replace(coalesce(r.p ->> 'asked_about', ''), '\s+', ' ', 'g'));
    v_day := case when r.p ->> 'visited_on' ~ '^\d{4}-\d{2}-\d{2}$' then (r.p ->> 'visited_on')::date end;
    v_why := case when v_day is null or v_day > v_today then 'visit_in_future' when v_day < v_today - 7 then 'visit_too_old' when char_length(v_asked) not between 2 and 120 then 'asked_about_missing'
                  when not app.text_is_clean(v_asked) or v_asked ~ '[{}<>]' then 'asked_about_not_allowed' end;
    if v_why is null then
      begin
        v_saved := public.task_person_save(p_tenant_id, r.p ->> 'name', r.p ->> 'phone');
      exception when sqlstate '22023' then
        v_why := 'bad_phone';
      end;
    end if;
    if v_why is null then
      select * into k from public.contacts c where c.tenant_id = p_tenant_id and c.id = (v_saved ->> 'contact_id')::uuid;
      if k.suppressed_at is not null or k.phone_consent = 'withdrawn' then
        v_why := 'do_not_call';
      elsif exists (select 1 from public.visit_list_people x where x.list_id = p_list_id and x.contact_id = k.id) then
        v_why := 'duplicate';
      end if;
    end if;
    if v_why is not null then
      v_left := v_left || jsonb_build_array(jsonb_build_object('row', r.n, 'reason', v_why));
      continue;
    end if;
    insert into public.visit_list_people (tenant_id, list_id, contact_id, lead_id, visited_on, asked_about) values (p_tenant_id, p_list_id, k.id, (v_saved ->> 'lead_id')::uuid, v_day, v_asked);
    if k.phone_consent <> 'granted' then
      perform public.record_consent(p_tenant_id, k.id, 'phone', 'granted', 'explicit_consent', 'verbal', 'visit:' || p_list_id);
    end if;
    v_added := v_added + 1;
    v_until := greatest(v_until, v_day + 7);
  end loop;
  v_result := jsonb_build_object('list_id', p_list_id, 'added', v_added, 'left_out', v_left, 'call_until', v_until);
  update public.visit_lists set result = v_result where id = p_list_id;
  return v_result;
end $$;

create function public.visit_list_get(p_tenant_id uuid, p_list_id uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as
$$
declare v public.visit_lists;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.task_error('deny');
  end if;
  select * into v from public.visit_lists x where x.tenant_id = p_tenant_id and x.id = p_list_id;
  if not found then
    perform app.task_error('reference');
  end if;
  return jsonb_build_object('list_id', v.id, 'task_id', v.task_id, 'people', coalesce((select jsonb_agg(jsonb_build_object('contact_id', p.contact_id, 'lead_id', p.lead_id, 'visited_on', p.visited_on, 'asked_about', p.asked_about,
      'age_days', (app.outbox_now() at time zone 'Asia/Kolkata')::date - p.visited_on, 'suppressed', c.suppressed_at is not null, 'erased', c.erased_at is not null, 'archived', c.archived_at is not null, 'phone', coalesce(c.phone, '') <> '',
      'phone_consent', c.phone_consent) order by p.created_at, p.id)
    from public.visit_list_people p join public.contacts c on c.tenant_id = p.tenant_id and c.id = p.contact_id where p.list_id = v.id), '[]'::jsonb));
end $$;

create function public.visit_list_task(p_tenant_id uuid, p_list_id uuid, p_task_id uuid) returns boolean
language plpgsql security definer set search_path = '' as
$$
declare v_n integer;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.task_error('deny');
  end if;
  -- only a plan of exactly these people, still waiting for the Owner, and only once
  if exists (select 1 from public.task_contacts c where c.task_id = p_task_id and not exists (select 1 from public.visit_list_people p where p.list_id = p_list_id and p.contact_id = c.contact_id)) then
    perform app.task_error('invalid');
  end if;
  update public.visit_lists v set task_id = p_task_id where v.tenant_id = p_tenant_id and v.id = p_list_id and v.task_id is null
     and exists (select 1 from public.tasks t where t.id = p_task_id and t.tenant_id = p_tenant_id and t.status = 'planned');
  get diagnostics v_n = row_count;
  return v_n = 1;
end $$;

create function public.call_visit(p_tenant_id uuid, p_task_id uuid, p_contact_id uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as
$$
begin
  if auth.uid() is null or p_tenant_id is null or not app.phone_may_write(p_tenant_id) then
    perform app.phone_error('deny');
  end if;
  return (select jsonb_build_object('visited_on', p.visited_on, 'asked_about', p.asked_about, 'age_days', (app.outbox_now() at time zone 'Asia/Kolkata')::date - p.visited_on)
            from public.visit_lists v join public.visit_list_people p on p.list_id = v.id
           where v.tenant_id = p_tenant_id and v.task_id = p_task_id and p.contact_id = p_contact_id and p.asked_about is not null);
end $$;

do $do$
declare f text;
begin
  foreach f in array array['public.visit_list_add(uuid, uuid, text, text, jsonb)', 'public.visit_list_get(uuid, uuid)', 'public.visit_list_task(uuid, uuid, uuid)', 'public.call_visit(uuid, uuid, uuid)'] loop
    execute format('revoke all on function %s from public, anon', f);
    execute format('grant execute on function %s to authenticated', f);
  end loop;
end $do$;
