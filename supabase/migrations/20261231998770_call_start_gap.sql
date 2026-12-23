-- 23 Dec 2026: at least 1.2 seconds between the starts of two of OUR OWN outbound calls, over the whole account. The phone company takes one new call a second ("CPS Limit 1 Exceeded", seen today); a second one inside that
-- second is lost. The API runs as several processes, so the next free start time lives here.
--   * ops.call_start_gap: ONE row, the next free start time. Nothing about a business, a person or a call.
--   * public.phone_call_start_reserve(): one short update takes the next free start time and answers how many milliseconds to wait for it (0 = now). The caller waits OUTSIDE the database: no lock and no transaction is held.
--     Null = the queue is already 10 seconds long: nothing is reserved and the call is not placed now. Only the phone server's own account may ask.
-- The start times are 2.2 seconds apart: 1.2 seconds are the promise and 1.0 second is what the caller may be late (it asks every rule again after waiting; app/telephony/call_start_gap.py LATE_OK_S). The two numbers belong together.
-- A process that dies after reserving costs the others one start time (2.2 seconds) and nothing else. The database's real clock is used (not app.outbox_now(), which tests pin).
-- Additive. Way back: deploy the API without the gap first, then `drop function public.phone_call_start_reserve(); drop table ops.call_start_gap;`.

create table ops.call_start_gap (
  only_row   boolean primary key default true check (only_row),
  next_start timestamptz not null default now()
);
insert into ops.call_start_gap default values;
comment on table ops.call_start_gap is 'Platform data (not tenant data): one row, the next free start time of an outbound call at the phone company. No personal data.';
alter table ops.call_start_gap enable row level security;
alter table ops.call_start_gap force row level security;
revoke all on ops.call_start_gap from public, anon, authenticated, service_role;

create function public.phone_call_start_reserve() returns integer language plpgsql security definer set search_path = '' as
$$
declare
  v_start timestamptz;
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  -- two callers at once: the second waits for this one row for the moment the first needs, then counts from what the first wrote
  update ops.call_start_gap g
     set next_start = greatest(g.next_start, clock_timestamp()) + interval '2200 milliseconds'
   where g.only_row and g.next_start <= clock_timestamp() + interval '10 seconds'
  returning g.next_start - interval '2200 milliseconds' into v_start;
  if v_start is null then
    return null;
  end if;
  return greatest(0, ceil(extract(epoch from (v_start - clock_timestamp())) * 1000))::integer;
end $$;
comment on function public.phone_call_start_reserve() is 'Takes the next free start time of an outbound call and answers the milliseconds to wait for it (null: the queue is too long, nothing was taken). Only the phone server''s own account.';
revoke all on function public.phone_call_start_reserve() from public, anon;
grant execute on function public.phone_call_start_reserve() to authenticated;
