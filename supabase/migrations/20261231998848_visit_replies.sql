-- Replies to our own visit messages, and an evening reminder that does not follow on the heels of a confirmation (27 Dec 2026, seen live: a visit confirmed at 17:49, reminded at 18:00, and "Reschedule" at 18:07 got no answer).
-- docs/contracts/appointments.md, "When a customer answers our visit message". For every business type.
--
-- 1. Our visit message asks for the words RESCHEDULE and CANCEL, so they are answered whatever the business's other switches are: automatic replies off, no AI employee on WhatsApp, the assistant off in this chat, "Is this a customer?"
--    open, a person on the phone app some hours before. public.scheduler_visit_words_pending hands these customers' messages to the worker: a coming visit (booked or confirmed), a message about it that WENT to them, and no answer of a
--    person since. Fixed code reads the words (app/autoreply/visit_words.py, booking.py); a message that is about something else is marked by public.scheduler_visit_words_seen and stays with the usual reply and its switches.
--    Never handed over: "Not a customer", an erased person. The answer goes through app.outbox_submit_core like every reply: STOP, do-not-contact, consent, the number, the content rules, the platform's switch and the business's
--    automatic sending hold as before, and so does the guard against a loop (998844, app.outbox_auto_spent, for source 'assistant').
-- 2. The daily limit does not stop this answer: app.visit_answer says so to app.outbox_hard_block, when it is made and when it is sent. The answer still COUNTS for the others. 998844 changes other functions (outbox_limit,
--    outbox_submit_core, outbox_decide, outbox_claim_due_core); the two work in either order and each without the other.
-- 3. The evening reminder is not due when the visit was booked, moved or confirmed to the customer on the same India day or in the last 12 hours (a
--    confirmation that surely did not arrive counts for nothing, as in 998842: then the reminder is the first they hear). The reminder some hours before stays, unless the confirmation went less than 3 hours before it.
-- 4. A visit that is cancelled or moved takes back a reminder that has not gone yet (its confirmation was taken back already, 998828).
-- 5. scheduler_visit_confirmation_send looks again, under its lock on the visit, for a confirmation that a person sent by hand for this time: the automatic one does not follow it.
-- Additive for the old worker: it never calls the new functions; 3, 4 and 5 work at once.
-- WAY BACK: a new migration that replaces the texts put in below with the old ones, then drops the trigger, the functions and the table. The worker of before is enough to stop 1 alone.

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
             'enquiry_id', z.id, 'tenant_id', z.tenant_id, 'lead_id', z.lead_id, 'text', left(z.body, 1000), 'received_at', z.received_at, 'visit_at', z.starts_at,
             -- a number answers only an offer of new times for a booked visit, and only while nobody of the business wrote after it
             'move_offer', coalesce((select b.for_visit is not null and b.state = 'open' and b.created_at <= z.received_at
                                            and not exists (select 1 from public.outbox_messages m where m.tenant_id = z.tenant_id and m.lead_id = z.lead_id and m.source = 'owner' and m.status in ('queued', 'sent') and m.created_at >= b.created_at)
                                            and not app.wa_person_on_phone(z.tenant_id, z.lead_id, b.created_at)
                                       from public.booking_offers b where b.tenant_id = z.tenant_id and b.lead_id = z.lead_id order by b.created_at desc, b.id desc limit 1), false),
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
        select e.id, e.tenant_id, e.lead_id, e.body, e.received_at, v.starts_at
          from (select distinct on (x.tenant_id, x.lead_id) x.* from public.store_visits x where x.status in ('booked', 'confirmed') and x.starts_at > v_now order by x.tenant_id, x.lead_id, x.starts_at) v
          join public.leads l on l.tenant_id = v.tenant_id and l.id = v.lead_id and l.archived_at is null
          join public.contacts c on c.tenant_id = l.tenant_id and c.id = l.contact_id and c.erased_at is null
          join public.enquiries e on e.tenant_id = v.tenant_id and e.lead_id = v.lead_id and e.channel = 'whatsapp' and e.received_at > v_now - interval '24 hours' and e.received_at <= v_now
         where e.body is not null and left(e.body, 1) <> '[' and char_length(btrim(e.body)) >= 1
           and app.visit_told(v, e.received_at)
           and not exists (select 1 from workspace.visit_words w where w.enquiry_id = e.id)
           and not exists (select 1 from workspace.auto_reply_done d where d.enquiry_id = e.id)
           and not exists (select 1 from public.outbox_messages m where m.tenant_id = e.tenant_id and m.lead_id = e.lead_id and m.source = 'owner' and m.status in ('queued', 'sent') and m.created_at >= e.received_at)
           and not app.wa_person_on_phone(e.tenant_id, e.lead_id, e.received_at)
           and not exists (select 1 from suppression.contact_keys k join workspace.ignored_numbers i on i.tenant_id = k.tenant_id and i.phone_hmac = k.phone_hmac where k.tenant_id = c.tenant_id and k.contact_id = c.id)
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
  select not exists (select 1 from public.outbox_messages l where l.tenant_id = m.tenant_id and l.id = m.confirmation_message_id and app.message_surely_lost(l.tenant_id, l.id))   -- 998842: it never arrived, so the reminder is what tells them
     and exists (
    select 1
      from (select coalesce(m.time_set_at, m.created_at) as at   -- booked, or moved to its present time
            union all
            select coalesce(o.sent_at, o.created_at) from public.outbox_messages o
             where o.tenant_id = m.tenant_id and o.id = m.confirmation_message_id and o.status in ('queued', 'sent')) x
     where x.at > p_now - interval '12 hours' or (x.at at time zone 'Asia/Kolkata')::date = (p_now at time zone 'Asia/Kolkata')::date)
$$;
comment on function app.visit_told_lately(public.store_visits, timestamptz) is 'Booked, moved or confirmed to the customer on this India day or in the last 12 hours: no evening reminder on top of it.';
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
