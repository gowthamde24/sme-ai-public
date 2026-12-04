-- What happened to the leads a "Fetch recent leads" press queued (3 Dec 2026; docs/contracts/meta-lead-ads.md): the press answers how many were QUEUED; the worker then reads each and stores it or drops it (no phone or e-mail,
-- unreadable, Meta refused). Without this a '1 new' that ends as a drop looked like a success. Owner or Admin of the business; numbers only; the fetched leads of the last 24 hours. Additive: one function.
create function public.meta_leads_fetch_outcome(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.meta_leads_error('deny');
  end if;
  return (
    select jsonb_build_object(
      'queued', count(*),
      'pending', count(*) filter (where i.status = 'waiting'),
      'stored', count(*) filter (where i.status = 'done'),
      'skipped', jsonb_build_object(
        'no_contact', count(*) filter (where i.status in ('dropped', 'failed') and i.last_reason = 'no_contact'),
        'invalid', count(*) filter (where i.status in ('dropped', 'failed') and i.last_reason = 'invalid'),
        'other', count(*) filter (where i.status in ('dropped', 'failed') and coalesce(i.last_reason, '') not in ('no_contact', 'invalid'))))
      from integrations.meta_lead_inbox i
     where i.tenant_id = p_tenant_id and i.fetched and i.queued_at >= app.outbox_now() - interval '24 hours');
end;
$$;
revoke all on function public.meta_leads_fetch_outcome(uuid) from public, anon;
grant execute on function public.meta_leads_fetch_outcome(uuid) to authenticated;
