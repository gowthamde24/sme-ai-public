-- "Have us set it up" (migration 20261231997830): who may ask, what is stored (a ticket of the channel `app` in the admin queue, the note as its first message, no copy of any contact data), one open request per tool, at most five an hour,
-- and the thread of staff still shows what it showed. Real functions, rolled back.
begin;
select no_plan();
select tests.seed_two_tenants();
create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.req(p_user text, p_tool text, p_note text default null, p_tenant text default 'a') returns text language sql as $$
  select pg_temp.q(p_user, format($q$select public.support_request_create(%L, %L, %L)::text$q$, tests.tid(p_tenant), p_tool, p_note))
$$;
create function pg_temp.js(p_json text, p_path text) returns text language sql as $$ select (p_json::jsonb) #>> string_to_array(p_path, '.') $$;

-- A. the catalog
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname in ('support_request_create', 'support_requests_list') and p.prosecdef
  and p.proconfig @> array['search_path=""'] and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 2::bigint, 'A1 two security-definer functions, search path locked, not for anon');
select is(position('left join admin.staff s' in pg_get_functiondef('admin.ticket_thread(uuid)'::regprocedure)) > 0, true, 'A2 the staff thread reads a message that has no staff behind it');

-- B. who may ask
select is(pg_temp.js(pg_temp.req('a_owner', 'hubspot', 'Please connect our HubSpot'), 'status'), 'created', 'B1 an Owner may');
select is(pg_temp.js(pg_temp.req('a_admin', 'zoho_crm'), 'status'), 'created', 'B2 an Admin may');
select is(pg_temp.req('a_sales', 'pipedrive'), 'ERR:42501', 'B3 a Sales member may not');
select is(pg_temp.req('a_viewer', 'pipedrive'), 'ERR:42501', 'B4 a viewer may not');
select is(pg_temp.req('b_owner', 'pipedrive', null, 'a'), 'ERR:42501', 'B5 another workspace''s Owner may not ask for this one');
select is(pg_temp.req('anon', 'pipedrive'), 'ERR:42501', 'B6 nobody who is not signed in');

-- C. what is stored
select is((select k.channel || '|' || k.tool || '|' || k.subject || '|' || k.status || '|' || k.priority || '|' || (k.requested_by = tests.uid('a_owner'))::text from admin.support_tickets k where k.tenant_id = tests.tid('a') and k.tool = 'hubspot'), 'app|hubspot|Set up hubspot|open|normal|true', 'C1 a ticket in the admin queue: channel app, the tool, the requester');
select is((select m.kind || '|' || coalesce(m.staff_id::text, 'none') || '|' || m.body from admin.ticket_messages m join admin.support_tickets k on k.id = m.ticket_id where k.tenant_id = tests.tid('a') and k.tool = 'hubspot'), 'request|none|Please connect our HubSpot', 'C2 the note is its first message, with no staff behind it');
select is((select m.body from admin.ticket_messages m join admin.support_tickets k on k.id = m.ticket_id where k.tenant_id = tests.tid('a') and k.tool = 'zoho_crm'), 'No note.', 'C3 no note: said so');
select is(((select admin.ticket_thread(k.id) from admin.support_tickets k where k.tenant_id = tests.tid('a') and k.tool = 'hubspot') -> 'messages' -> 0 ->> 'kind'), 'request', 'C4 the staff thread shows the request');
select is(((select admin.ticket_row(k.id) from admin.support_tickets k where k.tenant_id = tests.tid('a') and k.tool = 'hubspot') ->> 'channel'), 'app', 'C5 and the queue row says app');

-- D. what is refused
select is(pg_temp.req('a_owner', 'not_a_tool'), 'ERR:22023', 'D1 a tool that is not on the list');
select is(pg_temp.req('a_owner', 'kylas', repeat('x', 301)), 'ERR:22023', 'D2 a note over 300 characters');
select is(pg_temp.req('a_owner', 'kylas', E'bad\x01note'), 'ERR:22023', 'D3 a note with a control character');
select is(pg_temp.q('a_owner', format($q$select public.support_request_create(%L, null, null)::text$q$, tests.tid('a'))), 'ERR:22023', 'D4 no tool');
select is(pg_temp.js(pg_temp.req('a_owner', 'kylas', '   '), 'status'), 'created', 'D5 a blank note is no note');

-- E. one open request per tool
select is(pg_temp.js(pg_temp.req('a_admin', 'hubspot', 'again'), 'status'), 'exists', 'E1 the same tool while one is open: the one that exists comes back');
select is((select count(*)::int from admin.support_tickets k where k.tenant_id = tests.tid('a') and k.tool = 'hubspot'), 1, 'E2 still one ticket for it');
select is(pg_temp.js(pg_temp.req('a_owner', 'hubspot', null, 'a'), 'id') = (select k.id::text from admin.support_tickets k where k.tenant_id = tests.tid('a') and k.tool = 'hubspot'), true, 'E3 and it is that ticket');

-- F. at most five an hour: hubspot, zoho_crm, kylas are made; two more are allowed, the sixth is told to wait
select is(pg_temp.js(pg_temp.req('a_owner', 'pipedrive'), 'status'), 'created', 'F1 the fourth');
select is(pg_temp.js(pg_temp.req('a_owner', 'freshsales'), 'status'), 'created', 'F2 the fifth');
select is(pg_temp.js(pg_temp.req('a_owner', 'selldo'), 'status'), 'rate', 'F3 the sixth within the hour is held back');
select is((select count(*)::int from admin.support_tickets k where k.tenant_id = tests.tid('a') and k.tool = 'selldo'), 0, 'F4 and nothing is stored for it');
select is(pg_temp.js(pg_temp.req('b_owner', 'selldo', null, 'b'), 'status'), 'created', 'F5 the limit is per workspace');
update admin.support_tickets set created_at = now() - interval '2 hours' where tenant_id = tests.tid('a') and tool in ('hubspot', 'zoho_crm');
select is(pg_temp.js(pg_temp.req('a_owner', 'selldo'), 'status'), 'created', 'F6 two hours later the window has room again');

-- G. a closed request may be asked again (kylas was made more than the hour... it is closed; four others are inside the hour, so there is room)
update admin.support_tickets set status = 'closed', closed_at = now() where tenant_id = tests.tid('a') and tool = 'kylas';
select is(pg_temp.js(pg_temp.req('a_owner', 'kylas', 'once more'), 'status'), 'created', 'G1 a closed request can be asked again');
select is(pg_temp.js(pg_temp.req('a_owner', 'kylas', 'and again'), 'status'), 'exists', 'G2 and then the new one is the open one');
update admin.support_tickets set created_at = now() - interval '3 hours' where tenant_id = tests.tid('a');

-- H. the list
select is(pg_temp.q('a_sales', format($q$select public.support_requests_list(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'H1 a Sales member cannot read the list');
select is(pg_temp.q('a_owner', format($q$select jsonb_array_length(public.support_requests_list(%L))::text$q$, tests.tid('a'))) >= '7', true, 'H2 the Owner sees the workspace''s requests');
select is(pg_temp.q('b_owner', format($q$select jsonb_array_length(public.support_requests_list(%L))::text$q$, tests.tid('b'))), '1', 'H3 another workspace sees only its own');
select is(pg_temp.q('a_owner', format($q$select count(*)::text from jsonb_array_elements(public.support_requests_list(%L)) x where x ->> 'state' = 'open'$q$, tests.tid('a'))) >= '1', true, 'H4 a request that is not closed says open');
select is(pg_temp.q('a_owner', format($q$select count(*)::text from jsonb_array_elements(public.support_requests_list(%L)) x where x ->> 'state' = 'done'$q$, tests.tid('a'))), '1', 'H5 the closed one says done');
select is(pg_temp.q('a_owner', format($q$select (public.support_requests_list(%L) -> 0)::text like '%%Please%%'$q$, tests.tid('a'))), 'false', 'H6 the list never carries the note or any contact data');
select * from finish();
rollback;
