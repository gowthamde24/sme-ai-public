-- The AI mention in a call's opening line (migration 20261231993000): ON for everyone, a stored "off" without the current promise becomes ON, "off" only with a current accepted promise that the
-- database itself writes (the Owner, with the second factor where it is on), and WhatsApp keeps its AI line whatever the setting says.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.open_gate('a');
select tests.open_gate('b');

create function pg_temp.q(p_user text, p_sql text, p_aal text default 'aal2', p_t text default 'a') returns text language plpgsql as $$
begin
  perform tests.as_aal(p_aal);
  return tests.scalar_as(tests.uid(p_user), format(p_sql, tests.tid(p_t)));
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.doc(p_t text) returns jsonb language sql as $$ select t.doc from public.talk_training t where t.tenant_id = tests.tid(p_t) $$;

-- ---- A. rows stored "off" before this migration's reset (written as the old code stored them) ---------------------------------------------------------
insert into public.talk_training (tenant_id, doc, updated_by) values
  (tests.tid('a'), '{"tone": "friendly", "say_ai_when_greeting": false, "say_ai_by_job": {"followups": "off", "offers": "on"}, "ai_off_undertaking": {"at": "2026-11-26", "by": "x", "version": "2026-11"}}', tests.uid('a_owner')),
  (tests.tid('b'), '{"say_ai_when_greeting": false}', tests.uid('b_owner'));
insert into workspace.opening_settings (workspace_id, campaign_key, mention_ai, updated_by)
  values (tests.tid('a'), '00000000-0000-0000-0000-000000000000', false, tests.uid('a_owner'))
  on conflict (workspace_id, campaign_key) do update set mention_ai = false;
select is(app.ai_mention_reset_without_promise(), 2, 'A1 both rows had an "off" with no current promise');
select ok(not app.ai_mention_off_asked(pg_temp.doc('a')) and not app.ai_mention_off_asked(pg_temp.doc('b')), 'A2 no row asks for "off" any more');
select is(pg_temp.doc('a') -> 'say_ai_by_job', '{"offers": "on"}'::jsonb, 'A3 only the "off" job words are taken out');
select is(pg_temp.doc('a') ->> 'tone', 'friendly', 'A4 nothing else of the row changes');
select is((select count(*)::int from workspace.opening_settings where mention_ai is false), 0, 'A5 the first switch is on everywhere');
select is((select column_default from information_schema.columns where table_schema = 'workspace' and table_name = 'opening_settings' and column_name = 'mention_ai'), 'true', 'A6 and on by default');
select is(app.ai_mention_reset_without_promise(), 0, 'A7 running it again changes nothing');

-- ---- B. "off" is refused without a current promise, and a caller cannot write the promise ------------------------------------------------------------
select is(pg_temp.q('a_owner', $q$select public.talk_training_save(%L, '{"say_ai_when_greeting": false}')::text$q$), 'ERR:42501', 'B1 off without a promise: refused');
select is(pg_temp.q('a_owner', $q$select public.talk_training_save(%L, '{"say_ai_by_job": {"offers": "off"}}')::text$q$), 'ERR:42501', 'B2 a job''s off too');
select is(pg_temp.q('a_owner', $q$select public.talk_training_save(%L, '{"say_ai_when_greeting": false, "ai_off_undertaking": {"at": "2026-11-30", "by": "me", "version": "ai-mention-off-2026-11-30"}}')::text$q$), 'ERR:42501', 'B3 a promise sent by the caller counts for nothing');
select is(pg_temp.q('a_owner', $q$select public.talk_training_save(%L, '{"tone": "quick", "ai_off_undertaking": {"at": "2026-11-30", "by": "me", "version": "ai-mention-off-2026-11-30"}}') -> 'doc' -> 'ai_off_undertaking' ->> 'by'$q$), 'x', 'B4 the stored one stays, whatever is sent');
select is(pg_temp.q('a_owner', $q$select public.talk_training_save(%L, '{"say_ai_when_greeting": false}')::text$q$), 'ERR:42501', 'B5 an older wording does not allow it');

-- ---- C. accepting: the Owner only, with the second factor, the current wording only ------------------------------------------------------------------
select is(pg_temp.q('a_admin', $q$select public.talk_training_accept_ai_promise(%L, 'ai-mention-off-2026-11-30', '{}')::text$q$), 'ERR:42501', 'C1 an Admin cannot accept');
select is(pg_temp.q('a_sales', $q$select public.talk_training_accept_ai_promise(%L, 'ai-mention-off-2026-11-30', '{}')::text$q$), 'ERR:42501', 'C2 nor Sales');
select is(pg_temp.q('a_owner', $q$select public.talk_training_accept_ai_promise(%L, 'ai-mention-off-2026-11-30', '{}')::text$q$, 'aal1'), 'ERR:SM306', 'C3 the second factor where it is on');
select is(pg_temp.q('a_owner', format($q$select public.talk_training_accept_ai_promise(%%L, 'ai-mention-off-2026-11-30', '{}')::text$q$), 'aal2', 'b'), 'ERR:42501', 'C4 not another workspace');
select is(pg_temp.q('a_owner', $q$select public.talk_training_accept_ai_promise(%L, '2026-11', '{}')::text$q$), 'ERR:22023', 'C5 an old version is not accepted');
select is(pg_temp.q('a_owner', $q$select public.talk_training_accept_ai_promise(%L, 'ai-mention-off-2026-11-30', '{"say_ai_when_greeting": false}')::text$q$), 'ERR:22023', 'C6 accepting does not choose');
select is(pg_temp.q('a_owner', $q$select public.talk_training_accept_ai_promise(%L, 'ai-mention-off-2026-11-30', '{}') -> 'doc' -> 'ai_off_undertaking' ->> 'version'$q$), 'ai-mention-off-2026-11-30', 'C7 accepted');
select is(pg_temp.doc('a') -> 'ai_off_undertaking' ->> 'by', tests.uid('a_owner')::text, 'C8 who: written by the database');
select ok((pg_temp.doc('a') -> 'ai_off_undertaking' ->> 'at')::timestamptz > now() - interval '1 minute', 'C9 when: written by the database');
select is(pg_temp.doc('a') ->> 'tone', 'quick', 'C10 accepting changed nothing else');
select ok(exists (select 1 from public.audit_events e where e.tenant_id = tests.tid('a') and e.action ilike '%talk_training%'), 'C11 the change is audited');

-- ---- D. with the promise: off may be chosen; on needs nothing; WhatsApp keeps its line --------------------------------------------------------------
select is(pg_temp.q('a_owner', $q$select public.talk_training_save(%L, '{"say_ai_when_greeting": false}') -> 'doc' ->> 'say_ai_when_greeting'$q$), 'false', 'D1 off, with the promise');
select is(pg_temp.q('a_admin', $q$select public.talk_training_save(%L, '{"say_ai_when_greeting": false}')::text$q$), 'ERR:42501', 'D2 an Admin still cannot save it');
select ok(app.outbox_mention_ai(tests.tid('a')) and app.outbox_mention_ai(tests.tid('a'), 'followup'), 'D3 WhatsApp keeps its AI line');
select is(app.ai_mention_reset_without_promise(), 0, 'D4 a current promise''s "off" is the Owner''s choice and stays');
select is(pg_temp.q('a_owner', $q$select public.talk_training_save(%L, '{"say_ai_when_greeting": true}') -> 'doc' ->> 'say_ai_when_greeting'$q$), 'true', 'D5 back on, nothing needed');
select is(pg_temp.q('a_owner', $q$select public.talk_training_reset(%L)::text$q$), '', 'D6 reset');
select is(pg_temp.q('a_owner', $q$select public.talk_training_save(%L, '{"say_ai_when_greeting": false}')::text$q$), 'ERR:42501', 'D7 after a reset the promise is gone: on until accepted again');

select * from finish();
rollback;
