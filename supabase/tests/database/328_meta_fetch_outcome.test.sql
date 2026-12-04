-- What happened to the leads a "Fetch recent leads" press queued (migration 20261231996800): who may read it, the numbers by closed word, the 24-hour window, only fetched leads, only this business.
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
create function pg_temp.outcome(p_user text, p_t text default 'a') returns text language sql as $$ select pg_temp.val(p_user, format($q$select public.meta_leads_fetch_outcome(%L)::text$q$, tests.tid(p_t))) $$;

select is(pg_temp.outcome('a_owner')::jsonb, '{"queued": 0, "pending": 0, "stored": 0, "skipped": {"other": 0, "invalid": 0, "no_contact": 0}}'::jsonb, 'B1 nothing fetched: all zeros');
select is(pg_temp.outcome('a_sales'), 'ERR:42501', 'B2 Sales cannot read it');
select is(pg_temp.outcome('a_viewer'), 'ERR:42501', 'B3 nor a Viewer');
select is(pg_temp.outcome('b_owner', 'a'), 'ERR:42501', 'B4 nor another business');
select is(pg_temp.outcome('anon'), 'ERR:42501', 'B5 nor a signed-out caller');
select ok(pg_temp.outcome('a_admin') like '{%', 'B6 an Admin may');

select pg_temp.fetched('a', '100', jsonb_build_array(
  jsonb_build_object('leadgen_id', '9001', 'form_id', '77', 'created_at', pg_temp.at(interval '1 minute')),
  jsonb_build_object('leadgen_id', '9002', 'form_id', '77', 'created_at', pg_temp.at(interval '2 minutes')),
  jsonb_build_object('leadgen_id', '9003', 'form_id', '77', 'created_at', pg_temp.at(interval '3 minutes')),
  jsonb_build_object('leadgen_id', '9004', 'form_id', '77', 'created_at', pg_temp.at(interval '4 minutes')),
  jsonb_build_object('leadgen_id', '9005', 'form_id', '77', 'created_at', pg_temp.at(interval '5 minutes'))));
select is((pg_temp.outcome('a_owner')::jsonb) ->> 'queued', '5', 'C1 five queued');
select is((pg_temp.outcome('a_owner')::jsonb) ->> 'pending', '5', 'C2 all waiting');
update integrations.meta_lead_inbox set status = 'done' where leadgen_id = '9001';
update integrations.meta_lead_inbox set status = 'dropped', last_reason = 'no_contact' where leadgen_id = '9002';
update integrations.meta_lead_inbox set status = 'dropped', last_reason = 'invalid' where leadgen_id = '9003';
update integrations.meta_lead_inbox set status = 'failed', last_reason = 'refused' where leadgen_id = '9004';
select is(pg_temp.outcome('a_owner')::jsonb, '{"queued": 5, "pending": 1, "stored": 1, "skipped": {"other": 1, "invalid": 1, "no_contact": 1}}'::jsonb, 'C3 one waiting, one stored, one of each skip word');
-- not fetched by a press (the webhook's own) and older than a day and another business: not counted
insert into integrations.meta_lead_inbox (tenant_id, page_id, leadgen_id, form_id, status, fetched) values (tests.tid('a'), '100', '9100', '77', 'done', false);
update integrations.meta_lead_inbox set queued_at = now() - interval '2 days' where leadgen_id = '9005';
select is((pg_temp.outcome('a_owner')::jsonb) ->> 'queued', '4', 'D1 a webhook lead and a fetched lead older than 24 hours are not counted');
select is((pg_temp.outcome('b_owner', 'b')::jsonb) ->> 'queued', '0', 'D2 the other business sees only its own');
select * from finish();
rollback;
