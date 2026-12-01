-- "Fetch recent leads" (migration 20261231995100): only the worker account; only the Page the business holds; only leads made since the connection; kept once; every fetched lead is "late" however new, so
-- no standing rule plans a call or a message for it, and its arrival carries Meta's creation time.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.open_gate('a');
select tests.open_gate('b');
select app.operator_register_scheduler('Outsider@test.local');
create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '' as $b$ select now() $b$;

create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.w(p_sql text) returns text language sql as $$ select pg_temp.val('outsider', p_sql) $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select encode(sha256(convert_to(p, 'UTF8')), 'hex') $$;
create function pg_temp.connect(p_t text, p_member text, p_page text) returns text language plpgsql as $$
declare v_n uuid;
begin
  v_n := (pg_temp.val(p_member, format($q$select public.meta_leads_connect_start(%L)::text$q$, tests.tid(p_t)))::jsonb ->> 'nonce')::uuid;
  perform pg_temp.w(format($q$select public.scheduler_meta_leads_state_use(%L, %L, %L)::text$q$, v_n, tests.tid(p_t), tests.uid(p_member)));
  perform pg_temp.w(format($q$select public.scheduler_meta_leads_authorized(%L, %L, %L, %L)::text$q$, tests.tid(p_t), tests.uid(p_member), pg_temp.h('fb-' || p_t), v_n));
  return pg_temp.w(format($q$select public.scheduler_meta_leads_claim_page(%L, %L, %L, 'Invented Page') ->> 'result'$q$, tests.tid(p_t), tests.uid(p_member), p_page));
end $$;
create function pg_temp.at(p_back interval) returns text language sql stable as $$ select to_char((now() - p_back) at time zone 'utc', 'YYYY-MM-DD"T"HH24:MI:SS"+00:00"') $$;
create function pg_temp.fetched(p_t text, p_page text, p_items jsonb) returns text language sql as $$
  select pg_temp.w(format($q$select public.scheduler_meta_leads_receive_fetched(%L, %L, %L::jsonb)::text$q$, tests.tid(p_t), p_page, p_items::text)) $$;
create function pg_temp.item(p_lead text) returns integrations.meta_lead_inbox language sql as $$ select i from integrations.meta_lead_inbox i where i.leadgen_id = p_lead $$;
create function pg_temp.apply(p_lead text, p_row jsonb) returns jsonb language sql as $$
  select pg_temp.w(format($q$select public.scheduler_meta_leads_apply(%L, %L::jsonb)::text$q$, (pg_temp.item(p_lead)).id, p_row::text))::jsonb $$;
create function pg_temp.row(p_name text, p_phone text) returns jsonb language sql immutable as $$
  select jsonb_build_object('name', p_name, 'phone', p_phone, 'consent', jsonb_build_object('form_id', '77', 'ticked', true, 'disclaimer', 'You may call me about my enquiry.', 'box_text', 'You may call me about my enquiry.')) $$;

select is(pg_temp.connect('a', 'a_owner', '100'), 'claimed', 'A1 (setup) business A holds Page 100');
select is(pg_temp.connect('b', 'b_owner', '200'), 'claimed', 'A2 (setup) business B holds Page 200');
update integrations.meta_lead_connections set connected_at = now() - interval '3 hours';

select is(pg_temp.val('a_owner', format($q$select public.scheduler_meta_leads_receive_fetched(%L, '100', '[{"leadgen_id": "1", "created_at": "2026-12-01T00:00:00+00:00"}]'::jsonb)::text$q$, tests.tid('a'))), 'ERR:42501', 'B1 an Owner cannot call it: the server only');
select is(pg_temp.fetched('a', '200', jsonb_build_array(jsonb_build_object('leadgen_id', '1', 'created_at', pg_temp.at(interval '1 hour')))), 'ERR:SM921', 'B2 another business''s Page: refused');
select is(pg_temp.fetched('a', '100', '[]'::jsonb), 'ERR:22023', 'B3 an empty list is invalid');
select is(pg_temp.fetched('a', '100', jsonb_build_array(
    jsonb_build_object('leadgen_id', '9001', 'form_id', '77', 'created_at', pg_temp.at(interval '1 minute')),
    jsonb_build_object('leadgen_id', '9002', 'created_at', pg_temp.at(interval '2 days')),
    jsonb_build_object('leadgen_id', '9003', 'created_at', 'yesterday'),
    jsonb_build_object('leadgen_id', 'x', 'created_at', pg_temp.at(interval '1 minute'))))::jsonb, '{"taken": 1, "stored": 1, "already": 0}'::jsonb, 'B4 only the one made since the connection, with a readable time');
select is((select fetched::text || ':' || (received_at < queued_at)::text from integrations.meta_lead_inbox where leadgen_id = '9001'), 'true:true', 'B5 marked fetched, and dated when it was made');
select is(pg_temp.fetched('a', '100', jsonb_build_array(jsonb_build_object('leadgen_id', '9001', 'created_at', pg_temp.at(interval '1 minute'))))::jsonb ->> 'already', '1', 'B6 kept once');

-- the rule that would call a new lead at once
insert into public.outreach_rules (id, tenant_id, source, action, within_minutes, goal, channel, language, approved_at, approved_by, last_scan_at)
values (tests.rid('rule1'), tests.tid('a'), 'meta_lead_ads', 'call_within_minutes', 0, 'callback', 'call', 'en', now() - interval '1 day', tests.uid('a_owner'), now() - interval '1 day');
select is(pg_temp.apply('9001', pg_temp.row('Fb Fetched', '+91 90000 09001')) ->> 'late', 'true', 'C1 a lead made a minute ago, fetched, is "late"');
select is((select string_agg(status || ':' || coalesce(reason, '-'), ',') from public.outreach_items where tenant_id = tests.tid('a')), 'skipped:excluded', 'C2 the rule is told it is already dealt with');
select is(pg_temp.w($q$select public.scheduler_outreach_scan(100) ->> 'added'$q$), '0', 'C3 and the next scan plans nothing');
select is((select count(*)::text from public.lead_arrivals a where a.tenant_id = tests.tid('a') and a.received_at > now() - interval '30 seconds'), '0', 'C4 its arrival is not dated today''s moment');

select * from finish();
rollback;
