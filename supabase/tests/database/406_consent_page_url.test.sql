-- Consent evidence keeps the page the person ticked on (migration 20261231998210, 16 Dec 2026): scheme, host and path only, http(s) only; a bad address is dropped and never stops the lead or the consent.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.open_gate('a');
select app.operator_register_scheduler('Outsider@test.local');

create function pg_temp.pin(p_instant text) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant);
end $fn$;
select pg_temp.pin('2026-11-02T11:00:00+05:30');
create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.w(p_sql text) returns text language sql as $$ select pg_temp.val('outsider', p_sql) $$;
create function pg_temp.tid(p text) returns text language sql as $$ select quote_literal(tests.tid(p)) $$;
create function pg_temp.rid(p text) returns text language sql as $$ select quote_literal(tests.rid(p)) $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select encode(sha256(convert_to(p, 'UTF8')), 'hex') $$;
create function pg_temp.j(p_json text, p_path text) returns text language sql as $$ select (p_json::jsonb #>> string_to_array(p_path, '.')) $$;


insert into public.companies (id, tenant_id, name) values (tests.rid('co'), tests.tid('a'), 'Consent Co');
insert into public.contacts (id, tenant_id, company_id, full_name, phone, phone_consent, whatsapp_consent) values
  (tests.rid('k1'), tests.tid('a'), tests.rid('co'), 'Kiran One', '+91 98333 00001', 'unknown', 'unknown');
insert into public.leads (id, tenant_id, company_id, contact_id, source, created_at) values (tests.rid('l1'), tests.tid('a'), tests.rid('co'), tests.rid('k1'), 'website_form', '2026-10-20T10:00:00+05:30');
select is(pg_temp.val('a_owner', format($q$select (public.lead_source_create(%s, %s, 'website_form', 'website_form', 'Website form', %L, 'wxyz', null, null, null) -> 'source' ->> 'id')$q$,
  pg_temp.tid('a'), pg_temp.rid('s1'), pg_temp.h('token-one'))), tests.rid('s1')::text, 'S1 (setup) a live Website source with no consent confirmation of its own (as the card makes it)');

create function pg_temp.live(p_phone text, p_name text, p_consent text default null) returns text language sql as $$
  select pg_temp.w(format($q$select public.scheduler_lead_intake_live(%L, jsonb_build_array(jsonb_strip_nulls(jsonb_build_object('name', %L, 'phone', %L, 'message', 'Need a saree', 'consent', %L::jsonb))))::text$q$, pg_temp.h('token-one'), p_name, p_phone, p_consent)) $$;
create function pg_temp.contact(p_phone text) returns public.contacts language sql as $$ select c from public.contacts c where c.tenant_id = tests.tid('a') and regexp_replace(c.phone, '[^0-9]', '', 'g') = regexp_replace(p_phone, '[^0-9]', '', 'g') limit 1 $$;
create function pg_temp.wcons(p_phone text) returns text language sql as $$ select (pg_temp.contact(p_phone)).whatsapp_consent::text $$;

-- A. a ticked submission with a page stores the page
select pg_temp.pin('2026-11-02T11:05:00+05:30');
select pg_temp.live('+919833300002', 'Meena Page', '{"checkbox_key": "consent", "ticked": true, "disclaimer": "I agree that Shop may call or WhatsApp me about my enquiry", "page": "https://shop.example.com/contact"}');
select is((select e.page_url from public.lead_consent_evidence e where e.tenant_id = tests.tid('a') and e.contact_id = (pg_temp.contact('+919833300002')).id), 'https://shop.example.com/contact', 'A1 the page of the tick is stored with the evidence');
select is(pg_temp.wcons('+919833300002'), 'granted', 'A2 ... and the consent is granted as before');

-- B. a page with a query, a fragment, a space or another scheme is not stored, and the lead and the consent are not lost
select pg_temp.live('+919833300003', 'Latha Query', '{"checkbox_key": "consent", "ticked": true, "disclaimer": "I agree that Shop may call or WhatsApp me about my enquiry", "page": "https://shop.example.com/contact?phone=9833300003"}');
select pg_temp.live('+919833300004', 'Ravi Script', '{"checkbox_key": "consent", "ticked": true, "disclaimer": "I agree that Shop may call or WhatsApp me about my enquiry", "page": "javascript:alert(1)"}');
select pg_temp.live('+919833300005', 'Sita Space', '{"checkbox_key": "consent", "ticked": true, "disclaimer": "I agree that Shop may call or WhatsApp me about my enquiry", "page": "https://shop.example.com/a b"}');
select is((select count(*) from public.lead_consent_evidence e where e.tenant_id = tests.tid('a') and e.page_url is not null), 1::bigint, 'B1 only the clean address was stored');
select is((select count(*) from public.lead_consent_evidence e where e.tenant_id = tests.tid('a') and e.ticked is true), 4::bigint, 'B2 ... the other three ticks were still stored as evidence');
select is(pg_temp.wcons('+919833300003'), 'granted', 'B3 a dropped page does not take the consent with it');

-- C. no page, no page stored
select pg_temp.live('+919833300006', 'Kavya NoPage', '{"checkbox_key": "consent", "ticked": true, "disclaimer": "I agree that Shop may call or WhatsApp me about my enquiry"}');
select is((select e.page_url from public.lead_consent_evidence e where e.tenant_id = tests.tid('a') and e.contact_id = (pg_temp.contact('+919833300006')).id), null, 'C1 nothing is made up when the sender gave no page');

select * from finish();
rollback;
