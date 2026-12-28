-- "Did they ask not to be called?" (27 Dec 2026). A call in which that is NOT sure used to put the number on the do-not-call list, and lost its summary and visit. Now it ends as every other call and carries one open question for the
-- business (`phone_calls.refusal_check` = 'open'). While it is open no automatic call goes to that number, and Today shows it as an item of its own (`refusal_to_check`), for as long as it holds calls back. It ends ONLY by an answer of the
-- Owner or an Admin (they can read the call): 'asked' (the same entry on the do-not-call list as a clear "do not call me") or 'fine'. "Done" on the call, or on its visit, does not touch it. WhatsApp is not touched while it is open.
--   * public.phone_call_finish: the phone server hands the question over as `captured.refusal_to_check` (the place in the transcript, or '?'); it is taken out of `captured` and kept in the columns. A column, because the words of a call
--     can be erased after some days and the question must outlive them. Calls from before this migration have NULL: nobody is held back by surprise.
--   * app.refusal_to_check(tenant, number): is there an open one? By the number kept for the call (14 days), and by the saved people who have or had that number (`refusal_contacts`, written down with the question, when somebody saves the
--     number later, and before the number is deleted): for a saved person it holds until it is answered; an unsaved caller is free when the number is gone.
--   * public.call_facts (every automatic call): `can_contact` is false then, so the gate says `no_consent`. app.return_call_why (the one call back after a hang-up): 'stopped'.
--   * public.phone_call_handled, public.phone_visit_ask_close (the caller asks for another time in a later call): the number of an open question is not cleared by them. Our one call back to a person who hung up keeps a copy of the number
--     of its own (phone_call_finish), because the entry of their call goes when somebody marks it done or they are helped. public.today_summary: the item; these items do not count against the list's 20, so newer work never pushes one out.
-- Additive; an API from before it writes such calls onto the list, as before. Each patch refuses to run when the text is not the one it expects.
-- WAY BACK (a new migration): replace the inserted texts (v_new) with the old ones (v_old), then drop public.call_refusal_answer, public.call_refusal_state, the two triggers, the app.refusal_* functions, the index and the columns.
set local lock_timeout = '5s';

alter table public.phone_calls
  add column refusal_check text check (refusal_check is null or refusal_check in ('open', 'asked', 'fine')),
  add column refusal_line smallint check (refusal_line is null or refusal_line >= 0),
  add column refusal_contacts uuid[],
  add column refusal_about uuid[],
  add column refusal_own uuid[],
  add column refusal_calls text check (refusal_calls is null or refusal_calls in ('listed', 'held', 'free', 'no_consent', 'no_number')),
  add column refusal_held_by uuid,
  add column refusal_answered_by uuid,
  add column refusal_answered_at timestamptz;
comment on column public.phone_calls.refusal_check is 'SAFE: a closed word: did they ask not to be called? open | asked | fine; null: no such question. CLEAN-EXEMPT: closed CHECK list';
comment on column public.phone_calls.refusal_line is 'Which line of the transcript (from 0) the question is about; null: not known';
comment on column public.phone_calls.refusal_contacts is 'SAFE: the ids of the saved contacts that have or had the number of an open question. The number itself goes after 14 days; by these the question still holds. CLEAN-EXEMPT: uuid';
comment on column public.phone_calls.refusal_about is 'SAFE: the ids of the contacts an answer is about: who had the number at the call, and who has it now (or had it last). Their names are shown, and only they are listed. CLEAN-EXEMPT: uuid';
comment on column public.phone_calls.refusal_own is 'SAFE: the ids of the contacts that had the number when the call was made; empty: an unsaved caller. CLEAN-EXEMPT: uuid';
comment on column public.phone_calls.refusal_calls is 'SAFE: a closed word: what the answer said about automatic calls (listed | held | free | no_consent | no_number), so that the page says the same later. CLEAN-EXEMPT: closed CHECK list';
comment on column public.phone_calls.refusal_held_by is 'SAFE: with refusal_calls held: the id of the other call whose question holds the number. CLEAN-EXEMPT: uuid';
comment on column public.phone_calls.refusal_answered_by is 'SAFE: the id of the member who answered refusal_check. CLEAN-EXEMPT: uuid';
comment on column public.phone_calls.refusal_answered_at is 'When refusal_check was answered';

create index phone_calls_refusal_open_idx on public.phone_calls (tenant_id) where refusal_check = 'open';

-- (plpgsql, so that their plans are kept: Today asks them for every open question)
-- the number kept for the call, while it is one (an erased person's reads "erased-...")
create function app.refusal_kept(p_tenant uuid, p_call uuid) returns table (phone text, listed boolean)
language plpgsql stable security definer rows 1 set search_path = '' as
$$
#variable_conflict use_column
begin
  return query
  select n.caller_phone, n.on_do_not_call from public.call_back_numbers n
   where n.tenant_id = p_tenant and n.call_id = p_call and n.cleared_at is null and n.caller_phone ~ '^\+' and n.created_at > now() - app.call_back_days(n.why);
end $$;

-- who an answer is about, as things are now: who had the number at the call and who has it now; nobody has it, or no number any more: as written down last. (The number itself is looked at for as long as it is there, also in the last
-- hour before the clean-up takes it.) Before the first note of a call to a contact: the contact, and who else has that number
create function app.refusal_about_now(p_tenant uuid, p_call uuid) returns uuid[]
language plpgsql stable security definer set search_path = '' as
$$
declare
  c      public.phone_calls;
  v_have uuid[];
begin
  select * into c from public.phone_calls x where x.tenant_id = p_tenant and x.id = p_call;
  select array_agg(k.id) into v_have from public.call_back_numbers n join public.contacts k on k.tenant_id = n.tenant_id and k.erased_at is null and k.phone is not null and app.phone_norm(k.phone) = app.phone_norm(n.caller_phone)
   where n.tenant_id = p_tenant and n.call_id = p_call and n.cleared_at is null and n.caller_phone ~ '^\+';
  if v_have is null then
    if c.refusal_about is not null or c.contact_id is null then
      return c.refusal_about;
    end if;
    select array_agg(k.id) into v_have from public.contacts t join public.contacts k on k.tenant_id = t.tenant_id and k.erased_at is null and (k.id = t.id or (k.phone is not null and app.phone_norm(k.phone) = app.phone_norm(t.phone)))
     where t.tenant_id = p_tenant and t.id = c.contact_id and t.erased_at is null;
  end if;
  return (select array_agg(distinct i.id order by i.id) from unnest(v_have || c.refusal_own) i(id));
end $$;

-- the saved people an answer is about (their names are shown, and "asked" lists exactly them). More than these may be HELD (refusal_contacts: everybody who had the number since the call), so if all of these are gone, the others are asked about
create function app.refusal_people(p_tenant uuid, p_call uuid) returns table (id uuid, full_name text, phone text, listed boolean, may boolean)
language plpgsql stable security definer rows 2 set search_path = '' as
$$
#variable_conflict use_column
begin
  return query
  with x as (
    select k.id, i.rank from public.phone_calls c
      cross join lateral (select unnest(app.refusal_about_now(p_tenant, p_call)) as id, 1 as rank union all select unnest(array_append(c.refusal_contacts, c.contact_id)), 2) i
      join public.contacts k on k.tenant_id = c.tenant_id and k.id = i.id and k.erased_at is null
     where c.tenant_id = p_tenant and c.id = p_call)
  select k.id, k.full_name, k.phone, k.suppressed_at is not null, k.phone is not null and k.phone_consent = 'granted' and k.archived_at is null
    from public.contacts k where k.tenant_id = p_tenant and k.id in (select x.id from x where x.rank = (select min(y.rank) from x y));
end $$;

-- the numbers it is about: the kept one and the ones of these people. No row: nobody can be called because of this call.
-- `shared`: not the number of the call, and a contact who is not one of these people has it too: it is never listed by itself, that would silence somebody nobody was asked about
create function app.refusal_numbers(p_tenant uuid, p_call uuid) returns table (phone text, listed boolean, shared boolean)
language plpgsql stable security definer rows 2 set search_path = '' as
$$
#variable_conflict use_column
begin
  return query
  select min(x.phone), bool_or(x.listed), not bool_or(x.kept) and exists (
      select 1 from public.contacts o where o.tenant_id = p_tenant and o.erased_at is null and o.phone is not null and app.phone_norm(o.phone) = app.phone_norm(min(x.phone))
         and not exists (select 1 from app.refusal_people(p_tenant, p_call) q where q.id = o.id))
    from (
    select n.phone, n.listed, true as kept from app.refusal_kept(p_tenant, p_call) n
    union all
    select k.phone, k.listed, false from app.refusal_people(p_tenant, p_call) k where k.phone is not null) x
   where app.phone_norm(x.phone) is not null group by app.phone_norm(x.phone);
end $$;

create function app.refusal_to_check(p_tenant uuid, p_phone text) returns boolean
language sql stable security definer set search_path = '' as
$$
  select app.phone_norm(p_phone) is not null and exists (
    select 1 from public.call_back_numbers n join public.phone_calls c on c.tenant_id = n.tenant_id and c.id = n.call_id and c.refusal_check = 'open' and not coalesce(c.simulated, false)
     where n.tenant_id = p_tenant and n.cleared_at is null and n.caller_phone is not null and n.caller_phone ~ '^\+' and n.created_at > now() - app.call_back_days(n.why) and app.phone_norm(n.caller_phone) = app.phone_norm(p_phone)
    union all
    select 1 from public.contacts k join public.phone_calls c on c.tenant_id = k.tenant_id and c.refusal_check = 'open' and not coalesce(c.simulated, false) and k.id = any (array_append(c.refusal_contacts, c.contact_id))
     where k.tenant_id = p_tenant and k.erased_at is null and k.phone is not null and app.phone_norm(k.phone) = app.phone_norm(p_phone))
$$;
comment on function app.refusal_to_check(uuid, text) is 'An open call of this number in which the person perhaps asked not to be called: no automatic call until the Owner or an Admin has answered it.';

-- may automatic calls go to them now? listed: on the do-not-call list | held: an open question (this one or another) | free | no_consent: nothing holds them, but there is no permission to call | no_number: we have no number of theirs any more.
-- p_keys (the scrambles of the numbers, as for the answer): a number can be on the list by itself, with no contact and no mark on a call
create function app.refusal_calls_live(p_tenant uuid, p_call uuid, p_keys jsonb) returns text
language sql stable security definer set search_path = '' as
$$
  with n as (
    select x.phone, x.listed or exists (select 1 from jsonb_array_elements(coalesce(p_keys, '[]'::jsonb)) j where app.phone_norm(j ->> 'number') = app.phone_norm(x.phone) and app.lead_keys_blocked(p_tenant, j -> 'keys', coalesce(j -> 'also', '{}'::jsonb))) as listed
      from app.refusal_numbers(p_tenant, p_call) x)
  select case when count(*) = 0 then 'no_number' when bool_and(n.listed) then 'listed' when bool_or(not n.listed and app.refusal_to_check(p_tenant, n.phone)) then 'held'
              when not exists (select 1 from app.refusal_people(p_tenant, p_call)) or exists (select 1 from app.refusal_people(p_tenant, p_call) k where k.may and not k.listed) then 'free' else 'no_consent' end from n
$$;

-- the same after the answer too, when the number may be gone: then what the answer said, and for `held` what became of the other call
create function app.refusal_calls_now(p_tenant uuid, p_call uuid, p_keys jsonb) returns text
language plpgsql stable security definer set search_path = '' as
$$
declare
  c     public.phone_calls;
  v_now text;
begin
  select * into c from public.phone_calls x where x.tenant_id = p_tenant and x.id = p_call;
  if c.refusal_check = 'open' then
    return app.refusal_calls_live(p_tenant, p_call, p_keys);
  elsif c.refusal_check = 'asked' or c.refusal_calls = 'listed' then
    return c.refusal_calls;
  end if;
  if c.refusal_calls = 'held' then
    v_now := app.refusal_calls_now(p_tenant, c.refusal_held_by, null);   -- (that question was open when this one was answered, so this never goes round in a circle)
    if v_now in ('held', 'listed') then
      return v_now;
    end if;
  end if;
  return coalesce(nullif(app.refusal_calls_live(p_tenant, p_call, p_keys), 'no_number'), v_now, c.refusal_calls);
end $$;

-- writes that down: the number itself is deleted after 14 days, and a contact's number can be changed. p_at_call: the call has just been made, so who has the number is who had it then
create function app.refusal_people_note(p_tenant uuid, p_call uuid, p_at_call boolean default false) returns void
language sql volatile security definer set search_path = '' as
$$
  update public.phone_calls c set refusal_about = x.about, refusal_contacts = x.held, refusal_own = x.own
    from (select y.about, (select array_agg(distinct i.id order by i.id) from unnest(y.about || o.refusal_contacts || o.contact_id) i(id) where i.id is not null) as held,
                 coalesce(o.refusal_own, case when p_at_call then coalesce(y.about, case when exists (select 1 from app.refusal_kept(p_tenant, p_call)) then '{}'::uuid[] end) end) as own
            from public.phone_calls o cross join lateral (select app.refusal_about_now(p_tenant, p_call) as about) y
           where o.tenant_id = p_tenant and o.id = p_call) x
   where c.tenant_id = p_tenant and c.id = p_call and c.refusal_check = 'open'
     and (x.about is distinct from c.refusal_about or x.held is distinct from c.refusal_contacts or x.own is distinct from c.refusal_own)
$$;

create function app.refusal_people_after_number() returns trigger
language plpgsql security definer set search_path = '' as
$$
begin
  if exists (select 1 from public.phone_calls c where c.tenant_id = new.tenant_id and c.id = new.call_id and c.refusal_check = 'open') then
    perform app.refusal_people_note(new.tenant_id, new.call_id, true);
  end if;
  return null;
end $$;
create trigger call_back_numbers_refusal_people after insert or update of caller_phone, call_id on public.call_back_numbers for each row when (new.caller_phone is not null) execute function app.refusal_people_after_number();

-- somebody saves this number (or gives a contact this number) while we still have it
-- (the contact is locked first and then the call, as in call_refusal_answer. Other work may hold the call and want the contact: a short wait only, well under the time after which the database would stop one of the two)
create function app.refusal_people_after_contact() returns trigger
language plpgsql security definer set search_path = '' set lock_timeout = '500ms' as
$$
declare
  r record;
begin
  if app.erasure_running(new.tenant_id) then
    return null;
  end if;
  for r in select c.id from public.call_back_numbers n join public.phone_calls c on c.tenant_id = n.tenant_id and c.id = n.call_id and c.refusal_check = 'open'
            where n.tenant_id = new.tenant_id and n.caller_phone is not null and app.phone_norm(n.caller_phone) = app.phone_norm(new.phone) order by c.id loop   -- (by the index: a list of contacts can be long)
    perform app.refusal_people_note(new.tenant_id, r.id);
  end loop;
  return null;
exception when others then
  raise warning 'refusal: contact not noted (%)', sqlstate;   -- saving a contact never fails because of this; the number still finds them, and the hourly clean-up writes them down, always before the number goes
  return null;
end $$;
create trigger contacts_refusal_people after insert or update of phone on public.contacts for each row when (new.phone is not null and new.erased_at is null) execute function app.refusal_people_after_contact();

-- the open questions Today shows: every one about a saved person or a number we have, and for 14 days also one without (nobody is held back, the words are still to be read). Not when everybody is on the do-not-call list already
create function app.today_refusals_to_check(p_tenant uuid) returns table (id uuid, customer text, at timestamptz)
language sql stable security definer set search_path = '' as
$$
  select c.id, p.names, coalesce(c.ended_at, c.created_at)   -- (everybody an answer is about, by name)
    from public.phone_calls c
    cross join lateral (select count(*) as people, string_agg(k.full_name, ', ' order by k.full_name, k.id) as names from app.refusal_people(c.tenant_id, c.id) k) p
    cross join lateral (select count(*) as numbers, coalesce(bool_and(x.listed), false) as listed from app.refusal_numbers(c.tenant_id, c.id) x) n
   where app.has_tenant_role(p_tenant, array['owner', 'admin']::public.app_role[])
     and c.tenant_id = p_tenant and c.refusal_check = 'open' and not coalesce(c.simulated, false)
     and (not n.listed or exists (select 1 from public.contacts h where h.tenant_id = c.tenant_id and h.id = any (c.refusal_contacts) and h.erased_at is null and h.phone is not null and h.suppressed_at is null))   -- (somebody is still held back by it)
     and (n.numbers > 0 or p.people > 0
          or (c.created_at >= now() - interval '14 days'
              and not exists (select 1 from public.contacts g where g.tenant_id = c.tenant_id and g.erased_at is not null and g.id = any (array_append(c.refusal_contacts, c.contact_id)))))   -- (the person was erased: nothing is left to ask)
$$;
revoke all on function app.refusal_kept(uuid, uuid), app.refusal_people(uuid, uuid), app.refusal_numbers(uuid, uuid), app.refusal_to_check(uuid, text), app.refusal_calls_live(uuid, uuid, jsonb), app.refusal_calls_now(uuid, uuid, jsonb), app.refusal_about_now(uuid, uuid), app.refusal_people_note(uuid, uuid, boolean),
  app.refusal_people_after_number(), app.refusal_people_after_contact(), app.today_refusals_to_check(uuid) from public, anon, authenticated, service_role;
grant execute on function app.today_refusals_to_check(uuid) to authenticated;   -- (public.today_summary runs as the person who asks)

create function app.refusal_keys_ok(p_keys jsonb) returns void
language plpgsql stable set search_path = '' as
$$
declare
  j jsonb;
begin
  if p_keys is null then
    return;
  elsif jsonb_typeof(p_keys) <> 'array' then
    perform app.phone_error('invalid');
  end if;
  for j in select x from jsonb_array_elements(p_keys) x loop
    if jsonb_typeof(j) <> 'object' or (j ->> 'number') is null or (j -> 'keys' ->> 'phone') is null or (j -> 'keys') ? 'email' or not app.suppression_keys_ok(j -> 'keys', coalesce(j -> 'also', '{}'::jsonb)) then
      perform app.phone_error('invalid');
    end if;
  end loop;
end $$;
revoke all on function app.refusal_keys_ok(jsonb) from public, anon, authenticated, service_role;

-- what the call's page shows about it (Owner, Admin, Sales); null: there is no such question. `people`: the names of the saved people an answer is about. `numbers` (Owner, Admin): for the API, which makes their scrambles for the
-- do-not-call list and sends none of them on; asked again with these (p_keys, as for the answer), `calls_now` also knows a number that is on the list by itself
create function public.call_refusal_state(p_tenant_id uuid, p_call_id uuid, p_keys jsonb default null) returns jsonb
language plpgsql stable security definer set search_path = '' as
$$
declare
  c public.phone_calls;
  v_numbers jsonb;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.phone_error('deny');
  end if;
  select * into c from public.phone_calls x where x.tenant_id = p_tenant_id and x.id = p_call_id;
  if not found then
    perform app.phone_error('reference');
  end if;
  if c.refusal_check is null then
    return null;
  end if;
  if p_keys is not null and not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.phone_error('deny');
  end if;
  perform app.refusal_keys_ok(p_keys);
  select coalesce(jsonb_agg(n.phone order by n.phone), '[]'::jsonb) into v_numbers from app.refusal_numbers(c.tenant_id, c.id) n;
  return jsonb_build_object('state', c.refusal_check, 'line', c.refusal_line, 'answered_at', c.refusal_answered_at, 'calls_now', app.refusal_calls_now(c.tenant_id, c.id, p_keys),
                            'people', (select coalesce(jsonb_agg(k.full_name order by k.full_name, k.id), '[]'::jsonb) from app.refusal_people(c.tenant_id, c.id) k),
                            'holds_calls', c.refusal_check = 'open' and not coalesce(c.simulated, false) and v_numbers <> '[]'::jsonb)
         || case when app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then jsonb_build_object('numbers', v_numbers) else '{}'::jsonb end;
end $$;

-- the answer. 'asked': the person's own word, so the same entry as on the call itself (it cannot be taken off again), for the people whose names were shown (app.refusal_people) and their number; 'fine': this question holds no calls any more.
-- The same answer again replays; 'fine' may still become 'asked', never the other way. p_keys: [{"number", "keys": {"version", "phone"}, "also": {"phone": [...]}}], the keyed scrambles of the numbers of call_refusal_state
create function public.call_refusal_answer(p_tenant_id uuid, p_call_id uuid, p_answer text, p_keys jsonb default null) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_uid    uuid := auth.uid();
  c        public.phone_calls;
  n        record;
  k        record;
  j        jsonb;
  v_last   suppression.key_events;
  v_listed boolean := false;
  v_people uuid[];
  v_other  uuid;
  v_now    text;
begin
  if v_uid is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.phone_error('deny');
  end if;
  if p_answer is null or p_answer not in ('asked', 'fine') then
    perform app.phone_error('invalid');
  end if;
  perform app.refusal_keys_ok(p_keys);
  -- the people first, then the call: the order in which saving a contact takes them. Somebody saved in between: let go of both and look again
  for i in 1..5 loop
    begin
      select coalesce(array_agg(x.id), '{}') into v_people from app.refusal_people(p_tenant_id, p_call_id) x;
      perform 1 from public.contacts x where x.tenant_id = p_tenant_id and x.id = any (v_people) order by x.id for no key update;
      select * into c from public.phone_calls x where x.tenant_id = p_tenant_id and x.id = p_call_id for update;
      if i = 5 or not exists (select 1 from app.refusal_people(p_tenant_id, p_call_id) x where x.id <> all (v_people)) then
        exit;
      end if;
      raise exception using errcode = 'RFAGN';
    exception when sqlstate 'RFAGN' then
      null;
    end;
  end loop;
  select * into c from public.phone_calls x where x.tenant_id = p_tenant_id and x.id = p_call_id;
  if not found then
    perform app.phone_error('reference');
  end if;
  if c.refusal_check is null then
    perform app.phone_error('state');   -- there is no such question on this call
  end if;
  if c.refusal_check = p_answer then
    return jsonb_build_object('call_id', c.id, 'answer', c.refusal_check, 'answered_at', c.refusal_answered_at, 'on_do_not_call', null, 'calls_now', app.refusal_calls_now(p_tenant_id, c.id, p_keys), 'replayed', true);
  end if;
  if c.refusal_check = 'asked' then
    perform app.jobs_error('stopped');   -- their own word stands
  end if;
  if p_answer = 'asked' then
    for n in select x.phone, x.shared, exists (select 1 from app.refusal_people(p_tenant_id, p_call_id) q where q.phone is not null and app.phone_norm(q.phone) = app.phone_norm(x.phone)) as saved from app.refusal_numbers(p_tenant_id, p_call_id) x order by 1 loop
      if n.shared then
        continue;   -- (the person is listed below; the number is somebody else's too)
      end if;
      select x -> 'keys' into j from jsonb_array_elements(coalesce(p_keys, '[]'::jsonb)) x where app.phone_norm(x ->> 'number') = app.phone_norm(n.phone) limit 1;
      if j is not null then
        perform pg_advisory_xact_lock(hashtextextended('suppression_key:' || p_tenant_id::text || ':phone:' || (j ->> 'phone'), 0));
        select * into v_last from suppression.key_events e where e.tenant_id = p_tenant_id and e.kind = 'phone' and e.key_hmac = j ->> 'phone' order by e.seq desc limit 1;
        if not (found and v_last.event = 'suppressed' and v_last.reason = 'opted_out') then
          insert into suppression.key_events (tenant_id, kind, key_hmac, key_version, event, reason, source_contact_id, created_by, last4)
          values (p_tenant_id, 'phone', j ->> 'phone', (j ->> 'version')::smallint, 'suppressed', 'opted_out', null, v_uid, case when not n.saved then right(app.phone_norm(n.phone), 4) end);
        end if;
      elsif not n.saved then
        perform app.phone_error('invalid');   -- there is a number and it could not be listed: said, never swallowed
      end if;
      v_listed := true;
      update public.call_back_numbers x set on_do_not_call = true where x.tenant_id = p_tenant_id and x.cleared_at is null and not x.on_do_not_call and x.caller_phone ~ '^\+' and app.phone_norm(x.caller_phone) = app.phone_norm(n.phone);
    end loop;
    for k in select x.id from app.refusal_people(p_tenant_id, p_call_id) x order by x.id loop   -- also one whose number was taken out
      perform app.wa_suppress_contact(p_tenant_id, k.id, 'opted_out'::public.suppression_reason, 'call:' || replace(p_call_id::text, '-', ''), v_uid);
      v_listed := true;
    end loop;
    v_now := case when v_listed then 'listed' else 'no_number' end;
  end if;
  update public.phone_calls set refusal_check = p_answer, refusal_answered_by = v_uid, refusal_answered_at = now() where id = c.id;
  if p_answer = 'fine' then   -- (looked at now that this question holds nobody any more)
    v_now := app.refusal_calls_live(p_tenant_id, c.id, p_keys);   -- listed: another call, or a person of the business, had put the number there: this answer does not take it off
    if v_now = 'held' then
      select o.id into v_other from public.phone_calls o join app.refusal_numbers(p_tenant_id, c.id) y on true
       where o.tenant_id = p_tenant_id and o.refusal_check = 'open' and not coalesce(o.simulated, false)
         and (exists (select 1 from app.refusal_kept(p_tenant_id, o.id) q where app.phone_norm(q.phone) = app.phone_norm(y.phone))
              or exists (select 1 from public.contacts q where q.tenant_id = p_tenant_id and q.erased_at is null and q.id = any (array_append(o.refusal_contacts, o.contact_id)) and app.phone_norm(q.phone) = app.phone_norm(y.phone)))
       order by o.created_at desc, o.id limit 1;
    end if;
  end if;
  update public.phone_calls set refusal_calls = v_now, refusal_held_by = v_other where id = c.id returning * into c;
  -- the number was kept for this question: gone with the answer, unless somebody still has to call back
  update public.call_back_numbers x set caller_phone = null, cleared_at = now()
   where x.tenant_id = p_tenant_id and x.call_id in (c.id, case when p_answer = 'asked' then c.returns_call_id end) and x.cleared_at is null
     and (p_answer = 'asked' or c.handled_at is not null
          or not (x.why is not null or coalesce(c.end_reason, '') = 'handover' or c.callback_at is not null or coalesce(c.captured ->> 'follow_up', c.follow_up, '') <> ''
                  or coalesce(c.captured ?| array['handover', 'visit_at', 'visit_day', 'visit_time'], false)));
  perform app.write_audit_event(p_tenant_id, 'calls.refusal_answered', 'phone_call', c.id, null, jsonb_build_object('answer', p_answer, 'on_do_not_call', v_now = 'listed'));
  return jsonb_build_object('call_id', c.id, 'answer', c.refusal_check, 'answered_at', c.refusal_answered_at, 'on_do_not_call', v_now = 'listed', 'calls_now', v_now, 'replayed', false);
end $$;
revoke all on function public.call_refusal_state(uuid, uuid, jsonb), public.call_refusal_answer(uuid, uuid, text, jsonb) from public, anon;
grant execute on function public.call_refusal_state(uuid, uuid, jsonb), public.call_refusal_answer(uuid, uuid, text, jsonb) to authenticated;

do $patch$
declare
  r     record;
  v_def text;
begin
  for r in select * from (values
    ('public.call_facts(uuid,uuid,text)',
     $a$'can_contact', coalesce(v_contact.id is not null and $a$,
     $b$'can_contact', coalesce(v_contact.id is not null and not app.refusal_to_check(p_tenant_id, p_number) and $b$),
    ('app.return_call_why(uuid,uuid,text,jsonb,jsonb)',
     $a$if n.on_do_not_call or app.lead_keys_blocked(p_tenant, p_keys, p_also)$a$,
     $b$if n.on_do_not_call or app.refusal_to_check(p_tenant, p_phone) or app.lead_keys_blocked(p_tenant, p_keys, p_also)$b$),
    ('public.phone_call_handled(uuid,uuid)',
     $a$where tenant_id = p_tenant_id and call_id = c.id and cleared_at is null;$a$,
     $b$where tenant_id = p_tenant_id and call_id = c.id and cleared_at is null and c.refusal_check is distinct from 'open';$b$),
    ('public.phone_call_finish(uuid,uuid,text,text,text,text,timestamptz,jsonb,text,jsonb,bigint)',
     $a$captured = p_captured, $a$,
     $b$captured = case when p_captured ? 'refusal_to_check' then nullif(p_captured - 'refusal_to_check', '{}'::jsonb) else p_captured end,
           refusal_check = case when p_captured ? 'refusal_to_check' then 'open' end,
           refusal_line = case when p_captured ->> 'refusal_to_check' ~ '^[0-9]{1,4}$' then (p_captured ->> 'refusal_to_check')::smallint end, $b$),
    ('public.phone_call_finish(uuid,uuid,text,text,text,text,timestamptz,jsonb,text,jsonb,bigint)',
     $a$  return app.phone_call_json(c, false);$a$,
     $b$  if c.refusal_check = 'open' and c.returns_call_id is not null then
    insert into public.call_back_numbers (call_id, tenant_id, caller_phone, on_do_not_call, created_at)
    select c.id, n.tenant_id, n.caller_phone, n.on_do_not_call, n.created_at + app.call_back_days(n.why) - app.call_back_days(null)   -- (it ends when theirs would have ended)
      from public.call_back_numbers n where n.tenant_id = c.tenant_id and n.call_id = c.returns_call_id and n.caller_phone ~ '^\+' and n.cleared_at is null
    on conflict (call_id) do nothing;
  end if;
  if c.refusal_check = 'open' then
    perform app.refusal_people_note(c.tenant_id, c.id, true);
  end if;
  return app.phone_call_json(c, false);$b$),
    ('public.phone_visit_ask_close(uuid,uuid,text,uuid)',
     $a$and call_id = o.id and cleared_at is null;$a$,
     $b$and call_id = o.id and cleared_at is null and o.refusal_check is distinct from 'open';$b$),
    ('public.scheduler_purge_caller_numbers()',
     $a$  delete from public.call_back_numbers n where n.created_at < now() - app.call_back_days(n.why);$a$,
     $b$  perform app.refusal_people_note(c.tenant_id, c.id) from public.phone_calls c join public.call_back_numbers n on n.tenant_id = c.tenant_id and n.call_id = c.id
    where c.refusal_check = 'open' and n.cleared_at is null;   -- (every hour and for every number, not only the ones that go now: a contact whose note was skipped is written down long before)
  delete from public.call_back_numbers n where n.created_at < now() - app.call_back_days(n.why);$b$),
    ('app.phone_calls_guard()',
     $a$'heartbeat_at'];$a$,
     $b$'heartbeat_at', 'refusal_check', 'refusal_contacts', 'refusal_about', 'refusal_own', 'refusal_calls', 'refusal_held_by', 'refusal_answered_by', 'refusal_answered_at'];$b$),
    ('app.phone_calls_guard()',
     $a$or (old.handled_at is not null and $a$,
     $b$or (old.refusal_check is distinct from new.refusal_check and (coalesce(old.refusal_check, 'asked') = 'asked' or coalesce(new.refusal_check, 'open') = 'open'))
            or (old.handled_at is not null and $b$),
    ('public.today_summary(uuid)',
     $a$select * from items order by at desc, id limit 20$a$,
     $b$(select * from items where kind <> 'refusal_to_check' order by at desc, id limit 20) union all (select * from items where kind = 'refusal_to_check' order by at desc, id limit 20)$b$),
    ('public.today_summary(uuid)',
     E'    select ''visit_requested'', pc.id,',
     E'    select ''refusal_to_check'', rc.id, coalesce(rc.customer, ''A caller''), null::text, ''followup_desk'', ''call'', null::bigint, rc.at, ''phone_call'', rc.id\n'
       || E'      from app.today_refusals_to_check(p_tenant_id) rc\n     where v_decider\n    union all\n    select ''visit_requested'', pc.id,')) as t(f, v_old, v_new)
  loop
    v_def := pg_get_functiondef(r.f::regprocedure);
    if (length(v_def) - length(replace(v_def, r.v_old, ''))) <> length(r.v_old) then
      raise exception '% does not read as this migration expects', r.f;
    end if;
    execute replace(v_def, r.v_old, r.v_new);
  end loop;
end
$patch$;
