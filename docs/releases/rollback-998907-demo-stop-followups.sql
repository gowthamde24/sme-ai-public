-- ROLLBACK of migration 20261231998907_demo_stop_followups.sql. NOT a migration: by hand on the planner's word.
begin;
set local lock_timeout = '5s';
do $$
declare
  v_def text := pg_get_functiondef('app.outbox_claim_due_core(uuid, integer, boolean)'::regprocedure);
  v_new constant text := $q$    update public.outbox_messages set status = 'blocked', reason = 'demo', scheduled_for = null where tenant_id = p_tenant_id and status = 'queued'
       and (claimed_at is null or claimed_at < v_now - interval '2 minutes');   -- a test business: never sent, never left waiting (one being sent right now is left to its sender)$q$;
  v_old constant text := $q$    update public.outbox_messages set status = 'blocked', reason = 'demo', scheduled_for = null where tenant_id = p_tenant_id and status = 'queued';   -- a test business: never sent, never left waiting$q$;
begin
  if position(v_new in v_def) = 0 then
    raise exception 'not the 998907 form: nothing rolled back';
  end if;
  execute replace(v_def, v_new, v_old);
end $$;
drop function app.operator_set_demo(uuid, boolean, boolean);
create function app.operator_set_demo(p_tenant uuid, p_demo boolean) returns void
language plpgsql
set search_path = ''
as $f$
begin
  if auth.uid() is not null then
    raise exception 'operator only' using errcode = '42501';
  end if;
  update public.tenants set demo = coalesce(p_demo, false), billing_exempt = case when coalesce(p_demo, false) then true else billing_exempt end where id = p_tenant;
end;
$f$;
revoke all on function app.operator_set_demo(uuid, boolean) from public, anon, authenticated, service_role;
delete from supabase_migrations.schema_migrations where version = '20261231998907';
commit;
