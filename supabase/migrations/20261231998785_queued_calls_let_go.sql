-- 23 Dec 2026: nobody on a call list is blocked or closed by a fault that is ours. Two new functions for the scheduler account, and one more condition in scheduler_task_calls_claim.
--
-- 1. public.phone_calls_let_go_queued() -> how many. The API writes the call's row, then dials. When the process died in between, or the row could not be closed, it stayed `queued`: call_facts counts it as an open call of that contact
--    without an age limit, so the contact was refused as already_calling for ever, and a list met the same person again and again. The worker now asks this every tick, next to phone_calls_close_orphans (ringing and in_progress).
--    Let go are only outgoing rows, still queued, with NO id of the phone company, never answered, no sign of life, not simulated, older than 15 minutes. That is longer than the longest wait between writing the row and the dial: a new
--    start time after the write is not begun later than 2 minutes (app/telephony/plivo_outbound.py SECOND_WAIT_S) and one round of it, the dial included, stays under 6.
--    The row becomes `refused` with the word the API uses for a call it did not dial (too_many_calls), so it is no call of the day or the week. When its result was not collected yet it also lets go of its list and its speed-to-lead item,
--    and the person of the list waits again with no try counted. A row with a provider id is never touched. Rows that are stuck today are healed by the first tick.
--    What it cannot know: a call the phone company took of which nothing could be written (the API tries three times) and neither an answer nor a hang-up was heard for 15 minutes looks the same.
-- 2. public.scheduler_task_call_to_end(row): as scheduler_task_call_release (the person waits again, no try counted), and they go to the END of their list. For a person whose facts cannot be read again and again: the claim takes the first
--    person who waits, so they would hold the people behind them. They also rest for 30 minutes (claimed_at stays set while they wait; every other way back to waiting clears it).
-- 3. public.scheduler_task_calls_claim(limit): the body of 20261231998580 and one condition, twice: a waiting person who rests is not taken, and a list where everybody who waits rests is passed over, so the next list of the business gets its
--    turn (one person at a time in a business: such a list would be taken at every pass). Whether a list is FINISHED is asked without it: a list with a resting person stays open.
--
-- Way back: deploy the previous API and worker, run the body of scheduler_task_calls_claim in 20261231998580 again as `create or replace`, then `drop function public.phone_calls_let_go_queued(); drop function public.scheduler_task_call_to_end(uuid);`. Rows already let go stay so.

create function public.phone_calls_let_go_queued() returns integer language plpgsql security definer set search_path = '' as
$$
declare
  v_let integer := 0;
  q public.phone_calls;
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  for q in
    select * from public.phone_calls c
     where c.direction = 'outbound' and c.state = 'queued' and c.provider_call_sid is null and c.answered_at is null and c.heartbeat_at is null and not c.simulated
       and c.created_at < now() - interval '15 minutes'
     order by c.created_at limit 200 for update skip locked
  loop
    update public.phone_calls
       set state = 'refused', refuse_reason = 'too_many_calls', ended_at = now(),
           task_id = case when q.task_collected_at is null then null else task_id end, outreach_item_id = case when q.outreach_collected_at is null then null else outreach_item_id end
     where id = q.id;
    if q.task_id is not null and q.task_collected_at is null then
      update public.task_contacts t set status = 'waiting', claimed_at = null, attempts = greatest(0, t.attempts - 1)
       where t.tenant_id = q.tenant_id and t.task_id = q.task_id and t.contact_id = q.contact_id and t.status = 'in_progress'
         and not exists (select 1 from public.phone_calls o where o.task_id = q.task_id and o.contact_id = q.contact_id and o.task_collected_at is null);   -- (another call of theirs is open: that one decides)
    end if;
    v_let := v_let + 1;
  end loop;
  return v_let;
end $$;
comment on function public.phone_calls_let_go_queued() is 'Outgoing calls that were written and never dialled (queued, no provider id, older than 15 minutes) are let go: their person waits again. The scheduler account only; returns how many.';
revoke all on function public.phone_calls_let_go_queued() from public, anon;
grant execute on function public.phone_calls_let_go_queued() to authenticated;

create function public.scheduler_task_call_to_end(p_row_id uuid) returns boolean language plpgsql security definer set search_path = '' as
$$
begin
  if not public.scheduler_task_call_release(p_row_id) then   -- (it asks who calls; a person with an open call is never put back)
    return false;
  end if;
  update public.task_contacts set seq = default, claimed_at = app.outbox_now() where id = p_row_id;   -- the next number of the identity: behind everybody; and the time their rest began
  return true;
end $$;
comment on function public.scheduler_task_call_to_end(uuid) is 'A person taken for a list call waits again with no try counted, at the end of their list, and is not taken for 30 minutes. The scheduler account only.';
revoke all on function public.scheduler_task_call_to_end(uuid) from public, anon;
grant execute on function public.scheduler_task_call_to_end(uuid) to authenticated;

create or replace function public.scheduler_task_calls_claim(p_limit integer default 5) returns jsonb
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
       and exists (select 1 from public.task_contacts c where c.task_id = x.id and c.status = 'waiting' and (c.claimed_at is null or c.claimed_at < v_now - interval '30 minutes'))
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
        from public.task_contacts c join public.contacts k on k.id = c.contact_id where c.task_id = t.id and c.status = 'waiting'
         and (c.claimed_at is null or c.claimed_at < v_now - interval '30 minutes') order by c.seq for update of c skip locked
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
comment on function public.scheduler_task_calls_claim(integer) is 'The next person of each approved call list, one at a time per business; a person put back by scheduler_task_call_to_end rests for 30 minutes. The scheduler account only.';
revoke all on function public.scheduler_task_calls_claim(integer) from public, anon;
grant execute on function public.scheduler_task_calls_claim(integer) to authenticated;
