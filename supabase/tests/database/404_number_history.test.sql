-- One number's history (migration 20261231998190): any member of the workspace reads when it was bought, its rent and the calls it handled; nobody else, and no other workspace's number. Real function, rolled back.
begin;
select no_plan();
select tests.seed_two_tenants();

create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;

insert into public.phone_numbers (id, tenant_id, number, provider, created_at) values
  ('00000000-0000-4000-8000-0000000000a1', tests.tid('a'), '+919000000041', 'voicelink', '2026-11-24 10:00+00'),
  ('00000000-0000-4000-8000-0000000000b1', tests.tid('b'), '+919000000042', 'voicelink', '2026-12-01 10:00+00');
insert into pricing.number_rent (phone_number_id, tenant_id, status, price_paise, paid_until) values
  ('00000000-0000-4000-8000-0000000000a1', tests.tid('a'), 'active', 29900, '2027-01-24 10:00+00');
insert into public.phone_calls (id, tenant_id, direction, state, refuse_reason, provider, sandbox, simulated, line_id, answered_at, created_at, ended_at) values
  (gen_random_uuid(), tests.tid('a'), 'inbound', 'completed', null, 'voicelink', false, false, '00000000-0000-4000-8000-0000000000a1', now() - interval '2 days', now() - interval '2 days', now() - interval '2 days'),
  (gen_random_uuid(), tests.tid('a'), 'inbound', 'no_answer', null, 'voicelink', false, false, '00000000-0000-4000-8000-0000000000a1', null, now() - interval '3 days', now() - interval '3 days'),
  (gen_random_uuid(), tests.tid('a'), 'outbound', 'completed', null, 'voicelink', false, false, '00000000-0000-4000-8000-0000000000a1', now() - interval '40 days', now() - interval '40 days', now() - interval '40 days'),
  (gen_random_uuid(), tests.tid('a'), 'outbound', 'refused', 'telephony_off', 'voicelink', false, false, '00000000-0000-4000-8000-0000000000a1', null, now() - interval '1 day', now() - interval '1 day'),
  (gen_random_uuid(), tests.tid('a'), 'outbound', 'completed', null, 'sandbox', true, true, '00000000-0000-4000-8000-0000000000a1', now() - interval '1 day', now() - interval '1 day', now() - interval '1 day');

-- A. what the function is
select is((select count(*) from pg_proc p where p.pronamespace = 'public'::regnamespace and p.proname = 'number_history' and p.prosecdef and p.proconfig @> array['search_path=""'] and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 1::bigint, 'A1 one security-definer function, for signed-in people only');

-- B. who may
select is(pg_temp.sc('anon', format($q$select public.number_history(%L, %L)::text$q$, tests.tid('a'), '00000000-0000-4000-8000-0000000000a1')), 'ERR:42501', 'B1 a stranger is refused');
select is(pg_temp.sc('b_owner', format($q$select public.number_history(%L, %L)::text$q$, tests.tid('a'), '00000000-0000-4000-8000-0000000000a1')), 'ERR:42501', 'B2 another workspace is refused');
select is(pg_temp.sc('a_viewer', format($q$select (public.number_history(%L, %L)::jsonb ->> 'number')$q$, tests.tid('a'), '00000000-0000-4000-8000-0000000000a1')), '+919000000041', 'B3 even a Viewer reads their own workspace''s number history');
select is(pg_temp.sc('a_owner', format($q$select public.number_history(%L, %L)::text$q$, tests.tid('a'), '00000000-0000-4000-8000-0000000000b1')), 'ERR:23503', 'B4 another workspace''s number is not found (not even its existence)');
select is(pg_temp.sc('a_owner', format($q$select public.number_history(%L, %L)::text$q$, tests.tid('a'), gen_random_uuid())), 'ERR:23503', 'B5 an unknown number is not found');

-- C. what it says
select is(pg_temp.sc('a_owner', format($q$select (public.number_history(%L, %L)::jsonb ->> 'bought_on')::timestamptz::text$q$, tests.tid('a'), '00000000-0000-4000-8000-0000000000a1')), '2026-11-24 10:00:00+00', 'C1 when it was bought');
select is(pg_temp.sc('a_owner', format($q$select (public.number_history(%L, %L)::jsonb -> 'rent' ->> 'price_paise')$q$, tests.tid('a'), '00000000-0000-4000-8000-0000000000a1')), '29900', 'C2 its rent before GST');
select is(pg_temp.sc('a_owner', format($q$select (public.number_history(%L, %L)::jsonb -> 'rent' ->> 'status')$q$, tests.tid('a'), '00000000-0000-4000-8000-0000000000a1')), 'active', 'C3 and its state');
select is(pg_temp.sc('a_owner', format($q$select (public.number_history(%L, %L)::jsonb -> 'calls' ->> 'total')$q$, tests.tid('a'), '00000000-0000-4000-8000-0000000000a1')), '3', 'C4 calls: a refused call and a simulated one are not counted');
select is(pg_temp.sc('a_owner', format($q$select (public.number_history(%L, %L)::jsonb -> 'calls' ->> 'answered')$q$, tests.tid('a'), '00000000-0000-4000-8000-0000000000a1')), '2', 'C5 two were answered');
select is(pg_temp.sc('a_owner', format($q$select (public.number_history(%L, %L)::jsonb -> 'calls' ->> 'last_30_days')$q$, tests.tid('a'), '00000000-0000-4000-8000-0000000000a1')), '2', 'C6 two in the last 30 days');
select is(pg_temp.sc('a_owner', format($q$select (public.number_history(%L, %L)::jsonb -> 'calls' ->> 'inbound') || '/' || (public.number_history(%L, %L)::jsonb -> 'calls' ->> 'outbound')$q$, tests.tid('a'), '00000000-0000-4000-8000-0000000000a1', tests.tid('a'), '00000000-0000-4000-8000-0000000000a1')), '2/1', 'C7 two inbound, one outbound');
select is(pg_temp.sc('b_owner', format($q$select (public.number_history(%L, %L)::jsonb -> 'rent')::text$q$, tests.tid('b'), '00000000-0000-4000-8000-0000000000b1')), 'null', 'C8 a number with no rent row shows a JSON null');
select is(pg_temp.sc('a_owner', format($q$select public.number_history(%L, %L)::text$q$, tests.tid('a'), '00000000-0000-4000-8000-0000000000a1')) ~ '(transcript|summary|contact|lead|phone_number|caller)', false, 'C9 nothing about a caller or a conversation is in the answer');

select * from finish();
rollback;
