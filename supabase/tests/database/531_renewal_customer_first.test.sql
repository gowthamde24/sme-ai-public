-- Number renewal part 1 (migration 20261231998899, review round 1): VoiceLink is paid only when the customer's month reaches the VoiceLink end.
--   A who may ask   B who is never paid for   C paid / stopped / not yet / no early rent   D one renewal at our cost, never twice   E channels by count
--   F payments and the month   G the end as last read   H bad input
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('outsider@test.local');

create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal1'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.gate(p_dids jsonb, p_channels jsonb default '[]') returns jsonb language plpgsql as $$
begin return pg_temp.sc('outsider', format('select public.scheduler_voicelink_renew_gate(%L::jsonb, %L::jsonb)::text', p_dids, p_channels))::jsonb; end $$;
create function pg_temp.one(p_number text, p_expiry date) returns text language plpgsql as $$
declare v jsonb := pg_temp.gate(jsonb_build_array(jsonb_build_object('number', p_number, 'expiry', p_expiry)));
begin return (v->'dids'->0->>'renew') || '/' || (v->'dids'->0->>'why') || '/' || (v->'dids'->0->>'own_cost'); end $$;
create function pg_temp.rid(p_number text) returns uuid language sql as $$ select id from public.phone_numbers where number = p_number $$;

insert into public.phone_numbers (tenant_id, number) values (tests.tid('a'), '+918044440301'), (tests.tid('b'), '+918044440302');
select app.operator_set_number_rent(true);
select pg_temp.sc('outsider', 'select public.number_rent_renew(50)::text');

-- A
select is(pg_temp.sc('a_owner', $q$select public.scheduler_voicelink_renew_gate('[]', '[]')::text$q$), 'ERR:42501', 'A1 only the worker''s account may ask');
select is(pg_temp.sc('anon', $q$select public.scheduler_voicelink_renew_gate('[]', '[]')::text$q$), 'ERR:42501', 'A2 not a visitor either');
select is(pg_temp.sc('a_owner', $q$select public.scheduler_voicelink_renewal_paid(null, 1, array[1::bigint], array['did'], array[current_date], null, null, null)::text$q$), 'ERR:42501', 'A3 nor record a payment');
select is(pg_temp.sc('a_owner', $q$select public.scheduler_voicelink_renewal_begin('[{"purchase_id": 1, "expiry": "2027-01-31", "kind": "did"}]')::text$q$), 'ERR:42501', 'A5 nor write a renewal down');
select is(pg_temp.sc('a_owner', 'select public.scheduler_voicelink_renewal_month()::text'), 'ERR:42501', 'A4 nor read the month');

-- B
insert into ops.renew_allowlist (number, note) values ('+918044449999', 'our test number');
select is(pg_temp.one('+918044449999', current_date + 2), 'true/own_list/false', 'B1 our own short list: renewed');
select is(pg_temp.one('+918044448888', current_date + 2), 'false/no_business/false', 'B2 a number no business holds: not renewed');
insert into ops.number_purchases (tenant_id, requested_by, number, kind, state) values (tests.tid('a'), tests.uid('a_owner'), '+918044447777', 'landline', 'routed');
select is(pg_temp.one('+918044447777', current_date + 2), 'true/setting_up/false', 'B3 a number bought for a business and still being set up: renewed (its first month was paid)');
insert into ops.voicelink_renewal_items (purchase_id, expiry, kind, number, why, state) values (77, current_date - 28, 'did', '+918044447777', 'setting_up', 'paid');
select is(pg_temp.one('+918044447777', current_date + 2), 'false/setting_up_long/false', 'B3b still being set up after one renewal: not again by itself (red to the team)');
update public.tenants set archived_at = now() where id = tests.tid('b');
select is(pg_temp.one('+918044440302', current_date + 2), 'false/archived/false', 'B4 an archived business: not renewed');
update public.tenants set archived_at = null, demo = true where id = tests.tid('b');
select is(pg_temp.one('+918044440302', current_date + 2), 'false/demo/false', 'B5 a demo business: never paid for at VoiceLink');
update public.tenants set demo = false, billing_exempt = true where id = tests.tid('b');
select is(pg_temp.one('+918044440302', current_date + 2), 'false/exempt_not_listed/false', 'B6 a billing-exempt business: only when on our own list');
update public.tenants set billing_exempt = false where id = tests.tid('b');
select app.operator_set_number_rent(false);
select is(pg_temp.one('+918044440301', current_date + 2), 'false/rent_off/false', 'B7 rent not on: the customer pays nothing, so VoiceLink is not paid');
select app.operator_set_number_rent(true);
select is(pg_temp.gate(jsonb_build_array(jsonb_build_object('number', '+918044440301', 'expiry', current_date + 2))) -> 'dids' -> 0 ->> 'tenant_id', tests.tid('a')::text, 'B8 the answer says for which business (one payment per customer)');

-- C
update pricing.number_rent set paid_until = app.voicelink_end(current_date + 2) - interval '2 hours' where phone_number_id = pg_temp.rid('+918044440301');
select is(pg_temp.one('+918044440301', current_date + 2), 'true/paid/false', 'C1 paid until the VoiceLink end day: renewed');
update pricing.number_rent set paid_until = app.voicelink_end(current_date + 2) + interval '1 day' where phone_number_id = pg_temp.rid('+918044440301');
select is(pg_temp.one('+918044440301', current_date + 2), 'true/paid/false', 'C2 paid until a day after the end (low credits or not): renewed, the customer never loses it at the end');
select is(pricing.balance_of(tests.tid('a')), 0::bigint, 'C3 and nothing is taken early: no early rent at all');
update pricing.number_rent set renew = false, paid_until = now() + interval '1 day' where phone_number_id = pg_temp.rid('+918044440301');
select is(pg_temp.one('+918044440301', current_date + 6), 'false/stopped/false', 'C4 stopped and paid only until before the end: not renewed');
update pricing.number_rent set paid_until = app.voicelink_end(current_date + 2) - interval '1 hour' where phone_number_id = pg_temp.rid('+918044440301');
select is(pg_temp.one('+918044440301', current_date + 2), 'true/stopped_paid/false', 'C5 stopped, but paid through the end day: renewed (the month they paid works)');
update pricing.number_rent set renew = true, paid_until = now() + interval '1 day' where phone_number_id = pg_temp.rid('+918044440301');
select is(pg_temp.one('+918044440301', current_date + 6), 'false/not_yet/false', 'C6 the rent falls due before the end and is not due yet: asked again later');

-- D
update pricing.number_rent set status = 'held', held_at = now() - interval '2 days', paid_until = now() - interval '5 days' where phone_number_id = pg_temp.rid('+918044440302');
select is(pg_temp.one('+918044440302', current_date + 2), 'true/own_cost/true', 'D1 the rent fell due before the end and is unpaid: one renewal at our cost');
select is(pg_temp.gate(jsonb_build_array(jsonb_build_object('number', '+918044440302', 'expiry', current_date + 2))) -> 'dids' -> 0 ->> 'unpaid_from', (select to_jsonb(paid_until) #>> '{}' from pricing.number_rent where phone_number_id = pg_temp.rid('+918044440302')), 'D1b the answer names the unpaid month (passed through to the record)');
select is(pg_temp.sc('outsider', format($q$select public.scheduler_voicelink_renewal_begin('[{"purchase_id": 302, "expiry": "%s", "kind": "did", "number": "+918044440302", "why": "own_cost"}]')::text$q$, current_date + 2))::jsonb -> 'pay', '[{"kind": "did", "purchase_id": 302}]'::jsonb, 'D2a written down BEFORE the payment');
select is(pg_temp.sc('outsider', format($q$select public.scheduler_voicelink_renewal_begin('[{"purchase_id": 302, "expiry": "%s", "kind": "did", "number": "+918044440302", "why": "own_cost"}]')::text$q$, current_date + 2))::jsonb -> 'pay', '[]'::jsonb, 'D2b a second pass gets nothing to pay for the same item and end (never twice)');
select is(pg_temp.sc('outsider', format($q$select (public.scheduler_voicelink_renewal_paid(%L, 299, array[302::bigint], array['did'], array[%L::date], array['+918044440302'], array[%L::timestamptz], array[%L::date]) ->> 'own_cost')$q$, tests.tid('b'), current_date + 2, (select paid_until from pricing.number_rent where phone_number_id = pg_temp.rid('+918044440302')), current_date + 2)), '1', 'D2 the worker records the payment, marks the item paid and the own-cost renewal');
select is((select state from ops.voicelink_renewal_items where purchase_id = 302), 'paid', 'D2c the item is paid');
select is(pg_temp.sc('outsider', format($q$select public.scheduler_voicelink_renewal_begin('[{"purchase_id": 302, "expiry": "%s", "kind": "channel", "why": "paid", "amount_inr": 99}]')::text$q$, current_date + 2))::jsonb -> 'pay', '[{"kind": "channel", "purchase_id": 302}]'::jsonb, 'D2d a channel with the same purchase id is its own item (review 3 D)');
select is(pg_temp.sc('outsider', 'select public.scheduler_voicelink_renewal_month()::text'), '398.00', 'D2e the month counts the payment and the written-down channel (review 3 A)');
select is(pg_temp.sc('outsider', format($q$select public.scheduler_voicelink_renewal_begin('[{"purchase_id": 302, "expiry": "%s", "kind": "did", "why": "paid"}]')::text$q$, current_date + 2))::jsonb ->> 'not_applied', '0', 'D2f a fresh payment is not yet "not applied" (only after an hour)');
update ops.voicelink_renewal_items set updated_at = now() - interval '2 hours' where purchase_id = 302 and kind = 'did';
select is(pg_temp.sc('outsider', format($q$select public.scheduler_voicelink_renewal_begin('[{"purchase_id": 302, "expiry": "%s", "kind": "did", "why": "paid"}]')::text$q$, current_date + 2))::jsonb ->> 'not_applied', '1', 'D2g paid an hour ago and VoiceLink still shows that end: not applied (red)');
select is(pg_temp.one('+918044440302', current_date + 2), 'false/not_paid/false', 'D3 never a second time for the same unpaid month');
update pricing.number_rent set held_at = now() - interval '20 days' where phone_number_id = pg_temp.rid('+918044440302');
delete from ops.voicelink_own_cost;
select is(pg_temp.one('+918044440302', current_date + 2), 'false/not_paid/false', 'D3b held long before the end (the end is more than 7 days after the hold): no renewal at our cost (a leaver never costs two months)');
update pricing.number_rent set status = 'active', held_at = null, paid_until = now() - interval '1 hour' where phone_number_id = pg_temp.rid('+918044440302');
select is(pg_temp.one('+918044440302', current_date + 2), 'true/own_cost/true', 'D4 due and not taken yet (the rent pass has not run): the same one renewal at our cost');

-- E: a (paid through the end) = one included line; b is not paid through
delete from ops.voicelink_renewal_items where kind = 'channel' or why in ('own_cost', 'own_list', 'setting_up');   -- (D wrote a channel and own-line numbers for this end; both use lines: checked in E4, E5)
update pricing.number_rent set paid_until = app.voicelink_end(current_date + 2) - interval '1 hour' where phone_number_id = pg_temp.rid('+918044440301');
select is(pg_temp.gate('[]'::jsonb, ('[{"purchase_id": 11, "expiry": "' || (current_date + 2) || '"}, {"purchase_id": 12, "expiry": "' || (current_date + 2) || '"}]')::jsonb) -> 'channels',
          jsonb_build_array(jsonb_build_object('purchase_id', 11, 'renew', true, 'why', 'paid'), jsonb_build_object('purchase_id', 12, 'renew', false, 'why', 'channel_unpaid')),
          'E1 as many channels as paid lines: the first renewed, the second not');
update public.tenants set demo = true where id = tests.tid('a');
select is(pg_temp.gate('[]'::jsonb, ('[{"purchase_id": 11, "expiry": "' || (current_date + 2) || '"}]')::jsonb) -> 'channels' -> 0 ->> 'renew', 'false', 'E2 a demo business''s line is never counted');
select is(pg_temp.gate(jsonb_build_array(jsonb_build_object('number', '+918044449999', 'expiry', current_date + 2)), ('[{"purchase_id": 11, "expiry": "' || (current_date + 2) || '"}]')::jsonb) -> 'channels' -> 0 ->> 'renew', 'true', 'E3 a number renewed from our own list keeps its included line');
insert into ops.voicelink_renewal_items (purchase_id, expiry, kind, why, state) values (99, current_date + 2, 'channel', 'paid', 'paid');
select is(pg_temp.gate('[]'::jsonb, ('[{"purchase_id": 11, "expiry": "' || (current_date + 2) || '"}]')::jsonb) -> 'channels' -> 0 ->> 'renew', 'false', 'E4 a channel of this end renewed by an earlier pass already uses the one paid line (money check 4)');
delete from ops.voicelink_renewal_items where purchase_id = 99;
-- (N1) two passes: our own-list number was renewed with its channel in pass 1; in pass 2 the channel of the same end still has that number's line
insert into ops.voicelink_renewal_items (purchase_id, expiry, kind, number, why, state) values (98, current_date + 2, 'did', '+918044449999', 'own_list', 'paid');
select is(pg_temp.gate('[]'::jsonb, ('[{"purchase_id": 11, "expiry": "' || (current_date + 2) || '"}]')::jsonb) -> 'channels' -> 0 ->> 'renew', 'true', 'E5 an own-list number renewed in an earlier pass keeps its line for this end (N1)');
select is(pg_temp.gate(jsonb_build_array(jsonb_build_object('number', '+918044449999', 'expiry', current_date + 2)),
                       ('[{"purchase_id": 11, "expiry": "' || (current_date + 2) || '"}, {"purchase_id": 12, "expiry": "' || (current_date + 2) || '"}]')::jsonb) -> 'channels' -> 1 ->> 'renew', 'false',
          'E6 the same number in this call and in the ledger is one line, not two');
delete from ops.voicelink_renewal_items where purchase_id = 98;
update public.tenants set demo = false where id = tests.tid('a');

-- F
select is(pg_temp.sc('outsider', 'select public.scheduler_voicelink_renewal_month()::text'), '299.00', 'F1 the month so far (for the monthly limit): the payment (the written-down channel of D2d was cleared for E)');
select is(pg_temp.sc('outsider', $q$select public.scheduler_voicelink_alert_raise('customer_lapse', 'VoiceLink renewals', 'One paying customer number will lapse.', 'over', 1)::text$q$), 'true', 'F6 first lapsing customer: told');
select pg_temp.sc('outsider', $q$select public.scheduler_voicelink_alert_mailed('customer_lapse')::text$q$);
select is(pg_temp.sc('outsider', $q$select public.scheduler_voicelink_alert_raise('customer_lapse', 'VoiceLink renewals', 'One paying customer number will lapse.', 'over', 1)::text$q$), 'false', 'F7 the same count once mailed: not again');
select is(pg_temp.sc('outsider', $q$select public.scheduler_voicelink_alert_raise('customer_lapse', 'VoiceLink renewals', 'Two paying customer numbers will lapse.', 'over', 2)::text$q$), 'true', 'F8 a second lapsing customer the same day: told again (review 3 C)');
select pg_temp.sc('outsider', $q$select public.scheduler_voicelink_alert_mailed('customer_lapse')::text$q$);
select is(pg_temp.sc('outsider', $q$select public.scheduler_voicelink_alert_raise('customer_lapse', 'VoiceLink renewals', 'One paying customer number will lapse.', 'over', 1, array['12'])::text$q$), 'true', 'F9 the first customer named: told (the alert remembers it)');
select pg_temp.sc('outsider', $q$select public.scheduler_voicelink_alert_mailed('customer_lapse')::text$q$);
select is(pg_temp.sc('outsider', $q$select public.scheduler_voicelink_alert_raise('customer_lapse', 'VoiceLink renewals', 'One paying customer number will lapse.', 'over', 1, array['12'])::text$q$), 'false', 'F10 the same customer: not again');
select is(pg_temp.sc('outsider', $q$select public.scheduler_voicelink_alert_raise('customer_lapse', 'VoiceLink renewals', 'One paying customer number will lapse.', 'over', 1, array['31'])::text$q$), 'true', 'F11 the first paid, a second customer lapses the same day (same count): told (9)');
select is(pg_temp.sc('outsider', $q$select public.scheduler_voicelink_alert_raise('customer_lapse', 'VoiceLink renewals', 'x', 'over', 1, array['not a number'])::text$q$), 'ERR:22023', 'F12 only purchase ids');
select is(pg_temp.sc('outsider', $q$select public.scheduler_voicelink_lease('00000000-0000-4000-8000-000000000001', 10)::text$q$), 'true', 'F2 a pass takes the lease');
select is(pg_temp.sc('outsider', $q$select public.scheduler_voicelink_lease('00000000-0000-4000-8000-000000000002', 10)::text$q$), 'false', 'F3 a second pass meanwhile gets none (whatever the clock hour)');
select pg_temp.sc('outsider', $q$select public.scheduler_voicelink_lease_end('00000000-0000-4000-8000-000000000001')::text$q$);
select is(pg_temp.sc('outsider', $q$select public.scheduler_voicelink_lease('00000000-0000-4000-8000-000000000002', 10)::text$q$), 'true', 'F4 after the first ended, the next may');
select is(pg_temp.sc('outsider', $q$select public.scheduler_voicelink_alert_raise('list_empty', 'VoiceLink renewals', 'The renewal list came back empty.', 'over')::text$q$), 'true', 'F5 the new alert words are accepted');

-- G
select is((select expiry from ops.voicelink_expiries where number = '+918044440301'), current_date + 6, 'G1 the VoiceLink end is kept as last read (the latest answer)');
select is(pg_temp.sc('outsider', format($q$select public.scheduler_voicelink_expiries_set('[{"number": "+918044446666", "expiry": "%s"}]')::text$q$, current_date + 40)), '1', 'G2 every end is written on every pass, also far away');

-- H
select is(pg_temp.sc('outsider', $q$select public.scheduler_voicelink_renew_gate('{}', '[]')::text$q$), 'ERR:22023', 'H1 not a list: refused');
select is(pg_temp.sc('outsider', $q$select public.scheduler_voicelink_renew_gate('[{"number": "12345", "expiry": "2027-01-31"}]', '[]')::text$q$), 'ERR:22023', 'H2 not an Indian number: refused');
select is(pg_temp.sc('outsider', $q$select public.scheduler_voicelink_slot_claim('renewals', 60)::text$q$), 'true', 'H3 the hourly slot of the pass can be claimed');

select * from finish();
rollback;
