-- Staff console, "Early access requests" (migration 20261231997930): owner and support staff read who asked for early access, never the phone, e-mail or contact key; 50 a page; two counters; every read is written
-- to admin.audit; members, finance, anon and a staff account without the second factor are refused. Real function, rolled back.
begin;
select no_plan();
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_owner', 's_support', 's_finance']) n;
select app.operator_register_staff('s_owner@staff.test', 'The Owner', 'owner');
select app.operator_register_staff('s_support@staff.test', 'Sia Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');

create function pg_temp.st(p_user text, p_aal text, p_sid text, p_sql text) returns text language plpgsql as $$
declare v text;
begin
  perform set_config('request.jwt.claims', case when p_user = 'anon' then '' else json_build_object('sub', tests.uid(p_user), 'role', 'authenticated', 'aal', p_aal, 'session_id', p_sid)::text end, true);
  perform set_config('request.jwt.claim.sub', case when p_user = 'anon' then '' else tests.uid(p_user)::text end, true);
  perform set_config('role', case when p_user = 'anon' then 'anon' else 'authenticated' end, true);
  execute p_sql into v;
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return v;
exception when others then
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return 'ERR:' || sqlstate;
end $$;
create function pg_temp.page(p_user text, p_sql text) returns text language sql as $$ select pg_temp.st(p_user, 'aal2', 'sess-' || p_user || '-0001', p_sql) $$;

-- rows that are there already (a fresh database has none) are removed inside this rolled-back test so the counts below are exact
delete from privacy.waitlist_entries;

-- A. what the function is
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'admin_early_access_requests' and p.prosecdef
  and p.proconfig @> array['search_path=""'] and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 1::bigint, 'A1 one security-definer function, search path locked, not for anon');
select is((select position('admin.staff_check' in p.prosrc) > 0 and position('admin.staff_check' in p.prosrc) < position('privacy.waitlist_entries' in p.prosrc) from pg_proc p where p.proname = 'admin_early_access_requests'), true, 'A2 the staff check comes before the first read');
select is((select p.prosrc ~* '(phone|email|contact_key|select \*)' from pg_proc p where p.proname = 'admin_early_access_requests'), false, 'A3 the function never names a phone, an e-mail, the contact key or "select *"');
select is(has_table_privilege('authenticated', 'privacy.waitlist_entries', 'select') or has_table_privilege('anon', 'privacy.waitlist_entries', 'select'), false, 'A4 the table itself stays closed to every client role');

-- B. who may read it
select is(pg_temp.page('anon', 'select public.admin_early_access_requests()::text'), 'ERR:42501', 'B1 a stranger cannot call it');
select is(pg_temp.page('a_owner', 'select public.admin_early_access_requests()::text'), 'ERR:SM941', 'B2 a workspace Owner is not staff');
select is(pg_temp.page('s_finance', 'select public.admin_early_access_requests()::text'), 'ERR:42501', 'B3 finance staff may not');
select is(pg_temp.st('s_support', 'aal1', 'sess-s_support-0001', 'select public.admin_early_access_requests()::text'), 'ERR:SM942', 'B4 staff without the second factor are refused');
select is(pg_temp.st('s_support', 'aal2', null, 'select public.admin_early_access_requests()::text'), 'ERR:SM943', 'B5 and without a session');
select is((select count(*) from admin.audit where target_id = 'early_access'), 0::bigint, 'B6 no refusal wrote a line to the staff log');

-- C. an empty list says so
select is(pg_temp.page('s_support', 'select public.admin_early_access_requests()::text')::jsonb ->> 'total', '0', 'C1 nobody yet: total 0');
select is(pg_temp.page('s_support', 'select (public.admin_early_access_requests() -> ''items'')::text'), '[]', 'C2 and an empty list of items');
select is(pg_temp.page('s_support', 'select (public.admin_early_access_requests() -> ''by_language'')::text'), '[]', 'C3 and empty counters');

-- D. what a row shows
insert into privacy.waitlist_entries (contact_key, name, business_type, city, phone, email, language, marketing_opt_in, notice_version, created_at, inbox_sent_at) values
  ('k1', 'Asha Rao', 'textiles', 'Dharmavaram', '+919800011111', null, 'te', true, '2026-12', '2026-12-08 10:00+00', '2026-12-08 10:05+00'),
  ('k2', 'Ben Joseph', 'education', 'Kochi', null, 'ben.joseph.test@example.test', 'ml', false, '2026-12', '2026-12-08 11:00+00', null),
  ('k3', 'Chitra K', 'textiles', 'Mysuru', '+919800022222', 'chitra.k.test@example.test', 'kn', true, '2026-12', '2026-12-08 12:00+00', '2026-12-08 12:05+00'),
  ('k4', 'Dev Sharma', 'other', 'Pune', '+919800033333', null, 'hi', true, '2026-12', '2026-12-08 13:00+00', null),
  ('k5', 'Esha N', 'construction', 'Chennai', null, 'esha.n.test@example.test', 'ta', true, '2026-12', '2026-12-08 14:00+00', '2026-12-08 14:05+00'),
  ('k6', 'Farid A', 'textiles', 'Hyderabad', '+919800044444', null, 'en', true, '2026-12', '2026-12-08 15:00+00', '2026-12-08 15:05+00');
create temp table got as select pg_temp.page('s_support', 'select public.admin_early_access_requests()::text')::jsonb as j;
select is((select j ->> 'total' from got), '6', 'D1 the total counts every entry');
select is((select string_agg(x ->> 'name', ',' order by o) from got, jsonb_array_elements(j -> 'items') with ordinality t(x, o)), 'Farid A,Esha N,Dev Sharma,Chitra K,Ben Joseph,Asha Rao', 'D2 newest first');
select is((select string_agg(k, ',' order by k) from got, jsonb_object_keys(j -> 'items' -> 0) k), 'business_type,city,created_at,hello_sent,id,language,name,status', 'D3 a row holds exactly name, kind of business, town, language, date, hello sent, and an id');
select is((select string_agg((x ->> 'hello_sent'), ',' order by o) from got, jsonb_array_elements(j -> 'items') with ordinality t(x, o)), 'true,true,false,true,false,true', 'D4 whether the hello e-mail went');
select is((select j ->> 'hello_pending' from got), '2', 'D5 two hello e-mails are still waiting');
select is((select position('9800011111' in j::text) + position('example.test' in j::text) + position('"phone"' in j::text) + position('"email"' in j::text) + position('contact_key' in j::text) from got), 0, 'D6 no phone number, e-mail address or key anywhere in the answer');
select is((select (j -> 'by_business_type')::text from got), '[{"key": "textiles", "count": 3}, {"key": "construction", "count": 1}, {"key": "education", "count": 1}, {"key": "other", "count": 1}]', 'D7 the counter by kind of business (most first)');
select is((select (j -> 'by_language')::text from got), '[{"key": "en", "count": 1}, {"key": "hi", "count": 1}, {"key": "kn", "count": 1}, {"key": "ml", "count": 1}, {"key": "ta", "count": 1}, {"key": "te", "count": 1}]', 'D8 the counter by language (ties by key)');
select is((select j -> 'next' from got), 'null'::jsonb, 'D9 one page: no next marker');
select is(pg_temp.page('s_owner', 'select (public.admin_early_access_requests() ->> ''total'')'), '6', 'D10 the owner reads the same');

-- E. the staff log: one line for every successful read, naming the person who read, never the people read about
select is((select count(*) from admin.audit where target_id = 'early_access'), 5::bigint, 'E1 one line per successful read (five so far)');
select is((select string_agg(distinct a.action || '|' || a.target_kind || '|' || a.customer_visible::text || '|' || (a.tenant_id is null)::text, ',') from admin.audit a where a.target_id = 'early_access'), 'list|business|false|true', 'E2 written as a list read, not shown to any shop, no business named');
select is((select count(*) from admin.audit a where a.target_id = 'early_access' and a.staff_id = tests.uid('s_owner')), 1::bigint, 'E3 and by whom');

-- F. pages of fifty and the marker
insert into privacy.waitlist_entries (contact_key, name, business_type, city, phone, language, marketing_opt_in, notice_version, created_at)
select 'p' || g, 'Person ' || g, 'other', 'Town', '+9198000' || lpad(g::text, 5, '0'), 'en', true, '2026-12', '2026-12-01 00:00+00'::timestamptz + g * interval '1 minute' from generate_series(1, 54) g;
create temp table p1 as select pg_temp.page('s_support', 'select public.admin_early_access_requests()::text')::jsonb as j;
select is((select jsonb_array_length(j -> 'items') from p1), 50, 'F1 the first page holds 50');
select is((select j ->> 'total' from p1), '60', 'F2 the total is still all of them');
select is((select j -> 'next' ->> 'after_id' is not null from p1), true, 'F3 and says where the next page starts');
create temp table p2 as select pg_temp.page('s_support', format($q$select public.admin_early_access_requests(50, %L, %L)::text$q$, (select j -> 'next' ->> 'after_at' from p1), (select j -> 'next' ->> 'after_id' from p1)))::jsonb as j;
select is((select jsonb_array_length(j -> 'items') from p2), 10, 'F4 the second page holds the other ten');
select is((select j -> 'next' from p2), 'null'::jsonb, 'F5 and has no next marker');
select is((select count(distinct x ->> 'id') from (select jsonb_array_elements(j -> 'items') x from p1 union all select jsonb_array_elements(j -> 'items') from p2) u), 60::bigint, 'F6 no entry is on both pages and none is skipped');
select is(pg_temp.page('s_support', 'select public.admin_early_access_requests(0)::text'), 'ERR:22023', 'F7 a page of zero is refused');
select is(pg_temp.page('s_support', 'select public.admin_early_access_requests(51)::text'), 'ERR:22023', 'F8 and a page over fifty');
select is(pg_temp.page('s_support', $q$select public.admin_early_access_requests(50, now(), null)::text$q$), 'ERR:22023', 'F9 half a marker is refused');
select is(pg_temp.page('s_support', 'select public.admin_early_access_requests(null)::text'), 'ERR:22023', 'F10 and no page size');
select is((select count(*) from admin.audit where target_id = 'early_access'), 7::bigint, 'F11 each page read was logged (the refused calls were not)');

select * from finish();
rollback;
