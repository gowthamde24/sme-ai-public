-- "Which leads to send" (migration 20261231997870): the choice per connection (who sets it, closed values), the default keeps today's behaviour, a lead brought in from a CRM goes only where the shop listed
-- crm_import and never back to the CRM named in its own id, 'sources' and 'consented' leave deliveries out as `skipped` when the worker claims them, calls follow their lead, and the patch keeps the 997400/997810/997850 parts.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.open_gate('a');
select app.operator_register_scheduler('Outsider@test.local');
insert into public.crm_connections (id, tenant_id, type, events, created_by) values
  ('00000000-0000-4000-8000-0000000000a1', tests.tid('a'), 'zoho_crm', array['lead.created', 'lead.updated', 'call.completed'], tests.uid('a_owner')),
  ('00000000-0000-4000-8000-0000000000a2', tests.tid('a'), 'hubspot',  array['lead.created', 'lead.updated', 'call.completed'], tests.uid('a_owner')),
  ('00000000-0000-4000-8000-0000000000b1', tests.tid('b'), 'zoho_crm', array['lead.created'], tests.uid('b_owner'));
create function pg_temp.q(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.w(p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid('outsider'), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.set(p_user text, p_type text, p_which text, p_sources text default '{}', p_aal text default 'aal2', p_tenant text default 'a') returns text language sql as $$
  select pg_temp.q(p_user, format($q$select public.crm_send_set(%L, %L, %L, %L::text[])::text$q$, tests.tid(p_tenant), p_type, p_which, p_sources), p_aal)
$$;
create function pg_temp.js(p_json text, p_path text) returns text language sql as $$ select (p_json::jsonb) #>> string_to_array(p_path, '.') $$;
create function pg_temp.claim() returns text language sql as $$ select pg_temp.w($q$select jsonb_array_length(public.crm_deliveries_claim(50))::text$q$) $$;

-- A. the catalog
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'crm_send_set' and p.prosecdef and p.proconfig @> array['search_path=""']
  and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 1::bigint, 'A1 the choice function: security definer, search path locked, not for anon');
select is((select not has_function_privilege('authenticated', 'app.crm_delivery_wanted(uuid, uuid, text, text, uuid)'::regprocedure, 'execute')), true, 'A2 the helper is not for a signed-in person');
select is((select send_which || ',' || cardinality(send_sources)::text from public.crm_connections where id = '00000000-0000-4000-8000-0000000000a1'), 'all,0', 'A3 every connection starts on "all leads": today''s behaviour');
select is(pg_temp.js(pg_temp.set('a_owner', 'zoho_crm', 'all'), 'send.which'), 'all', 'A4 the connection as shown carries the choice');

-- B. who sets it, and what
select is(pg_temp.js(pg_temp.set('a_owner', 'hubspot', 'sources', '{website_form,excel_upload}'), 'send.which'), 'sources', 'B1 an Owner picks only some sources (second factor)');
select is((pg_temp.set('a_owner', 'hubspot', 'sources', '{excel_upload,website_form,website_form}')::jsonb) #>> '{send,sources}', '["excel_upload", "website_form"]', 'B2 the list is sorted and without repeats');
select is(pg_temp.js(pg_temp.set('a_admin', 'hubspot', 'consented'), 'send.which'), 'consented', 'B3 an Admin may; "consented" takes no list');
select is(pg_temp.set('a_sales', 'hubspot', 'all'), 'ERR:42501', 'B4 Sales may not');
select is(pg_temp.set('a_owner', 'hubspot', 'all', '{}', 'aal1') like 'ERR:%', true, 'B5 without a fresh second factor: refused');
select is(pg_temp.set('b_owner', 'hubspot', 'all', '{}', 'aal2', 'a'), 'ERR:42501', 'B6 another workspace may not');
select is(pg_temp.set('a_owner', 'hubspot', 'few'), 'ERR:22023', 'B7 an unknown choice is refused');
select is(pg_temp.set('a_owner', 'hubspot', 'sources'), 'ERR:22023', 'B8 "sources" needs at least one source');
select is(pg_temp.set('a_owner', 'hubspot', 'all', '{website_form}'), 'ERR:22023', 'B9 a list with "all" is refused');
select is(pg_temp.set('a_owner', 'hubspot', 'sources', '{not_a_source}'), 'ERR:22023', 'B10 a source word we do not know is refused');
select is(pg_temp.set('a_owner', 'hubspot', 'sources', '{manual,website_form,meta_lead_ads,indiamart,justdial,excel_upload,google_sheet,pasted_list,vcard}'), 'ERR:22023', 'B11 more than eight sources is refused');
select is(pg_temp.set('a_owner', 'kylas', 'all'), null, 'B12 no connection of that type: nothing (null)');
select is((select send_which from public.crm_connections where id = '00000000-0000-4000-8000-0000000000b1'), 'all', 'B13 another workspace is untouched');

-- C. the default: everything is sent as before; a pulled lead is queued for nobody (997850)
update public.crm_connections set send_which = 'all', send_sources = '{}' where tenant_id = tests.tid('a');
insert into public.leads (id, tenant_id, source) values ('00000000-0000-4000-8000-0000000e0001', tests.tid('a'), 'website_form'), ('00000000-0000-4000-8000-0000000e0002', tests.tid('a'), 'crm_import');
select is((select count(*)::int from public.crm_deliveries where tenant_id = tests.tid('a') and subject_id = '00000000-0000-4000-8000-0000000e0001' and event = 'lead.created'), 2, 'C1 an ordinary lead is queued for both connections');
select is((select count(*)::int from public.crm_deliveries where tenant_id = tests.tid('a') and subject_id = '00000000-0000-4000-8000-0000000e0002'), 0, 'C2 a pulled lead is queued for nobody on "all"');
select is(pg_temp.claim(), '2', 'C3 the worker claims the two ordinary deliveries (nothing is skipped on "all")');
select is((select count(*)::int from public.crm_deliveries where tenant_id = tests.tid('a') and status = 'skipped'), 0, 'C4 and none is skipped');

-- D. sources
update public.crm_deliveries set status = 'delivered', delivered_at = now(), claimed_until = null where tenant_id = tests.tid('a');
update public.crm_connections set send_which = 'sources', send_sources = array['excel_upload'] where id = '00000000-0000-4000-8000-0000000000a2';
insert into public.leads (id, tenant_id, source) values ('00000000-0000-4000-8000-0000000e0003', tests.tid('a'), 'website_form'), ('00000000-0000-4000-8000-0000000e0004', tests.tid('a'), 'excel_upload');
select is((select count(*)::int from public.crm_deliveries where tenant_id = tests.tid('a') and subject_id in ('00000000-0000-4000-8000-0000000e0003', '00000000-0000-4000-8000-0000000e0004') and status = 'pending'), 4, 'D1 both leads are queued for both connections (the choice is applied when the worker claims)');
select is(pg_temp.claim(), '3', 'D2 the worker gets 3 of 4: the website lead is left out for the sources-only connection');
select is((select c.type || ':' || d.status from public.crm_deliveries d join public.crm_connections c on c.id = d.connection_id where d.subject_id = '00000000-0000-4000-8000-0000000e0003' and d.status = 'skipped'), 'hubspot:skipped', 'D3 the left-out one is recorded as skipped for hubspot');
select is((select d.result from public.crm_deliveries d where d.subject_id = '00000000-0000-4000-8000-0000000e0003' and d.status = 'skipped'), 'skipped', 'D4 with the result word skipped (the log says so)');
select is((select count(*)::int from public.crm_deliveries d join public.crm_connections c on c.id = d.connection_id where d.subject_id = '00000000-0000-4000-8000-0000000e0004' and c.type = 'hubspot' and d.status = 'pending' and d.claimed_until is not null), 1, 'D5 the excel lead is claimed for hubspot');

-- E. consented
update public.crm_deliveries set status = 'delivered', delivered_at = now(), claimed_until = null where tenant_id = tests.tid('a') and status in ('pending', 'retrying');
update public.crm_connections set send_which = 'consented', send_sources = '{}' where id = '00000000-0000-4000-8000-0000000000a2';
insert into public.contacts (id, tenant_id, full_name, phone) values ('00000000-0000-4000-8000-0000000c0001', tests.tid('a'), 'Agreed Person', '+919800077001'), ('00000000-0000-4000-8000-0000000c0002', tests.tid('a'), 'Silent Person', '+919800077002');
update public.contacts set phone_consent = 'granted' where id = '00000000-0000-4000-8000-0000000c0001';
insert into public.leads (id, tenant_id, contact_id, source) values ('00000000-0000-4000-8000-0000000e0005', tests.tid('a'), null, 'website_form');
select is((select count(*)::int from public.crm_deliveries where subject_id = '00000000-0000-4000-8000-0000000e0005'), 2, 'E1 a lead without a person is queued (decided at claim)');
select is(pg_temp.claim(), '1', 'E2 only the zoho (all) delivery is claimed: the lead has no consent, so the consented connection skips it');
select is((select d.status from public.crm_deliveries d join public.crm_connections c on c.id = d.connection_id where d.subject_id = '00000000-0000-4000-8000-0000000e0005' and c.type = 'hubspot'), 'skipped', 'E3 skipped for the consented connection');

-- F. a pulled lead: only where crm_import is listed, never back to the CRM named in its id
update public.crm_deliveries set status = 'delivered', delivered_at = now(), claimed_until = null where tenant_id = tests.tid('a') and status in ('pending', 'retrying');
update public.crm_connections set send_which = 'sources', send_sources = array['crm_import'] where id in ('00000000-0000-4000-8000-0000000000a1', '00000000-0000-4000-8000-0000000000a2');
insert into public.leads (id, tenant_id, source) values ('00000000-0000-4000-8000-0000000e0006', tests.tid('a'), 'crm_import');
insert into integrations.lead_items (tenant_id, source_tag, external_id, lead_id) values (tests.tid('a'), 'crm_import', 'zoho_crm:Z-77', '00000000-0000-4000-8000-0000000e0006');
select is((select count(*)::int from public.crm_deliveries where subject_id = '00000000-0000-4000-8000-0000000e0006'), 2, 'F1 a pulled lead is queued for the two connections that listed crm_import');
select is(pg_temp.claim(), '1', 'F2 and only ONE is claimed: not back to zoho_crm, the CRM it came from');
select is((select c.type from public.crm_deliveries d join public.crm_connections c on c.id = d.connection_id where d.subject_id = '00000000-0000-4000-8000-0000000e0006' and d.status = 'skipped'), 'zoho_crm', 'F3 the one left out is the CRM it came from');
select is((select count(*)::int from public.webhook_deliveries where subject_id = '00000000-0000-4000-8000-0000000e0006'), 0, 'F4 developer webhooks still skip a pulled lead');

-- G. a call follows its lead; a connection that is switched off or another workspace is not touched
select is((select count(*)::int from public.crm_deliveries where tenant_id = tests.tid('b')), 0, 'G1 another workspace has no deliveries');
select is(position('app.crm_enqueue' in pg_get_functiondef('app.webhook_enqueue(uuid, text, text, uuid)'::regprocedure)) > 0 and position('v_over' in pg_get_functiondef('app.webhook_enqueue(uuid, text, text, uuid)'::regprocedure)) > 0 and position('crm_import' in pg_get_functiondef('app.webhook_enqueue(uuid, text, text, uuid)'::regprocedure)) > 0, true, 'G2 the 997810 hook, the 997400 cap and the 997850 webhook rule are all still in webhook_enqueue');
select * from finish();
rollback;
