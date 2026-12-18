-- Staff console reads (migration 20261231998390): a business's settings under the reason grant, masked, one read row per look; the platform's switches read-only. Real functions, rolled back.
begin;
select no_plan();
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_owner', 's_support', 's_finance']) n;
select app.operator_register_staff('s_owner@staff.test', 'The Owner', 'owner');
select app.operator_register_staff('s_support@staff.test', 'Sia Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');

create function pg_temp.st(p_user text, p_sql text) returns text language plpgsql as $$
declare v text;
begin
  perform set_config('request.jwt.claims', case when p_user = 'anon' then '' else json_build_object('sub', tests.uid(p_user), 'role', 'authenticated', 'aal', 'aal2', 'session_id', 'sess-' || p_user || '-0001')::text end, true);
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

-- A. the business settings: only with a live grant of one's own, never for finance, masked, one read row
select is(pg_temp.st('s_support', format($q$select public.admin_business_settings(%L, %L)::text$q$, tests.tid('a'), gen_random_uuid())), 'ERR:SM944', 'A1: no grant, no settings');
select is(pg_temp.st('s_finance', format($q$select public.admin_business_settings(%L, %L)::text$q$, tests.tid('a'), gen_random_uuid())), 'ERR:42501', 'A2: finance does not read a business profile');
select is(pg_temp.st('a_owner', format($q$select public.admin_business_settings(%L, %L)::text$q$, tests.tid('a'), gen_random_uuid())), 'ERR:SM941', 'A3: nor does a shop owner (not staff)');
create temp table g as select (pg_temp.st('s_support', format($q$select public.admin_access_open(%L, 'profile', 'support_ticket', 'The shop asked why calls stop at 9')::text$q$, tests.tid('a')))::jsonb ->> 'access_id')::uuid as id;
select isnt((select id from g), null, 'A4 (setup) support opened a grant with a reason');
create temp table r as select pg_temp.st('s_support', format($q$select public.admin_business_settings(%L, %L)::text$q$, tests.tid('a'), (select id from g))) as t;
select is(left((select t from r), 4) <> 'ERR:', true, 'A5: with the grant the settings come back');
select is((select array(select jsonb_object_keys(t::jsonb) order by 1) from r),
          array['account', 'assistant', 'billing', 'calling', 'numbers', 'privacy', 'sources', 'team', 'verification', 'whatsapp'], 'A6: every block is there');
select is((select position((select u.email from auth.users u where u.id = tests.uid('a_owner')) in t) from r), 0, 'A7: no member e-mail in clear');
select is((select jsonb_array_length(t::jsonb -> 'team' -> 'members') > 0 from r), true, 'A8: the members are listed');
select is((select (t::jsonb -> 'team' -> 'members' -> 0 ->> 'email') like '%***@%' from r), true, 'A9: masked');
select is((select count(*) from admin.audit a where a.action = 'read' and a.tenant_id = tests.tid('a') and a.staff_id = tests.uid('s_support')), 1::bigint, 'A10: one read row for the look');
select is(pg_temp.st('s_owner', format($q$select public.admin_business_settings(%L, %L)::text$q$, tests.tid('a'), (select id from g))), 'ERR:SM944', 'A11: another staff member cannot use that grant');
select is(pg_temp.st('s_support', format($q$select public.admin_business_settings(%L, %L)::text$q$, tests.tid('b'), (select id from g))), 'ERR:SM944', 'A12: nor is it good for another business');
update admin.access_grants set created_at = now() - interval '1 hour', expires_at = now() - interval '1 minute' where id = (select id from g);
select is(pg_temp.st('s_support', format($q$select public.admin_business_settings(%L, %L)::text$q$, tests.tid('a'), (select id from g))), 'ERR:SM944', 'A13: an expired grant shows nothing');

-- B. the access reason: every look the shop sees carries typed words
select is(pg_temp.st('s_support', format($q$select public.admin_access_open(%L, 'profile', 'incident')::text$q$, tests.tid('a'))), 'ERR:SM946', 'B1: no words, no look');
select is(pg_temp.st('s_support', format($q$select public.admin_access_open(%L, 'profile', 'incident', '  ')::text$q$, tests.tid('a'))), 'ERR:SM946', 'B2: blanks are no words');
select is((select count(*) from admin.audit a where a.action = 'access' and a.customer_visible and (a.reason_text is null or char_length(a.reason_text) < 3)), 0::bigint, 'B3: no look the shop sees is without a reason');

-- C. the platform settings: staff read them, nobody else; no seller identity number
select is(pg_temp.st('a_owner', 'select public.admin_platform_settings()::text'), 'ERR:SM941', 'C1: a shop owner cannot read them (not staff)');
select is(pg_temp.st('anon', 'select public.admin_platform_settings()::text'), 'ERR:42501', 'C2: nor a stranger');
create temp table p as select pg_temp.st('s_finance', 'select public.admin_platform_settings()::text') as t;
select is(left((select t from p), 4) <> 'ERR:', true, 'C3: finance reads them');
select is((select t::jsonb -> 'flags' ? 'outbox_enabled' from p), true, 'C4: the outbox switch is among the flags');
select is((select (t::jsonb -> 'picker') ? 'daily_cap' from p), true, 'C5: the picker and its cap');
select is((select jsonb_typeof(t::jsonb -> 'prices' -> 'plans') from p), 'array', 'C6: the charged plan prices');
select is((select position('seller' in t) from p), 0, 'C7: no seller identity in the read');
select is((select count(*) from admin.audit a where a.staff_id = tests.uid('s_finance')), 0::bigint, 'C8: the polling screen writes no log row');

-- D. the shop's activity log names what support did, as a closed word, on every row the shop sees
select is((select jsonb_agg(x ->> 'action') from jsonb_array_elements(pg_temp.st('a_owner', format($q$select (public.activity_log(%L, 50, null, null, 'support') -> 'items')::text$q$, tests.tid('a')))::jsonb) x),
          '["view"]'::jsonb, 'D1: the look support made above reads as the word view');
-- every staff function that writes a row the shop sees uses an action that has its own word (a new one without a word fails here: give it one in app.support_action_word)
select is((select coalesce(string_agg(distinct m[1], ', ' order by m[1]), '')
             from pg_proc p, regexp_matches(p.prosrc, $r$admin\.log\(\s*[a-z_.]+\s*,\s*'([a-z_]+)'[^;]*?,\s*true\s*\)$r$, 'g') m
            where p.pronamespace = 'public'::regnamespace and app.support_action_word(m[1]) = 'change'), '',
          'D2: every customer-visible staff action maps to a closed word');
select is(app.support_action_word('something_new'), 'change', 'D3: an unknown action reads as a change, never as a look');

select * from finish();
rollback;
