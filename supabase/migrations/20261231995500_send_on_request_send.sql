-- Send on request, the sending side for PHOTOS and the CATALOGUE (2 Dec 2026; docs/contracts/send-on-request.md; plan reports/send-on-request-wiring-plan-1dec.md). Two functions for the worker's scheduler account:
--   * scheduler_send_on_request_items(tenant): the workspace's ACTIVE catalogue items that have photos, with the ids of at most four photos each (never a path): what the application matches a customer's words against;
--   * scheduler_send_on_request_submit(enquiry, kind, text, language, gloss, photo ids): puts ONE message with those photos into the outbox as the reply to that WhatsApp message, under every rule of the outbox
--     (consent, STOP, the 24-hour window, limits, content flags), once per message (it takes the place of the model's reply). Every photo must belong to an active item of THAT workspace; one to four photos.
-- Nothing here decides WHAT to send or WHETHER it may be sent: that is the gate in the application (app/send_on_request/gate.py) and the Owner's switches.
create function public.scheduler_send_on_request_items(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return coalesce((
    select jsonb_agg(jsonb_build_object('item_id', x.id, 'name', x.name, 'fabric', x.fabric, 'colours', to_jsonb(x.colours), 'occasions', to_jsonb(x.occasions), 'photos', x.photos) order by x.updated_at desc, x.id)
      from (select i.id, i.name, i.fabric, i.colours, i.occasions, i.updated_at,
                   (select jsonb_agg(p.id order by p.position) from (select q.id, q.position from public.catalogue_photos q where q.tenant_id = i.tenant_id and q.item_id = i.id and q.removed_at is null order by q.position limit 4) p) as photos
              from public.catalogue_items i
             where i.tenant_id = p_tenant_id and i.active and exists (select 1 from public.catalogue_photos z where z.tenant_id = i.tenant_id and z.item_id = i.id and z.removed_at is null)
             order by i.updated_at desc, i.id limit 300) x), '[]'::jsonb);
end;
$$;
revoke all on function public.scheduler_send_on_request_items(uuid) from public, anon;
grant execute on function public.scheduler_send_on_request_items(uuid) to authenticated;

create function public.scheduler_send_on_request_submit(p_enquiry_id uuid, p_kind text, p_text text, p_language text, p_gloss_en text, p_photo_ids uuid[]) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_now timestamptz := app.outbox_now();
  e     public.enquiries;
  v_msg uuid;
  v_row jsonb;
  v_ok  integer;
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_enquiry_id is null or p_text is null or p_language is null or p_kind is null or p_kind not in ('photos', 'catalogue') or p_photo_ids is null or cardinality(p_photo_ids) not between 1 and 4
     or p_language not in ('en', 'te', 'hi', 'kn', 'ta', 'ml', 'mr') or char_length(p_text) > 600
     or cardinality(p_photo_ids) <> (select count(distinct x) from unnest(p_photo_ids) x) then
    perform app.scheduler_error('invalid');
  end if;
  select * into e from public.enquiries x where x.id = p_enquiry_id and x.channel = 'whatsapp';
  if not found or not exists (select 1 from workspace.auto_reply a where a.workspace_id = e.tenant_id and a.enabled)
     or exists (select 1 from workspace.auto_reply_done d where d.enquiry_id = e.id)
     or exists (select 1 from integrations.wa_conversation_state cs where cs.tenant_id = e.tenant_id and cs.lead_id = e.lead_id and not cs.assistant_enabled)
     or e.received_at <= v_now - interval '24 hours' then
    return jsonb_build_object('outcome', 'not_pending');
  end if;
  select count(*) into v_ok from public.catalogue_photos p join public.catalogue_items i on i.tenant_id = p.tenant_id and i.id = p.item_id
   where p.tenant_id = e.tenant_id and p.id = any (p_photo_ids) and p.removed_at is null and i.active;
  if v_ok <> cardinality(p_photo_ids) then
    perform app.scheduler_error('invalid');
  end if;
  v_msg := md5('send-on-request:' || e.id::text)::uuid;
  begin
    v_row := app.outbox_submit_core(auth.uid(), v_msg, e.tenant_id, e.lead_id, 'whatsapp', p_text, p_language, 'reply_to_inbound', 'assistant', false, false, p_photo_ids, false, nullif(btrim(coalesce(p_gloss_en, '')), ''));
  exception when others then
    -- a refusal NEVER marks the enquiry done: the usual reply path stays open (2 Dec review: a silent skip left the customer with no reply)
    return jsonb_build_object('outcome', 'refused', 'sqlstate', sqlstate);
  end;
  insert into workspace.auto_reply_done (enquiry_id, workspace_id, result, note, outbox_message_id)
  values (e.id, e.tenant_id, case when v_row ->> 'status' = 'needs_approval' then 'held_for_owner' else 'answered' end, v_row ->> 'reason', v_msg);
  return jsonb_build_object('outcome', 'submitted', 'message', v_row);
end;
$$;
revoke all on function public.scheduler_send_on_request_submit(uuid, text, text, text, text, uuid[]) from public, anon;
grant execute on function public.scheduler_send_on_request_submit(uuid, text, text, text, text, uuid[]) to authenticated;
