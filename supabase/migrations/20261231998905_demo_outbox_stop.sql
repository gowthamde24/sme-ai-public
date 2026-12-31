-- A demo business never sends a WhatsApp message (31 Dec 2026, planner): every customer message of a business marked demo (chat replies, visit
-- reminders and confirmations, away replies, automatic replies, campaign steps) goes through ONE claim, app.outbox_claim_due_core. For a demo business it
-- ends every queued message there with a final state (blocked) and the reason 'demo' ("Not sent: test business") and sends nothing. Never left queued
-- (it would go out late if demo were switched off). Not tied to the simulation switch. Read on production 31 Dec 2026: no demo business has WhatsApp
-- connected; the owner's practice workspace is not demo.
-- RELEASE ORDER: the API that knows the reason 'demo' (app/outbox/models.py Reason) FIRST, then this migration (the live API's strict model).
-- patched-in-place-ok: app.outbox_claim_due_core (live md5(prosrc) bb6a9c105bbf37cab5c6a54845ff3f90, read on production 31 Dec 2026), the outbox reason check
-- Rollback: docs/releases/rollback-998905-demo-outbox-stop.sql

set local lock_timeout = '5s';

do $patch$
declare
  v_def text := (select pg_get_constraintdef(c.oid) from pg_constraint c where c.conrelid = 'public.outbox_messages'::regclass and c.conname = 'outbox_messages_reason_check');
begin
  if v_def is null or (length(v_def) - length(replace(v_def, 'ARRAY[', ''))) / length('ARRAY[') <> 1 or position('''demo''' in v_def) > 0 then
    raise exception 'demo outbox stop: outbox_messages_reason_check is not what this migration expects';
  end if;
  alter table public.outbox_messages drop constraint outbox_messages_reason_check;
  execute 'alter table public.outbox_messages add constraint outbox_messages_reason_check ' || replace(v_def, 'ARRAY[', 'ARRAY[''demo''::text, ');
end
$patch$;

do $patch$
declare
  v_def text := pg_get_functiondef('app.outbox_claim_due_core(uuid, integer, boolean)'::regprocedure);
  v_old constant text := $q$  if app.billing_read_only(p_tenant_id) then
    return v_out;   -- job DI: the trial ended unpaid; read-only: nothing is sent, nothing is lost
  end if;$q$;
  v_new constant text := $q$  if coalesce((select tn.demo from public.tenants tn where tn.id = p_tenant_id), false) then
    update public.outbox_messages set status = 'blocked', reason = 'demo', scheduled_for = null where tenant_id = p_tenant_id and status = 'queued';   -- a test business: never sent, never left waiting
    return v_out;
  end if;
$q$ || v_old;
begin
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'outbox_claim_due_core') is distinct from 'bb6a9c105bbf37cab5c6a54845ff3f90'
     or (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'demo outbox stop: app.outbox_claim_due_core is not the live function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;
