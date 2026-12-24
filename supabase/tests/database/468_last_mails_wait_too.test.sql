-- A mail, a trial date or an erasure that fails waits and does not hold the place of the next one (migration 20261231998808). WHO is mailed, warned or erased is as before. Rolled back.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('outsider@test.local');
create function pg_temp.pin(p timestamptz) returns void language plpgsql as $fn$
begin execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p::text); end $fn$;
create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), p_sql); exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.sch(p_sql text) returns text language sql as $$ select pg_temp.sc('outsider', p_sql) $$;
create function pg_temp.mail_failed(p_kind text, p_tenant uuid, p_ref uuid, p_sent integer) returns text language sql as $$
  select pg_temp.sch(format('select public.scheduler_mail_failed(%L, %L, %L, %s)::text', p_kind, p_tenant, p_ref, p_sent)) $$;
create function pg_temp.failed(p_kind text, p_ref uuid) returns text language sql as $$ select pg_temp.sch(format('select public.scheduler_claim_failed(%L, %L)::text', p_kind, p_ref)) $$;
create function pg_temp.most(p_kind text) returns text language plpgsql as $$   -- the longest wait of a kind
declare w workspace.claim_waits;
begin
  update workspace.claim_waits set tries = 30, last_at = app.outbox_now() where kind = p_kind;
  select * into w from workspace.claim_waits where kind = p_kind limit 1;
  if p_kind like 'mail_%' then perform pg_temp.mail_failed(p_kind, w.workspace_id, w.ref, w.sent); else perform pg_temp.failed(p_kind, w.ref); end if;
  return (select (next_at - last_at)::text from workspace.claim_waits where kind = p_kind and ref = w.ref);
end $$;
select pg_temp.pin(now());

-- A. complaints about personal data: two, one place
insert into privacy.public_grievances (id, reference, name, contact, kind, received_at, due_at)
select tests.rid('g' || n), 'GR-2026-90000' || n, 'Test Person', 'person' || n || '@example.test', 'other', now() - make_interval(hours => 10 - n), now() + interval '20 days' from generate_series(1, 2) n;
create function pg_temp.grievances(p_limit integer) returns jsonb language sql as $$ select pg_temp.sch(format('select (public.scheduler_public_intake_due(%s) -> ''grievances'')::text', p_limit))::jsonb $$;
select is(pg_temp.grievances(1) -> 0 ->> 'id', tests.rid('g1')::text, 'A1: the oldest first, as before');
select is((select (e ->> 'need_inbox') || (e ->> 'need_ack') || (e ->> 'inbox_sent') || (e ->> 'ack_sent') from (select pg_temp.grievances(1) -> 0 as e) x), 'truetrue00', 'A2: both mails are to be sent, nobody has one');
update privacy.public_grievances set inbox_sent_at = now() where id = tests.rid('g1');
select is(pg_temp.mail_failed('mail_grievance_ack', null, tests.rid('g1'), 0)::jsonb ->> 'tries', '1', 'A3: the confirmation cannot be sent to this address');
select is(pg_temp.grievances(1) -> 0 ->> 'id', tests.rid('g2')::text, 'A4: the one place goes to the next complaint');
update privacy.public_grievances set inbox_sent_at = null where id = tests.rid('g1');
select is((select (e ->> 'need_inbox') || (e ->> 'need_ack') from (select e from jsonb_array_elements(pg_temp.grievances(10)) e where e ->> 'id' = tests.rid('g1')::text) x), 'truefalse', 'A5: the mail to our own inbox does not wait for the confirmation');
select pg_temp.pin(now() + interval '3 minutes');
select is((select (e ->> 'need_ack') from (select e from jsonb_array_elements(pg_temp.grievances(10)) e where e ->> 'id' = tests.rid('g1')::text) x), 'true', 'A6: after its wait it is offered again');
select is(pg_temp.grievances(1) -> 0 ->> 'id', tests.rid('g2')::text, 'A6a: but the complaint without a failure is first, although it is newer');
select is(pg_temp.most('mail_grievance_ack'), '06:00:00', 'A7: a confirmation waits six hours at most');
select pg_temp.mail_failed('mail_grievance', null, tests.rid('g1'), 2);
select is(pg_temp.most('mail_grievance'), '00:30:00', 'A8: the mail to our inbox half an hour');
select pg_temp.pin(now() + interval '2 hours');
select is((select e ->> 'inbox_sent' from jsonb_array_elements(pg_temp.grievances(10)) e where e ->> 'id' = tests.rid('g1')::text), '2', 'A9: it comes back with the word that the mail is out already');
select pg_temp.pin(now());

-- B. the waitlist and "Talk to us"
insert into privacy.waitlist_entries (id, contact_key, name, business_type, city, email, language, marketing_opt_in, notice_version, created_at)
select tests.rid('w' || n), 'key-' || n, 'Test Person', 'other', 'Guntur', 'w' || n || '@example.test', 'en', false, '2026-10-25', now() - make_interval(hours => 10 - n) from generate_series(1, 2) n;
insert into privacy.contact_requests (id, reference, name, email, terms_version, notice_version, created_at)
select tests.rid('c' || n), 'TQ-0000000' || n, 'Test Person', 'c' || n || '@example.test', '1', '1', now() - make_interval(hours => 10 - n) from generate_series(1, 2) n;
select pg_temp.mail_failed('mail_waitlist', null, tests.rid('w1'), 0);
select pg_temp.mail_failed('mail_contact', null, tests.rid('c1'), 0);
select is(pg_temp.sch('select public.scheduler_public_intake_due(1) -> ''waitlist'' -> 0 ->> ''id'''), tests.rid('w2')::text, 'B1: a waitlist mail that failed gives its place to the next');
select is(pg_temp.sch('select public.scheduler_contact_due(1) -> 0 ->> ''id'''), tests.rid('c2')::text, 'B2: so does a contact mail');
select pg_temp.pin(now() + interval '3 minutes');
select is(pg_temp.sch('select jsonb_array_length(public.scheduler_contact_due(10))::text'), '2', 'B3: and comes back');
select is(pg_temp.most('mail_waitlist') || ' ' || pg_temp.most('mail_contact'), '00:30:00 00:30:00', 'B4: half an hour at most');
select pg_temp.pin(now());
select is(pg_temp.mail_failed('mail_contact', tests.tid('a'), tests.rid('c1'), 0), 'ERR:22023', 'B5: a form belongs to no shop');
select is(pg_temp.mail_failed('mail_contact', null, tests.rid('w1'), 0), 'ERR:23503', 'B6: a message that is not there is refused');
select is(pg_temp.mail_failed('mail_trial', null, tests.rid('c1'), 0), 'ERR:23503', 'B7: a mail to owners still needs its shop');
select is(pg_temp.sc('a_owner', format('select public.scheduler_mail_failed(''mail_contact'', null, %L, 0)::text', tests.rid('c1'))), 'ERR:42501', 'B8: the worker only');

-- C. support asks to look
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid('s_support'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 's_support@staff.test', now(), '{"display_name": "Sia"}'::jsonb, now(), now();
select app.operator_register_staff('s_support@staff.test', 'Sia Support', 'support');
insert into admin.access_requests (id, tenant_id, staff_id, reason_text, created_at)
select tests.rid('r_' || t), tests.tid(t), tests.uid('s_support'), 'Look at why the number is not ringing', now() - case t when 'a' then interval '2 hours' else interval '1 hour' end from unnest(array['a', 'b']) t;
select is(pg_temp.sch('select public.scheduler_support_asks_due(1) -> 0 ->> ''id'''), tests.rid('r_a')::text, 'C1: the oldest request first');
select pg_temp.mail_failed('mail_support', tests.tid('a'), tests.rid('r_a'), 1);
select is(pg_temp.sch('select public.scheduler_support_asks_due(1) -> 0 ->> ''id'''), tests.rid('r_b')::text, 'C2: it failed, the next has its turn');
select pg_temp.pin(now() + interval '3 minutes');
select is(pg_temp.sch('select public.scheduler_support_asks_due(1) -> 0 ->> ''sent'''), '1', 'C3: it comes back with who has it');
select is(pg_temp.most('mail_support'), '00:30:00', 'C4: half an hour at most');
select pg_temp.pin(now());

-- D. the warning before a closed shop is erased, and the erasure
select app.operator_set_billing_enforced(true);
select app.operator_set_lapse_erasure(true);
update public.tenants set trial_started_at = now() - interval '400 days' where id in (tests.tid('a'), tests.tid('b'));
create function pg_temp.lapse(p_what text) returns jsonb language sql as $$ select pg_temp.sch(format('select (public.scheduler_lapse_due(20) -> %L)::text', p_what))::jsonb $$;
create temp table warn as select e as r from jsonb_array_elements(pg_temp.lapse('warn')) e where e ->> 'tenant_id' in (tests.tid('a')::text, tests.tid('b')::text);
select is((select count(*)::integer from warn where r ->> 'sent' = '0' and r ->> 'wait_ref' is not null), 2, 'D1: two closed shops are to be warned');
select pg_temp.mail_failed('mail_erasure', tests.tid('a'), (r ->> 'wait_ref')::uuid, 1) from warn where r ->> 'tenant_id' = tests.tid('a')::text;
select is((select count(*)::integer from jsonb_array_elements(pg_temp.lapse('warn')) e where e ->> 'tenant_id' = tests.tid('a')::text), 0, 'D2: the one whose warning failed waits');
select is((select count(*)::integer from jsonb_array_elements(pg_temp.lapse('warn')) e where e ->> 'tenant_id' = tests.tid('b')::text), 1, 'D3: the other does not');
select pg_temp.pin(now() + interval '4 days');
select is(pg_temp.lapse('erase'), '[]'::jsonb, 'D4: days later: a warning that did not reach every owner allows no erasure');
select is(pg_temp.sch(format('select public.scheduler_lapse_erase(%L)::text', tests.tid('a'))), 'ERR:SM613', 'D5: and the erasure itself refuses');
select is((select e ->> 'sent' from jsonb_array_elements(pg_temp.lapse('warn')) e where e ->> 'tenant_id' = tests.tid('a')::text), '0', 'D6: the warning is offered again, to every owner');
select pg_temp.mail_failed('mail_erasure', tests.tid('a'), (r ->> 'wait_ref')::uuid, 2) from warn where r ->> 'tenant_id' = tests.tid('a')::text;
select is((select sent::integer from workspace.claim_waits where kind = 'mail_erasure'), 2, 'D6a: all owners had it, only the mark failed');
select pg_temp.pin(now() + interval '4 days 1 hour');
select is((select e ->> 'sent' from jsonb_array_elements(pg_temp.lapse('warn')) e where e ->> 'tenant_id' = tests.tid('a')::text), '0', 'D6b: the next try mails every owner there is then, not only the mark');
select is(pg_temp.most('mail_erasure'), '06:00:00', 'D7: six hours at most');
select pg_temp.sch(format('select public.scheduler_lapse_warned(%L)::text', tests.tid(t))) from unnest(array['a', 'b']) t;
select pg_temp.pin(now() + interval '7 days');
select is(jsonb_array_length(pg_temp.lapse('erase')), 2, 'D8: both were warned more than 48 hours ago');
select pg_temp.failed('lapse_erase', tests.tid('a'));
select is(pg_temp.lapse('erase') -> 0 ->> 'tenant_id', tests.tid('b')::text, 'D9: an erasure the database refused waits, the next has its turn');
select is(pg_temp.most('lapse_erase'), '01:00:00', 'D10: an hour at most');
select pg_temp.pin(now());

-- E. the day a trial ends, for the payment provider
select app.billing_edit(true);
insert into public.billing_subscriptions (tenant_id, plan_id, catalogue_version, status, provider, provider_ref, payment_method_on_file, trial_started_at, trial_ends_at, updated_by)
select tests.tid(t), 'growth', (select max(version) from billing.catalogue_versions), 'trialing', 'fake', 'sub_fake_' || t, true, now() - interval '5 days', now() + case t when 'a' then interval '8 days' else interval '9 days' end, tests.uid(t || '_owner') from unnest(array['a', 'b']) t;
select app.billing_edit(false);
create function pg_temp.clock_first() returns text language sql as $$ select pg_temp.sch('select public.scheduler_billing_trial_clocks_due(1) -> 0 ->> ''tenant_id''') $$;
select is(pg_temp.clock_first(), tests.tid('a')::text, 'E1: the trial that ends first');
select is(pg_temp.failed('trial_clock', tests.tid('a'))::jsonb ->> 'tries', '1', 'E2: its provider did not answer');
select is(pg_temp.clock_first(), tests.tid('b')::text, 'E3: the next has its turn');
select pg_temp.pin(now() + interval '3 minutes');
select is(pg_temp.clock_first(), tests.tid('a')::text, 'E4: and it comes back');
select is(pg_temp.most('trial_clock'), '01:00:00', 'E5: an hour at most');
select is((select count(*)::integer from public.billing_subscriptions where provider_clock_set_at is not null), 0, 'E6: a failure marks nothing');
select pg_temp.pin(now());

-- G. a calendar connected again does not wait for the old connection
insert into workspace.claim_waits (kind, ref, workspace_id, next_at) select k, tests.tid(t), tests.tid(t), now() + interval '1 hour' from unnest(array['google_calendar', 'outlook']) k, unnest(array['a', 'b']) t;
select isnt(pg_temp.sch(format('select public.scheduler_gcal_connected(%L, %L, %L)::text', tests.tid('a'), tests.uid('a_owner'), '0123456789abcdef')) like 'ERR:%', true, 'G1: Google is connected again');
select is((select string_agg(kind || case workspace_id when tests.tid('a') then ' a' else ' b' end, ',' order by kind, workspace_id = tests.tid('b')) from workspace.claim_waits where kind in ('google_calendar', 'outlook')), 'google_calendar b,outlook a,outlook b', 'G2: only its own wait is gone');
select isnt(pg_temp.sch(format('select public.scheduler_cal_outlook_connected(%L, %L, ''wxyz'')::text', tests.tid('a'), tests.uid('a_owner'))) like 'ERR:%', true, 'G3: so is Outlook');
select is((select count(*)::integer from workspace.claim_waits where kind = 'outlook' and workspace_id = tests.tid('a')), 0, 'G4: and its wait is gone');

-- F. the list
select throws_ok($q$insert into workspace.claim_waits (kind, ref, next_at) values ('mail_trial', gen_random_uuid(), now())$q$, '23514', null, 'F1: only what comes from a public form has no shop');
select * from finish();
rollback;
