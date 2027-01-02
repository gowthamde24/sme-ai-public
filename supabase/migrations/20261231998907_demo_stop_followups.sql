-- Demo businesses, follow-ups to 998905 (31 Dec 2026, planner's review):
--   1. A message its sender claimed in the last 2 minutes is left to the sender (it may be on its way; it must not be shown as "not sent").
--   2. Marking a business demo when it has waiting (queued) messages is refused and says how many, unless called again with p_confirm => true: a real
--      shop marked demo by mistake would lose its waiting messages for good. Called with two arguments as before (scripts/exempt_demo_workspaces.py).
-- No API change needed (the API already knows the reason 'demo').
-- patched-in-place-ok: app.outbox_claim_due_core (the 998905 line, exact-once text check)
-- replaced: app.operator_set_demo(uuid, boolean) -> (uuid, boolean, boolean default false)
-- Rollback: docs/releases/rollback-998907-demo-stop-followups.sql

set local lock_timeout = '5s';

do $patch$
declare
  v_def text := pg_get_functiondef('app.outbox_claim_due_core(uuid, integer, boolean)'::regprocedure);
  v_old constant text := $q$    update public.outbox_messages set status = 'blocked', reason = 'demo', scheduled_for = null where tenant_id = p_tenant_id and status = 'queued';   -- a test business: never sent, never left waiting$q$;
  v_new constant text := $q$    update public.outbox_messages set status = 'blocked', reason = 'demo', scheduled_for = null where tenant_id = p_tenant_id and status = 'queued'
       and (claimed_at is null or claimed_at < v_now - interval '2 minutes');   -- a test business: never sent, never left waiting (one being sent right now is left to its sender)$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'demo follow-ups: app.outbox_claim_due_core is not the 998905 function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

drop function app.operator_set_demo(uuid, boolean);
create function app.operator_set_demo(p_tenant uuid, p_demo boolean, p_confirm boolean default false) returns void
language plpgsql
set search_path = ''
as $$
declare
  v_waiting integer;
  v_name    text;
  v_demo    boolean;
begin
  if auth.uid() is not null then
    raise exception 'operator only' using errcode = '42501';
  end if;
  select t.name, t.demo into v_name, v_demo from public.tenants t where t.id = p_tenant;
  if not found then
    raise exception 'no business with the id %', p_tenant using errcode = 'P0002';
  end if;
  if coalesce(p_demo, false) and not coalesce(v_demo, false) then
    v_waiting := (select count(*) from public.outbox_messages m where m.tenant_id = p_tenant and m.status = 'queued');
    if v_waiting > 0 and not coalesce(p_confirm, false) then
      raise exception 'this business (%) has % waiting message(s); marked demo they are ended and never sent. Call again with p_confirm => true if that is right', v_name, v_waiting
        using errcode = 'P0001';
    end if;
  end if;
  update public.tenants set demo = coalesce(p_demo, false), billing_exempt = case when coalesce(p_demo, false) then true else billing_exempt end where id = p_tenant;
end;
$$;
revoke all on function app.operator_set_demo(uuid, boolean, boolean) from public, anon, authenticated, service_role;
