-- Migration 20261231998830: questions the assistant could not answer. Only the scheduler account writes them down, only the Owner and the Admin read and close them, and they go when the words they came from go.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select app.operator_register_scheduler('outsider@test.local');
create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create temp table c (k text primary key, id uuid not null default gen_random_uuid());
insert into c (k) values ('in'), ('out'), ('sim'), ('b'), ('open');
grant select on c to public;
create function pg_temp.id(p text) returns uuid language sql as $$ select id from c where k = p $$;
insert into public.phone_calls (id, tenant_id, direction, provider, state, ended_at, transcript, simulated) values
  (pg_temp.id('in'),   tests.tid('a'), 'inbound',  'sandbox', 'completed', now(), '[{"who": "caller", "text": "Do you have parking?"}]', false),
  (pg_temp.id('out'),  tests.tid('a'), 'outbound', 'sandbox', 'completed', now(), '[{"who": "caller", "text": "x"}]', false),
  (pg_temp.id('sim'),  tests.tid('a'), 'inbound',  'sandbox', 'completed', now(), '[{"who": "caller", "text": "x"}]', true),
  (pg_temp.id('open'), tests.tid('a'), 'inbound',  'sandbox', 'completed', now(), '[{"who": "caller", "text": "x"}]', false),
  (pg_temp.id('b'),    tests.tid('b'), 'inbound',  'sandbox', 'completed', now(), '[{"who": "caller", "text": "x"}]', false);
create function pg_temp.rec(p_user text, p_tenant text, p_call text, p_items jsonb, p_source text default 'call') returns text language sql as $$
  select pg_temp.q(p_user, format('select public.unanswered_question_record(%L, %L, %L, %L)::text', tests.tid(p_tenant), p_source, pg_temp.id(p_call), p_items)) $$;
create function pg_temp.list(p_user text, p_tenant text) returns text language sql as $$ select pg_temp.q(p_user, format('select public.unanswered_question_list(%L)::text', tests.tid(p_tenant))) $$;
create function pg_temp.close(p_user text, p_tenant text, p_ids uuid[], p_state text) returns text language sql as $$
  select pg_temp.q(p_user, format('select public.unanswered_question_close(%L, %L, %L)::text', tests.tid(p_tenant), p_ids, p_state)) $$;

-- A. who writes, and what
select is(pg_temp.rec('a_owner', 'a', 'in', '[{"question": "Do you have parking?"}]'), 'ERR:42501', 'A1 the Owner cannot write one');
select is(pg_temp.rec('anon', 'a', 'in', '[{"question": "Do you have parking?"}]') like 'ERR:%', true, 'A2 nor somebody who is not signed in');
select is(pg_temp.rec('outsider', 'a', 'in', '[{"question": "  Do you  have parking? ", "topic": "parking available"}, {"question": "call me on 9876543210"}, {"question": "x"}]'), '1', 'A3 one is kept; a number and a single letter are not');
select is((select question || '|' || topic || '|' || source || '|' || state from public.unanswered_questions), 'Do you have parking?|parking available|call|open', 'A4 the words, the topic and where from');
select is(pg_temp.rec('outsider', 'a', 'in', '[{"question": "Do you have parking?", "topic": "parking"}]'), '0', 'A5 the same call told twice is one question');
select is(pg_temp.rec('outsider', 'a', 'out', '[{"question": "Do you have parking?"}]'), '0', 'A6 not from a call we placed');
select is(pg_temp.rec('outsider', 'a', 'sim', '[{"question": "Do you have parking?"}]'), '0', 'A7 not from a practice call');
select is(pg_temp.rec('outsider', 'a', 'b', '[{"question": "Do you have parking?"}]'), '0', 'A8 not from another business''s call');
select is(pg_temp.rec('outsider', 'a', 'in', '[{"question": "Do you have parking?"}]', 'whatsapp'), '0', 'A9 a call is no WhatsApp message');
select is(pg_temp.rec('outsider', 'a', 'in', '[{}, {}, {}, {}]'), 'ERR:22023', 'A10 at most three at once');
select is(pg_temp.rec('outsider', 'b', 'b', '[{"question": "Is Sunday open?"}]'), '1', 'A11 business b has its own');

-- B. who reads
select is(jsonb_array_length(pg_temp.list('a_owner', 'a')::jsonb), 1, 'B1 the Owner reads their own only');
select is(jsonb_array_length(pg_temp.list('a_admin', 'a')::jsonb), 1, 'B2 and the Admin');
select is(pg_temp.list('a_sales', 'a'), 'ERR:42501', 'B3 Sales does not');
select is(pg_temp.list('b_owner', 'a'), 'ERR:42501', 'B4 nor another business''s Owner');

-- C. closing
select is(pg_temp.close('b_owner', 'b', (select array_agg(id) from public.unanswered_questions where tenant_id = tests.tid('a')), 'not_needed'), '0', 'C1 another business''s question cannot be closed');
select is(pg_temp.close('a_sales', 'a', (select array_agg(id) from public.unanswered_questions where tenant_id = tests.tid('a')), 'answered'), 'ERR:42501', 'C2 Sales cannot close one');
select is(pg_temp.close('a_owner', 'a', (select array_agg(id) from public.unanswered_questions where tenant_id = tests.tid('a')), 'open'), 'ERR:22023', 'C3 only answered or not_needed');
select is(pg_temp.close('a_owner', 'a', (select array_agg(id) from public.unanswered_questions where tenant_id = tests.tid('a')), 'answered'), '1', 'C4 the Owner closes it');
select is((pg_temp.list('a_owner', 'a')::jsonb -> 0 ->> 'state'), 'answered', 'C5 the list still tells it (the API shows it again when its line has left the notes)');
select is(pg_temp.close('a_admin', 'a', (select array_agg(id) from public.unanswered_questions where tenant_id = tests.tid('a')), 'not_needed'), '1', 'C6 a closed one can be closed otherwise');

-- D. it goes with the words it came from
select is(pg_temp.rec('outsider', 'a', 'open', '[{"question": "Do you ship abroad?"}]'), '1', 'D0 one more, from another call');
insert into public.call_text_retention (tenant_id, days) values (tests.tid('a'), 30);
set local session_replication_role = replica;
update public.phone_calls set created_at = now() - interval '40 days' where id = pg_temp.id('in');
set local session_replication_role = origin;
select is(pg_temp.q('outsider', 'select public.scheduler_purge_call_text()::text'), '{"call_text": 1}', 'D1 the words of the old call are deleted');
select is((select string_agg(question, ',') from public.unanswered_questions where tenant_id = tests.tid('a')), 'Do you ship abroad?', 'D2 and its question with them; the other call''s question stays');
select is((select count(*) from public.unanswered_questions where tenant_id = tests.tid('b')), 1::bigint, 'D3 business b keeps its own');
set local session_replication_role = replica;
update public.unanswered_questions set asked_at = now() - interval '91 days' where tenant_id = tests.tid('a');
set local session_replication_role = origin;
select is(pg_temp.list('a_owner', 'a'), '[]', 'D4 after 90 days it is not listed');
select is(pg_temp.q('a_owner', 'select public.scheduler_purge_unanswered_questions()::text'), 'ERR:42501', 'D5 an Owner cannot purge');
select is(pg_temp.q('anon', 'select public.scheduler_purge_unanswered_questions()::text') like 'ERR:%', true, 'D6 nor somebody who is not signed in');
set local session_replication_role = replica;
insert into public.unanswered_questions (tenant_id, question, source, source_id, asked_at, state, closed_at) values
  (tests.tid('a'), 'Closed and old?', 'call', pg_temp.id('open'), now() - interval '91 days', 'not_needed', now()),
  (tests.tid('a'), 'Nearly old?', 'call', pg_temp.id('open'), now() - interval '89 days', 'open', null),
  (tests.tid('b'), 'Old in b?', 'call', pg_temp.id('b'), now() - interval '91 days', 'open', null);
set local session_replication_role = origin;
select is(pg_temp.q('outsider', 'select public.scheduler_purge_unanswered_questions()::text'), '{"unanswered_questions": 3}', 'D7 the worker deletes what is older than 90 days, of every business, open or closed, without a new question');
select is((select string_agg(question, ',' order by question) from public.unanswered_questions), 'Is Sunday open?,Nearly old?', 'D8 the rows are really gone; the younger ones stay');
select is(pg_temp.q('outsider', 'select public.scheduler_purge_unanswered_questions()::text'), '{"unanswered_questions": 0}', 'D9 and nothing more the next time');

-- E. WhatsApp: the enquiry, and its erasure
select tests.seed_t008();
create temp table e as select id, tenant_id from public.enquiries where tenant_id = tests.tid('a') limit 1;
set local session_replication_role = replica;
update public.enquiries set channel = 'whatsapp' where id = (select id from e);
set local session_replication_role = origin;
select is(pg_temp.q('outsider', format('select public.unanswered_question_record(%L, ''whatsapp'', %L, %L)::text', tests.tid('a'), (select id from e), '[{"question": "ಪಾರ್ಕಿಂಗ್ ಇದೆಯಾ?", "topic": "parking"}]')), '1', 'E1 a WhatsApp question is kept');
select is((select count(*) from pg_trigger where tgname = 'enquiries_unanswered_questions' and not tgisinternal), 1::bigint, 'E2 and follows the message''s own text');
select * from finish();
rollback;
