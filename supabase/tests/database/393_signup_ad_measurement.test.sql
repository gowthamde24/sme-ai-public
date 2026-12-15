-- The sign-up's optional ad-measurement tick (migration 20261231998120): kept as proof, once per person, only the person's own call.
begin;
select no_plan();
select tests.seed_two_tenants();

create function pg_temp.code(p_user text, p_sql text) returns text language sql as $$ select split_part(tests.error_full_as(tests.uid(p_user), p_sql), '|', 1) $$;

select is(tests.scalar_as(tests.uid('a_owner'), $q$select (public.signup_ad_measurement('evt-abcdef123456', '2026-12-14')->>'fresh')$q$), 'true', 'A1 the first tick is stored: fresh');
select is(tests.scalar_as(tests.uid('a_owner'), $q$select (public.signup_ad_measurement('evt-abcdef123456', '2026-12-14')->>'fresh')$q$), 'false', 'A2 the same person again: stored once, not fresh');
select is(tests.scalar_as(tests.uid('a_owner'), $q$select (public.signup_ad_measurement('evt-other-9999999', '2026-12-14')->>'fresh')$q$), 'false', 'A3 a second event id for the same person: still one proof');
select is((select count(*) from signup.ad_consents where user_id = tests.uid('a_owner')), 1::bigint, 'A4 one proof row for the person');
select is(pg_temp.code('b_owner', $q$select public.signup_ad_measurement('evt-abcdef123456', '2026-12-14')$q$), 'ok', 'A5 another person using the same event id stores nothing and is not an error (conflict ignored)');
select is((select count(*) from signup.ad_consents), 1::bigint, 'A6 ... still one row');
select is(pg_temp.code('a_viewer', $q$select public.signup_ad_measurement('x', '2026-12-14')$q$), '22023', 'B1 a malformed event id is refused');
select is(pg_temp.code('a_viewer', $q$select public.signup_ad_measurement('evt-abcdef123456', 'yesterday')$q$), '22023', 'B2 a malformed notice version is refused');
select is(has_function_privilege('anon', 'public.signup_ad_measurement(text,text)', 'execute'), false, 'C1 not for visitors');
select is(has_table_privilege('authenticated', 'signup.ad_consents', 'select'), false, 'C2 no client reads the proofs');

select * from finish();
rollback;
