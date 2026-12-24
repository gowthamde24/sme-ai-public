-- Extra lines (migration 20261231992500): a workspace's calls at once = 2 for each number + the extra lines it bought. Bought from the wallet, once a month; a channel that was not bought gives the money back;
-- cancelling works at the end of the paid month; an unpaid renewal has days of grace and then pauses; nothing writes the table directly; members read their own workspace only.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('outsider@test.local');

-- the billing server account: money functions answer only it (migration 20261231992798); a workspace's own Owner acting through the API is, in the database, this account
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
values (tests.uid('hook'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'hook@test.local', now(), '{}'::jsonb, now(), now());
select app.operator_register_billing_webhook('hook@test.local');

create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal1'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.j(p_json text, p_key text) returns text language sql as $$ select case when p_json like 'ERR:%' then p_json else (p_json::jsonb) ->> p_key end $$;
create function pg_temp.buy(p_user text, p_tenant text, p_key text) returns text language plpgsql as $$
begin return pg_temp.sc(p_user, format('select public.extra_line_buy(%L, %L)::text', tests.tid(p_tenant), p_key)); end $$;
create function pg_temp.chan(p_user text, p_id text, p_ok boolean) returns text language plpgsql as $$
begin return pg_temp.sc(case when p_user like '%\_owner' then 'hook' else p_user end, format('select public.extra_line_channel_result(%L, %L, %L)::text', p_id, p_ok, 'order_1')); end $$;
create function pg_temp.get(p_user text, p_tenant text, p_key text) returns text language plpgsql as $$
begin return pg_temp.j(pg_temp.sc(p_user, format('select public.extra_lines_get(%L)::text', tests.tid(p_tenant))), p_key); end $$;
create function pg_temp.renew() returns jsonb language plpgsql as $$
begin return pg_temp.sc('outsider', 'select public.extra_lines_renew(50)::text')::jsonb; end $$;

insert into public.phone_numbers (tenant_id, number) values (tests.tid('a'), '+918044440101'), (tests.tid('b'), '+918044440102');

-- A. the switch is off until Stack19 turns it on
select is(pg_temp.get('a_owner', 'a', 'enabled'), 'false', 'A1: the platform switch is off at the start');
select is(pg_temp.buy('a_owner', 'a', 'key_a_00001'), 'ERR:SM954', 'A2: no line can be bought while it is off');
select is((select count(*) from pricing.extra_lines), 0::bigint, 'A3: and nothing was written');

select app.operator_set_extra_lines(true);
update ops.line_settings set sold_max = 50 where only_row;   -- room on the phone server (its own tests: 471_extra_lines_room)
select is(pg_temp.get('a_owner', 'a', 'total'), '1', 'B1: a shop has ONE channel included (migration 998780)');
select is(pg_temp.get('a_owner', 'a', 'price_paise'), '19900', 'B2: an extra line is Rs 199');
select is(pg_temp.get('a_owner', 'a', 'cap'), '10', 'B3: and a workspace may have 10 lines in all (migration 998811)');
select is(pg_temp.get('a_owner', 'a', 'can_add'), 'true', 'B4: the Owner can add one');

-- B. buying
select is(pg_temp.buy('a_owner', 'a', 'key_a_00001'), 'ERR:SM957', 'B5: with no credits it is refused, in plain words (not enough credits)');
select is((select count(*) from pricing.extra_lines) + (select count(*) from pricing.usage where kind = 'line'), 0::bigint, 'B6: and nothing was taken or recorded');
select pricing.credit(tests.tid('a'), 'topup', 'pay_xl_1', 50000);
select is(pg_temp.buy('a_admin', 'a', 'key_a_00001'), 'ERR:42501', 'B7: an Admin cannot add a line (Owner only)');
select is(pg_temp.buy('a_viewer', 'a', 'key_a_00001'), 'ERR:42501', 'B8: nor can a viewer');
select is(pg_temp.buy('b_owner', 'a', 'key_a_00001'), 'ERR:42501', 'B9: nor the Owner of another workspace');
create temp table got as select pg_temp.buy('a_owner', 'a', 'key_a_00001') as j;
select is((select j::jsonb ->> 'working' from got), 'false', 'B10: bought: not working yet, the channel is still to be bought');
select is((select j::jsonb ->> 'price_paise' from got), '19900', 'B11: the line keeps the price it was bought at');
select is(pricing.balance_of(tests.tid('a')), 30100::bigint, 'B12: Rs 199 left the wallet');
select is((select charged_paise from pricing.usage where tenant_id = tests.tid('a') and kind = 'line'), 19900::bigint, 'B13: the statement has the charge');
select is(pg_temp.get('a_owner', 'a', 'total'), '1', 'B14: the line does not count before its channel is bought');
select is(pg_temp.j(pg_temp.buy('a_owner', 'a', 'key_a_00001'), 'replayed'), 'true', 'B15: the same key again is the same line');
select is((select count(*) from pricing.extra_lines where tenant_id = tests.tid('a')), 1::bigint, 'B16: not a second one');
select is(pricing.balance_of(tests.tid('a')), 30100::bigint, 'B17: and not charged twice');
select is(pg_temp.j(pg_temp.chan('a_owner', (select j::jsonb ->> 'id' from got), true), 'working'), 'true', 'B18: the channel is bought: the line works');
select is(pg_temp.get('a_owner', 'a', 'total'), '2', 'B19: two lines');
select is(pg_temp.get('a_viewer', 'a', 'total'), '2', 'B20: any member reads them');
select is(pg_temp.get('b_owner', 'a', 'total'), 'ERR:42501', 'B21: another workspace cannot');
select is(pg_temp.get('b_owner', 'b', 'total'), '1', 'B22: and its own lines are its own');
select is(pg_temp.j(pg_temp.chan('a_owner', (select j::jsonb ->> 'id' from got), false), 'replayed'), 'true', 'B23: a result that came twice changes nothing');

-- C. the channel could not be bought: the money goes back and the line is gone
create temp table got2 as select pg_temp.buy('a_owner', 'a', 'key_a_00002') as j;
select is(pricing.balance_of(tests.tid('a')), 10200::bigint, 'C1: a second line was paid');
select is(pg_temp.j(pg_temp.chan('a_owner', (select j::jsonb ->> 'id' from got2), false), 'status'), 'ended', 'C2: the purchase at the phone company failed: the line ended');
select is(pricing.balance_of(tests.tid('a')), 30100::bigint, 'C3: the Rs 199 is back in the wallet');
select is(pg_temp.get('a_owner', 'a', 'total'), '2', 'C4: still two lines');

-- D. the limit
select app.operator_set_line_cap(tests.tid('a'), 2);
select is(pg_temp.buy('a_owner', 'a', 'key_a_00003'), 'ERR:SM955', 'D1: at the limit (1 included + 1 bought = 2) no more');
select is(pg_temp.get('a_owner', 'a', 'can_add'), 'false', 'D2: the screen knows');
select app.operator_set_line_cap(tests.tid('a'), 20);
select is(pg_temp.get('a_owner', 'a', 'can_add'), 'true', 'D3: Stack19 raises it for one workspace and the Owner can add again');

-- E. cancel and keep
select is(pg_temp.j(pg_temp.sc('a_owner', format('select public.extra_line_cancel(%L, %L)::text', tests.tid('a'), (select j::jsonb ->> 'id' from got))), 'cancel_at_period_end'), 'true', 'E1: cancelled: it ends with the paid month');
select is(pg_temp.get('a_owner', 'a', 'total'), '2', 'E2: it still works until then');
select is(pg_temp.j(pg_temp.sc('a_owner', format('select public.extra_line_cancel(%L, %L, false)::text', tests.tid('a'), (select j::jsonb ->> 'id' from got))), 'cancel_at_period_end'), 'false', 'E3: kept again');
select is(pg_temp.sc('a_admin', format('select public.extra_line_cancel(%L, %L)::text', tests.tid('a'), (select j::jsonb ->> 'id' from got))), 'ERR:42501', 'E4: only the Owner cancels');
select is(pg_temp.sc('a_owner', format('select public.extra_line_cancel(%L, %L)::text', tests.tid('a'), gen_random_uuid())), 'ERR:SM958', 'E5: a line that is not there');
select pg_temp.sc('a_owner', format('select public.extra_line_cancel(%L, %L)::text', tests.tid('a'), (select j::jsonb ->> 'id' from got)));
update pricing.extra_lines set paid_until = now() - interval '1 hour' where id = (select (j::jsonb ->> 'id')::uuid from got);
select is(pg_temp.renew() ->> 'ended', '1', 'E6: at the end of the month the cancelled line ends (and is not charged)');
select is(pricing.balance_of(tests.tid('a')), 30100::bigint, 'E7: no charge for the next month');
select is(pg_temp.get('a_owner', 'a', 'total'), '1', 'E8: back to the one included channel, never below');
select is(pg_temp.renew() -> 'release' -> 0 ->> 'id', (select j::jsonb ->> 'id' from got), 'E9: its channel is to be given back');
select pg_temp.sc('outsider', format('select public.extra_line_released(%L)::text', (select j::jsonb ->> 'id' from got)));
select is(pg_temp.renew() -> 'release', '[]'::jsonb, 'E10: given back once');

-- F. the monthly renewal: paid, then not enough credits (grace), then paused, then paid again
create temp table got3 as select pg_temp.buy('a_owner', 'a', 'key_a_00004') as j;
select pg_temp.chan('a_owner', (select j::jsonb ->> 'id' from got3), true);
select is(pg_temp.get('a_owner', 'a', 'total'), '2', 'F1: a new line works');
select is(pg_temp.sc('a_owner', 'select public.extra_lines_renew(50)::text'), 'ERR:42501', 'F2: a member cannot run the monthly pass');
select pricing.credit(tests.tid('a'), 'topup', 'pay_xl_1b', 20000);   -- Rs 199 a month: enough credits for the renewal below
update pricing.extra_lines set paid_until = now() - interval '1 hour' where id = (select (j::jsonb ->> 'id')::uuid from got3);
select is(pg_temp.renew() ->> 'renewed', '1', 'F3: due and paid: renewed');
select is((select count(*) from pricing.usage where tenant_id = tests.tid('a') and kind = 'line'), 4::bigint, 'F4: one charge per line per month on the statement (three first months, one renewal)');
select is(pg_temp.renew() ->> 'renewed', '0', 'F5: running the pass again charges nothing more');
select ok((select paid_until > now() + interval '27 days' from pricing.extra_lines where id = (select (j::jsonb ->> 'id')::uuid from got3)), 'F6: paid for another month');
update pricing.wallet_lots set remaining_paise = 0 where tenant_id = tests.tid('a');
update pricing.extra_lines set paid_until = now() - interval '1 hour' where id = (select (j::jsonb ->> 'id')::uuid from got3);
select is(pg_temp.renew() ->> 'grace', '1', 'F7: not enough credits: grace');
select is((select status from pricing.extra_lines where id = (select (j::jsonb ->> 'id')::uuid from got3)), 'grace', 'F8: the line is in its grace days');
select ok((select grace_until between now() + interval '2 days 23 hours' and now() + interval '3 days 1 hour' from pricing.extra_lines where id = (select (j::jsonb ->> 'id')::uuid from got3)), 'F9: three days');
select is(pg_temp.get('a_owner', 'a', 'total'), '2', 'F10: it still works in its grace days');
select is((select count(*) from app.today_line_renewal(tests.tid('a'))), 0::bigint, 'F11: a request that is not signed in sees no Needs-you item');
select is(pg_temp.sc('a_owner', format('select count(*)::text from app.today_line_renewal(%L)', tests.tid('a'))), '1', 'F12: the Owner has a Needs-you item');
select is(pg_temp.sc('a_viewer', format('select count(*)::text from app.today_line_renewal(%L)', tests.tid('a'))), '0', 'F13: a viewer has none');
select is(pg_temp.renew() ->> 'paused', '0', 'F14: no pause inside the grace days');
update pricing.extra_lines set grace_until = now() - interval '1 minute' where id = (select (j::jsonb ->> 'id')::uuid from got3);
select is(pg_temp.renew() ->> 'paused', '1', 'F15: after the grace days the line pauses');
select is(pg_temp.get('a_owner', 'a', 'total'), '1', 'F16: and no longer counts');
select is(pg_temp.sc('a_owner', format('select count(*)::text from app.today_line_renewal(%L)', tests.tid('a'))), '1', 'F17: the Needs-you item stays');
select pricing.credit(tests.tid('a'), 'topup', 'pay_xl_2', 20000);
select is(pg_temp.renew() ->> 'renewed', '1', 'F18: credits added: the next pass renews it');
select is((select channel_state from pricing.extra_lines where id = (select (j::jsonb ->> 'id')::uuid from got3)) || '/' || pg_temp.get('a_owner', 'a', 'total'), 'checking/1', 'F19a: it resumes through checking (998780): not counted until VoiceLink shows it again');
select pg_temp.chan('a_owner', (select j::jsonb ->> 'id' from got3), true);
select is(pg_temp.get('a_owner', 'a', 'total'), '2', 'F19: and it works again');
select is(pg_temp.sc('a_owner', format('select count(*)::text from app.today_line_renewal(%L)', tests.tid('a'))), '0', 'F20: the Needs-you item is gone');
select is(pricing.balance_of(tests.tid('a')), 100::bigint, 'F21: Rs 199 for the month came out of the credits added');
update pricing.wallet_lots set remaining_paise = 0 where tenant_id = tests.tid('a');
update pricing.extra_lines set status = 'paused', paused_at = now() - interval '31 days', paid_until = now() - interval '40 days' where id = (select (j::jsonb ->> 'id')::uuid from got3);
select is(pg_temp.renew() ->> 'ended', '1', 'F22: paused for 30 days: the line ends');

-- G. a workspace that is not billed (Customer Zero, demos) pays nothing
update public.tenants set billing_exempt = true where id = tests.tid('b');
create temp table got4 as select pg_temp.buy('b_owner', 'b', 'key_b_00001') as j;
select is((select j::jsonb ->> 'price_paise' from got4), '0', 'G1: an exempt workspace is not charged');
select is((select count(*) from pricing.usage where tenant_id = tests.tid('b') and kind = 'line'), 0::bigint, 'G2: and has no charge on its statement');

-- H. the phone server asks for the lines; nobody else does
select is(pg_temp.sc('outsider', format('select public.phone_workspace_lines(%L)::text', tests.tid('a'))), '1', 'H1: the phone server reads a workspace''s lines');
select is(pg_temp.sc('a_owner', format('select public.phone_workspace_lines(%L)::text', tests.tid('a'))), 'ERR:42501', 'H2: a member does not');
select is(pg_temp.sc('outsider', 'select public.phone_live_by_tenant()::text'), '{}', 'H3: live calls by workspace (none now)');
select is(pg_temp.sc('a_owner', 'select public.phone_live_by_tenant()::text'), 'ERR:42501', 'H4: only the phone server');

-- J. one channel per shop, the price (migration 998780)
insert into public.phone_numbers (tenant_id, number) values (tests.tid('a'), '+918044440103');
select is(app.included_lines(tests.tid('a')), 1, 'J1: two numbers still include ONE channel (they share it)');
select is(app.included_lines(gen_random_uuid()), 0, 'J2: a shop without a number has none');
select is((select price_paise from ops.line_settings), 19900::bigint, 'J3: Rs 199 a month');

-- K. one writer (998780): the API checks and charges, the line is 'checking'; the worker reads, compares, writes; base, hold, rebase, slots, alerts
create function pg_temp.st(p_user text) returns text language plpgsql as $$
begin return pg_temp.sc(p_user, format('select public.extra_lines_channel_target(%L)::text', tests.tid('a'))); end $$;
create function pg_temp.obs(p_seen integer, p_written boolean default false) returns text language plpgsql as $$
begin return pg_temp.sc('outsider', format('select public.extra_channel_observe(%L, %s, %L)::text', tests.tid('a'), p_seen, p_written)); end $$;
create function pg_temp.bal() returns bigint language sql as $$ select pricing.balance_of(tests.tid('a')) $$;
create function pg_temp.lstate(p_tbl text) returns text language plpgsql as $$
declare v text; begin execute format('select x.channel_state from pricing.extra_lines x where x.id = (select (j::jsonb ->> %L)::uuid from %I)', 'id', p_tbl) into v; return v; end $$;

select is(pg_temp.j(pg_temp.st('hook'), 'client_id'), null, 'K1: no verified client: none (the API refuses before any charge)');
select is(pg_temp.st('a_owner'), 'ERR:42501', 'K2: an Owner does not read it');
insert into telephony.business_clients (tenant_id, client_id, account_type, state, created_by) values (tests.tid('a'), 5911, 'business', 'verified', tests.uid('a_owner'));
select is(pg_temp.j(pg_temp.st('hook'), 'client_id') || '/' || coalesce(pg_temp.j(pg_temp.st('hook'), 'base'), 'none'), '5911/none', 'K3: the billing account reads the client; no base before the first read');

select pricing.credit(tests.tid('a'), 'topup', 'pay_xl_3', 200000);
create temp table k1 as select pg_temp.buy('a_owner', 'a', 'key_a_00005') as j;
select is(pg_temp.j((select j from k1), 'channel_state'), 'checking', 'K4: a purchase starts checking');
select is(pg_temp.j((select j from k1), 'working'), 'false', 'K5: and does not work yet');
select is(pg_temp.sc('outsider', format('select public.phone_workspace_lines(%L)::text', tests.tid('a'))), app.included_lines(tests.tid('a'))::text || '', 'K6: not counted for calls');
select ok(pg_temp.sc('outsider', 'select public.extra_channel_clients()::text')::jsonb @> jsonb_build_array(jsonb_build_object('client_id', 5911)), 'K7: the worker sees the client');
select is(pg_temp.sc('hook', 'select public.extra_channel_clients()::text'), 'ERR:42501', 'K8: the worker only');

-- the first read saves the base BEFORE any write
select is(pg_temp.j(pg_temp.obs(1), 'base') || '/' || pg_temp.j(pg_temp.obs(1), 'wanted'), '1/2', 'K9: read 1: base 1, wanted 2');
select is(pg_temp.lstate('k1'), 'checking', 'K10: not confirmed while the client shows 1');
select is(pg_temp.sc('outsider', format('select public.extra_channel_trying(%L, 2)::text', tests.tid('a'))), 'true', 'K11: the worker notes what it is about to write');
select is(pg_temp.j(pg_temp.obs(2, true), 'confirmed'), '1', 'K12: the read-back shows 2: confirmed');
select is(pg_temp.lstate('k1'), 'bought', 'K13: working now');
select ok((select paid_until > now() + interval '27 days' from pricing.extra_lines where id = (select (j::jsonb ->> 'id')::uuid from k1)), 'K14: its month starts at the confirmation');

-- two purchases in a row; a lost answer; a refusal refunds the newest
create temp table k2 as select pg_temp.buy('a_owner', 'a', 'key_a_00006') as j;
create temp table k3 as select pg_temp.buy('a_owner', 'a', 'key_a_00007') as j;
select is(pg_temp.j(pg_temp.obs(2), 'wanted'), '4', 'K15: two more lines: wanted 4');
select pg_temp.sc('outsider', format('select public.extra_channel_trying(%L, 4)::text', tests.tid('a')));
select is(pg_temp.j(pg_temp.obs(4), 'hold'), null, 'K16: the answer was lost but the next read shows what we tried: no hold');
select is(pg_temp.lstate('k2') || '/' || pg_temp.lstate('k3'), 'bought/bought', 'K17: both confirmed by that read');
create temp table k4 as select pg_temp.buy('a_owner', 'a', 'key_a_00008') as j;
create temp table k5 as select pg_temp.buy('a_owner', 'a', 'key_a_00009') as j;
update pricing.extra_lines set checking_since = now() - interval '1 minute' where id = (select (j::jsonb ->> 'id')::uuid from k4);   -- k4 is the older one (one test transaction has one clock)
create temp table b45 as select pg_temp.bal() as b;
select is(pg_temp.sc('outsider', format('select public.extra_channel_refuse_newest(%L)::text', tests.tid('a'))), '1', 'K18: VoiceLink refused: one line refunded at once (one per call)');
select is(pg_temp.lstate('k5') || '/' || pg_temp.lstate('k4'), 'failed/checking', 'K19: the newest one; the other is kept');
select is(pg_temp.bal() - (select b from b45), 19900::bigint, 'K20: its first month went back whole');

-- 15 minutes without the client showing it: refunded once; the client is brought down later
update pricing.extra_lines set checking_since = now() - interval '16 minutes' where id = (select (j::jsonb ->> 'id')::uuid from k4);
create temp table b4 as select pg_temp.bal() as b;
select is(pg_temp.sc('outsider', 'select public.extra_channel_expire()::text'), '1', 'K21: refunded after 15 minutes');
select is(pg_temp.sc('outsider', 'select public.extra_channel_expire()::text'), '0', 'K22: once only');
select is(pg_temp.bal() - (select b from b4), 19900::bigint, 'K23: one month back, not two');

-- cancel while checking refunds at once
create temp table k6 as select pg_temp.buy('a_owner', 'a', 'key_a_00010') as j;
create temp table b6 as select pg_temp.bal() as b;
select is(pg_temp.j(pg_temp.sc('a_owner', format('select public.extra_line_cancel(%L, %L, true)::text', tests.tid('a'), (select j::jsonb ->> 'id' from k6))), 'status'), 'ended', 'K24: a cancel while checking ends the line');
select is(pg_temp.bal() - (select b from b6), 19900::bigint, 'K25: and refunds it');

-- a change by hand stops writing; only the operator's rebase (with a reason) clears it
select is(pg_temp.j(pg_temp.obs(7), 'odd') || '/' || coalesce(pg_temp.j(pg_temp.st('hook'), 'hold'), 'none'), 'true/none', 'K26a: 7 once (neither seen, tried nor wanted): read again before deciding');
select is(pg_temp.sc('outsider', format('select public.extra_channel_trying(%L, 4)::text', tests.tid('a'))), 'false', 'K26b: and nothing is written meanwhile');
select is(pg_temp.j(pg_temp.obs(7), 'hold'), 'hand_change', 'K26: 7 twice in a row: changed by hand, held');
select is(pg_temp.sc('outsider', format('select public.extra_channel_trying(%L, 4)::text', tests.tid('a'))), 'false', 'K27: no write while held');
select pg_temp.sc('outsider', format('select public.extra_channel_hold(%L, null)::text', tests.tid('a')));
select is(pg_temp.j(pg_temp.st('hook'), 'hold'), 'hand_change', 'K28: the worker cannot clear a hand change');
select throws_ok(format('select app.operator_extra_channel_rebase(%L, %L)', tests.tid('a'), 'short'), '22023', null, 'K29: the rebase needs a reason');
create temp table k7 as select pg_temp.buy('a_owner', 'a', 'key_a_00011') as j;
select throws_ok(format('select app.operator_extra_channel_rebase(%L, %L)', tests.tid('a'), 'staff raised it in the portal for a test'), 'SM954', null, 'K30: refused while a line is checking');
select pg_temp.chan('a_owner', (select j::jsonb ->> 'id' from k7), false);
select is((select string_agg(channel_state || ':' || buy_key, ',' order by buy_key) from pricing.extra_lines where tenant_id = tests.tid('a') and channel_state = 'checking'), null, 'K30b: nothing is being set up any more');
select is(app.operator_extra_channel_rebase(tests.tid('a'), 'staff raised it in the portal for a test') ->> 'base', '4', 'K31: base = 7 seen - 3 working lines');
select is(pg_temp.j(pg_temp.st('hook'), 'hold'), null, 'K32: the hold is cleared');
select ok(exists (select 1 from public.audit_events e where e.tenant_id = tests.tid('a') and e.action = 'extra_line.rebased'), 'K33: audited');

-- an ended line is released once the client shows it down
select pg_temp.sc('a_owner', format('select public.extra_line_cancel(%L, %L, true)::text', tests.tid('a'), (select j::jsonb ->> 'id' from k1)));
update pricing.extra_lines set status = 'ended', ended_at = now() where id = (select (j::jsonb ->> 'id')::uuid from k1);
select is(pg_temp.j(pg_temp.obs(7), 'released'), '0', 'K34: still 7 at VoiceLink: not released');
select is(pg_temp.j(pg_temp.obs(6, true), 'released'), '1', 'K35: down to 6 (wanted): released');

-- client_mismatch; the slots; the alerts
select pg_temp.sc('outsider', format('select public.extra_channel_hold(%L, %L)::text', tests.tid('a'), 'client_mismatch'));
select is(pg_temp.sc('outsider', format('select public.extra_channel_trying(%L, 6)::text', tests.tid('a'))), 'false', 'K36: no write to a client that holds another shop''s number');
select pg_temp.sc('outsider', format('select public.extra_channel_hold(%L, null)::text', tests.tid('a')));
select is(pg_temp.sc('outsider', format('select public.extra_channel_slot_take(%L, %L, 300)::text', 'pass', '00000000-0000-4000-8000-00000000000a')), 'true', 'K37: one pass takes the slot');
select is(pg_temp.sc('outsider', format('select public.extra_channel_slot_take(%L, %L, 300)::text', 'pass', '00000000-0000-4000-8000-00000000000b')), 'false', 'K38: a second pass does not');
select pg_temp.sc('outsider', format('select public.extra_channel_slot_done(%L, %L)::text', 'pass', '00000000-0000-4000-8000-00000000000a'));
select is(pg_temp.sc('outsider', format('select public.extra_channel_slot_take(%L, %L, 300)::text', 'daily', '00000000-0000-4000-8000-00000000000a')), 'true', 'K39: the daily comparison runs');
select pg_temp.sc('outsider', format('select public.extra_channel_slot_done(%L, %L)::text', 'daily', '00000000-0000-4000-8000-00000000000a'));
select is(pg_temp.sc('outsider', format('select public.extra_channel_slot_take(%L, %L, 300)::text', 'daily', '00000000-0000-4000-8000-00000000000b')), 'false', 'K40: and not again the same day');
select is(pg_temp.sc('hook', format('select public.extra_channel_slot_take(%L, %L, 300)::text', 'pass', '00000000-0000-4000-8000-00000000000c')), 'ERR:42501', 'K41: the worker only');
select pg_temp.sc('outsider', format('select public.ops_extra_channel_report(%L, %L, %L)::text', tests.tid('a'), 'too_few', 'The client holds 1 channel fewer than paid for.'));
select pg_temp.sc('outsider', format('select public.ops_extra_channel_report(%L, %L, %L)::text', tests.tid('a'), 'too_few', 'The client holds 1 channel fewer than paid for.'));
select is((select count(*) from admin.alerts where kind = 'extra_channel' and acknowledged_at is null), 1::bigint, 'K42: one alert per client and word');
select is((select count(*) from admin.alerts where kind = 'telephony_setting'), 0::bigint, 'K43: never the recording check''s alert');

-- L. the review of the one-writer design: the key before any check, refunds without a read, a safe rebase, a paused line resumes through checking
select is(pg_temp.j(pg_temp.sc('a_owner', format('select public.extra_line_by_key(%L, %L)::text', tests.tid('a'), 'key_a_00006')), 'replayed'), 'true', 'L1: a repeated press finds its line first');
select is(pg_temp.sc('a_owner', format('select public.extra_line_by_key(%L, %L)::text', tests.tid('a'), 'key_a_99999')), null, 'L2: a new key finds nothing');
select is(pg_temp.sc('a_admin', format('select public.extra_line_by_key(%L, %L)::text', tests.tid('a'), 'key_a_00006')), 'ERR:42501', 'L3: the Owner only');

select throws_ok(format('select app.operator_extra_channel_rebase(%L, %L)', tests.tid('a'), 'nothing is held but someone asked anyway'), 'SM954', null, 'L4: no rebase without a hold');
update telephony.business_clients set channel_hold = 'hand_change', channel_seen = 2 where tenant_id = tests.tid('a');
select throws_ok(format('select app.operator_extra_channel_rebase(%L, %L)', tests.tid('a'), 'the portal shows two channels only'), 'SM954', null, 'L5: never below the shop''s own channel and its paid lines (2 < 1 + 2)');
update telephony.business_clients set channel_hold = null, channel_seen = 6 where tenant_id = tests.tid('a');

create temp table l1 as select pg_temp.buy('a_owner', 'a', 'key_a_00012') as j;
update pricing.extra_lines set checking_since = now() - interval '16 minutes' where id = (select (j::jsonb ->> 'id')::uuid from l1);
create temp table bl1 as select pg_temp.bal() as b;
select is(pg_temp.sc('outsider', 'select public.extra_channel_expire()::text'), '1', 'L6: refunded at the start of a pass, without any read');
select is(pg_temp.bal() - (select b from bl1), 19900::bigint, 'L7: the first month went back');
select is(pg_temp.sc('hook', 'select public.extra_channel_expire()::text'), 'ERR:42501', 'L8: the worker only');

update pricing.extra_lines set status = 'paused', paused_at = now(), paid_until = now() - interval '1 day' where id = (select (j::jsonb ->> 'id')::uuid from k2);
select pg_temp.renew();
select is((select channel_state || '/' || status || '/' || (channel_ref like 'resume-%')::text from pricing.extra_lines where id = (select (j::jsonb ->> 'id')::uuid from k2)), 'checking/active/true', 'L9: a paused line paid again resumes through checking, never straight to working');
update pricing.extra_lines set checking_since = now() - interval '16 minutes' where id = (select (j::jsonb ->> 'id')::uuid from k2);
create temp table bl2 as select pg_temp.bal() as b;
select pg_temp.sc('outsider', 'select public.extra_channel_expire()::text');
select is(pg_temp.bal() - (select b from bl2), 19900::bigint, 'L10: the month paid on resuming is refunded too (its own refund key, never swallowed by the first month''s)');

-- M. review 4: a short client is timed, the previous count kept, shops ordered by their last read, keys are per shop
update telephony.business_clients set channel_short_since = null, channel_prev = null where tenant_id = tests.tid('a');
select is(pg_temp.j(pg_temp.obs(1, true), 'short_minutes'), '0', 'M1: the client holds fewer than the working lines need: timed from now');
update telephony.business_clients set channel_short_since = now() - interval '61 minutes' where tenant_id = tests.tid('a');
select is(pg_temp.j(pg_temp.st('hook'), 'short_minutes'), '61', 'M2: an hour later the worker alerts');
select ok(pg_temp.j(pg_temp.st('hook'), 'prev') is not null, 'M3: the count before the last change is kept');
select is(pg_temp.sc('b_owner', format('select public.extra_line_by_key(%L, %L)::text', tests.tid('b'), 'key_a_00006')), null, 'M4: another shop''s same key is not this shop''s line');

-- N. the last review: more than wanted is timed (not while calls hold it up), the count before is expected, the order of the next pass
update telephony.business_clients set channel_over_since = null where tenant_id = tests.tid('a');
select is(pg_temp.j(pg_temp.obs(9, true), 'over_minutes'), '0', 'N1: more channels than wanted and than the calls need: timed from now');
select is(pg_temp.j(pg_temp.obs(9, true), 'over_minutes'), '0', 'N2: still timed from the first time (not reset by the next read)');
select is(pg_temp.j(pg_temp.st('hook'), 'prev') || '/' || coalesce(pg_temp.j(pg_temp.obs(1), 'odd'), 'false'), '1/false', 'N3: the count before the last change is an expected count (no odd read)');
select is(pg_temp.j(pg_temp.obs(1, true), 'over_minutes'), null, 'N4: back at or below wanted: no longer timed');
insert into telephony.business_clients (tenant_id, client_id, account_type, state, created_by, channel_base, channel_seen_at) values (tests.tid('b'), 5912, 'business', 'verified', tests.uid('b_owner'), 1, now() - interval '1 hour');
update telephony.business_clients set channel_seen_at = now() where tenant_id = tests.tid('a');
select is((pg_temp.sc('outsider', 'select public.extra_channel_clients()::text')::jsonb -> 0 ->> 'tenant_id'), tests.tid('b')::text, 'N5: the shop read longest ago comes first');
select pg_temp.sc('outsider', format('select public.extra_channel_touch(%L)::text', tests.tid('b')));
select is((pg_temp.sc('outsider', 'select public.extra_channel_clients()::text')::jsonb -> 0 ->> 'tenant_id'), tests.tid('a')::text, 'N6: a shop whose step failed is touched and goes to the back');
update telephony.business_clients set channel_seen_at = now() - interval '1 minute' where tenant_id = tests.tid('b');   -- one test transaction has one clock
update telephony.business_clients set channel_seen_at = now() - interval '2 minutes' where tenant_id = tests.tid('a');
select pg_temp.sc('outsider', format('select public.extra_channel_hold(%L, %L)::text', tests.tid('a'), 'client_mismatch'));
select is((pg_temp.sc('outsider', 'select public.extra_channel_clients()::text')::jsonb -> 0 ->> 'tenant_id'), tests.tid('b')::text, 'N7: a held shop goes to the back too');
select pg_temp.sc('outsider', format('select public.extra_channel_hold(%L, null)::text', tests.tid('a')));
select is(pg_temp.sc('hook', format('select public.extra_channel_touch(%L)::text', tests.tid('a'))), 'ERR:42501', 'N8: the worker only');

-- I. nobody writes the table directly
select is(has_table_privilege('authenticated', 'pricing.extra_lines', 'insert') or has_table_privilege('authenticated', 'pricing.extra_lines', 'update') or has_table_privilege('authenticated', 'pricing.extra_lines', 'delete'), false, 'I1: no direct write');
select is(pg_temp.sc('a_owner', format($q$insert into pricing.extra_lines (tenant_id, price_paise, paid_until, buy_key, created_by) values (%L, 0, now(), 'key_direct_1', %L)$q$, tests.tid('a'), tests.uid('a_owner'))), 'ERR:42501', 'I2: a member cannot insert one');
select ok((select relrowsecurity and relforcerowsecurity from pg_class where oid = 'pricing.extra_lines'::regclass), 'I3: row level security is on and forced');
select ok(exists (select 1 from pg_policy where polrelid = 'pricing.extra_lines'::regclass and polcmd = 'r'), 'I4: members have a rule for reading');
select * from finish();
