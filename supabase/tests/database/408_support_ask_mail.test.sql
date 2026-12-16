-- The e-mail to the Owner about a support visit request (migration 20261231998230): only the worker reads the due list and marks; an open request is listed once with its Owner's confirmed address; marked, ended or old ones are not. Rolled back.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('Outsider@test.local');
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now() from unnest(array['s_support']) n;
select app.operator_register_staff('s_support@staff.test', 'Sia Support', 'support');

create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$ begin perform tests.as_aal('aal2'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;

insert into admin.access_requests (id, tenant_id, staff_id, reason_text) values (tests.rid('r1'), tests.tid('a'), tests.uid('s_support'), 'Look at why the number is not ringing');
insert into admin.access_requests (id, tenant_id, staff_id, reason_text, state, decided_at, decided_by) values (tests.rid('r2'), tests.tid('b'), tests.uid('s_support'), 'Closed one', 'declined', now(), tests.uid('b_owner'));

select is((select count(*) from pg_proc p where p.pronamespace = 'public'::regnamespace and p.proname in ('scheduler_support_asks_due', 'scheduler_support_ask_mark')), 2::bigint, 'A1 the two functions exist');
select is(pg_temp.val('a_owner', $q$select public.scheduler_support_asks_due(10)::text$q$), 'ERR:42501', 'A2 an Owner cannot read the due list');
select is(pg_temp.val('anon', $q$select public.scheduler_support_asks_due(10)::text$q$), 'ERR:42501', 'A3 nor can a stranger');
select is(pg_temp.val('outsider', $q$select public.scheduler_support_asks_due(0)::text$q$), 'ERR:22023', 'A4 a bad limit is refused');
select is(pg_temp.val('outsider', $q$select jsonb_array_length(public.scheduler_support_asks_due(10))::text$q$), '1', 'B1 the worker sees the one open request');
select is(pg_temp.val('outsider', $q$select (public.scheduler_support_asks_due(10) -> 0 ->> 'reason')$q$), 'Look at why the number is not ringing', 'B2 with the staff reason');
select is(pg_temp.val('outsider', $q$select (public.scheduler_support_asks_due(10) -> 0 -> 'emails' ->> 0) is not null$q$), 'true', 'B3 and its Owner''s confirmed address');
select is(pg_temp.val('outsider', $q$select (public.scheduler_support_asks_due(10) -> 0 ->> 'tenant_name') is not null$q$), 'true', 'B4 and the workspace name');
select is(pg_temp.val('a_owner', format($q$select public.scheduler_support_ask_mark(%L)::text$q$, tests.rid('r1'))), 'ERR:42501', 'C1 an Owner cannot mark');
select is(pg_temp.val('outsider', format($q$select public.scheduler_support_ask_mark(%L)::text$q$, tests.rid('r1'))), '{"marked": true}', 'C2 the worker marks it');
select is(pg_temp.val('outsider', format($q$select public.scheduler_support_ask_mark(%L)::text$q$, tests.rid('r1'))), '{"marked": false}', 'C3 a second mark changes nothing');
select is(pg_temp.val('outsider', $q$select jsonb_array_length(public.scheduler_support_asks_due(10))::text$q$), '0', 'C4 a mailed request is not listed again');
update admin.access_requests set mailed_at = null where id = tests.rid('r1');
update admin.access_requests set created_at = now() - interval '2 days', expires_at = now() - interval '1 day' where id = tests.rid('r1');
select is(pg_temp.val('outsider', $q$select jsonb_array_length(public.scheduler_support_asks_due(10))::text$q$), '0', 'D1 an ended or old request is never mailed');

select * from finish();
rollback;
