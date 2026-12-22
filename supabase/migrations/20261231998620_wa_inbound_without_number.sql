-- WhatsApp customers whose number Meta does not show (22 Dec 2026; Meta, "Business-scoped user IDs": since April 2026 a customer who uses a WhatsApp username may come with
-- `from_user_id` only, no `from`). Until now such a message was dropped by the API and the lead was lost.
--   * public.wa_ingest_inbound_user: the channel principal's door for such a message. The person becomes a contact WITHOUT a phone (name: their WhatsApp profile name, else "WhatsApp customer"),
--     a lead (source whatsapp) and an enquiry, exactly like a message with a number.
--   * Nothing new is stored about the person: no Meta id, no username. They are found again by a keyed hash of Meta's id that the API makes (input "wa_user:<id>", the API's key, which never
--     reaches the database), kept in the PHONE slot of suppression.contact_keys of that contact. So "STOP", the do-not-contact list and erasure work unchanged: a STOP or an erasure records that
--     key, and the person's next message creates a contact that is already stopped.
--   * NO consent is recorded (not WhatsApp, not phone): with no number and no consent, every sending path refuses the person (outbox no_phone, campaigns, follow-ups, calls). The business
--     answers from its own phone. Replying from here is a separate decision (option B, the owner's).
--   * Additive: public.wa_ingest_inbound is unchanged, so the API running in production before this release keeps working.
-- SQLSTATEs as wa_ingest_inbound: 22023 invalid, 42501 not allowed; SM401 (the real-data gate) answers outcome gate_closed.

create function public.wa_ingest_inbound_user(
  p_phone_number_id text, p_wamid text, p_profile_name text, p_kind text, p_text text, p_sent_at timestamptz, p_user_hmac text, p_hmac_version integer, p_optout boolean
) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid     uuid := auth.uid();
  a         integrations.whatsapp_accounts;
  c         public.contacts;
  v_lead    uuid;
  v_enq     uuid := gen_random_uuid();
  v_new     boolean := false;
  v_body    text;
  v_name    text;
  v_ref     text;
  v_flagged boolean := false;
  v_at      timestamptz;
  v_co      uuid := gen_random_uuid();
begin
  if not app.is_channel_agent() then
    perform app.wa_error('deny');
  end if;
  if p_wamid is null or char_length(p_wamid) not between 1 and 200 or p_kind is null or p_kind !~ '^[a-z_]{2,30}$'
     or p_optout is null or p_user_hmac is null or not app.is_hex64(p_user_hmac) or p_hmac_version is null or p_hmac_version not between 1 and 32
     or char_length(coalesce(p_text, '')) > 4096 or char_length(coalesce(p_profile_name, '')) > 200 then
    perform app.wa_error('invalid');
  end if;
  select * into a from integrations.whatsapp_accounts x where x.phone_number_id = coalesce(p_phone_number_id, '') and x.status = 'active';
  if not found then
    return jsonb_build_object('outcome', 'unknown_account');
  end if;
  -- one person at a time: two messages of the same new person at once ("Hi" + "price?", or Meta's retry) must not make two contacts. Taken BEFORE the duplicate check, so a retry waits and then sees it.
  perform pg_advisory_xact_lock(hashtextextended('wa_person:' || a.tenant_id::text || ':' || p_user_hmac, 0));
  if exists (select 1 from integrations.wa_events e where e.tenant_id = a.tenant_id and e.kind = 'inbound' and e.external_id = p_wamid) then
    return jsonb_build_object('outcome', 'duplicate');
  end if;

  v_ref := 'whatsapp:in#' || substr(encode(sha256(convert_to(p_wamid, 'UTF8')), 'hex'), 1, 24);
  v_at := least(coalesce(p_sent_at, app.outbox_now()), app.outbox_now());
  v_body := case when p_text is not null and btrim(p_text) <> '' and app.text_is_clean(p_text) then btrim(p_text)
                 when p_kind = 'text' then '[message not shown]'
                 else '[' || replace(p_kind, '_', ' ') || ']' end;
  -- an enquiry body can hold no phone number or e-mail address (its CHECK; the number is the contact's own). A customer who writes "call me on 98765 43210" used to make the whole insert fail and the message was lost:
  -- the contact details are taken out of the words and the rest is kept; if anything of them is left, the message is stored without its text.
  if app.text_has_contact(v_body) then
    v_body := btrim(regexp_replace(regexp_replace(v_body, '[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+', ' ', 'g'), '\+?[0-9][0-9 ()./-]{5,}[0-9]', ' ', 'g'));
    v_body := regexp_replace(v_body, '\s{2,}', ' ', 'g');
    if v_body = '' or app.text_has_contact(v_body) then
      v_body := '[message not shown]';
    end if;
  end if;


  begin
    -- the person: the live contact without a number or an address that holds this key (a contact WITH a number is that number's person, matched by wa_ingest_inbound)
    select x.* into c from suppression.contact_keys k join public.contacts x on x.tenant_id = k.tenant_id and x.id = k.contact_id
     where k.tenant_id = a.tenant_id and k.phone_hmac = p_user_hmac and x.phone is null and x.email is null and x.erased_at is null and x.archived_at is null
     order by x.created_at, x.id limit 1;
    if not found then
      v_new := true;
      v_name := nullif(btrim(coalesce(p_profile_name, '')), '');
      if v_name is null or not app.text_is_clean(v_name) then
        v_name := 'WhatsApp customer';
      end if;
      insert into public.companies (id, tenant_id, name, created_via) values (v_co, a.tenant_id, 'WhatsApp customer ' || substr(replace(v_co::text, '-', ''), 1, 6), 'agent');
      insert into public.contacts (id, tenant_id, company_id, full_name, created_via)
      values (gen_random_uuid(), a.tenant_id, v_co, left(v_name, 200), 'agent') returning * into c;
      -- the key goes straight in (app.contact_keys_record refuses a phone key for a contact without a phone, rightly: this is not a phone's key)
      insert into suppression.contact_keys (tenant_id, contact_id, phone_hmac, key_version, recorded_by) values (a.tenant_id, c.id, p_user_hmac, p_hmac_version, v_uid);
      -- stopped or erased before? created stopped, before anything else can happen
      if app.key_active(a.tenant_id, 'phone', p_user_hmac) then
        perform app.wa_suppress_contact(a.tenant_id, c.id, app.key_reason(a.tenant_id, 'phone', p_user_hmac)::public.suppression_reason, v_ref, v_uid);
        v_flagged := true;
        select * into c from public.contacts x where x.id = c.id;
      end if;
    else
      v_flagged := c.suppressed_at is not null;
    end if;

    select l.id into v_lead from public.leads l where l.tenant_id = a.tenant_id and l.contact_id = c.id and l.archived_at is null order by l.created_at desc, l.id desc limit 1;
    if v_lead is null then
      v_lead := gen_random_uuid();
      insert into public.leads (id, tenant_id, company_id, contact_id, source, created_via) values (v_lead, a.tenant_id, c.company_id, c.id, 'whatsapp', 'agent');
    end if;

    -- NO consent of any kind: nothing may be sent to a person this business cannot see the number of

    insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via) values (v_enq, a.tenant_id, v_lead, 'whatsapp', v_at, left(v_body, 4096), 'agent');

    if p_optout and not v_flagged then
      perform app.wa_suppress_contact(a.tenant_id, c.id, 'opted_out', v_ref, v_uid);
      v_flagged := true;
    end if;
  exception when sqlstate 'SM401' then
    return jsonb_build_object('outcome', 'gate_closed');
  end;

  insert into integrations.wa_events (tenant_id, kind, external_id) values (a.tenant_id, 'inbound', p_wamid);
  perform app.write_audit_event(a.tenant_id, 'whatsapp.inbound', 'enquiry', v_enq, null,
    jsonb_build_object('new_contact', v_new, 'optout', p_optout, 'kind', p_kind, 'flagged', v_flagged, 'no_number', true));
  return jsonb_build_object('outcome', 'stored', 'tenant_id', a.tenant_id, 'contact_id', c.id, 'lead_id', v_lead, 'enquiry_id', v_enq, 'new_contact', v_new, 'optout', p_optout, 'flagged', v_flagged,
                            'no_number', true);
end;
$$;
revoke all on function public.wa_ingest_inbound_user(text, text, text, text, text, timestamptz, text, integer, boolean) from public, anon;
grant execute on function public.wa_ingest_inbound_user(text, text, text, text, text, timestamptz, text, integer, boolean) to authenticated;
comment on function public.wa_ingest_inbound_user(text, text, text, text, text, timestamptz, text, integer, boolean) is
  'The channel principal stores a WhatsApp message from a customer Meta gave no number for: contact without phone, found again by a keyed hash (the API''s key), no consent, never contactable from here.';

-- An erasure remembers such a person as it remembers a number: app.erase_contact writes the 'erased' marker only for a contact that holds a phone, then deletes the keys. For a contact WITHOUT a phone
-- whose key slot holds the WhatsApp-id key, this trigger writes that marker as the key row goes, only inside an erasure of that workspace. So the person's next message makes a contact that is already stopped.
create function app.contact_keys_erase_number_less() returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  if old.phone_hmac is not null and app.erasure_running(old.tenant_id)
     and exists (select 1 from public.contacts c where c.tenant_id = old.tenant_id and c.id = old.contact_id and c.phone is null) then
    perform app.suppression_key_mark_erased(old.tenant_id, 'phone', old.phone_hmac, old.key_version, old.contact_id, auth.uid());
  end if;
  return old;
end;
$$;
revoke all on function app.contact_keys_erase_number_less() from public, anon, authenticated, service_role;
create trigger contact_keys_erase_number_less before delete on suppression.contact_keys for each row execute function app.contact_keys_erase_number_less();
