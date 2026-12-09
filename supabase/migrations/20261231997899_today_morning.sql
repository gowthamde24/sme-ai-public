-- The owner's morning page, one read (9 Dec 2026). `public.today_morning(tenant)` gives the numbers of today and of yesterday (India days), what is coming up today, and a few facts about the
-- workspace's set-up, so the web can say in one view what the assistant did, what waits for the owner and what is missing. It writes nothing and reads only rows the caller's role may already see
-- (any member; the timeline is for Owner, Admin and Sales only). Names are the contacts' own; no phone number or e-mail is returned. Counts are real rows: nothing is estimated.
--   numbers.<day>.calls_answered   incoming calls the assistant answered (answered_at set)
--   numbers.<day>.calls_missed     incoming calls that ended without being answered
--   numbers.<day>.new_enquiries    first-time arrivals of a lead (any source)
--   numbers.<day>.visits_booked    visits made that day (not cancelled)
--   numbers.<day>.whatsapp_sent    WhatsApp messages sent that day
--   whatsapp_waiting               WhatsApp messages waiting for the owner's approval right now
--   coming_up                      today's visits, callbacks the caller asked for and follow-ups scheduled for today (at most 20, in time order)
--   facts                          booleans and counts a screen turns into "what is missing" (phone number, WhatsApp, sending, team members, products, connections, a test call)
-- Reverse: drop function public.today_morning(uuid); drop function app.today_morning_numbers(uuid, timestamptz, timestamptz);

create function app.today_morning_numbers(p_tenant_id uuid, p_from timestamptz, p_to timestamptz) returns jsonb
language sql
stable
set search_path = ''
as $$
  select jsonb_build_object(
    'calls_answered', (select count(*) from public.phone_calls c where c.tenant_id = p_tenant_id and c.direction = 'inbound' and c.created_at >= p_from and c.created_at < p_to and c.answered_at is not null),
    'calls_missed',   (select count(*) from public.phone_calls c where c.tenant_id = p_tenant_id and c.direction = 'inbound' and c.created_at >= p_from and c.created_at < p_to and c.answered_at is null
                          and c.state in ('no_answer', 'busy', 'voicemail', 'failed', 'cancelled', 'refused')),
    'new_enquiries',  (select count(*) from public.lead_arrivals a where a.tenant_id = p_tenant_id and a.kind = 'first' and a.created_at >= p_from - interval '1 hour' and a.created_at < p_to + interval '1 hour'
                          and a.received_at >= p_from and a.received_at < p_to),
    'visits_booked',  (select count(*) from public.store_visits v where v.tenant_id = p_tenant_id and v.created_at >= p_from and v.created_at < p_to and v.status <> 'cancelled'),
    'whatsapp_sent',  (select count(*) from public.outbox_messages o where o.tenant_id = p_tenant_id and o.created_at >= p_from - interval '14 days' and o.created_at < p_to and o.status = 'sent'
                          and o.sent_at >= p_from and o.sent_at < p_to));
$$;
revoke all on function app.today_morning_numbers(uuid, timestamptz, timestamptz) from public, anon, authenticated, service_role;

create function public.today_morning(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_india date := (now() at time zone 'Asia/Kolkata')::date;
  v_from  timestamptz := ((now() at time zone 'Asia/Kolkata')::date)::timestamp at time zone 'Asia/Kolkata';
  v_to    timestamptz := (((now() at time zone 'Asia/Kolkata')::date)::timestamp at time zone 'Asia/Kolkata') + interval '1 day';
  v_staff boolean;
  v_coming jsonb := '[]'::jsonb;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales', 'viewer']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  v_staff := app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]);
  if v_staff then
    select coalesce(jsonb_agg(jsonb_build_object('at', x.at, 'kind', x.kind, 'who', x.who, 'ref', jsonb_build_object('type', x.ref_type, 'id', x.ref_id)) order by x.at), '[]'::jsonb) into v_coming
      from (
        select v.starts_at as at, 'visit'::text as kind, left(coalesce(k.full_name, ''), 40) as who, 'lead'::text as ref_type, v.lead_id as ref_id
          from public.store_visits v left join public.contacts k on k.tenant_id = v.tenant_id and k.id = v.contact_id
         where v.tenant_id = p_tenant_id and v.starts_at >= v_from and v.starts_at < v_to and v.status in ('booked', 'confirmed')
        union all
        select c.callback_at, 'callback', left(coalesce(k.full_name, ''), 40), case when c.lead_id is not null then 'lead' else 'call' end, coalesce(c.lead_id, c.id)
          from public.phone_calls c left join public.contacts k on k.tenant_id = c.tenant_id and k.id = c.contact_id
         where c.tenant_id = p_tenant_id and c.callback_at >= v_from and c.callback_at < v_to and c.handled_at is null
        union all
        select o.scheduled_for, 'followup', left(coalesce(k.full_name, ''), 40), 'lead', o.lead_id
          from public.outbox_messages o left join public.contacts k on k.tenant_id = o.tenant_id and k.id = o.contact_id
         where o.tenant_id = p_tenant_id and o.status in ('queued', 'needs_approval') and o.scheduled_for >= v_from and o.scheduled_for < v_to
         order by 1
         limit 20) x;
  end if;
  return jsonb_build_object(
    'date', v_india,
    'numbers', jsonb_build_object(
      'today', app.today_morning_numbers(p_tenant_id, v_from, v_to),
      'yesterday', app.today_morning_numbers(p_tenant_id, v_from - interval '1 day', v_from)),
    'whatsapp_waiting', (select count(*) from public.outbox_messages o where o.tenant_id = p_tenant_id and o.status = 'needs_approval'),
    'coming_up', v_coming,
    'facts', jsonb_build_object(
      'has_phone_number', exists (select 1 from public.phone_numbers n where n.tenant_id = p_tenant_id),
      'whatsapp_connected', exists (select 1 from integrations.whatsapp_accounts a where a.tenant_id = p_tenant_id and a.status = 'active'),
      'sending_on', coalesce((select f.enabled from public.platform_flags f where f.key = 'outbox_enabled'), false),
      'quiet_now', app.outbox_in_quiet_hours(now(), p_tenant_id),
      'has_products', exists (select 1 from public.catalogue_items i where i.tenant_id = p_tenant_id),
      'has_connections', exists (select 1 from public.crm_connections x where x.tenant_id = p_tenant_id and x.active),
      'members_total', (select count(*) from public.ai_employees e where e.tenant_id = p_tenant_id and e.status <> 'archived'),
      'members_on', (select count(*) from public.ai_employees e where e.tenant_id = p_tenant_id and e.status = 'on'),
      'has_test_call', exists (select 1 from public.phone_calls c where c.tenant_id = p_tenant_id and (c.sandbox or c.simulated))));
end;
$$;
revoke all on function public.today_morning(uuid) from public, anon;
grant execute on function public.today_morning(uuid) to authenticated;
