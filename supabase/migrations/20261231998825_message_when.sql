-- When will my message go? (owner, 25 Dec 2026, 23:44 India time: "send a message to Gowtham" was answered "in 30 seconds"; the outbox then held it for the morning.)
--
--   1. public.outbox_approve_said    by night the message is queued for the end of the quiet hours AT ONCE, not for 30 seconds and moved later by the worker. The answer can then say the real time, and Undo works until that time.
--                                    By day, and where the claim would let it through at night, nothing changes. The quiet hours themselves are not changed.
--   2. public.outbox_send_now        NEW: "send now" beside Undo. Same people as Undo (Owner, Admin). It only makes the message due; the caller then runs the usual claim, which checks every block again and gives a message to ONE
--                                    dispatcher. Twice, or together with the timer, is therefore still one message. It never skips the quiet hours.
--   3. public.outbox_quiet_until     NEW: {"goes_at": the end of the quiet hours we are in | null}
--   4. app.outbox_says_ai            NEW: the text itself introduces the AI assistant (en, te, hi, kn). app.outbox_submit_core then does not add "This message is from the business's AI assistant." a second time. In doubt: false, the line is added.
--   5. conversation_thread / _list   new fields only: `goes_at` (a message that waits for the morning), list `reply_state` (sent | waiting_morning | waiting | waiting_approval | null) and `last_kind`, item `kind`.
--   6. a customer who DELETES a message (kept as an enquiry with the body "[revoke]") is shown as deleted, and that event alone makes no chat unread, "needs you" or open again (list, thread, sidebar count).
-- No table, no setting, no stored row is changed.
--
-- ORDER OF GOING LIVE: this migration FIRST, then the API (then the web).
--   * Today's API on the migrated database works: it calls only functions with unchanged signatures and passes the new fields through. By night it still SAYS "in 30 seconds" and "On its way" (its own words), while the message waits
--     for the morning exactly as it does today; Undo then works all night. The AI line is no longer doubled and a deleted message no longer reads "[revoke]" at once.
--   * The new API on the old database: do not do this. "Send now" answers an error, and the assistant would say "in 30 seconds" at night as today (nothing is sent wrongly).
-- Way back: the API first; then the old bodies of the patched functions (each new text replaced by its old one, exactly once), public.outbox_approve_said from 20261231840000, and drop the functions made here.

create function pg_temp.patch_998825(p_sig regprocedure, p_pairs text[][], p_mark text) returns void language plpgsql as $$
declare
  v_def text := pg_get_functiondef(p_sig);
  i int;
begin
  if position(p_mark in v_def) > 0 then
    raise exception 'message when: % already has the change', p_sig;
  end if;
  for i in 1 .. array_length(p_pairs, 1) loop
    if (length(v_def) - length(replace(v_def, p_pairs[i][1], ''))) / length(p_pairs[i][1]) <> 1 then
      raise exception 'message when: % is not the function this migration expects (anchor %)', p_sig, i;
    end if;
    v_def := replace(v_def, p_pairs[i][1], p_pairs[i][2]);
  end loop;
  execute v_def;
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ helpers
-- would the claim hold this message at that moment? The same three questions as app.outbox_claim_due_core asks.
create function app.outbox_held_by_night(m public.outbox_messages, p_at timestamptz) returns boolean
language sql
stable
set search_path = ''
as $$
  select app.outbox_in_quiet_hours(p_at, m.tenant_id)
     and not app.outbox_active_conversation(m.tenant_id, m.lead_id, m.category, coalesce(m.decided_at, p_at))
     and not ((m.source = 'owner' or m.decided_by is not null) and app.outbox_person_window(m.tenant_id, m.contact_id, m.category, p_at))
$$;
revoke all on function app.outbox_held_by_night(public.outbox_messages, timestamptz) from public, anon, authenticated, service_role;

-- the morning a queued message waits for. Quiet hours end on a whole hour from 7 to 10 (outbox_settings), and nothing else schedules a message for such an exact moment (a grace window ends on the second it was asked for).
create function app.outbox_goes_at(p_status text, p_scheduled timestamptz) returns timestamptz
language sql
stable
set search_path = ''
as $$
  select case when p_status = 'queued' and p_scheduled > app.outbox_now() and p_scheduled = date_trunc('hour', p_scheduled at time zone 'Asia/Kolkata') at time zone 'Asia/Kolkata'
                   and extract(hour from p_scheduled at time zone 'Asia/Kolkata') between 7 and 10 then p_scheduled end
$$;
revoke all on function app.outbox_goes_at(text, timestamptz) from public, anon, authenticated, service_role;

-- ------------------------------------------------------------------------------------------------------------------------------ 1. the owner's own words approve it
create or replace function public.outbox_approve_said(p_tenant_id uuid, p_message_id uuid, p_hold_seconds integer default 30) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid  uuid := auth.uid();
  v_now  timestamptz := app.outbox_now();
  v_at   timestamptz;
  m      public.outbox_messages;
  c      public.contacts;
  v_hard text;
begin
  if v_uid is null or p_tenant_id is null or p_message_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.outbox_error('deny');
  end if;
  if p_hold_seconds is null or p_hold_seconds not between 0 and 86400 then
    perform app.outbox_error('invalid');
  end if;
  select * into m from public.outbox_messages x where x.id = p_message_id and x.tenant_id = p_tenant_id for update;
  if not found then
    perform app.outbox_error('reference');
  end if;
  if m.source <> 'assistant' or m.status <> 'needs_approval' then
    perform app.outbox_error('state');
  end if;
  if m.contact_id is not null then
    perform pg_advisory_xact_lock(hashtextextended('outbox:' || m.contact_id::text, 0));
    select * into c from public.contacts x where x.id = m.contact_id and x.tenant_id = p_tenant_id;
  end if;
  v_hard := case when c.id is null then 'no_contact' else app.outbox_hard_block(p_tenant_id, c, m.id, v_now) end;
  if v_hard is not null then
    update public.outbox_messages set status = 'blocked', reason = v_hard, decided_by = v_uid, decided_at = v_now, scheduled_for = null
     where id = m.id returning * into m;
    return app.outbox_row_json(m, false);
  end if;
  v_at := v_now + make_interval(secs => p_hold_seconds);
  m.decided_by := v_uid;
  m.decided_at := v_now;
  -- 998825: the grace window ends in the quiet hours: say so now. (A hold of hours is for the owner's own WhatsApp: the system does not send it, its time stays.)
  if p_hold_seconds <= 600 and app.outbox_held_by_night(m, v_at) then
    v_at := app.outbox_next_open(v_at, p_tenant_id);
  end if;
  update public.outbox_messages
     set status = 'queued', reason = 'owner_approved', decided_by = v_uid, decided_at = v_now, scheduled_for = v_at
   where id = m.id returning * into m;
  return app.outbox_row_json(m, false);
end;
$$;

-- ------------------------------------------------------------------------------------------------------------------------------ 2. send now
create function public.outbox_send_now(p_tenant_id uuid, p_message_id uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid uuid := auth.uid();
  v_now timestamptz := app.outbox_now();
  m     public.outbox_messages;
begin
  if v_uid is null or p_tenant_id is null or p_message_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.outbox_error('deny');
  end if;
  select * into m from public.outbox_messages x where x.id = p_message_id and x.tenant_id = p_tenant_id for update;
  if not found then
    perform app.outbox_error('reference');
  end if;
  if m.status in ('sent', 'failed') or (m.status = 'blocked' and m.reason <> 'owner_rejected') or (m.status = 'queued' and m.claimed_at is not null) then
    return app.outbox_row_json(m, true);   -- it went, or could not go, or somebody is handing it over (or will take it up again): nothing to do twice
  end if;
  if m.status <> 'queued' or m.reason not in ('owner_approved', 'auto_allowed', 'quiet_hours') then
    perform app.outbox_error('state');   -- undone, or waiting for a person's approval
  end if;
  if app.outbox_held_by_night(m, v_now) then
    if m.scheduled_for > app.outbox_next_open(v_now, p_tenant_id) then
      perform app.outbox_error('state');   -- held for the owner's own WhatsApp
    end if;
    if m.scheduled_for is distinct from app.outbox_next_open(v_now, p_tenant_id) then
      update public.outbox_messages set scheduled_for = app.outbox_next_open(v_now, p_tenant_id) where id = m.id returning * into m;
    end if;
    return app.outbox_row_json(m, false);
  end if;
  -- the morning it waits for may be ahead although it could go now (the customer wrote meanwhile); any other time more than ten minutes ahead is a hold for the owner's own WhatsApp
  if m.scheduled_for > v_now + interval '10 minutes' and app.outbox_goes_at(m.status::text, m.scheduled_for) is null then
    perform app.outbox_error('state');
  end if;
  if m.scheduled_for is null or m.scheduled_for > v_now then
    update public.outbox_messages set scheduled_for = v_now where id = m.id returning * into m;
  end if;
  return app.outbox_row_json(m, false);
end;
$$;
revoke all on function public.outbox_send_now(uuid, uuid) from public, anon;
grant execute on function public.outbox_send_now(uuid, uuid) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ 3. is it night for this business?
create function public.outbox_quiet_until(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_now timestamptz := app.outbox_now();
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.outbox_error('deny');
  end if;
  return jsonb_build_object('goes_at', case when app.outbox_in_quiet_hours(v_now, p_tenant_id) then app.outbox_next_open(v_now, p_tenant_id) end);
end;
$$;
revoke all on function public.outbox_quiet_until(uuid) from public, anon;
grant execute on function public.outbox_quiet_until(uuid) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ 4. the text says it itself
-- Only a sentence in which the WRITER is the AI assistant: "this is the AI assistant of/from ...", "I'm ...'s AI assistant", నేను ... AI assistant ని, मैं ... AI assistant हूँ, ನಾನು ... AI assistant. A question, a "not", an AI assistant that is
-- for sale or talked about: false, and the line is added as before. Whatever the message's language field says: owners mix them.
create function app.outbox_says_ai(p_text text) returns boolean
language sql
immutable
set search_path = ''
as $$
  with s as (
    select regexp_replace(translate(normalize(coalesce(x, ''), NFC), U&'\2019\200C\200D', ''''), '\s+', ' ', 'g') as t
      from regexp_split_to_table(coalesce(p_text, ''), '(?<=[.!?।])\s+|\n+') x)
  select exists (
    select 1 from s
     where t !~ '\?\s*$'
       and (   (t ~* '(^|[ ,.!-])(this is|i am|i''m|it is|it''s) ((the|an|your) |[^.!?]{1,80}''s )?(virtual |friendly )?(ai|a\.i\.) assistant( (of|from|at|here|writing|calling)( |[.,!]|$)|\s*[.,!।-]|\s*$)'
                and t !~* '(^| )(not|never)( |$)|n''t( |$)|(^| )for (sale|rent)')
            or (t ~* 'message is from [^.!?]{0,80}(ai|a\.i\.) assistant\s*([.,!]|$)' and t !~* '(^| )not( |$)')
            or t ~* '(నేను|నుంచి|నుండి) ([^.!?]{0,80} )?(ai|ఏఐ) ?(assistant|అసిస్టెంట్|సహాయకుడిని|సహాయకురాలిని) ?(ని|ను|నండి|నండీ)?( అండీ| అండి)?\s*([.,!]|$)'
            or t ~* 'मैं ([^.!?।]{0,80} )?(ai|एआई) ?(assistant|असिस्टेंट|सहायक|सहायिका) (हूँ|हूं|बोल रही हूँ|बोल रहा हूँ)'
            or t ~* 'ನಾನು ([^.!?]{0,80} )?(ai|ಎಐ) ?(assistant|ಅಸಿಸ್ಟೆಂಟ್|ಸಹಾಯಕ|ಸಹಾಯಕಿ)( ಮಾತನಾಡುತ್ತಿದ್ದೇನೆ)?\s*([.,!]|$)'))
$$;
revoke all on function app.outbox_says_ai(text) from public, anon, authenticated, service_role;

select pg_temp.patch_998825('app.outbox_submit_core(uuid,uuid,uuid,uuid,text,text,text,text,text,boolean,boolean,uuid[],boolean,text)'::regprocedure, array[
  array[$q$and app.outbox_mention_ai(p_tenant_id, p_category) then$q$,
        $q$and app.outbox_mention_ai(p_tenant_id, p_category) and not app.outbox_says_ai(v_text) then   -- 998825: not twice in one message$q$]], 'app.outbox_says_ai');

-- ------------------------------------------------------------------------------------------------------------------------------ 5 and 6. the chat
-- when the customer last WROTE: the newest thing in the chat (p_last) unless that is only a message they deleted
create function app.wa_last_ask(p_tenant uuid, p_lead uuid, p_last timestamptz) returns timestamptz
language sql
stable
set search_path = ''
as $$
  select case when (select e.body from public.enquiries e where e.tenant_id = p_tenant and e.lead_id = p_lead and e.channel = 'whatsapp' and e.received_at = p_last order by e.id desc limit 1) = '[revoke]'
              then (select max(e.received_at) from public.enquiries e where e.tenant_id = p_tenant and e.lead_id = p_lead and e.channel in ('whatsapp', 'instagram') and e.body is distinct from '[revoke]')
              else p_last end
$$;
revoke all on function app.wa_last_ask(uuid, uuid, timestamptz) from public, anon, authenticated, service_role;

select pg_temp.patch_998825('public.conversation_thread(uuid,uuid,integer,timestamptz)'::regprocedure, array[
  array[$q$'text', e.body, 'channel', e.channel::text, 'by', 'customer') as j$q$,
        $q$'text', case when e.channel = 'whatsapp' and e.body = '[revoke]' then '[message deleted]' else e.body end, 'channel', e.channel::text, 'by', 'customer')
             || case when e.channel = 'whatsapp' and e.body = '[revoke]' then '{"kind": "deleted"}'::jsonb else '{}'::jsonb end as j$q$],
  array[$q$'failure_code', m.failure_code,$q$,
        $q$'failure_code', m.failure_code, 'goes_at', app.outbox_goes_at(m.status::text, m.scheduled_for),$q$],
  array[$q$select greatest(v_last,$q$,
        $q$select greatest(app.wa_last_ask(p_tenant_id, p_lead_id, v_last),$q$],
  array[$q$when v_last >= v_last_any and app.wa_person_on_phone($q$,
        $q$when app.wa_last_ask(p_tenant_id, p_lead_id, v_last) >= v_last_any and app.wa_person_on_phone($q$]], 'goes_at');

select pg_temp.patch_998825('public.conversation_list(uuid,integer,timestamptz)'::regprocedure, array[
  array[$q$'unread', z.last_in is not null and z.last_in > coalesce($q$, $q$'unread', z.ask_in is not null and z.ask_in > coalesce($q$],
  array[$q$'channel', z.channel, 'last_by', z.last_by,$q$,
        $q$'channel', z.channel, 'last_by', z.last_by, 'reply_state', z.reply_state, 'goes_at', z.goes_at, 'last_kind', case when z.preview = '[message deleted]' then 'deleted' end,$q$],
  array[$q$z.done_at >= z.last_at then 'done'$q$, $q$z.done_at >= coalesce(greatest(z.ask_in, z.last_out), z.last_at) then 'done'$q$],
  array[$q$then case when z.last_dir = 'in' then 'needs_you' else 'done' end$q$, $q$then case when z.asks then 'needs_you' else 'done' end$q$],
  array[$q$when z.last_dir = 'in' and app.wa_person_on_phone($q$, $q$when z.asks and app.wa_person_on_phone($q$],
  array[$q$when not z.assistant_enabled and z.last_dir = 'in' then$q$, $q$when not z.assistant_enabled and z.asks then$q$],
  array[$q$lo.by_word as last_by,$q$,
        $q$lo.by_word as last_by, lo.goes_at,
                 case lo.state when 'sent' then 'sent' when 'needs_approval' then 'waiting_approval' when 'queued' then case when lo.goes_at is not null then 'waiting_morning' else 'waiting' end end as reply_state,
                 ak.ask_in, ak.ask_in is not null and (lo.last_out is null or ak.ask_in > lo.last_out) as asks,$q$],
  array[$q$then li.body else lo.body end as preview$q$,
        $q$then case when li.channel = 'whatsapp' and li.body = '[revoke]' then '[message deleted]' else li.body end else lo.body end as preview$q$],
  array[$q$limit 1) li on true$q$,
        $q$limit 1) li on true
            left join lateral (select app.wa_last_ask(l.tenant_id, l.id, li.last_in) as ask_in) ak on true$q$],
  array[$q$select o.last_out, o.body, o.channel, o.by_word from ($q$, $q$select o.last_out, o.body, o.channel, o.by_word, o.state, o.goes_at from ($q$],
  array[$q$else 'assistant' end as by_word$q$, $q$else 'assistant' end as by_word, m.status::text as state, app.outbox_goes_at(m.status::text, m.scheduled_for) as goes_at$q$],
  array[$q$'whatsapp', p.id, 'phone' from$q$, $q$'whatsapp', p.id, 'phone', 'sent', null::timestamptz from$q$],
  array[$q$when r.source = 'instagram_app' then 'phone' else 'owner' end from$q$,
        $q$when r.source = 'instagram_app' then 'phone' else 'owner' end, case when r.status = 'sent' then 'sent' else 'queued' end, null::timestamptz from$q$]], 'reply_state');

select pg_temp.patch_998825('public.nav_counts(uuid)'::regprocedure, array[
  array[$q$and e.channel in ('whatsapp', 'instagram') and e.lead_id is not null group by e.lead_id) x$q$,
        $q$and e.channel in ('whatsapp', 'instagram') and e.lead_id is not null and e.body is distinct from '[revoke]' group by e.lead_id) x$q$]], '[revoke]');

drop function pg_temp.patch_998825(regprocedure, text[], text);
