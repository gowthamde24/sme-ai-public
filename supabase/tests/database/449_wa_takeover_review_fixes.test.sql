-- Review fixes for the number takeover and the chat words (migration 20261231998725).
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('x5@test.local');
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid('channel'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'channel@staff.test', now(), jsonb_build_object('display_name', 'channel'), now(), now();
select app.operator_register_channel_agent('channel@staff.test');

create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
-- the production path: the server binds the save for an Owner
create function pg_temp.save_for(p_owner text, p_tenant text, p_number text) returns text language sql as $$
  select pg_temp.q('x5', format($q$select public.whatsapp_account_save_for(%L, %L, '100000000000009', %L, '+00 11111 22718', true, 'default')::text$q$, tests.uid(p_owner), tests.tid(p_tenant), p_number))
$$;
create function pg_temp.status(p_user text, p_tenant text, p_status text) returns text language sql as $$
  select pg_temp.q(p_user, format($q$select public.whatsapp_account_set_status(%L, %L)::text$q$, tests.tid(p_tenant), p_status))
$$;
create function pg_temp.js(p text, k text) returns text language sql as $$ select case when p like 'ERR:%' then p else (p::jsonb) ->> k end $$;
create function pg_temp.acct(p_tenant text) returns integrations.whatsapp_accounts language sql as $$
  select * from integrations.whatsapp_accounts where tenant_id = tests.tid(p_tenant)
$$;
-- server only: the server (x5) asks for an Owner
create function pg_temp.in_use(p_user text, p_tenant text) returns text language sql as $$
  select pg_temp.q('x5', format($q$select public.whatsapp_waba_in_use_elsewhere(%L, %L, '100000000000009')::text$q$, tests.uid(p_user), tests.tid(p_tenant)))
$$;

-- A. the takeover through the server's own save (the production path)
select is(pg_temp.save_for('b_owner', 'b', '200000000000718') like 'ERR:%', false, 'setup: B connects (server path)');
select is(pg_temp.js(pg_temp.status('b_owner', 'b', 'active'), 'status'), 'active', 'setup: B switches it on');
select is(pg_temp.in_use('a_owner', 'a'), 'true', 'A1 A asks: another workspace receives through this Meta account');
select is(pg_temp.in_use('b_owner', 'b'), 'false', 'A2 B asks: nobody else does');
select is(pg_temp.in_use('a_admin', 'a') like 'ERR:%', true, 'A3 only for an Owner');
select is(pg_temp.q('a_owner', format($q$select public.whatsapp_waba_in_use_elsewhere(%L, %L, '100000000000009')::text$q$, tests.uid('a_owner'), tests.tid('a'))) like 'ERR:%', true, 'A3b and only the server may ask (a person may not)');
select is(pg_temp.save_for('a_owner', 'a', '200000000000718'), 'ERR:23505', 'A4 an active number is refused on the server path too');
select is(pg_temp.js(pg_temp.status('b_owner', 'b', 'disabled'), 'status'), 'disabled', 'setup: B disconnects');
select is(pg_temp.in_use('a_owner', 'a'), 'false', 'A5 a switched-off account receives nothing: free');
select is(pg_temp.save_for('a_owner', 'a', '200000000000718') like 'ERR:%', false, 'A6 A takes it over through the server path');
select is(pg_temp.js(pg_temp.status('a_owner', 'a', 'active'), 'status'), 'active', 'A7 A switches it on');

-- B. nothing reaches the real Meta account through B's row any more
select ok((pg_temp.acct('b')).waba_id ~ '^0[0-9]{29}$', 'B1 B''s Meta account id is a tombstone too');
select is(pg_temp.in_use('b_owner', 'b'), 'true', 'B3 asked for B about the real account, the server hears only "in use", never by whom');
select is(pg_temp.q('channel', $q$select public.wa_ingest_account_event('100000000000009', 'PARTNER_REMOVED') ->> 'outcome'$q$) like 'ERR:%', false, 'B4 Meta''s removal event for the real account');
select is((pg_temp.acct('a')).status, 'disabled', 'B5 reaches A, the holder');
select is((pg_temp.acct('b')).disconnect_reason, 'moved', 'B6 and never B''s moved row');
select is(pg_temp.js(pg_temp.status('a_owner', 'a', 'active'), 'status'), 'active', 'setup: A switches on again');

-- B7. a workspace in the middle of connecting (saved, not yet switched on) counts as in use for 15 minutes; PARTNER_REMOVED never reaches a moved PENDING row
select is(pg_temp.status('a_owner', 'a', 'disabled') like 'ERR:%', false, 'setup: A switches off');
select is(pg_temp.save_for('b_owner', 'b', '200000000000718') like 'ERR:%', false, 'setup: B connects again (pending, A is moved)');
select is((pg_temp.acct('b')).status, 'pending', 'setup: B is pending');
select is(pg_temp.in_use('a_owner', 'a'), 'true', 'B7 while B is connecting, A''s disconnect would not unsubscribe');
update integrations.whatsapp_accounts set updated_at = now() - interval '16 minutes' where tenant_id = tests.tid('b');
select is(pg_temp.in_use('a_owner', 'a'), 'false', 'B8 a connect left pending for more than 15 minutes no longer counts');
select is(pg_temp.save_for('a_owner', 'a', '200000000000718') like 'ERR:%', false, 'setup: A takes it back while B is only pending');
select is((pg_temp.acct('b')).disconnect_reason, 'moved', 'setup: B is the moved pending row now');
select is((pg_temp.acct('b')).status, 'pending', 'setup: still pending');
select is(pg_temp.q('channel', $q$select public.wa_ingest_account_event('100000000000009', 'PARTNER_REMOVED') ->> 'outcome'$q$) like 'ERR:%', false, 'setup: Meta removes the partner');
select is((pg_temp.acct('b')).disconnect_reason, 'moved', 'B9 the moved pending row is never reached');
select is((pg_temp.acct('b')).status, 'pending', 'B10 and is not changed');
select is(pg_temp.status('a_owner', 'a', 'active')::jsonb ->> 'status', 'active', 'setup: A switches on');

-- C. "moved" cannot be cleared: disable then activate, any order
select is(pg_temp.js(pg_temp.status('b_owner', 'b', 'disabled'), 'number_moved'), 'true', 'C1 B switches off again: still moved');
update integrations.whatsapp_accounts set disconnect_reason = null where tenant_id = tests.tid('b');   -- what the trigger would do on a status change
select is(pg_temp.status('b_owner', 'b', 'active'), 'ERR:SM621', 'C2 with the word cleared, Switch on is still refused (the tombstone decides)');
select is(pg_temp.q('b_owner', format($q$select public.whatsapp_account_get(%L) ->> 'number_moved'$q$, tests.tid('b'))), 'true', 'C3 and the account still says moved');
select ok(position('for update' in pg_get_functiondef('public.whatsapp_account_set_status(uuid,text)'::regprocedure)) > 0, 'C4 the row is locked before it is looked at');

-- D. the old workspace's audit line names no actor
select is((select count(*)::int from public.audit_events e where e.tenant_id = tests.tid('b') and e.action = 'whatsapp.number_moved' and e.actor_user_id is null and e.actor_type = 'system'), 2, 'D1 one line per move (B was moved twice), never a person');

-- E. the chat list's last_by counts SENT messages only; a phone message taken back reads "[message deleted]" in the history
select is(pg_temp.q('channel', $q$select public.wa_ingest_inbound('200000000000718', 'wamid.in1', '0099887766', 'Test', 'text', 'Hello', now() - interval '10 minutes', '$q$ || encode(sha256(convert_to('0099887766', 'UTF8')), 'hex') || $q$', 1, false) ->> 'outcome'$q$), 'stored', 'setup: a customer writes to A');
create temp table lead as select e.lead_id, l.contact_id from public.enquiries e join public.leads l on l.id = e.lead_id where e.tenant_id = tests.tid('a') order by e.received_at desc limit 1;
insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, channel, body, language, category, status, reason, request_sha256, created_by, source, created_at)
select tests.rid('draft'), tests.tid('a'), l.lead_id, l.contact_id, 'whatsapp', 'A draft waiting for the owner', 'en', 'info', 'needs_approval', 'category_other', repeat('5', 64), tests.uid('a_owner'), 'assistant', now() - interval '1 minute' from lead l;
select is(pg_temp.q('a_owner', format($q$select coalesce(x ->> 'last_by', 'null') from jsonb_array_elements(public.conversation_list(%L)) x where x ->> 'lead_id' = %L$q$, tests.tid('a'), (select lead_id from lead))), 'null', 'E1 a waiting assistant draft is not "answered by the assistant"');
update public.outbox_messages set status = 'queued', reason = 'owner_approved', decided_by = tests.uid('a_owner'), decided_at = now() where id = tests.rid('draft');
update public.outbox_messages set status = 'sent', sent_at = now(), adapter = 'whatsapp', adapter_message_id = 'wamid.out1', claimed_at = now() where id = tests.rid('draft');
select is(pg_temp.q('a_owner', format($q$select coalesce(x ->> 'last_by', 'null') from jsonb_array_elements(public.conversation_list(%L)) x where x ->> 'lead_id' = %L$q$, tests.tid('a'), (select lead_id from lead))), 'assistant', 'E1b once really sent, it is the assistant''s');
select is(pg_temp.q('channel', format($q$select public.wa_ingest_phone_message('200000000000718', 'wamid.p1', '0099887766', 'text', 'Yes', now(), %L) ->> 'outcome'$q$, encode(sha256(convert_to('0099887766', 'UTF8')), 'hex'))), 'stored', 'setup: the shop answers from the phone');
select is(pg_temp.q('channel', $q$select public.wa_ingest_phone_message('200000000000718', 'wamid.p2', null, 'revoke', null, now(), null, 'wamid.p1') ->> 'outcome'$q$), 'updated', 'setup: and takes it back');
select is(pg_temp.q('a_owner', format($q$select x ->> 'text' from jsonb_array_elements(public.customer_timeline(%L, %L)) x where x -> 'target' ->> 'type' = 'phone_message'$q$, tests.tid('a'), (select lead_id from lead))), '[message deleted]', 'E2 the history says the message was taken back');

select * from finish();
rollback;
