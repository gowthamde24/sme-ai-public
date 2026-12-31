-- The LIVE rent pass with 998904 (money review 3, R1): one archived business, one released number, one number past its VoiceLink end and one paying number in
-- the SAME run: three held, nothing taken from them, one alert; the paying one charged. Then 998904 rolled back (its own rollback text) and the pass runs again.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('outsider@test.local');

create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal1'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.pass() returns jsonb language sql as $$ select pg_temp.sc('outsider', 'select public.number_rent_renew(50)::text')::jsonb $$;
create function pg_temp.nid(p text) returns uuid language sql as $$ select id from public.phone_numbers where number = p $$;

-- a third business for the archived case (two numbers per tenant would share one wallet)
insert into public.tenants (id, name, slug) values (tests.rid('tc'), 'Archived Shop', 'archived-shop-535');
insert into public.phone_numbers (tenant_id, number) values
  (tests.tid('a'), '+918044440601'),   -- paying
  (tests.tid('b'), '+918044440602'),   -- released purchase
  (tests.rid('tc'), '+918044440603'),  -- archived business
  (tests.tid('b'), '+918044440604');   -- past its VoiceLink end
select app.operator_set_number_rent(true);
select pg_temp.pass();
update pricing.number_rent set paid_until = now() - interval '1 hour';
select pricing.credit(t, 'topup', 'dead_' || t::text, 100000) from unnest(array[tests.tid('a'), tests.tid('b'), tests.rid('tc')]) t;
insert into ops.number_purchases (tenant_id, requested_by, number, kind, state) values (tests.tid('b'), tests.uid('b_owner'), '+918044440602', 'landline', 'released');
update public.tenants set archived_at = now() where id = tests.rid('tc');
insert into ops.voicelink_expiries (number, expiry) values ('+918044440604', (now() at time zone 'Asia/Kolkata')::date - 3);

select is(pg_temp.pass() ->> 'renewed', '1', 'R1 one run: only the paying number is charged');
select is(pricing.balance_of(tests.tid('a')), 50100::bigint, 'R2 the paying business paid one month');
select is(pricing.balance_of(tests.tid('b')), 100000::bigint, 'R3 nothing taken for the released number or the one past its end');
select is(pricing.balance_of(tests.rid('tc')), 100000::bigint, 'R4 nothing taken from the archived business');
select is((select string_agg(right(n.number, 2) || ':' || r.status || ':' || r.renew, ',' order by n.number) from pricing.number_rent r join public.phone_numbers n on n.id = r.phone_number_id),
          '01:active:true,02:held:false,03:held:false,04:held:false', 'R5 the three dead numbers are held and not renewed');
select is((select count(*)::int from ops.voicelink_alerts where kind = 'rent_skipped_dead'), 1, 'R6 one alert for the team (one a day)');
select is(pg_temp.pass() ->> 'renewed', '0', 'R7 the next run takes nothing more');

-- money check 4 (517 / 729): a dead number leaves VoiceLink's list, so its own row stops being refreshed; what counts is that the pass itself is fresh
update pricing.number_rent set status = 'active', renew = true, held_at = null, paid_until = now() - interval '1 hour' where phone_number_id = pg_temp.nid('+918044440604');
update ops.voicelink_expiries set expiry = (now() at time zone 'Asia/Kolkata')::date - 18, seen_at = now() - interval '18 days' where number = '+918044440604';
insert into ops.voicelink_expiries (number, expiry) values ('+918044440601', (now() at time zone 'Asia/Kolkata')::date + 20);   -- another number, seen just now: the pass runs
select is(pg_temp.pass() ->> 'renewed', '0', 'R8 the end passed 18 days ago, its own row is old, the pass is fresh: dead, nothing taken');
select is(pricing.balance_of(tests.tid('b')), 100000::bigint, 'R8b not a rupee from that business');
-- the pass itself stopped (every row old): nothing is known for sure, the number is charged as usual
update ops.voicelink_expiries set seen_at = now() - interval '5 days';
update pricing.number_rent set status = 'active', renew = true, held_at = null, paid_until = now() - interval '1 hour' where phone_number_id = pg_temp.nid('+918044440604');
select is(pg_temp.pass() ->> 'renewed', '1', 'R8c when the pass has not run for days, nothing counts as dead (the usual rent)');
-- (L3) the end passed at midnight, the newest list was read before that: the number may still be there, nothing counts as dead
update ops.voicelink_expiries set expiry = (now() at time zone 'Asia/Kolkata')::date - 1 where number = '+918044440604';
update ops.voicelink_expiries set seen_at = (((now() at time zone 'Asia/Kolkata')::date)::timestamp at time zone 'Asia/Kolkata') - interval '1 hour';
update pricing.number_rent set status = 'active', renew = true, held_at = null, paid_until = now() - interval '1 hour' where phone_number_id = pg_temp.nid('+918044440604');
select is(pg_temp.pass() ->> 'renewed', '1', 'R8d a list read before the end passed proves nothing: the usual rent (L3)');

-- 998904 rolled back (the text of docs/releases/rollback-998904-rent-pass-fair.sql), then the pass again
do $$
declare
  v_def text := pg_get_functiondef('public.number_rent_renew(integer)'::regprocedure);
  v_i   integer := position('for r in select * from pricing.number_rent x where x.paid_until <= now()' in v_def);
  v_j   integer := position('      continue;' || chr(10) || '    end if;' in v_def);
begin
  execute substr(v_def, 1, v_i - 1)
       || $q$for r in select * from pricing.number_rent x where x.paid_until <= now() and (x.renew or x.status <> 'held') order by x.paid_until, x.phone_number_id limit p_limit for update skip locked loop$q$
       || substr(v_def, v_j + length('      continue;' || chr(10) || '    end if;'));
end $$;
select is(position('money review' in pg_get_functiondef('public.number_rent_renew(integer)'::regprocedure)), 0, 'R9 rolled back: the earlier pass');
update pricing.number_rent set paid_until = now() - interval '1 hour' where phone_number_id = pg_temp.nid('+918044440601');
select is(pg_temp.pass() ->> 'renewed', '1', 'R10 and it still renews a paying number');

select * from finish();
rollback;
