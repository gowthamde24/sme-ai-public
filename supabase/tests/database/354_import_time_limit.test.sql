-- Migration 20261231997893: the two bulk imports may take up to 60 seconds a call. A later full replacement of either function must keep it.
begin;
select plan(2);
select ok((select proconfig @> array['statement_timeout=60s'] and proconfig @> array['search_path=""'] from pg_proc where oid = 'public.import_lead_rows(uuid, uuid, jsonb, text, boolean)'::regprocedure), 'A1 the spreadsheet import');
select ok((select proconfig @> array['statement_timeout=60s'] and proconfig @> array['search_path=""'] from pg_proc where oid = 'public.lead_intake_apply(uuid, uuid, uuid, integer, text, text, uuid, jsonb, bigint, boolean, boolean)'::regprocedure), 'A2 the lead import');
select * from finish();
rollback;
