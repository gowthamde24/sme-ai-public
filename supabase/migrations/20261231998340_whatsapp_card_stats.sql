-- The Connectors card for WhatsApp counted only lead_arrivals (forms, e-mail, imports, click-to-WhatsApp). An ordinary inbound WhatsApp chat makes a lead and an ENQUIRY (channel whatsapp), never an arrival
-- (20261224130000: "a WhatsApp customer's messages are enquiries, never arrivals"), so the card said "Connected, no leads yet" while Leads showed the lead. The stats now count a WhatsApp lead once if it has
-- either an arrival tagged whatsapp or a WhatsApp enquiry; test leads stay out as before. Full copy of the live function with ONE change (the 'whatsapp' entry of by_tag). Additive: no table changes.
create or replace function public.lead_source_cards_stats(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_by_tag jsonb;
  v_wa     jsonb;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  v_by_tag := coalesce((
      select jsonb_object_agg(t.source_tag, jsonb_build_object('received_7d', t.n7, 'last_at', t.last_at, 'total', t.total))
        from (select a.source_tag, count(*) filter (where a.received_at > now() - interval '7 days')::int as n7, max(a.received_at) as last_at, count(*)::int as total
                from public.lead_arrivals a where a.tenant_id = p_tenant_id and not exists (select 1 from public.leads tl where tl.tenant_id = a.tenant_id and tl.id = a.lead_id and tl.is_test) group by a.source_tag) t), '{}'::jsonb);
  -- WhatsApp: the leads that arrived by the tag OR wrote on WhatsApp (an enquiry), each lead counted once
  select jsonb_build_object('received_7d', count(distinct x.lead_id) filter (where x.at > now() - interval '7 days')::int, 'last_at', max(x.at), 'total', count(distinct x.lead_id)::int)
    into v_wa
    from (select a.lead_id, a.received_at as at from public.lead_arrivals a where a.tenant_id = p_tenant_id and a.source_tag = 'whatsapp'
          union all
          select e.lead_id, e.received_at as at from public.enquiries e where e.tenant_id = p_tenant_id and e.channel = 'whatsapp' and e.lead_id is not null) x
   where not exists (select 1 from public.leads tl where tl.tenant_id = p_tenant_id and tl.id = x.lead_id and tl.is_test);
  if coalesce((v_wa ->> 'total')::int, 0) > 0 then
    v_by_tag := v_by_tag || jsonb_build_object('whatsapp', v_wa);
  end if;
  return jsonb_build_object(
    'by_tag', v_by_tag,
    'whatsapp', (select jsonb_build_object('status', w.status) from integrations.whatsapp_accounts w where w.tenant_id = p_tenant_id),
    'sheets', jsonb_build_object(
      'total', (select count(*) from public.lead_sheet_links l where l.tenant_id = p_tenant_id)::int,
      'needs_attention', (select count(*) from public.lead_sheet_links l where l.tenant_id = p_tenant_id and l.status = 'needs_attention')::int,
      'last_synced_at', (select max(l.last_synced_at) from public.lead_sheet_links l where l.tenant_id = p_tenant_id)),
    'imports', jsonb_build_object(
      'received_7d', coalesce((select sum(i.rows_read) from public.lead_intakes i where i.tenant_id = p_tenant_id and i.created_at > now() - interval '7 days'), 0)::int,
      'last_at', (select max(i.created_at) from public.lead_intakes i where i.tenant_id = p_tenant_id)));
end;
$$;
