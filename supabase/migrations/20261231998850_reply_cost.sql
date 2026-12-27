-- What an automatic reply costs us (27 Dec 2026). docs/contracts/plans-billing.md, docs/contracts/today-summary.md.
--
-- 1. A shop that may not send (app.billing_read_only: the trial ended without a payment, the plan waits for WhatsApp, the workspace is closed) costs no model call. The outbox held its messages already, but only at the end:
--    every WhatsApp message of its customers was still read and answered by the model, and those drafts lay in the queue and went out together once the shop paid. Now it is asked first, for the automatic reply, the away
--    message and the lead reader (app.lead_reader_allowed), the only three steps of the worker that draft or read by themselves.
--    Nothing is lost: the message stays in the chat, and the notice on every page of such a shop says that messages and AI answers are off and how to go on. app.unpaid_messages_close writes down that a message got no automatic answer
--    ('shop may not send'), so messages of the unpaid time are not answered late when the shop pays; new ones are answered as usual. It leaves the last three minutes alone: the step for RESCHEDULE and CANCEL (998848)
--    reads a message first and passes over one that is written down here, and a shop that pays at this moment still answers.
--    NOT stopped: a shop whose included messages are used up (app.billing_stopped). Replies inside the customer's 24 hours are not counted there and go on, as docs/contracts/plans-billing.md says.
-- 2. ops.provider_usage takes the tokens of an automatic reply under their own word, 'auto_reply', so they can be told from calls and from questions to the assistant. Counts and paise only.
-- 3. The away message pauses at 200 in 24 hours, as before, and now Today says so: the same item as for the automatic replies (`auto_replies_paused`, one per shop), with ref 'away_message'.
-- 4. A customer who cannot get a reply costs no model call either: STOP, an erased person, no number, "Not a customer", the shop's daily limit for one customer and the guard of 100. app.auto_reply_refused asks the very rules of
--    the sending (app.outbox_hard_block, app.outbox_auto_spent) and public.scheduler_auto_reply_pending hands its word over with the message; the worker writes it down and asks no model. What fixed code does with a message
--    (a booking, the address) goes on as before. The rules at the end, when a message is made and when it is sent, are not changed.
-- Additive: the worker and the web of before work with it. A worker of after this with the database of before records no reply tokens (it logs that and goes on).
-- WAY BACK: a new migration that puts the old texts back below and drops the new functions. The rows 'shop may not send' may stay.

set local lock_timeout = '5s';   -- a busy table: give up with nothing changed

-- ------------------------------------------------------------------------------------------------------------------------------ 1. a shop that may not send
create function app.unpaid_messages_close() returns void
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_now timestamptz := app.outbox_now();
begin
  if coalesce(current_setting('transaction_read_only', true), 'off') = 'on' then
    return;   -- called while the API still takes the function that calls this for a reading one: the next pass does it
  end if;
  insert into workspace.auto_reply_done (enquiry_id, workspace_id, result, note)
  select e.id, e.tenant_id, 'skipped', 'shop may not send'
    from (select a.workspace_id as id from workspace.auto_reply a where a.enabled union select w.workspace_id from workspace.away_reply w where w.enabled) s
    cross join lateral (
      select x.id, x.tenant_id from public.enquiries x
       where x.tenant_id = s.id and x.channel = 'whatsapp' and x.received_at > v_now - interval '24 hours' and x.received_at <= v_now - interval '3 minutes'
         and not exists (select 1 from workspace.auto_reply_done d where d.enquiry_id = x.id)
         and app.billing_read_only(s.id)) e
  on conflict (enquiry_id) do nothing;
end;
$$;
comment on function app.unpaid_messages_close() is 'Messages to a shop that may not send are written down as not answered, so they are not answered late when it pays (called by the two pending functions of the worker).';
revoke all on function app.unpaid_messages_close() from public, anon, authenticated, service_role;

-- ------------------------------------------------------------------------------------------------------------------------------ 4. a customer who cannot get a reply
create function app.auto_reply_refused(p_tenant uuid, p_contact uuid, p_at timestamptz) returns text
language plpgsql
stable
set search_path = ''
as $$
declare
  c public.contacts;
begin
  select * into c from public.contacts x where x.tenant_id = p_tenant and x.id = p_contact;
  if exists (select 1 from suppression.contact_keys k join workspace.ignored_numbers i on i.tenant_id = k.tenant_id and i.phone_hmac = k.phone_hmac where k.tenant_id = p_tenant and k.contact_id = c.id) then
    return 'not_a_customer';
  end if;
  return coalesce(app.outbox_hard_block(p_tenant, c, null, p_at), case when app.outbox_auto_spent(p_tenant, c.id, 'assistant', p_at) then 'auto_limit' end);
end;
$$;
comment on function app.auto_reply_refused(uuid, uuid, timestamptz) is 'Why an automatic reply to this person could not go now, by the rules of the sending itself; null when it could.';
revoke all on function app.auto_reply_refused(uuid, uuid, timestamptz) from public, anon, authenticated, service_role;

-- ------------------------------------------------------------------------------------------------------------------------------ 3. the away message's pause
create function app.away_reply_full(p_tenant uuid) returns timestamptz
language sql
stable
set search_path = ''
as $$
  select case when count(*) >= 200 then max(x.handled_at) end
    from (select d.handled_at from workspace.away_reply_done d
           where d.workspace_id = p_tenant and d.handled_at > now() - interval '24 hours' order by d.handled_at desc limit 200) x
$$;
comment on function app.away_reply_full(uuid) is 'When the away message stopped for the day (200 in 24 hours), else null.';
revoke all on function app.away_reply_full(uuid) from public, anon, authenticated, service_role;

create function app.today_away_message_paused(p_tenant uuid) returns table (id uuid, at timestamptz)
language sql
stable
security definer
set search_path = ''
as $$
  select md5('away_message_paused:' || p_tenant::text)::uuid, x.since
    from (select app.away_reply_full(p_tenant) as since where auth.uid() is not null and app.has_tenant_role(p_tenant, array['owner', 'admin']::public.app_role[])) x
   where x.since is not null and exists (select 1 from workspace.away_reply a where a.workspace_id = p_tenant and a.enabled)
     and not exists (select 1 from app.today_auto_replies_paused(p_tenant))   -- one notice, not two
$$;
revoke all on function app.today_away_message_paused(uuid) from public, anon, service_role;
grant execute on function app.today_away_message_paused(uuid) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ 2. the ledger's word
alter table ops.provider_usage drop constraint provider_usage_ref_kind_check;
alter table ops.provider_usage add constraint provider_usage_ref_kind_check check (ref_kind in ('call', 'message', 'search', 'assistant_turn', 'auto_reply'));

-- ------------------------------------------------------------------------------------------------------------------------------ the functions that are there: each text must stand in them exactly once
do $patch$
declare
  v_def text;
  r     record;
begin
  for r in select * from (values
    ('public.scheduler_auto_reply_pending(integer)'::regprocedure, ' STABLE SECURITY DEFINER', ' VOLATILE SECURITY DEFINER'),
    ('public.scheduler_auto_reply_pending(integer)'::regprocedure,
     $a$  -- turns: the shops one by one$a$,
     $b$  perform app.unpaid_messages_close();   -- 998850
  -- turns: the shops one by one$b$),
    ('public.scheduler_auto_reply_pending(integer)'::regprocedure,
     $a$or app.auto_reply_full(v_shop) is not null;$a$,
     $b$or app.billing_read_only(v_shop) or app.auto_reply_full(v_shop) is not null;$b$),
    ('public.scheduler_auto_reply_pending(integer)'::regprocedure,
     $a$'mention_ai', app.outbox_mention_ai(r.tenant_id),$a$,
     $b$'mention_ai', app.outbox_mention_ai(r.tenant_id),
      'refused', app.auto_reply_refused(r.tenant_id, r.contact_id, v_now),$b$),
    ('public.scheduler_away_reply_pending(integer)'::regprocedure, ' STABLE SECURITY DEFINER', ' VOLATILE SECURITY DEFINER'),
    ('public.scheduler_away_reply_pending(integer)'::regprocedure,
     $a$  -- turns: the shops one by one$a$,
     $b$  perform app.unpaid_messages_close();   -- 998850
  -- turns: the shops one by one$b$),
    ('public.scheduler_away_reply_pending(integer)'::regprocedure,
     $a$continue when (select count(*) from workspace.away_reply_done d4 where d4.workspace_id = v_shop and d4.handled_at > now() - interval '24 hours') >= 200;$a$,
     $b$continue when app.billing_read_only(v_shop) or app.away_reply_full(v_shop) is not null;$b$),
    ('app.lead_reader_allowed(uuid)'::regprocedure,
     $a$app.agent_switches_on(p_tenant, 'assistant')$a$,
     $b$app.agent_switches_on(p_tenant, 'assistant') and not app.billing_read_only(p_tenant)$b$),
    ('app.auto_reply_full(uuid)'::regprocedure,
     $a$d.handled_at > now() - interval '24 hours' order by$a$,
     $b$d.handled_at > now() - interval '24 hours' and d.note is distinct from 'shop may not send' order by$b$),
    ('ops.record(uuid, text, text, numeric, text, text, timestamptz)'::regprocedure,
     $a$('call', 'message', 'search', 'assistant_turn')$a$,
     $b$('call', 'message', 'search', 'assistant_turn', 'auto_reply')$b$),
    ('public.today_summary(uuid)'::regprocedure,
     $a$      from app.today_auto_replies_paused(p_tenant_id) ap
$a$, $b$      from (select z.id, z.at, 'auto_replies'::text as ref from app.today_auto_replies_paused(p_tenant_id) z
            union all select z.id, z.at, 'away_message' from app.today_away_message_paused(p_tenant_id) z) ap
$b$),
    ('public.today_summary(uuid)'::regprocedure, $a$'followup_desk', 'auto_replies', null::bigint, ap.at$a$, $b$'followup_desk', ap.ref, null::bigint, ap.at$b$)) as x(fn, old, new) loop
    v_def := pg_get_functiondef(r.fn);
    if char_length(v_def) - char_length(replace(v_def, r.old, '')) <> char_length(r.old) then
      raise exception 'reply cost: % is not the one this migration was written for: %', r.fn, left(r.old, 60);
    end if;
    execute replace(v_def, r.old, r.new);
  end loop;
end;
$patch$;
