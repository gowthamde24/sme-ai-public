-- chat mark (30 Dec 2026): one small read-only function so the open chat refreshes when something it shows changed, instead of re-reading the whole chat every 20 seconds.
-- public.conversation_mark(tenant, lead) answers one short opaque string (the first 20 hex digits of an md5); nothing else. No message text, name or number is in the answer.
-- It hashes what public.conversation_thread (and the photos it shows, public.conversation_customer_photos) SHOW, not only what is stored:
--   * the customer's messages; a customer photo's SHOWN state ("waiting" becomes "gone" after 5 minutes or while "Is this a customer?" is open, as conversation_customer_photos says);
--   * our messages (waiting, edited, approved, declined, sent, failed) with their delivery status and photos;
--   * messages written from the phone: those of this chat AND those matched to this customer only by the number key (suppression.contact_keys), which can make the chat
--     "needs you" (app.wa_person_on_phone);
--   * Instagram replies with their SHOWN status ("sending" becomes "unknown" after 2 minutes, as conversation_thread says);
--   * the chat's assistant switch and done (not last_read_at: opening the chat does not move its own mark; no row = the defaults), "Is this a customer?", the customer's own
--     settings, the contact (name, number, stopped, consent);
--   * the 24 hour window: the newest inbound moment as app.wa_last_inbound gives it (messages AND lead_touches, so a touch that moves window_expires_at moves the mark) and
--     whether the window is open now; the same for Instagram.
-- NOT covered (the web also refreshes the whole chat every 5 minutes): a held message's hold_reason / goes_at that change only with time, template approval or billing
-- (app.outbox_hold_reason / app.outbox_goes_at), and auto_reply_available (a setting of the running API).
-- How: each part is count(*) and sum(hashtext(...)) over the rows that part shows, so a change of a shown row moves the mark also within the same second or transaction
-- (updated_at alone would miss it); hashtext is order-free, so no sort. Every part reads an existing index on (tenant_id, lead_id, ...), (tenant_id, phone_hmac, ...),
-- (tenant_id, contact_id) or a primary key; no new index or table. Cost grows with the size of the ONE chat (3-5 ms measured for a chat of about 200 messages).
-- The same rights and refusals as conversation_thread (owner, admin, sales of the workspace; wa_error 'deny' / 'reference'). Way back: drop the function.

CREATE OR REPLACE FUNCTION public.conversation_mark(p_tenant_id uuid, p_lead_id uuid)
 RETURNS text
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  v_now timestamptz := app.outbox_now();
  v_contact uuid;
  v_last timestamptz;
  v_parts text;
begin
  if auth.uid() is null or p_tenant_id is null or p_lead_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  select l.contact_id into v_contact from public.leads l join public.contacts c on c.tenant_id = l.tenant_id and c.id = l.contact_id where l.tenant_id = p_tenant_id and l.id = p_lead_id;
  if not found then
    perform app.wa_error('reference');
  end if;
  v_last := app.wa_last_inbound(p_tenant_id, p_lead_id, v_now);
  select array_to_string(array[
    -- the customer's messages and the SHOWN state of their photos (conversation_customer_photos)
    (select count(*) || ',' || coalesce(sum(hashtext(e::text || coalesce(
              case when p.state = 'waiting' and (p.noted_at <= v_now - interval '5 minutes' or app.customer_photo_asks(p.workspace_id, p.enquiry_id)) then 'gone' else p.state end
              || ',' || coalesce(p.width, 0) || 'x' || coalesce(p.height, 0), '-'))), 0)
       from public.enquiries e left join workspace.customer_photos p on p.enquiry_id = e.id
      where e.tenant_id = p_tenant_id and e.lead_id = p_lead_id and e.channel in ('whatsapp', 'instagram')),
    -- our messages with their delivery status and photos
    (select count(*) || ',' || coalesce(sum(hashtext(m::text || coalesce(s::text, '-') || (select count(*) from public.outbox_message_media md where md.tenant_id = m.tenant_id and md.message_id = m.id))), 0)
       from public.outbox_messages m left join integrations.wa_message_status s on s.message_id = m.id
      where m.tenant_id = p_tenant_id and m.lead_id = p_lead_id),
    -- written from the phone in this chat
    (select count(*) || ',' || coalesce(sum(hashtext(p::text)), 0) from integrations.wa_phone_messages p where p.tenant_id = p_tenant_id and p.lead_id = p_lead_id),
    -- written from the phone to this customer's number, matched by the number key only (app.wa_person_on_phone: "needs you")
    (select count(*) || ',' || coalesce(sum(hashtext(p.id::text || p.sent_at::text)), 0)
       from suppression.contact_keys k join integrations.wa_phone_messages p on p.tenant_id = k.tenant_id and p.phone_hmac = k.phone_hmac
      where k.tenant_id = p_tenant_id and k.contact_id = v_contact),
    -- Instagram replies with their SHOWN status (conversation_thread)
    (select count(*) || ',' || coalesce(sum(hashtext(r::text || case when r.status = 'sending' and r.created_at < v_now - interval '2 minutes' then 'unknown' else r.status end)), 0)
       from integrations.instagram_replies r where r.tenant_id = p_tenant_id and r.lead_id = p_lead_id),
    -- the chat's assistant switch and done (no row = the defaults: a first read makes the row)
    coalesce((select s.assistant_enabled::text || ',' || coalesce(s.done_at::text, '-') from integrations.wa_conversation_state s where s.tenant_id = p_tenant_id and s.lead_id = p_lead_id), 'true,-'),
    -- "Is this a customer?", the customer's own settings, the contact
    (select k::text from workspace.customer_checks k where k.tenant_id = p_tenant_id and k.contact_id = v_contact),
    (select cs::text from workspace.customer_chat_settings cs where cs.tenant_id = p_tenant_id and cs.contact_id = v_contact),
    (select c::text from public.contacts c where c.tenant_id = p_tenant_id and c.id = v_contact),
    -- the 24 hour window: its end (newest inbound incl. lead_touches) and whether it is open now; the same for Instagram
    coalesce(v_last::text, '-'),
    coalesce(v_last > v_now - interval '24 hours', false)::text,
    coalesce((select max(e.received_at) from public.enquiries e where e.tenant_id = p_tenant_id and e.lead_id = p_lead_id and e.channel = 'instagram' and e.received_at <= v_now) > v_now - interval '24 hours', false)::text
  ]::text[], '|', '-') into v_parts;
  return left(md5(v_parts), 20);
end;
$function$;

revoke all on function public.conversation_mark(uuid, uuid) from public, anon;
grant execute on function public.conversation_mark(uuid, uuid) to authenticated;
