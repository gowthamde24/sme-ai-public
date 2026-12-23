-- Free talking minutes in the browser, counted per person and for the whole platform (23 Dec 2026, before sign-up opens on 28 Dec).
-- The day's talking time was counted per workspace only (workspace.browser_voice_days), so one person with many workspaces could use the free minutes of each. The API now also adds what a talk in a FREE workspace used to:
--   ops.free_talk_people_days   one row per (person, India day): seconds
--   ops.free_talk_days          one row per India day: seconds of everybody together (its own row, so deleting a login does not lower it)
-- Both functions are for the server's own sign-in only (app.is_scheduler()): a person can neither read, lower nor fill a counter that decides about others. The limits themselves are settings of the API, not here.
-- The day is India's (app.browser_voice_today()), decided here. Each add is one statement per row that adds to what is there, so two servers at once lose nothing.
-- Both answer with the day they counted, so the API, whose clock is not this one, never takes yesterday's totals for today's.
-- Additive: no existing table or function changes. Way back: drop the two functions and the two tables (the API then goes on with the count in its own memory).
create table ops.free_talk_people_days (
  user_id    uuid not null references auth.users (id) on delete cascade,
  day        date not null,
  seconds    integer not null default 0 check (seconds >= 0),
  updated_at timestamptz not null default now(),
  primary key (user_id, day)
);
create index free_talk_people_days_day on ops.free_talk_people_days (day);
comment on table ops.free_talk_people_days is 'Seconds of free browser talking time per person and India day, over all their workspaces. Numbers only: no audio, no words, no workspace.';
alter table ops.free_talk_people_days enable row level security;
alter table ops.free_talk_people_days force row level security;
revoke all on ops.free_talk_people_days from public, anon, authenticated, service_role;

create table ops.free_talk_days (
  day        date primary key,
  seconds    bigint not null default 0 check (seconds >= 0),
  updated_at timestamptz not null default now()
);
comment on table ops.free_talk_days is 'Seconds of free browser talking time per India day, the whole platform together. No personal data.';
alter table ops.free_talk_days enable row level security;
alter table ops.free_talk_days force row level security;
revoke all on ops.free_talk_days from public, anon, authenticated, service_role;

create function public.scheduler_free_talk_get(p_user_id uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as
$$
declare
  v_day date := app.browser_voice_today();
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_user_id is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  return jsonb_build_object('day', v_day,
    'person_seconds', coalesce((select p.seconds from ops.free_talk_people_days p where p.user_id = p_user_id and p.day = v_day), 0),
    'platform_seconds', coalesce((select d.seconds from ops.free_talk_days d where d.day = v_day), 0));
end $$;
revoke all on function public.scheduler_free_talk_get(uuid) from public, anon;
grant execute on function public.scheduler_free_talk_get(uuid) to authenticated;

create function public.scheduler_free_talk_add(p_user_id uuid, p_seconds integer) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_day      date := app.browser_voice_today();
  v_person   integer;
  v_platform bigint;
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_user_id is null or p_seconds is null or p_seconds not between 1 and 600 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  insert into ops.free_talk_people_days as p (user_id, day, seconds, updated_at) values (p_user_id, v_day, p_seconds, now())
  on conflict (user_id, day) do update set seconds = p.seconds + excluded.seconds, updated_at = excluded.updated_at
  returning p.seconds into v_person;
  insert into ops.free_talk_days as d (day, seconds, updated_at) values (v_day, p_seconds, now())
  on conflict (day) do update set seconds = d.seconds + excluded.seconds, updated_at = excluded.updated_at
  returning d.seconds into v_platform;
  delete from ops.free_talk_people_days where day < v_day - 40;   -- as long as the workspaces' own days
  return jsonb_build_object('day', v_day, 'person_seconds', v_person, 'platform_seconds', v_platform);
end $$;
revoke all on function public.scheduler_free_talk_add(uuid, integer) from public, anon;
grant execute on function public.scheduler_free_talk_add(uuid, integer) to authenticated;
