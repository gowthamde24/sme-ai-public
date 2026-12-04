-- A follow-up that was promised is on Today (migration 20261231994000, 1 Dec 2026) until a member marks the call handled.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.open_gate('a');

create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin
  return tests.scalar_as(tests.uid(p_user), format(p_sql, tests.tid('a')));
exception when others then return 'ERR:' || sqlstate;
end $$;

insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, end_reason, category, callback_at, captured, answered_at, ended_at)
values (tests.rid('f1'), tests.tid('a'), 'inbound', 'exotel', true, 'inbound', 'te', true, 'completed', 'goodbye', 'call_back_later', '2026-12-02T12:30:00+00:00', '{"follow_up": "asked_to_be_called"}', now() - interval '3 minutes', now() - interval '2 minutes'),
       (tests.rid('f2'), tests.tid('a'), 'inbound', 'exotel', true, 'inbound', 'te', true, 'completed', 'goodbye', null, null, '{"follow_up": "question"}', now() - interval '3 minutes', now() - interval '2 minutes'),
       (tests.rid('f3'), tests.tid('a'), 'inbound', 'exotel', true, 'inbound', 'te', true, 'completed', 'goodbye', null, null, '{"budget": "2000"}', now() - interval '3 minutes', now() - interval '2 minutes'),
       (tests.rid('f4'), tests.tid('a'), 'inbound', 'exotel', true, 'inbound', 'te', true, 'completed', 'goodbye', 'do_not_call', null, '{"follow_up": "question"}', now() - interval '3 minutes', now() - interval '2 minutes'),
       (tests.rid('f5'), tests.tid('a'), 'outbound', 'exotel', true, 'sales_followup', 'te', true, 'completed', 'goodbye', null, null, '{"follow_up": "question"}', now() - interval '3 minutes', now() - interval '2 minutes');
create function pg_temp.items(p_user text) returns text language sql as $$
  select pg_temp.q(p_user, $q$select coalesce(string_agg(x ->> 'id', ',' order by x ->> 'id'), '') from jsonb_array_elements(public.today_summary(%L) -> 'needs_you') x where x ->> 'kind' = 'follow_up_owed'$q$) $$;

select is(pg_temp.items('a_owner'), (select string_agg(v::text, ',' order by v::text) from unnest(array[tests.rid('f1'), tests.rid('f2')]) v), 'A1 the two owed follow-ups: not a call with none, not a do-not-call, not an outgoing call');
select is(pg_temp.items('a_viewer'), '', 'A2 not for a Viewer');
select is(pg_temp.q('a_owner', $q$select (select count(*) from jsonb_array_elements(public.today_summary(%L) -> 'needs_you') x where x ->> 'kind' in ('person_requested', 'visit_requested'))::text$q$), '0', 'A3 they are not shown as something else too');
select ok(pg_temp.q('a_sales', format($q$select public.phone_call_handled(%%L, %L) ->> 'handled_at'$q$, tests.rid('f1'))) is not null, 'B1 marked handled');
select is(pg_temp.items('a_owner'), tests.rid('f2')::text, 'B2 and it leaves Today');
select is(pg_temp.q('a_owner', $q$select (public.ai_team_day(%L, current_date) is not null)::text$q$), 'true', 'C1 the team''s day still reads');


-- D. written DURING the call: what the assistant may say depends on it
insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, answered_at)
values (tests.rid('f6'), tests.tid('a'), 'inbound', 'exotel', true, 'inbound', 'te', true, 'in_progress', now() - interval '1 minute');
create function pg_temp.rec(p_user text, p_call uuid, p_why text) returns text language sql as $$ select pg_temp.q(p_user, format($q$select public.phone_follow_up_record(%%L, %L, %L) ->> 'recorded'$q$, p_call, p_why)) $$;
select is(pg_temp.rec('a_viewer', tests.rid('f6'), 'question'), 'ERR:42501', 'D1 not by a Viewer');
select is(pg_temp.rec('b_owner', tests.rid('f6'), 'question'), 'ERR:42501', 'D1b nor by another workspace');
select app.operator_register_scheduler('Outsider@test.local');
select is(pg_temp.rec('outsider', tests.rid('f6'), 'something else'), 'ERR:22023', 'D2 a closed word');
select is(pg_temp.rec('outsider', tests.rid('f6'), 'question'), 'true', 'D3 written while the call is on');
select ok(pg_temp.items('a_owner') like '%' || tests.rid('f6') || '%', 'D4 on Today at once, even if the call never ends properly');
select is(pg_temp.rec('outsider', tests.rid('f3'), 'question'), 'false', 'D5 not on a call that has ended: the caller is told no promise');
select is(pg_temp.rec('outsider', gen_random_uuid(), 'question'), 'false', 'D6 nor on a call that is not there');

-- E. an outgoing call that is not a goal call may promise too: what was written during it shows
insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, answered_at)
values (tests.rid('f7'), tests.tid('a'), 'outbound', 'exotel', true, 'sales_followup', 'te', true, 'in_progress', now() - interval '1 minute');
select is(pg_temp.rec('outsider', tests.rid('f7'), 'question'), 'true', 'E1 written');
select ok(pg_temp.items('a_owner') like '%' || tests.rid('f7') || '%', 'E2 and on Today');

select * from finish();
rollback;
