-- Today's Needs you: `two_step_off` (migration 20261231997951). One row for an OWNER of the workspace who has no verified authenticator; nobody else; gone the moment a factor is verified.
begin;
select no_plan();
select tests.seed_two_tenants();

create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal1'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;

-- the helper enrols a verified factor for a person who signs in at aal1 unless this is on: these cases are about people WITHOUT one
select set_config('tests.no_factor', 'on', true);
delete from auth.mfa_factors where user_id in (tests.uid('a_owner'), tests.uid('a_admin'), tests.uid('b_owner'));

-- the switch is OFF by default: with it off nobody sees the item
select is(pg_temp.val('a_owner', format($q$select count(*)::text from app.today_two_step_off(%L)$q$, tests.tid('a'))), '0', 'Z1: switched off (the default), no heads-up');
select is((select enabled from public.platform_flags where key = 'today_two_step_heads_up'), false, 'Z2: the switch is off by default');
select app.operator_set_today_two_step_heads_up(true);

select is(pg_temp.val('a_owner', format($q$select count(*)::text from app.today_two_step_off(%L)$q$, tests.tid('a'))), '1', 'A1: an Owner with no authenticator gets the heads-up');
select is(pg_temp.val('a_admin', format($q$select count(*)::text from app.today_two_step_off(%L)$q$, tests.tid('a'))), '0', 'A2: an Admin does not (only the Owner can protect the account this way)');
select is(pg_temp.val('b_owner', format($q$select count(*)::text from app.today_two_step_off(%L)$q$, tests.tid('a'))), '0', 'A3: another workspace''s Owner gets nothing for this one');
select is(pg_temp.val('a_owner', format($q$select count(*)::text from jsonb_array_elements(public.today_summary(%L) -> 'needs_you') e where e ->> 'kind' = 'two_step_off'$q$, tests.tid('a'))), '1', 'B1: it is in Today''s Needs you, once');
select is(pg_temp.val('a_owner', format($q$select (e -> 'target' ->> 'type') from jsonb_array_elements(public.today_summary(%L) -> 'needs_you') e where e ->> 'kind' = 'two_step_off'$q$, tests.tid('a'))), 'security', 'B2: and points at Settings > Security');
select is(pg_temp.val('a_owner', format($q$select (e ->> 'customer') from jsonb_array_elements(public.today_summary(%L) -> 'needs_you') e where e ->> 'kind' = 'two_step_off'$q$, tests.tid('a'))), 'Your account', 'B3: the fixed words');

-- the moment a second factor is verified the item leaves
insert into auth.mfa_factors (id, user_id, friendly_name, factor_type, status, created_at, updated_at, secret)
values (gen_random_uuid(), tests.uid('a_owner'), 'phone', 'totp', 'verified', now(), now(), 'JBSWY3DPEHPK3PXP');
select is(pg_temp.val('a_owner', format($q$select count(*)::text from app.today_two_step_off(%L)$q$, tests.tid('a'))), '0', 'C1: with a verified authenticator the heads-up is gone');
select is(pg_temp.val('a_owner', format($q$select count(*)::text from jsonb_array_elements(public.today_summary(%L) -> 'needs_you') e where e ->> 'kind' = 'two_step_off'$q$, tests.tid('a'))), '0', 'C2: and out of Today');

select is((select count(*) from pg_proc p where p.proname = 'today_two_step_off' and has_function_privilege('anon', p.oid, 'execute')), 0::bigint, 'D1: a signed-out caller cannot run it');

-- "Not now, don't remind me": the person's own choice, 30 days at most 365, never shortened over an operator's exemption
delete from auth.mfa_factors where user_id = tests.uid('a_owner');
select is(pg_temp.val('a_owner', format($q$select count(*)::text from app.today_two_step_off(%L)$q$, tests.tid('a'))), '1', 'E1: without a factor the heads-up is back');
select is(pg_temp.val('a_owner', $q$select (public.heads_up_dismiss('two_step_off', 30) ->> 'kind')$q$), 'two_step_off', 'E2: the Owner says Not now');
select is(pg_temp.val('a_owner', format($q$select count(*)::text from app.today_two_step_off(%L)$q$, tests.tid('a'))), '0', 'E3: it is gone');
select is((select count(*) from public.person_heads_up where user_id = tests.uid('a_owner') and kind = 'two_step_off' and until between now() + interval '29 days' and now() + interval '31 days'), 1::bigint, 'E4: for about 30 days');
select is(pg_temp.val('a_owner', $q$select public.heads_up_dismiss('other_kind', 30)::text$q$), 'ERR:22023', 'E5: only a known kind');
select is(pg_temp.val('a_owner', $q$select public.heads_up_dismiss('two_step_off', 0)::text$q$), 'ERR:22023', 'E6: days from 1');
select is(pg_temp.val('a_owner', $q$select public.heads_up_dismiss('two_step_off', 366)::text$q$), 'ERR:22023', 'E7: at most 365');
update public.person_heads_up set until = now() - interval '1 day' where user_id = tests.uid('a_owner');
select is(pg_temp.val('a_owner', format($q$select count(*)::text from app.today_two_step_off(%L)$q$, tests.tid('a'))), '1', 'E8: after the date the nudge comes back by itself');
select is(pg_temp.val('anon', $q$select public.heads_up_dismiss('two_step_off', 30)::text$q$), 'ERR:42501', 'E9: a signed-out caller cannot');
select is((select count(*) from public.person_heads_up), 1::bigint, 'E10: and nothing was written for them');

-- the operator's exemption: an account that has chosen not to use two-step sign-in
select is(app.operator_exempt_heads_up('nobody.here@example.invalid', 'two_step_off'), 0, 'F1: an unknown e-mail changes nothing');
select is(app.operator_exempt_heads_up((select email from auth.users where id = tests.uid('a_owner')), 'two_step_off'), 1, 'F2: a known account is exempted');
select is(pg_temp.val('a_owner', format($q$select count(*)::text from app.today_two_step_off(%L)$q$, tests.tid('a'))), '0', 'F3: no heads-up for it');
select is(pg_temp.val('a_owner', $q$select ((public.heads_up_dismiss('two_step_off', 30) ->> 'until')::timestamptz between now() + interval '99 years' and now() + interval '101 years')::text$q$), 'true', 'F4: the answer is a real date about a hundred years on, never the word infinity (the API reads it as a date)');
select is((select until::text from public.person_heads_up where user_id = tests.uid('a_owner') and kind = 'two_step_off'), 'infinity', 'F4b: a button never shortens the exemption');
select is(pg_temp.val('a_admin', format($q$select count(*)::text from app.today_two_step_off(%L)$q$, tests.tid('a'))), '0', 'F5: other people are not affected (an Admin sees none either way)');
select is((select count(*) from pg_proc p where p.proname = 'operator_exempt_heads_up' and (has_function_privilege('authenticated', p.oid, 'execute') or has_function_privilege('anon', p.oid, 'execute') or has_function_privilege('service_role', p.oid, 'execute'))), 0::bigint, 'F6: no client role can run the operator function');
select is((select count(*) from information_schema.role_table_grants where table_name = 'person_heads_up' and grantee in ('anon', 'authenticated', 'service_role', 'PUBLIC')), 0::bigint, 'G1: the table has no client grants');

select * from finish();
rollback;
