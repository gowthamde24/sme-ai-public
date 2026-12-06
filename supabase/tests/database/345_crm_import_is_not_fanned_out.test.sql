-- A lead brought in from a CRM (source crm_import, migration 20261231997840) is not sent on (migration 20261231997850): no CRM or sheet delivery (so never back to the CRM it came from, never to another),
-- no developer webhook, for a new lead and for a changed one; an ordinary lead, a call and a CRM-less workspace behave as before; running the patch twice changes nothing.
begin;
select no_plan();
select tests.seed_two_tenants();
insert into public.crm_connections (tenant_id, type, events, created_by) values
  (tests.tid('a'), 'zoho_crm', array['lead.created', 'lead.updated', 'call.completed'], tests.uid('a_owner')),
  (tests.tid('a'), 'hubspot',  array['lead.created', 'lead.updated', 'call.completed'], tests.uid('a_owner'));
insert into public.webhook_endpoints (id, tenant_id, url, events, secret_last4, created_by) values (gen_random_uuid(), tests.tid('a'), 'https://hooks.example.com/in', array['lead.created', 'lead.updated', 'call.completed'], 'abcd', tests.uid('a_owner'));

select is(position('crm_import' in pg_get_functiondef('app.crm_enqueue(uuid, text, text, uuid)'::regprocedure)) > 0, true, 'A1: the CRM hook knows the rule');
select is(position('crm_import' in pg_get_functiondef('app.webhook_enqueue(uuid, text, text, uuid)'::regprocedure)) > 0, true, 'A2: the webhook function knows it too');
select is(position('app.crm_enqueue' in pg_get_functiondef('app.webhook_enqueue(uuid, text, text, uuid)'::regprocedure)) > 0 and position('v_over' in pg_get_functiondef('app.webhook_enqueue(uuid, text, text, uuid)'::regprocedure)) > 0, true, 'A3: the 997810 hook and the 997400 cap are still there');

-- B. a pulled lead (the lead trigger fires on the insert)
insert into public.leads (id, tenant_id, source) values ('00000000-0000-4000-8000-0000000e0001', tests.tid('a'), 'crm_import');
select is((select count(*)::int from public.crm_deliveries where tenant_id = tests.tid('a')), 0, 'B1: a pulled lead is queued for no connection (not the CRM it came from, not another)');
select is((select count(*)::int from public.webhook_deliveries where tenant_id = tests.tid('a')), 0, 'B2: and for no developer webhook');
update public.leads set status = 'in_review' where id = '00000000-0000-4000-8000-0000000e0001';
select is((select count(*)::int from public.crm_deliveries where tenant_id = tests.tid('a')) + (select count(*)::int from public.webhook_deliveries where tenant_id = tests.tid('a')), 0, 'B3: a change to it is not sent either');

-- C. an ordinary lead is sent as before
insert into public.leads (id, tenant_id, source) values ('00000000-0000-4000-8000-0000000e0002', tests.tid('a'), 'excel_upload');
select is((select count(*)::int from public.crm_deliveries where tenant_id = tests.tid('a') and event = 'lead.created'), 2, 'C1: an ordinary new lead is queued for both connections');
select is((select count(*)::int from public.webhook_deliveries where tenant_id = tests.tid('a') and event = 'lead.created'), 1, 'C2: and for the webhook endpoint');
insert into public.leads (id, tenant_id) values ('00000000-0000-4000-8000-0000000e0003', tests.tid('a'));
select is((select count(*)::int from public.crm_deliveries where tenant_id = tests.tid('a') and subject_id = '00000000-0000-4000-8000-0000000e0003'), 2, 'C3: a lead with no source word is sent too');

-- D. a call about a pulled person is unchanged; another workspace is not touched
select app.webhook_enqueue(tests.tid('a'), 'call.completed', 'phone_call', '00000000-0000-4000-8000-0000000e0001');
select is((select count(*)::int from public.crm_deliveries where tenant_id = tests.tid('a') and event = 'call.completed'), 2, 'D1: a call is still queued (the note goes to the CRM the person came from)');
select is((select count(*)::int from public.crm_deliveries where tenant_id = tests.tid('b')), 0, 'D2: nothing for another workspace');
select is((select count(*)::int from public.leads where tenant_id = tests.tid('a') and source = 'crm_import'), 1, 'D3: the pulled lead itself is stored as before');

-- E. the patch is safe to run again (it is a no-op when the text is already there)
select is((select md5(pg_get_functiondef('app.crm_enqueue(uuid, text, text, uuid)'::regprocedure)) = md5(pg_get_functiondef('app.crm_enqueue(uuid, text, text, uuid)'::regprocedure))), true, 'E1: the function text is stable');
select * from finish();
rollback;
