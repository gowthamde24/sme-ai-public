-- 14 Dec 2026 (owner): ONE LAUNCH SWITCH. Everything is deployed hidden; on the day the owner presses one button and public sign-up opens.
-- The single source of truth is the row that already exists: signup.settings.open (default false). This migration adds
--   public.launch_state()          the cheap public read "is sign-up open?" -> {open: false} or {open: true, since}. Nothing else (no counts, no names). Callable by anyone (the website's button reads it every few seconds).
--   public.admin_launch_status()   what the console shows next to the button (owner and support): open since when and by whom, the waitlist count, the worker's last tick, the assistant's allow-list state,
--                                  the free start and its caps, the assistant's error rate in the last hour, the newest applied migration. Numbers and closed words only.
--   public.admin_launch_set(open, confirm, reason)   OWNER only; typed word LAUNCH to open and CLOSE to close; a reason; one audit row (launch_open / launch_close). Opening ALSO opens the assistant to every
--                                  workspace (agent_definitions.allowed_tenants = null; the old list is kept in signup.launch_state.previous_allowed): the owner's decision of 14 Dec, no per-customer approval.
--                                  Closing only closes sign-ups (people who signed up keep what they have); the emergency stop for the assistant stays the platform flag.
-- The authenticator code is asked at sign-in only (migration 998055); nothing more here. Additive only.
-- Way back after a launch: select public.admin_launch_set(false, 'CLOSE', ...) as the owner, or in the operator's hands: select app.operator_signup_set... (ops_signup_set(false)); to restore the old assistant list:
--   update public.agent_definitions set allowed_tenants = (select previous_allowed from signup.launch_state) where agent_name = 'assistant';

-- ------------------------------------------------------------------------------------------------------------------------------ the audit trail knows the actions
do $do$
declare v_def text; v_name text;
begin
  select c.conname, pg_get_constraintdef(c.oid) into strict v_name, v_def from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%analysis%';
  if position('launch_open' in v_def) > 0 then
    return;
  end if;
  execute format('alter table admin.audit drop constraint %I', v_name);
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''analysis''::text', '''analysis''::text, ''launch_open''::text, ''launch_close''::text');
end $do$;

-- ------------------------------------------------------------------------------------------------------------------------------ the launch record (one row)
create table signup.launch_state (
  only_row         boolean primary key default true check (only_row),
  opened_at        timestamptz,
  opened_by        uuid,
  closed_at        timestamptz,
  previous_allowed uuid[],
  assistant_opened boolean not null default false
);
insert into signup.launch_state (only_row) values (true);
alter table signup.launch_state enable row level security;
alter table signup.launch_state force row level security;
revoke all on signup.launch_state from public, anon, authenticated, service_role;
comment on column signup.launch_state.opened_by is 'PII: the staff member''s own id (never a customer)';

-- ------------------------------------------------------------------------------------------------------------------------------ the public read
create function public.launch_state() returns jsonb language sql stable security definer set search_path = '' as
$$ select case when coalesce((select s.open from signup.settings s), false)
               then jsonb_build_object('open', true, 'since', (select l.opened_at from signup.launch_state l))
               else jsonb_build_object('open', false) end $$;
revoke all on function public.launch_state() from public;
grant execute on function public.launch_state() to anon, authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ the console's read
create function public.admin_launch_status() returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff; s signup.settings; l signup.launch_state; h scheduler.heartbeat;
  v_runs integer; v_failed integer;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  select * into s from signup.settings;
  select * into l from signup.launch_state;
  select * into h from scheduler.heartbeat limit 1;
  select count(*), count(*) filter (where r.status in ('failed', 'killed')) into v_runs, v_failed from public.agent_runs r where r.created_at > now() - interval '1 hour';
  return jsonb_build_object(
    'open', s.open, 'opened_at', l.opened_at, 'opened_by', (select f.name from admin.staff f where f.user_id = l.opened_by), 'closed_at', l.closed_at,
    'waitlist_count', (select count(*) from privacy.waitlist_entries),
    'workspaces_created_24h', (select count(*) from public.tenants t where t.created_at > now() - interval '24 hours' and not t.demo),
    'worker_last_tick_at', h.last_tick_at, 'worker_interval_seconds', h.interval_seconds, 'worker_last_errors', h.last_errors,
    'agents_flag', coalesce((select f.enabled from public.platform_flags f where f.key = 'agents_enabled'), false),
    'assistant_flag', coalesce((select f.enabled from public.platform_flags f where f.key = 'assistant_enabled'), false),
    'assistant_open_to_all', (select d.allowed_tenants is null from public.agent_definitions d where d.agent_name = 'assistant'),
    'assistant_allowed_workspaces', (select coalesce(cardinality(d.allowed_tenants), 0) from public.agent_definitions d where d.agent_name = 'assistant'),
    'assistant_runs_last_hour', v_runs, 'assistant_failed_last_hour', v_failed,
    'assistant_succeeded_last_day', (select count(*) from public.agent_runs r where r.status = 'succeeded' and r.created_at > now() - interval '24 hours'),
    'free_start_paise', (select p.free_start_paise from pricing.settings p), 'free_start_daily_cap', s.trial_daily_cap, 'email_only_paise', s.email_only_paise,
    'email_only_daily_cap', s.email_only_daily_cap, 'phone_required', s.phone_required,
    'free_starts_today', (select count(*) from pricing.free_starts f where f.granted_at >= date_trunc('day', now())),
    'latest_migration', (select max(m.version) from supabase_migrations.schema_migrations m));
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ the button
create function public.admin_launch_set(p_open boolean, p_confirm text, p_reason_text text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff; v_text text; s signup.settings; l signup.launch_state; v_prev uuid[];
begin
  v_staff := admin.staff_check(array['owner']);
  if p_open is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason('other', p_reason_text);
  perform admin.act_confirm(p_confirm, case when p_open then 'LAUNCH' else 'CLOSE' end);
  select * into s from signup.settings for update;
  if s.open = p_open then
    raise exception 'nothing to change' using errcode = 'SM904';
  end if;
  update signup.settings set open = p_open, updated_at = now();
  if p_open then
    select d.allowed_tenants into v_prev from public.agent_definitions d where d.agent_name = 'assistant';
    update public.agent_definitions set allowed_tenants = null where agent_name = 'assistant';
    update signup.launch_state set opened_at = now(), opened_by = v_staff.user_id, closed_at = null, previous_allowed = coalesce(previous_allowed, v_prev), assistant_opened = true;
  else
    update signup.launch_state set closed_at = now();
  end if;
  perform admin.log(v_staff.user_id, case when p_open then 'launch_open' else 'launch_close' end, null, null, 'other', v_text, 'business', 'launch', false);
  return jsonb_build_object('open', p_open, 'assistant_open_to_all', (select d.allowed_tenants is null from public.agent_definitions d where d.agent_name = 'assistant'));
end $$;

do $grants$
declare f text;
begin
  foreach f in array array['public.admin_launch_status()', 'public.admin_launch_set(boolean, text, text)'] loop
    execute format('revoke all on function %s from public, anon', f);
    execute format('grant execute on function %s to authenticated', f);
  end loop;
end $grants$;
