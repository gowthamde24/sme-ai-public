-- The assistant calls a person back who hung up or could not get through: once, by itself (25 Dec 2026; docs/contracts/hung-up-auto-call.md). Additive. Nothing here dials, and nothing asks these functions while HUNG_UP_AUTO_CALL is off.
-- A narrow kind of outgoing call of its own, `return_call`. The rule for every other call is NOT changed: app.call_back_proof, public.call_facts, public.call_approved and the refusal no_proof_of_request stay exactly as they are, and a phone call still is no written request.
--   * workspace.return_call_settings: the business's own switch. No row = off. Written by the Owner only.
--   * workspace.return_calls: one row per incoming call the assistant took up (`call_id`, the proof), a keyed hash of the number (never the number) so that one person gets at most one such call in 7 days, and the call we placed. Deleted after 8 days by the hourly job.
--   * phone_calls.returns_call_id: the call we placed names the incoming call it answers. purpose may be 'return_call'.
--   * return_call_due (who may be next), return_call_take (one person, once, under a lock), return_call_facts (what the gate reads at the moment of the call), return_call_dialled (the proof on the call's row), return_call_end (refused, or let go because nothing was decided).
-- When it is allowed: app.return_call_why is null. It is asked when a person is taken and again when the call is placed.
-- Way back: switch HUNG_UP_AUTO_CALL off; `delete from workspace.return_call_settings` turns it off for every business. Then drop the functions and the two tables; the column and the word may stay. scheduler_purge_caller_numbers: the body of 20261231998838.

-- If somebody takes or places a call at that moment, give up after 5 seconds with nothing changed instead of making every request wait behind it.
set local lock_timeout = '5s';
create table workspace.return_call_settings (
  tenant_id  uuid primary key references public.tenants (id) on delete restrict,
  id         uuid not null default gen_random_uuid() unique,
  enabled    boolean not null default false,
  set_by     uuid,
  updated_at timestamptz not null default now()
);
comment on table workspace.return_call_settings is 'May the assistant call a person back, once, who hung up or could not get through? No row = no. The Owner''s own switch; read and written only through functions.';
alter table workspace.return_call_settings enable row level security;
alter table workspace.return_call_settings force row level security;
revoke all on workspace.return_call_settings from public, anon, authenticated, service_role;
create trigger audit_return_call_settings after insert or update or delete on workspace.return_call_settings for each row execute function app.audit_row_change('return_call_setting', '');

create table workspace.return_calls (
  call_id     uuid primary key,
  tenant_id   uuid not null references public.tenants (id) on delete restrict,
  phone_hmac  text not null check (phone_hmac ~ '^[0-9a-f]{64}$'),
  out_call_id uuid unique,
  refused     text check (refused ~ '^[a-z_]{2,40}$'),
  created_at  timestamptz not null default now()
);
create index return_calls_person_idx on workspace.return_calls (tenant_id, phone_hmac, created_at desc);
comment on table workspace.return_calls is 'Incoming calls the assistant called back, or was not allowed to: at most one call to one person in 7 days. Rows go after 8 days.';
comment on column workspace.return_calls.phone_hmac is 'PII-MINIMAL: the keyed hash the do-not-call list uses, never the number';
comment on column workspace.return_calls.refused is 'SAFE: the closed word of why no call was made (null: it was made, or is being made). CLEAN-EXEMPT: closed pattern';
alter table workspace.return_calls enable row level security;
alter table workspace.return_calls force row level security;
revoke all on workspace.return_calls from public, anon, authenticated, service_role;

alter table public.phone_calls add column returns_call_id uuid;
comment on column public.phone_calls.returns_call_id is 'SAFE: a call of purpose return_call: the incoming call of the same person it answers (the proof that they rang first). Checked by return_call_dialled. CLEAN-EXEMPT: uuid';
create unique index phone_calls_returns_call_idx on public.phone_calls (returns_call_id) where returns_call_id is not null;   -- one incoming call is answered once

do $patch$
declare r record; v_n integer := 0;
begin
  for r in select c.conname, pg_get_constraintdef(c.oid) d from pg_constraint c where c.conrelid = 'public.phone_calls'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%purpose%event_reminder%' loop
    if position($q$'event_reminder'::text$q$ in r.d) = 0 then
      raise exception 'phone_calls.purpose does not read as this migration expects';
    end if;
    execute format('alter table public.phone_calls drop constraint %I', r.conname);
    execute format('alter table public.phone_calls add constraint %I %s', r.conname, replace(r.d, $q$'event_reminder'::text$q$, $q$'event_reminder'::text, 'return_call'::text$q$));
    v_n := v_n + 1;
  end loop;
  if v_n <> 1 then
    raise exception 'phone_calls.purpose: % rules found, 1 expected', v_n;
  end if;
end $patch$;

-- a number of the business itself: the phone callers are connected to, a person who takes over, a member's own, or any line of ours
create function app.return_call_own_phone(p_tenant uuid, p_phone text) returns boolean
language sql stable security definer set search_path = '' as
$$
  select exists (select 1 from public.call_hand_over_settings s where s.tenant_id = p_tenant and s.phone is not null and app.phone_norm(s.phone) = app.phone_norm(p_phone))
      or exists (select 1 from public.call_handover_rules h where h.tenant_id = p_tenant and h.phone is not null and app.phone_norm(h.phone) = app.phone_norm(p_phone))
      or exists (select 1 from public.memberships m join auth.users u on u.id = m.user_id where m.tenant_id = p_tenant and coalesce(u.phone, '') <> '' and app.phone_norm(u.phone) = app.phone_norm(p_phone))
      or exists (select 1 from public.phone_numbers n where n.number = p_phone)
$$;
revoke all on function app.return_call_own_phone(uuid, text) from public, anon, authenticated, service_role;

-- why this incoming call may NOT be called back (null: it may). Its age is the gate's question (two hours), and so are the hours, the credits, the limits and the pauses.
create function app.return_call_why(p_tenant uuid, p_call uuid, p_phone text, p_keys jsonb, p_also jsonb) returns text
language plpgsql stable security definer set search_path = '' as
$$
declare
  v_hashes text[] := array(select p_keys ->> 'phone' union select jsonb_array_elements_text(coalesce(p_also -> 'phone', '[]'::jsonb)));
  n        public.call_back_numbers;
  c        public.phone_calls;
begin
  if not exists (select 1 from workspace.return_call_settings s where s.tenant_id = p_tenant and s.enabled) then
    return 'setting_off';
  end if;
  select * into c from public.phone_calls x where x.tenant_id = p_tenant and x.id = p_call;
  if c.id is null or c.direction <> 'inbound' or c.simulated or c.handled_at is not null then
    return 'not_waiting';
  end if;
  select * into n from public.call_back_numbers x where x.tenant_id = p_tenant and x.call_id = p_call;
  if n.call_id is null or n.why is null or n.cleared_at is not null or n.caller_phone is distinct from p_phone then
    return 'not_waiting';   -- done, or they rang again and were served, or it never was such a call
  end if;
  if n.calls > 1 then
    return 'second_hang_up';
  end if;
  if n.on_do_not_call or app.lead_keys_blocked(p_tenant, p_keys, p_also)
     or exists (select 1 from public.contacts k where k.tenant_id = p_tenant and k.phone is not null and app.phone_norm(k.phone) = app.phone_norm(p_phone) and (k.suppressed_at is not null or k.phone_consent = 'withdrawn')) then
    return 'stopped';
  end if;
  if exists (select 1 from workspace.ignored_numbers i where i.tenant_id = p_tenant and i.phone_hmac = any (v_hashes)) then
    return 'not_customer';
  end if;
  if app.return_call_own_phone(p_tenant, p_phone) then
    return 'staff';
  end if;
  if exists (select 1 from workspace.return_calls r where r.tenant_id = p_tenant and r.phone_hmac = any (v_hashes) and r.call_id <> p_call and r.refused is null and r.created_at > now() - interval '7 days') then
    return 'called_before';
  end if;
  return null;
end;
$$;
revoke all on function app.return_call_why(uuid, uuid, text, jsonb, jsonb) from public, anon, authenticated, service_role;

create function app.return_call_guard(p_tenant uuid, p_phone text, p_keys jsonb, p_also jsonb) returns void
language plpgsql stable set search_path = '' as
$$
begin
  if auth.uid() is null or p_tenant is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  if p_phone is null or p_phone !~ '^\+[0-9]{8,15}$' or p_keys is null or jsonb_typeof(p_keys) <> 'object' or p_keys ? 'email' or (p_keys ->> 'phone') is null
     or p_also is null or jsonb_typeof(p_also) <> 'object' or p_also ? 'email' or not app.suppression_keys_ok(p_keys, p_also) then
    perform app.phone_error('invalid');
  end if;
end;
$$;
revoke all on function app.return_call_guard(uuid, text, jsonb, jsonb) from public, anon, authenticated, service_role;

create function public.return_call_setting_get(p_tenant_id uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as
$$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.phone_error('deny');
  end if;
  return coalesce((select jsonb_build_object('enabled', s.enabled, 'updated_at', s.updated_at) from workspace.return_call_settings s where s.tenant_id = p_tenant_id), jsonb_build_object('enabled', false, 'updated_at', null));
end;
$$;

create function public.return_call_setting_set(p_tenant_id uuid, p_enabled boolean) returns jsonb
language plpgsql security definer set search_path = '' as
$$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform app.phone_error('deny');
  end if;
  if p_enabled is null then
    perform app.phone_error('invalid');
  end if;
  insert into workspace.return_call_settings (tenant_id, enabled, set_by) values (p_tenant_id, p_enabled, auth.uid())
  on conflict (tenant_id) do update set enabled = excluded.enabled, set_by = excluded.set_by, updated_at = now();
  return public.return_call_setting_get(p_tenant_id);
end;
$$;

-- who may be next: 3 minutes to 2 hours after the call (they often ring again themselves), in the calling hours, nobody taken before. The number goes to the API, which makes its keys and takes the person.
create function public.return_call_due(p_limit integer default 5) returns jsonb
language plpgsql stable security definer set search_path = '' as
$$
declare
  v_local  timestamp := now() at time zone 'Asia/Kolkata';
  v_minute integer := extract(hour from v_local)::integer * 60 + extract(minute from v_local)::integer;
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 20 then
    perform app.phone_error('invalid');
  end if;
  if (select o.paused from ops.outbound_controls o limit 1) is distinct from false or v_minute < 600 or v_minute >= 1260 then
    return '[]'::jsonb;
  end if;
  return coalesce((select jsonb_agg(jsonb_build_object('tenant_id', d.tenant_id, 'call_id', d.call_id, 'phone', d.caller_phone, 'business', d.name, 'language', d.language) order by d.created_at)
                     from (select n.tenant_id, n.call_id, n.caller_phone, t.name, c.language, n.created_at
                             from public.call_back_numbers n
                             join workspace.return_call_settings s on s.tenant_id = n.tenant_id and s.enabled
                             join public.tenants t on t.id = n.tenant_id and t.archived_at is null
                             join public.phone_calls c on c.tenant_id = n.tenant_id and c.id = n.call_id and c.handled_at is null
                            where n.why is not null and n.cleared_at is null and n.caller_phone is not null and n.calls = 1
                              and n.created_at between now() - interval '2 hours' and now() - interval '3 minutes'
                              and not exists (select 1 from workspace.return_calls r where r.call_id = n.call_id)
                              and app.outreach_in_hours(n.tenant_id, now())
                            order by n.created_at limit p_limit) d), '[]'::jsonb);
end;
$$;

create function public.return_call_take(p_tenant_id uuid, p_call_id uuid, p_phone text, p_keys jsonb, p_also jsonb) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_why text;
begin
  perform app.return_call_guard(p_tenant_id, p_phone, p_keys, p_also);
  perform pg_advisory_xact_lock(hashtextextended('return_call:' || p_tenant_id::text, 0));
  if exists (select 1 from workspace.return_calls r where r.call_id = p_call_id) then
    return jsonb_build_object('taken', false, 'why', 'taken_before');
  end if;
  v_why := app.return_call_why(p_tenant_id, p_call_id, p_phone, p_keys, p_also);
  if v_why in ('setting_off', 'not_waiting') then
    return jsonb_build_object('taken', false, 'why', v_why);   -- (they no longer come back in return_call_due)
  end if;
  insert into workspace.return_calls (call_id, tenant_id, phone_hmac, refused) values (p_call_id, p_tenant_id, p_keys ->> 'phone', v_why);
  if v_why is not null then
    return jsonb_build_object('taken', false, 'why', v_why);
  end if;
  return jsonb_build_object('taken', true, 'contact_id', (select k.id from public.contacts k where k.tenant_id = p_tenant_id and k.erased_at is null and k.archived_at is null and k.phone is not null
                                                             and app.phone_norm(k.phone) = app.phone_norm(p_phone) order by k.created_at, k.id limit 1));
end;
$$;

-- the facts of a call back, in the shape of public.call_facts: what is true of the workspace comes from there, what is true of the person from here. `return_call_minutes` is null unless every condition of this kind holds.
create function public.return_call_facts(p_tenant_id uuid, p_call_id uuid, p_phone text, p_keys jsonb, p_also jsonb) returns jsonb
language plpgsql stable security definer set search_path = '' as
$$
declare
  v_why     text;
  v_taken   boolean;
  v_minutes numeric;
  v_people  uuid[];
begin
  perform app.return_call_guard(p_tenant_id, p_phone, p_keys, p_also);
  v_why := app.return_call_why(p_tenant_id, p_call_id, p_phone, p_keys, p_also);
  v_taken := exists (select 1 from workspace.return_calls r where r.tenant_id = p_tenant_id and r.call_id = p_call_id and r.refused is null);
  select round(extract(epoch from (now() - n.created_at)) / 60.0, 2) into v_minutes from public.call_back_numbers n where n.tenant_id = p_tenant_id and n.call_id = p_call_id;
  v_people := array(select k.id from public.contacts k where k.tenant_id = p_tenant_id and k.phone is not null and app.phone_norm(k.phone) = app.phone_norm(p_phone));
  return public.call_facts(p_tenant_id, '00000000-0000-0000-0000-000000000000'::uuid, p_phone) || jsonb_build_object(
    'approved', v_why is null and v_taken,
    'return_call_minutes', case when v_why is null and v_taken then v_minutes end,
    'return_call_refused', v_why,
    'contact_found', cardinality(v_people) > 0,
    'can_contact', v_why is null and v_taken,
    'suppressed', v_why is not distinct from 'stopped',
    'proof', false, 'proof_source', null, 'registered_consent', false, 'enquiry_age_days', null,
    'weekly_limit', 1,
    'weekly_calls', (select count(*)::int from public.phone_calls c where c.tenant_id = p_tenant_id and c.contact_id = any (v_people) and c.direction = 'outbound' and c.state <> 'refused' and not c.simulated and c.created_at > now() - interval '7 days')
                    + case when v_why is not distinct from 'called_before' then 1 else 0 end,
    'active_to_number', (select count(*)::int from public.phone_calls c where c.tenant_id = p_tenant_id and c.contact_id = any (v_people) and c.direction = 'outbound' and c.state in ('queued', 'ringing', 'in_progress')));
end;
$$;

create function public.return_call_dialled(p_tenant_id uuid, p_call_id uuid, p_out_call_id uuid) returns boolean
language plpgsql security definer set search_path = '' as
$$
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  if not exists (select 1 from public.phone_calls o join public.phone_calls i on i.tenant_id = o.tenant_id and i.id = p_call_id and i.direction = 'inbound'
                  where o.tenant_id = p_tenant_id and o.id = p_out_call_id and o.direction = 'outbound' and o.purpose = 'return_call' and o.state = 'queued' and o.returns_call_id is null) then
    return false;
  end if;
  update workspace.return_calls r set out_call_id = p_out_call_id where r.tenant_id = p_tenant_id and r.call_id = p_call_id and r.out_call_id is null and r.refused is null;
  if not found then
    return false;
  end if;
  update public.phone_calls set returns_call_id = p_call_id where tenant_id = p_tenant_id and id = p_out_call_id;
  return true;
end;
$$;

-- no call came of it: refused with its closed word (never asked again), or null: nothing was decided about the person (no start time free, something could not be read), so they may be taken again inside the two hours
create function public.return_call_end(p_tenant_id uuid, p_call_id uuid, p_reason text) returns void
language plpgsql security definer set search_path = '' as
$$
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  if p_reason is null then
    delete from workspace.return_calls r where r.tenant_id = p_tenant_id and r.call_id = p_call_id and r.out_call_id is null and r.refused is null;
  else
    update workspace.return_calls r set refused = p_reason where r.tenant_id = p_tenant_id and r.call_id = p_call_id and r.out_call_id is null and r.refused is null;
  end if;
end;
$$;

do $grants$
declare f text;
begin
  foreach f in array array['public.return_call_setting_get(uuid)', 'public.return_call_setting_set(uuid,boolean)', 'public.return_call_due(integer)', 'public.return_call_take(uuid,uuid,text,jsonb,jsonb)',
                           'public.return_call_facts(uuid,uuid,text,jsonb,jsonb)', 'public.return_call_dialled(uuid,uuid,uuid)', 'public.return_call_end(uuid,uuid,text)'] loop
    execute format('revoke all on function %s from public, anon', f);
    execute format('grant execute on function %s to authenticated', f);
  end loop;
end $grants$;

-- the worker, hourly: as in 20261231998838, and the hashes of return calls after 8 days (they are asked for 7)
create or replace function public.scheduler_purge_caller_numbers() returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_calls  integer;
  v_missed integer;
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  delete from public.call_back_numbers n where n.created_at < now() - app.call_back_days(n.why);
  get diagnostics v_calls = row_count;
  delete from integrations.missed_calls where created_at < now() - interval '14 days';
  get diagnostics v_missed = row_count;
  delete from workspace.return_calls r where r.created_at < now() - interval '8 days';
  return jsonb_build_object('call_back_numbers', v_calls, 'missed_calls', v_missed);
end;
$$;
