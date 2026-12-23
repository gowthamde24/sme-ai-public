-- The chat queue's hello may go in English when none is approved in the customer's language, and its refusals say what is true (23 Dec 2026, review of planner/queue-cancel).
--
-- Before: public.queued_reply_create picked the English `continue_chat` template when there was none in the customer's language, but the send (public.conversation_template_send) offers only templates in
-- the customer's OWN language, so it refused, and an `exception when others` turned that, and every other error, into `marketing_blocked`. The customer had blocked nothing and got nothing.
--
--   app.conversation_template_rows_in(tenant, lead, language)     = the rule of app.conversation_template_rows with the language as an argument (null = the customer's own). Every other condition is the
--                                                                   same text: approved, the purposes, marketing only with marketing consent, a visit's time, no archived lead, no erased contact.
--   app.conversation_template_send_in(message, tenant, lead, template, language) = public.conversation_template_send with that argument: the role, the outbox and all its rules (consent, STOP, the
--                                                                   daily limit, the hours, the word check) are the same text. No role may call it: only the queue does.
--   app.conversation_template_rows and public.conversation_template_send call them with null: a person who picks a template in a chat gets exactly what they got before (own language only).
--   app.queued_hello(tenant, lead)                                = the ONE place that says which hello goes now: the customer's own language (the lead's, else app.outreach_lang), else English; its exact
--                                                                   words; or why none goes (already = one went in the last 24 hours, hello_not_approved, marketing_blocked = the picked template is
--                                                                   marketing and the customer has not agreed to marketing). The page shows it BEFORE Send and the queue sends the same one.
--   public.queued_reply_create: sends that hello. Any other error keeps its own code; nothing is queued then, as before. The Owner's or an Admin's own Send is the approval of the hello
--                               (coordinator, 23 and 24 Dec 2026), as one press sends their own reply in an open chat: only a hello that waits because the workspace's automatic sending is off (`auto_off`)
--                               is approved, by the person who pressed. Sales' Send approves nothing, as in an open chat: the hello waits for an OK, and the page says so before Send.
--                               A hello held for any other reason (its words show money, a promise, ...) still waits for a person. The night rule holds: at night it
--                               is planned for the morning, by the same words as public.outbox_decide. No other message is touched, an automatic one neither.
--   public.queued_reply_hello(tenant, lead)                       = the hello for the page: `next` (the one that would go, with its words), `why_not`, `last` (the latest one and what became of it).
--                                                                   Owner, Admin and Sales. A NEW function: the answers of queued_reply_get and _create keep their exact shape, so an older API still
--                                                                   reads them.
-- The functions are made from their newest definitions in the database; the migration stops when one of them is not what it expects.
-- Rights stay as they are (create or replace keeps them). No data changes. Order: this migration, then the API, then the web; every older part keeps working with a newer one before it.
--
-- WAY BACK (a new migration): public.queued_reply_create with its body in 20261231985700_composer_queue.sql; app.conversation_template_rows and public.conversation_template_send from the two `_in`
-- functions without the argument; then drop the two `_in` functions, app.queued_hello and public.queued_reply_hello (put the API back first).

create function pg_temp.swap_998802(p_def text, p_old text, p_new text) returns text language plpgsql as $$
begin
  if (length(p_def) - length(replace(p_def, p_old, ''))) / length(p_old) <> 1 then
    raise exception 'queue hello: a function is not what this migration expects (anchor %)', left(p_old, 60);
  end if;
  return replace(p_def, p_old, p_new);
end $$;

do $patch$
declare
  v text;
begin
  -- 1. the templates of a chat, in a given language
  v := pg_get_functiondef('app.conversation_template_rows(uuid,uuid)'::regprocedure);
  v := pg_temp.swap_998802(v, 'FUNCTION app.conversation_template_rows(p_tenant uuid, p_lead uuid)', 'FUNCTION app.conversation_template_rows_in(p_tenant uuid, p_lead uuid, p_language text)');
  v := pg_temp.swap_998802(v, 'v_lang := coalesce((select', 'v_lang := coalesce(p_language, (select');
  execute v;

  -- 2. the send, of a template in a given language
  v := pg_get_functiondef('public.conversation_template_send(uuid,uuid,uuid,uuid)'::regprocedure);
  v := pg_temp.swap_998802(v, 'FUNCTION public.conversation_template_send(p_message_id uuid, p_tenant_id uuid, p_lead_id uuid, p_template_id uuid)',
                              'FUNCTION app.conversation_template_send_in(p_message_id uuid, p_tenant_id uuid, p_lead_id uuid, p_template_id uuid, p_language text)');
  v := pg_temp.swap_998802(v, 'app.conversation_template_rows(p_tenant_id, p_lead_id)', 'app.conversation_template_rows_in(p_tenant_id, p_lead_id, p_language)');
  execute v;

  -- 3. the queue
  v := pg_get_functiondef('public.queued_reply_create(uuid,uuid,text,uuid,text)'::regprocedure);
  v := pg_temp.swap_998802(v, $q$  v_tpl     integrations.wa_templates;
$q$, $q$  v_hello   jsonb;
$q$);
  v := pg_temp.swap_998802(v, $q$  select t.* into v_tpl from integrations.wa_templates t where t.tenant_id = p_tenant_id and t.name = 'continue_chat' and t.status = 'approved' and t.language in (v_lang, 'en') order by (t.language = v_lang) desc limit 1;
  if exists (select 1 from public.queued_replies x where x.tenant_id = p_tenant_id and x.lead_id = p_lead_id and x.template_message_id is not null and x.created_at > v_now - interval '24 hours') then
    v_cc := 'already';
  elsif v_tpl.id is null then
    perform app.composer_error('hello_not_approved');
  else
$q$, $q$  v_hello := app.queued_hello(p_tenant_id, p_lead_id);   -- 998802
  if v_hello ->> 'why_not' = 'already' then
    v_cc := 'already';
  elsif v_hello ->> 'why_not' is not null then
    perform app.composer_error(v_hello ->> 'why_not');
  else
$q$);
  v := pg_temp.swap_998802(v, $q$    begin
      perform public.conversation_template_send(v_tmsg, p_tenant_id, p_lead_id, v_tpl.id);
      v_cc := 'sent';
    exception when others then
      perform app.composer_error('marketing_blocked');
    end;
$q$, $q$    perform app.conversation_template_send_in(v_tmsg, p_tenant_id, p_lead_id, (v_hello ->> 'template_id')::uuid, v_hello ->> 'language');   -- an error keeps its own code
    -- the Owner or an Admin pressed Send and saw these words: that is the approval; Sales' press is not (as in an open chat); every other reason still waits for a person; the hours stay as in outbox_decide
    update public.outbox_messages m
       set status = 'queued', reason = 'owner_approved', decided_by = v_uid, decided_at = v_now,
           scheduled_for = case when app.outbox_active_conversation(p_tenant_id, m.lead_id, m.category, v_now) or app.outbox_person_window(p_tenant_id, m.contact_id, m.category, v_now) then v_now else app.outbox_next_open(v_now, p_tenant_id) end
     where m.id = v_tmsg and m.tenant_id = p_tenant_id and m.status = 'needs_approval' and m.reason = 'auto_off'
       and app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]);
    v_cc := 'sent';
$q$);
  execute v;
end;
$patch$;
drop function pg_temp.swap_998802(text, text, text);

revoke all on function app.conversation_template_rows_in(uuid, uuid, text) from public, anon, authenticated, service_role;
revoke all on function app.conversation_template_send_in(uuid, uuid, uuid, uuid, text) from public, anon, authenticated, service_role;
comment on function app.conversation_template_send_in(uuid, uuid, uuid, uuid, text) is 'Send an approved template of a chat in a given language (null = the customer''s own). Only for the chat queue''s hello; a person''s pick goes through public.conversation_template_send.';

-- which hello goes now, and in which words
create function app.queued_hello(p_tenant uuid, p_lead uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_now     timestamptz := app.outbox_now();
  v_contact public.contacts;
  v_own     text;
  v_text    text;
  v_dec     jsonb;
  t         integrations.wa_templates;
begin
  if exists (select 1 from public.queued_replies x where x.tenant_id = p_tenant and x.lead_id = p_lead and x.template_message_id is not null and x.created_at > v_now - interval '24 hours') then
    return jsonb_build_object('why_not', 'already');
  end if;
  select c.* into v_contact from public.leads l join public.contacts c on c.tenant_id = l.tenant_id and c.id = l.contact_id where l.tenant_id = p_tenant and l.id = p_lead;
  v_own := coalesce((select p.language from public.lead_profiles p where p.tenant_id = p_tenant and p.lead_id = p_lead), app.outreach_lang(p_tenant, v_contact.id, 'auto'));
  select w.* into t from integrations.wa_templates w
   where w.tenant_id = p_tenant and w.name = 'continue_chat' and w.status = 'approved' and w.language in (v_own, 'en')
   order by (w.language = v_own) desc limit 1;
  if t.id is null then
    return jsonb_build_object('why_not', 'hello_not_approved');
  end if;
  if t.category = 'marketing' and v_contact.marketing_consent is distinct from 'granted' then
    return jsonb_build_object('why_not', 'marketing_blocked');
  end if;
  v_text := app.wa_template_render(t, p_tenant, v_contact.id, app.wa_third_for(t, p_tenant, p_lead, null));
  v_dec := app.outbox_decide_content(p_tenant, p_lead, btrim(v_text), 'followup', false, false, v_now);
  return jsonb_build_object('template_id', t.id, 'language', t.language, 'text', v_text,
                            -- for the person who looks: the Owner's and an Admin's Send approves what waits only because automatic sending is off, Sales' does not
                            'needs_approval', v_dec ->> 'status' = 'needs_approval' and (v_dec ->> 'reason' <> 'auto_off' or not app.has_tenant_role(p_tenant, array['owner', 'admin']::public.app_role[])));
end;
$$;
revoke all on function app.queued_hello(uuid, uuid) from public, anon, authenticated, service_role;

-- the page: the hello that would go, shown before Send, and what became of the latest one
create function public.queued_reply_hello(p_tenant_id uuid, p_lead_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_now timestamptz := app.outbox_now();
  h     jsonb;
  m     public.outbox_messages;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.composer_error('deny');
  end if;
  if not exists (select 1 from public.leads l where l.tenant_id = p_tenant_id and l.id = p_lead_id) then
    perform app.composer_error('reference');
  end if;
  h := app.queued_hello(p_tenant_id, p_lead_id);
  select o.* into m from public.queued_replies x join public.outbox_messages o on o.tenant_id = x.tenant_id and o.id = x.template_message_id
   where x.tenant_id = p_tenant_id and x.lead_id = p_lead_id and x.created_at > v_now - interval '14 days' order by x.created_at desc, x.id desc limit 1;
  return jsonb_build_object(
    'next', case when h ->> 'why_not' is null then jsonb_build_object('text', h ->> 'text', 'language', h ->> 'language', 'needs_approval', (h ->> 'needs_approval')::boolean) end,
    'why_not', h ->> 'why_not',
    'last', case when m.id is not null then jsonb_build_object('text', m.body, 'status',
              case when m.status in ('sent', 'needs_approval') then m.status when m.status in ('blocked', 'failed') then 'failed' when m.scheduled_for > v_now then 'scheduled' else 'sending' end) end);
end;
$$;
revoke all on function public.queued_reply_hello(uuid, uuid) from public, anon;
grant execute on function public.queued_reply_hello(uuid, uuid) to authenticated;

create or replace function app.conversation_template_rows(p_tenant uuid, p_lead uuid) returns setof integrations.wa_templates
language sql
stable
security definer
set search_path = ''
as $$
  select * from app.conversation_template_rows_in(p_tenant, p_lead, null)
$$;

create or replace function public.conversation_template_send(p_message_id uuid, p_tenant_id uuid, p_lead_id uuid, p_template_id uuid) returns jsonb
language sql
security definer
set search_path = ''
as $$
  select app.conversation_template_send_in(p_message_id, p_tenant_id, p_lead_id, p_template_id, null)
$$;
