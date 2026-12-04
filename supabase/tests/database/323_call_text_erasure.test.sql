-- Migration 20261231996300: a person's erasure reaches what was SAID on their calls.
--   * the calls linked to the person (contact_id): transcript, summary, captured answers and corrections are erased whole
--   * an incoming call whose KEPT call-back number is the person's: erased whole
--   * any other call that contains their e-mail or phone AS WRITTEN: the identifier is replaced inside the text (the rest of the call stays)
--   * a call that only mentions their NAME is not touched and is listed for review (the id, no word)
--   * another person's call, another workspace's call: untouched
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.er_plant('a');
select tests.er_plant('b');
-- calls of workspace a (the helper already planted one linked call per workspace)
insert into public.phone_calls (id, tenant_id, direction, provider, state, contact_id, captured, summary, transcript) values
  (tests.rid('a_t_linked'), tests.tid('a'), 'outbound', 'sandbox', 'queued', tests.rid('a_contact'), '{"name": "Zed"}'::jsonb, 'Zed asked about silk', '[{"who": "caller", "text": "Zed here", "text_en": "Zed here"}]'::jsonb),
  (tests.rid('a_t_number'), tests.tid('a'), 'inbound', 'sandbox', 'queued', null, null, null, '[{"who": "caller", "text": "call me back please"}]'::jsonb),
  (tests.rid('a_t_spoken'), tests.tid('a'), 'inbound', 'sandbox', 'queued', null, '{"phone": "98765 43210"}'::jsonb, null,
     '[{"who": "caller", "text": "my number is 98765 43210 and mail zed.qxjv@canary.test", "text_en": "my number is 98765 43210"}, {"who": "assistant", "text": "thank you, we will call"}]'::jsonb),
  (tests.rid('a_t_name'), tests.tid('a'), 'inbound', 'sandbox', 'queued', null, null, null, '[{"who": "caller", "text": "I am Zed Qxjv from the market"}]'::jsonb),
  (tests.rid('a_t_other'), tests.tid('a'), 'inbound', 'sandbox', 'queued', null, null, null, '[{"who": "caller", "text": "a different person with a different number 90000 00009"}]'::jsonb);
insert into public.call_back_numbers (tenant_id, call_id, caller_phone) values (tests.tid('a'), tests.rid('a_t_number'), '+919876543210');
create temp table pre as select
  (select md5(x::text) from public.phone_calls x where x.id = tests.rid('a_t_other')) as other_digest,
  (select md5(x::text) from public.phone_calls x where x.id = tests.rid('b_er_call')) as b_digest;

select tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_contact_keys(%L, jsonb_build_object('version', 1, 'email', %L, 'phone', %L))$q$, tests.rid('a_contact'), md5('k1') || md5('k2'), md5('k3') || md5('k4')));
select tests.scalar_as(tests.uid('a_owner'), format('select public.request_erasure(%L, %L, ''contact'', %L)', tests.rid('c1'), tests.tid('a'), tests.rid('a_contact')));
create temp table res as select tests.scalar_as(tests.uid('a_owner'), format('select public.execute_erasure(%L, false)', tests.rid('c1')))::jsonb as r;
select is((select r ->> 'status' from res), 'executed', 'W0 the Owner erased the contact');

select results_eq(format($$select transcript is null, summary, captured is null, summary_corrected, captured_corrected is null from public.phone_calls where id = %L$$, tests.rid('a_er_call')),
  $$values (true, 'erased:1'::text, true, 'erased:1'::text, true)$$, 'W1 the call linked to the person (planted by the helper): transcript gone, summary and correction tombstoned, answers gone');
select results_eq(format($$select transcript is null, summary, captured is null from public.phone_calls where id = %L$$, tests.rid('a_t_linked')),
  $$values (true, 'erased:1'::text, true)$$, 'W2 ... and the other linked call');
select results_eq(format($$select transcript is null from public.phone_calls where id = %L$$, tests.rid('a_t_number')), $$values (true)$$, 'W3 an incoming call whose kept call-back number is the person''s: erased whole');
select is((select transcript -> 0 ->> 'text' from public.phone_calls where id = tests.rid('a_t_spoken')), 'my number is erased-1 and mail erased-1', 'W4 a call that holds the number and the e-mail as WRITTEN: replaced inside the text');
select is((select transcript -> 0 ->> 'text_en' from public.phone_calls where id = tests.rid('a_t_spoken')), 'my number is erased-1', 'W5 ... also in the English line');
select is((select transcript -> 1 ->> 'text' from public.phone_calls where id = tests.rid('a_t_spoken')), 'thank you, we will call', 'W6 ... the rest of the call stays');
select is((select captured ->> 'phone' from public.phone_calls where id = tests.rid('a_t_spoken')), 'erased-1', 'W7 ... and the captured answer');
select is((select transcript -> 0 ->> 'text' from public.phone_calls where id = tests.rid('a_t_name')), 'I am Zed Qxjv from the market', 'W8 a call that only mentions the NAME is not touched');
select ok((select r -> 'review' from res) @> jsonb_build_array(jsonb_build_object('table', 'phone_calls', 'column', 'transcript', 'id', tests.rid('a_t_name'))), 'W9 ... it is listed for review (table, column, id)');
select is((select md5(x::text) from public.phone_calls x where x.id = tests.rid('a_t_other')), (select other_digest from pre), 'W10 another person''s call is untouched');
select is((select md5(x::text) from public.phone_calls x where x.id = tests.rid('b_er_call')), (select b_digest from pre), 'W11 another workspace''s call is untouched');
select is((select count(*)::int from public.phone_calls where tenant_id = tests.tid('a')), 6, 'W12 no call was deleted (calls are never deleted)');
select is(app.phone_call_text('[{"text": "ab", "text_en": "cd"}, {"text": "ef"}]'::jsonb), 'ab cd ef ', 'W13 the words of a call as one text');
select is(app.phone_call_text(null), '', 'W14 no transcript: no words');
select * from finish();
rollback;
