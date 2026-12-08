-- Developer LIVE keys, part 3 (5 Dec 2026): the live lead intake. A live key posts a REAL lead into the workspace through the same intake as the web forms (app.lead_intake_core), with the business-supplied
-- proof: when the person enquired (`enquiry_at`) and the consent record (the exact words, version, time, method, language, notice address). Decided by the planner 5 Dec: a NEW source word
-- `developer_api` (the audit and consent proof name the real door); a lead with no or a stale `enquiry_at` gets the word `developer_api_unproven`, which is NOT a proof of enquiry, so it is stored but never
-- called or messaged on its own account; no valid consent object = stored, no consent granted. Additive: new columns on lead_consent_evidence, one new table, new functions, and four guarded exact-text patches
-- (the source-word lists). Nothing is switched on: live keys also need DEVELOPER_LIVE=on (API) and the database switch developer_live, and a workspace the Owner enabled after our KYC check.

-- ---------------------------------------------------------------------------------------------------------------- 1. the source words
-- Added ONLY where a live arrival counts as a written enquiry (the arrival lists), never in the lead-level lists: a lead row is stamped with the time it was MADE, which would make every live lead "fresh"
-- whatever enquiry time the business sent. The proof of enquiry for a developer lead is its arrival, stamped with the business's `enquiry_at`.
create or replace function pg_temp.developer_live_patch_once(p_fn regprocedure, p_old text, p_new text) returns void language plpgsql as $f$
declare
  v_def text := pg_get_functiondef(p_fn);
begin
  if position(p_new in v_def) > 0 then
    return;   -- already there
  end if;
  if position(p_old in v_def) = 0 then
    raise exception 'developer live leads: % is not the function this migration expects', p_fn;
  end if;
  execute replace(v_def, p_old, p_new);
end $f$;

select pg_temp.developer_live_patch_once('app.lead_tag_ok(text)'::regprocedure, $o$'google_ads', 'click_to_whatsapp'])$o$, $n$'google_ads', 'click_to_whatsapp', 'developer_api', 'developer_api_unproven'])$n$);
select pg_temp.developer_live_patch_once('app.call_back_proof(uuid, uuid, integer)'::regprocedure,
  $o$and a.source_tag in ('website_form', 'meta_lead_ads', 'google_ads', 'indiamart', 'justdial', '99acres', 'magicbricks', 'housing', 'sulekha', 'tradeindia', 'email_forward', 'click_to_whatsapp')$o$,
  $n$and a.source_tag in ('website_form', 'meta_lead_ads', 'google_ads', 'indiamart', 'justdial', '99acres', 'magicbricks', 'housing', 'sulekha', 'tradeindia', 'email_forward', 'click_to_whatsapp', 'developer_api')$n$);
select pg_temp.developer_live_patch_once('app.digital_enquiry_age_days(uuid, uuid)'::regprocedure,
  $o$and a.source_tag in ('website_form', 'meta_lead_ads', 'google_ads', 'indiamart', 'justdial', '99acres', 'magicbricks', 'housing', 'email_forward', 'click_to_whatsapp')$o$,
  $n$and a.source_tag in ('website_form', 'meta_lead_ads', 'google_ads', 'indiamart', 'justdial', '99acres', 'magicbricks', 'housing', 'email_forward', 'click_to_whatsapp', 'developer_api')$n$);
select pg_temp.developer_live_patch_once('app.leads_live_source_guard()'::regprocedure, E'''click_to_whatsapp'',\n           ''whatsapp''', E'''click_to_whatsapp'', ''developer_api'',\n           ''whatsapp''');

-- ---------------------------------------------------------------------------------------------------------------- 2. the consent record keeps what the business supplied
do $$
declare
  c text;
begin
  for c in select conname from pg_constraint where conrelid = 'public.lead_consent_evidence'::regclass and contype = 'c' and pg_get_constraintdef(oid) like '%source_tag%' loop
    execute format('alter table public.lead_consent_evidence drop constraint %I', c);
  end loop;
end $$;
alter table public.lead_consent_evidence add constraint lead_consent_evidence_source_tag_check check (source_tag = any (array['meta_lead_ads', 'website_form', 'webhook', 'developer_api']));
alter table public.lead_consent_evidence
  add column consent_version  text check (consent_version is null or consent_version ~ '^[A-Za-z0-9._-]{1,40}$'),
  add column consent_method   text check (consent_method is null or consent_method in ('web_form', 'app', 'phone_call', 'whatsapp', 'paper', 'other')),
  add column consent_language text check (consent_language is null or consent_language in ('en', 'te', 'hi', 'kn', 'ta', 'ml', 'mr')),
  add column notice_url       text check (notice_url is null or (char_length(notice_url) between 12 and 300 and notice_url ~ '^https://[A-Za-z0-9.-]+(:[0-9]{1,5})?(/[A-Za-z0-9._~%!$&''()*+,;=:@/-]*)?(\?[A-Za-z0-9._~%!$&''()*+,;=:@/?-]*)?$'));
comment on column public.lead_consent_evidence.consent_version  is 'SAFE: the version id of the consent text the business showed. CLEAN-EXEMPT: strict anchored pattern';
comment on column public.lead_consent_evidence.consent_method   is 'SAFE: how the person agreed (closed list). CLEAN-EXEMPT: closed CHECK list';
comment on column public.lead_consent_evidence.consent_language is 'SAFE: the language of the text shown (closed list). CLEAN-EXEMPT: closed CHECK list';
comment on column public.lead_consent_evidence.notice_url       is 'SAFE: the address of the business''s privacy notice (https only, no secrets by pattern). CLEAN-EXEMPT: strict anchored pattern';

-- ---------------------------------------------------------------------------------------------------------------- 3. idempotency of a live lead (per key and Idempotency-Key)
create table integrations.developer_live_leads (
  key_id     uuid not null references public.developer_api_keys (id),
  idem_key   text not null check (char_length(idem_key) between 1 and 100),
  tenant_id  uuid not null references public.tenants (id),
  body_sha   text not null check (body_sha ~ '^[0-9a-f]{64}$'),
  lead_id    uuid not null,
  created_at timestamptz not null default now(),
  primary key (key_id, idem_key),
  foreign key (tenant_id, lead_id) references public.leads (tenant_id, id)
);
comment on table integrations.developer_live_leads is 'Which lead a live key made for which Idempotency-Key (so a retry returns the same lead), kept 30 days. No name, number or e-mail: only ids.';
comment on column integrations.developer_live_leads.key_id is 'SAFE: the key. CLEAN-EXEMPT: uuid';
comment on column integrations.developer_live_leads.idem_key is 'SAFE: the caller''s idempotency key (1 to 100 printable characters; not personal data by contract). CLEAN-EXEMPT: length-checked token';
comment on column integrations.developer_live_leads.tenant_id is 'SAFE: the workspace. CLEAN-EXEMPT: uuid';
comment on column integrations.developer_live_leads.body_sha is 'SAFE: a SHA-256 of the request body. CLEAN-EXEMPT: strict anchored pattern';
comment on column integrations.developer_live_leads.lead_id is 'SAFE: the lead. CLEAN-EXEMPT: uuid';
comment on column integrations.developer_live_leads.created_at is 'SAFE: when. CLEAN-EXEMPT: timestamp';
alter table integrations.developer_live_leads enable row level security;
alter table integrations.developer_live_leads force row level security;
revoke all on integrations.developer_live_leads from public, anon, authenticated, service_role;
create index developer_live_leads_tenant on integrations.developer_live_leads (tenant_id, created_at desc, lead_id);

-- ---------------------------------------------------------------------------------------------------------------- 4. what a live lead looks like to the program
create function app.developer_live_lead_json(p_tenant uuid, p_lead uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  l public.leads;
  c public.contacts;
  v_proof jsonb;
  v_reason text;
  v_when timestamptz;
begin
  select * into l from public.leads x where x.tenant_id = p_tenant and x.id = p_lead;
  if l.id is null then
    return null;
  end if;
  select * into c from public.contacts k where k.tenant_id = p_tenant and k.id = l.contact_id;
  v_proof := case when c.id is null then null else app.call_back_proof(p_tenant, c.id, 7) end;
  select a.received_at into v_when from public.lead_arrivals a where a.tenant_id = p_tenant and a.lead_id = l.id and a.kind in ('first', 'again') order by a.received_at desc limit 1;
  v_reason := case
    when c.id is null or c.phone is null then 'no_phone'
    when c.erased_at is not null or c.suppressed_at is not null or c.phone_consent = 'withdrawn' then 'opted_out'
    when c.phone_consent <> 'granted' then 'no_consent'
    when l.source = 'developer_api_unproven' then 'no_enquiry_time'
    when v_proof is null then 'enquiry_too_old'
    else null
  end;
  return jsonb_build_object('id', l.id, 'mode', 'live', 'name', c.full_name, 'phone', c.phone, 'email', c.email, 'source', l.source, 'status', l.status::text,
                            'enquiry_at', case when l.source = 'developer_api' then v_when end, 'callable', v_reason is null, 'callable_reason', v_reason,
                            'created_at', l.created_at, 'updated_at', l.updated_at);
end;
$$;
revoke all on function app.developer_live_lead_json(uuid, uuid) from public;

-- ---------------------------------------------------------------------------------------------------------------- 5. POST /api/v1/leads with a live key
create function public.developer_live_lead_create(p_key_hash text, p_idem_key text, p_body_sha text, p_lead jsonb) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  k public.developer_api_keys;
  v_why text;
  v_now timestamptz := app.outbox_now();
  v_prior integrations.developer_live_leads;
  v_phone_in text := nullif(btrim(coalesce(p_lead ->> 'phone', '')), '');
  v_email text := nullif(lower(btrim(coalesce(p_lead ->> 'email', ''))), '');
  v_phone text;
  v_enq timestamptz;
  v_app timestamptz;
  v_cons jsonb := p_lead -> 'consent';
  v_cons_at timestamptz;
  v_given boolean;
  v_text text;
  v_version text;
  v_tag text;
  v_ext text;
  v_res jsonb;
  v_lead uuid;
  v_contact public.contacts;
  v_outcome text;
  v_leadgen text := ((('x' || left(md5(gen_random_uuid()::text), 15))::bit(60))::bigint)::text;
  v_ref text;
  v_channel public.consent_channel;
  v_current public.consent_status;
  v_last_w timestamptz;
  v_evidence public.evidence_type;
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  select * into k from public.developer_api_keys x where x.key_hash = p_key_hash and x.revoked_at is null and x.mode = 'live' and 'leads:write' = any (x.scopes);
  if k.id is null then
    perform app.scheduler_error('deny');
  end if;
  v_why := app.developer_live_ok(k.tenant_id);
  if v_why is not null then
    return jsonb_build_object('status', 'not_available', 'code', v_why);
  end if;
  if p_lead is null or jsonb_typeof(p_lead) <> 'object' or p_idem_key is null or char_length(p_idem_key) not between 1 and 100 or p_body_sha is null or p_body_sha !~ '^[0-9a-f]{64}$' then
    perform app.scheduler_error('invalid');
  end if;
  perform pg_advisory_xact_lock(hashtextextended('developer_live_lead:' || k.tenant_id::text, 0));
  select * into v_prior from integrations.developer_live_leads x where x.key_id = k.id and x.idem_key = p_idem_key;
  if v_prior.key_id is not null then
    return case when v_prior.body_sha = p_body_sha then jsonb_build_object('status', 'replayed', 'lead', app.developer_live_lead_json(k.tenant_id, v_prior.lead_id))
                else jsonb_build_object('status', 'conflict') end;
  end if;
  v_phone := app.lead_e164(v_phone_in);
  if v_phone is null and v_email is null then
    perform app.scheduler_error('invalid');
  end if;
  begin
    v_enq := nullif(p_lead ->> 'enquiry_at', '')::timestamptz;
    v_app := nullif(p_lead ->> 'application_at', '')::timestamptz;
    v_cons_at := nullif(v_cons ->> 'at', '')::timestamptz;
  exception when invalid_datetime_format or datetime_field_overflow or invalid_text_representation then
    perform app.scheduler_error('invalid');
  end;
  if v_enq > v_now + interval '5 minutes' or v_app > v_now + interval '5 minutes' or v_cons_at > v_now + interval '5 minutes' then
    perform app.scheduler_error('invalid');   -- a time in the future is a mistake, never a proof
  end if;
  if v_enq is not null then
    v_enq := least(v_enq, v_now);   -- (least() ignores a missing time, which would turn "no enquiry time" into "now": never)
  end if;
  -- the enquiry proof: only the business-supplied time counts; none, one older than 92 days, or an application older than three months is stored without it
  v_tag := case when v_enq is null or v_enq < v_now - interval '92 days' or (v_app is not null and v_app < v_now - interval '3 months') then 'developer_api_unproven' else 'developer_api' end;
  v_given := jsonb_typeof(v_cons) = 'object' and (v_cons -> 'given') = 'true'::jsonb;
  if jsonb_typeof(v_cons -> 'channels') = 'array' and exists (select 1 from jsonb_array_elements(v_cons -> 'channels') c where jsonb_typeof(c) <> 'string' or (c #>> '{}') not in ('phone', 'whatsapp')) then
    perform app.scheduler_error('invalid');   -- the consent can name only the channels we hold: phone and WhatsApp
  end if;
  v_evidence := case v_cons ->> 'method' when 'web_form' then 'web_form' when 'phone_call' then 'verbal' when 'paper' then 'written' else 'other' end::public.evidence_type;   -- truthful: only a real web form is a web form
  v_text := nullif(btrim(coalesce(v_cons ->> 'text', '')), '');
  v_version := nullif(btrim(coalesce(v_cons ->> 'text_version', '')), '');
  v_ext := 'dev:' || left(md5(k.id::text || ':' || p_idem_key), 32);
  v_res := app.lead_intake_core(k.tenant_id, null, v_tag, null, jsonb_build_array(jsonb_build_object(
             'name', p_lead ->> 'name', 'phone', v_phone_in, 'email', v_email, 'message', p_lead ->> 'notes', 'external_id', v_ext, 'received_at', coalesce(v_enq, v_now))), true);
  v_outcome := v_res -> 'outcomes' ->> 0;
  if v_outcome = 'duplicate_item' then   -- a double submit (same words within 10 minutes) or an id seen before: stored once; the program gets the lead that is already there
    select l.id into v_lead from public.contacts c join public.leads l on l.tenant_id = c.tenant_id and l.contact_id = c.id
     where c.tenant_id = k.tenant_id and c.erased_at is null and c.archived_at is null and ((v_phone is not null and c.phone is not null and app.phone_norm(c.phone) = app.phone_norm(v_phone)) or (v_email is not null and lower(c.email) = v_email))
     order by l.created_at desc, l.id limit 1;
    return jsonb_build_object('status', 'duplicate', 'reason', coalesce(v_res -> 'problems' -> 0 ->> 'reason', v_outcome), 'lead', case when v_lead is null then null else app.developer_live_lead_json(k.tenant_id, v_lead) end);
  end if;
  if v_outcome in ('blocked', 'invalid') then
    return jsonb_build_object('status', v_outcome, 'reason', coalesce(v_res -> 'problems' -> 0 ->> 'reason', v_outcome));
  end if;
  select i.lead_id into v_lead from integrations.lead_items i where i.tenant_id = k.tenant_id and i.source_tag = v_tag and i.external_id = v_ext;
  if v_lead is null then
    perform app.scheduler_error('invalid');
  end if;
  select * into v_contact from public.contacts c where c.tenant_id = k.tenant_id and c.id = (select l.contact_id from public.leads l where l.id = v_lead);
  -- the consent the business says it holds: stored with the exact words and when/how/where; a missing or unusable record grants nothing
  if v_given and v_cons_at is not null and (v_text is not null or v_version is not null) and v_contact.id is not null then
    begin
      insert into public.lead_consent_evidence (tenant_id, lead_id, contact_id, source_tag, form_id, leadgen_id, ticked, consent_given_at, ticked_box_text, consent_version, consent_method, consent_language, notice_url)
      values (k.tenant_id, v_lead, v_contact.id, 'developer_api', '0', v_leadgen, true, v_cons_at, left(v_text, 800), v_version, nullif(v_cons ->> 'method', ''), nullif(v_cons ->> 'language', ''), nullif(v_cons ->> 'notice_url', ''));
    exception when check_violation or invalid_text_representation then
      perform app.scheduler_error('invalid');
    end;
    if v_contact.suppressed_at is null and v_contact.erased_at is null then
      v_ref := 'dev_api:' || left(replace(v_lead::text, '-', ''), 12) || '-' || v_leadgen;
      foreach v_channel in array array['phone', 'whatsapp']::public.consent_channel[] loop
        -- consent covers only the channels the business says the person agreed to; none named = the words are kept as evidence and nothing is granted
        continue when not (jsonb_typeof(v_cons -> 'channels') = 'array' and (v_cons -> 'channels') ? v_channel::text);
        v_current := case v_channel when 'phone' then v_contact.phone_consent else v_contact.whatsapp_consent end;
        continue when v_current = 'granted';
        if v_current = 'withdrawn' then
          -- never over a withdrawal: only a consent given AFTER the last withdrawal counts (no withdrawal on record to compare with = nothing is granted)
          select max(ev.created_at) into v_last_w from public.consent_events ev where ev.tenant_id = k.tenant_id and ev.contact_id = v_contact.id and ev.channel = v_channel and ev.event_type = 'withdrawn';
          continue when v_last_w is null or v_cons_at <= v_last_w;
        end if;
        if v_channel = 'phone' then
          update public.contacts set phone_consent = 'granted' where id = v_contact.id;
        else
          update public.contacts set whatsapp_consent = 'granted' where id = v_contact.id;
        end if;
        insert into public.consent_events (tenant_id, contact_id, event_type, channel, basis, evidence_type, evidence_ref, recorded_by)
        values (k.tenant_id, v_contact.id, 'granted', v_channel, 'explicit_consent', v_evidence, v_ref, null);
      end loop;
    end if;
  end if;
  insert into integrations.developer_live_leads (key_id, idem_key, tenant_id, body_sha, lead_id) values (k.id, p_idem_key, k.tenant_id, p_body_sha, v_lead);
  return jsonb_build_object('status', case when v_outcome = 'merged' then 'duplicate' else 'created' end, 'lead', app.developer_live_lead_json(k.tenant_id, v_lead));
end;
$$;
revoke all on function public.developer_live_lead_create(text, text, text, jsonb) from public, anon;
grant execute on function public.developer_live_lead_create(text, text, text, jsonb) to authenticated;

-- ---------------------------------------------------------------------------------------------------------------- 6. reading back: only the leads this workspace's live keys made
create function public.developer_live_lead_get(p_key_hash text, p_lead_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  k public.developer_api_keys;
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  select * into k from public.developer_api_keys x where x.key_hash = p_key_hash and x.revoked_at is null and x.mode = 'live' and 'leads:read' = any (x.scopes);
  if k.id is null or app.developer_live_ok(k.tenant_id) is not null then
    perform app.scheduler_error('deny');
  end if;
  if not exists (select 1 from integrations.developer_live_leads d where d.tenant_id = k.tenant_id and d.lead_id = p_lead_id) then
    return null;
  end if;
  return app.developer_live_lead_json(k.tenant_id, p_lead_id);
end;
$$;
revoke all on function public.developer_live_lead_get(text, uuid) from public, anon;
grant execute on function public.developer_live_lead_get(text, uuid) to authenticated;

create function public.developer_live_leads_list(p_key_hash text, p_updated_since timestamptz, p_after_at timestamptz, p_after_id uuid, p_limit integer) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  k public.developer_api_keys;
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 101 then
    perform app.scheduler_error('invalid');
  end if;
  select * into k from public.developer_api_keys x where x.key_hash = p_key_hash and x.revoked_at is null and x.mode = 'live' and 'leads:read' = any (x.scopes);
  if k.id is null or app.developer_live_ok(k.tenant_id) is not null then
    perform app.scheduler_error('deny');
  end if;
  return coalesce((
    select jsonb_agg(app.developer_live_lead_json(k.tenant_id, r.lead_id) order by r.updated_at, r.lead_id)
      from (select l.id as lead_id, l.updated_at
              from public.leads l
             where l.tenant_id = k.tenant_id and exists (select 1 from integrations.developer_live_leads d where d.tenant_id = k.tenant_id and d.lead_id = l.id)
               and (p_updated_since is null or l.updated_at >= p_updated_since)
               and (p_after_id is null or (l.updated_at, l.id) > (p_after_at, p_after_id))
             order by l.updated_at, l.id limit p_limit) r), '[]'::jsonb);
end;
$$;
revoke all on function public.developer_live_leads_list(text, timestamptz, timestamptz, uuid, integer) from public, anon;
grant execute on function public.developer_live_leads_list(text, timestamptz, timestamptz, uuid, integer) to authenticated;

-- ---------------------------------------------------------------------------------------------------------------- 7. the hourly clean-up also forgets the idempotency rows after 30 days
do $patch$
declare
  v_def text := pg_get_functiondef('public.scheduler_developer_live_purge()'::regprocedure);
  v_old text := E'  delete from integrations.developer_live_refusals where minute < now() - interval ''40 days'';';
  v_new text := E'  delete from integrations.developer_live_leads where created_at < now() - interval ''30 days'';\n  delete from integrations.developer_live_refusals where minute < now() - interval ''40 days'';';
begin
  if position(v_new in v_def) > 0 then
    return;
  end if;
  if position(v_old in v_def) = 0 then
    raise exception 'developer live leads: scheduler_developer_live_purge is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;
