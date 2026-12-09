-- Connected tools (9 Dec 2026). Two changes to what the worker is given:
--   1. nothing for a workspace that was erased: a connection made before the workspace's erasure is neither pushed to nor read from (the API also removes it when the erasure runs; this holds if that failed).
--   2. the delivery claim takes workspaces in turns: each workspace's oldest first, then each one's second, so a long queue of one does not hold the others back. With one workspace waiting it is as before.
-- Exact-text patches of public.crm_deliveries_claim (as 997870 left it) and public.scheduler_crm_pull_due (997860); each refuses to run when the text is not what it expects and does nothing when already patched.
-- Reverse: run the two replacements backwards (reports file), then drop app.crm_workspace_erased.
create function app.crm_workspace_erased(p_tenant uuid, p_connected timestamptz) returns boolean
language sql
stable
security definer
set search_path = ''
as $$ select exists (select 1 from public.erasure_requests e where e.tenant_id = p_tenant and e.scope = 'tenant' and e.status = 'executed' and e.executed_at >= p_connected) $$;
revoke all on function app.crm_workspace_erased(uuid, timestamptz) from public, anon, authenticated, service_role;

do $patch$
declare
  v_def text := pg_get_functiondef('public.crm_deliveries_claim(integer)'::regprocedure);
  v_old constant text := $old$  with due as (
    select d.id from public.crm_deliveries d
      join public.crm_connections c on c.tenant_id = d.tenant_id and c.id = d.connection_id and c.active
     where d.status in ('pending', 'retrying') and d.next_attempt_at <= v_now and (d.claimed_until is null or d.claimed_until < v_now)
     order by d.next_attempt_at, d.id
     limit p_limit
       for update of d skip locked),
$old$;
  v_new constant text := $new$  with ranked as (
    select d.id, row_number() over (partition by d.tenant_id order by d.next_attempt_at, d.id) as turn
      from public.crm_deliveries d
      join public.crm_connections c on c.tenant_id = d.tenant_id and c.id = d.connection_id and c.active
     where d.status in ('pending', 'retrying') and d.next_attempt_at <= v_now and (d.claimed_until is null or d.claimed_until < v_now)
       and not app.crm_workspace_erased(c.tenant_id, c.created_at)),
  due as (
    select d.id from public.crm_deliveries d
      join ranked r on r.id = d.id
     where d.status in ('pending', 'retrying') and d.next_attempt_at <= v_now and (d.claimed_until is null or d.claimed_until < v_now)
     order by r.turn, d.next_attempt_at, d.id
     limit p_limit
       for update of d skip locked),
$new$;
begin
  if position('crm_workspace_erased' in v_def) > 0 then
    return;
  end if;
  if position(v_old in v_def) = 0 then
    raise exception 'crm claims: public.crm_deliveries_claim is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

do $patch$
declare
  v_def text := pg_get_functiondef('public.scheduler_crm_pull_due(integer)'::regprocedure);
  v_old constant text := $old$             where c.active and c.pull_on and c.type in ('zoho_crm', 'hubspot', 'pipedrive') and c.pull_since is not null
$old$;
  v_new constant text := $new$             where c.active and c.pull_on and c.type in ('zoho_crm', 'hubspot', 'pipedrive') and c.pull_since is not null
               and not app.crm_workspace_erased(c.tenant_id, c.created_at)
$new$;
begin
  if position('crm_workspace_erased' in v_def) > 0 then
    return;
  end if;
  if position(v_old in v_def) = 0 then
    raise exception 'crm claims: public.scheduler_crm_pull_due is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;
