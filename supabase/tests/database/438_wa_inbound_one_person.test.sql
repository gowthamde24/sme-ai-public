-- WhatsApp messages WITH a number, one person at a time (migration 20261231998615): the lock on (workspace, the number's keyed hash) comes right after the account is found, before the
-- duplicate check and before the number is looked up. (pgTAP runs in one session: two at once cannot be shown here; the order of the statements is what makes it safe.)
begin;
select no_plan();
create temp table d as select pg_get_functiondef('public.wa_ingest_inbound(text,text,text,text,text,text,timestamptz,text,integer,boolean)'::regprocedure) as f;
select ok(position('pg_advisory_xact_lock(hashtextextended(''wa_person:''' in (select f from d)) > 0, 'A1 the function takes a transaction lock per person');
select ok(position('pg_advisory_xact_lock' in (select f from d)) > position('integrations.whatsapp_accounts' in (select f from d)), 'A2 after the account is found');
select ok(position('pg_advisory_xact_lock' in (select f from d)) < position('integrations.wa_events e' in (select f from d)), 'A3 before the duplicate check');
select ok(position('pg_advisory_xact_lock' in (select f from d)) < position('from public.contacts x' in (select f from d)), 'A4 before the number is looked up');
select ok(position('marketing_consent_withdraw_system(a.tenant_id, c.id, ''stop_button'')' in (select f from d)) > 0, 'A5 the marketing stop button (20261231978000) is still there: the patch changed nothing else');
select ok((select p.prosecdef and p.proconfig @> array['search_path=""'] and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')
             from pg_proc p where p.oid = 'public.wa_ingest_inbound(text,text,text,text,text,text,timestamptz,text,integer,boolean)'::regprocedure), 'A6 same door: security definer, empty search path, the same grants');
select * from finish();
rollback;
