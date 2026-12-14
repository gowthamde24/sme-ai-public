-- Promo codes (migration 20261231998060): staff make, pause and list codes (owner and support; finance reads); the Owner of a business redeems one: free credit lands in the wallet as a `promo` lot (spent
-- before paid top-ups, shown as "Free credit"), once per business and per person, with closed plain reasons, a limit on tries, a lock to one business or e-mail, an audit row per staff action.
begin;
select no_plan();
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_owner', 's_support', 's_finance', 's_viewer']) n;
select app.operator_register_staff('s_owner@staff.test', 'Gowtham R', 'owner');
select app.operator_register_staff('s_support@staff.test', 'Anu Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');
select app.operator_register_staff('s_viewer@staff.test', 'Vee Viewer', 'viewer');

create function pg_temp.sc(p_user text, p_age integer, p_sql text) returns text language plpgsql as $$
declare v text;
begin
  perform set_config('request.jwt.claims', json_build_object('sub', tests.uid(p_user), 'role', 'authenticated', 'aal', 'aal2', 'session_id', 'sess-' || p_user || '-0001',
    'amr', json_build_array(json_build_object('method', 'password', 'timestamp', extract(epoch from now())::bigint - 9000), json_build_object('method', 'totp', 'timestamp', extract(epoch from now())::bigint - p_age)))::text, true);
  perform set_config('request.jwt.claim.sub', tests.uid(p_user)::text, true);
  perform set_config('role', 'authenticated', true);
  execute p_sql into v;
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return v;
exception when others then
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return 'ERR:' || sqlstate;
end $$;

create function pg_temp.redeem(p_user text, p_tenant text, p_code text) returns text language sql as $$
  select coalesce(tests.scalar_as(tests.uid(p_user), format($q$select public.promo_redeem(%L, %L)::text$q$, tests.tid(p_tenant), p_code)), 'ERR') $$;
create function pg_temp.reason(p_user text, p_tenant text, p_code text) returns text language sql as $$
  select coalesce((pg_temp.redeem(p_user, p_tenant, p_code)::jsonb) ->> 'reason', 'redeemed') $$;
create function pg_temp.balance(p_tenant text) returns bigint language sql as $$ select pricing.balance_of(tests.tid(p_tenant)) $$;

-- ---- A. staff: who may make, pause and read codes
select is(pg_temp.sc('s_support', 10, $q$select (public.admin_promo_create('REEL1', 5000, null, null, null, 1, null, null, 'for the diwali reel', 'other') ->> 'code')$q$), 'REEL1', 'A1 support makes a custom code');
select is(pg_temp.sc('s_owner', 10, $q$select length(public.admin_promo_create(null, 10000, null, null, null, 5, null, null, 'for friends', 'other') ->> 'code')::text$q$), '10', 'A2 no word given: a random code of ten characters');
select is(pg_temp.sc('s_support', 10, $q$select public.admin_promo_create('REEL1', 5000, null, null, null, 1, null, null, 'again', 'other')::text$q$), 'ERR:SM909', 'A3 the same word again is refused');
select is(pg_temp.sc('s_support', 10, $q$select public.admin_promo_create('bad code!', 5000, null, null, null, 1, null, null, 'x note', 'other')::text$q$), 'ERR:22023', 'A4 a word with a space or a sign is refused');
select is(pg_temp.sc('s_support', 10, $q$select public.admin_promo_create('BIG1', 99999999, null, null, null, 1, null, null, 'too much', 'other')::text$q$), 'ERR:22023', 'A5 an amount over the limit is refused');
select is(pg_temp.sc('s_finance', 10, $q$select public.admin_promo_create('FIN1', 5000, null, null, null, 1, null, null, 'finance cannot', 'other')::text$q$), 'ERR:42501', 'A6 finance cannot make a code');
select is(pg_temp.sc('s_viewer', 10, $q$select public.admin_promo_list()::text$q$), 'ERR:42501', 'A7 a viewer cannot read the list');
select is(pg_temp.sc('s_finance', 10, $q$select jsonb_array_length(public.admin_promo_list() -> 'items')::text$q$), '2', 'A8 finance reads the list');
select is(pg_temp.sc('a_owner', 10, $q$select public.admin_promo_list()::text$q$), 'ERR:SM941', 'A9 a shop owner is not staff');
select is(pg_temp.sc('s_support', 10, $q$select public.admin_promo_create('NOTE1', 5000, null, null, null, 1, null, null, 'ab', 'other')::text$q$), 'ERR:SM946', 'A10 a reason of words is required');
select is((select count(*) from admin.audit where action = 'promo_create'), 2::bigint, 'A11 one audit row per code made, none for the refusals');

-- ---- B. the Owner redeems
select is(tests.sqlstate_as(tests.uid('a_viewer'), format($q$select public.promo_redeem(%L, 'REEL1')$q$, tests.tid('a'))), '42501', 'B1 a Viewer of the business may not (the call is refused)');
select is(tests.sqlstate_as(tests.uid('b_owner'), format($q$select public.promo_redeem(%L, 'REEL1')$q$, tests.tid('a'))), '42501', 'B2 the owner of another business may not');
select is(pg_temp.reason('a_owner', 'a', 'NOPE123'), 'unknown_code', 'B3 an unknown word');
select is(pg_temp.reason('a_owner', 'a', 'x'), 'unknown_code', 'B4 a word of the wrong shape is the same plain answer');
select is(pg_temp.redeem('a_owner', 'a', ' reel1 ')::jsonb ->> 'credit_paise', '5000', 'B5 a code in any case and with spaces works; Rs 50');
select is(pg_temp.balance('a'), 5000::bigint, 'B6 the credit is in the balance');
select is((select source from pricing.wallet_lots where tenant_id = tests.tid('a') and ref like 'promo:REEL1:%'), 'promo', 'B7 as a promo lot');
select is((pg_temp.redeem('a_owner', 'a', 'REEL1')::jsonb ->> 'replayed'), 'true', 'B8 the same business again is the same answer, nothing more is given');
select is(pg_temp.balance('a'), 5000::bigint, 'B9 ... the balance did not move');
select is(pg_temp.reason('b_owner', 'b', 'REEL1'), 'used_up', 'B10 the code had one use: another business hears used up');
select is((select redeemed_count from pricing.promo_codes where code = 'REEL1'), 1, 'B11 counted once');
select is((select count(*) from pricing.promo_redemptions where code = 'REEL1'), 1::bigint, 'B12 one redemption row');

-- ---- C. the other plain reasons
insert into pricing.promo_codes (code, credit_paise, max_redemptions, note, created_by, status) values ('PAUSED1', 1000, 5, 'paused one', gen_random_uuid(), 'paused');
insert into pricing.promo_codes (code, credit_paise, max_redemptions, note, created_by, valid_from) values ('LATER1', 1000, 5, 'not yet', gen_random_uuid(), now() + interval '1 day');
insert into pricing.promo_codes (code, credit_paise, max_redemptions, note, created_by, valid_until) values ('OLD1', 1000, 5, 'ended', gen_random_uuid(), now() - interval '1 day');
insert into pricing.promo_codes (code, credit_paise, max_redemptions, note, created_by, lock_tenant_id) values ('ONLYB', 1000, 5, 'for b only', gen_random_uuid(), tests.tid('b'));
insert into pricing.promo_codes (code, credit_paise, max_redemptions, note, created_by, lock_email_key) values ('MAILME', 1000, 5, 'for one address', gen_random_uuid(), signup.email_key('someone.else@example.test'));
insert into pricing.promo_codes (code, credit_paise, max_redemptions, note, created_by, credit_days) values ('SHORT1', 2500, 5, 'a month of free credit', gen_random_uuid(), 30);
select is(pg_temp.reason('a_owner', 'a', 'PAUSED1'), 'paused', 'C1 paused');
select is(pg_temp.reason('a_owner', 'a', 'LATER1'), 'not_started', 'C2 not started');
select is(pg_temp.reason('a_owner', 'a', 'OLD1'), 'expired', 'C3 expired');
select is(pg_temp.reason('a_owner', 'a', 'ONLYB'), 'not_for_this_business', 'C4 locked to another business');
select is(pg_temp.reason('a_owner', 'a', 'MAILME'), 'not_for_this_business', 'C5 locked to another e-mail');
select is(pg_temp.reason('b_owner', 'b', 'ONLYB'), 'redeemed', 'C6 the locked business may');
select is(pg_temp.reason('a_owner', 'a', 'SHORT1'), 'redeemed', 'C7 a code with a validity in days');
select ok((select expires_at from pricing.wallet_lots where tenant_id = tests.tid('a') and ref like 'promo:SHORT1:%') < now() + interval '31 days', 'C8 ... ends in about 30 days');
select ok((select expires_at from pricing.wallet_lots where tenant_id = tests.tid('a') and ref like 'promo:REEL1:%') > now() + interval '30000 days', 'C9 ... and without days the credit never ends (credits never expire)');

-- ---- D. free credit goes first, shows as free credit, and cannot be refunded as a top-up
insert into pricing.wallet_lots (tenant_id, source, ref, amount_paise, remaining_paise, expires_at) values (tests.tid('a'), 'topup', 'order_PROMOTEST1', 10000, 10000, now() + interval '36500 days');
select is(pricing.spend(tests.tid('a'), 6000), 0::bigint, 'D1 a spend of Rs 60 is covered');
select is((select remaining_paise from pricing.wallet_lots where tenant_id = tests.tid('a') and source = 'topup' and ref = 'order_PROMOTEST1'), 10000::bigint, 'D2 ... entirely from free credit: the paid top-up is untouched');
select ok(exists (select 1 from jsonb_array_elements(tests.scalar_as(tests.uid('a_owner'), format($q$select public.pricing_statement(%L, null, null, 50, null)::text$q$, tests.tid('a')))::jsonb -> 'items') i where i ->> 'label' = 'Free credit'), 'D3 the statement says Free credit');

-- ---- E. guessing is limited
select is((select count(*) from generate_series(1, 12) g where pg_temp.reason('b_owner', 'b', 'GUESS' || g) = 'too_many_tries'), 4::bigint, 'E1 ten tries an hour per person (two were used above): tries 9 to 12 hear too many tries');

-- ---- F. pause and resume
select is(pg_temp.sc('s_support', 10, $q$select public.admin_promo_set_status('REEL1', 'paused', 'other', 'paused for the test')::json ->> 'status'$q$), 'paused', 'F1 support pauses a code');
select is(pg_temp.sc('s_support', 10, $q$select public.admin_promo_set_status('REEL1', 'paused', 'other', 'again for the test')::text$q$), 'ERR:SM904', 'F2 pausing it again changes nothing');
select is(pg_temp.sc('s_finance', 10, $q$select public.admin_promo_set_status('REEL1', 'active', 'other', 'finance cannot')::text$q$), 'ERR:42501', 'F3 finance cannot');
select is(pg_temp.sc('s_support', 10, $q$select public.admin_promo_set_status('REEL1', 'active', 'other', 'back on after the test')::json ->> 'status'$q$), 'active', 'F4 resumed');
select is((select count(*) from admin.audit where action in ('promo_pause', 'promo_resume')), 2::bigint, 'F5 an audit row each');
select is(pg_temp.sc('s_finance', 10, $q$select jsonb_array_length(public.admin_promo_redemptions('REEL1') -> 'items')::text$q$), '1', 'F6 the redemptions of a code are listed (finance reads)');
select is(pg_temp.sc('s_support', 10, $q$select public.admin_promo_redemptions('NOCODE1')::text$q$), 'ERR:23503', 'F7 an unknown code');

-- ---- G. nothing for the public
select is(has_table_privilege('authenticated', 'pricing.promo_codes', 'select'), false, 'G1 no client reads the codes');
select is(has_table_privilege('authenticated', 'pricing.promo_redemptions', 'select'), false, 'G2 nor the redemptions');
select is(has_function_privilege('anon', 'public.promo_redeem(uuid, text)', 'execute'), false, 'G3 anon cannot redeem');

select * from finish();
rollback;
