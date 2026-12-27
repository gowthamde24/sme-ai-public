-- Corrections to 20261231998856, 857 and 858 (27 Dec 2026, review). They always go together, in this order. docs/contracts/appointments.md section 8. For every business type.
--
-- 1. A number that answers an offer (public.appointment_book_choice):
--      * a time is offered from 2 hours on and may be chosen until 30 minutes before it. Before this, choosing asked for 2 hours again, so the first time offered was refused minutes later;
--      * nearer than that, or past: 'too_near'. The shop closed then, or its times were changed: 'not_open'. 'taken' only when somebody else really has it: each gets its own true words from the caller;
--      * the offer counts while it is the last thing the customer GOT from the business before the number: what was SENT (sent_at) and what the shop wrote from its phone, in every conversation of this person and of every contact with the same number (one phone saved twice is one WhatsApp chat). A draft that waits
--        for an OK, and a message still in the queue, reached nobody. The offer's own message is known by its id (the answer to the message that asked), not by a window of 2 minutes. The away message has no topic;
--      * a number that was written before the offer was made does not answer it (a message that is looked at again).
--      * a customer who has a coming visit by now (the shop booked it) gets no second one: 'have_visit', with its time. Before this the same time failed with an error and was tried again for a day;
--      * the visit that was to be moved is cancelled: 'no_visit' with its time, and the offer stays as it is, so that a repeated try ends the same way.
--    booking_offers.created_at is now the clock of the outbox, like everything it is compared with. (In production they are the same.)
-- 2. public.scheduler_visit_wish: 'late' says which visit and which wish, so that the caller can tell the team; no visit = nothing to tell.
-- 3. A visit whose time passed while its RESCHEDULE / CANCEL was waiting: the message is handed over as `late` (public.scheduler_visit_words_pending, app.visit_words_open), so the team gets the item. Before this it was dropped.
-- 4. A number that answers an offer to move a visit which the shop cancelled meanwhile is handed over too (public.scheduler_visit_words_pending, app.visit_words_open): the team gets the item. Before this nobody heard of it when
--    automatic replies were off.
-- 5. A number that is read late may still act when its offer stands and the time is free: the customer asked for exactly that. public.scheduler_visit_words_submit lets the answer go when this message booked or moved. Anything else
--    that is late stays unanswered (998856).
-- Order: this, then the worker. The worker of before knows neither 'too_near' nor 'not_open': a move gets fresh times without a reason, a new booking the usual reply.
-- WAY BACK (a new migration): put back the texts that the patches below replace (each names its old text), then drop app.visit_offer_stands and the index booking_offers_moves_idx.

set local lock_timeout = '5s';

create index booking_offers_moves_idx on public.booking_offers (expires_at) where state = 'open' and for_visit is not null;

create function app.visit_offer_stands(o public.booking_offers, p_at timestamptz) returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  with chats as (
    select l.id from public.leads l where l.tenant_id = o.tenant_id and l.id = o.lead_id
    union
    select l2.id from public.leads l join public.leads l2 on l2.tenant_id = l.tenant_id and l2.contact_id = l.contact_id where l.tenant_id = o.tenant_id and l.id = o.lead_id
    union   -- the same number, saved as another contact
    select l2.id from public.leads l join suppression.contact_keys k on k.tenant_id = l.tenant_id and k.contact_id = l.contact_id
                                     join suppression.contact_keys k2 on k2.tenant_id = k.tenant_id and k2.phone_hmac = k.phone_hmac
                                     join public.leads l2 on l2.tenant_id = k2.tenant_id and l2.contact_id = k2.contact_id where l.tenant_id = o.tenant_id and l.id = o.lead_id
  )
  select o.created_at <= p_at
     and not exists (select 1 from public.outbox_messages om
                      where om.tenant_id = o.tenant_id and om.lead_id in (select c.id from chats c) and om.status = 'sent' and om.sent_at > o.created_at and om.sent_at <= p_at
                        -- the offer's own message: the answer to the newest words the customer had written when the offer was made
                        and om.id is distinct from (select md5('auto-reply:' || x.id::text)::uuid from public.enquiries x
                                                     where x.tenant_id = o.tenant_id and x.lead_id = o.lead_id and x.channel = 'whatsapp' and x.received_at <= o.created_at and coalesce(left(x.body, 1), '') <> '['
                                                     order by x.received_at desc, x.id desc limit 1)
                        and not exists (select 1 from workspace.away_reply_done d where d.workspace_id = om.tenant_id and d.outbox_message_id = om.id))
     and not exists (select 1 from integrations.wa_phone_messages p where p.tenant_id = o.tenant_id and p.lead_id in (select c.id from chats c) and p.sent_at > o.created_at and p.sent_at <= p_at)
     and not exists (select 1 from public.leads l join suppression.contact_keys k on k.tenant_id = l.tenant_id and k.contact_id = l.contact_id
                                             join integrations.wa_phone_messages p on p.tenant_id = k.tenant_id and p.phone_hmac = k.phone_hmac
                      where l.tenant_id = o.tenant_id and l.id = o.lead_id and p.sent_at > o.created_at and p.sent_at <= p_at)
$$;
comment on function app.visit_offer_stands(public.booking_offers, timestamptz) is 'The offer of times is the last thing the customer got from the business before p_at: a bare number then answers it.';
revoke all on function app.visit_offer_stands(public.booking_offers, timestamptz) from public, anon, authenticated, service_role;

do $patch$
declare
  v_def text;
  r     record;
begin
  for r in select * from (values
    -- 1. the offer and the number
    ('public.appointment_offer_slots(uuid, uuid, text, integer, integer, uuid)'::regprocedure,
     $a$insert into public.booking_offers (id, tenant_id, lead_id, for_visit, language, slots, expires_at) values (v_id, p_tenant_id, p_lead_id, p_visit_id, p_language, v_list, v_now + interval '24 hours');$a$,
     $b$insert into public.booking_offers (id, tenant_id, lead_id, for_visit, language, slots, created_at, expires_at) values (v_id, p_tenant_id, p_lead_id, p_visit_id, p_language, v_list, v_now, v_now + interval '24 hours');$b$),
    ('public.appointment_book_choice(uuid, uuid, integer, uuid, integer)'::regprocedure,
     $a$  -- 998857: only while the offer is the last thing the business said to them (a bare number may answer something written since)
  if exists (select 1 from public.outbox_messages om where om.tenant_id = p_tenant_id and om.lead_id = p_lead_id and om.status in ('queued', 'needs_approval', 'sent')
                and om.created_at > o.created_at + interval '2 minutes' and om.created_at <= v_now)
     or app.wa_person_on_phone(p_tenant_id, p_lead_id, o.created_at + interval '2 minutes') then$a$,
     $b$  -- 998859: only while the offer is the last thing that reached them before the number (a bare number may answer something written since)
  if not app.visit_offer_stands(o, coalesce((select e.received_at from public.enquiries e
                                              where e.tenant_id = p_tenant_id and e.lead_id = p_lead_id and e.channel = 'whatsapp' and e.received_at > v_now - interval '25 hours'
                                                and extensions.uuid_generate_v5(extensions.uuid_ns_url(), 'sme-ai-appointment:' || p_tenant_id::text || ':' || p_lead_id::text || ':' || e.id::text) = p_visit_id limit 1), v_now)) then$b$),
    ('public.appointment_book_choice(uuid, uuid, integer, uuid, integer)'::regprocedure,
     $a$  select x into v_pick from jsonb_array_elements(o.slots) x where (x ->> 'n')::integer = p_choice;$a$,
     $b$  if o.for_visit is null then   -- 998859: they have a visit by now: no second one
    select * into v_old from public.store_visits x where x.tenant_id = p_tenant_id and x.lead_id = p_lead_id and x.status in ('booked', 'confirmed', 'arrived') and x.starts_at > v_now order by x.starts_at, x.id limit 1;
    if found then
      return jsonb_build_object('status', 'have_visit', 'visit_id', v_old.id, 'starts_at', v_old.starts_at);
    end if;
  end if;
  select x into v_pick from jsonb_array_elements(o.slots) x where (x ->> 'n')::integer = p_choice;$b$),
    ('public.appointment_book_choice(uuid, uuid, integer, uuid, integer)'::regprocedure,
     $a$        update public.booking_offers set state = 'superseded' where id = o.id;
        return jsonb_build_object('status', 'no_visit');$a$,
     $b$        return jsonb_build_object('status', 'no_visit', 'starts_at', (select x.starts_at from public.store_visits x where x.id = o.for_visit and x.tenant_id = p_tenant_id));   -- 998859: the team is told$b$),
    ('public.appointment_book_choice(uuid, uuid, integer, uuid, integer)'::regprocedure,
     $a$  if (v_pick ->> 'starts_at')::timestamptz < v_now + interval '2 hours' then   -- 998857: too near or past now: the caller offers fresh times
    return jsonb_build_object('status', 'taken');$a$,
     $b$  if (v_pick ->> 'starts_at')::timestamptz < v_now + interval '30 minutes' then   -- 998859: offered from 2 hours on, chosen until 30 minutes before: the caller says so and offers fresh times
    return jsonb_build_object('status', 'too_near');$b$),
    ('public.appointment_book_choice(uuid, uuid, integer, uuid, integer)'::regprocedure,
     $a$      return jsonb_build_object('status', 'taken');   -- somebody else got it first: the caller offers new times
$a$, $b$      return jsonb_build_object('status', 'taken');   -- somebody else got it first: the caller offers new times
    when sqlstate 'SM511' or sqlstate 'SM512' then
      return jsonb_build_object('status', 'not_open');   -- 998859: the shop closed that day, or changed its times, since the offer
    when sqlstate 'SM514' then
      return jsonb_build_object('status', 'too_near');
$b$),
    -- 2. what was late
    ('public.scheduler_visit_wish(uuid, text, integer)'::regprocedure,
     $a$  if e.received_at <= v_now - interval '2 hours' then   -- 998856: hours late; nothing is changed by itself, a person reads it
    return jsonb_build_object('status', 'late');
  end if;$a$,
     $b$  declare   -- 998856: hours late, or the visit's time passed meanwhile (998859): nothing is changed by itself, a person reads it
    v_had public.store_visits;
  begin
    select v.* into v_had from public.store_visits v
     where v.tenant_id = e.tenant_id and v.lead_id = e.lead_id and v.status in ('booked', 'confirmed') and v.starts_at > e.received_at
     order by (v.starts_at > v_now) desc, (v.id is not distinct from (select q.visit_id from app.visit_last_said(e.tenant_id, e.lead_id, e.received_at) q)) desc, v.starts_at, v.id limit 1;
    if e.received_at <= v_now - interval '2 hours' or v_had.starts_at <= v_now then
      return jsonb_build_object('status', 'late', 'visit_id', v_had.id, 'starts_at', v_had.starts_at,
                                'wish', case when p_wish = 'move' then 'move' when p_wish = 'cancel_visit' or p_wish in ('cancel', 'cancel_it') and app.visit_link(e.tenant_id, e.lead_id, e.received_at) is not null then 'cancel' else 'tell' end);
    end if;
  end;$b$),
    -- 3. the visit's time passed while the message was waiting
    ('app.visit_words_open(public.enquiries, timestamptz)'::regprocedure,
     $a$v.status in ('booked', 'confirmed') and v.starts_at > p_now and app.visit_told(v, e.received_at)$a$,
     $b$v.status in ('booked', 'confirmed') and v.starts_at > e.received_at and app.visit_told(v, e.received_at)$b$),
    ('app.visit_words_open(public.enquiries, timestamptz)'::regprocedure,
     $a$  select (exists (select 1 from workspace.visit_asks a where a.enquiry_id = e.id and a.done)
$a$, $b$  select (exists (select 1 from workspace.visit_asks a where a.enquiry_id = e.id and a.done)
          -- 998859: a number for an offer to move a visit that the shop cancelled meanwhile
          or (e.body ~ '^\s*[1-9]\s*[.)]?\s*$' and exists (select 1 from public.booking_offers b join public.store_visits v on v.tenant_id = b.tenant_id and v.id = b.for_visit
                where b.tenant_id = e.tenant_id and b.lead_id = e.lead_id and b.state = 'open' and b.expires_at > p_now and v.status = 'cancelled' and app.visit_offer_stands(b, e.received_at)))
$b$),
    ('public.scheduler_visit_words_submit(uuid, text, text, text, boolean)'::regprocedure,
     $a$  if e.received_at <= v_now - interval '2 hours' then   -- 998856$a$,
     $b$  if e.received_at <= v_now - interval '2 hours'
     and not exists (select 1 from public.booking_offers b where b.tenant_id = e.tenant_id and b.lead_id = e.lead_id and b.used_by = extensions.uuid_generate_v5(extensions.uuid_ns_url(), 'sme-ai-appointment:' || e.tenant_id::text || ':' || e.lead_id::text || ':' || e.id::text)) then   -- 998859: this number booked or moved: they hear it; 998856$b$),
    ('public.scheduler_visit_words_submit(uuid, text, text, text, boolean)'::regprocedure,
     $a$and v.starts_at > v_now - interval '24 hours' and app.visit_told(v, e.received_at)) then$a$,
     $b$and v.starts_at > v_now - interval '24 hours'
                       and (app.visit_told(v, e.received_at) or exists (select 1 from public.booking_offers b where b.tenant_id = v.tenant_id and b.for_visit = v.id and b.created_at <= e.received_at and b.expires_at > v_now))) then   -- (998859: or times to move it were offered)$b$),
    ('public.scheduler_visit_words_pending(integer)'::regprocedure,
     $a$'late', z.received_at <= v_now - interval '2 hours',$a$,
     $b$'late', z.received_at <= v_now - interval '2 hours' or (z.starts_at <= v_now and not exists (select 1 from workspace.visit_asks a where a.enquiry_id = z.id and a.done)),$b$),
    ('public.scheduler_visit_words_pending(integer)'::regprocedure,
     $a$v.status in ('booked', 'confirmed') and v.starts_at > v_now)) as starts_at$a$,
     $b$v.status in ('booked', 'confirmed') and v.starts_at > v_now),
                        (select max(v.starts_at) from public.store_visits v where v.tenant_id = e.tenant_id and v.lead_id = e.lead_id and v.status in ('booked', 'confirmed') and v.starts_at > e.received_at),   -- (998859: passed meanwhile; or cancelled by the shop after an offer to move it)
                        (select v.starts_at from public.booking_offers b join public.store_visits v on v.tenant_id = b.tenant_id and v.id = b.for_visit where b.tenant_id = e.tenant_id and b.lead_id = e.lead_id and b.state = 'open' order by b.created_at desc limit 1)) as starts_at$b$),
    ('public.scheduler_visit_words_pending(integer)'::regprocedure,
     $a$from public.store_visits x where x.status in ('booked', 'confirmed') and x.starts_at > v_now$a$,
     $b$from public.store_visits x where x.status in ('booked', 'confirmed') and x.starts_at > v_now - interval '24 hours'
                union select b.tenant_id, b.lead_id from public.booking_offers b join public.store_visits x on x.tenant_id = b.tenant_id and x.id = b.for_visit where b.state = 'open' and b.for_visit is not null and b.expires_at > v_now and x.status = 'cancelled'$b$),
    -- a message of the shop that is still in the queue, or went after the number, does not come between the offer and the number
    ('public.scheduler_visit_words_pending(integer)'::regprocedure,
     $a$and m.source = 'owner' and m.status in ('queued', 'sent') and m.created_at >= b.created_at)$a$,
     $b$and m.source = 'owner' and m.status = 'sent' and m.sent_at > b.created_at and m.sent_at <= z.received_at)$b$)
  ) as x(fn, old, new) loop
    v_def := pg_get_functiondef(r.fn);
    if char_length(v_def) - char_length(replace(v_def, r.old, '')) <> char_length(r.old) then
      raise exception 'visit late corrections: % is not the one this migration was written for: %', r.fn, left(r.old, 80);
    end if;
    execute replace(v_def, r.old, r.new);
  end loop;
end;
$patch$;
