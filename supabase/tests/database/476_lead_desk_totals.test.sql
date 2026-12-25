-- Migration 20261231998822: public.lead_desk_page2 = the Lead Desk page with `total` (every filter) and `counts` per status (every filter but the status), cursor OR offset.
-- Another business's leads are never counted; the rights are those of lead_desk_page; the rows are the same rows lead_desk_page shows; offset pages = cursor pages.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();

create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
-- page2(user, tenant, limit, cursor_at, cursor_id, offset, status)
create function pg_temp.p2(p_user text, p_tenant text, p_limit int, p_at text, p_id text, p_offset int, p_status text) returns jsonb language sql as $$
  select pg_temp.val(p_user, format($q$select public.lead_desk_page2(%L, %s, %s, %s, %s, false, %s, null, null, null, null, null, null, null)::text$q$,
    tests.tid(p_tenant), p_limit, coalesce(quote_literal(p_at), 'null'), coalesce(quote_literal(p_id), 'null'), coalesce(p_offset::text, 'null'), coalesce(quote_literal(p_status), 'null')))::jsonb $$;
create function pg_temp.ids(p jsonb) returns text[] language sql as $$ select coalesce(array_agg(e ->> 'id' order by o), '{}') from jsonb_array_elements(p -> 'items') with ordinality x(e, o) $$;

-- business a: its seed lead (new) + 6 more with known times and statuses; business b: 4 more that must never be counted for a
insert into public.leads (id, tenant_id, company_id, contact_id, status, created_at)
select gen_random_uuid(), tests.tid('a'), tests.rid('a_company'), tests.rid('a_contact'), s::public.lead_status, now() - make_interval(hours => n::int)
  from unnest(array['new', 'new', 'in_review', 'qualified', 'qualified', 'disqualified']) with ordinality u(s, n);
insert into public.leads (id, tenant_id, company_id, contact_id, status, created_at)
select gen_random_uuid(), tests.tid('b'), tests.rid('b_company'), tests.rid('b_contact'), 'qualified', now() - make_interval(mins => n::int) from generate_series(1, 4) n;

-- ---- counts and total
select is(pg_temp.p2('a_owner', 'a', 50, null, null, null, null) -> 'counts',
  '{"all": 7, "new": 3, "in_review": 1, "qualified": 2, "disqualified": 1}'::jsonb, 'counts per status, and all; business b''s four leads are not counted');
select is((pg_temp.p2('a_owner', 'a', 50, null, null, null, null) ->> 'total')::int, 7, 'total without a status filter = all');
select is((pg_temp.p2('a_owner', 'a', 50, null, null, null, 'qualified') ->> 'total')::int, 2, 'total follows the status filter');
select is(pg_temp.p2('a_owner', 'a', 50, null, null, null, 'qualified') -> 'counts',
  '{"all": 7, "new": 3, "in_review": 1, "qualified": 2, "disqualified": 1}'::jsonb, 'the counts ignore the status filter (the tabs keep their numbers)');
select is(jsonb_array_length(pg_temp.p2('a_owner', 'a', 50, null, null, null, 'qualified') -> 'items'), 2, 'the page follows the status filter');
select is((pg_temp.p2('b_owner', 'b', 50, null, null, null, null) -> 'counts' ->> 'all')::int, 5, 'business b counts its own: its seed lead + 4');
select is((pg_temp.p2('a_owner', 'a', 2, null, null, null, null) ->> 'total')::int, 7, 'the total does not depend on the page size');

-- ---- the same rows as lead_desk_page
select is(pg_temp.ids(pg_temp.p2('a_owner', 'a', 50, null, null, null, null)),
  pg_temp.ids(pg_temp.val('a_owner', format($q$select public.lead_desk_page(%L, 50, null, null, false, null, null, null, null, null, null, null, null)::text$q$, tests.tid('a')))::jsonb),
  'the same leads in the same order as lead_desk_page');

-- ---- offset pages = cursor pages, nothing twice, nothing skipped
select is(pg_temp.ids(pg_temp.p2('a_owner', 'a', 3, null, null, 0, null)) || pg_temp.ids(pg_temp.p2('a_owner', 'a', 3, null, null, 3, null)) || pg_temp.ids(pg_temp.p2('a_owner', 'a', 3, null, null, 6, null)),
  pg_temp.ids(pg_temp.p2('a_owner', 'a', 50, null, null, null, null)), 'three offset pages of 3 = the whole list, in order');
select is((pg_temp.p2('a_owner', 'a', 3, null, null, 3, null) ->> 'more')::boolean, true, 'more after the second page');
select is((pg_temp.p2('a_owner', 'a', 3, null, null, 6, null) ->> 'more')::boolean, false, 'no more after the last');
select is(jsonb_array_length(pg_temp.p2('a_owner', 'a', 3, null, null, 9999, null) -> 'items'), 0, 'an offset past the end is an empty page');
select is(pg_temp.ids(pg_temp.p2('a_owner', 'a', 3, null, null, 3, null)),
  (select pg_temp.ids(pg_temp.p2('a_owner', 'a', 3, (l -> 'items' -> 2 ->> 'created_at'), (l -> 'items' -> 2 ->> 'id'), null, null)) from (select pg_temp.p2('a_owner', 'a', 3, null, null, 0, null) l) x),
  'the page after offset 3 = the page after the cursor of the third lead');

-- ---- refusals and rights
select is(pg_temp.val('a_owner', format($q$select public.lead_desk_page2(%L, 10, now(), %L, 5, false, null, null, null, null, null, null, null, null)::text$q$, tests.tid('a'), tests.rid('a_lead'))), 'ERR:22023', 'cursor and offset together: refused');
select is(pg_temp.val('a_owner', format($q$select public.lead_desk_page2(%L, 10, null, null, 10001, false, null, null, null, null, null, null, null, null)::text$q$, tests.tid('a'))), 'ERR:22023', 'an offset above 10000: refused');
select is(pg_temp.val('a_owner', format($q$select public.lead_desk_page2(%L, 10, null, null, -1, false, null, null, null, null, null, null, null, null)::text$q$, tests.tid('a'))), 'ERR:22023', 'a negative offset: refused');
select is(pg_temp.val('a_owner', format($q$select public.lead_desk_page2(%L, 10, now(), null, null, false, null, null, null, null, null, null, null, null)::text$q$, tests.tid('a'))), 'ERR:22023', 'half a cursor: refused');
select is(pg_temp.val('a_owner', format($q$select public.lead_desk_page2(%L, 10, null, null, null, false, 'bogus', null, null, null, null, null, null, null)::text$q$, tests.tid('a'))), 'ERR:22023', 'an unknown status: refused');
select is(pg_temp.val('b_owner', format($q$select public.lead_desk_page2(%L, 10, null, null, null, false, null, null, null, null, null, null, null, null)::text$q$, tests.tid('a'))), 'ERR:42501', 'DENY: another business''s Owner');
select is(pg_temp.val('anon', format($q$select public.lead_desk_page2(%L, 10, null, null, null, false, null, null, null, null, null, null, null, null)::text$q$, tests.tid('a'))), 'ERR:42501', 'DENY: no identity');
select is((pg_temp.p2('a_viewer', 'a', 50, null, null, null, null) -> 'counts' ->> 'all')::int, 7, 'a Viewer, as a member, sees the same counts as the list it may read');
select ok(not has_function_privilege('anon', 'public.lead_desk_page2(uuid, integer, timestamptz, uuid, integer, boolean, text, text, text, timestamptz, timestamptz, text, boolean, text)', 'execute'), 'anon may not call it');
select ok(has_function_privilege('authenticated', 'public.lead_desk_page2(uuid, integer, timestamptz, uuid, integer, boolean, text, text, text, timestamptz, timestamptz, text, boolean, text)', 'execute'), 'authenticated may');

select * from finish();
rollback;
