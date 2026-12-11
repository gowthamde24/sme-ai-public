-- SELLER DETAILS READY (10 Dec 2026). An invoice copies the seller's details from pricing.settings when it is issued and is then frozen (992797), so a payment taken while the legal name, the address or the SAC code
-- is empty leaves a permanently empty invoice that has also used an invoice number. The same is true of the GSTIN, unless the owner has chosen to issue bills of supply without one (pricing.settings.no_gstin_document):
-- without it the invoice is frozen as "Draft: not a tax invoice" (app/credits/invoice_layout.py, the same rule). The API refuses a new payment order while any of these is empty, behind its own switch BILLING_NEEDS_SELLER_DETAILS (off by default;
-- the payments go-live checklist in docs/contracts/credits-topup.md turns it on). This function is the API's question: it answers whether the details are there and NAMES the missing ones; it never returns a value.
-- Owner of the workspace only. Nothing is written.
create function public.pricing_seller_ready(p_tenant_id uuid) returns jsonb language plpgsql stable security definer set search_path = '' as
$$
declare
  v_s       pricing.settings;
  v_missing text[] := '{}';
begin
  perform pricing.owner_only(p_tenant_id);
  select * into v_s from pricing.settings;
  if nullif(btrim(v_s.seller_name), '') is null then v_missing := array_append(v_missing, 'legal_name'::text); end if;
  if nullif(btrim(v_s.seller_address), '') is null then v_missing := array_append(v_missing, 'address'::text); end if;
  if nullif(btrim(v_s.seller_sac), '') is null then v_missing := array_append(v_missing, 'sac'::text); end if;
  if nullif(btrim(v_s.seller_gstin), '') is null and v_s.no_gstin_document is distinct from 'bill_of_supply' then v_missing := array_append(v_missing, 'gstin'::text); end if;
  -- a seller with no GSTIN must not collect GST: a bill of supply shows no tax, so the order must not add any (the rate must be 0)
  if nullif(btrim(v_s.seller_gstin), '') is null and v_s.no_gstin_document = 'bill_of_supply' and coalesce(v_s.gst_bps, 0) <> 0 then v_missing := array_append(v_missing, 'gst_rate'::text); end if;
  return jsonb_build_object('ready', cardinality(v_missing) = 0, 'missing', to_jsonb(v_missing));
end $$;
revoke all on function public.pricing_seller_ready(uuid) from public, anon;
grant execute on function public.pricing_seller_ready(uuid) to authenticated;
