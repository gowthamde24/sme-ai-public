-- A purchase alone never allows an automatic call (owner, 30 Nov 2026). It replaces the 19 Nov rule (migration 20261231984600) that took an order of the last 30 days as the person's request.
-- The other grounds are unchanged: a written or digital enquiry of the last 7 days (an application: 3 months, decided by the gate from the enquiry's age) or a registered consent id.
create or replace function app.call_back_proof(p_tenant uuid, p_contact uuid, p_days integer default 7) returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  select jsonb_strip_nulls(to_jsonb(x) - 'ord') from (
    select p.lead_id, p.source, p.at, p.ref, 1 as ord from (
      -- an arrival through a live written/digital source (first or again), not a list
      select a.lead_id, a.source_tag as source, a.received_at as at, null::uuid as ref
        from public.lead_arrivals a
       where a.tenant_id = p_tenant and a.contact_id = p_contact and a.kind in ('first', 'again')
         and a.source_tag in ('website_form', 'meta_lead_ads', 'google_ads', 'indiamart', 'justdial', '99acres', 'magicbricks', 'housing', 'sulekha', 'tradeindia', 'email_forward', 'click_to_whatsapp')
      union all
      -- a lead made before arrivals were kept, from the same sources (never an import, never the owner's own entry, never a prospect)
      select l.id, l.source, l.created_at, null::uuid
        from public.leads l
       where l.tenant_id = p_tenant and l.contact_id = p_contact
         and l.source in ('website_form', 'meta_lead_ads', 'google_ads', 'indiamart', 'justdial', '99acres', 'magicbricks', 'housing', 'sulekha', 'tradeindia', 'email_forward', 'click_to_whatsapp')
      union all
      -- a WhatsApp message the person sent (written, verifiable)
      select e.lead_id, 'whatsapp', e.received_at, null::uuid
        from public.enquiries e
       where e.tenant_id = p_tenant and e.contact_id = p_contact and e.channel = 'whatsapp' and e.lead_id is not null
    ) p
    where p.lead_id is not null
      and p.at > app.outbox_now() - make_interval(days => least(greatest(coalesce(p_days, 7), 1), 7))
    order by p.at desc
    limit 1
  ) x
$$;
revoke all on function app.call_back_proof(uuid, uuid, integer) from public, anon, authenticated, service_role;

-- Who counts as a Lead Finder PROSPECT is not part of this decision (it governs written messages too): somebody who has bought is still not a stranger, exactly as before.
create function app.contact_bought_lately(p_tenant uuid, p_contact uuid) returns boolean
language sql stable security definer set search_path = '' as
$$
  select exists (
    select 1 from public.orders o join public.leads l on l.tenant_id = o.tenant_id and l.id = o.lead_id
     where o.tenant_id = p_tenant and l.contact_id = p_contact and o.state in ('advance_paid', 'in_preparation', 'dispatched', 'delivered', 'closed_paid')
       and o.updated_at > app.outbox_now() - interval '30 days')
$$;
revoke all on function app.contact_bought_lately(uuid, uuid) from public, anon, authenticated, service_role;

create or replace function app.contact_is_prospect(p_tenant uuid, p_contact uuid) returns boolean
language sql stable security definer set search_path = '' as
$$
  select exists (
           select 1
             from public.prospects z
             join public.contacts c on c.tenant_id = z.tenant_id and c.id = p_contact
            where z.tenant_id = p_tenant
              and (exists (select 1 from public.leads l where l.tenant_id = z.tenant_id and l.id = z.lead_id and l.contact_id = p_contact)
                   or (app.phone_tail(z.phone_key) <> '' and app.phone_tail(z.phone_key) = app.phone_tail(c.phone))))
     and app.call_back_proof(p_tenant, p_contact, 30) is null
     and not app.contact_bought_lately(p_tenant, p_contact)
$$;

create or replace function app.prospect_number_blocked(p_tenant uuid, p_number text) returns boolean
language sql stable security definer set search_path = '' as
$$
  select app.phone_tail(p_number) <> ''
     and exists (select 1 from public.prospects z where z.tenant_id = p_tenant and app.phone_tail(z.phone_key) = app.phone_tail(p_number))
     and not exists (select 1 from public.contacts c where c.tenant_id = p_tenant and app.phone_tail(c.phone) = app.phone_tail(p_number)
                       and (app.call_back_proof(p_tenant, c.id, 30) is not null or app.contact_bought_lately(p_tenant, c.id)))
$$;

-- ------------------------------------------------------------------------------------------------------------------------------ the usage statement the Owner accepts follows the rule
-- Its wording named people who "bought from me". The new wording has a new version label; only an acceptance of the CURRENT version counts, so the Owner reads and accepts it again.
create function app.number_usage_ack_version() returns text language sql immutable set search_path = '' as
$$ select '2026-11-30'::text $$;
revoke all on function app.number_usage_ack_version() from public, anon, authenticated, service_role;

create or replace function public.number_usage_ack_accept(p_tenant_id uuid, p_version text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare r telephony.number_usage_acks;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  perform app.require_aal2();
  if p_version is distinct from app.number_usage_ack_version() then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  insert into telephony.number_usage_acks (tenant_id, accepted_by, version) values (p_tenant_id, auth.uid(), p_version)
  on conflict (tenant_id) do update set version = excluded.version, accepted_by = excluded.accepted_by, accepted_at = now()
  returning * into r;
  return jsonb_build_object('accepted', true, 'accepted_at', r.accepted_at, 'version', r.version);
end $$;

create or replace function public.number_usage_ack_get(p_tenant_id uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as
$$
declare r telephony.number_usage_acks;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  select * into r from telephony.number_usage_acks a where a.tenant_id = p_tenant_id and a.version = app.number_usage_ack_version();
  return case when r.tenant_id is null then jsonb_build_object('accepted', false) else jsonb_build_object('accepted', true, 'accepted_at', r.accepted_at, 'version', r.version) end;
end $$;

do $do$
declare
  v_old constant text := 'select 1 from telephony.number_usage_acks a where a.tenant_id = p_tenant_id';
  v_f record;
  v_done int := 0;
begin
  for v_f in select p.oid from pg_proc p join pg_namespace n on n.oid = p.pronamespace
              where n.nspname in ('public', 'app') and position($q$'usage_ack', exists (select 1 from telephony.number_usage_acks a where a.tenant_id = p_tenant_id)$q$ in p.prosrc) > 0
  loop
    execute replace(pg_get_functiondef(v_f.oid), v_old, v_old || ' and a.version = app.number_usage_ack_version()');
    v_done := v_done + 1;
  end loop;
  if v_done <> 1 then
    raise exception 'the usage statement is read in % call-facts functions, expected 1', v_done;
  end if;
end $do$;
