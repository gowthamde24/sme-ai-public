-- 16 Dec 2026 (owner's first live refund): the staff console needs (a) a list of a business's top-ups with what a refund would send back and the state of any refund, and (b) a way to settle a refund the payment
-- provider still has "pending" (Cashfree answers PENDING for a standard refund) without a credit note before the money went.
--   * public.admin_topups_list(tenant, limit): staff owner and finance; logged as a read. Newest first. Per paid top-up: order id, state, paid_at, total, credits added, invoice number, whether a refund is done, the
--     refund's state (pending | done | failed | null), the credits still unused, `refundable_paise` (what a refund would send back NOW: the unused credits plus their share of the GST, the same sum admin_topup_refund_begin
--     uses; 0 when nothing is unused or a refund is pending or done) and the credit note number. A pending refund also carries `settle` {refund_id, payment_ref, key, created_at} for the API only (the API strips it).
--   * public.admin_topup_refund_pending(refund, provider_ref): records the provider's refund id on a refund that is still pending (so a refund that shows up in the provider's own report is known and raises no
--     "refund without a credit note" alert); idempotent; changes nothing else.
-- Additive. Way back: drop the two functions.

create function public.admin_topups_list(p_tenant_id uuid, p_limit integer default 20) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
begin
  v_staff := admin.staff_check(array['owner', 'finance']);
  if p_tenant_id is null or p_limit is null or p_limit not between 1 and 100 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  perform admin.log(v_staff.user_id, 'read', p_tenant_id, null, null, null, 'business', p_tenant_id::text, false);
  return coalesce((
    select jsonb_agg(row_to_json(d)::jsonb order by d.created_at desc, d.order_id desc)
      from (
        select x.order_id, x.created_at,
               case when x.status = 'paid' then 'paid' when x.created_at > now() - interval '1 hour' then 'pending' else 'abandoned' end as state,
               x.paid_at, x.total_paise, x.base_paise as added_paise,
               (select i.number from pricing.invoices i where i.tenant_id = x.tenant_id and i.kind = 'topup' and i.ref = x.payment_ref) as invoice_number,
               exists (select 1 from pricing.refunds r where r.order_id = x.order_id and r.status = 'done') as refunded,
               (select r.status from pricing.refunds r where r.order_id = x.order_id order by (r.status = 'done') desc, (r.status = 'pending') desc, r.created_at desc limit 1) as refund_status,
               coalesce((select l.remaining_paise from pricing.wallet_lots l where l.tenant_id = x.tenant_id and l.source = 'topup' and l.ref = x.payment_ref), 0) as unused_paise,
               case when x.status = 'paid' and not exists (select 1 from pricing.refunds r where r.order_id = x.order_id and r.status in ('pending', 'done'))
                    then coalesce((select case when l.remaining_paise > 0 then (x.total_paise * l.remaining_paise + l.amount_paise / 2) / l.amount_paise else 0 end
                                     from pricing.wallet_lots l where l.tenant_id = x.tenant_id and l.source = 'topup' and l.ref = x.payment_ref), 0)
                    else 0 end as refundable_paise,
               (select r.credit_note_number from pricing.refunds r where r.order_id = x.order_id and r.status = 'done' limit 1) as credit_note_number,
               (select jsonb_build_object('refund_id', r.id, 'payment_ref', r.payment_ref, 'key', r.idem_key, 'created_at', r.created_at)
                  from pricing.refunds r where r.order_id = x.order_id and r.status = 'pending' limit 1) as settle
          from pricing.orders x
         where x.tenant_id = p_tenant_id and x.purpose = 'topup'
         order by x.created_at desc, x.order_id desc
         limit p_limit
      ) d), '[]'::jsonb);
end $$;
revoke all on function public.admin_topups_list(uuid, integer) from public, anon;
grant execute on function public.admin_topups_list(uuid, integer) to authenticated;

create function public.admin_topup_refund_pending(p_refund_id uuid, p_provider_ref text) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  r pricing.refunds;
begin
  perform admin.staff_check(array['owner', 'finance']);
  if p_refund_id is null or p_provider_ref is null or p_provider_ref !~ '^[A-Za-z0-9_.:-]{3,100}$' then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  select * into r from pricing.refunds x where x.id = p_refund_id for update;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  if r.status = 'pending' and r.provider_ref is null then
    update pricing.refunds set provider_ref = p_provider_ref where id = r.id;
  end if;
  return jsonb_build_object('refund_id', r.id, 'status', r.status);
end $$;
revoke all on function public.admin_topup_refund_pending(uuid, text) from public, anon;
grant execute on function public.admin_topup_refund_pending(uuid, text) to authenticated;
