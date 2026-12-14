-- Staff notices (migration 20261231998023): only the scheduler account asks what is due and marks it; counts only; each ticket is announced once and warned about once.
begin;
select no_plan();
select tests.seed_two_tenants();
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_support', 's_sched']) n;
select app.operator_register_staff('s_support@staff.test', 'Anu Support', 'support');
select app.operator_register_scheduler('s_sched@staff.test');

create function pg_temp.as_user(p_user text, p_sql text) returns text language plpgsql as $$
declare v text;
begin
  perform set_config('request.jwt.claims', json_build_object('sub', tests.uid(p_user), 'role', 'authenticated', 'aal', 'aal2', 'session_id', 'sess-' || p_user || '-0001')::text, true);
  perform set_config('request.jwt.claim.sub', tests.uid(p_user)::text, true);
  perform set_config('role', 'authenticated', true);
  execute p_sql into v;
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return v;
exception when others then
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return 'ERR:' || sqlstate;
end $$;

insert into admin.support_tickets (id, tenant_id, subject, channel, priority, status, created_at, last_message_at, created_by)
values (tests.rid('t1'), tests.tid('a'), 'First question', 'phone', 'urgent', 'open', now() - interval '10 minutes', now(), null),
       (tests.rid('t2'), tests.tid('a'), 'Second question', 'chat', 'normal', 'open', now() - interval '25 hours', now(), null),
       (tests.rid('t3'), tests.tid('a'), 'Third question', 'chat', 'normal', 'open', now() - interval '25 hours', now(), null),
       (tests.rid('t4'), tests.tid('a'), 'Fourth question', 'chat', 'normal', 'waiting', now() - interval '25 hours', now(), null),
       (tests.rid('t5'), tests.tid('a'), 'Made by staff', 'phone', 'normal', 'open', now() - interval '25 hours', now(), tests.uid('s_support'));
update admin.support_tickets set status = 'closed', closed_at = now() where id = tests.rid('t3');
update admin.support_tickets set notified_at = null, breach_notified_at = null;

select is(pg_temp.as_user('s_support', $q$select public.scheduler_staff_notice_due()::text$q$), 'ERR:42501', 'A1: staff do not ask');
select is(pg_temp.as_user('a_owner', $q$select public.scheduler_staff_notice_due()::text$q$), 'ERR:42501', 'A2: nor a shop owner');
select is(pg_temp.as_user('s_sched', $q$select (public.scheduler_staff_notice_due() ->> 'new_total')$q$), '3', 'B1: three tickets (not the closed one, not the one staff made) have not been announced');
select is(pg_temp.as_user('s_sched', $q$select (public.scheduler_staff_notice_due() ->> 'new_urgent')$q$), '1', 'B2: one of them is urgent');
select is(pg_temp.as_user('s_sched', $q$select (public.scheduler_staff_notice_due() ->> 'risk_total')$q$), '2', 'B3: two open tickets are close to or past their time: the old customer one and the old one staff made (not the answered one that waits for the shop, not the urgent one due in 50 minutes)');
select is(pg_temp.as_user('s_sched', $q$select (public.scheduler_staff_notice_due() ->> 'risk_late')$q$), '2', 'B4: both are already late');
select is(pg_temp.as_user('s_sched', $q$select (public.scheduler_staff_notice_due())::text like '%First question%'$q$), 'false', 'B5: never a subject');
select is(pg_temp.as_user('s_sched', format($q$select public.scheduler_staff_notice_mark('new', array[%L, %L]::uuid[])::text$q$, tests.rid('t1'), tests.rid('t2'))), '2', 'C1: announced');
select is(pg_temp.as_user('s_sched', $q$select (public.scheduler_staff_notice_due() ->> 'new_total')$q$), '1', 'C2: one is left');
select is(pg_temp.as_user('s_sched', format($q$select public.scheduler_staff_notice_mark('new', array[%L]::uuid[])::text$q$, tests.rid('t1'))), '0', 'C3: marking twice changes nothing');
select is(pg_temp.as_user('s_sched', format($q$select public.scheduler_staff_notice_mark('risk', array[%L]::uuid[])::text$q$, tests.rid('t2'))), '1', 'C4: warned');
select is(pg_temp.as_user('s_sched', $q$select (public.scheduler_staff_notice_due() ->> 'risk_total')$q$), '1', 'C5: the warned one is not offered again (the staff-made one still is)');
select is(pg_temp.as_user('s_sched', $q$select public.scheduler_staff_notice_mark('other', array[]::uuid[])::text$q$), 'ERR:22023', 'C6: a kind from the list');
select is(pg_temp.as_user('s_support', format($q$select public.scheduler_staff_notice_mark('new', array[%L]::uuid[])::text$q$, tests.rid('t3'))), 'ERR:42501', 'C7: only the scheduler marks');

-- D. the clock starts again when the shop writes (the ticket is open again), and it may be warned about again
update admin.support_tickets set status = 'waiting' where id = tests.rid('t2');
update admin.support_tickets set status = 'open' where id = tests.rid('t2');
select ok((select respond_by > now() + interval '23 hours' and breach_notified_at is null from admin.support_tickets where id = tests.rid('t2')), 'D1: a fresh answer-by time and the warning is armed again');
select is(pg_temp.as_user('s_sched', $q$select (public.scheduler_staff_notice_due() ->> 'risk_total')$q$), '1', 'D2: and it is not at risk now (only the staff-made one is)');

select * from finish();
rollback;
