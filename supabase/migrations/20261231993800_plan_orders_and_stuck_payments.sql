-- A first plan is paid even when the browser never returns (30 Nov 2026). Until now the checkout order of a plan was not recorded here, so the provider's "paid" report matched nothing: money taken, no plan, no invoice.
-- Now: (1) the plan checkout records its order; (2) the browser's return and the provider's report both settle through ONE routine that starts the plan and writes the invoice once, whichever comes first or both together;
-- (3) orders still open can be looked up at the provider and settled; (4) money that granted nothing is a staff alert.
alter table pricing.orders drop constraint orders_purpose_check;
alter table pricing.orders add constraint orders_purpose_check check (purpose in ('topup', 'payg_fee', 'plan_change', 'plan_start'));

-- the one start of a paid plan: once per payment (a lock per workspace makes two settlements wait for each other)
create function pricing.start_plan(p_tenant uuid, p_plan_id text, p_interval text, p_provider text, p_provider_ref text, p_payment_ref text, p_price bigint) returns boolean
language plpgsql set search_path = '' as
$$
declare v_now timestamptz := now();
begin
  perform pg_advisory_xact_lock(hashtextextended('pricing.start_plan:' || p_tenant::text, 0));
  if exists (select 1 from pricing.invoices i where i.tenant_id = p_tenant and i.kind = 'subscription' and i.ref = p_payment_ref) then
    return false;
  end if;
  insert into pricing.subscriptions as s (tenant_id, plan_id, interval, status, provider, provider_ref, period_start, period_end, price_locked_until)
  values (p_tenant, p_plan_id, p_interval, 'active', p_provider, p_provider_ref, v_now, pricing.period_end(v_now, p_interval), v_now + make_interval(months => (select x.launch_lock_months from pricing.settings x)))
  on conflict (tenant_id) do update set plan_id = excluded.plan_id, interval = excluded.interval, status = 'active', provider = excluded.provider, provider_ref = excluded.provider_ref,
    period_start = excluded.period_start, period_end = excluded.period_end, cancel_at_period_end = false, updated_at = v_now;
  perform pricing.invoice(p_tenant, 'subscription', p_payment_ref, p_price);
  perform app.write_audit_event(p_tenant, 'billing.subscribed', 'workspace', p_tenant, null, jsonb_build_object('plan', p_plan_id, 'interval', p_interval));
  return true;
end $$;
revoke all on function pricing.start_plan(uuid, text, text, text, text, text, bigint) from public, anon, authenticated, service_role;

create or replace function public.pricing_subscribe(p_tenant_id uuid, p_plan_id text, p_interval text, p_provider text, p_provider_ref text, p_payment_ref text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_price bigint;
  v_new   boolean;
begin
  perform pricing.webhook_only();
  if p_plan_id is null or p_interval not in ('monthly', 'yearly') or p_provider not in ('fake', 'razorpay', 'cashfree') or p_payment_ref is null or p_payment_ref !~ '^[A-Za-z0-9_.:-]{3,100}$'
     or (p_provider_ref is not null and p_provider_ref !~ '^[A-Za-z0-9_.-]{3,100}$') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_price := pricing.price_of(p_plan_id, p_interval);
  if v_price is null then
    raise exception 'unknown plan' using errcode = 'SM821';
  end if;
  -- the order row first (the same order of locks as the settlement by the provider's report)
  perform 1 from pricing.orders o where o.order_id = p_provider_ref and o.tenant_id = p_tenant_id for update;
  v_new := pricing.start_plan(p_tenant_id, p_plan_id, p_interval, p_provider, p_provider_ref, p_payment_ref, v_price);
  update pricing.orders set status = 'paid', payment_ref = p_payment_ref, paid_at = now(), paid_paise = total_paise, failure_code = null
   where order_id = p_provider_ref and tenant_id = p_tenant_id and purpose = 'plan_start' and status <> 'paid';
  return pricing.balance_doc(p_tenant_id) || jsonb_build_object('replayed', not v_new);
end $$;

do $do$
declare
  v_marker constant text := E'  elsif o.purpose = ''payg_fee'' then\n';
  v_def text;
begin
  select pg_get_functiondef(p.oid) into strict v_def from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'pricing' and p.proname = 'order_settle';
  if position(v_marker in v_def) = 0 then
    raise exception 'the settlement does not read as expected';
  end if;
  execute replace(v_def, v_marker, E'  elsif o.purpose = ''plan_start'' then\n    perform pricing.start_plan(o.tenant_id, o.plan_id, o.interval, ''cashfree'', o.order_id, p_payment_ref, o.base_paise);\n' || v_marker);
end $do$;

-- the plan checkout's order, written before the customer is sent to pay. The total must be the database's own sum.
create function public.pricing_plan_order_record(p_tenant_id uuid, p_order_id text, p_plan_id text, p_interval text, p_total_paise bigint) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_base bigint;
begin
  perform pricing.webhook_only();
  v_base := pricing.price_of(p_plan_id, p_interval);
  if p_tenant_id is null or p_order_id is null or p_order_id !~ '^[A-Za-z0-9_.-]{3,100}$' or v_base is null or p_total_paise is distinct from v_base + pricing.gst_of(v_base) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  insert into pricing.orders (order_id, tenant_id, purpose, base_paise, total_paise, plan_id, interval)
  values (p_order_id, p_tenant_id, 'plan_start', v_base, p_total_paise, p_plan_id, p_interval)
  on conflict (order_id) do nothing;
  if not exists (select 1 from pricing.orders o where o.order_id = p_order_id and o.tenant_id = p_tenant_id and o.purpose = 'plan_start') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  return jsonb_build_object('recorded', true);
end $$;
revoke all on function public.pricing_plan_order_record(uuid, text, text, text, bigint) from public, anon;
grant execute on function public.pricing_plan_order_record(uuid, text, text, text, bigint) to authenticated;

-- the orders still open after two minutes (a payment normally settles within seconds), newest first, for a look at the provider
create function public.pricing_orders_open(p_tenant_id uuid default null, p_limit integer default 50) returns jsonb
language plpgsql stable security definer set search_path = '' as
$$
begin
  perform pricing.webhook_only();
  return coalesce((select jsonb_agg(to_jsonb(x) order by x.created_at desc) from (
    select o.order_id, o.tenant_id, o.purpose, o.plan_id, o.interval, o.total_paise, o.created_at from pricing.orders o
     where o.status <> 'paid' and (p_tenant_id is null or o.tenant_id = p_tenant_id) and o.created_at > now() - interval '7 days' and o.created_at < now() - interval '2 minutes'
     order by o.created_at desc limit least(greatest(coalesce(p_limit, 50), 1), 100)) x), '[]'::jsonb);
end $$;
revoke all on function public.pricing_orders_open(uuid, integer) from public, anon;
grant execute on function public.pricing_orders_open(uuid, integer) to authenticated;

-- money the provider reports for which nothing here matches
alter table pricing.events drop constraint events_kind_check;
alter table pricing.events add constraint events_kind_check check (kind in ('charge_succeeded', 'charge_failed', 'halted', 'cancelled', 'payg_fee', 'refund_seen', 'paid_unmatched'));

create function public.scheduler_billing_paid_unmatched(p_tenant_id uuid, p_payment_ref text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
begin
  perform pricing.webhook_only();
  if p_payment_ref is null or p_payment_ref !~ '^[A-Za-z0-9_.:-]{3,100}$' then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  if not exists (select 1 from public.tenants t where t.id = p_tenant_id) then
    return jsonb_build_object('recorded', false);
  end if;
  insert into pricing.events (tenant_id, event_id, kind) values (p_tenant_id, 'pu:' || p_payment_ref, 'paid_unmatched') on conflict (tenant_id, event_id) do nothing;
  return jsonb_build_object('recorded', true);
end $$;
revoke all on function public.scheduler_billing_paid_unmatched(uuid, text) from public, anon;
grant execute on function public.scheduler_billing_paid_unmatched(uuid, text) to authenticated;

create function admin.payment_alerts(p_role text) returns jsonb language sql stable security definer set search_path = '' as
$$
  select coalesce(jsonb_agg(jsonb_build_object('id', md5('paid_nothing_granted:' || x.tenant_id || ':' || x.ref)::uuid, 'kind', 'paid_nothing_granted', 'severity', 'over', 'title', 'Paid, and nothing was granted',
           'created_at', x.at, 'acknowledged', false, 'detail', x.why || ' ' || t.name || ', reference ' || x.ref || '. Check it at the payment provider.') order by x.at desc), '[]'::jsonb)
    from (
      select e.tenant_id, substr(e.event_id, 4) as ref, e.at, 'The provider reports a payment that matches no order here:' as why
        from pricing.events e where e.kind = 'paid_unmatched' and not exists (select 1 from pricing.invoices i where i.tenant_id = e.tenant_id and i.ref = substr(e.event_id, 4))
      union all
      select o.tenant_id, o.order_id, o.failed_at, 'The amount paid differs from the order:' from pricing.orders o
       where o.status = 'failed' and o.failure_code = 'amount_mismatch' and o.failed_at > now() - interval '30 days'
      union all
      select o.tenant_id, o.payment_ref, o.paid_at, 'A paid order has no invoice:' from pricing.orders o
       where o.status = 'paid' and o.purpose in ('topup', 'payg_fee', 'plan_start') and o.paid_at > now() - interval '30 days'
         and not exists (select 1 from pricing.invoices i where i.tenant_id = o.tenant_id and i.ref = o.payment_ref)
    ) x join public.tenants t on t.id = x.tenant_id
   where p_role in ('owner', 'finance')
$$;
revoke all on function admin.payment_alerts(text) from public, anon, authenticated, service_role;

do $do$
declare
  v_marker constant text := 'admin.refund_note_alerts(v_staff.role)';
  v_def text;
begin
  select pg_get_functiondef(p.oid) into strict v_def from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'admin_alerts_list';
  if position(v_marker in v_def) = 0 then
    raise exception 'the alert list does not read as expected';
  end if;
  execute replace(v_def, v_marker, v_marker || ' || admin.payment_alerts(v_staff.role)');
end $do$;

-- staff asking for the catch-up: who may, and the note in the staff log
create function public.admin_payments_check_start() returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff;
begin
  v_staff := admin.staff_check(array['owner', 'finance']);
  perform admin.log(v_staff.user_id, 'read', null, null, null, null, 'invoice', 'payments_check', true);
  return jsonb_build_object('ok', true);
end $$;
revoke all on function public.admin_payments_check_start() from public, anon;
grant execute on function public.admin_payments_check_start() to authenticated;
