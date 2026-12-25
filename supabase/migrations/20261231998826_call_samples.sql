-- Photos on WhatsApp while the caller is still on the phone (25 Dec 2026; docs/contracts/send-on-request.md "Asked for on a call"). For every business type.
-- A caller asks to see photos; the phone server picks the photos and calls ONE function here, which decides everything that is about a person: may this number get a message, who is it, is the chat window open, and what
-- goes first. It answers with one closed word and the call says only what is true.
--   * send_on_request_settings.call_samples: the Owner's choice, 'todo' (default: nothing is ever sent, calls stay exactly as they were) or 'whatsapp';
--   * inside the customer's open 24-hour window the photos go at once (also at night: they asked this minute). Outside it only an APPROVED template may go first ('call_samples' when the business has it, else
--     'continue_chat'); the photos wait and go when the customer answers, at most 7 days after the call and only while the items are still shown; otherwise the business gets a to-do;
--   * never sent to: a number on the do-not-contact list, a contact who said stop, a "Not a customer" number, a chat nobody confirmed yet, a chat a person has taken over, a landline or a hidden number, a rehearsal;
--   * the caller's request is recorded as consent to WhatsApp (spoken, "call:<id>"), never as consent to marketing. A stop given earlier is never lifted by it;
--   * a contact and a lead are made for an unknown caller ONLY here, with the note "Asked for samples on a call on <day>".
-- Needs CALL_SAMPLES=true on the API as well. WAY BACK: set CALL_SAMPLES off (no call sends any more). Photos already waiting still go when that customer answers; to stop those too:
--   update workspace.call_samples set state = 'cancelled' where state = 'waiting';   The migration itself can stay: the old API works on it unchanged.
-- Taking 20261231998810 back (it drops catalogue_items.assistant_may_tell) needs CALL_SAMPLES off first: the two reading functions here use that column and would then answer with an error, which sends nothing.

-- ------------------------------------------------------------------------------------------------------------------------------ 1. the choice
alter table public.send_on_request_settings add column call_samples text not null default 'todo' check (call_samples in ('todo', 'whatsapp'));
comment on column public.send_on_request_settings.call_samples is 'SAFE: what happens when a caller asks for photos on a call: todo (default, nothing is sent) or whatsapp. CLEAN-EXEMPT: closed CHECK list';

-- why a business that chose "whatsapp" cannot send yet (null = it can)
create function app.call_samples_blocked_by(p_tenant uuid) returns text
language sql
stable
security definer
set search_path = ''
as $$
  select case
    when not exists (select 1 from integrations.whatsapp_accounts a where a.tenant_id = p_tenant and a.status = 'active') then 'whatsapp_not_connected'
    when not coalesce((select s.auto_send_enabled from public.outbox_settings s where s.tenant_id = p_tenant), false) then 'automatic_sending_off'
    when not exists (select 1 from integrations.wa_templates w where w.tenant_id = p_tenant and w.name in ('call_samples', 'continue_chat') and w.status = 'approved' and w.category <> 'marketing') then 'first_message_not_approved'
  end
$$;
revoke all on function app.call_samples_blocked_by(uuid) from public, anon, authenticated;

create or replace function app.send_on_request_json(p_tenant_id uuid) returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  select jsonb_build_object(
    'types', jsonb_build_object(
      'photos',          jsonb_build_object('on', coalesce(s.photos_on, false)),
      'catalogue',       jsonb_build_object('on', coalesce(s.catalogue_on, false)),
      'booking_details', jsonb_build_object('on', coalesce(s.booking_details_on, false)),
      'quote',           jsonb_build_object('on', coalesce(s.quote_on, false))),
    'daily_limit_per_customer', coalesce(s.daily_limit, 5),
    'on_call', jsonb_build_object('samples', coalesce(s.call_samples, 'todo'), 'blocked_by', app.call_samples_blocked_by(p_tenant_id)))
  from (select 1) d left join public.send_on_request_settings s on s.tenant_id = p_tenant_id;
$$;

create or replace function public.send_on_request_set(p_tenant_id uuid, p_patch jsonb) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_types jsonb;
  v_call  jsonb;
  k       text;
  v_kinds constant text[] := array['photos', 'catalogue', 'booking_details', 'quote'];
  v_limit smallint;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_patch is null or jsonb_typeof(p_patch) <> 'object' or exists (select 1 from jsonb_object_keys(p_patch) x where x <> all (array['types', 'daily_limit_per_customer', 'on_call'])) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_types := p_patch -> 'types';
  if v_types is not null then
    if jsonb_typeof(v_types) <> 'object' then
      raise exception 'invalid input' using errcode = '22023';
    end if;
    for k in select jsonb_object_keys(v_types) loop
      if k <> all (v_kinds) or jsonb_typeof(v_types -> k) <> 'object' or exists (select 1 from jsonb_object_keys(v_types -> k) y where y <> 'on') or jsonb_typeof(v_types -> k -> 'on') is distinct from 'boolean' then
        raise exception 'invalid input' using errcode = '22023';
      end if;
    end loop;
  end if;
  v_call := p_patch -> 'on_call';
  if v_call is not null then
    if jsonb_typeof(v_call) <> 'object' then
      raise exception 'invalid input' using errcode = '22023';
    end if;
    if exists (select 1 from jsonb_object_keys(v_call) y where y <> 'samples') or jsonb_typeof(v_call -> 'samples') is distinct from 'string' or v_call ->> 'samples' not in ('todo', 'whatsapp') then
      raise exception 'invalid input' using errcode = '22023';
    end if;
  end if;
  if p_patch ? 'daily_limit_per_customer' then
    if jsonb_typeof(p_patch -> 'daily_limit_per_customer') <> 'number' or (p_patch ->> 'daily_limit_per_customer') !~ '^[0-9]{1,2}$' or (p_patch ->> 'daily_limit_per_customer')::integer not between 1 and 20 then
      raise exception 'invalid input' using errcode = '22023';
    end if;
    v_limit := (p_patch ->> 'daily_limit_per_customer')::smallint;
  end if;
  insert into public.send_on_request_settings as s (tenant_id, photos_on, catalogue_on, booking_details_on, quote_on, daily_limit, call_samples)
  values (p_tenant_id,
          coalesce((v_types -> 'photos' ->> 'on')::boolean, false), coalesce((v_types -> 'catalogue' ->> 'on')::boolean, false),
          coalesce((v_types -> 'booking_details' ->> 'on')::boolean, false), coalesce((v_types -> 'quote' ->> 'on')::boolean, false), coalesce(v_limit, 5), coalesce(v_call ->> 'samples', 'todo'))
  on conflict (tenant_id) do update set
    photos_on          = coalesce((v_types -> 'photos' ->> 'on')::boolean, s.photos_on),
    catalogue_on       = coalesce((v_types -> 'catalogue' ->> 'on')::boolean, s.catalogue_on),
    booking_details_on = coalesce((v_types -> 'booking_details' ->> 'on')::boolean, s.booking_details_on),
    quote_on           = coalesce((v_types -> 'quote' ->> 'on')::boolean, s.quote_on),
    daily_limit        = coalesce(v_limit, s.daily_limit),
    call_samples       = coalesce(v_call ->> 'samples', s.call_samples),
    updated_at         = now();
  return app.send_on_request_json(p_tenant_id);
end;
$$;

-- ------------------------------------------------------------------------------------------------------------------------------ 2. what was asked for on a call
create table workspace.call_samples (
  id               uuid primary key default gen_random_uuid(),
  tenant_id        uuid not null references public.tenants (id) on delete restrict,
  call_id          uuid not null,
  lead_id          uuid not null,
  photo_ids        uuid[] not null check (cardinality(photo_ids) between 1 and 4),
  intro            text not null check (char_length(intro) between 2 and 200 and app.text_is_clean(intro)),
  language         text not null check (language in ('en', 'te', 'hi', 'kn', 'ta', 'ml', 'mr')),
  state            text not null check (state in ('sent', 'waiting', 'released', 'expired', 'unavailable', 'unwanted', 'cancelled')),
  message_id       uuid not null default gen_random_uuid(),   -- the outbox message that carries (or will carry) the photos
  hello_message_id uuid,                                      -- the approved template that went first, when one was needed
  created_by       uuid not null,
  asked_at         timestamptz not null default app.outbox_now(),
  updated_at       timestamptz not null default app.outbox_now(),
  foreign key (tenant_id, call_id) references public.phone_calls (tenant_id, id),
  foreign key (tenant_id, lead_id) references public.leads (tenant_id, id)
);
comment on table workspace.call_samples is '25 Dec 2026: photos a caller asked for on a call: which of the business''s own photos, and whether they went, wait for the customer''s WhatsApp reply, or ran out. No words of the caller and no number. Read and written only through functions.';
comment on column workspace.call_samples.intro is 'SAFE: our own fixed sentence above the item names, in the call''s language; never a caller''s words';
comment on column workspace.call_samples.language is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column workspace.call_samples.state is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
create index call_samples_call_idx on workspace.call_samples (tenant_id, call_id);
create index call_samples_waiting_idx on workspace.call_samples (tenant_id, lead_id) where state = 'waiting';
create trigger call_samples_forbid_tenant_id_change before update on workspace.call_samples for each row execute function app.forbid_tenant_id_change();
alter table workspace.call_samples enable row level security;
alter table workspace.call_samples force row level security;
revoke all on workspace.call_samples from public, anon, authenticated, service_role;

-- the photos that may still be shown: a photo that is there, of an item that is shown, that the assistant may tell and that is not sold out; in the order asked
create function app.call_samples_usable(p_tenant uuid, p_photos uuid[]) returns uuid[]
language sql
stable
security definer
set search_path = ''
as $$
  select coalesce(array_agg(x.photo_id order by x.n), '{}'::uuid[])
    from unnest(p_photos) with ordinality as x(photo_id, n)
    join public.catalogue_photos p on p.tenant_id = p_tenant and p.id = x.photo_id and p.removed_at is null
    join public.catalogue_items i on i.tenant_id = p.tenant_id and i.id = p.item_id and i.active and i.assistant_may_tell and i.stock_status <> 'out_of_stock'
$$;
revoke all on function app.call_samples_usable(uuid, uuid[]) from public, anon, authenticated;

-- the names of the items on these photos, each once, never a price
create function app.call_samples_names(p_tenant uuid, p_photos uuid[]) returns text[]
language sql
stable
security definer
set search_path = ''
as $$
  select coalesce(array_agg(left(s.name, 90) order by s.n), '{}'::text[])
    from (select i.name, min(x.n) as n from unnest(p_photos) with ordinality as x(photo_id, n)
            join public.catalogue_photos p on p.tenant_id = p_tenant and p.id = x.photo_id
            join public.catalogue_items i on i.tenant_id = p.tenant_id and i.id = p.item_id
           group by i.id, i.name) s
$$;
revoke all on function app.call_samples_names(uuid, uuid[]) from public, anon, authenticated;

create function app.call_samples_no(p_reason text) returns void
language plpgsql
set search_path = ''
as $$ begin raise exception '%', p_reason using errcode = 'SMCS1'; end $$;
revoke all on function app.call_samples_no(text) from public, anon, authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ 3. the phone server reads the choice and the photos
create function public.scheduler_call_samples_get(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_choice text;
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  v_choice := coalesce((select s.call_samples from public.send_on_request_settings s where s.tenant_id = p_tenant_id), 'todo');
  if v_choice <> 'whatsapp' then
    return jsonb_build_object('samples', v_choice, 'items', '[]'::jsonb);
  end if;
  return jsonb_build_object('samples', v_choice, 'items', coalesce((
    select jsonb_agg(jsonb_build_object('item_id', x.id, 'name', x.name, 'fabric', x.fabric, 'colours', to_jsonb(coalesce(x.colours, '{}'::text[])), 'photo_id', x.photo_id) order by x.updated_at desc, x.id)
      from (select i.id, i.name, i.fabric, i.colours, i.updated_at, p.id as photo_id
              from public.catalogue_items i
              join lateral (select q.id from public.catalogue_photos q where q.tenant_id = i.tenant_id and q.item_id = i.id and q.removed_at is null order by q.position limit 1) p on true
             where i.tenant_id = p_tenant_id and i.active and i.assistant_may_tell and i.stock_status <> 'out_of_stock'
             order by i.updated_at desc, i.id limit 300) x), '[]'::jsonb));
end;
$$;
revoke all on function public.scheduler_call_samples_get(uuid) from public, anon;
grant execute on function public.scheduler_call_samples_get(uuid) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ 4. send
-- The answer: {"outcome": ..., "reason": ...}
--   sending   the photos are in the outbox and go now           later      they are in the outbox and go in the morning
--   greeting  the first message (template) goes now             greeting_later  it goes in the morning          greeted  it went less than 24 hours ago: the photos wait for the answer
--   held      a person of the business must approve first       already    these photos were asked for on this call before
--   no        nothing was sent and nothing is kept; reason: todo | call_over | no_mobile | not_ready | not_connected | stopped | not_customer | not_confirmed | person_in_chat | nothing | enough | daily_limit |
--             first_message_not_approved | failed
create function public.scheduler_call_samples_send(p_tenant_id uuid, p_call_id uuid, p_phone text, p_keys jsonb, p_also jsonb, p_photo_ids uuid[], p_intro text, p_language text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid     uuid := auth.uid();
  v_now     timestamptz := app.outbox_now();
  v_also    jsonb := coalesce(p_also, '{}'::jsonb);
  c         public.phone_calls;
  v_contact public.contacts;
  v_lead    uuid;
  v_new     boolean := false;
  v_photos  uuid[];
  v_seen    uuid[];
  v_names   text[];
  v_in      timestamptz;
  v_open    boolean;
  t         integrations.wa_templates;
  v_third   text;
  v_msg     uuid := gen_random_uuid();
  v_hello   uuid;
  v_row     jsonb;
  v_out     text;
  v_reason  text;
  v_note    text;
  v_limit   integer;
begin
  if v_uid is null or p_tenant_id is null or not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_call_id is null or p_photo_ids is null or cardinality(p_photo_ids) not between 1 and 4 or exists (select 1 from unnest(p_photo_ids) x where x is null)
     or p_intro is null or char_length(p_intro) not between 2 and 200 or not app.text_is_clean(p_intro)
     or p_language is null or p_language not in ('en', 'te', 'hi', 'kn', 'ta', 'ml', 'mr')
     or p_keys is null or jsonb_typeof(p_keys) <> 'object' or p_keys ? 'email' or (p_keys ->> 'phone') is null or jsonb_typeof(v_also) <> 'object' or v_also ? 'email' or not app.suppression_keys_ok(p_keys, v_also) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  begin   -- a refusal undoes everything done below: no contact, no lead, no consent stays behind
    if coalesce((select s.call_samples from public.send_on_request_settings s where s.tenant_id = p_tenant_id), 'todo') <> 'whatsapp' then
      perform app.call_samples_no('todo');
    end if;
    select * into c from public.phone_calls x where x.tenant_id = p_tenant_id and x.id = p_call_id and x.direction = 'inbound';
    if not found or c.simulated or c.ended_at is not null then
      perform app.call_samples_no('call_over');
    end if;
    if p_phone is null or p_phone !~ '^(\+91[6-9][0-9]{9}|\+00[0-9]{6,13})$' then
      perform app.call_samples_no('no_mobile');   -- hidden, landline or foreign: WhatsApp is not assumed there
    end if;
    if not app.real_data_gate_open(p_tenant_id) and p_phone !~ '^\+00' then
      perform app.call_samples_no('not_ready');
    end if;
    if not exists (select 1 from integrations.whatsapp_accounts a where a.tenant_id = p_tenant_id and a.status = 'active') then
      perform app.call_samples_no('not_connected');
    end if;
    if app.lead_keys_blocked(p_tenant_id, p_keys, v_also) then
      perform app.call_samples_no('stopped');
    end if;
    if exists (select 1 from workspace.ignored_numbers n where n.tenant_id = p_tenant_id and (n.phone_hmac = p_keys ->> 'phone' or n.phone_hmac in (select jsonb_array_elements_text(coalesce(v_also -> 'phone', '[]'::jsonb))))) then
      perform app.call_samples_no('not_customer');
    end if;

    -- one at a time per workspace: the same lock every other door that makes a contact takes, so one new number never becomes two contacts
    perform pg_advisory_xact_lock(hashtextextended('lead_intake:' || p_tenant_id::text, 0));
    select coalesce(array_agg(x), '{}'::uuid[]) into v_seen from workspace.call_samples s, unnest(s.photo_ids) x where s.tenant_id = p_tenant_id and s.call_id = p_call_id;
    v_photos := app.call_samples_usable(p_tenant_id, p_photo_ids);
    if cardinality(v_photos) = 0 then
      perform app.call_samples_no('nothing');
    end if;
    v_photos := array(select x.p from unnest(v_photos) with ordinality as x(p, n) where x.p <> all (v_seen) group by x.p order by min(x.n));
    if cardinality(v_photos) = 0 then
      return jsonb_build_object('outcome', 'already', 'reason', null);
    end if;
    if (select count(*) from workspace.call_samples s where s.tenant_id = p_tenant_id and s.call_id = p_call_id) >= 3 then
      perform app.call_samples_no('enough');
    end if;

    select * into v_contact from public.contacts k
     where k.tenant_id = p_tenant_id and k.erased_at is null and k.archived_at is null and k.phone is not null and app.phone_norm(k.phone) = app.phone_norm(p_phone)
     order by k.created_at, k.id limit 1;
    if not found then
      insert into public.contacts (tenant_id, full_name, phone, created_by) values (p_tenant_id, 'Caller ending ' || right(p_phone, 3), p_phone, v_uid) returning * into v_contact;
      v_new := true;
    end if;
    if v_contact.suppressed_at is not null or v_contact.whatsapp_consent = 'withdrawn' then
      perform app.call_samples_no('stopped');
    end if;
    perform app.contact_keys_record(v_contact.id, p_keys, v_also, v_uid, false);
    v_lead := app.contact_lead(p_tenant_id, v_contact.id, 'phone_call');
    if v_lead is null then
      perform app.call_samples_no('failed');
    end if;
    if app.contact_unconfirmed(p_tenant_id, v_lead) then
      perform app.call_samples_no('not_confirmed');
    end if;
    if exists (select 1 from integrations.wa_conversation_state cs where cs.tenant_id = p_tenant_id and cs.lead_id = v_lead and not cs.assistant_enabled) or app.wa_person_on_phone(p_tenant_id, v_lead, v_now - interval '4 hours') then
      perform app.call_samples_no('person_in_chat');
    end if;
    v_limit := coalesce((select s.daily_limit from public.send_on_request_settings s where s.tenant_id = p_tenant_id), 5);
    if (select count(*) from public.send_on_request_log g where g.tenant_id = p_tenant_id and g.lead_id = v_lead and g.outcome in ('sent', 'queued', 'waiting_for_window')
          and g.created_at >= (date_trunc('day', now() at time zone 'Asia/Kolkata') at time zone 'Asia/Kolkata')) >= v_limit then
      perform app.call_samples_no('daily_limit');
    end if;

    -- they asked for it, in words, on this call: consent to be written to on WhatsApp (never to marketing)
    if v_contact.whatsapp_consent <> 'granted' then
      update public.contacts set whatsapp_consent = 'granted' where id = v_contact.id;
      insert into public.consent_events (tenant_id, contact_id, event_type, channel, basis, evidence_type, evidence_ref, recorded_by)
      values (p_tenant_id, v_contact.id, 'granted', 'whatsapp', 'explicit_consent', 'verbal', 'call:' || p_call_id::text, v_uid);
    end if;
    v_note := 'Asked for samples on a call on ' || to_char(v_now at time zone 'Asia/Kolkata', 'DD Mon YYYY');
    insert into public.lead_profiles as p (tenant_id, lead_id, notes) values (p_tenant_id, v_lead, v_note)
    on conflict (tenant_id, lead_id) do update
       set notes = case when p.notes is null then excluded.notes when position(excluded.notes in p.notes) > 0 then p.notes
                        when char_length(p.notes) + 1 + char_length(excluded.notes) <= 2000 then p.notes || E'\n' || excluded.notes else p.notes end;

    v_names := app.call_samples_names(p_tenant_id, v_photos);
    v_in := app.wa_last_inbound(p_tenant_id, v_lead, v_now);
    v_open := v_in is not null and v_in > v_now - interval '24 hours';
    if v_open then
      v_row := app.outbox_submit_core(v_uid, v_msg, p_tenant_id, v_lead, 'whatsapp', p_intro || E'\n' || array_to_string(v_names, ', '), p_language, 'reply_to_inbound', 'assistant', false, false, v_photos, false, null);
      v_out := case when v_row ->> 'status' = 'needs_approval' then 'held' when v_row ->> 'status' <> 'queued' then 'no'
                    when nullif(v_row ->> 'scheduled_for', '')::timestamptz > v_now + interval '5 minutes' then 'later' else 'sending' end;
    elsif exists (select 1 from workspace.call_samples s join public.outbox_messages o on o.tenant_id = s.tenant_id and o.id = s.hello_message_id
                   where s.tenant_id = p_tenant_id and s.lead_id = v_lead and o.status in ('queued', 'needs_approval', 'sent') and o.created_at > v_now - interval '24 hours') then
      v_out := 'greeted';   -- one first message a day is enough
    else
      select w.* into t from integrations.wa_templates w
       where w.tenant_id = p_tenant_id and w.name in ('call_samples', 'continue_chat') and w.status = 'approved' and w.language in (p_language, 'en') and (w.category <> 'marketing' or v_contact.marketing_consent = 'granted')
       order by (w.name = 'call_samples') desc, (w.language = p_language) desc limit 1;
      if t.id is null then
        perform app.call_samples_no('first_message_not_approved');
      end if;
      v_third := app.wa_third_for(t, p_tenant_id, v_lead, null);
      v_hello := gen_random_uuid();
      v_row := app.outbox_submit_core(v_uid, v_hello, p_tenant_id, v_lead, 'whatsapp', app.wa_template_render(t, p_tenant_id, v_contact.id, v_third), t.language, 'followup', 'system', false, false, '{}'::uuid[], false, null);
      update public.outbox_messages m set wa_template_id = t.id, wa_template_lengths = app.wa_template_value_lengths(t, p_tenant_id, v_contact.id, v_third)
       where m.id = v_hello and m.tenant_id = p_tenant_id and m.status in ('queued', 'needs_approval');
      if exists (select 1 from public.outbox_messages m where m.id = v_hello and m.wa_template_id = t.id and app.wa_template_values(t.body, m.body, m.wa_template_lengths) is null) then
        perform app.call_samples_no('failed');   -- its words are not the template with its values: it could never go
      end if;
      v_out := case when v_row ->> 'status' = 'needs_approval' then 'held' when v_row ->> 'status' <> 'queued' then 'no'
                    when nullif(v_row ->> 'scheduled_for', '')::timestamptz > v_now + interval '5 minutes' then 'greeting_later' else 'greeting' end;
    end if;
    if v_out = 'no' then
      perform app.call_samples_no(case v_row ->> 'reason' when 'stopped' then 'stopped' when 'daily_limit' then 'daily_limit' else 'failed' end);
    end if;
    insert into workspace.call_samples (tenant_id, call_id, lead_id, photo_ids, intro, language, state, message_id, hello_message_id, created_by)
    values (p_tenant_id, p_call_id, v_lead, v_photos, p_intro, p_language, case when v_open then 'sent' else 'waiting' end, v_msg, v_hello, v_uid);
    insert into public.send_on_request_log (tenant_id, lead_id, kind, what, outcome, reason)
    values (p_tenant_id, v_lead, 'photos', v_names, case when v_out = 'held' then 'asked_you' when v_open then 'queued' else 'waiting_for_window' end, case when v_open or v_out = 'held' then null else 'window_closed' end);
    perform app.write_audit_event(p_tenant_id, 'calls.samples_asked', 'phone_call', p_call_id, null, jsonb_build_object('outcome', v_out, 'photos', cardinality(v_photos), 'lead_id', v_lead, 'contact_made', v_new));
    return jsonb_build_object('outcome', v_out, 'reason', null);
  exception
    when sqlstate 'SMCS1' then
      v_reason := sqlerrm;
    when others then
      raise warning 'call samples: not sent (%)', sqlstate;   -- the class only, never a number or a name
      v_reason := 'failed';
  end;
  return jsonb_build_object('outcome', 'no', 'reason', v_reason);
end;
$$;
revoke all on function public.scheduler_call_samples_send(uuid, uuid, text, jsonb, jsonb, uuid[], text, text) from public, anon;
grant execute on function public.scheduler_call_samples_send(uuid, uuid, text, jsonb, jsonb, uuid[], text, text) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ 5. the customer answers: the waiting photos go
create function app.call_samples_release() returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  s        workspace.call_samples;
  v_now    timestamptz := app.outbox_now();
  v_said   text := lower(btrim(coalesce(new.body, '')));
  v_photos uuid[];
  v_names  text[];
  v_row    jsonb;
  v_state  text;
begin
  if new.channel <> 'whatsapp' or new.lead_id is null then
    return new;
  end if;
  for s in select * from workspace.call_samples x where x.tenant_id = new.tenant_id and x.lead_id = new.lead_id and x.state = 'waiting' order by x.asked_at for update skip locked loop
    v_state := null;
    begin
      -- they wrote first: a first message that has not gone need not go any more
      update public.outbox_messages m set status = 'blocked', reason = 'owner_rejected', scheduled_for = null, decided_by = null, decided_at = null
       where m.id = (select o.id from public.outbox_messages o where o.id = s.hello_message_id and o.tenant_id = s.tenant_id and o.status in ('queued', 'needs_approval') and o.claimed_at is null for update skip locked);
    exception when others then
      raise warning 'call samples: the waiting first message could not be stopped (%)', sqlstate;
    end;
    if v_said ~ '^(no|nope|stop|unsubscribe|cancel|don''?t|do not|not interested|nahi|nahin|mat|vaddu|voddu|beda|नहीं|नही|मत|వద్దు|ఒద్దు|ಬೇಡ)([[:space:][:punct:]]|$)' then
      v_state := 'unwanted';   -- they do not want them: nothing goes and nobody has to do anything
    else
      begin
        v_photos := app.call_samples_usable(s.tenant_id, s.photo_ids);
        v_names := app.call_samples_names(s.tenant_id, v_photos);
        if s.asked_at <= v_now - interval '7 days' then
          v_state := 'expired';
        elsif cardinality(v_photos) = 0 or coalesce((select x.call_samples from public.send_on_request_settings x where x.tenant_id = s.tenant_id), 'todo') <> 'whatsapp' then
          v_state := 'unavailable';
        else
          v_row := app.outbox_submit_core(s.created_by, s.message_id, s.tenant_id, s.lead_id, 'whatsapp', s.intro || E'\n' || array_to_string(v_names, ', '), s.language, 'reply_to_inbound', 'assistant', false, false, v_photos, false, null);
          v_state := case when v_row ->> 'status' in ('queued', 'needs_approval') then 'released' else 'unavailable' end;
        end if;
        if v_state = 'released' then
          insert into public.send_on_request_log (tenant_id, lead_id, kind, what, outcome) values (s.tenant_id, s.lead_id, 'photos', v_names, case when v_row ->> 'status' = 'queued' then 'queued' else 'asked_you' end);
          if v_said ~ '^(send photos|send|yes|ok|okay|hi|hello|haan|haa|ha|avunu|sare|howdu|sari|photos|ఫోటోలు పంపండి|అవును|సరే|फ़ोटो भेजें|फोटो भेजें|हाँ|हां|जी|ಫೋಟೋ ಕಳುಹಿಸಿ|ಹೌದು|ಸರಿ)[[:space:][:punct:]]*$' then
            -- only a go-ahead: the photos are the whole answer, the assistant does not answer "yes" a second time
            insert into workspace.auto_reply_done (enquiry_id, workspace_id, result, note, outbox_message_id)
            values (new.id, s.tenant_id, case when v_row ->> 'status' = 'queued' then 'answered' else 'held_for_owner' end, 'call_samples', s.message_id) on conflict do nothing;
          end if;
        end if;
      exception when others then
        raise warning 'call samples: waiting photos not sent (%)', sqlstate;   -- never the customer's message
        v_state := 'unavailable';
      end;
    end if;
    begin
      update workspace.call_samples set state = v_state, updated_at = v_now where id = s.id;
      if v_state in ('expired', 'unavailable') and not exists (select 1 from public.contacts k join public.leads l on l.tenant_id = k.tenant_id and l.contact_id = k.id
                                                                 where l.tenant_id = s.tenant_id and l.id = s.lead_id and (k.suppressed_at is not null or k.erased_at is not null)) then
        insert into public.price_asks (tenant_id, lead_id, contact_id, item, source, kind)
        values (s.tenant_id, s.lead_id, new.contact_id, left('Photos: ' || coalesce(nullif(array_to_string(app.call_samples_names(s.tenant_id, s.photo_ids), ', '), ''), 'asked for on a call'), 120), 'call', 'follow_up');
      end if;
    exception when others then
      raise warning 'call samples: the to-do could not be written (%)', sqlstate;
    end;
  end loop;
  return new;
end;
$$;
revoke all on function app.call_samples_release() from public, anon, authenticated;
create trigger enquiries_release_call_samples after insert on public.enquiries for each row when (new.channel = 'whatsapp'::public.enquiry_channel) execute function app.call_samples_release();
