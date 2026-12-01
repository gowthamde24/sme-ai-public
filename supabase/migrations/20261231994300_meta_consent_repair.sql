-- Meta lead form consent, the rest of the repair (docs/contracts/meta-lead-ads.md section 3 and section 9, piece 0; 993900 already made the phone rule read the ticked box's words). Every change here only
-- NARROWS what a tick grants:
--   * C1 / C5: a tick whose ticked box's words cannot be read grants NOTHING, WhatsApp included (the API sends `box_text` only when every ticked box could be matched to its own words);
--   * C4: a consent that was WITHDRAWN stays withdrawn until a person changes it: a new tick changes only a channel that was never answered (`unknown`). The same for the website form (app.web_consent_apply);
--   * C2: the older worker door public.scheduler_lead_meta_consent (its own copy of the grant loop; no API code calls it) is gone: consent is applied only with the arrival;
--   * C6: the evidence also keeps the words of the box(es) the person ticked (the 800-character cut of the whole disclaimer could remove them) and every box's key with its answer.

alter table public.lead_consent_evidence
  add column ticked_box_text  text check (ticked_box_text is null or (char_length(ticked_box_text) between 1 and 2000 and app.text_is_clean(ticked_box_text))),
  add column checkbox_answers jsonb check (checkbox_answers is null or (jsonb_typeof(checkbox_answers) = 'array' and jsonb_array_length(checkbox_answers) <= 20 and octet_length(checkbox_answers::text) <= 4000 and app.text_is_clean(checkbox_answers)));
comment on column public.lead_consent_evidence.ticked_box_text is 'SAFE: the business''s own wording on the box(es) the person ticked on its form, never a person''s answer. Null: not read, or not a Meta form.';
comment on column public.lead_consent_evidence.checkbox_answers is 'SAFE: every checkbox key of the form with whether it was ticked: [{"key", "ticked"}].';
comment on table public.lead_consent_evidence is 'Lead form consent evidence, one row per lead (append-only in practice: written once, by app.meta_consent_apply or app.web_consent_apply in the same transaction as the arrival). The wording the form showed and the answer; ticked is null when the form has no consent checkbox. No contact detail.';

create or replace function app.meta_consent_apply(p_tenant uuid, p_item jsonb) returns text
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_ext      text := left(btrim(coalesce(p_item ->> 'leadgen_id', '')), 30);
  v_form     text := left(btrim(coalesce(p_item ->> 'form_id', '')), 30);
  v_lead     uuid;
  v_contact  public.contacts;
  v_ticked   boolean;
  v_box      text;
  v_answers  jsonb;
  v_ref      text;
  v_channel  public.consent_channel;
  v_current  public.consent_status;
  v_has      boolean := false;
  v_new      integer;
begin
  if v_ext !~ '^[0-9]{1,30}$' or v_form !~ '^[0-9]{1,30}$' then
    return 'skip';
  end if;
  select i.lead_id into v_lead from integrations.lead_items i where i.tenant_id = p_tenant and i.source_tag = 'meta_lead_ads' and i.external_id = v_ext;
  if v_lead is null then
    return 'skip';
  end if;
  -- the contact is locked: a withdrawal made at the same moment is read, not overwritten
  select k.* into v_contact from public.leads l join public.contacts k on k.tenant_id = l.tenant_id and k.id = l.contact_id where l.tenant_id = p_tenant and l.id = v_lead for update of k;
  if not found then
    return 'skip';
  end if;
  v_ticked := case when jsonb_typeof(p_item -> 'ticked') = 'boolean' then (p_item ->> 'ticked')::boolean else null end;
  -- the words of the box(es) the person ticked, cleaned as the evidence is stored: what is judged is what is kept
  v_box := app.lead_clean_text(p_item ->> 'box_text', 2000);
  select jsonb_agg(jsonb_build_object('key', x.a ->> 'key', 'ticked', (x.a ->> 'ticked')::boolean) order by x.n) into v_answers
    from jsonb_array_elements(case when jsonb_typeof(p_item -> 'checkboxes') = 'array' then p_item -> 'checkboxes' else '[]'::jsonb end) with ordinality x (a, n)
   where x.n <= 20 and jsonb_typeof(x.a) = 'object' and coalesce(x.a ->> 'key', '') ~ '^[A-Za-z0-9_.-]{1,60}$' and jsonb_typeof(x.a -> 'ticked') = 'boolean';
  insert into public.lead_consent_evidence (tenant_id, lead_id, contact_id, source_tag, form_id, leadgen_id, disclaimer_text, checkbox_key, ticked, ticked_box_text, checkbox_answers)
  values (p_tenant, v_lead, v_contact.id, 'meta_lead_ads', v_form, v_ext, app.lead_clean_text(p_item ->> 'disclaimer', 800),
          case when coalesce(p_item ->> 'checkbox_key', '') ~ '^[A-Za-z0-9_.-]{1,60}$' then p_item ->> 'checkbox_key' else null end, v_ticked,
          case when v_ticked is true then v_box end, v_answers)
  on conflict (tenant_id, source_tag, leadgen_id) do nothing;
  get diagnostics v_new = row_count;
  if v_new = 0 then
    return 'replay';
  end if;
  -- no readable words on the ticked box: nothing is granted on any channel
  if v_ticked is not true or v_box is null or v_contact.suppressed_at is not null or v_contact.erased_at is not null then
    return 'ask';
  end if;
  v_ref := 'meta_form:' || v_form || '-' || v_ext;
  foreach v_channel in array array['phone', 'whatsapp']::public.consent_channel[] loop
    -- agreement to be phoned: only from words of the ticked box that mention a call (owner, 30 Nov 2026)
    continue when v_channel = 'phone' and not app.consent_words_mention_a_call(v_box);
    v_current := case v_channel when 'phone' then v_contact.phone_consent else v_contact.whatsapp_consent end;
    if v_current = 'granted' then
      v_has := true;
    end if;
    continue when v_current <> 'unknown';   -- already granted: nothing to add; withdrawn: stays withdrawn
    if v_channel = 'phone' then
      update public.contacts set phone_consent = 'granted' where id = v_contact.id;
    else
      update public.contacts set whatsapp_consent = 'granted' where id = v_contact.id;
    end if;
    insert into public.consent_events (tenant_id, contact_id, event_type, channel, basis, evidence_type, evidence_ref, recorded_by)
    values (p_tenant, v_contact.id, 'granted', v_channel, 'explicit_consent', 'web_form', v_ref, null);
    v_has := true;
  end loop;
  return case when v_has then 'granted' else 'ask' end;
end;
$$;
revoke all on function app.meta_consent_apply(uuid, jsonb) from public, anon, authenticated, service_role;

-- the website form and the connected tools: a withdrawn channel stays withdrawn too (the rest of the function is unchanged)
do $do$
declare
  v_old constant text := $q$continue when v_current = 'granted';$q$;
  v_new constant text := $q$continue when v_current <> 'unknown';   -- already granted: nothing to add; withdrawn: stays withdrawn$q$;
  v_def text;
begin
  select pg_get_functiondef(p.oid) into strict v_def from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'web_consent_apply';
  if (length(v_def) - length(replace(v_def, v_old, ''))) <> length(v_old) then
    raise exception 'the website consent function does not read as expected';
  end if;
  execute replace(v_def, v_old, v_new);
end $do$;

drop function public.scheduler_lead_meta_consent(text, jsonb);
