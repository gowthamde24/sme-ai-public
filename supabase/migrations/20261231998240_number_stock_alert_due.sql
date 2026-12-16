-- 16 Dec 2026: the worker's poll of VoiceLink stock (NUMBER_RENEWAL, off) needs to READ who is waiting before it asks VoiceLink, and to turn a tick off only AFTER the Owner's e-mail went (migration 998220's one-step "take" turned the tick off
-- before the mail, so a failed send would have lost it). Both functions are the worker's only. 998220 is on main and staging only (not production), so its `scheduler_number_stock_alert_take` is dropped here.
--   * public.scheduler_number_stock_alerts_due(kind): the workspaces with the tick ON, each with its name and its Owners' confirmed addresses.
--   * public.scheduler_number_stock_alert_done(tenant, kind): turns that tick off and stamps `told_at` (once).
-- Way back: drop the two functions (the tick stays stored; nobody is told).

drop function public.scheduler_number_stock_alert_take(text);

create function public.scheduler_number_stock_alerts_due(p_kind text, p_limit integer default 50) returns jsonb language plpgsql stable security definer set search_path = '' as
$$
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.workspace_error('deny');
  end if;
  if p_kind is distinct from 'mobile' or p_limit is null or p_limit not between 1 and 200 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  return coalesce((
    select jsonb_agg(row_to_json(d)::jsonb)
      from (
        select a.tenant_id, t.name as tenant_name,
               coalesce((select jsonb_agg(u.email order by u.email) from public.memberships m join auth.users u on u.id = m.user_id
                          where m.tenant_id = a.tenant_id and m.role = 'owner' and u.email is not null and u.email_confirmed_at is not null), '[]'::jsonb) as emails
          from admin.number_stock_alerts a
          join public.tenants t on t.id = a.tenant_id
         where a.kind = p_kind and a.enabled and t.archived_at is null
         order by a.set_at, a.tenant_id
         limit p_limit
      ) d), '[]'::jsonb);
end $$;

create function public.scheduler_number_stock_alert_done(p_tenant_id uuid, p_kind text) returns jsonb language plpgsql security definer set search_path = '' as
$$
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.workspace_error('deny');
  end if;
  if p_kind is distinct from 'mobile' then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  update admin.number_stock_alerts set enabled = false, told_at = now() where tenant_id = p_tenant_id and kind = p_kind and enabled;
  return jsonb_build_object('done', found);
end $$;

revoke all on function public.scheduler_number_stock_alerts_due(text, integer), public.scheduler_number_stock_alert_done(uuid, text) from public, anon;
grant execute on function public.scheduler_number_stock_alerts_due(text, integer), public.scheduler_number_stock_alert_done(uuid, text) to authenticated;
