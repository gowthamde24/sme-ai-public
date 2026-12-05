-- The Owner and the Admins may write a live source word on a lead (connectors v2, 5 Dec 2026; found by CI the same day).
-- 997710 refused every direct write of a live word by the signed-in role. The owner-run IndiaMART pull (POST /connectors/indiamart/pull) writes the lead's source "IndiaMART" with the Owner's own
-- token, and it is a REAL pull from IndiaMART's API. The threat 997710 answers is a Sales member (or anyone below the Owner) typing the word to fake "the person enquired"; an Owner or an Admin
-- of the workspace is the business itself. The guard now refuses the signed-in and anonymous roles unless they are an Owner or an Admin of the lead's workspace.
create or replace function app.leads_live_source_guard() returns trigger
language plpgsql
set search_path = ''
as $$
begin
  if current_user in ('authenticated', 'anon') and new.source is not null
     and (tg_op = 'INSERT' or new.source is distinct from old.source)
     and regexp_replace(regexp_replace(lower(btrim(new.source)), '[^a-z0-9]+', '_', 'g'), '(^_+|_+$)', '', 'g') = any (array[
           'website_form', 'meta_lead_ads', 'google_ads', 'indiamart', 'justdial', '99acres', 'magicbricks', 'housing', 'sulekha', 'tradeindia', 'email_forward', 'click_to_whatsapp',
           'whatsapp', 'webhook', 'missed_calls', 'lead_finder', 'instagram_dm'])
     and not app.has_tenant_role(new.tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'a lead source of the live doors cannot be set by hand' using errcode = '22023';
  end if;
  return new;
end;
$$;
