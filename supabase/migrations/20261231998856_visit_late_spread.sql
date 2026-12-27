-- Visit replies that come hours late, and offered times that are spread out (27 Dec 2026, seen live: the first worker run after 998848 answered a RESCHEDULE of 12:37 at 17:09, and the three times offered
-- to move a visit were back to back on one morning). docs/contracts/appointments.md, "When a customer answers our visit message". For every business type.
--
-- 1. A RESCHEDULE / CANCEL that is older than 2 hours when it is first read gets NO automatic answer and changes nothing: the worker was down, or the release came after it, and an answer hours later is
--    wrong. A person reads the chat instead: the worker writes the open item for the team (as for an unpaid account), the "Needs you" of the shop.
--      * public.scheduler_visit_words_pending  every message it hands over says `late` (older than 2 hours now). The worker of after this treats it like `unpaid`.
--      * public.scheduler_visit_wish           answers status 'late' for such a message and cancels nothing (a cancel that this very message carried out already keeps its answer).
--      * public.scheduler_visit_words_submit   makes no message for it: it writes the message down as looked at ('other', and the usual reply leaves it alone) and answers outcome 'late'.
--    The worker of before this (it does not read `late`) reaches the same end: no cancel, no message, the team is told, the message is not handed over again. An offer of new times runs out after
--    30 minutes, so a late number never books.
-- 2. The times offered in a chat (app.visit_offer_times, read by public.appointment_offer_slots: to move a visit, and for a new visit in the chat): never earlier than 2 hours from now, at most two on one
--    day and those at least 2 hours apart, then the next open days. For a move, never the time the customer has already. The free places, the opening hours, the breaks and closed days are read as before
--    (public.visit_slots_for_call); the times of a phone call are not changed.
-- Order: this, then the worker (the API does not read any of it). Additive for the API and the worker of before.
-- WAY BACK (a new migration): put back the four texts that the patches below replace (each names its old text), then drop app.visit_offer_times.

set local lock_timeout = '5s';

create function app.visit_offer_times(p_tenant uuid, p_days integer, p_limit integer, p_not timestamptz) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_now  timestamptz := app.visit_now();
  v_out  jsonb := '[]'::jsonb;
  v_day  text;
  v_n    integer := 0;
  v_last timestamptz;
  v_at   timestamptz;
  s      jsonb;
begin
  -- every free time of these days (more than 12 asked for: each free time, and a line for a day without one, which has no starts_at)
  for s in select x from jsonb_array_elements(public.visit_slots_for_call(p_tenant, least(greatest(p_days, 1), 8), 800)) x
            where x ? 'starts_at' order by (x ->> 'starts_at')::timestamptz loop
    v_at := (s ->> 'starts_at')::timestamptz;
    continue when v_at < v_now + interval '2 hours';
    continue when p_not is not null and v_at = p_not;   -- the time they have already
    if v_day is distinct from s ->> 'date' then
      v_day := s ->> 'date';
      v_n := 0;
      v_last := null;
    end if;
    continue when v_n >= 2 or (v_last is not null and v_at < v_last + interval '2 hours');
    v_out := v_out || jsonb_build_array(jsonb_build_object('date', s -> 'date', 'start', s -> 'start', 'starts_at', s -> 'starts_at'));
    v_n := v_n + 1;
    v_last := v_at;
    exit when jsonb_array_length(v_out) >= p_limit;
  end loop;
  return v_out;
end;
$$;
comment on function app.visit_offer_times(uuid, integer, integer, timestamptz) is 'The times a chat offers: from 2 hours on, at most two a day and 2 hours apart, never the visit''s own time (998856).';
revoke all on function app.visit_offer_times(uuid, integer, integer, timestamptz) from public, anon, authenticated, service_role;

do $patch$
declare
  v_def text;
  r     record;
begin
  for r in select * from (values
    ('public.appointment_offer_slots(uuid, uuid, text, integer, integer, uuid)'::regprocedure,
     $a$  v_slots := public.visit_slots_for_call(p_tenant_id, p_days, p_limit);$a$,
     $b$  v_slots := app.visit_offer_times(p_tenant_id, p_days, p_limit, v_visit.starts_at);   -- 998856: spread out, from 2 hours on, not the time they have$b$),
    ('public.scheduler_visit_words_pending(integer)'::regprocedure,
     $a$'unpaid', app.billing_read_only(z.tenant_id),$a$,
     $b$'unpaid', app.billing_read_only(z.tenant_id), 'late', z.received_at <= v_now - interval '2 hours',$b$),
    ('public.scheduler_visit_wish(uuid, text, integer)'::regprocedure,
     $a$    return jsonb_build_object('status', 'cancelled', 'visit_id', a.visit_id, 'starts_at', (select v.starts_at from public.store_visits v where v.id = a.visit_id));
  end if;
$a$, $b$    return jsonb_build_object('status', 'cancelled', 'visit_id', a.visit_id, 'starts_at', (select v.starts_at from public.store_visits v where v.id = a.visit_id));
  end if;
  if e.received_at <= v_now - interval '2 hours' then   -- 998856: hours late; nothing is changed by itself, a person reads it
    return jsonb_build_object('status', 'late');
  end if;
$b$),
    ('public.scheduler_visit_words_submit(uuid, text, text, text, boolean)'::regprocedure,
     $a$  select l.contact_id into v_who from public.leads l where l.tenant_id = e.tenant_id and l.id = e.lead_id;
$a$, $b$  if e.received_at <= v_now - interval '2 hours' then   -- 998856: an answer hours later is wrong; looked at, and the usual reply leaves it alone too
    insert into workspace.visit_words (enquiry_id, workspace_id, result) values (e.id, e.tenant_id, 'other');
    insert into workspace.auto_reply_done (enquiry_id, workspace_id, result, note) values (e.id, e.tenant_id, 'skipped', 'too late for an automatic answer');
    return jsonb_build_object('outcome', 'late');
  end if;
  select l.contact_id into v_who from public.leads l where l.tenant_id = e.tenant_id and l.id = e.lead_id;
$b$)
  ) as x(fn, old, new) loop
    v_def := pg_get_functiondef(r.fn);
    if char_length(v_def) - char_length(replace(v_def, r.old, '')) <> char_length(r.old) then
      raise exception 'visit late spread: % is not the one this migration was written for: %', r.fn, left(r.old, 60);
    end if;
    execute replace(v_def, r.old, r.new);
  end loop;
end;
$patch$;
