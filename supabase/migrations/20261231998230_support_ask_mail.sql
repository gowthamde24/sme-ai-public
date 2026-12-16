-- 16 Dec 2026 (owner: everything before launch; the spec of the support-access flow says the Owner gets an e-mail too): when support asks to look at a workspace that turned "Require my OK" on, the worker e-mails the
-- workspace's confirmed Owner address(es) ONCE: who asks (Stack19 support), why (the staff reason, already checked clean), and where to say Allow or Not now. Nothing else is in the mail.
--   * admin.access_requests.mailed_at: when the Owner was mailed (null until then).
--   * public.scheduler_support_asks_due(limit): the worker only; open, not yet mailed, not ended requests made in the last 24 hours, with the workspace name and its Owners' confirmed addresses.
--   * public.scheduler_support_ask_mark(request): the worker only; stamps mailed_at (once).
-- Additive. Way back: drop the two functions and the column.

alter table admin.access_requests add column mailed_at timestamptz;
comment on column admin.access_requests.mailed_at is 'SAFE: a timestamp: when the shop owner was e-mailed about this request.';

create function public.scheduler_support_asks_due(p_limit integer default 20) returns jsonb language plpgsql stable security definer set search_path = '' as
$$
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.workspace_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 100 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  return coalesce((
    select jsonb_agg(row_to_json(d)::jsonb)
      from (
        select r.id, r.tenant_id, t.name as tenant_name, r.reason_text as reason, r.created_at as requested_at, r.expires_at,
               coalesce((select jsonb_agg(u.email order by u.email) from public.memberships m join auth.users u on u.id = m.user_id
                          where m.tenant_id = r.tenant_id and m.role = 'owner' and u.email is not null and u.email_confirmed_at is not null), '[]'::jsonb) as emails
          from admin.access_requests r
          join public.tenants t on t.id = r.tenant_id
         where r.state = 'open' and r.mailed_at is null and r.expires_at > now() and r.created_at > now() - interval '24 hours'
         order by r.created_at, r.id
         limit p_limit
      ) d), '[]'::jsonb);
end $$;

create function public.scheduler_support_ask_mark(p_request_id uuid) returns jsonb language plpgsql security definer set search_path = '' as
$$
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.workspace_error('deny');
  end if;
  update admin.access_requests set mailed_at = coalesce(mailed_at, now()) where id = p_request_id and mailed_at is null;
  return jsonb_build_object('marked', found);
end $$;

revoke all on function public.scheduler_support_asks_due(integer), public.scheduler_support_ask_mark(uuid) from public, anon;
grant execute on function public.scheduler_support_asks_due(integer), public.scheduler_support_ask_mark(uuid) to authenticated;
