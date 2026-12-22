-- Campaigns: a person who was IMPORTED first and later REALLY ASKED can be selected by the source they asked through (22 Dec 2026, staging test call 2). A lead keeps the source it was made with (crm_import, a pasted
-- list, an Excel upload); a later website-form, lead-ad or portal enquiry from the same person is recorded as a lead ARRIVAL ("again", with its own source tag) on that same lead, and the call gate already counts it as the
-- proof of request (app.call_back_proof and app.digital_enquiry_age_days read public.lead_arrivals kind first/again). public.outreach_batch_plan chose by leads.source only, so "Website form" never found such a person.
-- Now a lead is found by its own source OR by an arrival of kind first/again with that source tag (since: the arrival's time). Nothing else changes:
--   * the lead's source is NOT rewritten;
--   * a crm_import (or any imported) lead with no such arrival stays unselectable by an enquiry source, as before;
--   * a person is still counted once (array_agg(distinct contact_id)), and every per-person check of the plan (consent, stop list, phone, duplicates) runs as before.
-- A PATCH of the live definition (production and staging read 22 Dec: md5 c3fb0af310d41207c8a22fa03fd9a28d), not a copy: it stops if the filter is not there exactly once. Way back: the reverse replace.
do $patch$
declare
  v_def text := pg_get_functiondef('public.outreach_batch_plan(uuid, jsonb)'::regprocedure);
  v_old text := $q$     where l.tenant_id = p_tenant_id and l.contact_id is not null and l.archived_at is null and l.source = (v_who -> 'source' ->> 'source')
       and (v_who -> 'source' ->> 'status' is null or l.status::text = (v_who -> 'source' ->> 'status'))
       and (v_who -> 'source' ->> 'since' is null or l.created_at >= (v_who -> 'source' ->> 'since')::date);$q$;
  v_new text := $q$     where l.tenant_id = p_tenant_id and l.contact_id is not null and l.archived_at is null
       and (v_who -> 'source' ->> 'status' is null or l.status::text = (v_who -> 'source' ->> 'status'))
       and (   (l.source = (v_who -> 'source' ->> 'source') and (v_who -> 'source' ->> 'since' is null or l.created_at >= (v_who -> 'source' ->> 'since')::date))
            -- imported first, asked later: an arrival through this source on the same lead (the gate's own proof of request)
            or exists (select 1 from public.lead_arrivals a
                        where a.tenant_id = p_tenant_id and a.lead_id = l.id and a.kind in ('first', 'again') and a.source_tag = (v_who -> 'source' ->> 'source')
                          and (v_who -> 'source' ->> 'since' is null or a.received_at >= (v_who -> 'source' ->> 'since')::date)));$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'outreach_batch_plan has changed: the proven-enquiry patch no longer fits';
  end if;
  if position('public.lead_arrivals' in v_def) > 0 then
    raise exception 'outreach_batch_plan already reads lead arrivals: look before patching';
  end if;
  execute replace(v_def, v_old, v_new);
end;
$patch$;
