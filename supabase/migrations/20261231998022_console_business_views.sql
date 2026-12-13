-- Admin console, the business pages that answer "what is going on with this shop?" (benchmark P0, 13 Dec 2026; contract docs/contracts/admin-console-business-views.md):
-- a call list and a call detail (metadata only), a "why is it not answering?" check, a Customer 360 header and one timeline, and a respond-by time on every support ticket.
-- READ-ONLY and METADATA ONLY: never audio, never a transcript, never a summary or a captured answer, never a message text. A customer's name and number come masked.
-- Like the support view (admin_business_get), the business functions need an access with a reason (admin.access_grants, scope profile, 15 minutes), so the shop sees every look in its activity log.

-- ------------------------------------------------------------------------------------------------------------------------------ respond-by on a ticket
alter table admin.support_tickets add column respond_by timestamptz;
comment on column admin.support_tickets.respond_by is 'SAFE: the time by which staff should have answered (urgent 1 hour, high 4 hours, normal 24 hours from the ticket''s creation). A time, no words.';
create function admin.respond_by_for(p_priority text, p_from timestamptz) returns timestamptz language sql immutable set search_path = '' as
$$ select p_from + case p_priority when 'urgent' then interval '1 hour' when 'high' then interval '4 hours' else interval '24 hours' end $$;
revoke all on function admin.respond_by_for(text, timestamptz) from public, anon, authenticated, service_role;
create function admin.ticket_respond_by() returns trigger language plpgsql set search_path = '' as
$$
begin
  if new.respond_by is null or (tg_op = 'UPDATE' and new.priority is distinct from old.priority) then
    new.respond_by := admin.respond_by_for(new.priority, new.created_at);
  end if;
  return new;
end $$;
revoke all on function admin.ticket_respond_by() from public, anon, authenticated, service_role;
create trigger support_tickets_respond_by before insert or update of priority on admin.support_tickets for each row execute function admin.ticket_respond_by();
update admin.support_tickets set respond_by = admin.respond_by_for(priority, created_at) where respond_by is null;

-- every ticket row (and so every thread) carries it (exact-text patch: stops if the function is not the one expected)
do $patch$
declare
  v_def text := pg_get_functiondef('admin.ticket_row(uuid)'::regprocedure);
  v_old constant text := $o$'waiting_minutes', greatest(0,$o$;
begin
  if position('respond_by' in v_def) > 0 then
    return;
  end if;
  if (length(v_def) - length(replace(v_def, v_old, ''))) <> length(v_old) then
    raise exception 'business views: admin.ticket_row is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, $n$'respond_by', k.respond_by, 'respond_in_minutes', case when k.status = 'closed' or k.respond_by is null then null else floor(extract(epoch from (k.respond_by - now())) / 60)::int end, 'waiting_minutes', greatest(0,$n$);
end
$patch$;

-- ------------------------------------------------------------------------------------------------------------------------------ helpers (no client privilege)
create function admin.require_access(p_staff uuid, p_tenant uuid, p_access uuid) returns void language plpgsql stable security definer set search_path = '' as
$$
begin
  if p_tenant is null or p_access is null
     or not exists (select 1 from admin.access_grants g where g.id = p_access and g.staff_id = p_staff and g.tenant_id = p_tenant and g.scope = 'profile' and g.expires_at > now()) then
    raise exception 'an access with a reason is required' using errcode = 'SM944';
  end if;
end $$;
revoke all on function admin.require_access(uuid, uuid, uuid) from public, anon, authenticated, service_role;

-- one call as a row: how it went, never what was said
create function admin.call_json(c public.phone_calls) returns jsonb language sql stable security definer set search_path = '' as
$$
  select jsonb_build_object('id', c.id, 'at', c.created_at, 'direction', c.direction, 'state', c.state, 'refuse_reason', c.refuse_reason, 'end_reason', c.end_reason, 'outcome', c.outcome,
                            'duration_s', c.duration_s, 'cost_paise', c.cost_paise, 'provider', c.provider, 'language', c.language, 'simulated', c.simulated,
                            'customer', admin.mask_name(k.full_name), 'customer_phone', admin.mask_phone(k.phone))
    from (select 1) one left join public.contacts k on k.tenant_id = c.tenant_id and k.id = c.contact_id
$$;
revoke all on function admin.call_json(public.phone_calls) from public, anon, authenticated, service_role;

-- ------------------------------------------------------------------------------------------------------------------------------ calls of one business
create function public.admin_business_calls(p_tenant_id uuid, p_access_id uuid, p_limit integer default 30, p_before_at timestamptz default null, p_before_id uuid default null,
                                            p_state text default null, p_direction text default null) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_items jsonb; v_next jsonb;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  perform admin.require_access(v_staff.user_id, p_tenant_id, p_access_id);
  if p_limit is null or p_limit not between 1 and 100 or ((p_before_at is null) <> (p_before_id is null)) or (p_state is not null and p_state !~ '^[a-z_]{2,20}$') or (p_direction is not null and p_direction not in ('inbound', 'outbound')) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  with page as (
    select c.*, row_number() over (order by c.created_at desc, c.id desc) as rn
      from public.phone_calls c
     where c.tenant_id = p_tenant_id and (p_state is null or c.state = p_state) and (p_direction is null or c.direction = p_direction)
       and (p_before_at is null or (c.created_at, c.id) < (p_before_at, p_before_id))
     order by c.created_at desc, c.id desc limit p_limit + 1)
  select coalesce(jsonb_agg(admin.call_json(c2) order by p.rn) filter (where p.rn <= p_limit), '[]'::jsonb),
         (select jsonb_build_object('before_at', q.created_at, 'before_id', q.id) from page q where q.rn = p_limit and exists (select 1 from page z where z.rn = p_limit + 1))
    into v_items, v_next from page p join public.phone_calls c2 on c2.id = p.id;
  perform admin.log(v_staff.user_id, 'read', p_tenant_id, 'profile', null, null, 'business', p_tenant_id::text, false);
  return jsonb_build_object('items', v_items, 'next', v_next);
end $$;

create function public.admin_business_call_get(p_tenant_id uuid, p_access_id uuid, p_call_id uuid) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; c public.phone_calls;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  perform admin.require_access(v_staff.user_id, p_tenant_id, p_access_id);
  select * into c from public.phone_calls x where x.id = p_call_id and x.tenant_id = p_tenant_id;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  perform admin.log(v_staff.user_id, 'read', p_tenant_id, 'profile', null, null, 'call', c.id::text, false);
  return admin.call_json(c) || jsonb_build_object('answered_at', c.answered_at, 'ended_at', c.ended_at, 'category', c.category, 'follow_up', c.follow_up, 'ai_disclosed', c.ai_disclosed);
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ "why is it not answering?"
create function admin.diagnosis_checks(p_tenant uuid) returns jsonb language plpgsql stable security definer set search_path = '' as
$$
declare
  t public.tenants; v_live record; v_checks jsonb := '[]'::jsonb;
  v_numbers integer; v_inbound integer; v_held integer; v_low boolean; v_ro boolean;
begin
  select * into t from public.tenants x where x.id = p_tenant;
  select l.live, l.staff_hold into v_live from workspace.assistant_live l where l.workspace_id = p_tenant;
  select count(*), count(*) filter (where n.inbound_on) into v_numbers, v_inbound from public.phone_numbers n where n.tenant_id = p_tenant;
  select count(*) into v_held from pricing.number_rent r where r.tenant_id = p_tenant and r.status = 'held';
  v_low := pricing.is_low(p_tenant);
  v_ro := app.billing_read_only(p_tenant);
  v_checks := jsonb_build_array(
    jsonb_build_object('key', 'workspace', 'ok', t.archived_at is null, 'text', case when t.archived_at is null then 'The workspace is active.' else 'The workspace is archived.' end),
    jsonb_build_object('key', 'read_only', 'ok', not v_ro, 'text', case when not v_ro then 'The plan is paid or in trial.' else 'The workspace is read-only (trial or plan ended): calls and messages are paused.' end),
    jsonb_build_object('key', 'paused_by_support', 'ok', not coalesce(v_live.staff_hold, false), 'text', case when not coalesce(v_live.staff_hold, false) then 'Support has not paused the assistant.' else 'Support paused the assistant (it stays off until support resumes it).' end),
    jsonb_build_object('key', 'assistant_live', 'ok', coalesce(v_live.live, false), 'text', case when coalesce(v_live.live, false) then 'The shop has switched the assistant on.' else 'The assistant is switched off (the shop has not gone live, or paused it).' end),
    jsonb_build_object('key', 'phone_number', 'ok', v_numbers > 0, 'text', case when v_numbers > 0 then 'The business has a phone number.' else 'The business has no phone number yet.' end),
    jsonb_build_object('key', 'inbound_on', 'ok', v_inbound > 0, 'text', case when v_inbound > 0 then 'Answering is on for a number.' else 'Answering is off on every number.' end),
    jsonb_build_object('key', 'number_held', 'ok', v_held = 0, 'text', case when v_held = 0 then 'No number is held for unpaid rent.' else 'A number is held for unpaid rent.' end),
    jsonb_build_object('key', 'credits', 'ok', not v_low, 'text', case when not v_low then 'The balance is not low.' else 'The balance is low: calls stop when it is used up.' end));
  return v_checks;
end $$;
revoke all on function admin.diagnosis_checks(uuid) from public, anon, authenticated, service_role;

create function public.admin_business_diagnosis(p_tenant_id uuid, p_access_id uuid) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_checks jsonb; v_first text;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  perform admin.require_access(v_staff.user_id, p_tenant_id, p_access_id);
  if not exists (select 1 from public.tenants t where t.id = p_tenant_id) then
    raise exception 'not found' using errcode = '23503';
  end if;
  v_checks := admin.diagnosis_checks(p_tenant_id);
  select c ->> 'text' into v_first from jsonb_array_elements(v_checks) c where not (c ->> 'ok')::boolean limit 1;
  perform admin.log(v_staff.user_id, 'read', p_tenant_id, 'profile', null, null, 'business', p_tenant_id::text, false);
  return jsonb_build_object(
    'answering', v_first is null,
    'verdict_text', coalesce(v_first, 'Everything we can see says the assistant should answer. If calls still fail, look at the last failures below.'),
    'checks', v_checks,
    'last_failures', coalesce((select jsonb_agg(admin.call_json(c) order by c.created_at desc) from public.phone_calls c where c.id in (select z.id from public.phone_calls z where z.tenant_id = p_tenant_id and z.state in ('failed', 'refused') order by z.created_at desc limit 5)), '[]'::jsonb));
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ Customer 360: header and timeline
create function public.admin_business_profile360(p_tenant_id uuid, p_access_id uuid) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_checks jsonb; v_facts jsonb;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  perform admin.require_access(v_staff.user_id, p_tenant_id, p_access_id);
  if not exists (select 1 from public.tenants t where t.id = p_tenant_id) then
    raise exception 'not found' using errcode = '23503';
  end if;
  v_checks := admin.diagnosis_checks(p_tenant_id);
  v_facts := app.assistant_facts(p_tenant_id);
  perform admin.log(v_staff.user_id, 'read', p_tenant_id, 'profile', null, null, 'business', p_tenant_id::text, false);
  return jsonb_build_object(
    'business', admin.business_row(p_tenant_id),
    'health', jsonb_build_object(
      'answering', not exists (select 1 from jsonb_array_elements(v_checks) c where not (c ->> 'ok')::boolean),
      'credits_low', exists (select 1 from jsonb_array_elements(v_checks) c where c ->> 'key' = 'credits' and not (c ->> 'ok')::boolean),
      'paused', exists (select 1 from jsonb_array_elements(v_checks) c where c ->> 'key' = 'paused_by_support' and not (c ->> 'ok')::boolean),
      'failed_payments_30d', (select count(*) from pricing.events e where e.tenant_id = p_tenant_id and e.kind in ('charge_failed', 'halted') and e.at > now() - interval '30 days'),
      'last_call_at', (select max(c.created_at) from public.phone_calls c where c.tenant_id = p_tenant_id and not c.simulated),
      'open_tickets', (select count(*) from admin.support_tickets k where k.tenant_id = p_tenant_id and k.status <> 'closed')),
    'checklist', jsonb_build_array(
      jsonb_build_object('key', 'business_name', 'done', coalesce((v_facts ->> 'business_name_ok')::boolean, false), 'text', 'Business name and details saved'),
      jsonb_build_object('key', 'phone_number', 'done', coalesce((v_facts ->> 'phone_number_ok')::boolean, false), 'text', 'A phone number is connected'),
      jsonb_build_object('key', 'voice_saved', 'done', coalesce((v_facts ->> 'voice_saved')::boolean, false), 'text', 'A voice is chosen'),
      jsonb_build_object('key', 'rules_saved', 'done', coalesce((v_facts ->> 'rules_saved')::boolean, false), 'text', 'The rules are saved'),
      jsonb_build_object('key', 'assistant_live', 'done', not exists (select 1 from jsonb_array_elements(v_checks) c where c ->> 'key' = 'assistant_live' and not (c ->> 'ok')::boolean), 'text', 'The assistant is switched on')),
    'counts', jsonb_build_object('calls_30d', (select count(*) from public.phone_calls c where c.tenant_id = p_tenant_id and c.created_at > now() - interval '30 days'),
                                 'tickets_total', (select count(*) from admin.support_tickets k where k.tenant_id = p_tenant_id)),
    'controls', admin.controls_json(p_tenant_id));
end $$;

create function public.admin_business_timeline(p_tenant_id uuid, p_access_id uuid, p_limit integer default 30, p_before_at timestamptz default null, p_before_key text default null) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_items jsonb; v_next jsonb;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  perform admin.require_access(v_staff.user_id, p_tenant_id, p_access_id);
  if p_limit is null or p_limit not between 1 and 100 or ((p_before_at is null) <> (p_before_key is null)) or (p_before_key is not null and p_before_key !~ '^(call|ticket|invoice|note|action):[0-9a-f-]{36}$') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  with src as (
    (select c.created_at as at, 'call:' || c.id::text as key,
            jsonb_build_object('at', c.created_at, 'kind', 'call', 'title', initcap(c.direction) || ' call: ' || replace(c.state, '_', ' '),
                               'text', concat_ws(', ', case when c.duration_s is not null then (c.duration_s / 60)::text || ' min ' || (c.duration_s % 60)::text || ' s' end, replace(coalesce(c.end_reason, c.refuse_reason, c.outcome), '_', ' ')),
                               'ref', jsonb_build_object('type', 'call', 'id', c.id)) as j
       from public.phone_calls c where c.tenant_id = p_tenant_id and (p_before_at is null or (c.created_at, 'call:' || c.id::text) < (p_before_at, p_before_key))
      order by c.created_at desc, c.id desc limit p_limit + 1)
    union all
    (select k.created_at, 'ticket:' || k.id::text,
            jsonb_build_object('at', k.created_at, 'kind', 'ticket', 'title', 'Ticket: ' || k.subject, 'text', k.priority || ', ' || k.status, 'ref', jsonb_build_object('type', 'ticket', 'id', k.id))
       from admin.support_tickets k where k.tenant_id = p_tenant_id and (p_before_at is null or (k.created_at, 'ticket:' || k.id::text) < (p_before_at, p_before_key))
      order by k.created_at desc, k.id desc limit p_limit + 1)
    union all
    (select i.issued_at, 'invoice:' || i.id::text,
            jsonb_build_object('at', i.issued_at, 'kind', 'invoice', 'title', 'Invoice ' || i.number, 'text', i.kind, 'amount_paise', i.total_paise, 'ref', jsonb_build_object('type', 'invoice', 'id', i.id))
       from pricing.invoices i where i.tenant_id = p_tenant_id and (p_before_at is null or (i.issued_at, 'invoice:' || i.id::text) < (p_before_at, p_before_key))
      order by i.issued_at desc, i.id desc limit p_limit + 1)
    union all
    (select n.created_at, 'note:' || n.id::text,
            jsonb_build_object('at', n.created_at, 'kind', 'note', 'title', 'Staff note', 'text', n.body, 'ref', jsonb_build_object('type', 'note', 'id', n.id))
       from admin.business_notes n where n.tenant_id = p_tenant_id and (p_before_at is null or (n.created_at, 'note:' || n.id::text) < (p_before_at, p_before_key))
      order by n.created_at desc, n.id desc limit p_limit + 1)
    union all
    (select a.at, 'action:' || a.id::text,
            jsonb_build_object('at', a.at, 'kind', 'support_action', 'title', 'Support: ' || replace(a.action, '_', ' '), 'text', admin.reason_label(a.reason_code, a.reason_text), 'ref', jsonb_build_object('type', 'action', 'id', a.id))
       from admin.audit a where a.tenant_id = p_tenant_id and a.action in ('pause', 'resume', 'credit', 'debit', 'refund', 'resend_invoice', 'credit_note', 'billing_exempt', 'limits', 'archive', 'restore', 'real_data', 'mfa_reset', 'contact_ticket')
        and (p_before_at is null or (a.at, 'action:' || a.id::text) < (p_before_at, p_before_key))
      order by a.at desc, a.id desc limit p_limit + 1)),
  page as (select s.at, s.key, s.j, row_number() over (order by s.at desc, s.key desc) as rn from src s order by s.at desc, s.key desc limit p_limit + 1)
  select coalesce(jsonb_agg(p.j order by p.rn) filter (where p.rn <= p_limit), '[]'::jsonb),
         (select jsonb_build_object('before_at', q.at, 'before_key', q.key) from page q where q.rn = p_limit and exists (select 1 from page z where z.rn = p_limit + 1))
    into v_items, v_next from page p;
  perform admin.log(v_staff.user_id, 'read', p_tenant_id, 'profile', null, null, 'business', p_tenant_id::text, false);
  return jsonb_build_object('items', v_items, 'next', v_next);
end $$;

do $do$
declare f text;
begin
  for f in select unnest(array[
    'public.admin_business_calls(uuid, uuid, integer, timestamptz, uuid, text, text)', 'public.admin_business_call_get(uuid, uuid, uuid)', 'public.admin_business_diagnosis(uuid, uuid)',
    'public.admin_business_profile360(uuid, uuid)', 'public.admin_business_timeline(uuid, uuid, integer, timestamptz, text)']) loop
    execute format('revoke all on function %s from public, anon', f);
    execute format('grant execute on function %s to authenticated', f);
  end loop;
end $do$;
