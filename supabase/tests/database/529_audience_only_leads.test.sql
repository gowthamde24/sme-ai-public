-- Campaign audiences are not new leads (migration 20261231998895): a person put on a campaign list gets a lead row marked audience_only that is not listed or counted, and becomes a real
-- lead (lead.created and the new-lead alert exactly once) only when they really ask or staff works on it. Invented data only.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();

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
update public.contacts set suppressed_at = now(), suppression_reason = 'opted_out' where id = tests.rid('p1');
select pg_temp.asks((select id from l where k = 'p1'), 'Please stop sending these');
select is(pg_temp.ao((select id from l where k = 'p1')), true, 'B3 a stopped person writing anything: never a new lead');
select is(pg_temp.sent((select id from l where k = 'p1')), '-', 'B4 no alert, no webhook for a STOP');
insert into public.outcomes (tenant_id, contact_id, lead_id, kind, source_id, outcome, category, recorded_by_kind, occurred_at)
values (tests.tid('a'), tests.rid('p1'), (select id from l where k = 'p1'), 'call', gen_random_uuid(), 'negative', 'not_interested', 'person', now());
select is(pg_temp.ao((select id from l where k = 'p1')), true, 'B5 a call outcome without interest: still not a lead');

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
          ('public','lead_search'),('public','outreach_batch_plan'),('public','scheduler_outreach_scan'),('public','lead_profile_unseeded'),('public','job_plan_audience'),('app','webhook_trg_lead'),('app','notify_trg_lead'),('app','contact_lead'))
          and p.prosrc like '%audience_only%'), 12, 'G1 all twelve places filter or set audience_only');

select * from finish();
rollback;
