-- fast-reads PR 2 (migration 20261231998891): the new bodies of public.today_summary and public.nav_counts answer what the old ones answered, with two decided changes:
--   * today_summary's needs_you is ordered by (at desc, id, kind): kind is the last tie-break (the old body left two items of one call with the same time unordered);
--   * nav_counts ADDS `visit_repeats`, the count the API made with a second Today read (app/today/routes.py _rows_not_calls, service.visit_repeats, telephony same_callers ->
--     call_back_numbers_for), so the API need not read Today again; `needs_you` stays the gross count (the API subtracts; an API of before ignores the key and subtracts itself).
-- The old bodies are copied below verbatim (as the database had them before 998891) into a scratch schema `fastcmp`, made inside this transaction and rolled back with it; the only
-- change to them is the name, and that the old nav_counts asks the old today_summary. Then both are asked, as every member of three workspaces (rich, small, empty), a member of
-- another workspace, a non-member and anon. Expected = the old answer, with needs_you re-sorted by (at desc, id, kind) and, for nav_counts, plus visit_repeats as the API's rule
-- gives it in SQL (fastcmp.expected_nav) from the old nav_counts, the old today_summary and call_back_numbers_for as the same person. fastcmp.badge checks the badge the API of
-- before draws (it ignores the key and subtracts by itself) is the same on the new answer as on the old one, and the new API's (needs_you - visit_repeats) too.
--   A every person x workspace   B the hung-up callers on top (same number on two contacts, suppressed, nobody, the 7-day edge; one call both a follow-up owed and hung up)
--   D needs_you 0 / 1 / 2+ and the edges really seeded   V the visit requests repeated (same number same minute, other minute, other number, no kept number)
--   C the reply-price / low-balance cards (stubbed)   E security, settings and grants unchanged
-- All data is invented (+00 numbers).
begin;
select no_plan();

create schema fastcmp;
grant usage on schema fastcmp to authenticated, anon;

-- ===================================================================== the OLD today_summary (before 998891), verbatim but for its name
CREATE FUNCTION fastcmp.today_summary_old(p_tenant_id uuid)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE
 SET search_path TO ''
AS $function$
declare
  v_decider boolean;
  v_owner   boolean;
  v_reader  boolean;
  v_needs   jsonb;
  v_waiting integer;
  v_visits  integer := 0;
  v_held    bigint := 0;
  v_open    integer := 0;
  v_recent  jsonb := '[]'::jsonb;
begin
  if auth.uid() is null or p_tenant_id is null or not (select app.is_tenant_member(p_tenant_id)) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  v_decider := (select app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]));
  v_owner   := (select app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]));
  v_reader  := (select app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]));

  with items as (
    select 'quote_approval'::text as kind, qt.id, c.name as customer, c.city, 'quote_writer'::text as agent,
           qt.quote_no::text as ref, qt.total_paise as amount_paise, qt.created_at as at, 'quote'::text as target_type, qt.id as target_id
      from public.quotes qt
      left join public.leads l on l.tenant_id = qt.tenant_id and l.id = qt.lead_id
      left join public.companies c on c.tenant_id = l.tenant_id and c.id = l.company_id
     where v_decider and qt.tenant_id = p_tenant_id and qt.status = 'draft'
    union all
    select 'followup_due', d.id, c.name, c.city, 'followup_desk', d.touch_number::text, null::bigint, d.created_at, 'lead', d.lead_id
      from public.followup_drafts d
      left join public.leads l on l.tenant_id = d.tenant_id and l.id = d.lead_id
      left join public.companies c on c.tenant_id = l.tenant_id and c.id = l.company_id
     where v_decider and d.tenant_id = p_tenant_id and d.status = 'draft'
    union all
    select 'order_money_held', o.id, c.name, c.city, 'order_desk', o.order_no::text, g.net_paise, coalesce(o.closed_at, o.updated_at), 'order', o.id
      from public.orders o
      join public.order_ledger g on g.tenant_id = o.tenant_id and g.order_id = o.id
      left join public.leads l on l.tenant_id = o.tenant_id and l.id = o.lead_id
      left join public.companies c on c.tenant_id = l.tenant_id and c.id = l.company_id
     where v_owner and o.tenant_id = p_tenant_id and o.state in ('declined', 'expired', 'cancelled') and g.net_paise > 0
    union all
    select 'outbox_approval', m.id, c.name, c.city, 'followup_desk', m.category, null::bigint, m.created_at, 'outbox_message', m.id
      from public.outbox_messages m
      left join public.leads l on l.tenant_id = m.tenant_id and l.id = m.lead_id
      left join public.companies c on c.tenant_id = l.tenant_id and c.id = l.company_id
     where v_decider and m.tenant_id = p_tenant_id and m.status = 'needs_approval'
    union all
    select 'call_approval', r.id, c.name, c.city, 'followup_desk', 'call', null::bigint, r.created_at, 'call_request', r.id
      from public.call_requests r
      left join public.leads l on l.tenant_id = r.tenant_id and l.id = r.lead_id
      left join public.companies c on c.tenant_id = l.tenant_id and c.id = l.company_id
     where v_owner and r.tenant_id = p_tenant_id and r.status = 'requested'
    union all
    select 'outreach_paused', b.id, b.name, null::text, 'followup_desk', b.paused_reason, null::bigint, coalesce(b.paused_at, b.created_at), 'outreach_batch', b.id
      from public.outreach_batches b
     where v_decider and b.tenant_id = p_tenant_id and b.status = 'paused' and b.paused_reason in ('cap_calls', 'cap_minutes')
    union all
    select u.kind, u.id, u.customer, null::text, 'followup_desk', u.ref, null::bigint, u.at, 'lead', u.lead_id
      from jsonb_to_recordset(app.today_enquired_again(p_tenant_id)) as u(kind text, id uuid, customer text, ref text, at timestamptz, lead_id uuid)
     where v_reader
    union all
    select 'hot_lead_waiting', h.id, c.full_name, null::text, 'followup_desk', 'hot', null::bigint, h.notified_at, 'lead', coalesce(h.lead_id, h.contact_id)
      from public.outreach_handoffs h
      join public.contacts c on c.tenant_id = h.tenant_id and c.id = h.contact_id
     where v_reader and h.tenant_id = p_tenant_id and (v_decider or h.assigned_to = auth.uid()) and h.acted_at is null and h.reminder_sent_at is not null
    union all
    select u.kind, u.id, 'Your plan'::text, null::text, 'followup_desk', u.ref, null::bigint, u.at, 'billing', p_tenant_id
      from jsonb_to_recordset(app.today_usage_items(p_tenant_id)) as u(kind text, id uuid, ref text, at timestamptz)
     where v_decider
    union all
    select 'material_quote_approval', mq.id, c.name, c.city, 'quote_writer', mq.quote_no::text, mq.total_paise, mq.created_at, 'material_quote', mq.id
      from public.material_quotes mq
      left join public.leads l on l.tenant_id = mq.tenant_id and l.id = mq.lead_id
      left join public.companies c on c.tenant_id = l.tenant_id and c.id = l.company_id
     where v_decider and mq.tenant_id = p_tenant_id and mq.status = 'draft'
    union all
    select 'campaign_approval', cp.id, cp.name, null::text, 'followup_desk', cp.kind, null::bigint, cp.updated_at, 'campaign', cp.id
      from public.campaigns cp
     where v_decider and cp.tenant_id = p_tenant_id and cp.status = 'draft'
    union all
    select 'fees_overdue', p_tenant_id, null::text, null::text, 'followup_desk', f.students::text, f.pending_paise, now(), 'fees', p_tenant_id
      from app.today_fees_overdue(p_tenant_id) f
     where v_decider and f.students > 0
    union all
    select 'message_needs_change', tn.id, 'WhatsApp message'::text, null::text, 'followup_desk', replace(tn.name, '_', ' '), null::bigint, tn.at, 'message', tn.id
      from app.today_templates_needing_change(p_tenant_id) tn
     where v_decider
    union all
    select 'outreach_paused', cp.id, 'Calls'::text, null::text, 'followup_desk', 'complaints', null::bigint, cp.at, 'calls', p_tenant_id
      from app.today_calls_paused(p_tenant_id) cp
     where v_decider
    union all
    select 'phone_needs_prices', pp.id, 'Phone assistant'::text, null::text, 'followup_desk', 'price_list', null::bigint, pp.at, 'price_list', p_tenant_id
      from app.today_phone_needs_prices(p_tenant_id) pp
     where v_decider
    union all
    select 'credits_low', cl.id, 'Balance'::text, null::text, 'followup_desk', 'balance', null::bigint, cl.at, 'billing', p_tenant_id
      from app.today_credits_low(p_tenant_id) cl
     where v_decider and not exists (select 1 from app.today_reply_price(p_tenant_id) rx where rx.kind in ('reply_free_used_add_credits', 'reply_credits_low', 'reply_credits_empty'))
    union all
    select rp.kind, rp.id, 'WhatsApp'::text, null::text, 'followup_desk', rp.ref, null::bigint, rp.at, 'billing', p_tenant_id
      from app.today_reply_price(p_tenant_id) rp
     where v_decider
    union all
    select 'whatsapp_payment_needed', wp.id, 'WhatsApp'::text, null::text, 'followup_desk', wp.ref, null::bigint, wp.at, 'whatsapp', p_tenant_id
      from app.today_whatsapp_payment_needed(p_tenant_id) wp
     where v_decider
    union all
    select 'auto_replies_paused', ap.id, 'WhatsApp'::text, null::text, 'followup_desk', ap.ref, null::bigint, ap.at, 'whatsapp', p_tenant_id
      from (select z.id, z.at, 'auto_replies'::text as ref from app.today_auto_replies_paused(p_tenant_id) z
            union all select z.id, z.at, 'away_message' from app.today_away_message_paused(p_tenant_id) z) ap
     where v_decider
    union all
    select 'support_asks', sa.id, 'Stack19 support'::text, null::text, 'followup_desk', ''::text, null::bigint, sa.at, 'support_access', p_tenant_id
      from app.today_support_asks(p_tenant_id) sa
     where v_decider
    union all
    select 'line_renewal', lr.id, 'Balance'::text, null::text, 'followup_desk', 'lines', null::bigint, lr.at, 'billing', p_tenant_id
      from app.today_line_renewal(p_tenant_id) lr
     where v_decider
    union all
    select 'indiamart_key_expired', ik.id, 'IndiaMART'::text, null::text, 'followup_desk', 'key', null::bigint, ik.at, 'lead_sources', p_tenant_id
      from app.today_indiamart_key_expired(p_tenant_id) ik
     where v_decider
    union all
    select 'crm_push_failing', cf.id, 'Connected tool'::text, null::text, 'followup_desk', cf.tool, null::bigint, cf.at, 'connectors', p_tenant_id
      from app.today_crm_push_failing(p_tenant_id) cf
     where v_decider
    union all
    select 'person_requested', pc.id, coalesce(k.full_name, 'A caller'), null::text, 'followup_desk', 'call', null::bigint, coalesce(pc.ended_at, pc.created_at), 'phone_call', pc.id
      from public.phone_calls pc
      left join public.contacts k on k.tenant_id = pc.tenant_id and k.id = pc.contact_id
     where v_reader and pc.tenant_id = p_tenant_id and pc.end_reason = 'handover' and pc.handled_at is null and pc.created_at >= now() - interval '7 days'
    union all
    select 'follow_up_owed', pc.id, coalesce(k.full_name, 'A caller'), null::text, 'followup_desk',
           coalesce(pc.captured ->> 'follow_up', pc.follow_up) || '|' || coalesce(to_char(pc.callback_at at time zone 'utc', 'YYYY-MM-DD"T"HH24:MI:SS"+00:00"'), ''), null::bigint, coalesce(pc.ended_at, pc.created_at), 'phone_call', pc.id
      from public.phone_calls pc
      left join public.contacts k on k.tenant_id = pc.tenant_id and k.id = pc.contact_id
     where v_reader and pc.tenant_id = p_tenant_id and (pc.follow_up is not null or (pc.direction = 'inbound' and pc.captured ->> 'follow_up' in ('asked_to_be_called', 'question'))) and pc.handled_at is null and not coalesce(pc.simulated, false)
       and coalesce(pc.end_reason, '') <> 'handover' and not coalesce(pc.captured ? 'visit_at', false) and coalesce(pc.category, '') <> 'do_not_call' and pc.created_at >= now() - interval '7 days'
    union all
    select 'hung_up', pc.id, coalesce(k.full_name, 'A caller'), null::text, 'followup_desk',
           n.why || '|' || coalesce(n.seconds, 0)::text || '|' || n.calls::text, null::bigint, coalesce(pc.ended_at, pc.created_at), 'phone_call', pc.id
      from public.call_back_numbers n
      join public.phone_calls pc on pc.tenant_id = n.tenant_id and pc.id = n.call_id
      left join lateral (select c.full_name, c.suppressed_at from public.contacts c where c.tenant_id = n.tenant_id and c.erased_at is null and c.archived_at is null and c.phone is not null
                            and app.phone_norm(c.phone) = app.phone_norm(n.caller_phone) order by c.suppressed_at nulls last, c.created_at, c.id limit 1) k on true
     where v_reader and n.tenant_id = p_tenant_id and n.why is not null and n.cleared_at is null and n.caller_phone ~ '^\+[0-9]{8,15}$' and n.created_at > now() - app.call_back_days(n.why)
       and pc.handled_at is null and k.suppressed_at is null
    union all
    select 'refusal_to_check', rc.id, coalesce(rc.customer, 'A caller'), null::text, 'followup_desk', 'call', null::bigint, rc.at, 'phone_call', rc.id
      from app.today_refusals_to_check(p_tenant_id) rc
     where v_decider
    union all
    select 'visit_requested', pc.id, coalesce(k.full_name, 'A caller'), null::text, 'followup_desk', pc.captured ->> 'visit_at', null::bigint, coalesce(pc.ended_at, pc.created_at), 'phone_call', pc.id
      from public.phone_calls pc
      left join public.contacts k on k.tenant_id = pc.tenant_id and k.id = pc.contact_id
     where v_reader and pc.tenant_id = p_tenant_id and pc.captured ? 'visit_at' and pc.handled_at is null and coalesce(pc.end_reason, '') <> 'handover'
       and pc.created_at >= now() - interval '7 days'
    union all
    select 'visit_change_requested', vc.id, coalesce(vc.customer, 'A caller'), null::text, 'followup_desk',   -- 998855
           vc.wish || '|' || to_char(vc.from_at at time zone 'utc', 'YYYY-MM-DD"T"HH24:MI:SS"+00:00"') || '|' || coalesce(to_char(vc.to_at at time zone 'utc', 'YYYY-MM-DD"T"HH24:MI:SS"+00:00"'), '') || '|' || case when vc.clear then 'clear' else 'ask' end,
           null::bigint, vc.created_at, 'phone_call', vc.call_id
      from app.visit_changes(p_tenant_id) vc
     where v_reader and vc.status = 'open'
    union all
    select u.kind, u.id, 'Voice credits'::text, null::text, 'followup_desk', u.ref, null::bigint, u.at, 'billing', p_tenant_id
      from jsonb_to_recordset(app.today_voice_budget_items(p_tenant_id)) as u(kind text, id uuid, ref text, at timestamptz)
  ), top as (
    (select * from items where kind <> 'refusal_to_check' order by at desc, id limit 20) union all (select * from items where kind = 'refusal_to_check' order by at desc, id limit 20)
  )
  select (select count(*) from items)::integer,
         coalesce((select jsonb_agg(jsonb_build_object('kind', t.kind, 'id', t.id, 'customer', t.customer, 'city', t.city, 'agent', t.agent,
                                                       'ref', t.ref, 'amount_paise', t.amount_paise, 'at', t.at,
                                                       'target', jsonb_build_object('type', t.target_type, 'id', t.target_id)) order by t.at desc, t.id) from top t), '[]'::jsonb)
    into v_waiting, v_needs;

  -- a visit Agent OWL PROPOSED (booked, source assistant, still to come within about two months, by the database clock) waits for a person to confirm it: Owner, Admin and Sales decide it. It is counted here so the menu's
  -- badge equals the cards on the page; it is not (yet) an item of the list below.
  if v_reader then
    select count(*)::integer into v_visits
      from public.store_visits v
     where v.tenant_id = p_tenant_id and v.status = 'booked' and v.source = 'assistant'
       and v.starts_at >= now() and v.starts_at < now() + interval '61 days';
    v_waiting := v_waiting + v_visits + app.today_open_asks(p_tenant_id);
  end if;

  if v_reader then
    select coalesce(sum(g.net_paise) filter (where o.state in ('declined', 'expired', 'cancelled') and g.net_paise > 0), 0)::bigint,
           count(*) filter (where o.closed_at is null)::integer
      into v_held, v_open
      from public.orders o
      join public.order_ledger g on g.tenant_id = o.tenant_id and g.order_id = o.id
     where o.tenant_id = p_tenant_id;

    select coalesce(jsonb_agg(r.j order by r.at desc, r.id desc), '[]'::jsonb)
      into v_recent
      from (select e.recorded_at as at, e.id,
                   jsonb_build_object('order_no', o.order_no, 'order_id', o.id, 'customer', c.name, 'type', e.type, 'new_state', e.new_state,
                                      'amount_paise', e.amount_paise, 'at', e.recorded_at) as j
              from public.order_events e
              join public.orders o on o.tenant_id = e.tenant_id and o.id = e.order_id
              left join public.leads l on l.tenant_id = o.tenant_id and l.id = o.lead_id
              left join public.companies c on c.tenant_id = l.tenant_id and c.id = l.company_id
             where e.tenant_id = p_tenant_id
             order by e.recorded_at desc, e.id desc
             limit 5) r;
  end if;

  return jsonb_build_object(
    'cards', jsonb_build_object('waiting', v_waiting, 'money_held_paise', v_held, 'orders_open', v_open),
    'needs_you', v_needs,
    'recent', v_recent);
end;
$function$
;

-- ===================================================================== the OLD nav_counts (before 998891), verbatim but for its name and the today_summary it asks
CREATE FUNCTION fastcmp.nav_counts_old(p_tenant_id uuid)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  v_owner  boolean;
  v_admin  boolean;   -- Owner or Admin
  v_writer boolean;   -- Owner, Admin or Sales
  v_today  date := app.quote_today();   -- the India date
  v_needs  integer;
  v_out    jsonb;
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_tenant_member(p_tenant_id) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  v_owner  := app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]);
  v_admin  := app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]);
  v_writer := app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]);

  -- Today's own number (its role rules inside); the Lead Finder's prospects are NOT in it (the web adds them)
  v_needs := ((fastcmp.today_summary_old(p_tenant_id) -> 'cards' ->> 'waiting'))::integer;

  v_out := jsonb_build_object(
    'needs_you', v_needs,

    'prospects_needing_owner', case when v_writer and app.module_enabled(p_tenant_id, 'lead_finder') and app.entitled(p_tenant_id, 'lead_finder') then
        (select count(*) from public.prospects p where p.tenant_id = p_tenant_id and p.status = 'needs_owner' and (p.ask_after is null or p.ask_after <= now()))::integer end,

    -- arrived in the last 7 days, not archived, not junk, and THIS person has not opened it (lead_profiles.opened_by: POST /leads/{id}/seen)
    'new_leads', case when v_writer then
        (select count(*) from public.leads l
           left join public.lead_profiles lp on lp.tenant_id = l.tenant_id and lp.lead_id = l.id
          where l.tenant_id = p_tenant_id and l.archived_at is null and not l.is_test and l.status in ('new', 'in_review') and l.created_at >= now() - interval '7 days'
            and (lp.id is null or (lp.junk_reason is null and not (auth.uid() = any (coalesce(lp.opened_by, '{}'::uuid[])))))
        )::integer end,

    'live_calls', case when v_writer then
        (select count(*) from public.phone_calls c where c.tenant_id = p_tenant_id and c.state in ('queued', 'ringing', 'in_progress') and c.ended_at is null
            and c.created_at >= now() - interval '1 day')::integer end,

    -- a WhatsApp conversation whose last inbound message is newer than the workspace's read mark (the rule of conversation_list)
    'unread_chats', case when v_writer then
        (select count(*) from (
            select e.lead_id, max(e.received_at) as last_in from public.enquiries e
             where e.tenant_id = p_tenant_id and e.channel in ('whatsapp', 'instagram') and e.lead_id is not null and e.body is distinct from '[revoke]' group by e.lead_id) x
           join public.leads l on l.tenant_id = p_tenant_id and l.id = x.lead_id and l.archived_at is null
           join public.contacts c on c.tenant_id = l.tenant_id and c.id = l.contact_id and c.erased_at is null
           left join integrations.wa_conversation_state s on s.tenant_id = p_tenant_id and s.lead_id = x.lead_id
          where x.last_in > coalesce(greatest(s.last_read_at, (select max(p.sent_at) from integrations.wa_phone_messages p where p.tenant_id = p_tenant_id and p.lead_id = x.lead_id)), '-infinity'::timestamptz))::integer end,

    -- follow-up drafts waiting for a decision (the honest database count: the due list itself runs the cadence engine in the API); capped at 99, the web shows "99+"
    'followups_due', case when v_writer then
        least(99, (select count(*) from public.followup_drafts d where d.tenant_id = p_tenant_id and d.status = 'draft'))::integer end,

    'visits_today', case when app.module_enabled(p_tenant_id, 'visits') then
        (select count(*) from public.store_visits v where v.tenant_id = p_tenant_id and v.visit_date = v_today and v.status in ('booked', 'confirmed', 'arrived'))::integer end,

    'quotes_waiting', case when v_admin and (app.module_enabled(p_tenant_id, 'quotes') or app.module_enabled(p_tenant_id, 'materials')) then
        ((case when app.module_enabled(p_tenant_id, 'quotes') then (select count(*) from public.quotes q where q.tenant_id = p_tenant_id and q.status = 'draft') else 0 end)
         + (case when app.module_enabled(p_tenant_id, 'materials') then (select count(*) from public.material_quotes m where m.tenant_id = p_tenant_id and m.status = 'draft') else 0 end))::integer end,

    -- helpers busy right now: agent runs (the Owner and an Admin see everyone's, others their own, as RLS), tasks and calling plans running, Lead Finder searches under way
    'ai_team_working',
        ((select count(*) from public.agent_runs r where r.tenant_id = p_tenant_id and r.status = 'running' and r.expires_at > now() and (v_admin or r.started_by = auth.uid()))
         + (select count(*) from public.tasks t where t.tenant_id = p_tenant_id and t.status = 'running')
         + (case when v_admin then (select count(*) from public.outreach_batches b where b.tenant_id = p_tenant_id and b.status = 'running') else 0 end)
         + (case when v_writer then (select count(*) from public.prospect_searches ps where ps.tenant_id = p_tenant_id and ps.state = 'approved') else 0 end))::integer,

    -- this billing period's call minutes (top-ups included; total null = no ceiling, pay as you go)
    'call_minutes', case when v_admin then
        jsonb_build_object('used', round(coalesce(app.billing_used(p_tenant_id, 'call_minutes'), 0) / 60.0)::integer,
                           'total', (select (a / 60)::integer from (select app.billing_allowance(p_tenant_id, 'call_minutes') as a) z)) end,

    -- this month's AI spend and allowance in paise (owner, 5 Nov 2026: shown in the sidebar's meter; Owner and Admin only)
    'ai_usage', case when v_admin then
        jsonb_build_object('used_paise', round(coalesce(app.agent_month_spend(p_tenant_id), 0) / 10000.0)::bigint,
                           'allowance_paise', (select (a / 10000)::bigint from (select app.ai_monthly_allowance(p_tenant_id) as a) z),
                           'period', 'month') end,

    'lead_desk_waiting',
        (case when v_owner then app.ask_first_count(p_tenant_id) + (select count(*) from public.outreach_batches b where b.tenant_id = p_tenant_id and b.status = 'planned')
                              + (select count(*) from public.tasks k where k.tenant_id = p_tenant_id and k.status = 'planned' and k.origin = 'screen' and not app.plan_is_empty(k)) else 0 end)
      + (case when v_admin then (select count(distinct i.batch_id) from public.outreach_items i where i.tenant_id = p_tenant_id and i.batch_id is not null and i.status = 'waiting'
                                   and i.next_action = 'call' and i.attempts >= 1 and i.last_result = 'connected' and i.next_at <= now())
                              + (select count(*) from public.outreach_rules r where r.tenant_id = p_tenant_id and not r.active and r.paused_reason in ('cap_calls', 'cap_minutes'))
                              + (select count(*) from public.tasks k where k.tenant_id = p_tenant_id and k.status = 'paused' and k.pause_reason in ('cap', 'daily_limit')) else 0 end)
      + (case when v_writer then (select count(*) from public.outreach_handoffs h where h.tenant_id = p_tenant_id and h.acted_at is null and h.reminder_sent_at is null
                                   and (v_admin or h.assigned_to = auth.uid())) else 0 end),
    'plan', (select t.plan from public.tenants t where t.id = p_tenant_id),
    'as_of', now()
  );
  return v_out;
end;
$function$
;

revoke all on function fastcmp.today_summary_old(uuid) from public, anon;
grant execute on function fastcmp.today_summary_old(uuid) to authenticated;
revoke all on function fastcmp.nav_counts_old(uuid) from public, anon;
grant execute on function fastcmp.nav_counts_old(uuid) to authenticated;

-- ===================================================================== the data
-- fastcmp.seed(): varied synthetic data for the old-vs-new comparison (tenant a rich, b small, e empty)
create or replace function fastcmp.seed() returns void
language plpgsql as $$
declare
  ta uuid := tests.tid('a');
  i  int;
  v_today date := (now() at time zone 'Asia/Kolkata')::date;
  v_mid   timestamptz := (v_today::timestamp at time zone 'Asia/Kolkata');   -- India midnight that began today
begin
  perform tests.seed_two_tenants();
  perform tests.seed_crm();
  perform tests.seed_t008();
  perform tests.seed_t009();
  perform tests.seed_orders();
  perform tests.seed_followups();
  perform tests.seed_agents();
  perform tests.cp_pack('a', 'construction_materials');

  -- an empty workspace: an Owner (x1) and a Sales person (x2), nothing else
  insert into public.tenants (id, name, slug) values (tests.tid('e'), 'Tenant E', 'tenant-e');
  insert into public.memberships (tenant_id, user_id, role) values (tests.tid('e'), tests.uid('x1'), 'owner'), (tests.tid('e'), tests.uid('x2'), 'sales');

  -- 120 more companies, contacts and leads in A
  insert into public.companies (id, tenant_id, name, city)
  select tests.rid('fc' || g), ta, 'Firm ' || g, case when g % 3 = 0 then 'City ' || (g % 7) end from generate_series(1, 120) g;
  insert into public.contacts (id, tenant_id, company_id, full_name, phone)
  select tests.rid('fk' || g), ta, tests.rid('fc' || g), 'Person ' || g, '+00 90000 1' || lpad(g::text, 4, '0') from generate_series(1, 120) g;
  insert into public.leads (id, tenant_id, company_id, contact_id, status, created_at, archived_at)
  select tests.rid('fl' || g), ta, tests.rid('fc' || g), tests.rid('fk' || g),
         (array['new', 'in_review', 'new', 'qualified'])[1 + g % 4]::public.lead_status,
         now() - make_interval(hours => g * 2),
         case when g % 17 = 0 then now() end
    from generate_series(1, 120) g;
  -- profiles: some opened by the Owner, some junk
  insert into public.lead_profiles (tenant_id, lead_id, opened_by, junk_reason)
  select ta, tests.rid('fl' || g), case when g % 3 = 0 then array[tests.uid('a_owner')] when g % 5 = 0 then array[tests.uid('a_sales'), tests.uid('a_admin')] else '{}'::uuid[] end,
         case when g % 11 = 0 then 'spam' end
    from generate_series(1, 120) g where g % 2 = 0;

  -- WhatsApp / Instagram enquiries on 40 leads (some revoked)
  insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body)
  select tests.rid('fe' || g || '_' || n), ta, tests.rid('fl' || g), (case when g % 4 = 0 then 'instagram' else 'whatsapp' end)::public.enquiry_channel,
         now() - make_interval(mins => g * 37 + n * 5), case when g % 13 = 0 and n = 2 then '[revoke]' else 'Synthetic message ' || g || '/' || n end
    from generate_series(1, 40) g, generate_series(1, 2) n;

  -- draft quotes and material quotes (copies of the fixture quote)
  for i in 1..6 loop
    insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body) values (tests.rid('fqe' || i), ta, tests.rid('fl' || i), 'email', now() - interval '3 hours', 'Synthetic quote ask ' || i);
    insert into public.requirements (id, tenant_id, enquiry_id) values (tests.rid('fqr' || i), ta, tests.rid('fqe' || i));
    insert into public.quotes (id, tenant_id, quote_no, requirement_id, enquiry_id, lead_id, status, price_list_version_id, policy_version_id, engine_version, request_text,
                               result_text, canonical_hash, customer_kind, delivery_state, gst_supply, as_of, valid_until, due_date, merchandise_net_paise, item_tax_paise,
                               shipping_net_paise, shipping_tax_paise, total_paise, advance_paise, balance_paise, needs_owner_approval, created_at)
    select tests.rid('fq' || i), tenant_id, 100 + i, tests.rid('fqr' || i), tests.rid('fqe' || i), tests.rid('fl' || i), 'draft', price_list_version_id, policy_version_id, engine_version,
           request_text, result_text, repeat(i::text, 64), customer_kind, delivery_state, gst_supply, as_of, valid_until, due_date, 1000 * i, 0, 0, 0, 1000 * i, 0, 1000 * i, false,
           case when i = 3 then v_mid when i = 4 then v_mid - interval '1 microsecond' else now() - make_interval(hours => i) end
      from public.quotes where id = tests.rid('a_quote');
  end loop;

  -- outbox approvals, call requests
  insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, channel, body, gloss_en, language, category, status, reason, request_sha256, created_by, created_at)
  select tests.rid('fo' || g), ta, tests.rid('fl' || g), tests.rid('fk' || g), 'whatsapp', 'Synthetic reply ' || g, 'Synthetic reply ' || g, 'en', 'info',
         case when g % 3 = 0 then 'queued' else 'needs_approval' end, 'category_other', repeat('3', 64), tests.uid('a_owner'), now() - make_interval(mins => g * 11)
    from generate_series(1, 9) g;
  insert into public.call_requests (id, tenant_id, lead_id, contact_id, reason, script_draft, language, status, request_sha256, requested_by, created_at)
  select tests.rid('fr' || g), ta, tests.rid('fl' || g), tests.rid('fk' || g), 'Call about the order', 'Hello, this is about your order', 'en', 'requested', repeat('4', 64), tests.uid('a_sales'), now() - make_interval(mins => g * 13)
    from generate_series(1, 3) g;

  -- campaigns (draft and not)
  insert into public.campaigns (id, tenant_id, name, kind, language, message_text, steps, created_by, status)
  select tests.rid('fcp' || g), ta, 'Reminder ' || g, 'payment_due', 'en', 'Dear {{name}}, a reminder of {{amount}} due on {{due_date}}', '[{"offset_days": 0, "time": "10:00"}]'::jsonb, tests.uid('a_owner'),
         'draft'
    from generate_series(1, 2) g;

  -- calling plans: paused at the cap, planned, running
  insert into public.outreach_batches (id, tenant_id, name, goal, channel, language, status, paused_reason, paused_at, created_by, plan_sha256, approved_by, approved_at)
  values (tests.rid('fb1'), ta, 'Paused plan', 'general', 'call', 'en', 'paused', 'cap_calls', now() - interval '2 hours', tests.uid('a_owner'), repeat('a', 64), tests.uid('a_owner'), now()),
         (tests.rid('fb2'), ta, 'Planned plan', 'general', 'call', 'en', 'planned', null, null, tests.uid('a_owner'), repeat('a', 64), null, null),
         (tests.rid('fb3'), ta, 'Running plan', 'general', 'call', 'en', 'running', null, null, tests.uid('a_owner'), repeat('a', 64), tests.uid('a_owner'), now());

  -- hot-lead handoffs: assigned to Sales or the Owner, reminded or not
  insert into public.outreach_handoffs (id, tenant_id, contact_id, lead_id, assigned_to, summary, notified_at, reminder_sent_at)
  select tests.rid('fh' || g), ta, tests.rid('fk' || g), tests.rid('fl' || g), case when g % 2 = 0 then tests.uid('a_sales') else tests.uid('a_owner') end, 'Wants a site visit soon',
         now() - make_interval(mins => g * 17), case when g % 3 <> 0 then now() - make_interval(mins => g * 7) end
    from generate_series(1, 6) g;

  -- phone calls: live ones, handovers, follow-ups, visit asks, older than 7 days, exactly 7 days
  insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, end_reason, category, captured, follow_up, contact_id, lead_id,
                                  answered_at, ended_at, duration_s, created_at)
  select tests.rid('fp' || g), ta, case when g % 3 = 0 then 'outbound' else 'inbound' end, 'voicelink', true,
         case when g % 3 = 0 then 'sales_followup' else 'inbound' end, 'te', true,
         case when g <= 3 then (array['queued', 'ringing', 'in_progress'])[g] else 'completed' end,
         case when g <= 3 then null when g % 5 = 0 then 'handover' when g % 7 = 0 then 'caller_hung_up' else 'goodbye' end,
         case when g % 11 = 0 then 'do_not_call' end,
         case when g % 4 = 0 then jsonb_build_object('visit_at', '2027-01-05T10:00:00+05:30') when g % 6 = 1 then jsonb_build_object('follow_up', 'question') else '{}'::jsonb end,
         case when g % 9 = 2 then 'asked_to_be_called' end,
         case when g % 8 = 0 then null else tests.rid('fk' || g) end, tests.rid('fl' || g),
         case when g > 3 then now() - make_interval(hours => g * 4) end,
         case when g > 3 then now() - make_interval(hours => g * 4) + interval '2 minutes' end,
         case when g > 3 then 120 else 0 end,
         case when g = 30 then now() - interval '7 days' when g = 31 then now() - interval '7 days 1 second' when g = 32 then v_mid when g = 33 then now() - interval '25 hours'
              else now() - make_interval(hours => g * 4) - interval '3 minutes' end
    from generate_series(1, 45) g;
  -- hung up / not through numbers on some calls
  insert into public.call_back_numbers (tenant_id, call_id, caller_phone, why, seconds, calls, created_at)
  select ta, tests.rid('fp' || g), '+00900001' || lpad(g::text, 4, '0'), case when g % 2 = 0 then 'hung_up' else 'not_through' end, g, 1 + g % 3, now() - make_interval(hours => g)
    from generate_series(7, 28, 7) g;

  -- store visits: today in India (boundaries), proposed by the assistant within 61 days, cancelled
  create temp table fv_plan (g int, s timestamptz, st text) on commit drop;
  insert into fv_plan values (1, v_mid, 'booked'), (2, v_mid + interval '1 day' - interval '1 microsecond', 'booked'), (3, v_mid + interval '1 day', 'confirmed'), (4, v_mid - interval '1 microsecond', 'booked'),
                 (5, v_mid + interval '10 hours', 'arrived'), (6, now() + interval '61 days', 'booked'), (8, now() + interval '60 days', 'booked'), (10, now() + interval '3 days', 'booked'),
                 (12, now() + interval '5 days', 'cancelled'), (14, now() + interval '1 hour', 'booked');
  insert into public.store_visits (id, tenant_id, lead_id, contact_id, visit_date, starts_at, ends_at, source, request_sha256, created_by)
  select tests.rid('fv' || g), ta, tests.rid('fl' || g), tests.rid('fk' || g), (s at time zone 'Asia/Kolkata')::date, s, s + interval '30 minutes',
         case when g % 2 = 0 then 'assistant' else 'staff' end, repeat('5', 64), tests.uid('a_owner')
    from fv_plan;
  update public.store_visits v set status = p.st, confirmed_at = case when p.st = 'confirmed' then now() end, arrived_at = case when p.st = 'arrived' then now() end,
         closed_at = case when p.st = 'cancelled' then now() end, cancel_reason = case when p.st = 'cancelled' then 'Changed plans' end
    from fv_plan p where v.id = tests.rid('fv' || p.g) and p.st <> 'booked';
  -- one exactly at now() (the >= boundary), proposed
  insert into public.store_visits (id, tenant_id, lead_id, visit_date, starts_at, ends_at, status, source, request_sha256, created_by)
  values (tests.rid('fv_now'), ta, tests.rid('fl20'), (now() at time zone 'Asia/Kolkata')::date, now(), now() + interval '30 minutes', 'booked', 'assistant', repeat('5', 64), tests.uid('a_owner'));

  -- orders: a cancelled one with money held, one open
  insert into public.orders (id, tenant_id, order_no, quote_id, enquiry_id, requirement_id, lead_id, order_total_paise, advance_paise, valid_until, policy_version_id)
  select tests.rid('ford' || g), ta, 10 + g, tests.rid('fq' || g), enquiry_id, requirement_id, lead_id, 5000, 0, current_date, policy_version_id
    from public.orders, generate_series(1, 2) g where id = tests.rid('a_order');
  insert into public.order_events (id, tenant_id, order_id, seq, type, prior_state, new_state, occurred_at)
  select tests.rid('foe' || g), ta, tests.rid('ford' || g), 1, 'created', null, 'quote_approved', now() - make_interval(mins => g) from generate_series(1, 2) g;

  -- tasks: running and planned
  insert into public.tasks (id, tenant_id, instruction, language, created_by, status)
  select tests.rid('ft' || g), ta, 'Ask the suppliers for the price ' || g, 'en', tests.uid('a_owner'), 'planned' from generate_series(1, 2) g;
  insert into public.tasks (id, tenant_id, instruction, language, created_by, plan) values (tests.rid('ft5'), ta, 'Call the new leads', 'en', tests.uid('a_owner'), '{"contacts_total": 0}'::jsonb);
  insert into public.tasks (id, tenant_id, instruction, language, created_by, origin) values (tests.rid('ft6'), ta, 'Call the old leads', 'en', tests.uid('a_owner'), 'conversation');
  insert into public.tasks (id, tenant_id, instruction, language, created_by) select tests.rid('ft' || g), ta, 'Ask again ' || g, 'en', tests.uid('a_owner') from generate_series(3, 4) g;
  insert into public.tasks (id, tenant_id, instruction, language, created_by) values (tests.rid('ft7'), ta, 'Ask once more', 'en', tests.uid('a_owner'));
  update public.tasks set status = 'running', approved_at = now() where id = tests.rid('ft3');
  update public.tasks set status = 'paused', approved_at = now(), pause_reason = 'cap' where id = tests.rid('ft4');
  update public.tasks set status = 'paused', approved_at = now(), pause_reason = 'owner' where id = tests.rid('ft7');
end $$;

-- stage 2: seven new calls whose callers hung up / did not get through, the newest items of all: two contacts share a number (the older one is named), one caller's only contact
-- is on the do-not-call list (suppressed: no item), one number matches nobody ('A caller'), one is kept exactly 7 days (gone) and one 6 days 23 hours (kept)
create or replace function fastcmp.stage2() returns void
language plpgsql as $$
declare
  ta uuid := tests.tid('a');
begin
  insert into public.contacts (id, tenant_id, full_name, phone, created_at) values (tests.rid('fk14_older'), ta, 'Person 14 older', '+00 90000 10014', now() - interval '30 days'),
                                                                                  (tests.rid('fk14_newer'), ta, 'Person 14 newer', '+00 9000010014', now());
  update public.contacts set suppressed_at = now(), suppression_reason = 'opted_out' where id = tests.rid('fk21');
  insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, end_reason, answered_at, ended_at, duration_s)
  select tests.rid('h' || n), ta, 'inbound', 'voicelink', true, 'inbound', 'te', true, 'completed', 'caller_hung_up', now() - interval '1 minute', now() - make_interval(secs => n), 5
    from generate_series(1, 7) n;
  insert into public.call_back_numbers (tenant_id, call_id, caller_phone, why, seconds, calls, created_at)
  values (ta, tests.rid('h1'), '+009000010007', 'not_through', 3, 1, now() - interval '1 hour'),
         (ta, tests.rid('h2'), '+009000010014', 'hung_up', 4, 2, now() - interval '1 hour'),
         (ta, tests.rid('h3'), '+009000010021', 'not_through', 5, 1, now() - interval '1 hour'),
         (ta, tests.rid('h4'), '+0090000199999', 'hung_up', 6, 1, now() - interval '1 hour'),
         (ta, tests.rid('h5'), '+009000010034', 'hung_up', 7, 1, now() - interval '7 days'),
         (ta, tests.rid('h6'), '+009000010036', 'not_through', null, 3, now() - interval '6 days 23 hours'),
         (ta, tests.rid('h7'), '+009000010028', 'hung_up', 8, 1, now() - interval '1 hour');
  -- one call that is BOTH a follow-up owed (the caller asked to be called) and a hung-up caller: two items, the same time, the same id; the newest of all
  insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, end_reason, follow_up, answered_at, ended_at, duration_s)
  values (tests.rid('h8'), ta, 'inbound', 'voicelink', true, 'inbound', 'te', true, 'completed', 'caller_hung_up', 'asked_to_be_called', now() - interval '1 minute', now() - interval '500 milliseconds', 20);
  insert into public.call_back_numbers (tenant_id, call_id, caller_phone, why, seconds, calls, created_at) values (ta, tests.rid('h8'), '+009000010008', 'hung_up', 20, 1, now() - interval '1 hour');
end $$;

-- one read as a person ('anon': no token); a refusal comes back as {"error": sqlstate, "message": ...} so that old and new refusals are compared too.
-- 'definer:<name>': that person's token but the owner's role, as today_summary runs inside nav_counts (no row policy: the other way of finding a hung-up caller's name)
create function fastcmp.ask(p_user text, p_fn text, p_tenant text) returns jsonb language plpgsql as $$
declare q text := format('select %s(%L)', p_fn, tests.tid(p_tenant)); v jsonb;
begin
  perform tests.set_identity(case when p_user = 'anon' then null else tests.uid(replace(p_user, 'definer:', '')) end);
  if p_user like 'definer:%' then reset role; end if;
  begin execute q into v; exception when others then v := jsonb_build_object('error', sqlstate, 'message', replace(sqlerrm, '_old', '')); end;   -- the copies' names out of the message
  reset role; perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return v;
end $$;
-- the old answer as the new one must be: needs_you ordered by (at desc, id, kind)
create function fastcmp.resort(p jsonb) returns jsonb language sql immutable as $$
  select case when jsonb_typeof(p -> 'needs_you') = 'array'
              then jsonb_set(p, '{needs_you}', (select coalesce(jsonb_agg(x order by (x ->> 'at')::timestamptz desc, (x ->> 'id')::uuid, x ->> 'kind'), '[]'::jsonb) from jsonb_array_elements(p -> 'needs_you') x))
              else p end $$;
-- one read of any SQL as a person, a refusal as {"error": sqlstate}
create function fastcmp.ask_sql(p_user text, p_sql text) returns jsonb language plpgsql as $$
declare v jsonb;
begin
  perform tests.set_identity(tests.uid(p_user));
  begin execute p_sql into v; exception when others then v := jsonb_build_object('error', sqlstate); end;
  reset role; perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return v;
end $$;
-- the API's rule (routes._rows_not_calls + service.visit_repeats + telephony same_callers): needs_you not a number or < 2: null (not looked for). Else asked = the visit_requested
-- items about a call in the Today answer p_today_fn gives this person; fewer than 2: 0. Else each asked call gets the number call_back_numbers_for gives THIS person (a refusal =
-- none); known = (number, str(ref)[:16]) of those with one; repeats = len(known) - len(set(known)).
create function fastcmp.api_repeats(p_user text, p_tenant text, p_needs jsonb, p_today_fn text) returns int language plpgsql as $$
declare t jsonb; ids uuid[]; nums jsonb; r int;
begin
  if jsonb_typeof(p_needs) is distinct from 'number' or p_needs::int < 2 then return null; end if;
  t := fastcmp.ask(p_user, p_today_fn, p_tenant);
  select array_agg((x -> 'target' ->> 'id')::uuid) into ids from jsonb_array_elements(t -> 'needs_you') x where x ->> 'kind' = 'visit_requested' and x -> 'target' ->> 'type' = 'phone_call';
  if coalesce(cardinality(ids), 0) < 2 then return 0; end if;
  nums := fastcmp.ask_sql(p_user, format('select public.call_back_numbers_for(%L, %L::uuid[])', tests.tid(p_tenant), ids));
  if nums ? 'error' then nums := '[]'::jsonb; end if;
  with who as (select distinct on (y ->> 'call_id') y ->> 'call_id' as call_id, y ->> 'phone' as phone from jsonb_array_elements(nums) y),
       known as (select w.phone, left(coalesce(x ->> 'ref', 'None'), 16) as minute
                   from jsonb_array_elements(t -> 'needs_you') x join who w on w.call_id = x -> 'target' ->> 'id'
                  where x ->> 'kind' = 'visit_requested' and x -> 'target' ->> 'type' = 'phone_call')
  select count(*) - (select count(*) from (select distinct phone, minute from known) d) into r from known;
  return r;
end $$;
-- the expected new nav_counts: the old answer plus visit_repeats (needs_you unchanged: the gross count)
create function fastcmp.expected_nav(p_user text, p_tenant text) returns jsonb language plpgsql as $$
declare o jsonb := fastcmp.ask(p_user, 'fastcmp.nav_counts_old', p_tenant);
begin
  if o ? 'error' then return o; end if;
  return o || jsonb_build_object('visit_repeats', fastcmp.api_repeats(p_user, p_tenant, o -> 'needs_you', 'fastcmp.today_summary_old'));
end $$;
-- the badge a person sees: 'old' = the API of before on the old database, 'old_api' = the API of before on the new database (it ignores visit_repeats and subtracts what it reads
-- from today_summary itself), 'new_api' = the new API on the new database (needs_you - visit_repeats when the key holds a number)
create function fastcmp.badge(p_user text, p_tenant text, p_way text) returns text language plpgsql as $$
declare n jsonb; r int;
begin
  n := fastcmp.ask(p_user, case p_way when 'old' then 'fastcmp.nav_counts_old' else 'public.nav_counts' end, p_tenant);
  if n ? 'error' then return 'refused'; end if;
  if p_way = 'new_api' then
    r := case when jsonb_typeof(n -> 'visit_repeats') = 'number' then (n ->> 'visit_repeats')::int end;
  else
    r := fastcmp.api_repeats(p_user, p_tenant, n -> 'needs_you', case p_way when 'old' then 'fastcmp.today_summary_old' else 'public.today_summary' end);
  end if;
  return case when r is null then n ->> 'needs_you' else greatest(0, (n ->> 'needs_you')::int - r)::text end;
end $$;
create function fastcmp.badges(p_label text) returns setof text language sql as $$
  select is(fastcmp.badge(u, 'b', w), fastcmp.badge(u, 'b', 'old'), p_label || ' the badge of ' || u || ': ' || w || ' on the new database = the API of before on the old one')
    from unnest(array['b_owner', 'b_admin', 'b_sales', 'b_viewer', 'outsider']) u, unnest(array['old_api', 'new_api']) w
$$;
create function fastcmp.same(p_label text) returns setof text language sql as $$
  select is(fastcmp.ask(u, 'public.today_summary', t), fastcmp.resort(fastcmp.ask(u, 'fastcmp.today_summary_old', t)), p_label || ' today_summary ' || u || ' in ' || t)
    from unnest(array['a_owner', 'a_owner2', 'a_admin', 'a_sales', 'a_viewer', 'b_owner', 'b_admin', 'b_sales', 'b_viewer', 'dual', 'x1', 'x2', 'outsider', 'anon',
                      'definer:a_owner', 'definer:a_sales', 'definer:a_viewer', 'definer:b_owner', 'definer:x1']) u, unnest(array['a', 'b', 'e']) t
  union all
  select is(fastcmp.ask(u, 'public.nav_counts', t), fastcmp.expected_nav(u, t), p_label || ' nav_counts ' || u || ' in ' || t)
    from unnest(array['a_owner', 'a_owner2', 'a_admin', 'a_sales', 'a_viewer', 'b_owner', 'b_admin', 'b_sales', 'b_viewer', 'dual', 'x1', 'x2', 'outsider', 'anon']) u, unnest(array['a', 'b', 'e']) t
$$;

select fastcmp.seed();

-- A. every person in every workspace: the same answer, the same refusal
select fastcmp.same('A');

-- B. the hung-up callers come to the top
select fastcmp.stage2();
select fastcmp.same('B');
select is((select string_agg(x ->> 'customer', ',' order by x ->> 'customer') from jsonb_array_elements(fastcmp.ask('a_owner', 'public.today_summary', 'a') -> 'needs_you') x where x ->> 'kind' = 'hung_up' and x ->> 'id' like any (select tests.rid('h' || n)::text from generate_series(1, 7) n)),
          'A caller,Person 14 older,Person 28,Person 36,Person 7', 'B1 the hung-up items are seen: the older of two contacts with one number is named, nobody = "A caller", the suppressed one and the 7-day one are not there');
select is((select count(*)::int from jsonb_array_elements(fastcmp.ask('a_sales', 'public.today_summary', 'a') -> 'needs_you') x where x ->> 'kind' = 'hung_up' and x ->> 'id' like any (select tests.rid('h' || n)::text from generate_series(1, 7) n)), 5, 'B2 Sales sees them too');
select is((select count(*)::int from jsonb_array_elements(fastcmp.ask('a_viewer', 'public.today_summary', 'a') -> 'needs_you') x where x ->> 'kind' = 'hung_up'), 0, 'B3 a Viewer does not');
select is((select string_agg(x ->> 'kind', ',' order by n) || case when max(n) = min(n) + 1 then ' (side by side)' else ' (apart)' end
             from jsonb_array_elements(fastcmp.ask(u, 'public.today_summary', 'a') -> 'needs_you') with ordinality e(x, n) where x ->> 'id' = tests.rid('h8')::text),
          'follow_up_owed,hung_up (side by side)', 'B5 one call, two items at the same time: the follow-up owed first, then the hung-up caller (kind is the last tie-break) for ' || u)
  from unnest(array['a_owner', 'a_sales', 'definer:a_owner']) u;
select is((select string_agg(x ->> 'customer', ',' order by x ->> 'customer') from jsonb_array_elements(fastcmp.ask('definer:a_owner', 'public.today_summary', 'a') -> 'needs_you') x where x ->> 'kind' = 'hung_up' and x ->> 'id' like any (select tests.rid('h' || n)::text from generate_series(1, 7) n)),
          'A caller,Person 14 older,Person 28,Person 36,Person 7', 'B4 the same names without the row policy (the index way, as inside nav_counts)');

-- D. the counts really are 0, 1 and 2+, and the edges were seeded
select is(fastcmp.ask('x1', 'public.today_summary', 'e') -> 'cards' ->> 'waiting', '0', 'D1 the empty workspace: 0');
select is(fastcmp.ask('b_owner', 'public.nav_counts', 'b') ->> 'needs_you', '1', 'D2 the small workspace''s Owner: 1');
select ok((fastcmp.ask('a_owner', 'public.nav_counts', 'a') ->> 'needs_you')::int >= 2, 'D3 the rich workspace''s Owner: 2+');
select ok((fastcmp.ask('a_owner', 'public.nav_counts', 'a') ->> 'visits_today')::int >= 2 and (fastcmp.ask('a_owner', 'public.nav_counts', 'a') ->> 'lead_desk_waiting')::int >= 2
          and (fastcmp.ask('a_owner', 'public.nav_counts', 'a') ->> 'ai_team_working')::int >= 3, 'D4 visits today, Lead Desk and helpers at work are counted');
select is(fastcmp.ask('outsider', 'public.nav_counts', 'a') ->> 'error', '42501', 'D5 a non-member is still refused');
select is(fastcmp.ask('b_owner', 'public.today_summary', 'a') ->> 'error', '42501', 'D6 so is another workspace''s Owner');

-- V. the visit requests repeated, in workspace B: the badge counts rows, not calls (the API's rule, now in nav_counts)
create function fastcmp.visit_call(p_key text, p_visit text, p_phone text) returns void language plpgsql as $$
begin
  insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, end_reason, captured, answered_at, ended_at, duration_s)
  values (tests.rid(p_key), tests.tid('b'), 'inbound', 'voicelink', true, 'inbound', 'te', true, 'completed', 'goodbye', jsonb_build_object('visit_at', p_visit), now() - interval '5 minutes', now() - interval '4 minutes', 60);
  if p_phone is not null then
    insert into public.call_back_numbers (tenant_id, call_id, caller_phone, created_at) values (tests.tid('b'), tests.rid(p_key), p_phone, now() - interval '4 minutes');
  end if;
end $$;
create function fastcmp.repeats(p_user text) returns text language sql as $$
  select coalesce(fastcmp.ask(p_user, 'public.nav_counts', 'b') ->> 'visit_repeats', 'null') || '/' || coalesce(fastcmp.ask(p_user, 'public.nav_counts', 'b') ->> 'needs_you', 'null') $$;
select is(fastcmp.repeats('b_owner'), 'null/1', 'V0 one thing waits: visit_repeats null, needs_you as counted');
select fastcmp.badges('V0');
select fastcmp.visit_call('v1', '2027-02-01T11:00:00+05:30', '+009000020001');
select is(fastcmp.repeats('b_owner'), '0/2', 'V1 two things wait, one visit request: 0');
select fastcmp.badges('V1');
select fastcmp.visit_call('v2', '2027-02-01T11:30:00+05:30', '+009000020001');
select fastcmp.same('V2');
select fastcmp.badges('V2');
select is(fastcmp.repeats('b_owner'), '0/3', 'V2 the same number, another minute: 0');
select fastcmp.visit_call('v3', '2027-02-01T11:00:00+05:30', '+009000020003');
select fastcmp.same('V3');
select fastcmp.badges('V3');
select is(fastcmp.repeats('b_owner'), '0/4', 'V3 another number, the same minute: 0');
select fastcmp.visit_call('v4', '2027-02-01T11:00:00+05:30', null);
select fastcmp.same('V4');
select fastcmp.badges('V4');
select is(fastcmp.repeats('b_owner'), '0/5', 'V4 no kept number: a person of its own, 0');
select fastcmp.visit_call('v5', '2027-02-01T11:00:45+05:30', '+009000020001');
select fastcmp.same('V5');
select fastcmp.badges('V5');
select is(fastcmp.repeats('b_owner'), '1/6', 'V5 the same number, the same minute (other seconds): 1 (needs_you stays the gross 6)');
select is(fastcmp.repeats('b_sales'), '1/5', 'V6 Sales: the same repeat (Sales does not see the follow-up draft)');
select is(fastcmp.repeats('b_viewer'), 'null/0', 'V7 a Viewer: nothing waits for them, null');
select is(fastcmp.badge('b_owner', 'b', 'new_api'), '5', 'V7b the Owner''s badge: 6 waiting, 1 repeat = 5 rows');
select is(fastcmp.ask('outsider', 'public.nav_counts', 'b') ->> 'error', '42501', 'V8 a non-member is refused');
update public.call_back_numbers set created_at = now() - interval '15 days' where call_id = tests.rid('v5');
select fastcmp.same('V9');
select fastcmp.badges('V9');
select is(fastcmp.repeats('b_owner'), '0/6', 'V9 a kept number past its 14 days is not read: 0');

-- C. the reply-price and low-balance cards (both helpers stubbed, rolled back with the test): no card, a card that hides "credits low", a card that does not
create or replace function app.today_reply_price(p_tenant uuid) returns table(kind text, id uuid, ref text, at timestamptz) language sql stable security definer set search_path = '' as $$
  select x.k, md5('rp:' || x.k)::uuid, '300|300|0.15|1|2027-01-31', now() - interval '1 minute'
    from (select nullif(current_setting('fastcmp.rp', true), '') as k) x
   where x.k is not null and auth.uid() is not null and app.has_tenant_role(p_tenant, array['owner', 'admin']::public.app_role[]) $$;
create or replace function app.today_credits_low(p_tenant uuid) returns table(id uuid, at timestamptz) language sql stable security definer set search_path = '' as $$
  select md5('credits_low:' || p_tenant::text)::uuid, now() - interval '2 minutes'
   where current_setting('fastcmp.cl', true) = 'on' and auth.uid() is not null and app.has_tenant_role(p_tenant, array['owner', 'admin']::public.app_role[]) $$;
select set_config('fastcmp.cl', 'on', true);
select fastcmp.same('C0');
select ok(fastcmp.ask('a_owner', 'public.today_summary', 'a') -> 'needs_you' @> '[{"kind": "credits_low"}]', 'C1 low balance alone: the card is there');
select set_config('fastcmp.rp', 'reply_credits_low', true);
select fastcmp.same('C2');
select ok(not (fastcmp.ask('a_owner', 'public.today_summary', 'a') -> 'needs_you' @> '[{"kind": "credits_low"}]')
          and fastcmp.ask('a_owner', 'public.today_summary', 'a') -> 'needs_you' @> '[{"kind": "reply_credits_low"}]', 'C3 a reply-credits card hides it');
select set_config('fastcmp.rp', 'reply_free_80', true);
select fastcmp.same('C4');
select ok(fastcmp.ask('a_admin', 'public.today_summary', 'a') -> 'needs_you' @> '[{"kind": "credits_low"}, {"kind": "reply_free_80"}]', 'C5 another reply card does not');

-- E. the same security, settings and grants
select is((select array_agg(p.proname || ':' || p.prosecdef || ':' || p.provolatile::text || ':' || array_to_string(p.proconfig, ',') || ':' || format_type(p.prorettype, null) order by p.proname)
             from pg_proc p where p.oid in ('public.today_summary(uuid)'::regprocedure, 'public.nav_counts(uuid)'::regprocedure)),
          array['nav_counts:true:s:search_path="":jsonb', 'today_summary:false:s:search_path="":jsonb'], 'E1 nav_counts a definer, today_summary the caller, both stable with an empty search_path');
select is(array[has_function_privilege('anon', 'public.today_summary(uuid)', 'execute'), has_function_privilege('authenticated', 'public.today_summary(uuid)', 'execute'),
                has_function_privilege('service_role', 'public.today_summary(uuid)', 'execute'),
                has_function_privilege('anon', 'public.nav_counts(uuid)', 'execute'), has_function_privilege('authenticated', 'public.nav_counts(uuid)', 'execute'),
                has_function_privilege('service_role', 'public.nav_counts(uuid)', 'execute')],
          array[false, true, true, false, true, true], 'E2 anon may not, a signed-in person and the service may');

select * from finish();
rollback;
