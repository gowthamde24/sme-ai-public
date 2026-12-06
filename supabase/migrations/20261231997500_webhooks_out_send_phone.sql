-- Outbound webhooks (5 Dec 2026): the person's PHONE NUMBER is left out of a webhook unless the business opts in per endpoint (send_phone, default false), like the transcript (legal research decision 9).
-- A new column on the endpoint, a fourth argument on the person builder and a sixth on the data builder (both default true, so the CRM push, which calls the data builder with five arguments, keeps its phone numbers: it writes to the business's OWN CRM).
-- The claim function passes the endpoint's choice; the create and update functions take it (default false and null = unchanged). An endpoint that exists today stops receiving numbers until its owner ticks the box. Additive except for that.
alter table public.webhook_endpoints add column send_phone boolean not null default false;
comment on column public.webhook_endpoints.send_phone is 'SAFE: whether the person''s telephone number is included in the events sent to this address (the owner''s choice, default no). CLEAN-EXEMPT: boolean';

drop function app.webhook_data(text, text, uuid, uuid, boolean);
drop function app.webhook_person(uuid, uuid, uuid);
create function app.webhook_person(p_tenant uuid, p_lead uuid, p_contact uuid, p_phone boolean default true) returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  select case when l.id is null and c.id is null then null else jsonb_build_object('lead_id', l.id, 'contact_id', c.id, 'name', c.full_name, 'phone', case when p_phone then c.phone end, 'email', c.email) end
    from (select 1) one
    left join public.leads l on l.tenant_id = p_tenant and l.id = p_lead
    left join public.contacts c on c.tenant_id = p_tenant and c.id = coalesce(l.contact_id, p_contact)
$$;
revoke all on function app.webhook_person(uuid, uuid, uuid, boolean) from public;
create function app.webhook_data(p_event text, p_kind text, p_subject uuid, p_tenant uuid, p_transcript boolean, p_phone boolean default true) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  c public.phone_calls;
  l public.leads;
  m integrations.missed_calls;
  o public.outcomes;
begin
  if p_kind = 'test' then
    return jsonb_build_object('message', 'This is a test event from Stack19.');
  elsif p_kind = 'phone_call' then
    select * into c from public.phone_calls x where x.tenant_id = p_tenant and x.id = p_subject;
    if not found then
      return jsonb_build_object('gone', true);
    end if;
    return jsonb_build_object('call', jsonb_build_object('id', c.id, 'direction', c.direction, 'state', c.state, 'outcome', c.outcome, 'category', c.category, 'summary', c.summary,
                                'language', c.language, 'purpose', c.purpose, 'duration_seconds', c.duration_s, 'cost_paise', c.cost_paise, 'captured', c.captured, 'callback_at', c.callback_at,
                                'answered_at', c.answered_at, 'ended_at', c.ended_at, 'simulated', c.simulated, 'sandbox', c.sandbox,
                                'transcript', case when p_transcript then c.transcript end),
                              'lead', app.webhook_person(p_tenant, c.lead_id, c.contact_id, p_phone));
  elsif p_kind = 'missed_call' then
    select * into m from integrations.missed_calls x where x.tenant_id = p_tenant and x.id = p_subject;
    if not found then
      return jsonb_build_object('gone', true);
    end if;
    -- a caller who is a contact is the lead's own person; anyone else is only the last four digits
    return jsonb_build_object('call', jsonb_build_object('id', m.id, 'direction', 'inbound', 'state', 'missed', 'received_at', m.received_at, 'caller_last4', m.caller_last4, 'replied', m.outcome = 'replied'),
                              'lead', app.webhook_person(p_tenant, m.lead_id, m.contact_id, p_phone));
  elsif p_kind = 'lead' then
    select * into l from public.leads x where x.tenant_id = p_tenant and x.id = p_subject;
    if not found then
      return jsonb_build_object('gone', true);
    end if;
    return jsonb_build_object('lead', jsonb_build_object('id', l.id, 'status', l.status, 'source', l.source, 'created_at', l.created_at, 'updated_at', l.updated_at, 'archived', l.archived_at is not null,
                                'is_test', l.is_test, 'contact', app.webhook_person(p_tenant, l.id, null, p_phone)));
  elsif p_kind = 'outcome' then
    select * into o from public.outcomes x where x.tenant_id = p_tenant and x.id = p_subject;
    if not found then
      return jsonb_build_object('gone', true);
    end if;
    return jsonb_build_object('outcome', jsonb_build_object('id', o.id, 'kind', o.kind, 'source_id', o.source_id, 'outcome', o.outcome, 'category', o.category, 'reason', o.reason,
                                'occurred_at', o.occurred_at, 'corrected', o.corrected_at is not null),
                              'lead', app.webhook_person(p_tenant, o.lead_id, o.contact_id, p_phone));
  end if;
  return jsonb_build_object('gone', true);
end;
$$;
revoke all on function app.webhook_data(text, text, uuid, uuid, boolean, boolean) from public;
create or replace function app.webhook_endpoint_json(e public.webhook_endpoints) returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  select jsonb_build_object('id', e.id, 'url', e.url, 'events', to_jsonb(e.events), 'send_transcript', e.send_transcript, 'send_phone', e.send_phone, 'active', e.active, 'secret_last4', e.secret_last4,
                            'secret_version', e.secret_version, 'created_at', e.created_at, 'created_by', e.created_by, 'rotated_at', e.rotated_at,
                            'health', jsonb_build_object('status', case when e.failing_since is not null then 'failing' else 'ok' end, 'failing_since', e.failing_since,
                                'dead_letters_7d', (select count(*) from public.webhook_deliveries d where d.tenant_id = e.tenant_id and d.endpoint_id = e.id and d.status = 'dead' and d.event <> 'test.ping' and d.created_at > now() - interval '7 days'),
                                'last_delivered_at', (select max(d.delivered_at) from public.webhook_deliveries d where d.tenant_id = e.tenant_id and d.endpoint_id = e.id and d.event <> 'test.ping')))
$$;
create or replace function public.webhook_deliveries_claim(p_limit integer) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_now timestamptz := app.outbox_now();
  v_out jsonb;
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_limit is null or p_limit < 1 or p_limit > 100 then
    perform app.scheduler_error('invalid');
  end if;
  with due as (
    select d.id from public.webhook_deliveries d
      join public.webhook_endpoints e on e.tenant_id = d.tenant_id and e.id = d.endpoint_id and e.active
     where d.status in ('pending', 'retrying') and d.next_attempt_at <= v_now and (d.claimed_until is null or d.claimed_until < v_now)
     order by d.next_attempt_at, d.id
     limit p_limit
       for update of d skip locked),
  upd as (
    update public.webhook_deliveries d set claimed_until = v_now + interval '3 minutes' from due where d.id = due.id returning d.*)
  select coalesce(jsonb_agg(jsonb_build_object('id', u.id, 'tenant_id', u.tenant_id, 'endpoint_id', u.endpoint_id, 'event', u.event, 'event_id', u.event_id, 'attempts', u.attempts,
                                               'created_at', u.created_at, 'url', e.url, 'secret_version', e.secret_version,
                                               'data', app.webhook_data(u.event, u.subject_kind, u.subject_id, u.tenant_id, e.send_transcript, e.send_phone)) order by u.created_at, u.id), '[]'::jsonb)
    into v_out
    from upd u join public.webhook_endpoints e on e.tenant_id = u.tenant_id and e.id = u.endpoint_id;
  return v_out;
end;
$$;
drop function public.webhook_endpoint_create(uuid, uuid, text, text[], boolean, text);
create function public.webhook_endpoint_create(p_tenant_id uuid, p_id uuid, p_url text, p_events text[], p_send_transcript boolean, p_last4 text, p_send_phone boolean default false) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v public.webhook_endpoints;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  perform app.require_aal2();
  perform 1 from public.tenants t where t.id = p_tenant_id for update;   -- one create at a time per workspace, so the count holds
  if (select count(*) from public.webhook_endpoints e where e.tenant_id = p_tenant_id) >= 5 then
    return null;
  end if;
  begin
    insert into public.webhook_endpoints (id, tenant_id, url, events, send_transcript, send_phone, secret_last4, created_by)
    values (p_id, p_tenant_id, p_url, (select array_agg(distinct s order by s) from unnest(p_events) s), coalesce(p_send_transcript, false), coalesce(p_send_phone, false), p_last4, auth.uid())
    returning * into v;
  exception when invalid_text_representation or check_violation or not_null_violation or unique_violation then
    raise exception 'invalid input' using errcode = '22023';
  end;
  return app.webhook_endpoint_json(v);
end;
$$;
drop function public.webhook_endpoint_update(uuid, uuid, text, text[], boolean, boolean);
create function public.webhook_endpoint_update(p_tenant_id uuid, p_id uuid, p_url text default null, p_events text[] default null, p_active boolean default null, p_send_transcript boolean default null, p_send_phone boolean default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v public.webhook_endpoints;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  perform app.require_aal2();
  begin
    update public.webhook_endpoints e set
           url = coalesce(p_url, e.url),
           events = coalesce((select array_agg(distinct s order by s) from unnest(p_events) s), e.events),
           active = coalesce(p_active, e.active),
           send_transcript = coalesce(p_send_transcript, e.send_transcript),
           send_phone = coalesce(p_send_phone, e.send_phone),
           failing_since = case when p_active is true and not e.active then null else e.failing_since end,
           updated_at = now()
     where e.tenant_id = p_tenant_id and e.id = p_id
    returning * into v;
  exception when invalid_text_representation or check_violation or not_null_violation then
    raise exception 'invalid input' using errcode = '22023';
  end;
  return case when v.id is null then null else app.webhook_endpoint_json(v) end;
end;
$$;
revoke all on function public.webhook_endpoint_create(uuid, uuid, text, text[], boolean, text, boolean), public.webhook_endpoint_update(uuid, uuid, text, text[], boolean, boolean, boolean) from public, anon;
grant execute on function public.webhook_endpoint_create(uuid, uuid, text, text[], boolean, text, boolean), public.webhook_endpoint_update(uuid, uuid, text, text[], boolean, boolean, boolean) to authenticated;
