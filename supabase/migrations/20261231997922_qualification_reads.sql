-- Qualification, part 3 (9 Dec 2026): where the rule's result is SHOWN (docs/contracts/qualification.md). The call's JSON already carries it (part 2). Here, additively:
--   * outcome_details.qualification (the result beside an outcome that came from a call the assistant placed; written only by the worker's own result, never by a person) and the outcome as the screens read it
--   * the customer timeline: the call's line and the outcome's line carry the result
--   * the webhooks: call.completed carries `answers` and `qualification` in `call`; job.outcome carries `qualification` in `outcome`
--   * the performance summary: a call is QUALIFIED by the rule when it has a stored result (the rule's `qualified`), else by today's definition (an answered call whose category is interested, visit_booked or order_likely).
--     A workspace with no rule sees no change. `calls.qualification` counts the answered calls by result (additive).
-- (The test in the performance summary is written inline: the function is security invoker, and an app. helper is not callable by the signed-in role.)
-- OLD SHAPE UNTIL THERE IS A VALUE (11 Dec): the keys `qualification` (outcome, performance calls, job.outcome webhook) and `answers` / `qualification` (call.completed webhook) are ADDED ONLY WHEN THEY HOLD SOMETHING. The API that is
-- running while this is applied refuses a key it does not know (GET /performance and the outcomes would be 500), and so does the one a "back" returns to.
-- Every function below is the one that exists today, copied whole with only those lines added.

alter table public.outcome_details add column qualification text check (qualification in ('qualified', 'rejected', 'unclear'));
comment on column public.outcome_details.qualification is 'SAFE: a closed word, the owner''s rule applied by code to the answers of the call. CLEAN-EXEMPT: closed CHECK list';

create or replace function app.outcome_json(o public.outcomes) returns jsonb
language sql
stable
set search_path = ''
as $$
  select jsonb_build_object(
    'id', o.id, 'contact_id', o.contact_id, 'lead_id', o.lead_id, 'kind', o.kind, 'source_id', o.source_id,
    'outcome', o.outcome, 'category', o.category, 'reason', o.reason,
    'recorded_by', o.recorded_by_kind, 'corrected', o.corrected_at is not null, 'corrected_at', o.corrected_at,
    'ai_outcome', o.ai_outcome, 'ai_category', o.ai_category,
    'occurred_at', o.occurred_at, 'recorded_at', o.recorded_at,
    'callback_at', (select d.callback_at from public.outcome_details d where d.tenant_id = o.tenant_id and d.outcome_id = o.id),
    'captured', coalesce((select d.captured from public.outcome_details d where d.tenant_id = o.tenant_id and d.outcome_id = o.id), '{}'::jsonb))
    -- only when there is a result: the API that is running while this is applied (and after a rollback of the API) refuses a key it does not know
    || coalesce((select jsonb_build_object('qualification', d.qualification) from public.outcome_details d where d.tenant_id = o.tenant_id and d.outcome_id = o.id and d.qualification is not null), '{}'::jsonb)
$$;

create or replace function public.outreach_item_result(p_tenant_id uuid, p_item_id uuid, p_result text, p_outcome jsonb default null, p_minutes numeric default 0, p_stop boolean default false) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid     uuid := auth.uid();
  v_now     timestamptz := app.outbox_now();
  v_ai      boolean := app.is_scheduler();
  i         public.outreach_items;
  o         jsonb;
  v_pol     jsonb;
  v_att     uuid;
  v_n       smallint;
  v_out     uuid;
  v_cat     text;
  v_oc      text;
  v_cb      timestamptz;
  v_capt    jsonb;
  v_reason  text;
  v_next    timestamptz;
  v_wa_done boolean;
  v_qual    text;          -- the rule's result for this call (qualified, rejected, unclear), only from the worker's own result: a person cannot set it
  v_wa      text;          -- the customer on the call: 'asked' for something on WhatsApp, or 'agreed' to WhatsApp (captured.whatsapp); else null
  v_retry   jsonb;
  v_calls   integer;
begin
  if v_uid is null or p_tenant_id is null or (not v_ai and not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[])) then
    perform app.outreach_error('deny');
  end if;
  if p_result is null or p_result not in ('no_answer', 'busy', 'voicemail', 'connected', 'failed') or p_minutes is null or p_minutes < 0 or p_minutes > 120 or p_stop is null then
    perform app.outreach_error('invalid');
  end if;
  select * into i from public.outreach_items x where x.tenant_id = p_tenant_id and x.id = p_item_id for update;
  if not found then
    perform app.outreach_error('reference');
  end if;
  if i.status <> 'waiting' or i.next_action <> 'call' then
    perform app.outreach_error('state');
  end if;
  o := app.outreach_owner(i);
  v_pol := app.outreach_pol(p_tenant_id);
  v_n := app.outreach_attempt_n(i.id);
  insert into public.outreach_attempts (tenant_id, item_id, n, channel, at, result, minutes) values (p_tenant_id, i.id, v_n, 'call', v_now, p_result, case when p_result = 'connected' then p_minutes else 0 end) returning id into v_att;
  if p_result = 'connected' and p_minutes > 0 then
    perform app.billing_record(p_tenant_id, 'call_minutes', v_att, greatest(1, ceil(p_minutes * 60)::integer));
  end if;
  update public.outreach_items set attempts = attempts + 1, first_touch_at = coalesce(first_touch_at, v_now), last_result = p_result where id = i.id returning * into i;
  if p_stop then
    perform app.wa_suppress_contact(p_tenant_id, i.contact_id, 'opted_out', 'call:' || replace(v_att::text, '-', ''), v_uid);
    perform app.outreach_stop(i.id, 'stopped');
    return jsonb_build_object('item_id', i.id, 'status', 'stopped', 'reason', 'stopped');
  end if;
  if p_result = 'connected' and p_outcome is not null then
    v_oc := p_outcome ->> 'outcome'; v_cat := p_outcome ->> 'category'; v_cb := (p_outcome ->> 'callback_at')::timestamptz; v_capt := p_outcome -> 'captured';
    v_wa := case when v_capt ->> 'whatsapp' in ('asked', 'agreed') then v_capt ->> 'whatsapp' end;
    v_qual := case when v_ai and p_outcome ->> 'qualification' in ('qualified', 'rejected', 'unclear') then p_outcome ->> 'qualification' end;
    if v_oc is null or v_oc not in ('positive', 'negative', 'unclear')
       or (v_cat is not null and v_cat not in ('interested', 'visit_booked', 'order_likely', 'not_interested', 'wrong_number', 'too_costly', 'already_bought', 'call_back_later'))
       or not app.outreach_captured_ok(v_capt) or (v_cb is not null and (v_cb < v_now - interval '5 minutes' or v_cb > v_now + interval '30 days'))
       or (p_outcome ->> 'reason' is not null and (char_length(btrim(p_outcome ->> 'reason')) not between 2 and 200 or not app.text_is_clean(p_outcome ->> 'reason')))
       or not coalesce((v_oc = 'positive' and v_cat in ('interested', 'visit_booked', 'order_likely'))
                    or (v_oc = 'negative' and v_cat in ('not_interested', 'wrong_number', 'too_costly', 'already_bought'))
                    or (v_oc = 'unclear' and (v_cat is null or v_cat = 'call_back_later')), false) then
      perform app.outreach_error('invalid');
    end if;
    v_reason := app.outcome_reason(p_tenant_id, p_outcome ->> 'reason');
    insert into public.outcomes (tenant_id, contact_id, lead_id, kind, source_id, outcome, category, reason, recorded_by_kind, recorded_by, ai_outcome, ai_category, occurred_at, recorded_at)
    values (p_tenant_id, i.contact_id, i.lead_id, 'call', v_att, v_oc, v_cat, v_reason, case when v_ai then 'ai' else 'person' end, v_uid,
            case when v_ai then v_oc end, case when v_ai then v_cat end, v_now, v_now) returning id into v_out;
    if v_cb is not null or (v_capt is not null and v_capt <> '{}'::jsonb) or v_qual is not null then
      insert into public.outcome_details (outcome_id, tenant_id, callback_at, captured, qualification) values (v_out, p_tenant_id, v_cb, nullif(v_capt, '{}'::jsonb), v_qual);
    end if;
    if v_cat in ('interested', 'visit_booked', 'order_likely') then
      perform app.outreach_handoff(p_tenant_id, i, v_out, v_cat, v_capt, o ->> 'goal');
      if v_wa is not null and (o ->> 'message_text') is not null and i.lead_id is not null then
        update public.outreach_items set next_action = 'whatsapp', next_at = v_now, then_action = null, then_at = null where id = i.id;
        return jsonb_build_object('item_id', i.id, 'status', 'waiting', 'next_at', v_now, 'whatsapp', v_wa);
      end if;
      perform app.outreach_stop(i.id, 'interested');
      return jsonb_build_object('item_id', i.id, 'status', 'stopped', 'reason', 'interested');
    elsif v_cat = 'call_back_later' then
      if i.callbacks >= (app.outreach_retry(p_tenant_id, 'retry_call_later') ->> 'count')::integer then
        perform app.outreach_stop(i.id, 'attempts_used');
        return jsonb_build_object('item_id', i.id, 'status', 'stopped', 'reason', 'attempts_used');
      end if;
      v_next := app.outreach_slot(p_tenant_id, coalesce(v_cb, v_now + make_interval(mins => (app.outreach_retry(p_tenant_id, 'retry_call_later') ->> 'gap_minutes')::integer)));
      if v_wa is not null and (o ->> 'message_text') is not null and i.lead_id is not null then
        update public.outreach_items set callbacks = callbacks + 1, next_action = 'whatsapp', next_at = v_now, then_action = 'call', then_at = v_next where id = i.id;
      else
        update public.outreach_items set callbacks = callbacks + 1, next_action = 'call', next_at = v_next, then_action = null, then_at = null where id = i.id;
      end if;
      return jsonb_build_object('item_id', i.id, 'status', 'waiting', 'next_at', (select next_at from public.outreach_items where id = i.id));
    elsif v_cat in ('not_interested', 'too_costly') then
      perform app.outreach_stop(i.id, 'refused');
      return jsonb_build_object('item_id', i.id, 'status', 'stopped', 'reason', 'refused');
    elsif v_cat = 'wrong_number' then
      perform app.outreach_stop(i.id, 'wrong_number');
      return jsonb_build_object('item_id', i.id, 'status', 'stopped', 'reason', 'wrong_number');
    elsif v_cat = 'already_bought' then
      perform app.outreach_stop(i.id, 'already_bought');
      return jsonb_build_object('item_id', i.id, 'status', 'stopped', 'reason', 'already_bought');
    end if;
  end if;
  -- no answer, busy, voicemail, failed, or connected with nothing decided: the next attempt, or WhatsApp, or stop
  v_wa_done := exists (select 1 from public.outreach_attempts a where a.item_id = i.id and a.channel = 'whatsapp');
  if o ->> 'kind' = 'rule' then
    -- a standing rule's lead: the owner's ladder (policy retry_steps), then the missed-call template, then stop
    select count(*)::integer into v_calls from public.outreach_attempts a where a.item_id = i.id and a.channel = 'call';
    v_next := app.outreach_ladder_next(p_tenant_id, v_pol -> 'retry_steps', v_calls, v_now);
    if p_result = 'failed' and v_calls = 1 and not v_wa_done and app.outreach_wa_template(o, 'first') is not null and i.lead_id is not null then
      -- the first call could not even start: the first template now, then the ladder goes on
      update public.outreach_items set next_action = 'whatsapp', next_at = v_now, then_action = case when v_next is not null then 'call' end, then_at = v_next where id = i.id;
      return jsonb_build_object('item_id', i.id, 'status', 'waiting', 'next_at', v_now, 'whatsapp', 'first');
    end if;
    if v_next is not null then
      update public.outreach_items set next_action = 'call', next_at = v_next, then_action = null, then_at = null where id = i.id;
      return jsonb_build_object('item_id', i.id, 'status', 'waiting', 'next_at', v_next);
    end if;
    if (v_pol ->> 'then_whatsapp')::boolean and i.lead_id is not null and app.outreach_wa_template(o, 'missed') is not null
       and exists (select 1 from public.outreach_attempts a where a.item_id = i.id and a.channel = 'call' and a.result in ('no_answer', 'busy', 'voicemail'))
       and not exists (select 1 from public.outreach_attempts a where a.item_id = i.id and a.channel = 'whatsapp' and a.template = app.outreach_wa_template(o, 'missed')) then
      update public.outreach_items set next_action = 'whatsapp', next_at = v_now, then_action = null, then_at = null where id = i.id;
      return jsonb_build_object('item_id', i.id, 'status', 'waiting', 'next_at', v_now, 'whatsapp', 'missed');
    end if;
    perform app.outreach_stop(i.id, 'attempts_used');
    return jsonb_build_object('item_id', i.id, 'status', 'stopped', 'reason', 'attempts_used');
  end if;
  if v_wa is not null and not v_wa_done and (o ->> 'message_text') is not null and i.lead_id is not null then
    update public.outreach_items set next_action = 'whatsapp', next_at = v_now, then_action = null, then_at = null where id = i.id;
    return jsonb_build_object('item_id', i.id, 'status', 'waiting', 'next_at', v_now, 'whatsapp', v_wa);
  end if;
  v_retry := app.outreach_retry(p_tenant_id, case when p_result = 'busy' then 'retry_busy' else 'retry_no_answer' end);
  if (select count(*) from public.outreach_attempts a where a.item_id = i.id and a.channel = 'call' and ((p_result = 'busy') = (a.result = 'busy'))) <= (v_retry ->> 'count')::integer then
    v_next := app.outreach_slot(p_tenant_id, v_now + make_interval(mins => (v_retry ->> 'gap_minutes')::integer));
    update public.outreach_items set next_action = 'call', next_at = v_next, then_action = null, then_at = null where id = i.id;
    return jsonb_build_object('item_id', i.id, 'status', 'waiting', 'next_at', v_next);
  end if;
  perform app.outreach_stop(i.id, 'attempts_used');
  return jsonb_build_object('item_id', i.id, 'status', 'stopped', 'reason', 'attempts_used');
exception when invalid_text_representation or datetime_field_overflow or invalid_datetime_format then
  perform app.outreach_error('invalid');
  return null;
end;
$$;

create or replace function public.customer_timeline(p_tenant_id uuid, p_lead_id uuid, p_before timestamptz default null, p_limit integer default 50) returns jsonb
language sql
stable
security invoker
set search_path = ''
as $$
  with items as (
    select 'call'::text as kind, coalesce(c.ended_at, c.answered_at, c.created_at) as at,
           left(coalesce(nullif(btrim(c.summary), ''), c.outcome, c.state), 200) as text,
           jsonb_build_object('type', 'phone_call', 'id', c.id) as target,
           jsonb_build_object('direction', c.direction, 'duration_s', c.duration_s, 'outcome', c.outcome, 'recorded', c.recorded, 'simulated', c.simulated, 'qualification', c.qualification) as detail
      from public.phone_calls c where c.tenant_id = p_tenant_id and c.lead_id = p_lead_id
    union all
    select 'message_in', e.received_at, left(coalesce(nullif(btrim(e.body), ''), e.subject, ''), 200), jsonb_build_object('type', 'enquiry', 'id', e.id),
           jsonb_build_object('channel', e.channel)
      from public.enquiries e where e.tenant_id = p_tenant_id and e.lead_id = p_lead_id and e.archived_at is null
    union all
    select 'arrival', a.received_at, left(coalesce(nullif(btrim(a.message), ''), a.source_tag, a.kind), 200), jsonb_build_object('type', 'lead', 'id', a.lead_id),
           jsonb_build_object('source', a.source_tag, 'how', a.kind)
      from public.lead_arrivals a where a.tenant_id = p_tenant_id and a.lead_id = p_lead_id
    union all
    select 'message_out', coalesce(o.sent_at, o.created_at), left(coalesce(o.body, ''), 200), jsonb_build_object('type', 'outbox_message', 'id', o.id),
           jsonb_build_object('channel', o.channel, 'status', o.status, 'category', o.category)
      from public.outbox_messages o where o.tenant_id = p_tenant_id and o.lead_id = p_lead_id
    union all
    select 'quote', coalesce(q.approved_at, q.created_at), 'Quote ' || q.quote_no, jsonb_build_object('type', 'quote', 'id', q.id),
           jsonb_build_object('status', q.status, 'total_paise', q.total_paise)
      from public.quotes q where q.tenant_id = p_tenant_id and q.lead_id = p_lead_id
    union all
    select 'quote', coalesce(m.approved_at, m.created_at), 'Quote ' || m.quote_no, jsonb_build_object('type', 'material_quote', 'id', m.id),
           jsonb_build_object('status', m.status, 'total_paise', m.total_paise)
      from public.material_quotes m where m.tenant_id = p_tenant_id and m.lead_id = p_lead_id
    union all
    select 'visit', coalesce(v.starts_at, v.created_at), left(coalesce(nullif(btrim(v.purpose), ''), 'Visit'), 200), jsonb_build_object('type', 'visit', 'id', v.id),
           jsonb_build_object('status', v.status, 'starts_at', v.starts_at, 'outcome', v.outcome)
      from public.store_visits v where v.tenant_id = p_tenant_id and v.lead_id = p_lead_id
    union all
    select 'order', r.created_at, 'Order ' || r.order_no, jsonb_build_object('type', 'order', 'id', r.id),
           jsonb_build_object('state', r.state, 'total_paise', r.order_total_paise)
      from public.orders r where r.tenant_id = p_tenant_id and r.lead_id = p_lead_id
    union all
    select 'follow_up', t.occurred_at, t.channel::text || ' ' || t.direction::text, jsonb_build_object('type', 'lead', 'id', t.lead_id),
           jsonb_build_object('channel', t.channel, 'direction', t.direction)
      from public.lead_touches t where t.tenant_id = p_tenant_id and t.lead_id = p_lead_id
    union all
    select 'outcome', u.occurred_at, coalesce(u.category, u.outcome), jsonb_build_object('type', 'lead', 'id', u.lead_id),
           jsonb_build_object('outcome', u.outcome, 'category', u.category, 'source', u.kind, 'corrected', u.corrected_at is not null,
                              'qualification', (select d.qualification from public.outcome_details d where d.tenant_id = u.tenant_id and d.outcome_id = u.id))
      from public.outcomes u where u.tenant_id = p_tenant_id and u.lead_id = p_lead_id
  ), page as (
    select * from items
     where at is not null and (p_before is null or at < p_before)
     order by at desc, kind
     limit greatest(1, least(coalesce(p_limit, 50), 100))
  )
  select coalesce(jsonb_agg(jsonb_build_object('kind', kind, 'at', at, 'text', text, 'target', target, 'detail', detail) order by at desc, kind), '[]'::jsonb) from page
$$;

create or replace function app.webhook_data(p_event text, p_kind text, p_subject uuid, p_tenant uuid, p_transcript boolean, p_phone boolean default true) returns jsonb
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
                                'transcript', case when p_transcript then c.transcript end)
                              || case when c.answers is not null then jsonb_build_object('answers', c.answers) else '{}'::jsonb end
                              || case when c.qualification is not null then jsonb_build_object('qualification', c.qualification) else '{}'::jsonb end,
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
                                'occurred_at', o.occurred_at, 'corrected', o.corrected_at is not null)
                              || coalesce((select jsonb_build_object('qualification', d.qualification) from public.outcome_details d where d.tenant_id = o.tenant_id and d.outcome_id = o.id and d.qualification is not null), '{}'::jsonb),
                              'lead', app.webhook_person(p_tenant, o.lead_id, o.contact_id, p_phone));
  end if;
  return jsonb_build_object('gone', true);
end;
$$;

create or replace function public.performance_summary(p_tenant_id uuid, p_days integer, p_include_test boolean default false) returns jsonb
language plpgsql
stable
set search_path = ''
as $$
declare
  v_from  timestamptz;
  v_limit constant integer := 3;
  v_out   jsonb;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_days is null or p_days not in (7, 30, 90) or p_include_test is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_from := now() - make_interval(days => p_days);
  with real_calls as (
    select c.id, c.lead_id, c.direction, c.created_at, c.answered_at, c.category, c.qualification
      from public.phone_calls c
     where c.tenant_id = p_tenant_id and c.state not in ('queued', 'ringing', 'in_progress', 'refused', 'cancelled') and (p_include_test or not (c.sandbox or c.simulated))
  ), period as (
    select * from real_calls where created_at >= v_from
  ), cohort as (
    select l.id, l.created_at from public.leads l where l.tenant_id = p_tenant_id and l.created_at >= v_from
  ), per_lead as (
    select k.id, k.created_at,
           (select min(r.created_at) from real_calls r where r.lead_id = k.id and r.direction = 'outbound') as first_dial,
           exists (select 1 from real_calls r where r.lead_id = k.id and r.answered_at is not null) as was_answered,
           exists (select 1 from real_calls r where r.lead_id = k.id and r.answered_at is not null and (case when r.qualification is not null then r.qualification = 'qualified' else coalesce(r.category in ('interested', 'visit_booked', 'order_likely'), false) end)) as was_qualified,
           exists (select 1 from real_calls r where r.lead_id = k.id and r.category = 'visit_booked') as visit_booked,
           (select min(r.created_at) from real_calls r where r.lead_id = k.id and r.answered_at is not null) as first_answer
      from cohort k
  ), attempts as (
    select p.id, (select count(*) from real_calls r where r.lead_id = p.id and r.direction = 'outbound' and r.created_at <= p.first_answer)::numeric as n
      from per_lead p where p.first_answer is not null
  ), never as (
    select r.lead_id from real_calls r
     where r.lead_id is not null and r.direction = 'outbound' and r.lead_id in (select p.lead_id from period p where p.lead_id is not null and p.direction = 'outbound')
     group by r.lead_id
    having count(*) >= v_limit and bool_and(r.answered_at is null)
       and not exists (select 1 from real_calls q where q.lead_id = r.lead_id and q.answered_at is not null)
  ), days as (
    select d::date as day from generate_series((now() at time zone 'Asia/Kolkata')::date - (p_days - 1), (now() at time zone 'Asia/Kolkata')::date, interval '1 day') d
  ), hours as (
    select h from generate_series(0, 23) h
  )
  select jsonb_build_object(
    'days', p_days, 'include_test', p_include_test, 'attempt_limit', v_limit,
    'calls', jsonb_build_object(
      'total', (select count(*) from period), 'answered', (select count(*) from period where answered_at is not null),
      'qualified', (select count(*) from period where answered_at is not null and (case when qualification is not null then qualification = 'qualified' else coalesce(category in ('interested', 'visit_booked', 'order_likely'), false) end)),
      'callbacks', (select count(*) from period where answered_at is not null and category = 'call_back_later'),
      'answer_rate', (select round(count(*) filter (where answered_at is not null)::numeric / nullif(count(*), 0), 4) from period where direction = 'outbound'),
      'qualified_rate', (select round(count(*) filter (where (case when qualification is not null then qualification = 'qualified' else coalesce(category in ('interested', 'visit_booked', 'order_likely'), false) end))::numeric / nullif(count(*), 0), 4) from period where answered_at is not null))
      -- only when an answered call has a result: the API that is running while this is applied refuses a key it does not know
      || case when exists (select 1 from period where answered_at is not null and qualification is not null) then jsonb_build_object('qualification', jsonb_build_object(
           'qualified', (select count(*) from period where answered_at is not null and qualification = 'qualified'),
           'rejected', (select count(*) from period where answered_at is not null and qualification = 'rejected'),
           'unclear', (select count(*) from period where answered_at is not null and qualification = 'unclear'))) else '{}'::jsonb end,
    'never_reached', (select count(*) from never),
    'speed_to_first_call_median_s', (select round((percentile_cont(0.5) within group (order by greatest(0, extract(epoch from p.first_dial - p.created_at))))::numeric) from per_lead p where p.first_dial is not null),
    'avg_attempts_to_reach', (select round(avg(n), 2) from attempts),
    'funnel', jsonb_build_object(
      'received', (select count(*) from per_lead), 'dialed', (select count(*) from per_lead where first_dial is not null), 'answered', (select count(*) from per_lead where was_answered),
      'qualified', (select count(*) from per_lead where was_qualified), 'visit_booked', (select count(*) from per_lead where visit_booked)),
    'by_day', (select coalesce(jsonb_agg(jsonb_build_object(
        'day', d.day, 'calls', (select count(*) from period x where (x.created_at at time zone 'Asia/Kolkata')::date = d.day),
        'answered', (select count(*) from period x where (x.created_at at time zone 'Asia/Kolkata')::date = d.day and x.answered_at is not null),
        'qualified', (select count(*) from period x where (x.created_at at time zone 'Asia/Kolkata')::date = d.day and x.answered_at is not null and (case when x.qualification is not null then x.qualification = 'qualified' else coalesce(x.category in ('interested', 'visit_booked', 'order_likely'), false) end))) order by d.day), '[]'::jsonb) from days d),
    'by_hour', (select jsonb_agg(jsonb_build_object(
        'hour', k.h, 'calls', (select count(*) from period x where extract(hour from x.created_at at time zone 'Asia/Kolkata')::integer = k.h),
        'answered', (select count(*) from period x where extract(hour from x.created_at at time zone 'Asia/Kolkata')::integer = k.h and x.answered_at is not null)) order by k.h) from hours k)
  ) into v_out;
  return v_out;
end;
$$;
