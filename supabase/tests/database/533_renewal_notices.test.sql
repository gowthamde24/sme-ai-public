-- Number renewal part 3 (migration 20261231998901): the notices before a renewal and before a release, once each per number and month.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('outsider@test.local');

create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal1'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.due() returns jsonb language sql as $$ select pg_temp.sc('outsider', 'select public.scheduler_number_notices_due(50)::text')::jsonb $$;
create function pg_temp.kinds() returns text language sql as $$ select coalesce(string_agg(x ->> 'kind', ',' order by x ->> 'kind'), '-') from jsonb_array_elements(pg_temp.due()) x $$;
create function pg_temp.mark_all() returns void language plpgsql as $$
declare x jsonb;
begin
  for x in select * from jsonb_array_elements(pg_temp.due()) loop
    perform pg_temp.sc('outsider', format('select public.scheduler_number_notice_mark(%L, %L, %L)::text', x ->> 'phone_number_id', x ->> 'kind', x ->> 'for_until'));
  end loop;
end $$;
create function pg_temp.nid() returns uuid language sql as $$ select id from public.phone_numbers where number = '+918044440501' $$;

insert into public.phone_numbers (tenant_id, number) values (tests.tid('a'), '+918044440501');
select is(pg_temp.sc('a_owner', 'select public.scheduler_number_notices_due(50)::text'), 'ERR:42501', 'A1 only the worker''s account asks');
select is(pg_temp.kinds(), '-', 'A2 rent off: no notice at all');
select app.operator_set_number_rent(true);
select pg_temp.sc('outsider', 'select public.number_rent_renew(50)::text');
select is(pg_temp.kinds(), '-', 'A3 a month away: nothing yet');
update pricing.number_rent set paid_until = now() + interval '1 day' where phone_number_id = pg_temp.nid();
select is(pg_temp.kinds(), '-', 'A4 the notices'' own switch is off at the start: nothing even when due');
select app.operator_set_number_notices('due_only');
select is(pg_temp.kinds(), 'due_2d', 'A5 due_only: the 2-day notice, and only the nearest one (no 7-day notice as well)');
update pricing.number_rent set status = 'held', held_at = now() where phone_number_id = pg_temp.nid();
select is(pg_temp.kinds(), '-', 'A6 due_only never promises a release (no held notice before the new Terms)');
update pricing.number_rent set status = 'grace', grace_until = now() + interval '2 days', paid_until = now() - interval '1 day' where phone_number_id = pg_temp.nid();
select is(pg_temp.kinds(), 'grace', 'A7 grace: one mail (add credits before the grace ends), no release words');
select is(pg_temp.due() -> 0 ->> 'grace_until_on', to_char((now() + interval '2 days') at time zone 'Asia/Kolkata', 'YYYY-MM-DD'), 'A8 with the last day of grace');
select pg_temp.mark_all();
select is(pg_temp.kinds(), '-', 'A9 once during the grace');
update pricing.number_rent set status = 'active', held_at = null, grace_until = null where phone_number_id = pg_temp.nid();
select throws_ok($q$select app.operator_set_number_notices('all')$q$, '22023', null, 'A10 release notices are refused while the release part is off');
update ops.line_settings set number_release_enabled = true;
select app.operator_set_number_notices('all');

update pricing.number_rent set paid_until = now() + interval '6 days' where phone_number_id = pg_temp.nid();
select is(pg_temp.kinds(), 'due_7d', 'B1 six days before: the 7-day notice');
update pricing.number_rent set price_paise = 39900 where phone_number_id = pg_temp.nid();
select is((pg_temp.due() -> 0 ->> 'last4') || '/' || (pg_temp.due() -> 0 ->> 'price_paise'), '0501/49900', 'B2 with the last digits and the price that WILL be charged (today''s, not the last one)');
select ok(jsonb_array_length(pg_temp.due() -> 0 -> 'emails') >= 1, 'B3 and the Owners'' addresses');
select pg_temp.mark_all();
select is(pg_temp.kinds(), '-', 'B4 marked: never twice');
update pricing.number_rent set paid_until = now() + interval '1 day' where phone_number_id = pg_temp.nid();
select is(pg_temp.kinds(), 'due_2d', 'B5 one day before (a new paid-until here): the 2-day notice only');
select pg_temp.mark_all();

update pricing.number_rent set status = 'held', held_at = now(), paid_until = now() - interval '1 day' where phone_number_id = pg_temp.nid();
select is(pg_temp.kinds(), 'held', 'C1 held: "will be released on" with its date');
select is(pg_temp.due() -> 0 ->> 'release_on', (date_trunc('month', (now() + interval '7 days') at time zone 'Asia/Kolkata') + interval '1 month - 1 day')::date::text, 'C2 the last day of the month at least 7 days after the hold');
select pg_temp.mark_all();
select is(pg_temp.kinds(), '-', 'C3 once');
create function pg_temp.pin(p_instant timestamptz) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant::text);
end $fn$;
create temp table rel as select (app.number_release_on(r)::timestamp at time zone 'Asia/Kolkata') as at from pricing.number_rent r where phone_number_id = pg_temp.nid();
select pg_temp.pin((select at from rel) - interval '2 days');
select is(pg_temp.kinds(), 'release_3d', 'C4 two days before the release date: the 3-day warning');
select pg_temp.mark_all();
select pg_temp.pin((select at from rel) - interval '12 hours');
select is(pg_temp.kinds(), 'release_1d', 'C5 the day before: the last warning');
select pg_temp.mark_all();
select is(pg_temp.kinds(), '-', 'C6 each once');
select pg_temp.pin((select at from rel) + interval '10 days');
select is(pg_temp.kinds(), '-', 'C7 a release date already gone: no mail with a past date');
select pg_temp.pin(now());

update pricing.number_rent set status = 'active', held_at = null, renew = false, paid_until = now() + interval '20 days', updated_at = now() - interval '10 days' where phone_number_id = pg_temp.nid();
select is(pg_temp.kinds(), '-', 'D0 a number stopped long before the switch went on: no confirmation (no burst)');
update pricing.number_rent set updated_at = now() where phone_number_id = pg_temp.nid();
select is(pg_temp.kinds(), 'stopped', 'D1 stopped by the Owner just now: one confirmation');
select pg_temp.mark_all();
select is(pg_temp.kinds(), '-', 'D2 and nothing else after');
update public.tenants set billing_exempt = true where id = tests.tid('a');
update pricing.number_rent set renew = true, paid_until = now() + interval '3 days' where phone_number_id = pg_temp.nid();
select is(pg_temp.kinds(), '-', 'D3 a billing-exempt workspace gets no notice');
update public.tenants set billing_exempt = false where id = tests.tid('a');

select is(pg_temp.sc('outsider', format('select public.scheduler_mail_failed(%L, %L, %L, 0)::text', 'mail_number', tests.tid('a'), gen_random_uuid())) like 'ERR:%', false, 'E1 a failed mail of this kind can wait and retry');

select * from finish();
rollback;
