-- demo businesses out of the ops totals (30 Dec 2026, planner): the staff Overview (public.admin_overview) counts customers' businesses only. A workspace marked demo (app.operator_set_demo:
-- the owner's test businesses, demo accounts) is left out of: the businesses badge, active businesses, added this week, on the free start, and calls today. It stays VISIBLE, with its "demo"
-- badge, in the businesses lists (here the recently active list, admin.business_row; the businesses page and the usage page are unchanged). Unchanged on purpose: health (a failure is a failure),
-- MRR, revenue and our costs (real money; a demo has no plan or invoice, and its provider cost is a real cost). The alert "running out of credits" already leaves out exempt workspaces.
-- Same signature, security, search_path and grants (re-stated below as on production). Way back: re-create the function from docs/releases/rollback-998894-demo-out-of-ops.sql.

-- patched-in-place-ok: public.admin_overview (started from its LIVE definition read on production on 30 Dec 2026, md5(prosrc) 8cb02ccfe0f4b09a91a37e76f43c8b51; the only changes are the five "not demo" filters)

-- the function must still be exactly the body this file started from: stop otherwise
do $$
begin
  if (select md5(prosrc) from pg_proc where oid = 'public.admin_overview()'::regprocedure) is distinct from '8cb02ccfe0f4b09a91a37e76f43c8b51' then
    raise exception '20261231998894: public.admin_overview is not the body this migration started from (md5 8cb02ccf...): stopping';
  end if;
end $$;

CREATE OR REPLACE FUNCTION public.admin_overview()
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  v_staff     admin.staff;
  v_money     boolean;
  v_today     timestamptz := date_trunc('day', now() at time zone 'Asia/Kolkata') at time zone 'Asia/Kolkata';
  v_month     timestamptz := date_trunc('month', now() at time zone 'Asia/Kolkata') at time zone 'Asia/Kolkata';
  v_total     integer;
  v_active    integer;
  v_new_week  integer;
  v_free_only integer;
  v_mrr       bigint;
  v_calls     integer;
  v_conn      integer;
  v_rev       bigint;
  v_cost      bigint;
  v_cost_from timestamptz;
  v_open      integer;
  v_calls_h   integer;
  v_failed_h  integer;
  v_wa_failed integer;
  v_stuck     integer;
  v_comp      jsonb := '[]'::jsonb;
  v_issues    integer := 0;
  v_state     text;
  v_compliance integer;
begin
  v_staff := admin.staff_check(array['owner', 'support', 'finance']);
  v_money := v_staff.role in ('owner', 'finance');

  select count(*) into v_total from public.tenants t where t.archived_at is null and not t.demo;
  select count(*) into v_active from pricing.subscriptions s join public.tenants t on t.id = s.tenant_id where s.status = 'active' and t.archived_at is null and not t.demo;
  select count(*) into v_new_week from public.tenants t where t.archived_at is null and not t.demo and t.created_at > now() - interval '7 days';
  select count(*) into v_free_only from pricing.free_starts f join public.tenants t on t.id = f.tenant_id
   where t.archived_at is null and not t.demo and not exists (select 1 from pricing.subscriptions s where s.tenant_id = f.tenant_id and s.status <> 'cancelled');
  select coalesce(sum(case s.interval when 'monthly' then p.monthly_paise else (p.yearly_paise + 6) / 12 end), 0) into v_mrr
    from pricing.subscriptions s join pricing.plans p on p.id = s.plan_id where s.status <> 'cancelled';
  select count(*), count(*) filter (where c.answered_at is not null) into v_calls, v_conn
    from public.phone_calls c where c.created_at >= v_today and not coalesce(c.simulated, false)
     and not exists (select 1 from public.tenants dt where dt.id = c.tenant_id and dt.demo);   -- a demo business's calls are not customers' calls
  select coalesce(sum(i.subtotal_paise), 0) into v_rev from pricing.invoices i where i.issued_at >= v_month;
  select coalesce(sum(u.cost_paise), 0), min(u.occurred_at) into v_cost, v_cost_from from ops.provider_usage u where u.occurred_at >= v_month;
  select count(*) into v_open from admin.support_tickets k where k.status in ('open', 'waiting');

  -- health: what the database itself can measure; the rest says `unknown` instead of pretending
  select count(*), count(*) filter (where c.state = 'failed') into v_calls_h, v_failed_h from public.phone_calls c where c.created_at > now() - interval '1 hour' and not coalesce(c.simulated, false);
  select count(*) into v_wa_failed from public.outbox_messages m where m.status = 'failed' and m.updated_at > now() - interval '1 hour';
  select count(*) into v_stuck from integrations.webhook_events w where w.provider in ('razorpay', 'fake') and w.outcome = 'received' and w.received_at < now() - interval '5 minutes' and w.received_at > now() - interval '1 day';
  v_comp := jsonb_build_array(
    jsonb_build_object('key', 'api', 'label', 'API', 'state', 'healthy', 'note', null),
    jsonb_build_object('key', 'phone_calls', 'label', 'Phone calls',
                       'state', case when v_calls_h > 0 and v_failed_h::numeric / v_calls_h >= 0.5 then 'down' when v_calls_h > 0 and v_failed_h::numeric / v_calls_h >= 0.2 then 'degraded' else 'healthy' end,
                       'note', case when v_calls_h = 0 then 'No calls in the last hour' else v_failed_h || ' of ' || v_calls_h || ' calls failed in the last hour' end),
    jsonb_build_object('key', 'whatsapp', 'label', 'WhatsApp sending', 'state', case when v_wa_failed >= 10 then 'down' when v_wa_failed >= 1 then 'degraded' else 'healthy' end,
                       'note', case when v_wa_failed = 0 then null else v_wa_failed || ' send errors / 1h' end),
    jsonb_build_object('key', 'voice', 'label', 'Voice', 'state', 'unknown', 'note', 'Latency is not measured yet'),
    jsonb_build_object('key', 'database', 'label', 'Database', 'state', 'healthy', 'note', null),
    jsonb_build_object('key', 'payments', 'label', 'Payments', 'state', case when v_stuck >= 1 then 'degraded' else 'healthy' end,
                       'note', case when v_stuck = 0 then null else v_stuck || ' payment events not processed' end));
  select count(*) into v_issues from jsonb_array_elements(v_comp) c where c ->> 'state' in ('degraded', 'down');

  select (select count(*) from privacy.deletion_requests d where d.status in ('scheduled', 'blocked'))
       + (select count(*) from privacy.data_exports e where e.status in ('queued', 'running'))
       + (select count(*) from public.erasure_requests r where r.status in ('pending', 'executing')) into v_compliance;

  perform admin.log(v_staff.user_id, 'list', null, null, null, null, 'business', null, false);
  return jsonb_build_object(
    'generated_at', now(),
    'role', v_staff.role,
    'badges', jsonb_build_object('businesses', v_total, 'support_open', v_open, 'health_issues', v_issues, 'compliance_open', v_compliance),
    'kpis', jsonb_build_object(
      -- change_percent stays null until there is a month of history to compare with (no guessing)
      'mrr', case when v_money then jsonb_build_object('paise', v_mrr, 'change_percent', null) end,
      'active_businesses', jsonb_build_object('count', v_active, 'added_this_week', v_new_week, 'on_free_start', v_free_only),
      'calls_today', jsonb_build_object('count', v_calls, 'connected_percent', case when v_calls > 0 then round(100.0 * v_conn / v_calls, 1) end),
      'gross_margin', case when v_money then jsonb_build_object('percent', case when v_rev > 0 then round(100.0 * (v_rev - v_cost) / v_rev, 1) end, 'revenue_paise', v_rev, 'cost_paise', v_cost, 'costs_recorded_since', v_cost_from) end),
    -- customer tickets are for owner and support (finance sees only the number in `badges`)
    'support_queue', case when v_staff.role in ('owner', 'support') then (select jsonb_build_object('total_open', v_open, 'items', t.j -> 'items') from (select admin.tickets_page('active', 5) as j) t) end,
    'health', jsonb_build_object('components', v_comp, 'issues', v_issues),
    'businesses', (select coalesce(jsonb_agg(admin.business_row(x.id) order by x.la desc nulls last, lower(x.name), x.id), '[]'::jsonb)
                     from (select t.id, t.name, greatest((select max(c.created_at) from public.phone_calls c where c.tenant_id = t.id), (select max(m.created_at) from public.outbox_messages m where m.tenant_id = t.id),
                                                          (select max(e.received_at) from public.enquiries e where e.tenant_id = t.id)) as la
                             from public.tenants t where t.archived_at is null order by la desc nulls last, lower(t.name), t.id limit 6) x),
    'costs_this_month', case when v_money then jsonb_build_object(
      'period_start', v_month, 'revenue_paise', v_rev, 'cost_paise', v_cost, 'margin_paise', v_rev - v_cost,
      'providers', (select jsonb_agg(jsonb_build_object('provider', pv.provider, 'role', pv.role, 'cost_paise', coalesce(c.cost, 0)) order by pv.ord)
                      from (values ('cartesia', 'voice', 1), ('sarvam', 'speech_to_text', 2), ('plivo', 'calls_and_numbers', 3), ('anthropic', 'ai_model', 4), ('meta', 'whatsapp', 5), ('google', 'lead_search', 6)) pv(provider, role, ord)
                      left join (select u.provider, sum(u.cost_paise) as cost from ops.provider_usage u where u.occurred_at >= v_month group by u.provider) c on c.provider = pv.provider)) end);
end $function$;

revoke all on function public.admin_overview() from public, anon;
grant execute on function public.admin_overview() to authenticated;
