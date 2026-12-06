-- Import audit hardening (migration 20261231997700; reports/import-audit-5dec.md): an import gives consent only to the people it creates; a list import cannot carry a live source tag; the consent
-- of a linked sheet covers its first read only; the older import and the students import leave archived people alone; the older import finds a person by phone inside the company also when the row
-- has an e-mail address.
--   A consent only for the people it creates   B a list is never a live source   C a sheet kept in sync   D the older import   E the students import
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.open_gate('a');
select app.operator_register_scheduler('Outsider@test.local');
create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '' as $b$ select timestamptz '2026-10-26 14:00:00+05:30' $b$;

create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.w(p_sql text) returns text language sql as $$ select pg_temp.val('outsider', p_sql) $$;
create function pg_temp.tid(p text) returns text language sql as $$ select quote_literal(tests.tid(p)) $$;
create function pg_temp.rid(p text) returns text language sql as $$ select quote_literal(tests.rid(p)) $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select encode(sha256(convert_to(p, 'UTF8')), 'hex') $$;
create function pg_temp.clock(p text) returns void language plpgsql as $$
begin
  execute 'create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = pg_catalog as $b$ select timestamptz ' || quote_literal(p) || ' $b$';
end $$;
create function pg_temp.imp(p_user text, p_n text, p_kind text, p_tag text, p_consent text, p_rows text, p_dry text default 'false') returns text language sql as $$
  select pg_temp.val(p_user, format($q$select public.lead_intake_apply(%s, %s, %s, 1, %L, %L, %s, %L::jsonb, null, %s)::text$q$, pg_temp.tid('a'), pg_temp.rid('i' || p_n), pg_temp.rid('imp' || p_n), p_kind, p_tag, p_consent, p_rows, p_dry)) $$;
create function pg_temp.consent_of(p_name text, p_channel text default 'whatsapp') returns text language sql as $$
  select (case p_channel when 'whatsapp' then c.whatsapp_consent when 'phone' then c.phone_consent else c.email_consent end)::text from public.contacts c where c.tenant_id = tests.tid('a') and c.full_name = p_name $$;

select pg_temp.val('a_owner', format($q$select public.lead_consent_confirm(%s, %s, 'Diwali list', 'Offers on our flats', 'explicit_consent', 'Collected on our stall form')::text$q$, pg_temp.tid('a'), pg_temp.rid('c1')));

-- ============================================================================ A. consent only for the people the import creates
select is((pg_temp.imp('a_owner', '1', 'paste', 'pasted_list', 'null', '[{"name": "Old Timer", "phone": "+919800000001"}]'))::jsonb #>> '{counts,ready}', '1', 'A1 a first import WITHOUT consent saves the person');
select is(pg_temp.consent_of('Old Timer'), 'unknown', 'A2 ... with no consent');
select is((pg_temp.imp('a_owner', '2', 'file', 'excel_upload', pg_temp.rid('c1'), '[{"name": "Old Timer", "phone": "+919800000001"}, {"name": "Fresh", "phone": "+919800000002", "email": "fresh@example.test"}]'))::jsonb -> 'counts',
          '{"dnd": 0, "ready": 1, "blocked": 0, "invalid": 0, "no_consent": 1, "already_imported": 0, "duplicates_merged": 1}'::jsonb, 'A3 the second import, WITH consent: one new person, one who was already here');
select is(pg_temp.consent_of('Fresh'), 'granted', 'A4 the person it created has WhatsApp consent');
select is(pg_temp.consent_of('Fresh', 'phone'), 'granted', 'A5 ... and phone');
select is(pg_temp.consent_of('Fresh', 'email'), 'granted', 'A6 ... and e-mail');
select is(pg_temp.consent_of('Old Timer'), 'unknown', 'A7 the person who was already here keeps what they had: NO consent was given to them by a list');
select is(pg_temp.consent_of('Old Timer', 'phone') || pg_temp.consent_of('Old Timer', 'email'), 'unknownunknown', 'A8 ... on every channel');
select is((select count(*)::int from public.consent_events where tenant_id = tests.tid('a') and contact_id = (select id from public.contacts where tenant_id = tests.tid('a') and full_name = 'Old Timer')), 0, 'A9 nothing was recorded against them');
select is((pg_temp.imp('a_owner', '3', 'file', 'excel_upload', pg_temp.rid('c1'), '[{"name": "Third", "phone": "+919800000003"}, {"name": "Old Timer", "phone": "+919800000001"}]', 'true'))::jsonb #>> '{counts,no_consent}', '1', 'A10 the preview says the same: one person without consent');

-- ============================================================================ B. a list is never a live source
select is(pg_temp.imp('a_owner', '4', 'file', 'website_form', 'null', '[{"name": "L1", "phone": "+919800000011"}]', 'true'), 'ERR:22023', 'B1 a file import cannot be tagged website_form');
select is(pg_temp.imp('a_owner', '5', 'paste', 'meta_lead_ads', 'null', '[{"name": "L2", "phone": "+919800000012"}]', 'true'), 'ERR:22023', 'B2 ... nor meta_lead_ads');
select is(pg_temp.imp('a_owner', '6', 'vcard', 'indiamart', 'null', '[{"name": "L3", "phone": "+919800000013"}]', 'true'), 'ERR:22023', 'B3 ... nor indiamart');
select is(pg_temp.imp('a_owner', '7', 'sheet', 'webhook', 'null', '[{"name": "L4", "phone": "+919800000014"}]', 'true'), 'ERR:22023', 'B4 ... nor webhook');
select is(pg_temp.imp('a_owner', '8', 'file', 'justdial', 'null', '[{"name": "L5", "phone": "+919800000015"}]', 'true'), 'ERR:22023', 'B5 ... nor a portal');
select is((pg_temp.imp('a_owner', '9', 'file', 'excel_upload', 'null', '[{"name": "L6", "phone": "+919800000016"}]', 'true'))::jsonb #>> '{counts,ready}', '1', 'B6 the list tags still work: excel_upload');
select is((pg_temp.imp('a_owner', '10', 'sheet', 'google_sheet', 'null', '[{"name": "L7", "phone": "+919800000017"}]', 'true'))::jsonb #>> '{counts,ready}', '1', 'B7 ... google_sheet');
select is((pg_temp.imp('a_owner', '11', 'indiamart', 'indiamart', 'null', '[{"name": "L8", "phone": "+919800000018"}]', 'true'))::jsonb #>> '{counts,ready}', '1', 'B8 ... and IndiaMART''s own pull keeps its own tag');
select is((select count(*)::int from public.lead_arrivals where tenant_id = tests.tid('a') and source_tag in ('website_form', 'meta_lead_ads', 'justdial', 'webhook')), 0, 'B9 no live arrival was recorded');
-- a workspace whose real-data gate is CLOSED (a demo, a trial: nobody real can be called) may tag its invented leads as it likes (997720)
select is((pg_temp.val('b_owner', format($q$select public.lead_intake_apply(%s, %s, %s, 1, 'file', 'meta_lead_ads', null, '[{"name": "Demo Lead", "phone": "+00 90000 00071"}]'::jsonb, null, false)::text$q$, quote_literal(tests.tid('b')), pg_temp.rid('ib1'), pg_temp.rid('impb1'))))::jsonb #>> '{counts,ready}', '1', 'B10 a gate-closed workspace may import with a live tag (the demo seed)');
select is(pg_temp.val('a_owner', format($q$select public.lead_intake_apply(%s, %s, %s, 1, 'file', 'meta_lead_ads', null, '[{"name": "Real Lead", "phone": "+919800000099"}]'::jsonb, null, false)::text$q$, pg_temp.tid('a'), pg_temp.rid('ia1'), pg_temp.rid('impa1'))), 'ERR:22023', 'B11 ... a real (gate-open) workspace may not');

-- ============================================================================ C. a sheet kept in sync: the consent covers the first read only
select pg_temp.clock('2026-10-26 14:00:00+05:30');
select is(pg_temp.val('a_owner', format($q$select (public.lead_sheet_link_create(%s, %s, '1AbCdEfGhIjKlMnOpQrStUvWxYz0123', '0', '{"name": 0, "phone": 1}'::jsonb, %L, %s, null, null) ->> 'status')$q$,
  pg_temp.tid('a'), pg_temp.rid('sh1'), pg_temp.h('header-1'), pg_temp.rid('c1'))), 'active', 'C1 the Owner links a sheet with a consent');
select pg_temp.clock('2026-10-26 14:10:00+05:30');
select is(pg_temp.w(format($q$select public.scheduler_lead_sheet_apply(%s, '[{"name": "Sheet First", "phone": "+919833000001", "external_id": "r1"}]'::jsonb, %L) -> 'counts' ->> 'ready'$q$, pg_temp.rid('sh1'), pg_temp.h('header-1'))), '1', 'C2 the first read, ten minutes after linking, saves the list the Owner saw');
select is(pg_temp.consent_of('Sheet First'), 'granted', 'C3 ... with the consent the Owner confirmed');
select pg_temp.clock('2026-10-26 14:45:00+05:30');
select is(pg_temp.w(format($q$select public.scheduler_lead_sheet_apply(%s, '[{"name": "Sheet Later", "phone": "+919833000002", "external_id": "r2"}]'::jsonb, %L) -> 'counts' ->> 'ready'$q$, pg_temp.rid('sh1'), pg_temp.h('header-1'))), '1', 'C4 a row somebody adds to the sheet later is saved');
select is(pg_temp.consent_of('Sheet Later'), 'unknown', 'C5 ... with NO consent');
select is((select count(*)::int from public.contacts where tenant_id = tests.tid('a') and full_name = 'Sheet Later' and whatsapp_consent = 'granted'), 0, 'C6 nobody added later is marked as having agreed');
select pg_temp.clock('2026-10-26 14:00:00+05:30');

-- ============================================================================ D. the older import
create function pg_temp.old(p_rows text) returns text language sql as $$ select pg_temp.val('a_owner', format($q$select public.import_lead_rows(%s, gen_random_uuid(), %L::jsonb, null, false)::text$q$, pg_temp.tid('a'), p_rows)) $$;
select is((pg_temp.old('[{"company_name": "Acme Textiles", "contact_name": "Asha", "contact_email": "asha@example.test", "contact_phone": "+919811100001"}]'))::jsonb #>> '{counts,created}', '1', 'D1 the older import creates a lead for Asha');
select is((select count(*)::int from public.contacts where tenant_id = tests.tid('a') and lower(email) = 'asha@example.test'), 1, 'D2 ... one contact');
update public.contacts set archived_at = now() where tenant_id = tests.tid('a') and lower(email) = 'asha@example.test';
select is((pg_temp.old('[{"company_name": "Acme Textiles", "contact_name": "Asha", "contact_email": "asha@example.test", "contact_phone": "+919811100001"}]'))::jsonb #>> '{counts,created}', '0', 'D3 an archived person is not matched by e-mail: nothing is attached to the hidden contact (their address is still theirs, so the row is refused rather than made twice)');
select is((select count(*)::int from public.contacts where tenant_id = tests.tid('a') and lower(email) = 'asha@example.test' and archived_at is null), 0, 'D4 ... and the archived person is not revived or copied by it');
select is((pg_temp.old('[{"company_name": "Bina Silks", "contact_name": "Bina", "contact_phone": "+919811100002"}]'))::jsonb #>> '{counts,created}', '1', 'D5 a phone-only row creates Bina');
select is((pg_temp.old('[{"company_name": "Bina Silks", "contact_name": "Bina R", "contact_email": "bina@example.test", "contact_phone": "+919811100002"}]'))::jsonb #>> '{counts,skipped_duplicate}', '1', 'D6 the same company, a NEW e-mail, the same phone: it finds Bina by phone (a duplicate of her open lead)');
select is((select count(*)::int from public.contacts where tenant_id = tests.tid('a') and phone = '+919811100002'), 1, 'D7 ... no second person with the number');
select is((pg_temp.old('[{"company_name": "Other Silks", "contact_name": "Bina Cousin", "contact_email": "cousin@example.test", "contact_phone": "+919811100002"}]'))::jsonb #>> '{counts,created}', '1', 'D8 another company with the same number and an e-mail: a new person who shares it, as before');
select is((select count(*)::int from public.contacts where tenant_id = tests.tid('a') and phone = '+919811100002'), 2, 'D9 ... two people share it');
select is((pg_temp.old('[{"company_name": "Dee Cottons", "contact_name": "Dee", "contact_phone": "+919811100003"}]'))::jsonb #>> '{counts,created}', '1', 'D10 a phone-only row for a new company');
update public.contacts set archived_at = now() where tenant_id = tests.tid('a') and phone = '+919811100003';
select is((pg_temp.old('[{"company_name": "Dee Cottons", "contact_name": "Dee", "contact_phone": "+919811100003"}]'))::jsonb #>> '{counts,created}', '1', 'D11 an archived person is not matched by phone either: a new, active Dee is made, the hidden one is left alone');
select is((select count(*)::int from public.contacts where tenant_id = tests.tid('a') and phone = '+919811100003' and archived_at is not null), 1, 'D12 ... the archived Dee is still archived and untouched');
select is((select count(*)::int from public.contacts where tenant_id = tests.tid('a') and phone = '+919811100003' and archived_at is null), 1, 'D13 ... and there is exactly one active Dee');

-- ============================================================================ E. the students import
select is(position('k.archived_at is null' in pg_get_functiondef('public.students_import(uuid, uuid, jsonb)'::regprocedure)) > 0, true, 'E1 the guardian lookup of the students import leaves archived people alone');
select is(position('k.archived_at is null' in pg_get_functiondef('app.lead_intake_core(uuid, uuid, text, uuid, jsonb, boolean)'::regprocedure)) > 0, true, 'E2 (the Files import already did)');

select * from finish();
rollback;
