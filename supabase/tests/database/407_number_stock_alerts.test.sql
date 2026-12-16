-- "Tell me when mobile numbers are available" (migration 20261231998220): the Owner or an Admin ticks it, every member can read it, the worker takes the ticks once (turns them off), nobody else can touch it. Real functions, rolled back.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('Outsider@test.local');

create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$ begin perform tests.as_aal('aal2'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.tid(p text) returns text language sql as $$ select quote_literal(tests.tid(p)) $$;

-- A. what exists, and the table is closed to clients
select is((select count(*) from pg_proc p where p.pronamespace = 'public'::regnamespace and p.proname in ('number_stock_alerts_get', 'number_stock_alert_set', 'scheduler_number_stock_alert_take')), 3::bigint, 'A1 the three functions exist');
select is(has_table_privilege('authenticated', 'admin.number_stock_alerts', 'select'), false, 'A2 the table is closed to clients');
select is(pg_temp.val('anon', format($q$select public.number_stock_alerts_get(%s)::text$q$, pg_temp.tid('a'))), 'ERR:42501', 'A3 a stranger cannot read it');

-- B. nothing ticked yet; Owner and Admin can tick, Sales and Viewer cannot; another workspace cannot
select is(pg_temp.val('a_owner', format($q$select public.number_stock_alerts_get(%s)::text$q$, pg_temp.tid('a'))), '{"mobile": false}', 'B1 nothing is ticked at first');
select is(pg_temp.val('a_sales', format($q$select public.number_stock_alert_set(%s, 'mobile', true)::text$q$, pg_temp.tid('a'))), 'ERR:42501', 'B2 Sales cannot tick');
select is(pg_temp.val('a_viewer', format($q$select public.number_stock_alert_set(%s, 'mobile', true)::text$q$, pg_temp.tid('a'))), 'ERR:42501', 'B3 a Viewer cannot tick');
select is(pg_temp.val('b_owner', format($q$select public.number_stock_alert_set(%s, 'mobile', true)::text$q$, pg_temp.tid('a'))), 'ERR:42501', 'B4 another workspace cannot tick for this one');
select is(pg_temp.val('a_admin', format($q$select public.number_stock_alert_set(%s, 'mobile', true)::text$q$, pg_temp.tid('a'))), '{"mobile": true}', 'B5 an Admin can tick');
select is(pg_temp.val('a_viewer', format($q$select public.number_stock_alerts_get(%s)::text$q$, pg_temp.tid('a'))), '{"mobile": true}', 'B6 every member sees it');
select is(pg_temp.val('b_owner', format($q$select public.number_stock_alerts_get(%s)::text$q$, pg_temp.tid('b'))), '{"mobile": false}', 'B7 the other workspace is not ticked');
select is(pg_temp.val('a_owner', format($q$select public.number_stock_alert_set(%s, 'landline', true)::text$q$, pg_temp.tid('a'))), 'ERR:22023', 'B8 only mobile exists');
select is(pg_temp.val('a_owner', format($q$select public.number_stock_alert_set(%s, 'mobile', null)::text$q$, pg_temp.tid('a'))), 'ERR:22023', 'B9 a missing answer is refused');

-- C. the worker takes the ticks once
select pg_temp.val('b_owner', format($q$select public.number_stock_alert_set(%s, 'mobile', true)::text$q$, pg_temp.tid('b')));
select is(pg_temp.val('a_owner', $q$select public.scheduler_number_stock_alert_take('mobile')::text$q$), 'ERR:42501', 'C1 only the worker takes ticks');
select is(pg_temp.val('outsider', $q$select jsonb_array_length(public.scheduler_number_stock_alert_take('mobile') -> 'tenants')::text$q$), '2', 'C2 the worker is given both workspaces');
select is(pg_temp.val('outsider', $q$select jsonb_array_length(public.scheduler_number_stock_alert_take('mobile') -> 'tenants')::text$q$), '0', 'C3 asking again gives nobody: told once');
select is(pg_temp.val('a_owner', format($q$select public.number_stock_alerts_get(%s)::text$q$, pg_temp.tid('a'))), '{"mobile": false}', 'C4 the tick turned itself off');
select is((select count(*) from admin.number_stock_alerts where told_at is not null), 2::bigint, 'C5 and the time it was told is kept');
select is(pg_temp.val('outsider', $q$select public.scheduler_number_stock_alert_take('landline')::text$q$), 'ERR:22023', 'C6 an unknown kind is refused');

select * from finish();
rollback;
