-- "Another assistant like Vijaya" (migration 20261231998827): a copy of the main assistant. What a call reads for it is the main assistant of this moment under its own name; what is its own (name, voice, job, never-say) is one key;
-- a paused or removed copy leaves its number to the main assistant; one number has one employee, one employee several numbers; no limit; the main assistant's own record does not change by a letter.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select app.operator_register_scheduler('outsider@test.local');

create function pg_temp.at(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.w(p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid('outsider'), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.make(p_user text, p_id text, p_name text, p_extra text default '') returns text language sql as
$$ select pg_temp.at(p_user, format($q$select public.employee_copy_create(%L, %L, %L, 'male', '{"te":"te-aman","hi":"hi-aman"}'%s)::text$q$, tests.tid('a'), tests.rid(p_id), p_name, p_extra)) $$;
create function pg_temp.line(p_line text) returns jsonb language sql as $$ select pg_temp.w(format('select public.employee_runtime(%L, null, %L)::text', tests.tid('a'), p_line))::jsonb $$;
create function pg_temp.main() returns uuid language sql as $$ select id from public.ai_employees where tenant_id = tests.tid('a') and is_default $$;

insert into public.phone_numbers (id, tenant_id, number, label, inbound_on) values (tests.rid('n1'), tests.tid('a'), '+00100000001', 'One', true), (tests.rid('n2'), tests.tid('a'), '+00100000002', 'Two', true), (tests.rid('n9'), tests.tid('b'), '+00100000009', 'B', true);
insert into public.assistant_settings (tenant_id, assistant_name, voice_persona, main_language, auto_switch_language, allow_english_mixing, style, speed, may_answer_prices, may_book_visits, may_send_media,
                                      may_talk_dues, max_discount_percent, handover_owner_asked, handover_upset, call_days, call_from_minute, call_to_minute)
select tests.tid('a'), 'Vijaya', 'female_warm', 'te', true, true, 'warm', 1.0, true, true, false, false, 0, true, true, array[1, 2, 3, 4, 5, 6]::smallint[], 600, 1140 where not exists (select 1 from public.assistant_settings where tenant_id = tests.tid('a'));
select pg_temp.at('a_viewer', format('select public.employees_list(%L)::text', tests.tid('a')));
update public.ai_employees set extra_instructions = 'Always ask the fabric first.' where id = pg_temp.main();
create temp table before as select pg_temp.line('+00100000001') as main;
grant select on before to public;

-- A. the main assistant, and the rights
select is((select main ->> 'name' from before), 'Vijaya', 'A1: without a copy the main assistant answers');
select ok((select not (main ? 'copy') and not (main ? 'copy_of_main') and not (main ? 'voice_gender') from before), 'A2: and its record has none of the new keys');
select is(pg_temp.make('a_sales', 'k1', 'Arjun'), 'ERR:42501', 'A3: Sales cannot make a copy');
select is(pg_temp.make('b_owner', 'k1', 'Arjun'), 'ERR:42501', 'A4: another workspace cannot');
select is(pg_temp.make('anon', 'k1', 'Arjun'), 'ERR:42501', 'A5: nobody without an account');

-- B. a copy, on a trial workspace too
select is(pg_temp.make('a_owner', 'k1', 'Arjun', $q$, 'Answer wholesale buyers.', array['cheap'], array['prices'], '$q$ || tests.rid('n2') || $q$'$q$)::jsonb ->> 'status', 'on', 'B1: made and on at once, with its number');
select is(pg_temp.make('a_owner', 'k1', 'Arjun')::jsonb ->> 'extra_instructions', 'Answer wholesale buyers.', 'B2: the same id again is a retry and changes nothing');
select is(pg_temp.make('a_admin', 'k2', 'arjun'), 'ERR:SM862', 'B3: a name in use is taken, in any case');
select is(pg_temp.make('a_admin', 'k2', 'vijaya'), 'ERR:SM862', 'B4: the main assistant''s real name too');
select is(pg_temp.make('a_admin', 'k2', 'Ra<b>vi'), 'ERR:22023', 'B5: no markup in a name');
select is(pg_temp.make('a_admin', 'k2', 'Ravi', $q$, null, '{}', array['weather']$q$), 'ERR:22023', 'B6: only the known rules');
select is(pg_temp.at('a_owner', format($q$select public.employee_copy_create(%L, %L, 'Ravi', 'male', '{"te":"hi-aman"}')::text$q$, tests.tid('a'), tests.rid('k2'))), 'ERR:22023', 'B7: a voice of another language is refused');
select is(pg_temp.make('a_owner', 'k2', 'Ravi', $q$, null, '{}', '{}', '$q$ || tests.rid('n9') || $q$'$q$), 'ERR:23503', 'B8: another workspace''s number is refused');
select is((select count(*)::text from public.ai_employees where id = tests.rid('k2')), '0', 'B9: and then no employee is left behind');

-- C. what a call reads
select is(pg_temp.line('+00100000001'), (select main from before), 'C1: the main assistant''s record is the same, every key and value');
select is(pg_temp.line('+00100000002') ->> 'name', 'Arjun', 'C2: the second number is answered by the copy');
select is(pg_temp.line('+00100000002') ->> 'id', tests.rid('k1')::text, 'C3: under its own id');
select is(pg_temp.line('+00100000002') - 'id' - 'name' - 'copy', (select main - 'id' - 'name' from before), 'C4: everything else is the main assistant');
select is(pg_temp.line('+00100000002') -> 'copy', jsonb_build_object('main_id', pg_temp.main(), 'main_name', 'Vijaya', 'voice_gender', 'male', 'job', 'Answer wholesale buyers.', 'never_say', '["cheap"]'::jsonb, 'rules', '["prices"]'::jsonb,
          'voices', '{"te":"te-aman","hi":"hi-aman"}'::jsonb), 'C5: what is its own, in one key');
update public.ai_employees set extra_instructions = 'Ask for the colour.' where id = pg_temp.main();
select is(pg_temp.line('+00100000002') ->> 'extra_instructions', 'Ask for the colour.', 'C6: a change of the main assistant holds for the copy at once');
select is(pg_temp.w(format('select public.employee_runtime(%L, %L, null) ->> ''name''', tests.tid('a'), tests.rid('k1'))), 'Arjun', 'C7: named by its id (Talk now) without a number');
select is(pg_temp.at('a_owner', format('select public.employee_runtime(%L, null, null)::text', tests.tid('a'))), 'ERR:42501', 'C8: only the phone server reads it');

-- D. never an unanswered number
select pg_temp.at('a_owner', format('select public.employee_status_set(%L, %L, ''paused'')::text', tests.tid('a'), tests.rid('k1')));
select is(pg_temp.line('+00100000002') ->> 'name', 'Vijaya', 'D1: paused: the main assistant answers its number');
select ok(not (pg_temp.line('+00100000002') ? 'copy'), 'D2: as itself');
select is(pg_temp.at('a_viewer', format('select (public.employee_lines(%L) -> ''lines'' -> 1 ->> ''answering'')', tests.tid('a'))), 'false', 'D3: the screen can say so');
select pg_temp.at('a_owner', format('select public.employee_status_set(%L, %L, ''on'')::text', tests.tid('a'), tests.rid('k1')));
select is(pg_temp.line('+00100000002') ->> 'name', 'Arjun', 'D4: on again: it answers again');

-- E. numbers: one employee each, several per employee, changed at any time
select is(pg_temp.at('a_sales', format('select public.number_answered_by_set(%L, %L, %L)::text', tests.tid('a'), tests.rid('n1'), tests.rid('k1'))), 'ERR:42501', 'E1: Sales cannot change who answers');
select is(pg_temp.at('b_owner', format('select public.number_answered_by_set(%L, %L, %L)::text', tests.tid('b'), tests.rid('n9'), tests.rid('k1'))), 'ERR:23503', 'E2: nobody gives a number to another workspace''s employee');
select is(pg_temp.at('b_owner', format('select public.number_answered_by_set(%L, %L, null)::text', tests.tid('b'), tests.rid('n1'))), 'ERR:23503', 'E3: nor touches its number');
select is(jsonb_array_length(pg_temp.at('a_owner', format('select public.number_answered_by_set(%L, %L, %L)::text', tests.tid('a'), tests.rid('n1'), tests.rid('k1')))::jsonb -> 'lines')::text, '2', 'E4: the owner gives it a second number');
select is((pg_temp.line('+00100000001') ->> 'name') || (pg_temp.line('+00100000002') ->> 'name'), 'ArjunArjun', 'E5: it answers both');
select pg_temp.at('a_owner', format('select public.number_answered_by_set(%L, %L, %L)::text', tests.tid('a'), tests.rid('n1'), pg_temp.main()));
select is((select ai_employee_id::text from public.phone_numbers where id = tests.rid('n1')), null, 'E6: given to the main assistant = no employee on the number');
select is(pg_temp.line('+00100000001') ->> 'name', 'Vijaya', 'E7: the next call is the main assistant''s');
select is(pg_temp.at('b_owner', format('select public.employee_lines(%L)::text', tests.tid('a'))), 'ERR:42501', 'E8: another workspace does not see the numbers');
select ok((pg_temp.at('a_viewer', format('select public.employee_lines(%L)::text', tests.tid('a')))::jsonb ->> 'calls_at_once')::integer >= 1, 'E9: and how many calls at once');
create function pg_temp.calls_on() returns text language sql as $$ select pg_temp.at('a_viewer', format('select string_agg((l ->> ''calls_on''), '','' order by l ->> ''number'') from jsonb_array_elements(public.employee_lines(%L) -> ''lines'') l', tests.tid('a'))) $$;
select is(pg_temp.calls_on(), 'true,true', 'E10: the list says that calls are on');
update public.phone_numbers set inbound_on = false where id = tests.rid('n1');
select is(pg_temp.calls_on(), 'false,true', 'E11: and on which number they are off: nobody answers that one');
update public.phone_numbers set inbound_on = true where id = tests.rid('n1');

-- F. as many as they want; the older role type keeps its limit and does not count copies
select is((select count(*)::text from generate_series(1, 25) g where (pg_temp.at('a_owner', format($q$select public.employee_copy_create(%L, gen_random_uuid(), %L, 'female', '{}')::text$q$, tests.tid('a'), 'Helper ' || g)))::jsonb ->> 'copy_of_main' = 'true'), '25', 'F1: 25 more copies, on a workspace whose plan allows one');
create or replace function app.sell_list_paid(p_tenant uuid) returns boolean language sql stable as $$ select true $$;
select is(pg_temp.at('a_owner', format($q$select public.employee_create(%L, %L, 'sales', 'Priya') ->> 'status'$q$, tests.tid('a'), tests.rid('e7'))), 'draft', 'F2: copies do not use up the places of the role type');

-- G. changing and removing
select is(pg_temp.at('a_owner', format($q$select public.employee_copy_update(%L, %L, 'Kiran', 'female', '{"te":"te-ramya"}', null, '{}', '{}')::text$q$, tests.tid('a'), tests.rid('k1')))::jsonb -> 'voices', '{"te":"te-ramya"}'::jsonb, 'G1: name, voice and job are changed together');
select is(pg_temp.line('+00100000002') -> 'copy' ->> 'voice_gender', 'female', 'G2: the next call has them');
select is(pg_temp.at('a_owner', format($q$select public.employee_copy_update(%L, %L, 'X', 'female', '{}', null, '{}', '{}')::text$q$, tests.tid('a'), pg_temp.main())), 'ERR:23503', 'G3: the main assistant is never changed here');
select is(pg_temp.at('a_sales', format($q$select public.employee_copy_update(%L, %L, 'X', 'female', '{}', null, '{}', '{}')::text$q$, tests.tid('a'), tests.rid('k1'))), 'ERR:42501', 'G4: nor by Sales');
select pg_temp.at('a_owner', format('select public.employee_status_set(%L, %L, ''archived'')::text', tests.tid('a'), tests.rid('k1')));
select is(pg_temp.line('+00100000002') ->> 'name', 'Vijaya', 'G5: removed: the main assistant answers its number');
select is((select ai_employee_id::text from public.phone_numbers where id = tests.rid('n2')), null, 'G6: which is free again');
select is(pg_temp.make('a_owner', 'k3', 'Kiran')::jsonb ->> 'name', 'Kiran', 'G7: and so is the name');
select * from finish();
rollback;
