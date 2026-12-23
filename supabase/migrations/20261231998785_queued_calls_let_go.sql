-- 23 Dec 2026: nobody on a call list is blocked or closed by a fault that is ours. Two new functions for the scheduler account; nothing that exists changes.
--
-- 1. public.phone_calls_let_go_queued() -> how many. The API writes the call's row, then dials. When the process died in between, or the row could not be closed, it stayed `queued`: call_facts counts it as an open call of that contact
--    without an age limit, so the contact was refused as already_calling for ever, and a list met the same person again and again. The worker now asks this every tick, next to phone_calls_close_orphans (ringing and in_progress).
--    Let go are only outgoing rows, still queued, with NO id of the phone company, never answered, no sign of life, not simulated, older than 15 minutes. That is longer than the longest wait between writing the row and the dial: a new
--    start time after the write is not begun later than 2 minutes (app/telephony/plivo_outbound.py SECOND_WAIT_S) and one round of it, the dial included, stays under 6.
--    The row becomes `refused` with the word the API uses for a call it did not dial (too_many_calls), so it is no call of the day or the week. When its result was not collected yet it also lets go of its list and its speed-to-lead item,
--    and the person of the list waits again with no try counted. A row with a provider id is never touched. Rows that are stuck today are healed by the first tick.
--    What it cannot know: a call the phone company took of which nothing could be written (the API tries three times) and neither an answer nor a hang-up was heard for 15 minutes looks the same.
-- 2. public.scheduler_task_call_to_end(row): as scheduler_task_call_release (the person waits again, no try counted), and they go to the END of their list. For a person whose facts cannot be read again and again: the claim takes the first
--    person who waits, so they would hold the people behind them.
--
-- Way back: deploy the previous API and worker, then `drop function public.phone_calls_let_go_queued(); drop function public.scheduler_task_call_to_end(uuid);`. Rows already let go stay so.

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
  update public.task_contacts set seq = default where id = p_row_id;   -- the next number of the identity: behind everybody
  return true;
end $$;
comment on function public.scheduler_task_call_to_end(uuid) is 'A person taken for a list call waits again with no try counted, at the end of their list. The scheduler account only.';
revoke all on function public.scheduler_task_call_to_end(uuid) from public, anon;
grant execute on function public.scheduler_task_call_to_end(uuid) to authenticated;
