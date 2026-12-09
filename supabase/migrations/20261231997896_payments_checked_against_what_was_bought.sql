-- Payments are checked against what was bought (9 Dec 2026). Three changes, none of them reachable until payments open.
--   1. A plan-change order is settled only while the fresh quote does not exceed what the order charged; otherwise the order is marked failed ('quote_changed') and a staff alert is written (money to look at).
--   2. A renewal charge is applied only for the subscription this workspace holds, for at least the plan's price, and once per payment (not only once per event id).
--   3. A subscription start refuses a payment or subscription reference that another workspace already holds.
-- Every patch refuses (raises) when the text it expects is not exactly where it is expected: a changed function must be looked at, not patched blind. Applying twice is a no-op.

-- ------------------------------------------------------------------------------------------------------------------------------ 1. an old unpaid upgrade order
do $do$
declare
  v_def    text;
  v_marker constant text := E'  update pricing.orders set status = ''paid'', payment_ref = p_payment_ref, paid_at = now(), paid_paise = o.total_paise, failure_code = null where order_id = o.order_id;\n';
  v_add    constant text := E'  if o.purpose = ''plan_change'' and (pricing.change_quote(o.tenant_id, o.plan_id, o.interval) ->> ''total_due_paise'')::bigint > o.total_paise then\n'
    || E'    update pricing.orders set status = ''failed'', failure_code = ''quote_changed'', failed_at = now() where order_id = o.order_id;\n'
    || E'    perform app.write_audit_event(o.tenant_id, ''billing.payment_quote_changed'', ''workspace'', o.tenant_id, null, jsonb_build_object(''charged_paise'', o.total_paise, ''purpose'', o.purpose));\n'
    || E'    return jsonb_build_object(''settled'', false, ''replayed'', false, ''purpose'', o.purpose, ''reason'', ''quote_changed'');\n'
    || E'  end if;\n';
begin
  select pg_get_functiondef('pricing.order_settle(uuid,text,text,bigint)'::regprocedure) into strict v_def;
  if position('quote_changed' in v_def) > 0 then
    return;   -- already patched
  end if;
  if (length(v_def) - length(replace(v_def, v_marker, ''))) <> length(v_marker) then
    raise exception 'pricing.order_settle does not read as expected';
  end if;
  execute replace(v_def, v_marker, v_add || v_marker);
end $do$;

-- ------------------------------------------------------------------------------------------------------------------------------ 3. one workspace per payment and per subscription reference
do $do$
declare
  v_def    text;
  v_marker constant text := E'  if exists (select 1 from pricing.invoices i where i.tenant_id = p_tenant and i.kind = ''subscription'' and i.ref = p_payment_ref) then\n    return false;\n  end if;\n';
  v_add    constant text := E'  if exists (select 1 from pricing.invoices i where i.tenant_id <> p_tenant and i.kind = ''subscription'' and i.ref = p_payment_ref)\n'
    || E'     or (p_provider_ref is not null and exists (select 1 from pricing.subscriptions s where s.tenant_id <> p_tenant and s.provider_ref = p_provider_ref)) then\n'
    || E'    raise exception ''that payment belongs to another workspace'' using errcode = ''22023'';\n'
    || E'  end if;\n';
begin
  select pg_get_functiondef('pricing.start_plan(uuid,text,text,text,text,text,bigint)'::regprocedure) into strict v_def;
  if position('belongs to another workspace' in v_def) > 0 then
    return;
  end if;
  if (length(v_def) - length(replace(v_def, v_marker, ''))) <> length(v_marker) then
    raise exception 'pricing.start_plan does not read as expected';
  end if;
  execute replace(v_def, v_marker, v_marker || v_add);
end $do$;

-- ------------------------------------------------------------------------------------------------------------------------------ 2. renewals
-- The same function with two more optional inputs: the provider's subscription id and the payment id of a charge. The API always sends both for Razorpay; the other providers' events carry neither (then nothing is compared).
drop function public.pricing_provider_event(uuid, text, text, bigint);
create function public.pricing_provider_event(p_tenant_id uuid, p_event_id text, p_kind text, p_amount_paise bigint, p_subscription_ref text default null, p_payment_ref text default null) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_sub   pricing.subscriptions;
  v_n     integer;
  v_start timestamptz;
  v_price bigint;
begin
  perform pricing.system_or_webhook();
  if p_tenant_id is null or p_event_id is null or p_event_id !~ '^[A-Za-z0-9_:.-]{3,120}$' or p_kind not in ('charge_succeeded', 'charge_failed', 'halted', 'cancelled', 'payg_fee')
     or (p_subscription_ref is not null and p_subscription_ref !~ '^[A-Za-z0-9_.-]{3,100}$') or (p_payment_ref is not null and p_payment_ref !~ '^[A-Za-z0-9_.:-]{3,100}$') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  insert into pricing.events (tenant_id, event_id, kind) values (p_tenant_id, p_event_id, p_kind) on conflict do nothing;
  get diagnostics v_n = row_count;
  if v_n = 0 then
    return jsonb_build_object('applied', false, 'replayed', true);
  end if;
  select * into v_sub from pricing.subscriptions s where s.tenant_id = p_tenant_id for update;
  if v_sub.tenant_id is null then
    return jsonb_build_object('applied', false, 'replayed', false, 'reason', 'no_subscription');
  end if;
  if p_kind = 'charge_succeeded' then
    if p_subscription_ref is not null and v_sub.provider_ref is distinct from p_subscription_ref then
      perform app.write_audit_event(p_tenant_id, 'billing.charge_not_applied', 'workspace', p_tenant_id, null, jsonb_build_object('reason', 'other_subscription'));
      return jsonb_build_object('applied', false, 'replayed', false, 'reason', 'other_subscription');
    end if;
    v_price := pricing.price_of(v_sub.plan_id, v_sub.interval);
    if p_amount_paise is not null and v_price is not null and p_amount_paise < v_price then
      perform app.write_audit_event(p_tenant_id, 'billing.charge_not_applied', 'workspace', p_tenant_id, null, jsonb_build_object('reason', 'below_plan_price', 'charged_paise', p_amount_paise));
      return jsonb_build_object('applied', false, 'replayed', false, 'reason', 'below_plan_price');
    end if;
    if p_payment_ref is not null then   -- one month per payment, whatever the event id said
      insert into pricing.events (tenant_id, event_id, kind) values (p_tenant_id, 'pay:' || p_payment_ref, 'charge_succeeded') on conflict do nothing;
      get diagnostics v_n = row_count;
      if v_n = 0 then
        return jsonb_build_object('applied', false, 'replayed', true);
      end if;
    end if;
  end if;
  if p_kind in ('charge_succeeded', 'payg_fee') then
    v_start := case when v_sub.period_end > now() then v_sub.period_end else now() end;
    update pricing.subscriptions set status = 'active', period_start = v_start, period_end = pricing.period_end(v_start, v_sub.interval), updated_at = now() where tenant_id = p_tenant_id;
    perform pricing.invoice(p_tenant_id, case when p_kind = 'payg_fee' then 'payg_fee' else 'subscription' end, coalesce(p_payment_ref, p_event_id),
                            coalesce(p_amount_paise, pricing.price_of(v_sub.plan_id, v_sub.interval)));
  elsif p_kind = 'halted' or p_kind = 'charge_failed' then
    update pricing.subscriptions set status = 'past_due', updated_at = now() where tenant_id = p_tenant_id;
  elsif p_kind = 'cancelled' then
    update pricing.subscriptions set status = 'cancelled', updated_at = now() where tenant_id = p_tenant_id;
  end if;
  return jsonb_build_object('applied', true, 'replayed', false);
end $$;
revoke all on function public.pricing_provider_event(uuid, text, text, bigint, text, text) from public, anon;
grant execute on function public.pricing_provider_event(uuid, text, text, bigint, text, text) to authenticated;
