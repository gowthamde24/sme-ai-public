-- A first WhatsApp message that Meta accepted and then did NOT deliver (26 Dec 2026, a real call; docs/contracts/send-on-request.md "Asked for on a call").
-- A caller asked for photos; the approved first message was accepted (outbox status 'sent') and failed seconds later (webhook, 131042 "Business eligibility payment issue"). On the next call "accepted" counted as
-- "arrived", so the caller was asked to reply to a message that never came.
--   * app.wa_error_word                 131042 is 'payment_needed' (rows from before keep 'other_error'; everything here reads the number, so they count too).
--   * app.message_lost(tenant, message) the message did not arrive: failed at sending, or accepted and then not delivered. WhatsApp can report "delivered" and "failed" for one message, in either order: it has arrived then.
--   * app.wa_start_refused(tenant)      since when this business cannot start conversations: a first message was refused for payment, none was delivered since, and no person of the business has sent one since ("Try
--                                       again"). Null = it can. First message = the customer's 24 hours were not open when it was made; whatever goes inside them is free and proves nothing, whatever its category.
--   * app.call_samples_hello(...)       what the first message of a call's photos came to: held | greeting_later | greeted. One whose delivery failed is none.
--   * app.call_samples_hello_spent(...) no further first message to this person now: WhatsApp cannot reach the number (7 days), or two failed, or one failed for a reason a new attempt does not change (24 hours).
--   * scheduler_call_samples_send       uses them. A failed first message: one new attempt where it can help, else 'no' / 'cannot_start': the call says the to-do line and writes the to-do. Photos that wait behind a
--                                       failed first message that are asked for again are taken over by the new request.
--   * scheduler_call_samples_get        "starts": false while the business cannot start conversations: the call then offers no photos on WhatsApp (someone inside their 24 hours still gets them on request).
--   * scheduler_visit_confirmation_ask  does not ask "shall we send the details on WhatsApp?" then (reason 'cannot_start').
--   * Today "Needs you"                 one item for the Owner and Admin, `whatsapp_payment_needed`, while it lasts.
--   * the same mistake on screens       visit_list (confirmation_sent, reminder_sent), visit_confirmation_preview and the morning's "WhatsApp messages sent" no longer count a message whose delivery failed.
-- ADDITIVE for the code that runs today: no signature, role or grant of an existing function changes; "starts" and the two new words are ignored by an older API. The web leaves out a Today kind it does not know.
-- WAY BACK: a new migration that puts back the six patched functions (scheduler_call_samples_send, scheduler_call_samples_get, scheduler_visit_confirmation_ask, visit_confirmation_preview, visit_list,
-- today_morning_numbers: each patch below names the old text), today_summary without the lines of whatsapp_payment_needed, and app.wa_error_word without 131042 (last in 20261117090000); then drops the five new functions and the index.

set local lock_timeout = '5s';   -- a busy table: give up with nothing changed instead of making every request wait behind the index

create or replace function app.wa_error_word(p_code integer) returns text
language sql
immutable
set search_path = ''
as $$
  select case p_code
    when 131047 then 'window_closed' when 131026 then 'unreachable' when 131049 then 'not_delivered_health' when 131056 then 'rate_limited'
    when 130429 then 'throughput' when 131048 then 'spam_limited' when 131050 then 'opted_out_marketing' when 131051 then 'unsupported_type'
    when 131053 then 'media_error' when 132000 then 'template_params' when 132001 then 'template_missing' when 132015 then 'template_paused' when 132016 then 'template_disabled'
    when 131042 then 'payment_needed'
    when 190 then 'token_expired' when 100 then 'bad_request'
    else 'other_error' end
$$;

create index wa_message_status_failed_idx on integrations.wa_message_status (tenant_id, failed_at desc) where status = 'failed';

create function app.message_lost(p_tenant uuid, p_message uuid) returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select coalesce(app.message_truth(p_tenant, p_message) ->> 'message_status' = 'failed', false)
     and not exists (select 1 from integrations.wa_message_status s where s.tenant_id = p_tenant and s.message_id = p_message and (s.delivered_at is not null or s.read_at is not null))
$$;
revoke all on function app.message_lost(uuid, uuid) from public, anon, authenticated, service_role;
comment on function app.message_lost(uuid, uuid) is 'The message did not arrive: it failed at sending, or WhatsApp accepted it and did not deliver it. One that was reported as delivered or read has arrived, also when a failure was reported before or after.';

-- ------------------------------------------------------------------------------------------------------------------------------ 1. can this business start a conversation?
create function app.wa_start_refused(p_tenant uuid) returns timestamptz
language sql
stable
security definer
set search_path = ''
as $$
  select f.failed_at
    from (select s.failed_at   -- the newest refusal for payment; a failure of another kind after it (a wrong number) does not end it
            from integrations.wa_message_status s join public.outbox_messages m on m.tenant_id = s.tenant_id and m.id = s.message_id
           where s.tenant_id = p_tenant and s.status = 'failed' and s.error_code = 131042 and s.failed_at is not null and s.delivered_at is null and s.read_at is null
             and not app.wa_window_open(m.tenant_id, m.lead_id, m.created_at)
           order by s.failed_at desc limit 1) f
   where not exists (select 1 from integrations.wa_message_status s join public.outbox_messages m on m.tenant_id = s.tenant_id and m.id = s.message_id
                      where s.tenant_id = p_tenant and coalesce(s.delivered_at, s.read_at) > f.failed_at and not app.wa_window_open(m.tenant_id, m.lead_id, m.created_at))
     and not exists (select 1 from public.outbox_messages m
                      where m.tenant_id = p_tenant and m.channel = 'whatsapp' and m.source = 'owner' and m.status in ('queued', 'sent') and m.created_at > f.failed_at
                        and not app.wa_window_open(m.tenant_id, m.lead_id, m.created_at))
$$;
revoke all on function app.wa_start_refused(uuid) from public, anon, authenticated, service_role;
comment on function app.wa_start_refused(uuid) is 'Since when WhatsApp refuses this business''s first messages for want of a payment method at Meta (131042). Null: it can start conversations, as far as we know.';

-- ------------------------------------------------------------------------------------------------------------------------------ 2. the first message of a call's photos
create function app.call_samples_hello(p_tenant uuid, p_lead uuid, p_now timestamptz) returns text
language sql
stable
security definer
set search_path = ''
as $$
  select case when o.status = 'needs_approval' then 'held' when o.status = 'queued' and o.scheduled_for > p_now + interval '5 minutes' then 'greeting_later' else 'greeted' end
    from workspace.call_samples s join public.outbox_messages o on o.tenant_id = s.tenant_id and o.id = s.hello_message_id
   where s.tenant_id = p_tenant and s.lead_id = p_lead and o.status in ('queued', 'needs_approval', 'sent') and o.created_at > p_now - interval '24 hours'
     and not app.message_lost(o.tenant_id, o.id)   -- accepted by WhatsApp and then not delivered: nothing came
   order by (o.status = 'sent') desc, o.created_at desc limit 1   -- one first message a day is enough; whether it has gone decides what the call says
$$;
revoke all on function app.call_samples_hello(uuid, uuid, timestamptz) from public, anon, authenticated, service_role;

create function app.call_samples_hello_spent(p_tenant uuid, p_lead uuid, p_now timestamptz) returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  with failed as (
    select o.created_at, app.message_truth(o.tenant_id, o.id) ->> 'message_reason' as why
      from public.outbox_messages o left join integrations.wa_message_status w on w.tenant_id = o.tenant_id and w.message_id = o.id
     where o.tenant_id = p_tenant and o.id in (select s.hello_message_id from workspace.call_samples s where s.tenant_id = p_tenant and s.lead_id = p_lead)
       and o.created_at > p_now - interval '7 days' and app.message_lost(o.tenant_id, o.id)
       and w.error_code is distinct from 131042   -- the business's own trouble, not this person's: app.wa_start_refused
       and o.created_at > coalesce(app.wa_last_inbound(p_tenant, p_lead, p_now), '-infinity'))   -- they have written since: they can be reached
  select coalesce(bool_or(f.why in ('unreachable', 'recipient_unreachable'))
                  or count(*) filter (where f.created_at > p_now - interval '24 hours') >= 2
                  or bool_or(f.created_at > p_now - interval '24 hours' and f.why not in ('rate_limited', 'throughput', 'timeout', 'adapter_error', 'send_failed', 'other_error')), false)
    from failed f
$$;
revoke all on function app.call_samples_hello_spent(uuid, uuid, timestamptz) from public, anon, authenticated, service_role;

do $patch$
declare
  v_def  text;
  v_pair text[];
  r      record;
begin
  for r in select * from (values
    ('public.scheduler_call_samples_send(uuid, uuid, text, jsonb, jsonb, uuid[], text, text)'::regprocedure, array[
      -- photos that wait behind a first message that never arrived may be asked for again in the same call
      array[$a$where s.tenant_id = p_tenant_id and s.call_id = p_call_id;
    v_photos := app.call_samples_usable$a$,
            $b$where s.tenant_id = p_tenant_id and s.call_id = p_call_id and s.state <> 'cancelled' and (s.state <> 'waiting' or app.call_samples_hello(p_tenant_id, s.lead_id, v_now) is not null);
    v_photos := app.call_samples_usable$b$],
      array[$a$      select case when o.status = 'needs_approval' then 'held' when o.status = 'queued' and o.scheduled_for > v_now + interval '5 minutes' then 'greeting_later' else 'greeted' end into v_out
        from workspace.call_samples s join public.outbox_messages o on o.tenant_id = s.tenant_id and o.id = s.hello_message_id
       where s.tenant_id = p_tenant_id and s.lead_id = v_lead and o.status in ('queued', 'needs_approval', 'sent') and o.created_at > v_now - interval '24 hours'
       order by (o.status = 'sent') desc, o.created_at desc limit 1;   -- one first message a day is enough; whether it has gone decides what the call says
$a$, $b$      v_out := app.call_samples_hello(p_tenant_id, v_lead, v_now);
$b$],
      array[$a$    if not v_open and v_out is null then
$a$, $b$    if not v_open and v_out is null then
      if app.wa_start_refused(p_tenant_id) is not null or app.call_samples_hello_spent(p_tenant_id, v_lead, v_now) then
        perform app.call_samples_no('cannot_start');   -- another first message would not arrive either: a to-do
      end if;
      -- what still waits behind a first message that never arrived: these photos wait with the new one, so an answer sends them once
      update workspace.call_samples s set state = 'cancelled', updated_at = v_now
       where s.tenant_id = p_tenant_id and s.lead_id = v_lead and s.state = 'waiting' and s.photo_ids <@ v_photos;
      update workspace.call_samples s set photo_ids = array(select x.p from unnest(s.photo_ids) with ordinality as x(p, n) where x.p <> all (v_photos) order by x.n), updated_at = v_now
       where s.tenant_id = p_tenant_id and s.lead_id = v_lead and s.state = 'waiting' and s.photo_ids && v_photos;
$b$]]),
    ('public.scheduler_call_samples_get(uuid)'::regprocedure, array[
      array[$a$             order by i.updated_at desc, i.id limit 300) x), '[]'::jsonb));$a$,
            $b$             order by i.updated_at desc, i.id limit 300) x), '[]'::jsonb))
         || case when app.wa_start_refused(p_tenant_id) is not null then '{"starts": false}'::jsonb else '{}'::jsonb end;$b$]]),
    ('public.scheduler_visit_confirmation_ask(uuid, text, jsonb, jsonb)'::regprocedure, array[
      array[$a$  return jsonb_build_object('ask', v_check ->> 'reason' is null, 'reason', v_check ->> 'reason');$a$,
            $b$  if v_check ->> 'reason' is null and not (v_check ->> 'open')::boolean and app.wa_start_refused(p_tenant_id) is not null then
    return jsonb_build_object('ask', false, 'reason', 'cannot_start');   -- their "yes" would be followed by nothing
  end if;
  return jsonb_build_object('ask', v_check ->> 'reason' is null, 'reason', v_check ->> 'reason');$b$]]),
    ('public.visit_confirmation_preview(uuid, uuid, uuid, uuid)'::regprocedure, array[
      array[$a$  v_why := coalesce(m.confirmation_result, v_check ->> 'reason');$a$,
            $b$  v_why := case when m.confirmation_result = 'sent' and app.message_lost(p_tenant_id, m.confirmation_message_id) then 'failed'
                else coalesce(m.confirmation_result, v_check ->> 'reason') end;$b$],
      array[$a$'when', case when m.confirmation_result = 'sent' then 'done'$a$, $b$'when', case when v_why = 'sent' then 'done'$b$]]),
    ('public.visit_list(uuid, date, date, boolean, text, uuid, uuid)'::regprocedure, array[
      array[$a$exists (select 1 from public.outbox_messages m where m.id = v.confirmation_message_id and m.status = 'sent') as confirmation_sent$a$,
            $b$(exists (select 1 from public.outbox_messages m where m.id = v.confirmation_message_id and m.status = 'sent') and not app.message_lost(v.tenant_id, v.confirmation_message_id)) as confirmation_sent$b$],
      array[$a$exists (select 1 from public.outbox_messages m where m.id = v.reminder_message_id and m.status = 'sent') as reminder_sent$a$,
            $b$(exists (select 1 from public.outbox_messages m where m.id = v.reminder_message_id and m.status = 'sent') and not app.message_lost(v.tenant_id, v.reminder_message_id)) as reminder_sent$b$]]),
    ('app.today_morning_numbers(uuid, timestamptz, timestamptz)'::regprocedure, array[
      array[$a$and o.sent_at >= p_from and o.sent_at < p_to)$a$,
            $b$and o.sent_at >= p_from and o.sent_at < p_to
                          and not exists (select 1 from integrations.wa_message_status w where w.tenant_id = o.tenant_id and w.message_id = o.id and w.status = 'failed' and w.delivered_at is null and w.read_at is null))$b$]])
  ) as x(fn, pairs) loop
    v_def := pg_get_functiondef(r.fn);
    foreach v_pair slice 1 in array r.pairs loop
      if char_length(v_def) - char_length(replace(v_def, v_pair[1], '')) <> char_length(v_pair[1]) then
        raise exception 'first message not arrived: % is not the one this migration was written for: %', r.fn, left(v_pair[1], 60);
      end if;
      v_def := replace(v_def, v_pair[1], v_pair[2]);
    end loop;
    execute v_def;
  end loop;
end;
$patch$;

-- ------------------------------------------------------------------------------------------------------------------------------ 3. Today "Needs you": once, while it lasts
create function app.today_whatsapp_payment_needed(p_tenant uuid) returns table (id uuid, at timestamptz)
language sql
stable
security definer
set search_path = ''
as $$
  select md5('whatsapp_payment_needed:' || p_tenant::text)::uuid, x.since
    from (select app.wa_start_refused(p_tenant) as since where auth.uid() is not null and app.has_tenant_role(p_tenant, array['owner', 'admin']::public.app_role[])) x
   where x.since is not null and exists (select 1 from integrations.whatsapp_accounts a where a.tenant_id = p_tenant and a.status = 'active')
$$;
revoke all on function app.today_whatsapp_payment_needed(uuid) from public;
grant execute on function app.today_whatsapp_payment_needed(uuid) to authenticated;   -- today_summary runs as the caller; this answers the caller's own workspace and only for its Owner and Admin

do $patch$
declare
  v_def    text := pg_get_functiondef('public.today_summary(uuid)'::regprocedure);
  v_marker constant text := E'      from app.today_credits_low(p_tenant_id) cl\n     where v_decider\n';
begin
  if position(v_marker in v_def) = 0 then
    raise exception 'needs-you: the Today function is not the one this migration expects';
  end if;
  execute replace(v_def, v_marker, v_marker
    || E'    union all\n'
    || E'    select ''whatsapp_payment_needed'', wp.id, ''WhatsApp''::text, null::text, ''followup_desk'', ''payment'', null::bigint, wp.at, ''whatsapp'', p_tenant_id\n'
    || E'      from app.today_whatsapp_payment_needed(p_tenant_id) wp\n'
    || E'     where v_decider\n');
end
$patch$;
