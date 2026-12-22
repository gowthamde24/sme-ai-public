-- 21 Dec 2026, found while the Meta review was recorded on staging:
--   1. The lead page could not show the person's permission to be contacted: the ledger and the form's words were stored, but no screen could read them. public.lead_consent_read answers one lead:
--      phone and WhatsApp (granted, withdrawn or unknown), when and how it was given, and the words the person ticked. SECURITY INVOKER: it reads with the caller's own rights (row security of
--      leads, contacts, consent_events and lead_consent_evidence), so nobody sees more than they could already read. An erased person answers only "unknown".
--   2. "Test it" said "Added 2 leads" after ONE new lead: public.meta_leads_fetch_outcome counted every lead fetched in the last 24 hours. It now counts the leads of the LATEST press (one press stores
--      its leads in one transaction, so they share their queued_at). public.meta_leads_fetch_outcome_since counts the leads queued since a given moment: the press itself asks for its own.
-- Additive (one new function, one function with a new body and the same answer shape, one new function). Way back: drop the two new functions; meta_leads_fetch_outcome as in 20261231996800.

create function public.lead_consent_read(p_tenant_id uuid, p_lead_id uuid) returns jsonb
language sql
stable
security invoker
set search_path = ''
as $$
  with l as (
    select l.id, l.contact_id from public.leads l where l.tenant_id = p_tenant_id and l.id = p_lead_id
  ), k as (
    select c.id, c.phone_consent, c.whatsapp_consent, c.erased_at from public.contacts c join l on c.id = l.contact_id where c.tenant_id = p_tenant_id
  ), g as (   -- the latest grant or withdrawal on phone or WhatsApp
    select e.event_type, e.evidence_type, e.evidence_ref, e.created_at from public.consent_events e join k on e.contact_id = k.id
     where e.tenant_id = p_tenant_id and e.channel in ('phone', 'whatsapp') and e.event_type in ('granted', 'withdrawn')
     order by e.created_at desc limit 1
  ), w as (   -- the words of THIS lead's form that the person agreed to
    select v.source_tag,
           case when v.source_tag = 'meta_lead_ads' then v.ticked_box_text else coalesce(v.ticked_box_text, v.disclaimer_text) end as words,
           coalesce(v.consent_given_at, v.recorded_at) as at
      from public.lead_consent_evidence v join l on v.lead_id = l.id
     where v.tenant_id = p_tenant_id and (v.ticked is true or v.consent_given_at is not null)
     order by v.recorded_at desc limit 1
  )
  select case
    when not exists (select 1 from l) then null
    when not exists (select 1 from k) or (select erased_at from k) is not null then
      jsonb_build_object('phone', 'unknown', 'whatsapp', 'unknown', 'changed_at', null, 'via', null, 'words', null)
    else jsonb_build_object(
      'phone', (select phone_consent from k), 'whatsapp', (select whatsapp_consent from k),
      'changed_at', (select created_at from g),
      'via', case
        when (select evidence_ref from g) like 'meta_form:%' or (select source_tag from w) = 'meta_lead_ads' then 'facebook_form'
        when (select evidence_type from g) = 'web_form' or (select source_tag from w) in ('website_form', 'webhook', 'developer_api') then 'website_form'
        when (select evidence_type from g) = 'verbal' then 'call'
        when (select evidence_type from g) = 'written' then 'written'
        when (select evidence_type from g) = 'imported' then 'import'
        when (select evidence_type from g) = 'email_reply' then 'email'
        when exists (select 1 from g) then 'other'
        else null end,
      'words', case when (select phone_consent from k) = 'granted' or (select whatsapp_consent from k) = 'granted' then (select words from w) end)
  end
$$;
revoke all on function public.lead_consent_read(uuid, uuid) from public, anon;
grant execute on function public.lead_consent_read(uuid, uuid) to authenticated;
comment on function public.lead_consent_read(uuid, uuid) is 'The permission to contact of one lead, read with the caller''s own rights; null when the lead is not visible to the caller.';

create or replace function public.meta_leads_fetch_outcome(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_last timestamptz;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.meta_leads_error('deny');
  end if;
  select max(i.queued_at) into v_last from integrations.meta_lead_inbox i where i.tenant_id = p_tenant_id and i.fetched and i.queued_at >= app.outbox_now() - interval '24 hours';
  return app.meta_leads_fetch_counts(p_tenant_id, v_last, v_last);
end;
$$;

create function app.meta_leads_fetch_counts(p_tenant_id uuid, p_from timestamptz, p_to timestamptz) returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  select jsonb_build_object(
    'queued', count(*),
    'pending', count(*) filter (where i.status = 'waiting'),
    'stored', count(*) filter (where i.status = 'done'),
    'skipped', jsonb_build_object(
      'no_contact', count(*) filter (where i.status in ('dropped', 'failed') and i.last_reason = 'no_contact'),
      'invalid', count(*) filter (where i.status in ('dropped', 'failed') and i.last_reason = 'invalid'),
      'other', count(*) filter (where i.status in ('dropped', 'failed') and coalesce(i.last_reason, '') not in ('no_contact', 'invalid'))))
    from integrations.meta_lead_inbox i
   where i.tenant_id = p_tenant_id and i.fetched and p_from is not null and i.queued_at >= p_from and (p_to is null or i.queued_at <= p_to)
$$;
revoke all on function app.meta_leads_fetch_counts(uuid, timestamptz, timestamptz) from public, anon, authenticated, service_role;

create function public.meta_leads_fetch_outcome_since(p_tenant_id uuid, p_since timestamptz) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.meta_leads_error('deny');
  end if;
  if p_since is null or p_since < app.outbox_now() - interval '24 hours' then
    perform app.meta_leads_error('invalid');
  end if;
  return app.meta_leads_fetch_counts(p_tenant_id, p_since, null);
end;
$$;
revoke all on function public.meta_leads_fetch_outcome_since(uuid, timestamptz) from public, anon;
grant execute on function public.meta_leads_fetch_outcome_since(uuid, timestamptz) to authenticated;
