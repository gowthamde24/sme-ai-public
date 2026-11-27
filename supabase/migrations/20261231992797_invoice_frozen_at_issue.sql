-- An issued invoice is frozen (27 Nov 2026). Everything printed on it (the buyer's name, address, city, PIN, state and GSTIN, the tax split and rate, the seller block) is stored with the invoice
-- when it is issued; the screen, the e-mail and the staff resend read that stored copy only. A later change of billing details or of the seller's settings never changes an issued invoice.
-- A credit note mirrors the invoice it reduces.

alter table pricing.invoices
  add column seller_state_code text check (seller_state_code is null or seller_state_code ~ '^[0-9]{2}$'),
  add column seller_pan        text,
  add column seller_email      text,
  add column seller_udyam      text,
  add column no_gstin_document text check (no_gstin_document is null or no_gstin_document in ('draft', 'bill_of_supply')),
  add column gst_bps           integer check (gst_bps is null or gst_bps between 0 and 10000);
comment on column pricing.invoices.seller_state_code is 'SAFE: the seller''s state code at issue. CLEAN-EXEMPT: strict pattern CHECK';
comment on column pricing.invoices.seller_pan is 'SAFE: the issuing company''s PAN at issue (operator data). CLEAN-EXEMPT: copied from pricing.settings (checked there)';
comment on column pricing.invoices.seller_email is 'SAFE: the issuing company''s e-mail at issue (operator data). CLEAN-EXEMPT: copied from pricing.settings (checked there)';
comment on column pricing.invoices.seller_udyam is 'SAFE: the issuing company''s Udyam number at issue (operator data). CLEAN-EXEMPT: copied from pricing.settings (checked there)';
comment on column pricing.invoices.no_gstin_document is 'SAFE: what a document of a seller with no GSTIN was called at issue. CLEAN-EXEMPT: closed CHECK list';
comment on column pricing.invoices.gst_bps is 'SAFE: the GST rate at issue, in basis points. CLEAN-EXEMPT: bounded integer';

-- ONCE, for the invoices written before this migration: the seller block and the rate that their page shows today are stored with them, and a split that was only worked out on screen is stored
-- from the buyer state the invoice itself holds (never a state entered later: none is copied from the billing details here; an unknown state is the seller's own state).
update pricing.invoices i set
    seller_name = coalesce(i.seller_name, s.seller_name), seller_gstin = coalesce(i.seller_gstin, s.seller_gstin), seller_address = coalesce(i.seller_address, s.seller_address),
    seller_sac = coalesce(i.seller_sac, s.seller_sac), seller_state_code = coalesce(case when coalesce(i.seller_gstin, s.seller_gstin) is not null then left(coalesce(i.seller_gstin, s.seller_gstin), 2) end, s.seller_state_code),
    seller_pan = s.seller_pan, seller_email = s.seller_email, seller_udyam = s.seller_udyam, no_gstin_document = s.no_gstin_document, gst_bps = s.gst_bps
  from pricing.settings s;
update pricing.invoices i set
    tax_split = case when i.buyer_state_code is null or i.buyer_state_code = left(i.seller_gstin, 2) then 'cgst_sgst' else 'igst' end,
    cgst_paise = case when i.buyer_state_code is null or i.buyer_state_code = left(i.seller_gstin, 2) then i.gst_paise / 2 else 0 end,
    sgst_paise = case when i.buyer_state_code is null or i.buyer_state_code = left(i.seller_gstin, 2) then i.gst_paise - i.gst_paise / 2 else 0 end,
    igst_paise = case when i.buyer_state_code is null or i.buyer_state_code = left(i.seller_gstin, 2) then 0 else i.gst_paise end
  where i.tax_split is null and i.seller_gstin is not null and i.gst_paise > 0;

-- issue: the copy is stored with the invoice
create or replace function pricing.invoice(p_tenant uuid, p_kind text, p_ref text, p_subtotal bigint, p_gst bigint default null, p_against text default null) returns jsonb language plpgsql set search_path = '' as
$$
declare
  v_gst      bigint := coalesce(p_gst, pricing.gst_of(p_subtotal));
  v_row      pricing.invoices;
  v_series   text := case when p_kind = 'credit_note' then 'CN' else 'INV' end;
  v_fy       text := pricing.fy_of(now());
  v_no       integer;
  v_s        pricing.settings;
  v_buyer    text;
  v_bp       public.business_profile;
  v_bstate   text;
  v_sstate   text;
  v_split    text;
  v_cgst     bigint := 0;
  v_sgst     bigint := 0;
  v_igst     bigint := 0;
  v_o        pricing.invoices;
begin
  select * into v_row from pricing.invoices i where i.tenant_id = p_tenant and i.kind = p_kind and i.ref = p_ref;
  if not found then
    insert into pricing.invoice_counters as c (series, fy, last_no) values (v_series, v_fy, 1)
    on conflict (series, fy) do update set last_no = c.last_no + 1
    returning c.last_no into v_no;
    select * into v_s from pricing.settings;
    select left(coalesce(b.legal_name, t.name), 200) into v_buyer from public.tenants t left join public.business_profile b on b.tenant_id = t.id where t.id = p_tenant;
    select * into v_bp from public.business_profile b where b.tenant_id = p_tenant;
    v_bstate := coalesce(case when v_bp.gstin is not null then left(v_bp.gstin, 2) end, v_bp.billing_state_code);
    v_sstate := coalesce(case when v_s.seller_gstin is not null then left(v_s.seller_gstin, 2) end, v_s.seller_state_code);
    -- a credit note mirrors the invoice it reduces: the same buyer and the same kind of tax, whatever the billing details say today
    if p_against is not null then
      select * into v_o from pricing.invoices i where i.tenant_id = p_tenant and i.number = p_against;
      if v_o.number is not null then
        v_buyer := v_o.buyer_name; v_bp.gstin := v_o.buyer_gstin; v_bstate := v_o.buyer_state_code; v_bp.billing_address := v_o.buyer_address; v_bp.billing_city := v_o.buyer_city; v_bp.billing_pin := v_o.buyer_pin;
      end if;
    end if;
    if v_gst > 0 and ((v_o.number is not null and v_o.tax_split is not null) or (v_o.number is null and v_sstate is not null and v_s.seller_gstin is not null)) then
      v_split := coalesce(v_o.tax_split, case when v_bstate is null or v_bstate = v_sstate then 'cgst_sgst' else 'igst' end);
      if v_split = 'igst' then
        v_igst := v_gst;
      else
        v_cgst := v_gst / 2;
        v_sgst := v_gst - v_cgst;
      end if;
    end if;
    insert into pricing.invoices (tenant_id, number, kind, ref, subtotal_paise, gst_paise, total_paise, buyer_name, buyer_gstin, buyer_state_code, buyer_address, buyer_city, buyer_pin,
                                  seller_name, seller_gstin, seller_address, seller_sac, tax_split, cgst_paise, sgst_paise, igst_paise, against_number,
                                  seller_state_code, seller_pan, seller_email, seller_udyam, no_gstin_document, gst_bps)
    values (p_tenant, case when v_series = 'CN' then 'C19' else 'S19' end || '-' || v_fy || '-' || lpad(v_no::text, 6, '0'), p_kind, p_ref, p_subtotal, v_gst, p_subtotal + v_gst,
            v_buyer, v_bp.gstin, v_bstate, v_bp.billing_address, v_bp.billing_city, v_bp.billing_pin,
            v_s.seller_name, v_s.seller_gstin, v_s.seller_address, v_s.seller_sac, v_split, v_cgst, v_sgst, v_igst, p_against,
            v_s.seller_state_code, v_s.seller_pan, v_s.seller_email, v_s.seller_udyam, v_s.no_gstin_document, v_s.gst_bps)
    returning * into v_row;
  end if;
  return jsonb_build_object('number', v_row.number, 'subtotal_paise', v_row.subtotal_paise, 'gst_paise', v_row.gst_paise, 'total_paise', v_row.total_paise);
end $$;
revoke all on function pricing.invoice(uuid, text, text, bigint, bigint, text) from public, anon, authenticated, service_role;

-- the one read of an invoice: the stored copy only (the payment facts come from the order that paid it)
create or replace function pricing.invoice_detail_json(p_tenant_id uuid, p_number text) returns jsonb language plpgsql stable set search_path = '' as
$$
declare
  i pricing.invoices;
  o pricing.orders;
begin
  if p_number is null or p_number !~ '^(S19|C19)-[0-9]{4}-[0-9]{6}$' then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  select * into i from pricing.invoices x where x.tenant_id = p_tenant_id and x.number = p_number;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  select * into o from pricing.orders x where x.tenant_id = p_tenant_id and x.payment_ref = i.ref and x.status = 'paid' limit 1;
  return jsonb_build_object('number', i.number, 'kind', i.kind, 'issued_at', i.issued_at, 'subtotal_paise', i.subtotal_paise, 'gst_paise', i.gst_paise, 'total_paise', i.total_paise,
    'cgst_paise', i.cgst_paise, 'sgst_paise', i.sgst_paise, 'igst_paise', i.igst_paise, 'tax_split', i.tax_split, 'against_number', i.against_number,
    'gst_percent', round(coalesce(i.gst_bps, (select s.gst_bps from pricing.settings s)) / 100.0, 2),
    'buyer_name', i.buyer_name, 'buyer_gstin', i.buyer_gstin, 'buyer_state_code', i.buyer_state_code, 'buyer_address', i.buyer_address, 'buyer_city', i.buyer_city, 'buyer_pin', i.buyer_pin,
    'seller_name', i.seller_name, 'seller_gstin', i.seller_gstin, 'seller_address', i.seller_address, 'seller_sac', i.seller_sac, 'seller_state_code', i.seller_state_code,
    'seller_pan', i.seller_pan, 'seller_email', i.seller_email, 'seller_udyam', i.seller_udyam, 'no_gstin_document', coalesce(i.no_gstin_document, 'draft'),
    'payment_ref', i.ref, 'order_id', o.order_id, 'paid_at', o.paid_at, 'payment_method', o.payment_method,
    'receipt_sends', i.receipt_sends);
end $$;
revoke all on function pricing.invoice_detail_json(uuid, text) from public, anon, authenticated, service_role;

-- the staff resend reads the same stored copy
create or replace function public.admin_invoice_resend(p_tenant_id uuid, p_number text, p_reason_code text, p_reason_text text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_text  text := btrim(coalesce(p_reason_text, ''));
  i       pricing.invoices;
  v_to    text;
begin
  v_staff := admin.staff_check(array['owner', 'support', 'finance']);
  if p_tenant_id is null or p_number is null or p_number !~ '^(S19|C19)-[0-9]{4}-[0-9]{6}$'
     or p_reason_code is null or p_reason_code not in ('support_ticket', 'customer_asked', 'privacy_request', 'incident', 'billing_dispute', 'other') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  if char_length(v_text) not between 3 and 300 or not app.text_is_clean(v_text) then
    raise exception 'a reason is required' using errcode = 'SM946';
  end if;
  perform admin.second_confirm();
  select * into i from pricing.invoices x where x.tenant_id = p_tenant_id and x.number = p_number;
  select u.email into v_to from public.memberships m join auth.users u on u.id = m.user_id
   where m.tenant_id = p_tenant_id and m.role = 'owner' and u.email is not null order by m.created_at, m.user_id limit 1;
  if i.number is null or v_to is null or not exists (select 1 from public.tenants t where t.id = p_tenant_id and t.archived_at is null) then
    raise exception 'not found' using errcode = '23503';
  end if;
  perform admin.log(v_staff.user_id, 'resend_invoice', p_tenant_id, null, p_reason_code, v_text, 'invoice', i.number, true);
  return jsonb_build_object('to', v_to, 'invoice', pricing.invoice_detail_json(p_tenant_id, i.number));
end $$;
