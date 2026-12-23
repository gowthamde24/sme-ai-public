-- The speed-to-lead call sweep (migration 20261231998330): the call row carries the item and the contact; the database writes the item's result from the ended row; transient refusals burn no attempt; one call per item. Rolled back. All data is synthetic.
-- The clock is pinned: Monday 2 November 2026, 11:00 India time. All data is synthetic.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();

create function pg_temp.pin(p_instant timestamptz) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant::text);
end $fn$;
select pg_temp.pin('2026-11-02T11:00:00+05:30'::timestamptz);
select app.operator_register_scheduler('x5@test.local');
create function pg_temp.val(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.sch(p_sql text) returns text language sql as $$ select pg_temp.val('x5', p_sql) $$;

select tests.cn_guards_off();
select tests.open_gate('a');
update public.platform_flags set enabled = true where key = 'outbox_enabled';
insert into public.companies (id, tenant_id, name) values (tests.rid('co'), tests.tid('a'), 'Qualification Co');
insert into public.contacts (id, tenant_id, company_id, full_name, phone, phone_consent, whatsapp_consent) values
  (tests.rid('k1'), tests.tid('a'), tests.rid('co'), 'Kiran One', '+91 98333 00001', 'granted', 'granted'),
  (tests.rid('k2'), tests.tid('a'), tests.rid('co'), 'Kiran Two', '+91 98333 00002', 'granted', 'granted');
create function pg_temp.h(p text) returns text language sql immutable as $$ select md5(p) || md5(p || 'x') $$;
select tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, tests.rid(k), jsonb_build_object('version', 1, 'phone', pg_temp.h(k || '_p'))::text)) from unnest(array['k1', 'k2']) k;
create function pg_temp.lead(p_k text, p_source text, p_at text) returns void language sql as $$
  insert into public.leads (id, tenant_id, company_id, contact_id, source, created_at) values (tests.rid('l' || right(p_k, 1)), tests.tid('a'), tests.rid('co'), tests.rid(p_k), p_source, p_at::timestamptz) $$;
select pg_temp.val('a_owner', format($q$select public.outreach_rule_save(%L, %L::jsonb)::text$q$, tests.tid('a'),
  format('{"rule_id": "%s", "source": "src1", "action": "call_within_minutes", "within_minutes": 0, "goal": "general", "channel": "call", "language": "auto", "questions": []}', tests.rid('r1'))));
create function pg_temp.item(p_lead text) returns uuid language sql as $$ select id from public.outreach_items where rule_id = tests.rid('r1') and lead_id = tests.rid(p_lead) $$;

select pg_temp.pin('2026-11-02T11:05:00+05:30'::timestamptz);
select pg_temp.lead('k1', 'src1', '2026-11-02T11:05:00+05:30');
select pg_temp.lead('k2', 'src1', '2026-11-02T11:05:00+05:30');
select is(pg_temp.sch('select public.scheduler_outreach_scan(100)::text'), '{"added": 2}', 'A1 the scan takes both leads of the rule');
select is(pg_temp.sch('select jsonb_array_length(public.scheduler_outreach_run(10) -> ''calls'')::text'), '2', 'A2 the dialer is handed both calls');

-- B. the row carries the contact and the item; only the scheduler may tie a call to an item
select is(pg_temp.sch(format($q$select (public.phone_call_begin(%L, 'outbound', 'sandbox', false, %L, 'sales_followup', 'en', null, true, null, %L)) ->> 'id'$q$, tests.tid('a'), tests.rid('k1'), pg_temp.item('l1'))) like 'ERR:%', false, 'B1 the scheduler opens a call tied to its item and contact');
select is((select (c.contact_id = tests.rid('k1') and c.outreach_item_id = pg_temp.item('l1') and not c.sandbox) from public.phone_calls c where c.outreach_item_id = pg_temp.item('l1')), true, 'B2 the row carries the contact, the item and sandbox=false (a real call)');
select is(pg_temp.val('a_owner', format($q$select (public.phone_call_begin(%L, 'outbound', 'sandbox', false, %L, 'sales_followup', 'en', null, true, null, %L)) ->> 'id'$q$, tests.tid('a'), tests.rid('k1'), pg_temp.item('l1'))), 'ERR:42501', 'B3 an Owner cannot tie a call to an item');
select is(pg_temp.sch(format($q$select public.scheduler_outreach_call_open(%L)::text$q$, pg_temp.item('l1'))), 'true', 'B4 the item has a call that is not collected: never a second call');
select is(pg_temp.sch(format($q$select public.scheduler_outreach_call_open(%L)::text$q$, pg_temp.item('l2'))), 'false', 'B5 an item with no call may be called');
select is(pg_temp.val('a_owner', format($q$select public.scheduler_outreach_call_open(%L)::text$q$, pg_temp.item('l1'))) like 'ERR:%', true, 'B6 only the worker asks');
select is(pg_temp.sch(format($q$select (public.call_facts(%L, %L, '+91 98333 00001') ->> 'weekly_calls')$q$, tests.tid('a'), tests.rid('l1'))), '1', 'B7 the call counts for the weekly limit at once (before this fix the row had no contact, so the limit read 0)');

-- a call of the other item that was written and never dialled (migration 20261231998775) lets go of the item: it may be called again, and no attempt is burned
create temp table never_dialled as select pg_temp.sch(format($q$select (public.phone_call_begin(%L, 'outbound', 'sandbox', false, %L, 'sales_followup', 'en', null, true, null, %L)) ->> 'id'$q$, tests.tid('a'), tests.rid('k2'), pg_temp.item('l2'))) as id;
select is(pg_temp.sch(format($q$select public.scheduler_outreach_call_open(%L)::text$q$, pg_temp.item('l2'))), 'true', 'B8 its row holds the item');
select is(pg_temp.sch(format($q$select public.phone_call_not_dialled(%L, %L)::text$q$, tests.tid('a'), (select id from never_dialled))), 'true', 'B9 it was never dialled');
select is(pg_temp.sch(format($q$select public.scheduler_outreach_call_open(%L)::text$q$, pg_temp.item('l2'))), 'false', 'B10 and the item is free again');

-- C. the sweep: an open call is left alone; an ended one writes the item's result once
select is(pg_temp.sch('select public.scheduler_outreach_collect(10)::text'), '{"skipped": 0, "collected": 0}', 'C1 the call is still queued: nothing is collected');
update public.phone_calls set state = 'completed', ended_at = app.outbox_now(), answered_at = app.outbox_now(), duration_s = 90, outcome = 'positive', category = 'interested', captured = '{"area": "Gachibowli"}'::jsonb where outreach_item_id = pg_temp.item('l1');
select is(pg_temp.val('a_owner', 'select public.scheduler_outreach_collect(10)::text') like 'ERR:%', true, 'C2 only the worker runs the sweep');
select is(pg_temp.sch('select public.scheduler_outreach_collect(10)::text'), '{"skipped": 0, "collected": 1}', 'C3 the ended call is collected');
select is((select count(*)::int from public.outreach_attempts a where a.item_id = pg_temp.item('l1') and a.result = 'connected'), 1, 'C4 the item has its connected attempt (written from the row, once)');
select is((select o.category from public.outcomes o where o.tenant_id = tests.tid('a') and o.lead_id = tests.rid('l1')), 'interested', 'C5 and the outcome of the call is on the lead');
select is(pg_temp.sch('select public.scheduler_outreach_collect(10)::text'), '{"skipped": 0, "collected": 0}', 'C6 a second sweep collects nothing (once)');
select is(pg_temp.sch(format($q$select public.scheduler_outreach_call_open(%L)::text$q$, pg_temp.item('l1'))), 'false', 'C7 a collected call no longer holds the item');

-- D. a transient refusal burns no attempt; a refusal that is the item's own does
select pg_temp.sch(format($q$select (public.phone_call_begin(%L, 'outbound', 'sandbox', false, %L, 'sales_followup', 'en', null, true, 'daily_cap', %L)) ->> 'id'$q$, tests.tid('a'), tests.rid('k2'), pg_temp.item('l2')));
select is(pg_temp.sch('select public.scheduler_outreach_collect(10)::text'), '{"skipped": 1, "collected": 0}', 'D1 a refusal for the daily cap is skipped');
select is((select count(*)::int from public.outreach_attempts a where a.item_id = pg_temp.item('l2')), 0, 'D2 and the lead''s attempt is not burned');
select is(pg_temp.sch(format($q$select public.scheduler_outreach_call_open(%L)::text$q$, pg_temp.item('l2'))), 'false', 'D3 a refused row never holds the item');
select pg_temp.sch(format($q$select (public.phone_call_begin(%L, 'outbound', 'sandbox', false, %L, 'sales_followup', 'en', null, true, 'no_consent', %L)) ->> 'id'$q$, tests.tid('a'), tests.rid('k2'), pg_temp.item('l2')));
select is(pg_temp.sch('select public.scheduler_outreach_collect(10)::text'), '{"skipped": 0, "collected": 1}', 'D4 a refusal that is the lead''s own (no consent) is written as a failed attempt');
select is((select count(*)::int from public.outreach_attempts a where a.item_id = pg_temp.item('l2') and a.result = 'failed'), 1, 'D5 as one failed attempt');

-- E. an outcome the database rejects does not leave the item to be redialled
select pg_temp.sch(format($q$select (public.phone_call_begin(%L, 'outbound', 'sandbox', false, %L, 'sales_followup', 'en', null, true, null, %L)) ->> 'id'$q$, tests.tid('a'), tests.rid('k2'), pg_temp.item('l2')));
update public.phone_calls set state = 'completed', ended_at = app.outbox_now(), answered_at = app.outbox_now(), duration_s = 60, outcome = 'no_answer', category = null where outreach_item_id = pg_temp.item('l2') and state = 'queued';
select is(pg_temp.sch('select public.scheduler_outreach_collect(10)::text'), '{"skipped": 0, "collected": 1}', 'E1 a connected call whose outcome the item function would refuse is still collected');
select is((select count(*)::int from public.phone_calls c where c.outreach_item_id = pg_temp.item('l2') and c.outreach_collected_at is null), 0, 'E2 and no row stays open (so the item is not called again for it)');
select * from finish();
rollback;
