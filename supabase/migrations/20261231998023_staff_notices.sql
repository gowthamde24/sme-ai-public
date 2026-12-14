-- Admin console, "tell me": the worker e-mails the staff owner(s) a short notice when a support request has arrived and when one is close to its answer-by time (benchmark P0, 13 Dec 2026).
-- The notice holds COUNTS only (never a name, a subject or a word of a customer). Each ticket is announced once (notified_at) and warned about once (breach_notified_at).
-- Contact messages and early-access entries already have their own notice to the hello inbox (migration 20261231991800 and the waitlist's).
-- Off until the worker has STAFF_NOTICES=true. Needs migration 20261231998022 (respond_by).

alter table admin.support_tickets add column notified_at timestamptz, add column breach_notified_at timestamptz;
comment on column admin.support_tickets.notified_at is 'SAFE: the time the staff notice that this ticket arrived was sent';
comment on column admin.support_tickets.breach_notified_at is 'SAFE: the time the staff notice that this ticket was close to or past its answer-by time was sent';
-- what is already there is not announced
update admin.support_tickets set notified_at = now(), breach_notified_at = now();

-- when a ticket goes back to waiting for OUR answer (the shop wrote again, or staff reopened it) the clock starts again and it may be warned about again
create function admin.ticket_rearm() returns trigger language plpgsql set search_path = '' as
$$
begin
  if new.status = 'open' and old.status is distinct from 'open' then
    new.respond_by := admin.respond_by_for(new.priority, now());
    new.breach_notified_at := null;
  end if;
  return new;
end $$;
revoke all on function admin.ticket_rearm() from public, anon, authenticated, service_role;
create trigger support_tickets_rearm before update of status on admin.support_tickets for each row execute function admin.ticket_rearm();

create function public.scheduler_staff_notice_due() returns jsonb language plpgsql stable security definer set search_path = '' as
$$
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return jsonb_build_object(
    -- "new" = a ticket a shop or a form made (not one staff made themselves) that is not closed; "at risk" = a ticket still waiting for OUR answer (status open) close to or past its time
    'new_ids', coalesce((select jsonb_agg(k.id order by k.created_at) from (select id, created_at from admin.support_tickets where notified_at is null and created_by is null and status <> 'closed' order by created_at limit 200) k), '[]'::jsonb),
    'new_urgent', (select count(*) from admin.support_tickets where notified_at is null and created_by is null and status <> 'closed' and priority = 'urgent'),
    'new_total', (select count(*) from admin.support_tickets where notified_at is null and created_by is null and status <> 'closed'),
    'risk_ids', coalesce((select jsonb_agg(k.id order by k.respond_by) from (select id, respond_by from admin.support_tickets where breach_notified_at is null and status = 'open' and respond_by < now() + interval '15 minutes' order by respond_by limit 200) k), '[]'::jsonb),
    'risk_late', (select count(*) from admin.support_tickets where breach_notified_at is null and status = 'open' and respond_by < now()),
    'risk_total', (select count(*) from admin.support_tickets where breach_notified_at is null and status = 'open' and respond_by < now() + interval '15 minutes'));
end $$;
revoke all on function public.scheduler_staff_notice_due() from public, anon;
grant execute on function public.scheduler_staff_notice_due() to authenticated;

create function public.scheduler_staff_notice_mark(p_kind text, p_ids uuid[]) returns integer language plpgsql security definer set search_path = '' as
$$
declare v_n integer;
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_kind is null or p_kind not in ('new', 'risk') or p_ids is null or cardinality(p_ids) > 500 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  if p_kind = 'new' then
    update admin.support_tickets set notified_at = now() where id = any (p_ids) and notified_at is null;
  else
    update admin.support_tickets set breach_notified_at = now() where id = any (p_ids) and breach_notified_at is null;
  end if;
  get diagnostics v_n = row_count;
  return v_n;
end $$;
revoke all on function public.scheduler_staff_notice_mark(text, uuid[]) from public, anon;
grant execute on function public.scheduler_staff_notice_mark(text, uuid[]) to authenticated;
