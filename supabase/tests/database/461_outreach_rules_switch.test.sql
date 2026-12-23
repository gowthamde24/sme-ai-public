-- The switch of the standing rules (migration 20261231998801): resume starts only the newest rule of each source, never one it replaced, all at once; who may; the plan and the limits are not lifted; the other business is untouched.
begin;
select no_plan();
select tests.seed_two_tenants();

create function pg_temp.sw(p_user text, p_on boolean, p_tenant text default 'a') returns text language plpgsql as $$
begin
  perform tests.as_aal('aal1');   -- like outreach_rule_state, the switch needs no second factor
  return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, format('select public.outreach_rules_switch(%L, %L)::text', tests.tid(p_tenant), p_on));
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.few(p text) returns text language sql as $$ select (p::jsonb ->> 'running') || ',' || (p::jsonb ->> 'paused') || ',' || (p::jsonb ->> 'changed') $$;   -- running, paused, changed
create function pg_temp.n(p_user text) returns text language plpgsql as $$
begin
  perform tests.as_aal('aal1');
  return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, format('select public.outreach_rules_counts(%L)::text', tests.tid('a')));
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.st(p_rule text) returns text language sql as $$ select case when active then 'on' else paused_reason end from public.outreach_rules where id = tests.rid(p_rule) $$;

insert into public.outreach_rules (id, tenant_id, source, action, goal, channel, language, questions, approved_by, approved_at, active, paused_reason, paused_at)
select tests.rid(n), tests.tid(t), src, 'call_within_minutes', 'general', 'call', 'en', jsonb_build_array('Question of ' || n), tests.uid(t || '_owner'), ap::timestamptz, why is null, why, off::timestamptz
  from (values
    -- website: A was replaced by B, both off now
    ('web_a',  'a', 'website',  '2025-11-01', 'owner',     '2025-11-10'),
    ('web_b',  'a', 'website',  '2025-11-10', 'owner',     '2025-12-01'),
    -- forms: the old one was approved again later, but the other one was ON last
    ('form_a', 'a', 'forms',    '2025-12-05', 'owner',     '2025-11-10'),
    ('form_b', 'a', 'forms',    '2025-11-10', 'staff',     '2025-12-01'),
    -- ads: one is on already
    ('ads_a',  'a', 'ads',      '2025-11-01', 'owner',     '2025-12-10'),
    ('ads_b',  'a', 'ads',      '2025-11-10', null,        null),
    -- held: the newest stopped for the minutes, the older one was the owner's pause
    ('held_a', 'a', 'held',     '2025-11-01', 'owner',     '2025-11-10'),
    ('held_b', 'a', 'held',     '2025-11-10', 'cap_minutes', '2025-12-01'),
    ('plan_a', 'a', 'plan',     '2025-11-10', 'billing',   '2025-12-01'),
    ('other',  'b', 'website',  '2025-11-01', 'owner',     '2025-11-10')) v(n, t, src, ap, why, off);

-- A. who may
select is(pg_temp.sw('anon', true), 'ERR:42501', 'A1: not without a sign-in');
select is(pg_temp.sw('a_sales', true), 'ERR:42501', 'A2: not Sales');
select is(pg_temp.sw('b_owner', true), 'ERR:42501', 'A3: not another business');
select is(pg_temp.sw('a_owner', null), 'ERR:42501', 'A4: on or off, nothing else');
select is(pg_temp.st('web_b'), 'owner', 'A5: a refusal changes nothing');
select is(has_function_privilege('anon', 'public.outreach_rules_switch(uuid, boolean)', 'execute'), false, 'A6: closed to anon');

-- B. resume
select is(pg_temp.few(pg_temp.sw('a_owner', true)), '3,2,2', 'B1: two sources started, one was on already, two are held; replaced rules are not counted');
select is(pg_temp.st('web_b') || ',' || pg_temp.st('web_a'), 'on,owner', 'B2: the newest rule runs, the one it replaced stays off');
select is(pg_temp.st('form_b') || ',' || pg_temp.st('form_a'), 'on,owner', 'B3: the newest is the one that was on last (a support pause too), not the one approved last');
select is(pg_temp.st('ads_b') || ',' || pg_temp.st('ads_a'), 'on,owner', 'B4: a source that has a rule on is left alone');
select is(pg_temp.st('held_b') || ',' || pg_temp.st('held_a'), 'cap_minutes,owner', 'B5: a limit is not lifted, and the older rule does not start in its place');
select is(pg_temp.st('plan_a'), 'billing', 'B6: the plan''s pause is not lifted');
select is((select last_scan_at = app.outbox_now() and paused_at is null from public.outreach_rules where id = tests.rid('web_b')), true, 'B7: enquiries that came while it was off are not called afterwards');
select is(pg_temp.few(pg_temp.sw('a_owner', true)), '3,2,0', 'B8: a second tap changes nothing');

-- C. pause, and back
select is(pg_temp.few(pg_temp.sw('a_admin', false)), '0,5,3', 'C1: an Admin pauses every rule that is on');
select is((select count(*) from public.outreach_rules where tenant_id = tests.tid('a') and active), 0::bigint, 'C2: nothing runs');
select is(pg_temp.st('held_b') || ',' || pg_temp.st('plan_a'), 'cap_minutes,billing', 'C3: the other pauses keep their own word');
select is(pg_temp.sw('a_admin', true)::jsonb ->> 'running', '3', 'C4: on again');
select is(pg_temp.st('web_b') || ',' || pg_temp.st('form_b') || ',' || pg_temp.st('ads_b'), 'on,on,on', 'C5: ...the same three as before, never the old ones');

-- E. the numbers for every member
select is(pg_temp.n(u)::jsonb, '{"running": 3, "paused": 2, "running_call": 3, "running_message": 0, "paused_owner": 0, "paused_staff": 0, "paused_limit": 1, "paused_plan": 1}'::jsonb, 'E1: ' || u || ' reads the true numbers and nothing else')
  from unnest(array['a_owner', 'a_admin', 'a_sales', 'a_viewer']) u;
select is(pg_temp.n('b_owner'), 'ERR:42501', 'E2: not another business');
select is(pg_temp.n('anon'), 'ERR:42501', 'E3: not without a sign-in');
select is(pg_temp.few(pg_temp.sw('a_owner', false)), '0,5,3', 'E4: all paused...');
select is(pg_temp.n('a_viewer')::jsonb - 'running_call' - 'running_message', '{"running": 0, "paused": 5, "paused_owner": 3, "paused_staff": 0, "paused_limit": 1, "paused_plan": 1}'::jsonb, 'E5: ...and a Viewer is told that nothing runs');
select throws_ok(format('update public.outreach_rules set %s where id = %L', x, tests.rid('web_b')), '22023', null, 'E6: no rule can only send a message (' || x || '): running_message is 0 because of this')
  from unnest(array['channel = ''whatsapp''', 'action = ''whatsapp_first''', 'action = ''whatsapp_then_call''']) x;

-- D. the other business, and one with no rule
select is(pg_temp.st('other'), 'owner', 'D1: business b is untouched');
delete from public.outreach_rules where tenant_id = tests.tid('b');
select is(pg_temp.few(pg_temp.sw('b_owner', true, 'b')), '0,0,0', 'D2: no rule: nothing is created');

-- F. off wins over tomorrow: a rule stopped by the day's limit becomes the owner's pause, so the morning does not start it; which rule is the newest does not change
insert into public.outreach_rules (id, tenant_id, source, action, goal, channel, language, approved_by, approved_at, active, paused_reason, paused_at)
select tests.rid(n), tests.tid('b'), src, 'call_within_minutes', 'general', 'call', 'en', tests.uid('b_owner'), '2025-11-01', why is null, why, off::timestamptz
  from (values ('day_a', 'website', 'cap_calls', '2025-11-20'), ('day_b', 'website', null, null), ('day_c', 'forms', 'cap_calls', '2025-12-02'), ('day_d', 'forms', 'cap_calls', '2025-12-01')) v(n, src, why, off);
select is(pg_temp.few(pg_temp.sw('b_owner', false, 'b')), '0,2,4', 'F1: off: the one that is on and the three that would start tomorrow');
select is(pg_temp.st('day_a') || ',' || pg_temp.st('day_b') || ',' || pg_temp.st('day_c') || ',' || pg_temp.st('day_d'), 'owner,owner,owner,owner', 'F2: all are the owner''s pause now: nothing is left for the morning to lift');
select is((select paused_at from public.outreach_rules where id = tests.rid('day_c')), '2025-12-02'::timestamptz, 'F3: when it was on last is kept');
select is(pg_temp.few(pg_temp.sw('b_owner', true, 'b')), '2,0,2', 'F4: on again');
select is(pg_temp.st('day_b') || ',' || pg_temp.st('day_a') || ',' || pg_temp.st('day_c') || ',' || pg_temp.st('day_d'), 'on,owner,on,owner', 'F5: ...the newest rule of each source (the day''s limit is counted again at the next call)');

select * from finish();
rollback;
