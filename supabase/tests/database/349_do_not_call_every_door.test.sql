-- Do-Not-Call holds at every door and at the exit (migration 20261231997875, 7 Dec 2026). A number listed BEFORE the person exists: (1) the exit check (asked before every call and message) says listed and flags
-- any contact that holds the number, even one that was never keyed; (2) the live developer intake and (3) the CRM pull store nothing for it. Real functions, rolled back. The keys here are made-up hashes: the database
-- only compares what the API computed.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.open_gate('a');
select app.operator_register_scheduler('Outsider@test.local');
select app.operator_developer_live_set(true);
insert into public.developer_live_access (tenant_id, status, kyc_verified_at, contract_version, contract_accepted_at, a2p_declared_on, a2p_operator)
values (tests.tid('a'), 'enabled', now(), 'v1', now(), current_date, 'Test Telecom');
create function pg_temp.h(p text) returns text language sql as $$ select encode(sha256(convert_to(p, 'UTF8')), 'hex') $$;
create function pg_temp.k(p text) returns jsonb language sql as $$ select jsonb_build_object('version', 1, 'phone', pg_temp.h(p)) $$;
insert into public.developer_api_keys (tenant_id, name, mode, scopes, key_hash, prefix, last4, created_by)
values (tests.tid('a'), 'Live', 'live', array['leads:write', 'leads:read'], pg_temp.h('LK1'), 'sk_live_AAAA', 'AAAA', tests.uid('a_owner'));
insert into public.crm_connections (id, tenant_id, type, events, created_by) values ('00000000-0000-4000-8000-0000000000a1', tests.tid('a'), 'zoho_crm', array['lead.created'], tests.uid('a_owner'));

create function pg_temp.q(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.w(p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid('outsider'), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.js(p_json text, p_path text) returns text language plpgsql as $$ begin return (p_json::jsonb) #>> string_to_array(p_path, '.'); exception when others then return p_json; end $$;
create function pg_temp.dnc(p_phone text, p_label text) returns text language sql as $$
  select pg_temp.q('a_owner', format($q$select public.do_not_call_add(%L, %L, %L::jsonb) ->> 'state'$q$, tests.tid('a'), p_phone, pg_temp.k(p_label)))
$$;
create function pg_temp.exit_(p_user text, p_phone text, p_hashes jsonb, p_tenant text default 'a') returns text language sql as $$
  select pg_temp.q(p_user, format($q$select public.suppression_exit_check(%L, %L, %L::jsonb)::text$q$, tests.tid(p_tenant), p_phone, p_hashes))
$$;
create function pg_temp.holders(p_phone text) returns bigint language sql as $$ select count(*) from public.contacts c where c.tenant_id = tests.tid('a') and app.phone_norm(c.phone) = app.phone_norm(p_phone) $$;

-- A. the catalog
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'suppression_exit_check' and p.prosecdef and p.proconfig @> array['search_path=""']
  and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 1::bigint, 'A1 the exit check: security definer, search path locked, not for anon');

-- B. the exit check
select ok(pg_temp.dnc('+919810007001', 'n1') not like 'ERR:%', 'B0 the Owner lists a number nobody holds yet');
select is(pg_temp.exit_('a_owner', '+919810007001', jsonb_build_array(pg_temp.h('n1'))), 'true', 'B1 an Owner''s own call or message to it: listed');
select is(pg_temp.exit_('a_sales', '+919810007001', jsonb_build_array(pg_temp.h('n1'))), 'true', 'B2 so for Sales');
select is(pg_temp.w(format($q$select public.suppression_exit_check(%L, '+919810007001', %L::jsonb)::text$q$, tests.tid('a'), jsonb_build_array(pg_temp.h('n1')))), 'true', 'B3 and for the worker / phone server account');
select is(pg_temp.exit_('a_owner', '+919810007002', jsonb_build_array(pg_temp.h('free'))), 'false', 'B4 a number that is not listed');
select is(pg_temp.exit_('a_owner', '+919810007001', jsonb_build_array(pg_temp.h('rotated'), pg_temp.h('n1'))), 'true', 'B5 any key version counts (a rotated key never forgets)');
select ok(pg_temp.exit_('a_viewer', '+919810007001', jsonb_build_array(pg_temp.h('n1'))) like 'ERR:%', 'B6 a Viewer may not ask');
select ok(pg_temp.exit_('b_owner', '+919810007001', jsonb_build_array(pg_temp.h('n1'))) like 'ERR:%', 'B7 another business may not ask');
select ok(pg_temp.exit_('a_owner', '+919810007001', '[]'::jsonb) like 'ERR:%' and pg_temp.exit_('a_owner', '+919810007001', jsonb_build_array('zz')) like 'ERR:%' and pg_temp.exit_('a_owner', 'abc', jsonb_build_array(pg_temp.h('n1'))) like 'ERR:%', 'B8 no keys, a bad key or no number: refused, never "not listed"');

-- C. a contact that was never keyed is caught at the exit and flagged
select ok(pg_temp.dnc('+919810007003', 'n3') not like 'ERR:%', 'C0 listed first');
insert into public.contacts (tenant_id, full_name, phone, phone_consent) values (tests.tid('a'), 'Late Arrival', '+919810007003', 'granted');
select is((select suppressed_at is null from public.contacts where tenant_id = tests.tid('a') and full_name = 'Late Arrival'), true, 'C1 (the gap this closes) a contact saved without its keys is not flagged by itself');
select is(pg_temp.exit_('a_owner', '+919810007003', jsonb_build_array(pg_temp.h('n3'))), 'true', 'C2 the exit check says listed');
select is((select suppressed_at is not null and phone_consent <> 'granted' from public.contacts where tenant_id = tests.tid('a') and full_name = 'Late Arrival'), true, 'C3 and the contact is now flagged with its consent withdrawn');

-- D. the live developer intake stores nothing for a listed number
select ok(pg_temp.dnc('+919810007004', 'n4') not like 'ERR:%', 'D0 listed first');
create function pg_temp.live(p_idem text, p_phone text, p_label text) returns text language sql as $$
  select pg_temp.w(format($q$select public.developer_live_lead_create(%L, %L, %L, %L::jsonb)::text$q$, pg_temp.h('LK1'), p_idem, pg_temp.h(p_idem),
    jsonb_build_object('name', 'Dev Listed', 'phone', p_phone, 'enquiry_at', (now() - interval '1 hour')::text, 'keys', pg_temp.k(p_label),
      'consent', jsonb_build_object('given', true, 'text', 'I agree to be called', 'at', (now() - interval '1 hour')::text, 'method', 'web_form', 'channels', jsonb_build_array('phone')))))
$$;
select is(pg_temp.js(pg_temp.live('d1', '+919810007004', 'n4'), 'status'), 'blocked', 'D1 the live lead of a listed number is blocked');
select is(pg_temp.holders('+919810007004'), 0::bigint, 'D2 nothing is stored');
select is(pg_temp.js(pg_temp.live('d1', '+919810007004', 'n4'), 'reason'), 'opted_out', 'D3 a resend says the same, with the reason opted_out');
select is(pg_temp.js(pg_temp.live('d2', '+919810007005', 'free'), 'status'), 'created', 'D4 a number that is not listed is stored as before');
select is((select count(*) from suppression.contact_keys k join public.contacts c on c.id = k.contact_id where c.tenant_id = tests.tid('a') and app.phone_norm(c.phone) = app.phone_norm('+919810007005') and k.phone_hmac = pg_temp.h('free')), 1::bigint, 'D5 and keyed at once, so a later listing finds it');

-- E. the CRM pull stores nothing for a listed number
select ok(pg_temp.dnc('+919810007006', 'n6') not like 'ERR:%', 'E0 listed first');
select ok(pg_temp.q('a_owner', format($q$select public.crm_pull_set(%L, 'zoho_crm', true, 0)::text$q$, tests.tid('a'))) not like 'ERR:%', 'E0b the pull is on');
create function pg_temp.pull(p_rows jsonb) returns text language sql as $$
  select pg_temp.w(format($q$select public.scheduler_crm_pull_apply('00000000-0000-4000-8000-0000000000a1', %L::jsonb, now())::text$q$, p_rows))
$$;
create function pg_temp.row(p_id text, p_phone text, p_label text) returns jsonb language sql as $$
  select jsonb_build_object('ext_id', p_id, 'name', 'Crm ' || p_id, 'phone', p_phone, 'created_at', (now() - interval '1 minute')::text, 'keys', pg_temp.k(p_label))
$$;
select is(pg_temp.js(pg_temp.pull(jsonb_build_array(pg_temp.row('z1', '+919810007006', 'n6'), pg_temp.row('z2', '+919810007007', 'z2'))), 'status'), 'ok', 'E1 the read is applied');
select is(pg_temp.holders('+919810007006'), 0::bigint, 'E2 the listed number is not brought in');
select is(pg_temp.holders('+919810007007'), 1::bigint, 'E3 the other person is');
select is((select count(*) from suppression.contact_keys k join public.contacts c on c.id = k.contact_id where c.tenant_id = tests.tid('a') and app.phone_norm(c.phone) = app.phone_norm('+919810007007') and k.phone_hmac = pg_temp.h('z2')), 1::bigint, 'E4 and keyed');

-- F. every entry can be found: a number somebody already holds, and an entry that never got a key
insert into public.contacts (tenant_id, full_name, phone) values (tests.tid('a'), 'Held Before', '+919810007008');
select ok(pg_temp.dnc('+919810007008', 'n8') not like 'ERR:%', 'F0 the Owner lists a number a person already holds (never keyed)');
select is((select suppressed_at is not null from public.contacts where tenant_id = tests.tid('a') and full_name = 'Held Before'), true, 'F1 the person is marked');
select is((select count(*) from suppression.key_events where tenant_id = tests.tid('a') and kind = 'phone' and key_hmac = pg_temp.h('n8') and event = 'suppressed'), 1::bigint, 'F2 and the number itself is on the keyed list');
select is(pg_temp.exit_('a_owner', '+919810007008', jsonb_build_array(pg_temp.h('n8'))), 'true', 'F3 found at the exit');
select ok(pg_temp.q('a_owner', format($q$select public.do_not_call_remove(%L, (select id from public.contacts where tenant_id = %L and full_name = 'Held Before')) ->> 'state'$q$, tests.tid('a'), tests.tid('a'))) = 'removed', 'F4 the Owner takes it off');
select is(pg_temp.exit_('a_owner', '+919810007008', jsonb_build_array(pg_temp.h('n8'))), 'false', 'F5 and it is not listed any more (Remove lifts the key too)');
insert into public.contacts (tenant_id, full_name, phone, suppressed_at, suppression_reason) values (tests.tid('a'), 'Old Opt Out', '+919810007009', now(), 'opted_out');
select is((select count(*) from suppression.contact_keys k join public.contacts c on c.id = k.contact_id where c.tenant_id = tests.tid('a') and c.full_name = 'Old Opt Out'), 0::bigint, 'F6 an entry from before keys: the person is marked and holds no key');
select is(pg_temp.exit_('a_owner', '+919810007009', jsonb_build_array(pg_temp.h('never'))), 'true', 'F7 the plain number finds it');

-- G. what the Owner sees and can take off
create function pg_temp.entries(p_last4 text) returns text language sql as $$
  select pg_temp.q('a_owner', format($q$select count(*)::text || ':' || coalesce(min(x ->> 'reason'), '') from jsonb_array_elements(public.do_not_call_list(%L, %L, null, 50, false) -> 'items') x where x ->> 'last4' = %L$q$, tests.tid('a'), null, p_last4))
$$;
create function pg_temp.remove(p_name text) returns text language sql as $$
  select pg_temp.q('a_owner', format($q$select public.do_not_call_remove(%L, (select id from public.contacts where tenant_id = %L and full_name = %L)) ->> 'state'$q$, tests.tid('a'), tests.tid('a'), p_name))
$$;
select is(pg_temp.entries('7003'), '1:added_by_owner', 'G1 the number listed first and saved later (C) shows as ONE entry, the person''s, added by the Owner');
select is(pg_temp.remove('Late Arrival'), 'removed', 'G2 the Owner takes it off');
select is(pg_temp.exit_('a_owner', '+919810007003', jsonb_build_array(pg_temp.h('n3'))), 'false', 'G3 and it is not listed any more: nothing is left behind');
insert into public.contacts (tenant_id, full_name, phone) values (tests.tid('a'), 'Twin One', '+919810007010'), (tests.tid('a'), 'Twin Two', '+919810007010');
select ok(pg_temp.dnc('+919810007010', 'n10') not like 'ERR:%', 'G4 a number two people hold');
select is(pg_temp.entries('7010'), '2:added_by_owner', 'G5 is shown once for each of them');
select is(pg_temp.remove('Twin One'), 'removed', 'G6 taking one off');
select is(pg_temp.exit_('a_owner', '+919810007010', jsonb_build_array(pg_temp.h('n10'))), 'true', 'G7 leaves the number listed: the other person is still on the list');
select is(pg_temp.remove('Twin Two'), 'removed', 'G8 taking the other off too');
select is(pg_temp.exit_('a_owner', '+919810007010', jsonb_build_array(pg_temp.h('n10'))), 'false', 'G9 clears the number');

-- H. an Owner's Remove never outranks a later STOP from the person
select app.suppression_key_add(tests.tid('a'), 'phone', pg_temp.h('n10'), 1::smallint, 'opted_out', null, tests.uid('a_owner'));
select is(pg_temp.exit_('a_owner', '+919810007010', jsonb_build_array(pg_temp.h('n10'))), 'true', 'H1 the Owner had taken it off; the person then said stop: listed again at the exit');

select * from finish();
rollback;
