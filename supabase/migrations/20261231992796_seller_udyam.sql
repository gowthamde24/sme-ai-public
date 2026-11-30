-- The seller's Udyam registration number (27 Nov 2026), optional: printed under the GSTIN on the invoice and the receipt when set. Operator data (pricing.settings), never invented.
alter table pricing.settings
  add column seller_udyam text check (seller_udyam is null or seller_udyam ~ '^UDYAM-[A-Z]{2}-[0-9]{2}-[0-9]{7}$');
comment on column pricing.settings.seller_udyam is 'SAFE: the issuing company''s Udyam registration number (operator data, printed on invoices). CLEAN-EXEMPT: strict pattern CHECK';

create or replace function pricing.invoice_detail_json(p_tenant_id uuid, p_number text) returns jsonb language plpgsql stable set search_path = '' as
$$
declare
  i pricing.invoices;
  s pricing.settings;
  b public.business_profile;
  o pricing.orders;
begin
  if p_number is null or p_number !~ '^(S19|C19)-[0-9]{4}-[0-9]{6}$' then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  select * into i from pricing.invoices x where x.tenant_id = p_tenant_id and x.number = p_number;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  select * into s from pricing.settings;
  select * into b from public.business_profile x where x.tenant_id = p_tenant_id;
  select * into o from pricing.orders x where x.tenant_id = p_tenant_id and x.payment_ref = i.ref and x.status = 'paid' limit 1;
  return jsonb_build_object('number', i.number, 'kind', i.kind, 'issued_at', i.issued_at, 'subtotal_paise', i.subtotal_paise, 'gst_paise', i.gst_paise, 'total_paise', i.total_paise,
    'cgst_paise', i.cgst_paise, 'sgst_paise', i.sgst_paise, 'igst_paise', i.igst_paise, 'tax_split', i.tax_split, 'against_number', i.against_number,
    'gst_percent', (select round(x.gst_bps / 100.0, 2) from pricing.settings x),
    'buyer_name', coalesce(i.buyer_name, b.legal_name), 'buyer_gstin', coalesce(i.buyer_gstin, b.gstin),
    'buyer_state_code', coalesce(i.buyer_state_code, case when b.gstin is not null then left(b.gstin, 2) end, b.billing_state_code),
    'buyer_address', coalesce(i.buyer_address, b.billing_address), 'buyer_city', coalesce(i.buyer_city, b.billing_city), 'buyer_pin', coalesce(i.buyer_pin, b.billing_pin),
    'seller_name', coalesce(i.seller_name, s.seller_name), 'seller_gstin', coalesce(i.seller_gstin, s.seller_gstin), 'seller_address', coalesce(i.seller_address, s.seller_address),
    'seller_sac', coalesce(i.seller_sac, s.seller_sac), 'seller_state_code', s.seller_state_code, 'seller_pan', s.seller_pan, 'seller_udyam', s.seller_udyam, 'seller_email', s.seller_email,
    'no_gstin_document', s.no_gstin_document,
    'payment_ref', i.ref, 'order_id', o.order_id, 'paid_at', o.paid_at, 'payment_method', o.payment_method,
    'receipt_sends', i.receipt_sends);
end $$;
