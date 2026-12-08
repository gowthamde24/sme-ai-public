-- Owner decision 7 Dec 2026 (option 1): the "New message TQ-..." e-mail to the hello inbox carries the sender's name, phone, e-mail, business type and question, so the owner can ring back from a phone (the staff
-- console is not on in production). Only the worker's queue changes: it now also returns name, phone, email, sells (the question) and call_ok (the person's own "you may call me" tick). Same signature, same
-- guard (the scheduler account only, everyone else is refused), same grants; the table and the stored record are unchanged. Reverse: re-create the body of 20261231991800 (five columns).
create or replace function public.scheduler_contact_due(p_limit integer default 20) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return coalesce((select jsonb_agg(to_jsonb(x) order by x.created_at) from (
    select c.id, c.reference, c.business_kind, c.good_time, c.created_at, c.name, c.phone, c.email, c.sells, c.call_ok
      from privacy.contact_requests c where c.notified_at is null order by c.created_at limit least(greatest(coalesce(p_limit, 20), 1), 100)) x), '[]'::jsonb);
end $$;
revoke all on function public.scheduler_contact_due(integer) from public, anon;
grant execute on function public.scheduler_contact_due(integer) to authenticated;
