-- 16 Dec 2026 (owner: sign-up opens WITHOUT the phone step at launch, every customer gets the smaller e-mail-only free start): the sign-up screens must promise the amount THIS person would get, not the catalogue's
-- phone-checked one. public.signup_status() gains `free_start_paise`: the full free start (pricing.settings.free_start_paise) for a person with a verified phone, the e-mail-only amount (signup.settings.email_only_paise)
-- while phone_required is false, and null while a phone is required and not yet verified (the claim would be refused with phone_not_verified). An exact-text patch of the live function; additive, read only.
do $patch$
declare
  v_def text := pg_get_functiondef('public.signup_status()'::regprocedure);
  v_old constant text := $o$'trial_claimed', exists (select 1 from signup.trial_identities t where t.user_id = auth.uid()))$o$;
  v_new constant text := $n$'trial_claimed', exists (select 1 from signup.trial_identities t where t.user_id = auth.uid()),
    'free_start_paise', case when exists (select 1 from signup.verified_phones p where p.user_id = auth.uid()) then (select ps.free_start_paise from pricing.settings ps limit 1) when not s.phone_required then s.email_only_paise else null end)$n$;
begin
  if position('free_start_paise' in v_def) > 0 then
    return;
  end if;
  if position(v_old in v_def) = 0 then
    raise exception 'signup status: public.signup_status is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;
