-- The places of a pass go to people who can be called, and to every shop in turn (migration 20261231998803). Business a has older due people that nobody may call now, business b has one person who waits.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.cn_guards_off();
select tests.open_gate('a');
select tests.open_gate('b');
create function pg_temp.pin(p timestamptz) returns void language plpgsql as $f$ begin execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p::text); end $f$;
select pg_temp.pin('2026-11-03T11:00:00+05:30');
select app.operator_register_scheduler('x5@test.local');
create function pg_temp.pass(p_limit integer default 5) returns jsonb language plpgsql as $$ begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid('x5'), format('select public.scheduler_outreach_run(%s)::text', p_limit))::jsonb; end $$;
create function pg_temp.got(p jsonb) returns text language sql as $$
  select 'a' || count(*) filter (where c ->> 'tenant_id' = tests.tid('a')::text) || ' b' || count(*) filter (where c ->> 'tenant_id' = tests.tid('b')::text) || ' failed' || (p ->> 'failed') from jsonb_array_elements(p -> 'calls') c $$;

insert into public.contacts (id, tenant_id, full_name, phone, phone_consent)
select tests.rid('pa' || n), tests.tid('a'), 'Person ' || n, '+91 97000 1' || lpad(n::text, 4, '0'), 'granted'::public.consent_status from generate_series(1, 40) n
union all select tests.rid('pb'), tests.tid('b'), 'Person b', '+91 97000 20001', 'granted'::public.consent_status;
insert into public.outreach_batches (id, tenant_id, name, goal, channel, language, plan_sha256, created_by, status, approved_by, approved_at)
values (tests.rid('list'), tests.tid('a'), 'Old enquiries', 'general', 'call', 'en', repeat('a', 64), tests.uid('a_owner'), 'running', tests.uid('a_owner'), '2026-11-01');
insert into public.outreach_rules (id, tenant_id, source, action, goal, channel, language, approved_by, approved_at) values
  (tests.rid('rule_a'), tests.tid('a'), 'web', 'call_within_minutes', 'general', 'call', 'en', tests.uid('a_owner'), '2026-11-01'),
  (tests.rid('rule_b'), tests.tid('b'), 'web', 'call_within_minutes', 'general', 'call', 'en', tests.uid('b_owner'), '2026-11-01');
insert into public.outreach_items (id, tenant_id, batch_id, contact_id, status, next_action, next_at)
select tests.rid('ia' || n), tests.tid('a'), tests.rid('list'), tests.rid('pa' || n), 'waiting', 'call', timestamptz '2026-11-03T09:00+05:30' + make_interval(secs => n) from generate_series(1, 40) n;
insert into public.outreach_items (id, tenant_id, rule_id, contact_id, status, next_action, next_at) values (tests.rid('ib'), tests.tid('b'), tests.rid('rule_b'), tests.rid('pb'), 'waiting', 'call', '2026-11-03T10:50+05:30');
create temp table before_times as select id, next_at from public.outreach_items;
-- One scene: change the world, ask, and undo the changes. The answers live in a variable, so undoing them loses nothing, and every check (is) runs outside: pgTAP counts all of them
-- (a "rollback to savepoint" would also take back what pgTAP wrote down, and finish() would say "No tests run").
create function pg_temp.scene(p_change text, p_asks text[]) returns text[] language plpgsql as $scene$
declare
  v_ask text;
  v_one text;
  v_all text[] := '{}';
begin
  begin
    execute p_change;
    foreach v_ask in array p_asks loop
      execute v_ask into v_one;
      v_all := v_all || array[v_one];
    end loop;
    raise exception 'undo the scene' using errcode = 'ZZ999';
  exception when sqlstate 'ZZ999' then
    null;
  end;
  return v_all;
end $scene$;

-- A. people of a paused list take no place, and keep their time
create temp table scene_1 as select pg_temp.scene($change$update public.outreach_batches set status = 'paused', paused_reason = 'owner', paused_at = '2026-11-02T12:00+05:30' where id = tests.rid('list');$change$, array[
  $a$select (pg_temp.got(pg_temp.pass()))::text$a$,
  $a$select ((select count(*)::integer from public.outreach_items i join before_times t using (id) where i.tenant_id = tests.tid('a') and i.next_at = t.next_at and i.status = 'waiting'))::text$a$]) as got;
select is((select got[1] from scene_1), 'a0 b1 failed0', 'A1: 40 older people of a paused list, 5 places: the other shop is called');
select is((select got[2] from scene_1), (40)::text, 'A2: nobody of the paused list was moved');

-- B. the same for a paused rule
create temp table scene_2 as select pg_temp.scene($change$update public.outreach_items set batch_id = null, rule_id = tests.rid('rule_a') where tenant_id = tests.tid('a');
update public.outreach_rules set active = false, paused_reason = 'owner', paused_at = '2026-11-02T12:00+05:30' where id = tests.rid('rule_a');$change$, array[
  $a$select (pg_temp.got(pg_temp.pass()))::text$a$,
  $a$select ((select count(*)::integer from public.outreach_items i join before_times t using (id) where i.tenant_id = tests.tid('a') and i.next_at = t.next_at))::text$a$]) as got;
select is((select got[1] from scene_2), 'a0 b1 failed0', 'B1: people of a paused rule take no place');
select is((select got[2] from scene_2), (40)::text, 'B2: and keep their time');

-- C. a shop that is read-only (archived)
create temp table scene_3 as select pg_temp.scene($change$update public.tenants set archived_at = now() where id = tests.tid('a');$change$, array[
  $a$select (pg_temp.got(pg_temp.pass()))::text$a$,
  $a$select ((select count(*)::integer from public.outreach_items i join before_times t using (id) where i.tenant_id = tests.tid('a') and i.next_at = t.next_at))::text$a$]) as got;
select is((select got[1] from scene_3), 'a0 b1 failed0', 'C1: people of a read-only shop take no place');
select is((select got[2] from scene_3), (40)::text, 'C2: and keep their time');

-- D. a shop outside its calling hours
create temp table scene_4 as select pg_temp.scene($change$insert into public.call_settings (tenant_id, settings, updated_by) values (tests.tid('a'), '{"hours": {"days": [1, 2, 3, 4, 5, 6], "from_minute": 900, "to_minute": 1140}}', tests.uid('a_owner'));$change$, array[
  $a$select (app.outreach_in_hours(tests.tid('a'), '2026-11-03T11:00+05:30') || ' ' || app.outreach_in_hours(tests.tid('b'), '2026-11-03T11:00+05:30'))::text$a$,
  $a$select (pg_temp.got(pg_temp.pass()))::text$a$,
  $a$select ((select count(*)::integer from public.outreach_items where tenant_id = tests.tid('a') and status = 'waiting' and next_at - app.outreach_slot(tests.tid('a'), '2026-11-03T11:00+05:30') between interval '0' and interval '39 milliseconds'))::text$a$,
  $a$select ((select count(*)::integer from (select row_number() over (order by i.next_at) as n, row_number() over (order by t.next_at) as was from public.outreach_items i join before_times t using (id) where i.tenant_id = tests.tid('a')) x where n = was))::text$a$,
  $a$select (pg_temp.pin('2026-11-03T15:05:00+05:30'))::text$a$,
  $a$select (pg_temp.got(pg_temp.pass()))::text$a$]) as got;
select is((select got[1] from scene_4), 'false true', 'D1: at 11:00 one shop is closed for calls, the other is open');
select is((select got[2] from scene_4), 'a0 b1 failed0', 'D2: the open shop is called');
select is((select got[3] from scene_4), (40)::text, 'D3: the closed shop''s calls wait for its opening');
select is((select got[4] from scene_4), (40)::text, 'D3b: in the order they waited');
select is((select got[6] from scene_4), 'a4 b1 failed0', 'D4: after its opening they are called (the other shop''s person has no result yet and is due again)');

create temp table scene_5 as select pg_temp.scene($change$insert into public.call_settings (tenant_id, settings, updated_by) values (tests.tid('a'), '{"hours": {"days": [1, 2, 3, 4, 5, 6], "from_minute": 900, "to_minute": 1140}}', tests.uid('a_owner'));
update public.contacts set suppressed_at = now(), suppression_reason = 'opted_out' where id = tests.rid('pa7');$change$, array[
  $a$select (pg_temp.got(pg_temp.pass()))::text$a$,
  $a$select ((select string_agg(status || ' ' || reason, ',') from public.outreach_items where contact_id = tests.rid('pa7')))::text$a$]) as got;
select is((select got[1] from scene_5), 'a0 b1 failed0', 'D5: a closed shop with somebody who said STOP: the open shop is called');
select is((select got[2] from scene_5), 'stopped stopped', 'D6: who said STOP is closed at once, not at the next opening');

-- E. people who may not be called are closed or moved, and take no place either
create temp table scene_6 as select pg_temp.scene($change$update public.contacts set suppressed_at = now(), suppression_reason = 'opted_out' where tenant_id = tests.tid('a') and id in (select tests.rid('pa' || n) from generate_series(1, 10) n);
update public.contacts set phone_consent = 'unknown' where tenant_id = tests.tid('a') and id in (select tests.rid('pa' || n) from generate_series(11, 20) n);$change$, array[
  $a$select (pg_temp.got(pg_temp.pass()))::text$a$,
  $a$select ((select string_agg(reason || ' ' || n, ', ' order by reason) from (select reason, count(*) n from public.outreach_items where status = 'stopped' group by 1) x))::text$a$]) as got;
select is((select got[1] from scene_6), 'a4 b1 failed0', 'E1: 20 people who may not be called come first: all 5 places still go to calls, one to the other shop');
select is((select got[2] from scene_6), 'no_consent 10, stopped 10', 'E2: nobody of them is called, all are closed');

-- F. the day's limit is reached: one look, then the list is paused
create temp table scene_7 as select pg_temp.scene($change$update public.outreach_batches set max_calls_per_day = 1 where id = tests.rid('list');
insert into public.outreach_attempts (tenant_id, item_id, n, channel, at, result) values (tests.tid('a'), tests.rid('ia1'), 1, 'call', '2026-11-03T09:30+05:30', 'no_answer');
create temp table pf as select pg_temp.pass() as r;$change$, array[
  $a$select ((select pg_temp.got(r) || ' paused' || (r ->> 'paused') from pf))::text$a$]) as got;
select is((select got[1] from scene_7), 'a0 b1 failed0 paused1', 'F1: a list at its limit is paused, the other shop is called');

-- G. turns: 40 people of one shop, 1 of the other
create temp table scene_8 as select pg_temp.scene($change$select 1$change$, array[
  $a$select (pg_temp.got(pg_temp.pass()))::text$a$,
  $a$select ((select count(*)::integer from public.outreach_items i where i.tenant_id = tests.tid('a') and i.next_at = timestamptz '2026-11-03T11:10+05:30' and i.id in (select tests.rid('ia' || n) from generate_series(1, 4) n)))::text$a$,
  $a$select (pg_temp.got(pg_temp.pass(3)))::text$a$]) as got;
select is((select got[1] from scene_8), 'a4 b1 failed0', 'G1: every shop has its turn before one shop has its second');
select is((select got[2] from scene_8), (4)::text, 'G2: inside a shop the oldest come first');
select is((select got[3] from scene_8), 'a3 b0 failed0', 'G3: with nobody else waiting, the shop has all the places');

-- H. a shop whose steps fail
create temp table scene_9 as select pg_temp.scene($change$create function pg_temp.boom() returns trigger language plpgsql as $$ begin if new.tenant_id = tests.tid('a') and new.next_at = timestamptz '2026-11-03T11:10+05:30' then raise exception 'x' using errcode = 'P0001'; end if; return new; end $$;
create trigger t_boom before update on public.outreach_items for each row execute function pg_temp.boom();$change$, array[
  $a$select (pg_temp.got(pg_temp.pass()))::text$a$]) as got;
select is((select got[1] from scene_9), 'a0 b1 failed40', 'H1: 40 steps that fail take no place');

select * from finish();
rollback;
