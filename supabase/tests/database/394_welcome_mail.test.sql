-- The founder welcome mail (migration 20261231998130): only the scheduler login asks who is due and marks it; the rule for who is due; never twice; a failed try at most 3 times.
begin;
select no_plan();
select tests.seed_two_tenants();
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@wm.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['w_sched', 'w_staff']) n;
select app.operator_register_scheduler('w_sched@wm.test');
select app.operator_register_staff('w_staff@wm.test', 'Anu Support', 'support');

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

-- the two shop owners finished their account setup just now; their e-mail is confirmed
update auth.users set email = id::text || '@shop.test', email_confirmed_at = now() where id in (tests.uid('a_owner'), tests.uid('b_owner'));
update public.users set display_name = 'Asha Rao' where id = tests.uid('a_owner');
delete from public.account_setups where user_id in (tests.uid('a_owner'), tests.uid('b_owner'));
insert into public.account_setups (user_id, created_tenant_id, business_type, language, created_at) values
  (tests.uid('a_owner'), tests.tid('a'), 'textiles', 'te', now() - interval '1 hour'),
  (tests.uid('b_owner'), tests.tid('b'), 'other', 'en', now() - interval '2 hours');
update public.tenants set billing_exempt = false, demo = false, archived_at = null where id in (tests.tid('a'), tests.tid('b'));
delete from signup.welcome_mails;

create function pg_temp.due() returns jsonb language sql as $$ select tests.scalar_as(tests.uid('w_sched'), 'select public.scheduler_welcome_mail_due()::text')::jsonb $$;

select is(pg_temp.as_user('a_owner', $q$select public.scheduler_welcome_mail_due()::text$q$), 'ERR:42501', 'A1: a shop owner does not ask');
select is(pg_temp.as_user('w_staff', $q$select public.scheduler_welcome_mail_due()::text$q$), 'ERR:42501', 'A2: staff do not ask');
select is(pg_temp.as_user('a_owner', format($q$select public.scheduler_welcome_mail_mark(%L, true)::text$q$, tests.uid('a_owner'))), 'ERR:42501', 'A3: nor mark');
select is(has_table_privilege('authenticated', 'signup.welcome_mails', 'select'), false, 'A4: the table is closed to every client');

select is(jsonb_array_length(pg_temp.due()->'items'), 2, 'B1: both new shop owners are due');
select is((select x->>'first_name' from jsonb_array_elements(pg_temp.due()->'items') x where x->>'tenant_id' = tests.tid('a')::text), 'Asha', 'B2: the first name is the first word of the display name');
select is((select x->>'language' from jsonb_array_elements(pg_temp.due()->'items') x where x->>'tenant_id' = tests.tid('a')::text), 'te', 'B3: the language and the business type come with the row');
select is((select x ? 'email' from jsonb_array_elements(pg_temp.due()->'items') x limit 1), true, 'B4: the address is there for the sender (and nowhere else)');

-- who is NOT due
update auth.users set email_confirmed_at = null where id = tests.uid('b_owner');
select is(jsonb_array_length(pg_temp.due()->'items'), 1, 'C1: an unconfirmed e-mail is not due');
update auth.users set email_confirmed_at = now() where id = tests.uid('b_owner');
update public.tenants set billing_exempt = true where id = tests.tid('b');
select is(jsonb_array_length(pg_temp.due()->'items'), 1, 'C2: a billing-exempt workspace is not due');
update public.tenants set billing_exempt = false, demo = true where id = tests.tid('b');
select is(jsonb_array_length(pg_temp.due()->'items'), 1, 'C3: a demo workspace is not due');
update public.tenants set demo = false, archived_at = now() where id = tests.tid('b');
select is(jsonb_array_length(pg_temp.due()->'items'), 1, 'C4: an archived workspace is not due');
update public.tenants set archived_at = null where id = tests.tid('b');
update public.account_setups set created_at = now() - interval '4 days' where user_id = tests.uid('b_owner');
select is(jsonb_array_length(pg_temp.due()->'items'), 1, 'C5: a setup older than 3 days is not due (switching it on later never mails old accounts)');
update public.account_setups set created_at = now() - interval '2 hours' where user_id = tests.uid('b_owner');
update auth.users set email = id::text || '@shop.test', email_confirmed_at = now() where id = tests.uid('b_admin');
update public.account_setups set user_id = tests.uid('b_admin') where user_id = tests.uid('b_owner');
select is(jsonb_array_length(pg_temp.due()->'items'), 1, 'C6: a person who is not the workspace Owner (an Admin) is not due');
update public.account_setups set user_id = tests.uid('b_owner') where user_id = tests.uid('b_admin');
insert into admin.staff (user_id, name, role, active) values (tests.uid('b_owner'), 'Staff and shop', 'support', true) on conflict (user_id) do nothing;
select is(jsonb_array_length(pg_temp.due()->'items'), 1, 'C7: Stack19 staff are not due');
delete from admin.staff where user_id = tests.uid('b_owner');
select is(jsonb_array_length(pg_temp.due()->'items'), 2, 'C8: and they are back when none of that holds');

-- never twice, and a failed try is tried at most 3 times
select tests.scalar_as(tests.uid('w_sched'), format($q$select public.scheduler_welcome_mail_mark(%L, true)::text$q$, tests.uid('a_owner')));
select is(jsonb_array_length(pg_temp.due()->'items'), 1, 'D1: once sent, a person is never due again');
select tests.scalar_as(tests.uid('w_sched'), format($q$select public.scheduler_welcome_mail_mark(%L, true)::text$q$, tests.uid('a_owner')));
select is((select outcome || attempts::text from signup.welcome_mails where user_id = tests.uid('a_owner')), 'sent1', 'D2: marking again changes nothing');
select tests.scalar_as(tests.uid('w_sched'), format($q$select public.scheduler_welcome_mail_mark(%L, false)::text$q$, tests.uid('b_owner')));
select is(jsonb_array_length(pg_temp.due()->'items'), 0, 'D3: a failed try waits 10 minutes before the next');
update signup.welcome_mails set updated_at = now() - interval '11 minutes' where user_id = tests.uid('b_owner');
select is(jsonb_array_length(pg_temp.due()->'items'), 1, 'D4: then it is due again');
select tests.scalar_as(tests.uid('w_sched'), format($q$select public.scheduler_welcome_mail_mark(%L, false)::text$q$, tests.uid('b_owner')));
update signup.welcome_mails set updated_at = now() - interval '11 minutes' where user_id = tests.uid('b_owner');
select tests.scalar_as(tests.uid('w_sched'), format($q$select public.scheduler_welcome_mail_mark(%L, false)::text$q$, tests.uid('b_owner')));
update signup.welcome_mails set updated_at = now() - interval '11 minutes' where user_id = tests.uid('b_owner');
select is((select outcome || attempts::text from signup.welcome_mails where user_id = tests.uid('b_owner')), 'failed3', 'D5: three failed tries are counted');
select is(jsonb_array_length(pg_temp.due()->'items'), 0, 'D6: after the third failed try it is left alone');
select tests.scalar_as(tests.uid('w_sched'), format($q$select public.scheduler_welcome_mail_mark(%L, true)::text$q$, tests.uid('b_owner')));
select is((select outcome from signup.welcome_mails where user_id = tests.uid('b_owner')), 'sent', 'D7: a late success is still recorded as sent');

select * from finish();
rollback;
