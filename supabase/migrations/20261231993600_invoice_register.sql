-- The staff invoice register (30 Nov 2026). The export gains what a GST return needs (the tax split, the buyer's state, the SAC, the invoice a credit note reduces), and a second read gives each document in full so that the
-- register and every PDF can be downloaded together. Both are for Stack19's owner and finance staff and are written to the staff log. Whether the payments were real is decided by the API (it knows which keys it runs with).
do $do$
declare
  v_old constant text := $q$'issued_at', i.issued_at) order by i.issued_at, i.id)$q$;
  v_new constant text := $q$'issued_at', i.issued_at, 'cgst_paise', i.cgst_paise, 'sgst_paise', i.sgst_paise, 'igst_paise', i.igst_paise, 'buyer_state_code', i.buyer_state_code,
                                               'sac', i.seller_sac, 'against_number', i.against_number) order by i.issued_at, i.id)$q$;
  v_def text;
begin
  select pg_get_functiondef(p.oid) into strict v_def from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'admin_money_export';
  if position(v_old in v_def) = 0 then
    raise exception 'the invoice export does not read as expected';
  end if;
  execute replace(v_def, v_old, v_new);
end $do$;

create function public.admin_invoice_documents(p_from date, p_to date, p_max integer default 200) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_from  timestamptz;
  v_to    timestamptz;
  v_max   integer := least(greatest(coalesce(p_max, 200), 1), 200);
  v_count integer;
begin
  v_staff := admin.staff_check(array['owner', 'finance']);
  if p_from is null or p_to is null or p_to < p_from or p_to - p_from > 366 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_from := (p_from::timestamp at time zone 'Asia/Kolkata');
  v_to := ((p_to + 1)::timestamp at time zone 'Asia/Kolkata');
  select count(*) into v_count from pricing.invoices x where x.issued_at >= v_from and x.issued_at < v_to;
  if v_count > v_max then   -- never a part of a period passed off as all of it
    return jsonb_build_object('count', v_count, 'max', v_max, 'too_many', true, 'items', '[]'::jsonb);
  end if;
  perform admin.log(v_staff.user_id, 'read', null, null, null, null, 'invoice', 'documents', true);
  return jsonb_build_object('count', v_count, 'max', v_max, 'too_many', false, 'items', coalesce((
    select jsonb_agg(pricing.invoice_detail_json(x.tenant_id, x.number) || jsonb_build_object('business_name', t.name) order by x.issued_at, x.id)
      from pricing.invoices x join public.tenants t on t.id = x.tenant_id where x.issued_at >= v_from and x.issued_at < v_to), '[]'::jsonb));
end $$;
revoke all on function public.admin_invoice_documents(date, date, integer) from public, anon;
grant execute on function public.admin_invoice_documents(date, date, integer) to authenticated;
