-- Campaign audiences are not new leads (migration 20261231998895): a person put on a campaign list gets a lead row marked audience_only that is not listed or counted, and becomes a real
-- lead (lead.created and the new-lead alert exactly once) only when they really ask or staff works on it. Invented data only.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();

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
select pg_temp.asks((select id from l where k = 'p1'), w) from unnest(array['STOP', ' stop! ', 'RESCHEDULE', 'Cancel', '[reaction]', '[revoke]', '[button marketing stop]']) w;
select is(pg_temp.ao((select id from l where k = 'p1')), true, 'B1 STOP, RESCHEDULE, CANCEL, a reaction, a deleted message, the stop button: still not a lead');
select is(pg_temp.sent((select id from l where k = 'p1')), '-', 'B2 and nothing went out');
-- the STOP arrives: the message and the suppression in ONE transaction (as wa_ingest_inbound does), checked at commit
insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body) values (gen_random_uuid(), tests.tid('a'), (select id from l where k = 'p1'), 'whatsapp', now(), 'Please stop sending these');
update public.contacts set suppressed_at = now(), suppression_reason = 'opted_out' where id = tests.rid('p1');
set constraints public.enquiries_lead_asked immediate;
set constraints public.enquiries_lead_asked deferred;
select is(pg_temp.ao((select id from l where k = 'p1')), true, 'B3 the stop itself (suppressed in the same transaction as its message) never makes a lead');
select is(pg_temp.sent((select id from l where k = 'p1')), '-', 'B4 no alert, no webhook for a STOP');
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
insert into public.call_requests (id, tenant_id, lead_id, contact_id, company_id, reason, script_draft, language, status, request_sha256, requested_by, decided_by, decided_at, decision_note)
values (gen_random_uuid(), tests.tid('a'), (select id from l where k = 'r1'), tests.rid('r1'), tests.rid('a_company'), 'Reminder campaign', 'Hello', 'en', 'approved', repeat('1', 64), tests.uid('a_owner'), tests.uid('a_owner'), now(), 'approved with the campaign');
select is(pg_temp.ao((select id from l where k = 'r1')), true, 'R1 the campaign''s own call request: still not a lead');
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
