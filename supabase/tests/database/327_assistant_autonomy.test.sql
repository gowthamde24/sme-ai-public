-- 3 Dec 2026: "What it may do on its own" = ONE setting over two stored values (docs/contracts/assistant-autonomy.md).
--   A catalog   B who may read / set (roles, second factor, other business)   C the three levels and the truthful 'custom'   D both settings in one transaction + one audit entry   E not saved, idempotent, nothing else touched
begin;
select no_plan();
select tests.seed_two_tenants();
create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.get(p_user text, p_tenant text default 'a') returns jsonb language sql as $$ select pg_temp.sc(p_user, format($q$select public.assistant_autonomy_get(%L)::text$q$, tests.tid(p_tenant)))::jsonb $$;
create function pg_temp.put(p_user text, p_level text, p_aal text default 'aal2', p_tenant text default 'a') returns text language sql as $$ select pg_temp.sc(p_user, format($q$select public.assistant_autonomy_set(%L, %L)::text$q$, tests.tid(p_tenant), p_level), p_aal) $$;

-- A
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname in ('assistant_autonomy_get', 'assistant_autonomy_set') and p.prosecdef), 2::bigint, 'A1: both functions exist, security definer');
select ok(not has_function_privilege('anon', 'public.assistant_autonomy_set(uuid, text)', 'execute') and has_function_privilege('authenticated', 'public.assistant_autonomy_set(uuid, text)', 'execute'), 'A2: only a signed-in user may call it');

-- B / C: no assistant settings row yet
select is(pg_temp.get('a_viewer'), '{"level": "ask_all", "saved": false, "auto_reply": false, "book_visits": false}'::jsonb, 'B1: every member reads it; with nothing saved it says ask_all, nothing saved');
select is(pg_temp.sc('b_owner', format($q$select public.assistant_autonomy_get(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'B2: another business reads nothing of ours');
select is(pg_temp.put('a_owner', 'routine'), '{"ok": false, "reason": "not_saved"}', 'E1: no assistant settings yet: nothing is written, the answer says not_saved');
select is((select count(*) from workspace.auto_reply where workspace_id = tests.tid('a')), 0::bigint, 'E2: ...and no auto-reply row was created');

insert into public.assistant_settings (tenant_id, assistant_name, voice_persona, main_language, auto_switch_language, allow_english_mixing, style, speed, may_answer_prices, may_book_visits, may_send_media, may_talk_dues, max_discount_percent, handover_owner_asked, handover_upset, call_days, call_from_minute, call_to_minute)
values (tests.tid('a'), 'Vijaya', 'female_warm', 'te', true, true, 'warm', 1, true, true, true, false, 5, true, true, array[1,2,3]::smallint[], 600, 1080);

-- C: the stored state decides the word: A off + B on = 'custom' (visits are booked on calls without A)
select is(pg_temp.get('a_viewer'), '{"level": "custom", "saved": true, "auto_reply": false, "book_visits": true}'::jsonb, 'C1: A off and B on matches none of the three: custom, both raw values shown');
select is(pg_temp.put('a_admin', 'ask_all'), 'ERR:42501', 'B3: an Admin cannot set it');
select is(pg_temp.put('a_sales', 'ask_all'), 'ERR:42501', 'B4: nor Sales');
select is(pg_temp.put('b_owner', 'ask_all'), 'ERR:42501', 'B5: nor another business owner');
select ok(pg_temp.put('a_owner', 'ask_all', 'aal1') like 'ERR:%', 'B6: the Owner needs the second factor');
select ok(pg_temp.put('a_owner', 'always') like 'ERR:22023', 'B7: an unknown level is refused');
select ok(pg_temp.put('a_owner', null) like 'ERR:22023', 'B8: a missing level is refused');
select is(pg_temp.get('a_viewer') ->> 'level', 'custom', 'B9: none of the refusals changed anything');

-- D: both settings, one transaction, one audit entry
select is((pg_temp.put('a_owner', 'ask_all')::jsonb) -> 'autonomy', '{"level": "ask_all", "saved": true, "auto_reply": false, "book_visits": false}'::jsonb, 'D1: ask_all switches visits off (A stays off)');
select is((select count(*) from public.audit_events where tenant_id = tests.tid('a') and action = 'assistant.autonomy_changed'), 1::bigint, 'D2: one audit entry');
select is((pg_temp.put('a_owner', 'routine')::jsonb) -> 'autonomy', '{"level": "routine", "saved": true, "auto_reply": true, "book_visits": false}'::jsonb, 'D3: routine = replies on, visits off');
select is((pg_temp.put('a_owner', 'routine_and_visits')::jsonb) -> 'autonomy', '{"level": "routine_and_visits", "saved": true, "auto_reply": true, "book_visits": true}'::jsonb, 'D4: routine_and_visits = replies on, visits on (loosening works here)');
select is((select may_book_visits from public.assistant_settings where tenant_id = tests.tid('a')), true, 'D5: the stored visit setting is true');
select is((select enabled from workspace.auto_reply where workspace_id = tests.tid('a')), true, 'D6: the stored auto-reply setting is true');
select is((select count(*) from public.audit_events where tenant_id = tests.tid('a') and action = 'assistant.autonomy_changed'), 3::bigint, 'D7: three changes, three entries');
select is((select new_values -> 'level' from public.audit_events where tenant_id = tests.tid('a') and action = 'assistant.autonomy_changed' order by id desc limit 1), '"routine_and_visits"'::jsonb, 'D8: the entry names the new level');

-- E: the same level again changes and audits nothing; nothing else of the settings moves
select is((pg_temp.put('a_owner', 'routine_and_visits')::jsonb) ->> 'ok', 'true', 'E3: the same level again answers ok');
select is((select count(*) from public.audit_events where tenant_id = tests.tid('a') and action = 'assistant.autonomy_changed'), 3::bigint, 'E4: ...and writes no audit entry');
select is((select (may_answer_prices, may_send_media, may_talk_dues, max_discount_percent, assistant_name)::text from public.assistant_settings where tenant_id = tests.tid('a')), '(t,t,f,5,Vijaya)', 'E5: nothing else of the assistant settings was touched');
select is(pg_temp.get('b_owner', 'b') ->> 'level', 'ask_all', 'E6: the other business is unaffected');
select * from finish();
rollback;
