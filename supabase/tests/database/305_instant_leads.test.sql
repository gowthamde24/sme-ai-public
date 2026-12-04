-- Instant leads (migration 20261231994100, 1 Dec 2026): enquiries that arrived by themselves, and the calls a standing rule still has to make. Never a list a person imported, a typed lead or a test lead; no phone number leaves.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.open_gate('a');

create function pg_temp.q(p_user text, p_sql text, p_tenant text default 'a') returns text language plpgsql as $$
begin
  perform tests.as_aal('aal1');
  return tests.scalar_as(tests.uid(p_user), format(p_sql, tests.tid(p_tenant)));
exception when others then return 'ERR:' || sqlstate;
end $$;

insert into public.companies (id, tenant_id, name) values (tests.rid('co'), tests.tid('a'), 'Asked about sarees');
insert into public.contacts (id, tenant_id, company_id, full_name, phone) values
  (tests.rid('k1'), tests.tid('a'), tests.rid('co'), 'Web Person', '+919811100001'),
  (tests.rid('k2'), tests.tid('a'), tests.rid('co'), 'Chat Person', '+919811100002'),
  (tests.rid('k3'), tests.tid('a'), tests.rid('co'), 'File Person', '+919811100003'),
  (tests.rid('k4'), tests.tid('a'), tests.rid('co'), 'Test Person', '+919811100004'),
  (tests.rid('k5'), tests.tid('a'), tests.rid('co'), 'Portal Person', '+919811100005');
insert into public.leads (id, tenant_id, company_id, contact_id, source, is_test, created_at) values
  (tests.rid('l1'), tests.tid('a'), tests.rid('co'), tests.rid('k1'), 'website_form', false, now() - interval '3 hours'),
  (tests.rid('l2'), tests.tid('a'), tests.rid('co'), tests.rid('k2'), 'whatsapp', false, now() - interval '2 hours'),
  (tests.rid('l3'), tests.tid('a'), tests.rid('co'), tests.rid('k3'), 'excel_upload', false, now() - interval '2 hours'),
  (tests.rid('l4'), tests.tid('a'), tests.rid('co'), tests.rid('k4'), 'website_form', true, now() - interval '1 hour'),
  (tests.rid('l5'), tests.tid('a'), tests.rid('co'), tests.rid('k5'), 'indiamart', false, now() - interval '20 days');
insert into public.lead_arrivals (id, tenant_id, lead_id, contact_id, source_tag, kind, message, received_at) values
  (tests.rid('a1'), tests.tid('a'), tests.rid('l1'), tests.rid('k1'), 'website_form', 'first', 'Do you have silk sarees', now() - interval '3 hours'),
  (tests.rid('a2'), tests.tid('a'), tests.rid('l1'), tests.rid('k1'), 'webhook', 'repeat', null, now() - interval '30 minutes'),
  (tests.rid('a3'), tests.tid('a'), tests.rid('l3'), tests.rid('k3'), 'excel_upload', 'first', null, now() - interval '2 hours'),
  (tests.rid('a4'), tests.tid('a'), tests.rid('l4'), tests.rid('k4'), 'website_form', 'first', null, now() - interval '1 hour'),
  (tests.rid('a5'), tests.tid('a'), tests.rid('l5'), tests.rid('k5'), 'indiamart', 'first', null, now() - interval '20 days');

create function pg_temp.acts(p_user text, p_args text default '') returns text language sql as $$
  select pg_temp.q(p_user, format($q$select coalesce(string_agg(x ->> 'id', ',' order by ord), '') from jsonb_array_elements(public.instant_leads_activity(%%L%s)) with ordinality t(x, ord)$q$, p_args)) $$;

select is(pg_temp.acts('a_owner'), concat_ws(',', tests.rid('a2'), tests.rid('l2'), tests.rid('a1'), tests.rid('a5')), 'A1 newest first: both arrivals of one person, the chat; not the file, not the test lead');
select is(pg_temp.acts('a_sales'), pg_temp.acts('a_owner'), 'A2 Sales reads it');
select is(pg_temp.acts('a_viewer'), 'ERR:42501', 'A3 not a Viewer');
select is(pg_temp.acts('b_owner'), 'ERR:42501', 'A4 not another workspace');
select is(pg_temp.acts('a_owner', $a$, 'website'$a$), concat_ws(',', tests.rid('a2'), tests.rid('a1')), 'A5 one source');
select is(pg_temp.acts('a_owner', $a$, 'instagram_dm'$a$), '', 'A6 nothing sends Instagram messages: nothing');
select is(pg_temp.acts('a_owner', $a$, 'files'$a$), 'ERR:22023', 'A7 a closed list of sources');
select is(pg_temp.acts('a_owner', $a$, null, null, null, null, 2$a$), concat_ws(',', tests.rid('a2'), tests.rid('l2'), tests.rid('a1')), 'A8 one more than asked: there is a next page');
select is(pg_temp.q('a_owner', $q$select (public.instant_leads_activity(%L)::text ~ '\+9198111')::text$q$), 'false', 'A9 no phone number leaves');

select is(pg_temp.q('a_owner', $q$select public.instant_leads_summary(%L) -> 'sources' -> 'website' ->> 'count_total'$q$), '2', 'B1 counted by source');
select is(pg_temp.q('a_owner', $q$select public.instant_leads_summary(%L) -> 'sources' -> 'portals' ->> 'count_7d'$q$), '0', 'B2 an old one is not in the week');
select is(pg_temp.q('a_owner', $q$select public.instant_leads_summary(%L) ->> 'rule_on'$q$), 'false', 'B3 no rule yet');
select is(pg_temp.q('a_owner', $q$select public.instant_leads_summary(%L) -> 'queue' ->> 'waiting_first_call'$q$), '0', 'B4 nothing queued: an honest empty queue');
select is(pg_temp.q('a_owner', $q$select public.instant_leads_activity(%L) -> 0 -> 'call' ->> 'state'$q$), 'not_planned', 'B5 and no call is claimed');

insert into public.outreach_rules (id, tenant_id, source, action, goal, channel, language, approved_by) values (tests.rid('r1'), tests.tid('a'), 'website_form', 'call_within_minutes', 'general', 'call', 'en', tests.uid('a_owner'));
insert into public.outreach_items (id, tenant_id, rule_id, contact_id, lead_id, status, next_action, next_at) values
  (tests.rid('i1'), tests.tid('a'), tests.rid('r1'), tests.rid('k1'), tests.rid('l1'), 'waiting', 'call', now() - interval '1 minute'),
  (tests.rid('i4'), tests.tid('a'), tests.rid('r1'), tests.rid('k4'), tests.rid('l4'), 'waiting', 'call', now()),
  (tests.rid('i5'), tests.tid('a'), tests.rid('r1'), tests.rid('k5'), tests.rid('l5'), 'waiting', 'call', now() + interval '1 hour');
insert into public.outreach_attempts (tenant_id, item_id, n, channel, at, result) values (tests.tid('a'), tests.rid('i5'), 1, 'call', now() - interval '1 hour', 'no_answer');

create function pg_temp.queue(p_user text, p_args text default '') returns text language sql as $$
  select pg_temp.q(p_user, format($q$select coalesce(string_agg((x ->> 'lead_id') || ':' || (x ->> 'attempts'), ',' order by ord), '') from jsonb_array_elements(public.instant_leads_queue(%%L%s)) with ordinality t(x, ord)$q$, p_args)) $$;
select is(pg_temp.queue('a_owner'), concat_ws(',', tests.rid('l1')::text || ':0', tests.rid('l5')::text || ':1'), 'C1 the calls still to make, the earliest first; not the test lead''s');
select is(pg_temp.queue('a_owner', $a$, 'portals'$a$), tests.rid('l5')::text || ':1', 'C2 one source');
select is(pg_temp.queue('a_viewer'), 'ERR:42501', 'C3 not a Viewer');
select is(pg_temp.q('a_owner', $q$select (public.instant_leads_summary(%L) -> 'queue')::text$q$), '{"needs_retry": 1, "waiting_first_call": 1}', 'C4 counted: one never tried, one to try again');
select is(pg_temp.q('a_owner', $q$select public.instant_leads_activity(%L, 'website') -> 0 -> 'call' ->> 'state'$q$), 'waiting', 'D1 planned, never tried');
select is(pg_temp.q('a_owner', $q$select public.instant_leads_activity(%L, 'portals') -> 0 -> 'call' ->> 'state'$q$), 'retry', 'D2 tried once, another try planned');
select is(pg_temp.q('a_owner', $q$select public.instant_leads_activity(%L, 'portals') -> 0 -> 'call' ->> 'result'$q$), 'no_answer', 'D3 with what happened');
update public.outreach_items set status = 'stopped', reason = 'no_consent', next_action = null, next_at = null where id = tests.rid('i1');
select is(pg_temp.q('a_owner', $q$select public.instant_leads_activity(%L, 'website') -> 0 -> 'call' ->> 'reason'$q$), 'no_consent', 'D4 why it will not be called');
select is(pg_temp.acts('a_owner', $a$, null, 'retry'$a$), tests.rid('a5')::text, 'D5 filtered by what happens to the call');

select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname like 'instant_leads_%' and p.prosecdef and p.proconfig @> array['search_path=""']), 3::bigint, 'E1 three readers, each with a fixed search path');
select is(has_function_privilege('anon', 'public.instant_leads_activity(uuid, text, text, timestamptz, uuid, integer)', 'execute'), false, 'E2 never a stranger');

select * from finish();
rollback;
