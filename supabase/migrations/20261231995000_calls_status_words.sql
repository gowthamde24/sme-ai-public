-- The words of a call's status (docs/contracts/calls.md, 1 Dec 2026). Two calls read wrongly: one cut a second after the answer was "completed", and one whose caller only ASKED for a person was
-- "transferred" ("A person took over"), although nobody was put through. Now: 'asked_person' (end_reason handover) and 'cut_short' (answered, under 10 seconds, no word from the caller written down,
-- no result). Marking a call handled no longer changes its status. 'transferred' is given to no call; the filter still accepts it. The same rule as app/telephony/call_words.py.
-- Read-only: no table changes.

create function app.phone_call_caller_spoke(c public.phone_calls) returns boolean
language sql stable set search_path = '' as
$$
  select exists (select 1 from jsonb_array_elements(case when jsonb_typeof(c.transcript) = 'array' then c.transcript else '[]'::jsonb end) x
                  where x ->> 'who' = 'caller' and btrim(coalesce(x ->> 'text', '')) <> '')
$$;
revoke all on function app.phone_call_caller_spoke(public.phone_calls) from public, anon, authenticated, service_role;

create or replace function app.phone_call_status(c public.phone_calls) returns text
language sql stable set search_path = '' as
$$
  select case
    when app.phone_call_is_live(c) then 'live'
    when c.state = 'refused' then case when c.refuse_reason = 'blocked_caller' then 'spam' else 'rejected' end
    when c.state = 'cancelled' then 'rejected'
    when c.state in ('no_answer', 'busy', 'voicemail', 'failed', 'queued', 'ringing') then 'no_answer'
    when c.end_reason = 'handover' then 'asked_person'
    when c.state = 'completed' and c.answered_at is not null and c.category is null and c.duration_s < 10 and not app.phone_call_caller_spoke(c) then 'cut_short'
    else 'completed' end
$$;
revoke all on function app.phone_call_status(public.phone_calls) from public, anon, authenticated, service_role;

create or replace function app.phone_call_json(c public.phone_calls, p_with_transcript boolean) returns jsonb
language sql
stable
set search_path = ''
as $$
  select jsonb_build_object(
    'id', c.id, 'direction', c.direction, 'state', c.state, 'live', app.phone_call_is_live(c), 'refuse_reason', c.refuse_reason, 'purpose', c.purpose, 'language', c.language,
    'contact_id', c.contact_id, 'lead_id', c.lead_id, 'task_id', c.task_id,
    'contact_name', (select x.full_name from public.contacts x where x.tenant_id = c.tenant_id and x.id = c.contact_id),
    'contact_phone', (select x.phone from public.contacts x where x.tenant_id = c.tenant_id and x.id = c.contact_id),
    'assistant_name', c.assistant_name,
    'line', case when app.has_tenant_role(c.tenant_id, array['owner', 'admin']::public.app_role[])
                 then (select p.label from public.phone_numbers p where p.tenant_id = c.tenant_id and p.id = c.line_id) end,
    'line_ending', (select right(p.number, 3) from public.phone_numbers p where p.tenant_id = c.tenant_id and p.id = c.line_id),
    'provider', c.provider, 'sandbox', c.sandbox, 'simulated', c.simulated, 'ai_disclosed', c.ai_disclosed, 'recorded', c.recorded,
    'created_at', c.created_at, 'answered_at', c.answered_at, 'ended_at', c.ended_at, 'duration_s', c.duration_s, 'end_reason', c.end_reason,
    'outcome', c.outcome, 'category', c.category, 'callback_at', c.callback_at, 'captured', c.captured, 'summary', c.summary, 'cost_paise', c.cost_paise,
    'caller_spoke', app.phone_call_caller_spoke(c))
    || case when p_with_transcript then jsonb_build_object('transcript', c.transcript) else '{}'::jsonb end
$$;

create or replace function public.phone_calls_list(p_tenant_id uuid, p_state text default 'all', p_limit integer default 50, p_before timestamptz default null, p_bucket text default 'all', p_status text default null) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.phone_error('deny');
  end if;
  if p_state is null or p_state not in ('all', 'live', 'finished') or p_limit is null or p_limit < 1 or p_limit > 200
     or p_bucket is null or p_bucket not in ('all', 'incoming', 'outgoing', 'missed', 'test', 'other')
     or (p_status is not null and p_status not in ('completed', 'cut_short', 'asked_person', 'transferred', 'no_answer', 'rejected', 'spam', 'live')) then
    perform app.phone_error('invalid');
  end if;
  return coalesce((
    select jsonb_agg(x.j order by x.lv desc, x.ca desc, x.id desc)
      from (select app.phone_call_json(c, false) as j, app.phone_call_is_live(c) as lv, c.created_at as ca, c.id as id
              from public.phone_calls c
             where c.tenant_id = p_tenant_id
               and (p_state = 'all'
                    or (p_state = 'live' and app.phone_call_is_live(c))
                    or (p_state = 'finished' and c.state not in ('queued', 'ringing', 'in_progress')))
               and app.phone_call_bucket(c, p_bucket)
               and (p_status is null or app.phone_call_status(c) = p_status)
               and (p_before is null or c.created_at < p_before)
             order by app.phone_call_is_live(c) desc, c.created_at desc, c.id desc
             limit p_limit) x), '[]'::jsonb);
end;
$$;

create or replace function public.phone_calls_counts(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.phone_error('deny');
  end if;
  return (
    select jsonb_build_object(
      'buckets', jsonb_build_object(
        'all', count(*), 'incoming', count(*) filter (where app.phone_call_bucket(c, 'incoming')), 'outgoing', count(*) filter (where app.phone_call_bucket(c, 'outgoing')),
        'missed', count(*) filter (where app.phone_call_bucket(c, 'missed')), 'test', count(*) filter (where app.phone_call_bucket(c, 'test')), 'other', count(*) filter (where app.phone_call_bucket(c, 'other'))),
      'statuses', jsonb_build_object(
        'completed', count(*) filter (where app.phone_call_status(c) = 'completed'), 'cut_short', count(*) filter (where app.phone_call_status(c) = 'cut_short'), 'asked_person', count(*) filter (where app.phone_call_status(c) = 'asked_person'),
        'transferred', count(*) filter (where app.phone_call_status(c) = 'transferred'),
        'no_answer', count(*) filter (where app.phone_call_status(c) = 'no_answer'), 'rejected', count(*) filter (where app.phone_call_status(c) = 'rejected'),
        'spam', count(*) filter (where app.phone_call_status(c) = 'spam'), 'live', count(*) filter (where app.phone_call_status(c) = 'live')))
      from public.phone_calls c where c.tenant_id = p_tenant_id);
end;
$$;
