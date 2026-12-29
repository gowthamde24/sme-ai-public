-- A template's {{1}} is always the customer's first name, also in a campaign: the campaign's text is never put there (migration 20261231998887).
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.cn_construction('a');

create function pg_temp.pin(p_instant text) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant);
end $fn$;
select pg_temp.pin('2026-11-01T11:00:00+05:30');

create function pg_temp.at(p_aal text, p_user text, p_sql text) returns text language plpgsql as $$
declare r text;
begin
  perform tests.as_aal(p_aal);
  r := tests.sqlstate_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
  perform tests.as_aal('aal2');
  return r;
end $$;
create function pg_temp.try(p_user text, p_sql text) returns text language sql as $$ select pg_temp.at('aal2', p_user, p_sql) $$;
create function pg_temp.sc(p_sql text) returns text language plpgsql as $$ begin execute p_sql; return 'ok'; exception when others then return sqlstate; end $$;
create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), p_sql); exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select md5(p) || md5(p || 'x') $$;
-- a person: contact + lead + (optionally) a suppression key and the WhatsApp consent
create function pg_temp.mk(p_label text, p_name text, p_phone text, p_key boolean default true, p_consent boolean default true) returns void language plpgsql as $$
begin
  insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid(p_label), tests.tid('a'), tests.rid('a_company'), p_name, p_phone);
  insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid(p_label || '_l'), tests.tid('a'), tests.rid('a_company'), tests.rid(p_label));
  if p_key then
    perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, tests.rid(p_label), jsonb_build_object('version', 1, 'phone', pg_temp.h(p_label || '_p'))::text));
  end if;
  if p_consent then
    perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_consent(%L, %L, 'whatsapp', 'granted', 'explicit_consent', 'web_form', 'form:cp')$q$, tests.tid('a'), tests.rid(p_label)));
  end if;
end $$;
create function pg_temp.add(p_camp text, p_rows jsonb) returns text language sql as $$
  select pg_temp.val('a_owner', format($q$select (public.campaign_recipients_add(%L, %L, %L::jsonb)->>'added')$q$, tests.tid('a'), tests.rid(p_camp), p_rows::text))
$$;
create function pg_temp.approve(p_camp text) returns text language sql as $$
  select pg_temp.try('a_owner', format($q$select public.campaign_approve(%L, %L, (public.campaign_preview(%L, %L)->>'samples_sha256'))$q$, tests.tid('a'), tests.rid(p_camp), tests.tid('a'), tests.rid(p_camp)))
$$;
-- the worker: every call is made as the registered principal (the unaffiliated fixture user "outsider")
create function pg_temp.sch(p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid('outsider'), p_sql); exception when others then return 'ERR:' || sqlstate; end $$;
-- one pass: 'queued/held/blocked/skipped/errors'
create function pg_temp.run(p_tenant text default 'a', p_limit int default 50) returns text language sql as $$
  select coalesce((select (j->>'queued') || '/' || (j->>'held') || '/' || (j->>'blocked') || '/' || (j->>'skipped') || '/' || (j->>'errors') from (select pg_temp.sch(format('select public.scheduler_campaign_run(%L, %s)::text', tests.tid(p_tenant), p_limit))::jsonb j) x where 1 = 1), 'x')
$$;

create function pg_temp.j(p_json text, p_key text) returns text language sql as $$ select case when p_json like 'ERR:%' then p_json else (p_json::jsonb) ->> p_key end $$;
create function pg_temp.row(p_contact text, p_due text) returns jsonb language sql as $$ select jsonb_build_object('contact_id', tests.rid(p_contact), 'due_date', p_due) $$;
create function pg_temp.osave(p_id text, p_text text, p_tpl text, p_name text default 'Diwali offer') returns text language sql as $$
  select pg_temp.try('a_owner', format($q$select public.campaign_save(%L, %L, %L, 'offer', 'en', %L, %L, '[{"offset_days": 0, "time": "11:00"}]'::jsonb, null, 24)$q$, tests.rid(p_id), tests.tid('a'), p_name, tests.rid(p_tpl), p_text))
$$;
create function pg_temp.oset(p_id text, p_label text, p_cap int default 1) returns text language sql as $$
  select pg_temp.val('a_owner', format($q$select public.campaign_offer_set(%L, %L, %L, %s)::text$q$, tests.tid('a'), tests.rid(p_id), p_label, p_cap))
$$;
create function pg_temp.issues(p_id text) returns text language sql as $$ select coalesce(array_to_string(app.campaign_issues(tests.tid('a'), tests.rid(p_id)), ','), '') $$;
create function pg_temp.mc(p_contact text, p_how text) returns text language sql as $$
  select pg_temp.val('a_owner', case p_how when 'yes' then format($q$select public.marketing_consent_set(%L, %L, 'said yes in shop')::text$q$, tests.tid('a'), tests.rid(p_contact))
                                            else format($q$select public.marketing_consent_withdraw(%L, %L)::text$q$, tests.tid('a'), tests.rid(p_contact)) end) $$;
create function pg_temp.sst(p_camp text, p_contact text) returns text language sql as $$
  select coalesce((select s.status || coalesce('/' || s.reason, '') from public.campaign_steps s join public.campaign_recipients r on r.id = s.recipient_id where s.campaign_id = tests.rid(p_camp) and r.contact_id = tests.rid(p_contact) and s.step_no = 1), 'none')
$$;
create function pg_temp.msgof(p_camp text, p_contact text) returns uuid language sql as $$
  select s.outbox_message_id from public.campaign_steps s join public.campaign_recipients r on r.id = s.recipient_id where s.campaign_id = tests.rid(p_camp) and r.contact_id = tests.rid(p_contact) and s.step_no = 1
$$;

select pg_temp.pin('2026-11-12T10:00:00+05:30');   -- a Thursday
insert into integrations.whatsapp_accounts (tenant_id, waba_id, phone_number_id, display_phone, token_ref, status) values (tests.tid('a'), '200000000000001', '100000000000001', '+91 98765 43210', 'shop_a', 'active');
insert into integrations.wa_templates (id, tenant_id, name, language, category, purpose, body, status) values
  (tests.rid('t1'), tests.tid('a'), 'our_sunday_words', 'en', 'utility', 'reminder', 'Hello {{1}}, we are open on Sunday too. Reply here to know more.', 'approved'),
  (tests.rid('t2'), tests.tid('a'), 'our_sunday_words_two', 'en', 'utility', 'reminder', 'Hello {{1}}, {{2}} is open on Sunday too. Reply here to know more.', 'approved');
select pg_temp.mk('p1', 'Ravi Kumar', '+00 90003 00001');
create function pg_temp.camp(p_id text, p_tpl text, p_text text) returns text language sql as $$
  select pg_temp.try('a_owner', format($q$select public.campaign_save(%L, %L, 'Sunday', 'payment_due', 'en', %L, %L, '[{"offset_days": 0, "time": "11:00"}]'::jsonb, null, 24)$q$, tests.rid(p_id), tests.tid('a'), tests.rid(p_tpl), p_text)) $$;
create function pg_temp.tpl(p_camp text, p_at text default '2026-11-12T12:00:00+05:30') returns jsonb language sql as $$ select app.wa_send_context((select m from public.outbox_messages m where m.id = pg_temp.msgof(p_camp, 'p1')), p_at::timestamptz) -> 'template' $$;

-- A. what can be approved
select is(pg_temp.camp('c1', 't1', 'The parents meeting is on Friday at four. Please come.') || pg_temp.camp('c2', 't2', 'The parents meeting is on Friday at five. Please come.')
       || pg_temp.camp('c3', 't1', 'Hello {{name}}, we are open on Sunday too. Reply here to know more.') || pg_temp.camp('c4', 't2', 'Hello {{name}}, {{business}} is open on Sunday too. Reply here to know more.'), 'okokokok', 'A1 (setup) four campaigns: two with words of their own, two with the template''s words');
select is((select string_agg(pg_temp.add(c, jsonb_build_array(pg_temp.row('p1', '2026-11-12'))), '' order by c) from unnest(array['c1', 'c2', 'c3', 'c4']) c), '1111', 'A2 (setup) one person on each');
select is(pg_temp.issues('c1') || '/' || pg_temp.issues('c2'), 'text_not_template/text_not_template', 'A3 words of their own: the template has no place for them, with one blank and with two');
select is(pg_temp.issues('c3') || '/' || pg_temp.issues('c4'), '/', 'A4 the template''s own words: nothing in the way');
select is(pg_temp.approve('c1') || '/' || pg_temp.approve('c2'), 'SM803/SM803', 'A5 the first two cannot be approved');
select is(pg_temp.approve('c3') || '/' || pg_temp.approve('c4'), 'ok/ok', 'A6 the others can');

-- B. a campaign approved before this migration, with words of its own
create temp table keep as select pg_get_functiondef('app.campaign_words_fit(text,text)'::regprocedure) as def;
create or replace function app.campaign_words_fit(p_text text, p_body text) returns boolean language sql immutable set search_path = '' as $$ select true $$;
select is(pg_temp.approve('c1'), 'ok', 'B1 (setup) approved as it was before');
do $$ begin execute (select def from keep); end $$;

-- C. what goes out
select is(app.operator_register_scheduler('Outsider@test.local'), tests.uid('outsider'), 'C1 (setup) the worker account');
update public.platform_flags set enabled = true where key = 'outbox_enabled';
select is(pg_temp.try('a_owner', format($$select public.outbox_set_settings(%L, true, 3)$$, tests.tid('a'))), 'ok', 'C2 (setup) automatic sending on');
select pg_temp.pin('2026-11-12T11:30:00+05:30');
select is(pg_temp.run(), '3/0/0/0/0', 'C3 the three messages are made');
select is(pg_temp.tpl('c3') ->> 'name', 'our_sunday_words', 'C4 the chosen template goes');
select is(pg_temp.tpl('c3') -> 'variables', '["Ravi"]'::jsonb, 'C5 its one blank is the first name, given by the database: the message''s text is not a value');
select is(pg_temp.tpl('c4') -> 'variables' ->> 0, 'Ravi', 'C6 with two blanks the first is the first name too');
select is(jsonb_array_length(pg_temp.tpl('c4') -> 'variables'), 2, 'C7 ... and the second the business');
select is(pg_temp.tpl('c1'), 'null'::jsonb, 'C8 approved before with words of its own: no template goes in its place, and its text is nobody''s name');

-- D. a repeating reminder
create function pg_temp.rem(p_id text, p_text text) returns text language sql as $$
  select pg_temp.try('a_owner', format($q$select public.recurring_reminder_save(%L, %L, 'Sunday', 'whatsapp', 'en', %L, %L, 'month', 1, date '2026-12-10', '[{"offset_days": 0, "time": "11:00"}]'::jsonb, %L::jsonb)$q$,
    tests.tid('a'), tests.rid(p_id), tests.rid('t1'), p_text, jsonb_build_array(jsonb_build_object('contact_id', tests.rid('p1')))::text)) $$;
select is(pg_temp.rem('r1', 'The parents meeting is on Friday at four. Please come.'), 'SM803', 'D1 words of its own: refused when it is made');
select is(pg_temp.rem('r2', 'Hello {{name}}, we are open on Sunday too. Reply here to know more.'), 'ok', 'D2 the template''s words: made');
-- one made before this migration, with words of its own
create or replace function app.campaign_words_fit(p_text text, p_body text) returns boolean language sql immutable set search_path = '' as $$ select true $$;
select is(pg_temp.rem('r3', 'The parents meeting is on Friday at four. Please come.'), 'ok', 'D3 (setup) one made as it was before');
do $$ begin execute (select def from keep); end $$;
select pg_temp.pin('2026-12-10T10:00:00+05:30');
create temp table rr as select pg_temp.sch('select public.scheduler_recurring_run(100)::text')::jsonb as j;
select is((select (j ->> 'created') || '/' || (j ->> 'errors') from rr), '1/0', 'D4 its due date: only the reminder with the template''s words makes its round');
select is((select string_agg(status, ',' order by id = tests.rid('r3')) from public.recurring_reminders), 'active,paused', 'D5 the other one is paused');
select is((select count(*)::int from public.campaigns where id = app.recurring_campaign_id(tests.rid('r3'), '2026-12-10')), 0, 'D6 no round of it is made or approved');
select is((select string_agg(coalesce(e.new_values, e.metadata) ->> 'reason', ',') from public.audit_events e where e.action = 'recurring_reminder.pause' and e.entity_id = tests.rid('r3')), 'text_not_template', 'D7 the record says why');
select is(pg_temp.try('a_owner', format($q$select public.recurring_reminder_set_state(%L, %L, 'resume')$q$, tests.tid('a'), tests.rid('r3'))), 'SM803', 'D8 it cannot be resumed: the same reason');
select is((pg_temp.sch('select public.scheduler_recurring_run(100)::text')::jsonb) ->> 'errors', '0', 'D9 and the next pass leaves it alone');
select is((select count(*)::int from unnest(array['anon', 'authenticated', 'service_role']) r where has_function_privilege(r, 'app.campaign_words_fit(text, text)', 'execute')), 0, 'E1 the rule is the database''s own');

select * from finish();
rollback;
