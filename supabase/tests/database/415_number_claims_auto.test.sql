-- Numbers finish by themselves (migration 20261231998350): only the registered scheduler account may list, move, attach, activate or release; a bought number that did not finish is listed after its waiting time, carried forward,
-- attached once; the numbers list says "getting ready" until a working call proves the number; a purchase that cannot be set up for 3 days gives the first month back once. Rolled back.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('Outsider@test.local');

create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$ begin perform tests.as_aal('aal2'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;

select is((select count(*) from pg_proc p where p.pronamespace = 'public'::regnamespace and p.proname in ('number_claims_stuck', 'number_claim_progress', 'number_claim_attach_system', 'number_activated', 'number_claim_release_system', 'number_audio_refused')), 6::bigint, 'A1 the six functions exist');

-- a purchase bought and mapped 10 minutes ago, never routed
insert into ops.number_purchases (id, tenant_id, requested_by, number, kind, state, cost_paise, created_at, updated_at)
values ('11111111-1111-1111-1111-111111111111', tests.tid('a'), tests.uid('a_owner'), '+919000000051', 'mobile', 'mapped', 29900, now() - interval '10 minutes', now() - interval '10 minutes');

-- who may
select is(pg_temp.val('a_owner', $q$select public.number_claims_stuck(10)::text$q$), 'ERR:42501', 'B1 an Owner cannot list stuck purchases');
select is(pg_temp.val('b_owner', $q$select public.number_claims_stuck(10)::text$q$), 'ERR:42501', 'B2 nor another workspace''s Owner');
select is(pg_temp.val('anon', $q$select public.number_claims_stuck(10)::text$q$), 'ERR:42501', 'B3 nor a signed-out caller');
select is(has_function_privilege('anon', 'public.number_claims_stuck(integer)', 'execute'), false, 'B4 anon cannot even execute it');
select is(pg_temp.val('a_owner', $q$select public.number_claim_attach_system('11111111-1111-1111-1111-111111111111')::text$q$), 'ERR:42501', 'B5 an Owner cannot use the worker''s attach');
select is(pg_temp.val('a_owner', $q$select public.number_activated('+919000000051')::text$q$), 'ERR:42501', 'B6 an Owner cannot mark a number as working');
select is(pg_temp.val('a_owner', $q$select public.number_claim_release_system('11111111-1111-1111-1111-111111111111')::text$q$), 'ERR:42501', 'B7 an Owner cannot trigger the release and refund');
select is(pg_temp.val('a_owner', $q$select public.number_audio_refused('+919000000051')::text$q$), 'ERR:42501', 'B8 an Owner cannot switch a number off through the audio guard');

-- listed once it is older than 2 minutes, with the client and the age
select is(pg_temp.val('outsider', $q$select (public.number_claims_stuck(10)::jsonb -> 0 ->> 'state') || ':' || jsonb_array_length(public.number_claims_stuck(10)::jsonb)::text$q$), 'mapped:0', 'C1 the worker sees the stuck purchase; the second call inside the same statement finds it already claimed');
select is(pg_temp.val('outsider', $q$select jsonb_array_length(public.number_claims_stuck(10)::jsonb)::text$q$), '0', 'C3 the list is a lease: what one runner got, a second runner right after does not get (no two runners on one purchase)');
update ops.number_purchases set last_attempt_at = now() - interval '3 minutes' where id = '11111111-1111-1111-1111-111111111111';
select is(pg_temp.val('outsider', $q$select jsonb_array_length(public.number_claims_stuck(10)::jsonb)::text$q$), '1', 'C4 after the waiting time it is listed again');

-- the numbers list: getting ready, with the reason
select is(pg_temp.val('a_owner', format($q$select (public.numbers_list(%L)::jsonb -> 0 ->> 'state') || ':' || (public.numbers_list(%L)::jsonb -> 0 ->> 'ready_hint')$q$, tests.tid('a'), tests.tid('a'))), 'getting_ready:setting_up', 'D1 the Owner sees "getting ready" (setting up)');

-- progress and attach
select is(pg_temp.val('outsider', $q$select public.number_claim_attach_system('11111111-1111-1111-1111-111111111111')::text$q$), 'ERR:SM961', 'E1 a purchase that is not routed cannot be attached');
select pg_temp.val('outsider', $q$select public.number_claim_progress('11111111-1111-1111-1111-111111111111', 'routed', null)::text$q$);
select is((select state || ':' || attempts from ops.number_purchases where id = '11111111-1111-1111-1111-111111111111'), 'routed:1', 'E2 the worker moved it to routed and counted the try');
select is(pg_temp.val('outsider', $q$select (public.number_claim_attach_system('11111111-1111-1111-1111-111111111111')::jsonb) ->> 'replayed'$q$), 'false', 'E3 attached');
select is(pg_temp.val('outsider', $q$select (public.number_claim_attach_system('11111111-1111-1111-1111-111111111111')::jsonb) ->> 'replayed'$q$), 'true', 'E4 a second attach changes nothing');
select is((select count(*) from public.phone_numbers where number = '+919000000051' and tenant_id = tests.tid('a')), 1::bigint, 'E5 exactly one line row');
select is((select state from ops.number_purchases where id = '11111111-1111-1111-1111-111111111111'), 'attached', 'E6 the purchase is attached');
select is(pg_temp.val('outsider', $q$select public.number_claim_progress('11111111-1111-1111-1111-111111111111', 'mapped', null)::text$q$), 'ERR:SM961', 'E7 an attached purchase never moves back');
select is((select activated_at is null from public.phone_numbers where number = '+919000000051'), true, 'F1 attached is not yet proven working');
select is(pg_temp.val('a_owner', format($q$select (public.numbers_list(%L)::jsonb -> 0 ->> 'state') || ':' || (public.numbers_list(%L)::jsonb -> 0 ->> 'ready_hint')$q$, tests.tid('a'), tests.tid('a'))), 'getting_ready:activation_pending', 'F2 still "getting ready", now waiting for the phone network');

-- a working call proves it, once
select is(pg_temp.val('outsider', $q$select public.number_activated('+919000000051')::text$q$), 'true', 'G1 the first working call marks it');
select is(pg_temp.val('outsider', $q$select public.number_activated('+919000000051')::text$q$), 'false', 'G2 never twice');
select is(pg_temp.val('outsider', $q$select public.number_activated('12345')::text$q$), 'ERR:22023', 'G3 a garbled number is refused');
select is(pg_temp.val('a_owner', format($q$select (public.numbers_list(%L)::jsonb -> 0 ->> 'state')$q$, tests.tid('a'))), 'calls_off', 'G4 now it is an ordinary line (calls off until the Owner switches them on)');

-- the audio guard: the line takes no calls and the purchase needs the team
update public.phone_numbers set inbound_on = true where number = '+919000000051';
select is(pg_temp.val('outsider', $q$select public.number_audio_refused('+919000000051')::text$q$), 'true', 'H1 audio that is not A-law switches the line off');
select is((select state || ':' || reason from ops.number_purchases where id = '11111111-1111-1111-1111-111111111111'), 'needs_team:bad_audio', 'H2 and the purchase needs the team');
select is(pg_temp.val('outsider', $q$select public.number_audio_refused('+919000000051')::text$q$), 'false', 'H3 once');

-- 3 days without a working number: the first month goes back once (only for a purchase that never became a working line, counted from when it first needed the team)
insert into ops.number_purchases (id, tenant_id, requested_by, number, kind, state, created_at, updated_at)
values ('22222222-2222-2222-2222-222222222222', tests.tid('b'), tests.uid('b_owner'), '+919000000052', 'mobile', 'needs_team', now() - interval '4 days', now() - interval '4 days');
update ops.number_purchases set needs_team_since = now() - interval '1 day' where id = '22222222-2222-2222-2222-222222222222';
create temp table t_bal as select pricing.balance_of(tests.tid('b')) as before;
insert into telephony.line_reserves (tenant_id, amount_paise, state, ref) values (tests.tid('b'), 49900, 'applied', gen_random_uuid());
select is(pg_temp.val('outsider', $q$select public.number_claim_release_system('11111111-1111-1111-1111-111111111111')::text$q$), 'ERR:SM961', 'I1 a purchase younger than 3 days is not released');
select is(pg_temp.val('outsider', $q$select public.number_claim_release_system('22222222-2222-2222-2222-222222222222')::text$q$), 'ERR:SM961', 'I1b only 1 day with the team: not released yet (3 days count from when it first needed the team)');
update ops.number_purchases set needs_team_since = now() - interval '4 days' where id = '22222222-2222-2222-2222-222222222222';
select is(pg_temp.val('outsider', $q$select (public.number_claim_release_system('22222222-2222-2222-2222-222222222222')::jsonb) ->> 'refunded_paise'$q$), '49900', 'I2 the first month goes back');
select is((select state from ops.number_purchases where id = '22222222-2222-2222-2222-222222222222'), 'released', 'I3 the purchase is released');
select is(pricing.balance_of(tests.tid('b')), (select before from t_bal) + 49900, 'I4 the customer holds the money again');
select is(pg_temp.val('outsider', $q$select (public.number_claim_release_system('22222222-2222-2222-2222-222222222222')::jsonb) ->> 'replayed'$q$), 'true', 'I5 a second call refunds nothing more');
select is(pricing.balance_of(tests.tid('b')), (select before from t_bal) + 49900, 'I6 still one refund only');

-- a number that was attached and later flagged bad_audio is never released or refunded, however old
select is(pg_temp.val('outsider', $q$select public.number_claim_release_system('11111111-1111-1111-1111-111111111111')::text$q$), 'ERR:SM961', 'K1 an attached number flagged bad_audio is never auto-released');
update ops.number_purchases set needs_team_since = now() - interval '9 days', created_at = now() - interval '9 days' where id = '11111111-1111-1111-1111-111111111111';
select is(pg_temp.val('outsider', $q$select public.number_claim_release_system('11111111-1111-1111-1111-111111111111')::text$q$), 'ERR:SM961', 'K2 not even after many days (the line is in use: the team decides)');
select is(pg_temp.val('outsider', $q$select jsonb_array_length(public.number_claims_stuck(10)::jsonb)::text$q$), '0', 'K3 a bad_audio purchase is never listed for a retry');

select * from finish();
rollback;
