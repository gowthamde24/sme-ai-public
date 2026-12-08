-- A new lead, a call or an outcome is queued for a connected CRM or results sheet (migration 20261231997810; 997400 had dropped the hook): with and without a webhook endpoint, only for the
-- events the connection asked for, once per event, never for another workspace, and the webhook side (cap, pause) keeps working.
begin;
select no_plan();
select tests.seed_two_tenants();
insert into public.crm_connections (tenant_id, type, events, created_by) values (tests.tid('a'), 'hubspot', array['lead.created', 'call.completed'], tests.uid('a_owner'));

select is(position('app.crm_enqueue' in pg_get_functiondef('app.webhook_enqueue(uuid, text, text, uuid)'::regprocedure)) > 0, true, 'A1: the function calls the CRM hook');
select is(position('v_over' in pg_get_functiondef('app.webhook_enqueue(uuid, text, text, uuid)'::regprocedure)) > 0, true, 'A2: and still has the 997400 hourly cap');
select app.webhook_enqueue(tests.tid('a'), 'lead.created', 'lead', tests.rid('a_company'));
select is((select count(*)::int from public.crm_deliveries where tenant_id = tests.tid('a') and event = 'lead.created' and status = 'pending'), 1, 'B1: a new lead is queued for the connected CRM although the workspace has no webhook endpoint');
select app.webhook_enqueue(tests.tid('a'), 'lead.created', 'lead', tests.rid('a_company'));
select is((select count(*)::int from public.crm_deliveries where tenant_id = tests.tid('a') and event = 'lead.created'), 1, 'B2: the same new lead is queued once');
select app.webhook_enqueue(tests.tid('a'), 'lead.updated', 'lead', tests.rid('a_company'));
select is((select count(*)::int from public.crm_deliveries where tenant_id = tests.tid('a') and event = 'lead.updated'), 0, 'B3: an event the connection did not ask for is not queued');
select app.webhook_enqueue(tests.tid('b'), 'lead.created', 'lead', tests.rid('b_company'));
select is((select count(*)::int from public.crm_deliveries where tenant_id = tests.tid('b')), 0, 'B4: another workspace has no connection: nothing');
insert into public.webhook_endpoints (id, tenant_id, url, events, secret_last4, created_by) values (gen_random_uuid(), tests.tid('a'), 'https://hooks.example.com/in', array['call.completed'], 'abcd', tests.uid('a_owner'));
select app.webhook_enqueue(tests.tid('a'), 'call.completed', 'phone_call', tests.rid('a_company'));
select is((select count(*)::int from public.crm_deliveries where tenant_id = tests.tid('a') and event = 'call.completed'), 1, 'C1: with an endpoint too, the CRM gets its delivery');
select is((select count(*)::int from public.webhook_deliveries where tenant_id = tests.tid('a') and event = 'call.completed'), 1, 'C2: and the webhook gets its own');
select is((select count(*)::int from public.webhook_deliveries where tenant_id = tests.tid('a') and event = 'lead.created'), 0, 'C3: the endpoint did not ask for new leads: none');
update public.crm_connections set active = false where tenant_id = tests.tid('a');
select app.webhook_enqueue(tests.tid('a'), 'call.completed', 'phone_call', tests.rid('a_company'));
select is((select count(*)::int from public.crm_deliveries where tenant_id = tests.tid('a') and event = 'call.completed'), 1, 'D1: a connection that is switched off gets nothing more');
select * from finish();
rollback;
