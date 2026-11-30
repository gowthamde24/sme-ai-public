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

-- copy a function's body into the pricing schema WITHOUT its caller check (the callers inside the database have their own); refuses when the check is not where it is expected
create function pg_temp.copy_inside(p_fn regprocedure, p_head text, p_new_head text, p_check_start text) returns void language plpgsql as $$
declare
  v_def text := pg_get_functiondef(p_fn);
  v_start integer;
  v_end integer;
begin
  if position(p_head in v_def) = 0 or position(p_check_start in v_def) = 0 then
    raise exception '% has changed: the copy does not fit', p_fn;
  end if;
  v_def := replace(v_def, p_head, p_new_head);
  v_start := position(p_check_start in v_def);
  v_end := v_start + position('end if;' in substr(v_def, v_start)) + length('end if;') - 2;
  execute substr(v_def, 1, v_start - 1) || 'if p_tenant_id is null then raise exception ''invalid input'' using errcode = ''22023''; end if;' || substr(v_def, v_end + 1);
end $$;

-- the balance summary: one body, inside; the member's own read keeps its check
select pg_temp.copy_inside('public.pricing_balance(uuid)'::regprocedure, 'FUNCTION public.pricing_balance(', 'FUNCTION pricing.balance_doc(',
  'if auth.uid() is null or p_tenant_id is null or not app.is_tenant_member(p_tenant_id) then');
revoke all on function pricing.balance_doc(uuid) from public, anon, authenticated, service_role;
create or replace function public.pricing_balance(p_tenant_id uuid) returns jsonb language plpgsql stable security definer set search_path = '' as
$$
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_tenant_member(p_tenant_id) then
    perform pricing.deny();
  end if;
  return pricing.balance_doc(p_tenant_id);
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
select pg_temp.patch_once('public.pricing_subscribe(uuid,text,text,text,text,text)'::regprocedure, 'return public.pricing_balance(p_tenant_id) || jsonb_build_object(''replayed'', true);', 'return pricing.balance_doc(p_tenant_id) || jsonb_build_object(''replayed'', true);');
select pg_temp.patch_once('public.pricing_subscribe(uuid,text,text,text,text,text)'::regprocedure, 'return public.pricing_balance(p_tenant_id) || jsonb_build_object(''replayed'', false);', 'return pricing.balance_doc(p_tenant_id) || jsonb_build_object(''replayed'', false);');

select pg_temp.patch_once('public.pricing_change_apply(uuid,text,text,text)'::regprocedure, 'perform pricing.owner_only(p_tenant_id);', 'perform pricing.webhook_only();');
select pg_temp.patch_once('public.pricing_change_apply(uuid,text,text,text)'::regprocedure, 'return public.pricing_balance(p_tenant_id) || r;', 'return pricing.balance_doc(p_tenant_id) || r;');

-- ------------------------------------------------------------------------------------------------------------------------------ the free starting balance
-- the grant itself moves inside (the sign-up claim, which has its own rules, uses it); from outside only the server may call it
select pg_temp.copy_inside('public.pricing_free_start_grant(uuid,text)'::regprocedure, 'FUNCTION public.pricing_free_start_grant(', 'FUNCTION pricing.free_start_grant(',
  'if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array[''owner'']::public.app_role[]) then');
revoke all on function pricing.free_start_grant(uuid, text) from public, anon, authenticated, service_role;

create or replace function public.pricing_free_start_grant(p_tenant_id uuid, p_phone_hash text default null) returns jsonb language plpgsql security definer set search_path = '' as
$$
begin
  perform pricing.webhook_only();
  return pricing.free_start_grant(p_tenant_id, p_phone_hash);
end $$;

select pg_temp.patch_once('public.signup_trial_claim(uuid,text)'::regprocedure, 'public.pricing_free_start_grant(p_tenant_id, v_phone)', 'pricing.free_start_grant(p_tenant_id, v_phone)');

-- ------------------------------------------------------------------------------------------------------------------------------ the older (first) billing system's purchase functions
-- Nothing in the product sells through them now. They answer only while the operator's switch is on, which is OFF everywhere (only the database operator can write platform_flags).
alter table public.platform_flags drop constraint platform_flags_key_check;
alter table public.platform_flags add constraint platform_flags_key_check check (key in ('agents_enabled', 'selftest_enabled', 'research_enabled', 'requirement_enabled', 'assistant_enabled', 'outbox_enabled',
  'billing_enforced', 'lapse_erasure', 'testing_open_hours', 'legacy_billing_selfserve'));
insert into public.platform_flags (key, enabled) values ('legacy_billing_selfserve', false) on conflict (key) do nothing;

create function app.require_legacy_billing() returns void language plpgsql stable security definer set search_path = '' as
$$
begin
  if not exists (select 1 from public.platform_flags f where f.key = 'legacy_billing_selfserve' and f.enabled) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
end $$;
revoke all on function app.require_legacy_billing() from public, anon, authenticated, service_role;

select pg_temp.patch_once(f::regprocedure, 'perform app.require_aal2();', 'perform app.require_aal2(); perform app.require_legacy_billing();')
  from unnest(array['public.billing_start_trial(uuid,text,text,text)', 'public.billing_resume(uuid,text,text,text)', 'public.billing_upgrade(uuid,text)',
                    'public.billing_topup_buy(uuid,uuid,text)', 'public.billing_topup_settings_set(uuid,jsonb)']) as f;

-- how a paid line's channel purchase ended is reported by a server identity (the billing account or the worker)
select pg_temp.patch_once('public.extra_line_channel_result(uuid,boolean,text)'::regprocedure,
  'not (app.is_scheduler() or app.has_tenant_role(r.tenant_id, array[''owner'']::public.app_role[]))', 'not (app.is_scheduler() or app.is_billing_webhook())');

-- ------------------------------------------------------------------------------------------------------------------------------ the end of a number purchase
-- the purchase happens at the phone company, from the server; only a server identity says how it ended
select pg_temp.patch_once('public.number_claim_finish(uuid,text,text,bigint,text)'::regprocedure,
  'not app.has_tenant_role(r.tenant_id, array[''owner'']::public.app_role[])', 'not (app.is_scheduler() or app.is_billing_webhook())');

-- ------------------------------------------------------------------------------------------------------------------------------ a new phone check at sign-up
-- the server makes and sends the code, so only the server's identity opens a check, for the signed-in person it names
revoke execute on function public.signup_phone_start(text, text, text) from authenticated;
create function public.signup_phone_start_for(p_user uuid, p_phone_hash text, p_code_hash text, p_ip_hash text default null) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  v_claims text := current_setting('request.jwt.claims', true);
  v_sub    text := current_setting('request.jwt.claim.sub', true);
  v_out    jsonb;
begin
  perform pricing.webhook_only();
  if p_user is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  -- the check's own rules read the caller: for its duration the caller is the person the server named (put back before returning; an error ends the whole transaction)
  perform set_config('request.jwt.claims', jsonb_build_object('sub', p_user, 'role', 'authenticated')::text, true);
  perform set_config('request.jwt.claim.sub', p_user::text, true);
  v_out := public.signup_phone_start(p_phone_hash, p_code_hash, p_ip_hash);
  perform set_config('request.jwt.claims', coalesce(v_claims, ''), true);
  perform set_config('request.jwt.claim.sub', coalesce(v_sub, ''), true);
  return v_out;
end $$;
revoke all on function public.signup_phone_start_for(uuid, text, text, text) from public, anon;
grant execute on function public.signup_phone_start_for(uuid, text, text, text) to authenticated;
