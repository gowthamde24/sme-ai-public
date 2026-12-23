-- Every shop gets its turn in the worker's passes, and a row that failed does not hold the front (migration 20261231998806). Shop a has many older rows, shop b (or the newest of 60 shops) has one.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.seed_t008();
select tests.seed_t009();
select tests.cn_guards_off();
select app.operator_set_outbox(true);
select app.operator_register_scheduler('outsider@test.local');
select app.operator_enable_assistant((select slug from public.tenants where id = tests.tid('a')));
select app.operator_enable_assistant((select slug from public.tenants where id = tests.tid('b')));
select tests.open_gate('a');
select tests.open_gate('b');
create function pg_temp.pin(p timestamptz) returns void language plpgsql as $fn$
begin execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p::text); end $fn$;
create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), p_sql); exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.sch(p_sql text) returns text language sql as $$ select pg_temp.sc('outsider', p_sql) $$;
create function pg_temp.failed(p_kind text, p_ref uuid) returns text language sql as $$ select pg_temp.sch(format('select public.scheduler_claim_failed(%L, %L)::text', p_kind, p_ref)) $$;
create function pg_temp.got(p_fn text, p_limit integer) returns text language plpgsql as $$
declare r text := pg_temp.sch(format('select public.%I(%s)::text', p_fn, p_limit));
begin
  if r like 'ERR:%' then return r; end if;
  return (select 'a' || count(*) filter (where e ->> 'tenant_id' = tests.tid('a')::text) || ' b' || count(*) filter (where e ->> 'tenant_id' = tests.tid('b')::text) from jsonb_array_elements(r::jsonb) e);
end $$;

select pg_temp.pin(now());
insert into public.contacts (id, tenant_id, full_name, phone)
select tests.rid('ca' || n), tests.tid('a'), 'Person ' || n, '+91 97000 1' || lpad(n::text, 4, '0') from generate_series(1, 8) n
union all select tests.rid('cb'), tests.tid('b'), 'Person b', '+91 97000 20001';
insert into public.leads (id, tenant_id, contact_id, source)
select tests.rid('la' || n), tests.tid('a'), tests.rid('ca' || n), 'whatsapp' from generate_series(1, 8) n
union all select tests.rid('lb'), tests.tid('b'), tests.rid('cb'), 'whatsapp';
insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via)
select tests.rid('ea' || n), tests.tid('a'), tests.rid('la' || n), 'whatsapp', now() - interval '3 hours' + make_interval(mins => n), 'Is this in stock?', 'manual' from generate_series(1, 8) n
union all select tests.rid('eb'), tests.tid('b'), tests.rid('lb'), 'whatsapp', now() - interval '1 hour', 'Are you open today?', 'manual';
savepoint world;

-- A. the assistant's replies
insert into workspace.auto_reply (workspace_id, enabled) values (tests.tid('a'), true), (tests.tid('b'), true);
select is(pg_temp.got('scheduler_auto_reply_pending', 5), 'a4 b1', 'A1: eight older messages of one shop, 5 places: the other shop has its turn');
select is(pg_temp.got('scheduler_auto_reply_pending', 2), 'a1 b1', 'A2: two places, two shops: one each');
select is((select string_agg(e ->> 'enquiry_id', ',' order by e ->> 'received_at') from jsonb_array_elements(pg_temp.sch('select public.scheduler_auto_reply_pending(5)::text')::jsonb) e where e ->> 'tenant_id' = tests.tid('a')::text),
          (select string_agg(tests.rid('ea' || n)::text, ',' order by n) from generate_series(1, 4) n), 'A3: inside a shop the oldest first');
select is((pg_temp.failed('auto_reply', tests.rid('ea1')))::jsonb ->> 'tries', '1', 'A4: a message that could not be handled is written down');
select is(position(tests.rid('ea1')::text in pg_temp.sch('select public.scheduler_auto_reply_pending(20)::text')), 0, 'A5: it waits');
select is(position(tests.rid('ea2')::text in pg_temp.sch('select public.scheduler_auto_reply_pending(20)::text')) > 0, true, 'A6: the others do not');
select pg_temp.pin(now() + interval '3 minutes');
select is(position(tests.rid('ea1')::text in pg_temp.sch('select public.scheduler_auto_reply_pending(20)::text')) > 0, true, 'A7: after 2 minutes it is offered again: no message is lost');
select pg_temp.failed('auto_reply', tests.rid('ea1'));
select is((select tries || ' ' || (next_at - last_at) from workspace.claim_waits where ref = tests.rid('ea1')), '2 00:04:00', 'A8: the second time it waits 4 minutes');
update workspace.claim_waits set tries = 30 where ref = tests.rid('ea1');
select pg_temp.failed('auto_reply', tests.rid('ea1'));
select is((select (next_at - last_at)::text from workspace.claim_waits where ref = tests.rid('ea1')), '01:00:00', 'A9: never more than an hour');
select is((select count(*)::integer from workspace.auto_reply_done), 0, 'A10: nothing is marked as answered');
rollback to world;

-- B. the "we are away" reply
insert into workspace.away_reply (workspace_id, enabled) values (tests.tid('a'), true), (tests.tid('b'), true);
select is(pg_temp.got('scheduler_away_reply_pending', 5), 'a4 b1', 'B1: every shop has its turn');
select pg_temp.failed('away_reply', tests.rid('ea' || n)) from generate_series(1, 8) n;
select is(pg_temp.got('scheduler_away_reply_pending', 5), 'a0 b1', 'B2: messages that failed wait');
select is((select count(*)::integer from workspace.claim_waits where kind = 'away_reply' and workspace_id = tests.tid('a')), 8, 'B3: with their shop');
rollback to world;

-- C. the lead reader: the newest leads of shop a have no usable words
update public.enquiries set body = '[image]' where tenant_id = tests.tid('a') and id <> tests.rid('ea1');
select is(pg_temp.got('scheduler_lead_reads_pending', 3), 'a1 b1', 'C1: a lead without words takes no place, every shop has its turn');
select pg_temp.failed('lead_read', tests.rid('la1'));
select is(pg_temp.got('scheduler_lead_reads_pending', 3), 'a0 b1', 'C2: a read that gave nothing waits');
update workspace.claim_waits set next_at = now() - interval '1 second' where ref = tests.rid('la1');
select is(pg_temp.got('scheduler_lead_reads_pending', 3), 'a1 b1', 'C3: and is offered again');
update workspace.claim_waits set tries = 30 where ref = tests.rid('la1');
select pg_temp.failed('lead_read', tests.rid('la1'));
select is((select (next_at - last_at)::text from workspace.claim_waits where ref = tests.rid('la1')), '03:00:00', 'C4: a read waits three hours at most');
rollback to world;

-- D. held first months: 55 older ones of verified shops, one of a shop whose papers are stuck, one that is over its time
insert into public.tenants (id, name, slug) select tests.rid('t' || n), 'Shop ' || n, 'fair-shop-' || n from generate_series(1, 57) n;
insert into telephony.line_reserves (tenant_id, amount_paise, state, ref, placed_at, due_at)
select tests.rid('t' || n), 49900, 'held', tests.rid('ref' || n), app.outbox_now() - interval '30 days', case when n = 56 then app.outbox_now() + interval '5 days' else app.outbox_now() - interval '20 days' + make_interval(mins => n) end from generate_series(1, 57) n;
insert into telephony.business_clients (tenant_id, client_id, state, created_by) select tests.rid('t' || n), 1000 + n, case when n = 56 then 'stuck' else 'verified' end, tests.uid('a_owner') from generate_series(1, 56) n;
select is((select string_agg(e ->> 'tenant_id', ',') from jsonb_array_elements(pg_temp.sch('select public.scheduler_line_reserves_due(50)::text')::jsonb) e), tests.rid('t57') || ',' || tests.rid('t56'), 'D1: 55 verified shops take no place; exactly the two that are due, the oldest first');
select is((select e ->> 'client_id' from jsonb_array_elements(pg_temp.sch('select public.scheduler_line_reserves_due(50)::text')::jsonb) e where e ->> 'tenant_id' = tests.rid('t56')::text), '1056', 'D2: with the client, as before');
update telephony.line_reserves set state = 'refunded', closed_at = now() where tenant_id in (tests.rid('t56'), tests.rid('t57'));
select is(pg_temp.sch('select public.scheduler_line_reserves_due(50)::text'), '[]', 'D3: what was given back is not offered again');

-- E. the calendars: 56 connected ones with nothing to do, and one that is due
insert into integrations.google_calendar_links (tenant_id, member_id, block_busy, write_events, busy_refreshed_at, channel_id, channel_resource_id, channel_expires_at)
select tests.rid('t' || n), tests.uid('a_owner'), true, true, now() - case when n = 57 then interval '2 hours' else interval '5 minutes' end, gen_random_uuid(), 'res' || n, now() + interval '6 days' from generate_series(1, 57) n;
select is((select string_agg(e ->> 'tenant_id', ',') from jsonb_array_elements(pg_temp.sch('select public.scheduler_gcal_links()::text')::jsonb) e), tests.rid('t57')::text, 'E1: only the calendar with something to do, whatever its id');
update integrations.google_calendar_links set busy_refreshed_at = now() - interval '3 hours' where tenant_id = tests.rid('t3');
select is((select e ->> 'tenant_id' from jsonb_array_elements(pg_temp.sch('select public.scheduler_gcal_links(1)::text')::jsonb) e), tests.rid('t3')::text, 'E2: one place: the calendar that was synced longest ago');
select is((select (e ? 'synced_at')::text || ' ' || (e ->> 'busy_due') || ' ' || (e ? 'secret_name')::text from jsonb_array_elements(pg_temp.sch('select public.scheduler_gcal_links(1)::text')::jsonb) e), 'false true true', 'E3: the same fields as before');
select pg_temp.failed('google_calendar', tests.rid('t3'));
select is((select string_agg(e ->> 'tenant_id', ',') from jsonb_array_elements(pg_temp.sch('select public.scheduler_gcal_links()::text')::jsonb) e), tests.rid('t57')::text, 'E4: a calendar whose pass failed waits, the other has its turn');
insert into integrations.calendar_connections (tenant_id, kind, block_busy, write_events, busy_refreshed_at)
select tests.rid('t' || n), 'outlook', true, true, now() - case when n in (3, 57) then make_interval(hours => n) else interval '5 minutes' end from generate_series(1, 57) n;
select is((select string_agg(e ->> 'tenant_id', ',') from jsonb_array_elements(pg_temp.sch('select public.scheduler_cal_outlook_links()::text')::jsonb) e), tests.rid('t57') || ',' || tests.rid('t3'), 'E5: Outlook: only those with something to do, the longest ago first');
select pg_temp.failed('outlook', tests.rid('t57'));
select is((select string_agg(e ->> 'tenant_id', ',') from jsonb_array_elements(pg_temp.sch('select public.scheduler_cal_outlook_links()::text')::jsonb) e), tests.rid('t3')::text, 'E6: and one that failed waits');

-- F. who may say that a row failed
select is(pg_temp.sc('a_owner', format('select public.scheduler_claim_failed(%L, %L)::text', 'auto_reply', tests.rid('ea1'))), 'ERR:42501', 'F1: the worker only');
select is(pg_temp.failed('something', tests.rid('ea1')), 'ERR:22023', 'F2: a closed list of kinds');
select is(pg_temp.failed('auto_reply', gen_random_uuid()), 'ERR:23503', 'F3: a row that is not there is refused');
select is((select count(*)::integer from information_schema.role_table_grants where table_schema = 'workspace' and table_name = 'claim_waits' and grantee in ('anon', 'authenticated', 'public', 'service_role')), 0, 'F4: nobody reads the table');
select is((select has_function_privilege('anon', 'public.scheduler_claim_failed(text, uuid)', 'execute')), false, 'F5: not without signing in');

select * from finish();
rollback;
