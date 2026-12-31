-- Campaign audiences are not new leads (migration 20261231998895): a person put on a campaign list gets a lead row marked audience_only that is not listed or counted, and becomes a real
-- lead (lead.created and the new-lead alert exactly once) only when they really ask or staff works on it. Invented data only.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
-- the WhatsApp channel (as 478): the REAL intake function is used below
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid('channel'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'channel@staff.test', now(), jsonb_build_object('display_name', 'channel'), now(), now();
select app.operator_register_channel_agent('channel@staff.test');
select app.operator_register_scheduler('outsider@test.local');
insert into integrations.whatsapp_accounts (tenant_id, waba_id, phone_number_id, coexistence, token_ref, status, created_by)
values (tests.tid('a'), '100000000000009', '200000000000001', true, 'default', 'active', tests.uid('a_owner'));

-- B1 (review): a MEMBER changes the status or the owner of an audience-only lead, with the REAL webhook queue (before the spies below)
create function pg_temp.q0(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid('m1'), tests.tid('a'), tests.rid('a_company'), 'Parent m1', '+0096111000001'), (tests.rid('m2'), tests.tid('a'), tests.rid('a_company'), 'Parent m2', '+0096111000002');
create temp table m (k text primary key, id uuid);
insert into m select k, app.contact_lead(tests.tid('a'), tests.rid(k), 'campaign') from unnest(array['m1', 'm2']) k;
select is(pg_temp.q0('a_sales', format('update public.leads set status = %L where id = %L returning status::text', 'in_review', (select id from m where k = 'm1'))), 'in_review', 'Z1 Sales changes the status (the real webhook queue runs): no error');
select is((select audience_only from public.leads where id = (select id from m where k = 'm1')), false, 'Z2 and it is a lead now');
select is(pg_temp.q0('a_owner', format('update public.leads set owner_user_id = %L where id = %L returning id::text', tests.uid('a_sales'), (select id from m where k = 'm2'))), (select id from m where k = 'm2')::text, 'Z3 the Owner assigns it: no error');
select is((select audience_only from public.leads where id = (select id from m where k = 'm2')), false, 'Z4 a lead now');

-- spies: what would go out (the webhook queue and the Slack/Telegram alert queue), instead of the real queues
create temp table went (event text, subject uuid);
grant all on went to public;
create or replace function app.webhook_enqueue(p_tenant uuid, p_event text, p_kind text, p_subject uuid) returns void language sql security definer set search_path = '' as $$ insert into pg_temp.went values (p_event, p_subject) $$;
create or replace function app.notify_enqueue(p_tenant uuid, p_event text, p_kind text, p_subject uuid) returns void language sql security definer set search_path = '' as $$ insert into pg_temp.went values ('alert:' || p_event, p_subject) $$;

create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.person(p_id text) returns uuid language plpgsql as $$
begin
  insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid(p_id), tests.tid('a'), tests.rid('a_company'), 'Parent ' || p_id, '+0096' || lpad((('x' || substr(md5(p_id), 1, 7))::bit(28)::int)::text, 9, '0'));
  return tests.rid(p_id);
end $$;
create function pg_temp.camp(p_id text) returns uuid language sql as $$ select app.contact_lead(tests.tid('a'), tests.rid(p_id), 'campaign') $$;
create function pg_temp.ao(p_lead uuid) returns boolean language sql as $$ select audience_only from public.leads where id = p_lead $$;
create function pg_temp.sent(p_lead uuid) returns text language sql as $$ select coalesce(string_agg(event, ',' order by event), '-') from pg_temp.went where subject = p_lead $$;
create function pg_temp.asks(p_lead uuid, p_text text) returns void language plpgsql as $$
begin
  insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body) values (gen_random_uuid(), tests.tid('a'), p_lead, 'whatsapp', now(), p_text);
  set constraints public.enquiries_lead_asked immediate;   -- the trigger runs at commit; a test never commits
  set constraints public.enquiries_lead_asked deferred;
end $$;
create function pg_temp.desk(p_user text default 'a_owner') returns text language sql as $$
  select pg_temp.q(p_user, format('select public.lead_desk_page2(%L, 100, null, null, 0, false, null, null, null, null, null, null, null, null)::text', tests.tid('a'))) $$;

-- A. a person put on a campaign list
select pg_temp.person('p1');
create temp table l (k text primary key, id uuid);
insert into l values ('p1', pg_temp.camp('p1'));
select is(pg_temp.ao((select id from l where k = 'p1')), true, 'A1 a campaign list made a lead row marked audience_only');
select is(pg_temp.sent((select id from l where k = 'p1')), '-', 'A2 no lead.created, no new-lead alert');
select is(pg_temp.desk() like 'ERR:%', false, 'A3a the Leads list answers');
select is(position((select id from l where k = 'p1')::text in pg_temp.desk()), 0, 'A3 not in the Leads list');
select is(position((select id from l where k = 'p1')::text in coalesce(pg_temp.q('a_owner', format('select public.lead_search(%L, %L, 20)::text', tests.tid('a'), 'Parent p1')), '')), 0, 'A4 not found by lead search');
select is(position((select id from l where k = 'p1')::text in coalesce(pg_temp.q('a_owner', format('select public.lead_profile_unseeded(%L, 200)::text', tests.tid('a'))), '')), 0, 'A5 no AI profile seeding for it');
select is(pg_temp.camp('p1'), (select id from l where k = 'p1'), 'A6 a second campaign list finds the same row');
select is(pg_temp.ao((select id from l where k = 'p1')), true, 'A7 and it stays audience_only');

-- B. it stays audience_only for what is not asking
select pg_temp.asks((select id from l where k = 'p1'), w) from unnest(array['STOP', ' stop! ', 'ఆపండి', 'band karo', 'RESCHEDULE', 'Cancel', '[reaction]', '[revoke]']) w;
select is(pg_temp.ao((select id from l where k = 'p1')), true, 'B1 only a stop word (any of the API''s), RESCHEDULE, CANCEL, a reaction, a deleted message: still not a lead (the stop BUTTON: W1, through the real intake)');
select is(pg_temp.sent((select id from l where k = 'p1')), '-', 'B2 and nothing went out');
-- (a stop with suppression in the same transaction, any language, also from someone already stopped: W2-W4, through the real intake and its mark)

insert into public.outcomes (tenant_id, contact_id, lead_id, kind, source_id, outcome, category, recorded_by_kind, occurred_at)
values (tests.tid('a'), tests.rid('p1'), (select id from l where k = 'p1'), 'call', gen_random_uuid(), 'negative', 'not_interested', 'person', now());
select is(pg_temp.ao((select id from l where k = 'p1')), true, 'B5 a call outcome without interest: still not a lead');

-- B5 (review): a person stopped EARLIER who now asks a real question becomes a lead (a person sees it); suppression still decides what may go to them
select pg_temp.person('s1');
insert into l values ('s1', pg_temp.camp('s1'));
update public.contacts set suppressed_at = now() - interval '2 days', suppression_reason = 'opted_out' where id = tests.rid('s1');
select pg_temp.asks((select id from l where k = 's1'), 'When does the school reopen?');
select is(pg_temp.ao((select id from l where k = 's1')), false, 'B6 a stopped person asks a real question: a lead now');
select is((select suppressed_at is not null from public.contacts where id = tests.rid('s1')), true, 'B7 and they stay stopped');

-- C. a real question: a lead now, announced exactly once
select pg_temp.person('p2');
insert into l values ('p2', pg_temp.camp('p2'));
select pg_temp.asks((select id from l where k = 'p2'), 'Is the school open tomorrow?');
select is(pg_temp.ao((select id from l where k = 'p2')), false, 'C1 the person asks something: a lead now');
select is((select became_lead_at is not null from public.leads where id = (select id from l where k = 'p2')), true, 'C2 with the moment it became one');
select is(pg_temp.sent((select id from l where k = 'p2')), 'alert:new_lead,lead.created', 'C3 lead.created and the new-lead alert, once each');
select pg_temp.asks((select id from l where k = 'p2'), 'And the bus timing?');
select is(pg_temp.sent((select id from l where k = 'p2')), 'alert:new_lead,lead.created', 'C4 a second message adds nothing');
select is(position((select id from l where k = 'p2')::text in pg_temp.desk()) > 0, true, 'C5 now in the Leads list');

-- D. the other ways to become a lead
select pg_temp.person(k) from unnest(array['d1', 'd2', 'd3', 'd4', 'd5', 'd6']) k;
insert into l select k, pg_temp.camp(k) from unnest(array['d1', 'd2', 'd3', 'd4', 'd5', 'd6']) k;
select is(app.contact_lead(tests.tid('a'), tests.rid('d1'), 'website_form'), (select id from l where k = 'd1'), 'D1 a form for the same person: the same row');
select is(pg_temp.ao((select id from l where k = 'd1')), false, 'D2 and a lead now');
update public.leads set status = 'in_review' where id = (select id from l where k = 'd2');
select is(pg_temp.ao((select id from l where k = 'd2')), false, 'D3 staff change its status: a lead now');
update public.leads set owner_user_id = tests.uid('a_sales') where id = (select id from l where k = 'd3');
select is(pg_temp.ao((select id from l where k = 'd3')), false, 'D4 staff assign it: a lead now');
insert into public.lead_arrivals (tenant_id, lead_id, contact_id, source_tag, kind) values (tests.tid('a'), (select id from l where k = 'd4'), tests.rid('d4'), 'website_form', 'first');
select is(pg_temp.ao((select id from l where k = 'd4')), false, 'D5 an arrival: a lead now');
insert into public.phone_calls (tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, end_reason, answered_at, ended_at, lead_id, contact_id)
values (tests.tid('a'), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'completed', 'goodbye', now() - interval '2 minutes', now(), (select id from l where k = 'd5'), tests.rid('d5'));
select is(pg_temp.ao((select id from l where k = 'd5')), false, 'D6 they call us: a lead now');
insert into public.outcomes (tenant_id, contact_id, lead_id, kind, source_id, outcome, category, recorded_by_kind, occurred_at)
values (tests.tid('a'), tests.rid('d6'), (select id from l where k = 'd6'), 'call', gen_random_uuid(), 'positive', 'interested', 'person', now());
select is(pg_temp.ao((select id from l where k = 'd6')), false, 'D7 a campaign call with real interest: a lead now');
select is((select count(*)::int from pg_temp.went where event = 'lead.created' and subject in (select id from l where k like 'd%')), 6, 'D8 each announced once');

-- B7 (review): staff ask to call them: a lead; the campaign's own call request does not count
select pg_temp.person(k) from unnest(array['r1', 'r2']) k;
insert into l select k, pg_temp.camp(k) from unnest(array['r1', 'r2']) k;
-- the worker makes a campaign's / recurring reminder's call request (signed in as the registered scheduler account): the mark is WHO made it, not a wording (review 2 S2)
select set_config('request.jwt.claim.sub', tests.uid('outsider')::text, true), set_config('request.jwt.claims', json_build_object('sub', tests.uid('outsider'), 'role', 'authenticated')::text, true);
insert into public.call_requests (id, tenant_id, lead_id, contact_id, company_id, reason, script_draft, language, status, request_sha256, requested_by, decided_by, decided_at, decision_note)
values (gen_random_uuid(), tests.tid('a'), (select id from l where k = 'r1'), tests.rid('r1'), tests.rid('a_company'), 'Reminder campaign: no reply after step 1', 'Hello', 'en', 'approved', repeat('1', 64), tests.uid('outsider'), tests.uid('a_owner'), now(), 'any words at all');
select set_config('request.jwt.claim.sub', '', true), set_config('request.jwt.claims', '', true);
select is(pg_temp.ao((select id from l where k = 'r1')), true, 'R1 a call request the WORKER made (campaign / recurring reminder): still not a lead');
insert into public.call_requests (id, tenant_id, lead_id, contact_id, company_id, reason, script_draft, language, status, request_sha256, requested_by)
values (gen_random_uuid(), tests.tid('a'), (select id from l where k = 'r2'), tests.rid('r2'), tests.rid('a_company'), 'Asked about admissions', 'Hello', 'en', 'requested', repeat('2', 64), tests.uid('a_sales'));
select is(pg_temp.ao((select id from l where k = 'r2')), false, 'R2 staff ask to call them: a lead now');
select is((select count(*)::int from pg_proc p where p.proname = 'lead_asked_trg') + (select count(*)::int from pg_trigger t where t.tgname in ('quotes_lead_asked', 'orders_lead_asked', 'material_quotes_lead_asked', 'price_asks_lead_asked', 'followup_drafts_lead_asked', 'call_requests_lead_asked')), 7,
          'R3 quotes, orders, material quotes, price asks, follow-ups and call requests all make it a lead');

-- B2 (review): an import that matches the hidden person makes them a lead
select pg_temp.person('i1');
insert into l values ('i1', pg_temp.camp('i1'));
select pg_temp.q('a_owner', format($q$select public.import_lead_rows(%L, %L, %L::jsonb)::text$q$, tests.tid('a'), gen_random_uuid(),
       jsonb_build_array(jsonb_build_object('company_name', (select name from public.companies where id = tests.rid('a_company')), 'contact_name', 'Parent i1',
                                            'contact_phone', (select phone from public.contacts where id = tests.rid('i1'))))::text));
select is((select count(*)::int from public.import_rows r where r.tenant_id = tests.tid('a') and r.contact_id = tests.rid('i1') and r.outcome = 'skipped_duplicate'), 1, 'I0 the import matched the hidden person (a duplicate)');
select is(pg_temp.ao((select id from l where k = 'i1')), false, 'I1 an import of the same person: a lead now, not a hidden duplicate');

-- B4 (review): new by when it became a lead
select is((select lead_at = became_lead_at from public.leads where id = (select id from l where k = 'p2')), true, 'T1 lead_at is the moment it became a lead');
select is((select lead_at = created_at from public.leads where id = (select id from l where k = 'p1')), true, 'T2 and while it is not one, its creation');

-- W (review 2, M1 / M2): the REAL WhatsApp intake marks a stop or the opt-out button; the mark, not the words or the time, keeps them hidden
create function pg_temp.h(p text) returns text language sql immutable as $$ select encode(sha256(convert_to(p, 'UTF8')), 'hex') $$;
create function pg_temp.wa(p_from text, p_kind text, p_text text, p_optout boolean) returns text language plpgsql as $$
declare v text;
begin
  perform tests.as_aal('aal1');
  v := tests.scalar_as(tests.uid('channel'), format($q$select public.wa_ingest_inbound('200000000000001', %L, %L, 'Parent', %L, %L, now()::timestamptz, %L, 1, %L) ->> 'outcome'$q$,
                       'w.' || p_from || '.' || md5(random()::text), p_from, p_kind, p_text, pg_temp.h(p_from), p_optout));
  set constraints public.enquiries_lead_asked immediate;   -- what the commit does
  set constraints public.enquiries_lead_asked deferred;
  return v;
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.wperson(p_id text, p_phone text) returns uuid language plpgsql as $$
begin
  insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid(p_id), tests.tid('a'), tests.rid('a_company'), 'Parent ' || p_id, '+' || p_phone);
  return app.contact_lead(tests.tid('a'), tests.rid(p_id), 'campaign');
end $$;
insert into l select k, pg_temp.wperson(k, ph) from (values ('w1', '0011000071'), ('w2', '0011000072'), ('w4', '0011000074'), ('w5', '0011000075')) v(k, ph);
select is(pg_temp.wa('0011000071', 'button_marketing_stop', 'Stop promotions', false), 'stored', 'W0 the intake stores the opt-out button tap (with the button''s words)');
select is(pg_temp.ao((select id from l where k = 'w1')), true, 'W1 "Stop promotions" (its words, any language): never a new lead');
select is(pg_temp.wa('0011000072', 'text', 'ఆపండి', true), 'stored', 'W2a ఆపండి (a stop the API knows)');
select is(pg_temp.ao((select id from l where k = 'w2')), true, 'W2 a stop in Telugu: never a new lead');
select is(pg_temp.wa('0011000072', 'text', 'ఆపండి', true), 'stored', 'W3a ఆపండి again, now already stopped');
select is(pg_temp.ao((select id from l where k = 'w2')), true, 'W3 a second stop: still never a new lead');
update public.contacts set suppressed_at = now() - interval '1 day', suppression_reason = 'opted_out' where id = tests.rid('w4');
select is(pg_temp.wa('0011000074', 'text', 'ఆపండి', true), 'stored', 'W4a stopped by staff earlier, then their first ఆపండి');
select is(pg_temp.ao((select id from l where k = 'w4')), true, 'W4 still never a new lead');
select is(pg_temp.wa('0011000075', 'text', 'When does the school open after the holiday?', false), 'stored', 'W5a a real question through the intake');
select is(pg_temp.ao((select id from l where k = 'w5')), false, 'W5 a real question: a lead now');
select is((select count(*)::int from workspace.enquiry_not_asking x join public.enquiries e on e.id = x.enquiry_id where e.lead_id in (select id from l where k in ('w1', 'w2', 'w4'))), 4,
          'W6 the intake marked exactly the four stops (one per message, nobody else''s)');

-- M3 (review 2): a company-only import row never unhides the company's hidden people; it makes the company's own lead
insert into public.companies (id, tenant_id, name) values (tests.rid('zeta'), tests.tid('a'), 'Bright School Zeta');
insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid('z1'), tests.tid('a'), tests.rid('zeta'), 'Parent z1', '+0011000081'), (tests.rid('z2'), tests.tid('a'), tests.rid('zeta'), 'Parent z2', '+0011000082');
insert into l select k, app.contact_lead(tests.tid('a'), tests.rid(k), 'campaign') from unnest(array['z1', 'z2']) k;
select pg_temp.q('a_owner', format($q$select public.import_lead_rows(%L, %L, %L::jsonb)::text$q$, tests.tid('a'), gen_random_uuid(), jsonb_build_array(jsonb_build_object('company_name', 'Bright School Zeta'))::text));
select is((select string_agg(audience_only::text, ',') from public.leads where id in (select id from l where k in ('z1', 'z2'))), 'true,true', 'M3a the two hidden parents stay hidden');
select is((select count(*)::int from public.leads where company_id = tests.rid('zeta') and contact_id is null and not audience_only), 1, 'M3b the company gets its own lead');

-- S3 (review 2): a form whose text is only a stop word does not make them a lead
select pg_temp.person('f1');
insert into l values ('f1', pg_temp.camp('f1'));
insert into public.lead_arrivals (tenant_id, lead_id, contact_id, source_tag, kind, message) values (tests.tid('a'), (select id from l where k = 'f1'), tests.rid('f1'), 'website_form', 'first', 'STOP');
select is(pg_temp.ao((select id from l where k = 'f1')), true, 'S3 a form with only "STOP": still not a lead');

-- P (package 2): only a stop through the REAL website intake keeps a campaign person hidden; stops in every form (emoji, apostrophe, danda, Telugu)
insert into public.contacts (id, tenant_id, company_id, full_name, email) values (tests.rid('f2'), tests.tid('a'), tests.rid('a_company'), 'Parent f2', 'f2@parents.test');
insert into l values ('f2', pg_temp.camp('f2'));
select app.lead_intake_core(tests.tid('a'), tests.uid('a_owner'), 'website_form', null, '[{"email": "f2@parents.test", "message": "STOP 🙏"}]'::jsonb, true);
select is(pg_temp.ao((select id from l where k = 'f2')), true, 'P1 a website form with only "STOP 🙏" through the real intake: still not a lead');
select is(pg_temp.sent((select id from l where k = 'f2')), '-', 'P2 no alert, no webhook');
select is((select count(*)::int from public.lead_arrivals where contact_id = tests.rid('f2')), 1, 'P3 the arrival is still written (the history keeps it)');
select app.lead_intake_core(tests.tid('a'), tests.uid('a_owner'), 'website_form', null, '[{"email": "f2@parents.test", "message": "Is there a bus from Kukatpally?"}]'::jsonb, true);
select is(pg_temp.ao((select id from l where k = 'f2')), false, 'P4 a real question through the same form: a lead now');
select is(pg_temp.sent((select id from l where k = 'f2')), 'alert:new_lead,lead.created', 'P5 alerted once');
select pg_temp.person('w9');
insert into l values ('w9', pg_temp.camp('w9'));
select pg_temp.asks((select id from l where k = 'w9'), w) from unnest(array['నిలిపివేయండి', 'STOP 🙏', 'don' || chr(8217) || 't send messages', 'don''t send messages', 'बंद करो।', '  Stop!!! ❤️ ', 'అన్సబ్స్క్రైబ్']) w;
select is(pg_temp.ao((select id from l where k = 'w9')), true, 'P6 నిలిపివేయండి, "STOP 🙏", "don''t send messages" (both apostrophes), "बंद करो।", "Stop!!! ❤️": still not a lead');
select is(app.text_is_only_a_stop('please stop by tomorrow'), false, 'P7 the whole text only: "please stop by tomorrow" is not a stop');
select is(app.text_is_only_a_stop('stop 2'), false, 'P8 a number next to it: not only a stop');
select ok(position('enquiry_not_asking' in pg_get_functiondef('app.erase_tenant(public.erasure_requests)'::regprocedure)) > 0, 'P9 erasing a workspace deletes its stop marks too');

-- S4 (package 2): the Leads list is sorted by when it became a lead; the key lead_at only where it differs
update public.leads set created_at = now() - interval '40 days', became_lead_at = now() + interval '1 minute' where id = (select id from l where k = 'f2');   -- put on the list long ago, asked just now (P4); every row of one test transaction has the same now(), so 'just now' is a minute later
select is((pg_temp.desk()::jsonb -> 'items' -> 0 ->> 'id'), (select id from l where k = 'f2')::text, 'S4a a person who asked today is at the top of the Leads list, though put on the list 40 days ago');
select is((select count(*)::int from jsonb_array_elements(pg_temp.desk()::jsonb -> 'items') i where i ? 'lead_at'), 0, 'S4b no new key in the answer (the live API''s strict model)');
select is(pg_temp.q('a_owner', format('select jsonb_array_length(public.lead_desk_page2(%L, 100, %L, %L, null, false, null, null, null, null, null, null, null, null) -> ''items'')::text',
          tests.tid('a'), (select created_at from public.leads where id = (select id from l where k = 'f2')), (select id from l where k = 'f2'))) :: int
          = (pg_temp.desk()::jsonb ->> 'total')::int - 1, true, 'S4d the cursor the live API sends (the top row''s created_at and id) gives every other lead, none twice');

-- S4 edges: between two pages the cursor's lead is archived, asks just then (its lead_at moves), or is unknown: no error, no endless page, never a lead lost
create function pg_temp.pg(p_limit int, p_at timestamptz, p_id uuid) returns jsonb language sql as $$
  select pg_temp.q('a_owner', format('select public.lead_desk_page2(%L, %s, %L, %L, null, false, null, null, null, null, null, null, null, null)::text', tests.tid('a'), p_limit, p_at, p_id))::jsonb $$;
create function pg_temp.ids(p jsonb) returns uuid[] language sql as $$ select coalesce(array_agg((i ->> 'id')::uuid), '{}') from jsonb_array_elements(p -> 'items') i $$;
create temp table all_ids as select unnest(pg_temp.ids(pg_temp.pg(100, null, null))) id;
create temp table p1 as select pg_temp.pg(2, null, null) j;
create temp table cur as select (j -> 'items' -> 1 ->> 'created_at')::timestamptz at, (j -> 'items' -> 1 ->> 'id')::uuid id from p1;
-- archived between the pages
update public.leads set archived_at = now() where id = (select id from cur);
select ok((select pg_temp.ids(j) from p1) || pg_temp.ids(pg_temp.pg(100, (select at from cur), (select id from cur))) @> (select array_agg(id) from all_ids where id <> (select id from cur)),
          'S4e the cursor lead archived between two pages: the next page answers and loses nobody');
update public.leads set archived_at = null where id = (select id from cur);
-- it asks just then: its lead_at jumps to the top
update public.leads set became_lead_at = now() + interval '5 minutes' where id = (select id from cur);
select ok((select pg_temp.ids(j) from p1) || pg_temp.ids(pg_temp.pg(100, (select at from cur), (select id from cur))) @> (select array_agg(id) from all_ids),
          'S4f its lead_at moves between two pages: no error, at worst a lead twice, nobody lost');
select ok(jsonb_array_length(pg_temp.pg(100, (select at from cur), (select id from cur)) -> 'items') <= (select count(*) from all_ids), 'S4g and the page ends (no endless page)');
-- an id the database does not know (erased): the time the API sent is used
select ok(pg_temp.pg(100, now() + interval '1 day', gen_random_uuid()) ? 'items', 'S4h a cursor whose lead is gone: no error');

-- P10-P13 (stops, round 2): the SAME texts as the API's test (test_stop_words_match_the_database.py), the same answers
select is((select coalesce(string_agg(t, ' | '), '-') from unnest(array['STOP STOP', 'STOP'||chr(10)||'stop', 'Stop it', 'pls stop', 'stop pls', 'Please stop messaging me', 'please stop sending messages', 'don''t send messages', 'Don''t message me', 'unsubscribe me', 'S T O P', 'STOPP', 'దయచేసి ఆపండి', 'మెసేజ్ చేయకండి', 'మెసేజ్ పంపకండి', 'message cheyakandi', 'apandi', 'aapandi please', 'बंद कर दो', 'band kar do', 'कृपया बंद करें', 'मैसेज मत करो', 'ದಯವಿಟ್ಟು ನಿಲ್ಲಿಸಿ', 'ಮೆಸೇಜ್ ಕಳಿಸಬೇಡಿ', 'STOP $$$', '₹ stop ₹']) t where not app.text_is_only_a_stop(t)), '-', 'P10 every listed stop is a stop (please, repeats, S T O P, Telugu, Hindi, Kannada, currency signs)');
select is((select coalesce(string_agg(t, ' | '), '-') from unnest(array['don''t send', 'do not send', 'mat bhejo', 'मत भेजो']) t where app.text_is_only_a_stop(t)), '-', 'P11 a bare "don''t send" / "mat bhejo" is not a stop (it can answer "Shall I send the photos?")');
select is((select coalesce(string_agg(t, ' | '), '-') from unnest(array['bus stop daggara', 'non-stop', 'stop by tomorrow', 'don''t send blue, send red', 'don''t stop', 'one stop shop', 'బస్ స్టాప్', 'दुकान बंद है?', 'nilabettukondi']) t where app.text_is_only_a_stop(t)), '-', 'P12 the false alarms stay quiet');
select is(app.text_is_only_a_stop('STOP' || repeat(' !', 200)) || '/' || app.text_is_only_a_stop('stop ' || repeat('x', 70)), 'true/false', 'P13 sixty characters after cleaning, as the API');

-- E. who was a lead before stays exactly as before
select pg_temp.person('e1');
insert into l values ('e1', app.contact_lead(tests.tid('a'), tests.rid('e1'), 'website_form'));
select is(pg_temp.camp('e1'), (select id from l where k = 'e1'), 'E1 a campaign list for an existing lead: the same row');
select is(pg_temp.ao((select id from l where k = 'e1')), false, 'E2 never marked');

-- F. only the database marks a row
select is(pg_temp.q('a_owner', format('update public.leads set audience_only = true where id = %L returning id::text', (select id from l where k = 'e1'))), 'ERR:42501', 'F1 a member cannot hide a lead');
select is((select count(*) from pg_proc p where p.proname in ('lead_became_real', 'lead_asked_trg', 'leads_audience_only_guard', 'webhook_trg_lead_became') and (has_function_privilege('authenticated', p.oid, 'execute') or has_function_privilege('anon', p.oid, 'execute'))), 0::bigint,
          'F2 the new functions are the database''s own');

-- G. every place that lists or counts leads knows the flag (their live bodies, patched by 998895)
select is((select count(*)::int from pg_proc p join pg_namespace n on n.oid = p.pronamespace where (n.nspname, p.proname) in (('public','lead_desk_page2'),('public','nav_counts'),('public','performance_summary'),('public','outreach_report'),
          ('public','lead_search'),('public','outreach_batch_plan'),('public','scheduler_outreach_scan'),('public','lead_profile_unseeded'),('public','job_plan_audience'),('app','webhook_trg_lead'),('app','notify_trg_lead'),('app','contact_lead'),
          ('public','import_lead_rows'),('public','workspace_search'),('public','admin_business_get'))
          and p.prosrc like '%audience_only%'), 15, 'G1 all fifteen places filter or set audience_only');

select * from finish();
rollback;
