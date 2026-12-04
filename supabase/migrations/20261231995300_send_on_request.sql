-- Send on request (1 Dec 2026; docs/contracts/send-on-request.md; plan reports/send-on-request-wiring-plan-1dec.md). The settings (one switch per type, all OFF; a daily limit per customer) and the LOG of what
-- the assistant sent or did not send when a customer asked for photos, the catalogue, booking details or a quote.
--   * the settings are saved by the Owner only (the API asks for the second factor), read by Owner and Admin; the worker reads them for the workspace of the message it answers;
--   * the log is written only by the phone/WhatsApp server (scheduler account); it keeps NO customer words: the kind, the NAMES of the business's own items that went, the outcome and one closed reason;
--   * read by Owner, Admin and Sales through one function (cursor), with the customer's name from the lead's contact;
--   * money always asks the Owner: that rule is in the application's gate (app/send_on_request/gate.py), the log only records "asked_you / money".
create table public.send_on_request_settings (
  tenant_id          uuid primary key references public.tenants (id) on delete restrict,
  photos_on          boolean not null default false,
  catalogue_on       boolean not null default false,
  booking_details_on boolean not null default false,
  quote_on           boolean not null default false,
  daily_limit        smallint not null default 5 check (daily_limit between 1 and 20),
  updated_at         timestamptz not null default now()
);
comment on table public.send_on_request_settings is '1 Dec 2026: which things the assistant may send when a customer asks (all off until the Owner turns them on) and the daily limit per customer.';
alter table public.send_on_request_settings enable row level security;
alter table public.send_on_request_settings force row level security;
revoke all on public.send_on_request_settings from public, anon, authenticated, service_role;
grant select on public.send_on_request_settings to authenticated;
create policy send_on_request_settings_select on public.send_on_request_settings for select to authenticated
  using (tenant_id = any (((select app.my_tenant_ids_with_role(array['owner', 'admin']::public.app_role[])))::uuid[]));
create trigger send_on_request_settings_forbid_tenant_id_change before update on public.send_on_request_settings for each row execute function app.forbid_tenant_id_change();
create trigger audit_send_on_request_settings after insert or update or delete on public.send_on_request_settings for each row execute function app.audit_row_change('send_on_request_settings', '');

create table public.send_on_request_log (
  id         uuid primary key default gen_random_uuid(),
  tenant_id  uuid not null references public.tenants (id) on delete restrict,
  lead_id    uuid not null,
  kind       text not null check (kind in ('photos', 'catalogue', 'booking_details', 'quote')),
  what       text[] not null default '{}' check (cardinality(what) <= 8 and app.text_is_clean(array_to_string(what, ' | ')) and char_length(array_to_string(what, ' | ')) <= 400),
  outcome    text not null check (outcome in ('sent', 'queued', 'waiting_for_window', 'asked_you', 'not_sent')),
  reason     text check (reason is null or reason in ('money', 'no_permission', 'window_closed', 'stopped', 'daily_limit', 'nothing_to_send', 'not_their_booking', 'quote_needs_you', 'not_connected', 'type_off')),
  created_at timestamptz not null default now(),
  foreign key (tenant_id, lead_id) references public.leads (tenant_id, id)
);
comment on table public.send_on_request_log is '1 Dec 2026: one row per request a customer made to be sent something: what kind, the names of the business''s own items, what happened and why not. No customer words.';
comment on column public.send_on_request_log.kind is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column public.send_on_request_log.outcome is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column public.send_on_request_log.reason is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column public.send_on_request_log.what is 'SAFE: the names of the business''s OWN catalogue items or the booking/quote reference that went (app.text_is_clean checked), never a customer''s words.';
create index send_on_request_log_tenant_idx on public.send_on_request_log (tenant_id, created_at desc, id);
create index send_on_request_log_lead_idx on public.send_on_request_log (tenant_id, lead_id, created_at);
create trigger send_on_request_log_forbid_tenant_id_change before update on public.send_on_request_log for each row execute function app.forbid_tenant_id_change();
create trigger audit_send_on_request_log after insert or update or delete on public.send_on_request_log for each row execute function app.audit_row_change('send_on_request_log', '');
alter table public.send_on_request_log enable row level security;
alter table public.send_on_request_log force row level security;
revoke all on public.send_on_request_log from public, anon, authenticated, service_role;
grant select on public.send_on_request_log to authenticated;
create policy send_on_request_log_select on public.send_on_request_log for select to authenticated
  using (tenant_id = any (((select app.my_tenant_ids_with_role(array['owner', 'admin', 'sales']::public.app_role[])))::uuid[]));

-- the settings as the API shows them (a workspace with no row shows the defaults: everything off, 5 a day)
create function app.send_on_request_json(p_tenant_id uuid) returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  select jsonb_build_object(
    'types', jsonb_build_object(
      'photos',          jsonb_build_object('on', coalesce(s.photos_on, false)),
      'catalogue',       jsonb_build_object('on', coalesce(s.catalogue_on, false)),
      'booking_details', jsonb_build_object('on', coalesce(s.booking_details_on, false)),
      'quote',           jsonb_build_object('on', coalesce(s.quote_on, false))),
    'daily_limit_per_customer', coalesce(s.daily_limit, 5))
  from (select 1) d left join public.send_on_request_settings s on s.tenant_id = p_tenant_id;
$$;
revoke all on function app.send_on_request_json(uuid) from public, anon, authenticated;

create function public.send_on_request_get(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return app.send_on_request_json(p_tenant_id);
end;
$$;
revoke all on function public.send_on_request_get(uuid) from public, anon;
grant execute on function public.send_on_request_get(uuid) to authenticated;

-- the Owner saves a patch: {types: {photos: {on: true}}, daily_limit_per_customer: 1..20}; anything else is refused
create function public.send_on_request_set(p_tenant_id uuid, p_patch jsonb) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_types jsonb;
  k       text;
  v_kinds constant text[] := array['photos', 'catalogue', 'booking_details', 'quote'];
  v_limit smallint;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_patch is null or jsonb_typeof(p_patch) <> 'object' or exists (select 1 from jsonb_object_keys(p_patch) x where x <> all (array['types', 'daily_limit_per_customer'])) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_types := p_patch -> 'types';
  if v_types is not null then
    if jsonb_typeof(v_types) <> 'object' then
      raise exception 'invalid input' using errcode = '22023';
    end if;
    for k in select jsonb_object_keys(v_types) loop
      if k <> all (v_kinds) or jsonb_typeof(v_types -> k) <> 'object' or exists (select 1 from jsonb_object_keys(v_types -> k) y where y <> 'on') or jsonb_typeof(v_types -> k -> 'on') is distinct from 'boolean' then
        raise exception 'invalid input' using errcode = '22023';
      end if;
    end loop;
  end if;
  if p_patch ? 'daily_limit_per_customer' then
    if jsonb_typeof(p_patch -> 'daily_limit_per_customer') <> 'number' or (p_patch ->> 'daily_limit_per_customer') !~ '^[0-9]{1,2}$' or (p_patch ->> 'daily_limit_per_customer')::integer not between 1 and 20 then
      raise exception 'invalid input' using errcode = '22023';
    end if;
    v_limit := (p_patch ->> 'daily_limit_per_customer')::smallint;
  end if;
  insert into public.send_on_request_settings as s (tenant_id, photos_on, catalogue_on, booking_details_on, quote_on, daily_limit)
  values (p_tenant_id,
          coalesce((v_types -> 'photos' ->> 'on')::boolean, false), coalesce((v_types -> 'catalogue' ->> 'on')::boolean, false),
          coalesce((v_types -> 'booking_details' ->> 'on')::boolean, false), coalesce((v_types -> 'quote' ->> 'on')::boolean, false), coalesce(v_limit, 5))
  on conflict (tenant_id) do update set
    photos_on          = coalesce((v_types -> 'photos' ->> 'on')::boolean, s.photos_on),
    catalogue_on       = coalesce((v_types -> 'catalogue' ->> 'on')::boolean, s.catalogue_on),
    booking_details_on = coalesce((v_types -> 'booking_details' ->> 'on')::boolean, s.booking_details_on),
    quote_on           = coalesce((v_types -> 'quote' ->> 'on')::boolean, s.quote_on),
    daily_limit        = coalesce(v_limit, s.daily_limit),
    updated_at         = now();
  return app.send_on_request_json(p_tenant_id);
end;
$$;
revoke all on function public.send_on_request_set(uuid, jsonb) from public, anon;
grant execute on function public.send_on_request_set(uuid, jsonb) to authenticated;

-- the worker reads the settings of the workspace of the message it answers
create function public.scheduler_send_on_request_settings(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return app.send_on_request_json(p_tenant_id);
end;
$$;
revoke all on function public.scheduler_send_on_request_settings(uuid) from public, anon;
grant execute on function public.scheduler_send_on_request_settings(uuid) to authenticated;

-- the worker writes one row per request; how many went today to this customer (India day) is what the daily limit counts
create function public.scheduler_send_on_request_log(p_tenant_id uuid, p_lead_id uuid, p_kind text, p_what text[], p_outcome text, p_reason text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_id uuid;
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_lead_id is null or not exists (select 1 from public.leads l where l.tenant_id = p_tenant_id and l.id = p_lead_id) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  insert into public.send_on_request_log (tenant_id, lead_id, kind, what, outcome, reason)
  values (p_tenant_id, p_lead_id, p_kind, coalesce(p_what, '{}'), p_outcome, p_reason)
  returning id into v_id;
  return jsonb_build_object('id', v_id);
end;
$$;
revoke all on function public.scheduler_send_on_request_log(uuid, uuid, text, text[], text, text) from public, anon;
grant execute on function public.scheduler_send_on_request_log(uuid, uuid, text, text[], text, text) to authenticated;

create function public.scheduler_send_on_request_sent_today(p_tenant_id uuid, p_lead_id uuid) returns integer
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return (select count(*)::integer from public.send_on_request_log g
           where g.tenant_id = p_tenant_id and g.lead_id = p_lead_id and g.outcome in ('sent', 'queued')
             and g.created_at >= (date_trunc('day', now() at time zone 'Asia/Kolkata') at time zone 'Asia/Kolkata'));
end;
$$;
revoke all on function public.scheduler_send_on_request_sent_today(uuid, uuid) from public, anon;
grant execute on function public.scheduler_send_on_request_sent_today(uuid, uuid) to authenticated;

-- the screens: the log, newest first, with the customer's name, and the count for Today
create function public.send_on_request_log_list(p_tenant_id uuid, p_limit integer default 25, p_before timestamptz default null, p_before_id uuid default null) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_limit integer := least(greatest(coalesce(p_limit, 25), 1), 100);
  v_items jsonb;
  v_next  jsonb;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  with page as (
    select g.id, g.created_at, g.lead_id, g.kind, g.what, g.outcome, g.reason, c.full_name
      from public.send_on_request_log g
      left join public.leads l on l.tenant_id = g.tenant_id and l.id = g.lead_id
      left join public.contacts c on c.tenant_id = l.tenant_id and c.id = l.contact_id
     where g.tenant_id = p_tenant_id and (p_before is null or (g.created_at, g.id) < (p_before, coalesce(p_before_id, 'ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid)))
     order by g.created_at desc, g.id desc
     limit v_limit + 1)
  select coalesce(jsonb_agg(jsonb_build_object('id', x.id, 'at', x.created_at, 'lead_id', x.lead_id, 'name', x.full_name, 'type', x.kind, 'what', to_jsonb(x.what), 'outcome', x.outcome, 'reason', x.reason)
                            order by x.created_at desc, x.id desc) filter (where x.rn <= v_limit), '[]'::jsonb),
         (select jsonb_build_object('at', z.created_at, 'id', z.id) from (select * from page order by created_at desc, id desc offset v_limit - 1 limit 1) z where (select count(*) from page) > v_limit)
    into v_items, v_next
    from (select p.*, row_number() over (order by p.created_at desc, p.id desc) rn from page p) x;
  return jsonb_build_object('items', v_items, 'next', v_next);
end;
$$;
revoke all on function public.send_on_request_log_list(uuid, integer, timestamptz, uuid) from public, anon;
grant execute on function public.send_on_request_log_list(uuid, integer, timestamptz, uuid) to authenticated;

create function public.send_on_request_today_count(p_tenant_id uuid) returns integer
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return (select count(*)::integer from public.send_on_request_log g
           where g.tenant_id = p_tenant_id and g.outcome in ('sent', 'queued')
             and g.created_at >= (date_trunc('day', now() at time zone 'Asia/Kolkata') at time zone 'Asia/Kolkata'));
end;
$$;
revoke all on function public.send_on_request_today_count(uuid) from public, anon;
grant execute on function public.send_on_request_today_count(uuid) to authenticated;
