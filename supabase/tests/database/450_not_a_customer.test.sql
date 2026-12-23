-- "Not a customer" and "Is this a customer?" (migration 20261231998730, v1 after review): real behaviour only.
begin;
select no_plan();
select tests.seed_two_tenants();
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid('channel'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'channel@staff.test', now(), jsonb_build_object('display_name', 'channel'), now(), now();
select app.operator_register_channel_agent('channel@staff.test');
select tests.cn_guards_off();   -- the dues and visits modules are off for the fixture tenant (proved in 97)

create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.js(p text, k text) returns text language sql as $$ select case when p like 'ERR:%' then p else (p::jsonb) ->> k end $$;
create function pg_temp.hmac(p_to text) returns text language sql immutable as $$ select encode(sha256(convert_to(p_to, 'UTF8')), 'hex') $$;
create function pg_temp.msg(p_wamid text, p_from text, p_optout boolean default false) returns text language sql as $$
  select pg_temp.q('channel', format($q$select public.wa_ingest_inbound('200000000000001', %L, %L, 'Person', 'text', 'Hello', now(), %L, 1, %L) ->> 'outcome'$q$, p_wamid, p_from, pg_temp.hmac(p_from), p_optout))
$$;
create function pg_temp.phone(p_wamid text, p_to text) returns text language sql as $$
  select pg_temp.q('channel', format($q$select public.wa_ingest_phone_message('200000000000001', %L, %L, 'text', 'Private words', now(), %L) ->> 'outcome'$q$, p_wamid, p_to, pg_temp.hmac(p_to)))
$$;
create function pg_temp.lead_of(p_from text) returns uuid language sql as $$
  select l.id from public.leads l join public.contacts c on c.id = l.contact_id where l.tenant_id = tests.tid('a') and c.phone = '+' || p_from and c.erased_at is null order by l.created_at limit 1
$$;
create function pg_temp.contact_of(p_from text) returns uuid language sql as $$
  select c.id from public.contacts c where c.tenant_id = tests.tid('a') and c.phone = '+' || p_from and c.erased_at is null order by c.created_at limit 1
$$;
create function pg_temp.nac(p_user text, p_lead uuid, p_req text) returns text language sql as $$
  select pg_temp.q(p_user, format($q$select public.not_a_customer(%L, %L, %L)::text$q$, tests.tid('a'), p_lead, tests.rid(p_req)))
$$;
create function pg_temp.undo(p_from text) returns text language sql as $$
  select pg_temp.js(pg_temp.q('a_owner', format($q$select public.ignored_number_undo(%L, %L)::text$q$, tests.tid('a'),
                    (select i.id from workspace.ignored_numbers i where i.tenant_id = tests.tid('a') and i.phone_hmac = pg_temp.hmac(p_from)))), 'can_send')
$$;
create function pg_temp.outbox(p_id text, p_from text, p_source text) returns text language sql as $$
  insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, channel, body, language, category, status, reason, request_sha256, created_by, source)
  select tests.rid(p_id), tests.tid('a'), pg_temp.lead_of(p_from), pg_temp.contact_of(p_from), 'whatsapp', 'A message', 'en', 'info', 'queued', 'auto_allowed', md5(p_id) || md5(p_id), tests.uid('a_owner'), p_source
  returning status || '/' || reason
$$;

insert into integrations.whatsapp_accounts (tenant_id, waba_id, phone_number_id, coexistence, token_ref, status, created_by)
values (tests.tid('a'), '100000000000009', '200000000000001', true, 'default', 'active', tests.uid('a_owner'));

-- A. not answered = as before: no question, no hold
select is(pg_temp.q('a_owner', format($q$select public.whatsapp_account_get(%L) ->> 'number_use'$q$, tests.tid('a'))), null, 'A1 not answered yet');
select is(pg_temp.msg('w.a1', '0011000001'), 'stored', 'setup: a new person writes');
select is((select count(*)::int from workspace.customer_checks where contact_id = pg_temp.contact_of('0011000001')), 0, 'A2 not answered: the chat is not asked about');
select is(pg_temp.outbox('m_a', '0011000001', 'assistant'), 'queued/auto_allowed', 'A3 and nothing is held');
select is(pg_temp.js(pg_temp.q('a_sales', format($q$select public.whatsapp_number_use_set(%L, 'shared')::text$q$, tests.tid('a'))), 'number_use'), 'ERR:42501', 'A4 Sales cannot set the use');
update integrations.whatsapp_accounts set updated_at = now() - interval '1 hour' where tenant_id = tests.tid('a');
select is(pg_temp.js(pg_temp.q('a_admin', format($q$select public.whatsapp_number_use_set(%L, 'shared')::text$q$, tests.tid('a'))), 'number_use'), 'shared', 'A5 an Admin sets it');
select ok((select updated_at < now() - interval '50 minutes' from integrations.whatsapp_accounts where tenant_id = tests.tid('a')), 'A6 without renewing the 15-minute connect clock');
select is((select count(*)::int from workspace.customer_checks where contact_id = pg_temp.contact_of('0011000001')), 0, 'A7 a change affects new chats only');

-- B. a new chat on a shared number is asked about; nothing automatic goes to it
select is(pg_temp.msg('w.b1', '0011000002'), 'stored', 'setup: another new person writes');
select is(pg_temp.q('a_sales', format($q$select public.conversation_thread(%L, %L) ->> 'customer_check'$q$, tests.tid('a'), pg_temp.lead_of('0011000002'))), 'ask', 'B1 the chat shows the question');
select is(pg_temp.q('a_sales', format($q$select x ->> 'customer_check' from jsonb_array_elements(public.conversation_list(%L)) x where x ->> 'lead_id' = %L$q$, tests.tid('a'), pg_temp.lead_of('0011000002'))), 'ask', 'B2 and the list');
select is(pg_temp.outbox('m_b1', '0011000002', 'assistant'), 'needs_approval/not_confirmed', 'B3 the assistant''s message is held for a person');
select is(pg_temp.outbox('m_b2', '0011000002', 'system'), 'needs_approval/not_confirmed', 'B4 so is a system message (campaign, reminder, missed-call reply)');
select is(pg_temp.outbox('m_b3', '0011000002', 'owner'), 'queued/auto_allowed', 'B5 a hand-written message still goes');
update public.outbox_messages set status = 'queued', reason = 'owner_approved', decided_by = tests.uid('a_owner'), decided_at = now() where id = tests.rid('m_b1');
select is((select status from public.outbox_messages where id = tests.rid('m_b1')), 'queued', 'B6 a person''s approval sends a held message');
select is(app.outreach_skip((select c from public.contacts c where c.id = pg_temp.contact_of('0011000002')), 'whatsapp'), 'not_confirmed', 'B7 the follow-up rules skip them');

-- C. "Yes": the question goes, follow-ups run again, no consent
insert into public.outreach_rules (id, tenant_id, source, action, goal, channel, language, active, approved_by, approved_at)
values (tests.rid('rule_c'), tests.tid('a'), 'whatsapp', 'call_within_minutes', 'qualify', 'call', 'en', true, tests.uid('a_owner'), now());
insert into public.outreach_items (tenant_id, rule_id, contact_id, lead_id, status, reason, arrival_at)
values (tests.tid('a'), tests.rid('rule_c'), pg_temp.contact_of('0011000002'), pg_temp.lead_of('0011000002'), 'skipped', 'not_confirmed', now());
select is(pg_temp.q('a_viewer', format($q$select public.customer_check_yes(%L, %L)::text$q$, tests.tid('a'), pg_temp.lead_of('0011000002'))) like 'ERR:%', true, 'C1 a Viewer cannot answer');
select is(pg_temp.js(pg_temp.q('a_sales', format($q$select public.customer_check_yes(%L, %L)::text$q$, tests.tid('a'), pg_temp.lead_of('0011000002'))), 'customer_check'), 'yes', 'C2 Sales answers Yes');
select is((select status from public.outreach_items where rule_id = tests.rid('rule_c')), 'waiting', 'C3 the skipped follow-up is back on the rule''s steps');
select is(pg_temp.outbox('m_c', '0011000002', 'assistant'), 'queued/auto_allowed', 'C4 automatic messages go again');
select is((select count(*)::int from public.consent_events e where e.contact_id = pg_temp.contact_of('0011000002') and e.recorded_by = tests.uid('a_sales')), 0, 'C5 "Yes" records no consent');
-- C6. the 7-day rule, by the person's last message: a "Yes" weeks later starts nothing
select is(pg_temp.q('channel', format($q$select public.wa_ingest_inbound('200000000000001', 'w.c6', '0011000010', 'Person', 'text', 'Hello', now() - interval '20 days', %L, 1, false) ->> 'outcome'$q$, pg_temp.hmac('0011000010'))), 'stored', 'setup: a person wrote 20 days ago');
insert into public.outreach_items (tenant_id, rule_id, contact_id, lead_id, status, reason, arrival_at)
values (tests.tid('a'), tests.rid('rule_c'), pg_temp.contact_of('0011000010'), pg_temp.lead_of('0011000010'), 'skipped', 'not_confirmed', now() - interval '20 days');
select is(pg_temp.js(pg_temp.q('a_sales', format($q$select public.customer_check_yes(%L, %L)::text$q$, tests.tid('a'), pg_temp.lead_of('0011000010'))), 'customer_check'), 'yes', 'setup: answered Yes 20 days later');
select is((select status from public.outreach_items where lead_id = pg_temp.lead_of('0011000010')), 'skipped', 'C6 last message over 7 days ago: the follow-up stays skipped');
select is(pg_temp.msg('w.c7', '0011000011'), 'stored', 'setup: another person writes');
insert into public.outreach_items (tenant_id, rule_id, contact_id, lead_id, status, reason, arrival_at)
values (tests.tid('a'), tests.rid('rule_c'), pg_temp.contact_of('0011000011'), pg_temp.lead_of('0011000011'), 'skipped', 'not_confirmed', now() - interval '20 days');
select is(pg_temp.js(pg_temp.q('a_sales', format($q$select public.customer_check_yes(%L, %L)::text$q$, tests.tid('a'), pg_temp.lead_of('0011000011'))), 'customer_check'), 'yes', 'setup: answered Yes');
select is((select status from public.outreach_items where lead_id = pg_temp.lead_of('0011000011')), 'waiting', 'C7 an old arrival but a message within 7 days: the follow-up starts');

-- D. the press: the Owner only, every contact with the number, visits named, the same answer again
select is(pg_temp.msg('w.d1', '0011000003'), 'stored', 'setup: a private person writes');
select is(pg_temp.phone('w.d2', '0011000003'), 'stored', 'setup: the shop answered from the phone');
insert into public.contacts (id, tenant_id, company_id, full_name, phone) select tests.rid('dup_c'), tests.tid('a'), c.company_id, 'Same person again', c.phone from public.contacts c where c.id = pg_temp.contact_of('0011000003');
insert into suppression.contact_keys (tenant_id, contact_id, phone_hmac, key_version) values (tests.tid('a'), tests.rid('dup_c'), pg_temp.hmac('0011000003'), 1);
insert into public.store_visits (id, tenant_id, lead_id, contact_id, company_id, visit_date, starts_at, ends_at, purpose, request_sha256, created_by)
select tests.rid('visit_d'), tests.tid('a'), l.id, l.contact_id, l.company_id, ((now() + interval '2 days') at time zone 'Asia/Kolkata')::date, now() + interval '2 days', now() + interval '2 days 30 minutes', 'Visit', repeat('6', 64), tests.uid('a_owner')
  from public.leads l where l.id = pg_temp.lead_of('0011000003');
create temp table d_lead as select pg_temp.lead_of('0011000003') as id;
select is(pg_temp.nac('a_admin', (select id from d_lead), 'req_d0'), 'ERR:42501', 'D1 an Admin cannot press it');
select is(pg_temp.q('a_admin', format($q$select public.not_a_customer_check(%L, %L)::text$q$, tests.tid('a'), (select id from d_lead))), 'ERR:42501', 'D2 nor ask what it would do');
create temp table d_check as select pg_temp.q('a_owner', format($q$select public.not_a_customer_check(%L, %L)::text$q$, tests.tid('a'), (select id from d_lead)))::jsonb as j;
select is((select j ->> 'can_press' from d_check), 'true', 'D3 the Owner may press it');
select is((select jsonb_array_length(j -> 'visits') from d_check), 1, 'D4 the confirm names the upcoming visit');
select is((select j ->> 'other_contacts' from d_check), '1', 'D5 and says another contact has the same number');
create temp table d as select pg_temp.nac('a_owner', (select id from d_lead), 'req_d1') as r;
select is(pg_temp.js((select r from d), 'removed'), 'true', 'D6 removed');
select is(pg_temp.js((select r from d), 'contacts_removed'), '2', 'D7 both contacts with the number');
select is((select jsonb_array_length((r::jsonb) -> 'visits_cancelled') from d), 1, 'D8 the visit is named in the answer');
select is((select status from public.store_visits where id = tests.rid('visit_d')), 'cancelled', 'D9 and cancelled');
select is((select count(*)::int from public.contacts c join suppression.contact_keys k on k.contact_id = c.id where k.phone_hmac = pg_temp.hmac('0011000003') and c.erased_at is null), 0, 'D10 no live contact keeps the number');
select is((select count(*)::int from integrations.wa_phone_messages where wamid = 'w.d2'), 0, 'D11 their phone messages are gone');
select is(pg_temp.nac('a_owner', (select id from d_lead), 'req_d1'), (select r from d), 'D12 the same request id answers the same');

-- E. afterwards: nothing from or to them is stored; a STOP is still recorded and an undo cannot lift it
select is(pg_temp.msg('w.e1', '0011000003'), 'ignored', 'E1 their next message is not stored');
select is((select count(*)::int from integrations.wa_events where external_id = 'w.e1'), 0, 'E2 not even as an event');
select is(pg_temp.phone('w.e2', '0011000003'), 'ignored', 'E3 nor what the shop''s phone sends them');
select is(pg_temp.msg('w.e3', '0011000003', true), 'ignored', 'E4 a STOP is not stored as a message');
select is((select count(*)::int from suppression.key_events where key_hmac = pg_temp.hmac('0011000003') and reason = 'opted_out'), 1, 'E5 but recorded as a stop, by the hash alone');
select is(pg_temp.undo('0011000003'), 'false', 'E6 undo after their STOP: Stack19 still cannot write to them');
select is(app.key_active(tests.tid('a'), 'phone', pg_temp.hmac('0011000003')), true, 'E7 the STOP stands');
select is(pg_temp.msg('w.e4', '0011000003'), 'stored', 'E8 after the undo their messages are stored again (a new contact)');

-- F. undo after a plain press: Stack19 can write again; with an earlier or later stop it cannot
select is(pg_temp.msg('w.f1', '0011000004'), 'stored', 'setup: another private person');
select is(pg_temp.js(pg_temp.nac('a_owner', pg_temp.lead_of('0011000004'), 'req_f1'), 'can_send_after_undo'), 'true', 'F1 an undo would let Stack19 write again');
select is(pg_temp.undo('0011000004'), 'true', 'F2 undo: it can');
select is(app.key_active(tests.tid('a'), 'phone', pg_temp.hmac('0011000004')), false, 'F3 only the press''s own markers were lifted');
select is(pg_temp.msg('w.f2', '0011000005', true), 'stored', 'setup: a person who asked to stop');
select is(pg_temp.js(pg_temp.nac('a_owner', pg_temp.lead_of('0011000005'), 'req_f2'), 'can_send_after_undo'), 'false', 'F4 an earlier stop: the answer says so');
select is(pg_temp.undo('0011000005'), 'false', 'F5 and the undo keeps it');
select is(pg_temp.msg('w.f3', '0011000006'), 'stored', 'setup: one more person');
select is(pg_temp.js(pg_temp.nac('a_owner', pg_temp.lead_of('0011000006'), 'req_f3'), 'removed'), 'true', 'setup: pressed');
insert into suppression.key_events (tenant_id, kind, key_hmac, key_version, event, reason) values (tests.tid('a'), 'phone', pg_temp.hmac('0011000006'), 1, 'suppressed', 'manual');
select is(pg_temp.undo('0011000006'), 'false', 'F6 a later stop (a do-not-call entry): nothing is lifted');

-- G. refusals: nothing happens
select is(pg_temp.msg('w.g1', '0011000007'), 'stored', 'setup: a buyer writes');
insert into public.customer_credit_limits (tenant_id, company_id, limit_paise, set_by) select tests.tid('a'), c.company_id, 1000, tests.uid('a_owner') from public.contacts c where c.id = pg_temp.contact_of('0011000007');
select is(pg_temp.q('a_owner', format($q$select public.not_a_customer_check(%L, %L) ->> 'refused'$q$, tests.tid('a'), pg_temp.lead_of('0011000007'))), 'has_business_records', 'G1 the confirm says why not');
select is(pg_temp.nac('a_owner', pg_temp.lead_of('0011000007'), 'req_g1'), 'ERR:SM631', 'G2 a person with money records is refused');
select is((select count(*)::int from workspace.ignored_numbers where phone_hmac = pg_temp.hmac('0011000007')), 0, 'G3 and not ignored');
select is((select erased_at from public.contacts where id = pg_temp.contact_of('0011000007')), null, 'G4 nor erased');
select is(pg_temp.q('channel', format($q$select public.wa_ingest_inbound_user('200000000000001', 'w.g2', 'User', 'text', 'Hi', now(), %L, 1, false) ->> 'outcome'$q$, pg_temp.hmac('user-only'))), 'stored', 'setup: a sender Meta gives no number for');
create temp table g_lead as select l.id from public.leads l join suppression.contact_keys k on k.contact_id = l.contact_id where k.phone_hmac = pg_temp.hmac('user-only');
select is((select state from workspace.customer_checks k join public.leads l on l.contact_id = k.contact_id where l.id = (select id from g_lead)), 'ask', 'G5 they are asked about too');
select is(pg_temp.nac('a_owner', (select id from g_lead), 'req_g2'), 'ERR:SM632', 'G6 but cannot be ignored yet (no number)');

-- J. keys first: a second contact whose key was never recorded, or an e-mail without its key, refuses the whole press (the API records every key first)
select is(pg_temp.msg('w.j1', '0011000008'), 'stored', 'setup: a person writes');
insert into public.contacts (id, tenant_id, company_id, full_name, phone) select tests.rid('unkeyed_c'), tests.tid('a'), c.company_id, 'Same number, no key', c.phone from public.contacts c where c.id = pg_temp.contact_of('0011000008');
select is(pg_temp.nac('a_owner', pg_temp.lead_of('0011000008'), 'req_j1'), 'ERR:SM221', 'J1 a second contact with the number but no recorded key: refused (found by the number, never left behind)');
select is((select count(*)::int from public.contacts where tenant_id = tests.tid('a') and phone = '+0011000008' and erased_at is null), 2, 'J2 nothing was erased');
select is((select count(*)::int from workspace.ignored_numbers where phone_hmac = pg_temp.hmac('0011000008')), 0, 'J3 nor ignored');
select is(pg_temp.q('a_owner', format($q$select jsonb_array_length(public.not_a_customer_people(%L, %L))::text$q$, tests.tid('a'), pg_temp.lead_of('0011000008'))), '2', 'J4 the API is given both contacts, to record their keys first');
insert into suppression.contact_keys (tenant_id, contact_id, phone_hmac, key_version) values (tests.tid('a'), tests.rid('unkeyed_c'), pg_temp.hmac('0011000008'), 1);
select is(pg_temp.js(pg_temp.nac('a_owner', pg_temp.lead_of('0011000008'), 'req_j2'), 'contacts_removed'), '2', 'J5 once the key is recorded, both are removed');
select is(pg_temp.msg('w.j2', '0011000009'), 'stored', 'setup: a person with an e-mail too');
update public.contacts set email = 'person9@example.test' where id = pg_temp.contact_of('0011000009');
select is(pg_temp.nac('a_owner', pg_temp.lead_of('0011000009'), 'req_j3'), 'ERR:SM221', 'J6 an e-mail without its key: refused, nothing done');
select is((select erased_at from public.contacts where id = pg_temp.contact_of('0011000009')), null, 'J7 not erased');

-- K. every kind of business record keeps a person (one function, used by the check and the press); each world is made and undone inside a block, only the answers stay
create temp table k_res (name text primary key, v boolean);
do $k$
declare
  v_quote boolean; v_order boolean; v_plain boolean; v_adm boolean; v_student boolean; v_has_student boolean;
begin
  begin
    perform tests.seed_crm(); perform tests.seed_t008(); perform tests.seed_t009();
    v_quote := app.contact_has_business_records(tests.tid('a'), tests.rid('a_contact'));
    perform tests.seed_orders();
    v_order := app.contact_has_business_records(tests.tid('a'), tests.rid('a_contact'));
    raise exception 'undo' using errcode = 'P0099';
  exception when sqlstate 'P0099' then null;
  end;
  begin
    perform tests.seed_crm();
    v_plain := app.contact_has_business_records(tests.tid('a'), tests.rid('a_contact'));
    insert into public.admissions (id, tenant_id, lead_id, contact_id, source, created_by) values (tests.rid('k_adm'), tests.tid('a'), tests.rid('a_lead'), tests.rid('a_contact'), 'walk_in', tests.uid('a_owner'));
    v_adm := app.contact_has_business_records(tests.tid('a'), tests.rid('a_contact'));
    raise exception 'undo' using errcode = 'P0099';
  exception when sqlstate 'P0099' then null;
  end;
  begin
    perform tests.seed_crm(); perform tests.er_plant('a');
    v_has_student := exists (select 1 from public.students where tenant_id = tests.tid('a') and contact_id = tests.rid('a_contact'));
    v_student := app.contact_has_business_records(tests.tid('a'), tests.rid('a_contact'));
    raise exception 'undo' using errcode = 'P0099';
  exception when sqlstate 'P0099' then null;
  end;
  insert into k_res values ('quote', v_quote), ('order', v_order), ('plain', v_plain), ('admission', v_adm), ('student', v_student), ('has_student', v_has_student);
end
$k$;
select is((select v from k_res where name = 'quote'), true, 'K1 a quote on their lead');
select is((select v from k_res where name = 'order'), true, 'K2 an order on their lead');
select is((select v from k_res where name = 'plain'), false, 'K3 a plain contact has none');
select is((select v from k_res where name = 'admission'), true, 'K4 an admission');
select is((select v from k_res where name = 'has_student'), true, 'K5 (the full record really has a student)');
select is((select v from k_res where name = 'student'), true, 'K6 a student');

-- H. a new number starts unanswered
select is(pg_temp.q('a_owner', format($q$select public.whatsapp_account_save(%L, '100000000000009', '200000000000002', null, true, 'default') ->> 'number_use'$q$, tests.tid('a'))), null, 'H1 another number: its use is asked again');

-- I. who may; another workspace
select is(pg_temp.q('a_admin', format($q$select public.ignored_numbers_list(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'I1 the ignored list is the Owner''s');
select is(pg_temp.q('b_owner', format($q$select public.ignored_numbers_list(%L)::text$q$, tests.tid('a'))) like 'ERR:%', true, 'I2 another workspace''s Owner reads nothing');
select ok(not has_table_privilege('authenticated', 'workspace.ignored_numbers', 'select') and not has_table_privilege('authenticated', 'workspace.customer_checks', 'select'), 'I3 no client reads the tables');

select * from finish();
rollback;
