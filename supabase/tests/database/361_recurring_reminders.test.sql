-- Migration 20261231997911: RECURRING, GENERIC REMINDERS. A standing rule (monthly, yearly, six-monthly, weekly) that makes ONE ordinary reminder campaign per due date, handed to the existing runner and outbox.
--   A the schedule (pure)      B the doors and their roles       C what a rule may say (the closed reasons)     D create, retry, read
--   E the worker: both switches, one campaign per due date, never twice, every per-message rule still applies
--   F pause, resume (the dates that went by are not made up), delete     G a call task on the call list     H privileges and the table
begin;
select no_plan();
-- a WhatsApp campaign's words must be its template's words (migration 20261231998887, test 520); this file is about everything else, with words of its own
create or replace function app.campaign_words_fit(p_text text, p_body text) returns boolean language sql immutable set search_path = '' as $$ select true $$;
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.cn_construction('a');

create function pg_temp.pin(p_instant text) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant);
end $fn$;
select pg_temp.pin('2026-11-01T11:00:00+05:30');

create function pg_temp.try(p_user text, p_sql text) returns text language plpgsql as $$
declare r text;
begin
  perform tests.as_aal('aal2');
  r := tests.sqlstate_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
  return r;
end $$;
create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), p_sql); exception when others then return 'ERR:' || sqlstate; end $$;
-- the closed word the database gives with a refusal: SQLSTATE and DETAIL
create function pg_temp.why(p_user text, p_sql text) returns text language plpgsql as $$
declare d text;
begin
  perform tests.as_aal('aal2');
  perform tests.scalar_as(tests.uid(p_user), p_sql);
  return 'ok';
exception when others then
  get stacked diagnostics d = pg_exception_detail;
  return sqlstate || ':' || coalesce(d, '');
end $$;
create function pg_temp.sch(p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid('outsider'), p_sql); exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select md5(p) || md5(p || 'x') $$;
create function pg_temp.mk(p_label text, p_name text, p_phone text, p_consent boolean default true) returns void language plpgsql as $$
begin
  insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid(p_label), tests.tid('a'), tests.rid('a_company'), p_name, p_phone);
  insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid(p_label || '_l'), tests.tid('a'), tests.rid('a_company'), tests.rid(p_label));
  perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, tests.rid(p_label), jsonb_build_object('version', 1, 'phone', pg_temp.h(p_label || '_p'))::text));
  if p_consent then
    perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_consent(%L, %L, 'whatsapp', 'granted', 'explicit_consent', 'web_form', 'form:rr')$q$, tests.tid('a'), tests.rid(p_label)));
  end if;
end $$;
create function pg_temp.people() returns jsonb language sql as $$
  select jsonb_build_array(jsonb_build_object('contact_id', tests.rid('p1')), jsonb_build_object('contact_id', tests.rid('p2')), jsonb_build_object('contact_id', tests.rid('p3')), jsonb_build_object('contact_id', tests.rid('p4')))
$$;
-- create a rule (defaults: monthly rent from 5 Nov 2026, 3 days before and on the day, four people)
create function pg_temp.save(p_user text, p_id text, p_channel text default 'whatsapp', p_text text default 'Hello {{name}}, your rent is due on {{due_date}}. Thank you, {{business}}.',
                             p_steps text default '[{"offset_days": -3, "time": "10:00"}, {"offset_days": 0, "time": "10:00"}]', p_contacts jsonb default null, p_unit text default 'month', p_every int default 1,
                             p_anchor text default '2026-11-05', p_tpl text default 'tpl', p_tenant text default 'a') returns text language sql as $$
  select pg_temp.why(p_user, format($q$select public.recurring_reminder_save(%L, %L, 'Monthly rent', %L, 'en', %L, %L, %L, %s, %L::date, %L::jsonb, %L::jsonb)::text$q$,
         tests.tid(p_tenant), tests.rid(p_id), p_channel, case when p_channel = 'call' then null else tests.rid(p_tpl) end, p_text, p_unit, p_every, p_anchor, p_steps, coalesce(p_contacts, pg_temp.people())::text))
$$;
create function pg_temp.state(p_user text, p_id text, p_action text) returns text language sql as $$
  select pg_temp.val(p_user, format($q$select public.recurring_reminder_set_state(%L, %L, %L)::text$q$, tests.tid('a'), tests.rid(p_id), p_action))
$$;
create function pg_temp.rule(p_id text, p_col text) returns text language plpgsql as $$
declare v text;
begin execute format('select %I::text from public.recurring_reminders where id = %L', p_col, tests.rid(p_id)) into v; return v; end $$;
-- the worker's two passes: 'created/skipped/off/errors' and the campaign runner 'queued/held/blocked/skipped/errors'
create function pg_temp.rrun(p_limit int default 100) returns text language sql as $$
  select coalesce((select (j->>'created') || '/' || (j->>'skipped') || '/' || (j->>'off') || '/' || (j->>'errors') from (select pg_temp.sch(format('select public.scheduler_recurring_run(%s)::text', p_limit))::jsonb j) x), 'x')
$$;
create function pg_temp.crun() returns text language sql as $$
  select coalesce((select (j->>'queued') || '/' || (j->>'held') || '/' || (j->>'blocked') || '/' || (j->>'skipped') || '/' || (j->>'errors') from (select pg_temp.sch(format('select public.scheduler_campaign_run(%L, 50)::text', tests.tid('a')))::jsonb j) x), 'x')
$$;
create function pg_temp.camp(p_rule text, p_due text) returns uuid language sql as $$ select app.recurring_campaign_id(tests.rid(p_rule), p_due::date) $$;

insert into integrations.wa_templates (id, tenant_id, name, language, category, purpose, body, status) values
  (tests.rid('tpl'), tests.tid('a'), 'rent_reminder', 'en', 'utility', 'reminder', 'Hello, a reminder from the shop: {{1}} Thank you.', 'approved'),
  (tests.rid('tpl_f'), tests.tid('a'), 'follow', 'en', 'utility', 'followup', 'Hello, {{1}} Thank you.', 'approved'),
  (tests.rid('tpl_p'), tests.tid('a'), 'pending', 'en', 'utility', 'reminder', 'Hello, a reminder: {{1}} Thank you.', 'submitted'),
  (tests.rid('tpl_h'), tests.tid('a'), 'hindi', 'hi', 'utility', 'reminder', 'Hello, a reminder: {{1}} Thank you.', 'approved');
select pg_temp.mk('p1', 'Ravi', '+00 90002 00001');
select pg_temp.mk('p2', 'Sita Devi', '+00 90002 00002');
select pg_temp.mk('p3', 'Anil', '+00 90002 00003');                 -- will say STOP
select pg_temp.mk('p4', 'Latha Kumari', '+00 90002 00004', false);  -- never agreed to WhatsApp
select is(pg_temp.try('a_owner', format($$select public.suppress_contact(%L, %L, 'opted_out')$$, tests.tid('a'), tests.rid('p3'))), 'ok', 'S1 (setup) one person said STOP');

-- ============================================================================ A. the schedule (pure)
select is(app.recurring_due_on(date '2026-01-31', 'month', 1, 0), date '2026-01-31', 'A1 occurrence 0 is the anchor');
select is(app.recurring_due_on(date '2026-01-31', 'month', 1, 1), date '2026-02-28', 'A2 "on the 31st" is the last day of a short month');
select is(app.recurring_due_on(date '2026-01-31', 'month', 1, 2), date '2026-03-31', 'A3 ... and the 31st again when the month has one');
select is(app.recurring_due_on(date '2026-01-15', 'month', 6, 1), date '2026-07-15', 'A4 every six months');
select is(app.recurring_due_on(date '2024-02-29', 'year', 1, 1), date '2025-02-28', 'A5 a yearly renewal on 29 Feb falls on 28 Feb in a common year');
select is(app.recurring_due_on(date '2024-02-29', 'year', 1, 4), date '2028-02-29', 'A6 ... and on 29 Feb in a leap year');
select is(app.recurring_due_on(date '2026-11-05', 'week', 2, 3), date '2026-12-17', 'A7 every two weeks, the third repeat');
select is(app.recurring_first_k(date '2026-01-31', 'month', 1, date '2026-03-01'), 2, 'A8 the first due date on or after a day');
select is(app.recurring_first_k(date '2026-11-05', 'month', 1, date '2026-01-01'), 0, 'A9 a first due date still to come is occurrence 0');
select isnt(app.recurring_campaign_id(tests.rid('x'), date '2026-11-05'), app.recurring_campaign_id(tests.rid('x'), date '2026-12-05'), 'A10 each due date has its own campaign id ...');
select is(app.recurring_campaign_id(tests.rid('x'), date '2026-11-05'), app.recurring_campaign_id(tests.rid('x'), date '2026-11-05'), 'A11 ... and the same one every time');

-- ============================================================================ B. the doors and their roles
select is(pg_temp.save('a_owner', 'r1'), 'ok', 'B1 the Owner makes a reminder that repeats');
select is(pg_temp.save('a_owner', 'r2', p_unit => 'year', p_anchor => '2027-03-10'), 'ok', 'B2 the Owner makes a yearly one');
select is(pg_temp.save('a_admin', 'r7'), '42501:', 'B2b an Admin may NOT make one: it is a standing approval, which only the Owner gives (as for a campaign)');
create function pg_temp.save_aal1() returns text language plpgsql as $$
declare r text;
begin
  perform tests.as_aal('aal1');
  r := tests.sqlstate_as(tests.uid('a_owner'), format($q$select public.recurring_reminder_save(%L, %L, 'Monthly rent', 'whatsapp', 'en', %L, 'Hello {{name}}, your rent is due on {{due_date}}.', 'month', 1, date '2026-11-05', '[{"offset_days": 0, "time": "10:00"}]'::jsonb, %L::jsonb)$q$, tests.tid('a'), tests.rid('r8'), tests.rid('tpl'), pg_temp.people()::text));
  perform tests.as_aal('aal2');
  return r;
end $$;
select is(pg_temp.save_aal1(), 'SM306', 'B2c the Owner without a second factor may not either');
select is(pg_temp.save('a_sales', 'r3'), '42501:', 'B3 Sales may not make one');
select is(pg_temp.save('a_viewer', 'r4'), '42501:', 'B4 a Viewer may not');
select is(pg_temp.save('b_owner', 'r5', p_tenant => 'a'), '42501:', 'B5 another workspace''s Owner may not');
select is(pg_temp.val('a_sales', format($q$select public.recurring_reminder_set_state(%L, %L, 'pause')::text$q$, tests.tid('a'), tests.rid('r1'))), 'ERR:42501', 'B7 Sales may not pause');
select is(pg_temp.val('a_viewer', format($q$select public.recurring_reminder_set_state(%L, %L, 'delete')::text$q$, tests.tid('a'), tests.rid('r1'))), 'ERR:42501', 'B8 a Viewer may not delete');
select is(pg_temp.val('b_owner', format($q$select public.recurring_reminder_set_state(%L, %L, 'pause')::text$q$, tests.tid('a'), tests.rid('r1'))), 'ERR:42501', 'B9 another workspace may not pause');
select is(pg_temp.val('a_sales', format($q$select jsonb_array_length(public.recurring_reminders_list(%L))::text$q$, tests.tid('a'))), '2', 'B10 Sales reads the list');
select is(pg_temp.val('a_viewer', format($q$select public.recurring_reminders_list(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'B11 a Viewer does not');
select is(pg_temp.val('b_owner', format($q$select public.recurring_reminders_list(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'B12 another workspace does not');
select is(pg_temp.val('a_sales', format($q$select (public.recurring_reminder_get(%L, %L) ->> 'name')$q$, tests.tid('a'), tests.rid('r1'))), 'Monthly rent', 'B13 Sales reads one');
select is(pg_temp.val('b_owner', format($q$select public.recurring_reminder_get(%L, %L)::text$q$, tests.tid('b'), tests.rid('r1'))), 'ERR:23503', 'B14 another workspace asking in its own name finds nothing');
select is(pg_temp.val('a_owner', 'select public.scheduler_recurring_run(10)::text'), 'ERR:42501', 'B16 the worker''s door is not an Owner''s: a person who is not the registered account is refused');
select is(app.operator_register_scheduler('outsider@test.local'), tests.uid('outsider'), 'B17 (setup) the worker account');
select is(pg_temp.sch('select public.scheduler_recurring_run(0)::text'), 'ERR:22023', 'B18 a batch of nothing is invalid');
select is(pg_temp.sch('select public.scheduler_recurring_run(501)::text'), 'ERR:22023', 'B19 ... or over 500');

-- ============================================================================ C. what a rule may say (the closed reasons)
select is(pg_temp.save('a_owner', 'c1', p_text => 'Please pay the fee due on {{due_date}}.'), 'SM803:text_words', 'C1 a money word is refused (a payment or fee campaign has its own approval)');
select is(pg_temp.save('a_owner', 'c2', p_text => 'Hello {{name}}, {{amount}} is due on {{due_date}}.'), 'SM803:amount_not_allowed', 'C2 an amount is refused');
select is(pg_temp.save('a_owner', 'c3', p_text => 'Hello {{name}}, see https://example.test for {{due_date}}.'), 'SM803:link_not_allowed', 'C3 a link is refused');
select is(pg_temp.save('a_owner', 'c4', p_text => 'Hello {{nickname}}, it is due on {{due_date}}.'), 'SM803:bad_field', 'C4 a field that does not exist is refused');
select is(pg_temp.save('a_owner', 'c5', p_text => 'Hello {{name}}, we guarantee this date: {{due_date}}.'), 'SM803:text_words', 'C5 a promise word is refused');
select is(pg_temp.save('a_owner', 'c6', p_tpl => 'tpl_f'), 'SM803:template_purpose', 'C6 a template that is not a reminder template is refused');
select is(pg_temp.save('a_owner', 'c7', p_tpl => 'tpl_p'), 'SM803:template_not_approved', 'C7 a template that is not approved is refused');
select is(pg_temp.save('a_owner', 'c8', p_tpl => 'tpl_h'), 'SM803:template_language', 'C8 a template in another language is refused');
select is(pg_temp.save('a_owner', 'c9', p_tpl => 'nothing'), 'SM803:no_template', 'C9 a template that does not exist is refused');
select is(pg_temp.save('a_owner', 'c10', p_steps => '[{"offset_days": 0, "time": "22:00"}]'), 'SM803:step_in_quiet_hours', 'C10 a WhatsApp step inside the quiet hours is refused');
select is(pg_temp.save('a_owner', 'c11', p_text => 'Hello {{name}}, flat {{reference}} is due on {{due_date}}.'), 'SM803:contact_missing_reference', 'C11 a reference field with nobody''s reference is refused');
select is(pg_temp.save('a_owner', 'c12', p_steps => '[{"offset_days": -3, "time": "10:00"}, {"offset_days": -2, "time": "10:00"}, {"offset_days": -1, "time": "10:00"}, {"offset_days": 0, "time": "10:00"}]'), '22023:', 'C12 more than three steps is invalid');
select is(pg_temp.save('a_owner', 'c13', p_steps => '[{"offset_days": 31, "time": "10:00"}]'), '22023:', 'C13 a step more than 30 days after is invalid');
select is(pg_temp.save('a_owner', 'c14', p_steps => '[{"offset_days": -61, "time": "10:00"}]'), '22023:', 'C14 ... or more than 60 days before');
select is(pg_temp.save('a_owner', 'c15', p_unit => 'day'), '22023:', 'C15 a repeat other than week, month or year is invalid');
select is(pg_temp.save('a_owner', 'c16', p_every => 25), '22023:', 'C16 every 25 is invalid');
select is(pg_temp.save('a_owner', 'c17', p_contacts => jsonb_build_array(jsonb_build_object('contact_id', tests.rid('p1')), jsonb_build_object('contact_id', tests.rid('p1')))), '22023:', 'C17 a customer listed twice is invalid');
select is(pg_temp.save('a_owner', 'c18', p_contacts => jsonb_build_array(jsonb_build_object('contact_id', tests.rid('b_contact')))), '22023:', 'C18 a customer of another workspace is invalid');
select is(pg_temp.save('a_owner', 'c19', p_contacts => '[]'::jsonb), '22023:', 'C19 an empty list is invalid');
select is(pg_temp.save('a_owner', 'c20', p_channel => 'call', p_steps => '[{"offset_days": -1, "time": "10:00"}, {"offset_days": 0, "time": "10:00"}]'), '22023:', 'C20 a call task has exactly one step');
select is(pg_temp.save('a_owner', 'c21', p_contacts => jsonb_build_array(jsonb_build_object('contact_id', tests.rid('p1'), 'reference', 'bad <b>'))), '22023:', 'C21 a reference outside letters, digits and / . _ - is invalid');
select is((select count(*) from public.recurring_reminders where tenant_id = tests.tid('a')), 2::bigint, 'C22 none of the refused ones was made');

-- ============================================================================ D. create, retry, read
select is(pg_temp.val('a_owner', format($q$select (public.recurring_reminder_save(%L, %L, 'Monthly rent', 'whatsapp', 'en', %L, 'Hello {{name}}, your rent is due on {{due_date}}. Thank you, {{business}}.', 'month', 1, date '2026-11-05',
      '[{"offset_days": -3, "time": "10:00"}, {"offset_days": 0, "time": "10:00"}]'::jsonb, %L::jsonb) ->> 'created')$q$, tests.tid('a'), tests.rid('r1'), tests.rid('tpl'), pg_temp.people()::text)), 'false', 'D1 the same id and the same words give the rule back (created: false), not a second one');
select is(pg_temp.save('a_owner', 'r1', p_text => 'Hello {{name}}, the rent is due on {{due_date}}.'), '23505:', 'D2 the same id with other words is a conflict');
select is((select count(*) from public.recurring_reminders where tenant_id = tests.tid('a')), 2::bigint, 'D3 still two rules');
select is(pg_temp.rule('r1', 'next_k'), '0', 'D4 on 1 Nov the first due date (5 Nov) is occurrence 0');
select is(pg_temp.val('a_owner', format($q$select (public.recurring_reminder_get(%L, %L) ->> 'next_due')$q$, tests.tid('a'), tests.rid('r1'))), '2026-11-05', 'D5 its next due date');
select is(pg_temp.val('a_owner', format($q$select (public.recurring_reminder_get(%L, %L) -> 'upcoming')::text$q$, tests.tid('a'), tests.rid('r1'))), '["2026-11-05", "2026-12-05", "2027-01-05"]', 'D6 the next three due dates');
select is(pg_temp.val('a_owner', format($q$select jsonb_array_length(public.recurring_reminder_get(%L, %L) -> 'contacts')::text$q$, tests.tid('a'), tests.rid('r1'))), '4', 'D7 four people on the list');
select ok(pg_temp.val('a_owner', format($q$select public.recurring_reminder_get(%L, %L)::text$q$, tests.tid('a'), tests.rid('r1'))) !~* '(phone|90002|email)', 'D8 no phone number or e-mail in the answer');
select is(pg_temp.rule('r2', 'next_k') , '0', 'D9 a yearly rule from 10 Mar 2027 starts at occurrence 0');
select is((select count(*) from public.audit_events where tenant_id = tests.tid('a') and action = 'recurring_reminder.created'), 2::bigint, 'D10 each creation is audited');

-- ============================================================================ E. the worker
-- 1 Nov 11:00: the first step (3 days before 5 Nov = 2 Nov) is not due
select is(pg_temp.rrun(), '0/0/0/0', 'E1 1 Nov: nothing is due yet');
-- 2 Nov 08:00: the rule is due, but both switches are off
select pg_temp.pin('2026-11-02T08:00:00+05:30');
select is(pg_temp.rrun(), '0/0/1/0', 'E2 2 Nov, both switches OFF: the rule waits (counted, nothing made)');
update public.platform_flags set enabled = true where key = 'outbox_enabled';
select is(pg_temp.rrun(), '0/0/1/0', 'E3 the global switch on, the business''s automatic sending still off: nothing is made');
select is(pg_temp.try('a_owner', format($$select public.outbox_set_settings(%L, true, 3)$$, tests.tid('a'))), 'ok', 'E4 (setup) the Owner turns automatic sending on');
select is(pg_temp.rrun(), '1/0/0/0', 'E5 both on: the campaign of 5 Nov is made (the yearly rule starts 10 Mar 2027, so it is not due) ...');
select is((select count(*) from public.campaigns where id = pg_temp.camp('r1', '2026-11-05')), 1::bigint, 'E6 ... one campaign with the derived id');
select is((select kind || '/' || status from public.campaigns where id = pg_temp.camp('r1', '2026-11-05')), 'event/approved', 'E7 an approved campaign of the existing kind (the Campaigns contract keeps its closed list)');
select is((select name from public.campaigns where id = pg_temp.camp('r1', '2026-11-05')), 'Monthly rent - 05 Nov 2026', 'E8 named for its due date');
select is((select approved_by from public.campaigns where id = pg_temp.camp('r1', '2026-11-05')), tests.uid('a_owner'), 'E9 approved by the rule''s author');
select is((select count(*) from public.campaign_recipients where campaign_id = pg_temp.camp('r1', '2026-11-05')), 4::bigint, 'E10 four people on its list');
select is((select count(*) from public.campaign_steps where campaign_id = pg_temp.camp('r1', '2026-11-05') and status = 'planned'), 8::bigint, 'E11 eight steps planned (two for each person)');
select is((select count(*) from public.campaign_recipients where campaign_id = pg_temp.camp('r1', '2026-11-05') and amount_paise is not null), 0::bigint, 'E12 no amount anywhere');
select is(pg_temp.rule('r1', 'next_k') || '/' || pg_temp.rule('r1', 'occurrences') || '/' || pg_temp.rule('r1', 'last_due_date'), '1/1/2026-11-05', 'E13 the rule moved on to the next due date');
select is(pg_temp.rrun(), '0/0/0/0', 'E14 asking again makes nothing more');
-- a retry that lost the move (a crash after the campaign was made): the rule goes back, the worker asks again, and nothing is made twice
update public.recurring_reminders set next_k = 0, occurrences = 0, last_due_date = null where id = tests.rid('r1');
select is(pg_temp.rrun(), '0/0/0/0', 'E15 a repeated due date: the campaign is already there, so nothing is made ...');
select is((select count(*) from public.campaigns where tenant_id = tests.tid('a') and name like 'Monthly rent%'), 1::bigint, 'E16 ... there is still ONE campaign for 5 Nov');
select is(pg_temp.rule('r1', 'next_k'), '1', 'E17 ... and the rule has moved on again');
-- the existing runner sends each step at its time, under every per-message rule
select pg_temp.pin('2026-11-02T10:30:00+05:30');
select is(pg_temp.crun(), '2/0/2/0/0', 'E18 2 Nov 10:30: Ravi and Sita queued; Anil (said STOP) and Latha (never agreed to WhatsApp) are blocked by the outbox''s own rules');
select is((select count(*) from public.outbox_messages where category = 'campaign_reminder' and tenant_id = tests.tid('a')), 4::bigint, 'E19 four ordinary outbox messages, category campaign_reminder');
select is((select m.status || '/' || m.reason from public.outbox_messages m join public.campaign_steps s on s.outbox_message_id = m.id join public.campaign_recipients r on r.id = s.recipient_id where r.contact_id = tests.rid('p3') and s.campaign_id = pg_temp.camp('r1', '2026-11-05') and s.step_no = 1), 'blocked/stopped', 'E20 a person who said STOP is blocked (stopped)');
select is((select m.status || '/' || m.reason from public.outbox_messages m join public.campaign_steps s on s.outbox_message_id = m.id join public.campaign_recipients r on r.id = s.recipient_id where r.contact_id = tests.rid('p4') and s.campaign_id = pg_temp.camp('r1', '2026-11-05') and s.step_no = 1), 'blocked/no_opt_in', 'E21 a person who never agreed is blocked (no_opt_in)');
select is(pg_temp.crun(), '0/0/0/0/0', 'E22 asking the runner again sends nothing more');
-- the next month
select pg_temp.pin('2026-12-02T08:00:00+05:30');
select is(pg_temp.rrun(), '1/0/0/0', 'E23 2 Dec: the campaign of 5 Dec is made');
select is((select count(*) from public.campaigns where tenant_id = tests.tid('a') and name like 'Monthly rent%'), 2::bigint, 'E24 two campaigns now, one for each due date');

-- ============================================================================ F. pause, resume, delete
select pg_temp.pin('2026-11-05T10:30:00+05:30');
select ok(pg_temp.state('a_owner', 'r1', 'pause') ~ '"status": "paused"', 'F1 the Owner pauses the rule');
select ok(((pg_temp.state('a_owner', 'r1', 'pause'))::jsonb ->> 'campaigns_moved') = '0', 'F2 pausing again answers the rule as it is');
select is((select status from public.campaigns where id = pg_temp.camp('r1', '2026-11-05')), 'paused', 'F3 the open campaign of 5 Nov was paused with it');
select is(pg_temp.crun(), '0/0/0/0/0', 'F4 a paused campaign sends nothing');
select pg_temp.pin('2026-12-20T08:00:00+05:30');
select is(pg_temp.rrun(), '0/0/0/0', 'F5 a paused rule makes nothing');
select pg_temp.pin('2027-03-01T08:00:00+05:30');
select is((pg_temp.state('a_admin', 'r1', 'resume'))::jsonb ->> 'campaigns_moved', '2', 'F6 an Admin resumes it: the two open campaigns follow');
select is(pg_temp.rule('r1', 'next_k'), '4', 'F7 the dates that went by while it was paused are not made up: the next one is 5 Mar 2027');
select is(pg_temp.rule('r1', 'status'), 'active', 'F8 active again');
select is((select count(*) from public.campaign_steps where campaign_id = pg_temp.camp('r1', '2026-12-05') and status = 'skipped' and reason = 'missed'), 8::bigint, 'F9 the steps of the resumed campaign that were more than a day late are skipped as missed, never sent in a burst');
select ok(pg_temp.state('a_owner', 'r1', 'resume') ~ '"campaigns_moved": 0', 'F10 resuming a rule that is active answers it as it is');
select is((pg_temp.state('a_owner', 'r1', 'delete'))::jsonb -> 'reminder' ->> 'status', 'deleted', 'F11 the Owner deletes it');
select is(pg_temp.rule('r1', 'contacts'), '[]', 'F12 its list is emptied');
select ok(pg_temp.rule('r1', 'deleted_at') is not null, 'F13 and the time is kept');
select is(pg_temp.state('a_owner', 'r1', 'resume'), 'ERR:SM801', 'F14 a deleted rule cannot be resumed');
select is(pg_temp.state('a_owner', 'r1', 'pause'), 'ERR:SM801', 'F15 ... nor paused');
select ok(pg_temp.state('a_owner', 'r1', 'delete') ~ '"campaigns_moved": 0', 'F16 deleting it again answers it as it is');
select is((select count(*) from public.campaigns where id in (pg_temp.camp('r1', '2026-11-05'), pg_temp.camp('r1', '2026-12-05')) and status = 'cancelled'), 2::bigint, 'F17 the open campaigns were cancelled with it');
select is(pg_temp.val('a_owner', format($q$select jsonb_array_length(public.recurring_reminders_list(%L))::text$q$, tests.tid('a'))), '1', 'F18 the list leaves a deleted rule out ...');
select is(pg_temp.val('a_owner', format($q$select jsonb_array_length(public.recurring_reminders_list(%L, 'deleted'))::text$q$, tests.tid('a'))), '1', 'F19 ... unless asked for the deleted ones');
select is(pg_temp.rrun(), '0/0/0/0', 'F20 a deleted rule makes nothing');

-- ============================================================================ G. a call task on the call list
select pg_temp.pin('2026-12-01T09:00:00+05:30');
select is(pg_temp.save('a_owner', 'g1', p_channel => 'call', p_steps => '[{"offset_days": 0, "time": "10:00"}]', p_anchor => '2026-12-20', p_text => 'Hello {{name}}, a call about {{due_date}}.'), 'ok', 'G1 a call task: one step on the day');
select pg_temp.pin('2026-12-20T08:00:00+05:30');
select is(pg_temp.rrun(), '1/0/0/0', 'G2 20 Dec: the call task''s campaign is made');
select is((select count(*) from public.campaign_steps where campaign_id = pg_temp.camp('g1', '2026-12-20')), 0::bigint, 'G3 it has no WhatsApp steps');
select is((select count(*) from public.call_list_items where campaign_id = pg_temp.camp('g1', '2026-12-20') and contact_id = tests.rid('p1')), 1::bigint, 'G4 Ravi is on the call list');
select is((select count(*) from public.call_list_items where campaign_id = pg_temp.camp('g1', '2026-12-20') and contact_id = tests.rid('p3')), 0::bigint, 'G5 Anil (said STOP) is not');
select is((select call_after from public.call_list_items where campaign_id = pg_temp.camp('g1', '2026-12-20') and contact_id = tests.rid('p1')), '2026-12-20T10:00:00+05:30'::timestamptz, 'G6 the item waits for the step''s time');
select is((select r.status from public.call_requests r join public.call_list_items i on i.call_request_id = r.id where i.campaign_id = pg_temp.camp('g1', '2026-12-20') and i.contact_id = tests.rid('p1')), 'approved', 'G7 its call request is approved (with the rule, by its author)');
select is(pg_temp.val('a_sales', format($q$select (select count(*) from jsonb_array_elements(public.call_list(%L)) e where e ->> 'campaign_name' like 'Monthly rent%%')::text$q$, tests.tid('a'))) >= '1', true, 'G8 staff see it on the call list');
select is(pg_temp.rrun(), '0/0/0/0', 'G9 asking again makes nothing more');

-- ============================================================================ I. the author must still be an Owner
select pg_temp.pin('2027-01-20T08:00:00+05:30');
update public.recurring_reminders set created_by = tests.uid('a_admin') where id = tests.rid('g1');   -- (as if its Owner had left or been made an Admin)
select is(pg_temp.rrun(), '0/0/1/0', 'I1 20 Jan: the rule is due, but its author is no longer an Owner: counted as off, nothing made');
select is(pg_temp.rule('g1', 'status'), 'paused', 'I2 the rule was paused ...');
select ok(pg_temp.rule('g1', 'paused_at') is not null, 'I3 ... with the time kept');
select is((select count(*) from public.campaigns where id = pg_temp.camp('g1', '2027-01-20')), 0::bigint, 'I4 no campaign was made for the date');
select is(pg_temp.state('a_admin', 'g1', 'resume'), 'ERR:42501', 'I5 an Admin cannot resume it: its approver is gone, and only an Owner approves');
select is((pg_temp.state('a_owner', 'g1', 'resume'))::jsonb -> 'reminder' ->> 'status', 'active', 'I6 an Owner resumes it ...');
select is(pg_temp.rule('g1', 'created_by'), tests.uid('a_owner')::text, 'I7 ... and becomes its approver');
select is(pg_temp.rrun(), '1/0/0/0', 'I8 and the date is made');
select is((select approved_by from public.campaigns where id = pg_temp.camp('g1', '2027-01-20')), tests.uid('a_owner'), 'I9 approved by that Owner');

-- ============================================================================ H. privileges and the table
select ok(not has_function_privilege('anon', 'public.recurring_reminder_save(uuid, uuid, text, text, text, uuid, text, text, integer, date, jsonb, jsonb)', 'execute'), 'H1 signed out cannot make one');
select ok(not has_function_privilege('anon', 'public.recurring_reminder_set_state(uuid, uuid, text)', 'execute') and not has_function_privilege('anon', 'public.scheduler_recurring_run(integer)', 'execute')
          and not has_function_privilege('anon', 'public.recurring_reminders_list(uuid, text, integer, timestamptz, uuid)', 'execute') and not has_function_privilege('anon', 'public.recurring_reminder_get(uuid, uuid)', 'execute'), 'H2 nor use any other door');
select ok(not has_function_privilege('authenticated', 'app.recurring_materialise(uuid, public.recurring_reminders)', 'execute') and not has_function_privilege('authenticated', 'app.recurring_campaigns_apply(public.recurring_reminders, text)', 'execute'), 'H3 the internal steps are callable by no client');
select ok(has_table_privilege('authenticated', 'public.recurring_reminders', 'select') and not has_table_privilege('authenticated', 'public.recurring_reminders', 'insert') and not has_table_privilege('authenticated', 'public.recurring_reminders', 'update')
          and not has_table_privilege('authenticated', 'public.recurring_reminders', 'delete'), 'H4 a client can only read the table');
select is(pg_temp.val('a_viewer', 'select count(*)::text from public.recurring_reminders'), '0', 'H5 a Viewer sees no rows');
select is(pg_temp.val('b_owner', format($q$select count(*)::text from public.recurring_reminders where tenant_id = %L$q$, tests.tid('a'))), '0', 'H6 another workspace sees none of them');
select is(pg_temp.val('a_owner', format($q$select (count(*) > 0)::text from public.recurring_reminders where tenant_id = %L$q$, tests.tid('a'))), 'true', 'H7 the Owner sees its own');
select is(pg_temp.try('a_owner', 'delete from public.recurring_reminders'), '42501', 'H8 a client cannot delete');
select throws_ok(format($$delete from public.recurring_reminders where id = %L$$, tests.rid('g1')), '42501', null, 'H9 not even the table''s owner deletes a rule: it is marked deleted');
select throws_ok(format($$update public.recurring_reminders set status = 'active' where id = %L$$, tests.rid('r1')), '42501', null, 'H10 a deleted rule cannot come back');
select throws_ok('truncate public.recurring_reminders', '42501', null, 'H11 and the table is never truncated');

select * from finish();
rollback;
