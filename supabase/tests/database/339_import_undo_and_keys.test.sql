-- The older import's undo and its keys in the same step (migration 20261231997800): the people a batch CREATED are recorded, the Owner or an Admin can undo it (archived unless worked on since, the rest
-- kept, a second undo changes nothing, a Files import's id is refused), and the "do not contact" keys of a person are recorded by the function that creates the person (older import and students).
--   A what a batch records   B the undo   C keys in the same step
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.open_gate('a');

create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.old(p_batch text, p_rows text) returns text language sql as $$ select pg_temp.val('a_owner', format($q$select public.import_lead_rows(%L, %L, %L::jsonb, null, false)::text$q$, tests.tid('a'), p_batch, p_rows)) $$;
create function pg_temp.undo(p_user text, p_ids text) returns text language sql as $$ select pg_temp.val(p_user, format($q$select public.import_batches_undo(%L, %L::uuid[])::text$q$, tests.tid('a'), p_ids)) $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select encode(sha256(convert_to(p, 'UTF8')), 'hex') $$;

-- ============================================================================ A. what a batch records
select is((pg_temp.old(tests.rid('b0')::text, '[{"company_name": "Old Co", "contact_name": "Old", "contact_phone": "+919822000009"}]'))::jsonb #>> '{counts,created}', '1', 'A1 an earlier batch creates a person');
select is((pg_temp.old(tests.rid('b1')::text, '[{"company_name": "Undo Co 1", "contact_name": "U1", "contact_phone": "+919822000001"}, {"company_name": "Undo Co 2", "contact_name": "U2", "contact_phone": "+919822000002"}, {"company_name": "Old Co", "contact_name": "Old", "contact_phone": "+919822000009"}, {"company_name": "Company only"}]'))::jsonb -> 'counts',
          '{"rows": 4, "created": 3, "rejected": 0, "ambiguous": 0, "claims_created": 0, "contacts_created": 2, "companies_created": 3, "skipped_duplicate": 1}'::jsonb, 'A2 the batch: two new people, one already here, one company with no person');
select is((select count(*)::int from public.lead_intake_created where tenant_id = tests.tid('a') and import_id = tests.rid('b1')), 2, 'A3 the two people it CREATED are recorded');
select is((select count(*)::int from public.lead_intake_created where tenant_id = tests.tid('a') and import_id = tests.rid('b0')), 1, 'A4 the earlier batch recorded its own');
select is((select count(*)::int from public.lead_intake_created c join public.contacts k on k.tenant_id = c.tenant_id and k.id = c.contact_id where c.tenant_id = tests.tid('a') and c.import_id = tests.rid('b1') and k.full_name = 'Old'), 0, 'A5 the person who was already here is NOT recorded as created by it');

-- ============================================================================ B. the undo
update public.leads set status = 'qualified' where tenant_id = tests.tid('a') and contact_id = (select id from public.contacts where tenant_id = tests.tid('a') and full_name = 'U2');
select is(pg_temp.undo('a_sales', format('{%s}', tests.rid('b1'))), 'ERR:42501', 'B1 Sales cannot undo');
select is(pg_temp.undo('a_viewer', format('{%s}', tests.rid('b1'))), 'ERR:42501', 'B2 nor a Viewer');
select is(pg_temp.undo('b_owner', format('{%s}', tests.rid('b1'))), 'ERR:42501', 'B3 nor another business''s Owner');
select is(pg_temp.undo('a_owner', '{}'), 'ERR:22023', 'B4 no batch id is invalid');
select is(pg_temp.undo('a_owner', format('{%s}', gen_random_uuid())), 'ERR:23503', 'B5 a batch that recorded nothing is not found');
select is((pg_temp.undo('a_owner', format('{%s}', tests.rid('b1'))))::jsonb, '{"kept": 1, "archived": 1, "already_undone": 0}'::jsonb, 'B6 the Owner undoes it: one person nobody worked on is archived, one who was worked on is kept');
select is((select count(*)::int from public.contacts where tenant_id = tests.tid('a') and full_name = 'U1' and archived_at is not null), 1, 'B7 the untouched person is archived');
select is((select count(*)::int from public.leads l join public.contacts k on k.tenant_id = l.tenant_id and k.id = l.contact_id where l.tenant_id = tests.tid('a') and k.full_name = 'U1' and l.archived_at is not null), 1, 'B8 ... and so is their lead');
select is((select count(*)::int from public.contacts where tenant_id = tests.tid('a') and full_name = 'U2' and archived_at is null), 1, 'B9 the one who was worked on stays');
select is((select count(*)::int from public.contacts where tenant_id = tests.tid('a') and full_name = 'Old' and archived_at is null), 1, 'B10 the person who was already here is untouched');
select is((pg_temp.undo('a_admin', format('{%s}', tests.rid('b1'))))::jsonb, '{"kept": 0, "archived": 0, "already_undone": 2}'::jsonb, 'B11 a second undo (an Admin may too) changes nothing');
select is((select count(*)::int from public.contacts where tenant_id = tests.tid('a') and full_name = 'U2' and archived_at is not null), 0, 'B12 ... and does not archive the one that was kept');
-- a Files import has its own undo
select pg_temp.val('a_owner', format($q$select public.lead_intake_apply(%L, %L, %L, 1, 'paste', 'pasted_list', null, '[{"name": "Files One", "phone": "+919822000077"}]'::jsonb, null, false)::text$q$, tests.tid('a'), tests.rid('fi'), tests.rid('fimp')));
select is(pg_temp.undo('a_owner', format('{%s}', tests.rid('fimp'))), 'ERR:22023', 'B13 the id of a Files import is refused here (it has its own undo)');

-- ============================================================================ C. the keys, in the same step
select is((pg_temp.old(tests.rid('b2')::text, format($j$[{"company_name": "Keyed Co", "contact_name": "Kay", "contact_phone": "+919822000055", "contact_keys": {"version": 1, "phone": "%s"}}]$j$, pg_temp.h('key-kay'))))::jsonb #>> '{counts,created}', '1', 'C1 a row with its key creates the person');
select is((select phone_hmac from suppression.contact_keys where tenant_id = tests.tid('a') and contact_id = (select id from public.contacts where tenant_id = tests.tid('a') and full_name = 'Kay')), pg_temp.h('key-kay'), 'C2 ... and the key was written by the same function (no second call)');
select is((pg_temp.old(tests.rid('b3')::text, '[{"company_name": "Plain Co", "contact_name": "Plain", "contact_phone": "+919822000056"}]'))::jsonb #>> '{counts,created}', '1', 'C3 a row without a key is as before');
select is((select count(*)::int from suppression.contact_keys where tenant_id = tests.tid('a') and contact_id = (select id from public.contacts where tenant_id = tests.tid('a') and full_name = 'Plain')), 0, 'C4 ... unkeyed (the API keys it afterwards)');
select is((pg_temp.old(tests.rid('b4')::text, format($j$[{"company_name": "Bad Keys Co", "contact_name": "Bad", "contact_phone": "+919822000057", "contact_keys": {"version": 1, "phone": "not-hex"}}]$j$)))::jsonb #>> '{counts,created}', '1', 'C5 a malformed key does not stop the person being saved');
select is((select count(*)::int from suppression.contact_keys where tenant_id = tests.tid('a') and contact_id = (select id from public.contacts where tenant_id = tests.tid('a') and full_name = 'Bad')), 0, 'C6 ... and is not recorded');
select is(position('guardian_keys' in pg_get_functiondef('public.students_import(uuid, uuid, jsonb)'::regprocedure)) > 0, true, 'C7 the students import records a guardian''s key in the same step too');
select is(position('import audit 5 Dec 2026' in pg_get_functiondef('public.import_lead_rows(uuid, uuid, jsonb, text, boolean)'::regprocedure)) > 0, true, 'C8 the older import carries the 997700 and 997800 patches together');

select * from finish();
rollback;
