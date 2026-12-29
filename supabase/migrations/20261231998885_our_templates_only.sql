-- An automatic WhatsApp message never goes inside a template the business wrote itself (29 Dec 2026).
--
-- Before: after the customer's 24 hours an automatic message (a visit reminder, a visit confirmation made by hand, a delivery update) took the OLDEST approved template of its purpose, whoever wrote it. A business's own
-- "Hello {{1}}, we are open on Sunday too" has no {{2}}: the sender then put the WHOLE message into {{1}}. Now:
--   * app.wa_template_ours(name)          the names of our ready-made templates (app/whatsapp/data/first_templates.json; tests/test_wa_our_templates.py holds the two together).
--   * app.wa_template_automatic(template) may an automatic message go as this template? One of ours, with the business's name in it ({{2}}: the database fills every value, never the message text), and never one of the purpose info: each of those tells one thing that happened ("we tried to call you", "thank you for asking about the collection"), which an automatic message about something else must not say.
--   * app.wa_send_context                 its two choices by purpose take only such a template. None fits: no template, as today when none is approved (nothing goes after the 24 hours; inside them the words go as before).
--
-- And a ready-made template whose {{3}} is a LABEL ("your {{3}} is ready": an order, a policy, a check-up) never gets a visit's day and time there ("thank you for your Sat 28 Nov, 05:30 PM with ..."). Nothing fills that label yet, so:
--   * app.wa_template_needs_label(template)  after_visit_thanks, order_ready, documents_pending, time_to_come_back, we_missed_you, visit_invite, trip_coming_up, while their words have {{3}}.
--   * app.conversation_template_rows_in      a chat does not offer them (and so cannot send them); app.wa_template_automatic refuses them too.
--   * app.wa_third_for                       gives them no value: a campaign that chose one goes without a template instead of with a visit's time as the label.
-- An offer's label comes from its campaign and continue_chat's from what the customer asked about: as before. A message already made and waiting keeps the words the person saw.
--
-- Not touched: a message made from a chosen template (wa_template_id), a campaign's and a rule's chosen template.
--
-- WAY BACK (a new migration): app.wa_template_automatic answering true and app.wa_template_needs_label answering false for every template bring the old behaviour back.

set local lock_timeout = '5s';

create function app.wa_template_ours(p_name text) returns boolean
language sql
immutable
set search_path = ''
as $$
  select coalesce(p_name in ('lead_ack', 'visit_reminder', 'visit_confirmation', 'visit_booked', 'visit_reminder_spoken', 'visit_confirmation_spoken', 'visit_booked_spoken', 'missed_call_followup', 'followup_nudge',
                             'catalogue_share', 'new_collection_offer', 'festival_offer', 'continue_chat', 'visit_invite', 'after_visit_thanks', 'time_to_come_back', 'we_missed_you', 'order_ready', 'new_batch_announcement',
                             'admissions_open', 'event_invite', 'festival_greeting', 'documents_pending', 'new_listing_alert', 'trip_coming_up'), false)
$$;
revoke all on function app.wa_template_ours(text) from public, anon, authenticated, service_role;
comment on function app.wa_template_ours(text) is 'Is this the name of one of our ready-made WhatsApp templates (first_templates.json)?';

create function app.wa_template_needs_label(t integrations.wa_templates) returns boolean
language sql
immutable
set search_path = ''
as $$
  select t.name in ('after_visit_thanks', 'order_ready', 'documents_pending', 'time_to_come_back', 'we_missed_you', 'visit_invite', 'trip_coming_up') and t.body like '%{{3}}%'
$$;
revoke all on function app.wa_template_needs_label(integrations.wa_templates) from public, anon, authenticated, service_role;
comment on function app.wa_template_needs_label(integrations.wa_templates) is 'One of ours whose {{3}} is a short label (an order, a policy, a check-up) that nothing fills yet: never offered in a chat, never sent by itself.';

create function app.wa_template_automatic(t integrations.wa_templates) returns boolean
language sql
immutable
set search_path = ''
as $$
  select app.wa_template_ours(t.name) and t.purpose <> 'info' and t.body like '%{{2}}%' and not app.wa_template_needs_label(t)
$$;
revoke all on function app.wa_template_automatic(integrations.wa_templates) from public, anon, authenticated, service_role;
comment on function app.wa_template_automatic(integrations.wa_templates) is 'May an automatic message nobody chose a template for go as this one? Only one of ours, and only when the database fills all its values.';

create function pg_temp.swap_998885(p_def text, p_old text, p_new text) returns text language plpgsql as $$
begin
  if (length(p_def) - length(replace(p_def, p_old, ''))) / length(p_old) <> 1 then
    raise exception 'our templates only: a function is not what this migration expects (anchor %)', left(p_old, 80);
  end if;
  return replace(p_def, p_old, p_new);
end $$;

do $patch$
declare
  v text;
begin
  v := pg_get_functiondef('app.wa_send_context(public.outbox_messages,timestamp with time zone)'::regprocedure);
  v := pg_temp.swap_998885(v, $q$x.purpose = v_purpose and x.language = m.language and x.status = 'approved'$q$,
                              $q$x.purpose = v_purpose and x.language = m.language and x.status = 'approved' and app.wa_template_automatic(x)$q$);
  v := pg_temp.swap_998885(v, $q$x.purpose = 'lead' and x.language = m.language and x.status = 'approved'$q$,
                              $q$x.purpose = 'lead' and x.language = m.language and x.status = 'approved' and app.wa_template_automatic(x)$q$);
  execute v;

  v := pg_get_functiondef('app.conversation_template_rows_in(uuid,uuid,text)'::regprocedure);
  v := pg_temp.swap_998885(v, $q$       and (w.body not like '%{{3}}%' or v_visit is not null or w.name = 'continue_chat')$q$,
                              $q$       and (w.body not like '%{{3}}%' or v_visit is not null or w.name = 'continue_chat') and not app.wa_template_needs_label(w)$q$);
  execute v;

  v := pg_get_functiondef('app.wa_third_for(integrations.wa_templates,uuid,uuid,uuid)'::regprocedure);
  v := pg_temp.swap_998885(v, $q$then app.wa_continue_label(p_tenant, p_lead, t.language) else$q$,
                              $q$then app.wa_continue_label(p_tenant, p_lead, t.language) when app.wa_template_needs_label(t) then null else$q$);
  execute v;
end;
$patch$;

drop function pg_temp.swap_998885(text, text, text);
