-- The name a caller gave is the customer's name (26 Dec 2026, owner: "if our assistant doesn't know the customer name, it asks for it, and then it can use the customer name").
-- A caller said their name when asked, yet the WhatsApp message greeted "Caller": the photos asked for on that call had already made the contact as "Caller ending 588", and the name was only used for a NEW contact.
--
-- What changes: once a call is over and its record holds the caller's name, the contact of that call gets this name, but ONLY while its saved name is one our own code made because nobody had given a name:
--   "Caller ending 588" (20261231998690, 20261231998826) or "WhatsApp 4407" (20261117090000, 20261224130000), with exactly the last digits of that contact's own number.
--   * one place, app.contact_takes_said_name(call), run by two triggers: the call's record is written or corrected, or gets its contact (public.phone_calls); the caller's number is kept (public.call_back_numbers).
--     So it does not matter which function saves the outcome, and the name stands before a person books the visit or the worker writes the confirmation.
--   * who the contact is: the call's own contact, else the one with the number kept for the call (the same rule as call_visit_book: oldest, not erased, not archived), else the one the photos of this call were for.
--   * never: a name a person typed or imported (so with several people on one number the saved name stays); an erased, archived or stopped contact; a practice or test call; a hidden number; a number on the do-not-call list; a caller who asked not to be called;
--     a wrong number or another person on the line; a name that is unclean, longer than 60, no name at all ("Customer", "Sir garu", digits), or the assistant's or the business's own.
--   * a title in front (Mr, Mrs, Ms, Dr, Sri, Shri, Smt) is left out: messages greet by the first word.
--   * it never waits for a contact another session holds: then the name is not taken this time.
--   * a failure never breaks the call's record: it is swallowed with its error class only. No name and no number is ever logged; the contact's own audit trigger records that full_name changed, without the words.
-- Not here: old placeholders are not repaired (a finished call is only read again when it is corrected or booked), nothing is sent, no consent is touched.
-- ADDITIVE: two triggers and their functions; no existing function, signature or right changes, so the API and worker that run today need nothing.
-- WAY BACK: drop trigger phone_calls_said_name on public.phone_calls; drop trigger call_back_numbers_said_name on public.call_back_numbers;
--           drop function app.said_name_after_call(); drop function app.said_name_after_number(); drop function app.contact_takes_said_name(uuid); drop function app.said_name(uuid, text, text);
--           drop function app.is_made_up_contact_name(text, text); Names already given stay: they are what the callers said.

set local lock_timeout = '5s';   -- the two triggers need a short lock on the calls table: rather fail and be run again than hold up a call

-- is this saved name one our code made from the end of the contact's own number? (app/display_name.py knows the same forms)
create function app.is_made_up_contact_name(p_name text, p_phone text) returns boolean
language sql
immutable
set search_path = ''
as $$
  select coalesce(p_name = 'Caller ending ' || right(x.digits, 3) or p_name = 'WhatsApp ' || right(x.digits, 4), false)
    from (select regexp_replace(p_phone, '[^0-9]', '', 'g') as digits) x
$$;
revoke all on function app.is_made_up_contact_name(text, text) from public, anon, authenticated, service_role;

-- the name as it may be saved, or null when it is nobody's name here
create function app.said_name(p_tenant uuid, p_name text, p_assistant text) returns text
language plpgsql
stable
set search_path = ''
as $$
declare
  v       text := btrim(regexp_replace(coalesce(p_name, ''), '\s+', ' ', 'g'));
  v_whole text := lower(regexp_replace(v, '[[:space:].,''()-]+', '', 'g'));   -- as it was said, with "Sri": a business may be called "Sri Silks"
  v_plain text;
  v_first text;
begin
  v := regexp_replace(v, '^((mr|mrs|ms|dr|sri|shri|smt)(\.\s*|\s+))+(?=[^[:space:].])', '', 'i');   -- the greeting takes the first word: never "Hello Mr."
  v_plain := lower(regexp_replace(v, '[[:space:].,''()-]+', '', 'g'));
  v_first := lower(btrim(split_part(v, ' ', 1), '.,''-'));
  if char_length(v) not between 2 and 60 or char_length(v_plain) < 2 or not app.text_is_clean(v)
     or v ~ '[]0-9@<>{}|\\/:;"_=+*#%&!?~^$()[]' or v ~ '[\u0966-\u096F\u0C66-\u0C6F\u0CE6-\u0CEF]'
     or v_first in ('the', 'caller', 'customer', 'speaker', 'whatsapp', 'instagram', 'lead', 'enquiry', 'inquiry', 'contact', 'number', 'new', 'unknown', 'undefined', 'anonymous', 'nobody', 'there', 'not', 'no', 'none', 'null', 'n.a',
                    'yes', 'hello')
     -- nothing but words one says to anybody: "Sir", "Sir garu", "Amma"
     or not exists (select 1 from regexp_split_to_table(lower(v), '[[:space:].,-]+') w
                     where w <> '' and w not in ('sir', 'madam', 'maam', 'amma', 'garu', 'ji', 'nil', 'yes', 'hello', 'mr', 'mrs', 'ms', 'dr', 'smt', 'assistant', 'ai')) then
    return null;
  end if;
  if exists (select 1
               from unnest(array[p_assistant, (select s.assistant_name from public.assistant_settings s where s.tenant_id = p_tenant), (select t.name from public.tenants t where t.id = p_tenant)]) o
              where lower(regexp_replace(o, '[[:space:].,''()-]+', '', 'g')) in (v_plain, v_whole)) then
    return null;
  end if;
  return v;
end;
$$;
revoke all on function app.said_name(uuid, text, text) from public, anon, authenticated, service_role;

-- It never makes the call's record wait: a contact somebody else is changing right now is left alone (a cancelled statement is not caught by "when others" and would lose the whole record), and any other lock is waited
-- for at most 300 ms (lock_timeout, which is caught).
create function app.contact_takes_said_name(p_call uuid) returns void
language plpgsql
security definer
set search_path = ''
set lock_timeout = '300ms'
as $$
declare
  c         public.phone_calls;
  v_name    text;
  v_phone   text;
  v_contact uuid;
begin
  select * into c from public.phone_calls x where x.id = p_call;
  if not found or c.ended_at is null or c.simulated or c.sandbox or coalesce(c.category, '') in ('do_not_call', 'wrong_number', 'wrong_person') or coalesce(c.captured ->> 'caller_number', '') = 'hidden_by_forwarding'
     or app.erasure_running(c.tenant_id)
     or exists (select 1 from public.call_back_numbers n where n.tenant_id = c.tenant_id and n.call_id = c.id and n.on_do_not_call) then
    return;
  end if;
  v_name := app.said_name(c.tenant_id, coalesce(c.captured_corrected ->> 'name', c.captured ->> 'name'), c.assistant_name);   -- a person's correction before what was heard
  if v_name is null then
    return;
  end if;
  v_contact := c.contact_id;
  if v_contact is null and c.direction = 'inbound' then
    select n.caller_phone into v_phone from public.call_back_numbers n
     where n.tenant_id = c.tenant_id and n.call_id = c.id and n.cleared_at is null and n.caller_phone is not null and n.created_at > now() - interval '14 days';
    if v_phone is not null then
      select k.id into v_contact from public.contacts k
       where k.tenant_id = c.tenant_id and k.erased_at is null and k.archived_at is null and k.phone is not null and app.phone_norm(k.phone) = app.phone_norm(v_phone)
       order by k.created_at, k.id limit 1;
    else
      select l.contact_id into v_contact from workspace.call_samples s join public.leads l on l.tenant_id = s.tenant_id and l.id = s.lead_id
       where s.tenant_id = c.tenant_id and s.call_id = c.id order by s.asked_at, s.id limit 1;
    end if;
  end if;
  perform 1 from public.contacts k where k.tenant_id = c.tenant_id and k.id = v_contact for no key update skip locked;
  if not found then
    return;
  end if;
  update public.contacts k set full_name = v_name
   where k.tenant_id = c.tenant_id and k.id = v_contact and k.erased_at is null and k.archived_at is null and k.suppressed_at is null and app.is_made_up_contact_name(k.full_name, k.phone);
exception when others then
  raise warning 'said name: not saved (%)', sqlstate;   -- the class only, never a name or a number; the call's record stands
end;
$$;
revoke all on function app.contact_takes_said_name(uuid) from public, anon, authenticated, service_role;

create function app.said_name_after_call() returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  perform app.contact_takes_said_name(new.id);
  return null;
end;
$$;
revoke all on function app.said_name_after_call() from public, anon, authenticated, service_role;
create trigger phone_calls_said_name after insert or update of captured, captured_corrected, contact_id on public.phone_calls for each row
  when (new.ended_at is not null and (new.captured ? 'name' or new.captured_corrected ? 'name'))
  execute function app.said_name_after_call();

create function app.said_name_after_number() returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  perform app.contact_takes_said_name(new.call_id);
  return null;
end;
$$;
revoke all on function app.said_name_after_number() from public, anon, authenticated, service_role;
create trigger call_back_numbers_said_name after insert on public.call_back_numbers for each row
  when (new.caller_phone is not null)
  execute function app.said_name_after_number();
