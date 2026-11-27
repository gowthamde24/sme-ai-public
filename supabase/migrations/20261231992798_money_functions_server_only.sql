-- Restrict money functions to the server's billing identity (27 Nov 2026).
-- The API checks the caller's role and the payment, and then calls these functions as the dedicated billing account (the one the signed webhook uses). The database now requires that identity for them.

-- change one exact line of a function's live definition; refuses if the line is not there exactly once (a changed function must be looked at, not patched blind)
create function pg_temp.patch_once(p_fn regprocedure, p_old text, p_new text) returns void language plpgsql as $$
declare
  v_def text := pg_get_functiondef(p_fn);
begin
  if (length(v_def) - length(replace(v_def, p_old, ''))) <> length(p_old) then
    raise exception 'patch does not fit %: %', p_fn, p_old;
  end if;
  execute replace(v_def, p_old, p_new);
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ an order, its payment, its method
select pg_temp.patch_once('public.pricing_order_create(uuid,text,text,bigint,text,text)'::regprocedure, 'perform pricing.owner_only(p_tenant_id);', 'perform pricing.webhook_only();');
select pg_temp.patch_once('public.pricing_order_settle(uuid,text,text,bigint)'::regprocedure,
  'not (app.has_tenant_role(p_tenant_id, array[''owner'']::public.app_role[]) or app.is_billing_webhook())', 'not app.is_billing_webhook()');
select pg_temp.patch_once('public.pricing_order_note_method(uuid,text,text)'::regprocedure,
  'not (app.has_tenant_role(p_tenant_id, array[''owner'']::public.app_role[]) or app.is_billing_webhook())', 'not app.is_billing_webhook()');

-- ------------------------------------------------------------------------------------------------------------------------------ starting and changing a plan
-- Cashfree is a payment provider too
alter table pricing.subscriptions drop constraint if exists subscriptions_provider_check;
alter table pricing.subscriptions add constraint subscriptions_provider_check check (provider in ('fake', 'razorpay', 'cashfree'));
select pg_temp.patch_once('public.pricing_subscribe(uuid,text,text,text,text,text)'::regprocedure, 'perform pricing.owner_only(p_tenant_id);', 'perform pricing.webhook_only();');
select pg_temp.patch_once('public.pricing_subscribe(uuid,text,text,text,text,text)'::regprocedure, 'p_provider not in (''fake'', ''razorpay'')', 'p_provider not in (''fake'', ''razorpay'', ''cashfree'')');
select pg_temp.patch_once('public.pricing_subscribe(uuid,text,text,text,text,text)'::regprocedure, 'return public.pricing_balance(p_tenant_id) || jsonb_build_object(''replayed'', true);', 'return jsonb_build_object(''replayed'', true);');
select pg_temp.patch_once('public.pricing_subscribe(uuid,text,text,text,text,text)'::regprocedure, 'return public.pricing_balance(p_tenant_id) || jsonb_build_object(''replayed'', false);', 'return jsonb_build_object(''replayed'', false);');

-- a change with nothing due (a change with something due goes through an order)
create or replace function public.pricing_change_apply(p_tenant_id uuid, p_plan_id text, p_interval text, p_payment_ref text) returns jsonb language plpgsql security definer set search_path = '' as
$$
begin
  perform pricing.webhook_only();
  if coalesce((pricing.change_quote(p_tenant_id, p_plan_id, p_interval) ->> 'amount_due_paise')::bigint, 1) > 0 then
    raise exception 'something is due: this change goes through an order' using errcode = '22023';
  end if;
  return pricing.apply_change(p_tenant_id, p_plan_id, p_interval, p_payment_ref);
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ the free starting balance
-- the grant itself moves inside (the sign-up claim, which has its own rules, uses it); from outside only the server may call it
do $move$
declare
  v_def text := pg_get_functiondef('public.pricing_free_start_grant(uuid,text)'::regprocedure);
  v_head text := 'FUNCTION public.pricing_free_start_grant(';
  v_guard_start integer;
  v_guard_end integer;
begin
  if position(v_head in v_def) = 0 then
    raise exception 'pricing_free_start_grant has changed';
  end if;
  v_def := replace(v_def, v_head, 'FUNCTION pricing.free_start_grant(');
  v_guard_start := position('if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array[''owner'']::public.app_role[]) then' in v_def);
  if v_guard_start = 0 then
    raise exception 'pricing_free_start_grant: the role check is not where it was';
  end if;
  v_guard_end := v_guard_start + position('end if;' in substr(v_def, v_guard_start)) + length('end if;') - 2;
  v_def := substr(v_def, 1, v_guard_start - 1) || 'if p_tenant_id is null then raise exception ''invalid input'' using errcode = ''22023''; end if;' || substr(v_def, v_guard_end + 1);
  execute v_def;
end $move$;
revoke all on function pricing.free_start_grant(uuid, text) from public, anon, authenticated, service_role;

create or replace function public.pricing_free_start_grant(p_tenant_id uuid, p_phone_hash text default null) returns jsonb language plpgsql security definer set search_path = '' as
$$
begin
  perform pricing.webhook_only();
  return pricing.free_start_grant(p_tenant_id, p_phone_hash);
end $$;

select pg_temp.patch_once('public.signup_trial_claim(uuid,text)'::regprocedure, 'public.pricing_free_start_grant(p_tenant_id, v_phone)', 'pricing.free_start_grant(p_tenant_id, v_phone)');
