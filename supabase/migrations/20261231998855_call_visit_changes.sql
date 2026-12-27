-- A caller moves or cancels a visit on the phone (27 Dec 2026, CALL_VISIT_CHANGES, off by default; docs/contracts/call-visit-changes.md). For every business type.
--   workspace.visit_change_requests    one row per visit and call: done by the assistant, or waiting for a person ("wants to move Mon 11 -> Tue 16"). Ids, times and closed words: no name, number or word of the caller
--   public.phone_caller_visits         the phone server: the visits to come of the calling number, and the wishes of its earlier calls that nobody has booked yet
--   public.phone_visit_change          the phone server, after the call: moves or cancels THAT visit, or writes the request. The visit has to belong to the calling number
--   public.visit_change_list / _decide the shop: Owner, Admin and Sales
-- No second logic: a move is public.appointment_book_choice with an offer for that visit (998848, the chat's way), a cancel is app.visit_cancelled_by_customer, which the chat's public.scheduler_visit_wish now uses too, and a person's yes
-- goes through public.visit_change and public.visit_step. The one WhatsApp message "time changed" is the worker's usual one (998828).
-- Nothing changes for a business until the API has CALL_VISIT_CHANGES=true, so this may run before the API. It needs 998848 and 998854.
-- Way back: put the two patched functions back (998848; app.erase_tenant and app.erase_contact), take the item out of public.today_summary, drop the new functions and the table.

create table workspace.visit_change_requests (
  id         uuid primary key default gen_random_uuid(),
  tenant_id  uuid not null references public.tenants (id) on delete restrict,
  visit_id   uuid not null,
  call_id    uuid not null,
  wish       text not null check (wish in ('move', 'cancel')),
  from_at    timestamptz not null,
  to_at      timestamptz,
  clear      boolean not null,
  status     text not null check (status in ('open', 'done', 'accepted', 'declined', 'superseded')),
  created_at timestamptz not null default now(),
  decided_at timestamptz,
  decided_by uuid,
  seen_at    timestamptz,
  unique (call_id, visit_id),
  foreign key (tenant_id, visit_id) references public.store_visits (tenant_id, id),
  foreign key (tenant_id, call_id) references public.phone_calls (tenant_id, id),
  check (wish = 'move' or to_at is null),
  check (status not in ('accepted', 'declined') or (decided_at is not null and decided_by is not null))
);
create unique index visit_change_requests_open_idx on workspace.visit_change_requests (visit_id) where status = 'open';
create index visit_change_requests_tenant_idx on workspace.visit_change_requests (tenant_id, created_at desc);
create index visit_change_requests_visit_idx on workspace.visit_change_requests (tenant_id, visit_id);
alter table workspace.visit_change_requests enable row level security;
alter table workspace.visit_change_requests force row level security;
revoke all on workspace.visit_change_requests from public, anon, authenticated, service_role;
comment on table workspace.visit_change_requests is 'Visits that a caller moved or cancelled on the phone, or wants to. Ids, times and closed words only. Read and written only through functions.';
comment on column workspace.visit_change_requests.clear is 'false: the caller''s wish was not repeated and confirmed on the call; a person asks them first';

-- the live people with this number, and the visits to come of any of them
create function app.phone_visits(p_tenant uuid, p_phone text) returns setof public.store_visits
language sql
stable
security definer
set search_path = ''
as $$
  with who as (select k.id from public.contacts k where k.tenant_id = p_tenant and k.erased_at is null and k.archived_at is null and k.phone is not null and app.phone_norm(k.phone) = app.phone_norm(p_phone))
  select v.* from public.store_visits v
   where v.tenant_id = p_tenant and v.status in ('booked', 'confirmed') and v.starts_at > app.visit_now()
     and (v.contact_id in (select id from who) or v.lead_id in (select l.id from public.leads l where l.tenant_id = p_tenant and l.contact_id in (select id from who)))
   order by v.starts_at, v.id limit 6
$$;
revoke all on function app.phone_visits(uuid, text) from public, anon, authenticated, service_role;

-- may the assistant change a visit by itself here? The same answer as in the chat; an unpaid account changes nothing and without saved hours no time is known to be free
create function app.phone_may_change_visits(p_tenant uuid) returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select app.appointment_assistant_may(p_tenant) and not app.billing_read_only(p_tenant) and exists (select 1 from public.store_settings s where s.tenant_id = p_tenant)
$$;
revoke all on function app.phone_may_change_visits(uuid) from public, anon, authenticated, service_role;

create function public.phone_caller_visits(p_tenant_id uuid, p_phone text) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_person uuid;
  v_people integer;
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  if p_phone is null or p_phone !~ '^\+[0-9]{8,15}$' then
    perform app.phone_error('invalid');
  end if;
  if app.erasure_running(p_tenant_id) then
    return '{"one": false, "may": false, "visits": [], "asked": []}'::jsonb;
  end if;
  v_person := app.call_person(p_tenant_id, p_phone);
  select count(*) into v_people from public.contacts k where k.tenant_id = p_tenant_id and k.erased_at is null and k.archived_at is null and k.phone is not null and app.phone_norm(k.phone) = app.phone_norm(p_phone);
  return jsonb_build_object(
    'one', v_person is not null or v_people = 0,   -- false: two names on this number, nobody can say who is calling
    'may', app.phone_may_change_visits(p_tenant_id),
    'name', (select left(k.full_name, 80) from public.contacts k where k.tenant_id = p_tenant_id and k.id = v_person and not app.is_made_up_contact_name(k.full_name, k.phone)),
    'visits', (select coalesce(jsonb_agg(jsonb_build_object('id', v.id, 'at', v.starts_at, 'status', v.status) order by v.starts_at, v.id), '[]'::jsonb) from app.phone_visits(p_tenant_id, p_phone) v),
    -- a visit asked for on an earlier call that nobody has booked or closed yet
    'asked', (select coalesce(jsonb_agg(jsonb_build_object('id', x.id, 'at', x.captured ->> 'visit_at', 'name', left(coalesce(x.captured_corrected ->> 'name', x.captured ->> 'name'), 80)) order by x.created_at desc), '[]'::jsonb)
                from (select c.id, c.captured, c.captured_corrected, c.created_at from public.call_back_numbers n join public.phone_calls c on c.tenant_id = n.tenant_id and c.id = n.call_id
                       where n.tenant_id = p_tenant_id and n.caller_phone is not null and n.cleared_at is null and app.phone_norm(n.caller_phone) = app.phone_norm(p_phone)
                         and c.handled_at is null and c.ended_at is not null and coalesce(c.end_reason, '') <> 'handover' and not coalesce(c.simulated, false) and c.created_at > now() - interval '7 days'
                         and c.captured ->> 'visit_at' ~ '^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}' and (c.captured ->> 'visit_at')::timestamptz > app.visit_now()
                       order by c.created_at desc limit 3) x));
end;
$$;
comment on function public.phone_caller_visits(uuid, text) is 'The phone server: the visits to come of the calling number, for moving or cancelling one on the call. The number is compared here and stored nowhere; nothing is written.';
revoke all on function public.phone_caller_visits(uuid, text) from public, anon, authenticated, service_role;
grant execute on function public.phone_caller_visits(uuid, text) to authenticated;

-- the customer's own cancel, one place for the chat and the phone
create function app.visit_cancelled_by_customer(p_visit uuid, p_now timestamptz) returns void
language sql
security definer
set search_path = ''
as $$
  update public.store_visits set status = 'cancelled', closed_at = p_now, cancel_reason = 'cancelled by the customer', updated_by = auth.uid() where id = p_visit and status in ('booked', 'confirmed');
  update public.booking_offers o set state = 'superseded' from public.store_visits v where v.id = p_visit and o.tenant_id = v.tenant_id and o.lead_id = v.lead_id and o.state = 'open';
$$;
revoke all on function app.visit_cancelled_by_customer(uuid, timestamptz) from public, anon, authenticated, service_role;

create function public.phone_visit_change(p_tenant_id uuid, p_call_id uuid, p_phone text, p_visit_id uuid, p_wish text, p_from timestamptz, p_to timestamptz, p_language text, p_clear boolean) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  c      public.phone_calls;
  m      public.store_visits;
  r      workspace.visit_change_requests;
  v_now  timestamptz := app.visit_now();
  v_slot jsonb;
  v_got  jsonb;
  v_done boolean := false;
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  if p_call_id is null or p_visit_id is null or p_from is null or p_clear is null or p_wish is null or p_wish not in ('move', 'cancel') or (p_wish = 'cancel' and p_to is not null)
     or p_phone is null or p_phone !~ '^\+[0-9]{8,15}$' or p_language is null or p_language not in ('en', 'te', 'hi', 'kn') then
    perform app.phone_error('invalid');
  end if;
  select * into c from public.phone_calls x where x.tenant_id = p_tenant_id and x.id = p_call_id and x.direction = 'inbound';
  if not found or not exists (select 1 from app.phone_visits(p_tenant_id, p_phone) v where v.id = p_visit_id)
                  and not exists (select 1 from workspace.visit_change_requests q where q.tenant_id = p_tenant_id and q.call_id = p_call_id and q.visit_id = p_visit_id) then
    return '{"status": "gone"}'::jsonb;   -- over, cancelled, or not a visit of this number: which of them is not said
  end if;
  select * into m from public.store_visits v where v.tenant_id = p_tenant_id and v.id = p_visit_id;
  perform pg_advisory_xact_lock(hashtextextended('visit-wish:' || p_tenant_id::text || ':' || m.lead_id::text, 0));   -- the chat's own lock: one customer, one after the other
  select * into r from workspace.visit_change_requests q where q.call_id = p_call_id and q.visit_id = p_visit_id;
  if found then
    return jsonb_build_object('status', r.status, 'id', r.id, 'replayed', true);
  end if;
  select * into m from public.store_visits v where v.tenant_id = p_tenant_id and v.id = p_visit_id for update;
  if m.status not in ('booked', 'confirmed') or m.starts_at <> p_from or m.starts_at <= v_now then
    return '{"status": "gone"}'::jsonb;   -- the team, or the chat, changed it while they were speaking: what was agreed was about another time
  end if;
  if p_to = m.starts_at then
    return '{"status": "same"}'::jsonb;
  end if;

  if p_clear and app.phone_may_change_visits(p_tenant_id) and app.call_person(p_tenant_id, p_phone) is not null then
    if p_wish = 'cancel' then
      perform app.visit_cancelled_by_customer(m.id, v_now);
      v_done := true;
    elsif p_to is not null then
      select x into v_slot from jsonb_array_elements(public.visit_slots_for_call(p_tenant_id, 8, 800)) x where (x ->> 'starts_at')::timestamptz = p_to;   -- the times a caller is told: opening hours, places, calendar, the coming week
      if v_slot is not null then
        update public.booking_offers set state = 'superseded' where tenant_id = p_tenant_id and lead_id = m.lead_id and state = 'open';
        insert into public.booking_offers (id, tenant_id, lead_id, for_visit, language, slots, expires_at)
        values (gen_random_uuid(), p_tenant_id, m.lead_id, m.id, p_language, jsonb_build_array(jsonb_build_object('n', 1, 'date', v_slot ->> 'date', 'start', v_slot ->> 'start', 'starts_at', v_slot -> 'starts_at')), v_now + interval '5 minutes');
        v_got := public.appointment_book_choice(p_tenant_id, m.lead_id, 1, extensions.uuid_generate_v5(extensions.uuid_ns_url(), 'sme-ai-visit-move-call:' || p_call_id::text || ':' || m.id::text));
        v_done := v_got ->> 'status' = 'booked' and (v_got ->> 'moved')::boolean;
        if not v_done then
          update public.booking_offers set state = 'superseded' where tenant_id = p_tenant_id and lead_id = m.lead_id and state = 'open';   -- a number written in the chat must not pick it later
        end if;
      end if;
    end if;
  end if;

  update workspace.visit_change_requests set status = 'superseded', decided_at = now() where tenant_id = p_tenant_id and visit_id = m.id and status = 'open';   -- their last word counts
  insert into workspace.visit_change_requests (tenant_id, visit_id, call_id, wish, from_at, to_at, clear, status)
  values (p_tenant_id, m.id, p_call_id, p_wish, m.starts_at, p_to, p_clear, case when v_done then 'done' else 'open' end) returning * into r;
  perform app.write_audit_event(p_tenant_id, 'visits.changed_on_call', 'store_visit', m.id, null, jsonb_build_object('wish', p_wish, 'status', r.status, 'clear', p_clear, 'call_id', p_call_id));
  return jsonb_build_object('status', r.status, 'id', r.id, 'replayed', false);
end;
$$;
comment on function public.phone_visit_change(uuid, uuid, text, uuid, text, timestamptz, timestamptz, text, boolean) is 'The phone server, when the call is over: the caller''s own visit is moved or cancelled (done), or the team is asked (open). Never another number''s visit, never twice for one call.';
revoke all on function public.phone_visit_change(uuid, uuid, text, uuid, text, timestamptz, timestamptz, text, boolean) from public, anon, authenticated, service_role;
grant execute on function public.phone_visit_change(uuid, uuid, text, uuid, text, timestamptz, timestamptz, text, boolean) to authenticated;

-- a wish of an earlier call that nobody booked yet, and a new wish of the same number: only the last one is on Today
create function public.phone_visit_ask_close(p_tenant_id uuid, p_call_id uuid, p_phone text, p_old_call uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  o public.phone_calls;
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  if p_call_id is null or p_old_call is null or p_call_id = p_old_call or p_phone is null or p_phone !~ '^\+[0-9]{8,15}$' then
    perform app.phone_error('invalid');
  end if;
  select c.* into o from public.phone_calls c join public.call_back_numbers n on n.tenant_id = c.tenant_id and n.call_id = c.id and n.cleared_at is null and app.phone_norm(n.caller_phone) = app.phone_norm(p_phone)
   where c.tenant_id = p_tenant_id and c.id = p_old_call and c.direction = 'inbound' and c.ended_at is not null for update of c;
  if not found or o.handled_at is not null or not exists (select 1 from public.phone_calls x where x.tenant_id = p_tenant_id and x.id = p_call_id and x.direction = 'inbound' and x.created_at >= o.created_at) then
    return '{"status": "gone"}'::jsonb;
  end if;
  if coalesce(o.end_reason, '') = 'handover' or coalesce(o.captured ? 'handover', false) or coalesce(o.captured ->> 'follow_up', o.follow_up, '') in ('asked_to_be_called', 'question') or o.callback_at is not null or coalesce(o.category, '') = 'call_back_later' then
    return '{"status": "kept"}'::jsonb;   -- it owes the caller something else too
  end if;
  update public.phone_calls set handled_at = now(), handled_by = auth.uid() where id = o.id;
  update public.call_back_numbers set caller_phone = null, cleared_at = now() where tenant_id = p_tenant_id and call_id = o.id and cleared_at is null;
  return '{"status": "closed"}'::jsonb;
end;
$$;
comment on function public.phone_visit_ask_close(uuid, uuid, text, uuid) is 'The phone server: the same number asked for another time (or none), so its older, not yet booked wish leaves Today.';
revoke all on function public.phone_visit_ask_close(uuid, uuid, text, uuid) from public, anon, authenticated, service_role;
grant execute on function public.phone_visit_ask_close(uuid, uuid, text, uuid) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ the shop's side
create function app.visit_changes(p_tenant uuid) returns table (id uuid, visit_id uuid, call_id uuid, lead_id uuid, customer text, wish text, status text, clear boolean, from_at timestamptz, to_at timestamptz, created_at timestamptz)
language sql
stable
security definer
set search_path = ''
as $$
  select r.id, r.visit_id, r.call_id, v.lead_id, k.full_name, r.wish, r.status, r.clear, r.from_at, r.to_at, r.created_at
    from workspace.visit_change_requests r
    join public.store_visits v on v.tenant_id = r.tenant_id and v.id = r.visit_id
    left join public.contacts k on k.tenant_id = v.tenant_id and k.id = v.contact_id and k.erased_at is null
   where auth.uid() is not null and app.has_tenant_role(p_tenant, array['owner', 'admin', 'sales']::public.app_role[]) and r.tenant_id = p_tenant
     and (r.status = 'open' and v.status in ('booked', 'confirmed') and v.starts_at = r.from_at and v.starts_at > app.visit_now()   -- somebody moved or cancelled it meanwhile: nothing is left to decide
          or r.status = 'done' and r.seen_at is null and r.created_at > now() - interval '48 hours')
$$;
revoke all on function app.visit_changes(uuid) from public, anon, service_role;
grant execute on function app.visit_changes(uuid) to authenticated;   -- today_summary runs as the person who asks

create function public.visit_change_list(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.visit_error('deny');
  end if;
  return coalesce((select jsonb_agg(to_jsonb(x) order by (x.status = 'open') desc, x.created_at desc) from (select * from app.visit_changes(p_tenant_id) c order by (c.status = 'open') desc, c.created_at desc limit 100) x), '[]'::jsonb);
end;
$$;
comment on function public.visit_change_list(uuid) is 'Owner, Admin and Sales: what callers want changed (open) and what the assistant changed on a call in the last two days (done).';
revoke all on function public.visit_change_list(uuid) from public, anon, authenticated, service_role;
grant execute on function public.visit_change_list(uuid) to authenticated;

create function public.visit_change_decide(p_tenant_id uuid, p_id uuid, p_decision text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  r workspace.visit_change_requests;
  m public.store_visits;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.visit_error('deny');
  end if;
  if p_id is null or p_decision is null or p_decision not in ('accept', 'decline', 'seen') then
    perform app.visit_error('invalid');
  end if;
  select * into r from workspace.visit_change_requests q where q.tenant_id = p_tenant_id and q.id = p_id for update;
  if not found then
    perform app.visit_error('reference');
  end if;
  if p_decision = 'seen' then
    if r.status <> 'done' then
      perform app.visit_error('state');
    end if;
    update workspace.visit_change_requests set seen_at = coalesce(seen_at, now()) where id = r.id;
    return jsonb_build_object('id', r.id, 'status', r.status, 'visit_id', r.visit_id, 'replayed', r.seen_at is not null);
  end if;
  if (p_decision, r.status) in (('accept', 'accepted'), ('decline', 'declined')) then
    return jsonb_build_object('id', r.id, 'status', r.status, 'visit_id', r.visit_id, 'replayed', true);
  end if;
  if r.status <> 'open' then
    perform app.visit_error('state');
  end if;
  if p_decision = 'accept' then
    if r.wish = 'move' and r.to_at is null then
      perform app.visit_error('invalid');   -- no time was agreed: the person picks one in Visits
    end if;
    select * into m from public.store_visits v where v.tenant_id = p_tenant_id and v.id = r.visit_id for update;
    if m.status not in ('booked', 'confirmed') or m.starts_at <> r.from_at then
      perform app.visit_error('state');
    end if;
    if r.wish = 'cancel' then
      perform public.visit_step(p_tenant_id, m.id, 'cancel', 'cancelled by the customer');
    else
      perform public.visit_change(p_tenant_id, m.id, (r.to_at at time zone 'Asia/Kolkata')::date, to_char(r.to_at at time zone 'Asia/Kolkata', 'HH24:MI'), null, null, null, null);
    end if;
  end if;
  update workspace.visit_change_requests set status = case p_decision when 'accept' then 'accepted' else 'declined' end, decided_at = now(), decided_by = auth.uid() where id = r.id returning * into r;
  perform app.write_audit_event(p_tenant_id, 'visits.change_request', 'store_visit', r.visit_id, null, jsonb_build_object('wish', r.wish, 'status', r.status));
  return jsonb_build_object('id', r.id, 'status', r.status, 'visit_id', r.visit_id, 'replayed', false);
end;
$$;
comment on function public.visit_change_decide(uuid, uuid, text) is 'Owner, Admin and Sales: accept (the visit is moved or cancelled by the usual functions), decline (it stays), or seen (what the assistant already did).';
revoke all on function public.visit_change_decide(uuid, uuid, text) from public, anon, authenticated, service_role;
grant execute on function public.visit_change_decide(uuid, uuid, text) to authenticated;

do $patch$
declare
  v_def text;
  x     record;
begin
  for x in select * from (values
    ('public.scheduler_visit_wish(uuid, text, integer)'::regprocedure,
     $a$    update public.store_visits set status = 'cancelled', closed_at = v_now, cancel_reason = 'cancelled by the customer', updated_by = auth.uid() where id = m.id;
    update public.booking_offers set state = 'superseded' where tenant_id = e.tenant_id and lead_id = e.lead_id and state = 'open';
$a$, $b$    perform app.visit_cancelled_by_customer(m.id, v_now);   -- 998855: the phone uses it too
$b$),
    ('public.today_summary(uuid)'::regprocedure,
     $a$    union all
    select u.kind, u.id, 'Voice credits'::text$a$, $b$    union all
    select 'visit_change_requested', vc.id, coalesce(vc.customer, 'A caller'), null::text, 'followup_desk',   -- 998855
           vc.wish || '|' || to_char(vc.from_at at time zone 'utc', 'YYYY-MM-DD"T"HH24:MI:SS"+00:00"') || '|' || coalesce(to_char(vc.to_at at time zone 'utc', 'YYYY-MM-DD"T"HH24:MI:SS"+00:00"'), '') || '|' || case when vc.clear then 'clear' else 'ask' end,
           null::bigint, vc.created_at, 'phone_call', vc.call_id
      from app.visit_changes(p_tenant_id) vc
     where v_reader and vc.status = 'open'
    union all
    select u.kind, u.id, 'Voice credits'::text$b$),
    ('app.erase_tenant(public.erasure_requests)'::regprocedure,
     $a$  delete from workspace.customer_checks where tenant_id = r.tenant_id;$a$, $b$  delete from workspace.visit_change_requests where tenant_id = r.tenant_id;   -- 998855
  get diagnostics n = row_count;
  v_counts := app.erasure_add(v_counts, 'visit_change_requests.deleted', n);
  delete from workspace.customer_checks where tenant_id = r.tenant_id;$b$),
    -- one person's erasure: what they wanted changed goes too (times only, but they say when this person meant to come)
    ('app.erase_contact(public.erasure_requests)'::regprocedure,
     $a$  -- job AS: the store visits of this person's leads$a$, $b$  delete from workspace.visit_change_requests q   -- 998855
   where q.tenant_id = r.tenant_id
     and (exists (select 1 from public.store_visits v where v.tenant_id = q.tenant_id and v.id = q.visit_id
                   and (v.contact_id = c.id or v.lead_id in (select l.id from public.leads l where l.tenant_id = q.tenant_id and l.contact_id = c.id)))
          or exists (select 1 from public.phone_calls p where p.tenant_id = q.tenant_id and p.id = q.call_id and p.contact_id = c.id));
  get diagnostics n = row_count;
  v_counts := app.erasure_add(v_counts, 'visit_change_requests.deleted', n);
  -- job AS: the store visits of this person's leads$b$)) as t(fn, old, new) loop
    v_def := pg_get_functiondef(x.fn);
    if char_length(v_def) - char_length(replace(v_def, x.old, '')) <> char_length(x.old) then
      raise exception 'call visit changes: % is not the function this migration was written for', x.fn;
    end if;
    execute replace(v_def, x.old, x.new);
  end loop;
end
$patch$;
