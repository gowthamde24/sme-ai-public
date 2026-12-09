-- What each AI team member did today (9 Dec 2026): one row per member (not archived) with the day's call numbers and the last three calls it handled. A call with no member named belongs to the workspace's
-- DEFAULT member. Owner, Admin and Sales only (the same readers as the AI team's day). Reads only the workspace's own rows; no phone number, e-mail or transcript is returned: a call is shown by its time,
-- its direction, its state, its closed outcome words and its length. `next_run_at` is not here: no per-member schedule exists to read.
-- Reverse: drop function public.ai_team_members_day(uuid);

create function public.ai_team_members_day(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_from timestamptz := ((now() at time zone 'Asia/Kolkata')::date)::timestamp at time zone 'Asia/Kolkata';
  v_to   timestamptz := (((now() at time zone 'Asia/Kolkata')::date)::timestamp at time zone 'Asia/Kolkata') + interval '1 day';
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return coalesce((
    select jsonb_agg(jsonb_build_object(
      'id', e.id, 'name', e.name, 'role_code', e.role_code, 'status', e.status, 'is_default', e.is_default, 'languages', to_jsonb(e.languages),
      'did_today', jsonb_build_object(
        'calls',      (select count(*) from public.phone_calls c where c.tenant_id = e.tenant_id and (c.ai_employee_id = e.id or (c.ai_employee_id is null and e.is_default)) and c.created_at >= v_from and c.created_at < v_to),
        'answered',   (select count(*) from public.phone_calls c where c.tenant_id = e.tenant_id and (c.ai_employee_id = e.id or (c.ai_employee_id is null and e.is_default)) and c.created_at >= v_from and c.created_at < v_to and c.answered_at is not null),
        'interested', (select count(*) from public.phone_calls c where c.tenant_id = e.tenant_id and (c.ai_employee_id = e.id or (c.ai_employee_id is null and e.is_default)) and c.created_at >= v_from and c.created_at < v_to
                          and c.category in ('interested', 'visit_booked', 'order_likely')),
        'minutes',    (select coalesce(ceil(sum(c.duration_s) / 60.0), 0)::integer from public.phone_calls c where c.tenant_id = e.tenant_id and (c.ai_employee_id = e.id or (c.ai_employee_id is null and e.is_default)) and c.created_at >= v_from and c.created_at < v_to)),
      'last_outcomes', coalesce((
        select jsonb_agg(jsonb_build_object('at', x.created_at, 'direction', x.direction, 'state', x.state, 'category', x.category, 'outcome', x.outcome, 'seconds', x.duration_s, 'call_id', x.id) order by x.created_at desc)
          from (select c.id, c.created_at, c.direction, c.state, c.category, c.outcome, c.duration_s
                  from public.phone_calls c
                 where c.tenant_id = e.tenant_id and (c.ai_employee_id = e.id or (c.ai_employee_id is null and e.is_default)) and c.state in ('completed', 'no_answer', 'busy', 'voicemail', 'failed')
                 order by c.created_at desc limit 3) x), '[]'::jsonb))
      order by e.sort_order, e.name)
    from public.ai_employees e
   where e.tenant_id = p_tenant_id and e.status <> 'archived'), '[]'::jsonb);
end;
$$;
revoke all on function public.ai_team_members_day(uuid) from public, anon;
grant execute on function public.ai_team_members_day(uuid) to authenticated;
