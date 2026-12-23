-- 23 Dec 2026, a call that was written and never dialled must not hold its person for ever. The API writes the call's row, then dials. When the process died in between, or the row could not be closed, it stayed `queued`:
--   call_facts counts it as an open call of that contact without an age limit, so the contact was refused as already_calling for ever, and a list met the same person again and again.
-- public.phone_calls_close_orphans (the worker, every tick) now also lets such rows go: outgoing, still queued, NO id of the phone company, never answered, no sign of life, not simulated, older than 15 minutes. That is longer than the
--   longest wait between writing the row and the dial: a new start time after the write is not begun later than 2 minutes (app/telephony/plivo_outbound.py SECOND_WAIT_S) and one round of it, the dial included, stays under 6.
--   The row becomes `refused` with the word the API uses for a call it did not dial (too_many_calls), so it is no call of the day or the week. When its result was not collected yet it also lets go of its list and its speed-to-lead item,
--   and the person of the list waits again with no try counted. A row with a provider id is never touched here. Rows that are stuck today are healed by the first tick.
-- What it cannot know: a call the phone company took whose id could never be written, and of which no answer and no hang-up was heard for 15 minutes, looks the same (the API tries three times to write the id).
-- Additive: one function, same name and arguments. Way back: run again the `create or replace function public.phone_calls_close_orphans` of 20261231650000_demo_live_call.sql. Rows already let go stay so.

create or replace function public.phone_calls_close_orphans(p_stale_seconds integer default 240) returns integer
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_n integer;
  v_sim integer;
  v_let integer := 0;
  q public.phone_calls;
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  if p_stale_seconds is null or p_stale_seconds not between 60 and 900 then
    perform app.phone_error('invalid');
  end if;
  with closed as (
    update public.phone_calls c
       set state = 'failed', ended_at = now(), end_reason = 'error', outcome = 'failed',
           duration_s = greatest(0, extract(epoch from now() - coalesce(c.answered_at, c.created_at))::integer)
     where c.state in ('ringing', 'in_progress') and not (c.simulated and c.sandbox)
       and (coalesce(c.heartbeat_at, c.answered_at, c.created_at) < now() - make_interval(secs => p_stale_seconds) or c.created_at < now() - interval '15 minutes')
    returning 1)
  select count(*) into v_n from closed;
  with closed as (
    update public.phone_calls c
       set state = 'completed', ended_at = now(), end_reason = 'goodbye', outcome = 'unclear', summary = 'A simulated demo call: nobody was called.',
           duration_s = greatest(1, extract(epoch from now() - coalesce(c.answered_at, c.created_at))::integer)
     where c.state = 'in_progress' and c.simulated and c.sandbox and c.created_at < now() - interval '15 minutes'
    returning 1)
  select count(*) into v_sim from closed;
  -- written, never dialled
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
  return v_n + v_sim + v_let;
end;
$$;
