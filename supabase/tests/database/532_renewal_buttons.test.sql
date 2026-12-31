-- Number renewal part 4 (migration 20261231998900): the customer's own "Stop renewing" / "Keep renewing" and "Renew now".
--   A who may   B stop and keep   C renew now: active, held, short of credits, never twice for one month   D the answer's shape
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('outsider@test.local');

create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.nid() returns uuid language sql as $$ select id from public.phone_numbers where number = '+918044440401' $$;
create function pg_temp.stop(p_user text, p_renew boolean, p_aal text default 'aal2') returns text language sql as $$
  select pg_temp.sc(p_user, format('select public.number_renewal_set(%L, %L, %L)::text', tests.tid('a'), pg_temp.nid(), p_renew), p_aal) $$;
create function pg_temp.now_(p_user text default 'a_owner', p_aal text default 'aal2') returns text language sql as $$
  select pg_temp.sc(p_user, format('select public.number_renew_now(%L, %L)::text', tests.tid('a'), pg_temp.nid()), p_aal) $$;

insert into public.phone_numbers (tenant_id, number) values (tests.tid('a'), '+918044440401');
select is(pg_temp.stop('a_owner', false), 'ERR:SM977', 'A0 no rent row yet (rent off): nothing to stop');
select app.operator_set_number_rent(true);
select pg_temp.sc('outsider', 'select public.number_rent_renew(50)::text', 'aal1');

-- A
select is(pg_temp.stop('a_admin', false), 'ERR:42501', 'A1 an Admin may not stop renewing');
select is(pg_temp.stop('b_owner', false), 'ERR:42501', 'A2 nor the Owner of another business');
select is(pg_temp.stop('a_owner', false, 'aal1'), 'ERR:SM306', 'A3 the Owner without the second factor may not either');
select is(pg_temp.now_('a_sales'), 'ERR:42501', 'A4 Renew now: Sales may not');

-- B
select is((pg_temp.stop('a_owner', false)::jsonb) ->> 'lifecycle', 'ending', 'B1 the Owner stops renewing: ending');
select ok((pg_temp.stop('a_owner', false)::jsonb) ->> 'ends_on' ~ '^\d{4}-\d{2}-\d{2}$', 'B2 with the day it ends (and stopping twice changes nothing)');
select is((select count(*)::int from public.audit_events where tenant_id = tests.tid('a') and action = 'number.renewal_stopped'), 1, 'B3 one audit row');
select is((pg_temp.stop('a_owner', true)::jsonb) ->> 'renewal', 'on', 'B4 keep renewing again');
update pricing.number_rent set status = 'held', held_at = now() where phone_number_id = pg_temp.nid();
select is(pg_temp.stop('a_owner', false), 'ERR:SM976', 'B5 a number waiting for credits cannot stop renewing (add credits first)');

-- C
select is(pg_temp.now_(), 'ERR:SM978', 'C1 Renew now with no credits: refused, nothing changes');
select is((select status from pricing.number_rent where phone_number_id = pg_temp.nid()), 'held', 'C2 still held');
select pricing.credit(tests.tid('a'), 'topup', 'btn_1', 100000);
select is((pg_temp.now_()::jsonb) ->> 'lifecycle', 'active', 'C3 Renew now: a held number is active again at once');
select is(pricing.balance_of(tests.tid('a')), 50100::bigint, 'C4 one month''s rent left the credits');
select ok((select paid_until between now() + interval '27 days' and now() + interval '32 days' from pricing.number_rent where phone_number_id = pg_temp.nid()), 'C5 paid one month from now');
select is((pg_temp.sc('outsider', 'select public.number_rent_renew(50)::text', 'aal1')::jsonb) ->> 'renewed', '0', 'C6 the rent pass takes nothing more');
select is((pg_temp.now_()::jsonb) ->> 'lifecycle', 'active', 'C7 a second press right after (or a second tab): nothing more');
select is(pricing.balance_of(tests.tid('a')), 50100::bigint, 'C8 one month only');
-- due within 7 days: Renew now pays one month further, from the paid-until date
update pricing.number_rent set paid_until = now() + interval '3 days' where phone_number_id = pg_temp.nid();
create temp table before as select paid_until from pricing.number_rent where phone_number_id = pg_temp.nid();
select is((pg_temp.now_()::jsonb) ->> 'lifecycle', 'active', 'C9 due in 3 days: Renew now pays early');
select is((select paid_until from pricing.number_rent where phone_number_id = pg_temp.nid()), (select paid_until + interval '1 month' from before), 'C10 from its paid-until date: no day lost');
select is(pricing.balance_of(tests.tid('a')), 200::bigint, 'C11 a second month left the credits');
select is((select count(*)::int from pricing.usage where tenant_id = tests.tid('a') and kind = 'number_rent'), 2, 'C12 two statement lines, one per month');
select is(pg_temp.now_(), (select app.number_plan_json(pg_temp.nid())::text), 'C13 pressed again: nothing taken (paid more than 7 days ahead)');
-- the automatic rent first, then Renew now in the same minute: one month
update pricing.number_rent set paid_until = now() - interval '1 minute' where phone_number_id = pg_temp.nid();
select pricing.credit(tests.tid('a'), 'topup', 'btn_2', 100000);
select is((pg_temp.sc('outsider', 'select public.number_rent_renew(50)::text', 'aal1')::jsonb) ->> 'renewed', '1', 'C14 the automatic rent takes the month');
select pg_temp.now_();
select is(pricing.balance_of(tests.tid('a')), 50300::bigint, 'C15 Renew now right after takes nothing more');
select is((select count(*)::int from pricing.usage where tenant_id = tests.tid('a') and kind = 'number_rent'), 3, 'C15b every month taken has its statement line (three), none twice');
-- a stopped number renewed by hand: renewing again, and the answer says so
update pricing.number_rent set renew = false where phone_number_id = pg_temp.nid();
select is((pg_temp.now_()::jsonb) ->> 'renewal', 'on', 'C16 a stopped number renewed by hand keeps renewing again (renewal on)');
select is((select count(*)::int from public.audit_events where tenant_id = tests.tid('a') and action = 'number.renewal_kept'), 2, 'C17 and that is recorded');
update pricing.wallet_lots set remaining_paise = 0 where tenant_id = tests.tid('a');
update pricing.number_rent set paid_until = now() + interval '2 days' where phone_number_id = pg_temp.nid();
create temp table before2 as select paid_until, renew, status from pricing.number_rent where phone_number_id = pg_temp.nid();
select is(pg_temp.now_(), 'ERR:SM978', 'C18 credits short: refused');
select is((select (paid_until, renew, status)::text from pricing.number_rent where phone_number_id = pg_temp.nid()), (select (paid_until, renew, status)::text from before2), 'C19 and nothing changed');

-- D
update pricing.number_rent set renew = true where phone_number_id = pg_temp.nid();
select is((select string_agg(k, ',' order by k) from jsonb_object_keys(pg_temp.stop('a_owner', true)::jsonb) k),
          'ends_on,id,lifecycle,number,paid_until,release_on,renewal,renews_on,rent_paise,rent_state,rent_text,type', 'D1 the shape the web reads (rent_state, not state: state stays the calls'' state)');
select is((pg_temp.stop('a_owner', true)::jsonb) ->> 'rent_text', '₹499 a month', 'D2 the price in words');
update pricing.number_rent set status = 'held', held_at = now() where phone_number_id = pg_temp.nid();
update public.phone_numbers set provider = 'voicelink' where id = pg_temp.nid();   -- the list shows our VoiceLink numbers
select is(pg_temp.sc('a_viewer', format('select public.numbers_list(%L) -> 0 ->> ''rent_status''', tests.tid('a'))), 'held', 'D3 (998902) the numbers list says the rent state, so the card can show held');

-- E (money review M6): never for a dead number
update pricing.number_rent set status = 'active', held_at = null, paid_until = now() + interval '2 days' where phone_number_id = pg_temp.nid();
insert into ops.voicelink_expiries (number, expiry) values ('+918044440401', (now() at time zone 'Asia/Kolkata')::date - 1);
select is(pg_temp.now_(), 'ERR:SM979', 'E1 past its VoiceLink end: Renew now refuses (no Rs 499 for a dead number)');
select is(pg_temp.stop('a_owner', true), 'ERR:SM979', 'E2 and Keep renewing too');
delete from ops.voicelink_expiries;
insert into ops.number_purchases (tenant_id, requested_by, number, kind, state) values (tests.tid('a'), tests.uid('a_owner'), '+918044440401', 'landline', 'released');
select is(pg_temp.now_(), 'ERR:SM979', 'E3 a released number: refused');
delete from ops.number_purchases where number = '+918044440401';
update public.tenants set archived_at = now() where id = tests.tid('a');
select ok(pg_temp.now_() in ('ERR:SM979', 'ERR:42501'), 'E4 an archived business: refused');
update public.tenants set archived_at = null where id = tests.tid('a');

select ok(position('money review: only rows this run can pay or must change' in pg_get_functiondef('public.number_rent_renew(integer)'::regprocedure)) > 0, 'F1 (998904) the rent pass picks only rows it can pay or must change');

-- G the renewal state, one check per value (contract: active | due_soon | grace | held | released)
create function pg_temp.rs() returns text language sql as $$ select app.number_plan_json(pg_temp.nid()) ->> 'rent_state' $$;
update pricing.number_rent set status = 'active', renew = true, held_at = null, paid_until = now() + interval '20 days' where phone_number_id = pg_temp.nid();
select is(pg_temp.rs(), 'active', 'G1 active');
update pricing.number_rent set paid_until = now() + interval '5 days' where phone_number_id = pg_temp.nid();
select is(pg_temp.rs(), 'due_soon', 'G2 due_soon (within 7 days)');
update pricing.number_rent set status = 'grace', grace_until = now() + interval '2 days' where phone_number_id = pg_temp.nid();
select is(pg_temp.rs(), 'grace', 'G3 grace');
update pricing.number_rent set status = 'held', held_at = now() where phone_number_id = pg_temp.nid();
select is(pg_temp.rs(), 'held', 'G4 held');
select ok(app.number_plan_json(pg_temp.nid()) ->> 'release_on' ~ '^\d{4}-\d{2}-\d{2}$', 'G4b with its release day');
insert into ops.number_purchases (tenant_id, requested_by, number, kind, state) values (tests.tid('a'), tests.uid('a_owner'), '+918044440401', 'landline', 'released');
select is(pg_temp.rs(), 'released', 'G5 released');
select is(pg_temp.sc('a_viewer', format('select public.numbers_list(%L) -> 0 ->> ''rent_state''', tests.tid('a'))), 'released', 'G6 the numbers list carries the same rent_state');

select * from finish();
rollback;
