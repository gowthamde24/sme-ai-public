-- "Connect with Facebook", cutting the connection (docs/contracts/meta-lead-ads.md piece 7, the parts built now):
--   * Disconnect (Owner or Admin): the Page is free, its name and the person's hash are forgotten, the lead source is off, waiting leads are dropped, the tokens are marked for deletion from the secret
--     store. Leads already received stay (they are the business's own customers).
--   * "This person removed the app" (Meta's deauthorize call): every connection that person made needs the owner again, and its token is deleted. The Page stays held: nobody else takes it over.
--   * "Delete this person's data" (Meta's data-deletion call): what we hold about that person is removed (the connections they made are disconnected); a confirmation code answers how far it is.
--   * A daily check of each connected Page (is our app still sent its leads?) feeds the "needs attention" state.
-- A signed call carries the time it was made: a connection made AFTER it is left alone, so an old call sent again cuts nothing new.

create table integrations.meta_lead_deletions (
  code         text primary key check (code ~ '^[0-9a-f]{32}$'),
  tenant_ids   uuid[] not null default '{}',
  requested_at timestamptz not null default app.outbox_now(),
  completed_at timestamptz
);
comment on table integrations.meta_lead_deletions is 'Meta''s data-deletion calls: the confirmation code we answered, which businesses'' connections it touched, and when it was done. Nothing about the person.';
alter table integrations.meta_lead_deletions enable row level security;
alter table integrations.meta_lead_deletions force row level security;
revoke all on integrations.meta_lead_deletions from public, anon, authenticated, service_role;

-- everything a connection holds is given up. True when a Page was held.
create function app.meta_leads_release(p_tenant uuid) returns boolean
language plpgsql
security definer
set search_path = ''
as $$
declare
  c      integrations.meta_lead_connections;
  v_hash text := encode(sha256(convert_to(gen_random_uuid()::text || gen_random_uuid()::text, 'UTF8')), 'hex');
begin
  select * into c from integrations.meta_lead_connections x where x.tenant_id = p_tenant for update;
  if not found then
    return false;
  end if;
  update integrations.meta_lead_connections
     set status = 'disconnected', problem = null, page_id = null, page_name = null, fb_user_hash = null, connected_by = null, signin_user_hash = null, consent_by = null, consent_at = null,
         consent_text_version = null, purge_token = (purge_token or c.page_id is not null), purge_signin = (signin_at is not null), disconnected_at = app.outbox_now()
   where tenant_id = p_tenant;
  -- the source goes off, its (never shown) address is replaced, and the Page's name leaves it
  update public.lead_sources set status = 'disconnected', label = 'Facebook lead ads', token_hash = v_hash, token_hint = right(v_hash, 4), updated_at = app.outbox_now()
   where tenant_id = p_tenant and id = c.source_id and kind = 'meta_lead_ads';
  update integrations.meta_lead_inbox set status = 'dropped', last_reason = 'disconnected' where tenant_id = p_tenant and status in ('waiting', 'failed');
  return c.page_id is not null;
end;
$$;
revoke all on function app.meta_leads_release(uuid) from public, anon, authenticated, service_role;

create function public.meta_leads_disconnect(p_tenant_id uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_id   uuid;
  v_had  boolean;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.meta_leads_error('deny');
  end if;
  select c.id into v_id from integrations.meta_lead_connections c where c.tenant_id = p_tenant_id and c.status <> 'disconnected';
  v_had := app.meta_leads_release(p_tenant_id);
  if v_id is not null then
    perform app.write_audit_event(p_tenant_id, 'meta_leads.disconnect', 'meta_lead_connection', v_id, null, null, jsonb_build_object('page_held', v_had));
  end if;
  return jsonb_build_object('disconnected', v_id is not null);
end;
$$;

-- Meta's deauthorize call: the person removed our app
create function public.scheduler_meta_leads_removed(p_user_hash text, p_issued_at timestamptz default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  r        record;
  v_count  integer := 0;
begin
  perform app.meta_leads_scheduler_gate();
  if p_user_hash is null or p_user_hash !~ '^[0-9a-f]{64}$' then
    perform app.meta_leads_error('invalid');
  end if;
  for r in update integrations.meta_lead_connections set status = 'needs_attention', problem = 'removed', purge_token = true
            where fb_user_hash = p_user_hash and (p_issued_at is null or connected_at <= p_issued_at + interval '1 minute')
            returning tenant_id, id loop
    v_count := v_count + 1;
    perform app.write_audit_event(r.tenant_id, 'meta_leads.app_removed', 'meta_lead_connection', r.id, null, null, '{}'::jsonb);
  end loop;
  update integrations.meta_lead_connections set purge_signin = true, signin_user_hash = null, status = case when status = 'pending' then 'disconnected' else status end
   where signin_user_hash = p_user_hash and (p_issued_at is null or signin_at <= p_issued_at + interval '1 minute');
  return jsonb_build_object('connections', v_count);
end;
$$;

-- Meta's data-deletion call
create function public.scheduler_meta_leads_delete_data(p_user_hash text, p_code text, p_issued_at timestamptz default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  r         record;
  v_tenants uuid[] := '{}';
begin
  perform app.meta_leads_scheduler_gate();
  if p_user_hash is null or p_user_hash !~ '^[0-9a-f]{64}$' or p_code is null or p_code !~ '^[0-9a-f]{32}$' then
    perform app.meta_leads_error('invalid');
  end if;
  -- the connections this person made: given up whole
  for r in select c.tenant_id, c.id from integrations.meta_lead_connections c
            where c.fb_user_hash = p_user_hash and (p_issued_at is null or c.connected_at <= p_issued_at + interval '1 minute') order by c.tenant_id loop
    perform app.meta_leads_release(r.tenant_id);
    perform app.write_audit_event(r.tenant_id, 'meta_leads.person_data_deleted', 'meta_lead_connection', r.id, null, null, '{}'::jsonb);
    v_tenants := v_tenants || r.tenant_id;
  end loop;
  -- a sign-in of theirs that chose no Page, or renewed a connection someone else made
  for r in update integrations.meta_lead_connections set purge_signin = true, signin_user_hash = null, status = case when status = 'pending' then 'disconnected' else status end
            where signin_user_hash = p_user_hash and (p_issued_at is null or signin_at <= p_issued_at + interval '1 minute')
            returning tenant_id loop
    v_tenants := v_tenants || r.tenant_id;
  end loop;
  insert into integrations.meta_lead_deletions (code, tenant_ids) values (p_code, v_tenants) on conflict (code) do nothing;
  return jsonb_build_object('connections', cardinality(v_tenants));
end;
$$;

-- completed: nothing of the businesses it touched still waits to be deleted from the secret store (remembered once it is so)
create function public.scheduler_meta_leads_deletion_status(p_code text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  d integrations.meta_lead_deletions;
begin
  perform app.meta_leads_scheduler_gate();
  if p_code is null or p_code !~ '^[0-9a-f]{32}$' then
    perform app.meta_leads_error('invalid');
  end if;
  select * into d from integrations.meta_lead_deletions x where x.code = p_code;
  if not found then
    return jsonb_build_object('found', false);
  end if;
  if d.completed_at is null and not exists (select 1 from integrations.meta_lead_connections c where c.tenant_id = any (d.tenant_ids) and (c.purge_token or c.purge_signin)) then
    update integrations.meta_lead_deletions set completed_at = app.outbox_now() where code = p_code returning * into d;
  end if;
  return jsonb_build_object('found', true, 'requested_at', d.requested_at, 'completed', d.completed_at is not null);
end;
$$;

-- the connected Pages not looked at for a day (each is handed out once a day)
create function public.scheduler_meta_leads_checks_due(p_limit integer default 5) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_out jsonb;
begin
  perform app.meta_leads_scheduler_gate();
  if p_limit is null or p_limit not between 1 and 50 then
    perform app.meta_leads_error('invalid');
  end if;
  with due as (
    select c.id from integrations.meta_lead_connections c where c.status = 'connected' and (c.checked_at is null or c.checked_at <= app.outbox_now() - interval '24 hours')
     order by c.checked_at nulls first, c.id limit p_limit for update skip locked
  ), taken as (
    update integrations.meta_lead_connections c set checked_at = app.outbox_now() from due where c.id = due.id returning c.tenant_id, c.page_id
  )
  select coalesce(jsonb_agg(jsonb_build_object('tenant_id', t.tenant_id, 'page_id', t.page_id) order by t.tenant_id), '[]'::jsonb) into v_out from taken t;
  return v_out;
end;
$$;

do $$
declare
  f text;
begin
  foreach f in array array['public.meta_leads_disconnect(uuid)', 'public.scheduler_meta_leads_removed(text, timestamptz)', 'public.scheduler_meta_leads_delete_data(text, text, timestamptz)',
                           'public.scheduler_meta_leads_deletion_status(text)', 'public.scheduler_meta_leads_checks_due(integer)'] loop
    execute format('revoke all on function %s from public, anon', f);
    execute format('grant execute on function %s to authenticated', f);
  end loop;
end $$;
