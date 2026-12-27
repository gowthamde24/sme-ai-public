-- New words for an approved WhatsApp template (27 Dec 2026): the old one stays in use until WhatsApp has approved the new one in that language, then the new one is used by itself; a refused new one changes nothing.
--
-- An approved template is never edited (its row would fall back to draft and nothing could be sent meanwhile). New words are a NEW row under a NEW name, and app.wa_template_newer says which name takes over from which:
--   visit_booked -> visit_booked_spoken, visit_confirmation -> visit_confirmation_spoken, visit_reminder -> visit_reminder_spoken   (te, hi, kn; the English words did not change: no English row of the new names).
-- app/whatsapp/data/first_templates.json (`replaces`) says the same; tests/test_wa_new_versions.py holds the two together.
--
-- Where a name decides which template goes:
--   * app.wa_send_context               a reminder and a hand-made confirmation outside the 24 hours
--   * app.visit_confirmation_check      the automatic confirmation of a booked visit
--   * app.visit_confirmation_setting    "the first message is not approved yet"
--   * app.conversation_template_rows_in the templates a person may pick in a chat: the old one is not offered beside the approved new one
--   * app.wa_template_json              (not a choice) carries WhatsApp's own closed reason word, so the page can say why a new one was refused
-- A message that is already waiting keeps the template it was made from (20261231998804).
--
-- WAY BACK (a new migration): app.wa_template_newer answering null for every name brings the old behaviour back.

create function app.wa_template_newer(p_name text) returns text
language sql
immutable
set search_path = ''
as $$
  select case p_name when 'visit_booked' then 'visit_booked_spoken' when 'visit_confirmation' then 'visit_confirmation_spoken' when 'visit_reminder' then 'visit_reminder_spoken' end
$$;
revoke all on function app.wa_template_newer(text) from public, anon, authenticated, service_role;

create function pg_temp.swap_998851(p_def text, p_old text, p_new text) returns text language plpgsql as $$
begin
  if (length(p_def) - length(replace(p_def, p_old, ''))) / length(p_old) <> 1 then
    raise exception 'new template versions: a function is not what this migration expects (anchor %)', left(p_old, 80);
  end if;
  return replace(p_def, p_old, p_new);
end $$;

do $patch$
declare
  v text;
  v_which constant text := $q$case when exists (select 1 from public.store_visits sv where sv.tenant_id = m.tenant_id and sv.reminder_message_id = m.id) then 'visit_reminder'
                               when exists (select 1 from public.store_visits sv where sv.tenant_id = m.tenant_id and sv.confirmation_message_id = m.id) then 'visit_confirmation' end$q$;
  v_names constant text := $q$w.name in ('visit_booked', 'visit_confirmation')$q$;
begin
  v := pg_get_functiondef('app.wa_send_context(public.outbox_messages,timestamp with time zone)'::regprocedure);
  v := pg_temp.swap_998851(v, 'order by (x.name = ' || v_which || ') desc nulls last,',
                              'order by (x.name = app.wa_template_newer(' || v_which || ')) desc nulls last, (x.name = ' || v_which || ') desc nulls last,');
  execute v;

  v := pg_get_functiondef('app.visit_confirmation_check(uuid,uuid,uuid,text,boolean,text,boolean,text,timestamptz)'::regprocedure);
  v := pg_temp.swap_998851(v, v_names, $q$w.name in ('visit_booked', 'visit_confirmation', app.wa_template_newer('visit_booked'), app.wa_template_newer('visit_confirmation'))$q$);
  -- the customer's language first; then the booking confirmation before the older one; of each the new words before the old
  v := pg_temp.swap_998851(v, $q$(w.name = 'visit_booked') desc limit 1$q$,
                              $q$(w.name in ('visit_booked', app.wa_template_newer('visit_booked'))) desc, (w.name in (app.wa_template_newer('visit_booked'), app.wa_template_newer('visit_confirmation'))) desc limit 1$q$);
  execute v;

  v := pg_get_functiondef('app.visit_confirmation_setting(uuid)'::regprocedure);
  v := pg_temp.swap_998851(v, v_names, $q$w.name in ('visit_booked', 'visit_confirmation', app.wa_template_newer('visit_booked'), app.wa_template_newer('visit_confirmation'))$q$);
  execute v;

  v := pg_get_functiondef('app.conversation_template_rows_in(uuid,uuid,text)'::regprocedure);
  v := pg_temp.swap_998851(v, $q$     where w.tenant_id = p_tenant and w.status = 'approved' and w.language = v_lang$q$,
                              $q$     where w.tenant_id = p_tenant and w.status = 'approved' and w.language = v_lang
       and not exists (select 1 from integrations.wa_templates nw where nw.tenant_id = w.tenant_id and nw.name = app.wa_template_newer(w.name) and nw.language = w.language and nw.status = 'approved')$q$);
  execute v;

  v := pg_get_functiondef('app.wa_template_json(integrations.wa_templates)'::regprocedure);
  v := pg_temp.swap_998851(v, $q$'updated_at', t.updated_at)$q$, $q$'updated_at', t.updated_at, 'reject_code', t.reject_code)$q$);
  execute v;
end;
$patch$;
drop function pg_temp.swap_998851(text, text, text);
