-- WhatsApp messages WITH a number: one person at a time (22 Dec 2026, review of #1669). public.wa_ingest_inbound looked the number up and inserted a new contact without a lock, and
-- public.contacts has no unique phone per workspace. Two messages of the same NEW number arriving together made two companies, contacts and leads. (Nothing was lost: the same message twice
-- failed on wa_events' unique key, the API answered 500 and Meta sent it again.) Now a transaction lock on (workspace, the number's keyed hash) is taken right after the account is found.
-- The function is a copy of 20261224130000 with only that lock added; same signature and grants.

create or replace function public.wa_ingest_inbound(
  p_phone_number_id text, p_wamid text, p_from text, p_profile_name text, p_kind text, p_text text, p_sent_at timestamptz, p_phone_hmac text, p_hmac_version integer, p_optout boolean
) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid     uuid := auth.uid();
  a         integrations.whatsapp_accounts;
  v_phone   text;
  v_norm    text;
  c         public.contacts;
  v_lead    uuid;
  v_enq     uuid := gen_random_uuid();
  v_new     boolean := false;
  v_body    text;
  v_name    text;
  v_ref     text;
  v_flagged boolean := false;
  v_has_key boolean;
  v_at      timestamptz;
  v_co      uuid := gen_random_uuid();
begin
  if not app.is_channel_agent() then
    perform app.wa_error('deny');
  end if;
  if p_wamid is null or char_length(p_wamid) not between 1 and 200 or p_from is null or p_from !~ '^[0-9]{6,15}$' or p_kind is null or p_kind !~ '^[a-z_]{2,30}$'
     or p_optout is null or p_phone_hmac is null or not app.is_hex64(p_phone_hmac) or p_hmac_version is null or p_hmac_version not between 1 and 32
     or char_length(coalesce(p_text, '')) > 4096 or char_length(coalesce(p_profile_name, '')) > 200 then
    perform app.wa_error('invalid');
  end if;
  select * into a from integrations.whatsapp_accounts x where x.phone_number_id = coalesce(p_phone_number_id, '') and x.status = 'active';
  if not found then
    return jsonb_build_object('outcome', 'unknown_account');
  end if;
  -- one person at a time (22 Dec 2026): two messages of the same NEW number at once ("Hi" + "price?") made two contacts and two leads (no unique phone per workspace). Taken BEFORE the
  -- duplicate check, so Meta's retry of the same message waits and then sees it as a duplicate instead of failing on wa_events' unique key.
  perform pg_advisory_xact_lock(hashtextextended('wa_person:' || a.tenant_id::text || ':' || p_phone_hmac, 0));
  if exists (select 1 from integrations.wa_events e where e.tenant_id = a.tenant_id and e.kind = 'inbound' and e.external_id = p_wamid) then
    return jsonb_build_object('outcome', 'duplicate');
  end if;

  v_phone := case when p_from ~ '^91[6-9][0-9]{9}$' then '+' || p_from else '+' || p_from end;
  v_norm := app.phone_norm(v_phone);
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
    select * into c from public.contacts x
     where x.tenant_id = a.tenant_id and x.erased_at is null and x.archived_at is null and x.phone is not null and v_norm is not null and app.phone_norm(x.phone) = v_norm
     order by x.created_at, x.id limit 1;
    if not found then
      v_new := true;
      v_name := nullif(btrim(coalesce(p_profile_name, '')), '');
      if v_name is null or not app.text_is_clean(v_name) then
        v_name := 'WhatsApp ' || right(v_phone, 4);
      end if;
      -- a lead with a contact needs a company: a generic one, named after nothing personal (the profile name belongs to the CONTACT, which an erasure removes; a company is never touched by it)
      insert into public.companies (id, tenant_id, name, created_via) values (v_co, a.tenant_id, 'WhatsApp customer ' || substr(replace(v_co::text, '-', ''), 1, 6), 'agent');
      insert into public.contacts (id, tenant_id, company_id, full_name, phone, created_via)
      values (gen_random_uuid(), a.tenant_id, v_co, left(v_name, 200), v_phone, 'agent') returning * into c;
      -- on the list already (a number that asked to stop, or was erased)? it is created flagged, before anything can be sent
      if app.key_active(a.tenant_id, 'phone', p_phone_hmac) then
        perform app.wa_suppress_contact(a.tenant_id, c.id, app.key_reason(a.tenant_id, 'phone', p_phone_hmac)::public.suppression_reason, v_ref, v_uid);
        v_flagged := true;
        select * into c from public.contacts x where x.id = c.id;   -- the suppression changed the row: the consent rule below must see it
      end if;
      perform app.contact_keys_record(c.id, jsonb_build_object('version', p_hmac_version, 'phone', p_phone_hmac), '{}'::jsonb, v_uid, true);
    else
      select exists (select 1 from suppression.contact_keys k where k.tenant_id = c.tenant_id and k.contact_id = c.id and k.phone_hmac is not null) into v_has_key;
      if not v_has_key then
        perform app.contact_keys_record(c.id, jsonb_build_object('version', p_hmac_version, 'phone', p_phone_hmac), '{}'::jsonb, v_uid, false);
      end if;
      v_flagged := c.suppressed_at is not null;
    end if;

    -- the lead: the contact's newest live one, or a new one
    select l.id into v_lead from public.leads l where l.tenant_id = a.tenant_id and l.contact_id = c.id and l.archived_at is null order by l.created_at desc, l.id desc limit 1;
    if v_lead is null then
      if c.company_id is null then
        -- an older phone-only contact: it gets a generic company so that it can have a lead
        insert into public.companies (id, tenant_id, name, created_via) values (v_co, a.tenant_id, 'WhatsApp customer ' || substr(replace(v_co::text, '-', ''), 1, 6), 'agent');
        update public.contacts set company_id = v_co where id = c.id returning * into c;
      end if;
      v_lead := gen_random_uuid();
      insert into public.leads (id, tenant_id, company_id, contact_id, source, created_via) values (v_lead, a.tenant_id, c.company_id, c.id, 'whatsapp', 'agent');
    end if;

    -- the customer wrote to us: that is their opt-in for WhatsApp (never over a suppression)
    if c.suppressed_at is null and c.whatsapp_consent <> 'granted' then
      update public.contacts set whatsapp_consent = 'granted' where id = c.id;
      insert into public.consent_events (tenant_id, contact_id, event_type, channel, basis, evidence_type, evidence_ref, recorded_by)
      values (a.tenant_id, c.id, 'granted', 'whatsapp', 'other', 'other', v_ref, v_uid);
    end if;

    insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via) values (v_enq, a.tenant_id, v_lead, 'whatsapp', v_at, left(v_body, 4096), 'agent');

    if p_optout then
      perform app.wa_suppress_contact(a.tenant_id, c.id, 'opted_out', v_ref, v_uid);
      v_flagged := true;
    end if;
  exception when sqlstate 'SM401' then
    return jsonb_build_object('outcome', 'gate_closed');
  end;

  insert into integrations.wa_events (tenant_id, kind, external_id) values (a.tenant_id, 'inbound', p_wamid);
  perform app.write_audit_event(a.tenant_id, 'whatsapp.inbound', 'enquiry', v_enq, null,
    jsonb_build_object('new_contact', v_new, 'optout', p_optout, 'kind', p_kind, 'flagged', v_flagged));
  return jsonb_build_object('outcome', 'stored', 'tenant_id', a.tenant_id, 'contact_id', c.id, 'lead_id', v_lead, 'enquiry_id', v_enq, 'new_contact', v_new, 'optout', p_optout, 'flagged', v_flagged);
end;
$$;
revoke all on function public.wa_ingest_inbound(text, text, text, text, text, text, timestamptz, text, integer, boolean) from public, anon;
grant execute on function public.wa_ingest_inbound(text, text, text, text, text, text, timestamptz, text, integer, boolean) to authenticated;
