-- 21 Dec 2026 (owner: "No, build those"): "Call people" (a task with calls) really dials, one person at a time, carried by the worker instead of the owner's browser session.
--   * public.task_call_facts(tenant, leads): the SAME facts the call gate reads for a call (public.call_facts), for the people of a plan, so the approve card counts whom the gate would let through. Reads only.
--   * public.scheduler_task_calls_claim(limit): the next person of each approved or running call task: inside the calling hours and the plan's own window, under the day's limits, one person at a time per workspace, not while
--     staff have paused outgoing calls. A person who may not be contacted is marked skipped here, with the closed word.
--   * public.scheduler_task_calls_collect(limit): what came of the calls that ended, from the call's own row. A refusal about the PERSON is `skipped` with its reason; a refusal about the moment or the workspace puts the person
--     back to waiting (tried again after half an hour); `failed` is only a call that was tried and broke.
--   * the call row gets the sweep's mark (task_collected_at); the list of skip words gets the four words of the gate.
-- The gate itself is NOT changed: every call is still decided by app/telephony/gate.py at the moment it is placed. Nothing here dials.
-- Way back: drop the four functions; the column and the extra words can stay.

alter table public.phone_calls add column task_collected_at timestamptz;
comment on column public.phone_calls.task_collected_at is 'SAFE: when the worker wrote this call''s result to the person of its task. CLEAN-EXEMPT: a timestamp';
create index phone_calls_task_open_idx on public.phone_calls (created_at) where task_id is not null and task_collected_at is null;

do $guard$
declare
  v_def  text := pg_get_functiondef('app.phone_calls_guard()'::regprocedure);
  v_old  constant text := 'v_fixed text[] := array[''outreach_collected_at'',';
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'list calls: app.phone_calls_guard is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, 'v_fixed text[] := array[''task_collected_at'', ''outreach_collected_at'',');
end
$guard$;

alter table public.task_contacts drop constraint task_contacts_skip_reason_check;
alter table public.task_contacts add constraint task_contacts_skip_reason_check check (skip_reason in ('suppressed', 'erased', 'archived', 'no_phone', 'no_consent', 'promotional_call_off', 'opted_out', 'no_lead', 'not_in_plan', 'cancelled',
  'no_proof_of_request', 'enquiry_too_old', 'weekly_limit', 'prospect_no_ai_call'));

-- ------------------------------------------------------------------------------------------------------------------------------ 1. the gate's facts for the people of a plan
create function public.task_call_facts(p_tenant_id uuid, p_lead_ids uuid[]) returns jsonb
language plpgsql stable security definer set search_path = '' as
$$
declare
  v_out jsonb;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.task_error('deny');
  end if;
  if p_lead_ids is null or cardinality(p_lead_ids) > 500 then
    perform app.task_error('invalid');
  end if;
  select coalesce(jsonb_agg(jsonb_build_object('lead_id', l.id, 'facts', public.call_facts(p_tenant_id, l.id, k.phone))), '[]'::jsonb) into v_out
    from public.leads l join public.contacts k on k.tenant_id = l.tenant_id and k.id = l.contact_id
   where l.tenant_id = p_tenant_id and l.id = any (p_lead_ids) and coalesce(k.phone, '') <> '';
  return v_out;
end $$;
revoke all on function public.task_call_facts(uuid, uuid[]) from public, anon;
grant execute on function public.task_call_facts(uuid, uuid[]) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ 2. the next people to call
create function public.scheduler_task_calls_claim(p_limit integer default 5) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_now    timestamptz := app.outbox_now();
  v_local  timestamp := v_now at time zone 'Asia/Kolkata';
  v_minute integer := extract(hour from v_local)::integer * 60 + extract(minute from v_local)::integer;
  v_day    timestamptz := date_trunc('day', v_local) at time zone 'Asia/Kolkata';
  v_cap    integer;
  v_paused boolean;
  v_out    jsonb := '[]'::jsonb;
  v_why    text;
  v_row    uuid;
  t        public.tasks;
  r        record;
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.task_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 20 then
    perform app.task_error('invalid');
  end if;
  select o.paused, o.daily_cap_default into v_paused, v_cap from ops.outbound_controls o limit 1;
  if v_paused is distinct from false then
    return v_out;   -- staff paused outgoing calls (or the row cannot be read): nobody is taken, everybody stays waiting
  end if;
  for t in
    select x.* from public.tasks x join public.tenants n on n.id = x.tenant_id and n.archived_at is null
     where x.status in ('approved', 'running') and x.approved_at is not null and x.plan ->> 'channel' in ('call', 'both')
       and coalesce(x.plan -> 'window' ->> 'date', '') <= to_char(v_local, 'YYYY-MM-DD')
       and v_minute >= greatest(600, coalesce((x.plan -> 'window' ->> 'from_minute')::integer, 600)) and v_minute < least(1260, coalesce((x.plan -> 'window' ->> 'to_minute')::integer, 1260))
       and exists (select 1 from public.task_contacts c where c.task_id = x.id and c.status = 'waiting')
     order by x.approved_at, x.id for update of x skip locked
  loop
    exit when jsonb_array_length(v_out) >= p_limit;
    continue when not app.outreach_in_hours(t.tenant_id, v_now);
    continue when app.task_is_school(t.tenant_id);   -- a school makes no sales calls, and every list call is one to the gate
    -- one person at a time in a workspace: no other list call is open, in this pass or before it
    continue when exists (select 1 from public.task_contacts c join public.tasks y on y.id = c.task_id where c.tenant_id = t.tenant_id and c.status = 'in_progress' and y.plan ->> 'channel' in ('call', 'both'));
    -- a refusal about the moment or the workspace is not asked again every minute
    continue when exists (select 1 from public.phone_calls p where p.tenant_id = t.tenant_id and p.task_id = t.id and p.state = 'refused' and p.created_at > v_now - interval '30 minutes'
                             and p.refuse_reason not in ('no_proof_of_request', 'enquiry_too_old', 'weekly_limit', 'prospect_no_ai_call', 'suppressed', 'erased_or_archived', 'no_consent', 'dnd', 'dnd_unknown', 'bad_number'));
    continue when app.calls_used_today(t.tenant_id) >= app.calls_limit_of(t.tenant_id);
    continue when v_cap is not null and (select count(*) from public.phone_calls p where p.tenant_id = t.tenant_id and p.direction = 'outbound' and p.state <> 'refused' and not p.simulated and p.created_at >= v_day) >= v_cap;
    if t.cap_paise is not null and t.spent_paise >= t.cap_paise then
      update public.tasks set status = 'paused', pause_reason = 'cap' where id = t.id;
      continue;
    end if;
    v_row := null;
    for r in
      select c.id, c.contact_id, c.lead_id, k.full_name, k.phone, k.phone_consent, k.suppressed_at, k.erased_at, k.archived_at
        from public.task_contacts c join public.contacts k on k.id = c.contact_id where c.task_id = t.id and c.status = 'waiting' order by c.seq for update of c skip locked
    loop
      v_why := case when r.erased_at is not null then 'erased' when r.archived_at is not null then 'archived' when r.suppressed_at is not null then 'suppressed' when coalesce(r.phone, '') = '' then 'no_phone'
                    when r.phone_consent = 'withdrawn' then 'opted_out' when r.phone_consent <> 'granted' then 'no_consent' end;
      if v_why is not null then
        update public.task_contacts set status = 'skipped', skip_reason = v_why, finished_at = v_now where id = r.id;
        continue;
      end if;
      v_row := r.id;
      exit;
    end loop;
    if v_row is null then
      if not exists (select 1 from public.task_contacts c where c.task_id = t.id and c.status in ('waiting', 'in_progress')) then
        update public.tasks set status = 'done', pause_reason = null, finished_at = v_now where id = t.id;
        perform app.write_audit_event(t.tenant_id, 'task.done', 'task', t.id, null, app.task_counts(t.id));
      end if;
      continue;
    end if;
    update public.task_contacts set status = 'in_progress', claimed_at = v_now, attempts = attempts + 1 where id = v_row;
    update public.tasks set status = 'running' where id = t.id and status = 'approved';
    v_out := v_out || jsonb_build_array(jsonb_build_object('tenant_id', t.tenant_id, 'tenant_name', (select n.name from public.tenants n where n.id = t.tenant_id), 'task_id', t.id, 'row_id', v_row, 'contact_id', r.contact_id, 'lead_id', r.lead_id,
      'name', r.full_name, 'phone', r.phone, 'language', t.language, 'template', t.template, 'goal', t.plan ->> 'goal', 'person_notes', t.plan ->> 'person_notes', 'questions', coalesce(t.plan -> 'questions', '[]'::jsonb), 'employee_id', t.ai_employee_id));
  end loop;
  return v_out;
end $$;
revoke all on function public.scheduler_task_calls_claim(integer) from public, anon;
grant execute on function public.scheduler_task_calls_claim(integer) to authenticated;

-- the call was not even tried (the AI employee is off duty): the person waits, and no try is counted
create function public.scheduler_task_call_release(p_row_id uuid) returns boolean language plpgsql security definer set search_path = '' as
$$
declare v_n integer;
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.task_error('deny');
  end if;
  update public.task_contacts c set status = 'waiting', claimed_at = null, attempts = greatest(0, c.attempts - 1)
   where c.id = p_row_id and c.status = 'in_progress' and not exists (select 1 from public.phone_calls q where q.task_id = c.task_id and q.contact_id = c.contact_id and q.task_collected_at is null);
  get diagnostics v_n = row_count;
  return v_n = 1;
end $$;
revoke all on function public.scheduler_task_call_release(uuid) from public, anon;
grant execute on function public.scheduler_task_call_release(uuid) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ 3. what came of the calls
create function app.task_settle(p_task uuid) returns void language plpgsql security definer set search_path = '' as
$$
declare t public.tasks;
begin
  select * into t from public.tasks x where x.id = p_task for update;
  if t.status in ('running', 'paused') and not exists (select 1 from public.task_contacts c where c.task_id = t.id and c.status in ('waiting', 'in_progress')) then
    update public.tasks set status = 'done', pause_reason = null, finished_at = app.outbox_now() where id = t.id;
    perform app.write_audit_event(t.tenant_id, 'task.done', 'task', t.id, null, app.task_counts(t.id));
  elsif t.status = 'running' and t.cap_paise is not null and t.spent_paise >= t.cap_paise then
    update public.tasks set status = 'paused', pause_reason = 'cap' where id = t.id;
  end if;
end $$;
revoke all on function app.task_settle(uuid) from public, anon, authenticated, service_role;

create function public.scheduler_task_calls_collect(p_limit integer default 20) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_now  timestamptz := app.outbox_now();
  v_n    integer := 0;
  v_back integer := 0;
  v_skip text;
  v_stat text;
  v_out  text;
  v_cost bigint;
  p      public.phone_calls;
  c      public.task_contacts;
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.task_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 100 then
    perform app.task_error('invalid');
  end if;
  for p in
    select * from public.phone_calls x
     where x.task_id is not null and x.direction = 'outbound' and x.task_collected_at is null and x.created_at > v_now - interval '3 days'
       and (x.state not in ('queued', 'ringing', 'in_progress') or x.created_at < v_now - interval '45 minutes')
     order by x.created_at limit p_limit for update skip locked
  loop
    select * into c from public.task_contacts x where x.tenant_id = p.tenant_id and x.task_id = p.task_id and x.contact_id = p.contact_id and x.status = 'in_progress' for update;
    if found then
      v_skip := null; v_out := null; v_cost := 0;
      if p.state = 'refused' then
        v_skip := case when p.refuse_reason in ('no_proof_of_request', 'enquiry_too_old', 'weekly_limit', 'prospect_no_ai_call', 'suppressed', 'no_consent') then p.refuse_reason
                       when p.refuse_reason in ('dnd', 'dnd_unknown') then 'suppressed' when p.refuse_reason = 'erased_or_archived' then 'archived' when p.refuse_reason = 'bad_number' then 'no_phone' end;
        if v_skip is null then   -- the moment or the workspace, not the person: they wait
          update public.task_contacts set status = 'waiting', claimed_at = null, attempts = greatest(0, attempts - 1) where id = c.id;
          update public.phone_calls set task_collected_at = now() where id = p.id;
          v_back := v_back + 1;
          continue;
        end if;
        v_stat := 'skipped';
      elsif p.state in ('no_answer', 'busy', 'voicemail') then
        v_stat := 'done'; v_out := 'no_answer';
      elsif p.state = 'completed' then
        v_stat := 'done'; v_out := coalesce(p.outcome, 'unclear');
      else
        v_stat := 'failed'; v_out := 'failed';
      end if;
      if p.state = 'completed' and not p.sandbox then
        v_cost := ceil(coalesce(p.duration_s, 0) / 30.0)::bigint * 250;   -- what the business pays: Rs 5 a minute in 30-second steps
      end if;
      update public.task_contacts set status = v_stat, skip_reason = v_skip, outcome = v_out,
             category = case when p.category in ('interested', 'visit_booked', 'order_likely', 'not_interested', 'wrong_number', 'too_costly', 'call_back_later') then p.category end,
             captured = coalesce(p.answers, p.captured), transcript = p.transcript, summary = left(p.summary, 600), simulated = false, cost_paise = v_cost, finished_at = v_now
       where id = c.id;
      update public.tasks set spent_paise = spent_paise + v_cost where id = c.task_id;
      perform app.task_settle(c.task_id);
      v_n := v_n + 1;
    end if;
    update public.phone_calls set task_collected_at = now() where id = p.id;
  end loop;
  -- a person taken for a call that was never written (the API stopped in between): back to waiting, and after three such tries it is a failed call
  for c in
    select x.* from public.task_contacts x join public.tasks t on t.id = x.task_id
     where x.status = 'in_progress' and x.claimed_at < v_now - interval '10 minutes' and t.approved_at is not null and t.plan ->> 'channel' in ('call', 'both')
       and not exists (select 1 from public.phone_calls q where q.task_id = x.task_id and q.contact_id = x.contact_id and q.task_collected_at is null)
     limit p_limit for update of x skip locked
  loop
    if c.attempts < 3 then
      update public.task_contacts set status = 'waiting', claimed_at = null where id = c.id;
      v_back := v_back + 1;
    else
      update public.task_contacts set status = 'failed', outcome = 'failed', simulated = false, finished_at = v_now where id = c.id;
      perform app.task_settle(c.task_id);
      v_n := v_n + 1;
    end if;
  end loop;
  return jsonb_build_object('collected', v_n, 'waiting_again', v_back);
end $$;
revoke all on function public.scheduler_task_calls_collect(integer) from public, anon;
grant execute on function public.scheduler_task_calls_collect(integer) to authenticated;
