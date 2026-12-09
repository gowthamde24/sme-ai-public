-- Busiest hours (9 Dec 2026): the performance summary gains ONE additive key, `by_hour`: always 24 rows, India time hour 0 to 23, with the calls that rang or were answered in the period (the same calls and the
-- same test-call rule as the rest of the summary) and how many of them were answered. Zeros are included, so a client can draw all 24 hours. Nothing else about the function changes (same signature, same
-- role check, same grants); a client that does not know the key ignores it.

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
  ), hours as (
    select h from generate_series(0, 23) h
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
        'qualified', (select count(*) from period x where (x.created_at at time zone 'Asia/Kolkata')::date = d.day and x.answered_at is not null and x.category in ('interested', 'visit_booked', 'order_likely'))) order by d.day), '[]'::jsonb) from days d),
    'by_hour', (select jsonb_agg(jsonb_build_object(
        'hour', k.h, 'calls', (select count(*) from period x where extract(hour from x.created_at at time zone 'Asia/Kolkata')::integer = k.h),
        'answered', (select count(*) from period x where extract(hour from x.created_at at time zone 'Asia/Kolkata')::integer = k.h and x.answered_at is not null)) order by k.h) from hours k)
  ) into v_out;
  return v_out;
end;
$$;
revoke all on function public.performance_summary(uuid, integer, boolean) from public, anon;
grant execute on function public.performance_summary(uuid, integer, boolean) to authenticated;
