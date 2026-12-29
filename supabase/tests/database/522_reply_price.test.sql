-- Migration 20261231998875: the price of automatic WhatsApp replies. 300 a month free per paid number, then 15 paise each; off by default.
--   A off   B switched on in the middle of a month   C 300 / 301   D once only, failed, approved, typed, visits   E two numbers   F the month   G no number   H empty wallet   I exempt   J not delivered
--   K notices   L the statement   M who may read   N off again   O a second number bought at 299 / 301 / 320 / 900   P no paid number: told before it pays   Q every draft waits for approval
-- THE CLOCK is pinned (app.outbox_now). All data is invented.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.seed_t008();
select tests.seed_t009();
select app.operator_set_outbox(true);
select app.operator_register_scheduler('outsider@test.local');
select app.operator_enable_assistant((select slug from public.tenants where id = tests.tid('a')));
create function pg_temp.pin(p_instant timestamptz) returns void language plpgsql as $fn$
begin execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant::text); end $fn$;
create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.mk(p_label text) returns void language plpgsql as $$
begin
  insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid(p_label || '_c'), tests.tid('a'), tests.rid('a_company'), 'Contact ' || p_label, '+00 9' || lpad((abs(hashtext(p_label)) % 100000)::text, 5, '0'));
  insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid(p_label), tests.tid('a'), tests.rid('a_company'), tests.rid(p_label || '_c'));
  perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, tests.rid(p_label || '_c'), jsonb_build_object('version', 1, 'phone', md5(p_label) || md5(p_label || 'x'))::text));
  perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_consent(%L, %L, 'whatsapp', 'granted', 'explicit_consent', 'web_form', 'form:bb')$q$, tests.tid('a'), tests.rid(p_label || '_c')));
end $$;
create temp sequence n;
-- a customer writes (a new one each time) and the automatic reply is written: the message id
create function pg_temp.reply(p_hold boolean default false) returns uuid language plpgsql as $$
declare v uuid := gen_random_uuid(); l text := 'c' || nextval('n'); r text;
begin
  perform pg_temp.mk(l);
  insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via) values (v, tests.tid('a'), tests.rid(l), 'whatsapp', app.outbox_now(), 'Is the green saree in stock?', 'manual');
  r := pg_temp.sc('outsider', format($q$select public.scheduler_auto_reply_submit(%L, 'Yes, it is here.', 'en', null, %L)::text$q$, v, p_hold));
  if r::jsonb ->> 'outcome' <> 'submitted' then raise exception 'reply: %', r; end if;
  return md5('auto-reply:' || v::text)::uuid;
end $$;
create function pg_temp.mark(p_msg uuid, p_outcome text default 'sent') returns void language plpgsql as $$
begin
  update public.outbox_messages set claimed_at = app.outbox_now() where id = p_msg and status = 'queued';
  perform app.outbox_mark_core(tests.tid('a'), p_msg, p_outcome, 'whatsapp', case when p_outcome = 'sent' then 'wamid.' || p_msg end, case when p_outcome = 'failed' then 'rejected' end);
end $$;
create function pg_temp.sent() returns uuid language plpgsql as $$ declare m uuid := pg_temp.reply(); begin perform pg_temp.mark(m); return m; end $$;
create function pg_temp.used(p_n integer) returns void language sql as $$ update pricing.reply_months set used = p_n, free_used = p_n where (tenant_id, starts_at) = (tests.tid('a'), (pricing.reply_month(tests.tid('a'))).starts_at) $$;
create function pg_temp.state(p_msg uuid) returns text language sql as $$ select state || ':' || charged_paise from pricing.auto_replies where message_id = p_msg $$;
create function pg_temp.bal() returns bigint language sql as $$ select pricing.balance_of(tests.tid('a')) $$;
create function pg_temp.ans(p_user text default 'a_viewer') returns jsonb language sql as $$ select pg_temp.sc(p_user, format('select public.auto_reply_usage(%L)::text', tests.tid('a')))::jsonb $$;
create function pg_temp.cards(p_user text default 'a_owner') returns text language sql as $$
  select string_agg(x ->> 'kind', ',' order by x ->> 'kind') from jsonb_array_elements(pg_temp.sc(p_user, format('select public.today_summary(%L)::text', tests.tid('a')))::jsonb -> 'needs_you') x where x ->> 'kind' like 'reply\_%' or x ->> 'kind' = 'credits_low' $$;
create function pg_temp.ref() returns text language sql as $$
  select x ->> 'ref' from jsonb_array_elements(pg_temp.sc('a_owner', format('select public.today_summary(%L)::text', tests.tid('a')))::jsonb -> 'needs_you') x where x ->> 'kind' like 'reply\_%' $$;
create function pg_temp.empty_wallet() returns void language sql as $$ update pricing.wallet_lots set remaining_paise = 0 where tenant_id = tests.tid('a') $$;
create temp table k (k text primary key, id uuid);
create function pg_temp.m(p text) returns uuid language sql as $$ select id from k where k = p $$;

select pg_temp.pin('2026-10-14T11:00:00+05:30');
insert into workspace.auto_reply (workspace_id, enabled) values (tests.tid('a'), true) on conflict (workspace_id) do update set enabled = true;
insert into public.outbox_settings (tenant_id, auto_send_enabled, per_customer_daily_limit) values (tests.tid('a'), true, null) on conflict (tenant_id) do update set auto_send_enabled = true, per_customer_daily_limit = null;
insert into public.phone_numbers (id, tenant_id, number, created_at) values (tests.rid('num1'), tests.tid('a'), '+918044440301', '2026-09-20T10:00:00+05:30');
select pricing.credit(tests.tid('a'), 'topup', 'rp_1', 10000);

-- A. off
insert into k values ('off', pg_temp.sent()), ('before', pg_temp.reply());
select is((select count(*)::int from pricing.auto_replies) + (select count(*)::int from pricing.reply_months), 0, 'A1 off by default: nothing is counted');
select is(pg_temp.ans() ->> 'enabled', 'false', 'A2 the web is told it is off');
select is((select reply_free_per_number || '/' || reply_price_per_100_paise from pricing.settings), '300/1500', 'A3 300 free, Rs 15 per 100');
select is((select count(*)::int from pg_proc where oid = 'app.operator_set_reply_price(boolean)'::regprocedure and (has_function_privilege('authenticated', oid, 'execute') or has_function_privilege('anon', oid, 'execute'))), 0, 'A4 no signed-in person can switch it');

-- B. on
select pg_temp.pin('2026-10-14T11:05:00+05:30');
select app.operator_set_reply_price(true);
select pg_temp.mark(pg_temp.m('before'));
select is((select count(*)::int from pricing.auto_replies), 0, 'B1 a reply written before the switch is not counted, also when it goes out after it');
insert into k values ('first', pg_temp.sent());
select is(pg_temp.state(pg_temp.m('first')), 'free:0', 'B2 the first one after it is free');
select is(pg_temp.ans() - 'balance_paise', '{"enabled": true, "used": 1, "free_limit": 300, "has_paid_number": true, "resets_on": "2026-10-20", "price_paise_per_100": 1500, "charged_paise": 0, "low_credits": false}'::jsonb,
  'B3 the answer: the full 300 for what is left of the number''s month, which ends on its day');
select app.operator_set_reply_price(true);
select is((select reply_price_since from pricing.settings), '2026-10-14T11:05:00+05:30'::timestamptz, 'B4 switching it on twice does not move the moment');

-- C. 300 / 301
select pg_temp.used(299);
insert into k values ('300', pg_temp.sent());
select is(pg_temp.state(pg_temp.m('300')) || ' ' || pg_temp.bal(), 'free:0 10000', 'C1 the 300th is free');
insert into k values ('301', pg_temp.sent());
select is(pg_temp.state(pg_temp.m('301')) || ' ' || pg_temp.bal(), 'charged:15 9985', 'C2 the 301st costs 15 paise');
select is((select kind || '/' || charged_paise || '/' || shortfall_paise from pricing.usage where tenant_id = tests.tid('a') and ref = pg_temp.m('301')), 'auto_reply/15/0', 'C3 one ledger row, by the message''s id');
select is(pg_temp.ans() ->> 'charged_paise', '15', 'C4 and the web is told');

-- D. once only, and what does not count
select pg_temp.mark(pg_temp.m('301'));
select pricing.reply_count(tests.tid('a'), pg_temp.m('301'));
select is(pg_temp.bal() || '/' || (pg_temp.ans() ->> 'used'), '9985/300', 'D1 the same message again: neither counted nor charged twice');
insert into k values ('failed', pg_temp.reply());
select pg_temp.mark(pg_temp.m('failed'), 'failed');
insert into k values ('held', pg_temp.reply(true));
select is((select status from public.outbox_messages where id = pg_temp.m('held')), 'needs_approval', 'D2 a held draft');
select is(pg_temp.bal() || '/' || (pg_temp.ans() ->> 'used'), '9985/300', 'D3 a failed send and a held draft are free');
select is(left(pg_temp.sc('a_owner', format('select public.outbox_approve_said(%L, %L, 0)::text', tests.tid('a'), pg_temp.m('held'))), 4) <> 'ERR:', true, 'D4 the Owner approves it');
select pg_temp.mark(pg_temp.m('held'));
select is((select status from public.outbox_messages where id = pg_temp.m('held')) || '/' || (pg_temp.ans() ->> 'used'), 'sent/300', 'D5 it goes out and is free');
insert into k values ('manual', pg_temp.reply());
select is(left(pg_temp.sc('a_owner', format('select public.outbox_mark_sent(%L, %L)::text', tests.tid('a'), pg_temp.m('manual'))), 4) <> 'ERR:', true, 'D6 the Owner sends one from their own phone');
insert into k values ('visit', pg_temp.reply());
insert into public.store_visits (id, tenant_id, lead_id, visit_date, starts_at, ends_at, request_sha256, created_by, created_at, source)
  select gen_random_uuid(), tenant_id, lead_id, '2026-10-16', '2026-10-16T11:00:00+05:30', '2026-10-16T11:30:00+05:30', repeat('0', 64), tests.uid('a_owner'), app.outbox_now(), 'assistant' from public.outbox_messages where id = pg_temp.m('visit');
select pg_temp.mark(pg_temp.m('visit'));
select is((select status from public.outbox_messages where id = pg_temp.m('visit')) || '/' || (pg_temp.ans() ->> 'used'), 'sent/300', 'D7 "your visit is booked" is free');
insert into k values ('typed', gen_random_uuid());
select left(pg_temp.sc('a_owner', format($q$select public.outbox_submit(%L, %L, (select lead_id from public.outbox_messages where id = %L), 'whatsapp', 'I am here.', 'en', 'reply_to_inbound', 'owner')::text$q$, pg_temp.m('typed'), tests.tid('a'), pg_temp.m('first'))), 4);
select pg_temp.mark(pg_temp.m('typed'));
select is((select status from public.outbox_messages where id = pg_temp.m('typed')) || '/' || (pg_temp.ans() ->> 'used'), 'sent/300', 'D8 what a person types is free');

-- E. two numbers
insert into public.phone_numbers (id, tenant_id, number, created_at) values (tests.rid('num2'), tests.tid('a'), '+918044440302', app.outbox_now());
select is(pg_temp.ans() ->> 'free_limit', '600', 'E1 a second number: 600 at once');
insert into k values ('302', pg_temp.sent());
select is(pg_temp.state(pg_temp.m('302')), 'free:0', 'E2 the next one is free again');
select pg_temp.used(599);
insert into k values ('600', pg_temp.sent()), ('601', pg_temp.sent());
select is(pg_temp.state(pg_temp.m('600')) || ' ' || pg_temp.state(pg_temp.m('601')), 'free:0 charged:15', 'E3 the 600th is free, the 601st is not');
delete from public.phone_numbers where id = tests.rid('num2');
select is(pg_temp.ans() ->> 'free_limit', '600', 'E4 a number that ends in the middle keeps its free replies for the month');

-- F. the month
select pg_temp.pin('2026-10-20T10:00:01+05:30');
select is(pg_temp.ans() - 'balance_paise', '{"enabled": true, "used": 0, "free_limit": 300, "has_paid_number": true, "resets_on": "2026-11-20", "price_paise_per_100": 1500, "charged_paise": 0, "low_credits": false}'::jsonb, 'F1 the number''s next month: from zero, one number');
insert into k values ('nov', pg_temp.sent());
select is(pg_temp.state(pg_temp.m('nov')), 'free:0', 'F2 free again');
insert into pricing.number_rent (phone_number_id, tenant_id, status, price_paise, paid_until, grace_until) values (tests.rid('num1'), tests.tid('a'), 'grace', 49900, '2026-11-20T10:00:00+05:30', '2026-11-23T10:00:00+05:30');
select pg_temp.pin('2026-11-21T10:00:00+05:30');
select is((pg_temp.ans() ->> 'free_limit') || ' ' || (pg_temp.ans() ->> 'resets_on'), '300 2026-12-20', 'F3 the days of grace count as paid');
select pg_temp.sent();
update pricing.number_rent set status = 'held', grace_until = null;
select is(pg_temp.ans() ->> 'free_limit', '300', 'F4 held: the month that was opened stays');
select pg_temp.pin('2026-12-21T10:00:00+05:30');
select is(pg_temp.ans() ->> 'free_limit' || ' ' || (pg_temp.ans() ->> 'has_paid_number') || ' ' || (pg_temp.ans() ->> 'resets_on'), '0 false 2027-01-01', 'F5 then there is no paid number: the calendar month in India');

-- G. no number: from the first reply
insert into k values ('nonum', pg_temp.sent());
select is(pg_temp.state(pg_temp.m('nonum')), 'charged:15', 'G1 without a paid number the first one costs');
update pricing.number_rent set status = 'active', paid_until = '2027-01-21T10:00:00+05:30';
select is((pg_temp.ans() ->> 'used') || ' ' || (pg_temp.ans() ->> 'free_limit') || ' ' || (pg_temp.ans() ->> 'resets_on'), '0 300 2027-01-21', 'G2 renewed late: a new month with all its free replies, from the day it is paid');

-- H. the wallet runs empty
insert into k values ('h0', pg_temp.sent());
select pg_temp.empty_wallet();
create function pg_temp.asked() returns uuid language plpgsql as $$
declare v uuid := gen_random_uuid(); l text := 'c' || nextval('n');
begin
  perform pg_temp.mk(l);
  insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via) values (v, tests.tid('a'), tests.rid(l), 'whatsapp', app.outbox_now(), 'Do you have this in blue?', 'manual');
  return v;
end $$;
create function pg_temp.waits(p_enq uuid) returns boolean language sql as $$ select exists (select 1 from jsonb_array_elements(pg_temp.sc('outsider', 'select public.scheduler_auto_reply_pending(20)::text')::jsonb) e where e ->> 'enquiry_id' = p_enq::text) $$;
insert into k values ('q1', pg_temp.asked());
select ok(pg_temp.waits(pg_temp.m('q1')), 'H1 no credits, free replies left: the assistant answers');
insert into k values ('onway', pg_temp.reply());
select pg_temp.used(300);
select is(pg_temp.waits(pg_temp.m('q1')), false, 'H2 the free ones are used: nothing is handed to the worker, no model is asked');
select pg_temp.mark(pg_temp.m('onway'));
select is(pg_temp.state(pg_temp.m('onway')) || '/' || coalesce((select sum(owed_paise) from pricing.debts where tenant_id = tests.tid('a')), 0), 'unpaid:0/0', 'H3 one that was on its way goes out: not charged, no debt');
select pg_temp.pin('2026-12-21T10:10:00+05:30');
select pg_temp.waits(pg_temp.m('q1'));
select is((select result || ':' || note from workspace.auto_reply_done where enquiry_id = pg_temp.m('q1')), 'skipped:credits used up', 'H4 it is left for a person');
select ok(exists (select 1 from public.enquiries where id = pg_temp.m('q1')), 'H5 and is still in the chat');
insert into k values ('q2', pg_temp.asked());
select pricing.credit(tests.tid('a'), 'topup', 'rp_2', 10000);
select is(pg_temp.waits(pg_temp.m('q1'))::text || '/' || pg_temp.waits(pg_temp.m('q2')), 'false/true', 'H6 credits added: new messages are answered, the old one not late');

-- I. exempt
update public.tenants set billing_exempt = true where id = tests.tid('a');
insert into k values ('ex', pg_temp.sent());
select is(pg_temp.state(pg_temp.m('ex')) || '/' || pg_temp.bal(), 'exempt:0/10000', 'I1 counted, not charged');
select pg_temp.empty_wallet();
select is(pricing.reply_stopped(tests.tid('a'))::text || '/' || coalesce(pg_temp.cards(), '-'), 'false/-', 'I2 never stopped, no notice');
update public.tenants set billing_exempt = false where id = tests.tid('a');

-- J. accepted, but WhatsApp could not deliver it
select pricing.credit(tests.tid('a'), 'topup', 'rp_3', 10000);
insert into k values ('j1', pg_temp.sent()), ('j2', pg_temp.sent());
create temp table u as select (pg_temp.ans() ->> 'used')::int as used;
insert into integrations.wa_message_status (message_id, tenant_id, wamid, status, failed_at) values (pg_temp.m('j1'), tests.tid('a'), 'w1', 'failed', app.outbox_now());
select is(pg_temp.state(pg_temp.m('j1')) || '/' || pg_temp.bal() || '/' || ((pg_temp.ans() ->> 'used')::int - (select used from u)), 'returned:0/9985/0', 'J1 a charged one: its 15 paise are back, and it had no free place to give back');
update integrations.wa_message_status set status = 'failed' where message_id = pg_temp.m('j1');
select is(pg_temp.bal(), 9985::bigint, 'J2 the same report again: nothing more');
insert into integrations.wa_message_status (message_id, tenant_id, wamid, status, failed_at) values (pg_temp.m('h0'), tests.tid('a'), 'w2', 'failed', app.outbox_now());
select is(pg_temp.state(pg_temp.m('j2')) || '/' || pg_temp.bal() || '/' || ((pg_temp.ans() ->> 'used')::int - (select used from u)), 'free:0/10000/0', 'J3 a free one: its place goes to the last charged one, which is paid back');
insert into k values ('j4', pg_temp.sent());
insert into integrations.wa_message_status (message_id, tenant_id, wamid, status, delivered_at) values (pg_temp.m('j4'), tests.tid('a'), 'w4', 'delivered', app.outbox_now());
update integrations.wa_message_status set status = 'failed' where message_id = pg_temp.m('j4');
select is(left(pg_temp.state(pg_temp.m('j4')), 8), 'charged:', 'J4 one that did arrive stays counted');

-- K. the notices, one at a time
delete from pricing.auto_replies; delete from pricing.reply_months;
select pg_temp.sent();
select pg_temp.used(238);
select pg_temp.sent();
select is(coalesce(pg_temp.cards(), '-'), '-', 'K1 239 of 300: nothing');
select pg_temp.sent();
select is(pg_temp.cards() || ' ' || pg_temp.ref(), 'reply_free_80 240|300|15|99.85|2027-01-21', 'K2 240: almost used, with its numbers');
select pg_temp.used(299);
select pg_temp.sent();
select is(pg_temp.cards(), 'reply_free_used', 'K3 300: told before the first charge');
select is(pg_temp.cards('a_admin') || '/' || coalesce(pg_temp.cards('a_sales'), '-') || '/' || coalesce(pg_temp.cards('a_viewer'), '-'), 'reply_free_used/-/-', 'K4 Owner and Admin only');
update pricing.wallet_lots set remaining_paise = 0 where tenant_id = tests.tid('a') and ref <> 'rp_3';
update pricing.wallet_lots set remaining_paise = 1999 where tenant_id = tests.tid('a') and ref = 'rp_3';
select is(pg_temp.cards(), 'reply_free_used_add_credits', 'K5 under 20 credits at that moment: add credits; the general low-balance card stands back');
select pg_temp.sent();
select is(pg_temp.cards() || ' ' || pg_temp.ref(), 'reply_credits_low 300|300|15|19.84|2027-01-21', 'K6 charged replies run and the credits are low');
select pg_temp.empty_wallet();
select is(pg_temp.cards(), 'reply_credits_empty', 'K7 nothing left');
select pricing.credit(tests.tid('a'), 'topup', 'rp_4', 10000);
select is(pg_temp.cards(), 'reply_free_used', 'K8 topped up: the warning goes');
select pg_temp.pin('2026-12-29T10:10:00+05:30');
select is(coalesce(pg_temp.cards(), '-'), '-', 'K9 and the plain notice goes after a week');

-- L. the statement
select pg_temp.sent();
create function pg_temp.st() returns jsonb language sql as $$ select pg_temp.sc('a_owner', format('select public.pricing_statement(%L)::text', tests.tid('a')))::jsonb $$;
select is((select string_agg((x ->> 'ref') || '=' || (x ->> 'amount_paise'), ' ' order by x ->> 'at' desc) from jsonb_array_elements(pg_temp.st() -> 'items') x where x ->> 'label' = 'Automatic WhatsApp replies' and x ->> 'at' >= '2026-12-29'),
  'auto_replies:2026-12-29:1=-15', 'L1 one line a day, with how many');
select ok((select count(*) from jsonb_array_elements(pg_temp.st() -> 'items') x where x ->> 'label' = 'Reply not delivered, credits back') = 2, 'L2 what came back has its own words');
select is((pg_temp.st() ->> 'closing_paise')::bigint - (pricing.statement_internal(tests.tid('a')) ->> 'closing_paise')::bigint, 0::bigint, 'L3 the staff statement adds up to the same');

-- M. who may read
select is(pg_temp.sc('b_owner', format('select public.auto_reply_usage(%L)::text', tests.tid('a'))), 'ERR:42501', 'M1 another business reads nothing of ours');
select is((pg_temp.sc('b_owner', format('select public.auto_reply_usage(%L)::text', tests.tid('b')))::jsonb ->> 'used'), '0', 'M2 and its own count is its own');
select is(pg_temp.sc('b_owner', format('select count(*)::text from app.today_reply_price(%L)', tests.tid('a'))), '0', 'M3 nor our notices');
select is((select count(*) from information_schema.role_table_grants where table_schema = 'pricing' and table_name in ('reply_months', 'auto_replies') and grantee in ('anon', 'authenticated', 'public', 'service_role')), 0::bigint, 'M4 the tables are closed');

-- N. off again
select pg_temp.empty_wallet();
select app.operator_set_reply_price(false);
insert into k values ('q3', pg_temp.asked());
select is(pg_temp.waits(pg_temp.m('q3'))::text || '/' || coalesce(pg_temp.cards(), '-') || '/' || (pg_temp.ans() ->> 'enabled'), 'true/credits_low/false', 'N1 off: answered as before, the old notice is back');
create temp table c0 as select count(*) as n from pricing.auto_replies;
select pg_temp.sent();
select is((select count(*) from pricing.auto_replies), (select n from c0), 'N2 and nothing is counted');
select pg_temp.pin('2026-12-29T12:00:00+05:30');
select app.operator_set_reply_price(true);
select is(pg_temp.ans() ->> 'used', '0', 'N3 on again: from zero');
-- O. a second number, bought after the free replies are used: 300 more from that moment, and nothing that was charged comes back
create function pg_temp.fresh(p_numbers integer) returns void language plpgsql as $$
begin
  delete from public.phone_numbers where tenant_id = tests.tid('a');   -- (writes its month down: before the months are emptied)
  delete from pricing.auto_replies; delete from pricing.reply_months; delete from pricing.usage where tenant_id = tests.tid('a') and kind = 'auto_reply';
  insert into public.phone_numbers (id, tenant_id, number, created_at) select tests.rid('o' || g), tests.tid('a'), '+91804444041' || g, app.outbox_now() - interval '9 days' from generate_series(1, p_numbers) g;
  update pricing.wallet_lots set remaining_paise = 0 where tenant_id = tests.tid('a');
  perform pricing.credit(tests.tid('a'), 'topup', 'fresh_' || nextval('n'), 100000);
end $$;
-- p_n replies went out with one number (the first 300 free), an hour later the second number is there
create function pg_temp.at_second(p_n integer) returns text language plpgsql as $$
declare v_at timestamptz := app.outbox_now(); v_msg uuid; r text; g integer;
begin
  perform pg_temp.fresh(1);
  for g in 1 .. p_n loop perform pricing.reply_count(tests.tid('a'), gen_random_uuid()); end loop;
  r := (pg_temp.ans() ->> 'used') || '/' || (pg_temp.ans() ->> 'free_limit') || '/' || (pg_temp.ans() ->> 'charged_paise');
  perform pg_temp.pin(v_at + interval '1 hour');
  insert into public.phone_numbers (id, tenant_id, number, created_at) values (tests.rid('o2'), tests.tid('a'), '+918044440412', app.outbox_now());
  r := r || ' ' || (pg_temp.ans() ->> 'used') || '/' || (pg_temp.ans() ->> 'free_limit') || '/' || (pg_temp.ans() ->> 'charged_paise') || ' ' || coalesce(pg_temp.cards(), '-');
  v_msg := pg_temp.sent();
  r := r || ' ' || pg_temp.state(v_msg);
  for g in 1 .. 600 - (pg_temp.ans() ->> 'used')::int loop perform pricing.reply_count(tests.tid('a'), gen_random_uuid()); end loop;
  r := r || ' ' || (pg_temp.ans() ->> 'used') || '/' || (pg_temp.ans() ->> 'charged_paise') || ' ' || coalesce(pg_temp.cards(), '-') || ' ' || pg_temp.state(pg_temp.sent());
  return r;
end $$;
select is(pg_temp.at_second(299), '299/300/0 299/600/0 - free:0 600/0 reply_free_used charged:15', 'O1 bought at 299: 301 more are free');
select is(pg_temp.at_second(301), '300/300/15 300/600/15 - free:0 600/15 reply_free_used charged:15', 'O2 at 301: 300 more, the one that was charged stays charged');
select is(pg_temp.at_second(320), '300/300/300 300/600/300 - free:0 600/300 reply_free_used charged:15', 'O3 at 320: 300 more');
select is(pg_temp.at_second(900), '300/300/9000 300/600/9000 - free:0 600/9000 reply_free_used charged:15', 'O4 at 900: 300 more, told again at 600 before the next charge');
select is((select used || '/' || free_used from pricing.reply_months), '1201/600', 'O5 all are counted, 600 were free');
-- (the notices begin anew: replies charged before the second number do not make it "credits low")
select pg_temp.at_second(900);
delete from pricing.auto_replies where state = 'charged' and at >= (select told_100_at from pricing.reply_months);
select pg_temp.empty_wallet();
select pricing.credit(tests.tid('a'), 'topup', 'o_low', 1000);
select is(pg_temp.cards(), 'reply_free_used_add_credits', 'O6 the second 300 used and few credits: add credits, not "almost used up"');
-- the wallet is empty at 900 with one number: stopped; the second number starts the assistant again
select pg_temp.fresh(1);
select pg_temp.sent();
select pg_temp.used(300);
select pg_temp.empty_wallet();
create temp table o as select pricing.reply_stopped(tests.tid('a')) as before;
insert into public.phone_numbers (id, tenant_id, number, created_at) values (tests.rid('o2'), tests.tid('a'), '+918044440412', app.outbox_now());
select is((select before from o)::text || '/' || pricing.reply_stopped(tests.tid('a')), 'true/false', 'O7 no credits and the free ones used: stopped; a second number and the assistant answers again');

-- P. no paid number: told before the first reply is paid
create function pg_temp.set_days(p_auto integer, p_send integer, p_money integer) returns void language sql as $$   -- how many days ago each began
  update workspace.auto_reply set changed_at = app.outbox_now() - make_interval(days => p_auto) where workspace_id = tests.tid('a');
  update public.outbox_settings set updated_at = app.outbox_now() - make_interval(days => p_send) where tenant_id = tests.tid('a');
  update pricing.wallet_lots set created_at = app.outbox_now() - make_interval(days => p_money) where tenant_id = tests.tid('a') $$;
select pg_temp.fresh(0);
update pricing.settings set reply_price_since = app.outbox_now() - interval '1 day';
select pg_temp.set_days(100, 100, 100);
select is(pg_temp.cards() || ' ' || pg_temp.ref(), 'reply_paid_from_first 0|0|15|1000|2027-01-01', 'P1 the price is on: told, with nothing sent yet');
select is(pg_temp.cards('a_admin') || '/' || coalesce(pg_temp.cards('a_sales'), '-') || '/' || coalesce(pg_temp.cards('a_viewer'), '-'), 'reply_paid_from_first/-/-', 'P2 Owner and Admin only');
insert into k values ('p1', pg_temp.sent());
select is(pg_temp.state(pg_temp.m('p1')) || ' ' || pg_temp.cards() || ' ' || (pg_temp.ans() ->> 'used') || '/' || (pg_temp.ans() ->> 'charged_paise'), 'charged:15 reply_paid_from_first 0/15', 'P3 it stays when the first one is paid; no free place was used');
update pricing.settings set reply_price_since = app.outbox_now() - interval '8 days';
select is(coalesce(pg_temp.cards(), '-'), '-', 'P4 and goes after 7 days');
select pg_temp.set_days(2, 100, 100);
select is(pg_temp.cards(), 'reply_paid_from_first', 'P5 automatic replies switched on later: told then');
select pg_temp.set_days(100, 2, 100);
select is(pg_temp.cards(), 'reply_paid_from_first', 'P6 automatic sending switched on later: told then');
select pg_temp.set_days(100, 100, 100);
update pricing.usage set at = app.outbox_now() - interval '5 days' where kind = 'auto_reply' and ref = pg_temp.m('p1');
update pricing.wallet_lots set created_at = app.outbox_now() - interval '1 day' where tenant_id = tests.tid('a');
select is(coalesce(pg_temp.cards(), '-'), '-', 'P7 credits added after replies were charged already: not told again');
select pg_temp.set_days(1, 1, 100);
select is(coalesce(pg_temp.cards(), '-'), '-', 'P7b nor when quiet hours, a limit or the switch are saved again');
delete from pricing.usage where kind = 'auto_reply' and ref = pg_temp.m('p1');
select pg_temp.set_days(100, 100, 1);
select is(pg_temp.cards(), 'reply_paid_from_first', 'P8 the first credits come later, nothing charged yet: told then');
select pg_temp.set_days(100, 100, 100);
delete from pricing.auto_replies; delete from pricing.reply_months;
insert into pricing.reply_months (tenant_id, starts_at, ends_at, numbers, used, free_used) values (tests.tid('a'), app.outbox_now() - interval '6 days', app.outbox_now() - interval '1 day', 1, 10, 10);
select is(pg_temp.cards(), 'reply_paid_from_first', 'P9 the last number''s month is over: told that replies cost from now on');
select pg_temp.set_days(1, 1, 1);
update workspace.auto_reply set enabled = false where workspace_id = tests.tid('a');
select is(coalesce(pg_temp.cards(), '-'), '-', 'P10 automatic replies off: nothing');
update workspace.auto_reply set enabled = true where workspace_id = tests.tid('a');
insert into public.phone_numbers (id, tenant_id, number, created_at) values (tests.rid('o1'), tests.tid('a'), '+918044440411', app.outbox_now());
select is(coalesce(pg_temp.cards(), '-'), '-', 'P11 with a paid number: not this one');
delete from pricing.reply_months;
delete from public.phone_numbers where tenant_id = tests.tid('a');
select is((select numbers || '/' || used from pricing.reply_months) || ' ' || (pg_temp.ans() ->> 'free_limit') || ' ' || coalesce(pg_temp.cards(), '-'), '1/0 300 -', 'P12a a number deleted before any reply: its month is kept, and its free replies');
update pricing.settings set reply_price_since = app.outbox_now() - interval '60 days';
select pg_temp.set_days(100, 100, 100);
update pricing.reply_months set starts_at = app.outbox_now() - interval '20 days', ends_at = app.outbox_now() - interval '1 day';
select is(pg_temp.cards(), 'reply_paid_from_first', 'P12b when that month is over: told before the next reply is paid');
update pricing.wallet_lots set remaining_paise = 1900 where tenant_id = tests.tid('a') and remaining_paise > 0;
select is(pg_temp.cards(), 'reply_credits_low', 'P12c 19 credits: one card, the low one, although nothing was charged yet');
update pricing.wallet_lots set remaining_paise = 2000 where tenant_id = tests.tid('a') and remaining_paise > 0;
select is(pg_temp.cards(), 'reply_paid_from_first', 'P12d 20 credits, the threshold: the price, and nothing beside it');
select pg_temp.empty_wallet();
select is(pg_temp.cards(), 'reply_credits_empty', 'P12 no credits: the empty card');

-- Q. automatic sending off: every draft waits for a person, and approved drafts are free
insert into k values ('q4', pg_temp.asked());
select is(pg_temp.waits(pg_temp.m('q4')), false, 'Q1 (sending by itself, no credits: not handed out)');
update public.outbox_settings set auto_send_enabled = false where tenant_id = tests.tid('a');
select is(pg_temp.waits(pg_temp.m('q4')), true, 'Q2 every draft waits for approval: still drafted with an empty wallet');
insert into k values ('q5', pg_temp.reply());
select is((select status || ':' || reason from public.outbox_messages where id = pg_temp.m('q5')), 'needs_approval:auto_off', 'Q3 the draft waits');
select pg_temp.pin(app.outbox_now() + interval '10 minutes');
select is(pg_temp.waits(pg_temp.m('q4'))::text || '/' || (select count(*) from workspace.auto_reply_done where enquiry_id = pg_temp.m('q4')), 'true/0', 'Q4 and its message is not closed as "credits used up"');
select is(pg_temp.cards(), 'credits_low', 'Q5 no card about the price; the general low-balance card is back');
select left(pg_temp.sc('a_owner', format('select public.outbox_approve_said(%L, %L, 0)::text', tests.tid('a'), pg_temp.m('q5'))), 4);
select pg_temp.mark(pg_temp.m('q5'));
select is((select status from public.outbox_messages where id = pg_temp.m('q5')) || '/' || (select count(*) from pricing.auto_replies), 'sent/0', 'Q6 approved: it goes out, free');
select * from finish();
rollback;
