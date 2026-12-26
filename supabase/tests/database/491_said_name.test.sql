-- The name a caller gave is the customer's name (migration 20261231998840): the contact our own code called "Caller ending 588" gets it once the call is over; a name a person typed or imported never changes.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.seed_t008();
select tests.seed_t009();
select tests.open_gate('a');
select app.operator_register_scheduler('outsider@test.local');
update public.platform_flags set enabled = true where key = 'outbox_enabled';

create function pg_temp.pin(p_instant timestamptz) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant::text);
end $fn$;
create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.j(p text, k text) returns text language sql as $$ select case when p like 'ERR:%' then p else p::jsonb ->> k end $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select md5(p) || md5(p || 'x') $$;
create function pg_temp.keys(p text) returns text language sql immutable as $$ select jsonb_build_object('version', 1, 'phone', pg_temp.h(p))::text $$;
-- a contact as it stands before the call
create function pg_temp.mk(p_label text, p_phone text, p_name text default null, p_tenant text default 'a') returns void language sql as $$
  insert into public.contacts (id, tenant_id, full_name, phone) values (tests.rid(p_label), tests.tid(p_tenant), coalesce(p_name, 'Caller ending ' || right(p_phone, 3)), p_phone) $$;
create function pg_temp.name(p_label text) returns text language sql as $$ select full_name from public.contacts where id = tests.rid(p_label) $$;
-- a call that is going on, its end (the real function of the phone server), and the number kept after it
create function pg_temp.live(p_call text, p_simulated boolean default false, p_direction text default 'inbound', p_contact text default null) returns void language sql as $$
  insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, simulated, purpose, language, ai_disclosed, state, answered_at, contact_id, assistant_name)
  values (tests.rid(p_call), tests.tid('a'), p_direction, 'voicelink', false, p_simulated, 'inbound', 'te', true, 'in_progress', now(), case when p_contact is not null then tests.rid(p_contact) end, 'Meera') $$;
create function pg_temp.done(p_call text, p_captured text, p_category text default 'interested') returns text language sql as $$
  select pg_temp.j(pg_temp.sc('outsider', format($q$select public.phone_call_finish(%L, %L, 'completed', 'goodbye', 'positive', %L, null, %L::jsonb, 'Asked for photos')::text$q$, tests.tid('a'), tests.rid(p_call), p_category, p_captured)), 'state') $$;
create function pg_temp.keep(p_call text, p_phone text) returns text language sql as $$
  select pg_temp.sc('outsider', format($q$select public.phone_call_back_number_record(%L, %L, %L) ->> 'kept'$q$, tests.tid('a'), tests.rid(p_call), p_phone)) $$;
-- a whole call: it ends, then the number is kept
create function pg_temp.call(p_call text, p_phone text, p_captured text, p_category text default 'interested', p_simulated boolean default false) returns void language plpgsql as $$
begin
  perform pg_temp.live(p_call, p_simulated); perform pg_temp.done(p_call, p_captured, p_category); perform pg_temp.keep(p_call, p_phone);
end $$;
create function pg_temp.vid(p_call text) returns uuid language sql as $$ select extensions.uuid_generate_v5(extensions.uuid_ns_url(), 'sme-ai-appointment-call:' || tests.tid('a')::text || ':' || tests.rid(p_call)::text) $$;
create function pg_temp.press(p_call text, p_phone text, p_slot text, p_name text default null) returns text language sql as $$
  select pg_temp.sc('a_owner', format($q$select public.call_visit_book_choice(%L, %L, '2026-11-06', %L::time, %L, %L::jsonb, null, null)::text$q$, tests.tid('a'), tests.rid(p_call), p_slot, p_name, pg_temp.keys(p_phone))) $$;
select pg_temp.pin('2026-11-02T11:00:00+05:30');

-- A. the call of 26 Dec: photos asked for on the call made the contact, the name came later, then the visit and its confirmation
insert into integrations.wa_templates (id, tenant_id, name, language, category, purpose, body, status) values
  (gen_random_uuid(), tests.tid('a'), 'visit_booked', 'en', 'utility', 'visit', 'Hello {{1}}, your visit to {{2}} is booked for {{3}}. See you soon.', 'approved');
insert into integrations.whatsapp_accounts (tenant_id, waba_id, phone_number_id, token_ref, status) values (tests.tid('a'), '1234567890', '9876543210', 'WA_TOKEN_A', 'active');
insert into public.outbox_settings (tenant_id, auto_send_enabled) values (tests.tid('a'), true) on conflict (tenant_id) do update set auto_send_enabled = true;
select pg_temp.mk('p1', '+00987652588');
select pg_temp.live('k1');
insert into workspace.call_samples (tenant_id, call_id, lead_id, photo_ids, intro, language, state, created_by)
values (tests.tid('a'), tests.rid('k1'), app.contact_lead(tests.tid('a'), tests.rid('p1'), 'phone_call'), array[gen_random_uuid()], 'Here are the photos', 'en', 'waiting', tests.uid('outsider'));
select is(pg_temp.name('p1'), 'Caller ending 588', 'A1 during the call nobody knows the name');
select is(pg_temp.done('k1', '{"name": "Gowtham  Reddy", "visit_at": "2026-11-06T11:00:00+05:30", "whatsapp": "agreed"}', 'visit_booked'), 'completed', 'A2 the call is over');
select is(pg_temp.name('p1'), 'Gowtham Reddy', 'A3 the contact made for the photos has the name the caller gave, before any number is kept');
select is(pg_temp.keep('k1', '+00987652588'), 'true', 'A4 the number is kept');
select is(pg_temp.j(pg_temp.press('k1', '+00987652588', '11:00'), 'contact_id'), tests.rid('p1')::text, 'A5 the visit goes to the same contact');
select is(pg_temp.j(pg_temp.sc('outsider', format($q$select public.scheduler_visit_confirmation_send(%L, %L, %L, %L, 'Your visit is confirmed.', 'en')::text$q$, tests.tid('a'), pg_temp.vid('k1'), (select starts_at from public.store_visits where id = pg_temp.vid('k1')), tests.rid('m1'))), 'by'), 'template', 'A6 the confirmation is written');
select ok((select body from public.outbox_messages where id = tests.rid('m1')) like 'Hello Gowtham, your visit to %', 'A7 and greets by the name');
select is(app.wa_first_name(tests.rid('p1'), 'te'), 'Gowtham', 'A8 every later message takes the same first name');

-- B. without a visit; and a WhatsApp contact without a profile name
select pg_temp.mk('p2', '+00987652002');
select pg_temp.call('k2', '+00987652002', '{"name": "Sita", "follow_up": "question"}');
select is(pg_temp.name('p2'), 'Sita', 'B1 a contact from an earlier call, found by the number kept for this one');
select pg_temp.mk('p3', '+00987653003', 'WhatsApp 3003');
select pg_temp.call('k3', '+00987653003', '{"name": "సీత రాణి"}');
select is(pg_temp.name('p3'), 'సీత రాణి', 'B2 a WhatsApp contact without a name, and a name in Telugu letters');
select pg_temp.mk('p4', '+00987652004');
select pg_temp.live('k4'); select pg_temp.keep('k4', '+00987652004');
select is(pg_temp.name('p4'), 'Caller ending 004', 'B3 the number is kept while the call goes on: nothing yet');
select pg_temp.done('k4', '{"name": "Arjun"}');
select is(pg_temp.name('p4'), 'Arjun', 'B4 the name at the end of the call');
select pg_temp.mk('p5', '+00987652005');
select pg_temp.live('k5', false, 'outbound', 'p5'); select pg_temp.done('k5', '{"name": "Meena"}');
select is(pg_temp.name('p5'), 'Meena', 'B5 a call we placed to a contact without a name');

-- C. a call from before this migration (no trigger ran): the press gives the call its contact, and the name with it
select pg_temp.mk('p6', '+00987652006');
select pg_temp.live('k6'); select pg_temp.done('k6', '{"name": "Kiran", "visit_day": "Friday"}'); select pg_temp.keep('k6', '+00987652006');
update public.contacts set full_name = 'Caller ending 006' where id = tests.rid('p6');
select pg_temp.press('k6', '+00987652006', '12:00');
select is(pg_temp.name('p6'), 'Kiran', 'C1 booked from an older call');

-- D. a person corrects what was heard
select pg_temp.mk('p7', '+00987652007');
select pg_temp.call('k7', '+00987652007', '{"visit_day": "Friday"}');
select is(pg_temp.name('p7'), 'Caller ending 007', 'D1 no name was given');
select pg_temp.sc('a_sales', format($q$select public.phone_call_correct(%L, %L, null, '{"name": "Lalitha"}'::jsonb)::text$q$, tests.tid('a'), tests.rid('k7')));
select is(pg_temp.name('p7'), 'Lalitha', 'D2 a person added it');
select pg_temp.sc('a_sales', format($q$select public.phone_call_correct(%L, %L, null, '{"name": "Somebody"}'::jsonb)::text$q$, tests.tid('a'), tests.rid('k7')));
select is(pg_temp.name('p7'), 'Lalitha', 'D3 a real name is never replaced');

-- E. a name a person typed or imported stays; several people on one number
select pg_temp.mk('p8', '+00987652008', 'Lakshmi Devi');
select pg_temp.call('k8', '+00987652008', '{"name": "Suresh"}');
select is(pg_temp.name('p8'), 'Lakshmi Devi', 'E1 the saved name stays');
select pg_temp.call('k2b', '+00987652002', '{"name": "Ramesh"}');
select is(pg_temp.name('p2'), 'Sita', 'E2 another person from the same number: the first name stays');
select pg_temp.mk('p9', '+00987652009', 'Caller ending 777');
select pg_temp.call('k9', '+00987652009', '{"name": "Suresh"}');
select is(pg_temp.name('p9'), 'Caller ending 777', 'E3 not the end of their own number: a person wrote it');
select pg_temp.mk('p10', '+00987652010');
select pg_temp.mk('p10b', '+00987652010', null, 'b');
select pg_temp.call('k10', '+00987652010', '{"name": "Suresh"}');
select is(pg_temp.name('p10') || '/' || pg_temp.name('p10b'), 'Suresh/Caller ending 010', 'E4 the other business''s contact with the same number is not touched');

-- F. who is never touched
select pg_temp.mk('f1', '+00987654001'); update public.contacts set archived_at = now() where id = tests.rid('f1');
select pg_temp.call('q1', '+00987654001', '{"name": "Suresh"}');
select is(pg_temp.name('f1'), 'Caller ending 001', 'F1 archived');
select pg_temp.mk('f2', '+00987654002');
select tests.scalar_as(tests.uid('a_owner'), format($q$select public.suppress_contact(%L, %L, 'opted_out')::text$q$, tests.tid('a'), tests.rid('f2')));
select ok((select suppressed_at is not null from public.contacts where id = tests.rid('f2')), 'F2 (they asked us to stop)');
select pg_temp.call('q2', '+00987654002', '{"name": "Suresh"}');
select is(pg_temp.name('f2'), 'Caller ending 002', 'F3 stopped');
select pg_temp.mk('f4', '+00987654004'); select pg_temp.live('q4', false, 'inbound', 'f4'); select pg_temp.done('q4', '{"name": "Suresh"}', 'do_not_call');
select is(pg_temp.name('f4'), 'Caller ending 004', 'F4 the caller asked not to be called');
select pg_temp.mk('f5', '+00987654005'); select pg_temp.live('q5', false, 'outbound', 'f5'); select pg_temp.done('q5', '{"name": "Suresh"}', 'wrong_person');
select is(pg_temp.name('f5'), 'Caller ending 005', 'F5 another person was on the line');
select pg_temp.mk('f6', '+00987654006'); select pg_temp.live('q6', true, 'inbound', 'f6'); select pg_temp.done('q6', '{"name": "Suresh"}');
select is(pg_temp.name('f6'), 'Caller ending 006', 'F6 a practice call');
select pg_temp.mk('f7', '+00987654007'); select pg_temp.live('q7', false, 'inbound', 'f7'); select pg_temp.done('q7', '{"name": "Suresh", "caller_number": "hidden_by_forwarding"}');
select is(pg_temp.name('f7'), 'Caller ending 007', 'F7 a hidden number');

select pg_temp.mk('f8', '+00987654008'); select pg_temp.live('q8', false, 'inbound', 'f8'); select pg_temp.done('q8', '{"name": "Suresh"}', 'wrong_number');
select is(pg_temp.name('f8'), 'Caller ending 008', 'F8 a wrong number');
select pg_temp.mk('f9', '+00987654009'); select pg_temp.live('q9', false, 'inbound', 'f9'); update public.phone_calls set sandbox = true where id = tests.rid('q9'); select pg_temp.done('q9', '{"name": "Suresh"}');
select is(pg_temp.name('f9'), 'Caller ending 009', 'F9 a test call (sandbox)');
-- a number on the do-not-call list, and photos on the same call: the photos do not open another way to the contact
select pg_temp.mk('f10', '+00987654010'); select pg_temp.live('q10');
insert into workspace.call_samples (tenant_id, call_id, lead_id, photo_ids, intro, language, state, created_by)
values (tests.tid('a'), tests.rid('q10'), app.contact_lead(tests.tid('a'), tests.rid('f10'), 'phone_call'), array[gen_random_uuid()], 'Here are the photos', 'en', 'waiting', tests.uid('outsider'));
insert into public.call_back_numbers (call_id, tenant_id, caller_phone, on_do_not_call) values (tests.rid('q10'), tests.tid('a'), '+00987654010', true);
select pg_temp.done('q10', '{"name": "Suresh"}');
select is(pg_temp.name('f10'), 'Caller ending 010', 'F10 on the do-not-call list, with photos');
-- erased: the call still points at the contact
select pg_temp.mk('f11', '+00987654011'); select pg_temp.live('q11', false, 'inbound', 'f11');
set local session_replication_role = replica;   -- only the mark of an erasure, the placeholder still there: the rule itself is what is tested
update public.contacts set erased_at = now() where id = tests.rid('f11');
set local session_replication_role = origin;
select pg_temp.done('q11', '{"name": "Suresh"}');
select is(pg_temp.name('f11') || '/' || (select (erased_at is not null and suppressed_at is null)::text from public.contacts where id = tests.rid('f11')), 'Caller ending 011/true', 'F11 erased');
-- two contacts with one number: the oldest is the caller (as call_visit_book finds a person)
select pg_temp.mk('f12', '+00987654012', 'Lakshmi Devi'); update public.contacts set created_at = now() - interval '2 days' where id = tests.rid('f12');
select pg_temp.mk('f12b', '+00987654012'); select pg_temp.call('q12', '+00987654012', '{"name": "Suresh"}');
select is(pg_temp.name('f12') || '/' || pg_temp.name('f12b'), 'Lakshmi Devi/Caller ending 012', 'F12 the older one has a real name: neither changes');
select pg_temp.mk('f13', '+00987654013'); update public.contacts set created_at = now() - interval '2 days' where id = tests.rid('f13');
select pg_temp.mk('f13b', '+00987654013'); select pg_temp.call('q13', '+00987654013', '{"name": "Suresh"}');
select is(pg_temp.name('f13') || '/' || pg_temp.name('f13b'), 'Suresh/Caller ending 013', 'F13 both without a name: only the older one');

-- G. what is no name (the assistant of these calls is Meera)
create function pg_temp.ok_name(p text) returns text language sql as $$ select app.said_name(tests.tid('a'), p, 'Meera') $$;
select is(pg_temp.ok_name('  Gowtham   Reddy '), 'Gowtham Reddy', 'G1 tidied');
select is(pg_temp.ok_name('K. S. D''Souza'), 'K. S. D''Souza', 'G2 initials and an apostrophe');
select is(pg_temp.ok_name(' meera '), null, 'G3 the assistant');
select is(pg_temp.ok_name((select name from public.tenants where id = tests.tid('a'))), null, 'G4 the business');
select is(pg_temp.ok_name('Meera Reddy'), 'Meera Reddy', 'G5 a customer who shares the first name');
select is((select count(*)::int from unnest(array[null, '', ' ', 'A', '.', 'Caller', 'Caller ending 588', 'WhatsApp 4407', 'Customer', 'not given', 'Unknown', '98480 22338', 'Ravi 2', 'రవి ౨', 'a@b.in', 'www/x', '<b>Ravi</b>', 'Ravi' || chr(8238) || 'x', repeat('Ravi ', 13)]) x where pg_temp.ok_name(x) is not null), 0, 'G6 nobody''s name');
select pg_temp.mk('g1', '+00987655001'); select pg_temp.call('r1', '+00987655001', '{"name": "Meera"}');
select is(pg_temp.name('g1'), 'Caller ending 001', 'G7 the assistant''s own name is not the customer''s');

select is((select string_agg(x, ', ') from unnest(array['the customer', 'yes', 'Yes.', 'Hello', 'hello, sir', 'Amma', 'Amma garu', 'Speaker', 'undefined', 'nil', 'Nobody', 'Sir', 'sir garu', 'Madam', 'Madam ji', 'Mr', 'Mr.', 'Mrs. Madam', 'Dr. Sir']) x where pg_temp.ok_name(x) is not null), null, 'G8 words one says to anybody');
select is((select string_agg(coalesce(pg_temp.ok_name(x), '-'), '|' order by n) from unnest(array['Mr. Ravi Kumar', 'mr ravi', 'Mrs Lakshmi', 'Ms. Anu', 'Dr.Rao', 'Mr. Dr. Rao', 'Sri Venkat Rao', 'Shri Ram', 'Smt. Sita', 'Mr. Meera']) with ordinality u(x, n)),
          'Ravi Kumar|ravi|Lakshmi|Anu|Rao|Rao|Venkat Rao|Ram|Sita|-', 'G9 a title in front goes; behind it the assistant''s name is still no customer');
select is((select string_agg(coalesce(pg_temp.ok_name(x), '-'), '|' order by n) from unnest(array['Srinivas', 'Sridevi', 'Drishti', 'Msafiri', 'Yash', 'Ammaji', 'Nila', 'Noor', 'Sri', 'Ravi garu']) with ordinality u(x, n)),
          'Srinivas|Sridevi|Drishti|Msafiri|Yash|Ammaji|Nila|Noor|Sri|Ravi garu', 'G10 names that only begin like these stay whole');
update public.tenants set name = 'Sri Silks' where id = tests.tid('a');
select is(pg_temp.ok_name('Sri Silks'), null, 'G11 a business whose name begins with a title');

-- H. nothing breaks, nothing leaks
create function pg_temp.break_it() returns trigger language plpgsql as $$ begin raise exception 'no % today', new.full_name; end $$;
select pg_temp.mk('h1', '+00987656001');
create trigger zz_break before update on public.contacts for each row execute function pg_temp.break_it();
select pg_temp.live('s1', false, 'inbound', 'h1');
select is(pg_temp.done('s1', '{"name": "Suresh"}'), 'completed', 'H1 a failure never breaks the call''s record');
drop trigger zz_break on public.contacts;
select is(pg_temp.name('h1'), 'Caller ending 001', 'H2 the name is simply not taken');
select is((select count(*)::int from public.audit_events e where e.entity_id = tests.rid('p1') and e::text like '%Gowtham%'), 0, 'H3 the audit does not hold the name');
select is((select count(*)::int from unnest(array['anon', 'authenticated', 'service_role']) r, unnest(array['app.contact_takes_said_name(uuid)', 'app.said_name(uuid, text, text)', 'app.is_made_up_contact_name(text, text)', 'app.said_name_after_call()', 'app.said_name_after_number()']) f where has_function_privilege(r, f, 'execute')), 0, 'H4 nobody can call these directly');

-- (the real proof needs two sessions that see the same row, which a rolled-back test cannot have; it was run by hand on 26 Dec 2026)
select ok((select prosrc like '%for no key update skip locked%' and 'lock_timeout=300ms' = any (proconfig) from pg_proc where oid = 'app.contact_takes_said_name(uuid)'::regprocedure), 'H5 it never waits for a contact somebody else holds');

select * from finish();
rollback;
