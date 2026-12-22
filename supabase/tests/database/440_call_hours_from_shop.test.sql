-- Migration 20261231998650: the phone fact pack carries the SHOP's own opening hours (store_settings.weekly_hours) when the owner saved them, else the assistant_settings hours as before; outgoing hours are untouched.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('outsider@test.local');

create function pg_temp.w(p_sql text, p_user text default 'outsider') returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.hours(p_tenant text) returns text language sql as $$
  select pg_temp.w(format($q$select (public.phone_fact_pack(%L)) -> 'hours' $q$, tests.tid(p_tenant))) $$;

set local session_replication_role = replica;   -- test data: the owner-write audit triggers are skipped
insert into public.assistant_settings (tenant_id, assistant_name, voice_persona, main_language, auto_switch_language, allow_english_mixing, style, speed, may_answer_prices, may_book_visits, may_send_media, may_talk_dues,
                                       max_discount_percent, handover_owner_asked, handover_upset, call_days, call_from_minute, call_to_minute)
values (tests.tid('a'), 'Vijaya', 'female_warm', 'te', true, true, 'warm', 1, true, true, true, false, 0, true, true, array[1,2,3,4,5,6]::smallint[], 600, 1140),
       (tests.tid('b'), 'Priya', 'female_warm', 'en', true, true, 'warm', 1, true, true, true, false, 0, true, true, array[1,2,3,4,5]::smallint[], 600, 1080);
set local session_replication_role = origin;

-- A: nothing saved for the shop -> the assistant_settings hours, exactly as before
select is((pg_temp.hours('a'))::jsonb, '{"days": [1, 2, 3, 4, 5, 6], "from_minute": 600, "to_minute": 1140}'::jsonb, 'A1: no saved shop hours: the calling hours, as before');

-- B: the owner saved the shop's hours -> they win, as {"weekly": ...}
set local session_replication_role = replica;
insert into public.store_settings (tenant_id, weekly_hours) values (tests.tid('a'),
  '{"mon": {"open": "09:00", "close": "19:00"}, "tue": {"open": "09:00", "close": "19:00"}, "wed": {"open": "09:00", "close": "19:00"}, "thu": {"open": "09:00", "close": "19:00"},
    "fri": {"open": "09:00", "close": "19:00"}, "sat": {"open": "09:00", "close": "19:00"}, "sun": {"open": "09:00", "close": "19:00"}}'::jsonb);
set local session_replication_role = origin;
select is((pg_temp.hours('a'))::jsonb -> 'weekly' -> 'sun' ->> 'open', '09:00', 'B1: the shop''s own hours are carried, Sunday included');
select is((pg_temp.hours('a'))::jsonb ->> 'from_minute', '600', 'B2: the old keys stay beside them, so an older API keeps its hours line');

-- B3: the closed dates saved on the same form travel with the hours
update public.store_settings set closed_dates = array['2026-12-25']::date[] where tenant_id = tests.tid('a');
select is((pg_temp.hours('a'))::jsonb -> 'closed_dates', '["2026-12-25"]'::jsonb, 'B3: the closed dates travel with the shop hours');

-- C: another workspace is not affected, and outgoing hours stay as they were
select is((pg_temp.hours('b'))::jsonb, '{"days": [1, 2, 3, 4, 5], "from_minute": 600, "to_minute": 1080}'::jsonb, 'C1: another workspace keeps its own calling hours');
select is((select call_days::text || ' ' || call_from_minute || '-' || call_to_minute from public.assistant_settings where tenant_id = tests.tid('a')), '{1,2,3,4,5,6} 600-1140', 'C2: the outgoing calling hours are not changed');

-- D: the door is unchanged: only the scheduler account reads the pack
select is(pg_temp.w(format($q$select public.phone_fact_pack(%L)::text$q$, tests.tid('a')), 'b_owner'), 'ERR:42501', 'D1: another workspace''s owner cannot read it');

select * from finish();
rollback;
