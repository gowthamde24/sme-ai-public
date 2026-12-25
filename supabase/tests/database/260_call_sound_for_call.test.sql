-- Voice and tone for real: the phone line reads the workspace's voice choices, gender, speed and style for a call (migration 20261231987000): the scheduler reads it, nobody else does, no row means the defaults.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.open_gate('a');
select app.operator_register_scheduler('x5@test.local');

create function pg_temp.q(p_user text, p_tenant text default 'a') returns text language plpgsql as $$
begin
  perform tests.as_aal('aal1');
  return tests.scalar_as(tests.uid(p_user), format('select public.call_sound_for_call(%L)::text', tests.tid(p_tenant)));
exception when others then return 'ERR:' || sqlstate;
end $$;

select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'call_sound_for_call' and p.prosecdef and p.proconfig @> array['search_path=""']), 1::bigint, 'A: a security-definer function with an empty search path');
select is((select has_function_privilege('anon', 'public.call_sound_for_call(uuid)', 'execute')), false, 'A: anon cannot run it');
select is(pg_temp.q('x5')::jsonb - 'pack_id' - 'main_language' - 'may_answer_prices', '{"gender": "female", "choices": {}}'::jsonb, 'B1: nothing saved means the defaults');
select is(pg_temp.q('x5')::jsonb ->> 'pack_id', (select w.pack_code from packs.workspace_pack w where w.tenant_id = tests.tid('a')), 'B1b: and the business type''s code (who follows up by default starts from it)');
select is(pg_temp.q('a_owner'), 'ERR:42501', 'B2: a person does not use the call door (Owner)');
select is(pg_temp.q('a_admin'), 'ERR:42501', 'B3: ... nor an Admin');
select is(pg_temp.q('b_owner', 'a'), 'ERR:42501', 'B4: ... nor another workspace''s Owner');

-- the Owner switches to a man''s voice through the existing door; the scheduler then reads it, only for that workspace
select tests.as_aal('aal2');
select lives_ok(format($q$select tests.scalar_as(tests.uid('a_owner'), format('select public.call_voice_gender_set(%%L, %%L)::text', %L, 'male'))$q$, tests.tid('a')), 'C1: the Owner chooses a male voice');
select is(pg_temp.q('x5')::jsonb ->> 'gender', 'male', 'C2: the scheduler now reads male for that workspace');
select is(pg_temp.q('x5', 'b')::jsonb ->> 'gender', 'female', 'C3: another workspace is still female');

-- the language the shop chose for its calls (migration 20261231998818)
create function pg_temp.save(p_tenant text, p_language text, p_prices boolean default true) returns text language plpgsql as $$
begin
  perform tests.as_aal('aal2');
  return tests.scalar_as(tests.uid(p_tenant || '_owner'), format('select (public.assistant_settings_save(%L, %L::jsonb) is not null)::text', tests.tid(p_tenant), jsonb_build_object(
    'name', 'Vani', 'voice_persona', 'female_warm', 'main_language', p_language, 'auto_switch_language', true, 'allow_english_mixing', true, 'style', 'warm', 'speed', 1.0, 'may_answer_prices', p_prices,
    'may_book_visits', true, 'may_send_media', true, 'may_talk_dues', false, 'max_discount_percent', 5, 'handover_owner_asked', true, 'handover_upset', true, 'handover_order_above_paise', 5000000,
    'call_days', jsonb_build_array(1, 2, 3, 4, 5, 6), 'call_from_minute', 600, 'call_to_minute', 1140)::text));
exception when others then return 'ERR:' || sqlstate;
end $$;
select is(pg_temp.q('x5')::jsonb -> 'main_language', 'null'::jsonb, 'D1: no saved settings: the key is there and null');
select is(pg_temp.q('x5')::jsonb -> 'may_answer_prices', 'null'::jsonb, 'D1b: ... and so is the prices switch');
select is(pg_temp.save('a', 'kn'), 'true', 'D2: the Owner saves Kannada');
select is(pg_temp.q('x5')::jsonb ->> 'main_language', 'kn', 'D3: the scheduler reads Kannada for that workspace');
select is(pg_temp.q('x5')::jsonb ->> 'gender', 'male', 'D4: ... beside what it read before');
select is(pg_temp.q('x5', 'b')::jsonb -> 'main_language', 'null'::jsonb, 'D5: another workspace without settings is null, never the first one''s language');
select is(pg_temp.save('b', 'hi'), 'true', 'D6: the other workspace saves Hindi');
select is(pg_temp.q('x5', 'b')::jsonb ->> 'main_language', 'hi', 'D7: ... and reads its own');
select is(pg_temp.q('x5')::jsonb ->> 'main_language', 'kn', 'D8: ... the first is unchanged');
select is(pg_temp.save('a', 'te'), 'true', 'D9: the Owner changes the choice');
select is(pg_temp.q('x5')::jsonb ->> 'main_language', 'te', 'D10: the next call reads the new one');
select is(pg_temp.q('a_owner'), 'ERR:42501', 'D11: a person still does not use the call door');
select is(pg_temp.q('b_owner', 'a'), 'ERR:42501', 'D12: ... nor another workspace''s Owner');

-- may the main assistant answer prices (migration 20261231998819)
select is(pg_temp.q('x5')::jsonb -> 'may_answer_prices', 'true'::jsonb, 'E1: the saved switch is read (on)');
select is(pg_temp.save('a', 'te', false), 'true', 'E2: the Owner turns it off');
select is(pg_temp.q('x5')::jsonb -> 'may_answer_prices', 'false'::jsonb, 'E3: the next call reads off');
select is(pg_temp.q('x5')::jsonb ->> 'main_language', 'te', 'E4: ... beside the language');
select is(pg_temp.q('x5', 'b')::jsonb -> 'may_answer_prices', 'true'::jsonb, 'E5: the other workspace keeps its own');
select is(pg_temp.q('a_owner'), 'ERR:42501', 'E6: a person still does not use the call door');
select * from finish();
rollback;
