-- Photos on WhatsApp while the caller is still on the phone (25 Dec 2026; docs/contracts/send-on-request.md "Asked for on a call"). For every business type.
-- A caller asks to see photos; the phone server picks the photos and calls ONE function here, which decides everything that is about a person: may this number get a message, who is it, is the chat window open, and what
-- goes first. It answers with one closed word and the call says only what is true.
--   * send_on_request_settings.call_samples: the Owner's choice, 'todo' (default: nothing is ever sent, calls stay exactly as they were) or 'whatsapp';
--   * inside the customer's open 24-hour window the photos go at once (also at night: they asked this minute). Outside it only an APPROVED template may go first ('call_samples' when the business has it, else
--     'continue_chat'); the photos wait and go when the customer answers, at most 7 days after the call and only while the items are still shown; otherwise the business gets a to-do;
--   * never sent to: a number on the do-not-contact list, a contact who said stop, a "Not a customer" number, a chat nobody confirmed yet, a chat a person has taken over, a landline or a hidden number, a rehearsal;
--   * the caller's request is recorded as consent to WhatsApp (spoken, "call:<id>"), never as consent to marketing. A stop given earlier is never lifted by it;
--   * a contact and a lead are made for an unknown caller ONLY here, with the note "Asked for photos on a call on <day>".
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
  state            text not null check (state in ('sent', 'waiting', 'released', 'expired', 'unavailable', 'unwanted', 'unsure', 'cancelled')),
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
    v_note := 'Asked for photos on a call on ' || to_char(v_now at time zone 'Asia/Kolkata', 'DD Mon YYYY');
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
    else
      select case when o.status = 'needs_approval' then 'held' when o.status = 'queued' and o.scheduled_for > v_now + interval '5 minutes' then 'greeting_later' else 'greeted' end into v_out
        from workspace.call_samples s join public.outbox_messages o on o.tenant_id = s.tenant_id and o.id = s.hello_message_id
       where s.tenant_id = p_tenant_id and s.lead_id = v_lead and o.status in ('queued', 'needs_approval', 'sent') and o.created_at > v_now - interval '24 hours'
       order by (o.status = 'sent') desc, o.created_at desc limit 1;   -- one first message a day is enough; whether it has gone decides what the call says
    end if;
    if not v_open and v_out is null then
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
-- The customer's words, one line in lower case with single spaces and a space at both ends: no punctuation, no apostrophe ("don't" is "dont"), no joiner, no Hindi dot below.
create function app.call_samples_words(p_text text) returns text
language sql
immutable
set search_path = ''
as $$
  select ' ' || btrim(regexp_replace(regexp_replace(regexp_replace(lower(normalize(coalesce(p_text, ''), NFKC)), E'[\u200b-\u200f\u2060\ufeff\u00ad\u093c\u2018\u2019''`]', '', 'g'),
           E'[][[:space:].,!?;:"()|{}*_/\\\\~^<>=+#&\u0964\u2013\u2014\u2026-]+', ' ', 'g'), '\m([a-z]) (?=[a-z]( |$))', '\1', 'g')) || ' '
$$;
revoke all on function app.call_samples_words(text) from public, anon, authenticated;

-- 'no'     they do not want the photos, or want no messages at all: nothing goes and nobody has to do anything
-- 'doubt'  a "no" or a stop word stands ANYWHERE in the message, they ask who we are, or it cannot be read (a voice note, a picture): nothing goes, the business gets a to-do. The words are those of the reply
--          worker's own check (app.send_on_request.request.mentions_opt_out) and every plain "no"
-- 'go'     everything else: they asked for the photos on the phone and have now written
create function app.call_samples_answer(p_text text) returns text
language plpgsql
immutable
set search_path = ''
as $$
declare
  v text := app.call_samples_words(p_text);
begin
  if btrim(v) = '' or left(btrim(coalesce(p_text, '')), 1) = '[' then
    return 'doubt';
  end if;
  -- "no problem", "why not", "I did not get the photos": no refusal
  v := regexp_replace(v, ' (no (problem|problems|issue|issues|worries|prob)|why not|dont worry|do not worry|if (you|u) (dont|do not) mind|((have|has|did) not|havent|hasnt|didnt|not yet|not) (yet )?(get|got|receive|received|come|came)( yet)?|कोई बात नहीं) ', ' ', 'g');
  if v ~ ' (stop (it|this|now|please|calling|messaging|sending|texting|disturbing|whatsapp|messages|message|msg|all)|unsubscribe|unsub|opt out|optout|dnd|spam|remove me|leave me alone|wrong number|not interested|i will block|ill block|block (me|you)|(remove|delete) my (number|name|contact|details|data)|(do not|dont|donot|dnt|never) (please )?(call|calling|message|messaging|msg|text|texting|contact|contacting|disturb|disturbing|bother|ring)|no more (call|calls|message|messages|text|texts)) ' then
    return 'no';
  end if;
  if v ~ '^ (ना|न|na) ' or v ~ (' (no|nope|nah|not|dont|donot|dnt|do not|didnt|cant|cannot|wont|never|stop|stopp?ed|unsubscribe|unsub|optout|opt out|quit|cancel|cancelled|remove|delete|block|blocked|spam|dnd|fraud|scam|leave me|later|who|whos|why|how did|which number|wrong'
          || '|nahi|nahin|nai|nako|mat|band|ruko|roko|kaun|kon|pareshan|tang|vaddu|vaddhu|voddu|vodhu|oddu|vaddandi|voddandi|aapandi|aapeyandi|apandi|apeyandi|aapu|aapeyyandi|aagandi|evaru|evarandi|beda|bedi|bedaa|yaru|yaaru|nillisi|nillisu|nilisi|illa|ledu'
          || '|[a-z]*(akandi|akunda|oddu|odhu|akoodadu|abedi|abeda|adbedi|isbedi)'
          || '|नहीं|नही|नाही|मत|बंद|रोको|रुको|स्टॉप|स्टाप|अनसब्सक्राइब|रद्द|परेशान|तंग|कौन|क्यों|क्यूं|गलत'
          || '|వద్దు|వద్దండి|ఒద్దు|వొద్దు|ఆపండి|ఆపు|ఆపేయండి|ఆపెయ్యండి|స్టాప్|స్టాపు|అన్‌?సబ్‌?స్క్రైబ్|అన్సబ్స్క్రైబ్|లేదు|ఎవరు|ఎవరండీ|ఎవరండి|ఎందుకు|రాంగ్|[ఀ-౿]*(కండి|కండీ|వద్దు|ొద్దు|కూడదు)[ఀ-౿]*'
          || '|ಬೇಡ|ನಿಲ್ಲಿಸಿ|ನಿಲ್ಲಿಸು|ಸ್ಟಾಪ್|ಇಲ್ಲ|ಯಾರು|ಯಾಕೆ|ರಾಂಗ್|[ಀ-೿]*(ಬೇಡ|ಬೇಡಿ)[ಀ-೿]*) ')
     or p_text ~ E'[\u26d4\u270b\u274c\U0001f6ab\U0001f44e\U0001f645\U0001f6d1]' then
    -- a plain "no" and little words around it: no to-do for that
    if btrim(regexp_replace(regexp_replace(v, '(?<= )(no|nope|nah|not|dont|donot|dnt|do|stop|quit|cancel|aapandi|aapu|nillisi|band|karo|kijiye|ఆపండి|ఆపు|स्टॉप|बंद|करो|ನಿಲ್ಲಿಸಿ|ना|न|na|need|needed|want|required|send|nahi|nahin|nako|mat|bhejo|bhejna|chahiye|vaddu|vaddhu|voddu|vodhu|oddu|vaddandi|voddandi|pampakandi|pampoddu|beda|bedi|kalisabedi|kalisbedi|नहीं|नही|मत|भेजो|भेजना|चाहिए|వద్దు|వద్దండి|ఒద్దు|వొద్దు|పంపకండి|పంపొద్దు|అవసరం|లేదు|ಬೇಡ|ಬೇಡಿ|ಕಳಿಸಬೇಡಿ|ಕಳುಹಿಸಬೇಡಿ) ', '', 'g'),
             '(?<= )(thank|thanks|thankyou|you|u|please|pls|plz|sir|madam|mam|now|anymore|any|more|i|we|me|it|them|the|this|that|those|these|to|on|whatsapp|photo|photos|pics|pictures|images|anything|andi|andee|ji|ani|అండి|అండీ|నాకు|ఫోటోలు|ఫొటోలు|జీ|जी|मुझे|फोटो|धन्यवाद|थैंक्यू|ನನಗೆ|ಫೋಟೋ|ಫೋಟೋಸ್|ರೀ|ధన్యవాదాలు|థాంక్స్|ಧನ್ಯವಾದ) ', '', 'g')) = '' then
      return 'no';
    end if;
    return 'doubt';
  end if;
  return 'go';
end;
$$;
revoke all on function app.call_samples_answer(text) from public, anon, authenticated;

-- Is the message a go-ahead or a wish for photos, and nothing else? `p_items`: the names, fabrics and colours of the photos that go. Any other word (a price, another item) is still answered by the assistant.
create function app.call_samples_only_photos(p_text text, p_items text[]) returns boolean
language sql
immutable
set search_path = ''
as $$
  select btrim(v.said) <> '' and not exists (
    select 1 from regexp_split_to_table(btrim(v.said), ' ') w
     where w <> all (string_to_array(
             'yes yeah yep ya ok okay k sure fine hi hello hey send share show forward give get want need see please pls plz kindly can could will would you u me us i the of that this those these them it all some few now here to on in my for and also whatsapp thank thanks sir madam good '
             'photo photos pic pics picture pictures image images sample samples catalogue catalog '
             'haan haa ha ji han bhejo bhej bhejiye bhejie do dijiye dikhao dikhaiye chahiye mujhe wo woh theek thik hai avunu avnu sare sarey pampandi pampinchandi pampu pettandi kavali naku chupinchandi andi andee aa ee ah howdu haudu sari kalisi kalsi kaluhisi beku nanage thorisi namaste namaskaram namaskara '
             'అవును అవునండీ అవునండి సరే సరేనండీ పంపండి పంపండీ పంపించండి పెట్టండి కావాలి నాకు ఫోటో ఫోటోలు ఫొటోలు ఫొటోస్ ఫోటోస్ ఆ ఈ అండి అండీ చూపించండి హలో హాయ్ నమస్కారం నమస్తే వాట్సాప్ లో '
             'हाँ हां जी भेजें भेजो भेजिए भेजिये भेज दो दीजिए दीजिये दिखाइए चाहिए मुझे फोटो फोटोज वो ठीक है की का के पर कृपया नमस्ते हेलो प्लीज '
             'ಹೌದು ಸರಿ ಕಳುಹಿಸಿ ಕಳಿಸಿ ತೋರಿಸಿ ಬೇಕು ನನಗೆ ಫೋಟೋ ಫೋಟೋಸ್ ಫೋಟೋಗಳು ಆ ಈ ದಯವಿಟ್ಟು ನಮಸ್ಕಾರ ಹಲೋ ವಾಟ್ಸಾಪ್', ' '))
       and not exists (select 1 from unnest(p_items) i, regexp_split_to_table(btrim(app.call_samples_words(replace(i, '_', ' '))), ' ') t where t <> '' and (t = w or t || 's' = w)))
    from (select regexp_replace(app.call_samples_words(p_text), E'[\u2705\u2714\u263a\u2764\ufe0f\U0001f3fb-\U0001f3ff\U0001f44d\U0001f44c\U0001f64f\U0001f642\U0001f60a]+', ' ', 'g') as said) v
$$;
revoke all on function app.call_samples_only_photos(text, text[]) from public, anon, authenticated;

create function app.call_samples_release() returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  s        workspace.call_samples;
  v_now    timestamptz := app.outbox_now();
  v_answer text;
  v_only   boolean := false;
  v_photos uuid[];
  v_names  text[];
  v_row    jsonb;
  v_state  text;
begin
  if new.channel <> 'whatsapp' or new.lead_id is null then
    return new;
  end if;
  if not exists (select 1 from workspace.call_samples x where x.tenant_id = new.tenant_id and x.lead_id = new.lead_id and x.state = 'waiting') then
    return new;
  end if;
  begin
    v_answer := app.call_samples_answer(new.body);
    v_only := app.call_samples_only_photos(new.body, (select array_agg(distinct w) from workspace.call_samples x, unnest(x.photo_ids) ph(id)
                join public.catalogue_photos p on p.id = ph.id join public.catalogue_items i on i.tenant_id = p.tenant_id and i.id = p.item_id, unnest(array[i.name, i.fabric] || i.colours) w
               where x.tenant_id = new.tenant_id and x.lead_id = new.lead_id and x.state = 'waiting' and p.tenant_id = new.tenant_id and w is not null));
  exception when others then
    raise warning 'call samples: the answer could not be read (%)', sqlstate;   -- never the customer's message
    v_answer := 'doubt';
  end;
  for s in select * from workspace.call_samples x where x.tenant_id = new.tenant_id and x.lead_id = new.lead_id and x.state = 'waiting' order by x.asked_at for update skip locked loop
    v_state := null;
    begin
      -- they wrote first: a first message that has not gone need not go any more
      update public.outbox_messages m set status = 'blocked', reason = 'owner_rejected', scheduled_for = null, decided_by = null, decided_at = null
       where m.id = (select o.id from public.outbox_messages o where o.id = s.hello_message_id and o.tenant_id = s.tenant_id and o.status in ('queued', 'needs_approval') and o.claimed_at is null for update skip locked);
    exception when others then
      raise warning 'call samples: the waiting first message could not be stopped (%)', sqlstate;
    end;
    if v_answer = 'no' then
      v_state := 'unwanted';   -- they do not want them: nothing goes and nobody has to do anything
    elsif v_answer = 'doubt' then
      v_state := 'unsure';   -- a "no" or a stop word somewhere in it: nothing goes, the business looks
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
          if v_only then
            -- they only ask for these photos: the photos are the whole answer, the assistant does not answer a second time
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
      if v_state in ('expired', 'unavailable', 'unsure') and not exists (select 1 from public.contacts k join public.leads l on l.tenant_id = k.tenant_id and l.contact_id = k.id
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

-- ------------------------------------------------------------------------------------------------------------------------------ 6. the reply worker does not send the same photos again
-- "Yes please send me the photos of the maroon one" releases the waiting photos, and the reply worker reads the same words as a new wish. What went to this person because of the call, or waits to go, is taken out here;
-- when nothing is left the message is answered ('already'). Everything else is the function of 20261231995500 as it was.
create or replace function public.scheduler_send_on_request_submit(p_enquiry_id uuid, p_kind text, p_text text, p_language text, p_gloss_en text, p_photo_ids uuid[])
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_now timestamptz := app.outbox_now();
  e     public.enquiries;
  v_msg uuid;
  v_row jsonb;
  v_ok  integer;
  v_left uuid[];
  v_done public.outbox_messages;
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_enquiry_id is null or p_text is null or p_language is null or p_kind is null or p_kind not in ('photos', 'catalogue') or p_photo_ids is null or cardinality(p_photo_ids) not between 1 and 4
     or p_language not in ('en', 'te', 'hi', 'kn', 'ta', 'ml', 'mr') or char_length(p_text) > 600
     or cardinality(p_photo_ids) <> (select count(distinct x) from unnest(p_photo_ids) x) then
    perform app.scheduler_error('invalid');
  end if;
  select * into e from public.enquiries x where x.id = p_enquiry_id and x.channel = 'whatsapp';
  if not found or not exists (select 1 from workspace.auto_reply a where a.workspace_id = e.tenant_id and a.enabled)
     or exists (select 1 from workspace.auto_reply_done d where d.enquiry_id = e.id)
     or exists (select 1 from integrations.wa_conversation_state cs where cs.tenant_id = e.tenant_id and cs.lead_id = e.lead_id and not cs.assistant_enabled)
     or app.wa_person_on_phone(e.tenant_id, e.lead_id, e.received_at - interval '4 hours')
     or app.contact_unconfirmed(e.tenant_id, e.lead_id)
     or e.received_at <= v_now - interval '24 hours' then
    return jsonb_build_object('outcome', 'not_pending');
  end if;
  select count(*) into v_ok from public.catalogue_photos p join public.catalogue_items i on i.tenant_id = p.tenant_id and i.id = p.item_id
   where p.tenant_id = e.tenant_id and p.id = any (p_photo_ids) and p.removed_at is null and i.active;
  if v_ok <> cardinality(p_photo_ids) then
    perform app.scheduler_error('invalid');
  end if;
  select o.* into v_done from workspace.call_samples s join public.outbox_messages o on o.tenant_id = s.tenant_id and o.id = s.message_id join public.outbox_message_media m on m.tenant_id = o.tenant_id and m.message_id = o.id
   where s.tenant_id = e.tenant_id and s.lead_id = e.lead_id and s.state in ('sent', 'released') and m.photo_id = any (p_photo_ids)
     and (o.status in ('queued', 'needs_approval') or (o.status = 'sent' and s.updated_at > v_now - interval '10 minutes')) order by s.updated_at desc limit 1;
  if found then
    v_left := array(select x.p from unnest(p_photo_ids) with ordinality as x(p, n) where not exists (
      select 1 from workspace.call_samples s join public.outbox_messages o on o.tenant_id = s.tenant_id and o.id = s.message_id join public.outbox_message_media m on m.tenant_id = o.tenant_id and m.message_id = o.id
       where s.tenant_id = e.tenant_id and s.lead_id = e.lead_id and s.state in ('sent', 'released') and m.photo_id = x.p
         and (o.status in ('queued', 'needs_approval') or (o.status = 'sent' and s.updated_at > v_now - interval '10 minutes'))) order by x.n);
    if cardinality(v_left) = 0 then
      insert into workspace.auto_reply_done (enquiry_id, workspace_id, result, note, outbox_message_id)
      values (e.id, e.tenant_id, case when v_done.status = 'needs_approval' then 'held_for_owner' else 'answered' end, 'call_samples', v_done.id);
      return jsonb_build_object('outcome', 'already');
    end if;
    p_photo_ids := v_left;
  end if;
  v_msg := md5('send-on-request:' || e.id::text)::uuid;
  begin
    v_row := app.outbox_submit_core(auth.uid(), v_msg, e.tenant_id, e.lead_id, 'whatsapp', p_text, p_language, 'reply_to_inbound', 'assistant', false, false, p_photo_ids, false, nullif(btrim(coalesce(p_gloss_en, '')), ''));
  exception when others then
    -- a refusal NEVER marks the enquiry done: the usual reply path stays open (2 Dec review: a silent skip left the customer with no reply)
    return jsonb_build_object('outcome', 'refused', 'sqlstate', sqlstate);
  end;
  insert into workspace.auto_reply_done (enquiry_id, workspace_id, result, note, outbox_message_id)
  values (e.id, e.tenant_id, case when v_row ->> 'status' = 'needs_approval' then 'held_for_owner' else 'answered' end, v_row ->> 'reason', v_msg);
  return jsonb_build_object('outcome', 'submitted', 'message', v_row);
end;
$$;

-- They answered with a question too ("Yes, and where is your shop?"): the photos that went out on that answer do not answer the question. The list of messages the assistant still has to answer leaves a message out as soon
-- as something of ours stands behind it; the released photos do not count for that (where they are the whole answer, the message is marked as answered above).
do $do$
declare
  v_old text := 'and not exists (select 1 from public.outbox_messages m where m.tenant_id = e.tenant_id and m.lead_id = e.lead_id and m.created_at >= e.received_at)';
  v_def text := pg_get_functiondef('public.scheduler_auto_reply_pending(integer)'::regprocedure);
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'scheduler_auto_reply_pending has changed: call samples cannot be added';
  end if;
  execute replace(v_def, v_old, left(v_old, -1) || E'
          and not exists (select 1 from workspace.call_samples cp where cp.tenant_id = m.tenant_id and cp.message_id = m.id and cp.state = ''released''))');
end $do$;
