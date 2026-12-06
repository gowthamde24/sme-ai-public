-- "Have us set it up" (5 Dec 2026): a shop's Owner or Admin asks Stack19's team to connect a tool for them, from the card of that tool. The request lands in the ADMIN SUPPORT QUEUE that already exists (admin.support_tickets, the same list our staff
-- work from and the Overview counts), as a ticket from a new channel `app`, with the shop's note as the thread's first message (kind `request`, no staff behind it). Nothing is sent from the browser path (no e-mail, no message).
-- Additive. Personal data: the ticket holds the WORKSPACE (the contact phone is read from the workspace when staff open it, never copied), the tool (a closed word), the requester's user id and a note of at most 300 characters
-- that the API scans for card and ID numbers like the live-leads notes. At most 5 requests an hour per workspace, and one OPEN request per tool.

-- 1. the queue knows the channel `app`, and which tool and who
do $$
declare
  c text;
begin
  for c in select conname from pg_constraint where conrelid = 'admin.support_tickets'::regclass and contype = 'c' and pg_get_constraintdef(oid) like '%channel%' loop
    execute format('alter table admin.support_tickets drop constraint %I', c);
  end loop;
  for c in select conname from pg_constraint where conrelid = 'admin.ticket_messages'::regclass and contype = 'c' and pg_get_constraintdef(oid) like '%kind%' loop
    execute format('alter table admin.ticket_messages drop constraint %I', c);
  end loop;
end $$;
alter table admin.support_tickets add constraint support_tickets_channel_check check (channel in ('phone', 'whatsapp', 'chat', 'email', 'app'));
alter table admin.support_tickets add column tool text check (tool is null or tool ~ '^[a-z_]{2,40}$'), add column requested_by uuid;
comment on column admin.support_tickets.tool is 'SAFE: the connector a shop asked us to set up (a closed word chosen by the API). CLEAN-EXEMPT: strict anchored pattern';
comment on column admin.support_tickets.requested_by is 'SAFE: the id of the shop member who asked. CLEAN-EXEMPT: uuid';
alter table admin.ticket_messages add constraint ticket_messages_kind_check check (kind in ('reply', 'note', 'request'));
alter table admin.ticket_messages alter column staff_id drop not null;
alter table admin.ticket_messages add constraint ticket_messages_request_has_no_staff check ((kind = 'request') = (staff_id is null));
comment on column admin.ticket_messages.body is 'SAFE: words typed by Stack19 staff (a reply to a shop, or an internal note) or, for kind request, the shop''s own note of at most 300 characters (scanned for ID and card numbers by the API); no end-customer data is copied in by the system';

-- 2. the thread shows a request too (it has no staff row: a left join; the staff part is then empty)
do $patch$
declare
  v_def text := pg_get_functiondef('admin.ticket_thread(uuid)'::regprocedure);
  v_old constant text := 'join admin.staff s on s.user_id = m.staff_id';
begin
  if position('left join admin.staff s' in v_def) > 0 then
    return;
  end if;
  if position(v_old in v_def) = 0 then
    raise exception 'support requests: admin.ticket_thread is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, 'left join admin.staff s on s.user_id = m.staff_id');
end
$patch$;

-- 3. the shop's calls
create function public.support_request_create(p_tenant_id uuid, p_tool text, p_note text default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_tools constant text[] := array['website', 'missed_calls', 'meta', 'click_to_whatsapp', 'indiamart', 'email_forward', 'google_ads', 'sheets', 'files', 'whatsapp',
    'hubspot', 'zoho_crm', 'leadsquared', 'selldo', 'pipedrive', 'freshsales', 'kylas', 'bitrix24', 'salesforce', 'google_sheets', 'airtable', 'notion',
    'google_calendar', 'calendly', 'calcom', 'outlook', 'google_contacts', 'webhooks', 'developer_api'];
  v_note text := nullif(btrim(coalesce(p_note, '')), '');
  v_open admin.support_tickets;
  v_id uuid;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_tool is null or not (p_tool = any (v_tools)) or (v_note is not null and (char_length(v_note) > 300 or not app.text_is_clean(v_note))) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  perform pg_advisory_xact_lock(hashtextextended('support_request:' || p_tenant_id::text, 0));
  select * into v_open from admin.support_tickets k where k.tenant_id = p_tenant_id and k.channel = 'app' and k.tool = p_tool and k.status in ('open', 'waiting') order by k.created_at desc limit 1;
  if v_open.id is not null then
    return jsonb_build_object('status', 'exists', 'id', v_open.id, 'tool', p_tool, 'state', 'open', 'created_at', v_open.created_at);
  end if;
  if (select count(*) from admin.support_tickets k where k.tenant_id = p_tenant_id and k.channel = 'app' and k.created_at > now() - interval '1 hour') >= 5 then
    return jsonb_build_object('status', 'rate');
  end if;
  insert into admin.support_tickets (tenant_id, subject, channel, priority, tool, requested_by)
  values (p_tenant_id, 'Set up ' || replace(p_tool, '_', ' '), 'app', 'normal', p_tool, auth.uid())
  returning id into v_id;
  insert into admin.ticket_messages (ticket_id, kind, staff_id, body) values (v_id, 'request', null, coalesce(v_note, 'No note.'));
  return jsonb_build_object('status', 'created', 'id', v_id, 'tool', p_tool, 'state', 'open', 'created_at', now());
end;
$$;
revoke all on function public.support_request_create(uuid, text, text) from public, anon;
grant execute on function public.support_request_create(uuid, text, text) to authenticated;

create function public.support_requests_list(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return coalesce((select jsonb_agg(jsonb_build_object('id', k.id, 'tool', k.tool, 'state', case when k.status = 'closed' then 'done' else 'open' end, 'created_at', k.created_at, 'closed_at', k.closed_at)
                                    order by k.created_at desc, k.id)
                     from (select * from admin.support_tickets x where x.tenant_id = p_tenant_id and x.channel = 'app' order by x.created_at desc, x.id limit 50) k), '[]'::jsonb);
end;
$$;
revoke all on function public.support_requests_list(uuid) from public, anon;
grant execute on function public.support_requests_list(uuid) to authenticated;
