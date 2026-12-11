-- Credits never expire (migration 20261231997931, owner decision 10 Dec 2026): every credit lot, whatever its source, gets a far end date (36500 days, never null);
-- the lots that are still running move to it; a lot that has already ended is left alone; the balance and the order of spending do not change.
begin;
select no_plan();
select tests.seed_two_tenants();

-- A. every source gets the far date
select pricing.credit(tests.tid('a'), 'free_start', 'free_start', 10000);
select pricing.credit(tests.tid('a'), 'topup', 'pay_365_topup', 20000);
select pricing.credit(tests.tid('a'), 'refund', 'xline:365', 3000);
select pricing.credit(tests.tid('a'), 'adjustment', 'goodwill:365', 4000);
select is((select count(*) from pricing.wallet_lots where tenant_id = tests.tid('a') and expires_at > now() + interval '36499 days'), 4::bigint, 'A1: free start, top-up, refund and goodwill lots all end 36500 days out');
select is((select count(*) from pricing.wallet_lots where tenant_id = tests.tid('a') and expires_at is null), 0::bigint, 'A2: no lot has a null end date');
select is(pricing.balance_of(tests.tid('a'))::text, '37000', 'A3: the balance counts all four lots');
select is(position('lot_days' in pg_get_functiondef('pricing.credit(uuid,text,text,bigint)'::regprocedure)), 0, 'A4: pricing.credit does not read lot_days any more');
select is(position('debt_paid_paise' in pg_get_functiondef('pricing.credit(uuid,text,text,bigint)'::regprocedure)) > 0, true, 'A5: the debt rule is still in the function');

-- B. the data step of the migration, run on lots made the old way (a running free start, a running goodwill lot, an ended refund, a top-up): same statement as the migration
insert into pricing.wallet_lots (tenant_id, source, ref, amount_paise, remaining_paise, created_at, expires_at) values
  (tests.tid('b'), 'free_start', 'free_start', 5000, 5000, now() - interval '10 days', now() + interval '80 days'),
  (tests.tid('b'), 'adjustment', 'goodwill:365old', 700, 700, now() - interval '20 days', now() + interval '70 days'),
  (tests.tid('b'), 'refund', 'xline:365old', 500, 500, now() - interval '100 days', now() - interval '10 days'),
  (tests.tid('b'), 'topup', 'pay_365_old', 9000, 9000, now() - interval '5 days', now() + interval '36495 days');
select is(pricing.balance_of(tests.tid('b'))::text, '14700', 'B1: before: the ended lot is not in the balance');
update pricing.wallet_lots
   set expires_at = created_at + interval '36500 days'
 where source in ('free_start', 'refund', 'adjustment')
   and expires_at > now()
   and expires_at < created_at + interval '36500 days';
select is((select expires_at = created_at + interval '36500 days' from pricing.wallet_lots where tenant_id = tests.tid('b') and source = 'free_start'), true, 'B2: the running free start moved to created + 36500 days');
select is((select expires_at = created_at + interval '36500 days' from pricing.wallet_lots where tenant_id = tests.tid('b') and ref = 'goodwill:365old'), true, 'B3: the running goodwill lot moved');
select is((select expires_at < now() from pricing.wallet_lots where tenant_id = tests.tid('b') and ref = 'xline:365old'), true, 'B4: the lot that had already ended stays ended (not brought back)');
select is((select expires_at = created_at + interval '36500 days' from pricing.wallet_lots where tenant_id = tests.tid('b') and ref = 'pay_365_old'), true, 'B5: the top-up was already at created + 36500 days and is unchanged');
select is(pricing.balance_of(tests.tid('b'))::text, '14700', 'B6: the balance did not change');
select is((select sum(remaining_paise)::text from pricing.wallet_lots where tenant_id = tests.tid('b')), '15200', 'B7: no amount changed (the ended lot keeps its 500)');

-- C. spending still takes the earlier lot first: the free start (created 10 days ago) before the top-up (created 5 days ago), the older goodwill lot (20 days) before both
select is(pricing.spend(tests.tid('b'), 600), 0::bigint, 'C1: a spend of 600 is fully taken');
select is((select remaining_paise from pricing.wallet_lots where tenant_id = tests.tid('b') and ref = 'goodwill:365old'), 100::bigint, 'C2: the oldest running lot is spent first');
select is((select remaining_paise from pricing.wallet_lots where tenant_id = tests.tid('b') and source = 'free_start'), 5000::bigint, 'C3: the free start is not touched yet');
select is(pricing.spend(tests.tid('b'), 5100), 0::bigint, 'C4: then the free start');
select is((select remaining_paise from pricing.wallet_lots where tenant_id = tests.tid('b') and ref = 'pay_365_old'), 9000::bigint, 'C5: the later top-up comes last');

-- D. free credits go first even when a paid top-up is OLDER than them (with one far end date for every lot, age alone would spend the paid credit first)
delete from pricing.wallet_lots where tenant_id = tests.tid('b');
insert into pricing.wallet_lots (tenant_id, source, ref, amount_paise, remaining_paise, created_at, expires_at) values
  (tests.tid('b'), 'topup', 'pay_old_first', 9000, 9000, now() - interval '40 days', now() + interval '36460 days'),
  (tests.tid('b'), 'free_start', 'free_start', 1000, 1000, now() - interval '3 days', now() + interval '36497 days'),
  (tests.tid('b'), 'adjustment', 'goodwill:new', 500, 500, now() - interval '2 days', now() + interval '36498 days'),
  (tests.tid('b'), 'refund', 'xline:new', 200, 200, now() - interval '1 day', now() + interval '36499 days');
select is(pricing.spend(tests.tid('b'), 1600), 0::bigint, 'D1: a spend is fully taken');
select is((select string_agg(ref || '=' || remaining_paise, ',' order by created_at) from pricing.wallet_lots where tenant_id = tests.tid('b')), 'pay_old_first=9000,free_start=0,goodwill:new=0,xline:new=100',
          'D2: the free start, then goodwill, then the refund are spent; the older paid top-up is not touched');
select is(pricing.spend(tests.tid('b'), 300), 0::bigint, 'D3: then the top-up');
select is((select remaining_paise from pricing.wallet_lots where tenant_id = tests.tid('b') and ref = 'pay_old_first'), 8800::bigint, 'D4: only what the free credits could not cover comes from it');

select * from finish();
rollback;
