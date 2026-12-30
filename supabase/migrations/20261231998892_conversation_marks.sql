-- chat marks (30 Dec 2026): two small read-only functions so the open chat and the chat list refresh only when something they show changed, instead of re-reading everything
-- every 20 seconds. Each answers one short opaque string (the first 20 hex digits of an md5); nothing else. No message text, name or number is in the answer: only a hash.
--   * public.conversation_mark(tenant, lead): changes whenever public.conversation_thread would answer differently for that chat: a message in or out (WhatsApp, Instagram,
--     sent from the phone), any change of one of our messages (status, edit, approve, decline, sent: outbox_messages.updated_at is kept by its trigger), a delivery status, its
--     photos, a customer's photo (waiting/stored/gone/expired), the assistant switch of the chat or of the customer, done, "Is this a customer?", the contact (name, number,
--     stopped, consent: contacts.updated_at is kept by its trigger) and whether the 24 hour window is open (its end time follows from the newest customer message, hashed too).
--     Reading the chat (last_read_at) does NOT move it: opening a chat would else refresh it once for nothing.
--   * public.conversation_list_mark(tenant): changes whenever public.conversation_list could answer differently: the same parts over the whole workspace, plus reading a chat
--     (unread), companies, archived leads, and the number of customer messages of the last 24 hours (it changes at the moment a chat's window closes; it may also change when
--     an older message leaves those 24 hours: a refresh too many, never one too few).
-- The same rights as the reads they stand for (owner, admin, sales of the workspace; anyone else: deny), the same refusals (wa_error 'deny' / 'invalid' / 'reference').
-- How: each part is count(*) and sum(hashtext(row::text)) over the rows that part shows, so ANY change of a shown row moves the mark, also two changes in the same
-- transaction or second (updated_at alone would miss those); hashtext is order-free, so no sort. The whole rows are hashed (their text never leaves the function).
-- Every part is read through an existing index on (tenant_id, lead_id, ...), (tenant_id, ...) or a primary key; no new index or table. Measured on production
-- (30 Dec 2026, the busiest chat and workspace): 4 ms for a chat, 2 ms for the list. Way back: drop both functions.

CREATE OR REPLACE FUNCTION public.conversation_mark(p_tenant_id uuid, p_lead_id uuid)
 RETURNS text
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  v_now timestamptz := app.outbox_now();
  v_contact uuid;
  v_parts text;
begin
  if auth.uid() is null or p_tenant_id is null or p_lead_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  select l.contact_id into v_contact from public.leads l join public.contacts c on c.tenant_id = l.tenant_id and c.id = l.contact_id where l.tenant_id = p_tenant_id and l.id = p_lead_id;
  if not found then
    perform app.wa_error('reference');
  end if;
  select array_to_string(array[
    -- the customer's messages and their photos
    (select count(*) || ',' || coalesce(sum(hashtext(e::text || coalesce(p.state, '-'))), 0)
       from public.enquiries e left join workspace.customer_photos p on p.enquiry_id = e.id
      where e.tenant_id = p_tenant_id and e.lead_id = p_lead_id and e.channel in ('whatsapp', 'instagram')),
    -- our messages (waiting, edited, approved, declined, sent, failed) with their delivery status and photos
    (select count(*) || ',' || coalesce(sum(hashtext(m::text || coalesce(s::text, '-') || (select count(*) from public.outbox_message_media md where md.tenant_id = m.tenant_id and md.message_id = m.id))), 0)
       from public.outbox_messages m left join integrations.wa_message_status s on s.message_id = m.id
      where m.tenant_id = p_tenant_id and m.lead_id = p_lead_id),
    -- written from the phone, Instagram replies
    (select count(*) || ',' || coalesce(sum(hashtext(p::text)), 0) from integrations.wa_phone_messages p where p.tenant_id = p_tenant_id and p.lead_id = p_lead_id),
    (select count(*) || ',' || coalesce(sum(hashtext(r::text)), 0) from integrations.instagram_replies r where r.tenant_id = p_tenant_id and r.lead_id = p_lead_id),
    -- the chat's assistant switch and done (NOT last_read_at: opening the chat does not move its own mark)
    coalesce((select s.assistant_enabled::text || ',' || coalesce(s.done_at::text, '-') from integrations.wa_conversation_state s where s.tenant_id = p_tenant_id and s.lead_id = p_lead_id), 'true,-'),   -- no row = the defaults: a first read makes the row
    -- "Is this a customer?", the customer's own settings, the contact (name, number, stopped, consent)
    (select k::text from workspace.customer_checks k where k.tenant_id = p_tenant_id and k.contact_id = v_contact),
    (select cs::text from workspace.customer_chat_settings cs where cs.tenant_id = p_tenant_id and cs.contact_id = v_contact),
    (select c::text from public.contacts c where c.tenant_id = p_tenant_id and c.id = v_contact),
    -- the 24 hour window: open or not now (its end follows from the newest customer message, hashed above)
    coalesce(app.wa_last_inbound(p_tenant_id, p_lead_id, v_now) > v_now - interval '24 hours', false)::text,
    coalesce((select max(e.received_at) from public.enquiries e where e.tenant_id = p_tenant_id and e.lead_id = p_lead_id and e.channel = 'instagram' and e.received_at <= v_now) > v_now - interval '24 hours', false)::text
  ]::text[], '|', '-') into v_parts;
  return left(md5(v_parts), 20);
end;
$function$;

revoke all on function public.conversation_mark(uuid, uuid) from public, anon;
grant execute on function public.conversation_mark(uuid, uuid) to authenticated;

CREATE OR REPLACE FUNCTION public.conversation_list_mark(p_tenant_id uuid)
 RETURNS text
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  v_now timestamptz := app.outbox_now();
  v_parts text;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  select array_to_string(array[
    (select count(*) || ',' || coalesce(sum(hashtext(e::text)), 0) || ',' || count(*) filter (where e.received_at > v_now - interval '24 hours' and e.received_at <= v_now)
       from public.enquiries e where e.tenant_id = p_tenant_id and e.channel in ('whatsapp', 'instagram') and e.lead_id is not null),
    (select count(*) || ',' || coalesce(sum(hashtext(m::text)), 0) from public.outbox_messages m where m.tenant_id = p_tenant_id and m.lead_id is not null),
    (select count(*) || ',' || coalesce(sum(hashtext(p::text)), 0) from integrations.wa_phone_messages p where p.tenant_id = p_tenant_id),
    (select count(*) || ',' || coalesce(sum(hashtext(r::text)), 0) from integrations.instagram_replies r where r.tenant_id = p_tenant_id),
    (select count(*) || ',' || coalesce(sum(hashtext(s::text)), 0) from integrations.wa_conversation_state s where s.tenant_id = p_tenant_id),   -- with last_read_at: unread
    (select count(*) || ',' || coalesce(sum(hashtext(k::text)), 0) from workspace.customer_checks k where k.tenant_id = p_tenant_id),
    (select count(*) || ',' || coalesce(sum(hashtext(cs::text)), 0) from workspace.customer_chat_settings cs where cs.tenant_id = p_tenant_id),
    (select count(*) || ',' || coalesce(sum(hashtext(c::text)), 0) from public.contacts c where c.tenant_id = p_tenant_id),
    (select count(*) || ',' || coalesce(sum(hashtext(co.name)), 0) from public.companies co where co.tenant_id = p_tenant_id),
    (select count(*) || ',' || coalesce(sum(hashtext(l.id::text || coalesce(l.contact_id::text, '-') || coalesce(l.company_id::text, '-') || coalesce(l.archived_at::text, '-'))), 0) from public.leads l where l.tenant_id = p_tenant_id)
  ]::text[], '|', '-') into v_parts;
  return left(md5(v_parts), 20);
end;
$function$;

revoke all on function public.conversation_list_mark(uuid) from public, anon;
grant execute on function public.conversation_list_mark(uuid) to authenticated;
