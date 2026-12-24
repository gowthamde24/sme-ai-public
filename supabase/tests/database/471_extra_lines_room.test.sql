-- Never sell more extra lines than the phone server can carry (migration 20261231998811): 10 lines a shop in all, staff's own limit still goes first; the most extra lines sold to ALL
-- shops together is set only by a server account; one more is refused BEFORE any charge (SM959); included lines are not counted; the team is told once, without a shop's name.
-- Two real connections buying in the same second: tests/integration/test_extra_channel_db.py.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('outsider@test.local');
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
values (tests.uid('hook'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'hook@test.local', now(), '{}'::jsonb, now(), now());
select app.operator_register_billing_webhook('hook@test.local');

create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal1'); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.buy(p_shop text, p_key text) returns text language plpgsql as $$
declare v text := pg_temp.sc(p_shop || '_owner', format('select public.extra_line_buy(%L, %L)::text', tests.tid(p_shop), p_key));
begin return case when v like 'ERR:%' then v else (v::jsonb) ->> 'channel_state' end; end $$;
create function pg_temp.room(p_user text, p_max integer, p_refused boolean default false) returns text language plpgsql as $$
declare v text := pg_temp.sc(p_user, format('select public.extra_lines_room(%s, 4, %L)::text', p_max, p_refused));
begin return case when v like 'ERR:%' then v else ((v::jsonb) ->> 'sold') || '/' || ((v::jsonb) ->> 'max') || '/' || ((v::jsonb) ->> 'told') end; end $$;
create function pg_temp.get(p_shop text, p_key text) returns text language plpgsql as $$
begin return (pg_temp.sc(p_shop || '_owner', format('select public.extra_lines_get(%L)::text', tests.tid(p_shop)))::jsonb) ->> p_key; end $$;

insert into public.phone_numbers (tenant_id, number) values (tests.tid('a'), '+918044440301'), (tests.tid('b'), '+918044440302');
select pricing.credit(tests.tid('a'), 'topup', 'pay_room_a', 1000000), pricing.credit(tests.tid('b'), 'topup', 'pay_room_b', 1000000);
select app.operator_set_extra_lines(true);

-- A. ten lines in all; staff's own limit still goes first
select is(pg_temp.get('a', 'cap'), '10', 'A1: a shop may have 10 lines');
select is(pg_temp.get('a', 'total'), '1', 'A2: it starts with one');
select app.operator_set_line_cap(tests.tid('b'), 12);
select is(pg_temp.get('b', 'cap'), '12', 'A3: a limit set by staff goes first');

-- B. nobody said how many may be sold: none, and nothing is charged
select is(pg_temp.buy('a', 'room_a_0001'), 'ERR:SM959', 'B1: without a number from the API nothing is sold');
select is(pricing.balance_of(tests.tid('a')), 1000000::bigint, 'B2: nothing was charged');
select is(app.extra_lines_sold(), 0, 'B3: no line was written');
select is((select count(*) from pricing.usage where kind = 'line'), 0::bigint, 'B4: nothing on the statement');

-- C. only a server account sets the number
select is(pg_temp.room('a_owner', 100), 'ERR:42501', 'C1: an Owner can''t make room');
select is((select sold_max from ops.line_settings), null, 'C2: nothing changed');
select is(pg_temp.room('hook', -1), 'ERR:22023', 'C3: not below 0');
select is(pg_temp.room('hook', 2), '0/2/false', 'C4: the API''s server account does');
select is(pg_temp.room('outsider', 2), '0/2/false', 'C5: and the worker');
select is(has_function_privilege('anon', 'public.extra_lines_room(integer,integer,boolean)', 'execute'), false, 'C6: not a stranger');
select is(has_function_privilege('authenticated', 'app.extra_lines_sold()', 'execute'), false, 'C7: the count is internal');

-- D. two shops share the room; the included lines are not counted
select is(pg_temp.buy('a', 'room_a_0002'), 'checking', 'D1: the first');
select ok(exists (select 1 from pg_locks l where l.locktype = 'advisory' and l.pid = pg_backend_pid() and l.granted and l.objsubid = 1
                     and ((l.classid::bigint << 32) | l.objid::bigint) = hashtextextended('extra_lines:room', 0)), 'D2: a purchase holds the one lock for all shops to the end of its transaction');
select is(pg_temp.buy('b', 'room_b_0001'), 'checking', 'D3: the second, another shop (two included lines are not counted)');
select is(pg_temp.buy('b', 'room_b_0002'), 'ERR:SM959', 'D4: no room for a third');
select is(pg_temp.buy('a', 'room_a_0003'), 'ERR:SM959', 'D5: for any shop');
select is(pricing.balance_of(tests.tid('a'))::text || '/' || pricing.balance_of(tests.tid('b')), '980100/980100', 'D6: only the two sold lines were charged');
select is((select count(*) from pricing.usage where kind = 'line'), 2::bigint, 'D7: two charges on the statements');
select is(pg_temp.buy('a', 'room_a_0002'), 'checking', 'D8: a repeated press is still its own line');

-- E. what counts: a paused line does, an ended one does not; a renewal is never refused
update pricing.extra_lines set status = 'paused', paused_at = now() where buy_key = 'room_a_0002';
select is(app.extra_lines_sold(), 2, 'E1: a paused line comes back by itself: it keeps its place');
update pricing.extra_lines set status = 'ended', ended_at = now(), channel_state = 'failed', checking_since = null where buy_key = 'room_a_0002';
select is(app.extra_lines_sold(), 1, 'E2: an ended line gives its place back');
select is(pg_temp.buy('a', 'room_a_0004'), 'checking', 'E3: and it can be sold again');
select is(pg_temp.room('hook', 0), '2/0/false', 'E4: the server became smaller than what is sold');
update pricing.extra_lines set channel_state = 'bought', checking_since = null, paid_until = now() - interval '1 hour' where buy_key = 'room_b_0001';
select is(pg_temp.sc('outsider', 'select public.extra_lines_renew(50)::text')::jsonb ->> 'renewed', '1', 'E5: a line that is due is renewed all the same');

-- F. a shop goes from 1 to 10 lines, not to 11; the limit of the shop is said first
select pg_temp.room('hook', 100);
select is((select string_agg(pg_temp.buy('a', 'room_a_1' || lpad(i::text, 3, '0')), ',' order by i) from generate_series(1, 8) i), 'checking,checking,checking,checking,checking,checking,checking,checking', 'F1: up to nine extra lines');
select is(pg_temp.buy('a', 'room_a_1009'), 'ERR:SM955', 'F2: the eleventh line in all is refused: at its limit');
select is(pg_temp.get('a', 'can_add'), 'false', 'F3: the screen knows');
select pg_temp.room('hook', 0);
select is(pg_temp.buy('a', 'room_a_1010'), 'ERR:SM955', 'F4: "at your limit" goes before "no room"');

-- G. the team is told once, with counts only
select is((select count(*) from admin.alerts where key like 'xlines:near:%'), 1::bigint, 'G1: many sold: one alert');
select is(pg_temp.room('hook', 100), '10/100/false', 'G2: not again while it is open');
select is(pg_temp.room('hook', 10, true), '10/10/true', 'G3: a purchase refused: its own alert');
select is(pg_temp.room('hook', 10, true), '10/10/false', 'G4: once');
select is((select detail from admin.alerts where key like 'xlines:full:%'),
          '10 extra lines are sold to all shops together; the most is 10. A purchase was refused and nothing was charged. More room needs a higher call limit on the phone server.', 'G5: counts only: no shop, no number');
select is((select string_agg(severity, ',' order by key) from admin.alerts where key like 'xlines:%'), 'over,warn', 'G6: the refusal is the more serious one');

-- H. a line that got no channel: the screen can say that the money came back
update pricing.extra_lines set started_at = now() - interval '2 hours' where tenant_id = tests.tid('b');
update ops.line_settings set sold_max = 100 where only_row;
select is(pg_temp.get('b', 'last_not_added'), 'false', 'H1: nothing was refunded');
create temp table hb as select pricing.balance_of(tests.tid('b')) as b;
select is(pg_temp.buy('b', 'room_b_0009'), 'checking', 'H2: bought, being added');
select is(pg_temp.get('b', 'last_not_added'), 'false', 'H3: not while it is being added');
select is(pg_temp.sc('outsider', format('select public.extra_channel_refuse_newest(%L)::text', tests.tid('b'))), '1', 'H4: no channel for it: the worker refunds it');
select is(pricing.balance_of(tests.tid('b')), (select b from hb), 'H5: the money is back');
select is(pg_temp.get('b', 'last_not_added'), 'true', 'H6: and the screen is told');
update pricing.extra_lines set ended_at = now() - interval '25 hours' where buy_key = 'room_b_0009';
select is(pg_temp.get('b', 'last_not_added'), 'false', 'H7: for one day');
update pricing.extra_lines set ended_at = now(), cancel_at_period_end = true where buy_key = 'room_b_0009';
select is(pg_temp.get('b', 'last_not_added'), 'false', 'H8: not when the Owner cancelled it');
update pricing.extra_lines set cancel_at_period_end = false, started_at = now() - interval '2 minutes', ended_at = now() - interval '1 minute' where buy_key = 'room_b_0009';
select is(pg_temp.buy('b', 'room_b_0010') || '/' || pg_temp.get('b', 'last_not_added'), 'checking/false', 'H9: nor after a newer purchase');
update pricing.extra_lines set started_at = now() - interval '3 days', ended_at = now() - interval '1 minute' where buy_key = 'room_b_0009';
update pricing.extra_lines set started_at = now() - interval '2 hours' where buy_key = 'room_b_0010';
select is(pg_temp.get('b', 'last_not_added'), 'true', 'H10: an older line, paused and paid again, got no channel: said, although a newer line exists');

-- I. what our own pool ordered today and this month: the API names a time only when an order is still possible
select is((pg_temp.sc('hook', 'select public.extra_lines_room(10, 100)::text')::jsonb) - 'sold' - 'max' - 'told', '{"orders_today": 0, "channels_month": 0}'::jsonb, 'I1: nothing ordered');
insert into ops.channel_buys (bought_at, channels) values (now(), 2), (date_trunc('month', now()) - interval '1 hour', 3);
select is((pg_temp.sc('hook', 'select public.extra_lines_room(10, 100)::text')::jsonb) - 'sold' - 'max' - 'told', '{"orders_today": 1, "channels_month": 2}'::jsonb, 'I2: today''s order and its two channels; last month''s is not counted');
select * from finish();
rollback;
