-- fast-reads PR 2 (30 Dec 2026): leaner bodies for the two slowest reads, public.today_summary (mean 79 ms on production) and public.nav_counts (97 ms; it calls today_summary).
-- The same signatures, return types, security mode, search_path and grants (re-stated below as they were); the same JSON keys, types, rows and role rules, with two decided changes:
--   * today_summary's needs_you is ordered by (at desc, id, kind): kind is the last tie-break. Two items of one call with the same time (a follow-up owed and a hung-up caller) were
--     never ordered among themselves; now they always come in the same order.
--   * nav_counts ADDS the key `visit_repeats`: the count the API made with a second Today read and a numbers read (app/today/routes.py _rows_not_calls, app/today/service.py
--     visit_repeats, telephony same_callers -> call_back_numbers_for), now in the database so the API need not read Today again. needs_you < 2: null. Fewer than two visit
--     requests: 0. Else the visit requests whose call has a kept number (call_back_numbers_for, asked as the caller: its roles, its expiry) are grouped by (number, the visit
--     time to the minute); visit_repeats = how many only repeat one. `needs_you` stays the GROSS count, exactly as before: the API subtracts (an API of before this file ignores
--     the key and subtracts by itself, so the two go live in either order).
-- What made them slow:
--   * today_summary, a hung-up caller's name: the old lateral normalised the phone of EVERY contact of the workspace for EVERY kept call-back number, twice (app.phone_norm, a
--     plpgsql function; under the row policy of contacts the expression index contacts_phone_norm_idx cannot be used because the function is not leakproof). Now each kept number
--     and, under the row policy, each contact is normalised once (materialized CTEs); without the row policy (inside nav_counts, a definer) the index answers it as before.
--     row_security_active('public.contacts') picks the way; both ways give the same first contact (suppressed last, then oldest, then id).
--   * today_summary: app.today_reply_price is read once (it was read twice: its own item and the "not exists" of credits_low).
--   * nav_counts: app.module_enabled for quotes / materials asked once each (it was asked twice each), tasks and calling plans counted in one pass each with FILTER; the same role gates.
-- Way back: re-create both functions as they were before this file; their bodies are copied verbatim in supabase/tests/database/525_fast_nav_today.test.sql (fastcmp.*_old).
-- The API (NavCountsOut.visit_repeats) takes the key when present and subtracts it from needs_you; without the key it counts as before.

-- patched-in-place-ok: public.today_summary (started from its LIVE definition read on 30 Dec 2026, md5(prosrc) 246a05ab725857b63ed8880eef197ce2, which already carries the in-place patch of 20261231180000_vb_visit_from_call.sql; the visit_requested rows from calls are kept unchanged below)
-- patched-in-place-ok: public.nav_counts (started from its LIVE definition read on 30 Dec 2026, md5(prosrc) fb46dd7b5eb16e39914808c6edbd4b85, which already carries the in-place patch of 20261231200000_nc_lead_desk_waiting.sql; the lead_desk_waiting count is kept unchanged below)

CREATE OR REPLACE FUNCTION public.today_summary(p_tenant_id uuid)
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
  v_rls     boolean;
begin
  if auth.uid() is null or p_tenant_id is null or not (select app.is_tenant_member(p_tenant_id)) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  v_decider := (select app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]));
  v_owner   := (select app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]));
  v_reader  := (select app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]));

  -- fast-reads (998891): the reply-price rows are read once (they were read twice), and a hung-up caller's name is found with each phone number normalised ONCE: under the
  -- row policy of contacts (a person's own read) the expression index cannot be used, and the old lateral ran app.phone_norm contacts x numbers x 2 times. Without the row
  -- policy (inside nav_counts, a definer) the index answers it, as before. The same rows, the same order, the same first contact either way.
  -- The list is ordered by time, id and then kind: two items about one call with the same time (a follow-up owed and a hung-up caller) now always come in the same order.
  v_rls := row_security_active('public.contacts');
  with reply_price as materialized (
    select z.kind, z.id, z.ref, z.at from app.today_reply_price(p_tenant_id) z where v_decider
  ), hung as materialized (
    select pc.id, n.why, n.seconds, n.calls, pc.ended_at, pc.created_at, app.phone_norm(n.caller_phone) as phone_key
      from public.call_back_numbers n
      join public.phone_calls pc on pc.tenant_id = n.tenant_id and pc.id = n.call_id
     where v_reader and n.tenant_id = p_tenant_id and n.why is not null and n.cleared_at is null and n.caller_phone ~ '^\+[0-9]{8,15}$' and n.created_at > now() - app.call_back_days(n.why)
       and pc.handled_at is null
  ), hung_contacts as materialized (
    select c.full_name, c.suppressed_at, c.created_at, c.id, app.phone_norm(c.phone) as phone_key
      from public.contacts c
     where v_rls and c.tenant_id = p_tenant_id and c.erased_at is null and c.archived_at is null and c.phone is not null and exists (select 1 from hung)
  ), items as (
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
     where v_decider and not exists (select 1 from reply_price rx where rx.kind in ('reply_free_used_add_credits', 'reply_credits_low', 'reply_credits_empty'))
    union all
    select rp.kind, rp.id, 'WhatsApp'::text, null::text, 'followup_desk', rp.ref, null::bigint, rp.at, 'billing', p_tenant_id
      from reply_price rp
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
    select 'hung_up', h.id, coalesce(k.full_name, 'A caller'), null::text, 'followup_desk',
           h.why || '|' || coalesce(h.seconds, 0)::text || '|' || h.calls::text, null::bigint, coalesce(h.ended_at, h.created_at), 'phone_call', h.id
      from hung h
      left join lateral ((select c.full_name, c.suppressed_at from hung_contacts c where v_rls and c.phone_key = h.phone_key order by c.suppressed_at nulls last, c.created_at, c.id limit 1)
                         union all
                         (select c.full_name, c.suppressed_at from public.contacts c where not v_rls and c.tenant_id = p_tenant_id and c.erased_at is null and c.archived_at is null and c.phone is not null
                             and app.phone_norm(c.phone) = h.phone_key order by c.suppressed_at nulls last, c.created_at, c.id limit 1)) k on true
     where k.suppressed_at is null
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
    (select * from items where kind <> 'refusal_to_check' order by at desc, id, kind limit 20) union all (select * from items where kind = 'refusal_to_check' order by at desc, id, kind limit 20)
  )
  select (select count(*) from items)::integer,
         coalesce((select jsonb_agg(jsonb_build_object('kind', t.kind, 'id', t.id, 'customer', t.customer, 'city', t.city, 'agent', t.agent,
                                                       'ref', t.ref, 'amount_paise', t.amount_paise, 'at', t.at,
                                                       'target', jsonb_build_object('type', t.target_type, 'id', t.target_id)) order by t.at desc, t.id, t.kind) from top t), '[]'::jsonb)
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

revoke all on function public.today_summary(uuid) from public, anon;
grant execute on function public.today_summary(uuid) to authenticated;

CREATE OR REPLACE FUNCTION public.nav_counts(p_tenant_id uuid)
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
  v_quotes    boolean;   -- the quotes / materials parts (asked once each, only for the Owner and an Admin)
  v_materials boolean;
  v_tasks_running bigint;
  v_tasks_planned bigint;
  v_tasks_paused  bigint;
  v_batches_running bigint;
  v_batches_planned bigint;
  v_summary jsonb;
  v_asked   uuid[];
  v_numbers jsonb;
  v_repeats integer;   -- the visit requests that only repeat another one (null = not counted: fewer than two things wait)
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_tenant_member(p_tenant_id) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  v_owner  := app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]);
  v_admin  := app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]);
  v_writer := app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]);

  -- fast-reads (998891): the parts are asked once each, and tasks and calling plans are counted in one pass each (the same rules, the same role gates)
  if v_admin then
    v_quotes    := app.module_enabled(p_tenant_id, 'quotes');
    v_materials := app.module_enabled(p_tenant_id, 'materials');
  end if;
  select count(*) filter (where k.status = 'running'),
         count(*) filter (where v_owner and k.status = 'planned' and k.origin = 'screen' and not app.plan_is_empty(k)),
         count(*) filter (where v_admin and k.status = 'paused' and k.pause_reason in ('cap', 'daily_limit'))
    into v_tasks_running, v_tasks_planned, v_tasks_paused
    from public.tasks k where k.tenant_id = p_tenant_id;
  select count(*) filter (where v_admin and b.status = 'running'),
         count(*) filter (where v_owner and b.status = 'planned')
    into v_batches_running, v_batches_planned
    from public.outreach_batches b where b.tenant_id = p_tenant_id;

  -- Today's own number (its role rules inside); the Lead Finder's prospects are NOT in it (the web adds them)
  v_summary := public.today_summary(p_tenant_id);
  v_needs := ((v_summary -> 'cards' ->> 'waiting'))::integer;

  -- fast-reads (998891): how many visit requests only repeat another one, as the API counted them with a second Today read (app/today/routes.py _rows_not_calls, service.visit_repeats): when two things or more
  -- wait, the visit requests from ONE kept number (call_back_numbers_for, as the caller: its roles, its expiry) for the same minute are one row. A call without a kept number is a person of its own.
  -- Fewer than two visit requests: 0. The ref is read as the API reads it (str(): a missing one is 'None'). needs_you stays the gross count; the API subtracts.
  if v_needs >= 2 then
    select array_agg((x -> 'target' ->> 'id')::uuid) into v_asked
      from jsonb_array_elements(v_summary -> 'needs_you') x
     where x ->> 'kind' = 'visit_requested' and x -> 'target' ->> 'type' = 'phone_call';
    if coalesce(cardinality(v_asked), 0) < 2 then
      v_repeats := 0;
    else
      begin
        v_numbers := public.call_back_numbers_for(p_tenant_id, v_asked);
      exception when others then
        v_numbers := '[]'::jsonb;   -- the API's read gives no numbers then (a Viewer, for one)
      end;
      select count(*) - count(distinct (k.phone, k.minute)) into v_repeats
        from (select z.phone, left(coalesce(x ->> 'ref', 'None'), 16) as minute
                from jsonb_array_elements(v_summary -> 'needs_you') x
                join lateral (select y ->> 'phone' as phone from jsonb_array_elements(v_numbers) y where y ->> 'call_id' = x -> 'target' ->> 'id' limit 1) z on true
               where x ->> 'kind' = 'visit_requested' and x -> 'target' ->> 'type' = 'phone_call') k;
    end if;
  end if;

  v_out := jsonb_build_object(
    'needs_you', v_needs,   -- the gross count, as before: the API subtracts visit_repeats (an API of before this file ignores the key and subtracts by itself)
    'visit_repeats', v_repeats,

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

    'quotes_waiting', case when v_admin and (v_quotes or v_materials) then
        ((case when v_quotes then (select count(*) from public.quotes q where q.tenant_id = p_tenant_id and q.status = 'draft') else 0 end)
         + (case when v_materials then (select count(*) from public.material_quotes m where m.tenant_id = p_tenant_id and m.status = 'draft') else 0 end))::integer end,

    -- helpers busy right now: agent runs (the Owner and an Admin see everyone's, others their own, as RLS), tasks and calling plans running, Lead Finder searches under way
    'ai_team_working',
        ((select count(*) from public.agent_runs r where r.tenant_id = p_tenant_id and r.status = 'running' and r.expires_at > now() and (v_admin or r.started_by = auth.uid()))
         + v_tasks_running
         + (case when v_admin then v_batches_running else 0 end)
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
        (case when v_owner then app.ask_first_count(p_tenant_id) + v_batches_planned
                              + v_tasks_planned else 0 end)
      + (case when v_admin then (select count(distinct i.batch_id) from public.outreach_items i where i.tenant_id = p_tenant_id and i.batch_id is not null and i.status = 'waiting'
                                   and i.next_action = 'call' and i.attempts >= 1 and i.last_result = 'connected' and i.next_at <= now())
                              + (select count(*) from public.outreach_rules r where r.tenant_id = p_tenant_id and not r.active and r.paused_reason in ('cap_calls', 'cap_minutes'))
                              + v_tasks_paused else 0 end)
      + (case when v_writer then (select count(*) from public.outreach_handoffs h where h.tenant_id = p_tenant_id and h.acted_at is null and h.reminder_sent_at is null
                                   and (v_admin or h.assigned_to = auth.uid())) else 0 end),
    'plan', (select t.plan from public.tenants t where t.id = p_tenant_id),
    'as_of', now()
  );
  return v_out;
end;
$function$
;

revoke all on function public.nav_counts(uuid) from public, anon;
grant execute on function public.nav_counts(uuid) to authenticated;
