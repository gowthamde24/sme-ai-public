-- QUALIFICATION (migrations 20261231997920 to 20261231997922; docs/contracts/qualification.md): a job's own questions and the rule's result.
--   A grants   B the closed form (app.qualification_ok)   C who may save the questions of a job   D the answers and the result on a call (written while it is on, never after)
--   E where the result is shown (the call, the timeline, the webhook, the performance summary)   F erasure and the audit log
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select app.operator_register_scheduler('x6@test.local');

create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.j(p_json text, p_key text) returns text language sql as $$ select case when p_json like 'ERR:%' then p_json else (p_json::jsonb) ->> p_key end $$;

-- ============================================================================ A. grants
select is((select count(*) from pg_proc p where p.pronamespace = 'public'::regnamespace
            and p.proname in ('job_meta_set_qualification', 'phone_qualification_for_call', 'phone_call_qualify')
            and p.prosecdef and p.proconfig @> array['search_path=""'] and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 3::bigint,
          'A1 the three new functions are SECURITY DEFINER, empty search_path, not for anon');
select is((select count(*) from pg_proc p where p.pronamespace = 'app'::regnamespace and p.proname in ('qualification_ok', 'qualification_item_ok')
            and (has_function_privilege('authenticated', p.oid, 'execute') or has_function_privilege('anon', p.oid, 'execute'))), 0::bigint, 'A2 the validators are not callable by a member');

-- ============================================================================ B. the closed form
select ok(app.qualification_ok('speed_to_lead', '{}'::jsonb), 'B1 nothing is a valid document');
select ok(app.qualification_ok('speed_to_lead', $j${"questions": [
  {"key": "bhk", "text": "Which size of home?", "type": "choice", "options": ["1 BHK", "2 BHK", "3 BHK"]},
  {"key": "budget", "text": "Budget in lakh?", "type": "number", "unit": "lakh", "min": 0, "max": 5000},
  {"key": "area", "text": "Which area?", "type": "text"}, {"key": "soon", "text": "Visit this week?", "type": "yesno"}],
  "rule": {"match": "all", "conditions": [{"question": "bhk", "op": "in", "value": ["2 BHK", "3 BHK"]}, {"question": "budget", "op": "at_least", "value": 50}, {"question": "soon", "op": "equals", "value": true}]}}$j$::jsonb),
  'B2 the real estate example is valid');
select ok(app.qualification_ok('answer_calls', '{"questions": [{"key": "a", "text": "Which area?", "type": "text"}], "rule": null}'::jsonb), 'B3 a null rule is no rule; answer_calls may ask too');
select ok(not app.qualification_ok('followups', '{"questions": [{"key": "a", "text": "Which area?", "type": "text"}]}'::jsonb), 'B4 a job that never asks may hold nothing');
select ok(app.qualification_ok('followups', '{}'::jsonb), 'B5 ... but {} is always fine');
select ok(not app.qualification_ok('speed_to_lead', null), 'B6 null is not a document');
select ok(not app.qualification_ok('speed_to_lead', '[]'::jsonb), 'B7 nor an array');
select ok(not app.qualification_ok('speed_to_lead', '{"questions": [], "other": 1}'::jsonb), 'B8 an unknown key');
select ok(not app.qualification_ok('speed_to_lead', (select jsonb_build_object('questions', jsonb_agg(jsonb_build_object('key', 'q' || g, 'text', 'Question number ' || g, 'type', 'text'))) from generate_series(1, 9) g)), 'B9 nine questions');
select ok(not app.qualification_ok('speed_to_lead', '{"questions": [{"key": "a", "text": "Which area?", "type": "text"}, {"key": "a", "text": "Which road?", "type": "text"}]}'::jsonb), 'B10 a key twice');
select ok(not app.qualification_ok('speed_to_lead', '{"questions": [{"key": "A b", "text": "Which area?", "type": "text"}]}'::jsonb), 'B11 a plain key only');
select ok(not app.qualification_ok('speed_to_lead', '{"questions": [{"key": "a", "text": "Which area?", "type": "date"}]}'::jsonb), 'B12 a closed list of types');
select ok(not app.qualification_ok('speed_to_lead', '{"questions": [{"key": "a", "text": "Which size?", "type": "choice", "options": ["only one"]}]}'::jsonb), 'B13 a choice has at least two options');
select ok(not app.qualification_ok('speed_to_lead', '{"questions": [{"key": "a", "text": "Which size?", "type": "choice", "options": ["A", "a"]}]}'::jsonb), 'B14 ... different ones');
select ok(not app.qualification_ok('speed_to_lead', '{"questions": [{"key": "a", "text": "Which area?", "type": "text", "options": ["x", "y"]}]}'::jsonb), 'B15 only a choice has options');
select ok(not app.qualification_ok('speed_to_lead', '{"questions": [{"key": "a", "text": "Budget?", "type": "number", "min": 10, "max": 5}]}'::jsonb), 'B16 minimum above maximum');
select ok(not app.qualification_ok('speed_to_lead', '{"questions": [{"key": "a", "text": "Which area?", "type": "text", "unit": "lakh"}]}'::jsonb), 'B17 only a number has a unit');
select ok(not app.qualification_ok('speed_to_lead', '{"questions": [{"key": "a", "text": "x", "type": "text"}]}'::jsonb), 'B18 a question of one letter');
select ok(not app.qualification_ok('speed_to_lead', '{"questions": [{"key": "a", "text": "Which area?", "type": "text"}], "rule": {"match": "all", "conditions": [{"question": "zz", "op": "equals", "value": "x"}]}}'::jsonb), 'B19 the rule names a question that is not there');
select ok(not app.qualification_ok('speed_to_lead', '{"questions": [{"key": "a", "text": "Which area?", "type": "text"}], "rule": {"match": "all", "conditions": [{"question": "a", "op": "at_least", "value": 5}]}}'::jsonb), 'B20 at_least needs a number question');
select ok(not app.qualification_ok('speed_to_lead', '{"questions": [{"key": "a", "text": "Budget?", "type": "number"}], "rule": {"match": "all", "conditions": [{"question": "a", "op": "at_least", "value": "5"}]}}'::jsonb), 'B21 ... and a number');
select ok(not app.qualification_ok('speed_to_lead', '{"questions": [{"key": "a", "text": "Which size?", "type": "choice", "options": ["A1", "B1"]}], "rule": {"match": "any", "conditions": [{"question": "a", "op": "equals", "value": "C1"}]}}'::jsonb), 'B22 a choice is compared with its own options');
select ok(not app.qualification_ok('speed_to_lead', '{"questions": [{"key": "a", "text": "Visit soon?", "type": "yesno"}], "rule": {"match": "any", "conditions": [{"question": "a", "op": "in", "value": [true]}]}}'::jsonb), 'B23 yes/no is compared with equals');
select ok(not app.qualification_ok('speed_to_lead', '{"questions": [{"key": "a", "text": "Which area?", "type": "text"}], "rule": {"match": "some", "conditions": [{"question": "a", "op": "equals", "value": "x"}]}}'::jsonb), 'B24 match is all or any');
select ok(not app.qualification_ok('speed_to_lead', '{"questions": [{"key": "a", "text": "Which area?", "type": "text"}], "rule": {"match": "all", "conditions": []}}'::jsonb), 'B25 a rule has a condition');

-- ============================================================================ C. who may save the questions of a job
create temp table t_job as select pg_temp.j(pg_temp.sc('a_owner', format($q$select public.job_meta_ensure(%L, 'speed_to_lead')::text$q$, tests.tid('a'))), 'id') as id;
create temp table t_doc as select $j${"questions": [{"key": "bhk", "text": "Which size of home?", "type": "choice", "options": ["2 BHK", "3 BHK"]}, {"key": "budget", "text": "Budget in lakh?", "type": "number"}],
  "rule": {"match": "all", "conditions": [{"question": "bhk", "op": "equals", "value": "3 BHK"}, {"question": "budget", "op": "at_least", "value": 50}]}}$j$ as doc;
select is((select qualification from public.jobs_meta where id = (select id::uuid from t_job)), '{}'::jsonb, 'C1 a job starts with no questions');
select is(pg_temp.j(pg_temp.sc('a_owner', format($q$select public.job_meta_set_qualification(%L, %L, %L::jsonb)::text$q$, tests.tid('a'), (select id from t_job), (select doc from t_doc))), 'id'), (select id from t_job), 'C2 the Owner saves the questions and the rule');
select is((select qualification -> 'rule' ->> 'match' from public.jobs_meta where id = (select id::uuid from t_job)), 'all', 'C3 they are kept');
select is(pg_temp.sc('a_owner', format($q$select (public.job_meta_list(%L) -> 0 -> 'qualification' -> 'questions' -> 0 ->> 'key')$q$, tests.tid('a'))), 'bhk', 'C4 the job as the API reads it carries them');
select is(pg_temp.j(pg_temp.sc('a_admin', format($q$select public.job_meta_set_qualification(%L, %L, %L::jsonb)::text$q$, tests.tid('a'), (select id from t_job), (select doc from t_doc))), 'kind'), 'speed_to_lead', 'C5 an Admin does too');
select is(pg_temp.sc('a_sales', format($q$select public.job_meta_set_qualification(%L, %L, '{}'::jsonb)::text$q$, tests.tid('a'), (select id from t_job))), 'ERR:42501', 'C6 Sales cannot');
select is(pg_temp.sc('a_viewer', format($q$select public.job_meta_set_qualification(%L, %L, '{}'::jsonb)::text$q$, tests.tid('a'), (select id from t_job))), 'ERR:42501', 'C7 a Viewer cannot');
select is(pg_temp.sc('b_owner', format($q$select public.job_meta_set_qualification(%L, %L, '{}'::jsonb)::text$q$, tests.tid('a'), (select id from t_job))), 'ERR:42501', 'C8 another business''s Owner cannot');
select is(pg_temp.sc('b_owner', format($q$select public.job_meta_set_qualification(%L, %L, '{}'::jsonb)::text$q$, tests.tid('b'), (select id from t_job))), 'ERR:23503', 'C9 nor reach it through their own business');
select is(pg_temp.sc('anon', format($q$select public.job_meta_set_qualification(%L, %L, '{}'::jsonb)::text$q$, tests.tid('a'), (select id from t_job))), 'ERR:42501', 'C10 anon is nobody');
select is(pg_temp.sc('a_owner', format($q$select public.job_meta_set_qualification(%L, %L, '{"questions": [{"key": "a", "text": "x", "type": "text"}]}'::jsonb)::text$q$, tests.tid('a'), (select id from t_job))), 'ERR:22023', 'C11 a document outside the closed form is refused');
select is(pg_temp.sc('a_owner', format($q$select public.job_meta_set_qualification(%L, %L, null)::text$q$, tests.tid('a'), (select id from t_job))), 'ERR:22023', 'C12 null is not a document (clearing is {})');
select is((select qualification -> 'rule' ->> 'match' from public.jobs_meta where id = (select id::uuid from t_job)), 'all', 'C13 a refused save leaves the old one');
create temp table t_job2 as select pg_temp.j(pg_temp.sc('a_owner', format($q$select public.job_meta_ensure(%L, 'followups')::text$q$, tests.tid('a'))), 'id') as id;
select is(pg_temp.sc('a_owner', format($q$select public.job_meta_set_qualification(%L, %L, %L::jsonb)::text$q$, tests.tid('a'), (select id from t_job2), (select doc from t_doc))), 'ERR:22023', 'C14 follow-ups never ask on a call');
select throws_ok(format($q$update public.jobs_meta set qualification = '{"questions": 5}'::jsonb where id = %L$q$, (select id from t_job)), '23514', null, 'C15 even the table refuses a document outside the closed form');
select is(tests.outcome_as(tests.uid('a_owner'), $q$update public.jobs_meta set qualification = '{}'::jsonb$q$), '42501', 'C16 nobody writes the table directly');
select is(pg_temp.sc('a_owner', format($q$select public.phone_qualification_for_call(%L, 'speed_to_lead')::text$q$, tests.tid('a'))), 'ERR:42501', 'C17 only the phone server reads the questions for a call');
select is(pg_temp.j(pg_temp.sc('x6', format($q$select public.phone_qualification_for_call(%L, 'speed_to_lead')::text$q$, tests.tid('a'))), 'rule'), '{"match": "all", "conditions": [{"op": "equals", "value": "3 BHK", "question": "bhk"}, {"op": "at_least", "value": 50, "question": "budget"}]}', 'C18 the phone server reads them');
select is(pg_temp.sc('x6', format($q$select public.phone_qualification_for_call(%L, 'followups')::text$q$, tests.tid('a'))), null, 'C19 a job that never asks gives nothing');
select is(pg_temp.sc('x6', format($q$select public.phone_qualification_for_call(%L, 'answer_calls')::text$q$, tests.tid('a'))), null, 'C20 a job with no questions gives nothing');

-- ============================================================================ D. a call: the answers and the result are written (by the phone server only) while it is on
create temp table t_call as select pg_temp.j(pg_temp.sc('a_owner', format($q$select public.phone_call_begin(%L, 'outbound', 'sandbox', true, %L, 'sales_followup', 'te', null, true)::text$q$, tests.tid('a'), tests.rid('a_contact'))), 'id') as id;
select pg_temp.sc('a_owner', format($q$select public.phone_call_update(%L, %L, 'ringing', 'CA123456')::text$q$, tests.tid('a'), (select id from t_call)));
select pg_temp.sc('a_owner', format($q$select public.phone_call_update(%L, %L, 'in_progress')::text$q$, tests.tid('a'), (select id from t_call)));
select is(pg_temp.sc('a_sales', format($q$select public.phone_call_qualify(%L, %L, '{"bhk": "3 BHK"}'::jsonb, 'qualified')::text$q$, tests.tid('a'), (select id from t_call))), 'ERR:42501', 'D1 Sales cannot set a result: it is the code''s, never a person''s');
select is(pg_temp.sc('a_owner', format($q$select public.phone_call_qualify(%L, %L, '{"bhk": "3 BHK"}'::jsonb, 'qualified')::text$q$, tests.tid('a'), (select id from t_call))), 'ERR:42501', 'D1b nor can the Owner');
select is(pg_temp.sc('a_admin', format($q$select public.phone_call_qualify(%L, %L, null, 'qualified')::text$q$, tests.tid('a'), (select id from t_call))), 'ERR:42501', 'D1c nor an Admin');
select is((select qualification from public.phone_calls where id = (select id::uuid from t_call)), null, 'D1d and nothing was written');

-- THE OLD SHAPE: the API that is live while 997922 is applied refuses a key it does not know, so with no result yet every answer has exactly the keys it had before
select is((select array_agg(k order by k collate "C") from jsonb_object_keys(app.outcome_json(null::public.outcomes)) k),
          array['ai_category', 'ai_outcome', 'callback_at', 'captured', 'category', 'contact_id', 'corrected', 'corrected_at', 'id', 'kind', 'lead_id', 'occurred_at', 'outcome', 'reason', 'recorded_at', 'recorded_by', 'source_id'],
          'D1e an outcome without a result has the keys it had before');
select is((select array_agg(k order by k collate "C") from jsonb_object_keys(pg_temp.sc('a_owner', format($q$select public.performance_summary(%L, 30, true)::text$q$, tests.tid('a')))::jsonb -> 'calls') k),
          array['answer_rate', 'answered', 'callbacks', 'qualified', 'qualified_rate', 'total'], 'D1f the performance numbers of a business with no result have the keys they had before');
select ok(not ((app.webhook_data('call.completed', 'phone_call', (select id::uuid from t_call), tests.tid('a'), false) -> 'call') ?| array['answers', 'qualification']), 'D1g the webhook of a call with no answers has neither key');
select is(pg_temp.sc('x6', format($q$select public.phone_call_qualify(%L, %L, '{"bhk": "3 BHK"}'::jsonb, 'qualified', %L::jsonb)::text$q$, tests.tid('a'), (select id from t_call),
          '[{"key": "bhk", "text": "Which size of home?", "type": "choice", "value": "3 BHK"}]'))::text like 'ERR:%', false, 'D2 the phone server writes the answers, the result and the snapshot of the questions while the call is on');
select is((select qualification from public.phone_calls where id = (select id::uuid from t_call)), 'qualified', 'D3 the result is on the call');
select is((select answers from public.phone_calls where id = (select id::uuid from t_call)), '{"bhk": "3 BHK"}'::jsonb, 'D4 and the answers');
select is((select answers_labelled -> 0 ->> 'text' from public.phone_calls where id = (select id::uuid from t_call)), 'Which size of home?', 'D4b and the question words as they were on this call');
select pg_temp.sc('a_owner', format($q$select public.job_meta_set_qualification(%L, %L, '{"questions": [{"key": "bhk", "text": "How many bedrooms do you want?", "type": "text"}]}'::jsonb)::text$q$, tests.tid('a'), (select id from t_job)));
select is((select answers_labelled -> 0 ->> 'text' from public.phone_calls where id = (select id::uuid from t_call)), 'Which size of home?', 'D4c the owner edits the job''s questions: the snapshot of the call does not move');
select is(pg_temp.j(pg_temp.sc('a_owner', format($q$select public.phone_call_get(%L, %L)::text$q$, tests.tid('a'), (select id from t_call))), 'answers_labelled')::jsonb -> 0 ->> 'text', 'Which size of home?', 'D4d the call carries it');
select is(pg_temp.sc('a_owner', format($q$select public.phone_call_qualify(%L, %L, null, null, '[]'::jsonb)::text$q$, tests.tid('a'), (select id from t_call))), 'ERR:42501', 'D4e only the phone server writes the snapshot');
select pg_temp.sc('x6', format($q$select public.phone_call_qualify(%L, %L, '{"bhk": "2 BHK", "budget": 60}'::jsonb, 'rejected')::text$q$, tests.tid('a'), (select id from t_call)));
select is((select qualification from public.phone_calls where id = (select id::uuid from t_call)), 'qualified', 'D5 written once: a second write keeps the first result');
select is(pg_temp.sc('a_viewer', format($q$select public.phone_call_qualify(%L, %L, null, 'qualified')::text$q$, tests.tid('a'), (select id from t_call))), 'ERR:42501', 'D6 a Viewer cannot');
select is(pg_temp.sc('b_owner', format($q$select public.phone_call_qualify(%L, %L, null, 'qualified')::text$q$, tests.tid('b'), (select id from t_call))), 'ERR:42501', 'D7 another business''s Owner cannot either');
select is(pg_temp.sc('x6', format($q$select public.phone_call_qualify(%L, %L, null, 'qualified')::text$q$, tests.tid('b'), (select id from t_call))), 'ERR:23503', 'D7b the phone server cannot reach a call through another workspace');
select is(pg_temp.sc('x6', format($q$select public.phone_call_qualify(%L, %L, null, 'maybe')::text$q$, tests.tid('a'), (select id from t_call))), 'ERR:22023', 'D8 a word outside the three is refused');
select is(pg_temp.sc('x6', format($q$select public.phone_call_qualify(%L, %L, '{"Bad Key": 1}'::jsonb, null)::text$q$, tests.tid('a'), (select id from t_call))), 'ERR:22023', 'D9 an answer under a key that is not plain is refused');
select is(pg_temp.sc('x6', format($q$select public.phone_call_qualify(%L, %L, '{"bhk": {"x": 1}}'::jsonb, null)::text$q$, tests.tid('a'), (select id from t_call))), 'ERR:22023', 'D10 an answer is a word, a number or yes/no');
select is(pg_temp.sc('x6', format($q$select public.phone_call_qualify(%L, %L, '[1]'::jsonb, null)::text$q$, tests.tid('a'), (select id from t_call))), 'ERR:22023', 'D11 answers are an object');
select is(pg_temp.sc('x6', format($q$select public.phone_call_qualify(%L, %L, null, null, '[{"key": "Bad", "text": "Which area?", "type": "text", "value": "x"}]'::jsonb)::text$q$, tests.tid('a'), (select id from t_call))), 'ERR:22023', 'D11b a snapshot with a key that is not plain is refused');
select is(pg_temp.sc('x6', format($q$select public.phone_call_qualify(%L, %L, null, null, '[{"key": "area", "text": "Which area?", "type": "date", "value": "x"}]'::jsonb)::text$q$, tests.tid('a'), (select id from t_call))), 'ERR:22023', 'D11c ... nor a type outside the four');
select is(pg_temp.sc('x6', format($q$select public.phone_call_qualify(%L, %L, null, null, '[{"key": "area", "text": "Which area?", "type": "text"}]'::jsonb)::text$q$, tests.tid('a'), (select id from t_call))), 'ERR:22023', 'D11d ... nor an entry with no value');
select is(pg_temp.sc('x6', format($q$select public.phone_call_qualify(%L, %L, null, null, '{"a": 1}'::jsonb)::text$q$, tests.tid('a'), (select id from t_call))), 'ERR:22023', 'D11e ... nor an object instead of a list');
select pg_temp.sc('a_owner', format($q$select public.phone_call_finish(%L, %L, 'completed', 'goodbye', 'positive', 'interested', null, '{"area": "Gachibowli"}'::jsonb, 'Wants a 3 BHK.', '[{"who":"assistant","text":"Hello"},{"who":"caller","text":"Yes"}]'::jsonb, 100)::text$q$, tests.tid('a'), (select id from t_call)));
select is(pg_temp.sc('x6', format($q$select public.phone_call_qualify(%L, %L, null, 'unclear')::text$q$, tests.tid('a'), (select id from t_call))), 'ERR:SM961', 'D12 a finished call is not qualified or changed again (even by the phone server)');
select is((select qualification from public.phone_calls where id = (select id::uuid from t_call)), 'qualified', 'D13 the finished call kept what was written while it was on');
select throws_ok(format($q$update public.phone_calls set qualification = 'rejected' where id = %L$q$, (select id from t_call)), 'SM961', null, 'D14 and it never moves');

-- ============================================================================ E. where it is shown
select is(pg_temp.j(pg_temp.sc('a_owner', format($q$select public.phone_call_get(%L, %L)::text$q$, tests.tid('a'), (select id from t_call))), 'qualification'), 'qualified', 'E1 the call carries the result');
select is(pg_temp.sc('a_sales', format($q$select (public.phone_call_get(%L, %L) -> 'answers' ->> 'bhk')$q$, tests.tid('a'), (select id from t_call))), '3 BHK', 'E2 and the answers (Sales read the call)');
select is(pg_temp.sc('a_owner', format($q$select (public.phone_calls_list(%L, 'finished') -> 0 ->> 'qualification')$q$, tests.tid('a'))), 'qualified', 'E3 the Calls list has it');
select is(app.webhook_data('call.completed', 'phone_call', (select id::uuid from t_call), tests.tid('a'), false) -> 'call' ->> 'qualification', 'qualified', 'E4 the call.completed webhook carries the result');
select is(app.webhook_data('call.completed', 'phone_call', (select id::uuid from t_call), tests.tid('a'), false) -> 'call' -> 'answers' ->> 'bhk', '3 BHK', 'E5 ... and the answers');
select is((app.webhook_data('call.completed', 'phone_call', (select id::uuid from t_call), tests.tid('a'), false) -> 'call') ? 'transcript', true, 'E6 the existing keys are all still there (the transcript key, null while not opted in)');
select is((app.webhook_data('call.completed', 'phone_call', (select id::uuid from t_call), tests.tid('a'), false) -> 'call' -> 'transcript'), 'null'::jsonb, 'E7 ... and still null');
-- the customer timeline and the performance summary, over a small set of calls
create temp table t_calls as select g as n, pg_temp.j(pg_temp.sc('a_owner', format($q$select public.phone_call_begin(%L, 'outbound', 'sandbox', true, %L, 'sales_followup', 'te', null, true)::text$q$, tests.tid('a'), tests.rid('a_contact'))), 'id') as id from generate_series(1, 3) g;
select pg_temp.sc('a_owner', format($q$select public.phone_call_update(%L, %L, 'in_progress')::text$q$, tests.tid('a'), id)) from t_calls;
-- call 1: interested, no rule (today's definition: qualified); call 2: interested but the rule said rejected; call 3: not interested but the rule said qualified
select pg_temp.sc('x6', format($q$select public.phone_call_qualify(%L, %L, '{"bhk": "2 BHK"}'::jsonb, %s)::text$q$, tests.tid('a'), id, case n when 2 then '''rejected''' when 3 then '''qualified''' else 'null' end)) from t_calls where n in (2, 3);
select pg_temp.sc('a_owner', format($q$select public.phone_call_finish(%L, %L, 'completed', 'goodbye', %L, %L, null, null, 'x', null, 10)::text$q$, tests.tid('a'), id, case n when 3 then 'negative' else 'positive' end, case n when 3 then 'not_interested' else 'interested' end)) from t_calls;
select is(pg_temp.sc('a_owner', format($q$select (public.performance_summary(%L, 30, true) -> 'calls' ->> 'qualified')$q$, tests.tid('a'))), '3', 'E9 qualified: the first call by the category, the second NOT (the rule said rejected), the third by the rule, and the first call of the file by its rule');
select is(pg_temp.sc('a_owner', format($q$select (public.performance_summary(%L, 30, true) -> 'calls' -> 'qualification')::text$q$, tests.tid('a'))), '{"unclear": 0, "rejected": 1, "qualified": 2}', 'E10 the answered calls by the rule (additive)');
select is(pg_temp.sc('a_owner', format($q$select (public.performance_summary(%L, 30, true) -> 'funnel' ->> 'qualified')$q$, tests.tid('a'))), '1', 'E11 the funnel counts leads: this lead has a qualified call');
select is(pg_temp.sc('a_sales', format($q$select (public.performance_summary(%L, 30, true) -> 'calls' ->> 'answered')$q$, tests.tid('a'))), '4', 'E12 the other numbers are what they were (Sales read it)');
select is((select (e -> 'detail' ->> 'qualification') from jsonb_array_elements(pg_temp.sc('a_owner', format($q$select public.customer_timeline(%L, %L)::text$q$, tests.tid('a'), (select lead_id from public.phone_calls where id = (select id::uuid from t_call))))::jsonb) e
            where e ->> 'kind' = 'call' and e -> 'target' ->> 'id' = (select id from t_call)), 'qualified', 'E13 the customer timeline''s call line carries the result');

-- ============================================================================ F. erasure and the audit log
select is((select count(*)::int from erasure.registry where table_name = 'phone_calls' and column_name in ('answers', 'answers_labelled')), 4, 'F1 the answers and their snapshot are in the erasure registry (workspace and person)');
select is((select count(*)::int from public.audit_events where tenant_id = tests.tid('a') and entity_type = 'phone_call' and (coalesce(old_values, '{}'::jsonb) || coalesce(new_values, '{}'::jsonb))::text like '%3 BHK%'), 0, 'F2 the audit log holds no answer');
select * from finish();
rollback;
