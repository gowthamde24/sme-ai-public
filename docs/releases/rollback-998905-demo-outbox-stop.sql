-- ROLLBACK of migration 20261231998905_demo_outbox_stop.sql. NOT a migration: by hand on the planner's word.
-- It REFUSES (changes nothing) while a message ended with the reason 'demo' exists: those rows need the reason in the check, and a half rollback (function
-- back, check still with 'demo', migration row gone) would stop 998905 from ever being applied again. Manual step first, with the planner: decide what those
-- rows become (they were never sent), e.g. reason 'not_available', then run this file.
begin;
set local lock_timeout = '5s';
do $$
declare
  v_def text := pg_get_functiondef('app.outbox_claim_due_core(uuid, integer, boolean)'::regprocedure);
  v_blk constant text := $q$  if coalesce((select tn.demo from public.tenants tn where tn.id = p_tenant_id), false) then
    update public.outbox_messages set status = 'blocked', reason = 'demo', scheduled_for = null where tenant_id = p_tenant_id and status = 'queued';   -- a test business: never sent, never left waiting
    return v_out;
  end if;
$q$;
  v_k text := (select pg_get_constraintdef(c.oid) from pg_constraint c where c.conrelid = 'public.outbox_messages'::regclass and c.conname = 'outbox_messages_reason_check');
begin
  if exists (select 1 from public.outbox_messages where reason = 'demo') then
    raise exception '% message(s) were ended as a test business (reason demo): nothing rolled back; decide what they become first (see the top of this file)',
      (select count(*) from public.outbox_messages where reason = 'demo');
  end if;
  if position(v_blk in v_def) = 0 then
    raise exception 'outbox_claim_due_core is not the 998905 form: nothing rolled back';
  end if;
  execute replace(v_def, v_blk, '');
  alter table public.outbox_messages drop constraint outbox_messages_reason_check;
  execute 'alter table public.outbox_messages add constraint outbox_messages_reason_check ' || replace(v_k, '''demo''::text, ', '');
end $$;
delete from supabase_migrations.schema_migrations where version = '20261231998905';
commit;
