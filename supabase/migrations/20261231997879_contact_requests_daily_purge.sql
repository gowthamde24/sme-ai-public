-- "Talk to us" messages are kept 12 months, as the privacy notice says (7 Dec 2026). Until now an old row went only when the NEXT message arrived, so in a quiet spell it outlived the promise. The daily privacy
-- purge (the worker's, which already removes old waitlist entries) now removes them too. The function of 20261202090200 with one delete and one count added; same guard and grants.
create or replace function public.privacy_worker_purge_logs() returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_now timestamptz := app.outbox_now();
  n_audit bigint;
  n_grievances bigint;
  n_waitlist bigint;
  n_contact bigint;
begin
  if not app.is_scheduler() then
    perform app.privacy_error('deny');
  end if;
  perform set_config('app.retention_purge', 'on', true);
  delete from public.audit_events a where a.created_at < v_now - interval '395 days';   -- kept at least a year, then purged
  get diagnostics n_audit = row_count;
  perform set_config('app.retention_purge', '', true);
  delete from privacy.public_grievances g where g.closed_at is not null and g.closed_at < v_now - interval '365 days';
  get diagnostics n_grievances = row_count;
  delete from privacy.waitlist_entries w where w.created_at < v_now - interval '12 months';
  get diagnostics n_waitlist = row_count;
  delete from privacy.contact_requests c where c.created_at < v_now - interval '12 months';   -- "Talk to us": the same 12 months, every day, not only when the next message comes in
  get diagnostics n_contact = row_count;
  return jsonb_build_object('audit_events', n_audit, 'public_grievances', n_grievances, 'waitlist', n_waitlist, 'contact_requests', n_contact);
end;
$$;
revoke all on function public.privacy_worker_purge_logs() from public, anon;
grant execute on function public.privacy_worker_purge_logs() to authenticated;
