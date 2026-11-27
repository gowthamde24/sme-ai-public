-- A professional Indian tax invoice and the e-mailed receipt (27 Nov 2026, owner: "our bills should be in a professional format", "send the receipt to e-mail as well").
-- Additive only. (1) the buyer's billing details (Settings, Business billing details), (2) the seller's PAN, e-mail, state and the "no GSTIN" document choice, (3) the way a payment was made,
-- (4) the receipt e-mail bookkeeping (sent once per invoice, at most 3 resends), (5) the invoice read function returns what the layout needs, (6) the split uses the billing state.

-- ------------------------------------------------------------------------------------------------------------------------------ (1) the buyer's billing details
alter table public.business_profile
  add column legal_name       text check (legal_name is null or (char_length(legal_name) between 2 and 200 and app.text_is_clean(legal_name))),
  add column billing_address  text check (billing_address is null or (char_length(billing_address) between 5 and 300 and app.text_is_clean(billing_address))),
  add column billing_city     text check (billing_city is null or (char_length(billing_city) between 2 and 80 and app.text_is_clean(billing_city))),
  add column billing_state_code text check (billing_state_code is null or billing_state_code ~ '^(0[1-9]|[12][0-9]|3[0-8]|97|99)$'),
  add column billing_pin      text check (billing_pin is null or billing_pin ~ '^[1-9][0-9]{5}$');
comment on column public.business_profile.legal_name is 'PII: the business''s legal name as it should read on an invoice (may be a person''s name). Erased with the workspace. CLEAN-EXEMPT: length CHECK and text_is_clean';
comment on column public.business_profile.billing_address is 'PII: the billing address printed on invoices. Erased with the workspace. CLEAN-EXEMPT: length CHECK and text_is_clean';
comment on column public.business_profile.billing_city is 'PII: the billing city printed on invoices. Erased with the workspace. CLEAN-EXEMPT: length CHECK and text_is_clean';
comment on column public.business_profile.billing_state_code is 'SAFE: the GST state code (two digits) of the billing address: the place of supply. CLEAN-EXEMPT: strict pattern CHECK';
comment on column public.business_profile.billing_pin is 'PII: the billing PIN code printed on invoices. CLEAN-EXEMPT: strict pattern CHECK';

-- Set (or clear, with nulls) the billing details. Owner or Admin with a second factor. The GSTIN is not touched here (public.business_profile_set).
create function public.business_profile_set_billing(p_tenant_id uuid, p_legal_name text, p_address text, p_city text, p_state_code text, p_pin text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_name  text := nullif(btrim(coalesce(p_legal_name, '')), '');
  v_addr  text := nullif(btrim(coalesce(p_address, '')), '');
  v_city  text := nullif(btrim(coalesce(p_city, '')), '');
  v_state text := nullif(btrim(coalesce(p_state_code, '')), '');
  v_pin   text := nullif(regexp_replace(coalesce(p_pin, ''), '\s', '', 'g'), '');
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  perform app.require_aal2();
  if (v_name is not null and (char_length(v_name) not between 2 and 200 or not app.text_is_clean(v_name)))
     or (v_addr is not null and (char_length(v_addr) not between 5 and 300 or not app.text_is_clean(v_addr)))
     or (v_city is not null and (char_length(v_city) not between 2 and 80 or not app.text_is_clean(v_city)))
     or (v_state is not null and v_state !~ '^(0[1-9]|[12][0-9]|3[0-8]|97|99)$')
     or (v_pin is not null and v_pin !~ '^[1-9][0-9]{5}$') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  insert into public.business_profile (tenant_id, legal_name, billing_address, billing_city, billing_state_code, billing_pin, updated_by)
  values (p_tenant_id, v_name, v_addr, v_city, v_state, v_pin, auth.uid())
  on conflict (tenant_id) do update
    set legal_name = excluded.legal_name, billing_address = excluded.billing_address, billing_city = excluded.billing_city,
        billing_state_code = excluded.billing_state_code, billing_pin = excluded.billing_pin, updated_by = excluded.updated_by, updated_at = now();
  return jsonb_build_object('legal_name', v_name, 'billing_address', v_addr, 'billing_city', v_city, 'billing_state_code', v_state, 'billing_pin', v_pin);
end $$;
revoke all on function public.business_profile_set_billing(uuid, text, text, text, text, text) from public, anon;
grant execute on function public.business_profile_set_billing(uuid, text, text, text, text, text) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ (2) the seller's details
alter table pricing.settings
  add column seller_state_code text check (seller_state_code is null or seller_state_code ~ '^(0[1-9]|[12][0-9]|3[0-8]|97|99)$'),
  add column seller_pan        text check (seller_pan is null or seller_pan ~ '^[A-Z]{5}[0-9]{4}[A-Z]$'),
  add column seller_email      text check (seller_email is null or (char_length(seller_email) between 5 and 200 and seller_email ~ '^[^@[:space:]]+@[^@[:space:]]+[.][^@[:space:]]+$' and app.text_is_clean(seller_email))),
  add column no_gstin_document text not null default 'draft' check (no_gstin_document in ('draft', 'bill_of_supply'));
comment on column pricing.settings.seller_state_code is 'SAFE: the seller''s GST state code when it has no GSTIN yet (operator data). CLEAN-EXEMPT: strict pattern CHECK';
comment on column pricing.settings.seller_pan is 'SAFE: the issuing company''s PAN (operator data, printed on invoices). CLEAN-EXEMPT: strict pattern CHECK';
comment on column pricing.settings.seller_email is 'SAFE: the issuing company''s contact e-mail printed on invoices (operator data). CLEAN-EXEMPT: pattern CHECK and text_is_clean';
comment on column pricing.settings.no_gstin_document is 'SAFE: what an invoice is called while the seller has no GSTIN: draft (not a tax invoice) or bill_of_supply (no GST lines). A decision of the owner of the product. CLEAN-EXEMPT: closed CHECK list';

-- ------------------------------------------------------------------------------------------------------------------------------ (3) how the payment was made
alter table pricing.orders
  add column payment_method text check (payment_method is null or payment_method in ('card', 'upi', 'netbanking', 'wallet', 'emi', 'paylater', 'other'));
comment on column pricing.orders.payment_method is 'SAFE: the kind of payment (card, upi ...) the provider reported, never a card or account number. CLEAN-EXEMPT: closed CHECK list';

create function public.pricing_order_note_method(p_tenant_id uuid, p_order_id text, p_method text) returns jsonb language plpgsql security definer set search_path = '' as
$$
begin
  if auth.uid() is null or p_tenant_id is null or not (app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) or app.is_billing_webhook()) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_order_id is null or p_order_id !~ '^[A-Za-z0-9_.:-]{3,100}$' or p_method is null or p_method not in ('card', 'upi', 'netbanking', 'wallet', 'emi', 'paylater', 'other') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  update pricing.orders set payment_method = p_method where order_id = p_order_id and tenant_id = p_tenant_id and status = 'paid' and payment_method is null;
  return jsonb_build_object('noted', found);
end $$;
revoke all on function public.pricing_order_note_method(uuid, text, text) from public, anon;
grant execute on function public.pricing_order_note_method(uuid, text, text) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ (4) the receipt e-mail bookkeeping + the buyer's address copied at issue
alter table pricing.invoices
  add column buyer_address  text,
  add column buyer_city     text,
  add column buyer_pin      text check (buyer_pin is null or buyer_pin ~ '^[1-9][0-9]{5}$'),
  add column receipt_sent_at timestamptz,
  add column receipt_sends  integer not null default 0 check (receipt_sends between 0 and 4);
comment on column pricing.invoices.buyer_address is 'PII: the billing address at the time of issue. Erased with the workspace. CLEAN-EXEMPT: copied from public.business_profile.billing_address (checked there)';
comment on column pricing.invoices.buyer_city is 'PII: the billing city at the time of issue. Erased with the workspace. CLEAN-EXEMPT: copied from public.business_profile.billing_city (checked there)';
comment on column pricing.invoices.buyer_pin is 'PII: the billing PIN at the time of issue. CLEAN-EXEMPT: strict pattern CHECK';
comment on column pricing.invoices.receipt_sent_at is 'SAFE: when the receipt e-mail first went out. CLEAN-EXEMPT: a timestamp';
comment on column pricing.invoices.receipt_sends is 'SAFE: how many times the invoice was e-mailed (1 automatic + at most 3 resends). CLEAN-EXEMPT: bounded integer';

-- the worker: invoices whose receipt has not been sent yet (paid in the last 7 days), with the Owners' CONFIRMED e-mail addresses
create function public.scheduler_receipts_due(p_limit integer default 20) returns jsonb language plpgsql stable security definer set search_path = '' as
$$
begin
  if not app.is_scheduler() then
    perform app.billing_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 100 then
    perform app.billing_error('invalid');
  end if;
  return coalesce((
    select jsonb_agg(row_to_json(d)::jsonb)
      from (
        select i.tenant_id, t.name as tenant_name, i.number,
               coalesce((select jsonb_agg(u.email order by u.email) from public.memberships m join auth.users u on u.id = m.user_id
                          where m.tenant_id = i.tenant_id and m.role = 'owner' and u.email is not null and u.email_confirmed_at is not null), '[]'::jsonb) as emails
          from pricing.invoices i
          join public.tenants t on t.id = i.tenant_id
         where i.kind in ('topup', 'payg_fee', 'subscription') and i.receipt_sent_at is null and i.issued_at > now() - interval '7 days'
         order by i.issued_at, i.number
         limit p_limit
      ) d), '[]'::jsonb);
end $$;
revoke all on function public.scheduler_receipts_due(integer) from public, anon;
grant execute on function public.scheduler_receipts_due(integer) to authenticated;

create function public.scheduler_receipt_mark(p_tenant_id uuid, p_number text) returns jsonb language plpgsql security definer set search_path = '' as
$$
begin
  if not app.is_scheduler() then
    perform app.billing_error('deny');
  end if;
  update pricing.invoices set receipt_sent_at = coalesce(receipt_sent_at, now()), receipt_sends = least(receipt_sends + 1, 4)
   where tenant_id = p_tenant_id and number = p_number and receipt_sent_at is null;
  return jsonb_build_object('marked', found);
end $$;
revoke all on function public.scheduler_receipt_mark(uuid, text) from public, anon;
grant execute on function public.scheduler_receipt_mark(uuid, text) to authenticated;

-- the Owner's "send it again": at most 3 resends after the automatic one; the count moves BEFORE the mail goes (a failing sender cannot be hammered)
create function public.pricing_invoice_resend_take(p_tenant_id uuid, p_number text) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  v_n integer;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform pricing.deny();
  end if;
  update pricing.invoices set receipt_sends = receipt_sends + 1
   where tenant_id = p_tenant_id and number = p_number and receipt_sends < 4
   returning receipt_sends into v_n;
  if not found then
    return jsonb_build_object('allowed', false, 'sends', 4);
  end if;
  return jsonb_build_object('allowed', true, 'sends', v_n);
end $$;
revoke all on function public.pricing_invoice_resend_take(uuid, text) from public, anon;
grant execute on function public.pricing_invoice_resend_take(uuid, text) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ (6) the split uses the billing state
-- same rule as before (a buyer with no state known is taken to be in the seller's state), but the buyer's state is the GSTIN's, else the billing address's state; the buyer's address is copied.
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
    if v_sstate is not null and v_gst > 0 and v_s.seller_gstin is not null then
      v_split := case when v_bstate is null or v_bstate = v_sstate then 'cgst_sgst' else 'igst' end;
      if v_split = 'igst' then
        v_igst := v_gst;
      else
        v_cgst := v_gst / 2;
        v_sgst := v_gst - v_cgst;
      end if;
    end if;
    insert into pricing.invoices (tenant_id, number, kind, ref, subtotal_paise, gst_paise, total_paise, buyer_name, buyer_gstin, buyer_state_code, buyer_address, buyer_city, buyer_pin,
                                  seller_name, seller_gstin, seller_address, seller_sac, tax_split, cgst_paise, sgst_paise, igst_paise, against_number)
    values (p_tenant, case when v_series = 'CN' then 'C19' else 'S19' end || '-' || v_fy || '-' || lpad(v_no::text, 6, '0'), p_kind, p_ref, p_subtotal, v_gst, p_subtotal + v_gst,
            v_buyer, v_bp.gstin, v_bstate, v_bp.billing_address, v_bp.billing_city, v_bp.billing_pin,
            v_s.seller_name, v_s.seller_gstin, v_s.seller_address, v_s.seller_sac, v_split, v_cgst, v_sgst, v_igst, p_against)
    returning * into v_row;
  end if;
  return jsonb_build_object('number', v_row.number, 'subtotal_paise', v_row.subtotal_paise, 'gst_paise', v_row.gst_paise, 'total_paise', v_row.total_paise);
end $$;
revoke all on function pricing.invoice(uuid, text, text, bigint, bigint, text) from public, anon, authenticated, service_role;

-- ------------------------------------------------------------------------------------------------------------------------------ (5) one invoice in full, for the page that prints it
-- A field the invoice did not capture when it was issued (an invoice written before the company details were entered) is read from today's settings / billing details: entering them turns a draft into a document.
create function pricing.invoice_detail_json(p_tenant_id uuid, p_number text) returns jsonb language plpgsql stable set search_path = '' as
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
    'seller_sac', coalesce(i.seller_sac, s.seller_sac), 'seller_state_code', s.seller_state_code, 'seller_pan', s.seller_pan, 'seller_email', s.seller_email,
    'no_gstin_document', s.no_gstin_document,
    'payment_ref', i.ref, 'order_id', o.order_id, 'paid_at', o.paid_at, 'payment_method', o.payment_method,
    'receipt_sends', i.receipt_sends);
end $$;
revoke all on function pricing.invoice_detail_json(uuid, text) from public, anon, authenticated, service_role;

create or replace function public.pricing_invoice_detail(p_tenant_id uuid, p_number text) returns jsonb language plpgsql stable security definer set search_path = '' as
$$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform pricing.deny();
  end if;
  return pricing.invoice_detail_json(p_tenant_id, p_number);
end $$;

-- the worker reads the same invoice to write the receipt e-mail
create function public.scheduler_receipt_invoice(p_tenant_id uuid, p_number text) returns jsonb language plpgsql stable security definer set search_path = '' as
$$
begin
  if not app.is_scheduler() then
    perform app.billing_error('deny');
  end if;
  return pricing.invoice_detail_json(p_tenant_id, p_number);
end $$;
revoke all on function public.scheduler_receipt_invoice(uuid, text) from public, anon;
grant execute on function public.scheduler_receipt_invoice(uuid, text) to authenticated;
