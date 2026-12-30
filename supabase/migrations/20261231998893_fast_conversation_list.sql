-- fast list (30 Dec 2026): public.conversation_list finds the page's chats FIRST, then builds the full row for those only. Before, it built the row of EVERY lead of the
-- workspace (the newest enquiry, the newest outbound of three sources, wa_last_ask, customer_assistant_off, outbox_goes_at / hold_reason, the customer check, a waiting
-- approval: per lead) and only then sorted and cut: 0.7-1.3 s for a workspace of 5,000 chats and 100,000 messages, measured locally.
-- Now: step 1, one grouped pass over the four message sources gives each lead's last_at with EXACTLY the expression the body uses (enquiries whatsapp/instagram
-- received_at; outbox_messages sent/queued/needs_approval at coalesce(sent_at, created_at); wa_phone_messages sent_at; instagram_replies not failed at
-- coalesce(sent_at, created_at)), joined to leads not archived and contacts not erased, p_before applied to that last_at, ordered by (last_at desc, lead_id) and cut
-- to p_limit. Step 2, the body as it was, plus "and l.id = any (v_top)". The same rows in the same order with the same keys and values (pgTAP 527 compares the old
-- body with the new one); the same signature, security mode, search_path, owner and grants (re-stated below as they are on production).
-- Measured: about 10 to 30 times faster, depending on data (locally 5,000 chats / 99,500 messages: first page 29-35 ms, was 0.97-1.1 s; the review measured 228 ms -> 21 ms).
-- A workspace of 50 chats stays as before (4.3 ms; step 1 runs as a one-shot query, planned for the workspace asked for). Known and accepted: 70 chats with 80,000 messages
-- 45 -> 59 ms. Step 1 grows with the workspace's chat messages: at about 1M messages an index-first version (new (tenant_id, shown time) indexes) would be the next step.
-- Way back: re-create the function as it was before this file; its body is docs/releases/rollback-998893-fast-conversation-list.sql (also copied verbatim into
-- supabase/tests/database/527_fast_conversation_list.test.sql as fastlist.conversation_list_old).

-- patched-in-place-ok: public.conversation_list (started from its LIVE definition read on production on 30 Dec 2026, md5(prosrc) 99672d35432a25fc9b4d247f701f15aa; the only changes are the v_top step and its use)

-- the function must still be exactly the body this file started from: stop otherwise (a change made since would be overwritten)
do $$
begin
  if (select md5(prosrc) from pg_proc where oid = 'public.conversation_list(uuid,integer,timestamptz)'::regprocedure) is distinct from '99672d35432a25fc9b4d247f701f15aa' then
    raise exception '20261231998893: public.conversation_list is not the body this migration started from (md5 99672d35...): stopping';
  end if;
end $$;

CREATE OR REPLACE FUNCTION public.conversation_list(p_tenant_id uuid, p_limit integer DEFAULT 50, p_before timestamp with time zone DEFAULT NULL::timestamp with time zone)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  v_now timestamptz := app.outbox_now();
  v_top uuid[];
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 100 then
    perform app.wa_error('invalid');
  end if;
  -- the newest p_limit chats first (one grouped pass over the four message sources, last_at exactly as below), then the per-chat work for those only. Run as a one-shot
  -- query (EXECUTE) so it is planned for THIS workspace: a cached generic plan read the whole tables for a small workspace (14 ms instead of 4, measured locally).
  execute $q$
  select coalesce(array_agg(t.lead_id), '{}') from (
    select x.lead_id from (
      select y.lead_id, max(y.at) as last_at from (
        select e.lead_id, e.received_at as at from public.enquiries e where e.tenant_id = $1 and e.channel in ('whatsapp', 'instagram') and e.lead_id is not null
        union all
        select m.lead_id, coalesce(m.sent_at, m.created_at) from public.outbox_messages m where m.tenant_id = $1 and m.lead_id is not null and m.status in ('sent', 'queued', 'needs_approval')
        union all
        select p.lead_id, p.sent_at from integrations.wa_phone_messages p where p.tenant_id = $1 and p.lead_id is not null
        union all
        select r.lead_id, coalesce(r.sent_at, r.created_at) from integrations.instagram_replies r where r.tenant_id = $1 and r.status <> 'failed'
      ) y group by y.lead_id
    ) x
    join public.leads l on l.tenant_id = $1 and l.id = x.lead_id and l.archived_at is null
    join public.contacts c on c.tenant_id = l.tenant_id and c.id = l.contact_id and c.erased_at is null
    where $2 is null or x.last_at < $2
    order by x.last_at desc, x.lead_id
    limit $3) t
  $q$ into v_top using p_tenant_id, p_before, p_limit;
  return coalesce((
    select jsonb_agg(x.j order by x.last_at desc, x.lead_id) from (
      select z.lead_id, z.last_at,
             jsonb_build_object(
               'lead_id', z.lead_id, 'contact_id', z.contact_id, 'name', z.name, 'company', z.company, 'phone', z.phone, 'last_at', z.last_at, 'last_direction', z.last_dir,
               'preview', left(z.preview, 120), 'last_inbound_at', z.last_in, 'window_open', coalesce(z.last_in > v_now - interval '24 hours', false),
               'window_expires_at', case when z.last_in > v_now - interval '24 hours' then z.last_in + interval '24 hours' end,
               'unread', z.ask_in is not null and z.ask_in > coalesce(greatest(z.read_at, (select max(p.sent_at) from integrations.wa_phone_messages p where p.tenant_id = p_tenant_id and p.lead_id = z.lead_id)), '-infinity'::timestamptz), 'stopped', z.suppressed,
               'channel', z.channel, 'last_by', z.last_by, 'reply_state', z.reply_state, 'goes_at', z.goes_at, 'hold_reason', z.hold_reason, 'last_kind', case when z.preview = '[message deleted]' then 'deleted' end,
               'customer_check', (select k.state from workspace.customer_checks k where k.tenant_id = p_tenant_id and k.contact_id = z.contact_id),
               'assistant_enabled', z.channel <> 'instagram' and z.assistant_enabled,
               'handled_by', case
                 when z.done_at is not null and z.done_at >= coalesce(greatest(z.ask_in, z.last_out), z.last_at) then 'done'
                 when z.channel = 'instagram' then case when z.asks then 'needs_you' else 'done' end   -- the assistant sends nothing on Instagram
                 when exists (select 1 from public.outbox_messages w where w.tenant_id = p_tenant_id and w.lead_id = z.lead_id and w.status = 'needs_approval') then 'needs_you'
                 when z.asks and app.wa_person_on_phone(p_tenant_id, z.lead_id, z.last_in - interval '4 hours') then 'needs_you'
                 when not z.assistant_enabled and z.asks then 'needs_you'
                 when not z.assistant_enabled then 'done'
                 else 'assistant' end) as j
        from (
          select l.id as lead_id, c.id as contact_id, c.full_name as name, co.name as company, c.phone, c.suppressed_at is not null as suppressed,
                 li.last_in, lo.last_out, st.last_read_at as read_at, coalesce(st.assistant_enabled, true) and not app.customer_assistant_off(l.tenant_id, l.id) as assistant_enabled, st.done_at,
                 greatest(li.last_in, lo.last_out) as last_at,
                 coalesce(li.channel, lo.channel) as channel, lo.by_word as last_by, lo.goes_at, lo.hold_reason,
                 case lo.state when 'sent' then 'sent' when 'needs_approval' then 'waiting_approval' when 'queued' then case when lo.goes_at is not null then 'waiting_morning' else 'waiting' end end as reply_state,
                 ak.ask_in, ak.ask_in is not null and (lo.last_out is null or ak.ask_in > lo.last_out) as asks,
                 case when li.last_in is not null and (lo.last_out is null or li.last_in > lo.last_out) then 'in' else 'out' end as last_dir,
                 case when li.last_in is not null and (lo.last_out is null or li.last_in > lo.last_out) then case when li.channel = 'whatsapp' and li.body = '[revoke]' then '[message deleted]' else li.body end else lo.body end as preview
            from public.leads l
            join public.contacts c on c.tenant_id = l.tenant_id and c.id = l.contact_id
            left join public.companies co on co.tenant_id = l.tenant_id and co.id = l.company_id
            left join integrations.wa_conversation_state st on st.tenant_id = l.tenant_id and st.lead_id = l.id
            left join lateral (select e.received_at as last_in, e.body, e.channel::text as channel from public.enquiries e
                                where e.tenant_id = l.tenant_id and e.lead_id = l.id and e.channel in ('whatsapp', 'instagram')
                                order by e.received_at desc, e.id desc limit 1) li on true
            left join lateral (select app.wa_last_ask(l.tenant_id, l.id, li.last_in) as ask_in) ak on true
            left join lateral (select o.last_out, o.body, o.channel, o.by_word, o.state, o.goes_at, o.hold_reason from (
                                 (select coalesce(m.sent_at, m.created_at) as last_out, m.body, 'whatsapp' as channel, m.id,
                                         case when m.status <> 'sent' then null when m.source = 'system' then 'system' when m.source = 'owner' or m.edited_by is not null then 'owner' else 'assistant' end as by_word, m.status::text as state, app.outbox_goes_at(m) as goes_at, app.outbox_hold_reason(m) as hold_reason
                                    from public.outbox_messages m
                                   where m.tenant_id = l.tenant_id and m.lead_id = l.id and m.status in ('sent', 'queued', 'needs_approval') order by coalesce(m.sent_at, m.created_at) desc, m.id desc limit 1)
                                 union all
                                 (select p.sent_at, coalesce(p.body, '[message deleted]'), 'whatsapp', p.id, 'phone', 'sent', null::timestamptz, null::text from integrations.wa_phone_messages p
                                   where p.tenant_id = l.tenant_id and p.lead_id = l.id order by p.sent_at desc, p.id desc limit 1)
                                 union all
                                 (select coalesce(r.sent_at, r.created_at), r.body, 'instagram', r.id, case when r.source = 'instagram_app' then 'phone' else 'owner' end, case when r.status = 'sent' then 'sent' else 'queued' end, null::timestamptz, null::text from integrations.instagram_replies r
                                   where r.tenant_id = l.tenant_id and r.lead_id = l.id and r.status <> 'failed' order by coalesce(r.sent_at, r.created_at) desc, r.id desc limit 1)
                               ) o order by o.last_out desc, o.id desc limit 1) lo on true
           where l.tenant_id = p_tenant_id and l.archived_at is null and c.erased_at is null and (li.last_in is not null or lo.last_out is not null)
             and l.id = any (v_top)
        ) z
       where p_before is null or z.last_at < p_before
       order by z.last_at desc, z.lead_id
       limit p_limit
    ) x), '[]'::jsonb);
end;
$function$;

revoke all on function public.conversation_list(uuid, integer, timestamptz) from public, anon;
grant execute on function public.conversation_list(uuid, integer, timestamptz) to authenticated;
