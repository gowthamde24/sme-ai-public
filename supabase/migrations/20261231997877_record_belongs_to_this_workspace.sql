-- A person who belongs to TWO workspaces must never open or change a record of workspace A through workspace B's address (7 Dec 2026; release blocker). Row security alone lets such a person read both, and some
-- functions that name only a record act on the record's own workspace. public.ids_outside_workspace is asked by the API for every request under /v1/tenants/{B} that carries record ids (path, query or body):
-- TRUE when any of the ids is a record of ANOTHER workspace the caller belongs to; the API then answers 404, as for any unknown id. It only ever looks inside the caller's own other workspaces (nothing is learnt
-- about anyone else's), and answers false at once for a person with one workspace. Tables are found at run time (every application table, in any schema, with a uuid `tenant_id` and a uuid `id` or a one-column
-- uuid primary key), so a new table is covered without touching this function. Records named otherwise (invoice numbers, billing order references, codes) are looked up WITH the workspace by their own
-- functions. Additive: one function.
create function public.ids_outside_workspace(p_tenant_id uuid, p_ids uuid[]) returns boolean
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_uid    uuid := auth.uid();
  v_others uuid[];
  r        record;
  v_hit    boolean;
begin
  if v_uid is null or p_tenant_id is null or not exists (select 1 from public.memberships m where m.user_id = v_uid and m.tenant_id = p_tenant_id) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_ids is null or cardinality(p_ids) = 0 then
    return false;
  end if;
  if cardinality(p_ids) > 1000 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  select array_agg(m.tenant_id) into v_others from public.memberships m where m.user_id = v_uid and m.tenant_id <> p_tenant_id;
  if v_others is null then
    return false;   -- one workspace only: there is nothing to mix
  end if;
  for r in
    select n.nspname as schema_name, c.relname as table_name, k.attname as key_name
      from pg_catalog.pg_class c
      join pg_catalog.pg_namespace n on n.oid = c.relnamespace
      join pg_catalog.pg_attribute w on w.attrelid = c.oid and w.attname = 'tenant_id' and not w.attisdropped and w.atttypid = 'pg_catalog.uuid'::pg_catalog.regtype
      join pg_catalog.pg_attribute k on k.attrelid = c.oid and not k.attisdropped and k.attname <> 'tenant_id' and k.atttypid = 'pg_catalog.uuid'::pg_catalog.regtype
       and (k.attname = 'id' or exists (select 1 from pg_catalog.pg_index p where p.indrelid = c.oid and p.indisprimary and p.indnkeyatts = 1 and p.indkey[0] = k.attnum))
     where c.relkind in ('r', 'p') and not c.relispartition and n.nspname !~ '^pg_'
       and n.nspname not in ('information_schema', 'auth', 'storage', 'realtime', '_realtime', 'vault', 'extensions', 'graphql', 'graphql_public', 'cron', 'net', 'supabase_functions', 'supabase_migrations', 'tests')
  loop
    execute pg_catalog.format('select exists (select 1 from %I.%I x where x.%I = any ($1) and x.tenant_id = any ($2))', r.schema_name, r.table_name, r.key_name) into v_hit using p_ids, v_others;
    if v_hit then
      return true;
    end if;
  end loop;
  return false;
end;
$$;
revoke all on function public.ids_outside_workspace(uuid, uuid[]) from public, anon;
grant execute on function public.ids_outside_workspace(uuid, uuid[]) to authenticated;
