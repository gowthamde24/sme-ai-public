-- PAY PER USE (owner decision 9 Dec 2026): the main offer is "pay for talk time only": 1 credit = Rs 1, a free start, no setup fee and NO monthly base fee. The three plan ids stay; the plan `payg` becomes the default
-- offer: its monthly fee goes from Rs 499 to 0 and its owner-facing name from "Pay as you go" to "Pay per use". Pro and Business stay as optional bundles, unchanged.
--   * A workspace with no subscription row is already treated as `payg` (pricing.plan_of), so calls, the wallet gate, the low-balance item and the inbound debt floor are unchanged (Rs 5 a minute, 30-second blocks).
--   * The monthly-fee ORDER (purpose `payg_fee`) has nothing to charge any more: the order function now refuses it while the fee is 0 (a provider cannot take a Rs 0 order and no Rs 0 invoice may exist). The
--     refusal is the same code as every other bad order (22023). If the owner ever sets a fee again, the order works as before.
--   * The admin business row says "Pay per use" for a workspace without a subscription (it said "No plan").
--   * The phone number's rent (Rs 499 a month, pricing.settings.extra_number_paise) is not touched here.
-- Reverse: update pricing.plans set name = 'Pay as you go', monthly_paise = 49900, yearly_paise = 499000 where id = 'payg'; (the refusal then lets the fee order through again; the admin word stays harmless)

update pricing.plans set name = 'Pay per use', monthly_paise = 0, yearly_paise = 0 where id = 'payg';

do $patch$
declare
  v_def text := pg_get_functiondef('public.pricing_order_create(uuid,text,text,bigint,text,text)'::regprocedure);
  v_old text := $q$    v_base := pricing.price_of('payg', 'monthly');
    v_plan := 'payg';$q$;
  v_new text := $q$    v_base := pricing.price_of('payg', 'monthly');
    if coalesce(v_base, 0) <= 0 then
      raise exception 'there is no monthly fee' using errcode = '22023';
    end if;
    v_plan := 'payg';$q$;
begin
  if position(v_old in v_def) = 0 then
    raise exception 'pricing_order_create is not the one this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

do $patch$
declare
  v_def text := pg_get_functiondef('admin.business_row(uuid)'::regprocedure);
  v_old text := $q$and s.status <> 'cancelled'), 'No plan'),$q$;
  v_new text := $q$and s.status <> 'cancelled'), 'Pay per use'),$q$;
begin
  if position(v_old in v_def) = 0 then
    raise exception 'admin.business_row is not the one this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;
