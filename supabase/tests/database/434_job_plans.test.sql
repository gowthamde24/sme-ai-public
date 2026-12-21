-- JOBS, the plan card (migration 20261231998570; docs/contracts/jobs-plan.md).
--   A who may use what (roles, other businesses, no direct writes)   B a card: its shape, what is refused, the 30 minutes, the search choices   C a card starts nothing
--   D the audience: everybody once, the first reason that keeps them out, only written requests of the last 7 days, counts only
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();

create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.save(p_user text, p_label text, p_kind text, p_rest text default '''quiet_enquiry_follow_up'', ''en''') returns text language sql as $$
  select pg_temp.sc(p_user, format('select public.job_plan_save(%L, %L, %L, ', tests.tid('a'), tests.rid(p_label), p_kind) || p_rest || ')::text')
$$;
create function pg_temp.fetch(p_user text, p_label text, p_tenant text default 'a') returns text language sql as $$
  select pg_temp.sc(p_user, format('select public.job_plan_get(%L, %L)::text', tests.tid(p_tenant), tests.rid(p_label)))
$$;
create function pg_temp.aud(p_basis text, p_user text default 'a_owner') returns jsonb language plpgsql as $$
declare v text := pg_temp.sc(p_user, format('select public.job_plan_audience(%L, %L)::text', tests.tid('a'), p_basis));
begin return case when v like 'ERR:%' then to_jsonb(v) else v::jsonb end; end $$;

-- ============================================================================ A. who may use what
select is((pg_temp.save('a_owner', 'jp1', 'followups')::jsonb ->> 'kind'), 'followups', 'A1 the Owner keeps a card');
select is((pg_temp.save('a_admin', 'jp2', 'offers')::jsonb ->> 'kind'), 'offers', 'A2 an Admin does too');
select is(pg_temp.save('a_sales', 'jp3', 'offers'), 'ERR:42501', 'A3 Sales cannot');
select is(pg_temp.save('a_viewer', 'jp3', 'offers'), 'ERR:42501', 'A4 a Viewer cannot');
select is(pg_temp.save('b_owner', 'jp3', 'offers'), 'ERR:42501', 'A5 another business''s Owner cannot');
select is(pg_temp.fetch('a_sales', 'jp1'), 'ERR:42501', 'A6 Sales cannot open a card');
select is(pg_temp.fetch('b_owner', 'jp1', 'b'), 'ERR:23503', 'A7 a card of another business is not found');
select is(pg_temp.aud('enquired_calls', 'a_sales'), '"ERR:42501"'::jsonb, 'A8 Sales cannot ask for the counts');
select is(pg_temp.aud('enquired_calls', 'b_owner'), '"ERR:42501"'::jsonb, 'A9 another business cannot either');
select is(pg_temp.sc('a_owner', format('select public.job_plan_mark_started(%L, %L)::text', tests.tid('a'), gen_random_uuid())), 'ERR:23503', 'A10 a card that is not there cannot be started');
select is(pg_temp.sc('a_owner', format($q$with d as (update public.job_plans set language = 'te' where tenant_id = %L returning 1) select count(*)::text from d$q$, tests.tid('a'))), 'ERR:42501', 'A11 nobody writes the table directly');
select ok(not has_function_privilege('anon', 'public.job_plan_audience(uuid, text)', 'execute') and not has_function_privilege('anon', 'public.job_plan_save(uuid, uuid, text, text, text, text, integer, integer)', 'execute'), 'A12 a signed-out visitor has none of it');

-- ============================================================================ B. a card
select is(pg_temp.save('a_owner', 'jp4', 'custom'), 'ERR:22023', 'B1 an unknown kind is refused');
select is(pg_temp.save('a_owner', 'jp4', 'offers', '''Not An Id'', ''en'''), 'ERR:22023', 'B2 a template id is a snake_case id');
select is(pg_temp.save('a_owner', 'jp4', 'offers', 'null, ''fr'''), 'ERR:22023', 'B3 a language we do not speak is refused');
select is(pg_temp.save('a_owner', 'jp4', 'offers', 'null, ''en'', ''Guntur'''), 'ERR:22023', 'B4 only a search has an area');
select is(pg_temp.save('a_owner', 'jp4', 'researcher', 'null, ''en'', ''Guntur'''), 'ERR:22023', 'B5 a search has its numbers');
select is(pg_temp.save('a_owner', 'jp4', 'researcher', 'null, ''en'', ''Guntur'', 7, 70'), 'ERR:22023', 'B6 seven results is not a choice');
select is(pg_temp.save('a_owner', 'jp1', 'followups'), 'ERR:22023', 'B7 the same id twice is refused');
select is((pg_temp.save('a_owner', 'jp5', 'researcher', 'null, ''en'', ''  Guntur '', 10, 70')::jsonb - 'expires_at' - 'id'),
          '{"expired": false, "kind": "researcher", "template_id": null, "language": "en", "search_area": "Guntur", "search_results": 10, "search_fit_bar": 70, "started_at": null}'::jsonb, 'B8 a search card');
select is((select round(extract(epoch from expires_at - created_at) / 60)::int from public.job_plans where id = tests.rid('jp5')), 30, 'B9 a card lasts 30 minutes');
update public.job_plans set expires_at = app.outbox_now() + interval '1 minute' where id = tests.rid('jp5');
select is((pg_temp.sc('a_owner', format('select public.job_plan_search_set(%L, %L, null, 20, null)::text', tests.tid('a'), tests.rid('jp5')))::jsonb - 'expires_at' - 'id' - 'started_at'),
          '{"expired": false, "kind": "researcher", "template_id": null, "language": "en", "search_area": "Guntur", "search_results": 20, "search_fit_bar": 70}'::jsonb, 'B10 only what is given changes');
select ok((select expires_at > app.outbox_now() + interval '29 minutes' from public.job_plans where id = tests.rid('jp5')), 'B11 and the 30 minutes start again');
select is(pg_temp.sc('a_owner', format('select public.job_plan_search_set(%L, %L, ''Guntur'')::text', tests.tid('a'), tests.rid('jp1'))), 'ERR:22023', 'B12 a card that is no search takes no search choice');
select is(pg_temp.sc('a_owner', format('select public.job_plan_search_set(%L, %L)::text', tests.tid('a'), tests.rid('jp5'))), 'ERR:22023', 'B13 nothing to change is refused');
select is(pg_temp.sc('b_owner', format('select public.job_plan_search_set(%L, %L, null, 5)::text', tests.tid('b'), tests.rid('jp5'))), 'ERR:23503', 'B14 another business cannot change it');
update public.job_plans set expires_at = app.outbox_now() - interval '1 second' where id = tests.rid('jp5');
select is(pg_temp.fetch('a_owner', 'jp5')::jsonb, jsonb_build_object('id', tests.rid('jp5'), 'expired', true), 'B15 an expired card says only that it expired');
select is(pg_temp.sc('a_owner', format('select public.job_plan_search_set(%L, %L, null, 5)::text', tests.tid('a'), tests.rid('jp5')))::jsonb, jsonb_build_object('id', tests.rid('jp5'), 'expired', true), 'B16 and is not brought back by a change');
update public.job_plans set expires_at = app.outbox_now() - interval '2 days' where id = tests.rid('jp2');
select is((pg_temp.save('a_owner', 'jp6', 'offers')::jsonb ->> 'expired'), 'false', 'B17 a new card');
select is((select count(*)::int from public.job_plans where id = tests.rid('jp2')), 0, 'B18 takes the cards of days ago with it');
select is((select count(*)::int from public.job_plans where id = tests.rid('jp5')), 1, 'B19 and leaves the one that just expired');

-- ============================================================================ C. a card starts nothing
select isnt((pg_temp.sc('a_owner', format('select public.job_plan_mark_started(%L, %L)::text', tests.tid('a'), tests.rid('jp1')))::jsonb ->> 'started_at'), null, 'C1 Start is noted on the card');
select is((select count(*)::int from public.jobs_meta where tenant_id = tests.tid('a')), 0, 'C2 no job was made');
select is((select count(*)::int from public.outreach_rules where tenant_id = tests.tid('a')) + (select count(*)::int from public.campaigns where tenant_id = tests.tid('a')) + (select count(*)::int from public.phone_calls where tenant_id = tests.tid('a')), 0,
          'C3 no rule, no campaign, no call');

-- ============================================================================ D. the audience
select is(pg_temp.aud('everybody'), '"ERR:22023"'::jsonb, 'D1 a closed list of questions');
create function pg_temp.person(p_label text, p_phone text, p_call text, p_wa text, p_source text, p_age interval) returns void language plpgsql as $$
begin
  insert into public.contacts (id, tenant_id, company_id, full_name, phone, phone_consent, whatsapp_consent) values (tests.rid(p_label), tests.tid('a'), tests.rid('a_company'), 'Person ' || p_label, p_phone, p_call::public.consent_status, p_wa::public.consent_status);
  if p_source is not null then
    insert into public.leads (id, tenant_id, company_id, contact_id, source, created_at) values (tests.rid(p_label || '_l'), tests.tid('a'), tests.rid('a_company'), tests.rid(p_label), p_source, app.outbox_now() - p_age);
  end if;
end $$;
create temp table before as select pg_temp.aud('enquired_calls') as calls, pg_temp.aud('consented_messages') as msgs;
select pg_temp.person('jq_ok',      '+000000000101', 'granted', 'granted', 'website_form', interval '1 day');
select pg_temp.person('jq_noyes',   '+000000000102', 'unknown', 'unknown', 'website_form', interval '1 day');
select pg_temp.person('jq_stopped', '+000000000103', 'granted', 'granted', 'website_form', interval '1 day');
select pg_temp.person('jq_nophone', null,            'unknown', 'unknown', 'website_form', interval '1 day');
select pg_temp.person('jq_called',  '+000000000105', 'granted', 'unknown', 'website_form', interval '1 day');
select pg_temp.person('jq_old',     '+000000000106', 'granted', 'unknown', 'website_form', interval '9 days');
select pg_temp.person('jq_import',  '+000000000107', 'granted', 'unknown', 'import',       interval '1 day');
update public.contacts set suppressed_at = now(), suppression_reason = 'manual' where id = tests.rid('jq_stopped');
insert into public.phone_calls (id, tenant_id, direction, provider, state, contact_id, simulated, answered_at, ended_at, duration_s, created_at)
values (tests.rid('jq_call'), tests.tid('a'), 'outbound', 'voicelink', 'completed', tests.rid('jq_called'), false, now() - interval '2 days', now() - interval '2 days', 45, now() - interval '2 days');
create function pg_temp.of(p jsonb, p_code text) returns int language sql immutable as $$ select coalesce((select (e ->> 'count')::int from jsonb_array_elements(p -> 'excluded') e where e ->> 'code' = p_code), 0) $$;
create temp table after as select pg_temp.aud('enquired_calls') as calls, pg_temp.aud('consented_messages') as msgs;
select is((a.calls ->> 'total')::int - (b.calls ->> 'total')::int, 5, 'D2 five asked in writing in the last 7 days: an older request and an imported person are not counted') from after a, before b;
select is((a.calls ->> 'eligible')::int - (b.calls ->> 'eligible')::int, 1, 'D3 one of them can be called') from after a, before b;
select is(array[pg_temp.of(a.calls, 'stopped') - pg_temp.of(b.calls, 'stopped'), pg_temp.of(a.calls, 'no_phone') - pg_temp.of(b.calls, 'no_phone'), pg_temp.of(a.calls, 'no_consent') - pg_temp.of(b.calls, 'no_consent'),
                pg_temp.of(a.calls, 'already_contacted_recently') - pg_temp.of(b.calls, 'already_contacted_recently')], array[1, 1, 1, 1], 'D4 and the other four are out for one reason each') from after a, before b;
select is((a.calls ->> 'total')::int, (a.calls ->> 'eligible')::int + (select coalesce(sum((e ->> 'count')::int), 0)::int from jsonb_array_elements(a.calls -> 'excluded') e), 'D5 everybody is counted once') from after a;
select is((a.msgs ->> 'eligible')::int - (b.msgs ->> 'eligible')::int, 1, 'D6 messages: one said yes and did not stop') from after a, before b;
select is(pg_temp.of(a.msgs, 'stopped') - pg_temp.of(b.msgs, 'stopped'), 1, 'D7 the one who said STOP is out') from after a, before b;
select is((pg_temp.aud('said_yes_offer') ->> 'eligible')::int, (select count(*)::int from public.contacts c where c.tenant_id = tests.tid('a') and c.marketing_consent = 'granted' and c.suppressed_at is null and app.phone_tail(c.phone) <> ''), 'D8 offers: the people who said yes to offers');
select ok(pg_temp.aud('enquired_calls')::text !~ '0000000|Person', 'D9 counts only: no name, no number');
-- ============================================================================ E. the times of the sentence (migration 20261231998600)
create function pg_temp.said(p_user text, p_label text, p_rest text) returns text language sql as $$
  select pg_temp.sc(p_user, format('select public.job_plan_said_set(%L, %L, ', tests.tid('a'), tests.rid(p_label)) || p_rest || ')::text')
$$;
select ok(not (pg_temp.save('a_owner', 'jp_said', 'speed_to_lead')::jsonb ? 'said'), 'E1 a new card has no times and reads as before');
select is(pg_temp.said('a_owner', 'jp_said', '0, 600, 1080')::jsonb -> 'said', '{"within_minutes": 0, "from_minute": 600, "to_minute": 1080}'::jsonb, 'E2 the times are kept');
select is(pg_temp.fetch('a_owner', 'jp_said')::jsonb #>> '{said,to_minute}', '1080', 'E3 and read again with the card');
select is(pg_temp.said('a_sales', 'jp_said', '0'), 'ERR:42501', 'E4 Sales cannot');
select is(pg_temp.said('b_owner', 'jp_said', '0'), 'ERR:42501', 'E5 another business cannot');
select is(pg_temp.said('a_owner', 'jp_said', '121'), 'ERR:22023', 'E6 more than two hours is refused');
select is(pg_temp.said('a_owner', 'jp_said', 'null, 1080, 600'), 'ERR:22023', 'E7 hours that end before they start are refused');
select is(pg_temp.said('a_owner', 'jp_said', 'null, 600, null'), 'ERR:22023', 'E8 half a range is refused');
select is(pg_temp.said('a_owner', 'jp_not_there', '0'), 'ERR:23503', 'E9 a card that is not there');
select ok(not has_function_privilege('anon', 'public.job_plan_said_set(uuid, uuid, integer, integer, integer)', 'execute'), 'E10 nobody without a login');

select * from finish();
rollback;
