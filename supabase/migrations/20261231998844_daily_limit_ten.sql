-- The daily limit of messages to one customer (27 Dec 2026, seen live: a hello and two photo messages went, and the Owner's own waiting text was refused with daily_limit. Owner: "Increase daily limit to more. Users can set that up").
--
-- 1. The usual is 10 a day, not 3, wherever nobody set it: the column's default, app.outbox_limit (no saved row), app.limits_json and public.limits_tighten (which writes the usual into a new row when another limit is tightened).
--    A saved 3 stays 3, with ONE exception. Saving automatic sending or the night hours writes the number that the page showed, so a saved 3 may be a choice or not: that cannot be told, and nothing overwrites it. But a row
--    that, by the log, only public.task_call_limit_set ever wrote (calls per day) got its 3 from the column's default, and no page of that call shows it: that one becomes 10. Every condition must hold, by the audit log, which keeps each
--    write that changed a value: the row's creation is there, every change of the row has its `calls.day_limit` event in the same transaction, and so has the last save (updated_at). A row whose creation is no longer in the log is left alone.
--    What this cannot see: the audit trigger skips a save that changes no value. If the Owner saved the message settings with an unchanged 3 and saved "calls per day" again later, only the "calls per day" saves are in the
--    log, and that 3, which may have been meant, becomes 10. Accepted: it is a higher limit, and the Owner can lower it again in Settings.
-- 2. A reply that a person typed (source 'owner', category 'reply_to_inbound': the chat's box, and the text that waited for the customer's answer) is not refused for the daily limit while the customer's WhatsApp window is open.
--    app.outbox_reply_typed says so; it is asked where the limit is applied to such a message: when it is made (app.outbox_submit_core), approved (public.outbox_decide) and sent (app.outbox_claim_due_core).
--    app.outbox_hard_block is not changed: it looks at the limit LAST, so 'daily_limit' means that the switch, STOP, erasure, the number and the consent were all in order. Quiet hours, the content rules (money, promises,
--    complaints wait for an OK) and the billing stop are as before. The typed reply still COUNTS: every automatic message, a template, a hello and a photo sent by hand keep the limit.
-- 3. The shop chooses the number itself (owner, 27 Dec 2026: "Not only up to 20, user can set up as he needs because it's their money. Some businesses might have more conversation"): any whole number from 1 (1,000,000 is the
--    technical end), or NO LIMIT. No limit is NULL in the saved row: "no row" still means the usual 10. app.outbox_limit, the settings and the limits answer null for it, and public.outbox_set_settings takes null for it.
--    Making it tighter from no limit works with any number.
-- 4. A guard that is not a setting (app.outbox_auto_spent): the assistant's replies and the system's messages that go through app.outbox_submit_core (visits, reminders, photos, the message after a missed call) stop at 100 automatic
--    messages to one customer in a day (India time), whatever the shop chose, so two machines that answer each other cannot go on without an end. A campaign message and a delivery update are made elsewhere (app.campaign_submit,
--    public.trip_update_submit): they COUNT, but are not stopped by it; nobody's answer makes another one, so they cannot loop, and the shop's own limit holds for them as before. A person's own messages are neither counted nor
--    stopped. What was there before is not enough once the shop's own limit can be off: the automatic reply had only a ceiling for the whole shop (one such chat would take every other customer's), and the message after a missed
--    call had only the daily limit. Its reason is a new word, 'auto_limit' ("Paused: very many automatic messages to this customer today. You can still write yourself."): 'daily_limit' would be untrue for a shop without a limit.
--    Where the shop's own limit is reached too, that one is named. The photos and the visit confirmation of a call answer 'daily_limit' for it as before (their callers know that word).
-- 5. The sentence at the end of the first message, "This message is from the business's AI assistant.", is that plain English one in Telugu, Hindi and Kannada messages too (owner, 27 Dec 2026, about the Telugu one: "can be in
--    english"). The message itself stays in the customer's language. When and how often it is added does not change: that goes by outbox_messages.disclosure_added, never by the words. Tamil, Malayalam and Marathi keep theirs.
--    app.outbox_disclosure_in finds the sentence in a text in its present or its earlier words, so a message that waits with the earlier one gets no second one when it is edited, and a voice note leaves out the whole of it.
--    The spoken sentence of a voice note (app.voice_disclosure) and the greeting of a call are not touched.
-- 6. The automatic replies of one whole shop stop at 5,000 in 24 hours, not 200 (planner, 27 Dec 2026, after the owner's words in 3): the guard in 4 now catches the loop. app.auto_reply_full says when it is reached; until now
--    that was silent. Today then has one item for the Owner and Admin, `auto_replies_paused`; it leaves by itself. The away message keeps its own 200.
-- Order: this first, then the API, then the web. The API and the web of before work with it, until a shop saves more than 20 or no limit, which only the new ones can do; the new API with the old database answers 422 for those.
-- One exception: the API of before cannot read a message whose reason is 'auto_limit' (a list with one in it fails), so the API follows soon after this; it takes 100 automatic messages to one customer in one day to make one.
-- No role changes.
--
-- WAY BACK, in this order (the web and the API of before cannot read a number above 20 or no limit):
--   a. write down what the shops chose: tenant_id and per_customer_daily_limit of every outbox_settings row that is null or above 20 (they are lost in b; the audit log has them too);
--   b. set those rows to 20, and rows of outbox_messages with the reason 'auto_limit' to 'daily_limit';
--   c. roll back the web, then the API (from here nobody can save such a value; do b once more for what was saved in between);
--   d. a new migration: b again, the column smallint, not null, default 3, check 1 to 20; the check of outbox_messages.reason as in 20261231998730; each text that the patches below put in, replaced with its old one; then drop
--      app.outbox_reply_typed, app.outbox_auto_spent, app.outbox_disclosure_in, app.auto_reply_full and app.today_auto_replies_paused.
--   Take care of messages that still wait (queued or needs_approval) in Telugu, Hindi or Kannada with the ENGLISH sentence at the end: the old public.outbox_edit would add a second one, in the customer's language, and the old
--   public.scheduler_voice_plan would not find the sentence and would read it aloud. Let them go, or decide them, before d; or keep the new versions of these two functions, app.outbox_disclosure and app.outbox_disclosure_in.
--   The rows that became 10 (see 1) are in the audit log (outbox_settings.update, actor system).

set local lock_timeout = '5s';   -- a busy table: give up with nothing changed

alter table public.outbox_settings
  drop constraint outbox_settings_per_customer_daily_limit_check,
  alter column per_customer_daily_limit type integer,
  alter column per_customer_daily_limit drop not null,
  alter column per_customer_daily_limit set default 10,
  add constraint outbox_settings_per_customer_daily_limit_check check (per_customer_daily_limit between 1 and 1000000);
comment on column public.outbox_settings.per_customer_daily_limit is 'The most messages to one customer in a day (India time). NULL = the shop chose no limit; no row = the usual 10.';

alter table public.outbox_messages drop constraint outbox_messages_reason_check;
alter table public.outbox_messages add constraint outbox_messages_reason_check check (reason = any (array['auto_allowed', 'quiet_hours', 'owner_approved', 'money', 'commitment', 'complaint',
  'model_flagged', 'uncertain', 'category_other', 'no_inbound_window', 'auto_off', 'switch_off', 'no_contact', 'no_phone', 'stopped', 'erased', 'no_opt_in', 'no_key', 'daily_limit', 'owner_rejected', 'send_failed',
  'campaign_approved', 'not_confirmed', 'auto_limit']));

create function app.outbox_reply_typed(p_tenant uuid, p_contact uuid, p_source text, p_category text, p_at timestamptz) returns boolean
language sql
stable
set search_path = ''
as $$
  select coalesce(p_source = 'owner' and p_category = 'reply_to_inbound' and app.outbox_person_window(p_tenant, p_contact, p_category, p_at), false)
$$;
comment on function app.outbox_reply_typed(uuid, uuid, text, text, timestamptz) is 'A reply a person typed, inside the 24 hours after the customer''s own last WhatsApp message: the daily limit does not stop it (it counts for the others).';
revoke all on function app.outbox_reply_typed(uuid, uuid, text, text, timestamptz) from public, anon, authenticated, service_role;

create function app.outbox_auto_spent(p_tenant uuid, p_contact uuid, p_source text, p_at timestamptz) returns boolean
language sql
stable
set search_path = ''
as $$
  select coalesce(p_source in ('assistant', 'system'), false)
     and (select count(*) from public.outbox_messages m
           where m.tenant_id = p_tenant and m.contact_id = p_contact and m.source in ('assistant', 'system') and m.status in ('queued', 'sent') and not app.message_surely_lost(m.tenant_id, m.id)
             and (m.created_at at time zone 'Asia/Kolkata')::date = (p_at at time zone 'Asia/Kolkata')::date) >= 100
$$;
comment on function app.outbox_auto_spent(uuid, uuid, text, timestamptz) is 'The guard against a loop, not a setting: 100 messages in a day that nobody typed, to one customer. Holds with every daily limit, also with none.';
revoke all on function app.outbox_auto_spent(uuid, uuid, text, timestamptz) from public, anon, authenticated, service_role;

create function app.outbox_disclosure_in(p_text text, p_language text) returns text
language sql
immutable
set search_path = ''
as $$
  select x.line
    from unnest(array[app.outbox_disclosure(p_language),
                      case p_language when 'te' then 'ఈ సందేశం వ్యాపారం యొక్క AI సహాయకుడి నుండి వచ్చింది.'
                                      when 'hi' then 'यह संदेश व्यवसाय के AI सहायक की ओर से है।'
                                      when 'kn' then 'ಈ ಸಂದೇಶ ವ್ಯಾಪಾರದ AI ಸಹಾಯಕರಿಂದ ಬಂದಿದೆ.' end]) with ordinality as x(line, n)
   where position(x.line in p_text) > 0
   order by (right(p_text, char_length(x.line)) = x.line) desc, x.n
   limit 1
$$;
comment on function app.outbox_disclosure_in(text, text) is 'The AI sentence that this text already has: the present one, or the one that Telugu, Hindi and Kannada messages had until 998844. Null: none.';
revoke all on function app.outbox_disclosure_in(text, text) from public, anon, authenticated, service_role;

create function app.auto_reply_full(p_tenant uuid) returns timestamptz
language sql
stable
set search_path = ''
as $$
  select case when count(*) >= 5000 then max(x.handled_at) end
    from (select d.handled_at from workspace.auto_reply_done d
           where d.workspace_id = p_tenant and d.handled_at > now() - interval '24 hours' order by d.handled_at desc limit 5000) x
$$;
comment on function app.auto_reply_full(uuid) is 'The automatic reply handled 5,000 messages of this shop in 24 hours: it pauses. The time of the last one; null = it goes on.';
revoke all on function app.auto_reply_full(uuid) from public, anon, authenticated, service_role;

create function app.today_auto_replies_paused(p_tenant uuid) returns table (id uuid, at timestamptz)
language sql
stable
security definer
set search_path = ''
as $$
  select md5('auto_replies_paused:' || p_tenant::text)::uuid, x.since
    from (select app.auto_reply_full(p_tenant) as since where auth.uid() is not null and app.has_tenant_role(p_tenant, array['owner', 'admin']::public.app_role[])) x
   where x.since is not null and exists (select 1 from workspace.auto_reply a where a.workspace_id = p_tenant and a.enabled)
$$;
revoke all on function app.today_auto_replies_paused(uuid) from public;
grant execute on function app.today_auto_replies_paused(uuid) to authenticated;   -- today_summary runs as the caller; this answers the caller's own workspace and only for its Owner and Admin

do $patch$
declare
  v_def  text;
  v_pair text[];
  r      record;
begin
  for r in select * from (values
    ('app.outbox_limit(uuid)'::regprocedure, array[
      array[$a$select coalesce((select s.per_customer_daily_limit from public.outbox_settings s where s.tenant_id = p_tenant), 3)::integer$a$,
            $b$select case when s.tenant_id is null then 10 else s.per_customer_daily_limit end from (select p_tenant as id) t left join public.outbox_settings s on s.tenant_id = t.id$b$]]),   -- null: no limit
    ('app.limits_json(uuid)'::regprocedure, array[
      array[$a$'value', coalesce(o.per_customer_daily_limit, 3), 'unit', 'messages', 'can_tighten', coalesce(o.per_customer_daily_limit, 3) > 1$a$,
            $b$'value', app.outbox_limit(p_tenant), 'unit', 'messages', 'can_tighten', app.outbox_limit(p_tenant) is distinct from 1$b$]]),
    ('public.limits_tighten(uuid, jsonb)'::regprocedure, array[
      array[$a$o.per_customer_daily_limit := 3;$a$, $b$o.per_customer_daily_limit := 10;$b$],
      array[$a$if jsonb_typeof(v) <> 'number' or (v #>> '{}') !~ '^[0-9]{1,3}$' or (v #>> '{}')::integer not between 1 and 20 then$a$,
            $b$if jsonb_typeof(v) <> 'number' or (v #>> '{}') !~ '^[0-9]{1,7}$' or (v #>> '{}')::integer not between 1 and 1000000 then$b$],
      array[$a$if (v #>> '{}')::integer < o.per_customer_daily_limit then n_limit$a$, $b$if o.per_customer_daily_limit is null or (v #>> '{}')::integer < o.per_customer_daily_limit then n_limit$b$]]),   -- from no limit, any number is tighter
    ('public.outbox_set_settings(uuid, boolean, integer, integer, integer)'::regprocedure, array[
      array[$a$or p_per_customer_daily_limit is null or p_per_customer_daily_limit not between 1 and 20$a$,
            $b$or (p_per_customer_daily_limit is not null and p_per_customer_daily_limit not between 1 and 1000000)   -- null: no limit$b$]]),
    ('app.outbox_submit_core(uuid, uuid, uuid, uuid, text, text, text, text, text, boolean, boolean, uuid[], boolean, text)'::regprocedure, array[
      array[$a$                 else app.outbox_hard_block(p_tenant_id, v_contact, null, v_now) end;
$a$, $b$                 else app.outbox_hard_block(p_tenant_id, v_contact, null, v_now) end;
  if v_hard = 'daily_limit' and app.outbox_reply_typed(p_tenant_id, v_contact.id, p_source, p_category, v_now) then
    v_hard := null;   -- 998844: a person's own reply in an open chat; the limit is the last rule, so every other one was in order
  end if;
  if v_hard is null and app.outbox_auto_spent(p_tenant_id, v_contact.id, p_source, v_now) then
    v_hard := 'auto_limit';   -- 998844: the guard against a loop
  end if;
$b$],
      array[$a$position(v_disc in v_body) = 0$a$, $b$app.outbox_disclosure_in(v_body, p_language) is null$b$]]),
    ('app.outbox_disclosure(text)'::regprocedure, array[
      array[$a$
    when 'te' then 'ఈ సందేశం వ్యాపారం యొక్క AI సహాయకుడి నుండి వచ్చింది.'
    when 'hi' then 'यह संदेश व्यवसाय के AI सहायक की ओर से है।'
    when 'kn' then 'ಈ ಸಂದೇಶ ವ್ಯಾಪಾರದ AI ಸಹಾಯಕರಿಂದ ಬಂದಿದೆ.'
$a$, $b$
$b$]]),   -- the "else" is the English one
    ('public.outbox_edit(uuid, uuid, text, text)'::regprocedure, array[
      array[$a$position(v_disc in v_text) = 0$a$, $b$app.outbox_disclosure_in(v_text, m.language) is null$b$]]),
    ('public.trip_update_submit(uuid, uuid, uuid, text, text)'::regprocedure, array[
      array[$a$position(v_disc in v_body) = 0$a$, $b$v_disc is not null and app.outbox_disclosure_in(v_body, p_language) is null$b$]]),   -- null: the shop switched the sentence off
    ('app.campaign_submit(uuid, uuid, uuid, uuid, text, text, boolean)'::regprocedure, array[
      array[$a$position(v_disc in v_body) = 0$a$, $b$v_disc is not null and app.outbox_disclosure_in(v_body, p_language) is null$b$]]),
    ('public.scheduler_voice_plan(uuid, uuid)'::regprocedure, array[
      array[$a$|| app.outbox_disclosure(m.language))$a$, $b$|| coalesce(app.outbox_disclosure_in(m.body, m.language), app.outbox_disclosure(m.language)))$b$]]),
    ('public.outbox_decide(uuid, uuid, text)'::regprocedure, array[
      array[$a$app.outbox_hard_block(p_tenant_id, c, m.id, v_now) end;
$a$, $b$app.outbox_hard_block(p_tenant_id, c, m.id, v_now) end;
  if v_hard = 'daily_limit' and app.outbox_reply_typed(p_tenant_id, m.contact_id, m.source, m.category, v_now) then
    v_hard := null;   -- 998844
  end if;
$b$]]),
    ('app.outbox_claim_due_core(uuid, integer, boolean)'::regprocedure, array[
      array[$a$app.outbox_hard_block(p_tenant_id, c, r.id, v_now) end;
$a$, $b$app.outbox_hard_block(p_tenant_id, c, r.id, v_now) end;
    if v_hard = 'daily_limit' and app.outbox_reply_typed(p_tenant_id, r.contact_id, r.source, r.category, v_now) then
      v_hard := null;   -- 998844
    end if;
$b$]]),
    ('public.scheduler_auto_reply_pending(integer)'::regprocedure, array[
      array[$a$(select count(*) from workspace.auto_reply_done d2 where d2.workspace_id = v_shop and d2.handled_at > now() - interval '24 hours') >= 200;$a$, $b$app.auto_reply_full(v_shop) is not null;$b$]]),
    ('app.auto_reply_json(uuid)'::regprocedure, array[
      array[$a$'daily_limit', 200,$a$, $b$'daily_limit', 5000,$b$]]),
    ('public.today_summary(uuid)'::regprocedure, array[
      array[$a$      from app.today_whatsapp_payment_needed(p_tenant_id) wp
     where v_decider
$a$, $b$      from app.today_whatsapp_payment_needed(p_tenant_id) wp
     where v_decider
    union all
    select 'auto_replies_paused', ap.id, 'WhatsApp'::text, null::text, 'followup_desk', 'auto_replies', null::bigint, ap.at, 'whatsapp', p_tenant_id
      from app.today_auto_replies_paused(p_tenant_id) ap
     where v_decider
$b$]]),
    ('public.scheduler_call_samples_send(uuid,uuid,text,jsonb,jsonb,uuid[],text,text)'::regprocedure, array[
      array[$a$when 'daily_limit' then 'daily_limit' else 'failed' end);$a$, $b$when 'daily_limit' then 'daily_limit' when 'auto_limit' then 'daily_limit' else 'failed' end);$b$]]),
    ('public.scheduler_visit_confirmation_send(uuid,uuid,timestamp with time zone,uuid,text,text,boolean)'::regprocedure, array[
      array[$a$when 'daily_limit' then 'daily_limit' when 'no_phone'$a$, $b$when 'daily_limit' then 'daily_limit' when 'auto_limit' then 'daily_limit' when 'no_phone'$b$]])
  ) as x(fn, pairs) loop
    v_def := pg_get_functiondef(r.fn);
    foreach v_pair slice 1 in array r.pairs loop
      if char_length(v_def) - char_length(replace(v_def, v_pair[1], '')) <> char_length(v_pair[1]) then
        raise exception 'daily limit: % is not the one this migration was written for: %', r.fn, left(v_pair[1], 60);
      end if;
      v_def := replace(v_def, v_pair[1], v_pair[2]);
    end loop;
    execute v_def;
  end loop;
end;
$patch$;

-- the rows that, by the audit log, only "calls per day" ever wrote (see 1, also for what the log does not show)
update public.outbox_settings s set per_customer_daily_limit = 10, updated_at = now()
 where s.per_customer_daily_limit = 3
   and exists (select 1 from public.audit_events e where e.tenant_id = s.tenant_id and e.entity_type = 'outbox_settings' and e.action = 'outbox_settings.create')
   and exists (select 1 from public.audit_events d where d.tenant_id = s.tenant_id and d.action = 'calls.day_limit' and d.created_at = s.updated_at)
   and not exists (select 1 from public.audit_events e
                    where e.tenant_id = s.tenant_id and e.entity_type = 'outbox_settings' and e.action like 'outbox\_settings.%'
                      and not exists (select 1 from public.audit_events d where d.tenant_id = s.tenant_id and d.action = 'calls.day_limit' and d.created_at = e.created_at));
