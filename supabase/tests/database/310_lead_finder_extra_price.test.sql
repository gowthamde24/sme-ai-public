-- The Lead Finder's allowance carries the plan's price for a search after the free ones (migration 20261231994250).
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.open_gate('a');
create function pg_temp.q(p_user text) returns text language plpgsql as $$
begin
  perform tests.as_aal('aal1');
  return tests.scalar_as(tests.uid(p_user), format('select public.lead_finder_allowance(%L) ->> ''extra_search_paise''', tests.tid('a')));
exception when others then return 'ERR:' || sqlstate;
end $$;
select is(pg_temp.q('a_owner'), (select (pricing.plan_of(tests.tid('a'))).extra_search_paise::text), 'A1 the price of the plan the business is on');
select is(pg_temp.q('a_viewer'), 'ERR:42501', 'A2 not for a Viewer');
select is(pg_temp.q('b_owner'), 'ERR:42501', 'A3 not another workspace');
select * from finish();
rollback;
