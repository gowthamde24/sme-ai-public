-- Results per AI employee (25 Dec 2026; docs/contracts/employees.md, "Results"): what each employee's INCOMING phone calls came to, today, in the last 7 and in the last 30 days (India days, today counts as the first). Read only.
--   * public.employee_results(tenant): any member; one entry per employee, also an archived one (its own page still opens). Nothing is estimated: every number is a count of stored rows.
--   * whose call: phone_calls.ai_employee_id; a call with none (taken before the copies existed, or not marked) belongs to the main assistant, as in employee_activity.
--   * calls_answered: incoming, answered, not a test (sandbox or simulated). Everything below is about these calls only.
--   * visits_booked: the call's one visit is not cancelled. Its id is made from the call's id (app/telephony/inbound_store.py, public.call_visit_book), so a visit typed in by hand, booked on WhatsApp or read from the calendar is not counted.
--   * call_backs: the caller asked to be called back (the follow-up `asked_to_be_called`, or the category `call_back_later`); a caller who asked for a person (end reason `handover`) is not.
--   * not_answered: questions written down from these calls (public.unanswered_questions, deleted with the call's words); null for anybody but the Owner and Admin, who alone read them.
--   * average_seconds: null when no answered call has a length yet; the calls without one (still running) are left out.
-- Additive. Way back: drop function public.employee_results(uuid).
create function public.employee_results(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_today  date := (now() at time zone 'Asia/Kolkata')::date;
  v_main   uuid;
  v_strong boolean;
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_tenant_member(p_tenant_id) then
    perform app.employee_error('deny');
  end if;
  v_strong := app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]);
  select e.id into v_main from public.ai_employees e where e.tenant_id = p_tenant_id and e.is_default;
  return (
    with calls as (
      select coalesce(c.ai_employee_id, v_main) as employee_id, (c.created_at at time zone 'Asia/Kolkata')::date as day, c.duration_s,
             exists (select 1 from public.store_visits v where v.tenant_id = p_tenant_id and v.status <> 'cancelled'
                        and v.id = extensions.uuid_generate_v5(extensions.uuid_ns_url(), 'sme-ai-appointment-call:' || p_tenant_id::text || ':' || c.id::text)) as visit,
             coalesce(c.end_reason, '') <> 'handover' and (coalesce(c.captured ->> 'follow_up', c.follow_up, '') = 'asked_to_be_called' or coalesce(c.category, '') = 'call_back_later') as call_back,
             (select count(*) from public.unanswered_questions q where q.tenant_id = p_tenant_id and q.source = 'call' and q.source_id = c.id) as questions
        from public.phone_calls c
       where c.tenant_id = p_tenant_id and c.direction = 'inbound' and c.answered_at is not null and not (c.sandbox or c.simulated)
         and c.created_at >= (v_today - 29)::timestamp at time zone 'Asia/Kolkata'
    ), periods (name, days) as (values ('today', 1), ('days_7', 7), ('days_30', 30)
    ), counted as (
      select e.id, e.is_default, e.sort_order, e.name as employee_name, p.name as period,
             jsonb_build_object('calls_answered', count(k.day), 'visits_booked', count(*) filter (where k.visit), 'call_backs', count(*) filter (where k.call_back),
                                'not_answered', case when v_strong then coalesce(sum(k.questions), 0)::bigint end, 'average_seconds', round(avg(k.duration_s))::integer) as numbers
        from public.ai_employees e
       cross join periods p
        left join calls k on k.employee_id = e.id and k.day > v_today - p.days
       where e.tenant_id = p_tenant_id
       group by e.id, e.is_default, e.sort_order, e.name, p.name
    )
    select jsonb_build_object('employees', coalesce(jsonb_agg(x.j order by x.sort_order, x.employee_name), '[]'::jsonb))
      from (select n.sort_order, n.employee_name, jsonb_build_object('employee_id', n.id, 'is_default', n.is_default) || jsonb_object_agg(n.period, n.numbers) as j
              from counted n group by n.id, n.is_default, n.sort_order, n.employee_name) x);
end;
$$;
revoke all on function public.employee_results(uuid) from public, anon;
grant execute on function public.employee_results(uuid) to authenticated;
comment on function public.employee_results(uuid) is '25 Dec 2026: per AI employee, what its answered incoming calls came to today, in 7 and in 30 India days: counts only, no name, number or word of a caller. Any member; the questions only for Owner and Admin.';
