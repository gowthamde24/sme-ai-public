-- Outbound webhooks (migration 20261231997400): replay of a dead delivery, an endpoint paused after ten dead deliveries in a row, and the per-workspace cap of 600 deliveries an hour.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('x5@test.local');

create function pg_temp.q(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin
  perform tests.as_aal(p_aal);
  return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.ep(p_tenant text, p_active boolean default true) returns uuid language sql as $$
  insert into public.webhook_endpoints (tenant_id, url, events, secret_last4, created_by, active) values (tests.tid(p_tenant), 'https://hooks.example.com/' || gen_random_uuid(), array['lead.created'], 'abcd', tests.uid(p_tenant || '_owner'), p_active) returning id
$$;
create function pg_temp.dl(p_endpoint uuid, p_tenant text, p_status text, p_age interval default '0 seconds', p_event text default 'lead.created') returns uuid language sql as $$
  insert into public.webhook_deliveries (tenant_id, endpoint_id, event_id, event, subject_kind, subject_id, status, attempts, last_error, created_at, delivered_at)
  values (tests.tid(p_tenant), p_endpoint, gen_random_uuid(), p_event, case when p_event = 'test.ping' then 'test' else 'lead' end, gen_random_uuid(), p_status, case when p_status = 'pending' then 0 else 6 end,
          case when p_status = 'dead' then 'status' end, now() - p_age, case when p_status = 'delivered' then now() end) returning id
$$;
create function pg_temp.rec(p_id uuid) returns text language sql as $$ select pg_temp.q('x5', format($q$select public.webhook_delivery_record(%L, false, 500, 'status', null)::text$q$, p_id)) $$;

-- ---- A: the pause
create temp table _e as select pg_temp.ep('a') as id, pg_temp.ep('a') as id2, pg_temp.ep('a') as id3, pg_temp.ep('b') as idb;
select pg_temp.dl((select id from _e), 'a', 'dead', make_interval(mins => g)) from generate_series(2, 10) g;   -- nine dead before
select is(pg_temp.rec(pg_temp.dl((select id from _e), 'a', 'pending'))::jsonb ->> 'state', 'dead', 'A1 a delivery that turns dead is dead');
select is((select active from public.webhook_endpoints where id = (select id from _e)), false, 'A2 ten dead in a row switch the endpoint off');
select is((select count(*) from public.webhook_endpoints where id = (select id from _e) and failing_since is not null), 1::bigint, 'A3 ... and it is marked failing, as before');
select pg_temp.dl((select id2 from _e), 'a', 'dead', make_interval(mins => g)) from generate_series(3, 10) g;   -- eight dead before
select pg_temp.dl((select id2 from _e), 'a', 'delivered', interval '2 minutes');   -- one good one
select is(pg_temp.rec(pg_temp.dl((select id2 from _e), 'a', 'pending'))::jsonb ->> 'paused', null, 'A4 a good delivery in the last ten means no pause');
select is((select active from public.webhook_endpoints where id = (select id2 from _e)), true, 'A5 the endpoint stays on');
select pg_temp.dl((select id3 from _e), 'a', 'dead', make_interval(mins => g), 'test.ping') from generate_series(2, 12) g;   -- test pings never count
select is(pg_temp.rec(pg_temp.dl((select id3 from _e), 'a', 'pending'))::jsonb ->> 'paused', null, 'A6 test pings do not count towards the pause');

-- ---- B: replay
select is(pg_temp.q('a_owner', format($q$select public.webhook_delivery_replay(%L, %L, %L) ->> 'status'$q$, tests.tid('a'), (select id2 from _e), (select id from public.webhook_deliveries where endpoint_id = (select id2 from _e) and status = 'dead' order by created_at desc limit 1))), 'pending', 'B1 the Owner replays a dead delivery');
select is((select attempts from public.webhook_deliveries where endpoint_id = (select id2 from _e) and status = 'pending' and attempts = 0 order by created_at limit 1), 0, 'B2 it starts again from the beginning of its retry schedule');
create temp table _d as select pg_temp.dl((select id2 from _e), 'a', 'dead', interval '1 hour') as dead, pg_temp.dl((select id2 from _e), 'a', 'dead', interval '31 days') as old, pg_temp.dl((select id2 from _e), 'a', 'dead', interval '1 hour', 'test.ping') as ping, pg_temp.dl((select id2 from _e), 'a', 'delivered', interval '1 hour') as ok;
select is(pg_temp.q('a_owner', format($q$select public.webhook_delivery_replay(%L, %L, %L)::text$q$, tests.tid('a'), (select id2 from _e), (select old from _d))), null, 'B3 older than 30 days: nothing to replay');
select is(pg_temp.q('a_owner', format($q$select public.webhook_delivery_replay(%L, %L, %L)::text$q$, tests.tid('a'), (select id2 from _e), (select ping from _d))), null, 'B4 a test ping is never replayed');
select is(pg_temp.q('a_owner', format($q$select public.webhook_delivery_replay(%L, %L, %L)::text$q$, tests.tid('a'), (select id2 from _e), (select ok from _d))), null, 'B5 a delivered one is not replayed');
select is(pg_temp.q('a_owner', format($q$select public.webhook_delivery_replay(%L, %L, %L)::text$q$, tests.tid('a'), (select id3 from _e), (select dead from _d))), null, 'B6 a delivery is only replayed for its own endpoint');
select is(pg_temp.q('a_owner', format($q$select public.webhook_delivery_replay(%L, %L, %L)::text$q$, tests.tid('a'), (select id from _e), (select id from public.webhook_deliveries where endpoint_id = (select id from _e) and status = 'dead' limit 1))), 'ERR:55000', 'B7 not while the endpoint is off');
select is(pg_temp.q('a_sales', format($q$select public.webhook_delivery_replay(%L, %L, %L)::text$q$, tests.tid('a'), (select id2 from _e), (select dead from _d))), 'ERR:42501', 'B8 only an Owner or Admin');
select is(pg_temp.q('b_owner', format($q$select public.webhook_delivery_replay(%L, %L, %L)::text$q$, tests.tid('a'), (select id2 from _e), (select dead from _d))), 'ERR:42501', 'B9 not another business');
select ok(pg_temp.q('a_owner', format($q$select public.webhook_delivery_replay(%L, %L, %L)::text$q$, tests.tid('a'), (select id2 from _e), (select dead from _d)), 'aal1') like 'ERR:%', 'B10 the second factor is needed');
select is(pg_temp.q('a_admin', format($q$select public.webhook_delivery_replay(%L, %L, %L) ->> 'status'$q$, tests.tid('a'), (select id2 from _e), (select dead from _d))), 'pending', 'B11 an Admin may');

-- ---- C: the cap
update public.webhook_endpoints set active = false where id = (select id3 from _e);   -- one active endpoint for tenant a, so one delivery per event
delete from public.webhook_deliveries where tenant_id = tests.tid('a');
insert into public.webhook_deliveries (tenant_id, endpoint_id, event_id, event, subject_kind, subject_id, status, attempts, last_error, created_at, delivered_at)
select tests.tid('a'), (select id2 from _e), gen_random_uuid(), 'lead.created', 'lead', gen_random_uuid(), 'delivered', 1, null, now() - interval '10 minutes', now() from generate_series(1, 599);
select app.webhook_enqueue(tests.tid('a'), 'lead.created', 'lead', gen_random_uuid());
select is((select count(*) from public.webhook_deliveries where tenant_id = tests.tid('a') and status = 'pending'), 1::bigint, 'C1 the 600th delivery of the hour is queued');
select app.webhook_enqueue(tests.tid('a'), 'lead.created', 'lead', gen_random_uuid());
select is((select count(*) from public.webhook_deliveries where tenant_id = tests.tid('a') and status = 'dead' and last_error = 'blocked'), 1::bigint, 'C2 the 601st is recorded as dead with the reason blocked: nothing is sent');
select app.webhook_enqueue(tests.tid('b'), 'lead.created', 'lead', gen_random_uuid());
select is((select count(*) from public.webhook_deliveries where tenant_id = tests.tid('b') and status = 'pending'), 1::bigint, 'C3 another business is not affected');
update public.webhook_deliveries set created_at = now() - interval '2 hours' where tenant_id = tests.tid('a') and status = 'delivered';
select app.webhook_enqueue(tests.tid('a'), 'lead.created', 'lead', gen_random_uuid());
select is((select count(*) from public.webhook_deliveries where tenant_id = tests.tid('a') and status = 'pending'), 2::bigint, 'C4 an hour later the cap has room again');
select is((select count(*) from public.webhook_deliveries where tenant_id = tests.tid('a') and status = 'dead' and last_error = 'blocked' and attempts = 1), 1::bigint, 'C5 the blocked one can be replayed (it is dead, attempts as the schema allows)');
select * from finish();
rollback;
