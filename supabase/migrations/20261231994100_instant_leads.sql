-- Instant leads: Activity and Queue (1 Dec 2026; docs/contracts/instant-leads.md). Reads only. "Instant" = an enquiry that arrived BY ITSELF from a connected place (a portal, a website form, a linked sheet, a WhatsApp chat ...):
-- never a list a person imported, a lead typed by hand, sample data or a test lead. No phone number and no e-mail leaves these functions (the lead's own page has them).

create function app.instant_source(p_tag text) returns text
language sql
immutable
set search_path = ''
as $$
  select case
    when p_tag is null or p_tag in ('excel_upload', 'pasted_list', 'vcard', 'lead_finder', 'manual') then null
    when p_tag in ('meta_lead_ads', 'click_to_whatsapp') then 'meta_ads'
    when p_tag = 'instagram_dm' then 'instagram_dm'
    when p_tag = 'whatsapp' then 'whatsapp'
    when p_tag in ('website_form', 'webhook') then 'website'
    when p_tag = 'google_sheet' then 'google_sheets'
    when p_tag in ('indiamart', 'justdial', 'sulekha', 'tradeindia', '99acres', 'magicbricks', 'housing', 'email_forward') then 'portals'
    else 'other'
  end
$$;
revoke all on function app.instant_source(text) from public, anon, authenticated, service_role;

-- one row per arrival; a chat that made a lead (WhatsApp does not go through the intake's arrival log) is one row
create function app.instant_arrivals(p_tenant uuid)
returns table (id uuid, lead_id uuid, contact_id uuid, source text, source_tag text, kind text, received_at timestamptz, message text)
language sql
stable
set search_path = ''
as $$
  select x.id, x.lead_id, x.contact_id, app.instant_source(x.source_tag), x.source_tag, x.kind, x.received_at, x.message
    from (
      select a.id, a.lead_id, a.contact_id, a.source_tag, a.kind, a.received_at, a.message
        from public.lead_arrivals a
       where a.tenant_id = p_tenant
      union all
      select l.id, l.id, l.contact_id, l.source, 'first', l.created_at, null::text
        from public.leads l
       where l.tenant_id = p_tenant and l.source in ('whatsapp', 'click_to_whatsapp', 'instagram_dm')
         and not exists (select 1 from public.lead_arrivals a where a.tenant_id = l.tenant_id and a.lead_id = l.id)
    ) x
    join public.leads l on l.tenant_id = p_tenant and l.id = x.lead_id
   where app.instant_source(x.source_tag) is not null and not l.is_test and l.archived_at is null
     and not exists (select 1 from packs.example_rows e where e.tenant_id = p_tenant and e.table_name = 'leads' and e.row_id = l.id)
$$;
revoke all on function app.instant_arrivals(uuid) from public, anon, authenticated, service_role;

-- what speed to lead did or will do about a lead's call: its newest standing-rule item
create function app.instant_call(p_tenant uuid, p_lead uuid) returns jsonb
language sql
stable
set search_path = ''
as $$
  select coalesce((
    select case
        when q.status in ('waiting', 'waiting_for_minutes') and 'call' in (q.next_action, coalesce(q.then_action, ''))
          then jsonb_build_object('state', case when n.tries > 0 then 'retry' else 'waiting' end, 'at', case when q.next_action = 'call' then q.next_at else q.then_at end, 'result', n.last_result, 'reason', null)
        when n.tries > 0 and (q.status in ('done', 'waiting', 'waiting_for_minutes') or q.reason in ('interested', 'attempts_used'))
          then jsonb_build_object('state', 'called', 'at', n.first_at, 'result', n.last_result, 'reason', null)
        when q.status in ('stopped', 'skipped')
          then jsonb_build_object('state', 'stopped', 'at', null, 'result', n.last_result, 'reason', q.reason)
        else jsonb_build_object('state', 'not_planned', 'at', null, 'result', null, 'reason', null)
      end
      from public.outreach_items q
      cross join lateral (
        select count(*)::integer as tries, min(a.at) as first_at, (array_agg(a.result order by a.at desc, a.n desc))[1] as last_result
          from public.outreach_attempts a where a.tenant_id = q.tenant_id and a.item_id = q.id and a.channel = 'call') n
     where q.tenant_id = p_tenant and q.lead_id = p_lead and q.rule_id is not null
     order by q.created_at desc, q.id desc
     limit 1),
    jsonb_build_object('state', 'not_planned', 'at', null, 'result', null, 'reason', null))
$$;
revoke all on function app.instant_call(uuid, uuid) from public, anon, authenticated, service_role;

create function app.instant_may_read(p_tenant uuid) returns void
language plpgsql
stable
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant is null or not app.has_tenant_role(p_tenant, array['owner', 'admin', 'sales']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
end $$;
revoke all on function app.instant_may_read(uuid) from public, anon, authenticated, service_role;

-- the queue's rows: calls a standing rule still has to make for an instant lead
create function app.instant_queue_rows(p_tenant uuid)
returns table (item_id uuid, lead_id uuid, contact_id uuid, source text, received_at timestamptz, due_at timestamptz, attempts integer, last_result text, held text)
language sql
stable
set search_path = ''
as $$
  select q.id, q.lead_id, q.contact_id, app.instant_source(l.source), q.arrival_at, case when q.next_action = 'call' then q.next_at else q.then_at end, n.tries, n.last_result,
         case
           when not coalesce((o ->> 'active')::boolean, false) then 'rule_paused'
           when q.status = 'waiting_for_minutes' then 'no_minutes'
           when (case when q.next_action = 'call' then q.next_at else q.then_at end) <= app.outbox_now() and not app.outreach_in_hours(p_tenant, app.outbox_now()) then 'outside_hours'
         end
    from public.outreach_items q
    join public.leads l on l.tenant_id = q.tenant_id and l.id = q.lead_id
    cross join lateral (select app.outreach_owner(q) as o) w
    cross join lateral (
      select count(*)::integer as tries, (array_agg(a.result order by a.at desc, a.n desc))[1] as last_result
        from public.outreach_attempts a where a.tenant_id = q.tenant_id and a.item_id = q.id and a.channel = 'call') n
   where q.tenant_id = p_tenant and q.rule_id is not null and q.status in ('waiting', 'waiting_for_minutes') and 'call' in (q.next_action, coalesce(q.then_action, ''))
     and app.instant_source(l.source) is not null and not l.is_test and l.archived_at is null
     and not exists (select 1 from packs.example_rows e where e.tenant_id = p_tenant and e.table_name = 'leads' and e.row_id = l.id)
$$;
revoke all on function app.instant_queue_rows(uuid) from public, anon, authenticated, service_role;

create function public.instant_leads_summary(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  perform app.instant_may_read(p_tenant_id);
  return jsonb_build_object(
    'sources', (
      select coalesce(jsonb_object_agg(s.source, jsonb_build_object('count_7d', s.week, 'count_total', s.total, 'last_at', s.last_at)), '{}'::jsonb)
        from (select a.source, count(*) filter (where a.received_at > app.outbox_now() - interval '7 days') as week, count(*) as total, max(a.received_at) as last_at
                from app.instant_arrivals(p_tenant_id) a group by a.source) s),
    'queue', (select jsonb_build_object('waiting_first_call', count(*) filter (where r.attempts = 0), 'needs_retry', count(*) filter (where r.attempts > 0)) from app.instant_queue_rows(p_tenant_id) r),
    'rule_on', exists (select 1 from public.outreach_rules r where r.tenant_id = p_tenant_id and r.active));
end $$;

create function public.instant_leads_activity(p_tenant_id uuid, p_source text default null, p_call text default null, p_before_at timestamptz default null, p_before_id uuid default null, p_limit integer default 25) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  perform app.instant_may_read(p_tenant_id);
  if p_limit is null or p_limit not between 1 and 50 or (p_before_at is null) <> (p_before_id is null)
     or (p_source is not null and p_source not in ('meta_ads', 'instagram_dm', 'whatsapp', 'website', 'google_sheets', 'portals', 'other'))
     or (p_call is not null and p_call not in ('not_planned', 'waiting', 'retry', 'called', 'stopped')) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  return coalesce((
    select jsonb_agg(jsonb_build_object('id', r.id, 'lead_id', r.lead_id, 'name', r.name, 'source', r.source, 'source_tag', r.source_tag, 'kind', r.kind, 'received_at', r.received_at, 'message', r.message, 'call', r.call)
                     order by r.received_at desc, r.id desc)
      from (
        select a.id, a.lead_id, c.full_name as name, a.source, a.source_tag, a.kind, a.received_at, a.message, k.call
          from app.instant_arrivals(p_tenant_id) a
          left join public.contacts c on c.tenant_id = p_tenant_id and c.id = a.contact_id
          cross join lateral (select app.instant_call(p_tenant_id, a.lead_id) as call) k
         where (p_source is null or a.source = p_source) and (p_call is null or k.call ->> 'state' = p_call)
           and (p_before_at is null or (a.received_at, a.id) < (p_before_at, p_before_id))
         order by a.received_at desc, a.id desc
         limit p_limit + 1) r), '[]'::jsonb);   -- one more than asked: the caller knows whether there is a next page
end $$;

create function public.instant_leads_queue(p_tenant_id uuid, p_source text default null, p_after_at timestamptz default null, p_after_id uuid default null, p_limit integer default 25) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  perform app.instant_may_read(p_tenant_id);
  if p_limit is null or p_limit not between 1 and 50 or (p_after_at is null) <> (p_after_id is null)
     or (p_source is not null and p_source not in ('meta_ads', 'instagram_dm', 'whatsapp', 'website', 'google_sheets', 'portals', 'other')) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  return coalesce((
    select jsonb_agg(jsonb_build_object('id', r.item_id, 'lead_id', r.lead_id, 'name', r.name, 'source', r.source, 'received_at', r.received_at, 'due_at', r.due_at, 'attempts', r.attempts, 'last_result', r.last_result, 'held', r.held)
                     order by r.due_at, r.item_id)
      from (
        select q.*, c.full_name as name
          from app.instant_queue_rows(p_tenant_id) q
          left join public.contacts c on c.tenant_id = p_tenant_id and c.id = q.contact_id
         where (p_source is null or q.source = p_source) and (p_after_at is null or (q.due_at, q.item_id) > (p_after_at, p_after_id))
         order by q.due_at, q.item_id
         limit p_limit + 1) r), '[]'::jsonb);
end $$;

revoke all on function public.instant_leads_summary(uuid) from public, anon;
revoke all on function public.instant_leads_activity(uuid, text, text, timestamptz, uuid, integer) from public, anon;
revoke all on function public.instant_leads_queue(uuid, text, timestamptz, uuid, integer) from public, anon;
grant execute on function public.instant_leads_summary(uuid) to authenticated;
grant execute on function public.instant_leads_activity(uuid, text, text, timestamptz, uuid, integer) to authenticated;
grant execute on function public.instant_leads_queue(uuid, text, timestamptz, uuid, integer) to authenticated;
