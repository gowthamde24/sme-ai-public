-- The talking time of the month so far (migration 20261231997000): the catalog, who may read, what is counted (India's calendar month, this workspace only).
begin;
select no_plan();
select tests.seed_two_tenants();

create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin
  perform tests.as_aal('aal1');
  return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.month(p_user text, p_tenant text default 'a') returns text language sql as $$ select pg_temp.sc(p_user, format('select public.browser_voice_usage_month(%L)::text', tests.tid(p_tenant))) $$;

select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'browser_voice_usage_month'
  and p.prosecdef and p.proconfig @> array['search_path=""'] and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 1::bigint, 'A1: one security-definer function, search path locked, authenticated only');

select is((pg_temp.month('a_viewer')::jsonb ->> 'seconds')::integer, 0, 'B1: nothing used yet: 0 seconds, 0 days, for any member');
select is((pg_temp.month('a_viewer')::jsonb ->> 'days_counted')::integer, 0, 'B2: ... and no day counted');
select is(pg_temp.month('b_owner', 'a'), 'ERR:42501', 'B3: another business reads nothing of ours');
select is(pg_temp.month('anon'), 'ERR:42501', 'B4: anon neither');

-- the rows: the month's first day (600 s), today (60 s, unless it is the same day), the day before the month (never counted), and another business
insert into workspace.browser_voice_days (workspace_id, day, seconds, tts_chars, sessions)
values (tests.tid('a'), date_trunc('month', app.browser_voice_today())::date - 1, 9999, 0, 0),
       (tests.tid('a'), date_trunc('month', app.browser_voice_today())::date, 600, 0, 0),
       (tests.tid('b'), app.browser_voice_today(), 5000, 0, 0);
insert into workspace.browser_voice_days (workspace_id, day, seconds, tts_chars, sessions)
values (tests.tid('a'), app.browser_voice_today(), 60, 0, 0) on conflict (workspace_id, day) do nothing;

select is((pg_temp.month('a_owner')::jsonb ->> 'seconds')::integer, 600 + case when app.browser_voice_today() <> date_trunc('month', app.browser_voice_today())::date then 60 else 0 end, 'C1: the month so far, from its first day, not the month before and not another business');
select is((pg_temp.month('a_owner')::jsonb ->> 'days_counted')::integer, 1 + case when app.browser_voice_today() <> date_trunc('month', app.browser_voice_today())::date then 1 else 0 end, 'C2: the days counted');
select is(pg_temp.month('a_owner')::jsonb ->> 'month_start', date_trunc('month', app.browser_voice_today())::date::text, 'C3: it names the month it counted');
select is((pg_temp.month('b_owner', 'b')::jsonb ->> 'seconds')::integer, 5000, 'C4: the other business reads its own');
select * from finish();
rollback;
