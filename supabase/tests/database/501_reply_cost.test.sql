-- Migration 20261231998850: a shop that may not send costs no model call, its customers' messages stay and are not answered late in a burst; what an automatic reply costs us is written per shop; the away message says when it pauses.
--   A the leak   B nothing lost, no burst   C who still gets answers   D the lead reader   E the ledger   F the away message's pause   G a customer who cannot get a reply   H place details of the lead finder
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.seed_t008();
select tests.seed_t009();
select app.operator_set_outbox(true);
select app.operator_register_scheduler('outsider@test.local');
select app.operator_register_channel_agent('X6@test.local');
select app.operator_enable_assistant((select slug from public.tenants where id = tests.tid('a')));
create function pg_temp.pin(p_instant timestamptz) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant::text);
end $fn$;
create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.sch(p_sql text) returns text language sql as $$ select pg_temp.sc('outsider', p_sql) $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select md5(p) || md5(p || 'x') $$;
create function pg_temp.mk(p_label text) returns void language plpgsql as $$
begin
  insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid(p_label || '_c'), tests.tid('a'), tests.rid('a_company'), 'Contact ' || p_label, '+00 9' || lpad((abs(hashtext(p_label)) % 100000)::text, 5, '0'));
  insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid(p_label), tests.tid('a'), tests.rid('a_company'), tests.rid(p_label || '_c'));
  perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, tests.rid(p_label || '_c'), jsonb_build_object('version', 1, 'phone', pg_temp.h(p_label || '_p'))::text));
end $$;
create function pg_temp.inbound(p_lead text, p_at timestamptz, p_body text default 'Do you have this in blue?') returns uuid language plpgsql as $$
declare v uuid := gen_random_uuid();
begin
  insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via) values (v, tests.tid('a'), tests.rid(p_lead), 'whatsapp', p_at, p_body, 'manual');
  return v;
end $$;
create function pg_temp.waits(p_fn text, p_enq uuid) returns boolean language sql as $$
  select exists (select 1 from jsonb_array_elements(pg_temp.sch(format('select public.%I(10)::text', p_fn))::jsonb) e where e ->> 'enquiry_id' = p_enq::text) $$;
create function pg_temp.auto(p_enq uuid) returns boolean language sql as $$ select pg_temp.waits('scheduler_auto_reply_pending', p_enq) $$;
create function pg_temp.away(p_enq uuid) returns boolean language sql as $$ select pg_temp.waits('scheduler_away_reply_pending', p_enq) $$;
create function pg_temp.note(p_enq uuid) returns text language sql as $$ select result || ':' || note from workspace.auto_reply_done where enquiry_id = p_enq $$;
create temp table m (k text primary key, id uuid);
create function pg_temp.e(p text) returns uuid language sql as $$ select id from m where k = p $$;

update public.platform_flags set enabled = true where key in ('outbox_enabled', 'legacy_billing_selfserve');
select pg_temp.pin('2026-10-14T11:00:00+05:30');
update public.tenants set trial_started_at = '2026-10-10T09:00:00+05:30' where id = tests.tid('a');
insert into workspace.auto_reply (workspace_id, enabled) values (tests.tid('a'), true) on conflict (workspace_id) do update set enabled = true;
select pg_temp.mk('one'), pg_temp.mk('two'), pg_temp.mk('three');
select app.operator_set_billing_enforced(true);

-- A. the leak
insert into m values ('paid', pg_temp.inbound('one', '2026-10-14T10:50:00+05:30'));
select ok(pg_temp.auto(pg_temp.e('paid')), 'A1 inside the free trial the message waits for a reply');
update public.tenants set trial_started_at = '2026-09-01T09:00:00+05:30' where id = tests.tid('a');
select ok(app.billing_read_only(tests.tid('a')), 'A2 the trial ended without a payment: this shop may not send');
insert into m values ('old', pg_temp.inbound('one', '2026-10-14T10:55:00+05:30')), ('two', pg_temp.inbound('two', '2026-10-14T10:56:00+05:30')), ('fresh', pg_temp.inbound('three', '2026-10-14T10:59:00+05:30'));
select is(pg_temp.auto(pg_temp.e('old')) or pg_temp.auto(pg_temp.e('two')) or pg_temp.auto(pg_temp.e('fresh')), false, 'A3 none of its messages is handed to the worker, so no model is asked');
select is((select count(*)::int from public.outbox_messages where tenant_id = tests.tid('a') and category = 'reply_to_inbound' and status = 'queued' and lead_id in (tests.rid('one'), tests.rid('two'), tests.rid('three'))), 0, 'A4 and no reply lies in the queue');

-- B. nothing lost, no burst
select is(pg_temp.note(pg_temp.e('old')), 'skipped:shop may not send', 'B1 it is written down why there was no answer');
select is(pg_temp.note(pg_temp.e('fresh')), null, 'B2 a message of the last three minutes is not closed yet: the step for visit messages reads it first, and a shop that pays now still answers it');
select is((select count(*)::int from public.enquiries where id in (select id from m)), 4, 'B3 every message is still there for the shop');
select is((pg_temp.sc('a_owner', format($q$select public.billing_access(%L)::text$q$, tests.tid('a')))::jsonb ->> 'access'), 'read_only', 'B4 the shop is told why on every page (the read-only notice reads this)');
select is((pg_temp.sc('a_owner', format($q$select public.billing_resume(%L, 'growth', 'fake', 'sub_fake_rc1')::text$q$, tests.tid('a')))::jsonb -> 'subscription' ->> 'status'), 'active', 'B5 the shop pays again');
select is(pg_temp.auto(pg_temp.e('old')) or pg_temp.auto(pg_temp.e('two')), false, 'B6 the messages of the unpaid time are not answered late');
select ok(pg_temp.auto(pg_temp.e('fresh')), 'B7 the one that has just come is');
insert into m values ('new', pg_temp.inbound('one', '2026-10-14T11:00:00+05:30', 'Are you open today?'));
select ok(pg_temp.auto(pg_temp.e('new')), 'B8 and a new message is answered as usual, also from the same customer');
select is((pg_temp.sch(format($q$select public.scheduler_auto_reply_submit(%L, 'Yes, we are open.', 'en', null, false)::text$q$, pg_temp.e('new')))::jsonb ->> 'outcome'), 'submitted', 'B9 to the end');

-- C. who still gets answers: the messages of the plan are used up, replies inside the customer's 24 hours are not counted (docs/contracts/plans-billing.md)
create temp table keep as select pg_get_functiondef('app.billing_blocked(uuid,text)'::regprocedure) as def;
create or replace function app.billing_blocked(p_tenant uuid, p_kind text) returns boolean language sql stable security definer set search_path = '' as $$ select p_kind = 'whatsapp_messages' $$;
select ok(app.billing_stopped(tests.tid('a'), 'whatsapp_messages') and not app.billing_read_only(tests.tid('a')), 'C1 the plan''s messages are used up');
insert into m values ('used', pg_temp.inbound('two', '2026-10-14T11:00:00+05:30'));
select ok(pg_temp.auto(pg_temp.e('used')), 'C2 a customer who writes is still answered');
do $$ begin execute (select def from keep); end $$;

-- the away message: the same rule
update workspace.auto_reply set enabled = false where workspace_id = tests.tid('a');
insert into workspace.away_reply (workspace_id, enabled) values (tests.tid('a'), true) on conflict (workspace_id) do update set enabled = true;
select ok(pg_temp.away(pg_temp.e('used')), 'C3 the away message goes in a paid shop');
update public.tenants set archived_at = now() where id = tests.tid('a');
select ok(app.billing_read_only(tests.tid('a')) and not pg_temp.away(pg_temp.e('used')), 'C4 not in one that may not send');
select pg_temp.pin('2026-10-14T11:10:00+05:30');
select pg_temp.away(pg_temp.e('used'));
update public.tenants set archived_at = null where id = tests.tid('a');
select is(pg_temp.away(pg_temp.e('used')), false, 'C5 and not late when it may again');

-- D. the lead reader asks a model too
select tests.open_gate('a');
select ok(app.lead_reader_allowed(tests.tid('a')), 'D1 a shop that pays: its new leads are read');
update public.tenants set archived_at = now() where id = tests.tid('a');
select is(app.lead_reader_allowed(tests.tid('a')), false, 'D2 a shop that may not send: no');
update public.tenants set archived_at = null where id = tests.tid('a');
select ok(app.lead_reader_allowed(tests.tid('a')), 'D3 and again when it pays');

-- E. the ledger
create function pg_temp.rec(p_unit text, p_units text, p_kind text, p_ref text) returns text language sql as $$
  select pg_temp.sch(format($q$select public.ops_record_usage_batch(%L::jsonb)::text$q$, jsonb_build_array(jsonb_build_object('tenant_id', tests.tid('a'), 'provider', 'anthropic', 'unit', p_unit, 'units', p_units, 'ref_kind', p_kind, 'ref_id', p_ref)))) $$;
select is((pg_temp.rec('token_in', '2400', 'auto_reply', 'reply-1')::jsonb -> 'items' -> 0 ->> 'cost_paise'), '2', 'E1 the tokens of an automatic reply: 2,400 x 0.00085 paise');
select is((select tenant_id || '/' || ref_kind from ops.provider_usage where ref_id = 'reply-1'), tests.tid('a') || '/auto_reply', 'E2 for this shop, told apart from calls and questions');
select is((pg_temp.rec('token_in', '9', 'auto_reply', 'reply-1')::jsonb -> 'items' -> 0 ->> 'units'), '2400.000', 'E3 a repeat changes nothing');
select is(pg_temp.rec('token_in', '9', 'reply', 'reply-2'), 'ERR:22023', 'E4 any other word is still refused');
select ok(left(pg_temp.rec('token_in', '9', 'call', 'reply-3'), 4) <> 'ERR:', 'E5 the words of before still go');

-- F. the pause is told: one notice, and which of the two it is
create function pg_temp.card(p_user text) returns text language sql as $$
  select string_agg(x ->> 'ref', ',') from jsonb_array_elements(pg_temp.sc(p_user, format('select public.today_summary(%L)::text', tests.tid('a')))::jsonb -> 'needs_you') x where x ->> 'kind' = 'auto_replies_paused' $$;
delete from workspace.away_reply_done;
insert into workspace.away_reply_done (enquiry_id, workspace_id, lead_id, result, handled_at) select gen_random_uuid(), tests.tid('a'), gen_random_uuid(), 'sent', now() - interval '1 hour' from generate_series(1, 199);
select pg_temp.mk('four');
insert into m values ('f', pg_temp.inbound('four', app.outbox_now()));
select ok(pg_temp.away(pg_temp.e('f')) and pg_temp.card('a_owner') is null, 'F1 199 away messages in 24 hours: the next one goes, no notice');
insert into workspace.away_reply_done (enquiry_id, workspace_id, lead_id, result, handled_at) values (gen_random_uuid(), tests.tid('a'), gen_random_uuid(), 'sent', now() - interval '1 minute');
select is(pg_temp.away(pg_temp.e('f')), false, 'F2 200: it pauses');
select is(pg_temp.card('a_owner'), 'away_message', 'F3 and the Owner is told');
select is(pg_temp.card('a_admin') || '/' || coalesce(pg_temp.card('a_sales'), '-') || '/' || coalesce(pg_temp.card('a_viewer'), '-'), 'away_message/-/-', 'F4 an Admin too, nobody else');
update workspace.away_reply set enabled = false where workspace_id = tests.tid('a');
select is(pg_temp.card('a_owner'), null, 'F5 switched off: no notice');
-- messages closed because the shop may not send are not replies: they do not use up the 5,000
update workspace.auto_reply set enabled = true where workspace_id = tests.tid('a');
insert into workspace.auto_reply_done (enquiry_id, workspace_id, result, note, handled_at) select gen_random_uuid(), tests.tid('a'), 'skipped', 'shop may not send', now() from generate_series(1, 5000);
select ok(app.auto_reply_full(tests.tid('a')) is null and pg_temp.auto(pg_temp.e('f')), 'F6 5,000 closed messages do not pause the replies of a shop that has just paid');
insert into workspace.auto_reply_done (enquiry_id, workspace_id, result, handled_at) select gen_random_uuid(), tests.tid('a'), 'answered', now() from generate_series(1, 5000);
select is(pg_temp.card('a_owner'), 'auto_replies', 'F7 5,000 real ones do, with the notice of before');

-- G. a customer who cannot get a reply: the message is handed over with the reason, so the worker asks no model
delete from workspace.auto_reply_done;
create function pg_temp.why(p_enq uuid) returns text language sql as $$
  select coalesce((select coalesce(e ->> 'refused', 'can') from jsonb_array_elements(pg_temp.sch('select public.scheduler_auto_reply_pending(20)::text')::jsonb) e where e ->> 'enquiry_id' = p_enq::text), 'not handed over') $$;
create function pg_temp.sent(p_lead text, p_n integer) returns void language sql as $$
  insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, company_id, channel, body, language, category, source, status, reason, request_sha256, created_by, created_at)
  select gen_random_uuid(), tests.tid('a'), tests.rid(p_lead), tests.rid(p_lead || '_c'), tests.rid('a_company'), 'whatsapp', 'Earlier.', 'en', 'reply_to_inbound', 'assistant', 'queued', 'auto_allowed', repeat('0', 64), tests.uid('a_owner'), app.outbox_now() - interval '1 hour'
    from generate_series(1, p_n) $$;
select pg_temp.mk('g');
insert into m values ('g', pg_temp.inbound('g', app.outbox_now()));
update public.enquiries set contact_id = tests.rid('g_c') where id = pg_temp.e('g');
select is(pg_temp.why(pg_temp.e('g')), 'can', 'G1 an ordinary customer: a reply can go');
select pg_temp.sent('g', 9);
select is(pg_temp.why(pg_temp.e('g')), 'can', 'G2 nine today: the tenth can');
select pg_temp.sent('g', 1);
select is(pg_temp.why(pg_temp.e('g')), 'daily_limit', 'G3 ten: the day''s limit');
insert into public.outbox_settings (tenant_id, per_customer_daily_limit) values (tests.tid('a'), null) on conflict (tenant_id) do update set per_customer_daily_limit = null;
select is(pg_temp.why(pg_temp.e('g')), 'can', 'G4 a shop with no limit: it goes on');
select pg_temp.sent('g', 90);
select is(pg_temp.why(pg_temp.e('g')), 'auto_limit', 'G5 until the guard of 100');
select pg_temp.mk('g2');
insert into m values ('g2', pg_temp.inbound('g2', app.outbox_now()));
update public.enquiries set contact_id = tests.rid('g2_c') where id = pg_temp.e('g2');
update public.contacts set whatsapp_consent = 'withdrawn' where id = tests.rid('g2_c');
select is(pg_temp.why(pg_temp.e('g2')), 'stopped', 'G6 STOP');
update public.contacts set whatsapp_consent = 'granted' where id = tests.rid('g2_c');
insert into workspace.ignored_numbers (tenant_id, phone_hmac, key_version, last3, request_id, result, seq_before, erased_contacts, stop_before) select tenant_id, phone_hmac, key_version, '000', gen_random_uuid(), '{}', 0, '{}', false from suppression.contact_keys where contact_id = tests.rid('g2_c');
select is(pg_temp.why(pg_temp.e('g2')), 'not_a_customer', 'G7 "Not a customer"');
delete from workspace.ignored_numbers;
select is(pg_temp.why(pg_temp.e('g2')), 'can', 'G8 and back');
insert into public.erasure_requests (id, tenant_id, scope, status, requested_by, execute_after) values (tests.rid('g_erase'), tests.tid('a'), 'tenant', 'executing', tests.uid('a_owner'), now());
select set_config('app.erasure_request', tests.rid('g_erase')::text, true) is not null;
update public.contacts set erased_at = now() where id = tests.rid('g2_c');
select set_config('app.erasure_request', '', true) is not null;
select is(pg_temp.why(pg_temp.e('g2')), 'erased', 'G9 an erased person');

-- H. place details go under 'search', like every request of the lead finder; 'details' was refused, so the check on the free month never saw them
create function pg_temp.det(p_kind text, p_n integer, p_ref text) returns text language sql as $$
  select left(pg_temp.sch(format($q$select public.ops_record_usage_batch(%L::jsonb)::text$q$, jsonb_build_array(jsonb_build_object('tenant_id', tests.tid('a'), 'provider', 'google', 'unit', 'details_enterprise', 'units', p_n::text, 'ref_kind', p_kind, 'ref_id', p_ref)))), 9) $$;
create function pg_temp.room() returns text language sql as $$ select (r ->> 'used') || '/' || (r ->> 'allowed') from (select pg_temp.sch($q$select public.ops_google_budget('details_enterprise', 1)::text$q$)::jsonb as r) x $$;
select is(pg_temp.det('details', 5, 'det-a') || ' ' || pg_temp.room(), 'ERR:22023 0/true', 'H1 the word of before: refused, nothing counted');
select is((pg_temp.det('search', 6999, 'det-b') not like 'ERR%')::text || ' ' || pg_temp.room(), 'true 6999/true', 'H2 the right word: counted, one of 7,000 left');
select is((pg_temp.det('search', 1, 'det-c') not like 'ERR%')::text || ' ' || pg_temp.room(), 'true 7000/false', 'H3 the month is used up: the check says no');
select * from finish();
rollback;
