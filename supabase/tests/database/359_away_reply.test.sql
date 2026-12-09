-- Migration 20261231997901: the "assistant is away" reply. A saved text is sent back to a customer's WhatsApp message when nothing is going to answer by itself. OFF unless the Owner switches it on.
--   A catalog   B the switch and the texts (roles, second factor, validation, audit)   C what waits   D what does NOT   E the reply goes through the outbox   F once only
-- THE CLOCK is pinned (app.outbox_now) to Monday 2026-10-05 14:00 IST.
begin;
select no_plan();
select tests.seed_two_tenants();
insert into public.talk_training (tenant_id, doc, updated_by) values (tests.tid('a'), '{"say_ai_when_greeting": true}', gen_random_uuid());   -- 21 Nov 2026: the AI line follows the business's setting (default OFF); this business turned it on
select tests.seed_crm();
select tests.seed_t008();
select tests.seed_t009();
select app.operator_set_outbox(true);
select app.operator_register_scheduler('outsider@test.local');
select app.operator_enable_assistant((select slug from public.tenants where id = tests.tid('a')));

create function pg_temp.pin(p_instant timestamptz) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant::text);
end $fn$;
create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select md5(p) || md5(p || 'x') $$;
create function pg_temp.mk(p_label text, p_tenant text default 'a') returns void language plpgsql as $$
begin
  insert into public.contacts (id, tenant_id, company_id, full_name, phone)
  values (tests.rid(p_label || '_c'), tests.tid(p_tenant), tests.rid(p_tenant || '_company'), 'Contact ' || p_label, '+00 9' || lpad((abs(hashtext(p_label)) % 100000)::text, 5, '0'));
  insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid(p_label), tests.tid(p_tenant), tests.rid(p_tenant || '_company'), tests.rid(p_label || '_c'));
  if p_tenant = 'a' then
    perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, tests.rid(p_label || '_c'), jsonb_build_object('version', 1, 'phone', pg_temp.h(p_label || '_p'))::text));
    perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_consent(%L, %L, 'whatsapp', 'granted', 'explicit_consent', 'web_form', 'form:bb')$q$, tests.tid(p_tenant), tests.rid(p_label || '_c')));
  end if;
end $$;
create function pg_temp.sch(p_sql text) returns text language sql as $$ select pg_temp.sc('outsider', p_sql) $$;
create function pg_temp.inbound(p_lead text, p_at text, p_body text default 'Is the green saree in stock?', p_tenant text default 'a') returns uuid language plpgsql as $$
declare v uuid := gen_random_uuid();
begin
  insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via) values (v, tests.tid(p_tenant), tests.rid(p_lead), 'whatsapp', p_at::timestamptz, p_body, 'manual');
  return v;
end $$;
create function pg_temp.pending() returns jsonb language plpgsql as $$
declare r text;
begin r := pg_temp.sch('select public.scheduler_away_reply_pending(10)::text'); return case when r like 'ERR:%' then jsonb_build_array(r) else r::jsonb end; end $$;
create function pg_temp.has(p_enq uuid) returns boolean language sql as $$ select exists (select 1 from jsonb_array_elements(pg_temp.pending()) e where e ->> 'enquiry_id' = p_enq::text) $$;
create function pg_temp.sub(p_enq uuid, p_text text) returns text language sql as $$
  select pg_temp.sch(format($q$select public.scheduler_away_reply_submit(%L, %L, 'en')::text$q$, p_enq, p_text)) $$;

select pg_temp.pin(timestamptz '2026-10-05 14:00:00+05:30');
-- A. catalog
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname in ('away_reply_get', 'away_reply_set', 'scheduler_away_reply_pending', 'scheduler_away_reply_submit')
  and p.prosecdef and p.proconfig @> array['search_path=""'] and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 4::bigint, 'A1: four security-definer functions, authenticated only');
select is((select count(*) from information_schema.role_table_grants where table_schema = 'workspace' and table_name in ('away_reply', 'away_reply_done') and grantee in ('anon', 'authenticated', 'public', 'service_role')), 0::bigint, 'A2: the tables are reached only through the functions');

-- B. the switch and the texts
select is(pg_temp.sc('a_viewer', format($q$select public.away_reply_get(%L)::text$q$, tests.tid('a')))::jsonb -> 'enabled', 'false'::jsonb, 'B1: every member reads it; it starts OFF');
select is(pg_temp.sc('a_viewer', format($q$select public.away_reply_get(%L)::text$q$, tests.tid('a')))::jsonb -> 'texts', '{}'::jsonb, 'B2: and with no texts');
select is(pg_temp.sc('b_owner', format($q$select public.away_reply_get(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'B3: another business reads nothing of ours');
select is(pg_temp.sc('a_admin', format($q$select public.away_reply_set(%L, true, '{"en": "We are away."}'::jsonb)::text$q$, tests.tid('a'))), 'ERR:42501', 'B4: an Admin cannot switch it');
select is(pg_temp.sc('a_sales', format($q$select public.away_reply_set(%L, true, '{"en": "We are away."}'::jsonb)::text$q$, tests.tid('a'))), 'ERR:42501', 'B5: nor Sales');
select ok(pg_temp.sc('a_owner', format($q$select public.away_reply_set(%L, true, '{"en": "We are away."}'::jsonb)::text$q$, tests.tid('a')), 'aal1') like 'ERR:%', 'B6: the Owner needs the second factor');
select ok(pg_temp.sc('a_owner', format($q$select public.away_reply_set(%L, true, '{"xx": "We are away."}'::jsonb)::text$q$, tests.tid('a'))) like 'ERR:%', 'B7: an unknown language is refused');
select ok(pg_temp.sc('a_owner', format($q$select public.away_reply_set(%L, true, '{"en": ""}'::jsonb)::text$q$, tests.tid('a'))) like 'ERR:%', 'B8: an empty text is refused');
select ok(pg_temp.sc('a_owner', format($q$select public.away_reply_set(%L, true, %L::jsonb)::text$q$, tests.tid('a'), jsonb_build_object('en', repeat('x', 501))::text)) like 'ERR:%', 'B9: a text over 500 characters is refused');
select ok(pg_temp.sc('a_owner', format($q$select public.away_reply_set(%L, true, '{"en": 5}'::jsonb)::text$q$, tests.tid('a'))) like 'ERR:%', 'B10: a text that is not text is refused');
select ok(pg_temp.sc('a_owner', format($q$select public.away_reply_set(%L, null, '{}'::jsonb)::text$q$, tests.tid('a'))) like 'ERR:%', 'B11: a missing switch is refused');
select is(pg_temp.sc('a_owner', format($q$select public.away_reply_set(%L, true, '{"en": "Thank you for your message. The shop will reply when it opens.", "te": "మీ మెసేజ్ కి ధన్యవాదాలు అండీ. షాప్ తెరిచాక రిప్లై ఇస్తాం."}'::jsonb)::text$q$, tests.tid('a')))::jsonb -> 'enabled', 'true'::jsonb, 'B12: the Owner (second factor) switches it on with texts');
select is((select count(*) from public.audit_events where tenant_id = tests.tid('a') and action = 'assistant.away_reply_changed'), 1::bigint, 'B13: the change is audited');
select is(pg_temp.sc('b_owner', format($q$select public.away_reply_get(%L)::text$q$, tests.tid('b')))::jsonb -> 'enabled', 'false'::jsonb, 'B14: the other business is unaffected');

-- C. what waits
select pg_temp.mk('aw1');
select pg_temp.mk('aw2');
select pg_temp.mk('aw3');
select pg_temp.mk('aw4');
create temp table aw_e (k text primary key, id uuid) on commit drop;
insert into aw_e values ('aw1', pg_temp.inbound('aw1', '2026-10-05 13:55:00+05:30', 'Is the green saree in stock?'));
select is(pg_temp.has((select id from aw_e where k = 'aw1')), true, 'C1: with the automatic reply OFF, the newest message waits for the away reply');
select is((select e -> 'texts' ->> 'te' from jsonb_array_elements(pg_temp.pending()) e where e ->> 'enquiry_id' = (select id::text from aw_e where k = 'aw1')) is not null, true, 'C2: with the saved texts');
select is(pg_temp.sch('select public.scheduler_away_reply_pending(0)::text'), 'ERR:22023', 'C3: a limit of zero is refused');
select is(pg_temp.sc('a_owner', 'select public.scheduler_away_reply_pending(5)::text'), 'ERR:42501', 'C4: an Owner is not the worker');
-- nothing waits while the automatic reply is going to answer
select ok(pg_temp.sc('a_owner', format($q$select public.auto_reply_set(%L, true)::text$q$, tests.tid('a')))::jsonb -> 'enabled' = 'true'::jsonb, 'C5: the Owner switches the automatic reply on');
select is(pg_temp.has((select id from aw_e where k = 'aw1')), false, 'C6: the automatic reply will answer: no away reply');
select ok(pg_temp.sc('a_owner', format($q$select public.auto_reply_set(%L, false)::text$q$, tests.tid('a')))::jsonb -> 'enabled' = 'false'::jsonb, 'C7: ...off again');
select is(pg_temp.has((select id from aw_e where k = 'aw1')), true, 'C8: and the away reply waits again');
-- D. what does not
insert into aw_e values ('aw2', pg_temp.inbound('aw2', '2026-10-04 13:00:00+05:30'));
select is(pg_temp.has((select id from aw_e where k = 'aw2')), false, 'D1: a message older than 24 hours is not answered');
insert into aw_e values ('aw3', pg_temp.inbound('aw3', '2026-10-05 13:40:00+05:30'));
select app.outbox_submit_core(tests.uid('a_owner'), gen_random_uuid(), tests.tid('a'), tests.rid('aw3'), 'whatsapp', 'A person already wrote back', 'en', 'reply_to_inbound', 'owner', false, false, '{}'::uuid[], false, null);
select is(pg_temp.has((select id from aw_e where k = 'aw3')), false, 'D2: a message somebody already answered is not answered again');
insert into aw_e values ('aw4', pg_temp.inbound('aw4', '2026-10-05 13:50:00+05:30', '[image]'));
select is(pg_temp.has((select id from aw_e where k = 'aw4')), false, 'D3: a picture or a voice note (no words) is left to a person');
select pg_temp.mk('awb', 'b');
insert into aw_e values ('awb', pg_temp.inbound('awb', '2026-10-05 13:56:00+05:30', 'business b?', 'b'));
select is(pg_temp.has((select id from aw_e where k = 'awb')), false, 'D4: another business, with its switch off, is not touched');
select ok(pg_temp.sc('a_owner', format($q$select public.away_reply_set(%L, false, '{"en": "We are away."}'::jsonb)::text$q$, tests.tid('a')))::jsonb -> 'enabled' = 'false'::jsonb, 'D5: switched off');
select is(pg_temp.has((select id from aw_e where k = 'aw1')), false, 'D6: switched off: nothing waits');
select ok(pg_temp.sc('a_owner', format($q$select public.away_reply_set(%L, true, '{"en": "Thank you for your message. The shop will reply when it opens."}'::jsonb)::text$q$, tests.tid('a')))::jsonb -> 'enabled' = 'true'::jsonb, 'D7: ...and on again');
select app.operator_set_outbox(false);
select is(pg_temp.has((select id from aw_e where k = 'aw1')), false, 'D8: with sending stopped for the whole system, nothing waits');
select app.operator_set_outbox(true);

-- E. the reply goes through the outbox
select is((pg_temp.sub((select id from aw_e where k = 'aw1'), 'Thank you for your message. The shop will reply when it opens.')::jsonb) ->> 'outcome', 'submitted', 'E1: submitted');
select is((select count(*) from public.outbox_messages where tenant_id = tests.tid('a') and lead_id = tests.rid('aw1') and category = 'reply_to_inbound' and source = 'assistant'), 1::bigint, 'E2: one outbox message, a reply to an inbound, from the assistant');
select is((select result from workspace.away_reply_done where enquiry_id = (select id from aw_e where k = 'aw1')) in ('sent', 'held_for_owner'), true, 'E3: the message is recorded as looked at');
select is((pg_temp.sub((select id from aw_e where k = 'aw1'), 'Again')::jsonb) ->> 'outcome', 'not_pending', 'E4: the same message is never answered twice');
select is(pg_temp.sub((select id from aw_e where k = 'aw1'), repeat('x', 501)), 'ERR:22023', 'E5: a text over 500 characters is refused');
select is(pg_temp.sch(format($q$select public.scheduler_away_reply_submit(%L, 'Hi', 'xx')::text$q$, (select id from aw_e where k = 'aw1'))), 'ERR:22023', 'E6: an unknown language is refused');

-- F. once only
insert into aw_e values ('aw1b', pg_temp.inbound('aw1', '2026-10-05 13:58:00+05:30', 'And the blue one?'));
select is(pg_temp.has((select id from aw_e where k = 'aw1b')), false, 'F1: the same customer is not answered again within 12 hours');

select * from finish();
rollback;
