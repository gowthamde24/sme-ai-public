-- public.pricing_seller_ready (migration 20261231997950): the API asks whether the invoice seller's legal name, address and SAC are set before it makes a payment order (BILLING_NEEDS_SELLER_DETAILS).
-- Owner of the workspace only; it names the missing ones and never returns a value; nothing is written.
begin;
select no_plan();
select tests.seed_two_tenants();

create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal1'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;

update pricing.settings set seller_name = null, seller_address = null, seller_sac = null;
select is(pg_temp.sc('a_owner', format($q$select public.pricing_seller_ready(%L)::text$q$, tests.tid('a')))::jsonb, '{"ready": false, "missing": ["legal_name", "address", "sac"]}'::jsonb, 'A1: all three empty: not ready, and the three are named');

update pricing.settings set seller_name = 'Example Company Private Limited';
select is(pg_temp.sc('a_owner', format($q$select public.pricing_seller_ready(%L)::text$q$, tests.tid('a')))::jsonb, '{"ready": false, "missing": ["address", "sac"]}'::jsonb, 'A2: the name set: the other two are still named');

update pricing.settings set seller_address = '1 Example Street, Example City 000000', seller_sac = '998439';
select is(pg_temp.sc('a_owner', format($q$select public.pricing_seller_ready(%L)::text$q$, tests.tid('a')))::jsonb, '{"ready": true, "missing": []}'::jsonb, 'A3: all three set: ready');

update pricing.settings set seller_name = '   ';
select is(pg_temp.sc('a_owner', format($q$select (public.pricing_seller_ready(%L)::jsonb ->> 'ready')$q$, tests.tid('a'))), 'false', 'A4: a name of spaces counts as empty');
update pricing.settings set seller_name = 'Example Company Private Limited';

select is(pg_temp.sc('a_admin', format($q$select public.pricing_seller_ready(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'B1: an Admin is refused');
select is(pg_temp.sc('a_sales', format($q$select public.pricing_seller_ready(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'B2: Sales is refused');
select is(pg_temp.sc('b_owner', format($q$select public.pricing_seller_ready(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'B3: another workspace''s Owner is refused');
select is(pg_temp.sc('anon', format($q$select public.pricing_seller_ready(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'B4: a signed-out caller is refused');
select is((select count(*) from pg_proc p where p.proname = 'pricing_seller_ready' and has_function_privilege('anon', p.oid, 'execute')), 0::bigint, 'B5: anon cannot execute it');

select * from finish();
rollback;
