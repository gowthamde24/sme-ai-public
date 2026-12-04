-- A lead made BY A PERSON cannot carry a live source word (connectors v2, 5 Dec 2026; import audit gap 7b, the planner's decision of the same day).
-- The call-back proof (app.call_back_proof, app.digital_enquiry_age_days) counts a lead whose source is website_form, meta_lead_ads, indiamart, a portal ... as "the person enquired in writing". A Sales
-- member (or any signed-in client) may insert and update leads.source directly (column grants of the CRM core), so a lead typed in by hand as "website_form" would give its person that proof.
-- Only the live doors write those words, and they do it inside SECURITY DEFINER functions (the function's owner is the current role there). A statement run by the signed-in or anonymous ROLE
-- itself (a direct write through the API's REST door) is refused when it sets such a word. Writes by the database's own roles (the migrations, the tests, the definer functions) are untouched;
-- a row that already has a live word can still be edited in its other columns (the guard looks at the source only when it is being set or changed).
create function app.leads_live_source_guard() returns trigger
language plpgsql
set search_path = ''
as $$
begin
  if current_user in ('authenticated', 'anon') and new.source is not null
     and (tg_op = 'INSERT' or new.source is distinct from old.source)
     and regexp_replace(lower(btrim(new.source)), '(^[^a-z0-9]+|[^a-z0-9]+$)', '', 'g') ~ '^[a-z0-9]+([^a-z0-9]+[a-z0-9]+)*$'
     and regexp_replace(regexp_replace(lower(btrim(new.source)), '[^a-z0-9]+', '_', 'g'), '(^_+|_+$)', '', 'g') = any (array[
           'website_form', 'meta_lead_ads', 'google_ads', 'indiamart', 'justdial', '99acres', 'magicbricks', 'housing', 'sulekha', 'tradeindia', 'email_forward', 'click_to_whatsapp',
           'whatsapp', 'webhook', 'missed_calls', 'lead_finder', 'instagram_dm']) then
    raise exception 'a lead source of the live doors cannot be set by hand' using errcode = '22023';
  end if;
  return new;
end;
$$;
revoke all on function app.leads_live_source_guard() from public, anon, authenticated;

create trigger leads_live_source_guard before insert or update of source on public.leads for each row execute function app.leads_live_source_guard();
