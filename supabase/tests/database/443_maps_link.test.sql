-- The shop's Google Maps link (migration 20261231998680): only the workspace's own Owner sets it, the table refuses anything that is not a Google Maps https link, any member reads it (the key only when set),
-- and only the scheduler account reads the place of ONE workspace for the fixed WhatsApp reply. All data is invented.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('outsider@test.local');

create function pg_temp.bset(p_user text, p_patch text, p_tenant text default 'a') returns text language plpgsql as $$
begin
  perform tests.as_aal('aal1');
  return tests.scalar_as(tests.uid(p_user), format('select public.workspace_business_set(%L, %L::jsonb)::text', tests.tid(p_tenant), p_patch));
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.bget(p_user text, p_tenant text default 'a') returns text language plpgsql as $$
begin
  perform tests.as_aal('aal1');
  return tests.scalar_as(tests.uid(p_user), format($q$select coalesce((public.workspace_business_get(%L)) ->> 'maps_url', 'none')$q$, tests.tid(p_tenant)));
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.place(p_tenant text, p_user text default 'outsider') returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid(p_user), format($q$select public.scheduler_shop_place(%L)::text$q$, tests.tid(p_tenant)));
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.w(p_sql text, p_user text default 'outsider') returns text language plpgsql as $$
begin return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.url() returns text language sql as $$ select coalesce((select maps_url from workspace.profiles where tenant_id = tests.tid('a')), 'none') $$;

-- A. who sets it: the workspace's own Owner only
select is(pg_temp.bset('a_admin', '{"maps_url":"https://maps.app.goo.gl/TestPinA1"}'), 'ERR:42501', 'A1: an Admin cannot set the link');
select is(pg_temp.bset('a_sales', '{"maps_url":"https://maps.app.goo.gl/TestPinA1"}'), 'ERR:42501', 'A2: a sales member cannot');
select is(pg_temp.bset('a_viewer', '{"maps_url":"https://maps.app.goo.gl/TestPinA1"}'), 'ERR:42501', 'A3: a viewer cannot');
select is(pg_temp.bset('b_owner', '{"maps_url":"https://maps.app.goo.gl/TestPinA1"}', 'a'), 'ERR:42501', 'A4: another workspace''s Owner cannot');
select is(pg_temp.url(), 'none', 'A5: nothing was stored by the refused calls');
select is((pg_temp.bset('a_owner', '{"maps_url":"  https://maps.app.goo.gl/TestPinA1  "}'))::jsonb ->> 'maps_url', 'https://maps.app.goo.gl/TestPinA1', 'A6: the Owner sets it (trimmed) and the answer carries it');
select is((select count(*) from public.audit_events where tenant_id = tests.tid('a') and action = 'workspace.business_saved' and new_values -> 'changed' = '["maps_url"]'::jsonb
            and new_values::text not like '%TestPinA1%'), 1::bigint, 'A7: audited once by its key, never its value');

-- B. the rule, in the save and in the table
select is(pg_temp.bset('a_owner', '{"maps_url":"http://maps.app.goo.gl/TestPinA1"}'), 'ERR:22023', 'B1: http is refused');
select is(pg_temp.bset('a_owner', '{"maps_url":"https://example.com/maps"}'), 'ERR:22023', 'B2: another site is refused');
select is(pg_temp.bset('a_owner', '{"maps_url":"https://user:pw@maps.google.com/x"}'), 'ERR:22023', 'B3: user:password@ is refused');
select is(pg_temp.bset('a_owner', '{"maps_url":"https://maps.google.com.example.com/x"}'), 'ERR:22023', 'B4: a look-alike host is refused');
select is(pg_temp.bset('a_owner', '{"maps_url":"https://goo.gl/TestPin"}'), 'ERR:22023', 'B5: goo.gl outside /maps is refused');
select is(pg_temp.bset('a_owner', '{"maps_url":"https://www.google.com/search?q=x"}'), 'ERR:22023', 'B6: google.com outside /maps is refused');
select is(pg_temp.bset('a_owner', '{"maps_url":"https://maps.app.goo.gl/a b"}'), 'ERR:22023', 'B7: a space is refused');
select is(pg_temp.bset('a_owner', format('{"maps_url":"https://maps.app.goo.gl/%s"}', repeat('a', 480))), 'ERR:22023', 'B8: more than 500 characters is refused');
select is(pg_temp.bset('a_owner', '{"maps_url":""}'), 'ERR:22023', 'B9: an empty string is refused (null clears)');
select is(pg_temp.bset('a_owner', '{"maps_url":5}'), 'ERR:22023', 'B10: a number is refused');
select is(pg_temp.url(), 'https://maps.app.goo.gl/TestPinA1', 'B11: the saved link is unchanged after the refusals');
select throws_ok($q$update workspace.profiles set maps_url = 'https://example.com/maps' where tenant_id = tests.tid('a')$q$, '23514', null, 'B12: the table refuses another site');
select throws_ok($q$update workspace.profiles set maps_url = 'https://g.co/other' where tenant_id = tests.tid('a')$q$, '23514', null, 'B13: and g.co outside /kgs');
select lives_ok($q$update workspace.profiles set maps_url = 'https://www.google.com/maps/place/Test+Shop/@17.38,78.48,17z' where tenant_id = tests.tid('a')$q$, 'B14: a www.google.com/maps link is accepted');
select lives_ok($q$update workspace.profiles set maps_url = 'https://g.co/kgs/TestPin' where tenant_id = tests.tid('a')$q$, 'B15: a g.co/kgs link is accepted');
select throws_ok($q$update workspace.profiles set maps_url = 'https://maps.google.com/url?q=https://example.com' where tenant_id = tests.tid('a')$q$, '23514', null, 'B16: Google''s redirect path is refused');
select throws_ok($q$update workspace.profiles set maps_url = 'https://www.google.com/maps/../url?q=x' where tenant_id = tests.tid('a')$q$, '23514', null, 'B17: a /../ step is refused');
select throws_ok($q$update workspace.profiles set maps_url = 'https://www.google.com/maps/./x' where tenant_id = tests.tid('a')$q$, '23514', null, 'B18: a /./ step is refused');
select throws_ok($q$update workspace.profiles set maps_url = 'https://www.google.com/maps/%2E%2e/x' where tenant_id = tests.tid('a')$q$, '23514', null, 'B19: an encoded dot is refused (any case)');
select throws_ok($q$update workspace.profiles set maps_url = 'https://maps.google.com/%75rl?q=x' where tenant_id = tests.tid('a')$q$, '23514', null, 'B20: an encoded letter is refused');
select lives_ok($q$update workspace.profiles set maps_url = 'https://www.google.com/maps/place/Test%20Shop%2C+Test+Town' where tenant_id = tests.tid('a')$q$, 'B21: an encoded space and comma are accepted');
select pg_temp.bset('a_owner', '{"maps_url":"https://maps.app.goo.gl/TestPinA1"}');

-- C. who reads it: any member of the workspace; the key only when it is set
select is(pg_temp.bget('a_viewer'), 'https://maps.app.goo.gl/TestPinA1', 'C1: a viewer reads it');
select is(pg_temp.bget('b_owner', 'a'), 'ERR:42501', 'C2: another workspace''s Owner does not');
select is(pg_temp.bget('b_owner', 'b'), 'none', 'C3: a workspace without a link has no key');
select is((pg_temp.bset('a_owner', '{"maps_url":null}'))::jsonb ? 'maps_url', false, 'C4: null clears it, and the answer has no key');
select is(pg_temp.url(), 'none', 'C5: cleared in the table');
select pg_temp.bset('a_owner', '{"maps_url":"https://maps.app.goo.gl/TestPinA1","address_line":"4-5 Test Road","area":"Test Market"}');

-- D. the place for the fixed reply: the scheduler account only, one workspace
select is(pg_temp.place('a', 'a_owner'), 'ERR:42501', 'D1: a workspace Owner cannot read it');
select is(pg_temp.place('a', 'a_viewer'), 'ERR:42501', 'D2: nor a member');
select is((pg_temp.place('a'))::jsonb ->> 'maps_url', 'https://maps.app.goo.gl/TestPinA1', 'D3: the scheduler reads A''s link');
select is((pg_temp.place('a'))::jsonb ->> 'address_line', '4-5 Test Road', 'D4: and A''s street address');
select is(coalesce((pg_temp.place('b'))::jsonb ->> 'maps_url', 'none'), 'none', 'D5: B''s place never carries A''s link');
select is(pg_temp.w($q$select public.scheduler_shop_place(null)::text$q$), 'ERR:42501', 'D6: no workspace is a refusal');
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'scheduler_shop_place'
            and p.prosecdef and p.proconfig @> array['search_path=""'] and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 1::bigint,
          'D7: a SECURITY DEFINER function with an empty search_path, for authenticated callers only');

-- E. the shop's own closed dates travel with its week (the fixed reply says a closed date within seven days)
set local session_replication_role = replica;
insert into public.store_settings (tenant_id, weekly_hours, closed_dates) values (tests.tid('a'), app.visit_default_hours(), array['2026-12-25'::date]);
reset session_replication_role;
select is((pg_temp.place('a'))::jsonb -> 'hours' -> 'closed_dates', '["2026-12-25"]'::jsonb, 'E1: the closed dates are in the hours');
select is(jsonb_typeof((pg_temp.place('a'))::jsonb -> 'hours' -> 'weekly'), 'object', 'E2: next to the shop''s own week');

-- F. the CALL's pack: the address and the name to search, never the link; only when an address line or a town is saved
select is((pg_temp.w(format($q$select (public.phone_fact_pack(%L) -> 'place')::text$q$, tests.tid('a'))))::jsonb ->> 'address_line', '4-5 Test Road', 'F1: the call''s pack carries A''s street address');
select is((pg_temp.w(format($q$select (public.phone_fact_pack(%L) -> 'place')::text$q$, tests.tid('a'))))::jsonb ->> 'area', 'Test Market', 'F2: and its area');
select is((pg_temp.w(format($q$select (public.phone_fact_pack(%L) -> 'place')::text$q$, tests.tid('a'))))::jsonb ? 'name', true, 'F3: and the business name to search');
select is(position('maps.app.goo.gl' in pg_temp.w(format($q$select public.phone_fact_pack(%L)::text$q$, tests.tid('a')))), 0, 'F4: the link is never in the call''s pack');
update workspace.profiles set address_line = null, town = null where tenant_id = tests.tid('b');
select is(pg_temp.w(format($q$select (public.phone_fact_pack(%L) ? 'place')::text$q$, tests.tid('b'))), 'false', 'F5: no address line and no town: no key');
insert into workspace.profiles (tenant_id, town) values (tests.tid('b'), 'Test Town B') on conflict (tenant_id) do update set town = excluded.town;
select is(pg_temp.w(format($q$select (public.phone_fact_pack(%L) -> 'place' ->> 'town')$q$, tests.tid('b'))), 'Test Town B', 'F6: a town alone is enough, and B''s pack has B''s own town');
select is(pg_temp.w(format($q$select (public.phone_fact_pack(%L) -> 'place' ->> 'address_line')$q$, tests.tid('b'))), null, 'F7: never A''s address in B''s pack');
select is(pg_temp.w(format($q$select (public.phone_fact_pack(%L) ? 'place')::text$q$, tests.tid('a')), 'b_owner'), 'ERR:42501', 'F8: another workspace''s owner never reads this pack (998660 lets only the own Owner/Admin and the scheduler in)');

select * from finish();
rollback;
