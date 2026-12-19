-- The worker's VoiceLink CHANNEL pass runs at most once every 15 minutes, kept in the database (19 Dec 2026). The production worker is a job started every minute, so without this the
-- channel pass would read VoiceLink's free channels with our reseller login about 1,440 times a day (the same fault the renewal pass had; fixed by 998380). One row per kind and time slot is
-- claimed before the pass reads anything; a database that cannot be asked means no pass (the worker fails closed).
-- One small table and one scheduler-only function; nothing is changed or deleted except this table's own rows older than two days. Way back: leave both unused.

create table ops.voicelink_slots (
  kind       text not null check (kind in ('channels')),
  slot_start timestamptz not null,
  claimed_at timestamptz not null default now(),
  primary key (kind, slot_start)
);
comment on table ops.voicelink_slots is 'Which VoiceLink pass the worker already started in a time slot (for example every 15 minutes); one row per kind and slot, no personal data; rows older than two days are removed.';
alter table ops.voicelink_slots enable row level security;
alter table ops.voicelink_slots force row level security;
revoke all on ops.voicelink_slots from public, anon, authenticated, service_role;

-- true for the first caller in the current slot of p_minutes for this kind (that caller does the pass), false for every later one in the same slot
create function public.scheduler_voicelink_slot_claim(p_kind text, p_minutes integer) returns boolean
language plpgsql security definer set search_path = '' as
$$
declare
  v_rows integer;
  v_slot timestamptz;
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_kind is null or p_kind not in ('channels') or p_minutes is null or p_minutes not between 1 and 1440 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_slot := to_timestamp(floor(extract(epoch from now()) / (p_minutes * 60)) * (p_minutes * 60));
  insert into ops.voicelink_slots (kind, slot_start) values (p_kind, v_slot) on conflict (kind, slot_start) do nothing;
  get diagnostics v_rows = row_count;
  delete from ops.voicelink_slots where kind = p_kind and slot_start < now() - interval '2 days';
  return v_rows = 1;
end $$;
revoke all on function public.scheduler_voicelink_slot_claim(text, integer) from public, anon;
grant execute on function public.scheduler_voicelink_slot_claim(text, integer) to authenticated;
