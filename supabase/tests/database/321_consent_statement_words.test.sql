-- Migration 20261231996000: the consent record names the version and the words the owner saw (the "Add leads" question).
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.open_gate('a');

create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.tid(p text) returns text language sql as $$ select quote_literal(tests.tid(p)) $$;
create function pg_temp.rid(p text) returns text language sql as $$ select quote_literal(tests.rid(p)) $$;

select is((select count(*)::int from information_schema.columns where table_schema = 'public' and table_name = 'lead_consents' and column_name = 'statement_text'), 1, 'W1 the record has a column for the words');
select is((select count(*)::int from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'lead_consent_confirm_v2' and p.prosecdef), 1, 'W2 the new confirm is a definer function');
select is(has_function_privilege('anon', 'public.lead_consent_confirm_v2(uuid, uuid, text, text, text, text, text, text)', 'execute'), false, 'W3 not for anon');
select is(pg_temp.val('a_owner', format($q$select (public.lead_consent_confirm_v2(%s, %s, 'List 2 Dec 2026', 'your enquiry', 'legitimate_use', 'their own enquiry (list)', 'dr-2026-12-02-asked', 'Did these people ask you to contact them? Yes, they asked us to contact them.') ->> 'statement_version')$q$, pg_temp.tid('a'), pg_temp.rid('w1'))), 'dr-2026-12-02-asked', 'W4 the Owner confirms with the new version');
select is((select statement_text from public.lead_consents where id = tests.rid('w1')), 'Did these people ask you to contact them? Yes, they asked us to contact them.', 'W5 ... and the record holds the exact words');
select is((select basis::text from public.lead_consents where id = tests.rid('w1')), 'legitimate_use', 'W6 ... with the basis that does not say more than the owner confirmed');
select is(pg_temp.val('a_admin', format($q$select (public.lead_consent_confirm_v2(%s, %s, 'List 2 Dec 2026', 'your enquiry', 'legitimate_use', 'their own enquiry (list)', 'dr-2026-12-02-asked', 'Did these people ask you to contact them? Yes, they asked us to contact them.') ->> 'purpose')$q$, pg_temp.tid('a'), pg_temp.rid('w1'))), 'your enquiry', 'W7 the same words again are the same record');
select is(pg_temp.val('a_owner', format($q$select public.lead_consent_confirm_v2(%s, %s, 'List 2 Dec 2026', 'your enquiry', 'legitimate_use', 'their own enquiry (list)', 'dr-2026-10-27', 'Did these people ask you to contact them? Yes, they asked us to contact them.')::text$q$, pg_temp.tid('a'), pg_temp.rid('w1'))), 'ERR:23505', 'W8 the same id under another version is a conflict');
select is(pg_temp.val('a_sales', format($q$select public.lead_consent_confirm_v2(%s, %s, 'List', 'your enquiry', 'legitimate_use', 'their own enquiry (list)', 'dr-2026-12-02-asked', 'Did these people ask you to contact them? Yes, they asked us to contact them.')::text$q$, pg_temp.tid('a'), pg_temp.rid('w2'))), 'ERR:42501', 'W9 Sales cannot confirm');
select is(pg_temp.val('b_owner', format($q$select public.lead_consent_confirm_v2(%s, %s, 'List', 'your enquiry', 'legitimate_use', 'their own enquiry (list)', 'dr-2026-12-02-asked', 'Did these people ask you to contact them? Yes, they asked us to contact them.')::text$q$, pg_temp.tid('a'), pg_temp.rid('w3'))), 'ERR:42501', 'W10 nor another workspace''s Owner');
select is(pg_temp.val('a_owner', format($q$select public.lead_consent_confirm_v2(%s, %s, 'List', 'your enquiry', 'legitimate_use', 'their own enquiry (list)', 'made-up-version', 'Did these people ask you to contact them? Yes, they asked us to contact them.')::text$q$, pg_temp.tid('a'), pg_temp.rid('w4'))), 'ERR:22023', 'W11 an unknown version is refused');
select is(pg_temp.val('a_owner', format($q$select public.lead_consent_confirm_v2(%s, %s, 'List', 'your enquiry', 'legitimate_use', 'their own enquiry (list)', 'dr-2026-12-02-asked', 'short')::text$q$, pg_temp.tid('a'), pg_temp.rid('w5'))), 'ERR:22023', 'W12 words that are too short are refused');
select is(pg_temp.val('a_owner', format($q$select (public.lead_consent_confirm(%s, %s, 'Old list', 'Offers', 'explicit_consent', 'Stall form') ->> 'statement_version')$q$, pg_temp.tid('a'), pg_temp.rid('w6'))), 'dr-2026-10-27', 'W13 the first function is unchanged: the old version, no words');
select is((select statement_text from public.lead_consents where id = tests.rid('w6')), null, 'W14 ... and no words on the old kind of record');
select * from finish();
rollback;
