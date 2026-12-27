-- The chat queue: a hello that did not reach the customer does not count as sent (27 Dec 2026, seen live: the hello failed with 131042, the next message said "We sent {name} a short hello" and no new hello went).
--
-- Before: app.queued_hello (998802) asked "did a hello go in the last 24 hours?" of the outbox, where 'sent' only means that WhatsApp accepted it. The failure comes later, by webhook.
--   app.queued_hello(tenant, lead)        a hello that surely did not arrive (app.message_surely_lost, 998842: refused at sending, or accepted and reported as not delivered) is no hello. One that waits, is on its way, has
--                                         no final answer yet, or may have gone (a time-out, a fault on WhatsApp's side) still counts as 'already', so repeated presses send nothing twice.
--                                         Inside the database a new word, `hello_failed`: three hellos to this person were lost in 24 hours; no fourth now. app.wa_start_refused is not asked: a person's own try is how that refusal ends.
--   app.queued_hellos(tenant, lead)       every hello of the queue to this person, also the ones that a new try replaced.
--   app.queued_hello_send(...)            sends the hello of app.queued_hello and applies the approval of the press: the block of public.queued_reply_create (998802), moved, word for word.
--   public.queued_reply_hello_again(...)  a waiting message whose hello was lost gets a new one, by a person's press: the words stay, the time it runs out stays. Owner, Admin and Sales, with the rules of Send. When a hello is
--                                         on its way already, nothing goes and the answer is the message as it is.
--   public.queued_reply_hello(..., more)  `last` says 'failed' for a lost hello. With p_more => true also its closed `reason` (payment_needed, unreachable, ...) and `tries_used` (three were lost: none goes today); without
--                                         it the answer has the exact shape of before (an older API refuses a field it does not know). `why_not` says 'daily_limit' for the third lost one, a word that every page knows. A lost hello from before the customer's last message is no news any more.
--   app.outbox_hard_block                 the daily limit of messages to one customer no longer counts a message that surely did not arrive: three lost hellos would else hold back the very message that waits, when the
--                                         customer writes by themselves. Every sender reads this rule; each automatic one has its own limit of tries.
--   public.queued_reply_create            a fourth hello is refused as the daily limit is.
-- Order: this migration, then the API, then the web. One new column, no data changes, no role changes.
--
-- WAY BACK (a new migration): app.queued_hello and app.outbox_hard_block with the text that the patch below names as old, public.queued_reply_hello from 998802 with two arguments (put the API back first), drop public.queued_reply_hello_again; the rest may stay.

set local lock_timeout = '5s';   -- a busy table: give up with nothing changed

alter table public.queued_replies add column earlier_hello_ids uuid[] not null default '{}';
comment on column public.queued_replies.earlier_hello_ids is 'SAFE: the hellos of this message that did not arrive and were replaced by a new try. CLEAN-EXEMPT: ids';

create function app.queued_hellos(p_tenant uuid, p_lead uuid) returns setof public.outbox_messages
language sql
stable
security definer
set search_path = ''
as $$
  select o.* from public.queued_replies x cross join lateral unnest(x.earlier_hello_ids || x.template_message_id) h (id)
    join public.outbox_messages o on o.tenant_id = x.tenant_id and o.id = h.id
   where x.tenant_id = p_tenant and x.lead_id = p_lead
$$;
revoke all on function app.queued_hellos(uuid, uuid) from public, anon, authenticated, service_role;

create function app.queued_hello_send(p_tenant uuid, p_lead uuid, p_hello jsonb, p_seen text) returns uuid
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid  uuid := auth.uid();
  v_now  timestamptz := app.outbox_now();
  v_tmsg uuid := gen_random_uuid();
begin
  perform app.conversation_template_send_in(v_tmsg, p_tenant, p_lead, (p_hello ->> 'template_id')::uuid, p_hello ->> 'language');   -- an error keeps its own code
  -- the Owner or an Admin pressed Send and saw exactly these words (p_seen), with their second factor passed: that is the approval; Sales' press is not (as in an open chat); every other reason still waits for a person; the hours stay as in outbox_decide
  update public.outbox_messages m
     set status = 'queued', reason = 'owner_approved', decided_by = v_uid, decided_at = v_now,
         scheduled_for = case when app.outbox_active_conversation(p_tenant, m.lead_id, m.category, v_now) or app.outbox_person_window(p_tenant, m.contact_id, m.category, v_now) then v_now else app.outbox_next_open(v_now, p_tenant) end
   where m.id = v_tmsg and m.tenant_id = p_tenant and m.status = 'needs_approval' and m.reason = 'auto_off'
     and app.has_tenant_role(p_tenant, array['owner', 'admin']::public.app_role[]) and app.second_factor_ok() and m.body = btrim(p_seen);
  return v_tmsg;
end;
$$;
revoke all on function app.queued_hello_send(uuid, uuid, jsonb, text) from public, anon, authenticated, service_role;

do $patch$
declare
  v_def  text;
  v_pair text[];
  r      record;
begin
  for r in select * from (values
    ('app.queued_hello(uuid, uuid)'::regprocedure, array[
      array[$a$  if v_hard is not null then
$a$, $b$  if (v_hard is null or v_hard = 'daily_limit')
     and (select count(*) from app.queued_hellos(p_tenant, p_lead) o where o.created_at > v_now - interval '24 hours' and app.message_surely_lost(o.tenant_id, o.id)) >= 3 then
    return jsonb_build_object('why_not', 'hello_failed');   -- 998843: three were lost: no fourth today
  end if;
  if v_hard is not null then
$b$],
      array[$a$  if exists (select 1 from public.queued_replies x join public.outbox_messages o on o.tenant_id = x.tenant_id and o.id = x.template_message_id
              where x.tenant_id = p_tenant and x.lead_id = p_lead and x.created_at > v_now - interval '24 hours' and o.status <> 'blocked') then
$a$, $b$  if exists (select 1 from app.queued_hellos(p_tenant, p_lead) o where o.created_at > v_now - interval '24 hours' and o.status <> 'blocked' and not app.message_surely_lost(o.tenant_id, o.id)) then   -- 998843: accepted is not arrived
$b$]]),
    ('app.outbox_hard_block(uuid, public.contacts, uuid, timestamptz)'::regprocedure, array[
      array[$a$and m.id is distinct from p_exclude$a$, $b$and m.id is distinct from p_exclude and not app.message_surely_lost(m.tenant_id, m.id)$b$]]),
    ('public.queued_reply_create(uuid, uuid, text, uuid, text, text)'::regprocedure, array[
      array[$a$when 'unavailable' then 'invalid' else$a$, $b$when 'unavailable' then 'invalid' when 'hello_failed' then 'daily_limit' else$b$],
      array[$a$    v_tmsg := gen_random_uuid();
    perform app.conversation_template_send_in(v_tmsg, p_tenant_id, p_lead_id, (v_hello ->> 'template_id')::uuid, v_hello ->> 'language');   -- an error keeps its own code
    -- the Owner or an Admin pressed Send and saw exactly these words (p_hello), with their second factor passed: that is the approval; Sales' press is not (as in an open chat); every other reason still waits for a person; the hours stay as in outbox_decide
    update public.outbox_messages m
       set status = 'queued', reason = 'owner_approved', decided_by = v_uid, decided_at = v_now,
           scheduled_for = case when app.outbox_active_conversation(p_tenant_id, m.lead_id, m.category, v_now) or app.outbox_person_window(p_tenant_id, m.contact_id, m.category, v_now) then v_now else app.outbox_next_open(v_now, p_tenant_id) end
     where m.id = v_tmsg and m.tenant_id = p_tenant_id and m.status = 'needs_approval' and m.reason = 'auto_off'
       and app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) and app.second_factor_ok() and m.body = btrim(p_hello);
$a$, $b$    v_tmsg := app.queued_hello_send(p_tenant_id, p_lead_id, v_hello, p_hello);   -- 998843
$b$]])
  ) as x(fn, pairs) loop
    v_def := pg_get_functiondef(r.fn);
    foreach v_pair slice 1 in array r.pairs loop
      if char_length(v_def) - char_length(replace(v_def, v_pair[1], '')) <> char_length(v_pair[1]) then
        raise exception 'failed hello: % is not the one this migration was written for: %', r.fn, left(v_pair[1], 60);
      end if;
      v_def := replace(v_def, v_pair[1], v_pair[2]);
    end loop;
    execute v_def;
  end loop;
end;
$patch$;

-- a new hello for a message that waits
create function public.queued_reply_hello_again(p_tenant_id uuid, p_id uuid, p_hello text default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_now   timestamptz := app.outbox_now();
  v_hello jsonb;
  v_tmsg  uuid;
  q       public.queued_replies;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.composer_error('deny');
  end if;
  select * into q from public.queued_replies x where x.tenant_id = p_tenant_id and x.id = p_id;
  if not found then
    perform app.composer_error('reference');
  end if;
  perform pg_advisory_xact_lock(hashtextextended('composer:' || q.lead_id::text, 0));   -- one press at a time, with Send
  select * into q from public.queued_replies x where x.tenant_id = p_tenant_id and x.id = p_id for update;
  if q.status <> 'waiting_for_reply' or q.expires_at <= v_now then
    perform app.composer_error('not_waiting');
  end if;
  if not exists (select 1 from integrations.whatsapp_accounts a where a.tenant_id = p_tenant_id and a.status = 'active') then
    perform app.composer_error('no_whatsapp');
  end if;
  if app.wa_window_open(p_tenant_id, q.lead_id, v_now) then
    perform app.composer_error('window_open');
  end if;
  v_hello := app.queued_hello(p_tenant_id, q.lead_id);
  if v_hello ->> 'why_not' = 'already' then
    return app.queued_reply_json(q);   -- one is on its way or went: a second press sends nothing
  elsif v_hello ->> 'why_not' is not null then
    perform app.composer_error(case v_hello ->> 'why_not' when 'unavailable' then 'invalid' when 'hello_failed' then 'daily_limit' else v_hello ->> 'why_not' end);
  end if;
  v_tmsg := app.queued_hello_send(p_tenant_id, q.lead_id, v_hello, p_hello);
  update public.queued_replies x
     set earlier_hello_ids = case when x.template_message_id is null then x.earlier_hello_ids else x.earlier_hello_ids || x.template_message_id end, template_message_id = v_tmsg, continue_chat = 'sent', updated_at = v_now
   where x.id = q.id returning * into q;
  return app.queued_reply_json(q);
end;
$$;
revoke all on function public.queued_reply_hello_again(uuid, uuid, text) from public, anon, service_role;
grant execute on function public.queued_reply_hello_again(uuid, uuid, text) to authenticated;

-- the page: the hello that would go, and what became of the latest one
drop function public.queued_reply_hello(uuid, uuid);
create function public.queued_reply_hello(p_tenant_id uuid, p_lead_id uuid, p_more boolean default false) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_now  timestamptz := app.outbox_now();
  h      jsonb;
  v_why  text;
  v_lost boolean;
  m      public.outbox_messages;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.composer_error('deny');
  end if;
  if not exists (select 1 from public.leads l where l.tenant_id = p_tenant_id and l.id = p_lead_id) then
    perform app.composer_error('reference');
  end if;
  h := app.queued_hello(p_tenant_id, p_lead_id);
  v_why := case when h ->> 'why_not' = 'hello_failed' then 'daily_limit' else h ->> 'why_not' end;
  select o.* into m from public.queued_replies x cross join lateral unnest(x.earlier_hello_ids || x.template_message_id) h (id) join public.outbox_messages o on o.tenant_id = x.tenant_id and o.id = h.id
   where x.tenant_id = p_tenant_id and x.lead_id = p_lead_id and o.created_at > v_now - interval '14 days' order by o.created_at desc, x.created_at desc, (o.id = x.template_message_id) desc, o.id desc limit 1;
  v_lost := m.id is not null and app.message_lost(p_tenant_id, m.id);
  if v_lost and app.wa_last_inbound(p_tenant_id, p_lead_id, v_now) > m.created_at then
    m := null;   -- the customer has written since
  end if;
  return jsonb_build_object(
    'next', case when v_why is null then jsonb_build_object('text', h ->> 'text', 'language', h ->> 'language', 'needs_approval', (h ->> 'needs_approval')::boolean) end,
    'why_not', v_why,
    'last', case when m.id is not null then jsonb_build_object('text', m.body, 'status',
              case when v_lost then 'failed' when m.status in ('sent', 'needs_approval') then m.status when m.status = 'blocked' and m.reason = 'owner_rejected' then 'cancelled' when m.status = 'blocked' then 'failed' when m.scheduled_for > v_now then 'scheduled' else 'sending' end)
            || case when p_more and (v_lost or (m.status = 'blocked' and m.reason <> 'owner_rejected')) then jsonb_build_object('reason', app.message_truth(p_tenant_id, m.id) ->> 'message_reason', 'tries_used', h ->> 'why_not' is not distinct from 'hello_failed') else '{}'::jsonb end end);
end;
$$;
revoke all on function public.queued_reply_hello(uuid, uuid, boolean) from public, anon;
grant execute on function public.queued_reply_hello(uuid, uuid, boolean) to authenticated;
