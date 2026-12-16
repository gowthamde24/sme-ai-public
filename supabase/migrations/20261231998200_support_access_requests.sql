-- 16 Dec 2026 (owner: everything before launch; C2 built Settings, Privacy, "Support visits"): when a workspace has "Require my OK before support views my account" ON and support needs to look, support
-- could only be refused (SM945) and the Owner was never told. Now support makes a REQUEST (a short reason), the Owner sees it as a Today item "Stack19 support asks to look at your account" and on the Support
-- visits screen, and says Allow (the existing 30-minute approval, the same row support_access_approve writes) or Not now. Everything is in the staff log and the workspace's own activity log.
--   * admin.access_requests: one row per request (workspace, the staff member, the reason, state, when it ends); at most ONE open request per workspace; an open request ends by itself after 24 hours.
--   * public.admin_access_request(tenant, reason): staff (owner, support); only when the workspace asked to be asked; asking again while one is open answers the open one.
--   * public.support_access_requests(tenant): the Owner's open requests.  public.support_access_decide(tenant, request, allow): the Owner says yes (30 minutes, as before) or no.
--   * app.today_support_asks: the Today "Needs you" item for the Owner (patched into today_summary after the credits_low item).
-- Additive. Way back: drop the three functions, app.today_support_asks (after restoring today_summary) and admin.access_requests.

create table admin.access_requests (
  id           uuid primary key default gen_random_uuid(),
  tenant_id    uuid not null references public.tenants (id) on delete restrict,
  staff_id     uuid not null,
  reason_text  text not null check (char_length(reason_text) between 3 and 300 and app.text_is_clean(reason_text)),
  state        text not null default 'open' check (state in ('open', 'allowed', 'declined')),
  created_at   timestamptz not null default now(),
  expires_at   timestamptz not null default now() + interval '24 hours',
  decided_by   uuid,
  decided_at   timestamptz,
  check ((state = 'open') = (decided_at is null))
);
create unique index access_requests_one_open on admin.access_requests (tenant_id) where state = 'open';
comment on table admin.access_requests is 'Support asks the shop owner for a visit (when the workspace turned Require my OK on). A staff reason in plain words; no customer data.';
comment on column admin.access_requests.reason_text is 'SAFE: a reason typed by staff (checked by app.text_is_clean). CLEAN-EXEMPT: length CHECK and text check';
comment on column admin.access_requests.state is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column admin.access_requests.staff_id is 'SAFE: the staff user. CLEAN-EXEMPT: a uuid';
comment on column admin.access_requests.decided_by is 'SAFE: the shop owner who decided. CLEAN-EXEMPT: a uuid';
alter table admin.access_requests enable row level security;
alter table admin.access_requests force row level security;
revoke all on admin.access_requests from public, anon, authenticated, service_role;

-- support asks (staff side)
create function public.admin_access_request(p_tenant_id uuid, p_reason_text text) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_text  text := nullif(btrim(coalesce(p_reason_text, '')), '');
  v_row   admin.access_requests;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_tenant_id is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  if v_text is null or char_length(v_text) not between 3 and 300 or not app.text_is_clean(v_text) then
    raise exception 'a reason is required' using errcode = 'SM946';
  end if;
  if not exists (select 1 from public.tenants t where t.id = p_tenant_id and t.archived_at is null) then
    raise exception 'not found' using errcode = '23503';
  end if;
  if not coalesce((select s.require_ok from admin.tenant_support_settings s where s.tenant_id = p_tenant_id), false) then
    return jsonb_build_object('requested', false, 'reason', 'not_required');   -- the workspace never asked to be asked: open it with a reason as usual
  end if;
  -- an open request that ran out is closed first (its row stays as the record)
  update admin.access_requests set state = 'declined', decided_at = expires_at where tenant_id = p_tenant_id and state = 'open' and expires_at <= now();
  select * into v_row from admin.access_requests r where r.tenant_id = p_tenant_id and r.state = 'open';
  if not found then
    insert into admin.access_requests (tenant_id, staff_id, reason_text) values (p_tenant_id, v_staff.user_id, v_text) returning * into v_row;
    perform admin.log(v_staff.user_id, 'access', p_tenant_id, 'profile', 'other', v_text, 'business', p_tenant_id::text, false);   -- in the staff log; NOT customer-visible as a "viewed" line: the Owner sees the ask itself (the activity-log event below)
    perform app.write_audit_event(p_tenant_id, 'support_access.requested', 'workspace', p_tenant_id, null, null);
  end if;
  return jsonb_build_object('requested', true, 'id', v_row.id, 'state', v_row.state, 'created_at', v_row.created_at, 'expires_at', v_row.expires_at);
end $$;

-- the shop owner's side
create function public.support_access_requests(p_tenant_id uuid) returns jsonb language plpgsql stable security definer set search_path = '' as
$$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform app.workspace_error('deny');
  end if;
  return jsonb_build_object('items', coalesce((select jsonb_agg(jsonb_build_object('id', r.id, 'reason', r.reason_text, 'requested_at', r.created_at, 'expires_at', r.expires_at) order by r.created_at desc)
                                                 from admin.access_requests r where r.tenant_id = p_tenant_id and r.state = 'open' and r.expires_at > now()), '[]'::jsonb));
end $$;

create function public.support_access_decide(p_tenant_id uuid, p_request_id uuid, p_allow boolean) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_row admin.access_requests;
begin
  if auth.uid() is null or p_tenant_id is null or p_request_id is null or p_allow is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform app.workspace_error('deny');
  end if;
  update admin.access_requests set state = case when p_allow then 'allowed' else 'declined' end, decided_by = auth.uid(), decided_at = now()
   where id = p_request_id and tenant_id = p_tenant_id and state = 'open' and expires_at > now() returning * into v_row;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  if p_allow then
    insert into admin.access_approvals (tenant_id, approved_by, expires_at) values (p_tenant_id, auth.uid(), now() + interval '30 minutes');   -- the same approval support_access_approve writes
  end if;
  perform app.write_audit_event(p_tenant_id, case when p_allow then 'support_access.approved' else 'support_access.declined' end, 'workspace', p_tenant_id, null, null);
  return public.support_access_get(p_tenant_id) || jsonb_build_object('decided', case when p_allow then 'allowed' else 'declined' end);
end $$;

revoke all on function public.admin_access_request(uuid, text), public.support_access_requests(uuid), public.support_access_decide(uuid, uuid, boolean) from public, anon;
grant execute on function public.admin_access_request(uuid, text), public.support_access_requests(uuid), public.support_access_decide(uuid, uuid, boolean) to authenticated;

-- Today, "Needs you": for the Owner while a request is open
create function app.today_support_asks(p_tenant uuid) returns table (id uuid, at timestamptz)
language sql stable security definer set search_path = ''
as $$
  select r.id, r.created_at from admin.access_requests r
   where auth.uid() is not null and app.has_tenant_role(p_tenant, array['owner']::public.app_role[])
     and r.tenant_id = p_tenant and r.state = 'open' and r.expires_at > now()
$$;
revoke all on function app.today_support_asks(uuid) from public;
grant execute on function app.today_support_asks(uuid) to authenticated;   -- today_summary runs as the caller; this answers the caller's own workspace and only for its Owner

do $patch$
declare
  v_def    text := pg_get_functiondef('public.today_summary(uuid)'::regprocedure);
  v_marker constant text := E'      from app.today_credits_low(p_tenant_id) cl\n     where v_decider\n';
  v_new    text;
begin
  if position(v_marker in v_def) = 0 then
    raise exception 'needs-you: the Today function is not the one this migration expects';
  end if;
  v_new := replace(v_def, v_marker, v_marker
    || E'    union all\n'
    || E'    select ''support_asks'', sa.id, ''Stack19 support''::text, null::text, ''followup_desk'', ''''::text, null::bigint, sa.at, ''support_access'', p_tenant_id\n'
    || E'      from app.today_support_asks(p_tenant_id) sa\n'
    || E'     where v_decider\n');
  execute v_new;
end
$patch$;
