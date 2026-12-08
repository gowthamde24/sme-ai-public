-- Developer LIVE keys, the live lead intake (migration 20261231997820): the source words (and where they are NOT), who may call it, the enquiry proof (only the business-supplied time counts), the consent record kept verbatim, what is stored but never
-- callable, idempotency, reading back only the leads the live keys made, and the hand-written-source guard. Real functions, rolled back.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.open_gate('a');
select tests.open_gate('b');
select app.operator_register_scheduler('Outsider@test.local');
select app.operator_developer_live_set(true);
insert into public.developer_live_access (tenant_id, status, kyc_verified_at, contract_version, contract_accepted_at, a2p_declared_on, a2p_operator)
values (tests.tid('a'), 'enabled', now(), 'v1', now(), current_date, 'Test Telecom'), (tests.tid('b'), 'enabled', now(), 'v1', now(), current_date, 'Test Telecom');
create function pg_temp.h(p text) returns text language sql as $$ select encode(sha256(convert_to(p, 'UTF8')), 'hex') $$;
insert into public.developer_api_keys (tenant_id, name, mode, scopes, key_hash, prefix, last4, created_by)
values (tests.tid('a'), 'Live', 'live', array['leads:write', 'leads:read'], pg_temp.h('LK1'), 'sk_live_AAAA', 'AAAA', tests.uid('a_owner')),
       (tests.tid('a'), 'ReadOnly', 'live', array['leads:read'], pg_temp.h('LK2'), 'sk_live_BBBB', 'BBBB', tests.uid('a_owner')),
       (tests.tid('b'), 'Other', 'live', array['leads:write', 'leads:read'], pg_temp.h('LK3'), 'sk_live_CCCC', 'CCCC', tests.uid('b_owner')),
       (tests.tid('a'), 'WriteOnly', 'live', array['leads:write'], pg_temp.h('LK4'), 'sk_live_DDDD', 'DDDD', tests.uid('a_owner'));
create function pg_temp.w(p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid('outsider'), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.as_user(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.create_lead(p_key text, p_idem text, p_lead jsonb, p_sha text default null) returns text language sql as $$
  select pg_temp.w(format($q$select public.developer_live_lead_create(%L, %L, %L, %L::jsonb)::text$q$, pg_temp.h(p_key), p_idem, coalesce(p_sha, pg_temp.h(p_lead::text)), p_lead))
$$;
create function pg_temp.js(p_json text, p_path text) returns text language sql as $$ select (p_json::jsonb) #>> string_to_array(p_path, '.') $$;
create function pg_temp.cons(p_at text default null, p_extra jsonb default '{}') returns jsonb language sql as $$
  select jsonb_build_object('given', true, 'text', 'I agree that Acme may call me about my enquiry', 'text_version', 'v3', 'at', coalesce(p_at, (now() - interval '1 hour')::text), 'method', 'web_form', 'language', 'en', 'notice_url', 'https://acme.example.com/privacy', 'channels', jsonb_build_array('phone', 'whatsapp')) || p_extra
$$;
create function pg_temp.lead(p_phone text, p_extra jsonb default '{}') returns jsonb language sql as $$
  select jsonb_build_object('name', 'Dev Person', 'phone', p_phone, 'enquiry_at', (now() - interval '2 hours')::text, 'consent', pg_temp.cons()) || p_extra
$$;

-- A. the catalog
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname in ('developer_live_lead_create', 'developer_live_lead_get', 'developer_live_leads_list') and p.prosecdef
  and p.proconfig @> array['search_path=""'] and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 3::bigint, 'A1 three security-definer functions, search path locked, not for anon');
select is(app.lead_tag_ok('developer_api') and app.lead_tag_ok('developer_api_unproven') and not app.lead_tag_ok('developer_apix'), true, 'A2 both words are valid tags');
select is(position('''developer_api''' in pg_get_functiondef('app.call_back_proof(uuid, uuid, integer)'::regprocedure)) > 0 and (select count(*) from regexp_matches(pg_get_functiondef('app.call_back_proof(uuid, uuid, integer)'::regprocedure), 'developer_api', 'g')) = 1, true, 'A3 call_back_proof knows the word in ONE list (the arrivals), not in the lead list');
select is((select count(*) from regexp_matches(pg_get_functiondef('app.digital_enquiry_age_days(uuid, uuid)'::regprocedure), 'developer_api', 'g'))::int, 1, 'A4 so does the enquiry age');
select is(app.instant_source('developer_api'), 'other', 'A5 no instant call-first treatment: the source is "other"');
select is(has_table_privilege('authenticated', 'integrations.developer_live_leads', 'select') or has_table_privilege('anon', 'integrations.developer_live_leads', 'select'), false, 'A6 the idempotency table is closed to everyone');

-- B. who may call it
select is(pg_temp.as_user('a_owner', format($q$select public.developer_live_lead_create(%L, 'i0', %L, %L::jsonb)::text$q$, pg_temp.h('LK1'), repeat('a', 64), pg_temp.lead('+919810000001'))), 'ERR:42501', 'B1 only the worker account');
select is(pg_temp.create_lead('LK2', 'i0', pg_temp.lead('+919810000001')), 'ERR:42501', 'B2 a key without leads:write is refused');
select is(pg_temp.create_lead('NOPE', 'i0', pg_temp.lead('+919810000001')), 'ERR:42501', 'B3 an unknown key is refused');
select app.operator_developer_live_set(false);
select is(pg_temp.js(pg_temp.create_lead('LK1', 'i0', pg_temp.lead('+919810000001')), 'code'), 'live_not_available', 'B4 the database switch off: nothing is stored');
select app.operator_developer_live_set(true);
update public.developer_live_access set status = 'off' where tenant_id = tests.tid('a');
select is(pg_temp.js(pg_temp.create_lead('LK1', 'i0', pg_temp.lead('+919810000001')), 'code'), 'live_not_enabled', 'B5 a workspace without live access: nothing is stored');
update public.developer_live_access set status = 'enabled' where tenant_id = tests.tid('a');
select is((select count(*)::int from integrations.developer_live_leads where tenant_id in (tests.tid('a'), tests.tid('b'))), 0, 'B6 nothing was stored by the refused calls');

-- C. a proven, consented lead
select is(pg_temp.js(pg_temp.create_lead('LK1', 'c1', pg_temp.lead('+919810000011')), 'status'), 'created', 'C1 a lead with a fresh enquiry time and consent is created');
select is((select l.source from public.leads l join public.contacts c on c.id = l.contact_id where c.tenant_id = tests.tid('a') and c.phone = '+919810000011'), 'developer_api', 'C2 the source word names the real door');
select is((select c.phone_consent::text || ',' || c.whatsapp_consent::text from public.contacts c where c.tenant_id = tests.tid('a') and c.phone = '+919810000011'), 'granted,granted', 'C3 consent is granted on the business''s record');
select is((select e.ticked_box_text || '|' || e.consent_version || '|' || e.consent_method || '|' || e.consent_language || '|' || e.notice_url || '|' || (e.consent_given_at is not null)::text from public.lead_consent_evidence e where e.tenant_id = tests.tid('a') and e.source_tag = 'developer_api'),
          'I agree that Acme may call me about my enquiry|v3|web_form|en|https://acme.example.com/privacy|true', 'C4 the words, version, method, language and notice address are kept verbatim');
select is((select count(*)::int from public.consent_events ev join public.contacts c on c.id = ev.contact_id where c.tenant_id = tests.tid('a') and c.phone = '+919810000011' and ev.basis = 'explicit_consent' and ev.evidence_type = 'web_form'), 2, 'C5 two consent events (phone, WhatsApp), basis explicit_consent');
select is((select app.call_back_proof(tests.tid('a'), c.id, 7) ->> 'source' from public.contacts c where c.tenant_id = tests.tid('a') and c.phone = '+919810000011'), 'developer_api', 'C6 the enquiry counts as a written enquiry of the last 7 days');
select is(pg_temp.js(pg_temp.create_lead('LK1', 'c1', pg_temp.lead('+919810000011')), 'status'), 'replayed', 'C7 the same Idempotency-Key and body replays');
select is(pg_temp.create_lead('LK1', 'c1', pg_temp.lead('+919810000011'), pg_temp.h('another body')), '{"status": "conflict"}', 'C8 the same Idempotency-Key with another body is a conflict');
select is(pg_temp.js(pg_temp.create_lead('LK1', 'c1', pg_temp.lead('+919810000011')), 'lead.callable'), 'true', 'C9 the replayed lead says it is callable');

-- D. stored, never callable
select is(pg_temp.js(pg_temp.create_lead('LK1', 'd1', pg_temp.lead('+919810000021') - 'enquiry_at'), 'lead.source') || '/' || coalesce(pg_temp.js(pg_temp.create_lead('LK1', 'd1', pg_temp.lead('+919810000021') - 'enquiry_at'), 'lead.callable_reason'), '-'), 'developer_api_unproven/no_enquiry_time', 'D1 no enquiry time: stored under the unproven word, not callable');
select is((select app.call_back_proof(tests.tid('a'), c.id, 7) from public.contacts c where c.tenant_id = tests.tid('a') and c.phone = '+919810000021') is null, true, 'D2 and there is no proof of enquiry for them');
select is(pg_temp.js(pg_temp.create_lead('LK1', 'd2', pg_temp.lead('+919810000022', jsonb_build_object('enquiry_at', (now() - interval '10 days')::text))), 'lead.callable_reason'), 'enquiry_too_old', 'D3 an enquiry 10 days old is stored and not callable');
select is(pg_temp.js(pg_temp.create_lead('LK1', 'd3', pg_temp.lead('+919810000023', jsonb_build_object('enquiry_at', (now() - interval '100 days')::text))), 'lead.source'), 'developer_api_unproven', 'D4 older than 92 days: the unproven word');
select is(pg_temp.js(pg_temp.create_lead('LK1', 'd4', pg_temp.lead('+919810000024', jsonb_build_object('application_at', (now() - interval '4 months')::text))), 'lead.source'), 'developer_api_unproven', 'D5 an application older than three months: the unproven word');
select is(pg_temp.js(pg_temp.create_lead('LK1', 'd5', pg_temp.lead('+919810000025') - 'consent'), 'lead.callable_reason'), 'no_consent', 'D6 no consent object: stored, no consent, not callable');
select is((select c.phone_consent::text from public.contacts c where c.tenant_id = tests.tid('a') and c.phone = '+919810000025'), 'unknown', 'D7 and nothing was granted');
select is(pg_temp.js(pg_temp.create_lead('LK1', 'd6', pg_temp.lead('+919810000026', jsonb_build_object('consent', pg_temp.cons(null, '{"given": false}'))) ), 'lead.callable_reason'), 'no_consent', 'D8 consent.given false: nothing granted');
select is(pg_temp.js(pg_temp.create_lead('LK1', 'd7', pg_temp.lead('+919810000027', jsonb_build_object('consent', pg_temp.cons() - 'at'))), 'lead.callable_reason'), 'no_consent', 'D9 consent without a time: nothing granted');
select is(pg_temp.js(pg_temp.create_lead('LK1', 'd8', pg_temp.lead('+919810000028', jsonb_build_object('consent', (pg_temp.cons() - 'text') - 'text_version'))), 'lead.callable_reason'), 'no_consent', 'D10 consent without words or a version: nothing granted');
select is((select count(*)::int from public.lead_consent_evidence e where e.tenant_id = tests.tid('a') and e.source_tag = 'developer_api'), 5, 'D11 a consent record exists only for the five leads that carried a usable one');
select is(pg_temp.create_lead('LK1', 'd9', pg_temp.lead('+919810000029', jsonb_build_object('enquiry_at', (now() + interval '1 day')::text))), 'ERR:22023', 'D12 an enquiry time in the future is refused');
select is(pg_temp.create_lead('LK1', 'd10', pg_temp.lead('+919810000030', jsonb_build_object('consent', pg_temp.cons(null, '{"notice_url": "http://x.example.com/p"}')))), 'ERR:22023', 'D13 a notice address that is not https is refused');
select is(pg_temp.create_lead('LK1', 'd11', pg_temp.lead('+919810000031', jsonb_build_object('consent', pg_temp.cons(null, '{"method": "carrier pigeon"}')))), 'ERR:22023', 'D14 an unknown consent method is refused');
select is(pg_temp.create_lead('LK1', 'd12', jsonb_build_object('name', 'No contact way')), 'ERR:22023', 'D15 no phone and no e-mail is refused');

-- E. duplicates, and reading back only what the live keys made
select is(pg_temp.js(pg_temp.create_lead('LK1', 'e1', pg_temp.lead('+919810000011')), 'status'), 'duplicate', 'E1 the same phone again (another Idempotency-Key) is a duplicate: one person');
select is((select count(*)::int from public.contacts c where c.tenant_id = tests.tid('a') and c.phone = '+919810000011'), 1, 'E2 still one contact for that number');
select is(pg_temp.js(pg_temp.create_lead('LK3', 'e2', pg_temp.lead('+919810000011')), 'status'), 'created', 'E3 another workspace''s key makes its own lead for the same number');
create temp table ids as select (pg_temp.create_lead('LK1', 'c1', pg_temp.lead('+919810000011'))::jsonb #>> '{lead,id}') as lead_a, (pg_temp.create_lead('LK3', 'e2', pg_temp.lead('+919810000011'))::jsonb #>> '{lead,id}') as lead_b;
select is(pg_temp.js(pg_temp.w(format($q$select public.developer_live_lead_get(%L, %L)::text$q$, pg_temp.h('LK2'), (select lead_a from ids))), 'id'), (select lead_a from ids), 'E4 a read key reads a lead a live key made');
select is(pg_temp.w(format($q$select public.developer_live_lead_get(%L, %L)::text$q$, pg_temp.h('LK2'), (select lead_b from ids))), null, 'E5 never another workspace''s lead');
select is(pg_temp.w(format($q$select public.developer_live_lead_get(%L, %L)::text$q$, pg_temp.h('LK1'), (select id::text from public.leads where tenant_id = tests.tid('a') and source is distinct from 'developer_api' and source is distinct from 'developer_api_unproven' limit 1))), null, 'E6 never a lead the workspace made another way');
select is(pg_temp.w(format($q$select jsonb_array_length(public.developer_live_leads_list(%L, null, null, null, 51))::text$q$, pg_temp.h('LK2'))), '9', 'E7 the list holds only the developer leads of this workspace');
select is(pg_temp.w(format($q$select public.developer_live_leads_list(%L, null, null, null, 51)::text$q$, pg_temp.h('LK4'))), 'ERR:42501', 'E8 a key without leads:read cannot list');


-- G. channels: consent covers only what the person agreed to
select is(pg_temp.js(pg_temp.create_lead('LK1', 'g1', pg_temp.lead('+919810000041', jsonb_build_object('consent', pg_temp.cons(null, '{"channels": ["whatsapp"]}')))), 'lead.callable_reason'), 'no_consent', 'G1 consent for WhatsApp only: the phone is not granted, so not callable');
select is((select c.phone_consent::text || ',' || c.whatsapp_consent::text from public.contacts c where c.tenant_id = tests.tid('a') and c.phone = '+919810000041'), 'unknown,granted', 'G2 only WhatsApp was granted');
select is(pg_temp.js(pg_temp.create_lead('LK1', 'g2', pg_temp.lead('+919810000042', jsonb_build_object('consent', pg_temp.cons(null, '{"channels": []}')))), 'lead.callable_reason'), 'no_consent', 'G3 no channels named: nothing is granted');
select is((select c.phone_consent::text || ',' || c.whatsapp_consent::text from public.contacts c where c.tenant_id = tests.tid('a') and c.phone = '+919810000042'), 'unknown,unknown', 'G4 neither channel was granted');
select is((select count(*)::int from public.lead_consent_evidence e join public.contacts c on c.id = e.contact_id where c.tenant_id = tests.tid('a') and c.phone = '+919810000042' and e.source_tag = 'developer_api'), 1, 'G5 but the words were kept as evidence');
select is(pg_temp.create_lead('LK1', 'g3', pg_temp.lead('+919810000043', jsonb_build_object('consent', pg_temp.cons(null, '{"channels": ["email"]}')))), 'ERR:22023', 'G6 a channel we do not hold (email) is refused');

-- H. never over a withdrawal
select pg_temp.create_lead('LK1', 'h0', pg_temp.lead('+919810000051') - 'consent');
update public.contacts set phone_consent = 'withdrawn', whatsapp_consent = 'withdrawn' where tenant_id = tests.tid('a') and phone = '+919810000051';
insert into public.consent_events (tenant_id, contact_id, event_type, channel, created_at)
select tenant_id, id, 'withdrawn', ch, now() - interval '1 hour' from public.contacts, unnest(array['phone', 'whatsapp']::public.consent_channel[]) ch where tenant_id = tests.tid('a') and phone = '+919810000051';
select is(pg_temp.js(pg_temp.create_lead('LK1', 'h1', pg_temp.lead('+919810000051', jsonb_build_object('notes', 'second', 'consent', pg_temp.cons((now() - interval '2 hours')::text)))), 'lead.callable_reason'), 'opted_out', 'H1 a consent older than the withdrawal does not undo it: stored, opted_out');
select is((select c.phone_consent::text || ',' || c.whatsapp_consent::text from public.contacts c where c.tenant_id = tests.tid('a') and c.phone = '+919810000051'), 'withdrawn,withdrawn', 'H2 both channels stay withdrawn');
select is((select count(*)::int from public.consent_events ev join public.contacts c on c.id = ev.contact_id where c.tenant_id = tests.tid('a') and c.phone = '+919810000051' and ev.event_type = 'granted'), 0, 'H3 no granted event was written');
select is((select count(*)::int from public.lead_consent_evidence e join public.contacts c on c.id = e.contact_id where c.tenant_id = tests.tid('a') and c.phone = '+919810000051' and e.source_tag = 'developer_api'), 1, 'H4 the evidence of that post was stored');
select pg_temp.create_lead('LK1', 'h3', pg_temp.lead('+919810000051', jsonb_build_object('notes', 'third', 'consent', pg_temp.cons((now() - interval '10 minutes')::text))));
select is((select c.phone_consent::text || ',' || c.whatsapp_consent::text from public.contacts c where c.tenant_id = tests.tid('a') and c.phone = '+919810000051'), 'granted,granted', 'H6 a consent given AFTER the withdrawal grants it again, with the evidence');
select is((select count(*)::int from public.consent_events ev join public.contacts c on c.id = ev.contact_id where c.tenant_id = tests.tid('a') and c.phone = '+919810000051' and ev.event_type = 'granted' and ev.evidence_ref like 'dev_api:%'), 2, 'H7 two granted events, each pointing at the evidence');

-- I. withdrawn with no withdrawal event on record: nothing is granted
select pg_temp.create_lead('LK1', 'i0', pg_temp.lead('+919810000061') - 'consent');
update public.contacts set phone_consent = 'withdrawn' where tenant_id = tests.tid('a') and phone = '+919810000061';
select pg_temp.create_lead('LK1', 'i1', pg_temp.lead('+919810000061', jsonb_build_object('notes', 'again')));
select is((select c.phone_consent::text from public.contacts c where c.tenant_id = tests.tid('a') and c.phone = '+919810000061'), 'withdrawn', 'I1 a withdrawn status without an event to compare with is left alone');

-- J. the evidence type tells the truth about the method
select is((select ev.evidence_type::text from public.consent_events ev join public.contacts c on c.id = ev.contact_id where c.tenant_id = tests.tid('a') and c.phone = '+919810000011' and ev.event_type = 'granted' and ev.channel = 'phone'), 'web_form', 'J1 a web form is recorded as a web form');
select pg_temp.create_lead('LK1', 'j1', pg_temp.lead('+919810000071', jsonb_build_object('consent', pg_temp.cons(null, '{"method": "phone_call"}'))));
select pg_temp.create_lead('LK1', 'j2', pg_temp.lead('+919810000072', jsonb_build_object('consent', pg_temp.cons(null, '{"method": "paper"}'))));
select pg_temp.create_lead('LK1', 'j3', pg_temp.lead('+919810000073', jsonb_build_object('consent', pg_temp.cons(null, '{"method": "app"}'))));
select is((select string_agg(distinct c.phone || '=' || ev.evidence_type::text, ',' order by c.phone || '=' || ev.evidence_type::text) from public.consent_events ev join public.contacts c on c.id = ev.contact_id where c.tenant_id = tests.tid('a') and c.phone in ('+919810000071', '+919810000072', '+919810000073') and ev.event_type = 'granted' and ev.channel = 'phone'),
          '+919810000071=verbal,+919810000072=written,+919810000073=other', 'J2 phone call -> verbal, paper -> written, app -> other');

-- K. a double submit (the same words again within ten minutes, another Idempotency-Key) returns the lead that is already there
select pg_temp.create_lead('LK1', 'k1', pg_temp.lead('+919810000081', jsonb_build_object('notes', 'same words')));
select is(pg_temp.js(pg_temp.create_lead('LK1', 'k2', pg_temp.lead('+919810000081', jsonb_build_object('notes', 'same words'))), 'status') || '/' || (pg_temp.create_lead('LK1', 'k2', pg_temp.lead('+919810000081', jsonb_build_object('notes', 'same words')))::jsonb #>> '{lead,source}'), 'duplicate/developer_api', 'K1 the double submit is a duplicate and the existing lead comes back');

-- F. the hand-written source guard and the clean-up
select is(pg_temp.as_user('a_sales', format($q$with x as (insert into public.leads (id, tenant_id, company_id, contact_id, source) values (gen_random_uuid(), %L, %L, %L, 'developer_api') returning id) select count(*)::text from x$q$, tests.tid('a'), tests.rid('a_company'), tests.rid('a_contact'))), 'ERR:22023', 'F1 a Sales member cannot write the word developer_api by hand');
select is(pg_temp.as_user('a_owner', format($q$with x as (insert into public.leads (id, tenant_id, company_id, contact_id, source) values (gen_random_uuid(), %L, %L, %L, 'developer_api_unproven') returning id) select count(*)::text from x$q$, tests.tid('a'), tests.rid('a_company'), tests.rid('a_contact'))), '1', 'F1b the unproven word is no proof, so it is not guarded');
update integrations.developer_live_leads set created_at = now() - interval '31 days' where idem_key = 'd5';
select is(pg_temp.w($q$select (public.scheduler_developer_live_purge())::text$q$) is not null, true, 'F2 the purge runs');
select is((select count(*)::int from integrations.developer_live_leads where idem_key = 'd5'), 0, 'F3 an idempotency row older than 30 days is forgotten');
select is((select count(*)::int from integrations.developer_live_leads where idem_key = 'c1'), 1, 'F4 a recent one is kept');
select * from finish();
rollback;
