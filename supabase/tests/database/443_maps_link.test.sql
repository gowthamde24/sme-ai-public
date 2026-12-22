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

-- G. every shared example (packages/contracts/maps_url_examples.json; the URL as UTF-8 hex, so invisible characters survive) against the table's CHECK; a Python test keeps this list equal to the file
create function pg_temp.ok_url(p_hex text) returns boolean language plpgsql as $$
begin
  update workspace.profiles set maps_url = convert_from(decode(p_hex, 'hex'), 'UTF8') where tenant_id = tests.tid('a');
  return true;
exception when check_violation then return false;
end $$;
select is(pg_temp.ok_url('68747470733a2f2f6d6170732e6170702e676f6f2e676c2f41624364456631323358795a'), true, 'G-accepted-1: a short link from the share button');
select is(pg_temp.ok_url('68747470733a2f2f6d6170732e6170702e676f6f2e676c2f41624364456631323358795a3f675f73743d6977'), true, 'G-accepted-2: a short link with Google''s tracking');
select is(pg_temp.ok_url('68747470733a2f2f7777772e676f6f676c652e636f6d2f6d6170732f706c6163652f4578616d706c652b53696c6b732f4031372e363836382c38332e323138352c31377a2f646174613d21336d312134623121346d3621336d352131733078303a30783121386d3221336431372e3638363821346438332e3231383521313673253246672532463131616263313233'), true, 'G-accepted-3: a desktop place link with !16s%2Fg%2F in its data');
select is(pg_temp.ok_url('68747470733a2f2f7777772e676f6f676c652e636f6d2f6d6170732f706c6163652f4578616d706c6525323053696c6b732532432b4578616d706c65746f776e2f4031372e36382c38332e32312c31377a'), true, 'G-accepted-4: a place name with an encoded space and comma');
select is(pg_temp.ok_url('68747470733a2f2f7777772e676f6f676c652e636f6d2f6d6170732f706c6163652f55726c616d2b4578616d706c652b53746f7265732f4031382e312c38332e392c31357a'), true, 'G-accepted-5: a place called Urlam (url inside a word is fine)');
select is(pg_temp.ok_url('68747470733a2f2f6d6170732e676f6f676c652e636f6d2f3f713d4578616d706c652b53696c6b732c2b4578616d706c65746f776e'), true, 'G-accepted-6: a search link');
select is(pg_temp.ok_url('68747470733a2f2f6d6170732e676f6f676c652e636f6d'), true, 'G-accepted-7: maps.google.com without a path');
select is(pg_temp.ok_url('68747470733a2f2f676f6f676c652e636f6d2f6d6170732f4031372e3338352c37382e3438362c31357a'), true, 'G-accepted-8: google.com/maps at a point');
select is(pg_temp.ok_url('68747470733a2f2f7777772e676f6f676c652e636f6d2f6d617073'), true, 'G-accepted-9: www.google.com/maps alone');
select is(pg_temp.ok_url('68747470733a2f2f676f6f2e676c2f6d6170732f41624331323378797a'), true, 'G-accepted-10: an old goo.gl/maps link');
select is(pg_temp.ok_url('68747470733a2f2f672e636f2f6b67732f41624331323378'), true, 'G-accepted-11: a Knowledge panel link');
select is(pg_temp.ok_url('68747470733a2f2f7777772e676f6f676c652e636f6d2f6d6170732f706c6163652fe0b0b6e0b18de0b0b0e0b1802be0b0b8e0b0bfe0b0b2e0b18de0b095e0b18de0b0b8e0b18d2f4031372e36382c38332e32312c31377a'), true, 'G-accepted-12: a Telugu place name, raw');
select is(pg_temp.ok_url('68747470733a2f2f7777772e676f6f676c652e636f6d2f6d6170732f706c6163652f2545302542302542362545302542312538442545302542302542302545302542312538302532302545302542302542382545302542302542462545302542302542322545302542312538442545302542302539352545302542312538442545302542302542382545302542312538442f4031372e36382c38332e32312c31377a'), true, 'G-accepted-13: a Telugu place name, percent-encoded');
select is(pg_temp.ok_url('68747470733a2f2f7777772e676f6f676c652e636f6d2f6d6170732f706c6163652fe0a489e0a4a6e0a4bee0a4b9e0a4b0e0a4a32be0a4b8e0a4bee0a4a1e0a4bce0a5802f4032362e392c37352e382c31357a'), true, 'G-accepted-14: a Hindi place name, raw');
select is(pg_temp.ok_url('68747470733a2f2f7777772e676f6f676c652e636f6d2f6d6170732f7365617263682f3f6170693d312671756572793d31372e3638363825324338332e32313835'), true, 'G-accepted-15: a search with a plus sign and a pin');
select is(pg_temp.ok_url('68747470733a2f2f6d6170732e676f6f676c652e636f6d2f75726c3f713d68747470733a2f2f6578616d706c652e636f6d'), false, 'G-refused-1: Google''s redirect on maps.google.com');
select is(pg_temp.ok_url('68747470733a2f2f676f6f676c652e636f6d2f75726c3f713d68747470733a2f2f6578616d706c652e636f6d'), false, 'G-refused-2: Google''s redirect on google.com');
select is(pg_temp.ok_url('68747470733a2f2f7777772e676f6f676c652e636f6d2f75726c3f713d68747470733a2f2f6578616d706c652e636f6d'), false, 'G-refused-3: Google''s redirect on www.google.com');
select is(pg_temp.ok_url('68747470733a2f2f6d6170732e676f6f676c652e636f6d2f253735726c3f713d68747470733a2f2f6578616d706c652e636f6d'), false, 'G-refused-4: the redirect with an encoded letter');
select is(pg_temp.ok_url('68747470733a2f2f6d6170732e676f6f676c652e636f6d3a3434332f3f713d78'), false, 'G-refused-5: a port');
select is(pg_temp.ok_url('687474703a2f2f6d6170732e6170702e676f6f2e676c2f41624364456631323358795a'), false, 'G-refused-6: http, not https');
select is(pg_temp.ok_url('68747470733a2f2f757365723a7077406d6170732e676f6f676c652e636f6d2f3f713d78'), false, 'G-refused-7: user and password');
select is(pg_temp.ok_url('68747470733a2f2f6d6170732e676f6f676c652e636f6d406578616d706c652e636f6d2f78'), false, 'G-refused-8: another host behind an @');
select is(pg_temp.ok_url('68747470733a2f2f7777772e676f6f676c652e636f6d2f6d6170732f2e2e2f75726c3f713d78'), false, 'G-refused-9: a /../ step');
select is(pg_temp.ok_url('68747470733a2f2f7777772e676f6f676c652e636f6d2f6d6170732f2e2f706c6163652f78'), false, 'G-refused-10: a /./ step');
select is(pg_temp.ok_url('68747470733a2f2f7777772e676f6f676c652e636f6d2f6d6170732f2532652532652f75726c3f713d78'), false, 'G-refused-11: an encoded /../ step');
select is(pg_temp.ok_url('68747470733a2f2f7777772e676f6f676c652e636f6d2f6d6170732532462e2e25324675726c3f713d78'), false, 'G-refused-12: an encoded slash and dots');
select is(pg_temp.ok_url('68747470733a2f2f6d6170732e6170702e676f6f2e676c2f253235326525323532652f78'), false, 'G-refused-13: double encoding');
select is(pg_temp.ok_url('68747470733a2f2f6578616d706c652e636f6d2f6d6170732f706c6163652f78'), false, 'G-refused-14: another site with /maps');
select is(pg_temp.ok_url('68747470733a2f2f6d6170732e676f6f676c652e636f6d2e6578616d706c652e636f6d2f78'), false, 'G-refused-15: a look-alike host');
select is(pg_temp.ok_url('68747470733a2f2f676f6f2e676c2f416243313233'), false, 'G-refused-16: goo.gl outside /maps');
select is(pg_temp.ok_url('68747470733a2f2f676f6f2e676c2f6d61707366616b65'), false, 'G-refused-17: goo.gl with a path that only starts like /maps');
select is(pg_temp.ok_url('68747470733a2f2f7777772e676f6f676c652e636f6d2f7365617263683f713d73686f70'), false, 'G-refused-18: google.com outside /maps');
select is(pg_temp.ok_url('68747470733a2f2f672e636f2f6f74686572'), false, 'G-refused-19: g.co outside /kgs');
select is(pg_temp.ok_url('6a6176617363726970743a616c657274283129'), false, 'G-refused-20: javascript');
select is(pg_temp.ok_url('6d6170732e6170702e676f6f2e676c2f416243'), false, 'G-refused-21: no scheme');
select is(pg_temp.ok_url('68747470733a2f2f6d6170732e6170702e676f6f2e676c2f41622043'), false, 'G-refused-22: a space');
select is(pg_temp.ok_url('68747470733a2f2f6d6170732e6170702e676f6f2e676c2f3c7363726970743e'), false, 'G-refused-23: an angle bracket');
select is(pg_temp.ok_url('68747470733a2f2f6d6170732e6170702e676f6f2e676c2f4162e2808b43'), false, 'G-refused-24: a zero-width space');
select is(pg_temp.ok_url('68747470733a2f2f6d6170732e6170702e676f6f2e676c2f254532253830253842416243'), false, 'G-refused-25: an encoded zero-width space (U+200B)');
select is(pg_temp.ok_url('68747470733a2f2f6d6170732e6170702e676f6f2e676c2f256532253830253862416243'), false, 'G-refused-26: an encoded zero-width space in lower-case hex');
select is(pg_temp.ok_url('68747470733a2f2f7777772e676f6f676c652e636f6d2f6d6170732f706c6163652f4578616d706c6525453225383025414553696c6b73'), false, 'G-refused-27: an encoded right-to-left override (U+202E)');
select is(pg_temp.ok_url('68747470733a2f2f6d6170732e6170702e676f6f2e676c2f416225453225383125413043'), false, 'G-refused-28: an encoded word joiner (U+2060)');
select is(pg_temp.ok_url('68747470733a2f2f6d6170732e6170702e676f6f2e676c2f254546254242254246416243'), false, 'G-refused-29: an encoded byte-order mark (U+FEFF)');
select is(pg_temp.ok_url('68747470733a2f2f6d6170732e6170702e676f6f2e676c2f416225433225414443'), false, 'G-refused-30: an encoded soft hyphen (U+00AD)');
select is(pg_temp.ok_url('68747470733a2f2f6d6170732e6170702e676f6f2e676c2f416243253041'), false, 'G-refused-31: an encoded control character (a newline)');
select is(pg_temp.ok_url('68747470733a2f2f4d6170732e476f6f676c652e636f6d2f3f713d78'), false, 'G-refused-32: host must be sent in lowercase (the web lowercases it first)');
select is(pg_temp.ok_url('68747470733a2f2f6d6170732e6170702e676f6f2e676c2f616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161'), false, 'G-refused-33: 501 characters');
select is(pg_temp.ok_url(''), false, 'G-refused-34: empty');

select * from finish();
rollback;
