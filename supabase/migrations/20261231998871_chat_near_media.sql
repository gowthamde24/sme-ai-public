-- A price question next to a photo (29 Dec 2026, planner's decision before the automatic WhatsApp replies are switched on): "price?" as the caption of a photo, as a reply to one, or soon after
-- one in the same chat is about THAT piece, never about a list range. The pending answer of the automatic reply now says so with one boolean, `near_media`, and the reply code (app/autoreply)
-- holds such a price question for a person. The worker that runs today does not know the key and ignores it (it reads the items as dictionaries): nothing changes for it.
--
-- A. public.enquiries.media_kind: 'image' or 'video' when the customer's message was one (with or without a caption); null for everything else and for every older row. Written by the two
--    WhatsApp intake functions, which already get the kind from the API (p_kind); nothing else writes it.
-- B. app.chat_near_media(tenant, lead, at): a photo or video in this chat within the 24 hours up to that message, from either side: the customer's (media_kind, or the "[image]" / "[video]"
--    body of one without a caption, as the intake has always written it), ours (an outbox message with photos), or the shop's own phone (integrations.wa_phone_messages of that kind).
--    24 hours, and not "since the shop's last text": a shop often writes a line after its photos ("these are new"), and the customer's "price?" is still about them. More waits for a person;
--    nothing is told wrongly.
-- C. public.scheduler_auto_reply_pending: the key `near_media` on each item. Patched in place, as 998852 does: every replaced text must stand exactly once, or the migration stops.

-- ------------------------------------------------------------------------------------------------------------------------------ A. what kind the customer's message was
alter table public.enquiries add column media_kind text check (media_kind in ('image', 'video'));
comment on column public.enquiries.media_kind is 'The customer''s WhatsApp message was a photo or a video (with or without a caption); null otherwise and for rows before 998871.';

-- ------------------------------------------------------------------------------------------------------------------------------ B. a photo or video near this message
create function app.chat_near_media(p_tenant uuid, p_lead uuid, p_at timestamptz) returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select p_tenant is not null and p_lead is not null and p_at is not null and (
    exists (select 1 from public.enquiries e
             where e.tenant_id = p_tenant and e.lead_id = p_lead and e.channel = 'whatsapp' and e.received_at between p_at - interval '24 hours' and p_at
               and (e.media_kind is not null or e.body in ('[image]', '[video]')))
    or exists (select 1 from public.outbox_messages m join public.outbox_message_media d on d.tenant_id = m.tenant_id and d.message_id = m.id
                where m.tenant_id = p_tenant and m.lead_id = p_lead and m.created_at between p_at - interval '24 hours' and p_at)
    or exists (select 1 from integrations.wa_phone_messages w
                where w.tenant_id = p_tenant and w.lead_id = p_lead and w.kind in ('image', 'video') and w.sent_at between p_at - interval '24 hours' and p_at))
$$;
revoke all on function app.chat_near_media(uuid, uuid, timestamptz) from public, anon, authenticated, service_role;
comment on function app.chat_near_media(uuid, uuid, timestamptz) is 'A photo or video in this chat within the 24 hours up to p_at, from the customer, from us or from the shop''s phone (998871): a price question there is about that piece.';

-- ------------------------------------------------------------------------------------------------------------------------------ C. the intake writes the kind, the pending answer says it
do $patch$
declare
  v_def  text;
  v_pair text[];
  r      record;
begin
  for r in select * from (values
    ((select p.oid::regprocedure from pg_proc p where p.pronamespace = 'public'::regnamespace and p.proname = 'wa_ingest_inbound'), array[
      array[$a$insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via) values (v_enq, a.tenant_id, v_lead, 'whatsapp', v_at, left(v_body, 4096), 'agent');$a$,
            $b$insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via, media_kind) values (v_enq, a.tenant_id, v_lead, 'whatsapp', v_at, left(v_body, 4096), 'agent', case when p_kind in ('image', 'video') then p_kind end);   -- 998871$b$]]),
    ((select p.oid::regprocedure from pg_proc p where p.pronamespace = 'public'::regnamespace and p.proname = 'wa_ingest_inbound_user'), array[
      array[$a$insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via) values (v_enq, a.tenant_id, v_lead, 'whatsapp', v_at, left(v_body, 4096), 'agent');$a$,
            $b$insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via, media_kind) values (v_enq, a.tenant_id, v_lead, 'whatsapp', v_at, left(v_body, 4096), 'agent', case when p_kind in ('image', 'video') then p_kind end);   -- 998871$b$]]),
    ('public.scheduler_auto_reply_pending(integer)'::regprocedure, array[
      array[$a$'enquiry_id', r.enquiry_id, 'tenant_id', r.tenant_id,$a$,
            $b$'enquiry_id', r.enquiry_id, 'near_media', app.chat_near_media(r.tenant_id, r.lead_id, r.received_at), 'tenant_id', r.tenant_id,$b$]])
  ) as x(fn, pairs) loop
    if r.fn is null then
      raise exception 'chat near media: a function this migration patches is missing';
    end if;
    v_def := pg_get_functiondef(r.fn);
    foreach v_pair slice 1 in array r.pairs loop
      if (length(v_def) - length(replace(v_def, v_pair[1], ''))) / length(v_pair[1]) <> 1 then
        raise exception 'chat near media: % is not the function this migration expects: %', r.fn, left(v_pair[1], 60);
      end if;
      v_def := replace(v_def, v_pair[1], v_pair[2]);
    end loop;
    execute v_def;
  end loop;
end;
$patch$;

