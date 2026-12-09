-- QUALIFICATION, the outcome of a call a standing rule placed (migration 20261231997922): the worker's result carries the rule's answer, a person's does not.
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

-- B. the worker's own result carries the rule's answer, and the outcome keeps it beside the category
select is(pg_temp.sch(format($q$select public.outreach_item_result(%L, %L, 'connected', '{"outcome": "positive", "category": "interested", "captured": {"area": "Gachibowli"}, "qualification": "qualified"}'::jsonb, 1.5, false) ->> 'status'$q$, tests.tid('a'), pg_temp.item('l1'))), 'stopped', 'B1 the worker records a connected call with the result');
select is((select d.qualification from public.outcome_details d join public.outcomes o on o.id = d.outcome_id where o.tenant_id = tests.tid('a') and o.lead_id = tests.rid('l1')), 'qualified', 'B2 the result is kept beside the outcome');
select is((select o.category from public.outcomes o where o.tenant_id = tests.tid('a') and o.lead_id = tests.rid('l1')), 'interested', 'B3 the category is untouched');
select is(pg_temp.val('a_owner', format($q$select (public.outcomes_for_lead(%L, %L, 10) -> 0 ->> 'qualification')$q$, tests.tid('a'), tests.rid('l1'))), 'qualified', 'B4 the customer''s outcomes carry it');
select is(pg_temp.val('a_sales', format($q$select (public.outcomes_list(%L, %L, null, 10, null, null) -> 'items' -> 0 ->> 'qualification')$q$, tests.tid('a'), tests.rid('k1'))), 'qualified', 'B5 the outcomes list (Sales read it) carries it');
select is(app.webhook_data('job.outcome', 'outcome', (select id from public.outcomes where tenant_id = tests.tid('a') and lead_id = tests.rid('l1')), tests.tid('a'), false) -> 'outcome' ->> 'qualification', 'qualified', 'B6 the job.outcome webhook carries it');
select is(app.webhook_data('job.outcome', 'outcome', (select id from public.outcomes where tenant_id = tests.tid('a') and lead_id = tests.rid('l1')), tests.tid('a'), false) -> 'outcome' ->> 'category', 'interested', 'B7 and the old fields are still there');
select is((select e -> 'detail' ->> 'qualification' from jsonb_array_elements(pg_temp.val('a_owner', format($q$select public.customer_timeline(%L, %L)::text$q$, tests.tid('a'), tests.rid('l1')))::jsonb) e where e ->> 'kind' = 'outcome'), 'qualified', 'B8 the customer timeline''s outcome line carries it');

-- C. a person cannot set it: the result is the code's, never typed
select is(pg_temp.val('a_owner', format($q$select public.outreach_item_result(%L, %L, 'connected', '{"outcome": "positive", "category": "interested", "qualification": "qualified"}'::jsonb, 1.5, false) ->> 'status'$q$, tests.tid('a'), pg_temp.item('l2'))), 'stopped', 'C1 an Owner records the result of a call by hand');
select is((select count(*)::int from public.outcome_details d join public.outcomes o on o.id = d.outcome_id where o.tenant_id = tests.tid('a') and o.lead_id = tests.rid('l2') and d.qualification is not null), 0, 'C2 and no qualification is kept from a person');
select is(pg_temp.sch(format($q$select public.outreach_item_result(%L, %L, 'connected', '{"outcome": "positive", "category": "interested", "qualification": "perhaps"}'::jsonb, 1.5, false)::text$q$, tests.tid('a'), pg_temp.item('l1'))) like 'ERR:%', true, 'C3 a word outside the three is not kept (the item is also already done)');
select * from finish();
rollback;
