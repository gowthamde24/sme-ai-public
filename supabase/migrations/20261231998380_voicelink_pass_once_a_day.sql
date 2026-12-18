-- The worker's VoiceLink renewal pass runs ONCE A DAY, kept in the database (18 Dec 2026).
-- The production worker is a job started with --once every minute, so the in-memory "done today" mark of the renewal pass did not survive from one start to the next:
-- with VOICELINK_RENEWALS=alert it read VoiceLink's login, wallet and renewal list about every minute. One row per kind and day is claimed here before the pass reads anything.
-- Functions and one small table only; nothing is changed or deleted. Scheduler account only. Way back: leave the table and function unused (the worker then keeps its old, in-memory mark).

create table ops.voicelink_passes (
  kind       text not null check (kind in ('renewals')),
  pass_on    date not null default (now() at time zone 'Asia/Kolkata')::date,
  claimed_at timestamptz not null default now(),
  primary key (kind, pass_on)
);
comment on table ops.voicelink_passes is 'Which daily VoiceLink pass the worker has already started today (India date); one row per kind and day, no personal data.';
alter table ops.voicelink_passes enable row level security;
alter table ops.voicelink_passes force row level security;
revoke all on ops.voicelink_passes from public, anon, authenticated, service_role;

-- true for the first caller of the day for this kind (that caller does the pass), false for every later one
create function public.scheduler_voicelink_pass_claim(p_kind text) returns boolean
language plpgsql security definer set search_path = '' as
$$
declare v_rows integer;
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_kind is null or p_kind not in ('renewals') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  insert into ops.voicelink_passes (kind) values (p_kind) on conflict (kind, pass_on) do nothing;
  get diagnostics v_rows = row_count;
  return v_rows = 1;
end $$;
revoke all on function public.scheduler_voicelink_pass_claim(text) from public, anon;
grant execute on function public.scheduler_voicelink_pass_claim(text) to authenticated;
