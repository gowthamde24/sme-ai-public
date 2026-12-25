-- A WhatsApp confirmation after a booking (25 Dec 2026; docs/contracts/appointments.md "The confirmation on WhatsApp"). For every business type: visit, appointment, table, site visit.
-- After a visit was BOOKED (by the assistant in a chat, after a call, or by a person of the business) the customer gets one message with the business, day, time, address and map link.
-- Everything about a person is decided here, in one place (app.visit_confirmation_check); the worker, the screens and the phone read the same answer.
--   * scheduler_settings.visit_confirmation_enabled: the business's own choice, default yes; a person who books can untick it for this one visit (store_visits.confirmation_wanted);
--   * inside the customer's open 24-hour window the words go at once, also at night (they wrote to us today); outside it only an APPROVED template with this visit's own time goes, and never at night;
--   * never to: a landline or a hidden number, a number on the do-not-contact list, a contact who said stop, "Not a customer", a contact nobody confirmed yet, a contact without WhatsApp permission. A spoken yes on
--     the call that led to the booking is recorded as permission for WhatsApp ("call:<id>"), never for marketing; an earlier stop is never lifted by it;
--   * a wish without a booking has no row in store_visits, so it can never get this message; a visit with an advance asked for stays a person's message (an amount is never sent by itself);
--   * one message per booked time; a visit that is moved or cancelled takes back a message that has not gone yet, and a moved one gets a new message.
-- Needs migration 20261231998826 (its function gets the shared rules below; what it does stays the same). ADDITIVE otherwise: no other function is touched. Nothing below runs unless the API and the worker have VISIT_CONFIRM_WHATSAPP=true. WAY BACK: set it off; the migration can stay (the old code works on it unchanged).

-- ------------------------------------------------------------------------------------------------------------------------------ 1. one set of rules for number, window and spoken permission; the photos on a call (20261231998826) use them too
create function app.wa_mobile(p_phone text) returns boolean
language sql
immutable
set search_path = ''
as $$ select coalesce(regexp_replace(p_phone, '[^0-9+]', '', 'g') ~ '^(\+91[6-9][0-9]{9}|\+00[0-9]{6,13})$', false) $$;   -- hidden, landline or foreign: WhatsApp is not assumed there (+00: our test numbers)
comment on function app.wa_mobile(text) is 'Is this a number WhatsApp may be assumed on: an Indian mobile (or a +00 test number).';

create function app.wa_window_open(p_tenant uuid, p_lead uuid, p_now timestamptz) returns boolean
language sql
stable
set search_path = ''
as $$ select coalesce(app.wa_last_inbound(p_tenant, p_lead, p_now) > p_now - interval '24 hours', false) $$;

create function app.wa_wrote(p_tenant uuid, p_contact uuid) returns boolean
language sql
stable
set search_path = ''
as $$
  select exists (select 1 from public.enquiries e where e.tenant_id = p_tenant and e.contact_id = p_contact and e.channel = 'whatsapp')
      or exists (select 1 from public.lead_touches t where t.tenant_id = p_tenant and t.contact_id = p_contact and t.direction = 'in' and t.channel = 'whatsapp')
$$;

create function app.wa_spoken_consent(p_tenant uuid, p_contact uuid, p_call uuid, p_uid uuid) returns void
language plpgsql
set search_path = ''
as $$
begin
  update public.contacts set whatsapp_consent = 'granted' where id = p_contact and tenant_id = p_tenant and whatsapp_consent not in ('granted', 'withdrawn');   -- a stop is never lifted
  if found then
    insert into public.consent_events (tenant_id, contact_id, event_type, channel, basis, evidence_type, evidence_ref, recorded_by)
    values (p_tenant, p_contact, 'granted', 'whatsapp', 'explicit_consent', 'verbal', 'call:' || p_call::text, p_uid);
  end if;
end;
$$;
revoke all on function app.wa_mobile(text) from public, anon, authenticated;
revoke all on function app.wa_window_open(uuid, uuid, timestamptz) from public, anon, authenticated;
revoke all on function app.wa_wrote(uuid, uuid) from public, anon, authenticated;
revoke all on function app.wa_spoken_consent(uuid, uuid, uuid, uuid) from public, anon, authenticated;

do $patch$
declare
  v_def text := pg_get_functiondef('public.scheduler_call_samples_send(uuid, uuid, text, jsonb, jsonb, uuid[], text, text)'::regprocedure);
  v_pair text[];
begin
  foreach v_pair slice 1 in array array[
    array[$a$if p_phone is null or p_phone !~ '^(\+91[6-9][0-9]{9}|\+00[0-9]{6,13})$' then$a$, $b$if not app.wa_mobile(p_phone) then$b$],
    array[$a$    v_in := app.wa_last_inbound(p_tenant_id, v_lead, v_now);
    v_open := v_in is not null and v_in > v_now - interval '24 hours';$a$, $b$    v_open := app.wa_window_open(p_tenant_id, v_lead, v_now);$b$],
    array[$a$    if v_contact.whatsapp_consent <> 'granted' then
      update public.contacts set whatsapp_consent = 'granted' where id = v_contact.id;
      insert into public.consent_events (tenant_id, contact_id, event_type, channel, basis, evidence_type, evidence_ref, recorded_by)
      values (p_tenant_id, v_contact.id, 'granted', 'whatsapp', 'explicit_consent', 'verbal', 'call:' || p_call_id::text, v_uid);
    end if;$a$, $b$    perform app.wa_spoken_consent(p_tenant_id, v_contact.id, p_call_id, v_uid);$b$],
    array[$a$  v_in      timestamptz;
$a$, '']] loop
    if (char_length(v_def) - char_length(replace(v_def, v_pair[1], ''))) <> char_length(v_pair[1]) then
      raise exception 'the photos function is not the one this migration was written for: %', left(v_pair[1], 60);
    end if;
    v_def := replace(v_def, v_pair[1], v_pair[2]);
  end loop;
  execute v_def;
end;
$patch$;

-- ------------------------------------------------------------------------------------------------------------------------------ 2. what is kept
alter table public.scheduler_settings add column visit_confirmation_enabled boolean not null default true;
comment on column public.scheduler_settings.visit_confirmation_enabled is 'SAFE: send a WhatsApp confirmation after a booking (default yes); works only while the platform switch VISIT_CONFIRM_WHATSAPP is on.';

alter table public.store_visits
  add column time_set_at timestamptz,
  add column confirmation_wanted boolean,
  add column confirmation_result text check (confirmation_result in ('sent', 'held', 'off', 'unticked', 'not_connected', 'automatic_sending_off', 'no_mobile', 'stopped', 'not_customer', 'not_confirmed', 'no_permission',
                                                                     'other_number', 'advance', 'first_message_not_approved', 'too_late', 'daily_limit', 'failed'));
comment on column public.store_visits.time_set_at is 'SAFE: when the visit got its present time (booked or moved); null for visits from before 25 Dec 2026, which never get a late confirmation.';
comment on column public.store_visits.confirmation_wanted is 'SAFE: what the person who booked ticked for this visit: yes, no, or null (the business''s own setting).';
comment on column public.store_visits.confirmation_result is 'SAFE: what became of the WhatsApp confirmation for the present time. CLEAN-EXEMPT: closed CHECK list';

create function app.store_visits_confirmation_time() returns trigger
language plpgsql
set search_path = ''
as $$
begin
  if tg_op = 'INSERT' then
    new.time_set_at := app.outbox_now();
    new.confirmation_wanted := case current_setting('app.visit_confirmation_choice', true) when 'yes' then true when 'no' then false end;
  elsif new.starts_at is distinct from old.starts_at then
    new.time_set_at := app.outbox_now();
    if old.confirmation_result is not null then   -- (only visits this feature has handled: another time is another confirmation)
      new.confirmation_result := null;
      new.confirmed_for := null;
    end if;
  end if;
  return new;
end;
$$;
revoke all on function app.store_visits_confirmation_time() from public, anon, authenticated;
create trigger store_visits_confirmation_time before insert or update of starts_at on public.store_visits for each row execute function app.store_visits_confirmation_time();

-- moved or cancelled before the message went: it does not go any more
create function app.store_visits_confirmation_back() returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  update public.outbox_messages m set status = 'blocked', reason = 'owner_rejected', scheduled_for = null, decided_by = null, decided_at = null
   where m.id = (select o.id from public.outbox_messages o where o.id = old.confirmation_message_id and o.tenant_id = old.tenant_id and o.status in ('queued', 'needs_approval') and o.claimed_at is null for update skip locked);
  return null;
end;
$$;
revoke all on function app.store_visits_confirmation_back() from public, anon, authenticated;
create trigger store_visits_confirmation_back after update on public.store_visits for each row
  when (old.confirmation_result in ('sent', 'held') and old.confirmation_message_id is not null and (new.starts_at is distinct from old.starts_at or (new.status = 'cancelled' and old.status <> 'cancelled')))
  execute function app.store_visits_confirmation_back();

-- ------------------------------------------------------------------------------------------------------------------------------ 3. may this customer get one, and how
-- p_contact null: a caller nobody knows yet. p_spoken: what the call that led to the booking noted about WhatsApp (asked | agreed | other_number). p_asking: "may we ask on the call?" (the permission is what is asked for)
create function app.visit_confirmation_check(p_tenant uuid, p_contact uuid, p_lead uuid, p_phone text, p_wanted boolean, p_spoken text, p_asking boolean, p_language text, p_now timestamptz) returns jsonb
language plpgsql
stable
set search_path = ''
as $$
declare
  c       public.contacts;
  t       integrations.wa_templates;
  v_wrote boolean := false;
  v_open  boolean := false;
  v_key   text;
  v_why   text;
begin
  if p_contact is not null then
    select * into c from public.contacts k where k.id = p_contact and k.tenant_id = p_tenant;
    v_wrote := app.wa_wrote(p_tenant, p_contact);
    v_open := p_lead is not null and app.wa_window_open(p_tenant, p_lead, p_now);
    select k.phone_hmac into v_key from suppression.contact_keys k where k.tenant_id = p_tenant and k.contact_id = p_contact;
  end if;
  v_why := case
    when p_wanted is false then 'unticked'
    when p_wanted is null and not coalesce((select s.visit_confirmation_enabled from public.scheduler_settings s where s.tenant_id = p_tenant), true) then 'off'
    when not exists (select 1 from integrations.whatsapp_accounts a where a.tenant_id = p_tenant and a.status = 'active') then 'not_connected'
    when not app.scheduler_tenant_on(p_tenant) then 'automatic_sending_off'
    when c.erased_at is not null or c.suppressed_at is not null or c.whatsapp_consent = 'withdrawn' or (v_key is not null and app.key_active(p_tenant, 'phone', v_key)) then 'stopped'
    when v_key is not null and exists (select 1 from workspace.ignored_numbers n where n.tenant_id = p_tenant and n.phone_hmac = v_key) then 'not_customer'
    when p_contact is not null and app.contact_is_unconfirmed(p_tenant, p_contact) then 'not_confirmed'
    when p_spoken = 'other_number' then 'other_number'
    when p_phone is null or (not v_wrote and not app.wa_mobile(p_phone)) then 'no_mobile'
    when not p_asking and not v_wrote and coalesce(c.whatsapp_consent::text, '') <> 'granted' and coalesce(p_spoken, '') not in ('asked', 'agreed') then 'no_permission'
  end;
  if v_why is null and not v_open then
    select w.* into t from integrations.wa_templates w
     where w.tenant_id = p_tenant and w.name in ('visit_booked', 'visit_confirmation') and w.purpose = 'visit' and w.status = 'approved' and w.category <> 'marketing' and w.language in (p_language, 'en')
     order by (w.language = p_language) desc, (w.name = 'visit_booked') desc limit 1;
    if t.id is null then
      v_why := 'first_message_not_approved';
    end if;
  end if;
  return jsonb_build_object('reason', v_why, 'open', v_open, 'template', t.id, 'known', v_wrote or coalesce(c.whatsapp_consent::text, '') = 'granted');
end;
$$;
revoke all on function app.visit_confirmation_check(uuid, uuid, uuid, text, boolean, text, boolean, text, timestamptz) from public, anon, authenticated;

create function app.visit_confirmation_language(p_tenant uuid, p_lead uuid, p_contact uuid, p_visit_language text) returns text
language sql
stable
set search_path = ''
as $$
  select case when x.l in ('en', 'te', 'hi', 'kn') then x.l else 'en' end
    from (select coalesce(p_visit_language, (select p.language from public.lead_profiles p where p.tenant_id = p_tenant and p.lead_id = p_lead), app.outreach_lang(p_tenant, p_contact, 'auto')) as l) x
$$;
revoke all on function app.visit_confirmation_language(uuid, uuid, uuid, text) from public, anon, authenticated;

-- the incoming or placed call a visit was booked from (the visit's id is made from the call's)
create function app.visit_confirmation_call(p_tenant uuid, p_visit uuid, p_lead uuid) returns public.phone_calls
language sql
stable
set search_path = ''
as $$
  select c.* from public.phone_calls c
   where c.tenant_id = p_tenant and c.lead_id = p_lead and extensions.uuid_generate_v5(extensions.uuid_ns_url(), 'sme-ai-appointment-call:' || p_tenant::text || ':' || c.id::text) = p_visit limit 1
$$;
revoke all on function app.visit_confirmation_call(uuid, uuid, uuid) from public, anon, authenticated;

-- "Sri Silks, Main Road, Dharmavaram": the business and where it is, on one line (a template value may hold no line break)
create function app.visit_confirmation_place(p_tenant uuid) returns text
language sql
stable
set search_path = ''
as $$
  select case when char_length(x.whole) <= 200 then x.whole else left(x.short, 200) end
    from (select btrim(regexp_replace(concat_ws(', ', t.name, nullif(btrim(p.address_line), ''), nullif(btrim(p.area), ''), nullif(btrim(p.town), '')), '\s+', ' ', 'g')) as whole,
                 btrim(regexp_replace(concat_ws(', ', t.name, nullif(btrim(p.town), '')), '\s+', ' ', 'g')) as short
            from public.tenants t left join workspace.profiles p on p.tenant_id = t.id where t.id = p_tenant) x
$$;
revoke all on function app.visit_confirmation_place(uuid) from public, anon, authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ 4. the worker: which bookings are due, and one at a time
create function public.scheduler_visit_confirmations_due(p_tenant_id uuid, p_limit integer default 50) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_now   timestamptz := app.outbox_now();
  v_quiet boolean;
begin
  if not app.is_scheduler() or p_tenant_id is null then
    perform app.scheduler_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 200 then
    perform app.scheduler_error('invalid');
  end if;
  if not app.scheduler_tenant_on(p_tenant_id) then
    return '[]'::jsonb;
  end if;
  v_quiet := app.outbox_in_quiet_hours(v_now, p_tenant_id);
  return coalesce((
    select jsonb_agg(jsonb_build_object('visit_id', v.id, 'starts_at', v.starts_at, 'time_set_at', v.time_set_at, 'language', app.visit_confirmation_language(p_tenant_id, v.lead_id, v.contact_id, v.language),
                                        'moved', exists (select 1 from public.outbox_messages o where o.tenant_id = p_tenant_id and o.id = v.confirmation_message_id and o.status = 'sent'),
                                        'business', t.name, 'address', nullif(concat_ws(', ', nullif(btrim(p.address_line), ''), nullif(btrim(p.area), ''), nullif(btrim(p.town), ''), nullif(btrim(p.pincode), '')), ''), 'maps_url', p.maps_url)
                     order by v.starts_at, v.id)
      from (select * from public.store_visits x
             where x.tenant_id = p_tenant_id and x.status in ('booked', 'confirmed') and x.starts_at > v_now + interval '10 minutes' and x.confirmed_for is distinct from x.starts_at
               -- the assistant's bookings as before; a person's only when it was made or moved lately: switching this on never writes to everybody who booked last month
               and ((x.source = 'assistant' and x.status = 'booked') or x.time_set_at > v_now - interval '24 hours')
               -- a person has already sent the confirmation for this time themselves
               and not exists (select 1 from public.outbox_messages o where o.tenant_id = x.tenant_id and o.id = x.confirmation_message_id and o.status in ('queued', 'needs_approval', 'sent') and o.created_at >= x.time_set_at)
               and (not v_quiet or app.wa_window_open(x.tenant_id, x.lead_id, v_now))   -- at night only into a chat the customer has open; the others wait for the morning
             order by x.starts_at, x.id limit p_limit) v
      join public.tenants t on t.id = v.tenant_id
      left join workspace.profiles p on p.tenant_id = v.tenant_id
  ), '[]'::jsonb);
end;
$$;
revoke all on function public.scheduler_visit_confirmations_due(uuid, integer) from public, anon;
grant execute on function public.scheduler_visit_confirmations_due(uuid, integer) to authenticated;

create function public.scheduler_visit_confirmation_send(p_tenant_id uuid, p_visit_id uuid, p_starts_at timestamptz, p_message_id uuid, p_body text, p_language text, p_uncertain boolean default false) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid    uuid := auth.uid();
  v_now    timestamptz := app.outbox_now();
  m        public.store_visits;
  k        public.contacts;
  c        public.phone_calls;
  t        integrations.wa_templates;
  v_check  jsonb;
  v_why    text;
  v_vals   text[];
  v_r      jsonb;
  v_result text;
begin
  if not app.is_scheduler() or p_tenant_id is null or p_visit_id is null or p_message_id is null or p_starts_at is null then
    perform app.scheduler_error('deny');
  end if;
  if p_language is null or p_language not in ('en', 'te', 'hi', 'kn') or p_body is null or char_length(p_body) not between 2 and 1500 then
    perform app.scheduler_error('invalid');
  end if;
  perform pg_advisory_xact_lock(hashtextextended('visit-confirm:' || p_visit_id::text, 0));
  select * into m from public.store_visits x where x.id = p_visit_id and x.tenant_id = p_tenant_id for update;
  if not found then
    perform app.scheduler_error('reference');
  end if;
  if not app.scheduler_tenant_on(p_tenant_id) or m.status not in ('booked', 'confirmed') or m.starts_at <> p_starts_at or m.starts_at <= v_now or m.confirmed_for is not distinct from m.starts_at then
    return jsonb_build_object('status', 'skipped', 'reason', 'not_due');   -- moved, cancelled or done by another worker since it was listed
  end if;
  c := app.visit_confirmation_call(p_tenant_id, m.id, m.lead_id);
  select * into k from public.contacts x where x.id = m.contact_id and x.tenant_id = p_tenant_id;
  v_check := app.visit_confirmation_check(p_tenant_id, m.contact_id, m.lead_id, k.phone, m.confirmation_wanted, c.captured ->> 'whatsapp', false, p_language, v_now);
  v_why := coalesce(v_check ->> 'reason', case when m.advance_requested then 'advance' end);
  if v_why is null then
    if app.outbox_in_quiet_hours(v_now, p_tenant_id) and not (v_check ->> 'open')::boolean then
      return jsonb_build_object('status', 'skipped', 'reason', 'not_due');   -- the night began in between: it waits for the morning
    end if;
    begin   -- a refusal undoes the permission and the message row made below
      if not (v_check ->> 'known')::boolean then
        perform app.wa_spoken_consent(p_tenant_id, k.id, c.id, v_uid);
      end if;
      update public.store_visits set status = 'confirmed', confirmed_at = v_now, updated_by = v_uid where id = m.id and status = 'booked';
      perform set_config('app.location_reply_tenant', p_tenant_id::text, true);   -- the business's own address is no price and no promise
      if (v_check ->> 'open')::boolean then
        v_r := app.outbox_submit_core(v_uid, p_message_id, p_tenant_id, m.lead_id, 'whatsapp', p_body, p_language, 'reply_to_inbound', 'system', false, coalesce(p_uncertain, false));
      else
        select * into t from integrations.wa_templates w where w.id = (v_check ->> 'template')::uuid;
        v_vals := array[app.wa_first_name(k.id, t.language), app.visit_confirmation_place(p_tenant_id), to_char(m.starts_at at time zone 'Asia/Kolkata', 'Dy DD Mon, HH12:MI AM')];
        v_r := app.outbox_submit_core(v_uid, p_message_id, p_tenant_id, m.lead_id, 'whatsapp', replace(replace(replace(t.body, '{{1}}', v_vals[1]), '{{2}}', v_vals[2]), '{{3}}', v_vals[3]), t.language, 'visit', 'system', false, false);
        update public.outbox_messages o set wa_template_id = t.id, wa_template_lengths = array[char_length(v_vals[1]), char_length(v_vals[2]), char_length(v_vals[3])]
         where o.id = p_message_id and o.tenant_id = p_tenant_id and o.status in ('queued', 'needs_approval');
        if exists (select 1 from public.outbox_messages o where o.id = p_message_id and o.wa_template_id = t.id and app.wa_template_values(t.body, o.body, o.wa_template_lengths) is null) then
          raise exception 'failed' using errcode = 'SMVC1';   -- its words are not the template with its values: it could never go
        end if;
      end if;
      perform set_config('app.location_reply_tenant', '', true);
      if v_r ->> 'status' not in ('queued', 'needs_approval') then
        raise exception '%', case v_r ->> 'reason' when 'stopped' then 'stopped' when 'daily_limit' then 'daily_limit' when 'no_phone' then 'no_mobile' when 'no_opt_in' then 'no_permission' else 'failed' end using errcode = 'SMVC1';
      end if;
      if nullif(v_r ->> 'scheduled_for', '')::timestamptz >= m.starts_at then
        raise exception 'too_late' using errcode = 'SMVC1';
      end if;
      v_result := case when v_r ->> 'status' = 'queued' then 'sent' else 'held' end;
      update public.store_visits set confirmation_message_id = p_message_id, confirmed_for = m.starts_at, confirmation_result = v_result, updated_by = v_uid where id = m.id;
      return jsonb_build_object('status', 'queued', 'message_id', p_message_id, 'result', v_result, 'by', case when t.id is null then 'chat' else 'template' end);
    exception
      when sqlstate 'SMVC1' then
        v_why := sqlerrm;
      when others then
        raise warning 'visit confirmation: not sent (%)', sqlstate;   -- the class only, never a number or a name
        v_why := 'failed';
    end;
    perform set_config('app.location_reply_tenant', '', true);
  end if;
  -- no message: the assistant's booking counts as confirmed as before (the reminders need it); a person's stays as that person left it. The reason is kept and nobody tries again for this time
  if m.source = 'assistant' and m.status = 'booked' then
    update public.store_visits set status = 'confirmed', confirmed_at = v_now, updated_by = v_uid where id = m.id;
  end if;
  update public.store_visits set confirmed_for = m.starts_at, confirmation_result = v_why, updated_by = v_uid where id = m.id;
  return jsonb_build_object('status', 'not_sent', 'reason', v_why);
end;
$$;
revoke all on function public.scheduler_visit_confirmation_send(uuid, uuid, timestamptz, uuid, text, text, boolean) from public, anon;
grant execute on function public.scheduler_visit_confirmation_send(uuid, uuid, timestamptz, uuid, text, text, boolean) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ 5. the phone: may the assistant ask "shall we send the details on WhatsApp?"
create function public.scheduler_visit_confirmation_ask(p_tenant_id uuid, p_phone text, p_keys jsonb, p_also jsonb default null) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_also  jsonb := coalesce(p_also, '{}'::jsonb);
  k       public.contacts;
  v_lead  uuid;
  v_check jsonb;
begin
  if not app.is_scheduler() or p_tenant_id is null then
    perform app.scheduler_error('deny');
  end if;
  if p_keys is null or jsonb_typeof(p_keys) <> 'object' or p_keys ? 'email' or (p_keys ->> 'phone') is null or jsonb_typeof(v_also) <> 'object' or v_also ? 'email' or not app.suppression_keys_ok(p_keys, v_also) then
    perform app.scheduler_error('invalid');
  end if;
  if not app.wa_mobile(p_phone) then
    return jsonb_build_object('ask', false, 'reason', 'no_mobile');
  end if;
  if not app.real_data_gate_open(p_tenant_id) and p_phone !~ '^\+00' then
    return jsonb_build_object('ask', false, 'reason', 'not_ready');
  end if;
  if app.lead_keys_blocked(p_tenant_id, p_keys, v_also) then
    return jsonb_build_object('ask', false, 'reason', 'stopped');
  end if;
  if exists (select 1 from workspace.ignored_numbers n where n.tenant_id = p_tenant_id and (n.phone_hmac = p_keys ->> 'phone' or n.phone_hmac in (select jsonb_array_elements_text(coalesce(v_also -> 'phone', '[]'::jsonb))))) then
    return jsonb_build_object('ask', false, 'reason', 'not_customer');
  end if;
  select * into k from public.contacts x
   where x.tenant_id = p_tenant_id and x.erased_at is null and x.archived_at is null and x.phone is not null and app.phone_norm(x.phone) = app.phone_norm(p_phone) order by x.created_at, x.id limit 1;
  if k.id is not null then
    select l.id into v_lead from public.leads l where l.tenant_id = p_tenant_id and l.contact_id = k.id and l.archived_at is null order by l.created_at desc, l.id limit 1;
  end if;
  v_check := app.visit_confirmation_check(p_tenant_id, k.id, v_lead, p_phone, null, null, true, coalesce((select s.main_language from public.assistant_settings s where s.tenant_id = p_tenant_id), 'en'), app.outbox_now());
  if v_check ->> 'reason' is null and (v_check ->> 'known')::boolean then
    return jsonb_build_object('ask', false, 'reason', 'known');   -- they wrote to the business on WhatsApp or agreed before: nothing to ask, the message simply comes
  end if;
  return jsonb_build_object('ask', v_check ->> 'reason' is null, 'reason', v_check ->> 'reason');
end;
$$;
revoke all on function public.scheduler_visit_confirmation_ask(uuid, text, jsonb, jsonb) from public, anon;
grant execute on function public.scheduler_visit_confirmation_ask(uuid, text, jsonb, jsonb) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ 6. the business's screens
create function app.visit_confirmation_setting(p_tenant uuid) returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  select jsonb_build_object(
    'visit_confirmation_enabled', coalesce((select s.visit_confirmation_enabled from public.scheduler_settings s where s.tenant_id = p_tenant), true),
    'visit_confirmation_blocked_by', case
      when not exists (select 1 from integrations.whatsapp_accounts a where a.tenant_id = p_tenant and a.status = 'active') then 'whatsapp_not_connected'
      when not app.scheduler_tenant_on(p_tenant) then 'automatic_sending_off'
      when not exists (select 1 from integrations.wa_templates w where w.tenant_id = p_tenant and w.name in ('visit_booked', 'visit_confirmation') and w.purpose = 'visit' and w.status = 'approved' and w.category <> 'marketing') then 'first_message_not_approved'
    end)
$$;
revoke all on function app.visit_confirmation_setting(uuid) from public, anon, authenticated;

create function public.visit_confirmation_setting_get(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.scheduler_error('deny');
  end if;
  return app.visit_confirmation_setting(p_tenant_id);
end;
$$;
revoke all on function public.visit_confirmation_setting_get(uuid) from public, anon;
grant execute on function public.visit_confirmation_setting_get(uuid) to authenticated;

create function public.visit_confirmation_setting_set(p_tenant_id uuid, p_enabled boolean) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform app.scheduler_error('deny');
  end if;
  perform app.require_aal2();
  if p_enabled is null then
    perform app.scheduler_error('invalid');
  end if;
  insert into public.scheduler_settings (tenant_id, visit_confirmation_enabled, updated_by, updated_at) values (p_tenant_id, p_enabled, auth.uid(), app.outbox_now())
  on conflict (tenant_id) do update set visit_confirmation_enabled = excluded.visit_confirmation_enabled, updated_by = excluded.updated_by, updated_at = excluded.updated_at;
  return app.visit_confirmation_setting(p_tenant_id);
end;
$$;
revoke all on function public.visit_confirmation_setting_set(uuid, boolean) from public, anon;
grant execute on function public.visit_confirmation_setting_set(uuid, boolean) to authenticated;

-- before saving: will this customer get a message? Exactly one of lead, call (an incoming call's caller) or visit (what became of it)
create function public.visit_confirmation_preview(p_tenant_id uuid, p_lead_id uuid default null, p_call_id uuid default null, p_visit_id uuid default null) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_now   timestamptz := app.outbox_now();
  k       public.contacts;
  c       public.phone_calls;
  m       public.store_visits;
  v_lead  uuid := p_lead_id;
  v_phone text;
  v_check jsonb;
  v_why   text;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.visit_error('deny');
  end if;
  if num_nonnulls(p_lead_id, p_call_id, p_visit_id) <> 1 then
    perform app.visit_error('invalid');
  end if;
  if p_visit_id is not null then
    select * into m from public.store_visits x where x.id = p_visit_id and x.tenant_id = p_tenant_id;
    if not found then
      perform app.visit_error('reference');
    end if;
    v_lead := m.lead_id;
    c := app.visit_confirmation_call(p_tenant_id, m.id, m.lead_id);
  elsif p_call_id is not null then
    select * into c from public.phone_calls x where x.id = p_call_id and x.tenant_id = p_tenant_id;
    if not found then
      perform app.visit_error('reference');
    end if;
    select n.caller_phone into v_phone from public.call_back_numbers n where n.tenant_id = p_tenant_id and n.call_id = p_call_id and n.cleared_at is null and not n.on_do_not_call;
    if v_phone is not null then
      select * into k from public.contacts x
       where x.tenant_id = p_tenant_id and x.erased_at is null and x.archived_at is null and x.phone is not null and app.phone_norm(x.phone) = app.phone_norm(v_phone) order by x.created_at, x.id limit 1;
      select l.id into v_lead from public.leads l where l.tenant_id = p_tenant_id and l.contact_id = k.id and l.archived_at is null order by l.created_at desc, l.id limit 1;
    end if;
  end if;
  if p_call_id is null then
    select x.* into k from public.leads l join public.contacts x on x.tenant_id = l.tenant_id and x.id = l.contact_id where l.id = v_lead and l.tenant_id = p_tenant_id;
    if not found and not exists (select 1 from public.leads l where l.id = v_lead and l.tenant_id = p_tenant_id) then
      perform app.visit_error('reference');
    end if;
    v_phone := k.phone;
  end if;
  v_check := app.visit_confirmation_check(p_tenant_id, k.id, v_lead, v_phone, case when p_visit_id is null then true else m.confirmation_wanted end, c.captured ->> 'whatsapp', false,
                                          app.visit_confirmation_language(p_tenant_id, v_lead, k.id, m.language), v_now);
  v_why := coalesce(m.confirmation_result, v_check ->> 'reason');
  return jsonb_build_object('will_send', v_why is null or v_why = 'sent', 'reason', nullif(v_why, 'sent'),
                            'ticked', coalesce(m.confirmation_wanted, (select s.visit_confirmation_enabled from public.scheduler_settings s where s.tenant_id = p_tenant_id), true),
                            'when', case when m.confirmation_result = 'sent' then 'done' when v_why is not null then null when app.outbox_in_quiet_hours(v_now, p_tenant_id) and not (v_check ->> 'open')::boolean then 'morning' else 'now' end);
end;
$$;
revoke all on function public.visit_confirmation_preview(uuid, uuid, uuid, uuid) from public, anon;
grant execute on function public.visit_confirmation_preview(uuid, uuid, uuid, uuid) to authenticated;

-- booking with a tick (or without): the choice is on the row from its first moment, so the worker can never be faster than the person's "no"
create function public.visit_book_choice(p_visit_id uuid, p_tenant_id uuid, p_lead_id uuid, p_date date, p_slot_start text, p_party_size integer, p_purpose text, p_note text, p_advance_paise bigint, p_source text, p_staff_id uuid, p_send boolean) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_r jsonb;
begin
  perform set_config('app.visit_confirmation_choice', case when p_send then 'yes' when not p_send then 'no' else '' end, true);
  v_r := public.visit_book(p_visit_id, p_tenant_id, p_lead_id, p_date, p_slot_start, p_party_size, p_purpose, p_note, p_advance_paise, p_source, p_staff_id);
  perform set_config('app.visit_confirmation_choice', '', true);
  return v_r;
end;
$$;
revoke all on function public.visit_book_choice(uuid, uuid, uuid, date, text, integer, text, text, bigint, text, uuid, boolean) from public, anon;
grant execute on function public.visit_book_choice(uuid, uuid, uuid, date, text, integer, text, text, bigint, text, uuid, boolean) to authenticated;

create function public.call_visit_book_choice(p_tenant_id uuid, p_call_id uuid, p_date date, p_slot_start time without time zone, p_name text, p_keys jsonb, p_also jsonb, p_send boolean) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_r jsonb;
begin
  perform set_config('app.visit_confirmation_choice', case when p_send then 'yes' when not p_send then 'no' else '' end, true);
  v_r := public.call_visit_book(p_tenant_id, p_call_id, p_date, p_slot_start, p_name, p_keys, p_also);
  perform set_config('app.visit_confirmation_choice', '', true);
  return v_r;
end;
$$;
revoke all on function public.call_visit_book_choice(uuid, uuid, date, time without time zone, text, jsonb, jsonb, boolean) from public, anon;
grant execute on function public.call_visit_book_choice(uuid, uuid, date, time without time zone, text, jsonb, jsonb, boolean) to authenticated;
