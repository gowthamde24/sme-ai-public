-- A number that answers our offer of times, or our question "which visit", is good for a day (27 Dec 2026; follows 20261231998856). docs/contracts/appointments.md section 8.
--
-- Customers often answer hours later, and after 30 minutes a plain "3" got no useful answer. Now:
--   * an offer of times (public.appointment_offer_slots) is good for 24 hours (booking_offers.expires_at), as long as nothing newer was offered;
--   * the time that the number names is checked again when it comes (public.appointment_book_choice): free = booked or moved as before; less than 2 hours away or past = 'taken', and the caller
--     sends a fresh list of times (never silence);
--   * the numbered question "which visit" (workspace.visit_asks, read by public.scheduler_visit_wish and public.scheduler_visit_words_pending) is good for 24 hours too.
-- What the 30 minutes also did: a bare "3" an hour later may answer something ELSE the business wrote since (a numbered list in another reply). So an offer counts only while it is the last thing
-- the business said to them: no message in the outbox to this customer made more than 2 minutes after the offer (the offer's own message goes in the same step), and no message from the shop's WhatsApp
-- phone app since. Else 'no_offer': a move gets a fresh list, a new booking is an ordinary message. "Which visit" keeps its own rule (app.visit_link: our last message before the number was about a visit).
-- No place is held by an offer, before or now. The 2-hour rule of 998856 still holds for the message with the number, counted from when the customer wrote it.
-- WAY BACK (a new migration): put back the texts that the patches below replace (each names its old text).

set local lock_timeout = '5s';

do $patch$
declare
  v_def text;
  r     record;
begin
  for r in select * from (values
    ('public.appointment_offer_slots(uuid, uuid, text, integer, integer, uuid)'::regprocedure,
     $a$v_list, v_now + interval '30 minutes');$a$,
     $b$v_list, v_now + interval '24 hours');   -- 998857: good for a day$b$),
    ('public.appointment_book_choice(uuid, uuid, integer, uuid, integer)'::regprocedure,
     $a$  if not found or o.expires_at <= v_now then
    return jsonb_build_object('status', 'no_offer');
  end if;
$a$, $b$  if not found or o.expires_at <= v_now then
    return jsonb_build_object('status', 'no_offer');
  end if;
  -- 998857: only while the offer is the last thing the business said to them (a bare number may answer something written since)
  if exists (select 1 from public.outbox_messages m where m.tenant_id = p_tenant_id and m.lead_id = p_lead_id and m.status in ('queued', 'needs_approval', 'sent')
                and m.created_at > o.created_at + interval '2 minutes' and m.created_at <= v_now)
     or app.wa_person_on_phone(p_tenant_id, p_lead_id, o.created_at + interval '2 minutes') then
    return jsonb_build_object('status', 'no_offer');
  end if;
$b$),
    ('public.appointment_book_choice(uuid, uuid, integer, uuid, integer)'::regprocedure,
     $a$  if v_pick is null then
    return jsonb_build_object('status', 'bad_choice');
  end if;
$a$, $b$  if v_pick is null then
    return jsonb_build_object('status', 'bad_choice');
  end if;
  if (v_pick ->> 'starts_at')::timestamptz < v_now + interval '2 hours' then   -- 998857: too near or past now: the caller offers fresh times
    return jsonb_build_object('status', 'taken');
  end if;
$b$),
    ('public.scheduler_visit_words_pending(integer)'::regprocedure,
     $a$a.at <= z.received_at and a.at > v_now - interval '30 minutes' from workspace.visit_asks a$a$,
     $b$a.at <= z.received_at and a.at > v_now - interval '24 hours' from workspace.visit_asks a$b$),
    ('public.scheduler_visit_wish(uuid, text, integer)'::regprocedure,
     $a$or l.at > e.received_at or l.at <= v_now - interval '30 minutes'$a$,
     $b$or l.at > e.received_at or l.at <= v_now - interval '24 hours'$b$)
  ) as x(fn, old, new) loop
    v_def := pg_get_functiondef(r.fn);
    if char_length(v_def) - char_length(replace(v_def, r.old, '')) <> char_length(r.old) then
      raise exception 'visit number day: % is not the one this migration was written for: %', r.fn, left(r.old, 60);
    end if;
    execute replace(v_def, r.old, r.new);
  end loop;
end;
$patch$;
