-- The monthly renewals never take a part of the price (24 Dec 2026, money review).
--
--   THE FAULT. public.extra_lines_renew and public.number_rent_renew read the balance without a lock and then called pricing.spend, which waits for the wallet rows, takes what is LEFT and
--   answers the shortfall. When a call's charge was committed in between, the shop lost what was left (up to one paisa less than the price) with no statement row and no refund,
--   and the renewal still counted as not paid.
--   THE REPAIR. pricing.spend_whole(tenant, paise): the whole price, or nothing. It runs pricing.spend in a block of its own and undoes that block when something is missing.
--   Both renewals use it. pricing.spend itself is unchanged: a call that already took place is still charged with what is there, and its shortfall is written on its statement row.
--   Everything else in the two functions stays: the same exact-text patch of the live function as 998811, and it stops when the text is not the expected one.
-- Way back: patch both functions back (pricing.spend_whole(x, y) -> pricing.spend(x, y) = 0), then drop function pricing.spend_whole(uuid, bigint).

create function pricing.spend_whole(p_tenant uuid, p_paise bigint) returns boolean language plpgsql set search_path = '' as
$$
begin
  if p_paise is null or p_paise <= 0 then   -- nothing to take is a fault of the caller, never "paid"
    raise exception 'invalid input' using errcode = '22023';
  end if;
  begin
    if pricing.spend(p_tenant, p_paise) > 0 then
      raise exception 'not enough credits' using errcode = 'SM969';
    end if;
  exception when sqlstate 'SM969' then   -- only our own: any other fault still stops the caller
    return false;                        -- the block is undone: nothing was taken
  end;
  return true;
end $$;
comment on function pricing.spend_whole(uuid, bigint) is 'Takes the whole amount from the wallet, or nothing (false). For anything the shop gets only when it is paid in full.';
revoke all on function pricing.spend_whole(uuid, bigint) from public, anon, authenticated, service_role;

do $patch$
declare
  v_def text := pg_get_functiondef('public.extra_lines_renew(integer)'::regprocedure);
  v_old constant text := $q$(pricing.balance_of(r.tenant_id) >= r.price_paise and pricing.spend(r.tenant_id, r.price_paise) = 0)$q$;
  v_new constant text := $q$(pricing.balance_of(r.tenant_id) >= r.price_paise and pricing.spend_whole(r.tenant_id, r.price_paise))$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 or position('spend_whole' in v_def) > 0 then
    raise exception 'never a partial take: extra_lines_renew is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

do $patch$
declare
  v_def text := pg_get_functiondef('public.number_rent_renew(integer)'::regprocedure);
  v_old constant text := $q$v_ok := pricing.spend(r.tenant_id, v_price) = 0;$q$;
  v_new constant text := $q$v_ok := pricing.spend_whole(r.tenant_id, v_price);$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 or position('spend_whole' in v_def) > 0 then
    raise exception 'never a partial take: number_rent_renew is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;
