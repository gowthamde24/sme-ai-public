-- The Owner chooses which Google calendar the visits go to (migration 20261231997600): who may, what is accepted, what happens to the busy blocks and the push channel, that events already written
-- keep their own calendar, that only NEW visits use the new one, and that choosing 'primary' again is the way back.
--   A catalog   B who and what   C the change   E the worker follows the choice   D the way back
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select app.operator_register_scheduler('outsider@test.local');

create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.sch(p_sql text) returns text language sql as $$ select pg_temp.sc('outsider', p_sql) $$;
create function pg_temp.j(p_json text, p_key text) returns text language sql as $$ select case when p_json like 'ERR:%' then p_json else (p_json::jsonb) ->> p_key end $$;
create function pg_temp.a() returns uuid language sql as $$ select tests.tid('a') $$;

-- a visit straight into the table (the visits module's own rules are proved in its tests); the person is the base contact "Contact a"
create function pg_temp.visit(p_label text, p_start timestamptz) returns uuid language plpgsql as $$
begin
  insert into public.store_visits (id, tenant_id, lead_id, contact_id, company_id, visit_date, starts_at, ends_at, party_size, purpose, created_by, request_sha256)
  values (tests.rid(p_label), tests.tid('a'), tests.rid('a_lead'), tests.rid('a_contact'), tests.rid('a_company'), (p_start at time zone 'Asia/Kolkata')::date, p_start, p_start + interval '30 minutes',
          1, 'Saree trial', tests.uid('a_owner'), md5(p_label) || md5(p_label || 'x'));
  return tests.rid(p_label);
end $$;

-- ---------------------------------------------------------------------------------------------------------------------------------- A catalog
select is((select p.prosecdef::text || coalesce(array_to_string(p.proconfig, ','), '') from pg_proc p where p.oid = 'public.google_calendar_choose(uuid, text, text)'::regprocedure), 'truesearch_path=""',
          'A: google_calendar_choose is SECURITY DEFINER with an empty search_path');
select ok(has_function_privilege('authenticated', 'public.google_calendar_choose(uuid, text, text)', 'execute') and not has_function_privilege('anon', 'public.google_calendar_choose(uuid, text, text)', 'execute'),
          'A: signed-in callers may call it (it checks for the Owner itself), never anon');
select is((select pg_get_constraintdef(c.oid) from pg_constraint c where c.conname = 'google_calendar_links_calendar_id_check' and c.conrelid = 'integrations.google_calendar_links'::regclass) like '%primary%@%', true,
          'A: the link table accepts primary or an address-shaped id');
select is((select pg_get_constraintdef(c.oid) from pg_constraint c where c.conname = 'google_event_links_calendar_id_check' and c.conrelid = 'integrations.google_event_links'::regclass) like '%primary%@%', true,
          'A: the event link table too');

-- ---------------------------------------------------------------------------------------------------------------------------------- B who and what
select is(pg_temp.sc('a_owner', format('select public.google_calendar_choose(%L, %L, null)', pg_temp.a(), 'visits@group.calendar.google.com')), 'ERR:SM881', 'B: nothing to choose before Google Calendar is connected (SM881)');
create temp table st as select (pg_temp.sc('a_owner', format('select public.google_calendar_connect_start(%L)', pg_temp.a())))::jsonb as s;
select pg_temp.sch(format('select public.scheduler_gcal_state_use(%L, %L, %L)', (select s ->> 'nonce' from st), pg_temp.a(), tests.uid('a_owner')));
select is(pg_temp.j(pg_temp.sch(format('select public.scheduler_gcal_connected(%L, %L, %L)', pg_temp.a(), tests.uid('a_owner'), '0123456789abcdef')), 'status'), 'connected', 'B: connected');
select is(pg_temp.sc('a_admin', format('select public.google_calendar_choose(%L, %L, null)', pg_temp.a(), 'visits@group.calendar.google.com')), 'ERR:42501', 'B: an Admin cannot choose');
select is(pg_temp.sc('a_sales', format('select public.google_calendar_choose(%L, %L, null)', pg_temp.a(), 'visits@group.calendar.google.com')), 'ERR:42501', 'B: nor Sales');
select is(pg_temp.sc('b_owner', format('select public.google_calendar_choose(%L, %L, null)', pg_temp.a(), 'visits@group.calendar.google.com')), 'ERR:42501', 'B: nor another business''s Owner');
select is(pg_temp.sch(format('select public.google_calendar_choose(%L, %L, null)', pg_temp.a(), 'visits@group.calendar.google.com')), 'ERR:42501', 'B: nor the scheduler account');
select is(pg_temp.sc('a_owner', format('select public.google_calendar_choose(%L, %L, null)', pg_temp.a(), 'not an id')), 'ERR:22023', 'B: a word that is not a calendar id is refused');
select is(pg_temp.sc('a_owner', format('select public.google_calendar_choose(%L, %L, null)', pg_temp.a(), '')), 'ERR:22023', 'B: an empty id is refused');
select is(pg_temp.sc('a_owner', format('select public.google_calendar_choose(%L, null, null)', pg_temp.a())), 'ERR:22023', 'B: a missing id is refused');
select is(pg_temp.sc('a_owner', format('select public.google_calendar_choose(%L, %L, null)', pg_temp.a(), 'x@y')), 'ERR:22023', 'B: an address with no real domain is refused');
select is(pg_temp.sc('a_owner', format('select public.google_calendar_choose(%L, %L, %L)', pg_temp.a(), 'visits@group.calendar.google.com', repeat('x', 201))), 'ERR:22023', 'B: a name over 200 characters is refused');
select is(pg_temp.sc('a_owner', format('select public.google_calendar_choose(%L, %L, %L)', pg_temp.a(), 'visits@group.calendar.google.com', E'bad\u0007name')), 'ERR:22023', 'B: a name with a control character is refused');
select is((select calendar_id from integrations.google_calendar_links where tenant_id = pg_temp.a()), 'primary', 'B: nothing changed by the refusals');

-- ---------------------------------------------------------------------------------------------------------------------------------- C the change
-- blocking on, a busy block and a pushed event exist on the old (primary) calendar
select pg_temp.sc('a_owner', format('select public.google_calendar_settings_set(%L, true, true)', pg_temp.a()));
select pg_temp.sch(format($q$select public.scheduler_gcal_busy_replace(%L, '[{"start": "2030-01-01T10:00:00Z", "end": "2030-01-01T11:00:00Z"}]')$q$, pg_temp.a()));
select pg_temp.sch(format('select public.scheduler_gcal_channel_set(%L, %L, %L, now() + interval ''6 days'')', pg_temp.a(), 'aaaaaaaa-0000-4000-8000-00000000000a', 'resource-1'));
select pg_temp.visit('old_visit', now() + interval '2 days');
insert into integrations.google_event_links (tenant_id, visit_id, calendar_id, event_id, state) values (pg_temp.a(), tests.rid('old_visit'), 'primary', 'aaaaa00001', 'written');
create temp table chosen as select (pg_temp.sc('a_owner', format('select public.google_calendar_choose(%L, %L, %L)', pg_temp.a(), ' visits@group.calendar.google.com ', 'Stack19 visits')))::jsonb as s;
select is((select s ->> 'calendar_id' from chosen), 'visits@group.calendar.google.com', 'C: the Owner chooses the calendar (spaces around it are dropped)');
select is((select s ->> 'calendar_name' from chosen), 'Stack19 visits', 'C: ...and names it');
select is((select s #>> '{stop_channel,channel_id}' from chosen), 'aaaaaaaa-0000-4000-8000-00000000000a', 'C: the old push channel is handed back so the API stops it at Google');
select is((select count(*) from public.calendar_busy where tenant_id = pg_temp.a()), 0::bigint, 'C: the busy blocks of the old calendar are gone');
select is((select (channel_id is null)::text || (busy_requested_at is not null)::text from integrations.google_calendar_links where tenant_id = pg_temp.a()), 'truetrue', 'C: the channel is cleared and a new read of the busy times is asked for');
select is((select calendar_id from integrations.google_event_links where tenant_id = pg_temp.a() and visit_id = tests.rid('old_visit')), 'primary', 'C: an event already written keeps its own calendar (a later move or cancel still reaches it)');
select pg_temp.visit('new_visit', now() + interval '3 days');
insert into integrations.google_event_links (tenant_id, visit_id, calendar_id, event_id, state) values (pg_temp.a(), tests.rid('new_visit'), 'visits@group.calendar.google.com', 'bbbbb00001', 'pending');
select is((select count(*) from integrations.google_event_links where tenant_id = pg_temp.a()), 2::bigint, 'C: an event link may now point at the chosen calendar');
select ok(exists (select 1 from public.audit_events where tenant_id = pg_temp.a() and action = 'google_calendar.choose'), 'C: the change is audited');
select is((select count(*) from public.audit_events where tenant_id = pg_temp.a() and action = 'google_calendar.choose' and (old_values::text like '%visits@%' or new_values::text like '%visits@%')), 0::bigint, 'C: ...without the calendar address in the audit trail');
select is(pg_temp.j(pg_temp.sc('a_viewer', format('select public.google_calendar_status(%L)', pg_temp.a())), 'calendar_id'), 'visits@group.calendar.google.com', 'C: every member sees which calendar it is');
-- the same calendar again: only the name changes, nothing is dropped
select pg_temp.sch(format($q$select public.scheduler_gcal_busy_replace(%L, '[{"start": "2030-01-05T10:00:00Z", "end": "2030-01-05T11:00:00Z"}]')$q$, pg_temp.a()));
select is(pg_temp.j(pg_temp.sc('a_owner', format('select public.google_calendar_choose(%L, %L, %L)', pg_temp.a(), 'visits@group.calendar.google.com', 'Visits')), 'calendar_name'), 'Visits', 'C: the same calendar again only renames it');
select is((select count(*) from public.calendar_busy where tenant_id = pg_temp.a()), 1::bigint, 'C: ...and drops nothing');

-- ---------------------------------------------------------------------------------------------------------------------------------- E the worker follows the choice
-- (the chosen calendar is 'visits@group.calendar.google.com' again for this section)
select pg_temp.sc('a_owner', format('select public.google_calendar_choose(%L, %L, %L)', pg_temp.a(), 'visits@group.calendar.google.com', 'Visits'));
select pg_temp.visit('done_visit', now() + interval '4 days');
select pg_temp.visit('failed_visit', now() + interval '5 days');
select pg_temp.sch(format('select public.scheduler_gcal_event_done(%L, %L, %L, %L, %L, now())', pg_temp.a(), tests.rid('done_visit'), 'ccccc00001', 'written', repeat('a', 64)));
select is((select calendar_id from integrations.google_event_links where tenant_id = pg_temp.a() and visit_id = tests.rid('done_visit')), 'visits@group.calendar.google.com', 'E: a NEW event written by the worker is linked to the chosen calendar');
select pg_temp.sch(format('select public.scheduler_gcal_event_failed(%L, %L, %L, %L)', pg_temp.a(), tests.rid('failed_visit'), 'ddddd00001', 'quota'));
select is((select calendar_id from integrations.google_event_links where tenant_id = pg_temp.a() and visit_id = tests.rid('failed_visit')), 'visits@group.calendar.google.com', 'E: ...and so is a first failed attempt');
select pg_temp.sch(format('select public.scheduler_gcal_event_done(%L, %L, %L, %L, %L, now())', pg_temp.a(), tests.rid('old_visit'), 'aaaaa00001', 'written', repeat('b', 64)));
select is((select calendar_id from integrations.google_event_links where tenant_id = pg_temp.a() and visit_id = tests.rid('old_visit')), 'primary', 'E: an event that already existed keeps ITS calendar when it is pushed again');
select is((select (e ->> 'calendar_id') from jsonb_array_elements(pg_temp.sch(format('select public.scheduler_gcal_own_events(%L)', pg_temp.a()))::jsonb) e where e ->> 'visit_id' = tests.rid('old_visit')::text), 'primary',
          'E: the list of our own events says which calendar each one is in');
select is((select count(*) from jsonb_array_elements(pg_temp.sch(format('select public.scheduler_gcal_own_events(%L)', pg_temp.a()))::jsonb) e where e ->> 'calendar_id' = 'visits@group.calendar.google.com'), 1::bigint,
          'E: ...so the busy times of the chosen calendar are only freed by events written there');

-- ---------------------------------------------------------------------------------------------------------------------------------- D the way back
select is(pg_temp.j(pg_temp.sc('a_owner', format('select public.google_calendar_choose(%L, %L, null)', pg_temp.a(), 'primary')), 'calendar_id'), 'primary', 'D: choosing primary again is the way back');
select is((select calendar_name is null from integrations.google_calendar_links where tenant_id = pg_temp.a()), true, 'D: ...with no name');
select is((select count(*) from integrations.google_event_links where tenant_id = pg_temp.a() and calendar_id = 'visits@group.calendar.google.com'), 3::bigint, 'D: events written to the other calendar still point at it');

select * from finish();
rollback;
