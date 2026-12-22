-- "Book this visit" from an incoming call (22 Dec 2026; planner + owner design "book visit from call").
-- After an INCOMING call where the caller asked for a visit, the owner sees "Visit asked for: <time>" and ONE press books it: the contact and the lead are found or made and the visit is saved.
-- Nothing is saved automatically and NOTHING is sent to the caller (a visit starts 'booked'; reminders only go for 'confirmed' visits, scheduler_reminder_due).
--
-- What changes:
--   * public.call_visit_book(tenant, call, date, slot_start, name, keys): ONE transaction, Owner / Admin / Sales. The call must be this workspace's, incoming, finished and not a test call; the caller's
--     number is read HERE, from public.call_back_numbers (never from the client); a do-not-call number (the row's own mark, the keys the API sends, a contact who asked to stop, a call that ended with
--     "do not call") is refused. The contact is found by the normalised number (the same rule as app.lead_intake_core: erased and archived contacts are skipped) or made (name: the one typed, else the name
--     the caller gave, else "Caller ending NNN"; a found contact's saved name is never changed). The lead is app.contact_lead (source 'phone_call') with a note on its profile. NO lead_arrivals row (an
--     incoming call is not an enquiry that proves a request to be called) and NO consent is recorded (an incoming call is not permission to market). The call gets contact_id / lead_id only where they
--     are empty. The visit is public.visit_book (every check of it: past, closed, slot, full, stopped, state), with ONE stable id per call: the SAME id the assistant's own booking of a call uses
--     (uuid5 of 'sme-ai-appointment-call:<tenant>:<call>', app/telephony/inbound_store.py), so a call has at most one visit. The same press again replays; another time once booked is 'already_booked';
--     a cancelled visit is 'visit_cancelled' (booked again in Visits).
--     The call is marked handled (which empties the number, migration 20261231995200) ONLY when the visit was the only thing owed: a caller who also asked for a person, a call back or an answer keeps
--     the call and its number open (a hand-over by end reason or captured `handover`, a follow-up, a call-back time or the category call_back_later).
--     The workspace's intake lock (lead_intake:<tenant>) is taken before the contact is looked up. `p_also`: the previous key version's scramble (matching only), as the other doors pass it.
--   * public.call_visit_state_for(tenant, calls): for the Calls screens, per call: its visit (if any) and whether a number is kept (never the number itself).
--   * app.phone_calls_guard: a finished call may get contact_id and lead_id, from empty to a value, ONLY inside call_visit_book (a transaction-local mark it sets for its own update and clears at once).
--     Every other change to a finished call is still refused (SM961).
--   * app.notify_event_data: an outcome whose source is a phone call says whether that call has a visit that is not cancelled (`visit_linked`), so an alert says "Visit booked" only then (else
--     "Visit asked for"). An outcome of automatic outreach (its source is the outreach attempt, not the call) carries no `visit_linked`: its alert keeps today's words.
-- Contract change (docs/contracts/caller-number.md; migration 20261231995200 said "not matched to a contact, no lead made"): a person's press makes a contact and a lead; still never automatic.
-- New refusals: SM516 test_call, SM517 no_number, SM518 do_not_call, SM519 already_booked, SM520 visit_cancelled (the call's one visit was cancelled: book again in Visits).
-- Way back: drop function public.call_visit_book(uuid, uuid, date, time, text, jsonb, jsonb) and public.call_visit_state_for(uuid, uuid[]); patch app.phone_calls_guard and app.notify_event_data back by
-- replacing the inserted text (v_new below) with the anchor (v_old below), the same exactly-once way.

-- ------------------------------------------------------------------------------------------------------------------------------ 1. the guard
do $patch$
declare
  v_def text := pg_get_functiondef('app.phone_calls_guard()'::regprocedure);
  v_old constant text := $q$and coalesce(current_setting('app.call_text_purge', true), '') <> 'on'$q$;
  v_new constant text := $q$and coalesce(current_setting('app.call_text_purge', true), '') <> 'on'
       and not (coalesce(current_setting('app.call_visit_book', true), '') = old.id::text
                and (to_jsonb(old) - 'contact_id' - 'lead_id' - 'updated_at') = (to_jsonb(new) - 'contact_id' - 'lead_id' - 'updated_at')
                and (new.contact_id is not distinct from old.contact_id or (old.contact_id is null and new.contact_id is not null))
                and (new.lead_id is not distinct from old.lead_id or (old.lead_id is null and new.lead_id is not null)))$q$;
begin
  if position('app.call_visit_book' in v_def) > 0 then
    raise exception 'call visit book: app.phone_calls_guard already has the mark';
  end if;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'call visit book: app.phone_calls_guard is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

-- ------------------------------------------------------------------------------------------------------------------------------ 2. what an alert says about a visit
do $patch$
declare
  v_def text := pg_get_functiondef('app.notify_event_data(text, text, uuid, uuid, text[])'::regprocedure);
  v_old constant text := $q$v := v || jsonb_build_object('outcome', o.outcome, 'category', o.category);$q$;
  v_new constant text := $q$v := v || jsonb_build_object('outcome', o.outcome, 'category', o.category);
      -- 22 Dec 2026: only an outcome whose source IS a phone call of this workspace says whether that call has a (not cancelled) visit; an automatic outreach outcome's source is its attempt, so it says nothing
      if o.kind = 'call' and exists (select 1 from public.phone_calls pc where pc.tenant_id = p_tenant and pc.id = o.source_id) then
        v := v || jsonb_build_object('visit_linked', exists (select 1 from public.store_visits sv where sv.tenant_id = p_tenant and sv.status <> 'cancelled'
                                                               and sv.id = extensions.uuid_generate_v5(extensions.uuid_ns_url(), 'sme-ai-appointment-call:' || p_tenant::text || ':' || o.source_id::text)));
      end if;$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'call visit book: app.notify_event_data is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

-- ------------------------------------------------------------------------------------------------------------------------------ 3. the refusals of this door
create function app.call_visit_error(p_kind text) returns void
language plpgsql
set search_path = ''
as $$
begin
  case p_kind
    when 'test_call'      then raise exception 'a test call has no real caller' using errcode = 'SM516';
    when 'no_number'      then raise exception 'no number is kept for this call' using errcode = 'SM517';
    when 'do_not_call'    then raise exception 'the caller asked not to be contacted' using errcode = 'SM518';
    when 'already_booked' then raise exception 'this call already has a visit at another time' using errcode = 'SM519';
    when 'visit_cancelled' then raise exception 'the visit of this call was cancelled' using errcode = 'SM520';
    else raise exception 'not allowed' using errcode = '42501';
  end case;
end;
$$;
revoke all on function app.call_visit_error(text) from public, anon, authenticated, service_role;

-- ------------------------------------------------------------------------------------------------------------------------------ 4. the press
create function public.call_visit_book(p_tenant_id uuid, p_call_id uuid, p_date date, p_slot_start time, p_name text default null, p_keys jsonb default null, p_also jsonb default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid      uuid := auth.uid();
  c          public.phone_calls;
  n          public.call_back_numbers;
  v_start    text;
  v_name     text;
  v_given    text;
  v_visit_id uuid;
  v_old      public.store_visits;
  v_contact  public.contacts;
  v_found    boolean := false;
  v_lead     uuid;
  v_note     text;
  v_r        jsonb;
  v_more     boolean;
  v_handled  boolean := false;
  v_also     jsonb := coalesce(p_also, '{}'::jsonb);
begin
  if v_uid is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.visit_error('deny');
  end if;
  v_name := nullif(btrim(regexp_replace(coalesce(p_name, ''), '\s+', ' ', 'g')), '');
  if p_call_id is null or p_date is null or p_slot_start is null
     or (v_name is not null and (char_length(v_name) > 120 or not app.text_is_clean(v_name)))
     or (p_also is not null and (p_keys is null or jsonb_typeof(p_also) <> 'object' or p_also ? 'email'))
     or (p_keys is not null and (jsonb_typeof(p_keys) <> 'object' or p_keys ? 'email' or (p_keys ->> 'phone') is null or not app.suppression_keys_ok(p_keys, v_also))) then
    perform app.visit_error('invalid');
  end if;
  v_start := to_char(p_slot_start, 'HH24:MI');
  perform pg_advisory_xact_lock(hashtextextended('call_visit_book:' || p_call_id::text, 0));   -- one press at a time per call

  select * into c from public.phone_calls x where x.id = p_call_id and x.tenant_id = p_tenant_id;
  if not found or c.direction <> 'inbound' then
    perform app.visit_error('reference');   -- (only an incoming call's caller asks for a visit this way; a call we placed already has its lead)
  end if;
  if c.sandbox or c.simulated then
    perform app.call_visit_error('test_call');
  end if;
  if c.state not in ('completed', 'no_answer', 'busy', 'voicemail', 'failed', 'refused', 'cancelled') then
    perform app.phone_error('state');   -- booked once the call is over
  end if;

  -- the call's one visit: the same press again replays; another time is refused
  v_visit_id := extensions.uuid_generate_v5(extensions.uuid_ns_url(), 'sme-ai-appointment-call:' || p_tenant_id::text || ':' || p_call_id::text);
  select * into v_old from public.store_visits x where x.id = v_visit_id;
  if found then
    if v_old.tenant_id <> p_tenant_id then
      perform app.visit_error('conflict');
    end if;
    if v_old.status = 'cancelled' then
      perform app.call_visit_error('visit_cancelled');   -- one visit per call: a cancelled one is booked again in Visits
    end if;
    if v_old.visit_date = p_date and to_char(v_old.starts_at at time zone 'Asia/Kolkata', 'HH24:MI') = v_start then
      return jsonb_build_object('visit', jsonb_build_object('id', v_old.id, 'status', v_old.status, 'staff_id', v_old.staff_id),
                                'lead_id', v_old.lead_id, 'contact_id', v_old.contact_id, 'replayed', true, 'handled', c.handled_at is not null);
    end if;
    perform app.call_visit_error('already_booked');
  end if;

  if c.category = 'do_not_call' then
    perform app.call_visit_error('do_not_call');
  end if;
  -- the number: read here, never from the client; the same rows the screens see (not emptied, under 14 days)
  select * into n from public.call_back_numbers x
   where x.tenant_id = p_tenant_id and x.call_id = p_call_id and x.cleared_at is null and x.caller_phone is not null and x.caller_phone ~ '^\+[0-9]{8,15}$' and x.created_at > now() - interval '14 days';
  if not found then
    perform app.call_visit_error('no_number');
  end if;
  if n.on_do_not_call or (p_keys is not null and app.lead_keys_blocked(p_tenant_id, p_keys, v_also)) then
    perform app.call_visit_error('do_not_call');
  end if;

  -- who is this caller already? the same number (as app.lead_intake_core finds a person; erased and archived contacts are skipped). The workspace's intake lock first (the one lead_intake_apply
  -- and the other contact-making doors take), so two presses for one new number never make two contacts
  perform pg_advisory_xact_lock(hashtextextended('lead_intake:' || p_tenant_id::text, 0));
  select * into v_contact from public.contacts k
   where k.tenant_id = p_tenant_id and k.erased_at is null and k.archived_at is null and k.phone is not null and app.phone_norm(k.phone) = app.phone_norm(n.caller_phone)
   order by k.created_at, k.id limit 1;
  v_found := found;
  if v_found and v_contact.suppressed_at is not null then
    perform app.call_visit_error('do_not_call');   -- the person asked us to stop: not even a visit is made from their call
  end if;
  if not v_found then
    v_given := nullif(btrim(regexp_replace(coalesce(c.captured_corrected ->> 'name', c.captured ->> 'name', ''), '\s+', ' ', 'g')), '');
    if v_given is not null and (char_length(v_given) > 120 or not app.text_is_clean(v_given)) then
      v_given := null;
    end if;
    insert into public.contacts (tenant_id, full_name, phone, created_by)
    values (p_tenant_id, coalesce(v_name, v_given, 'Caller ending ' || right(n.caller_phone, 3)), n.caller_phone, v_uid)
    returning * into v_contact;
  end if;
  if p_keys is not null then
    perform app.contact_keys_record(v_contact.id, p_keys, v_also, v_uid, false);   -- so a later stop by this number finds the person
  end if;
  v_lead := app.contact_lead(p_tenant_id, v_contact.id, 'phone_call');
  if v_lead is null then
    perform app.visit_error('invalid');
  end if;
  v_note := 'Booked from an incoming call on ' || to_char(coalesce(c.ended_at, c.created_at) at time zone 'Asia/Kolkata', 'DD Mon YYYY');
  insert into public.lead_profiles as p (tenant_id, lead_id, notes) values (p_tenant_id, v_lead, v_note)
  on conflict (tenant_id, lead_id) do update
     set notes = case when p.notes is null then excluded.notes when char_length(p.notes) + 1 + char_length(excluded.notes) <= 2000 then p.notes || E'\n' || excluded.notes else p.notes end;

  -- the call gets its contact and lead where it has none (the guard lets exactly this through, only under this mark)
  perform set_config('app.call_visit_book', p_call_id::text, true);
  update public.phone_calls set contact_id = coalesce(contact_id, v_contact.id), lead_id = coalesce(lead_id, v_lead)
   where id = c.id and tenant_id = p_tenant_id and (contact_id is null or lead_id is null);
  perform set_config('app.call_visit_book', '', true);

  -- the visit: every check of visit_book; its refusals go through unchanged
  v_r := public.visit_book(v_visit_id, p_tenant_id, v_lead, p_date, v_start, 1, null, null, null, 'staff', null);

  -- done with the call only when the visit was all it owed (a person, a call back or an answer asked for keeps it open, with its number)
  v_more := coalesce(c.end_reason, '') = 'handover' or coalesce(c.captured ? 'handover', false)
            or coalesce(c.captured ->> 'follow_up', c.follow_up, '') in ('asked_to_be_called', 'question') or c.callback_at is not null or coalesce(c.category, '') = 'call_back_later';
  if not v_more then
    perform public.phone_call_handled(p_tenant_id, p_call_id);
    v_handled := true;
  end if;
  v_handled := v_handled or c.handled_at is not null;
  perform app.write_audit_event(p_tenant_id, 'calls.visit_booked', 'phone_call', p_call_id, null,
                                jsonb_build_object('visit_id', v_visit_id, 'lead_id', v_lead, 'contact_id', v_contact.id, 'contact_found', v_found, 'handled', v_handled));
  return jsonb_build_object('visit', jsonb_build_object('id', v_r ->> 'id', 'status', v_r -> 'status', 'staff_id', v_r -> 'staff_id'),
                            'lead_id', v_lead, 'contact_id', v_contact.id, 'replayed', coalesce((v_r ->> 'replayed')::boolean, false), 'handled', v_handled);
end;
$$;
revoke all on function public.call_visit_book(uuid, uuid, date, time, text, jsonb, jsonb) from public, anon;
grant execute on function public.call_visit_book(uuid, uuid, date, time, text, jsonb, jsonb) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ 5. what the Calls screens need to offer the press
-- per call (Owner, Admin, Sales; at most 100): its visit if it has one, and whether a number is kept and marked do-not-call. Never the number.
create function public.call_visit_state_for(p_tenant_id uuid, p_call_ids uuid[]) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_call_ids is null or cardinality(p_call_ids) > 100 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  return coalesce((
    select jsonb_agg(jsonb_build_object('call_id', c.id, 'visit_id', v.id, 'visit_status', v.status, 'visit_starts_at', v.starts_at,
                                        'has_number', n.call_id is not null, 'on_do_not_call', coalesce(n.on_do_not_call, false)))
      from public.phone_calls c
      left join public.store_visits v
        on v.tenant_id = c.tenant_id and v.id = extensions.uuid_generate_v5(extensions.uuid_ns_url(), 'sme-ai-appointment-call:' || c.tenant_id::text || ':' || c.id::text)
      left join public.call_back_numbers n
        on n.tenant_id = c.tenant_id and n.call_id = c.id and n.cleared_at is null and n.caller_phone is not null and n.caller_phone ~ '^\+[0-9]{8,15}$' and n.created_at > now() - interval '14 days'
     where c.tenant_id = p_tenant_id and c.id = any (p_call_ids)), '[]'::jsonb);
end;
$$;
revoke all on function public.call_visit_state_for(uuid, uuid[]) from public, anon;
grant execute on function public.call_visit_state_for(uuid, uuid[]) to authenticated;
