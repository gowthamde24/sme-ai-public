-- The monthly rent pass (LIVE on production: rent is on) is fair and never charges a dead number (31 Dec 2026, money reviews 1 and 2).
--   * It takes 50 rows a run. Before, every row past its paid-until was a candidate, oldest first: 50 held (or grace) numbers without credits were picked on every
--     run and kept every other number from its turn for good. Now a row is picked only when the run can do something with it: an active row (charge, or grace),
--     a row to hold (renewal stopped), a grace row whose grace is over or that can be paid now, a held renewing row that can be paid now.
--   * A number whose business is archived, whose purchase is released, or that is past its VoiceLink end (998899's ops.voicelink_expiries) is never charged:
--     it is held without a charge and the team is told (alert rent_skipped_dead, red, once a day).
-- patched-in-place-ok: public.number_rent_renew (its 998813 form; exact-once text checks)
-- Rollback: docs/releases/rollback-998904-rent-pass-fair.sql

set local lock_timeout = '5s';

do $patch$
declare
  v_def text := pg_get_functiondef('public.number_rent_renew(integer)'::regprocedure);
  v_old1 constant text := $q$for r in select * from pricing.number_rent x where x.paid_until <= now() and (x.renew or x.status <> 'held') order by x.paid_until, x.phone_number_id limit p_limit for update skip locked loop$q$;
  v_new1 constant text := $q$for r in select * from pricing.number_rent x where x.paid_until <= now()
      and (x.status = 'active'
           or (not x.renew and x.status <> 'held')
           or (x.status = 'grace' and (x.grace_until <= now() or exists (select 1 from public.tenants t where t.id = x.tenant_id and t.billing_exempt) or pricing.balance_of(x.tenant_id) >= v_price))
           or (x.status = 'held' and x.renew and (exists (select 1 from public.tenants t where t.id = x.tenant_id and t.billing_exempt) or pricing.balance_of(x.tenant_id) >= v_price)))
      order by x.paid_until, x.phone_number_id limit p_limit for update skip locked loop   -- money review: only rows this run can pay or must change
    if exists (select 1 from public.tenants t where t.id = r.tenant_id and t.archived_at is not null)
       or exists (select 1 from public.phone_numbers n join ops.number_purchases p on p.number = n.number where n.id = r.phone_number_id and p.state = 'released')
       or exists (select 1 from public.phone_numbers n join ops.voicelink_expiries e on e.number = n.number where n.id = r.phone_number_id and e.expiry < (now() at time zone 'Asia/Kolkata')::date and (select max(x.seen_at) from ops.voicelink_expiries x) > greatest(now() - interval '2 days', ((e.expiry + 1)::timestamp at time zone 'Asia/Kolkata'))) then   -- money check 4: a dead number leaves the list and its own seen_at stops; the pass itself being fresh is what counts
      update pricing.number_rent set status = 'held', renew = false, held_at = coalesce(held_at, now()), grace_until = null, updated_at = now() where phone_number_id = r.phone_number_id;
      perform public.scheduler_voicelink_alert_raise('rent_skipped_dead', 'Number rent', 'A number of an archived business, a released number or one past its VoiceLink end was due for rent: nothing was taken, it is held. Look at it.', 'over');
      v_held := v_held + 1;
      continue;
    end if;$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old1, ''))) / length(v_old1) <> 1 then
    raise exception 'rent pass: public.number_rent_renew is not the function this migration expects';
  end if;
  execute replace(v_def, v_old1, v_new1);
end
$patch$;
