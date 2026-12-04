-- Connect Instagram (docs/contracts/instagram-dm.md; behind INSTAGRAM_CONNECT, off by default). The same rules as "Connect with Facebook" (20261231994400):
--   * A business connects ONE Instagram professional account, through the Facebook Page it is linked to. ONE business per account and per Page: unique indexes, and a Page held for another business's lead
--     ads cannot be taken here (nor the other way round): one app subscription per Page serves both, so two businesses may never share a Page.
--   * NO TOKEN IS EVER HERE. The Page token and the short-lived sign-in token are only in the secret store (sme-ws-<workspace>-conn-instagram and -instagram-signin).
--   * Tying an account to a business is the SERVER's step only (the registered worker account, after Meta itself listed the account for the person who just signed in).
-- Every table: outside the public schema, RLS forced, no client privileges. SQLSTATEs: 22023 invalid, 42501 not allowed, SM306 second factor, SM922 not in a state that allows this.

create function app.instagram_error(p_kind text) returns void
language plpgsql
set search_path = ''
as $$
begin
  case p_kind
    when 'invalid' then raise exception 'invalid input' using errcode = '22023';
    when 'state'   then raise exception 'not in a state that allows this' using errcode = 'SM922';
    else raise exception 'not allowed' using errcode = '42501';
  end case;
end;
$$;
revoke all on function app.instagram_error(text) from public, anon, authenticated, service_role;

create function app.instagram_scheduler_gate() returns void
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.instagram_error('deny');
  end if;
end;
$$;
revoke all on function app.instagram_scheduler_gate() from public, anon, authenticated, service_role;

create table integrations.instagram_connections (
  id               uuid primary key default gen_random_uuid(),
  tenant_id        uuid not null unique references public.tenants (id),
  status           text not null default 'pending' check (status in ('pending', 'connected', 'needs_attention', 'disconnected')),
  ig_id            text check (ig_id ~ '^[0-9]{1,32}$'),
  page_id          text check (page_id ~ '^[0-9]{1,32}$'),
  username         text check (username ~ '^[A-Za-z0-9._]{1,40}$'),
  problem          text check (problem in ('permission_removed', 'expired', 'not_professional', 'messages_access_off')),
  fb_user_hash     text check (fb_user_hash ~ '^[0-9a-f]{64}$'),
  connected_by     uuid,
  connected_at     timestamptz,
  disconnected_at  timestamptz,
  signin_user_hash text check (signin_user_hash ~ '^[0-9a-f]{64}$'),
  signin_by        uuid,
  signin_at        timestamptz,
  purge_token      boolean not null default false,
  purge_signin     boolean not null default false,
  checked_at       timestamptz,
  last_message_at  timestamptz,
  created_at       timestamptz not null default app.outbox_now(),
  updated_at       timestamptz not null default app.outbox_now(),
  check ((status in ('connected', 'needs_attention')) = (ig_id is not null)),
  check ((ig_id is null) = (page_id is null)),
  check ((status = 'needs_attention') = (problem is not null))
);
create unique index instagram_connections_ig_idx on integrations.instagram_connections (ig_id) where ig_id is not null;
create unique index instagram_connections_page_idx on integrations.instagram_connections (page_id) where page_id is not null;
comment on table integrations.instagram_connections is 'A business''s Instagram professional account (one per business, one business per account and per Page). Never a token. fb_user_hash / signin_user_hash: SHA-256 of Meta''s app-scoped id of the person who signed in.';
comment on column integrations.instagram_connections.status is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column integrations.instagram_connections.ig_id is 'SAFE: Meta''s number of the business''s own Instagram account. CLEAN-EXEMPT: digits only';
comment on column integrations.instagram_connections.page_id is 'SAFE: Meta''s number of the business''s Page. CLEAN-EXEMPT: digits only';
comment on column integrations.instagram_connections.username is 'SAFE: the public name of the business''s own Instagram account. Removed on disconnect. CLEAN-EXEMPT: strict pattern';
comment on column integrations.instagram_connections.problem is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';

create table integrations.instagram_states (
  nonce      uuid primary key default gen_random_uuid(),
  tenant_id  uuid not null references public.tenants (id),
  member_id  uuid not null,
  expires_at timestamptz not null,
  used_at    timestamptz,
  created_at timestamptz not null default app.outbox_now()
);
create index instagram_states_tenant_idx on integrations.instagram_states (tenant_id, created_at);
comment on table integrations.instagram_states is 'The one-time nonce of an Instagram authorization in flight (10 minutes, once). No token, no code.';

do $$
declare
  t text;
begin
  foreach t in array array['integrations.instagram_connections', 'integrations.instagram_states'] loop
    execute format('alter table %s enable row level security', t);
    execute format('alter table %s force row level security', t);
    execute format('revoke all on %s from public, anon, authenticated, service_role', t);
    execute format('create trigger %I before update on %s for each row execute function app.forbid_tenant_id_change()', replace(t, '.', '_') || '_forbid_tenant_id_change', t);
  end loop;
end $$;
create trigger instagram_connections_set_updated_at before update on integrations.instagram_connections for each row execute function app.set_updated_at();

-- ONE business per Page ACROSS both features: whichever of the two tries to take a Page another business holds gets the unique violation its claim already answers "taken" to
create function app.meta_page_one_business() returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  if new.page_id is not null then
    perform pg_advisory_xact_lock(hashtextextended('meta_page_business:' || new.page_id, 0));
    if (tg_table_name = 'instagram_connections' and exists (select 1 from integrations.meta_lead_connections x where x.page_id = new.page_id and x.tenant_id <> new.tenant_id))
       or (tg_table_name = 'meta_lead_connections' and exists (select 1 from integrations.instagram_connections x where x.page_id = new.page_id and x.tenant_id <> new.tenant_id)) then
      raise exception 'the Page is another business''s' using errcode = '23505';
    end if;
  end if;
  return new;
end;
$$;
revoke all on function app.meta_page_one_business() from public, anon, authenticated, service_role;
create trigger instagram_connections_one_business before insert or update of page_id on integrations.instagram_connections for each row execute function app.meta_page_one_business();
create trigger meta_lead_connections_one_business before insert or update of page_id on integrations.meta_lead_connections for each row execute function app.meta_page_one_business();

create or replace function public.scheduler_meta_leads_page_free(p_tenant_id uuid, p_page_id text) returns boolean
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  perform app.meta_leads_scheduler_gate();
  if p_tenant_id is null or p_page_id is null or p_page_id !~ '^[0-9]{1,32}$' then
    perform app.meta_leads_error('invalid');
  end if;
  return not exists (select 1 from integrations.meta_lead_connections c where c.page_id = p_page_id and c.tenant_id <> p_tenant_id)
     and not exists (select 1 from integrations.instagram_connections c where c.page_id = p_page_id and c.tenant_id <> p_tenant_id);
end;
$$;

-- which of the two features this business has on a Page (the server subscribes the Page for exactly those, and drops the subscription only when neither is left)
create function public.scheduler_meta_page_uses(p_tenant_id uuid, p_page_id text) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_tenant_id is null or p_page_id is null or p_page_id !~ '^[0-9]{1,32}$' then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  return jsonb_build_object(
    'leads', exists (select 1 from integrations.meta_lead_connections c where c.tenant_id = p_tenant_id and c.page_id = p_page_id),
    'instagram', exists (select 1 from integrations.instagram_connections c where c.tenant_id = p_tenant_id and c.page_id = p_page_id));
end;
$$;

-- the state of a connection, as the API reads it (never a token, never a person's id or its hash)
create function app.instagram_json(p_tenant uuid) returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  select coalesce(
    (select jsonb_build_object(
       'status', c.status, 'ig_id', c.ig_id, 'page_id', c.page_id, 'username', c.username, 'problem', c.problem,
       'signin', coalesce(c.signin_at > app.outbox_now() - interval '1 hour' and not c.purge_signin, false), 'signin_at', c.signin_at,
       'connected_at', c.connected_at, 'last_message_at', c.last_message_at, 'conversations_7d', 0)
       from integrations.instagram_connections c where c.tenant_id = p_tenant),
    jsonb_build_object('status', 'not_connected', 'ig_id', null, 'page_id', null, 'username', null, 'problem', null, 'signin', false, 'signin_at', null, 'connected_at', null, 'last_message_at', null,
                       'conversations_7d', 0))
$$;
revoke all on function app.instagram_json(uuid) from public, anon, authenticated, service_role;

-- Owner and Admin
create function public.instagram_status(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.instagram_error('deny');
  end if;
  return app.instagram_json(p_tenant_id);
end;
$$;

-- Owner or Admin (the code when they turned the authenticator on): a new authorization in flight, at most 5 open ones
create function public.instagram_connect_start(p_tenant_id uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  s integrations.instagram_states;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.instagram_error('deny');
  end if;
  perform app.require_aal2();
  perform pg_advisory_xact_lock(hashtextextended('instagram_state:' || p_tenant_id::text, 0));
  delete from integrations.instagram_states x where x.tenant_id = p_tenant_id and x.expires_at < app.outbox_now() - interval '1 day';
  if (select count(*) from integrations.instagram_states x where x.tenant_id = p_tenant_id and x.used_at is null and x.expires_at > app.outbox_now()) >= 5 then
    perform app.instagram_error('state');
  end if;
  insert into integrations.instagram_states (tenant_id, member_id, expires_at) values (p_tenant_id, auth.uid(), app.outbox_now() + interval '10 minutes') returning * into s;
  return jsonb_build_object('nonce', s.nonce, 'member_id', s.member_id, 'expires_at', s.expires_at);
end;
$$;

create function public.scheduler_instagram_state_use(p_nonce uuid, p_tenant_id uuid, p_member_id uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
begin
  perform app.instagram_scheduler_gate();
  if p_nonce is null or p_tenant_id is null or p_member_id is null then
    perform app.instagram_error('invalid');
  end if;
  if not app.meta_leads_manager(p_tenant_id, p_member_id) then
    perform app.instagram_error('deny');
  end if;
  update integrations.instagram_states set used_at = app.outbox_now()
   where nonce = p_nonce and tenant_id = p_tenant_id and member_id = p_member_id and used_at is null and expires_at > app.outbox_now();
  if not found then
    perform app.instagram_error('state');
  end if;
  return jsonb_build_object('used', true);
end;
$$;

create function public.scheduler_instagram_connection(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  perform app.instagram_scheduler_gate();
  if p_tenant_id is null then
    perform app.instagram_error('invalid');
  end if;
  return app.instagram_json(p_tenant_id);
end;
$$;

-- Meta accepted and every permission was given: the sign-in is recorded (its token is in the secret store). A connected account is not touched.
create function public.scheduler_instagram_authorized(p_tenant_id uuid, p_member_id uuid, p_user_hash text, p_nonce uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_id uuid;
begin
  perform app.instagram_scheduler_gate();
  if p_tenant_id is null or p_member_id is null or p_nonce is null or p_user_hash is null or p_user_hash !~ '^[0-9a-f]{64}$' then
    perform app.instagram_error('invalid');
  end if;
  if not app.meta_leads_manager(p_tenant_id, p_member_id) then
    perform app.instagram_error('deny');
  end if;
  if not exists (select 1 from integrations.instagram_states x where x.nonce = p_nonce and x.tenant_id = p_tenant_id and x.member_id = p_member_id and x.used_at > app.outbox_now() - interval '10 minutes') then
    perform app.instagram_error('state');
  end if;
  insert into integrations.instagram_connections as c (tenant_id, status, signin_user_hash, signin_by, signin_at)
  values (p_tenant_id, 'pending', p_user_hash, p_member_id, app.outbox_now())
  on conflict (tenant_id) do update
     set status = case when c.status = 'disconnected' then 'pending' else c.status end,
         signin_user_hash = excluded.signin_user_hash, signin_by = excluded.signin_by, signin_at = excluded.signin_at, purge_signin = false
  returning c.id into v_id;
  perform app.write_audit_event(p_tenant_id, 'instagram.signin', 'instagram_connection', v_id, null, null, jsonb_build_object('by', p_member_id));
  return app.instagram_json(p_tenant_id);
end;
$$;

-- is this account, and its Page, free for this business?
create function public.scheduler_instagram_free(p_tenant_id uuid, p_ig_id text, p_page_id text) returns boolean
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  perform app.instagram_scheduler_gate();
  if p_tenant_id is null or p_ig_id is null or p_ig_id !~ '^[0-9]{1,32}$' or p_page_id is null or p_page_id !~ '^[0-9]{1,32}$' then
    perform app.instagram_error('invalid');
  end if;
  return not exists (select 1 from integrations.instagram_connections c where (c.ig_id = p_ig_id or c.page_id = p_page_id) and c.tenant_id <> p_tenant_id)
     and not exists (select 1 from integrations.meta_lead_connections c where c.page_id = p_page_id and c.tenant_id <> p_tenant_id);
end;
$$;

-- tie an account to the business that just signed in. The caller (the API) has seen Meta list it for that sign-in. Answers claimed | taken | disconnect_first.
create function public.scheduler_instagram_claim(p_tenant_id uuid, p_member_id uuid, p_ig_id text, p_page_id text, p_username text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  c integrations.instagram_connections;
begin
  perform app.instagram_scheduler_gate();
  if p_tenant_id is null or p_member_id is null or p_ig_id is null or p_ig_id !~ '^[0-9]{1,32}$' or p_page_id is null or p_page_id !~ '^[0-9]{1,32}$' then
    perform app.instagram_error('invalid');
  end if;
  if not app.meta_leads_manager(p_tenant_id, p_member_id) then
    perform app.instagram_error('deny');
  end if;
  perform pg_advisory_xact_lock(hashtextextended('instagram_account:' || p_ig_id, 0));
  select * into c from integrations.instagram_connections x where x.tenant_id = p_tenant_id for update;
  if not found or c.signin_at is null or c.signin_at <= app.outbox_now() - interval '1 hour' or c.purge_signin then
    perform app.instagram_error('state');
  end if;
  if c.ig_id is not null and c.ig_id <> p_ig_id then
    return jsonb_build_object('result', 'disconnect_first');
  end if;
  update integrations.instagram_connections
     set status = 'connected', ig_id = p_ig_id, page_id = p_page_id, username = case when p_username ~ '^[A-Za-z0-9._]{1,40}$' then p_username end, problem = null,
         fb_user_hash = c.signin_user_hash, connected_by = p_member_id, connected_at = app.outbox_now(), disconnected_at = null, purge_token = false, purge_signin = true, checked_at = app.outbox_now()
   where tenant_id = p_tenant_id;
  perform app.write_audit_event(p_tenant_id, 'instagram.connect', 'instagram_connection', c.id, null, null, jsonb_build_object('by', p_member_id));
  return jsonb_build_object('result', 'claimed');
exception when unique_violation then
  return jsonb_build_object('result', 'taken');
end;
$$;

-- the connection stopped working: the owner is asked to connect again (never over "the person removed the app")
create function public.scheduler_instagram_flag(p_tenant_id uuid, p_ig_id text, p_problem text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_id uuid;
begin
  perform app.instagram_scheduler_gate();
  if p_tenant_id is null or p_ig_id is null or p_problem is null or p_problem not in ('permission_removed', 'expired', 'not_professional', 'messages_access_off') then
    perform app.instagram_error('invalid');
  end if;
  update integrations.instagram_connections set status = 'needs_attention', problem = p_problem where tenant_id = p_tenant_id and ig_id = p_ig_id and status = 'connected' returning id into v_id;
  if v_id is not null then
    perform app.write_audit_event(p_tenant_id, 'instagram.needs_attention', 'instagram_connection', v_id, null, null, jsonb_build_object('problem', p_problem));
  end if;
  return jsonb_build_object('flagged', v_id is not null);
end;
$$;

-- everything a connection holds is given up (the conversations already received stay). True when an account was held.
create function app.instagram_release(p_tenant uuid) returns boolean
language plpgsql
security definer
set search_path = ''
as $$
declare
  c integrations.instagram_connections;
begin
  select * into c from integrations.instagram_connections x where x.tenant_id = p_tenant for update;
  if not found then
    return false;
  end if;
  update integrations.instagram_connections
     set status = 'disconnected', problem = null, ig_id = null, page_id = null, username = null, fb_user_hash = null, connected_by = null, signin_user_hash = null,
         purge_token = (purge_token or c.ig_id is not null), purge_signin = (signin_at is not null), disconnected_at = app.outbox_now()
   where tenant_id = p_tenant;
  return c.ig_id is not null;
end;
$$;
revoke all on function app.instagram_release(uuid) from public, anon, authenticated, service_role;

create function public.instagram_disconnect(p_tenant_id uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_id  uuid;
  v_had boolean;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.instagram_error('deny');
  end if;
  select c.id into v_id from integrations.instagram_connections c where c.tenant_id = p_tenant_id and c.status <> 'disconnected';
  v_had := app.instagram_release(p_tenant_id);
  if v_id is not null then
    perform app.write_audit_event(p_tenant_id, 'instagram.disconnect', 'instagram_connection', v_id, null, null, jsonb_build_object('account_held', v_had));
  end if;
  return jsonb_build_object('disconnected', v_id is not null);
end;
$$;

-- Meta's deauthorize call (the app has one for all its features): the person removed our app
create function public.scheduler_instagram_removed(p_user_hash text, p_issued_at timestamptz default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  r       record;
  v_count integer := 0;
begin
  perform app.instagram_scheduler_gate();
  if p_user_hash is null or p_user_hash !~ '^[0-9a-f]{64}$' then
    perform app.instagram_error('invalid');
  end if;
  for r in update integrations.instagram_connections set status = 'needs_attention', problem = 'permission_removed', purge_token = true
            where fb_user_hash = p_user_hash and status in ('connected', 'needs_attention') and (p_issued_at is null or connected_at <= p_issued_at + interval '1 minute')
            returning tenant_id, id loop
    v_count := v_count + 1;
    perform app.write_audit_event(r.tenant_id, 'instagram.app_removed', 'instagram_connection', r.id, null, null, '{}'::jsonb);
  end loop;
  update integrations.instagram_connections set purge_signin = true, signin_user_hash = null, status = case when status = 'pending' then 'disconnected' else status end
   where signin_user_hash = p_user_hash and (p_issued_at is null or signin_at <= p_issued_at + interval '1 minute');
  return jsonb_build_object('connections', v_count);
end;
$$;

-- Meta's data-deletion call: what we hold about that PERSON goes (the connections they made are given up)
create function public.scheduler_instagram_delete_data(p_user_hash text, p_issued_at timestamptz default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  r       record;
  v_count integer := 0;
begin
  perform app.instagram_scheduler_gate();
  if p_user_hash is null or p_user_hash !~ '^[0-9a-f]{64}$' then
    perform app.instagram_error('invalid');
  end if;
  for r in select c.tenant_id, c.id from integrations.instagram_connections c
            where c.fb_user_hash = p_user_hash and (p_issued_at is null or c.connected_at <= p_issued_at + interval '1 minute') order by c.tenant_id loop
    perform app.instagram_release(r.tenant_id);
    perform app.write_audit_event(r.tenant_id, 'instagram.person_data_deleted', 'instagram_connection', r.id, null, null, '{}'::jsonb);
    v_count := v_count + 1;
  end loop;
  update integrations.instagram_connections set purge_signin = true, signin_user_hash = null, status = case when status = 'pending' then 'disconnected' else status end
   where signin_user_hash = p_user_hash and (p_issued_at is null or signin_at <= p_issued_at + interval '1 minute');
  return jsonb_build_object('connections', v_count);
end;
$$;

-- what must still be deleted from the secret store: the database only says WHAT; the server deletes, says so, and asks again until it is done
create function public.scheduler_instagram_purges(p_limit integer default 20) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
begin
  perform app.instagram_scheduler_gate();
  if p_limit is null or p_limit not between 1 and 100 then
    perform app.instagram_error('invalid');
  end if;
  update integrations.instagram_connections set purge_signin = true, status = case when status = 'pending' then 'disconnected' else status end
   where signin_at is not null and signin_at <= app.outbox_now() - interval '1 hour' and not purge_signin;
  return coalesce((select jsonb_agg(jsonb_build_object('tenant_id', x.tenant_id, 'token', x.purge_token, 'signin', x.purge_signin, 'signin_at', x.signin_at) order by x.updated_at, x.tenant_id)
                     from (select c.* from integrations.instagram_connections c where c.purge_token or c.purge_signin order by c.updated_at, c.tenant_id limit p_limit) x), '[]'::jsonb);
end;
$$;

create function public.scheduler_instagram_purged(p_tenant_id uuid, p_token boolean, p_signin boolean, p_signin_at timestamptz default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
begin
  perform app.instagram_scheduler_gate();
  if p_tenant_id is null or p_token is null or p_signin is null then
    perform app.instagram_error('invalid');
  end if;
  if p_token then
    update integrations.instagram_connections set purge_token = false where tenant_id = p_tenant_id;
  end if;
  if p_signin then
    update integrations.instagram_connections
       set purge_signin = false, signin_at = null, signin_by = null, signin_user_hash = null, status = case when status = 'pending' then 'disconnected' else status end
     where tenant_id = p_tenant_id and signin_at is not distinct from p_signin_at;
  end if;
  return jsonb_build_object('done', true);
end;
$$;

-- connected accounts not looked at for a day (each is marked looked at)
create function public.scheduler_instagram_checks_due(p_limit integer default 5) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
begin
  perform app.instagram_scheduler_gate();
  if p_limit is null or p_limit not between 1 and 50 then
    perform app.instagram_error('invalid');
  end if;
  return coalesce((
    with due as (
      select c.id from integrations.instagram_connections c
       where c.status = 'connected' and (c.checked_at is null or c.checked_at < app.outbox_now() - interval '1 day')
       order by c.checked_at nulls first, c.id limit p_limit for update skip locked
    ), marked as (
      update integrations.instagram_connections c set checked_at = app.outbox_now() from due where c.id = due.id returning c.tenant_id, c.ig_id, c.page_id
    )
    select jsonb_agg(jsonb_build_object('tenant_id', m.tenant_id, 'ig_id', m.ig_id, 'page_id', m.page_id)) from marked m), '[]'::jsonb);
end;
$$;

do $$
declare
  f text;
begin
  foreach f in array array[
    'public.scheduler_meta_page_uses(uuid, text)', 'public.instagram_status(uuid)', 'public.instagram_connect_start(uuid)', 'public.instagram_disconnect(uuid)',
    'public.scheduler_instagram_state_use(uuid, uuid, uuid)', 'public.scheduler_instagram_connection(uuid)', 'public.scheduler_instagram_authorized(uuid, uuid, text, uuid)',
    'public.scheduler_instagram_free(uuid, text, text)', 'public.scheduler_instagram_claim(uuid, uuid, text, text, text)', 'public.scheduler_instagram_flag(uuid, text, text)',
    'public.scheduler_instagram_removed(text, timestamptz)', 'public.scheduler_instagram_delete_data(text, timestamptz)', 'public.scheduler_instagram_purges(integer)',
    'public.scheduler_instagram_purged(uuid, boolean, boolean, timestamptz)', 'public.scheduler_instagram_checks_due(integer)'] loop
    execute format('revoke all on function %s from public, anon', f);
    execute format('grant execute on function %s to authenticated', f);
  end loop;
end $$;
