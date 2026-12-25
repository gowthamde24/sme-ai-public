-- Many numbers, one verified person (migration 20261231998360): no one-number limit, a platform maximum per workspace (a setting), a further number's first month taken from the credits when the claim starts and given back
-- when it fails, one claim at a time per workspace, and the verified client of the same Owner's other workspace is found for reuse. Rolled back.
begin;
select no_plan();
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
values (tests.uid('hook'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'hook@test.local', now(), '{}'::jsonb, now(), now());
select app.operator_register_billing_webhook('hook@test.local');

create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;

select app.operator_set_number_picker(true, 50);
update pricing.settings set extra_number_paise = 49900;

-- the first number: no charge (its first month is held at the calling-account step)
insert into telephony.line_reserves (tenant_id, amount_paise, state, ref) values (tests.tid('a'), 49900, 'held', gen_random_uuid());   -- held at the calling-account step (since 998817 a first number without it is charged)
create temp table t_bal0 as select pricing.balance_of(tests.tid('a')) as b;
create temp table t_c1 as select pg_temp.sc('a_owner', format($q$select public.number_claim_begin(%L, '+919000000061', 'mobile')::text$q$, tests.tid('a'))) as id;
select is((select charged_paise from ops.number_purchases where id = (select id::uuid from t_c1)), 0::bigint, 'A1 the first number is not charged here');
select is(pricing.balance_of(tests.tid('a')), (select b from t_bal0), 'A2 the balance is untouched');

-- the assistant status says how the number stands
select is(pg_temp.sc('a_owner', format($q$select public.assistant_status_get(%L)::jsonb ->> 'phone_number_state'$q$, tests.tid('a'))), 'getting_ready', 'A3 a purchase in progress: the number is getting ready');
select is(pg_temp.sc('b_owner', format($q$select public.assistant_status_get(%L)::jsonb ->> 'phone_number_state'$q$, tests.tid('b'))), 'none', 'A4 a workspace with nothing: none');

-- a further number on a trial workspace is allowed now, and needs the credits
select is(pg_temp.sc('a_owner', format($q$select public.number_claim_begin(%L, '+919000000062', 'mobile')::text$q$, tests.tid('a'))), 'ERR:SM936', 'B1 a further number without credits is refused (credits needed), nothing is created');
select is((select count(*) from ops.number_purchases where number = '+919000000062'), 0::bigint, 'B2 no purchase row was made');
select pricing.credit(tests.tid('a'), 'adjustment', 'test-grant', 100000);
create temp table t_bal1 as select pricing.balance_of(tests.tid('a')) as b;
create temp table t_c2 as select pg_temp.sc('a_owner', format($q$select public.number_claim_begin(%L, '+919000000062', 'mobile')::text$q$, tests.tid('a'))) as id;
select is((select charged_paise from ops.number_purchases where id = (select id::uuid from t_c2)), 49900::bigint, 'C1 the further number is charged its first month');
select is(pricing.balance_of(tests.tid('a')), (select b from t_bal1) - 49900, 'C2 the credits went down by exactly that');
select is((select count(*) from pricing.usage where tenant_id = tests.tid('a') and kind = 'number_reserved' and ref = (select id::uuid from t_c2)), 1::bigint, 'C3 one statement line "Held for your phone number"');

-- a failed claim gives it back, once
select is(pg_temp.sc('hook', format($q$select public.number_claim_finish(%L, 'failed', 'vendor_unavailable')::text$q$, (select id from t_c2))), '', 'D1 the claim fails (the server reports it)');
select is(pricing.balance_of(tests.tid('a')), (select b from t_bal1), 'D2 the first month is back');
select is(pg_temp.sc('hook', format($q$select public.number_claim_finish(%L, 'failed')::text$q$, (select id from t_c2))), 'ERR:SM961', 'D3 a failed claim never moves again (no second refund)');
select is(pricing.balance_of(tests.tid('a')), (select b from t_bal1), 'D4 still one refund only');

-- the platform maximum, a setting
select app.operator_set_number_max(1);
select is(pg_temp.sc('a_owner', format($q$select public.number_claim_begin(%L, '+919000000063', 'mobile')::text$q$, tests.tid('a'))), 'ERR:SM931', 'E1 at the maximum (1, and the first number is in progress) a further number is refused');
select app.operator_set_number_max(10);
select is(pg_temp.sc('a_owner', format($q$select coalesce(public.number_claim_check(%L), 'ok')$q$, tests.tid('a'))), 'ok', 'E2 with the maximum back at 10 the check says ok: no "already has a number" any more');
select is(has_function_privilege('authenticated', 'app.operator_set_number_max(integer)', 'execute'), false, 'E3 no signed-in role can change the maximum');

-- the same Owner's other workspace: the verified client is found, nothing else is
insert into telephony.business_clients (tenant_id, client_id, account_type, state, created_by) values (tests.tid('a'), 5911, 'individual', 'verified', tests.uid('a_owner'));
set local session_replication_role = replica;   -- the plan's workspace-per-owner limit is its own rule; this test is about the client
insert into public.memberships (tenant_id, user_id, role) values (tests.tid('b'), tests.uid('a_owner'), 'owner');
set local session_replication_role = origin;
select is(pg_temp.sc('a_owner', format($q$select coalesce(public.business_client_reusable(%L)::text, 'none')$q$, tests.tid('b'))), '5911', 'F1 the same login''s verified client is offered to its other workspace');
select is(pg_temp.sc('a_owner', format($q$select coalesce(public.business_client_reusable(%L)::text, 'none')$q$, tests.tid('a'))), 'none', 'F2 a workspace is never offered its own client');
select is(pg_temp.sc('b_owner', format($q$select coalesce(public.business_client_reusable(%L)::text, 'none')$q$, tests.tid('b'))), 'none', 'F3 another login sees nothing of it');
select is(pg_temp.sc('a_sales', format($q$select coalesce(public.business_client_reusable(%L)::text, 'none')$q$, tests.tid('a'))), 'ERR:42501', 'F4 only an Owner may ask');
-- two workspaces may now share one client
select lives_ok(format($q$insert into telephony.business_clients (tenant_id, client_id, account_type, state, created_by) values (%L, 5911, 'individual', 'created', %L)$q$, tests.tid('b'), tests.uid('a_owner')), 'G1 two workspaces of one person may point at one client');

select * from finish();
rollback;
