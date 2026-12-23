-- A WhatsApp number disconnected in one workspace can be connected in another (migration 20261231998720).
begin;
select no_plan();
select tests.seed_two_tenants();

create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.save(p_user text, p_tenant text, p_number text) returns text language sql as $$
  select pg_temp.q(p_user, format($q$select public.whatsapp_account_save(%L, '100000000000009', %L, '+00 11111 22718', true, 'default')::text$q$, tests.tid(p_tenant), p_number))
$$;
create function pg_temp.status(p_user text, p_tenant text, p_status text) returns text language sql as $$
  select pg_temp.q(p_user, format($q$select public.whatsapp_account_set_status(%L, %L)::text$q$, tests.tid(p_tenant), p_status))
$$;
create function pg_temp.acct(p_tenant text) returns integrations.whatsapp_accounts language sql as $$
  select * from integrations.whatsapp_accounts where tenant_id = tests.tid(p_tenant)
$$;

-- setup: workspace B connected the number, then disconnected it
select is(pg_temp.save('b_owner', 'b', '200000000000718') like 'ERR:%', false, 'setup: B connects the number');
select is(pg_temp.status('b_owner', 'b', 'active')::jsonb ->> 'status', 'active', 'setup: B switches it on');

-- A. an ACTIVE number elsewhere is still refused
select is(pg_temp.save('a_owner', 'a', '200000000000718'), 'ERR:23505', 'A1 a number another workspace uses is refused');
select is((pg_temp.acct('b')).phone_number_id, '200000000000718', 'A2 and B keeps it');

-- B. disconnected in B: A takes it over
select is(pg_temp.status('b_owner', 'b', 'disabled')::jsonb ->> 'status', 'disabled', 'setup: B disconnects');
select is(pg_temp.save('a_owner', 'a', '200000000000718') like 'ERR:%', false, 'B1 A connects the same number');
select is((pg_temp.acct('a')).phone_number_id, '200000000000718', 'B2 A has the number');
select is(pg_temp.status('a_owner', 'a', 'active')::jsonb ->> 'status', 'active', 'B3 and switches it on');
select ok((pg_temp.acct('b')).phone_number_id ~ '^0[0-9]{29}$', 'B4 B''s row keeps a tombstone that is never a Meta id');
select is((pg_temp.acct('b')).disconnect_reason, 'moved', 'B5 B''s account says why');
select is(((pg_temp.acct('b')).status), 'disabled', 'B6 still switched off');
select is(pg_temp.q('b_owner', format($q$select public.whatsapp_account_get(%L) ->> 'number_moved'$q$, tests.tid('b'))), 'true', 'B7 B reads that the number moved');
select is(pg_temp.q('b_owner', format($q$select public.whatsapp_account_get(%L)::text$q$, tests.tid('b'))) like '%' || tests.tid('a')::text || '%', false, 'B8 and never which workspace has it');
select is(pg_temp.q('a_owner', format($q$select public.whatsapp_account_get(%L) ->> 'number_moved'$q$, tests.tid('a'))), 'false', 'B9 A''s account did not move');
select is((select count(*)::int from public.audit_events e where e.tenant_id = tests.tid('b') and e.action = 'whatsapp.number_moved'), 1, 'B10 B''s audit has one line');
select is((select coalesce(e.new_values, '{}'::jsonb)::text from public.audit_events e where e.tenant_id = tests.tid('b') and e.action = 'whatsapp.number_moved'), '{}', 'B11 with no detail');

-- C. Meta's messages go to A only
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid('channel'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'channel@staff.test', now(), jsonb_build_object('display_name', 'channel'), now(), now();
select app.operator_register_channel_agent('channel@staff.test');
select is(pg_temp.q('channel', $q$select public.wa_account_for('200000000000718') ->> 'tenant_id'$q$), tests.tid('a')::text, 'C1 the webhook finds A');

-- D. B cannot take it back by switching on
select is(pg_temp.status('b_owner', 'b', 'active'), 'ERR:SM621', 'D1 a moved account is not switched on again');
select is((pg_temp.acct('b')).status, 'disabled', 'D2 still off');

-- E. B signs up again while A uses it: refused; after A disconnects: B takes it back, A is moved
select is(pg_temp.save('b_owner', 'b', '200000000000718'), 'ERR:23505', 'E1 not while A uses it');
select is(pg_temp.status('a_owner', 'a', 'disabled')::jsonb ->> 'status', 'disabled', 'setup: A disconnects');
select is(pg_temp.save('b_owner', 'b', '200000000000718') like 'ERR:%', false, 'E2 B''s new sign-up claims it back');
select is((pg_temp.acct('b')).phone_number_id, '200000000000718', 'E3 B has it');
select is((pg_temp.acct('b')).disconnect_reason, null, 'E4 and is no longer "moved" (a new number: pending until switched on)');
select is((pg_temp.acct('b')).status, 'pending', 'E5 pending');
select is(pg_temp.status('b_owner', 'b', 'active')::jsonb ->> 'status', 'active', 'E6 B switches it on');
select is((pg_temp.acct('a')).disconnect_reason, 'moved', 'E7 A is moved now');

-- F. a PENDING account elsewhere (connected, never switched on) is taken over too; one winner when two connect
select is(pg_temp.status('b_owner', 'b', 'disabled')::jsonb ->> 'status', 'disabled', 'setup: B disconnects again');
select is(pg_temp.save('a_owner', 'a', '200000000000718') like 'ERR:%', false, 'F1 A connects (pending)');
select is((pg_temp.acct('a')).status, 'pending', 'F2 A is pending');
select is(pg_temp.save('b_owner', 'b', '200000000000718'), 'ERR:23505', 'F3 not while A is in the middle of connecting (pending, saved just now)');
update integrations.whatsapp_accounts set updated_at = now() - interval '16 minutes' where tenant_id = tests.tid('a');
select is(pg_temp.save('b_owner', 'b', '200000000000718') like 'ERR:%', false, 'F3b a connect left pending for more than 15 minutes is taken over');
select is((select count(*)::int from integrations.whatsapp_accounts where phone_number_id = '200000000000718'), 1, 'F4 the number is in one row only');
select ok(position('pg_advisory_xact_lock' in pg_get_functiondef('app.wa_number_take_over(uuid,text)'::regprocedure)) > 0
          and position('app.wa_number_take_over' in pg_get_functiondef('public.whatsapp_account_save(uuid,text,text,text,boolean,text)'::regprocedure)) > 0
          and position('app.wa_number_take_over' in pg_get_functiondef('public.whatsapp_account_save_for(uuid,uuid,text,text,text,boolean,text)'::regprocedure)) > 0,
          'F5 both saves take a lock on the number before they look (two connects at once: the second waits, then sees the first)');

-- G. who may
select is(pg_temp.save('a_admin', 'a', '200000000000718'), 'ERR:42501', 'G1 only the Owner connects');
select ok(not has_function_privilege('authenticated', 'app.wa_number_take_over(uuid,text)', 'execute'), 'G2 the helper is internal');

select * from finish();
rollback;
