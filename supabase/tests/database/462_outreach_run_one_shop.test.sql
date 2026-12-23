-- One shop's problem never stops the calls of the others (migration 20261231998803). A = business a holds a rule that yesterday's limit paused next to its replacement; business b only wants its call.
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
create function pg_temp.sch(q text) returns text language plpgsql as $$ begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid('x5'), q); exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.pass() returns jsonb language plpgsql as $$
declare v text := pg_temp.sch('select public.scheduler_outreach_run(20)::text');
begin return case when v like 'ERR:%' then jsonb_build_object('error', v) else v::jsonb end; end $$;
create function pg_temp.asks(p_user text, q text) returns text language plpgsql as $$ begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), q); exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.st(p_rule text) returns text language sql as $$ select case when active then 'on' else paused_reason end from public.outreach_rules where id = tests.rid(p_rule) $$;
create function pg_temp.called(p jsonb) returns text language sql as $$ select coalesce(string_agg(n.name, ',' order by n.name), '-') from jsonb_array_elements(p -> 'calls') c join (values ('person_a'), ('person_a2'), ('person_b')) n(name) on tests.rid(n.name) = (c ->> 'contact_id')::uuid $$;

insert into public.contacts (id, tenant_id, full_name, phone, phone_consent) values
  (tests.rid('person_a'),  tests.tid('a'), 'Person One',   '+91 97000 00001', 'granted'),
  (tests.rid('person_a2'), tests.tid('a'), 'Person Two',   '+91 97000 00002', 'granted'),
  (tests.rid('person_b'),  tests.tid('b'), 'Person Three', '+91 97000 00003', 'granted');
insert into public.outreach_rules (id, tenant_id, source, action, goal, channel, language, approved_by, approved_at, active, paused_reason, paused_at, max_calls_per_day)
select tests.rid(n), tests.tid(t), src, 'call_within_minutes', 'general', 'call', 'en', tests.uid(t || '_owner'), ap::timestamptz, why is null, why, off::timestamptz, 5
  from (values
    ('web_old',  'a', 'web',   '2026-11-01', 'cap_calls', '2026-11-02T15:00+05:30'),   -- replaced by web_new, which is on
    ('web_new',  'a', 'web',   '2026-11-02', null,        null),
    ('form_old', 'a', 'forms', '2026-11-01', 'cap_calls', '2026-11-01T15:00+05:30'),   -- both stopped by the limit
    ('form_new', 'a', 'forms', '2026-11-02', 'cap_calls', '2026-11-02T15:00+05:30'),
    ('ads_old',  'a', 'ads',   '2026-11-01', 'cap_calls', '2026-11-01T15:00+05:30'),   -- the newest one is the owner's pause
    ('ads_new',  'a', 'ads',   '2026-11-02', 'owner',     '2026-11-02T15:00+05:30'),
    ('one',      'a', 'one',   '2026-11-01', 'cap_calls', '2026-11-02T15:00+05:30'),   -- the ordinary case
    ('today',    'a', 'today', '2026-11-01', 'cap_calls', '2026-11-03T10:00+05:30'),   -- stopped this morning
    ('mins',     'a', 'mins',  '2026-11-01', 'cap_minutes', '2026-11-02T15:00+05:30'),
    ('b_web',    'b', 'web',   '2026-11-01', null,        null)) v(n, t, src, ap, why, off);
insert into public.outreach_items (id, tenant_id, rule_id, contact_id, status, next_action, next_at) values
  (tests.rid('it_a'), tests.tid('a'), tests.rid('web_new'), tests.rid('person_a'), 'waiting', 'call', '2026-11-03T10:00+05:30'),
  (tests.rid('it_old'), tests.tid('a'), tests.rid('web_old'), tests.rid('person_a2'), 'waiting', 'call', '2026-11-03T10:00+05:30'),
  (tests.rid('it_b'), tests.tid('b'), tests.rid('b_web'), tests.rid('person_b'), 'waiting', 'call', '2026-11-03T10:30+05:30');

-- A. a replaced rule that the limit paused, next to the active one (this failed for every shop: 23505)
create temp table p1 as select pg_temp.pass() as r;
select is((select r ->> 'error' from p1), null, 'A1: the pass does not fail');
select is((select pg_temp.called(r) from p1), 'person_a,person_b', 'A2: both shops'' calls are handed out; the old rule''s person is not called');
select is((select (r ->> 'failed') || ' ' || (r ->> 'failed_codes') from p1), '0 []', 'A3: a replaced rule that stays paused is no failure');
select is(pg_temp.st('web_old') || ' ' || pg_temp.st('web_new'), 'owner on', 'A4: the replaced rule does not start and no longer waits for tomorrow, the current one stays on');
select is(pg_temp.st('form_old') || ' ' || pg_temp.st('form_new'), 'owner on', 'A5: both stopped by the limit: only the newest starts');
select is(pg_temp.st('ads_old') || ' ' || pg_temp.st('ads_new'), 'owner owner', 'A6: the newest is the owner''s pause: the source stays off');
select is(pg_temp.st('one'), 'on', 'A7: yesterday''s limit lifts in the morning, as before');
select is(pg_temp.st('today') || ' ' || pg_temp.st('mins'), 'cap_calls cap_minutes', 'A8: today''s limit and the minutes limit stay');

-- B. an error in one person's step: undone, counted, tried again later; the others go on
update public.outreach_items set next_at = '2026-11-03T10:00+05:30' where id in (tests.rid('it_a'), tests.rid('it_b'));
create temp sequence boom_n;   -- a sequence is not undone with the step: only the first change of this item fails, the wait after it is written
grant usage on sequence boom_n to public;
create function pg_temp.boom() returns trigger language plpgsql as $$ begin
  if new.id = tests.rid('it_a') and nextval('pg_temp.boom_n') = 1 then raise exception 'Person One +91 97000 00001' using errcode = 'P0001'; end if;
  return new; end $$;
create trigger t_boom before update on public.outreach_items for each row execute function pg_temp.boom();
select pg_temp.pin('2026-11-03T11:20:00+05:30');
create temp table p2 as select pg_temp.pass() as r;
select is((select pg_temp.called(r) from p2), 'person_b', 'B1: the other shop''s call is handed out, the failed one is not');
select is((select (r ->> 'failed') || ' ' || (r ->> 'failed_codes') from p2), '1 ["P0001"]', 'B2: counted, with the code');
select unalike((select r::text from p2), '%97000 00001%', 'B3: no number of the failed person in the answer');
select unalike((select r::text from p2), '%Person One%', 'B4: no name of the failed person');
select is((select status || ' ' || (next_at = timestamptz '2026-11-03T11:30+05:30') from public.outreach_items where id = tests.rid('it_a')), 'waiting true', 'B5: it waits 10 minutes, so it does not fill the queue');
select pg_temp.pin('2026-11-03T11:31:00+05:30');
select is(pg_temp.called(pg_temp.pass()), 'person_a,person_b', 'B6: then it is tried again');
drop trigger t_boom on public.outreach_items;

-- C. lifting a rule fails for another reason: counted, the calls go on
create function pg_temp.boom_rule() returns trigger language plpgsql as $$ begin if new.id = tests.rid('one') and new.active then raise exception 'x' using errcode = 'P0002'; end if; return new; end $$;
create trigger t_boom_rule before update on public.outreach_rules for each row execute function pg_temp.boom_rule();
update public.outreach_rules set active = false, paused_reason = 'cap_calls', paused_at = '2026-11-02T15:00+05:30' where id = tests.rid('one');
update public.outreach_items set next_at = '2026-11-03T10:00+05:30' where id = tests.rid('it_b');
create temp table p3 as select pg_temp.pass() as r;
select is((select pg_temp.called(r) || ' ' || (r ->> 'failed') || ' ' || (r ->> 'failed_codes') from p3), 'person_b 1 ["P0002"]', 'C1: the call of the other shop still goes, the failure is counted');
select is(pg_temp.st('one'), 'cap_calls', 'C2: the rule stays as it was');
drop trigger t_boom_rule on public.outreach_rules;

-- D. the limits still hold, and Off wins over the next morning
update public.outreach_rules set max_calls_per_day = 1 where id = tests.rid('b_web');
insert into public.outreach_attempts (tenant_id, item_id, n, channel, at, result) values (tests.tid('b'), tests.rid('it_b'), 1, 'call', '2026-11-03T11:00+05:30', 'no_answer');
update public.outreach_items set next_at = '2026-11-03T10:00+05:30' where id = tests.rid('it_b');
create temp table p4 as select pg_temp.pass() as r;
select is((select pg_temp.called(r) || ' ' || (r ->> 'paused') from p4) || ' ' || pg_temp.st('b_web'), '- 1 cap_calls', 'D1: the day''s limit still pauses the rule and nobody is called');
select is(pg_temp.asks('b_owner', format('select public.outreach_rules_switch(%L, false) ->> ''running''', tests.tid('b'))), '0', 'D2: the owner switches the job off');
select pg_temp.pin('2026-11-04T11:00:00+05:30');
select is(pg_temp.called(pg_temp.pass()) || ' ' || pg_temp.st('b_web'), 'person_a owner', 'D3: the next morning it stays off; the other shop is called');
update public.contacts set suppressed_at = now(), suppression_reason = 'opted_out' where id = tests.rid('person_a');
update public.outreach_items set next_at = '2026-11-04T10:00+05:30' where id = tests.rid('it_a');
select is(pg_temp.called(pg_temp.pass()), '-', 'D4: a person who said STOP is not called');
select is((select status from public.outreach_items where id = tests.rid('it_a')), 'stopped', 'D5: and the item is closed');

-- E. the limit of a rule that was replaced
update public.outreach_rules set paused_reason = 'cap_calls' where id in (tests.rid('web_old'), tests.rid('ads_old'));   -- as on the day itself, before a morning pass
select is(pg_temp.asks('a_owner', format('select public.outreach_caps_set(%L, ''rule'', %L, 50, null)::text', tests.tid('a'), tests.rid('web_old'))), 'ERR:SM811', 'E1: next to the active one: 409, not a raw error');
select is(pg_temp.asks('a_owner', format('select public.outreach_caps_set(%L, ''rule'', %L, 50, null)::text', tests.tid('a'), tests.rid('ads_old'))), 'ERR:SM811', 'E2: the newest is the owner''s pause: the old one does not start');
select is(pg_temp.st('web_old') || ' ' || pg_temp.st('ads_old') || ' ' || (select max_calls_per_day from public.outreach_rules where id = tests.rid('ads_old')), 'cap_calls cap_calls 5', 'E3: nothing changed');
select is(pg_temp.asks('a_owner', format('select public.outreach_caps_set(%L, ''rule'', %L, 50, 900) ->> ''active''', tests.tid('a'), tests.rid('mins'))), 'true', 'E4: the current rule starts with its new limit, as before');
select is(pg_temp.asks('a_owner', format('select public.outreach_caps_set(%L, ''rule'', %L, 60, 900) ->> ''max_calls_per_day''', tests.tid('a'), tests.rid('web_new'))), '60', 'E5: the limit of a running rule changes, as before');
select is(pg_temp.asks('a_owner', format('select public.outreach_caps_set(%L, ''rule'', %L, 50, 900)::text', tests.tid('a'), tests.rid('b_web'))), 'ERR:23503', 'E6: not another business''s rule');
select is(pg_temp.asks('a_admin', format('select public.outreach_caps_set(%L, ''rule'', %L, 50, 900)::text', tests.tid('a'), tests.rid('mins'))), 'ERR:42501', 'E7: only the Owner');

select * from finish();
rollback;
