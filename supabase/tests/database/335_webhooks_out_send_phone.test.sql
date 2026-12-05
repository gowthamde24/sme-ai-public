-- Outbound webhooks, the phone number is the business's choice per endpoint (migration 20261231997500): default off, the create and update functions take it, the endpoint shows it, the CRM push keeps its numbers.
begin;
select no_plan();
select tests.seed_two_tenants();

create function pg_temp.q(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin
  perform tests.as_aal(p_aal);
  return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;

select is((select column_default from information_schema.columns where table_schema = 'public' and table_name = 'webhook_endpoints' and column_name = 'send_phone'), 'false', 'A1 the column exists and defaults to no');
select is(pg_temp.q('a_owner', format($q$select public.webhook_endpoint_create(%L, gen_random_uuid(), 'https://hooks.example.com/a', array['lead.created'], false, 'abcd') ->> 'send_phone'$q$, tests.tid('a'))), 'false', 'A2 an endpoint made the old way does not receive numbers');
select is(pg_temp.q('a_owner', format($q$select public.webhook_endpoint_create(%L, gen_random_uuid(), 'https://hooks.example.com/b', array['lead.created'], false, 'abce', true) ->> 'send_phone'$q$, tests.tid('a'))), 'true', 'A3 the Owner can tick it when making one');
select is(pg_temp.q('a_owner', format($q$select public.webhook_endpoint_update(%L, %L, null, null, null, null, true) ->> 'send_phone'$q$, tests.tid('a'), (select id from public.webhook_endpoints where tenant_id = tests.tid('a') and url like '%/a'))), 'true', 'A4 and change it later');
select is(pg_temp.q('a_owner', format($q$select public.webhook_endpoint_update(%L, %L, null, null, false) ->> 'send_phone'$q$, tests.tid('a'), (select id from public.webhook_endpoints where tenant_id = tests.tid('a') and url like '%/a'))), 'true', 'A5 an update that does not mention it leaves it as it was');
select is(pg_temp.q('a_sales', format($q$select public.webhook_endpoint_update(%L, %L, null, null, null, null, false)::text$q$, tests.tid('a'), (select id from public.webhook_endpoints where tenant_id = tests.tid('a') and url like '%/a'))), 'ERR:42501', 'A6 only an Owner or Admin');

-- the person builder: the number only when asked for, the other fields as before
insert into public.contacts (id, tenant_id, full_name, phone, email) values ('00000000-0000-4000-8000-0000000000c9', tests.tid('a'), 'Ravi Kumar', '+00 98000 00001', 'ravi@example.invalid');
select is((select app.webhook_person(tests.tid('a'), null, '00000000-0000-4000-8000-0000000000c9', false) ->> 'phone'), null, 'B1 withheld: no number');
select is((select app.webhook_person(tests.tid('a'), null, '00000000-0000-4000-8000-0000000000c9', false) ->> 'name'), 'Ravi Kumar', 'B2 ... the name is still there');
select is((select app.webhook_person(tests.tid('a'), null, '00000000-0000-4000-8000-0000000000c9', true) ->> 'phone'), '+00 98000 00001', 'B3 asked for: the number');
select is((select app.webhook_person(tests.tid('a'), null, '00000000-0000-4000-8000-0000000000c9') ->> 'phone'), '+00 98000 00001', 'B4 the CRM push, which asks the old way, keeps the number (it writes to the business''s own CRM)');
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'webhook_data'), 1::bigint, 'B5 one data builder, not two');
select * from finish();
rollback;
