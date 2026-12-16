-- 16 Dec 2026, two things in one migration.
-- (1) ALERT ACKNOWLEDGEMENTS FOR COMPUTED ALERTS. The staff list appends alerts that are computed on the spot (worker_stale, webhooks failing, refund notes, payments); they were never in admin.alerts, so
--     "Acknowledge" answered 404 and they could not be put aside. admin.alert_acks remembers an acknowledgement by the alert's own id for 24 hours; after that the alert shows again if it is still true.
-- (2) PROVIDER EXPIRY (planner, from VoiceLink's DID Management page): the mother's shop number and its VoiceLink client both EXPIRE on 31 Dec 2026, and nothing in our system knew. Now a provider line, number or client
-- carries its expiry date here, and the staff alerts list shows "expires in N days" from 14 days before (a warning) and from 7 days before or past due (over), per provider item, until the date is moved.
--   * ops.provider_expiries: the provider (voicelink, exotel, plivo, other), the kind (did, client, channel, other), a short label (our own number or client name; no customer data) and the date.
--   * app.operator_provider_expiry_set / app.operator_provider_expiry_remove: how the date is entered (the operator, from the database; no staff session) and moved when it is renewed. Not client-callable.
--   * admin.provider_expiry_alerts(role): the alert items, appended to public.admin_alerts_list for owner and support. The alert id carries the 14-day or the 7-day step, so acknowledging the first does not hide the second.
-- Additive. Way back: drop the two app functions, admin.provider_expiry_alerts (after restoring the alerts list without it) and ops.provider_expiries.

create table ops.provider_expiries (
  id         uuid primary key default gen_random_uuid(),
  provider   text not null check (provider in ('voicelink', 'exotel', 'plivo', 'other')),
  kind       text not null check (kind in ('did', 'client', 'channel', 'other')),
  label      text not null check (char_length(label) between 1 and 80 and label !~ '[<>]'),
  expires_on date not null,
  updated_at timestamptz not null default now(),
  unique (provider, kind, label)
);
comment on table ops.provider_expiries is 'When a provider line, number or client expires (staff alerts 14 and 7 days before). Our own numbers and provider client names only: no customer data.';
comment on column ops.provider_expiries.provider is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column ops.provider_expiries.kind is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column ops.provider_expiries.label is 'SAFE: our own number or the provider client name, typed by the operator. CLEAN-EXEMPT: length CHECK';
comment on column ops.provider_expiries.expires_on is 'SAFE: a date. CLEAN-EXEMPT: a date';
alter table ops.provider_expiries enable row level security;
alter table ops.provider_expiries force row level security;
revoke all on table ops.provider_expiries from public, anon, authenticated, service_role;

create function app.operator_provider_expiry_set(p_provider text, p_kind text, p_label text, p_expires_on date) returns uuid
language plpgsql security definer set search_path = '' as
$$
declare v_id uuid;
begin
  if p_provider is null or p_kind is null or p_label is null or btrim(p_label) = '' or p_expires_on is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  insert into ops.provider_expiries (provider, kind, label, expires_on) values (p_provider, p_kind, btrim(p_label), p_expires_on)
  on conflict (provider, kind, label) do update set expires_on = excluded.expires_on, updated_at = now()
  returning id into v_id;
  return v_id;
end $$;
revoke all on function app.operator_provider_expiry_set(text, text, text, date) from public, anon, authenticated, service_role;

create function app.operator_provider_expiry_remove(p_provider text, p_kind text, p_label text) returns boolean
language plpgsql security definer set search_path = '' as
$$
declare v_n integer;
begin
  delete from ops.provider_expiries where provider = p_provider and kind = p_kind and label = btrim(p_label);
  get diagnostics v_n = row_count;
  return v_n > 0;
end $$;
revoke all on function app.operator_provider_expiry_remove(text, text, text) from public, anon, authenticated, service_role;

-- the alert items: owner and support only (the people who can call the provider)
create function admin.provider_expiry_alerts(p_role text) returns jsonb language sql stable security definer set search_path = '' as
$$
  select coalesce(jsonb_agg(jsonb_build_object(
           'id', md5('provider_expiring:' || e.id::text || ':' || case when e.days <= 7 then '7' else '14' end)::uuid,
           'kind', 'provider_expiring',
           'severity', case when e.days <= 7 then 'over' else 'warn' end,
           'title', case when e.days < 0 then 'A provider ' || e.kind || ' has expired' else 'A provider ' || e.kind || ' expires in ' || e.days || case when e.days = 1 then ' day' else ' days' end end,
           'created_at', now(),
           'acknowledged', false,
           'detail', initcap(e.provider) || ' ' || e.kind || ' ' || e.label || ' ' || case when e.days < 0 then 'expired on ' else 'expires on ' end || to_char(e.expires_on, 'DD Mon YYYY') || '. Renew it at the provider, then move the date (app.operator_provider_expiry_set).')
         order by e.expires_on), '[]'::jsonb)
    from (select x.*, (x.expires_on - (now() at time zone 'Asia/Kolkata')::date) as days from ops.provider_expiries x) e
   where p_role in ('owner', 'support') and e.days <= 14
$$;
revoke all on function admin.provider_expiry_alerts(text) from public, anon, authenticated, service_role;

-- the alert list gains the new source after the last one
do $do$
declare
  v_marker constant text := 'admin.payment_alerts(v_staff.role)';
  v_def text;
begin
  select pg_get_functiondef(p.oid) into strict v_def from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'admin_alerts_list';
  if position(v_marker in v_def) = 0 then
    raise exception 'the alert list does not read as expected';
  end if;
  if position('admin.provider_expiry_alerts' in v_def) = 0 then
    execute replace(v_def, v_marker, v_marker || ' || admin.provider_expiry_alerts(v_staff.role)');
  end if;
end $do$;

-- ---------------------------------------------------------------------------------------------------------------------------------------- acknowledgements of computed alerts
create table admin.alert_acks (
  alert_id uuid primary key,
  acked_by uuid not null,
  acked_at timestamptz not null default now()
);
comment on table admin.alert_acks is 'An acknowledged computed alert (by its deterministic id), valid for 24 hours. No customer data.';
comment on column admin.alert_acks.alert_id is 'SAFE: the alert id (a hash of its kind and subject). CLEAN-EXEMPT: a uuid';
comment on column admin.alert_acks.acked_by is 'SAFE: the staff user. CLEAN-EXEMPT: a uuid';
comment on column admin.alert_acks.acked_at is 'SAFE: a time. CLEAN-EXEMPT: a timestamp';
alter table admin.alert_acks enable row level security;
alter table admin.alert_acks force row level security;
revoke all on table admin.alert_acks from public, anon, authenticated, service_role;

-- items of a computed list: acknowledged within the last 24 hours = marked acknowledged, and left out unless the caller asked for those too
create function admin.ack_mark(p_items jsonb, p_include boolean) returns jsonb language sql stable security definer set search_path = '' as
$$
  select coalesce(jsonb_agg(case when a.alert_id is not null then jsonb_set(e, '{acknowledged}', 'true'::jsonb) else e end), '[]'::jsonb)
    from jsonb_array_elements(coalesce(p_items, '[]'::jsonb)) e
    left join admin.alert_acks a on a.alert_id = (e ->> 'id')::uuid and a.acked_at > now() - interval '24 hours'
   where coalesce(p_include, false) or a.alert_id is null
$$;
revoke all on function admin.ack_mark(jsonb, boolean) from public, anon, authenticated, service_role;

do $do$
declare
  v_def text;
  v_src text;
begin
  select pg_get_functiondef(p.oid) into strict v_def from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'admin_alerts_list';
  if position('admin.ack_mark' in v_def) = 0 then
    foreach v_src in array array['admin.computed_alerts', 'admin.webhook_alerts', 'admin.refund_note_alerts', 'admin.payment_alerts', 'admin.provider_expiry_alerts'] loop
      if position(v_src || '(v_staff.role)' in v_def) = 0 then
        raise exception 'the alert list does not read as expected: %', v_src;
      end if;
      v_def := replace(v_def, v_src || '(v_staff.role)', 'admin.ack_mark(' || v_src || '(v_staff.role), p_include_acknowledged)');
    end loop;
    execute v_def;
  end if;
end $do$;

-- Acknowledge: a stored alert as before; otherwise a computed alert that is true right now (an id nobody computes is "not found"). Same people as before (owner, finance).
create or replace function public.admin_alert_ack(p_id uuid) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff;
begin
  v_staff := admin.staff_check(array['owner', 'finance']);
  if p_id is null then raise exception 'invalid input' using errcode = '22023'; end if;
  update admin.alerts set acknowledged_at = coalesce(acknowledged_at, now()), acknowledged_by = coalesce(acknowledged_by, v_staff.user_id) where id = p_id;
  if not found then
    if not exists (select 1 from jsonb_array_elements(admin.computed_alerts('owner') || admin.webhook_alerts('owner') || admin.refund_note_alerts('owner') || admin.payment_alerts('owner') || admin.provider_expiry_alerts('owner')) e
                    where (e ->> 'id')::uuid = p_id) then
      raise exception 'not found' using errcode = '23503';
    end if;
    insert into admin.alert_acks (alert_id, acked_by) values (p_id, v_staff.user_id)
    on conflict (alert_id) do update set acked_by = excluded.acked_by, acked_at = now();
  end if;
  perform admin.log(v_staff.user_id, 'status', null, null, null, null, 'business', null, false);
  return jsonb_build_object('id', p_id, 'acknowledged', true);
end $$;
