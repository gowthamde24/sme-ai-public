-- Today's Needs you: `two_step_off` (migration 20261231997951). One row for an OWNER of the workspace who has no verified authenticator; nobody else; gone the moment a factor is verified.
begin;
select no_plan();
select tests.seed_two_tenants();

create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal1'); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;

delete from auth.mfa_factors where user_id in (tests.uid('a_owner'), tests.uid('a_admin'), tests.uid('b_owner'));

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

select * from finish();
rollback;
