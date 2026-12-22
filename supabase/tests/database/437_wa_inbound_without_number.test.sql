-- WhatsApp customers whose number Meta does not show (migration 20261231998620): the message is kept on a lead, the person is found again by a keyed hash (never Meta's id),
-- no consent is recorded, every sending path refuses them, STOP and erasure are remembered by that key.
begin;
select no_plan();
select tests.seed_two_tenants();
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid('channel'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'channel@staff.test', now(), jsonb_build_object('display_name', 'channel'), now(), now();
select app.operator_register_channel_agent('channel@staff.test');

create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.js(p_json text, p_path text) returns text language sql as $$ select (p_json::jsonb) #>> string_to_array(p_path, '.') $$;
create function pg_temp.k(p_id text) returns text language sql immutable as $$ select encode(sha256(convert_to('wa_user:' || p_id, 'UTF8')), 'hex') $$;
create function pg_temp.msg(p_user text, p_wamid text, p_key text, p_text text, p_optout boolean default false, p_name text default 'Asha') returns text language sql as $$
  select pg_temp.q(p_user, format($q$select public.wa_ingest_inbound_user('200000000000037', %L, %L, 'text', %L, now() - interval '1 minute', %L, 1, %L)::text$q$, p_wamid, p_name, p_text, p_key, p_optout))
$$;

insert into integrations.whatsapp_accounts (tenant_id, waba_id, phone_number_id, coexistence, token_ref, status, created_by)
values (tests.tid('a'), '100000000000037', '200000000000037', true, 'default', 'active', tests.uid('a_owner'));

-- A. the catalog
select ok((select p.prosecdef and p.proconfig @> array['search_path=""'] and not has_function_privilege('anon', p.oid, 'execute')
             from pg_proc p where p.oid = 'public.wa_ingest_inbound_user(text,text,text,text,text,timestamptz,text,integer,boolean)'::regprocedure), 'A1 security definer, empty search path, not for anon');
select ok(to_regprocedure('public.wa_ingest_inbound(text,text,text,text,text,text,timestamptz,text,integer,boolean)') is not null, 'A2 the door for a message WITH a number is unchanged');
select ok(not has_function_privilege('authenticated', 'app.contact_keys_erase_number_less()', 'execute'), 'A3 the erasure trigger is no client''s');
select ok(position('pg_advisory_xact_lock' in pg_get_functiondef('public.wa_ingest_inbound_user(text,text,text,text,text,timestamptz,text,integer,boolean)'::regprocedure)) between 1
            and position('integrations.wa_events e' in pg_get_functiondef('public.wa_ingest_inbound_user(text,text,text,text,text,timestamptz,text,integer,boolean)'::regprocedure)),
          'A4 one person at a time: the lock on (workspace, key) is taken before the duplicate check and before anyone is looked up');

-- B. who may hand one over, and what is refused
select is(pg_temp.msg('a_owner', 'wamid.b1', pg_temp.k('IN.1001'), 'hi'), 'ERR:42501', 'B1 only the channel account');
select is(pg_temp.msg('channel', 'wamid.b2', 'not-a-key', 'hi'), 'ERR:22023', 'B2 a key that is not a keyed hash is refused');
select is(pg_temp.js(pg_temp.q('channel', format($q$select public.wa_ingest_inbound_user('999', 'wamid.b3', 'A', 'text', 'hi', now(), %L, 1, false)::text$q$, pg_temp.k('IN.1001'))), 'outcome'), 'unknown_account', 'B3 a number we do not hold');

-- C. the first message: a contact without a number, a lead, the words, and NO consent
create temp table c1 as select pg_temp.msg('channel', 'wamid.c1', pg_temp.k('IN.1001'), 'Does it come in red?') as j;
select is(pg_temp.js((select j from c1), 'outcome'), 'stored', 'C1 stored');
select is(pg_temp.js((select j from c1), 'no_number'), 'true', 'C2 said to be a person without a number');
select is(pg_temp.js((select j from c1), 'new_contact'), 'true', 'C3 a new person');
create temp table p1 as select (j::jsonb ->> 'contact_id')::uuid as contact_id, (j::jsonb ->> 'lead_id')::uuid as lead_id from c1;
select ok((select phone is null and email is null and full_name = 'Asha' and tenant_id = tests.tid('a') from public.contacts where id = (select contact_id from p1)), 'C4 no phone, no address, the profile name');
select ok((select whatsapp_consent <> 'granted' and phone_consent <> 'granted' from public.contacts where id = (select contact_id from p1)), 'C5 no consent of any kind');
select is((select count(*)::int from public.consent_events where contact_id = (select contact_id from p1)), 0, 'C6 and no consent event');
select ok((select source = 'whatsapp' from public.leads where id = (select lead_id from p1)), 'C7 a WhatsApp lead');
select is((select body from public.enquiries where lead_id = (select lead_id from p1)), 'Does it come in red?', 'C8 the words are kept');
select is((select phone_hmac from suppression.contact_keys where contact_id = (select contact_id from p1)), pg_temp.k('IN.1001'), 'C9 found again by the keyed hash only');

-- D. the same person again, a duplicate, another person, another workspace
select is(pg_temp.js(pg_temp.msg('channel', 'wamid.c1', pg_temp.k('IN.1001'), 'Does it come in red?'), 'outcome'), 'duplicate', 'D1 the same message once');
create temp table d2 as select pg_temp.msg('channel', 'wamid.d2', pg_temp.k('IN.1001'), 'And in blue?', false, null) as j;
select is(pg_temp.js((select j from d2), 'contact_id'), (select contact_id::text from p1), 'D2 the next message is the same person');
select is(pg_temp.js((select j from d2), 'lead_id'), (select lead_id::text from p1), 'D3 on the same lead');
select is(pg_temp.js(pg_temp.msg('channel', 'wamid.d4', pg_temp.k('IN.2002'), 'hello', false, null), 'new_contact'), 'true', 'D4 another key is another person');
select ok((select full_name = 'WhatsApp customer' from public.contacts c join suppression.contact_keys k on k.contact_id = c.id where k.phone_hmac = pg_temp.k('IN.2002')), 'D5 no profile name: a plain name');
select is((select count(*)::int from suppression.contact_keys where tenant_id = tests.tid('b') and phone_hmac in (pg_temp.k('IN.1001'), pg_temp.k('IN.2002'))), 0, 'D7 nothing lands in another workspace');

-- E. every sending path refuses such a person
update public.platform_flags set enabled = true where key = 'outbox_enabled';
select is(app.outbox_hard_block(tests.tid('a'), (select c from public.contacts c where c.id = (select contact_id from p1)), null, now()), 'no_phone',
          'E1 the outbox (replies, automatic and away replies, owner messages, campaigns, follow-ups) refuses: no phone, before any key is looked at');
select is(app.outreach_skip((select c from public.contacts c where c.id = (select contact_id from p1)), 'call'), 'no_phone', 'E2 a call plan skips them');
select is(app.outreach_skip((select c from public.contacts c where c.id = (select contact_id from p1)), 'whatsapp'), 'no_phone', 'E3 a WhatsApp plan skips them');
select is(app.outreach_skip((select c from public.contacts c where c.id = (select contact_id from p1)), 'both'), 'no_phone', 'E4 a both-ways plan skips them');
select ok(position('no_phone' in pg_get_functiondef('public.scheduler_task_calls_claim(integer)'::regprocedure)) > 0, 'E5 a call list skips a person without a number');
select ok(position('outbox_hard_block' in (select string_agg(pg_get_functiondef(p.oid), ' ') from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'outbox_claim_due_core')) > 0, 'E6 and the send itself checks again');
          or position('outbox_hard_block' in (select string_agg(pg_get_functiondef(p.oid), ' ') from pg_proc p where p.proname = 'outbox_claim_due_core')) > 0, 'E6 and the send itself checks again');

-- F. STOP stops the person, and their next message makes no difference
select is(pg_temp.js(pg_temp.msg('channel', 'wamid.f1', pg_temp.k('IN.1001'), 'STOP', true, null), 'flagged'), 'true', 'F1 STOP stops them');
select ok((select suppressed_at is not null from public.contacts where id = (select contact_id from p1)), 'F2 the person is stopped');
select ok(app.key_active(tests.tid('a'), 'phone', pg_temp.k('IN.1001')), 'F3 and their key is on the do-not-contact list');
select is(pg_temp.js(pg_temp.msg('channel', 'wamid.f4', pg_temp.k('IN.1001'), 'hi again', false, null), 'flagged'), 'true', 'F4 a later message is from a stopped person');

-- G. erasure remembers the person by the key and removes the name and the key row
create temp table g as select (pg_temp.msg('channel', 'wamid.g1', pg_temp.k('IN.3003'), 'please call', false, 'Ravi')::jsonb ->> 'contact_id')::uuid as contact_id;
insert into public.erasure_requests (id, tenant_id, scope, subject_id, status, requested_by, execute_after)
values (tests.rid('wau_erase'), tests.tid('a'), 'contact', (select contact_id from g), 'executing', tests.uid('a_owner'), now());
select set_config('app.erasure_request', tests.rid('wau_erase')::text, true);
select lives_ok(format($q$select app.erase_contact(r) from public.erasure_requests r where r.id = %L$q$, tests.rid('wau_erase')), 'G1 the erasure runs (no key is missing: the person holds no number or address)');
select set_config('app.erasure_request', '', true);
select ok((select erased_at is not null and coalesce(full_name, '') <> 'Ravi' from public.contacts where id = (select contact_id from g)), 'G2 erased, the name gone');
select is((select count(*)::int from suppression.contact_keys where contact_id = (select contact_id from g)), 0, 'G3 the key row is gone');
select ok(app.key_active(tests.tid('a'), 'phone', pg_temp.k('IN.3003')), 'G4 the erasure is remembered by the key');
create temp table g5 as select pg_temp.msg('channel', 'wamid.g5', pg_temp.k('IN.3003'), 'hello?', false, null) as j;
select is(pg_temp.js((select j from g5), 'new_contact'), 'true', 'G5 their next message makes a new contact');
select is(pg_temp.js((select j from g5), 'flagged'), 'true', 'G6 that is already stopped');

-- H. a contact WITH a number is never matched by such a key
select is(pg_temp.js(pg_temp.q('channel', format($q$select public.wa_ingest_inbound('200000000000037', 'wamid.h1', '0099887766', 'Num', 'text', 'hi', now(), %L, 1, false)::text$q$, encode(sha256(convert_to('0099887766', 'UTF8')), 'hex'))), 'outcome'), 'stored', 'H1 a message with a number still works');
select is((select count(*)::int from public.contacts c join suppression.contact_keys k on k.contact_id = c.id where c.tenant_id = tests.tid('a') and c.phone is not null and k.phone_hmac in (pg_temp.k('IN.1001'), pg_temp.k('IN.2002'), pg_temp.k('IN.3003'))), 0, 'H2 and the two kinds of person never mix');

select * from finish();
rollback;
