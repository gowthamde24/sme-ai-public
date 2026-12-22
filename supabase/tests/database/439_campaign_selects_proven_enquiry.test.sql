-- Migration 20261231998640: Campaigns can select a person who was IMPORTED first and later REALLY ASKED, by the source they asked through (a lead arrival of kind first/again with that source tag, the gate's own proof).
--   A who is found   B counted once   C since   D nothing else widened
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();

create function pg_temp.pin(p_instant timestamptz) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant::text);
end $fn$;
select pg_temp.pin('2026-12-22T11:00:00+05:30'::timestamptz);
create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.plan(p_batch text, p_who text) returns text language sql as $$
  select pg_temp.val('a_sales', format($q$select public.outreach_batch_plan(%L, %L::jsonb)::text$q$, tests.tid('a'),
    format('{"batch_id": "%s", "name": "Proven enquiry", "goal": "qualify", "channel": "call", "language": "te", "who": {"source": %s}}', tests.rid(p_batch), p_who))) $$;
create function pg_temp.people(p_batch text) returns text language sql as $$
  select coalesce(string_agg(c.full_name, ',' order by c.full_name), 'nobody') from public.outreach_items i join public.contacts c on c.id = i.contact_id where i.batch_id = tests.rid(p_batch) $$;

select tests.cn_guards_off();
select tests.open_gate('a');
select tests.open_gate('b');
insert into public.companies (id, tenant_id, name) values (tests.rid('co'), tests.tid('a'), 'Import Co'), (tests.rid('cob'), tests.tid('b'), 'Other Co');
insert into public.contacts (id, tenant_id, company_id, full_name, phone, phone_consent, whatsapp_consent, created_at) values
  (tests.rid('p1'), tests.tid('a'), tests.rid('co'), 'Asked Later',   '+91 98100 00001', 'granted', 'granted', '2026-12-01T01:00:00Z'),
  (tests.rid('p2'), tests.tid('a'), tests.rid('co'), 'Only Imported', '+91 98100 00002', 'granted', 'granted', '2026-12-01T02:00:00Z'),
  (tests.rid('p3'), tests.tid('a'), tests.rid('co'), 'Form First',    '+91 98100 00003', 'granted', 'granted', '2026-12-01T03:00:00Z'),
  (tests.rid('p4'), tests.tid('a'), tests.rid('co'), 'Repeat Only',   '+91 98100 00004', 'granted', 'granted', '2026-12-01T04:00:00Z'),
  (tests.rid('p5'), tests.tid('a'), tests.rid('co'), 'Both Ways',     '+91 98100 00005', 'granted', 'granted', '2026-12-01T05:00:00Z'),
  (tests.rid('p6'), tests.tid('a'), tests.rid('co'), 'Asked Long Ago','+91 98100 00006', 'granted', 'granted', '2026-12-01T06:00:00Z'),
  (tests.rid('p7'), tests.tid('a'), tests.rid('co'), 'Ad Not Form',   '+91 98100 00007', 'granted', 'granted', '2026-12-01T07:00:00Z'),
  (tests.rid('pb'), tests.tid('b'), tests.rid('cob'), 'Other Tenant', '+91 98100 00009', 'granted', 'granted', '2026-12-01T09:00:00Z');
insert into public.leads (id, tenant_id, company_id, contact_id, source, created_at) values
  (tests.rid('l1'),  tests.tid('a'), tests.rid('co'), tests.rid('p1'), 'crm_import',   '2026-12-06T10:00:00Z'),
  (tests.rid('l2'),  tests.tid('a'), tests.rid('co'), tests.rid('p2'), 'crm_import',   '2026-12-06T10:00:00Z'),
  (tests.rid('l3'),  tests.tid('a'), tests.rid('co'), tests.rid('p3'), 'website_form', '2026-12-20T10:00:00Z'),
  (tests.rid('l4'),  tests.tid('a'), tests.rid('co'), tests.rid('p4'), 'crm_import',   '2026-12-06T10:00:00Z'),
  (tests.rid('l5'),  tests.tid('a'), tests.rid('co'), tests.rid('p5'), 'crm_import',   '2026-12-06T10:00:00Z'),
  (tests.rid('l5b'), tests.tid('a'), tests.rid('co'), tests.rid('p5'), 'website_form', '2026-12-21T10:00:00Z'),
  (tests.rid('l6'),  tests.tid('a'), tests.rid('co'), tests.rid('p6'), 'crm_import',   '2026-11-01T10:00:00Z'),
  (tests.rid('l7'),  tests.tid('a'), tests.rid('co'), tests.rid('p7'), 'crm_import',   '2026-12-06T10:00:00Z'),
  (tests.rid('lb'),  tests.tid('b'), tests.rid('cob'), tests.rid('pb'), 'website_form', '2026-12-21T10:00:00Z');
insert into public.lead_arrivals (tenant_id, lead_id, contact_id, source_tag, kind, received_at) values
  (tests.tid('a'), tests.rid('l1'), tests.rid('p1'), 'crm_import',    'first',  '2026-12-06T10:00:00Z'),
  (tests.tid('a'), tests.rid('l1'), tests.rid('p1'), 'website_form',  'again',  '2026-12-21T11:33:00Z'),
  (tests.tid('a'), tests.rid('l2'), tests.rid('p2'), 'crm_import',    'first',  '2026-12-06T10:00:00Z'),
  (tests.tid('a'), tests.rid('l4'), tests.rid('p4'), 'website_form',  'repeat', '2026-12-21T11:33:00Z'),
  (tests.tid('a'), tests.rid('l5'), tests.rid('p5'), 'website_form',  'again',  '2026-12-21T11:33:00Z'),
  (tests.tid('a'), tests.rid('l6'), tests.rid('p6'), 'website_form',  'again',  '2026-11-02T10:00:00Z'),
  (tests.tid('a'), tests.rid('l7'), tests.rid('p7'), 'meta_lead_ads', 'again',  '2026-12-21T11:33:00Z');

-- ============================================================================ A. who is found
select is(pg_temp.people('x') , 'nobody', 'A0 nothing planned yet');
select ok(pg_temp.plan('b1', '{"source": "website_form", "status": "new"}') not like 'ERR:%', 'A1 the plan for "Website form" is made');
select is(pg_temp.people('b1'), 'Asked Later,Asked Long Ago,Both Ways,Form First', 'A2 a person imported first who asked later through the form is found, with those whose lead came from the form');
select ok(position('Only Imported' in pg_temp.people('b1')) = 0, 'A3 an imported person who never asked is NOT found by an enquiry source');
select ok(position('Repeat Only' in pg_temp.people('b1')) = 0, 'A4 a "repeat" arrival (the same person sending the same thing again) is not a new request: not found');
select ok(position('Ad Not Form' in pg_temp.people('b1')) = 0, 'A5 an arrival through another source is not this source');
select ok(position('Other Tenant' in pg_temp.people('b1')) = 0, 'A6 never another workspace''s person');
select is((select source from public.leads where id = tests.rid('l1')), 'crm_import', 'A7 the lead''s own source is not rewritten');

-- ============================================================================ B. counted once
select is((select count(*)::int from public.outreach_items where batch_id = tests.rid('b1') and contact_id = tests.rid('p5')), 1, 'B1 a person found both ways (an imported lead that asked, and a form lead) is one row');
select is((select count(*)::int from public.outreach_items where batch_id = tests.rid('b1')), 4, 'B2 four people in all');

-- ============================================================================ C. since
select ok(pg_temp.plan('b2', '{"source": "website_form", "status": "new", "since": "2026-12-15"}') not like 'ERR:%', 'C1 the plan with "since 15 December" is made');
select is(pg_temp.people('b2'), 'Asked Later,Both Ways,Form First', 'C2 since counts from the arrival: a request of 2 November is left out, the imported lead''s own old date does not matter');

-- ============================================================================ D. nothing else widened
select ok(pg_temp.plan('b3', '{"source": "crm_import", "status": "new"}') not like 'ERR:%', 'D1 the plan for the import source is made');
select is(pg_temp.people('b3'), 'Ad Not Form,Asked Later,Asked Long Ago,Both Ways,Only Imported,Repeat Only', 'D2 by the import source every imported lead is found, as before (no arrival is needed for a lead''s own source)');
select is(pg_temp.plan('b4', '{"source": "indiamart", "status": "new"}'), 'ERR:22023', 'D3 a source nobody came through finds nobody (invalid, as before)');
update public.leads set status = 'qualified' where id = tests.rid('l1');
select ok(pg_temp.plan('b5', '{"source": "website_form", "status": "new"}') not like 'ERR:%', 'D4 the plan again');
select ok(position('Asked Later' in pg_temp.people('b5')) = 0, 'D5 the status filter still applies to the lead found through its arrival');

select * from finish();
rollback;
