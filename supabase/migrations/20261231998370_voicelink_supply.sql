-- The worker's VoiceLink supply (PR "Automatic VoiceLink renewals and channel supply", 18 Dec 2026). Three things the worker needs and cannot read or write today:
--   1. which businesses have WAITED for a free VoiceLink channel for more than N minutes (telephony.line_waits, written by the KYC start when the pool is empty): read-only, the job buys a channel when one is waiting
--      (the staff alert for a long wait is its own, `channel_wait_long`, in the routing PR's migration);
--   2. how many channels the job has bought today and this month, so a restart of the worker can never lift the caps (ops.channel_buys, one row per purchase, no personal data);
--   3. the alerts that come from VoiceLink-side facts (a number that will not renew by itself, a wallet that is too low, a purchase made): ops.voicelink_alerts, one row per kind and day, closed words only, raised by the scheduler
--      account only and shown to the staff by one `union all` row in admin.computed_alerts (kind `voicelink_supply`).
-- All are for the scheduler account only; nothing is deleted. Way back: drop the three functions and two tables, and restore computed_alerts without the row.
create table ops.channel_buys (
  id        bigint generated always as identity primary key,
  bought_at timestamptz not null default now(),
  channels  integer not null check (channels between 1 and 3)
);
comment on table ops.channel_buys is 'One row per channel purchase made by the worker (the caps are counted from here). No personal data.';
alter table ops.channel_buys enable row level security;
alter table ops.channel_buys force row level security;
revoke all on ops.channel_buys from public, anon, authenticated, service_role;

create function public.scheduler_line_waits_long(p_minutes integer default 15) returns jsonb
language plpgsql stable security definer set search_path = '' as
$$
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_minutes is null or p_minutes < 1 or p_minutes > 100000 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  return jsonb_build_object(
    'waiting', (select count(*) from telephony.line_waits),
    'long', coalesce((select jsonb_agg(w.tenant_id order by w.created_at) from telephony.line_waits w where w.created_at < now() - make_interval(mins => p_minutes)), '[]'::jsonb));
end $$;
revoke all on function public.scheduler_line_waits_long(integer) from public, anon;
grant execute on function public.scheduler_line_waits_long(integer) to authenticated;

create function public.scheduler_channel_buy_stats() returns jsonb
language plpgsql stable security definer set search_path = '' as
$$
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return jsonb_build_object(
    'today', (select count(*) from ops.channel_buys b where b.bought_at >= date_trunc('day', now())),
    'month_channels', coalesce((select sum(b.channels) from ops.channel_buys b where b.bought_at >= date_trunc('month', now())), 0));
end $$;
revoke all on function public.scheduler_channel_buy_stats() from public, anon;
grant execute on function public.scheduler_channel_buy_stats() to authenticated;

create function public.scheduler_channel_buy_note(p_channels integer) returns void
language plpgsql security definer set search_path = '' as
$$
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_channels is null or p_channels not between 1 and 3 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  insert into ops.channel_buys (channels) values (p_channels);
end $$;
revoke all on function public.scheduler_channel_buy_note(integer) from public, anon;
grant execute on function public.scheduler_channel_buy_note(integer) to authenticated;

create table ops.voicelink_alerts (
  id        bigint generated always as identity primary key,
  kind      text not null check (kind in ('auto_renew_off', 'expires_soon', 'wallet_short_10d', 'wallet_short_3d', 'wallet_short_next', 'read_failed', 'renew_unexpected', 'renew_too_dear', 'renew_wallet_low', 'renew_failed', 'renewed',
                                          'channels_bought', 'channels_refused', 'channels_capped', 'channels_unread')),
  title     text not null check (char_length(title) between 3 and 80),
  detail    text not null check (char_length(detail) between 3 and 300),
  severity  text not null default 'warn' check (severity in ('warn', 'over')),
  raised_on date not null default (now() at time zone 'Asia/Kolkata')::date,
  raised_at timestamptz not null default now(),
  unique (kind, raised_on)
);
comment on table ops.voicelink_alerts is 'A VoiceLink-side alert the worker raised (one row per kind and day; closed words and counts only, never a number, id or name).';
alter table ops.voicelink_alerts enable row level security;
alter table ops.voicelink_alerts force row level security;
revoke all on ops.voicelink_alerts from public, anon, authenticated, service_role;

create function public.scheduler_voicelink_alert_raise(p_kind text, p_title text, p_detail text, p_severity text default 'warn') returns boolean
language plpgsql security definer set search_path = '' as
$$
declare v_rows integer;
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_kind is null or p_title is null or p_detail is null or p_severity not in ('warn', 'over') or not app.text_is_clean(p_detail) or not app.text_is_clean(p_title) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  insert into ops.voicelink_alerts (kind, title, detail, severity) values (p_kind, p_title, p_detail, p_severity) on conflict (kind, raised_on) do nothing;
  get diagnostics v_rows = row_count;
  return v_rows = 1;
end $$;
revoke all on function public.scheduler_voicelink_alert_raise(text, text, text, text) from public, anon;
grant execute on function public.scheduler_voicelink_alert_raise(text, text, text, text) to authenticated;

-- the staff alert list: one row per kind raised in the last two days (the newest), appended just before the closing of the union
do $patch$
declare
  v_def text := pg_get_functiondef('admin.computed_alerts(text)'::regprocedure);
  v_old text := E'\n  ) x\n$function$';
  v_new text := E'\n    union all\n'
    || E'    select 9, jsonb_build_object(''id'', md5(''voicelink_supply:'' || a.kind)::uuid, ''kind'', ''voicelink_supply'', ''severity'', a.severity, ''title'', a.title, ''detail'', a.detail,\n'
    || E'             ''created_at'', a.raised_at, ''acknowledged'', false)\n'
    || E'      from (select distinct on (v.kind) v.kind, v.title, v.detail, v.severity, v.raised_at from ops.voicelink_alerts v where v.raised_at > app.outbox_now() - interval ''2 days'' order by v.kind, v.raised_at desc) a\n'
    || E'     where p_role in (''owner'', ''support'')\n  ) x\n$function$';
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'computed_alerts has changed: the VoiceLink supply row no longer fits';
  end if;
  execute replace(v_def, v_old, v_new);
end $patch$;
