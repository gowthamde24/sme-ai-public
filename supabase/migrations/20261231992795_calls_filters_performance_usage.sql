-- IA step 1, part 2 (27 Nov 2026): (a) the Calls list filters (bucket, status) and the counts per bucket in one call, (b) the performance summary (qualified rate, never reached, callbacks, speed to
-- first call, attempts to reach, the funnel, by day), (c) usage by AI employee with the runway ("about N days"). Read-only: no table changes. Every function answers only what the caller's role may
-- read: the calls functions need Owner, Admin or Sales; usage by employee needs Owner or Admin.

-- ------------------------------------------------------------------------------------------------------------------------------ (a) the filters
-- the status a call row shows (the same rule as services/ai-api/app/telephony/call_words.py status_of)
create function app.phone_call_status(c public.phone_calls) returns text
language sql stable set search_path = '' as
$$
  select case
    when app.phone_call_is_live(c) then 'live'
    when c.state = 'refused' then case when c.refuse_reason = 'blocked_caller' then 'spam' else 'rejected' end
    when c.state = 'cancelled' then 'rejected'
    when c.state in ('no_answer', 'busy', 'voicemail', 'failed', 'queued', 'ringing') then 'no_answer'
    when c.end_reason = 'handover' or c.handled_at is not null then 'transferred'
    else 'completed' end
$$;
revoke all on function app.phone_call_status(public.phone_calls) from public, anon, authenticated, service_role;

-- the buckets of the Calls page: incoming, outgoing, missed (an incoming call nobody answered), test (sandbox or simulated), other (no sales or campaign purpose: a general call). They overlap.
create function app.phone_call_bucket(c public.phone_calls, p_bucket text) returns boolean
language sql stable set search_path = '' as
$$
  select case p_bucket
    when 'all' then true
    when 'incoming' then c.direction = 'inbound'
    when 'outgoing' then c.direction = 'outbound'
    when 'missed' then c.direction = 'inbound' and c.answered_at is null and c.state not in ('queued', 'ringing', 'in_progress', 'refused', 'cancelled')
    when 'test' then c.sandbox or c.simulated
    when 'other' then c.purpose is null or c.purpose = 'inbound'
    else false end
$$;
revoke all on function app.phone_call_bucket(public.phone_calls, text) from public, anon, authenticated, service_role;

drop function public.phone_calls_list(uuid, text, integer, timestamptz);
create function public.phone_calls_list(p_tenant_id uuid, p_state text default 'all', p_limit integer default 50, p_before timestamptz default null, p_bucket text default 'all', p_status text default null) returns jsonb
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
     or (p_status is not null and p_status not in ('completed', 'transferred', 'no_answer', 'rejected', 'spam', 'live')) then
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
revoke all on function public.phone_calls_list(uuid, text, integer, timestamptz, text, text) from public, anon;
grant execute on function public.phone_calls_list(uuid, text, integer, timestamptz, text, text) to authenticated;

-- how many calls are in each bucket and each status, in one call
create function public.phone_calls_counts(p_tenant_id uuid) returns jsonb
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
        'completed', count(*) filter (where app.phone_call_status(c) = 'completed'), 'transferred', count(*) filter (where app.phone_call_status(c) = 'transferred'),
        'no_answer', count(*) filter (where app.phone_call_status(c) = 'no_answer'), 'rejected', count(*) filter (where app.phone_call_status(c) = 'rejected'),
        'spam', count(*) filter (where app.phone_call_status(c) = 'spam'), 'live', count(*) filter (where app.phone_call_status(c) = 'live')))
      from public.phone_calls c where c.tenant_id = p_tenant_id);
end;
$$;
revoke all on function public.phone_calls_counts(uuid) from public, anon;
grant execute on function public.phone_calls_counts(uuid) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ (b) the performance summary
-- Calls that really rang or were answered in the last p_days days (a refused, cancelled or still-live call is not an attempt). Test calls (sandbox or simulated) are left out unless asked for.
-- A call is QUALIFIED when it was answered and its category is interested, visit_booked or order_likely. "Never reached" = a lead with at least 3 outgoing attempts and no answered call.
-- Honest nulls: a rate or an average with nothing under it is null, never 0 and never made up.
create function public.performance_summary(p_tenant_id uuid, p_days integer, p_include_test boolean default false) returns jsonb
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
    select c.id, c.lead_id, c.direction, c.created_at, c.answered_at, c.category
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
           exists (select 1 from real_calls r where r.lead_id = k.id and r.answered_at is not null and r.category in ('interested', 'visit_booked', 'order_likely')) as was_qualified,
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
  )
  select jsonb_build_object(
    'days', p_days, 'include_test', p_include_test, 'attempt_limit', v_limit,
    'calls', jsonb_build_object(
      'total', (select count(*) from period), 'answered', (select count(*) from period where answered_at is not null),
      'qualified', (select count(*) from period where answered_at is not null and category in ('interested', 'visit_booked', 'order_likely')),
      'callbacks', (select count(*) from period where answered_at is not null and category = 'call_back_later'),
      'answer_rate', (select round(count(*) filter (where answered_at is not null)::numeric / nullif(count(*), 0), 4) from period where direction = 'outbound'),
      'qualified_rate', (select round(count(*) filter (where category in ('interested', 'visit_booked', 'order_likely'))::numeric / nullif(count(*), 0), 4) from period where answered_at is not null)),
    'never_reached', (select count(*) from never),
    'speed_to_first_call_median_s', (select round((percentile_cont(0.5) within group (order by greatest(0, extract(epoch from p.first_dial - p.created_at))))::numeric) from per_lead p where p.first_dial is not null),
    'avg_attempts_to_reach', (select round(avg(n), 2) from attempts),
    'funnel', jsonb_build_object(
      'received', (select count(*) from per_lead), 'dialed', (select count(*) from per_lead where first_dial is not null), 'answered', (select count(*) from per_lead where was_answered),
      'qualified', (select count(*) from per_lead where was_qualified), 'visit_booked', (select count(*) from per_lead where visit_booked)),
    'by_day', (select coalesce(jsonb_agg(jsonb_build_object(
        'day', d.day, 'calls', (select count(*) from period x where (x.created_at at time zone 'Asia/Kolkata')::date = d.day),
        'answered', (select count(*) from period x where (x.created_at at time zone 'Asia/Kolkata')::date = d.day and x.answered_at is not null),
        'qualified', (select count(*) from period x where (x.created_at at time zone 'Asia/Kolkata')::date = d.day and x.answered_at is not null and x.category in ('interested', 'visit_booked', 'order_likely'))) order by d.day), '[]'::jsonb) from days d)
  ) into v_out;
  return v_out;
end;
$$;
revoke all on function public.performance_summary(uuid, integer, boolean) from public, anon;
grant execute on function public.performance_summary(uuid, integer, boolean) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ (c) usage by AI employee and the runway
-- What each employee's calls cost in the last p_days days (a call with no employee noted is the default employee's), searches on their own line, and the runway: the balance over the last
-- 14 days' spend per day. The totals for the Billing page: spent in 24 hours, calls in 30 days, the last top-up.
create function public.billing_usage_by_employee(p_tenant_id uuid, p_days integer) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_from    timestamptz;
  v_total   bigint;
  v_balance bigint;
  v_14      bigint;
  v_default uuid;
  v_rows    jsonb;
  v_search  jsonb;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform pricing.deny();
  end if;
  if p_days is null or p_days not in (7, 30, 90) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_from := now() - make_interval(days => p_days);
  select e.id into v_default from public.ai_employees e where e.tenant_id = p_tenant_id and e.is_default limit 1;
  select coalesce(sum(u.charged_paise), 0)::bigint into v_total from pricing.usage u where u.tenant_id = p_tenant_id and u.at >= v_from;
  with per as (
    select coalesce(pc.ai_employee_id, v_default) as emp, count(*) as calls, sum(u.charged_paise)::bigint as spent, sum(u.half_minutes)::bigint as halves,
           round(avg(pc.duration_s))::integer as avg_len
      from pricing.usage u
      left join public.phone_calls pc on pc.tenant_id = u.tenant_id and pc.id = u.ref
     where u.tenant_id = p_tenant_id and u.kind = 'call' and u.at >= v_from
     group by 1
  )
  select coalesce(jsonb_agg(jsonb_build_object(
           'employee_id', e.id, 'name', e.name, 'role', e.role_code, 'is_default', e.is_default, 'status', e.status,
           'spent_paise', coalesce(p.spent, 0), 'calls', coalesce(p.calls, 0), 'minutes', round(coalesce(p.halves, 0) / 2.0, 1),
           'avg_paise_per_call', case when coalesce(p.calls, 0) > 0 then round(p.spent::numeric / p.calls)::bigint end, 'avg_call_seconds', p.avg_len,
           'share', case when v_total > 0 then round(coalesce(p.spent, 0)::numeric / v_total, 4) end) order by coalesce(p.spent, 0) desc, e.sort_order, e.name), '[]'::jsonb)
    into v_rows
    from public.ai_employees e left join per p on p.emp = e.id
   where e.tenant_id = p_tenant_id and (e.status <> 'archived' or p.spent is not null);
  select jsonb_build_object('spent_paise', coalesce(sum(u.charged_paise), 0)::bigint, 'searches', count(*), 'share', case when v_total > 0 then round(coalesce(sum(u.charged_paise), 0)::numeric / v_total, 4) end)
    into v_search from pricing.usage u where u.tenant_id = p_tenant_id and u.kind = 'search' and u.at >= v_from;
  v_balance := pricing.balance_of(p_tenant_id);
  select coalesce(sum(u.charged_paise), 0)::bigint into v_14 from pricing.usage u where u.tenant_id = p_tenant_id and u.at >= now() - interval '14 days';
  return jsonb_build_object(
    'days', p_days, 'total_spent_paise', v_total, 'employees', v_rows, 'searches', v_search,
    'balance_paise', v_balance, 'spent_14d_paise', v_14, 'daily_spend_paise', case when v_14 > 0 then round(v_14::numeric / 14)::bigint end,
    'runway_days', case when v_14 > 0 then floor(v_balance::numeric / (v_14::numeric / 14))::integer end,
    'spent_24h_paise', (select coalesce(sum(u.charged_paise), 0)::bigint from pricing.usage u where u.tenant_id = p_tenant_id and u.at >= now() - interval '24 hours'),
    'calls_30d', (select count(*) from pricing.usage u where u.tenant_id = p_tenant_id and u.kind = 'call' and u.at >= now() - interval '30 days'),
    'last_top_up', (select jsonb_build_object('at', l.created_at, 'amount_paise', l.amount_paise) from pricing.wallet_lots l where l.tenant_id = p_tenant_id and l.source = 'topup' order by l.created_at desc limit 1));
end;
$$;
revoke all on function public.billing_usage_by_employee(uuid, integer) from public, anon;
grant execute on function public.billing_usage_by_employee(uuid, integer) to authenticated;
