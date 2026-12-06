-- A linked sheet that was not shared is read again by itself (migration 20261231997740): the 30-minute retry, the way back to active, a failed retry waiting again, and what stays stopped.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.open_gate('a');
select app.operator_register_scheduler('Outsider@test.local');
create function pg_temp.clock(p text) returns void language plpgsql as $$
begin
  execute 'create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = pg_catalog as $b$ select timestamptz ' || quote_literal(p) || ' $b$';
end $$;
create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.w(p_sql text) returns text language sql as $$ select pg_temp.val('outsider', p_sql) $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select encode(sha256(convert_to(p, 'UTF8')), 'hex') $$;
create function pg_temp.due() returns text language sql as $$ select pg_temp.w('select (select string_agg(x ->> ''id'', '','') from jsonb_array_elements(public.scheduler_sheet_links_due(10, 5)) x)') $$;
create function pg_temp.st(p text) returns text language sql as $$ select status || '|' || coalesce(last_error, '-') from public.lead_sheet_links where id = tests.rid(p) $$;

select pg_temp.clock('2026-10-26 14:00:00+05:30');
select is(pg_temp.val('a_owner', format($q$select (public.lead_sheet_link_create(%L, %L, '1AbCdEfGhIjKlMnOpQrStUvWxYz0123', '0', '{"name": 0, "phone": 1}'::jsonb, %L, null, null, null) ->> 'status')$q$, tests.tid('a'), tests.rid('s1'), pg_temp.h('header-1'))), 'active', 'A1 a sheet is linked');
select is(pg_temp.w(format($q$select public.scheduler_lead_sheet_apply(%L, '[{"name": "Row One", "phone": "+00 90000 33331", "external_id": "r1"}]'::jsonb, %L) -> 'counts' ->> 'ready'$q$, tests.rid('s1'), pg_temp.h('header-1'))), '1', 'A2 the first read brings one person');

-- the sheet is un-shared: the worker's read fails
select pg_temp.clock('2026-10-26 14:10:00+05:30');
select is(pg_temp.w(format($q$select public.scheduler_lead_sheet_failed(%L, 'sheet_not_public')::text$q$, tests.rid('s1'))), 'true', 'B1 a failed read is recorded');
select is(pg_temp.st('s1'), 'needs_attention|sheet_not_public', 'B2 the link needs a look: not shared');
select is(coalesce(pg_temp.due(), '-'), '-', 'B3 it is not read again at once');
select pg_temp.clock('2026-10-26 14:25:00+05:30');
select is(coalesce(pg_temp.due(), '-'), '-', 'B4 ... nor 15 minutes later');
select pg_temp.clock('2026-10-26 14:41:00+05:30');
select is(pg_temp.due(), tests.rid('s1')::text, 'B5 ... but after 30 minutes it is read again by itself');
-- the retry fails again: it waits another 30 minutes, still needing a look
select is(pg_temp.w(format($q$select public.scheduler_lead_sheet_failed(%L, 'sheet_not_public')::text$q$, tests.rid('s1'))), 'true', 'C1 the retry fails again');
select is(pg_temp.st('s1'), 'needs_attention|sheet_not_public', 'C2 still needing a look');
select is(coalesce(pg_temp.due(), '-'), '-', 'C3 and not read again at once (another 30 minutes)');
-- the sheet is shared again: the next retry works and the link is active again
select pg_temp.clock('2026-10-26 15:15:00+05:30');
select is(pg_temp.due(), tests.rid('s1')::text, 'D1 30 minutes later it is read again');
select is(pg_temp.w(format($q$select public.scheduler_lead_sheet_apply(%L, '[{"name": "Row One", "phone": "+00 90000 33331", "external_id": "r1"}, {"name": "Row Two", "phone": "+00 90000 33332", "external_id": "r2"}]'::jsonb, %L)::text$q$, tests.rid('s1'), pg_temp.h('header-1')))::jsonb -> 'counts' ->> 'ready', '1', 'D2 the read works: the new row is saved');
select is(pg_temp.w(format($q$select public.scheduler_lead_sheet_apply(%L, '[{"name": "Row One", "phone": "+00 90000 33331", "external_id": "r1"}]'::jsonb, %L) -> 'counts' ->> 'already_imported'$q$, tests.rid('s1'), pg_temp.h('header-1'))), '1', 'D3 a row seen before is not made twice');
select is(pg_temp.st('s1'), 'active|-', 'D4 the link is active again and the error is gone');
select is((select count(*)::int from public.contacts where tenant_id = tests.tid('a') and full_name in ('Row One', 'Row Two')), 2, 'D5 two people, no doubles');

-- what stays stopped
select pg_temp.clock('2026-10-26 16:00:00+05:30');
select is(pg_temp.w(format($q$select public.scheduler_lead_sheet_apply(%L, '[{"name": "X", "phone": "+00 90000 33339"}]'::jsonb, %L) ->> 'status'$q$, tests.rid('s1'), pg_temp.h('header-CHANGED'))), 'columns_changed', 'E1 a changed header stops the link');
select pg_temp.clock('2026-10-26 18:00:00+05:30');
select is(coalesce(pg_temp.due(), '-'), '-', 'E2 ... and it is never read again by itself (a person must look)');
select is(pg_temp.st('s1'), 'needs_attention|columns_changed', 'E3 ... with its own reason');
select is(pg_temp.val('a_owner', format($q$select public.lead_sheet_link_action(%L, %L, 'resume')->> 'status'$q$, tests.tid('a'), tests.rid('s1'))), 'active', 'E4 the Owner''s Check again (resume) still brings it back at once');
select is(pg_temp.w(format($q$select public.scheduler_lead_sheet_failed(%L, 'too_large')::text$q$, tests.rid('s1'))), 'true', 'F1 a sheet that is too large stops the link');
select pg_temp.clock('2026-10-26 20:00:00+05:30');
select is(coalesce(pg_temp.due(), '-'), '-', 'F2 ... and it is not retried by itself');
select is(pg_temp.val('a_owner', format($q$select public.lead_sheet_link_action(%L, %L, 'pause')->> 'status'$q$, tests.tid('a'), tests.rid('s1'))), 'paused', 'G1 an Owner pauses it');
select pg_temp.clock('2026-10-26 23:00:00+05:30');
select is(coalesce(pg_temp.due(), '-'), '-', 'G2 a paused link is left alone');

select * from finish();
rollback;
