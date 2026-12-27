-- One customer in the chat (27 Dec 2026): why the panel said "No recent calls, visits, quotes or orders." for a person who came from a phone call, and settings for one customer.
--
-- A. The history. public.customer_timeline read the rows of ONE lead id. An incoming call is saved without a contact and without a lead, and got them only when somebody pressed "Book this visit" on it; a visit, a
--    quote or an order on another lead of the same person was missed too.
--    1. Calls, visits, quotes and orders are now those of the PERSON: every lead of the chat's contact, and of a live contact with the same number AND the same name. Messages, touches and the rest stay the chat's own.
--    2. `p_kinds` (null: all, as before) reads only some kinds, so the messages of a busy chat do not push the calls out.
--    3. An incoming call whose number is kept for a call back (public.call_back_numbers) is tied to the contact with that number: when the number is kept, and when a contact with it is made or gets it later. Never to one
--       of several contacts with the same number and DIFFERENT names: nobody knows which of them called, so the call stays untied. No contact and no lead is made, no consent is written, the call's words do not change.
--    4. public.phone_call_match_person: the same for a call that raised no to-do. The phone server asks it only with CALL_HISTORY_MATCH (off by default); the number is compared and not stored.
--    5. NOTHING of 3 and 4 is tied while the platform flag `call_history_match` is off, and it is off here: the public privacy text must say it first. app.operator_set_call_history_match(true) turns it on and goes
--       once through the numbers kept in the last 14 days; (false) stops new ties.
--    6. A contact's number changes: the calls tied to it by 3 or 4 are untied (they were another number's calls) and the kept numbers are looked at again. What a person tied ("Book this visit": such a call has a
--       lead too) is never touched.
--    What stays as it was: a call whose number was not kept, or was emptied before, cannot be tied afterwards.
-- B. workspace.customer_chat_settings: one row per contact, only while something differs from the shop's usual. No client role has any privilege on it; public.customer_chat_settings_get / _set are the doors
--    (get: Owner, Admin, Sales; set: Owner, Admin; every change in the audit log).
--      assistant_off   nothing is answered by itself to this person: the automatic reply, the away reply, photos / prices / the address on request, photos asked for on a call, the message after a missed call.
--      own_limit       the row's daily_limit counts for this person instead of the shop's: a number from 1, or NULL = no limit (as in 998844). The guard of 100 automatic messages a day (app.outbox_auto_spent) stays above it.
--    STOP, consent, quiet hours, the OK for money: not touched. The switch of one chat (integrations.wa_conversation_state) stays; the assistant answers only when both allow it.
-- C. public.conversation_media: the photos we sent in one chat, paged.
-- Order: 998844 first (this file refuses to run without it), 998848 before this (its answers about a visit are then left alone by "off"), then this, then the API, then the web. The API of before works with it.
--
-- WAY BACK (a new migration): drop the triggers call_back_numbers_tie_person and contacts_tie_calls; replace each new text below with its old one; drop the functions made here; put public.customer_timeline back with its four
-- arguments (the text is in 998710 and 998725); drop table workspace.customer_chat_settings. A tie already written stays: it is the same fact "Book this visit" writes.
-- FIRST, BEFORE THE API GOES BACK to a version without these settings: list and clear the rows (docs/contracts/customer-chat-settings.md, "Way back"). The database goes on obeying them, and the old screens cannot show
-- them: a customer would stay unanswered and nobody would see why.

set local lock_timeout = '5s';

do $$
begin
  if to_regprocedure('app.outbox_auto_spent(uuid,uuid,text,timestamptz)') is null then
    raise exception 'customer chat settings: run 20261231998844 first (no limit is only safe with its guard)';
  end if;
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ A. whose call is it
-- the switch of every automatic tie: one for the whole platform, off. (The check is the one that stands, with one more key.)
do $patch$
declare
  v_def text := (select pg_get_constraintdef(c.oid) from pg_constraint c where c.conrelid = 'public.platform_flags'::regclass and c.conname = 'platform_flags_key_check');
begin
  if v_def is null or (length(v_def) - length(replace(v_def, 'ARRAY[', ''))) / length('ARRAY[') <> 1 then
    raise exception 'customer chat settings: platform_flags_key_check is not the check this migration expects';
  end if;
  alter table public.platform_flags drop constraint platform_flags_key_check;
  execute 'alter table public.platform_flags add constraint platform_flags_key_check ' || replace(v_def, 'ARRAY[', 'ARRAY[''call_history_match''::text, ');
end
$patch$;
insert into public.platform_flags (key, enabled) values ('call_history_match', false) on conflict (key) do nothing;

create function app.call_history_match_on() returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select coalesce((select f.enabled from public.platform_flags f where f.key = 'call_history_match'), false)
$$;
comment on function app.call_history_match_on() is 'May a call be filed under the contact with its number by itself? Off until the public privacy text says so.';
revoke all on function app.call_history_match_on() from public, anon, authenticated, service_role;

create function app.call_person(p_tenant uuid, p_phone text) returns uuid
language sql
stable
security definer
set search_path = ''
as $$
  -- one person: every live contact with this number has the same name (the oldest is taken, as everywhere). Two names on one number: nobody can say who called
  select case when count(distinct lower(btrim(regexp_replace(k.full_name, '\s+', ' ', 'g')))) = 1 then (array_agg(k.id order by k.created_at, k.id))[1] end
    from public.contacts k
   where k.tenant_id = p_tenant and k.erased_at is null and k.archived_at is null and k.phone is not null and app.phone_norm(k.phone) = app.phone_norm(p_phone)
$$;
comment on function app.call_person(uuid, text) is 'The contact this number belongs to; null: nobody, or several people with different names.';
revoke all on function app.call_person(uuid, text) from public, anon, authenticated, service_role;

create function app.contact_gone(p_tenant uuid, p_contact uuid) returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select exists (select 1 from public.contacts k where k.tenant_id = p_tenant and k.id = p_contact and (k.archived_at is not null or k.erased_at is not null))
$$;
comment on function app.contact_gone(uuid, uuid) is 'The contact was put away or erased: a visit booked from its call goes to the person''s new contact, and the call with it.';
revoke all on function app.contact_gone(uuid, uuid) from public, anon, authenticated, service_role;

create function app.call_tie(p_tenant uuid, p_call uuid, p_phone text) returns boolean
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_person uuid;
  v_mark   text := coalesce(current_setting('app.call_visit_book', true), '');
  v_n      integer;
begin
  if not app.call_history_match_on() or app.erasure_running(p_tenant)
     or not exists (select 1 from public.phone_calls c where c.tenant_id = p_tenant and c.id = p_call and c.direction = 'inbound' and c.contact_id is null and c.lead_id is null and not c.simulated
                                                         and coalesce(c.category, '') not in ('do_not_call', 'wrong_number', 'wrong_person')) then
    return false;
  end if;
  v_person := app.call_person(p_tenant, p_phone);
  if v_person is null then
    return false;
  end if;
  perform set_config('app.call_visit_book', p_call::text, true);   -- the mark app.phone_calls_guard knows: only an empty contact of this one call may be filled
  update public.phone_calls set contact_id = v_person where tenant_id = p_tenant and id = p_call and contact_id is null;
  get diagnostics v_n = row_count;
  perform set_config('app.call_visit_book', v_mark, true);
  return v_n = 1;
exception when others then
  raise warning 'call tie: not tied (%)', sqlstate;   -- the class only, never a name or a number; what called this goes on
  return false;
end;
$$;
comment on function app.call_tie(uuid, uuid, text) is 'Gives an incoming call its contact when the number belongs to exactly one person. Never makes a contact or a lead, never fails what called it.';
revoke all on function app.call_tie(uuid, uuid, text) from public, anon, authenticated, service_role;

create function app.call_tie_after_number() returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  perform app.call_tie(new.tenant_id, new.call_id, new.caller_phone);
  return null;
end;
$$;
revoke all on function app.call_tie_after_number() from public, anon, authenticated, service_role;
create trigger call_back_numbers_tie_person after insert or update of caller_phone, call_id on public.call_back_numbers
  for each row when (new.caller_phone is not null and new.cleared_at is null and not new.on_do_not_call) execute function app.call_tie_after_number();

create index call_back_numbers_kept_phone_idx on public.call_back_numbers (tenant_id, (app.phone_norm(caller_phone))) where caller_phone is not null;

create function app.calls_tie_after_contact() returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  r record;
begin
  for r in select n.call_id, n.caller_phone from public.call_back_numbers n
            where n.tenant_id = new.tenant_id and n.caller_phone is not null and app.phone_norm(n.caller_phone) = app.phone_norm(new.phone)
              and n.cleared_at is null and not n.on_do_not_call and n.created_at > now() - interval '14 days' loop
    perform app.call_tie(new.tenant_id, r.call_id, r.caller_phone);
  end loop;
  return null;
exception when others then
  raise warning 'call tie: calls not looked for (%)', sqlstate;
  return null;
end;
$$;
revoke all on function app.calls_tie_after_contact() from public, anon, authenticated, service_role;
create trigger contacts_tie_calls after insert or update of phone on public.contacts
  for each row when (new.phone is not null and new.erased_at is null and new.archived_at is null) execute function app.calls_tie_after_contact();

create function app.calls_untie_after_contact() returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_mark text := coalesce(current_setting('app.call_visit_book', true), '');
  r      record;
begin
  if app.erasure_running(new.tenant_id) then
    return null;   -- the person is being erased: their calls must be found under them, or their words would stay
  end if;
  -- tied by itself: an incoming call with a contact and no lead (every tie a person makes writes the lead too)
  for r in select c.id, n.caller_phone from public.phone_calls c
             left join public.call_back_numbers n on n.tenant_id = c.tenant_id and n.call_id = c.id and n.caller_phone is not null and n.cleared_at is null and not n.on_do_not_call and n.created_at > now() - interval '14 days'
            where c.tenant_id = new.tenant_id and c.contact_id = new.id and c.lead_id is null and c.direction = 'inbound' and not c.simulated loop
    perform set_config('app.call_visit_book', r.id::text, true);
    perform set_config('app.call_untie', 'on', true);   -- a mark of its own: the first one alone may only fill
    update public.phone_calls set contact_id = null where tenant_id = new.tenant_id and id = r.id and contact_id = new.id and lead_id is null;
    perform set_config('app.call_untie', '', true);
    perform set_config('app.call_visit_book', v_mark, true);
    if r.caller_phone is not null then
      perform app.call_tie(new.tenant_id, r.id, r.caller_phone);   -- somebody else may have this number
    end if;
  end loop;
  return null;
exception when others then
  raise warning 'call tie: calls not untied (%)', sqlstate;
  return null;
end;
$$;
comment on function app.calls_untie_after_contact() is 'The contact has another number now: the calls that were filed under it by their number are not its calls any more.';
revoke all on function app.calls_untie_after_contact() from public, anon, authenticated, service_role;
-- before contacts_tie_calls (triggers run by name): first the old number's calls go, then the new number's come
create trigger contacts_calls_untie after update of phone on public.contacts
  for each row when (old.phone is not null and new.erased_at is null and app.phone_norm(old.phone) is distinct from app.phone_norm(new.phone)) execute function app.calls_untie_after_contact();

create function app.operator_set_call_history_match(p_on boolean) returns integer
language plpgsql
set search_path = ''
as $$
declare
  r record;
  n integer := 0;
begin
  if auth.uid() is not null then
    raise exception 'operator only' using errcode = '42501';
  end if;
  if p_on is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  update public.platform_flags set enabled = p_on where key = 'call_history_match';
  if p_on then   -- the numbers kept in the last 14 days, once; a second run finds nothing new
    for r in select b.tenant_id, b.call_id, b.caller_phone from public.call_back_numbers b
              where b.caller_phone ~ '^\+[0-9]{8,15}$' and b.cleared_at is null and not b.on_do_not_call and b.created_at > now() - interval '14 days' order by b.created_at, b.id loop
      n := n + app.call_tie(r.tenant_id, r.call_id, r.caller_phone)::integer;
    end loop;
  end if;
  return n;
end;
$$;
comment on function app.operator_set_call_history_match(boolean) is 'Operator: may calls be filed under the contact with their number? On also files the calls whose number is kept today; returns how many. Only after the public privacy text says so.';
revoke all on function app.operator_set_call_history_match(boolean) from public, anon, authenticated, service_role;

create function app.person_contacts(p_tenant_id uuid, p_lead_id uuid) returns setof uuid
language sql
stable
security definer
set search_path = ''
rows 2
as $$
  -- the chat's contact, and a live contact with the same number and the same name. Its own function because the row security of the reader keeps the index on the number from being used (20,000 contacts: 1 s)
  with me as materialized (
    select k.id, app.phone_norm(k.phone) as phone, lower(btrim(regexp_replace(k.full_name, '\s+', ' ', 'g'))) as name
      from public.leads l join public.contacts k on k.tenant_id = l.tenant_id and k.id = l.contact_id
     where l.tenant_id = p_tenant_id and l.id = p_lead_id and app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales', 'viewer']::public.app_role[])
  )
  select me.id from me
  union
  select k.id from me join public.contacts k on k.tenant_id = p_tenant_id and k.phone is not null and app.phone_norm(k.phone) = me.phone
   where k.erased_at is null and k.archived_at is null and lower(btrim(regexp_replace(k.full_name, '\s+', ' ', 'g'))) = me.name
$$;
comment on function app.person_contacts(uuid, uuid) is 'The contacts that are the person of this chat, for a member of the business: ids only.';
revoke all on function app.person_contacts(uuid, uuid) from public, anon, authenticated, service_role;
grant execute on function app.person_contacts(uuid, uuid) to authenticated;

create function public.phone_call_match_person(p_tenant_id uuid, p_call_id uuid, p_phone text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  if p_call_id is null or p_phone is null or p_phone !~ '^\+[0-9]{8,15}$' then
    perform app.phone_error('invalid');
  end if;
  return jsonb_build_object('tied', app.call_tie(p_tenant_id, p_call_id, p_phone));   -- the number is compared here and stored nowhere
end;
$$;
comment on function public.phone_call_match_person(uuid, uuid, text) is 'The phone server, at the end of an incoming call: which contact has this number? The number is not stored.';
revoke all on function public.phone_call_match_person(uuid, uuid, text) from public, anon, authenticated, service_role;
grant execute on function public.phone_call_match_person(uuid, uuid, text) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ A. the history of a person
do $patch$
declare
  v_def text := pg_get_functiondef('public.customer_timeline(uuid,uuid,timestamptz,integer)'::regprocedure);
  v_pair text[];
begin
  foreach v_pair slice 1 in array array[
    array[$a$p_limit integer DEFAULT 50)$a$, $b$p_limit integer DEFAULT 50, p_kinds text[] DEFAULT NULL::text[])$b$],
    array[$a$  with items as ($a$,
$b$  with person as (
    select x.id from app.person_contacts(p_tenant_id, p_lead_id) as x(id)
  ), person_leads as (
    select p_lead_id as id
    union
    select l.id from public.leads l where l.tenant_id = p_tenant_id and l.contact_id in (select p.id from person p)
  ), items as ($b$],
    array[$a$from public.phone_calls c where c.tenant_id = p_tenant_id and c.lead_id = p_lead_id$a$,
          $b$from public.phone_calls c where c.tenant_id = p_tenant_id
       and c.id in (select a.id from person_leads x join public.phone_calls a on a.tenant_id = p_tenant_id and a.lead_id = x.id
                    union select b.id from person p join public.phone_calls b on b.tenant_id = p_tenant_id and b.contact_id = p.id)$b$],   -- two reads by index, not one through every call
    array[$a$from public.quotes q where q.tenant_id = p_tenant_id and q.lead_id = p_lead_id$a$, $b$from public.quotes q where q.tenant_id = p_tenant_id and q.lead_id in (select x.id from person_leads x)$b$],
    array[$a$from public.material_quotes m where m.tenant_id = p_tenant_id and m.lead_id = p_lead_id$a$, $b$from public.material_quotes m where m.tenant_id = p_tenant_id and m.lead_id in (select x.id from person_leads x)$b$],
    array[$a$from public.store_visits v where v.tenant_id = p_tenant_id and v.lead_id = p_lead_id$a$, $b$from public.store_visits v where v.tenant_id = p_tenant_id and v.lead_id in (select x.id from person_leads x)$b$],
    array[$a$from public.orders r where r.tenant_id = p_tenant_id and r.lead_id = p_lead_id$a$, $b$from public.orders r where r.tenant_id = p_tenant_id and r.lead_id in (select x.id from person_leads x)$b$],
    array[$a$where at is not null and (p_before is null or at < p_before)$a$, $b$where at is not null and (p_before is null or at < p_before) and (p_kinds is null or kind = any (p_kinds))$b$]
  ] loop
    if (length(v_def) - length(replace(v_def, v_pair[1], ''))) / length(v_pair[1]) <> 1 then
      raise exception 'customer chat settings: public.customer_timeline is not the function this migration expects: %', left(v_pair[1], 70);
    end if;
    v_def := replace(v_def, v_pair[1], v_pair[2]);
  end loop;
  drop function public.customer_timeline(uuid, uuid, timestamptz, integer);   -- one function, not two: a call with four arguments must find exactly one
  execute v_def;
end
$patch$;
revoke all on function public.customer_timeline(uuid, uuid, timestamptz, integer, text[]) from public, anon;
grant execute on function public.customer_timeline(uuid, uuid, timestamptz, integer, text[]) to authenticated, service_role;

-- ------------------------------------------------------------------------------------------------------------------------------ B. the settings of one customer
create table workspace.customer_chat_settings (
  tenant_id     uuid not null references public.tenants (id),
  contact_id    uuid not null,
  assistant_off boolean not null default false,
  own_limit     boolean not null default false,
  daily_limit   integer check (daily_limit between 1 and 1000000),
  updated_by    uuid not null,
  updated_at    timestamptz not null default now(),
  primary key (tenant_id, contact_id),
  foreign key (tenant_id, contact_id) references public.contacts (tenant_id, id),
  check (own_limit or daily_limit is null),
  check (assistant_off or own_limit)
);
comment on table workspace.customer_chat_settings is 'What the Owner or an Admin set for one customer in the chat; no row = the shop''s usual. No customer words, no number. Read and written only through functions.';
comment on column workspace.customer_chat_settings.own_limit is 'True: daily_limit counts for this customer instead of the shop''s number.';
comment on column workspace.customer_chat_settings.daily_limit is 'With own_limit: the most messages a day, NULL = no limit.';
alter table workspace.customer_chat_settings enable row level security;
alter table workspace.customer_chat_settings force row level security;
revoke all on workspace.customer_chat_settings from public, anon, authenticated, service_role;

create function app.customer_assistant_off(p_tenant uuid, p_lead uuid) returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select exists (select 1 from public.leads l join workspace.customer_chat_settings s on s.tenant_id = l.tenant_id and s.contact_id = l.contact_id
                  where l.tenant_id = p_tenant and l.id = p_lead and s.assistant_off)
$$;
comment on function app.customer_assistant_off(uuid, uuid) is 'The Owner or an Admin switched automatic replies off for the person of this chat.';
revoke all on function app.customer_assistant_off(uuid, uuid) from public, anon, authenticated, service_role;

create function app.outbox_auto_answer(m public.outbox_messages) returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select m.source in ('assistant', 'system') and m.decided_by is null and m.edited_by is null
     and case when m.category = 'reply_to_inbound'
              -- in an open chat the confirmation of a visit (booked, moved, sent again) is written as a reply: it belongs to the visit, not to the assistant's answers
              then not exists (select 1 from public.store_visits v where v.tenant_id = m.tenant_id and v.lead_id = m.lead_id and m.id in (v.confirmation_message_id, v.reminder_message_id))
              -- the first message for photos asked for on a call: the photos wait behind it
              else exists (select 1 from workspace.call_samples s where s.tenant_id = m.tenant_id and s.lead_id = m.lead_id and s.state = 'waiting' and s.hello_message_id = m.id) end
$$;
comment on function app.outbox_auto_answer(public.outbox_messages) is 'What the assistant sends by itself and "off" for one customer stops: an answer nobody wrote, changed or approved, and the first message for photos asked for on a call. Not what belongs to a visit.';
revoke all on function app.outbox_auto_answer(public.outbox_messages) from public, anon, authenticated, service_role;

-- the answer to RESCHEDULE and CANCEL after our own visit message (20261231998848) belongs to the visit too, and is always given. That migration comes before this one; without it there is no such answer
do $patch$
declare
  v_def text := pg_get_functiondef('app.outbox_auto_answer(public.outbox_messages)'::regprocedure);
  v_a   text := 'then not exists (select 1 from public.store_visits v';
begin
  if to_regclass('workspace.visit_words') is not null then
    if (length(v_def) - length(replace(v_def, v_a, ''))) / length(v_a) <> 1 then
      raise exception 'customer chat settings: app.outbox_auto_answer is not the one written above';
    end if;
    execute replace(v_def, v_a, 'then not exists (select 1 from workspace.visit_words w where w.workspace_id = m.tenant_id and w.message_id = m.id) and' || substr(v_a, 5));
  end if;
end
$patch$;

create function app.call_samples_stopped(p_tenant uuid, p_message uuid) returns void
language plpgsql
security definer
set search_path = ''
as $$
declare
  s record;
begin
  -- the first message does not go, so the photos behind it never would: a person sends them (the to-do app.call_samples_release writes)
  for s in update workspace.call_samples x set state = 'unavailable', updated_at = app.outbox_now() where x.tenant_id = p_tenant and x.hello_message_id = p_message and x.state = 'waiting' returning x.lead_id, x.photo_ids loop
    insert into public.price_asks (tenant_id, lead_id, contact_id, item, source, kind)
    select p_tenant, l.id, l.contact_id, left('Photos: ' || coalesce(nullif(array_to_string(app.call_samples_names(p_tenant, s.photo_ids), ', '), ''), 'asked for on a call'), 120), 'call', 'follow_up'
      from public.leads l where l.tenant_id = p_tenant and l.id = s.lead_id;
  end loop;
end;
$$;
comment on function app.call_samples_stopped(uuid, uuid) is 'The first message for photos asked for on a call was stopped: the photos become a to-do.';
revoke all on function app.call_samples_stopped(uuid, uuid) from public, anon, authenticated, service_role;

create function app.outbox_limit_for(p_tenant uuid, p_contact uuid) returns integer
language sql
stable
security definer
set search_path = ''
as $$
  select case when s.own_limit then s.daily_limit else app.outbox_limit(p_tenant) end
    from (select 1) one left join workspace.customer_chat_settings s on s.tenant_id = p_tenant and s.contact_id = p_contact
$$;
comment on function app.outbox_limit_for(uuid, uuid) is 'The most messages a day to this customer: their own number, else the shop''s. NULL = no limit.';
revoke all on function app.outbox_limit_for(uuid, uuid) from public, anon, authenticated, service_role;

create function app.customer_chat_settings_json(p_tenant uuid, p_lead uuid, p_contact uuid) returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  select jsonb_build_object(
    'lead_id', p_lead, 'contact_id', p_contact,
    'assistant', case when s.assistant_off then 'off' else 'usual' end,
    'daily_limit', jsonb_build_object('mode', case when s.own_limit and s.daily_limit is null then 'none' when s.own_limit then 'own' else 'usual' end, 'value', s.daily_limit),
    'shop', jsonb_build_object('assistant_on', exists (select 1 from workspace.auto_reply a where a.workspace_id = p_tenant and a.enabled) and app.agent_switches_on(p_tenant, 'assistant'),
                               'daily_limit', app.outbox_limit(p_tenant)),
    'can_change', app.has_tenant_role(p_tenant, array['owner', 'admin']::public.app_role[]))
    from (select 1) one left join workspace.customer_chat_settings s on s.tenant_id = p_tenant and s.contact_id = p_contact
$$;
revoke all on function app.customer_chat_settings_json(uuid, uuid, uuid) from public, anon, authenticated, service_role;

create function public.customer_chat_settings_get(p_tenant_id uuid, p_lead_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_contact uuid;
begin
  if auth.uid() is null or p_tenant_id is null or p_lead_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  select k.id into v_contact from public.leads l join public.contacts k on k.tenant_id = l.tenant_id and k.id = l.contact_id where l.tenant_id = p_tenant_id and l.id = p_lead_id and k.erased_at is null;
  if not found then
    perform app.wa_error('reference');
  end if;
  return app.customer_chat_settings_json(p_tenant_id, p_lead_id, v_contact);
end;
$$;
revoke all on function public.customer_chat_settings_get(uuid, uuid) from public, anon, authenticated, service_role;
grant execute on function public.customer_chat_settings_get(uuid, uuid) to authenticated;

-- p_assistant: null = leave, 'usual', 'off'. p_limit_mode: null = leave, 'usual', 'own' (with p_limit), 'none'
create function public.customer_chat_settings_set(p_tenant_id uuid, p_lead_id uuid, p_assistant text default null, p_limit_mode text default null, p_limit integer default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid     uuid := auth.uid();
  v_contact uuid;
  v_old     jsonb;
  v_new     jsonb;
  v_msg     uuid;
  s         workspace.customer_chat_settings;
begin
  if v_uid is null or p_tenant_id is null or p_lead_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  if (p_assistant is null and p_limit_mode is null) or p_assistant not in ('usual', 'off') or p_limit_mode not in ('usual', 'own', 'none')
     or (p_limit_mode is not distinct from 'own') <> (p_limit is not null) or p_limit not between 1 and 1000000 then
    perform app.wa_error('invalid');
  end if;
  select k.id into v_contact from public.leads l join public.contacts k on k.tenant_id = l.tenant_id and k.id = l.contact_id where l.tenant_id = p_tenant_id and l.id = p_lead_id and k.erased_at is null;
  if not found then
    perform app.wa_error('reference');
  end if;
  perform pg_advisory_xact_lock(hashtextextended('outbox:' || v_contact::text, 0));   -- the lock every message to this person takes: a reply is either before this change (and stopped below) or after it
  v_old := app.customer_chat_settings_json(p_tenant_id, p_lead_id, v_contact);
  select * into s from workspace.customer_chat_settings x where x.tenant_id = p_tenant_id and x.contact_id = v_contact;
  s.assistant_off := case when p_assistant is null then coalesce(s.assistant_off, false) else p_assistant = 'off' end;
  if p_limit_mode is not null then
    s.own_limit := p_limit_mode <> 'usual';
    s.daily_limit := p_limit;
  end if;
  s.own_limit := coalesce(s.own_limit, false);
  if s.assistant_off or s.own_limit then
    insert into workspace.customer_chat_settings (tenant_id, contact_id, assistant_off, own_limit, daily_limit, updated_by) values (p_tenant_id, v_contact, s.assistant_off, s.own_limit, s.daily_limit, v_uid)
    on conflict (tenant_id, contact_id) do update set assistant_off = excluded.assistant_off, own_limit = excluded.own_limit, daily_limit = excluded.daily_limit, updated_by = excluded.updated_by, updated_at = now();
  else
    delete from workspace.customer_chat_settings x where x.tenant_id = p_tenant_id and x.contact_id = v_contact;
  end if;
  if s.assistant_off then   -- an automatic reply that waits to go and that nobody approved does not go any more; one that is being sent right now is left alone
    for v_msg in update public.outbox_messages m set status = 'blocked', reason = 'auto_off', scheduled_for = null
     where m.id in (select o.id from public.outbox_messages o
                     where o.tenant_id = p_tenant_id and o.contact_id = v_contact and o.status = 'queued' and o.claimed_at is null and app.outbox_auto_answer(o)
                       for update skip locked) returning m.id loop   -- one that the sender holds at this moment is looked at there (app.outbox_claim_due_core)
      perform app.call_samples_stopped(p_tenant_id, v_msg);
    end loop;
  end if;
  v_new := app.customer_chat_settings_json(p_tenant_id, p_lead_id, v_contact);
  if v_new is distinct from v_old then
    perform app.write_audit_event(p_tenant_id, 'customer.chat_settings', 'contact', v_contact, jsonb_build_object('assistant', v_old -> 'assistant', 'daily_limit', v_old -> 'daily_limit'),
                                  jsonb_build_object('assistant', v_new -> 'assistant', 'daily_limit', v_new -> 'daily_limit'));
  end if;
  return v_new;
end;
$$;
revoke all on function public.customer_chat_settings_set(uuid, uuid, text, text, integer) from public, anon, authenticated, service_role;
grant execute on function public.customer_chat_settings_set(uuid, uuid, text, text, integer) to authenticated;

create function app.customer_chat_settings_forget() returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  delete from workspace.customer_chat_settings where tenant_id = new.tenant_id and contact_id = new.id;
  return null;
end;
$$;
revoke all on function app.customer_chat_settings_forget() from public, anon, authenticated, service_role;
create trigger contacts_chat_settings_forget after update of erased_at on public.contacts
  for each row when (old.erased_at is null and new.erased_at is not null) execute function app.customer_chat_settings_forget();

-- ------------------------------------------------------------------------------------------------------------------------------ B. where the settings are obeyed
do $patch$
declare
  v_def  text;
  v_pair text[];
  r      record;
begin
  for r in select * from (values
    -- "Book this visit" on a call that was tied to a contact put away since: the visit makes a new contact, and the call follows it (before, such a call had no contact)
    ('app.phone_calls_guard()'::regprocedure, array[
      array[$a$or (old.contact_id is null and new.contact_id is not null))$a$, $b$or (new.contact_id is not null and (old.contact_id is null or app.contact_gone(old.tenant_id, old.contact_id)))
                     or (new.contact_id is null and old.lead_id is null and new.lead_id is null and old.direction = 'inbound' and coalesce(current_setting('app.call_untie', true), '') = 'on'))$b$]]),   -- a tie made by itself is taken back
    -- a call filed under a contact that has another number now (and that no person tied): the contact with the caller's number, not that one
    ((select p.oid::regprocedure from pg_proc p where p.pronamespace = 'public'::regnamespace and p.proname = 'call_visit_book'), array[
      array[$a$  perform set_config('app.call_visit_book', p_call_id::text, true);
$a$, $b$  perform set_config('app.call_visit_book', p_call_id::text, true);
  perform set_config('app.call_untie', 'on', true);
  update public.phone_calls x set contact_id = null   -- 998852
   where x.id = c.id and x.tenant_id = p_tenant_id and x.lead_id is null and x.contact_id is not null
     and not exists (select 1 from public.contacts k where k.tenant_id = p_tenant_id and k.id = x.contact_id and app.phone_norm(k.phone) = app.phone_norm(n.caller_phone));
  perform set_config('app.call_untie', '', true);
$b$],
      array[$a$set contact_id = coalesce(contact_id, v_contact.id), lead_id$a$, $b$set contact_id = case when contact_id is null or app.contact_gone(tenant_id, contact_id) then v_contact.id else contact_id end, lead_id$b$],
      array[$a$and (contact_id is null or lead_id is null);$a$, $b$and (contact_id is null or lead_id is null or app.contact_gone(tenant_id, contact_id));$b$]]),
    ('app.outbox_hard_block(uuid, public.contacts, uuid, timestamptz)'::regprocedure, array[
      array[$a$>= app.outbox_limit(p_tenant) then$a$, $b$>= app.outbox_limit_for(p_tenant, c.id) then   -- 998852; null: no limit$b$]]),
    ('app.outbox_claim_due_core(uuid, integer, boolean)'::regprocedure, array[
      array[$a$    if v_hard is not null then
$a$, $b$    if v_hard is null and app.outbox_auto_answer(r) and app.customer_assistant_off(p_tenant_id, r.lead_id) then
      v_hard := 'auto_off';   -- 998852: switched off for this customer after the answer was made
      perform app.call_samples_stopped(p_tenant_id, r.id);
    end if;
    if v_hard is not null then
$b$]]),
    ('public.scheduler_auto_reply_pending(integer)'::regprocedure, array[
      array[$a$and not app.contact_unconfirmed(e.tenant_id, e.lead_id)$a$, $b$and not app.contact_unconfirmed(e.tenant_id, e.lead_id) and not app.customer_assistant_off(e.tenant_id, e.lead_id)$b$]]),
    ('public.scheduler_away_reply_pending(integer)'::regprocedure, array[
      array[$a$and not app.contact_unconfirmed(e.tenant_id, e.lead_id)$a$, $b$and not app.contact_unconfirmed(e.tenant_id, e.lead_id) and not app.customer_assistant_off(e.tenant_id, e.lead_id)$b$]]),
    ((select p.oid::regprocedure from pg_proc p where p.pronamespace = 'public'::regnamespace and p.proname = 'scheduler_auto_reply_submit'), array[
      array[$a$or app.contact_unconfirmed(e.tenant_id, e.lead_id)$a$, $b$or app.contact_unconfirmed(e.tenant_id, e.lead_id) or app.customer_assistant_off(e.tenant_id, e.lead_id)$b$]]),
    ((select p.oid::regprocedure from pg_proc p where p.pronamespace = 'public'::regnamespace and p.proname = 'scheduler_away_reply_submit'), array[
      array[$a$or app.contact_unconfirmed(e.tenant_id, e.lead_id)$a$, $b$or app.contact_unconfirmed(e.tenant_id, e.lead_id) or app.customer_assistant_off(e.tenant_id, e.lead_id)$b$]]),
    ((select p.oid::regprocedure from pg_proc p where p.pronamespace = 'public'::regnamespace and p.proname = 'scheduler_send_on_request_submit'), array[
      array[$a$or app.contact_unconfirmed(e.tenant_id, e.lead_id)$a$, $b$or app.contact_unconfirmed(e.tenant_id, e.lead_id) or app.customer_assistant_off(e.tenant_id, e.lead_id)$b$]]),
    ((select p.oid::regprocedure from pg_proc p where p.pronamespace = 'public'::regnamespace and p.proname = 'scheduler_call_samples_send'), array[
      array[$a$or app.wa_person_on_phone(p_tenant_id, v_lead, v_now - interval '4 hours') then$a$,
            $b$or app.customer_assistant_off(p_tenant_id, v_lead) or app.wa_person_on_phone(p_tenant_id, v_lead, v_now - interval '4 hours') then$b$]]),
    ('app.call_samples_release()'::regprocedure, array[
      array[$a$elsif cardinality(v_photos) = 0 or$a$, $b$elsif cardinality(v_photos) = 0 or app.customer_assistant_off(s.tenant_id, s.lead_id) or$b$]]),
    ((select p.oid::regprocedure from pg_proc p where p.pronamespace = 'public'::regnamespace and p.proname = 'scheduler_missed_call'), array[
      array[$a$if v_lead is not null and c.whatsapp_consent = 'granted'$a$, $b$if v_lead is not null and not app.customer_assistant_off(p_tenant_id, v_lead) and c.whatsapp_consent = 'granted'$b$]]),
    ('public.conversation_set_assistant(uuid, uuid, boolean)'::regprocedure, array[
      array[$a$'assistant_enabled', p_enabled);$a$,
            $b$'assistant_enabled', p_enabled and not app.customer_assistant_off(p_tenant_id, p_lead_id))
         || case when app.customer_assistant_off(p_tenant_id, p_lead_id) then '{"assistant_off_for_customer": true}'::jsonb else '{}'::jsonb end;$b$]]),
    ('public.conversation_list(uuid, integer, timestamptz)'::regprocedure, array[
      array[$a$coalesce(st.assistant_enabled, true) as assistant_enabled$a$, $b$coalesce(st.assistant_enabled, true) and not app.customer_assistant_off(l.tenant_id, l.id) as assistant_enabled$b$]]),
    ('public.conversation_thread(uuid, uuid, integer, timestamptz)'::regprocedure, array[
      array[$a$    'assistant_enabled', v_channel <> 'instagram' and coalesce($a$,
            $b$    'assistant_off_for_customer', app.customer_assistant_off(p_tenant_id, p_lead_id),
    'assistant_enabled', v_channel <> 'instagram' and not app.customer_assistant_off(p_tenant_id, p_lead_id) and coalesce($b$],
      array[$a$      when not coalesce((select s.assistant_enabled$a$, $b$      when app.customer_assistant_off(p_tenant_id, p_lead_id) or not coalesce((select s.assistant_enabled$b$]]),
    ('app.erase_tenant(public.erasure_requests)'::regprocedure, array[
      array[$a$  delete from workspace.customer_checks where tenant_id = r.tenant_id;$a$,
            $b$  delete from workspace.customer_chat_settings where tenant_id = r.tenant_id;   -- 998852
  get diagnostics n = row_count;
  v_counts := app.erasure_add(v_counts, 'customer_chat_settings.deleted', n);
  delete from workspace.customer_checks where tenant_id = r.tenant_id;$b$]])
  ) as x(fn, pairs) loop
    v_def := pg_get_functiondef(r.fn);
    foreach v_pair slice 1 in array r.pairs loop
      if (length(v_def) - length(replace(v_def, v_pair[1], ''))) / length(v_pair[1]) <> 1 then
        raise exception 'customer chat settings: % is not the function this migration expects: %', r.fn, left(v_pair[1], 60);
      end if;
      v_def := replace(v_def, v_pair[1], v_pair[2]);
    end loop;
    execute v_def;
  end loop;
end;
$patch$;

-- ------------------------------------------------------------------------------------------------------------------------------ C. the photos of one chat
-- SECURITY INVOKER: the member's own access decides every row, as in the thread. p_after: the id of the last row of the page before. Paths, not addresses: the API signs them with the member's own token.
create function public.conversation_media(p_tenant_id uuid, p_lead_id uuid, p_after uuid default null, p_limit integer default 30) returns jsonb
language plpgsql
stable
set search_path = ''
as $$
declare
  v_at  timestamptz;
  v_msg uuid;
  v_pos smallint;
begin
  if auth.uid() is null or p_tenant_id is null or p_lead_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_limit is null or p_limit not between 1 and 101 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  if not exists (select 1 from public.leads l join public.contacts k on k.tenant_id = l.tenant_id and k.id = l.contact_id where l.tenant_id = p_tenant_id and l.id = p_lead_id and k.erased_at is null) then
    raise exception 'not found' using errcode = '23503';
  end if;
  if p_after is not null then
    select m.created_at, m.id, d.position into v_at, v_msg, v_pos from public.outbox_message_media d join public.outbox_messages m on m.tenant_id = d.tenant_id and m.id = d.message_id
     where d.tenant_id = p_tenant_id and d.id = p_after and m.lead_id = p_lead_id;
    if not found then
      raise exception 'invalid input' using errcode = '22023';
    end if;
  end if;
  return coalesce((
    select jsonb_agg(x.j order by x.created_at desc, x.message_id desc, x.position) from (
      select m.created_at, m.id as message_id, d.position,
             jsonb_build_object('id', d.id, 'message_id', m.id, 'at', coalesce(m.sent_at, m.created_at), 'status', m.status, 'name', i.name,
                                'bucket', p.bucket, 'path', p.path, 'thumb_path', p.thumb_path, 'removed', p.removed_at is not null) as j
        from public.outbox_messages m
        join public.outbox_message_media d on d.tenant_id = m.tenant_id and d.message_id = m.id
        join public.catalogue_photos p on p.tenant_id = d.tenant_id and p.id = d.photo_id
        left join public.catalogue_items i on i.tenant_id = p.tenant_id and i.id = p.item_id
       where m.tenant_id = p_tenant_id and m.lead_id = p_lead_id and m.status in ('sent', 'queued', 'needs_approval')
         and (p_after is null or m.created_at < v_at or (m.created_at = v_at and (m.id < v_msg or (m.id = v_msg and d.position > v_pos))))
       order by m.created_at desc, m.id desc, d.position
       limit p_limit) x), '[]'::jsonb);
end;
$$;
revoke all on function public.conversation_media(uuid, uuid, uuid, integer) from public, anon, authenticated, service_role;
grant execute on function public.conversation_media(uuid, uuid, uuid, integer) to authenticated;
