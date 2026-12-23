-- More included call lines for one shop (migration 20261231998805): operators only, audited with a reason, 1 to 5, never charged, never an extra line; the default stays 1;
-- the extra-lines cap still counts them; a shop without a number has none.
begin;
select no_plan();
select tests.seed_two_tenants();

create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.get(p_key text) returns text language plpgsql as $$
begin return (pg_temp.sc('a_owner', format('select public.extra_lines_get(%L)::text', tests.tid('a')))::jsonb) ->> p_key; end $$;

insert into public.phone_numbers (tenant_id, number) values (tests.tid('a'), '+918044440201'), (tests.tid('b'), '+918044440202');
select pricing.credit(tests.tid('a'), 'topup', 'pay_incl_1', 50000);
create temp table bal0 as select pricing.balance_of(tests.tid('a')) as b;

-- A. the default
select is(app.included_lines(tests.tid('a')), 1, 'A1: one included line by default');
select is(app.workspace_lines(tests.tid('a')), 1, 'A2: so one call at a time');

-- B. only an operator sets it, with a reason, 1 to 5
select is(has_function_privilege('authenticated', 'app.operator_set_included_lines(uuid,integer,text)', 'execute'), false, 'B1: no signed-in user may call it');
select is(has_function_privilege('anon', 'app.operator_set_included_lines(uuid,integer,text)', 'execute'), false, 'B2: nor a stranger');
select is(pg_temp.sc('a_owner', format('select app.operator_set_included_lines(%L, 2, %L)::text', tests.tid('a'), 'the owner wants two lines')), 'ERR:42501', 'B3: not even the shop''s Owner');
select throws_ok(format('select app.operator_set_included_lines(%L, 0, %L)', tests.tid('a'), 'below one is not allowed'), '22023', null, 'B4: at least 1');
select throws_ok(format('select app.operator_set_included_lines(%L, 6, %L)', tests.tid('a'), 'above five is not allowed'), '22023', null, 'B5: at most 5');
select throws_ok(format('select app.operator_set_included_lines(%L, 2, %L)', tests.tid('a'), 'short'), '22023', null, 'B6: a reason of 10 characters or more');
select throws_ok(format('select app.operator_set_included_lines(%L, 2, null)', tests.tid('a')), '22023', null, 'B7: a reason is required');
select throws_ok(format('select app.operator_set_included_lines(%L, 2, %L)', gen_random_uuid(), 'a shop that does not exist'), 'SM958', null, 'B8: an unknown shop');

-- C. two included lines for shop A
select is(app.operator_set_included_lines(tests.tid('a'), 2, 'owner shop keeps two calls until its own VoiceLink account') ->> 'was', '1', 'C1: set, it was 1');
select is(app.included_lines(tests.tid('a')), 2, 'C2: two included lines');
select is(app.workspace_lines(tests.tid('a')), 2, 'C3: two calls at once');
select is(pg_temp.get('included') || '/' || pg_temp.get('total') || '/' || pg_temp.get('extra'), '2/2/[]', 'C4: the lines card shows them as included, with no extra line');
select ok(exists (select 1 from public.audit_events e where e.tenant_id = tests.tid('a') and e.action = 'extra_line.included_set'
                  and to_jsonb(e)::text like '%owner shop keeps two calls until its own VoiceLink account%' and to_jsonb(e)::text like '%"included": 2%'), 'C5: audited with the reason and the new number');

-- D. never charged, never an extra line
select is((select count(*) from pricing.extra_lines where tenant_id = tests.tid('a')), 0::bigint, 'D1: no extra-line row');
select is((select count(*) from pricing.usage where tenant_id = tests.tid('a') and kind = 'line'), 0::bigint, 'D2: nothing on the statement');
select is(pricing.balance_of(tests.tid('a')), (select b from bal0), 'D3: no credit taken');

-- E. the cap still counts them
select app.operator_set_extra_lines(true);
select app.operator_set_line_cap(tests.tid('a'), 2);
select is(pg_temp.sc('a_owner', format('select public.extra_line_buy(%L, %L)::text', tests.tid('a'), 'key_incl_0001')), 'ERR:SM955', 'E1: two included lines fill a cap of two: no extra line can be bought');

-- F. other shops, no number, back to the default
select is(app.included_lines(tests.tid('b')), 1, 'F1: another shop keeps the default');
select is(app.included_lines(gen_random_uuid()), 0, 'F2: a shop without a number has none');
select is(app.operator_set_included_lines(tests.tid('a'), 1, 'back to the default for this shop') ->> 'included', '1', 'F3: 1 puts the default back');
select is((select included_lines from ops.line_caps where tenant_id = tests.tid('a')), null, 'F4: stored as the default (null)');
select is(app.included_lines(tests.tid('a')), 1, 'F5: one included line again (a running call is never cut: the limit is checked only when a call starts)');

-- G. review of #1756: a row made by the operator keeps the default cap, so a later change of the default reaches the shop
select app.operator_set_included_lines(tests.tid('b'), 3, 'a second shop with three included lines');
select is((select max_lines from ops.line_caps where tenant_id = tests.tid('b')), null, 'G1: the operator''s new row keeps no own limit');
update ops.line_settings set default_cap = 30 where only_row;
select is(app.line_cap(tests.tid('b')), 30, 'G2: a later change of the default cap reaches that shop');
select is(app.included_lines(tests.tid('b')), 3, 'G3: with its three included lines');
select app.operator_set_included_lines(tests.tid('b'), 1, 'back to the default for the second shop');
select is((select count(*) from ops.line_caps where tenant_id = tests.tid('b')), 0::bigint, 'G4: default in both: no row is left behind');

select * from finish();
rollback;
