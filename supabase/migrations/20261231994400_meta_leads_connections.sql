-- "Connect with Facebook" for Meta lead ads (docs/contracts/meta-lead-ads.md pieces 4 and 5; behind META_LEADS_CONNECT, off by default).
--   * A business connects ONE Facebook Page (first version). ONE active business per Page: a unique index on the Page id.
--   * NO TOKEN IS EVER HERE. The Page token and the short-lived sign-in token are only in the secret store (sme-ws-<workspace>-conn-meta-leads and -meta-leads-signin). The database keeps which Page, its
--     state, a SHA-256 of Meta's app-scoped id of the person who connected (so Meta's "this person removed the app" and "delete this person's data" calls can find the connection) and what must still be
--     deleted from the secret store.
--   * Tying a Page to a business is the SERVER's step only (the registered worker account, after Meta itself listed the Page for the person who signed in): a client that could name a Page id would be able
--     to take another business's Page and with it that Page's leads.
--   * The inbox keeps Meta's ids of a lead that was announced and not yet fetched. No personal data.
-- Every table: outside the public schema, RLS forced, no client privileges; every read and write goes through the SECURITY DEFINER functions.
-- SQLSTATEs: 22023 invalid, 42501 not allowed, SM306 second factor, SM921 not in a state that allows this (a used or expired authorization or sign-in, too many open ones).

create function app.meta_leads_error(p_kind text) returns void
language plpgsql
set search_path = ''
as $$
begin
  case p_kind
    when 'invalid' then raise exception 'invalid input' using errcode = '22023';
    when 'state'   then raise exception 'not in a state that allows this' using errcode = 'SM921';
    else raise exception 'not allowed' using errcode = '42501';
  end case;
end;
$$;
revoke all on function app.meta_leads_error(text) from public, anon, authenticated, service_role;

create function app.meta_leads_scheduler_gate() returns void
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.meta_leads_error('deny');
  end if;
end;
$$;
revoke all on function app.meta_leads_scheduler_gate() from public, anon, authenticated, service_role;

-- ---------------------------------------------------------------------------------------------------------------------------------
-- 1. tables
-- ---------------------------------------------------------------------------------------------------------------------------------
create table integrations.meta_lead_connections (
  id                   uuid primary key default gen_random_uuid(),
  tenant_id            uuid not null unique references public.tenants (id),
  status               text not null default 'pending' check (status in ('pending', 'connected', 'needs_attention', 'disconnected')),
  page_id              text check (page_id ~ '^[0-9]{1,32}$'),
  page_name            text check (page_name is null or (char_length(page_name) between 1 and 200 and app.text_is_clean(page_name))),
  source_id            uuid,
  problem              text check (problem in ('token', 'permission', 'subscription', 'removed')),
  fb_user_hash         text check (fb_user_hash ~ '^[0-9a-f]{64}$'),
  connected_by         uuid,
  connected_at         timestamptz,
  disconnected_at      timestamptz,
  signin_user_hash     text check (signin_user_hash ~ '^[0-9a-f]{64}$'),
  signin_by            uuid,
  signin_at            timestamptz,
  consent_by           uuid,
  consent_at           timestamptz,
  consent_text_version text check (consent_text_version ~ '^[a-z0-9._-]{1,32}$'),
  purge_token          boolean not null default false,
  purge_signin         boolean not null default false,
  checked_at           timestamptz,
  last_lead_at         timestamptz,
  created_at           timestamptz not null default app.outbox_now(),
  updated_at           timestamptz not null default app.outbox_now(),
  check ((status in ('connected', 'needs_attention')) = (page_id is not null)),
  check ((status = 'needs_attention') = (problem is not null)),
  foreign key (tenant_id, source_id) references public.lead_sources (tenant_id, id)
);
-- ONE active business per Page (a Page is held only while connected or needing attention)
create unique index meta_lead_connections_page_idx on integrations.meta_lead_connections (page_id) where page_id is not null;
create index meta_lead_connections_source_idx on integrations.meta_lead_connections (tenant_id, source_id);
comment on table integrations.meta_lead_connections is 'A business''s Facebook Page connection for lead ads (one per business, one business per Page). Never a token. fb_user_hash / signin_user_hash: SHA-256 of Meta''s app-scoped id of the person who signed in.';
comment on column integrations.meta_lead_connections.status is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column integrations.meta_lead_connections.page_id is 'SAFE: Meta''s number of the business''s Page. CLEAN-EXEMPT: digits only';
comment on column integrations.meta_lead_connections.page_name is 'SAFE: the public name of the business''s Facebook Page. Removed on disconnect.';
comment on column integrations.meta_lead_connections.problem is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';

create table integrations.meta_lead_states (
  nonce                uuid primary key default gen_random_uuid(),
  tenant_id            uuid not null references public.tenants (id),
  member_id            uuid not null,
  consent_text_version text check (consent_text_version ~ '^[a-z0-9._-]{1,32}$'),
  expires_at           timestamptz not null,
  used_at              timestamptz,
  created_at           timestamptz not null default app.outbox_now()
);
create index meta_lead_states_tenant_idx on integrations.meta_lead_states (tenant_id, created_at);
comment on table integrations.meta_lead_states is 'The one-time nonce of a Facebook authorization in flight (10 minutes, once), with the consent tick given when it started. No token, no code.';

create table integrations.meta_lead_inbox (
  id              uuid primary key default gen_random_uuid(),
  tenant_id       uuid not null references public.tenants (id),
  page_id         text not null check (page_id ~ '^[0-9]{1,32}$'),
  leadgen_id      text not null check (leadgen_id ~ '^[0-9]{1,30}$'),
  form_id         text check (form_id ~ '^[0-9]{1,30}$'),
  status          text not null default 'waiting' check (status in ('waiting', 'done', 'failed', 'dropped')),
  attempts        smallint not null default 0 check (attempts between 0 and 100),
  next_attempt_at timestamptz not null default app.outbox_now(),
  last_reason     text check (last_reason ~ '^[a-z][a-z_]{1,39}$'),
  received_at     timestamptz not null default app.outbox_now(),
  queued_at       timestamptz not null default app.outbox_now(),
  done_at         timestamptz,
  unique (tenant_id, leadgen_id)
);
create index meta_lead_inbox_due_idx on integrations.meta_lead_inbox (next_attempt_at, received_at) where status = 'waiting';
create index meta_lead_inbox_tenant_idx on integrations.meta_lead_inbox (tenant_id, status);
comment on table integrations.meta_lead_inbox is 'Leads Meta announced (its ids only: Page, lead, form), stored before the webhook is answered, until each is fetched. No personal data. Volume: no audit trigger.';
comment on column integrations.meta_lead_inbox.status is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column integrations.meta_lead_inbox.last_reason is 'SAFE: a closed word. CLEAN-EXEMPT: strict pattern';

do $$
declare
  t text;
begin
  foreach t in array array['integrations.meta_lead_connections', 'integrations.meta_lead_states', 'integrations.meta_lead_inbox'] loop
    execute format('alter table %s enable row level security', t);
    execute format('alter table %s force row level security', t);
    execute format('revoke all on %s from public, anon, authenticated, service_role', t);
    execute format('create trigger %I before update on %s for each row execute function app.forbid_tenant_id_change()', replace(t, '.', '_') || '_forbid_tenant_id_change', t);
  end loop;
end $$;
create trigger meta_lead_connections_set_updated_at before update on integrations.meta_lead_connections for each row execute function app.set_updated_at();

-- ---------------------------------------------------------------------------------------------------------------------------------
-- 2. the state of a connection, as the API reads it (never a token, never a person's id or its hash)
-- ---------------------------------------------------------------------------------------------------------------------------------
create function app.meta_leads_json(p_tenant uuid) returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  select coalesce(
    (select jsonb_build_object(
       'status', c.status, 'page_id', c.page_id, 'page_name', c.page_name, 'problem', c.problem,
       'signin', coalesce(c.signin_at > app.outbox_now() - interval '1 hour' and not c.purge_signin, false), 'signin_at', c.signin_at,
       'connected_at', c.connected_at, 'last_lead_at', c.last_lead_at, 'source_id', c.source_id,
       'source_status', (select s.status from public.lead_sources s where s.tenant_id = c.tenant_id and s.id = c.source_id),
       'waiting', (select count(*) from integrations.meta_lead_inbox i where i.tenant_id = c.tenant_id and i.status = 'waiting'),
       'failed', (select count(*) from integrations.meta_lead_inbox i where i.tenant_id = c.tenant_id and i.status = 'failed'))
       from integrations.meta_lead_connections c where c.tenant_id = p_tenant),
    jsonb_build_object('status', 'not_connected', 'page_id', null, 'page_name', null, 'problem', null, 'signin', false, 'signin_at', null, 'connected_at', null, 'last_lead_at', null,
                       'source_id', null, 'source_status', null, 'waiting', 0, 'failed', 0))
$$;
revoke all on function app.meta_leads_json(uuid) from public, anon, authenticated, service_role;

-- Owner and Admin
create function public.meta_leads_status(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.meta_leads_error('deny');
  end if;
  return app.meta_leads_json(p_tenant_id);
end;
$$;

-- Owner or Admin (the code when they turned the authenticator on): a new authorization in flight, at most 5 open ones. The API signs the nonce into the `state` it sends to Facebook.
create function public.meta_leads_connect_start(p_tenant_id uuid, p_consent_text_version text default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  s integrations.meta_lead_states;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.meta_leads_error('deny');
  end if;
  perform app.require_aal2();
  if p_consent_text_version is not null and p_consent_text_version !~ '^[a-z0-9._-]{1,32}$' then
    perform app.meta_leads_error('invalid');
  end if;
  perform pg_advisory_xact_lock(hashtextextended('meta_leads_state:' || p_tenant_id::text, 0));
  delete from integrations.meta_lead_states x where x.tenant_id = p_tenant_id and x.expires_at < app.outbox_now() - interval '1 day';
  if (select count(*) from integrations.meta_lead_states x where x.tenant_id = p_tenant_id and x.used_at is null and x.expires_at > app.outbox_now()) >= 5 then
    perform app.meta_leads_error('state');
  end if;
  insert into integrations.meta_lead_states (tenant_id, member_id, consent_text_version, expires_at)
  values (p_tenant_id, auth.uid(), p_consent_text_version, app.outbox_now() + interval '10 minutes') returning * into s;
  return jsonb_build_object('nonce', s.nonce, 'member_id', s.member_id, 'expires_at', s.expires_at);
end;
$$;

-- ---------------------------------------------------------------------------------------------------------------------------------
-- 3. the server's side (the registered worker account: the public callback, and the Page choice after Meta listed the Page)
-- ---------------------------------------------------------------------------------------------------------------------------------
create function app.meta_leads_manager(p_tenant uuid, p_member uuid) returns boolean
language sql
stable
security definer
set search_path = ''
as $$ select exists (select 1 from public.memberships m where m.tenant_id = p_tenant and m.user_id = p_member and m.role in ('owner', 'admin')) $$;
revoke all on function app.meta_leads_manager(uuid, uuid) from public, anon, authenticated, service_role;

-- the nonce is used up ONCE, in time, by the business and the person it was made for, who must still be its Owner or an Admin
create function public.scheduler_meta_leads_state_use(p_nonce uuid, p_tenant_id uuid, p_member_id uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
begin
  perform app.meta_leads_scheduler_gate();
  if p_nonce is null or p_tenant_id is null or p_member_id is null then
    perform app.meta_leads_error('invalid');
  end if;
  if not app.meta_leads_manager(p_tenant_id, p_member_id) then
    perform app.meta_leads_error('deny');
  end if;
  update integrations.meta_lead_states set used_at = app.outbox_now()
   where nonce = p_nonce and tenant_id = p_tenant_id and member_id = p_member_id and used_at is null and expires_at > app.outbox_now();
  if not found then
    perform app.meta_leads_error('state');
  end if;
  return jsonb_build_object('used', true);
end;
$$;

create function public.scheduler_meta_leads_connection(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  perform app.meta_leads_scheduler_gate();
  if p_tenant_id is null then
    perform app.meta_leads_error('invalid');
  end if;
  return app.meta_leads_json(p_tenant_id);
end;
$$;

-- Facebook accepted and every permission was given: the sign-in is recorded (its token is in the secret store). A connected Page is not touched.
create function public.scheduler_meta_leads_authorized(p_tenant_id uuid, p_member_id uuid, p_user_hash text, p_nonce uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  s integrations.meta_lead_states;
  v_id uuid;
begin
  perform app.meta_leads_scheduler_gate();
  if p_tenant_id is null or p_member_id is null or p_nonce is null or p_user_hash is null or p_user_hash !~ '^[0-9a-f]{64}$' then
    perform app.meta_leads_error('invalid');
  end if;
  if not app.meta_leads_manager(p_tenant_id, p_member_id) then
    perform app.meta_leads_error('deny');
  end if;
  select * into s from integrations.meta_lead_states x where x.nonce = p_nonce and x.tenant_id = p_tenant_id and x.member_id = p_member_id and x.used_at > app.outbox_now() - interval '10 minutes';
  if not found then
    perform app.meta_leads_error('state');
  end if;
  insert into integrations.meta_lead_connections as c (tenant_id, status, signin_user_hash, signin_by, signin_at, consent_by, consent_at, consent_text_version)
  values (p_tenant_id, 'pending', p_user_hash, p_member_id, app.outbox_now(),
          case when s.consent_text_version is not null then p_member_id end, case when s.consent_text_version is not null then s.created_at end, s.consent_text_version)
  on conflict (tenant_id) do update
     set status = case when c.status = 'disconnected' then 'pending' else c.status end,
         signin_user_hash = excluded.signin_user_hash, signin_by = excluded.signin_by, signin_at = excluded.signin_at, purge_signin = false,
         consent_by = coalesce(excluded.consent_by, c.consent_by), consent_at = coalesce(excluded.consent_at, c.consent_at), consent_text_version = coalesce(excluded.consent_text_version, c.consent_text_version)
  returning c.id into v_id;
  perform app.write_audit_event(p_tenant_id, 'meta_leads.signin', 'meta_lead_connection', v_id, null, null, jsonb_build_object('by', p_member_id));
  return app.meta_leads_json(p_tenant_id);
end;
$$;

-- is this Page free for this business? (asked before the Page is subscribed; the claim below decides for good)
create function public.scheduler_meta_leads_page_free(p_tenant_id uuid, p_page_id text) returns boolean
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
  return not exists (select 1 from integrations.meta_lead_connections c where c.page_id = p_page_id and c.tenant_id <> p_tenant_id);
end;
$$;

-- tie a Page to the business that just signed in. The caller (the API) has seen Meta list this Page for that sign-in. Answers claimed | taken (another business holds it) | disconnect_first (this
-- business holds another Page) | limit. A claim of the Page it already holds renews it and queues its failed leads again.
create function public.scheduler_meta_leads_claim_page(p_tenant_id uuid, p_member_id uuid, p_page_id text, p_page_name text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  c        integrations.meta_lead_connections;
  v_name   text;
  v_source uuid;
  v_hash   text := encode(sha256(convert_to(gen_random_uuid()::text || gen_random_uuid()::text, 'UTF8')), 'hex');
begin
  perform app.meta_leads_scheduler_gate();
  if p_tenant_id is null or p_member_id is null or p_page_id is null or p_page_id !~ '^[0-9]{1,32}$' then
    perform app.meta_leads_error('invalid');
  end if;
  if not app.meta_leads_manager(p_tenant_id, p_member_id) then
    perform app.meta_leads_error('deny');
  end if;
  perform pg_advisory_xact_lock(hashtextextended('meta_leads_page:' || p_page_id, 0));
  select * into c from integrations.meta_lead_connections x where x.tenant_id = p_tenant_id for update;
  if not found or c.signin_at is null or c.signin_at <= app.outbox_now() - interval '1 hour' or c.purge_signin then
    perform app.meta_leads_error('state');
  end if;
  if c.page_id is not null and c.page_id <> p_page_id then
    return jsonb_build_object('result', 'disconnect_first');
  end if;
  if exists (select 1 from integrations.meta_lead_connections x where x.page_id = p_page_id and x.tenant_id <> p_tenant_id) then
    return jsonb_build_object('result', 'taken');
  end if;
  v_name := nullif(left(btrim(regexp_replace(coalesce(p_page_name, ''), '[[:cntrl:][:space:]]+', ' ', 'g')), 80), '');
  if v_name is null or not app.text_is_clean(v_name) then
    v_name := 'Facebook lead ads';
  end if;
  v_name := btrim(v_name);
  -- the lead source behind the card, the reports and the standing rules. Its secret address is made here and never known to anyone: leads reach it only through the inbox below.
  perform pg_advisory_xact_lock(hashtextextended('lead_source:' || p_tenant_id::text, 0));
  update public.lead_sources set status = 'active', label = v_name, updated_at = app.outbox_now()
   where tenant_id = p_tenant_id and id = c.source_id and kind = 'meta_lead_ads' returning id into v_source;
  if v_source is null then
    if (select count(*) from public.lead_sources x where x.tenant_id = p_tenant_id) >= 50 then
      return jsonb_build_object('result', 'limit');
    end if;
    insert into public.lead_sources (id, tenant_id, kind, tag, label, token_hash, token_hint, created_by)
    values (gen_random_uuid(), p_tenant_id, 'meta_lead_ads', 'meta_lead_ads', v_name, v_hash, right(v_hash, 4), p_member_id) returning id into v_source;
  end if;
  if c.consent_at is not null then   -- the owner's tick given when this connection was started: who, when, which wording
    update public.lead_sources set consent_confirmed_by = c.consent_by, consent_confirmed_at = c.consent_at, consent_text_version = c.consent_text_version where tenant_id = p_tenant_id and id = v_source;
  end if;
  update integrations.meta_lead_connections
     set status = 'connected', page_id = p_page_id, page_name = v_name, source_id = v_source, problem = null, fb_user_hash = c.signin_user_hash, connected_by = p_member_id,
         connected_at = app.outbox_now(), disconnected_at = null, purge_token = false, purge_signin = true, checked_at = app.outbox_now()   -- the sign-in token has done its work
   where tenant_id = p_tenant_id;
  update integrations.meta_lead_inbox set status = 'waiting', attempts = 0, next_attempt_at = app.outbox_now(), queued_at = app.outbox_now(), last_reason = null
   where tenant_id = p_tenant_id and page_id = p_page_id and status in ('waiting', 'failed');
  update integrations.meta_lead_inbox set status = 'dropped', last_reason = 'disconnected' where tenant_id = p_tenant_id and page_id <> p_page_id and status in ('waiting', 'failed');
  perform app.write_audit_event(p_tenant_id, 'meta_leads.connect', 'meta_lead_connection', c.id, null, null, jsonb_build_object('by', p_member_id));
  return jsonb_build_object('result', 'claimed', 'source_id', v_source);
exception when unique_violation then
  return jsonb_build_object('result', 'taken');
end;
$$;

-- the Page's connection stopped working: the owner is asked to connect again (never over "the person removed the app")
create function public.scheduler_meta_leads_flag(p_tenant_id uuid, p_page_id text, p_problem text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_id uuid;
begin
  perform app.meta_leads_scheduler_gate();
  if p_tenant_id is null or p_page_id is null or p_problem is null or p_problem not in ('token', 'permission', 'subscription') then
    perform app.meta_leads_error('invalid');
  end if;
  update integrations.meta_lead_connections set status = 'needs_attention', problem = p_problem
   where tenant_id = p_tenant_id and page_id = p_page_id and status = 'connected' returning id into v_id;
  if v_id is not null then
    perform app.write_audit_event(p_tenant_id, 'meta_leads.needs_attention', 'meta_lead_connection', v_id, null, null, jsonb_build_object('problem', p_problem));
  end if;
  return jsonb_build_object('flagged', v_id is not null);
end;
$$;

-- ---------------------------------------------------------------------------------------------------------------------------------
-- 4. what must still be deleted from the secret store. The database only says WHAT; the server deletes and then says so, and the worker tries again until it is done.
-- ---------------------------------------------------------------------------------------------------------------------------------
create function public.scheduler_meta_leads_purges(p_limit integer default 20) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
begin
  perform app.meta_leads_scheduler_gate();
  if p_limit is null or p_limit not between 1 and 100 then
    perform app.meta_leads_error('invalid');
  end if;
  -- a sign-in token is kept at most an hour; a business that never chose a Page is not connected
  update integrations.meta_lead_connections set purge_signin = true, status = case when status = 'pending' then 'disconnected' else status end
   where signin_at is not null and signin_at <= app.outbox_now() - interval '1 hour' and not purge_signin;
  return coalesce((select jsonb_agg(jsonb_build_object('tenant_id', x.tenant_id, 'token', x.purge_token, 'signin', x.purge_signin, 'signin_at', x.signin_at) order by x.updated_at, x.tenant_id)
                     from (select c.* from integrations.meta_lead_connections c where c.purge_token or c.purge_signin order by c.updated_at, c.tenant_id limit p_limit) x), '[]'::jsonb);
end;
$$;

-- p_signin_at: the sign-in that was deleted. A NEWER sign-in recorded in between is not forgotten.
create function public.scheduler_meta_leads_purged(p_tenant_id uuid, p_token boolean, p_signin boolean, p_signin_at timestamptz default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
begin
  perform app.meta_leads_scheduler_gate();
  if p_tenant_id is null or p_token is null or p_signin is null then
    perform app.meta_leads_error('invalid');
  end if;
  if p_token then
    update integrations.meta_lead_connections set purge_token = false where tenant_id = p_tenant_id;
  end if;
  if p_signin then
    update integrations.meta_lead_connections
       set purge_signin = false, signin_at = null, signin_by = null, signin_user_hash = null, consent_by = null, consent_at = null, consent_text_version = null,
           status = case when status = 'pending' then 'disconnected' else status end
     where tenant_id = p_tenant_id and signin_at is not distinct from p_signin_at;
  end if;
  return jsonb_build_object('done', true);
end;
$$;

do $$
declare
  f text;
begin
  foreach f in array array[
    'public.meta_leads_status(uuid)', 'public.meta_leads_connect_start(uuid, text)', 'public.scheduler_meta_leads_state_use(uuid, uuid, uuid)', 'public.scheduler_meta_leads_connection(uuid)',
    'public.scheduler_meta_leads_authorized(uuid, uuid, text, uuid)', 'public.scheduler_meta_leads_page_free(uuid, text)', 'public.scheduler_meta_leads_claim_page(uuid, uuid, text, text)',
    'public.scheduler_meta_leads_flag(uuid, text, text)', 'public.scheduler_meta_leads_purges(integer)', 'public.scheduler_meta_leads_purged(uuid, boolean, boolean, timestamptz)'] loop
    execute format('revoke all on function %s from public, anon', f);
    execute format('grant execute on function %s to authenticated', f);
  end loop;
end $$;
