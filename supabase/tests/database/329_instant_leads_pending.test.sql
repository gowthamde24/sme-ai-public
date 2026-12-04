-- Instant leads summary: leads still being read (migration 20261231996900): the count of waiting Meta leads, who reads it, only this business, nothing else in the answer changed.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.open_gate('a');
select tests.open_gate('b');
create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '' as $b$ select now() $b$;

create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.pending(p_user text, p_t text default 'a') returns text language sql as $$
  select pg_temp.val(p_user, format($q$select (public.instant_leads_summary(%L) -> 'pending' ->> 'meta_ads')$q$, tests.tid(p_t))) $$;

select is(pg_temp.pending('a_owner'), '0', 'A1 nothing waiting: an honest zero, not a missing key');
select is(pg_temp.val('a_owner', format($q$select (public.instant_leads_summary(%L) -> 'queue')::text$q$, tests.tid('a'))), '{"needs_retry": 0, "waiting_first_call": 0}', 'A2 the queue is as before');

insert into integrations.meta_lead_inbox (tenant_id, page_id, leadgen_id, status) values
  (tests.tid('a'), '100', '9001', 'waiting'), (tests.tid('a'), '100', '9002', 'waiting'), (tests.tid('a'), '100', '9003', 'done'),
  (tests.tid('a'), '100', '9004', 'failed'), (tests.tid('a'), '100', '9005', 'dropped'), (tests.tid('b'), '200', '9006', 'waiting');
select is(pg_temp.pending('a_owner'), '2', 'B1 only the waiting ones are on the way (not done, failed or dropped)');
select is(pg_temp.pending('a_admin'), '2', 'B2 an Admin reads it');
select is(pg_temp.pending('a_sales'), '2', 'B3 so does Sales (the chip is theirs too)');
select is(pg_temp.pending('a_viewer'), 'ERR:42501', 'B4 a Viewer does not');
select is(pg_temp.pending('b_owner', 'b'), '1', 'B5 each business counts its own');
select is(pg_temp.pending('b_owner', 'a'), 'ERR:42501', 'B6 and cannot read another business');
select is(pg_temp.val('a_owner', format($q$select (public.instant_leads_summary(%L)::text ~ '9001|leadgen')::text$q$, tests.tid('a'))), 'false', 'C1 a number only: no lead id leaves');

select * from finish();
rollback;
