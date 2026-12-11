-- "Get help" (11 Dec 2026, docs/contracts/help-tickets.md): a shop's Owner or Admin writes to Stack19's team from inside the app, reads the answers there and writes back. API switch HELP_TICKETS (off by default).
-- The ticket is a row of the queue staff already work from (admin.support_tickets), channel `app`, with NO tool (that is what tells it from "Have us set it up"); the shop's words are messages of kind `request` (no staff behind them).
-- The shop sees its own words and our replies. It never sees an internal note, or who on our side wrote. Nothing is e-mailed or messaged.
-- Additive. Personal data: free words typed by a shop member to our team (at most 1,000 characters each), which the API scans for card and ID numbers.

-- 1. "Have us set it up" must not see these: its list and its hourly count are the requests that name a tool
do $patch$
declare
  v_fn   text;
  v_def  text;
  v_old  text;
  v_new  text;
begin
  for v_fn, v_old, v_new in values
    ('public.support_requests_list(uuid)', $o$x.channel = 'app' order by$o$, $n$x.channel = 'app' and x.tool is not null order by$n$),
    ('public.support_request_create(uuid,text,text)', $o$k.channel = 'app' and k.created_at > now()$o$, $n$k.channel = 'app' and k.tool is not null and k.created_at > now()$n$),
    -- 2. an answer on a help ticket is read by the shop in the app, so staff are told it was delivered
    ('admin.ticket_thread(uuid)', $o$'delivered', false)$o$, $n$'delivered', m.kind = 'reply' and exists (select 1 from admin.support_tickets h where h.id = m.ticket_id and h.channel = 'app' and h.tool is null and h.requested_by is not null))$n$)
  loop
    v_def := pg_get_functiondef(v_fn::regprocedure);
    if position(v_new in v_def) > 0 then
      continue;
    end if;
    if (length(v_def) - length(replace(v_def, v_old, ''))) <> length(v_old) then
      raise exception 'help tickets: % is not the function this migration expects', v_fn;
    end if;
    execute replace(v_def, v_old, v_new);
  end loop;
end
$patch$;

comment on column admin.support_tickets.subject is 'SAFE: a short title typed by Stack19 staff, or made from a closed word (a setup request, a help topic); never a customer''s words';
comment on column admin.ticket_messages.body is 'SAFE: words typed by Stack19 staff (a reply or an internal note) or, for kind request, a shop member''s own words to our team (scanned for ID and card numbers by the API); the system copies no end-customer data in';

-- 3. what the shop is shown (never a note, never a staff member)
create function admin.help_ticket_summary(p_id uuid) returns jsonb language sql stable security definer set search_path = '' as
$$
  select jsonb_build_object('id', k.id, 'topic', lower(split_part(k.subject, ': ', 2)),
                            'state', case when k.status = 'closed' then 'closed'
                                          when (select m.kind from admin.ticket_messages m where m.ticket_id = k.id and m.kind in ('request', 'reply') order by m.created_at desc, m.id desc limit 1) = 'reply' then 'answered'
                                          else 'open' end,
                            'created_at', k.created_at, 'last_message_at', k.last_message_at)
    from admin.support_tickets k where k.id = p_id
$$;
revoke all on function admin.help_ticket_summary(uuid) from public, anon, authenticated, service_role;

create function admin.help_ticket_view(p_id uuid) returns jsonb language sql stable security definer set search_path = '' as
$$
  select admin.help_ticket_summary(p_id) || jsonb_build_object('messages', coalesce((
    select jsonb_agg(jsonb_build_object('id', m.id, 'from', case when m.kind = 'reply' then 'stack19' else 'shop' end, 'body', m.body, 'at', m.created_at) order by m.created_at, m.id)
      from admin.ticket_messages m where m.ticket_id = p_id and m.kind in ('request', 'reply')), '[]'::jsonb))
$$;
revoke all on function admin.help_ticket_view(uuid) from public, anon, authenticated, service_role;

-- the caller must be this workspace's Owner or Admin; the ticket must be one of its help tickets
create function admin.help_ticket_of(p_tenant_id uuid, p_ticket_id uuid) returns admin.support_tickets language sql stable security definer set search_path = '' as
$$
  select k.* from admin.support_tickets k where k.id = p_ticket_id and k.tenant_id = p_tenant_id and k.channel = 'app' and k.tool is null and k.requested_by is not null
$$;
revoke all on function admin.help_ticket_of(uuid, uuid) from public, anon, authenticated, service_role;

create function public.help_ticket_create(p_tenant_id uuid, p_topic text, p_message text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_message text := btrim(coalesce(p_message, ''), E' \t\r\n');
  v_id uuid;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_topic is null or p_topic not in ('calls', 'messages', 'billing', 'setup', 'other') or char_length(v_message) not between 1 and 1000 or not app.text_is_clean(v_message) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  perform pg_advisory_xact_lock(hashtextextended('help_ticket:' || p_tenant_id::text, 0));
  if (select count(*) from admin.support_tickets k where k.tenant_id = p_tenant_id and k.channel = 'app' and k.tool is null and k.requested_by is not null and k.created_at > now() - interval '1 hour') >= 5 then
    return jsonb_build_object('status', 'rate');
  end if;
  if (select count(*) from admin.support_tickets k where k.tenant_id = p_tenant_id and k.channel = 'app' and k.tool is null and k.requested_by is not null and k.status <> 'closed') >= 10 then
    return jsonb_build_object('status', 'too_many');
  end if;
  insert into admin.support_tickets (tenant_id, subject, channel, priority, requested_by)
  values (p_tenant_id, 'Help: ' || p_topic, 'app', 'normal', auth.uid())
  returning id into v_id;
  insert into admin.ticket_messages (ticket_id, kind, staff_id, body) values (v_id, 'request', null, v_message);
  return jsonb_build_object('status', 'created', 'ticket', admin.help_ticket_view(v_id));
end;
$$;
revoke all on function public.help_ticket_create(uuid, text, text) from public, anon;
grant execute on function public.help_ticket_create(uuid, text, text) to authenticated;

create function public.help_ticket_message(p_tenant_id uuid, p_ticket_id uuid, p_message text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_message text := btrim(coalesce(p_message, ''), E' \t\r\n');
  v_t admin.support_tickets;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if char_length(v_message) not between 1 and 1000 or not app.text_is_clean(v_message) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  perform pg_advisory_xact_lock(hashtextextended('help_ticket:' || p_tenant_id::text, 0));
  v_t := admin.help_ticket_of(p_tenant_id, p_ticket_id);
  if v_t.id is null then
    return jsonb_build_object('status', 'not_found');
  end if;
  if v_t.status = 'closed' then
    return jsonb_build_object('status', 'closed');
  end if;
  if (select count(*) from admin.ticket_messages m join admin.support_tickets k on k.id = m.ticket_id
        where k.tenant_id = p_tenant_id and k.channel = 'app' and k.tool is null and m.kind = 'request' and m.created_at > now() - interval '1 hour') >= 20 then
    return jsonb_build_object('status', 'rate');
  end if;
  insert into admin.ticket_messages (ticket_id, kind, staff_id, body) values (v_t.id, 'request', null, v_message);
  update admin.support_tickets set status = 'open', last_message_at = now() where id = v_t.id;
  return jsonb_build_object('status', 'added', 'ticket', admin.help_ticket_view(v_t.id));
end;
$$;
revoke all on function public.help_ticket_message(uuid, uuid, text) from public, anon;
grant execute on function public.help_ticket_message(uuid, uuid, text) to authenticated;

create function public.help_tickets_list(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return coalesce((select jsonb_agg(admin.help_ticket_summary(k.id) order by k.last_message_at desc, k.id)
                     from (select x.id, x.last_message_at from admin.support_tickets x
                            where x.tenant_id = p_tenant_id and x.channel = 'app' and x.tool is null and x.requested_by is not null order by x.last_message_at desc, x.id limit 50) k), '[]'::jsonb);
end;
$$;
revoke all on function public.help_tickets_list(uuid) from public, anon;
grant execute on function public.help_tickets_list(uuid) to authenticated;

create function public.help_ticket_get(p_tenant_id uuid, p_ticket_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_t admin.support_tickets;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  v_t := admin.help_ticket_of(p_tenant_id, p_ticket_id);
  if v_t.id is null then
    return jsonb_build_object('status', 'not_found');
  end if;
  return jsonb_build_object('status', 'ok', 'ticket', admin.help_ticket_view(v_t.id));
end;
$$;
revoke all on function public.help_ticket_get(uuid, uuid) from public, anon;
grant execute on function public.help_ticket_get(uuid, uuid) to authenticated;
