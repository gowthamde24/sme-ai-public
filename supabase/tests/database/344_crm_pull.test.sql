-- "Also bring new leads from my CRM" (migration 20261231997840): who switches it, what the worker may do, the source word crm_import that is NO proof and carries NO consent, the rule that a person already here never comes back
-- (what we pushed), a remote id is never imported twice, the cursor only moves forward, and failures back off. Real functions, rolled back.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.open_gate('a');
select app.operator_register_scheduler('Outsider@test.local');
insert into public.crm_connections (id, tenant_id, type, events, created_by) values ('00000000-0000-4000-8000-0000000000a1', tests.tid('a'), 'zoho_crm', array['lead.created'], tests.uid('a_owner')), ('00000000-0000-4000-8000-0000000000a2', tests.tid('a'), 'kylas', array['lead.created'], tests.uid('a_owner')),
  ('00000000-0000-4000-8000-0000000000b1', tests.tid('b'), 'zoho_crm', array['lead.created'], tests.uid('b_owner'));
create function pg_temp.q(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.w(p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid('outsider'), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.set(p_user text, p_type text, p_on boolean, p_days integer default 0, p_aal text default 'aal2', p_tenant text default 'a') returns text language sql as $$
  select pg_temp.q(p_user, format($q$select public.crm_pull_set(%L, %L, %L, %L)::text$q$, tests.tid(p_tenant), p_type, p_on, p_days), p_aal)
$$;
create function pg_temp.apply(p_conn text, p_rows text, p_cursor text) returns text language sql as $$
  select pg_temp.w(format($q$select public.scheduler_crm_pull_apply(%L, %L::jsonb, %L::timestamptz)::text$q$, p_conn, p_rows, p_cursor))
$$;
create function pg_temp.js(p_json text, p_path text) returns text language sql as $$ select (p_json::jsonb) #>> string_to_array(p_path, '.') $$;
create function pg_temp.row(p_id text, p_name text, p_phone text, p_email text default null, p_at text default null) returns text language sql as $$
  select jsonb_build_object('ext_id', p_id, 'name', p_name, 'phone', p_phone, 'email', p_email, 'created_at', coalesce(p_at, (now() - interval '1 minute')::text))::text
$$;

-- A. the catalog and the patches
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname in ('crm_pull_set', 'scheduler_crm_pull_due', 'scheduler_crm_pull_apply', 'scheduler_crm_pull_failed') and p.prosecdef
  and p.proconfig @> array['search_path=""'] and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 4::bigint, 'A1 four security-definer functions, search path locked, not for anon');
select is(app.lead_tag_ok('crm_import') and not app.lead_tag_ok('crm_imports'), true, 'A2 crm_import is a valid tag');
select is(position('crm_import' in pg_get_functiondef('app.call_back_proof(uuid, uuid, integer)'::regprocedure)) = 0 and position('crm_import' in pg_get_functiondef('app.digital_enquiry_age_days(uuid, uuid)'::regprocedure)) = 0
          and position('crm_import' in pg_get_functiondef('app.outbox_active_conversation(uuid, uuid, text, timestamp with time zone)'::regprocedure)) = 0 and position('crm_import' in pg_get_functiondef('app.leads_live_source_guard()'::regprocedure)) = 0, true, 'A3 the word is in NO proof list and no live-word guard');
select is(app.instant_source('crm_import'), 'other', 'A4 no instant treatment');

-- B. who switches it
select is(pg_temp.js(pg_temp.set('a_owner', 'zoho_crm', true), 'pull.on'), 'true', 'B1 an Owner switches it on (second factor)');
select is(pg_temp.set('a_owner', 'zoho_crm', true, 0, 'aal1') like 'ERR:%', true, 'B2 without a fresh second factor: refused');
select is(pg_temp.js(pg_temp.set('a_admin', 'zoho_crm', true), 'pull.on'), 'true', 'B3 an Admin may');
select is(pg_temp.set('a_sales', 'zoho_crm', true), 'ERR:42501', 'B4 Sales may not');
select is(pg_temp.set('b_owner', 'zoho_crm', true, 0, 'aal2', 'a'), 'ERR:42501', 'B5 another workspace may not');
select is(pg_temp.set('a_owner', 'kylas', true), 'ERR:22023', 'B6 a tool that cannot be pulled is refused');
select is(pg_temp.set('a_owner', 'zoho_crm', true, 31), 'ERR:22023', 'B7 more than 30 days back is refused');
select is(pg_temp.set('a_owner', 'hubspot', true), null, 'B8 no connection of that type: nothing (null)');
select is((select (pg_temp.set('a_owner', 'zoho_crm', true, 0))::jsonb #>> '{pull,since}' is not null), true, 'B9 the start moment is stored');

-- C. the worker: who is due
select is(pg_temp.w($q$select jsonb_array_length(public.scheduler_crm_pull_due(10))::text$q$), '1', 'C1 the one switched-on, active, pullable connection is due');
select is(pg_temp.q('a_owner', $q$select public.scheduler_crm_pull_due(10)::text$q$) like 'ERR:%', true, 'C2 a person cannot call the worker''s list');
select is(pg_temp.js(pg_temp.w($q$select public.scheduler_crm_pull_due(10)::text$q$), '0.type'), 'zoho_crm', 'C3 and it says which tool');
select is(pg_temp.js(pg_temp.w($q$select public.scheduler_crm_pull_due(10)::text$q$), '0.cursor') is not null, true, 'C4 with the moment to read from');

-- D. what is brought in
select is(pg_temp.js(pg_temp.apply('00000000-0000-4000-8000-0000000000a1', '[' || pg_temp.row('L1', 'Crm Person One', '+919800001001') || ',' || pg_temp.row('L2', 'Crm Person Two', null, 'two@crm.example.test') || ']', (now())::text), 'counts.created'), '2', 'D1 two new leads arrive');
select is((select l.source from public.leads l join public.contacts c on c.id = l.contact_id where c.tenant_id = tests.tid('a') and c.phone = '+919800001001'), 'crm_import', 'D2 under the word crm_import');
select is((select c.phone_consent::text || ',' || c.whatsapp_consent::text || ',' || c.email_consent::text from public.contacts c where c.tenant_id = tests.tid('a') and c.phone = '+919800001001'), 'unknown,unknown,unknown', 'D3 with NO consent');
select is((select app.call_back_proof(tests.tid('a'), c.id, 7) is null and app.digital_enquiry_age_days(tests.tid('a'), c.id) is null from public.contacts c where c.tenant_id = tests.tid('a') and c.phone = '+919800001001'), true, 'D4 and NO proof of any enquiry: never called or messaged on its own account');
select is((select count(*)::int from public.lead_arrivals a where a.tenant_id = tests.tid('a') and a.source_tag = 'crm_import'), 2, 'D5 an arrival each, with the source word');
select is((select pull_received from public.crm_connections where id = '00000000-0000-4000-8000-0000000000a1'), 2, 'D6 the connection counts them');
select is(pg_temp.js(pg_temp.apply('00000000-0000-4000-8000-0000000000a1', '[' || pg_temp.row('L1', 'Crm Person One', '+919800001001') || ']', (now())::text), 'counts.already_here'), '1', 'D7 the same person again is already here');
select is(pg_temp.js(pg_temp.apply('00000000-0000-4000-8000-0000000000a1', '[' || pg_temp.row('L9', 'Renamed', '+919800001099', null) || ']', (now())::text), 'counts.created'), '1', 'D8 a new remote id creates a person');
-- the loop: a person we pushed (it is a contact here) does not come back, by phone or by e-mail, whatever the remote id
select is(pg_temp.js(pg_temp.apply('00000000-0000-4000-8000-0000000000a1', '[' || pg_temp.row('Z1', 'Pushed By Us', '+91 98000 01001') || ',' || pg_temp.row('Z2', 'Pushed By Us', null, 'TWO@crm.example.test') || ']', (now())::text), 'counts.already_here'), '2', 'D9 a person already here comes back neither by another phone spelling nor by another e-mail case');
select is((select count(*)::int from public.contacts c where c.tenant_id = tests.tid('a') and c.full_name = 'Pushed By Us'), 0, 'D10 and no copy was made');
-- a remote id seen before for a person who has since been archived is not brought in twice
update public.contacts set archived_at = now() where tenant_id = tests.tid('a') and phone = '+919800001099';
select is(pg_temp.js(pg_temp.apply('00000000-0000-4000-8000-0000000000a1', '[' || pg_temp.row('L9', 'Renamed', '+919800001099', null) || ']', (now())::text), 'counts.already_imported'), '1', 'D11 an archived person''s remote id is not imported twice');

-- E. the cursor
select is((select pull_cursor is not null from public.crm_connections where id = '00000000-0000-4000-8000-0000000000a1'), true, 'E1 the cursor moved');
select is(pg_temp.apply('00000000-0000-4000-8000-0000000000a1', '[]', (now() - interval '2 days')::text), 'ERR:22023', 'E2 never backwards');
select is(pg_temp.apply('00000000-0000-4000-8000-0000000000a1', '[]', (now() + interval '1 day')::text), 'ERR:22023', 'E3 never into the future');
select is(pg_temp.apply('00000000-0000-4000-8000-0000000000a1', '[]', (now())::text) like '%"status": "ok"%', true, 'E4 an empty read is fine and moves the time');
select is(pg_temp.w($q$select jsonb_array_length(public.scheduler_crm_pull_due(10))::text$q$), '0', 'E5 and the connection is not due again for five minutes');

-- F. refusals and failures
select is(pg_temp.apply('00000000-0000-4000-8000-0000000000a2', '[]', (now())::text), '{"status": "gone"}', 'F1 a connection that is not switched on says gone');
select is(pg_temp.apply('00000000-0000-4000-8000-0000000000a1', 'null', (now())::text), 'ERR:22023', 'F2 rows that are not a list');
select is(pg_temp.q('a_owner', format($q$select public.scheduler_crm_pull_apply(%L, '[]'::jsonb, now())::text$q$, '00000000-0000-4000-8000-0000000000a1')) like 'ERR:%', true, 'F3 a person cannot feed the intake');
select is(pg_temp.js(pg_temp.apply('00000000-0000-4000-8000-0000000000a1', '[{"name": "No id", "phone": "+919800001201"}, 5]', (now())::text), 'counts.invalid'), '2', 'F4 a row without a remote id, or not an object, is counted invalid');
select is(pg_temp.w($q$select public.scheduler_crm_pull_failed('00000000-0000-4000-8000-0000000000a1', 'rate_limited')::text$q$), 'true', 'F5 a failed read is recorded');
select is((select pull_last_error from public.crm_connections where id = '00000000-0000-4000-8000-0000000000a1'), 'rate_limited', 'F6 with its closed word');
select is(pg_temp.w($q$select public.scheduler_crm_pull_failed('00000000-0000-4000-8000-0000000000a1', 'a free text')::text$q$), 'ERR:22023', 'F7 only closed words');
update public.crm_connections set pull_last_at = now() - interval '10 minutes' where id = '00000000-0000-4000-8000-0000000000a1';
select is(pg_temp.w($q$select jsonb_array_length(public.scheduler_crm_pull_due(10))::text$q$), '0', 'F8 after a failure it waits fifteen minutes (ten is not enough)');
update public.crm_connections set pull_last_at = now() - interval '16 minutes' where id = '00000000-0000-4000-8000-0000000000a1';
select is(pg_temp.w($q$select jsonb_array_length(public.scheduler_crm_pull_due(10))::text$q$), '1', 'F9 and it is due again after sixteen');
select is(pg_temp.js(pg_temp.apply('00000000-0000-4000-8000-0000000000a1', '[]', (now())::text), 'status'), 'ok', 'F10 a good read answers ok');
select is((select pull_last_error is null from public.crm_connections where id = '00000000-0000-4000-8000-0000000000a1'), true, 'F11 the error is gone');

-- G. the gate and the other workspace
select is(pg_temp.js(pg_temp.apply('00000000-0000-4000-8000-0000000000b1', '[]', (now())::text), 'status'), 'gone', 'G1 another workspace''s connection that is not switched on');
select pg_temp.set('b_owner', 'zoho_crm', true, 0, 'aal2', 'b');
select is(pg_temp.js(pg_temp.apply('00000000-0000-4000-8000-0000000000b1', '[' || pg_temp.row('B1', 'Closed Gate Person', '+919800002001') || ']', (now())::text), 'counts.blocked'), '1', 'G2 a workspace whose real-data gate is closed brings nothing in');
select is((select count(*)::int from public.contacts c where c.tenant_id = tests.tid('b') and c.full_name = 'Closed Gate Person'), 0, 'G3 and stores nothing');

-- H. the list shows the state and never a person
select is(pg_temp.q('a_owner', format($q$select (public.crm_connections_list(%L) -> 0 -> 'pull' ->> 'on')$q$, tests.tid('a'))) in ('true', 'false'), true, 'H1 the Connectors list carries the pull state');
select is(pg_temp.q('a_owner', format($q$select public.crm_connections_list(%L)::text like '%%Crm Person%%'$q$, tests.tid('a'))), 'false', 'H2 and never a person''s name');
select * from finish();
rollback;
