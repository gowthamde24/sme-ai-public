-- The worker's channel supply (migration 20261231998370): which businesses waited long for a channel, and the purchase counts behind the caps. Scheduler account only; nothing is deleted.
begin;
select no_plan();
select tests.seed_two_tenants();
create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql); exception when others then return 'ERR:' || sqlstate; end $$;

-- A. closed to everyone but the scheduler account
select is(has_function_privilege('anon', 'public.scheduler_line_waits_long(integer)', 'execute'), false, 'A1: a stranger cannot read the waits');
select is(pg_temp.val('a_owner', 'select public.scheduler_line_waits_long(15)::text'), 'ERR:42501', 'A2: nor a workspace Owner');
select is(pg_temp.val('a_owner', 'select public.scheduler_channel_buy_stats()::text'), 'ERR:42501', 'A3: nor the buy counts');
select is(pg_temp.val('a_owner', 'select public.scheduler_channel_buy_note(1)::text'), 'ERR:42501', 'A4: nor a purchase note');
select is(has_table_privilege('authenticated', 'ops.channel_buys', 'select'), false, 'A5: the table is closed to every client role');
select is(app.operator_register_scheduler('outsider@test.local'), tests.uid('outsider'), 'A6 (setup) the worker account is registered');

-- B. the waits: only a business that waited longer than the minutes asked
insert into telephony.line_waits (tenant_id, created_at) values (tests.tid('a'), now() - interval '40 minutes'), (tests.tid('b'), now() - interval '2 minutes');
select is(pg_temp.val('outsider', 'select public.scheduler_line_waits_long(15) ->> ''waiting'''), '2', 'B1: both are counted as waiting');
select is(pg_temp.val('outsider', 'select jsonb_array_length(public.scheduler_line_waits_long(15) -> ''long'')::text'), '1', 'B2: one waited longer than 15 minutes');
select is(pg_temp.val('outsider', 'select (public.scheduler_line_waits_long(15) -> ''long'' ->> 0)'), tests.tid('a')::text, 'B3: the one that waited 40 minutes');
select is(pg_temp.val('outsider', 'select jsonb_array_length(public.scheduler_line_waits_long(1) -> ''long'')::text'), '2', 'B4: with one minute both are long');
select is(pg_temp.val('outsider', 'select public.scheduler_line_waits_long(0)::text'), 'ERR:22023', 'B5: zero minutes is invalid');

-- C. the purchase counts
select is(pg_temp.val('outsider', 'select public.scheduler_channel_buy_stats()::text'), '{"today": 0, "month_channels": 0}', 'C1: nothing bought yet');
select pg_temp.val('outsider', 'select public.scheduler_channel_buy_note(2)::text');   -- C2: a purchase of two channels is noted (checked by C3)
select is(pg_temp.val('outsider', 'select public.scheduler_channel_buy_stats()::text'), '{"today": 1, "month_channels": 2}', 'C3: one purchase today, two channels this month');
insert into ops.channel_buys (bought_at, channels) values (now() - interval '40 days', 3);
select is(pg_temp.val('outsider', 'select (public.scheduler_channel_buy_stats() ->> ''month_channels'')'), '2', 'C4: an older month does not count');
select is(pg_temp.val('outsider', 'select public.scheduler_channel_buy_note(4)::text'), 'ERR:22023', 'C5: more than three channels at once is invalid');
select is(pg_temp.val('outsider', 'select public.scheduler_channel_buy_note(0)::text'), 'ERR:22023', 'C6: so is none');

-- D. the VoiceLink-side alerts: raised by the scheduler account only, one row per kind and day, closed words, shown to the staff
select is(pg_temp.val('a_owner', $q$select public.scheduler_voicelink_alert_raise('wallet_short_3d', 'VoiceLink wallet', 'The VoiceLink wallet would not cover what expires within 3 days.', 'over')::text$q$), 'ERR:42501', 'D1: a workspace Owner cannot raise one');
select is(has_function_privilege('anon', 'public.scheduler_voicelink_alert_raise(text, text, text, text, integer, text[])', 'execute'), false, 'D2: nor a stranger');
select is(pg_temp.val('outsider', $q$select public.scheduler_voicelink_alert_raise('wallet_short_3d', 'VoiceLink wallet', 'The VoiceLink wallet would not cover what expires within 3 days.', 'over')::text$q$), 'true', 'D3: the worker raises one');
select pg_temp.val('outsider', $q$select public.scheduler_voicelink_alert_mailed('wallet_short_3d')::text$q$);   -- (998899 review 3: an alert not mailed yet is told again)
select is(pg_temp.val('outsider', $q$select public.scheduler_voicelink_alert_raise('wallet_short_3d', 'VoiceLink wallet', 'A second try the same day.', 'over')::text$q$), 'false', 'D4: the same kind the same day is not raised twice');
select is((select count(*) from ops.voicelink_alerts where kind = 'wallet_short_3d'), 1::bigint, 'D5: one row');
select is(pg_temp.val('outsider', $q$select public.scheduler_voicelink_alert_raise('anything_goes', 'Title here', 'Some detail here.', 'warn')::text$q$), 'ERR:23514', 'D6: only the closed words are accepted (the table refuses others)');
select is(pg_temp.val('outsider', $q$select public.scheduler_voicelink_alert_raise('expires_soon', 'Title here', 'Some detail here.', 'loud')::text$q$), 'ERR:22023', 'D7: severity is warn or over');
select is((select count(*) from jsonb_array_elements(admin.computed_alerts('support')) x where x ->> 'kind' = 'voicelink_supply'), 1::bigint, 'D8: the staff list shows it');
select is((select x ->> 'severity' from jsonb_array_elements(admin.computed_alerts('support')) x where x ->> 'kind' = 'voicelink_supply'), 'over', 'D9: with its severity');
select is((select count(*) from jsonb_array_elements(admin.computed_alerts('finance')) x where x ->> 'kind' = 'voicelink_supply'), 0::bigint, 'D10: only the owner and support roles see it');
update ops.voicelink_alerts set raised_at = now() - interval '3 days', raised_on = (now() - interval '3 days')::date;
select is((select count(*) from jsonb_array_elements(admin.computed_alerts('support')) x where x ->> 'kind' = 'voicelink_supply'), 0::bigint, 'D11: an alert older than two days is gone');
select is(has_table_privilege('authenticated', 'ops.voicelink_alerts', 'select'), false, 'D12: the table is closed to every client role');

-- E. the daily pass: handed to one start of the worker per kind and day (migration 20261231998380)
select is(pg_temp.val('a_owner', $q$select public.scheduler_voicelink_pass_claim('renewals')::text$q$), 'ERR:42501', 'E1: a workspace Owner cannot claim the pass');
select is(has_function_privilege('anon', 'public.scheduler_voicelink_pass_claim(text)', 'execute'), false, 'E2: nor a stranger');
select is(pg_temp.val('outsider', $q$select public.scheduler_voicelink_pass_claim('renewals')::text$q$), 'true', 'E3: the first start of the day gets the pass');
select is(pg_temp.val('outsider', $q$select public.scheduler_voicelink_pass_claim('renewals')::text$q$), 'false', 'E4: every later start the same day does not');
select is((select count(*) from ops.voicelink_passes where kind = 'renewals'), 1::bigint, 'E5: one row');
update ops.voicelink_passes set pass_on = pass_on - 1;
select is(pg_temp.val('outsider', $q$select public.scheduler_voicelink_pass_claim('renewals')::text$q$), 'true', 'E6: the next day it is handed out again');
select is(pg_temp.val('outsider', $q$select public.scheduler_voicelink_pass_claim('anything')::text$q$), 'ERR:22023', 'E7: only the known kind is accepted');
select is(has_table_privilege('authenticated', 'ops.voicelink_passes', 'select'), false, 'E8: the table is closed to every client role');

-- F. the channel pass: handed to one start of the worker per kind and 15-minute slot (migration 20261231998440)
select is(pg_temp.val('a_owner', $q$select public.scheduler_voicelink_slot_claim('channels', 15)::text$q$), 'ERR:42501', 'F1: a workspace Owner cannot claim the channel pass');
select is(has_function_privilege('anon', 'public.scheduler_voicelink_slot_claim(text, integer)', 'execute'), false, 'F2: nor a stranger');
select is(pg_temp.val('outsider', $q$select public.scheduler_voicelink_slot_claim('channels', 15)::text$q$), 'true', 'F3: the first start in the slot gets the pass');
select is(pg_temp.val('outsider', $q$select public.scheduler_voicelink_slot_claim('channels', 15)::text$q$), 'false', 'F4: every later start in the same slot does not');
update ops.voicelink_slots set slot_start = slot_start - interval '15 minutes';
select is(pg_temp.val('outsider', $q$select public.scheduler_voicelink_slot_claim('channels', 15)::text$q$), 'true', 'F5: the next slot is handed out again');
insert into ops.voicelink_slots (kind, slot_start) values ('channels', now() - interval '3 days');
select pg_temp.val('outsider', $q$select public.scheduler_voicelink_slot_claim('channels', 15)::text$q$);
select is((select count(*) from ops.voicelink_slots where slot_start < now() - interval '2 days'), 0::bigint, 'F6: rows older than two days are removed');
select is(pg_temp.val('outsider', $q$select public.scheduler_voicelink_slot_claim('anything', 15)::text$q$), 'ERR:22023', 'F7: only the known kind');
select is(pg_temp.val('outsider', $q$select public.scheduler_voicelink_slot_claim('channels', 0)::text$q$), 'ERR:22023', 'F8: minutes 1 to 1440');
select is(has_table_privilege('authenticated', 'ops.voicelink_slots', 'select'), false, 'F9: the table is closed to every client role');

select * from finish();
rollback;
