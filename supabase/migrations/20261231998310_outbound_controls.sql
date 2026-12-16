-- 16 Dec 2026 (owner: inbound AND outbound calls are part of launch): the controls staff need when real outbound starts.
--   * ops.outbound_controls: ONE row. `paused` is the instant pause (staff owner, no deploy): every live outbound call is refused with the closed word `outbound_paused_by_staff` while it is true. The row is read by
--     public.call_facts for every live call, and a missing or unreadable answer counts as paused (the API treats anything but an explicit false as paused). `daily_cap_default` is the platform default for the number of
--     outbound calls a workspace may place per day (launch week: a small number; null = NO platform cap, which staff set on purpose with a reason and the staff log keeps it); public.call_facts hands it to the gate as `daily_cap`. The cap counts every real outbound call row of the workspace today (India day), the Owner's own test calls and Lead Desk calls included. A `daily_cap` that is missing from the facts altogether (an old call_facts) is NOT 'no cap': the API then applies the built-in default of 20.
--   * public.admin_outbound_state(): owner, support, finance: the pause, the cap, today's placed, refused and answered outbound calls (India day), the refusals by closed reason, the abandoned-call rate of 24 hours,
--     the workspaces paused by complaints, and the workspaces that could place real outbound (own verified number and the accepted usage statement).
--   * public.admin_outbound_pause(paused, reason) and public.admin_outbound_limits_set(daily_cap_default, reason): staff OWNER only; each change writes one staff-log row.
--   * the call row may hold the new refusal word; the staff log knows two new action words.
-- Additive. Way back: set paused to false; the functions can stay; `drop function public.admin_outbound_state(), public.admin_outbound_pause(boolean, text), public.admin_outbound_limits_set(integer, text)` and
-- `drop table ops.outbound_controls` after restoring call_facts (its patch is one exact text).

create table ops.outbound_controls (
  id                boolean primary key default true check (id),
  paused            boolean not null default false,
  paused_reason     text check (paused_reason is null or (char_length(paused_reason) between 3 and 300 and app.text_is_clean(paused_reason))),
  paused_by         uuid,
  paused_at         timestamptz,
  daily_cap_default integer check (daily_cap_default is null or daily_cap_default between 1 and 10000),
  updated_at        timestamptz not null default now()
);
insert into ops.outbound_controls (id, paused, daily_cap_default) values (true, false, 20);   -- launch week: 20 outbound calls per workspace per day until staff change it
comment on table ops.outbound_controls is 'One row of platform controls for real outbound calls: the instant staff pause and the default daily cap per workspace. No customer data.';
comment on column ops.outbound_controls.paused_reason is 'SAFE: a reason typed by staff (checked by app.text_is_clean). CLEAN-EXEMPT: length CHECK and text check';
comment on column ops.outbound_controls.paused_by is 'SAFE: the staff user. CLEAN-EXEMPT: a uuid';
alter table ops.outbound_controls enable row level security;
alter table ops.outbound_controls force row level security;
revoke all on ops.outbound_controls from public, anon, authenticated, service_role;

-- the staff log knows the two new actions
do $do$
declare v_def text; v_name text;
begin
  select c.conname, pg_get_constraintdef(c.oid) into strict v_name, v_def from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%analysis%';
  if position('outbound_pause' in v_def) > 0 then
    return;
  end if;
  execute format('alter table admin.audit drop constraint %I', v_name);
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''analysis''::text', '''analysis''::text, ''outbound_pause''::text, ''outbound_limits''::text');
end $do$;

-- the call row may hold the new refusal word
do $patch$
declare r record;
begin
  for r in select c.conname, pg_get_constraintdef(c.oid) d from pg_constraint c where c.conrelid = 'public.phone_calls'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%complaints_pause%' loop
    if position($q$'outbound_paused_by_staff'$q$ in r.d) = 0 then
      execute format('alter table public.phone_calls drop constraint %I', r.conname);
      execute format('alter table public.phone_calls add constraint %I %s', r.conname, replace(r.d, $q$'complaints_pause'$q$, $q$'complaints_pause', 'outbound_paused_by_staff'$q$));
    end if;
  end loop;
end $patch$;

-- the facts of a call carry the pause and the platform's daily cap
do $patch$
declare
  v_def text := pg_get_functiondef('public.call_facts(uuid,uuid,text)'::regprocedure);
  v_old text := $q$'logged_complaints_10d', app.call_complaints_count(p_tenant_id, 10),$q$;
  v_new text := $q$'logged_complaints_10d', app.call_complaints_count(p_tenant_id, 10),
    'platform_paused', (select o.paused from ops.outbound_controls o limit 1),
    'daily_cap', (select o.daily_cap_default from ops.outbound_controls o limit 1),$q$;
begin
  if position('platform_paused' in v_def) > 0 then
    return;
  end if;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'call_facts has changed: the outbound-controls patch no longer fits';
  end if;
  execute replace(v_def, v_old, v_new);
end $patch$;

create function public.admin_outbound_state() returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  v_day   timestamptz := date_trunc('day', app.outbox_now() at time zone 'Asia/Kolkata') at time zone 'Asia/Kolkata';
  c       ops.outbound_controls;
  v_aband jsonb;
  v_found boolean;
begin
  perform admin.staff_check(array['owner', 'support', 'finance']);
  select * into c from ops.outbound_controls;
  v_found := found;
  v_aband := app.abandoned_call_stats(null, 24);   -- the numbers only (public.admin_abandoned_calls would write one staff-log row on every look at this screen)
  return jsonb_build_object(
    'controls_missing', not v_found,   -- the one row of controls is gone: calls are refused as paused and the screen says so
    'paused', coalesce(c.paused, true), 'paused_reason', c.paused_reason, 'paused_at', c.paused_at, 'daily_cap_default', c.daily_cap_default,
    'calls_today', jsonb_build_object(
      'placed',   (select count(*) from public.phone_calls p where p.direction = 'outbound' and not p.simulated and p.state <> 'refused' and p.created_at >= v_day),
      'refused',  (select count(*) from public.phone_calls p where p.direction = 'outbound' and not p.simulated and p.state = 'refused' and p.created_at >= v_day),
      'answered', (select count(*) from public.phone_calls p where p.direction = 'outbound' and not p.simulated and p.state in ('in_progress', 'completed') and p.created_at >= v_day)),
    'refusals_by_reason', coalesce((select jsonb_object_agg(x.refuse_reason, x.n) from (select p.refuse_reason, count(*) n from public.phone_calls p
                                     where p.direction = 'outbound' and not p.simulated and p.state = 'refused' and p.created_at >= v_day group by p.refuse_reason) x), '{}'::jsonb),
    'abandoned_rate_24h', case when (v_aband ->> 'answered')::int = 0 then 0 else round(100.0 * (v_aband ->> 'abandoned')::int / (v_aband ->> 'answered')::int, 1) end,
    'complaints_paused_workspaces', (select count(*) from public.tenants t where t.archived_at is null and (app.outbound_complaints(t.id, 10) >= 2 or app.call_complaints_count(t.id, 10) >= 5)),
    'workspaces_with_outbound_on', (select count(*) from public.tenants t where t.archived_at is null
                                     and exists (select 1 from telephony.business_clients b where b.tenant_id = t.id and b.state = 'verified')
                                     and exists (select 1 from telephony.number_usage_acks a where a.tenant_id = t.id)));
end $$;

create function public.admin_outbound_pause(p_paused boolean, p_reason text) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_text  text := nullif(btrim(coalesce(p_reason, '')), '');
begin
  v_staff := admin.staff_check(array['owner']);
  if p_paused is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  if v_text is null or char_length(v_text) not between 3 and 300 or not app.text_is_clean(v_text) then
    raise exception 'a reason is required' using errcode = 'SM946';
  end if;
  update ops.outbound_controls set paused = p_paused, paused_reason = case when p_paused then v_text else null end, paused_by = case when p_paused then v_staff.user_id else null end,
         paused_at = case when p_paused then now() else null end, updated_at = now();
  if not found then
    raise exception 'the outbound controls row is missing' using errcode = '23503';   -- never report success for a change that changed nothing
  end if;
  perform admin.log(v_staff.user_id, 'outbound_pause', null, null, 'other', (case when p_paused then 'Paused: ' else 'Resumed: ' end) || v_text, 'business', 'outbound', false);
  return jsonb_build_object('paused', p_paused);
end $$;

create function public.admin_outbound_limits_set(p_daily_cap_default integer, p_reason text) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_text  text := nullif(btrim(coalesce(p_reason, '')), '');
begin
  v_staff := admin.staff_check(array['owner']);
  if p_daily_cap_default is not null and p_daily_cap_default not between 1 and 10000 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  if v_text is null or char_length(v_text) not between 3 and 300 or not app.text_is_clean(v_text) then
    raise exception 'a reason is required' using errcode = 'SM946';
  end if;
  update ops.outbound_controls set daily_cap_default = p_daily_cap_default, updated_at = now();
  if not found then
    raise exception 'the outbound controls row is missing' using errcode = '23503';
  end if;
  perform admin.log(v_staff.user_id, 'outbound_limits', null, null, 'other', 'Daily cap per workspace ' || coalesce(p_daily_cap_default::text, 'none') || ': ' || v_text, 'business', 'outbound', false);
  return jsonb_build_object('daily_cap_default', p_daily_cap_default);
end $$;

revoke all on function public.admin_outbound_state(), public.admin_outbound_pause(boolean, text), public.admin_outbound_limits_set(integer, text) from public, anon;
grant execute on function public.admin_outbound_state(), public.admin_outbound_pause(boolean, text), public.admin_outbound_limits_set(integer, text) to authenticated;
