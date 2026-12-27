-- The rows of the replies to our visit messages go with an erasure (migration 20261231998853). Two businesses, two persons in the first one. Made-up data.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();

create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.person(p_tenant text, p_label text) returns void language plpgsql as $$
begin
  insert into public.contacts (id, tenant_id, company_id, full_name) values (tests.rid(p_label || '_c'), tests.tid(p_tenant), tests.rid(p_tenant || '_company'), 'Ravi Test');
  insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid(p_label), tests.tid(p_tenant), tests.rid(p_tenant || '_company'), tests.rid(p_label || '_c'));
  insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via)
  select tests.rid(p_label || n), tests.tid(p_tenant), tests.rid(p_label), 'whatsapp', now() - interval '1 hour', 'Cancel', 'manual' from generate_series(1, 2) n;
  insert into workspace.visit_words (enquiry_id, workspace_id, result) select tests.rid(p_label || n), tests.tid(p_tenant), 'other' from generate_series(1, 2) n;
  insert into workspace.visit_asks (enquiry_id, workspace_id, lead_id, wish, at) values (tests.rid(p_label || '1'), tests.tid(p_tenant), tests.rid(p_label), 'tell', now());
end $$;
select pg_temp.person('a', 'p'), pg_temp.person('a', 'q'), pg_temp.person('b', 'r');
create function pg_temp.left_of(p_label text) returns text language sql as $$
  select (select count(*) from workspace.visit_words where enquiry_id in (tests.rid(p_label || '1'), tests.rid(p_label || '2'))) || '/' || (select count(*) from workspace.visit_asks where lead_id = tests.rid(p_label)) $$;
create function pg_temp.erase(p_user text, p_request text, p_tenant text, p_scope text, p_target uuid) returns jsonb language plpgsql as $$
declare r text;
begin
  perform pg_temp.sc(p_user, format('select public.request_erasure(%L, %L, %L, %L)::text', tests.rid(p_request), tests.tid(p_tenant), p_scope, p_target));
  update public.erasure_requests set execute_after = now() - interval '1 minute' where id = tests.rid(p_request);   -- the window has passed
  r := pg_temp.sc(p_user, format('select public.execute_erasure(%L, false)::text', tests.rid(p_request)));
  return case when r like 'ERR:%' then jsonb_build_object('status', r) else r::jsonb end;
end $$;

-- A. closed
select is((select has_function_privilege('authenticated', p.oid, 'execute') or has_function_privilege('anon', p.oid, 'execute') or has_function_privilege('service_role', p.oid, 'execute') or not p.prosecdef or p.proconfig <> array['search_path=""']
  from pg_proc p where p.proname = 'visit_words_forget'), false, 'A1 the trigger function is nobody''s to call, with a fixed search_path');
select is(pg_temp.left_of('p') || ' ' || pg_temp.left_of('q') || ' ' || pg_temp.left_of('r'), '2/1 2/1 2/1', 'A2 (three persons)');
update public.contacts set full_name = 'Ravi Tester' where id = tests.rid('p_c');
select is(pg_temp.left_of('p'), '2/1', 'A3 another change of the person deletes nothing');

-- B. one person
select is(pg_temp.erase('a_owner', 'e1', 'a', 'contact', tests.rid('p_c')) ->> 'status', 'executed', 'B1 the person is erased');
select is(pg_temp.left_of('p'), '0/0', 'B2 their rows are gone');
select is(pg_temp.left_of('q') || ' ' || pg_temp.left_of('r'), '2/1 2/1', 'B3 the other person''s and the other business''s stay');

-- C. the whole business
create temp table res as select pg_temp.erase('a_owner', 'e2', 'a', 'tenant', null) as r;
select is((select r ->> 'status' from res), 'executed', 'C1 the workspace is erased');
select is(pg_temp.left_of('q'), '0/0', 'C2 its rows are gone');
select is((select count(*) from workspace.visit_words where workspace_id = tests.tid('a')) + (select count(*) from workspace.visit_asks where workspace_id = tests.tid('a')), 0::bigint, 'C3 all of them');
select is((select (c ->> 'visit_words.deleted') || '/' || (c ->> 'visit_asks.deleted') from (select jsonb_path_query_first(r, '$.**.counts') as c from res) x), '2/1', 'C4 and counted, though the persons are erased in the same step');
select is(pg_temp.left_of('r'), '2/1', 'C5 the other business keeps its own');

select * from finish();
rollback;
