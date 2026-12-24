-- The last passes of the worker in which a row that fails kept its place at the front (24 Dec 2026). On top of 20261231998806, with the same waiting list (workspace.claim_waits) and the same waits of 2, 4, 8 ... minutes.
--   * The mails from the public forms: a complaint about personal data whose sender typed an address that cannot be written to stayed one of the 20 oldest for ever. Twenty of them, from a form anybody can fill in, and no complaint and
--     no confirmation went out any more. Now a mail that failed waits: to our own inbox at most half an hour, the confirmation to the person at most six hours. The mail to our inbox and the confirmation wait each for itself.
--     A complaint without a failure is offered first: however many addresses are dead, they only get the places nobody else needs. (None is given up: a mail service that is down for some hours must not cost anybody the confirmation.)
--   * "Support asks to look at your account": a shop without a confirmed address kept one of the 20 places for a day. It waits, at most half an hour.
--   * The warning 48 hours before a closed shop is erased: a shop whose warning cannot be sent waits, at most six hours. WHO is warned or erased, and when, is not changed by one condition: a shop is erased only when its
--     warning went to every owner at least 48 hours before, as until now. Who has the warning already is NOT remembered here: every try mails all the owners there are at that moment (the mail service sends the same warning to the
--     same address once in 24 hours), so an owner who came later, or an old try from before the switch was off, never counts as warned. A shop whose erasure the database refused waits at most an hour.
--   * A calendar that is connected again starts at once: public.scheduler_gcal_connected and public.scheduler_cal_outlook_connected forget the wait of the old connection.
--   * The day a trial ends, passed on to the payment provider: a shop whose provider did not answer waits, at most an hour. No date and no amount changes.
-- An old worker works as before (it does not report failures, and does not read the new fields). Grants are unchanged. No row changes when this runs.
-- Way back (this one BEFORE 20261231998806): deploy the previous worker, then create the functions again as in 20261202090200 (lapse_due, public_intake_due), 20261231997878 (contact_due), 20261231998230 (support_asks_due), 20261129090100 (trial_clocks_due) and
-- 20261231998806 (claim_failed, mail_failed), 20261231800000 (gcal_connected) and 20261231992360 (cal_outlook_connected); delete the rows of the new kinds from workspace.claim_waits, drop claim_waits_shop_check, set workspace_id not null
-- and put the kind check of 20261231998806 back.

alter table workspace.claim_waits drop constraint claim_waits_kind_check;
alter table workspace.claim_waits add constraint claim_waits_kind_check
  check (kind in ('auto_reply', 'away_reply', 'lead_read', 'google_calendar', 'outlook', 'templates', 'line_refund', 'mail_lapse', 'mail_pending', 'mail_trial', 'mail_usage', 'mail_receipt',
                  'trial_clock', 'lapse_erase', 'mail_erasure', 'mail_support', 'mail_contact', 'mail_waitlist', 'mail_grievance', 'mail_grievance_ack'));
-- what comes from a public form belongs to no shop; everything else does
alter table workspace.claim_waits alter column workspace_id drop not null;
alter table workspace.claim_waits add constraint claim_waits_shop_check check ((workspace_id is null) = (kind in ('mail_contact', 'mail_waitlist', 'mail_grievance', 'mail_grievance_ack')));

create or replace function public.scheduler_claim_failed(p_kind text, p_ref uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_tenant uuid;
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_ref is null or p_kind is null or p_kind not in ('auto_reply', 'away_reply', 'lead_read', 'google_calendar', 'outlook', 'templates', 'line_refund', 'trial_clock', 'lapse_erase') then
    perform app.scheduler_error('invalid');
  end if;
  v_tenant := case
    when p_kind in ('auto_reply', 'away_reply') then (select e.tenant_id from public.enquiries e where e.id = p_ref)
    when p_kind = 'lead_read' then (select l.tenant_id from public.leads l where l.id = p_ref)
    else (select t.id from public.tenants t where t.id = p_ref) end;
  if v_tenant is null then
    perform app.scheduler_error('reference');
  end if;
  return app.claim_wait(p_kind, p_ref, v_tenant, case when p_kind in ('auto_reply', 'away_reply', 'line_refund', 'trial_clock', 'lapse_erase') then app.outbox_now() else now() end,   -- the clock its pass reads
    case when p_kind in ('auto_reply', 'away_reply') then 15 when p_kind in ('lead_read', 'templates') then 180 else 60 end,   -- a customer waits for a reply
    p_kind = 'lead_read' and exists (select 1 from public.lead_profiles p join workspace.claim_waits x on x.kind = 'lead_read' and x.ref = p.lead_id where p.lead_id = p_ref and p.ai_read_at > x.last_at));
end;
$$;

create or replace function public.scheduler_mail_failed(p_kind text, p_tenant_id uuid, p_ref uuid, p_sent integer) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_ref is null or p_kind is null or p_sent is null or p_sent not between 0 and 2
     or p_kind not in ('mail_lapse', 'mail_pending', 'mail_trial', 'mail_usage', 'mail_receipt', 'mail_erasure', 'mail_support', 'mail_contact', 'mail_waitlist', 'mail_grievance', 'mail_grievance_ack') then
    perform app.scheduler_error('invalid');
  end if;
  if p_kind in ('mail_contact', 'mail_waitlist', 'mail_grievance', 'mail_grievance_ack') then   -- from a public form: no shop, and the row must be there
    if p_tenant_id is not null then
      perform app.scheduler_error('invalid');
    end if;
    if not (case p_kind when 'mail_contact' then exists (select 1 from privacy.contact_requests c where c.id = p_ref)
                       when 'mail_waitlist' then exists (select 1 from privacy.waitlist_entries w where w.id = p_ref)
                       else exists (select 1 from privacy.public_grievances g where g.id = p_ref) end) then
      perform app.scheduler_error('reference');
    end if;
  elsif p_tenant_id is null or not exists (select 1 from public.tenants t where t.id = p_tenant_id) then
    perform app.scheduler_error('reference');
  end if;
  -- what a person waits for on our side comes back within half an hour, the rest within six hours
  return app.claim_wait(p_kind, p_ref, p_tenant_id, app.outbox_now(), case when p_kind in ('mail_support', 'mail_contact', 'mail_waitlist', 'mail_grievance') then 30 else 360 end, false, p_sent);
end;
$$;
comment on function public.scheduler_mail_failed(text, uuid, uuid, integer) is 'A mail (to the owners of a shop, or about a public form: then without a shop) could not be sent or marked: it waits 2, 4, 8 ... minutes, with who has it already. The scheduler account only.';

create or replace function public.scheduler_lapse_due(p_limit integer default 20) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_now timestamptz := app.outbox_now();
begin
  if not app.is_scheduler() then
    perform app.privacy_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 100 then
    perform app.privacy_error('invalid');
  end if;
  if not app.lapse_erasure_enabled() then
    return jsonb_build_object('warn', '[]'::jsonb, 'erase', '[]'::jsonb);
  end if;
  return jsonb_build_object(
    'warn', coalesce((select jsonb_agg(to_jsonb(w)) from (
        select t.id as tenant_id, t.name as tenant_name, x.erase_at, (x.erase_at at time zone 'Asia/Kolkata')::date::text as erase_on,
               coalesce((select a.main_language from public.assistant_settings a where a.tenant_id = t.id and a.main_language in ('en', 'te', 'hi')), 'en') as language,
               coalesce((select jsonb_agg(u.email order by u.email) from public.memberships m join auth.users u on u.id = m.user_id where m.tenant_id = t.id and m.role = 'owner' and u.email is not null), '[]'::jsonb) as emails,
               x.wait_ref, 0 as sent   -- never "all have it" from an earlier try: the mark allows an erasure, so it follows a pass that mailed every owner there is now
          from public.tenants t
          cross join lateral (select e.erase_at, app.mail_ref('mail_erasure', t.id, extract(epoch from e.erase_at)::text) as wait_ref from (select app.lapse_erase_at(t.id) as erase_at) e) x
         where x.erase_at is not null and v_now >= x.erase_at - interval '48 hours'
           and not exists (select 1 from privacy.lapse_erasures l where l.workspace_id = t.id and l.erase_at = x.erase_at and l.warned_at is not null)
           and not exists (select 1 from workspace.claim_waits q where q.kind = 'mail_erasure' and q.ref = x.wait_ref and q.next_at > v_now)   -- failed a moment ago: not before its time
         order by t.id limit p_limit) w), '[]'::jsonb),
    'erase', coalesce((select jsonb_agg(jsonb_build_object('tenant_id', l.workspace_id)) from (
        select l0.workspace_id from privacy.lapse_erasures l0
         where l0.erased_at is null and l0.warned_at is not null and l0.warned_at <= v_now - interval '48 hours' and l0.erase_at <= v_now
           and l0.erase_at is not distinct from app.lapse_erase_at(l0.workspace_id)
           and not exists (select 1 from workspace.claim_waits q where q.kind = 'lapse_erase' and q.ref = l0.workspace_id and q.next_at > v_now)
         order by l0.erase_at, l0.workspace_id limit p_limit) l), '[]'::jsonb));
end;
$$;

create or replace function public.scheduler_public_intake_due(p_limit integer default 20) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_now timestamptz := app.outbox_now();
begin
  if not app.is_scheduler() then
    perform app.privacy_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 100 then
    perform app.privacy_error('invalid');
  end if;
  return jsonb_build_object(
    'grievances', coalesce((select jsonb_agg(to_jsonb(g) order by g.received_at) from (
        select x.id, x.reference, x.name, x.contact, x.kind, x.details, x.language, x.received_at, (x.due_at at time zone 'Asia/Kolkata')::date::text as due_on, n.need_inbox, n.need_ack,
               coalesce((select q.sent from workspace.claim_waits q where q.kind = 'mail_grievance' and q.ref = x.id), 0) as inbox_sent,
               coalesce((select q.sent from workspace.claim_waits q where q.kind = 'mail_grievance_ack' and q.ref = x.id), 0) as ack_sent
          from privacy.public_grievances x
          cross join lateral (select
               (x.inbox_sent_at is null and not exists (select 1 from workspace.claim_waits q where q.kind = 'mail_grievance' and q.ref = x.id and q.next_at > v_now)) as need_inbox,
               (x.ack_sent_at is null and x.contact like '%@%' and not exists (select 1 from workspace.claim_waits q where q.kind = 'mail_grievance_ack' and q.ref = x.id and q.next_at > v_now)) as need_ack) n
         where n.need_inbox or n.need_ack
         order by exists (select 1 from workspace.claim_waits q where q.kind in ('mail_grievance', 'mail_grievance_ack') and q.ref = x.id), x.received_at   -- without a failure first
         limit p_limit) g), '[]'::jsonb),
    'waitlist', coalesce((select jsonb_agg(to_jsonb(w) order by w.created_at) from (
        select x.id, x.name, x.business_type, x.city, x.phone, x.email, x.language, x.marketing_opt_in, x.created_at,
               coalesce((select q.sent from workspace.claim_waits q where q.kind = 'mail_waitlist' and q.ref = x.id), 0) as sent
          from privacy.waitlist_entries x
         where x.inbox_sent_at is null and not exists (select 1 from workspace.claim_waits q where q.kind = 'mail_waitlist' and q.ref = x.id and q.next_at > v_now)
         order by x.created_at limit p_limit) w), '[]'::jsonb));
end;
$$;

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
    select c.id, c.reference, c.business_kind, c.good_time, c.created_at, c.name, c.phone, c.email, c.sells, c.call_ok,
           coalesce((select q.sent from workspace.claim_waits q where q.kind = 'mail_contact' and q.ref = c.id), 0) as sent
      from privacy.contact_requests c
     where c.notified_at is null and not exists (select 1 from workspace.claim_waits q where q.kind = 'mail_contact' and q.ref = c.id and q.next_at > app.outbox_now())
     order by c.created_at limit least(greatest(coalesce(p_limit, 20), 1), 100)) x), '[]'::jsonb);
end $$;

create or replace function public.scheduler_support_asks_due(p_limit integer default 20) returns jsonb language plpgsql stable security definer set search_path = '' as
$$
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.workspace_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 100 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  return coalesce((
    select jsonb_agg(row_to_json(d)::jsonb)
      from (
        select r.id, r.tenant_id, t.name as tenant_name, r.reason_text as reason, r.created_at as requested_at, r.expires_at,
               coalesce((select jsonb_agg(u.email order by u.email) from public.memberships m join auth.users u on u.id = m.user_id
                          where m.tenant_id = r.tenant_id and m.role = 'owner' and u.email is not null and u.email_confirmed_at is not null), '[]'::jsonb) as emails,
               coalesce((select q.sent from workspace.claim_waits q where q.kind = 'mail_support' and q.ref = r.id), 0) as sent
          from admin.access_requests r
          join public.tenants t on t.id = r.tenant_id
         where r.state = 'open' and r.mailed_at is null and r.expires_at > now() and r.created_at > now() - interval '24 hours'
           and not exists (select 1 from workspace.claim_waits q where q.kind = 'mail_support' and q.ref = r.id and q.next_at > app.outbox_now())
         order by r.created_at, r.id
         limit p_limit
      ) d), '[]'::jsonb);
end $$;

create or replace function public.scheduler_billing_trial_clocks_due(p_limit integer default 50) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if not app.is_scheduler() then
    perform app.billing_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 200 then
    perform app.billing_error('invalid');
  end if;
  return coalesce((
    select jsonb_agg(jsonb_build_object('tenant_id', s.tenant_id, 'provider', s.provider, 'provider_ref', s.provider_ref, 'trial_ends_at', s.trial_ends_at) order by s.trial_ends_at, s.tenant_id)
      from (select * from public.billing_subscriptions x where x.status = 'trialing' and x.trial_ends_at is not null and x.provider_clock_set_at is null
               and not exists (select 1 from workspace.claim_waits q where q.kind = 'trial_clock' and q.ref = x.tenant_id and q.next_at > app.outbox_now())   -- the provider did not answer a moment ago
             order by x.trial_ends_at, x.tenant_id limit p_limit) s), '[]'::jsonb);
end;
$$;

-- a calendar connected again: the wait belonged to the old connection
do $patch$
declare
  p record;
  v_def text;
begin
  for p in select * from (values
    ('public.scheduler_gcal_connected(uuid, uuid, text)', 'google_calendar', E'  perform app.write_audit_event(p_tenant_id, \'google_calendar.connect\','),
    ('public.scheduler_cal_outlook_connected(uuid, uuid, text)', 'outlook', E'  perform app.write_audit_event(p_tenant_id, \'calendar.connect\',')) as x (fn, kind, place)
  loop
    v_def := pg_get_functiondef(p.fn::regprocedure);
    if array_length(string_to_array(v_def, p.place), 1) <> 2 then
      raise exception '% has changed: this patch no longer fits', p.fn;
    end if;
    execute replace(v_def, p.place, format(E'  delete from workspace.claim_waits q where q.kind = %L and q.ref = p_tenant_id;\n', p.kind) || p.place);
  end loop;
end;
$patch$;
