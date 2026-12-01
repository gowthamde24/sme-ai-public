-- The consent repair (migration 20261231994300; docs/contracts/meta-lead-ads.md section 3): only the words of the ticked box count; no readable words, no grant on ANY channel; a withdrawn consent stays
-- withdrawn (Meta and the website form); the ticked words and every box's answer are kept; the older consent door is gone; a replay grants nothing twice.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.open_gate('a');
select app.operator_register_scheduler('Outsider@test.local');
create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '' as $b$ select timestamptz '2026-12-01 14:00:00+05:30' $b$;

create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.w(p_sql text) returns text language sql as $$ select pg_temp.val('outsider', p_sql) $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select encode(sha256(convert_to(p, 'UTF8')), 'hex') $$;
create function pg_temp.arrive(p_token text, p_phone text, p_name text, p_ext text, p_consent jsonb) returns text language sql as $$
  select pg_temp.w(format($q$select public.scheduler_lead_intake_live(%L, jsonb_build_array(jsonb_build_object('name', %L, 'phone', %L, 'external_id', %L, 'consent', %L::jsonb)))::text$q$, pg_temp.h(p_token), p_name, p_phone, p_ext, p_consent::text)) $$;
create function pg_temp.cons(p_name text) returns text language sql as $$ select c.phone_consent::text || '/' || c.whatsapp_consent::text from public.contacts c where c.tenant_id = tests.tid('a') and c.full_name = p_name $$;
create function pg_temp.events(p_name text) returns int language sql as $$ select count(*)::int from public.consent_events e join public.contacts c on c.id = e.contact_id where c.tenant_id = tests.tid('a') and c.full_name = p_name and e.event_type = 'granted' $$;

select pg_temp.val('a_owner', format($q$select public.lead_source_create(%L, %L, 'meta_lead_ads', 'meta_lead_ads', 'Meta lead ads', %L, 'wxyz', null, null, null)::text$q$, tests.tid('a'), tests.rid('m1'), pg_temp.h('meta-306')));

-- A. the words that count are the ticked box's own
select pg_temp.arrive('meta-306', '+919822230001', 'Body Only', '6001', '{"form_id": "77", "ticked": true, "disclaimer": "We may call you about offers. I accept the terms.", "box_text": "I accept the terms."}');
select is(pg_temp.cons('Body Only'), 'unknown/granted', 'A1 call words in the body only: no agreement to be phoned');
select pg_temp.arrive('meta-306', '+919822230002', 'Box Says Call', '6002', '{"form_id": "77", "ticked": true, "checkbox_key": "calls", "disclaimer": "Consent. You may call me about my enquiry. Send me offers.", "box_text": "You may call me about my enquiry.", "checkboxes": [{"key": "calls", "ticked": true}, {"key": "offers", "ticked": false}]}');
select is(pg_temp.cons('Box Says Call'), 'granted/granted', 'A2 call words in the ticked box: phone and WhatsApp');
select is((select ticked_box_text from public.lead_consent_evidence where tenant_id = tests.tid('a') and leadgen_id = '6002'), 'You may call me about my enquiry.', 'A3 the ticked words are kept as evidence');
select is((select checkbox_answers from public.lead_consent_evidence where tenant_id = tests.tid('a') and leadgen_id = '6002'), '[{"key": "calls", "ticked": true}, {"key": "offers", "ticked": false}]'::jsonb, 'A4 every box and its answer is kept');
select pg_temp.arrive('meta-306', '+919822230003', 'Junk Boxes', '6003', '{"form_id": "77", "ticked": false, "box_text": "You may call me.", "checkboxes": [{"key": "bad key!", "ticked": true}, {"key": "ok", "ticked": "yes"}, 7, {"key": "good", "ticked": false}]}');
select is((select checkbox_answers::text || '|' || coalesce(ticked_box_text, 'none') from public.lead_consent_evidence where tenant_id = tests.tid('a') and leadgen_id = '6003'), '[{"key": "good", "ticked": false}]|none', 'A5 only plain keys with a true or false are kept, and an unticked tick keeps no ticked words');
select is(pg_temp.cons('Junk Boxes'), 'unknown/unknown', 'A6 not ticked: nothing');

-- B. a tick whose wording cannot be read grants nothing, WhatsApp included
select pg_temp.arrive('meta-306', '+919822230004', 'No Words', '6004', '{"form_id": "77", "ticked": true, "disclaimer": null, "box_text": null}');
select is(pg_temp.cons('No Words'), 'unknown/unknown', 'B1 no wording at all: nothing');
select pg_temp.arrive('meta-306', '+919822230005', 'Body But No Box', '6005', '{"form_id": "77", "ticked": true, "disclaimer": "I agree that Shop may call or WhatsApp me about my enquiry."}');
select is(pg_temp.cons('Body But No Box'), 'unknown/unknown', 'B2 the disclaimer without the ticked box''s words: nothing, WhatsApp included');
select is(pg_temp.events('No Words') + pg_temp.events('Body But No Box'), 0, 'B3 no ledger event');
select is((select count(*)::int from public.lead_consent_evidence where tenant_id = tests.tid('a') and leadgen_id in ('6004', '6005') and ticked), 2, 'B4 the tick itself is still recorded');

-- C. a withdrawn consent stays withdrawn until a person changes it
insert into public.companies (id, tenant_id, name) values (tests.rid('co306'), tests.tid('a'), 'Consent Co');
insert into public.contacts (id, tenant_id, company_id, full_name, phone, phone_consent, whatsapp_consent) values
  (tests.rid('k306a'), tests.tid('a'), tests.rid('co306'), 'Phone Withdrawn', '+919822230006', 'withdrawn', 'unknown'),
  (tests.rid('k306b'), tests.tid('a'), tests.rid('co306'), 'Both Withdrawn', '+919822230007', 'withdrawn', 'withdrawn'),
  (tests.rid('k306c'), tests.tid('a'), tests.rid('co306'), 'Form Withdrawn', '+919822230008', 'withdrawn', 'withdrawn');
select pg_temp.arrive('meta-306', '+919822230006', 'Phone Withdrawn', '6006', '{"form_id": "77", "ticked": true, "disclaimer": "You may call me.", "box_text": "You may call me."}');
select is(pg_temp.cons('Phone Withdrawn'), 'withdrawn/granted', 'C1 a withdrawn phone consent is not restored by a new tick; the unanswered channel is');
select is((select count(*)::int from public.consent_events where contact_id = tests.rid('k306a') and channel = 'phone' and event_type = 'granted'), 0, 'C2 no phone grant in the ledger');
select is(pg_temp.arrive('meta-306', '+919822230007', 'Both Withdrawn', '6007', '{"form_id": "77", "ticked": true, "disclaimer": "You may call me.", "box_text": "You may call me."}')::jsonb ->> 'status', 'received', 'C3 the lead still arrives');
select is(pg_temp.cons('Both Withdrawn'), 'withdrawn/withdrawn', 'C4 both stay withdrawn');
select is(pg_temp.events('Both Withdrawn'), 0, 'C5 and no ledger event');

-- the website form follows the same rule
select pg_temp.val('a_owner', format($q$select public.lead_source_create(%L, %L, 'website_form', 'website_form', 'Website form', %L, 'wxyz', null, null, null)::text$q$, tests.tid('a'), tests.rid('w1'), pg_temp.h('web-306')));
select pg_temp.arrive('web-306', '+919822230008', 'Form Withdrawn', 'w-1', '{"checkbox_key": "consent", "ticked": true, "disclaimer": "I agree that Shop may call or WhatsApp me about my enquiry"}');
select is(pg_temp.cons('Form Withdrawn'), 'withdrawn/withdrawn', 'C6 a website form tick does not restore a withdrawn consent either');
select pg_temp.arrive('web-306', '+919822230009', 'Form New', 'w-2', '{"checkbox_key": "consent", "ticked": true, "disclaimer": "I agree that Shop may call or WhatsApp me about my enquiry"}');
select is(pg_temp.cons('Form New'), 'granted/granted', 'C7 an unanswered one is granted as before');

-- D. suppressed
insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid('k306d'), tests.tid('a'), tests.rid('co306'), 'Stopped One', '+919822230010');
update public.contacts set suppressed_at = now(), suppression_reason = 'opted_out' where id = tests.rid('k306d');
select pg_temp.arrive('meta-306', '+919822230010', 'Stopped One', '6010', '{"form_id": "77", "ticked": true, "disclaimer": "You may call me.", "box_text": "You may call me."}');
select is(pg_temp.cons('Stopped One'), 'unknown/unknown', 'D1 a suppressed contact is granted nothing');

-- E. a replay grants nothing twice; the older door is gone; the new columns are not client-writable
select pg_temp.arrive('meta-306', '+919822230002', 'Box Says Call', '6002', '{"form_id": "77", "ticked": true, "disclaimer": "You may call me.", "box_text": "You may call me."}');
select is(pg_temp.events('Box Says Call'), 2, 'E1 a replay adds no grant');
select is((select count(*)::int from public.lead_consent_evidence where tenant_id = tests.tid('a') and leadgen_id = '6002'), 1, 'E2 and no second evidence row');
select hasnt_function('public', 'scheduler_lead_meta_consent', 'E3 the older consent door is gone');
select is(has_column_privilege('authenticated', 'public.lead_consent_evidence', 'ticked_box_text', 'UPDATE') or has_column_privilege('authenticated', 'public.lead_consent_evidence', 'checkbox_answers', 'INSERT'), false, 'E4 no client writes the new columns');
select is(has_function_privilege('authenticated', 'app.meta_consent_apply(uuid, jsonb)', 'execute'), false, 'E5 no client calls the consent function');

select * from finish();
rollback;
