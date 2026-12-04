-- A lead made by a person cannot carry a live source word (migration 20261231997710): a direct write by a signed-in role is refused for the live words (any spelling), allowed for other words, the
-- worker's and the definer functions' own writes are untouched, and a row that already has a live word can still be edited elsewhere.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();

create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.mk(p_id uuid, p_source text) returns void language plpgsql security definer set search_path = '' as $$
begin insert into public.leads (id, tenant_id, company_id, contact_id, source) values (p_id, tests.tid('a'), tests.rid('a_company'), tests.rid('a_contact'), p_source); end $$;
grant execute on function pg_temp.mk(uuid, text) to authenticated;

select is((select count(*)::int from pg_trigger where tgname = 'leads_live_source_guard' and tgrelid = 'public.leads'::regclass and not tgisinternal), 1, 'A the guard is a trigger on leads');
select is(has_function_privilege('authenticated', 'app.leads_live_source_guard()', 'execute'), false, 'A ... and no client calls the function directly');
-- a Sales member writing the table directly
select is(pg_temp.val('a_sales', format($q$with x as (insert into public.leads (id, tenant_id, company_id, contact_id, source) values (%L, %L, %L, %L, 'website_form') returning id) select count(*)::text from x$q$, tests.rid('h1'), tests.tid('a'), tests.rid('a_company'), tests.rid('a_contact'))), 'ERR:22023', 'B a lead typed in as website_form is refused');
select is(pg_temp.val('a_sales', format($q$with x as (insert into public.leads (id, tenant_id, company_id, contact_id, source) values (%L, %L, %L, %L, ' Meta-Lead-Ads ') returning id) select count(*)::text from x$q$, tests.rid('h2'), tests.tid('a'), tests.rid('a_company'), tests.rid('a_contact'))), 'ERR:22023', 'B ... any spelling');
select is(pg_temp.val('a_viewer', format($q$with x as (insert into public.leads (id, tenant_id, company_id, contact_id, source) values (%L, %L, %L, %L, 'IndiaMART') returning id) select count(*)::text from x$q$, tests.rid('h3'), tests.tid('a'), tests.rid('a_company'), tests.rid('a_contact'))) in ('ERR:22023', 'ERR:42501'), true, 'B ... and by anyone below an Admin (a Viewer cannot write at all)');
select is(pg_temp.val('a_owner', format($q$with x as (insert into public.leads (id, tenant_id, company_id, contact_id, source) values (%L, %L, %L, %L, 'IndiaMART') returning id) select count(*)::text from x$q$, tests.rid('h3'), tests.tid('a'), tests.rid('a_company'), tests.rid('a_contact'))), '1', 'B2 the Owner may (the owner-run IndiaMART pull writes it with the Owner''s own token)');
select is(pg_temp.val('a_admin', format($q$with x as (insert into public.leads (id, tenant_id, company_id, contact_id, source) values (%L, %L, %L, %L, 'website_form') returning id) select count(*)::text from x$q$, tests.rid('h6'), tests.tid('a'), tests.rid('a_company'), tests.rid('a_contact'))), '1', 'B3 ... and so may an Admin');
select is(pg_temp.val('a_sales', format($q$with x as (insert into public.leads (id, tenant_id, company_id, contact_id, source) values (%L, %L, %L, %L, 'walk-in') returning id) select count(*)::text from x$q$, tests.rid('h4'), tests.tid('a'), tests.rid('a_company'), tests.rid('a_contact'))), '1', 'C a free word is fine');
select is(pg_temp.val('a_sales', format($q$with x as (insert into public.leads (id, tenant_id, company_id, contact_id) values (%L, %L, %L, %L) returning id) select count(*)::text from x$q$, tests.rid('h5'), tests.tid('a'), tests.rid('a_company'), tests.rid('a_contact'))), '1', 'C ... and no source at all');
select is(pg_temp.val('a_sales', format($q$with x as (update public.leads set source = 'justdial' where id = %L returning id) select count(*)::text from x$q$, tests.rid('h4'))), 'ERR:22023', 'D changing a source to a live word is refused');
select is(pg_temp.val('a_sales', format($q$with x as (update public.leads set source = 'referral' where id = %L returning id) select count(*)::text from x$q$, tests.rid('h4'))), '1', 'D ... to another free word it is not');
-- the doors' own writes
select pg_temp.mk(tests.rid('d1'), 'website_form');
select is((select source from public.leads where id = tests.rid('d1')), 'website_form', 'E a definer function (the live doors) still writes the live word');
select is(pg_temp.val('a_sales', format($q$with x as (update public.leads set disqualified_reason = 'asked us to stop' where id = %L returning id) select count(*)::text from x$q$, tests.rid('d1'))), '1', 'F a row that already has a live word can still be edited in its other columns');
select is(pg_temp.val('a_sales', format($q$with x as (update public.leads set source = 'website_form' where id = %L returning id) select count(*)::text from x$q$, tests.rid('d1'))), '1', 'F ... and saving the SAME word again is not a change');

select * from finish();
rollback;
