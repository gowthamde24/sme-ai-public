-- {{1}} of a WhatsApp template is always the customer's first name, also in a campaign (29 Dec 2026).
--
-- Until now a template without {{2}} took the WHOLE message as its {{1}}: a campaign that chose the shop's own "Hello {{1}}, we are open on Sunday too." sent "Hello <the campaign's text>, we are open ...". Since 998885 WhatsApp also reviews such a template with a name there. Now:
--   * app.campaign_words_fit(text, body)   a template has no place for a message of one's own: it fits a campaign only when the campaign's words ARE the template's words (as an offer's always had to be).
--   * app.campaign_issues                  'text_not_template' for every kind of campaign, not only an offer: it cannot be approved, and the screen says why.
--   * public.recurring_reminder_save       the same word for a repeating WhatsApp reminder.
--   * app.recurring_materialise            a repeating WhatsApp reminder made earlier with words of its own: its next round is not made (so not approved), the reminder is paused and the audit event says text_not_template; public.recurring_reminder_set_state refuses to resume it with the same word.
--   * app.wa_send_context                  always names the template's values, so the message's words are never one of them; a campaign approved before this whose words do not fit gets no template (inside the 24 hours its words go as before, after them it fails as template_required).
-- What this ends: a reminder template made as a frame ("A reminder from the shop: {{1}} Thank you.") for the campaign's own text. None of our ready-made templates is one, and the app's form cannot make one (it saves the purpose info; a reminder campaign needs the purpose reminder).
--
-- WAY BACK (a new migration): app.campaign_words_fit answering true for everything lets such campaigns be approved again; their template then goes with its own words and the first name.

create function app.campaign_words_fit(p_text text, p_body text) returns boolean
language sql
immutable
set search_path = ''
as $$
  select coalesce(p_text = replace(replace(replace(p_body, '{{1}}', '{{name}}'), '{{2}}', '{{business}}'), '{{3}}', '{{label}}'), false)
$$;
revoke all on function app.campaign_words_fit(text, text) from public, anon, authenticated, service_role;
comment on function app.campaign_words_fit(text, text) is 'The campaign''s words are the template''s words (its blanks as {{name}}, {{business}}, {{label}}): a WhatsApp template has no place for other words.';

create function pg_temp.swap_998887(p_def text, p_old text, p_new text) returns text language plpgsql as $$
begin
  if (length(p_def) - length(replace(p_def, p_old, ''))) / length(p_old) <> 1 then
    raise exception 'the first value is a name: a function is not what this migration expects (anchor %)', left(p_old, 80);
  end if;
  return replace(p_def, p_old, p_new);
end $$;

do $patch$
declare
  v text;
begin
  v := pg_get_functiondef('app.campaign_issues(uuid,uuid)'::regprocedure);
  v := pg_temp.swap_998887(v, $q$
    if t.id is not null and c.message_text is distinct from replace(replace(replace(t.body, '{{1}}', '{{name}}'), '{{2}}', '{{business}}'), '{{3}}', '{{label}}') then
      v_out := array_append(v_out, 'text_not_template');
    end if;
  end if;$q$, $q$
  end if;
  if t.id is not null and not app.campaign_words_fit(c.message_text, t.body) then
    v_out := array_append(v_out, 'text_not_template');
  end if;$q$);
  execute v;

  v := pg_get_functiondef('public.recurring_reminder_save(uuid,uuid,text,text,text,uuid,text,text,integer,date,jsonb,jsonb)'::regprocedure);
  v := pg_temp.swap_998887(v, $q$      perform app.recurring_error('ready', 'template_purpose');
    end if;$q$, $q$      perform app.recurring_error('ready', 'template_purpose');
    elsif not app.campaign_words_fit(v_text, t.body) then
      perform app.recurring_error('ready', 'text_not_template');
    end if;$q$);
  execute v;

  v := pg_get_functiondef('app.recurring_materialise(uuid,public.recurring_reminders)'::regprocedure);
  v := pg_temp.swap_998887(v, $q$  select t.name into v_biz from public.tenants t where t.id = r.tenant_id;
  insert into public.campaigns$q$, $q$  if r.channel = 'whatsapp' and not app.campaign_words_fit(r.message_text, (select w.body from integrations.wa_templates w where w.tenant_id = r.tenant_id and w.id = r.wa_template_id)) then
    update public.recurring_reminders set status = 'paused', paused_at = now() where id = r.id;   -- a template has no place for words of its own: no round is approved
    perform app.write_audit_event(r.tenant_id, 'recurring_reminder.pause', 'recurring_reminder', r.id, null, jsonb_build_object('status', 'paused', 'reason', 'text_not_template'));
    return 'ended';
  end if;
  select t.name into v_biz from public.tenants t where t.id = r.tenant_id;
  insert into public.campaigns$q$);
  execute v;

  v := pg_get_functiondef('public.recurring_reminder_set_state(uuid,uuid,text)'::regprocedure);
  v := pg_temp.swap_998887(v, $q$    -- the dates that went by while it was paused are not made up$q$, $q$    if r.channel = 'whatsapp' and not app.campaign_words_fit(r.message_text, (select w.body from integrations.wa_templates w where w.tenant_id = r.tenant_id and w.id = r.wa_template_id)) then
      perform app.recurring_error('ready', 'text_not_template');
    end if;
    -- the dates that went by while it was paused are not made up$q$);
  execute v;

  v := pg_get_functiondef('app.wa_send_context(public.outbox_messages,timestamptz)'::regprocedure);
  v := pg_temp.swap_998887(v, $q$where s.tenant_id = m.tenant_id and s.outbox_message_id = m.id and w.status = 'approved' and w.language = m.language;$q$,
                              $q$where s.tenant_id = m.tenant_id and s.outbox_message_id = m.id and w.status = 'approved' and w.language = m.language and (c.kind = 'offer' or app.campaign_words_fit(c.message_text, w.body));$q$);
  v := pg_temp.swap_998887(v, $q$jsonb_build_array(app.wa_third_value(t, m)) else '[]'::jsonb end) else '{}'::jsonb end$q$,
                              $q$jsonb_build_array(app.wa_third_value(t, m)) else '[]'::jsonb end) else jsonb_build_object('variables', jsonb_build_array(app.wa_first_name(m.contact_id, m.language))) end$q$);
  execute v;
end;
$patch$;

drop function pg_temp.swap_998887(text, text, text);
