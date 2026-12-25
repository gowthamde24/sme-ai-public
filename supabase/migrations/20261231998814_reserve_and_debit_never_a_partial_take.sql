-- The same fault as in 998813 in two more places, and a rare deadlock (24 Dec 2026, money review). Needs 998813 (pricing.spend_whole).
--   public.line_reserve_place (the first number's month): it answered "credits needed" and returned normally, so what pricing.spend had taken stayed taken, without a statement row.
--   public.admin_wallet_debit (staff take credits back): it ignored the shortfall, so the statement could say Rs 120 while only Rs 50 was taken. It now refuses with the error it already has
--     for a balance that is too low, and takes nothing.
--   public.line_reserve_place and public.number_claim_begin lock the workspace's row "for no key update" in place of "for update": two clicks still wait for each other, but a call's charge,
--     whose statement row only refers to the workspace, no longer waits for them while they wait for its wallet rows.
-- Every other line stays; exact-text patches of the live functions that stop when the text is not the expected one.
-- Way back: patch the four pieces back (v_new -> v_old below).
create function pg_temp.patch_998814(p_fn regprocedure, p_old text, p_new text) returns void language plpgsql as $$
declare
  v_def text := pg_get_functiondef(p_fn);
begin
  if (length(v_def) - length(replace(v_def, p_old, ''))) / length(p_old) <> 1 or position(p_new in v_def) > 0 then   -- the old text exactly once, the new one not yet
    raise exception 'never a partial take: % is not the function this migration expects', p_fn;
  end if;
  execute replace(v_def, p_old, p_new);
end $$;

select pg_temp.patch_998814('public.line_reserve_place(uuid)'::regprocedure,
  $q$if pricing.spend(p_tenant_id, v_price) > 0 then$q$,
  $q$if not pricing.spend_whole(p_tenant_id, v_price) then$q$);
select pg_temp.patch_998814('public.admin_wallet_debit(uuid,bigint,bigint,text,text,text)'::regprocedure,
  $q$  perform pricing.spend(p_tenant_id, p_amount_paise);$q$,
  $q$  if not pricing.spend_whole(p_tenant_id, p_amount_paise) then   -- 998814: a charge landed in between: nothing is taken and nothing is written
    raise exception 'the balance is lower than that' using errcode = '22023';
  end if;$q$);
select pg_temp.patch_998814('public.line_reserve_place(uuid)'::regprocedure,
  $q$from public.tenants t where t.id = p_tenant_id for update;$q$,
  $q$from public.tenants t where t.id = p_tenant_id for no key update;$q$);
select pg_temp.patch_998814('public.number_claim_begin(uuid,text,text)'::regprocedure,
  $q$from public.tenants t where t.id = p_tenant_id for update;$q$,
  $q$from public.tenants t where t.id = p_tenant_id for no key update;$q$);
drop function pg_temp.patch_998814(regprocedure, text, text);
