-- Who wrote each chat message, and the shop phone's messages in the customer's history (23 Dec 2026; WhatsApp coexistence test of 23 Dec, planner's screen findings).
-- Found in the test: the chat showed what the shop typed in its WhatsApp Business phone app (and the owner's own hand-written replies) as "sent by the assistant", because no thread item said who
-- wrote it and the web read "nothing said" as the assistant; and the customer's history had no line for a message typed on the phone, but showed a raw "whatsapp out" line next to every message
-- sent from Stack19 (the lead touch that app.outbox_record_touch writes for a sent message, id md5('outbox-touch:' || message id)).
--
-- What changes:
--   * public.conversation_thread: EVERY item carries `by`, one closed word:
--       'customer'  what the customer wrote (public.enquiries);
--       'assistant' an outbox message the assistant wrote (source 'assistant') whose text no person edited: a draft a person only APPROVED stays 'assistant';
--       'owner'     an outbox message a person typed (source 'owner') or an assistant draft a person EDITED (edited_by set); an Instagram reply sent from Stack19 (source 'owner');
--       'phone'     typed in the shop's own app: the WhatsApp Business phone app (integrations.wa_phone_messages) or the Instagram app (source 'instagram_app');
--       'system'    an outbox message the system wrote (source 'system', e.g. a visit reminder).
--     and every outgoing item carries `by_you` (boolean): true only for 'owner' when the person who typed it (or edited it last) is the caller. No name and no person id is added.
--   * public.conversation_list: each row carries `last_by`, the `by` of the newest outgoing message (outbox, phone app or Instagram reply), null when nothing went out.
--   * public.customer_timeline: a 'message_out' line for each message typed on the shop phone for this lead (target type 'phone_message', detail by 'phone'), read through
--     app.timeline_phone_messages (SECURITY DEFINER: integrations.wa_phone_messages has row level security and no policy; the same roles as the chat: Owner, Admin, Sales);
--     the lead touch that only mirrors a message sent from Stack19 is left out (the message is already its own 'message_out' line); a touch recorded by hand stays, in plain words
--     ("WhatsApp follow-up sent", "Phone reply received") instead of "whatsapp out"; every 'message_out' line of the outbox carries `by` as in the thread.
-- Nothing is stored, no setting, no new error code; the API passes the new keys through (docs/contracts/whatsapp-coexistence.md).
-- Way back: patch public.conversation_thread, public.conversation_list and public.customer_timeline back by replacing each inserted text (v_new) with its anchor (v_old), the same exactly-once way, then
-- drop function app.timeline_phone_messages(uuid, uuid).

-- ------------------------------------------------------------------------------------------------------------------------------ 1. the phone's messages for the history
create function app.timeline_phone_messages(p_tenant_id uuid, p_lead_id uuid)
returns table (id uuid, sent_at timestamptz, body text)
language sql
stable
security definer
set search_path = ''
as $$
  select p.id, p.sent_at, p.body
    from integrations.wa_phone_messages p
   where p.tenant_id = p_tenant_id and p.lead_id = p_lead_id
     and auth.uid() is not null
     and app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[])
$$;
comment on function app.timeline_phone_messages(uuid, uuid) is 'The messages the shop typed in its WhatsApp Business phone app for one lead, for public.customer_timeline (Owner, Admin, Sales; nothing for anyone else).';
revoke all on function app.timeline_phone_messages(uuid, uuid) from public, anon, service_role;
grant execute on function app.timeline_phone_messages(uuid, uuid) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ 2. the thread: who wrote it
do $patch$
declare
  v_sig constant regprocedure := 'public.conversation_thread(uuid,uuid,integer,timestamptz)'::regprocedure;
  v_def text := pg_get_functiondef(v_sig);
  v_pairs constant text[][] := array[
    array[$q$'text', e.body, 'channel', e.channel::text) as j$q$,
          $q$'text', e.body, 'channel', e.channel::text, 'by', 'customer') as j$q$],
    array[$q$'source', m.source, 'channel', 'whatsapp',$q$,
          $q$'source', m.source,
                                'by', case when m.source = 'system' then 'system' when m.source = 'owner' or m.edited_by is not null then 'owner' else 'assistant' end,
                                'by_you', (m.source = 'owner' or m.edited_by is not null) and m.source <> 'system' and coalesce(m.edited_by, m.created_by) = auth.uid(),
                                'channel', 'whatsapp',$q$],
    array[$q$'source', 'phone', 'channel', 'whatsapp',$q$,
          $q$'source', 'phone', 'by', 'phone', 'by_you', false, 'channel', 'whatsapp',$q$],
    array[$q$'reason', r.failure, 'source', r.source, 'channel', 'instagram',$q$,
          $q$'reason', r.failure, 'source', r.source,
                                'by', case when r.source = 'instagram_app' then 'phone' else 'owner' end,
                                'by_you', r.source = 'owner' and r.created_by = auth.uid(),
                                'channel', 'instagram',$q$]];
  i int;
begin
  if position($q$'by_you'$q$ in v_def) > 0 then
    raise exception 'thread by: public.conversation_thread already has by';
  end if;
  for i in 1 .. array_length(v_pairs, 1) loop
    if (length(v_def) - length(replace(v_def, v_pairs[i][1], ''))) / length(v_pairs[i][1]) <> 1 then
      raise exception 'thread by: public.conversation_thread is not the function this migration expects (anchor %)', i;
    end if;
    v_def := replace(v_def, v_pairs[i][1], v_pairs[i][2]);
  end loop;
  execute v_def;
end
$patch$;

-- ------------------------------------------------------------------------------------------------------------------------------ 3. the history: the phone's messages, no mirrored touch
do $patch$
declare
  v_sig constant regprocedure := 'public.customer_timeline(uuid,uuid,timestamptz,integer)'::regprocedure;
  v_def text := pg_get_functiondef(v_sig);
  v_pairs constant text[][] := array[
    array[$q$jsonb_build_object('channel', o.channel, 'status', o.status, 'category', o.category)
      from public.outbox_messages o where o.tenant_id = p_tenant_id and o.lead_id = p_lead_id$q$,
          $q$jsonb_build_object('channel', o.channel, 'status', o.status, 'category', o.category,
                              'by', case when o.source = 'system' then 'system' when o.source = 'owner' or o.edited_by is not null then 'owner' else 'assistant' end)
      from public.outbox_messages o where o.tenant_id = p_tenant_id and o.lead_id = p_lead_id
    union all
    select 'message_out', p.sent_at, left(coalesce(p.body, ''), 200), jsonb_build_object('type', 'phone_message', 'id', p.id),
           jsonb_build_object('channel', 'whatsapp', 'status', 'sent', 'category', null, 'by', 'phone')
      from app.timeline_phone_messages(p_tenant_id, p_lead_id) p$q$],
    array[$q$select 'follow_up', t.occurred_at, t.channel::text || ' ' || t.direction::text,$q$,
          $q$select 'follow_up', t.occurred_at,
           case t.channel::text when 'whatsapp' then 'WhatsApp' when 'sms' then 'SMS' when 'email' then 'Email' when 'phone' then 'Phone' else initcap(t.channel::text) end
             || case when t.direction::text = 'out' then ' follow-up sent' else ' reply received' end,$q$],
    array[$q$from public.lead_touches t where t.tenant_id = p_tenant_id and t.lead_id = p_lead_id$q$,
          $q$from public.lead_touches t where t.tenant_id = p_tenant_id and t.lead_id = p_lead_id
       and not exists (select 1 from public.outbox_messages o2 where o2.tenant_id = t.tenant_id and o2.lead_id = t.lead_id and md5('outbox-touch:' || o2.id::text)::uuid = t.id)$q$]];
  i int;
begin
  if position('app.timeline_phone_messages' in v_def) > 0 then
    raise exception 'phone history: public.customer_timeline already reads the phone messages';
  end if;
  for i in 1 .. array_length(v_pairs, 1) loop
    if (length(v_def) - length(replace(v_def, v_pairs[i][1], ''))) / length(v_pairs[i][1]) <> 1 then
      raise exception 'phone history: public.customer_timeline is not the function this migration expects (anchor %)', i;
    end if;
    v_def := replace(v_def, v_pairs[i][1], v_pairs[i][2]);
  end loop;
  execute v_def;
end
$patch$;

-- ------------------------------------------------------------------------------------------------------------------------------ 4. the chat list: who sent the newest message out
do $patch$
declare
  v_sig constant regprocedure := 'public.conversation_list(uuid,integer,timestamptz)'::regprocedure;
  v_def text := pg_get_functiondef(v_sig);
  v_pairs constant text[][] := array[
    array[$q$select o.last_out, o.body, o.channel from ($q$,
          $q$select o.last_out, o.body, o.channel, o.by_word from ($q$],
    array[$q$(select coalesce(m.sent_at, m.created_at) as last_out, m.body, 'whatsapp' as channel, m.id from public.outbox_messages m$q$,
          $q$(select coalesce(m.sent_at, m.created_at) as last_out, m.body, 'whatsapp' as channel, m.id,
                                         case when m.source = 'system' then 'system' when m.source = 'owner' or m.edited_by is not null then 'owner' else 'assistant' end as by_word
                                    from public.outbox_messages m$q$],
    array[$q$(select p.sent_at, coalesce(p.body, '[message deleted]'), 'whatsapp', p.id from integrations.wa_phone_messages p$q$,
          $q$(select p.sent_at, coalesce(p.body, '[message deleted]'), 'whatsapp', p.id, 'phone' from integrations.wa_phone_messages p$q$],
    array[$q$(select coalesce(r.sent_at, r.created_at), r.body, 'instagram', r.id from integrations.instagram_replies r$q$,
          $q$(select coalesce(r.sent_at, r.created_at), r.body, 'instagram', r.id, case when r.source = 'instagram_app' then 'phone' else 'owner' end from integrations.instagram_replies r$q$],
    array[$q$coalesce(li.channel, lo.channel) as channel,$q$,
          $q$coalesce(li.channel, lo.channel) as channel, lo.by_word as last_by,$q$],
    array[$q$'channel', z.channel,$q$,
          $q$'channel', z.channel, 'last_by', z.last_by,$q$]];
  i int;
begin
  if position('last_by' in v_def) > 0 then
    raise exception 'chat list by: public.conversation_list already has last_by';
  end if;
  for i in 1 .. array_length(v_pairs, 1) loop
    if (length(v_def) - length(replace(v_def, v_pairs[i][1], ''))) / length(v_pairs[i][1]) <> 1 then
      raise exception 'chat list by: public.conversation_list is not the function this migration expects (anchor %)', i;
    end if;
    v_def := replace(v_def, v_pairs[i][1], v_pairs[i][2]);
  end loop;
  execute v_def;
end
$patch$;
