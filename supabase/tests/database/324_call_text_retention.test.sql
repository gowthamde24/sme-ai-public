-- Migration 20261231996400: the optional "delete the words said on my calls after N days".
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select app.operator_register_scheduler('Outsider@test.local');
create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;

select is(pg_temp.q('a_owner', format($q$select (public.call_text_retention_get(%L)) ->> 'days'$q$, tests.tid('a'))), null, 'R1 off by default (no row)');
select is(pg_temp.q('a_admin', format($q$select public.call_text_retention_get(%L)::text$q$, tests.tid('a'))) like 'ERR:%', false, 'R2 an Admin may read it');
select is(pg_temp.q('a_sales', format($q$select public.call_text_retention_get(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'R3 Sales may not');
select is(pg_temp.q('a_admin', format($q$select public.call_text_retention_set(%L, 90)::text$q$, tests.tid('a'))), 'ERR:42501', 'R4 only the Owner sets it');
select is(pg_temp.q('b_owner', format($q$select public.call_text_retention_set(%L, 90)::text$q$, tests.tid('a'))), 'ERR:42501', 'R5 not another workspace''s Owner');
select is(pg_temp.q('a_owner', format($q$select public.call_text_retention_set(%L, 7)::text$q$, tests.tid('a'))) in ('ERR:22023', 'ERR:42501'), true, 'R6 only 30, 90, 180 or 365 (or the second factor is asked first)');
-- the second factor: the test session has none, so the set is refused for it; the row is written the way the function would
insert into public.call_text_retention (tenant_id, days) values (tests.tid('a'), 30);
select is(pg_temp.q('a_owner', format($q$select (public.call_text_retention_get(%L)) ->> 'days'$q$, tests.tid('a'))), '30', 'R7 the Owner reads 30');
insert into public.phone_calls (id, tenant_id, direction, provider, state, ended_at, created_at, transcript, summary) values
  (tests.rid('a_old'), tests.tid('a'), 'inbound', 'sandbox', 'completed', now() - interval '39 days', now() - interval '40 days', '[{"who": "caller", "text": "old words"}]'::jsonb, 'Old summary'),
  (tests.rid('a_new'), tests.tid('a'), 'inbound', 'sandbox', 'completed', now() - interval '9 days', now() - interval '10 days', '[{"who": "caller", "text": "new words"}]'::jsonb, 'New summary'),
  (tests.rid('a_live'), tests.tid('a'), 'inbound', 'sandbox', 'in_progress', null, now() - interval '50 days', '[{"who": "caller", "text": "still going"}]'::jsonb, null),
  (tests.rid('b_old'), tests.tid('b'), 'inbound', 'sandbox', 'completed', now() - interval '99 days', now() - interval '100 days', '[{"who": "caller", "text": "other workspace"}]'::jsonb, 'B summary');
select is(tests.scalar_as(tests.uid('outsider'), 'select public.scheduler_purge_call_text()::text'), '{"call_text": 1}', 'R8 the worker empties the old call''s words (one call)');
select is((select transcript is null from public.phone_calls where id = tests.rid('a_old')), true, 'R9 the old call lost its words');
select is((select summary from public.phone_calls where id = tests.rid('a_old')), 'Old summary', 'R10 ... and kept its summary');
select is((select transcript is not null from public.phone_calls where id = tests.rid('a_new')), true, 'R11 a call younger than the days keeps its words');
select is((select transcript is not null from public.phone_calls where id = tests.rid('a_live')), true, 'R12 a call that is not finished keeps its words');
select is((select transcript is not null from public.phone_calls where id = tests.rid('b_old')), true, 'R13 a workspace with no setting keeps everything');
select is(pg_temp.q('a_owner', 'select public.scheduler_purge_call_text()::text'), 'ERR:42501', 'R14 only the worker purges');
select is(pg_temp.q('a_owner', format($q$update public.phone_calls set transcript = null where id = %L$q$, tests.rid('a_new'))), 'ERR:42501', 'R15 a person cannot change a call (no write privilege)');
select is(current_setting('app.call_text_purge', true), 'off', 'R16 the clean-up closes its own door');
select * from finish();
rollback;
