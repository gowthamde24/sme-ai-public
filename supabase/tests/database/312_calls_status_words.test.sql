-- The call status words (migration 20261231995000): "cut_short" needs every sign of it, "asked_person" is not "transferred", marking a call handled changes no status, and the list, the filter and the
-- counts say the same. Same rule as services/ai-api/app/telephony/call_words.py.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.open_gate('a');

create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;

insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, simulated, state, purpose, created_at, answered_at, ended_at, duration_s, category, outcome, end_reason, handled_at, handled_by, transcript) values
  -- cut: answered, 1 s, only the assistant spoke, no result
  (tests.rid('s1'), tests.tid('a'), 'outbound', 'voicelink', true, false, 'completed', 'visit_reminder', now() - interval '5 hours', now() - interval '5 hours', now() - interval '5 hours' + interval '1 second', 1, null, 'unclear', 'caller_hung_up', null, null, '[{"who":"assistant","text":"hello","t":0.2}]'),
  -- the same, but the caller said a word: completed
  (tests.rid('s2'), tests.tid('a'), 'outbound', 'voicelink', true, false, 'completed', 'visit_reminder', now() - interval '4 hours', now() - interval '4 hours', now() - interval '4 hours' + interval '3 seconds', 3, null, 'unclear', 'caller_hung_up', null, null, '[{"who":"caller","text":"yes","t":1.0}]'),
  -- ten seconds: completed
  (tests.rid('s3'), tests.tid('a'), 'outbound', 'voicelink', true, false, 'completed', 'visit_reminder', now() - interval '3 hours', now() - interval '3 hours', now() - interval '3 hours' + interval '10 seconds', 10, null, 'unclear', 'caller_hung_up', null, null, '[]'),
  -- asked for a person, not yet and already dealt with
  (tests.rid('s4'), tests.tid('a'), 'inbound', 'voicelink', true, false, 'completed', 'inbound', now() - interval '2 hours', now() - interval '2 hours', now() - interval '2 hours' + interval '5 seconds', 5, null, 'unclear', 'handover', null, null, '[]'),
  (tests.rid('s5'), tests.tid('a'), 'inbound', 'voicelink', true, false, 'completed', 'inbound', now() - interval '1 hour', now() - interval '1 hour', now() - interval '1 hour' + interval '60 seconds', 60, null, 'unclear', 'handover', now(), tests.uid('a_owner'), '[]'),
  -- an ordinary call marked handled stays completed
  (tests.rid('s6'), tests.tid('a'), 'inbound', 'voicelink', true, false, 'completed', 'inbound', now() - interval '30 minutes', now() - interval '30 minutes', now() - interval '29 minutes', 60, 'interested', 'positive', 'goodbye', now(), tests.uid('a_owner'), '[]');

select is(pg_temp.sc('a_owner', format($q$select public.phone_calls_counts(%L)->'statuses'->>'cut_short'$q$, tests.tid('a'))), '1', 'S1 one call ended early');
select is(pg_temp.sc('a_owner', format($q$select public.phone_calls_counts(%L)->'statuses'->>'asked_person'$q$, tests.tid('a'))), '2', 'S2 two asked for a person');
select is(pg_temp.sc('a_owner', format($q$select public.phone_calls_counts(%L)->'statuses'->>'completed'$q$, tests.tid('a'))), '3', 'S3 three completed, the handled one among them');
select is(pg_temp.sc('a_owner', format($q$select public.phone_calls_counts(%L)->'statuses'->>'transferred'$q$, tests.tid('a'))), '0', 'S4 nothing is transferred');
select is(pg_temp.sc('a_owner', format($q$select jsonb_array_length(public.phone_calls_list(%L, 'all', 50, null, 'all', 'cut_short'))::text$q$, tests.tid('a'))), '1', 'S5 the list filters by cut_short');
select is(pg_temp.sc('a_owner', format($q$select jsonb_array_length(public.phone_calls_list(%L, 'all', 50, null, 'all', 'asked_person'))::text$q$, tests.tid('a'))), '2', 'S6 and by asked_person');
select is(pg_temp.sc('a_owner', format($q$select jsonb_array_length(public.phone_calls_list(%L, 'all', 50, null, 'all', 'transferred'))::text$q$, tests.tid('a'))), '0', 'S7 the old word is still accepted and finds nothing');
select is(pg_temp.sc('a_owner', format($q$select string_agg(x->>'caller_spoke', ',' order by x->>'created_at') from jsonb_array_elements(public.phone_calls_list(%L)) x$q$, tests.tid('a'))), 'false,true,false,false,false,false', 'S8 each row says whether the caller spoke, without the words');
select is(pg_temp.sc('a_owner', format($q$select count(*)::text from jsonb_array_elements(public.phone_calls_list(%L)) x where x ? 'transcript'$q$, tests.tid('a'))), '0', 'S9 the list still carries no transcript');

select * from finish();
rollback;
