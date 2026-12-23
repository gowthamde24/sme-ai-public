-- 23 Dec 2026, review of 20261231998770 (the gap between two of our own call starts), before its first release. That file is already pushed, so it is not edited.
--   * public.phone_call_start_reserve: a next start more than 15 seconds ahead cannot be real (the queue ends at 10 seconds and one start takes 2.2): the database's clock was set back. It counts as free now, or no call
--     could start until the clock caught up.
--   * public.phone_call_not_dialled(tenant, call, reason): a call whose row was written but which was never dialled (its start time passed while the row was being written). It becomes a REFUSED row, never a failed one:
--       reason given  the rules, asked again, said no: the row keeps its person, and the sweeps treat it like any other refusal;
--       reason null   no start time was free: the row lets go of its list and its speed-to-lead item, so the person waits again with no try counted, the list is not held for half an hour, and the row is not one of the
--                     person's calls of the week.
--     Only a waiting outbound row the phone company never took changes. Only the account that wrote the row closes it (the phone server for a list or a rule, the
--     person who pressed the button for their own call): nobody else may take a call off its list, or its person could be called twice.
-- Additive. Way back: deploy the previous API first, then `drop function public.phone_call_not_dialled(uuid, uuid, text);`; phone_call_start_reserve can stay, or goes with 20261231998770.

create or replace function public.phone_call_start_reserve() returns integer language plpgsql security definer set search_path = '' as
$$
declare
  v_start timestamptz;
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  -- two callers at once: the second waits for this one row for the moment the first needs, then counts from what the first wrote
  update ops.call_start_gap g
     set next_start = case when g.next_start > clock_timestamp() + interval '15 seconds' then clock_timestamp() else greatest(g.next_start, clock_timestamp()) end + interval '2200 milliseconds'
   where g.only_row and (g.next_start <= clock_timestamp() + interval '10 seconds' or g.next_start > clock_timestamp() + interval '15 seconds')
  returning g.next_start - interval '2200 milliseconds' into v_start;
  if v_start is null then
    return null;
  end if;
  return greatest(0, ceil(extract(epoch from (v_start - clock_timestamp())) * 1000))::integer;
end $$;

create function public.phone_call_not_dialled(p_tenant_id uuid, p_call_id uuid, p_reason text default null) returns boolean language plpgsql security definer set search_path = '' as
$$
declare
  c public.phone_calls;
begin
  if not app.phone_may_write(p_tenant_id) then
    perform app.phone_error('deny');
  end if;
  select * into c from public.phone_calls x where x.tenant_id = p_tenant_id and x.id = p_call_id for update;
  if not found then
    perform app.phone_error('reference');
  end if;
  if c.created_by is distinct from auth.uid() then
    perform app.phone_error('deny');
  end if;
  if c.direction <> 'outbound' or c.state <> 'queued' or c.provider_call_sid is not null then
    return false;   -- it ended in the meantime (the Owner cancelled it), or the phone company has it
  end if;
  begin
    update public.phone_calls
       set state = 'refused', refuse_reason = coalesce(p_reason, 'too_many_calls'), ended_at = app.outbox_now(),
           task_id = case when p_reason is null then null else task_id end, outreach_item_id = case when p_reason is null then null else outreach_item_id end
     where id = c.id;
  exception when check_violation then
    perform app.phone_error('invalid');
  end;
  return true;
end $$;
comment on function public.phone_call_not_dialled(uuid, uuid, text) is 'A call whose row was written but which was never dialled becomes a refused row; without a reason it also lets go of its list and its item, so the person waits again. Only the account that wrote the row.';
revoke all on function public.phone_call_not_dialled(uuid, uuid, text) from public, anon;
grant execute on function public.phone_call_not_dialled(uuid, uuid, text) to authenticated;
