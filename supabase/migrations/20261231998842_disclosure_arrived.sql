-- What a message that WhatsApp did not deliver still counted for (26 Dec 2026; follows 20261231998841, docs/contracts/send-on-request.md, docs/contracts/appointments.md section 7).
-- 'sent' in the outbox means that Meta accepted the message; that it was not delivered comes later, by webhook. app.message_lost (998841) knows both.
--   * the line that this is an AI assistant   it goes with the first automatic message. When that message failed on delivery nobody has read it, so the next one carries it. While nothing is known yet it counts as given.
--                                             (app.outbox_submit_core, app.campaign_submit, public.trip_update_submit)
--                                             A trip update that goes as a template outside the 24 hours never carried it, so it does not count.
--   * the reminder of a visit                 a confirmation or an earlier reminder that did not arrive no longer takes its place (app.scheduler_reminder_due).
--   * the confirmation of a visit             one new attempt, five minutes after a passing fault (reported by WhatsApp, or refused for too many messages), by the worker; none after a time-out: it may have gone; never for a visit that is near, over, cancelled, put back to "booked" or moved, never when a person sent the
--                                             message, and not while the business cannot start conversations (app.visit_confirmation_again; scheduler_visit_confirmations_due / _send).
--   * the results of a campaign               a message that was not delivered is 'failed', not 'sent', and nobody "replied" or "paid" after it (campaign_results).
-- ADDITIVE for the code that runs today: no signature, role or grant changes. "attempt" in the worker's list is ignored by an older worker; it then offers the first message's id again and gets 'not_due': nothing goes twice.
-- WAY BACK: a new migration that puts back the seven patched functions (each patch below names the old text), then drops app.visit_confirmation_again, app.message_surely_lost and the column.

set local lock_timeout = '5s';   -- a busy table: give up with nothing changed
-- lost for certain. A time-out or a fault on WhatsApp's side at sending leaves open whether it went: it counts as given, and it is never sent again by itself
create function app.message_surely_lost(p_tenant uuid, p_message uuid) returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select app.message_lost(p_tenant, p_message)
     and not exists (select 1 from public.outbox_messages m where m.tenant_id = p_tenant and m.id = p_message and m.status = 'failed' and coalesce(m.failure_code, 'timeout') in ('timeout', 'adapter_error'))
$$;
revoke all on function app.message_surely_lost(uuid, uuid) from public, anon, authenticated, service_role;

alter table public.store_visits add column confirmation_retried_for timestamptz;
comment on column public.store_visits.confirmation_retried_for is 'The visit time whose confirmation was tried a second time, after the first was not delivered: there is no third.';

create function app.visit_confirmation_again(m public.store_visits, p_now timestamptz) returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select m.status = 'confirmed' and m.starts_at > p_now + interval '10 minutes' and m.confirmed_for = m.starts_at and m.confirmation_result = 'sent' and m.confirmation_retried_for is distinct from m.starts_at
     and exists (select 1 from public.outbox_messages o left join integrations.wa_message_status w on w.tenant_id = o.tenant_id and w.message_id = o.id
                  where o.tenant_id = m.tenant_id and o.id = m.confirmation_message_id and o.source = 'system' and o.created_at >= m.time_set_at and o.created_at > p_now - interval '24 hours'
                    and app.message_surely_lost(o.tenant_id, o.id) and w.error_code is distinct from 131042
                    and app.message_truth(o.tenant_id, o.id) ->> 'message_reason' in ('rate_limited', 'throughput', 'other_error')   -- refused at sending for too many messages, or reported as not delivered
                    and coalesce(w.failed_at, o.claimed_at, o.created_at) <= p_now - interval '5 minutes'
                    -- a reminder with the time went in between: that is enough
                    and not exists (select 1 from public.outbox_messages r where r.tenant_id = m.tenant_id and r.id = m.reminder_message_id and r.created_at >= o.created_at and r.status in ('queued', 'needs_approval', 'sent', 'failed')
                                       and not app.message_surely_lost(r.tenant_id, r.id)))
     and (app.wa_start_refused(m.tenant_id) is null or app.wa_window_open(m.tenant_id, m.lead_id, p_now))
$$;
revoke all on function app.visit_confirmation_again(public.store_visits, timestamptz) from public, anon, authenticated, service_role;

do $patch$
declare
  v_def  text;
  v_pair text[];
  r      record;
begin
  for r in select * from (values
    ('app.outbox_submit_core(uuid, uuid, uuid, uuid, text, text, text, text, text, boolean, boolean, uuid[], boolean, text)'::regprocedure, array[
      array[$a$x.disclosure_added and x.status in ('queued', 'needs_approval', 'sent'))$a$, $b$x.disclosure_added and x.status in ('queued', 'needs_approval', 'sent') and not app.message_lost(x.tenant_id, x.id))$b$]]),
    ('app.campaign_submit(uuid, uuid, uuid, uuid, text, text, boolean)'::regprocedure, array[
      array[$a$x.disclosure_added and x.status in ('queued', 'needs_approval', 'sent'))$a$, $b$x.disclosure_added and x.status in ('queued', 'needs_approval', 'sent') and not app.message_lost(x.tenant_id, x.id))$b$]]),
    ('public.trip_update_submit(uuid, uuid, uuid, text, text)'::regprocedure, array[
      array[$a$x.disclosure_added and x.status in ('queued', 'needs_approval', 'sent'))$a$, $b$x.disclosure_added and x.status in ('queued', 'needs_approval', 'sent') and not app.message_lost(x.tenant_id, x.id))$b$],
      -- outside the customer's 24 hours the approved template goes, with its own words: it cannot carry the line, so the line is neither added nor counted as given
      array[$a$  v_body := v_text;
$a$, $b$  v_body := v_text;
  m.id := p_message_id; m.tenant_id := p_tenant_id; m.lead_id := v_lead.id; m.contact_id := v_contact.id; m.category := 'order_status'; m.source := 'system'; m.language := p_language; m.body := v_text;
  v_dec := app.wa_send_context(m, case when app.outbox_in_quiet_hours(v_now, p_tenant_id) then app.outbox_next_open(v_now, p_tenant_id) else v_now end);
$b$],
      array[$a$  if not exists (select 1 from public.outbox_messages x where$a$, $b$  if coalesce((v_dec ->> 'window_open')::boolean or not (v_dec -> 'template') ? 'variables', true)
     and not exists (select 1 from public.outbox_messages x where$b$]]),
    ('app.scheduler_reminder_due(public.store_visits, text, timestamptz, jsonb)'::regprocedure, array[
      array[$a$and x.created_at >= ((m.visit_date - 1)$a$, $b$and not app.message_surely_lost(x.tenant_id, x.id) and x.created_at >= ((m.visit_date - 1)$b$],
      array[$a$and x.created_at >= m.starts_at - make_interval$a$, $b$and not app.message_surely_lost(x.tenant_id, x.id) and x.created_at >= m.starts_at - make_interval$b$]]),
    ('public.scheduler_visit_confirmations_due(uuid, integer)'::regprocedure, array[
      array[$a$'moved', exists ($a$, $b$'attempt', case when v.confirmed_for = v.starts_at then 2 else 1 end, 'moved', exists ($b$],
      array[$a$o.id = v.confirmation_message_id and o.status = 'sent')$a$, $b$o.id = v.confirmation_message_id and o.status = 'sent' and not app.message_lost(o.tenant_id, o.id))$b$],
      array[$a$and x.confirmed_for is distinct from x.starts_at$a$, $b$and (app.visit_confirmation_again(x, v_now) or (x.confirmed_for is distinct from x.starts_at$b$],
      array[$a$and o.created_at >= x.time_set_at)$a$, $b$and o.created_at >= x.time_set_at)))$b$]]),
    ('public.scheduler_visit_confirmation_send(uuid, uuid, timestamptz, uuid, text, text, boolean)'::regprocedure, array[
      array[$a$  v_result text;
begin$a$, $b$  v_result text;
  v_again  boolean;
begin$b$],
      array[$a$  if not app.scheduler_tenant_on(p_tenant_id) or m.status not in$a$, $b$  v_again := app.visit_confirmation_again(m, v_now) and p_message_id <> m.confirmation_message_id;   -- the first was not delivered: once more, as a message of its own
  if not app.scheduler_tenant_on(p_tenant_id) or m.status not in$b$],
      array[$a$or m.confirmed_for is not distinct from m.starts_at then$a$, $b$or (m.confirmed_for is not distinct from m.starts_at and not v_again) then$b$],
      array[$a$confirmation_result = v_result,$a$, $b$confirmation_result = v_result, confirmation_retried_for = case when v_again then m.starts_at end,$b$],
      array[$a$confirmation_result = v_why,$a$, $b$confirmation_result = v_why, confirmation_retried_for = case when v_again then m.starts_at end,$b$]]),
    ('public.campaign_results(uuid, uuid)'::regprocedure, array[
      array[$a$case when w.status in ('delivered', 'read') then w.status else 'sent' end$a$, $b$case when w.status in ('delivered', 'read') then w.status when app.message_lost(s.tenant_id, m.id) then 'failed' else 'sent' end$b$],
      array[$a$end as why,
           m.sent_at$a$, $b$end as why,
           case when not app.message_lost(s.tenant_id, m.id) then m.sent_at end as sent_at$b$]])
  ) as x(fn, pairs) loop
    v_def := pg_get_functiondef(r.fn);
    foreach v_pair slice 1 in array r.pairs loop
      if char_length(v_def) - char_length(replace(v_def, v_pair[1], '')) <> char_length(v_pair[1]) then
        raise exception 'disclosure arrived: % is not the one this migration was written for: %', r.fn, left(v_pair[1], 60);
      end if;
      v_def := replace(v_def, v_pair[1], v_pair[2]);
    end loop;
    execute v_def;
  end loop;
end;
$patch$;
