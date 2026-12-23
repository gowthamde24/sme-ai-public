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
--   public.queued_reply_create: the hello in the customer's own language, worked out as the send does (the lead's language, else app.outreach_lang); else English. `marketing_blocked` only when the picked
--                               template is marketing and the customer has not agreed to marketing; any other error keeps its own code. Nothing is queued in either case, as before.
-- The functions are made from their newest definitions in the database; the migration stops when one of them is not what it expects.
-- Rights stay as they are (create or replace keeps them). No data changes. The API needs no change: it knows every code already.
--
-- WAY BACK (a new migration): public.queued_reply_create with its body in 20261231985700_composer_queue.sql; app.conversation_template_rows and public.conversation_template_send from the two `_in`
-- functions without the argument; then drop the two `_in` functions.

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
$q$, $q$  v_tpl     integrations.wa_templates;
  v_own     text;
$q$);
  v := pg_temp.swap_998802(v, $q$  select t.* into v_tpl from integrations.wa_templates t where t.tenant_id = p_tenant_id and t.name = 'continue_chat' and t.status = 'approved' and t.language in (v_lang, 'en') order by (t.language = v_lang) desc limit 1;
$q$, $q$  -- 998802: in the customer's own language (the one the send works out), else in English
  v_own := coalesce((select p.language from public.lead_profiles p where p.tenant_id = p_tenant_id and p.lead_id = p_lead_id), app.outreach_lang(p_tenant_id, v_contact.id, 'auto'));
  select t.* into v_tpl from integrations.wa_templates t where t.tenant_id = p_tenant_id and t.name = 'continue_chat' and t.status = 'approved' and t.language in (v_own, 'en') order by (t.language = v_own) desc limit 1;
$q$);
  v := pg_temp.swap_998802(v, $q$    perform app.composer_error('hello_not_approved');
  else
$q$, $q$    perform app.composer_error('hello_not_approved');
  elsif v_tpl.category = 'marketing' and v_contact.marketing_consent is distinct from 'granted' then
    perform app.composer_error('marketing_blocked');
  else
$q$);
  v := pg_temp.swap_998802(v, $q$    begin
      perform public.conversation_template_send(v_tmsg, p_tenant_id, p_lead_id, v_tpl.id);
      v_cc := 'sent';
    exception when others then
      perform app.composer_error('marketing_blocked');
    end;
$q$, $q$    perform app.conversation_template_send_in(v_tmsg, p_tenant_id, p_lead_id, v_tpl.id, v_tpl.language);   -- 998802: an error keeps its own code
    v_cc := 'sent';
$q$);
  execute v;
end;
$patch$;
drop function pg_temp.swap_998802(text, text, text);

revoke all on function app.conversation_template_rows_in(uuid, uuid, text) from public, anon, authenticated, service_role;
revoke all on function app.conversation_template_send_in(uuid, uuid, uuid, uuid, text) from public, anon, authenticated, service_role;
comment on function app.conversation_template_send_in(uuid, uuid, uuid, uuid, text) is 'Send an approved template of a chat in a given language (null = the customer''s own). Only for the chat queue''s hello; a person''s pick goes through public.conversation_template_send.';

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
