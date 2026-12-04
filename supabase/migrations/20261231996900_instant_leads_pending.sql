-- Instant leads summary: leads Meta announced that are still being read (3 Dec 2026; docs/contracts/instant-leads.md). The New leads chip says "+1 on the way" while a lead is queued but not yet stored:
-- the same count as the Facebook card's `pending_count` (status 'waiting' in the Meta inbox), here for every role that may read the summary (Owner, Admin, Sales), as one number and no personal data.
-- Additive: the function gets one more key, `pending` {meta_ads: n}; nothing else in its answer changes.
create or replace function public.instant_leads_summary(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  perform app.instant_may_read(p_tenant_id);
  return jsonb_build_object(
    'sources', (
      select coalesce(jsonb_object_agg(s.source, jsonb_build_object('count_7d', s.week, 'count_total', s.total, 'last_at', s.last_at)), '{}'::jsonb)
        from (select a.source, count(*) filter (where a.received_at > app.outbox_now() - interval '7 days') as week, count(*) as total, max(a.received_at) as last_at
                from app.instant_arrivals(p_tenant_id) a group by a.source) s),
    'queue', (select jsonb_build_object('waiting_first_call', count(*) filter (where r.attempts = 0), 'needs_retry', count(*) filter (where r.attempts > 0)) from app.instant_queue_rows(p_tenant_id) r),
    'pending', jsonb_build_object('meta_ads', (select count(*) from integrations.meta_lead_inbox i where i.tenant_id = p_tenant_id and i.status = 'waiting')),
    'rule_on', exists (select 1 from public.outreach_rules r where r.tenant_id = p_tenant_id and r.active));
end $$;
