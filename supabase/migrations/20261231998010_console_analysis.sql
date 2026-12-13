-- Admin console, analysis pages (owner order 13 Dec 2026; contract docs/contracts/admin-console-plus.md): sign-ups, funnel, usage per day, customer health, support numbers.
-- Read-only, NUMBERS ONLY: never a message text, an audio, a customer's phone number or e-mail. Every function proves the staff row, the role, the second factor and the live session FIRST, and writes one audit row.
-- The `viewer` role reads sign-up and funnel COUNTS only (no names); owner and support read health and support numbers; owner and finance read the usage and cost numbers.

-- ------------------------------------------------------------------------------------------------------------------------------ sign-ups
create function admin.signup_items(p_from timestamptz, p_to timestamptz, p_limit integer, p_names boolean) returns jsonb language sql stable security definer set search_path = '' as
$$
  select coalesce(jsonb_agg(jsonb_build_object(
           'id', x.id, 'created_at', x.created_at, 'name', case when p_names then x.name end, 'business_type', x.business_type, 'city', case when p_names then x.city end, 'language', x.language,
           'source', null, 'ad_tick', (to_jsonb(x) ->> 'ad_measurement_at') is not null, 'status', x.staff_status,
           'reached', case x.staff_status when 'new' then 'unknown' when 'closed' then 'no' else 'yes' end, 'set_up', x.staff_status = 'set_up') order by x.created_at desc, x.id), '[]'::jsonb)
    from (select * from privacy.waitlist_entries w where w.created_at >= p_from and w.created_at < p_to order by w.created_at desc, w.id limit p_limit) x
$$;
revoke all on function admin.signup_items(timestamptz, timestamptz, integer, boolean) from public, anon, authenticated, service_role;

create function public.admin_signups_report(p_from date, p_to date) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff; v_from timestamptz; v_to timestamptz;
begin
  v_staff := admin.staff_check(array['owner', 'viewer']);
  if p_from is null or p_to is null or p_to < p_from or p_to - p_from > 366 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_from := p_from::timestamp at time zone 'Asia/Kolkata';
  v_to := (p_to + 1)::timestamp at time zone 'Asia/Kolkata';
  perform admin.log(v_staff.user_id, 'analysis', null, null, null, null, 'business', 'signups', false);
  return (
    with p as (select w.*, (to_jsonb(w) ->> 'ad_measurement_at') is not null as ad_tick from privacy.waitlist_entries w where w.created_at >= v_from and w.created_at < v_to)
    select jsonb_build_object(
      'period_from', p_from, 'period_to', p_to, 'total', (select count(*) from p),
      'days', coalesce((select jsonb_agg(jsonb_build_object('day', d.day, 'count', d.n) order by d.day) from (select (q.created_at at time zone 'Asia/Kolkata')::date as day, count(*) as n from p q group by 1) d), '[]'::jsonb),
      'by_language', coalesce((select jsonb_agg(jsonb_build_object('key', d.k, 'count', d.n) order by d.n desc, d.k) from (select q.language as k, count(*) as n from p q group by 1) d), '[]'::jsonb),
      'by_business_type', coalesce((select jsonb_agg(jsonb_build_object('key', d.k, 'count', d.n) order by d.n desc, d.k) from (select q.business_type as k, count(*) as n from p q group by 1) d), '[]'::jsonb),
      'by_source', '[]'::jsonb,
      'ad_tick', jsonb_build_object('yes', (select count(*) from p where ad_tick), 'no', (select count(*) from p where not ad_tick)),
      'reached', jsonb_build_object('yes', (select count(*) from p where staff_status in ('reached', 'set_up')), 'no', (select count(*) from p where staff_status = 'closed'), 'unknown', (select count(*) from p where staff_status = 'new')),
      'set_up', jsonb_build_object('yes', (select count(*) from p where staff_status = 'set_up'), 'no', (select count(*) from p where staff_status <> 'set_up')),
      'items', case when v_staff.role = 'owner' then admin.signup_items(v_from, v_to, 500, true) else '[]'::jsonb end));
end $$;

-- the same rows for a CSV (owner only; no phone, no e-mail)
create function public.admin_signups_export(p_from date, p_to date) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff;
begin
  v_staff := admin.staff_check(array['owner']);
  if p_from is null or p_to is null or p_to < p_from or p_to - p_from > 366 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  perform admin.log(v_staff.user_id, 'analysis', null, null, null, null, 'business', 'signups_csv', false);
  return jsonb_build_object('items', admin.signup_items(p_from::timestamp at time zone 'Asia/Kolkata', (p_to + 1)::timestamp at time zone 'Asia/Kolkata', 5000, true));
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ funnel: counts only, nobody followed
create function public.admin_funnel(p_from date, p_to date) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_from timestamptz; v_to timestamptz;
begin
  v_staff := admin.staff_check(array['owner', 'viewer']);
  if p_from is null or p_to is null or p_to < p_from or p_to - p_from > 366 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_from := p_from::timestamp at time zone 'Asia/Kolkata';
  v_to := (p_to + 1)::timestamp at time zone 'Asia/Kolkata';
  perform admin.log(v_staff.user_id, 'analysis', null, null, null, null, 'business', 'funnel', false);
  return (
    with p as (select (w.created_at at time zone 'Asia/Kolkata')::date as day, (to_jsonb(w) ->> 'ad_measurement_at') is not null as tick from privacy.waitlist_entries w where w.created_at >= v_from and w.created_at < v_to),
         d as (select g::date as day, count(p.day) as signups, count(p.day) filter (where p.tick) as ticks from generate_series(p_from, p_to, interval '1 day') g left join p on p.day = g::date group by 1)
    select jsonb_build_object(
      'period_from', p_from, 'period_to', p_to,
      'days', coalesce((select jsonb_agg(jsonb_build_object('day', d.day, 'signups', d.signups, 'signups_with_tick', d.ticks) order by d.day) from d), '[]'::jsonb),
      'totals', jsonb_build_object('signups', (select coalesce(sum(d.signups), 0) from d), 'signups_with_tick', (select coalesce(sum(d.ticks), 0) from d))));
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ usage and cost per day (owner and finance: provider costs are theirs)
create function public.admin_usage_daily(p_from date, p_to date) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff; v_from timestamptz; v_to timestamptz;
  v_minutes numeric; v_cost bigint; c_rate constant integer := 500;   -- Rs 5 a minute, in paise (the pay-per-use rate)
begin
  v_staff := admin.staff_check(array['owner', 'finance']);
  if p_from is null or p_to is null or p_to < p_from or p_to - p_from > 366 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_from := p_from::timestamp at time zone 'Asia/Kolkata';
  v_to := (p_to + 1)::timestamp at time zone 'Asia/Kolkata';
  perform admin.log(v_staff.user_id, 'analysis', null, null, null, null, 'invoice', 'usage_daily', false);
  select coalesce(round(sum(c.duration_s) filter (where c.answered_at is not null) / 60.0, 1), 0) into v_minutes
    from public.phone_calls c where c.created_at >= v_from and c.created_at < v_to and not coalesce(c.simulated, false);
  select coalesce(sum(u.cost_paise), 0) into v_cost from ops.provider_usage u where u.occurred_at >= v_from and u.occurred_at < v_to;
  return (
    with calls as (select (c.created_at at time zone 'Asia/Kolkata')::date as day, count(*) as calls, coalesce(round(sum(c.duration_s) filter (where c.answered_at is not null) / 60.0, 1), 0) as minutes
                     from public.phone_calls c where c.created_at >= v_from and c.created_at < v_to and not coalesce(c.simulated, false) group by 1),
         cost as (select (u.occurred_at at time zone 'Asia/Kolkata')::date as day, u.provider, sum(u.cost_paise) as cost_paise
                    from ops.provider_usage u where u.occurred_at >= v_from and u.occurred_at < v_to group by 1, 2),
         days as (select g::date as day from generate_series(p_from, p_to, interval '1 day') g)
    select jsonb_build_object(
      'period_from', p_from, 'period_to', p_to, 'costs_recorded_since', (select min(u.occurred_at) from ops.provider_usage u),
      'by_day', coalesce((select jsonb_agg(jsonb_build_object(
                  'day', d.day, 'calls', coalesce(c.calls, 0), 'minutes', coalesce(c.minutes, 0),
                  'cost_paise', coalesce((select sum(k.cost_paise) from cost k where k.day = d.day), 0),
                  'providers', coalesce((select jsonb_agg(jsonb_build_object('provider', k.provider, 'cost_paise', k.cost_paise) order by k.cost_paise desc, k.provider) from cost k where k.day = d.day), '[]'::jsonb)) order by d.day)
                from days d left join calls c on c.day = d.day), '[]'::jsonb),
      'per_minute', jsonb_build_object('rate_paise', c_rate, 'minutes', v_minutes, 'cost_paise', case when v_minutes > 0 then round(v_cost / v_minutes)::bigint end,
                                       'margin_paise', case when v_minutes > 0 then c_rate - round(v_cost / v_minutes)::bigint end),
      'calls_by_business', coalesce((select jsonb_agg(b.j order by (b.j ->> 'calls')::int desc, b.j ->> 'name') from (
          select jsonb_build_object('tenant_id', t.id, 'name', t.name, 'calls', x.calls, 'minutes', x.minutes) as j
            from (select c.tenant_id, count(*) as calls, coalesce(round(sum(c.duration_s) filter (where c.answered_at is not null) / 60.0, 1), 0) as minutes
                    from public.phone_calls c where c.created_at >= v_from and c.created_at < v_to and not coalesce(c.simulated, false) group by 1 order by 2 desc limit 100) x
            join public.tenants t on t.id = x.tenant_id) b), '[]'::jsonb)));
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ customer health: who needs a call from us
create function public.admin_health() returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  perform admin.log(v_staff.user_id, 'analysis', null, null, null, null, 'business', 'health', false);
  return jsonb_build_object(
    'quiet_7d', coalesce((select jsonb_agg(jsonb_build_object('tenant_id', x.id, 'name', x.name, 'kind', 'quiet', 'value', 7, 'since', x.last_call) order by x.last_call, x.name) from (
        select t.id, t.name, max(c.created_at) as last_call
          from public.tenants t join public.phone_calls c on c.tenant_id = t.id and not coalesce(c.simulated, false)
         where not t.demo and t.archived_at is null group by t.id, t.name having max(c.created_at) < now() - interval '7 days' order by 3, 2 limit 50) x), '[]'::jsonb),
    'low_credit', coalesce((select jsonb_agg(jsonb_build_object('tenant_id', x.id, 'name', x.name, 'kind', 'low_credit', 'value', x.bal, 'since', null) order by x.bal, x.name) from (
        select t.id, t.name, pricing.balance_of(t.id) as bal from public.tenants t where not t.demo and t.archived_at is null and pricing.is_low(t.id) order by 3, 2 limit 50) x), '[]'::jsonb),
    'paused', coalesce((select jsonb_agg(jsonb_build_object('tenant_id', x.id, 'name', x.name, 'kind', 'paused', 'value', 1, 'since', x.changed_at) order by x.changed_at, x.name) from (
        select t.id, t.name, l.changed_at from public.tenants t join workspace.assistant_live l on l.workspace_id = t.id where l.staff_hold and t.archived_at is null order by 3, 2 limit 50) x), '[]'::jsonb),
    'failed_payments', coalesce((select jsonb_agg(jsonb_build_object('tenant_id', x.id, 'name', x.name, 'kind', 'failed_payment', 'value', x.failures, 'since', x.last_failed) order by x.last_failed desc, x.name) from (
        select t.id, t.name, count(e.*) as failures, max(e.at) as last_failed
          from public.tenants t join pricing.events e on e.tenant_id = t.id and e.kind in ('charge_failed', 'halted') and e.at > now() - interval '30 days'
         where t.archived_at is null group by t.id, t.name order by 4 desc, 2 limit 50) x), '[]'::jsonb));
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ support numbers
create function public.admin_support_numbers(p_from date, p_to date) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_from timestamptz; v_to timestamptz; v_median numeric; v_p90 numeric;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_from is null or p_to is null or p_to < p_from or p_to - p_from > 366 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_from := p_from::timestamp at time zone 'Asia/Kolkata';
  v_to := (p_to + 1)::timestamp at time zone 'Asia/Kolkata';
  perform admin.log(v_staff.user_id, 'analysis', null, null, null, null, 'business', 'support', false);
  select percentile_cont(0.5) within group (order by f.minutes), percentile_cont(0.9) within group (order by f.minutes) into v_median, v_p90
    from (select extract(epoch from (min(m.created_at) - k.created_at)) / 60.0 as minutes
            from admin.support_tickets k join admin.ticket_messages m on m.ticket_id = k.id and m.kind = 'reply'
           where k.created_at >= v_from and k.created_at < v_to group by k.id, k.created_at) f;
  return jsonb_build_object(
    'period_from', p_from, 'period_to', p_to,
    'open', (select count(*) from admin.support_tickets k where k.status = 'open'),
    'waiting', (select count(*) from admin.support_tickets k where k.status = 'waiting'),
    'closed', (select count(*) from admin.support_tickets k where k.status = 'closed'),
    'first_reply_minutes', case when v_median is null then null else jsonb_build_object('median', round(v_median, 1), 'p90', round(v_p90, 1)) end,
    'days', coalesce((select jsonb_agg(jsonb_build_object('day', g.day, 'opened', coalesce(o.n, 0), 'closed', coalesce(c.n, 0)) order by g.day)
                        from (select d::date as day from generate_series(p_from, p_to, interval '1 day') d) g
                        left join (select (k.created_at at time zone 'Asia/Kolkata')::date as day, count(*) as n from admin.support_tickets k where k.created_at >= v_from and k.created_at < v_to group by 1) o on o.day = g.day
                        left join (select (k.closed_at at time zone 'Asia/Kolkata')::date as day, count(*) as n from admin.support_tickets k where k.closed_at >= v_from and k.closed_at < v_to group by 1) c on c.day = g.day), '[]'::jsonb),
    'by_business', coalesce((select jsonb_agg(jsonb_build_object('tenant_id', x.id, 'name', x.name, 'tickets', x.n, 'open', x.open_now) order by x.n desc, x.name) from (
        select t.id, t.name, count(*) as n, count(*) filter (where k.status <> 'closed') as open_now
          from admin.support_tickets k join public.tenants t on t.id = k.tenant_id where k.created_at >= v_from and k.created_at < v_to group by t.id, t.name order by 3 desc, 2 limit 20) x), '[]'::jsonb));
end $$;

do $do$
declare f text;
begin
  for f in select unnest(array[
    'public.admin_signups_report(date, date)', 'public.admin_signups_export(date, date)', 'public.admin_funnel(date, date)', 'public.admin_usage_daily(date, date)',
    'public.admin_health()', 'public.admin_support_numbers(date, date)']) loop
    execute format('revoke all on function %s from public, anon', f);
    execute format('grant execute on function %s to authenticated', f);
  end loop;
end $do$;
