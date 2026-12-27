-- Replies to our own visit messages, and an evening reminder that does not follow on the heels of a confirmation (27 Dec 2026, seen live: a visit confirmed at 17:49, reminded at 18:00, and "Reschedule" at 18:07 got no answer).
-- docs/contracts/appointments.md, "When a customer answers our visit message". For every business type.
--
-- 1. Our visit message asks for the words RESCHEDULE and CANCEL, so they are answered whatever the business's other switches are: automatic replies off, no AI employee on WhatsApp, the assistant off in this chat, "Is this a customer?"
--    open, a person on the phone app some hours before. public.scheduler_visit_words_pending hands these customers' messages to the worker: a coming visit (booked or confirmed), a message about it that WENT to them, and no answer of a
--    person since. Fixed code reads the words (app/autoreply/visit_words.py, booking.py); a message that is about something else is marked by public.scheduler_visit_words_seen and stays with the usual reply and its switches.
--    Never handed over: "Not a customer", an erased person. The answer goes through app.outbox_submit_core like every reply: STOP, do-not-contact, consent, the number, the content rules, the platform's switch and the business's
--    automatic sending hold as before, and so does the guard against a loop (998844, app.outbox_auto_spent, for source 'assistant').
--    Only the customer's NEWEST message is handed over; older ones that nobody answered go with it as "earlier" ("Cancel", then "sorry, I will come": nothing is cancelled, they hear which visit they have).
--    public.scheduler_visit_wish says WHICH visit a message is about: the one our last message about a visit named; two coming and not clear: a numbered list. A clear cancel is carried out there, by visit id, once per customer
--    message, one after the other for one customer: "cancel" and "cancel please" never cancel a second visit, and a message that is looked at again gets the same answer. A cancel waits until it is 25 seconds old.
--    A photo, sticker, document, place or contact card without words is no newer word; a voice message, or anything else that cannot be read, is: a cancel before it is not carried out, they hear which visit they have.
--    "Cancel" is clear only when the last message of the business before it, from the outbox or from the shop's WhatsApp phone app, was about a visit (app.visit_link); "cancel it" only when they also wrote nothing since that
--    message. Else nothing is cancelled: they hear which visit they have. Words that name the visit ("cancel my visit") are clear anyway.
--    The away message (15 minutes at most) and the usual reply (2 minutes at most) wait while such a message is not read for visit words yet, or its cancel is held: app.visit_words_open.
--    An unpaid (read-only) account sends nothing, so nothing is changed: the row says "unpaid" and the team gets the item.
-- 2. The daily limit does not stop this answer: app.visit_answer says so to app.outbox_hard_block, when it is made and when it is sent. The answer still COUNTS for the others. 998844 changes other functions (outbox_limit,
--    outbox_submit_core, outbox_decide, outbox_claim_due_core); the two work in either order and each without the other.
-- 3. The evening reminder is not due when a confirmation is on its way or went AND the visit was booked, moved or confirmed on the same India day or in the last 12 hours. No confirmation, one that is held, blocked or surely did not
--    arrive (998842): the reminder goes, it is the first they hear. The reminder some hours before stays, unless the confirmation went less than 3 hours before it.
-- 4. A visit that is cancelled or moved takes back a reminder that has not gone yet (its confirmation was taken back already, 998828).
-- 5. scheduler_visit_confirmation_send looks again, under its lock on the visit, for a confirmation that a person sent by hand for this time: the automatic one does not follow it.
-- Additive for the old worker: it never calls the new functions; 3, 4 and 5 work at once.
-- WAY BACK: a new migration that replaces the texts put in below with the old ones, then drops the trigger, the functions, the two tables and booking_offers.used_by. The worker of before is enough to stop 1 alone.

set local lock_timeout = '5s';   -- a busy table: give up with nothing changed

-- ------------------------------------------------------------------------------------------------------------------------------ 1. the messages
create table workspace.visit_words (
  enquiry_id   uuid primary key,
  workspace_id uuid not null references public.tenants (id) on delete restrict,
  result       text not null check (result in ('other', 'answered', 'held', 'not_sent')),
  message_id   uuid unique,
  handled_at   timestamptz not null default now(),
  check ((result = 'other') = (message_id is null))
);
create index visit_words_workspace_idx on workspace.visit_words (workspace_id);
alter table workspace.visit_words enable row level security;
alter table workspace.visit_words force row level security;
revoke all on workspace.visit_words from public, anon, authenticated, service_role;
comment on table workspace.visit_words is '27 Dec 2026: customers'' WhatsApp messages looked at for RESCHEDULE / CANCEL after our own visit message. Ids and a closed word only.';
comment on column workspace.visit_words.result is 'SAFE: other = not about the visit, left to the usual reply. CLEAN-EXEMPT: closed CHECK list';

-- which visit a message was about, and what our answer to it named or asked. Ids and closed words only. `at` is the clock of the outbox
create table workspace.visit_asks (
  enquiry_id   uuid primary key,
  workspace_id uuid not null references public.tenants (id) on delete restrict,
  lead_id      uuid not null,
  wish         text not null check (wish in ('cancel', 'move', 'tell')),
  visit_id     uuid,
  choices      uuid[] not null default '{}' check (cardinality(choices) <= 9),
  done         boolean not null default false,
  at           timestamptz not null,
  check (not done or (wish = 'cancel' and visit_id is not null))
);
create index visit_asks_lead_idx on workspace.visit_asks (workspace_id, lead_id, at desc);
alter table workspace.visit_asks enable row level security;
alter table workspace.visit_asks force row level security;
revoke all on workspace.visit_asks from public, anon, authenticated, service_role;
comment on table workspace.visit_asks is '27 Dec 2026: the visit a customer''s RESCHEDULE / CANCEL was about, and the numbered question which visit. Ids and closed words only.';
comment on column workspace.visit_asks.wish is 'SAFE: closed CHECK list: cancel, move, tell (nothing asked for clearly). CLEAN-EXEMPT: closed CHECK list';

alter table public.booking_offers add column used_by uuid;
comment on column public.booking_offers.used_by is 'SAFE: the booking id of the customer message that used this offer: the same message again gets the same answer';

create index store_visits_coming_idx on public.store_visits (starts_at) where status in ('booked', 'confirmed');

-- did a message about this visit go to the customer before p_at? Its confirmation, its reminder, or any message since the booking that names the two words (the chat's own "booked" answer)
create function app.visit_told(v public.store_visits, p_at timestamptz) returns boolean
language sql
stable
set search_path = ''
as $$
  select exists (
    select 1 from public.outbox_messages o
     where o.tenant_id = v.tenant_id and o.lead_id = v.lead_id and o.status = 'sent' and o.created_at <= p_at
       and (o.id in (v.confirmation_message_id, v.reminder_message_id)
         or exists (select 1 from public.visit_reminders r where r.tenant_id = v.tenant_id and r.visit_id = v.id and r.message_id = o.id)
         or (o.created_at >= v.created_at and position('RESCHEDULE' in o.body) > 0 and position('CANCEL' in o.body) > 0)))
$$;
revoke all on function app.visit_told(public.store_visits, timestamptz) from public, anon, authenticated, service_role;

-- the last message of ours before p_at that was about a visit: its confirmation, its reminder, our answer in the chat (visit_asks), or one that only names the two words (visit_id null: not known which)
create function app.visit_last_said(p_tenant uuid, p_lead uuid, p_at timestamptz, out visit_id uuid, out said_at timestamptz)
language sql
stable
set search_path = ''
as $$
  select x.visit_id, x.at from (
    select v.id as visit_id, o.created_at as at from public.store_visits v join public.outbox_messages o on o.tenant_id = v.tenant_id and o.id in (v.confirmation_message_id, v.reminder_message_id)
     where v.tenant_id = p_tenant and v.lead_id = p_lead and o.status in ('queued', 'sent')
    union all
    select r.visit_id, o.created_at from public.store_visits v join public.visit_reminders r on r.tenant_id = v.tenant_id and r.visit_id = v.id join public.outbox_messages o on o.tenant_id = r.tenant_id and o.id = r.message_id
     where v.tenant_id = p_tenant and v.lead_id = p_lead and o.status in ('queued', 'sent')
    union all
    select a.visit_id, o.created_at from workspace.visit_asks a join public.outbox_messages o on o.tenant_id = a.workspace_id and o.id = md5('auto-reply:' || a.enquiry_id::text)::uuid
     where a.workspace_id = p_tenant and a.lead_id = p_lead and a.visit_id is not null and o.status in ('queued', 'sent')
    union all
    select null::uuid, o.created_at from public.outbox_messages o
     where o.tenant_id = p_tenant and o.lead_id = p_lead and o.status in ('queued', 'sent') and position('RESCHEDULE' in o.body) > 0 and position('CANCEL' in o.body) > 0) x
   where x.at <= p_at order by x.at desc, (x.visit_id is null) limit 1
$$;
revoke all on function app.visit_last_said(uuid, uuid, timestamptz) from public, anon, authenticated, service_role;

-- when the last message that reached the customer before p_at was about a visit: the time of it; else null. One person is one WhatsApp chat, whichever conversation here a message is filed under. What the shop types itself, on its
-- phone or here, is not taken for a message about the visit, unless it is the visit's confirmation or names the two words. The away message has no topic: it is looked past.
create function app.visit_link(p_tenant uuid, p_lead uuid, p_at timestamptz) returns timestamptz
language sql
stable
security definer
set search_path = ''
as $$
  with chats as (
    select l.id from public.leads l where l.tenant_id = p_tenant and l.id = p_lead
    union
    select l2.id from public.leads l join public.leads l2 on l2.tenant_id = l.tenant_id and l2.contact_id = l.contact_id where l.tenant_id = p_tenant and l.id = p_lead
  ), last_said as (
    select u.id, u.at from (
      select null::uuid as id, p.sent_at as at from integrations.wa_phone_messages p where p.tenant_id = p_tenant and p.lead_id in (select c.id from chats c) and p.sent_at <= p_at
      union all
      select null::uuid, p.sent_at from public.leads l join suppression.contact_keys k on k.tenant_id = l.tenant_id and k.contact_id = l.contact_id
                                          join integrations.wa_phone_messages p on p.tenant_id = k.tenant_id and p.phone_hmac = k.phone_hmac
       where l.tenant_id = p_tenant and l.id = p_lead and p.sent_at <= p_at
      union all
      select o.id, o.sent_at from public.outbox_messages o
       where o.tenant_id = p_tenant and o.lead_id in (select c.id from chats c) and o.status = 'sent' and o.sent_at <= p_at
         and not exists (select 1 from workspace.away_reply_done d where d.workspace_id = o.tenant_id and d.outbox_message_id = o.id)) u
     order by u.at desc, (u.id is not null) limit 1)
  select s.at from last_said s join public.outbox_messages o on o.id = s.id
   where (position('RESCHEDULE' in o.body) > 0 and position('CANCEL' in o.body) > 0)
      or exists (select 1 from public.store_visits v where v.tenant_id = p_tenant and o.id in (v.confirmation_message_id, v.reminder_message_id))
      or exists (select 1 from public.visit_reminders r where r.tenant_id = p_tenant and r.message_id = o.id)
      or exists (select 1 from workspace.visit_words w where w.workspace_id = p_tenant and w.message_id = o.id)   -- our answer about the visit: the times, "which visit?"
      or exists (select 1 from workspace.visit_asks a where a.workspace_id = p_tenant and o.id = md5('auto-reply:' || a.enquiry_id::text)::uuid)
$$;
comment on function app.visit_link(uuid, uuid, timestamptz) is 'The time of the last message the customer got before p_at when it was about a visit, else null: then a bare "Cancel" may mean something else.';
revoke all on function app.visit_link(uuid, uuid, timestamptz) from public, anon, authenticated, service_role;

create function app.says_nothing(p_body text) returns boolean
language sql
immutable
set search_path = ''
as $$ select coalesce(p_body in ('[image]', '[sticker]', '[document]', '[location]', '[contacts]'), false) $$;
comment on function app.says_nothing(text) is 'What a WhatsApp message without words is stored as (a caption is stored as the words). Not here: a voice message, a video and what we could not show: they may hold words.';
revoke all on function app.says_nothing(text) from public, anon, authenticated, service_role;

-- a message that public.scheduler_visit_words_pending hands over, or will: a visit we told them about, and nobody read or answered it
create function app.visit_words_open(e public.enquiries, p_now timestamptz) returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select (exists (select 1 from workspace.visit_asks a where a.enquiry_id = e.id and a.done)
          or exists (select 1 from public.store_visits v where v.tenant_id = e.tenant_id and v.lead_id = e.lead_id and v.status in ('booked', 'confirmed') and v.starts_at > p_now and app.visit_told(v, e.received_at)))
     and not exists (select 1 from workspace.visit_words w where w.enquiry_id = e.id)
     and not exists (select 1 from workspace.auto_reply_done d where d.enquiry_id = e.id)
     and not exists (select 1 from public.outbox_messages m where m.tenant_id = e.tenant_id and m.lead_id = e.lead_id and m.source = 'owner' and m.status in ('queued', 'sent') and m.created_at >= e.received_at)
     and not app.wa_person_on_phone(e.tenant_id, e.lead_id, e.received_at)
     and not exists (select 1 from public.leads l join suppression.contact_keys k on k.tenant_id = l.tenant_id and k.contact_id = l.contact_id
                       join workspace.ignored_numbers i on i.tenant_id = k.tenant_id and i.phone_hmac = k.phone_hmac where l.tenant_id = e.tenant_id and l.id = e.lead_id)
$$;
comment on function app.visit_words_open(public.enquiries, timestamptz) is 'This message is still to be read for RESCHEDULE / CANCEL, or its cancel is held for some seconds: nothing else answers it meanwhile.';
revoke all on function app.visit_words_open(public.enquiries, timestamptz) from public, anon, authenticated, service_role;

create function public.scheduler_visit_wish(p_enquiry_id uuid, p_wish text, p_choice integer default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_now    timestamptz := app.outbox_now();
  e        public.enquiries;
  a        workspace.visit_asks;
  l        workspace.visit_asks;   -- the customer's last one
  v_last   uuid;          -- our last message about a visit: which one, and when
  v_said   timestamptz;
  m        public.store_visits;
  v_wish   text := p_wish;
  v_ids    uuid[];
  v_visit  uuid;
  v_sure   boolean := true;
  v_done   boolean := false;
  v_heard  boolean;       -- false: a voice message came after it
  v_link   timestamptz;   -- the message about a visit right before it
  v_clear  boolean;       -- a cancel that can only mean the visit
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_enquiry_id is null or p_wish is null or p_wish not in ('cancel', 'cancel_it', 'cancel_visit', 'move', 'tell', 'number') or (p_wish = 'number') <> (p_choice is not null) or p_choice not between 1 and 9 then
    perform app.scheduler_error('invalid');
  end if;
  select * into e from public.enquiries x where x.id = p_enquiry_id and x.channel = 'whatsapp' and x.lead_id is not null;
  if not found then
    perform app.scheduler_error('reference');
  end if;
  perform pg_advisory_xact_lock(hashtextextended('visit-wish:' || e.tenant_id::text || ':' || e.lead_id::text, 0));   -- one customer: one after the other
  select * into a from workspace.visit_asks x where x.enquiry_id = e.id;
  if a.done then   -- this very message cancelled it already: the same answer again
    return jsonb_build_object('status', 'cancelled', 'visit_id', a.visit_id, 'starts_at', (select v.starts_at from public.store_visits v where v.id = a.visit_id));
  end if;
  if exists (select 1 from public.enquiries x where x.tenant_id = e.tenant_id and x.lead_id = e.lead_id and x.channel = 'whatsapp' and x.received_at <= v_now and (x.received_at, x.id) > (e.received_at, e.id)
                and coalesce(left(x.body, 1), '') <> '[') then
    return jsonb_build_object('status', 'newer');   -- only what they wrote last counts
  end if;
  v_heard := not exists (select 1 from public.enquiries x where x.tenant_id = e.tenant_id and x.lead_id = e.lead_id and x.channel = 'whatsapp' and x.received_at <= v_now and (x.received_at, x.id) > (e.received_at, e.id)
                            and not app.says_nothing(x.body));
  v_link := app.visit_link(e.tenant_id, e.lead_id, e.received_at);
  v_clear := case p_wish when 'cancel_visit' then true when 'cancel' then v_link is not null
                         when 'cancel_it' then v_link is not null and not exists (select 1 from public.enquiries x where x.tenant_id = e.tenant_id and x.channel = 'whatsapp' and x.received_at >= v_link and (x.received_at, x.id) < (e.received_at, e.id)
                                                     and x.lead_id in (select l2.id from public.leads l1 join public.leads l2 on l2.tenant_id = l1.tenant_id and (l2.id = l1.id or l2.contact_id = l1.contact_id) where l1.tenant_id = e.tenant_id and l1.id = e.lead_id)) end;
  if p_wish in ('cancel_it', 'cancel_visit') then
    v_wish := 'cancel';
  end if;
  select coalesce(array_agg(c.id order by c.starts_at, c.id), '{}') into v_ids
    from (select v.id, v.starts_at from public.store_visits v where v.tenant_id = e.tenant_id and v.lead_id = e.lead_id and v.status in ('booked', 'confirmed') and v.starts_at > v_now order by v.starts_at, v.id limit 9) c;
  select * into l from workspace.visit_asks x where x.workspace_id = e.tenant_id and x.lead_id = e.lead_id and x.enquiry_id <> e.id order by x.at desc, x.enquiry_id limit 1;

  if p_wish = 'number' then
    -- a number answers our question "which visit?", unless times were offered after it or the shop wrote about something else
    if v_link is null or l.enquiry_id is null or cardinality(l.choices) = 0 or l.at > e.received_at or l.at <= v_now - interval '30 minutes'
       or exists (select 1 from public.booking_offers b where b.tenant_id = e.tenant_id and b.lead_id = e.lead_id and b.state = 'open' and b.created_at > l.at) then
      return jsonb_build_object('status', 'none');
    end if;
    v_wish := l.wish;
    v_visit := l.choices[p_choice];
    if v_visit is null or not v_visit = any (v_ids) then
      v_visit := null;   -- not on the list, or gone since: asked again below
      v_sure := false;
    end if;
  else
    if v_wish = 'cancel' and e.received_at > v_now - interval '25 seconds' then
      return jsonb_build_object('status', 'wait');   -- "sorry, do not cancel" often comes right behind
    end if;
    if v_wish = 'cancel' and not v_clear then
      v_wish := 'tell';   -- it may be about what was said last: nothing is cancelled, now or by a number
    end if;
    select q.visit_id, q.said_at into v_last, v_said from app.visit_last_said(e.tenant_id, e.lead_id, e.received_at) q;
    -- "cancel" and "cancel please": the second one is about the visit the first one cancelled, as long as no message about another visit went to them in between
    if v_wish = 'cancel' and l.done and l.at > v_now - interval '5 minutes' and (v_said is null or v_said <= l.at or v_last = l.visit_id) then
      insert into workspace.visit_asks (enquiry_id, workspace_id, lead_id, wish, visit_id, done, at) values (e.id, e.tenant_id, e.lead_id, 'cancel', l.visit_id, true, v_now)
      on conflict (enquiry_id) do update set wish = 'cancel', visit_id = excluded.visit_id, choices = '{}', done = true, at = excluded.at;
      return jsonb_build_object('status', 'cancelled', 'visit_id', l.visit_id, 'starts_at', (select v.starts_at from public.store_visits v where v.id = l.visit_id));
    end if;
    if v_last = any (v_ids) then
      v_visit := v_last;
    elsif cardinality(v_ids) = 1 then
      v_visit := v_ids[1];
      v_sure := v_last is null;   -- our last message was about another visit, which is over or cancelled: asked, not cancelled
    end if;
  end if;

  if cardinality(v_ids) = 0 then
    return public.appointment_next_for_customer(e.tenant_id, e.lead_id) || jsonb_build_object('status', 'no_visit', 'linked', coalesce(v_clear, true));
  end if;
  if v_visit is null and cardinality(v_ids) = 1 then
    v_visit := v_ids[1];
  end if;
  if v_visit is null then
    insert into workspace.visit_asks (enquiry_id, workspace_id, lead_id, wish, choices, at) values (e.id, e.tenant_id, e.lead_id, v_wish, v_ids, v_now)
    on conflict (enquiry_id) do update set wish = excluded.wish, visit_id = null, choices = excluded.choices, at = excluded.at;
    return jsonb_build_object('status', 'which', 'wish', v_wish, 'visits', (select jsonb_agg(jsonb_build_object('n', i.n, 'visit_id', v.id, 'starts_at', v.starts_at) order by i.n)
                                                                            from unnest(v_ids) with ordinality i (id, n) join public.store_visits v on v.id = i.id));
  end if;

  select * into m from public.store_visits v where v.id = v_visit and v.tenant_id = e.tenant_id and v.lead_id = e.lead_id for update;
  if m.status not in ('booked', 'confirmed') then   -- the team closed it in this moment
    return jsonb_build_object('status', 'newer');   -- looked at again
  end if;
  if v_wish = 'cancel' and not (v_sure and v_heard) then
    v_wish := 'tell';
  end if;
  if v_wish = 'cancel' and app.appointment_assistant_may(e.tenant_id) then
    update public.store_visits set status = 'cancelled', closed_at = v_now, cancel_reason = 'cancelled by the customer', updated_by = auth.uid() where id = m.id;
    update public.booking_offers set state = 'superseded' where tenant_id = e.tenant_id and lead_id = e.lead_id and state = 'open';
    v_done := true;
  end if;
  insert into workspace.visit_asks (enquiry_id, workspace_id, lead_id, wish, visit_id, done, at) values (e.id, e.tenant_id, e.lead_id, v_wish, m.id, v_done, v_now)
  on conflict (enquiry_id) do update set wish = excluded.wish, visit_id = excluded.visit_id, choices = '{}', done = excluded.done, at = excluded.at;
  return jsonb_build_object('status', case when v_done then 'cancelled' when v_wish = 'cancel' then 'off' else 'visit' end, 'wish', v_wish, 'visit_id', m.id, 'starts_at', m.starts_at);
end;
$$;
revoke all on function public.scheduler_visit_wish(uuid, text, integer) from public, anon, service_role;
grant execute on function public.scheduler_visit_wish(uuid, text, integer) to authenticated;

create function public.scheduler_visit_words_pending(p_limit integer default 20) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_now timestamptz := app.outbox_now();
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 50 then
    perform app.scheduler_error('invalid');
  end if;
  if not app.outbox_switch_on() then
    return '[]'::jsonb;
  end if;
  return coalesce((
    select jsonb_agg(jsonb_build_object(
             'enquiry_id', z.id, 'tenant_id', z.tenant_id, 'lead_id', z.lead_id, 'text', left(z.body, 1000), 'received_at', z.received_at, 'visit_at', z.starts_at, 'unpaid', app.billing_read_only(z.tenant_id),
             -- a number answers only an offer of new times for a booked visit, and only while nobody of the business wrote after it
             'move_offer', coalesce((select b.for_visit is not null and (b.state = 'open' or b.used_by = extensions.uuid_generate_v5(extensions.uuid_ns_url(), 'sme-ai-appointment:' || z.tenant_id::text || ':' || z.lead_id::text || ':' || z.id::text)) and b.created_at <= z.received_at
                                            and not exists (select 1 from public.outbox_messages m where m.tenant_id = z.tenant_id and m.lead_id = z.lead_id and m.source = 'owner' and m.status in ('queued', 'sent') and m.created_at >= b.created_at)
                                            and not app.wa_person_on_phone(z.tenant_id, z.lead_id, b.created_at)
                                       from public.booking_offers b where b.tenant_id = z.tenant_id and b.lead_id = z.lead_id order by b.created_at desc, b.id desc limit 1), false),
             'which_open', coalesce((select cardinality(a.choices) > 0 and a.at <= z.received_at and a.at > v_now - interval '30 minutes' from workspace.visit_asks a
                                      where a.workspace_id = z.tenant_id and a.lead_id = z.lead_id and a.enquiry_id <> z.id order by a.at desc, a.enquiry_id limit 1), false),
             'about_visit', app.visit_link(z.tenant_id, z.lead_id, z.received_at) is not null,   -- what they answered was about a visit
             -- a voice message, or one we could not read, came after it
             'unread', exists (select 1 from public.enquiries x where x.tenant_id = z.tenant_id and x.lead_id = z.lead_id and x.channel = 'whatsapp' and x.received_at <= v_now and (x.received_at, x.id) > (z.received_at, z.id)
                                  and not app.says_nothing(x.body)),
             -- what they wrote just before it and nobody answered
             'earlier', coalesce((select jsonb_agg(left(p.body, 1000) order by p.received_at) from (
                select x.body, x.received_at from public.enquiries x
                 where x.tenant_id = z.tenant_id and x.lead_id = z.lead_id and x.channel = 'whatsapp' and x.body is not null and not app.says_nothing(x.body) and x.received_at > v_now - interval '24 hours' and (x.received_at, x.id) < (z.received_at, z.id)
                   and not exists (select 1 from workspace.visit_words w where w.enquiry_id = x.id)
                   and not exists (select 1 from workspace.auto_reply_done d where d.enquiry_id = x.id)
                   and not exists (select 1 from public.outbox_messages m where m.tenant_id = x.tenant_id and m.lead_id = x.lead_id and m.status in ('queued', 'sent') and m.created_at >= x.received_at)
                   and not app.wa_person_on_phone(x.tenant_id, x.lead_id, x.received_at)
                 order by x.received_at desc, x.id desc limit 5) p), '[]'::jsonb),
             -- what was said before: a one-word answer is in the language of our message, which is given whole (the two words stand at its end)
             'history', coalesce((
                select jsonb_agg(h.turn order by h.at)
                  from (select * from (
                          select e2.received_at as at, jsonb_build_object('who', 'customer', 'text', left(e2.body, 400)) as turn
                            from public.enquiries e2 where e2.tenant_id = z.tenant_id and e2.lead_id = z.lead_id and e2.channel = 'whatsapp' and e2.id <> z.id and e2.received_at <= z.received_at and left(e2.body, 1) <> '['
                          union all
                          select m.created_at, jsonb_build_object('who', 'business', 'text', left(m.body, 2000))
                            from public.outbox_messages m where m.tenant_id = z.tenant_id and m.lead_id = z.lead_id and m.status = 'sent' and m.created_at <= z.received_at) u
                         order by u.at desc limit 6) h), '[]'::jsonb))
             order by z.received_at, z.id)
      from (
        select e.id, e.tenant_id, e.lead_id, e.body, e.received_at,
               coalesce((select v.starts_at from app.visit_last_said(e.tenant_id, e.lead_id, e.received_at) q join public.store_visits v on v.id = q.visit_id where v.status in ('booked', 'confirmed') and v.starts_at > v_now),
                        (select v.starts_at from workspace.visit_asks a join public.store_visits v on v.id = a.visit_id where a.enquiry_id = e.id),
                        (select min(v.starts_at) from public.store_visits v where v.tenant_id = e.tenant_id and v.lead_id = e.lead_id and v.status in ('booked', 'confirmed') and v.starts_at > v_now)) as starts_at
          from (select distinct x.tenant_id, x.lead_id from public.store_visits x where x.status in ('booked', 'confirmed') and x.starts_at > v_now
                union select a.workspace_id, a.lead_id from workspace.visit_asks a where a.done and a.at > v_now - interval '24 hours') t   -- (cancelled by a message whose answer did not go yet)
          join public.leads l on l.tenant_id = t.tenant_id and l.id = t.lead_id and l.archived_at is null
          join public.contacts c on c.tenant_id = l.tenant_id and c.id = l.contact_id and c.erased_at is null
          join lateral (select x.* from public.enquiries x where x.tenant_id = t.tenant_id and x.lead_id = t.lead_id and x.channel = 'whatsapp' and x.received_at <= v_now and coalesce(left(x.body, 1), '') <> '['
                         order by x.received_at desc, x.id desc limit 1) e on e.received_at > v_now - interval '24 hours'   -- only what they wrote last counts
         where e.body is not null and char_length(btrim(e.body)) >= 1
           and app.visit_words_open(e, v_now)
           and not exists (select 1 from workspace.claim_waits q where q.kind = 'auto_reply' and q.ref = e.id and q.next_at > v_now)   -- failed a moment ago: not before its time
         order by e.received_at, e.id
         limit p_limit) z
  ), '[]'::jsonb);
end;
$$;
revoke all on function public.scheduler_visit_words_pending(integer) from public, anon, service_role;
grant execute on function public.scheduler_visit_words_pending(integer) to authenticated;

create function public.scheduler_visit_words_seen(p_enquiry_id uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  insert into workspace.visit_words (enquiry_id, workspace_id, result)
  select e.id, e.tenant_id, 'other' from public.enquiries e where e.id = p_enquiry_id and e.channel = 'whatsapp'
  on conflict (enquiry_id) do nothing;
  return jsonb_build_object('outcome', case when found then 'seen' else 'not_pending' end);
end;
$$;
revoke all on function public.scheduler_visit_words_seen(uuid) from public, anon, service_role;
grant execute on function public.scheduler_visit_words_seen(uuid) to authenticated;

create function public.scheduler_visit_words_submit(p_enquiry_id uuid, p_text text, p_language text, p_gloss_en text, p_hold boolean) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_now timestamptz := app.outbox_now();
  e     public.enquiries;
  v_who uuid;
  v_msg uuid;
  v_row jsonb;
  v_res text;
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_enquiry_id is null or p_text is null or p_language is null or p_hold is null or p_language not in ('en', 'te', 'hi', 'kn') then
    perform app.scheduler_error('invalid');
  end if;
  perform pg_advisory_xact_lock(hashtextextended('visit-words:' || p_enquiry_id::text, 0));
  select * into e from public.enquiries x where x.id = p_enquiry_id and x.channel = 'whatsapp';
  -- the visit may have just been cancelled or moved by this very message, so any visit of theirs that we wrote about will do; nobody else's message can be answered here
  if not found or e.received_at <= v_now - interval '24 hours'
     or exists (select 1 from workspace.visit_words w where w.enquiry_id = e.id)
     or exists (select 1 from workspace.auto_reply_done d where d.enquiry_id = e.id)
     or not exists (select 1 from public.store_visits v where v.tenant_id = e.tenant_id and v.lead_id = e.lead_id and v.starts_at > v_now - interval '24 hours' and app.visit_told(v, e.received_at)) then
    return jsonb_build_object('outcome', 'not_pending');
  end if;
  select l.contact_id into v_who from public.leads l where l.tenant_id = e.tenant_id and l.id = e.lead_id;
  if app.billing_read_only(e.tenant_id) then
    return jsonb_build_object('outcome', 'unpaid');   -- it would wait for the payment and go days later: not made, the team is told
  end if;
  v_msg := md5('auto-reply:' || e.id::text)::uuid;   -- the usual reply's own id: one customer message, one answer
  begin
    perform set_config('app.visit_answer', coalesce(v_who::text, ''), true);
    v_row := app.outbox_submit_core(auth.uid(), v_msg, e.tenant_id, e.lead_id, 'whatsapp', p_text, p_language, 'reply_to_inbound', 'assistant', false, p_hold, '{}'::uuid[], false, nullif(btrim(coalesce(p_gloss_en, '')), ''));
    perform set_config('app.visit_answer', '', true);
  exception when others then
    perform set_config('app.visit_answer', '', true);
    insert into workspace.visit_words (enquiry_id, workspace_id, result, message_id) values (e.id, e.tenant_id, 'not_sent', v_msg);
    insert into workspace.auto_reply_done (enquiry_id, workspace_id, result, note) values (e.id, e.tenant_id, 'skipped', 'refused ' || sqlstate);
    return jsonb_build_object('outcome', 'skipped', 'sqlstate', sqlstate);
  end;
  v_res := case v_row ->> 'status' when 'needs_approval' then 'held' when 'blocked' then 'not_sent' else 'answered' end;
  insert into workspace.visit_words (enquiry_id, workspace_id, result, message_id) values (e.id, e.tenant_id, v_res, v_msg);
  insert into workspace.auto_reply_done (enquiry_id, workspace_id, result, note, outbox_message_id)   -- the usual reply and the away message leave it alone
  values (e.id, e.tenant_id, case v_res when 'held' then 'held_for_owner' when 'answered' then 'answered' else 'skipped' end, v_row ->> 'reason', v_msg);
  return jsonb_build_object('outcome', 'submitted', 'message', v_row);
end;
$$;
revoke all on function public.scheduler_visit_words_submit(uuid, text, text, text, boolean) from public, anon, service_role;
grant execute on function public.scheduler_visit_words_submit(uuid, text, text, text, boolean) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ 2. the daily limit
create function app.visit_answer(p_contact uuid, p_message uuid) returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select case when p_message is null then coalesce(current_setting('app.visit_answer', true), '') = p_contact::text   -- being made, by scheduler_visit_words_submit and nobody else
              else exists (select 1 from workspace.visit_words w where w.message_id = p_message) end
$$;
comment on function app.visit_answer(uuid, uuid) is 'The answer to RESCHEDULE or CANCEL, which our own message asked for: the daily limit does not stop it (it counts for the others).';
revoke all on function app.visit_answer(uuid, uuid) from public, anon, authenticated, service_role;

-- ------------------------------------------------------------------------------------------------------------------------------ 3. the reminders
create function app.visit_told_lately(m public.store_visits, p_now timestamptz) returns boolean
language sql
stable
set search_path = ''
as $$
  select exists (
    select 1
      from public.outbox_messages o
      cross join lateral (values (coalesce(m.time_set_at, m.created_at)), (coalesce(o.sent_at, o.created_at))) x (at)   -- booked or moved to its present time; confirmed to them
     where o.tenant_id = m.tenant_id and o.id = m.confirmation_message_id and o.status in ('queued', 'sent') and not app.message_surely_lost(o.tenant_id, o.id)
       and (x.at > p_now - interval '12 hours' or (x.at at time zone 'Asia/Kolkata')::date = (p_now at time zone 'Asia/Kolkata')::date))
$$;
comment on function app.visit_told_lately(public.store_visits, timestamptz) is 'A confirmation went or is on its way, and the visit was booked, moved or confirmed on this India day or in the last 12 hours: no evening reminder on top of it.';
revoke all on function app.visit_told_lately(public.store_visits, timestamptz) from public, anon, authenticated, service_role;

do $patch$
declare
  v_def text;
  r     record;
begin
  for r in select * from (values
    ('app.outbox_hard_block(uuid, public.contacts, uuid, timestamptz)'::regprocedure,
     $a$  if (select count(*) from public.outbox_messages m
$a$, $b$  if not app.visit_answer(c.id, p_exclude) and (select count(*) from public.outbox_messages m
$b$),
    ('app.scheduler_reminder_due(public.store_visits, text, timestamptz, jsonb)'::regprocedure,
     $a$>= (p_set ->> 'reminder_evening_hour')::integer
$a$, $b$>= (p_set ->> 'reminder_evening_hour')::integer
         and not app.visit_told_lately(m, p_now)
$b$),
    ('app.scheduler_reminder_due(public.store_visits, text, timestamptz, jsonb)'::regprocedure,
     $a$         and m.starts_at - make_interval(mins => (p_set ->> 'reminder_heads_up_minutes')::integer) <= p_now
$a$, $b$         and m.starts_at - make_interval(mins => (p_set ->> 'reminder_heads_up_minutes')::integer) <= p_now
         and not exists (select 1 from public.outbox_messages x   -- 998848: confirmed less than 3 hours before this reminder
                          where x.tenant_id = m.tenant_id and x.id = m.confirmation_message_id and x.status in ('queued', 'sent') and not app.message_surely_lost(x.tenant_id, x.id)
                            and coalesce(x.sent_at, x.created_at) > m.starts_at - make_interval(mins => (p_set ->> 'reminder_heads_up_minutes')::integer) - interval '3 hours')
$b$),
    ('public.appointment_book_choice(uuid, uuid, integer, uuid, integer)'::regprocedure,
     $a$'staff_id', v_old.staff_id, 'replayed', true);
  end if;
$a$, $b$'staff_id', v_old.staff_id, 'replayed', true, 'confirmed', coalesce(v_old.confirmation_result = 'sent' and v_old.confirmed_for = v_old.starts_at, false));
  end if;
  -- 998848: a MOVE that this very message made already: the same answer again
  select v.* into v_old from public.booking_offers b join public.store_visits v on v.id = b.for_visit where b.tenant_id = p_tenant_id and b.lead_id = p_lead_id and b.used_by = p_visit_id and v.status in ('booked', 'confirmed') limit 1;
  if found then
    return jsonb_build_object('status', 'booked', 'visit_id', v_old.id, 'starts_at', v_old.starts_at, 'staff_id', v_old.staff_id, 'moved', true, 'replayed', true, 'confirmed', coalesce(v_old.confirmation_result = 'sent' and v_old.confirmed_for = v_old.starts_at, false));
  end if;
$b$),
    ('public.appointment_book_choice(uuid, uuid, integer, uuid, integer)'::regprocedure,
     $a$update public.booking_offers set state = 'used' where id = o.id;$a$, $b$update public.booking_offers set state = 'used', used_by = p_visit_id where id = o.id;$b$),
    ('public.scheduler_away_reply_pending(integer)'::regprocedure,
     $a$and not exists (select 1 from workspace.claim_waits q where q.kind = 'away_reply' and q.ref = e.id and q.next_at > v_now)$a$, $b$and not (e.received_at > v_now - interval '15 minutes' and app.visit_words_open(e, v_now))   -- 998848: read for visit words first, or its cancel is held
        and not exists (select 1 from workspace.claim_waits q where q.kind = 'away_reply' and q.ref = e.id and q.next_at > v_now)$b$),
    ('public.scheduler_auto_reply_pending(integer)'::regprocedure,
     $a$and not exists (select 1 from workspace.claim_waits q where q.kind = 'auto_reply' and q.ref = e.id and q.next_at > v_now)$a$, $b$and not (e.received_at > v_now - interval '2 minutes' and app.visit_words_open(e, v_now))   -- 998848: read for visit words first, or its cancel is held
        and not exists (select 1 from workspace.claim_waits q where q.kind = 'auto_reply' and q.ref = e.id and q.next_at > v_now)$b$),
    ('public.scheduler_visit_confirmation_send(uuid, uuid, timestamptz, uuid, text, text, boolean)'::regprocedure,
     $a$   -- moved, cancelled or done by another worker since it was listed
  end if;
$a$, $b$   -- moved, cancelled or done by another worker since it was listed
  end if;
  if not v_again and exists (select 1 from public.outbox_messages o where o.tenant_id = m.tenant_id and o.id = m.confirmation_message_id and o.status in ('queued', 'needs_approval', 'sent') and o.created_at >= m.time_set_at) then
    return jsonb_build_object('status', 'skipped', 'reason', 'not_due');   -- 998848: a person sent it by hand since it was listed
  end if;
$b$)) as x(fn, old, new) loop
    v_def := pg_get_functiondef(r.fn);
    if char_length(v_def) - char_length(replace(v_def, r.old, '')) <> char_length(r.old) then
      raise exception 'visit replies: % is not the one this migration was written for: %', r.fn, left(r.old, 60);
    end if;
    execute replace(v_def, r.old, r.new);
  end loop;
end;
$patch$;

-- ------------------------------------------------------------------------------------------------------------------------------ 4. an old reminder never goes
create function app.store_visits_reminder_back() returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  update public.outbox_messages m set status = 'blocked', reason = 'owner_rejected', scheduled_for = null, decided_by = null, decided_at = null
   where m.id in (select o.id from public.outbox_messages o
                   where o.tenant_id = old.tenant_id and o.status in ('queued', 'needs_approval') and o.claimed_at is null
                     and (o.id = old.reminder_message_id or o.id in (select r.message_id from public.visit_reminders r where r.tenant_id = old.tenant_id and r.visit_id = old.id))
                     for update skip locked);
  return null;
end;
$$;
revoke all on function app.store_visits_reminder_back() from public, anon, authenticated, service_role;
create trigger store_visits_reminder_back after update on public.store_visits for each row
  when (old.reminder_message_id is not null and (new.starts_at is distinct from old.starts_at or (new.status = 'cancelled' and old.status <> 'cancelled')))
  execute function app.store_visits_reminder_back();
