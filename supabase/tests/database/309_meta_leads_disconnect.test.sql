-- Connect with Facebook, cutting the connection (migration 20261231994600; docs/contracts/meta-lead-ads.md piece 7): Disconnect frees the Page and forgets it; Meta's "removed the app" asks the owner to
-- connect again; Meta's data deletion removes what we hold about the person and answers a code; an old signed call cuts nothing newer; each connected Page is looked at once a day.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.open_gate('a');
select tests.open_gate('b');
select app.operator_register_scheduler('Outsider@test.local');
create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '' as $b$ select now() $b$;

create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.w(p_sql text) returns text language sql as $$ select pg_temp.val('outsider', p_sql) $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select encode(sha256(convert_to(p, 'UTF8')), 'hex') $$;
create function pg_temp.connect(p_t text, p_member text, p_page text, p_person text) returns text language plpgsql as $$
declare v_n uuid;
begin
  v_n := (pg_temp.val(p_member, format($q$select public.meta_leads_connect_start(%L)::text$q$, tests.tid(p_t)))::jsonb ->> 'nonce')::uuid;
  perform pg_temp.w(format($q$select public.scheduler_meta_leads_state_use(%L, %L, %L)::text$q$, v_n, tests.tid(p_t), tests.uid(p_member)));
  perform pg_temp.w(format($q$select public.scheduler_meta_leads_authorized(%L, %L, %L, %L)::text$q$, tests.tid(p_t), tests.uid(p_member), pg_temp.h(p_person), v_n));
  return pg_temp.w(format($q$select public.scheduler_meta_leads_claim_page(%L, %L, %L, 'Invented Page') ->> 'result'$q$, tests.tid(p_t), tests.uid(p_member), p_page));
end $$;
create function pg_temp.conn(p_t text) returns integrations.meta_lead_connections language sql as $$ select c from integrations.meta_lead_connections c where c.tenant_id = tests.tid(p_t) $$;
create function pg_temp.disconnect(p_user text, p_t text) returns text language sql as $$ select pg_temp.val(p_user, format($q$select public.meta_leads_disconnect(%L) ->> 'disconnected'$q$, tests.tid(p_t))) $$;

select is(pg_temp.connect('a', 'a_owner', '100', 'person-1'), 'claimed', 'A0 (setup) A holds Page 100');
select is(pg_temp.connect('b', 'b_owner', '200', 'person-2'), 'claimed', 'A0b (setup) B holds Page 200');
select pg_temp.w(format($q$select public.scheduler_meta_leads_purged(%L, false, true, %L)::text$q$, tests.tid(t), (pg_temp.conn(t)).signin_at)) from unnest(array['a', 'b']) t;
select pg_temp.w($q$select public.scheduler_meta_leads_receive('[{"page_id": "100", "leadgen_id": "9001"}]'::jsonb)::text$q$);
create temp table src on commit drop as select s.id, s.token_hash from public.lead_sources s where s.tenant_id = tests.tid('a') and s.kind = 'meta_lead_ads';

-- A. Disconnect
select is(pg_temp.disconnect('a_sales', 'a'), 'ERR:42501', 'A1 Sales cannot disconnect');
select is(pg_temp.disconnect('b_owner', 'a'), 'ERR:42501', 'A2 nor another business');
select is(pg_temp.disconnect('a_admin', 'a'), 'true', 'A3 an Admin disconnects');
select is((select status || '|' || coalesce(page_id, '-') || '|' || coalesce(page_name, '-') || '|' || coalesce(fb_user_hash, '-') || '|' || purge_token::text from integrations.meta_lead_connections where tenant_id = tests.tid('a')), 'disconnected|-|-|-|true', 'A4 the Page, its name and the person are forgotten; the token waits to be deleted');
select is((select status || '|' || label || '|' || (token_hash <> (select token_hash from src))::text from public.lead_sources where id = (select id from src)), 'disconnected|Facebook lead ads|true', 'A5 the source is off, unnamed, with a new address nobody knows');
select is((select status || '/' || last_reason from integrations.meta_lead_inbox where leadgen_id = '9001'), 'dropped/disconnected', 'A6 waiting leads are dropped');
select is(pg_temp.w($q$select public.scheduler_meta_leads_receive('[{"page_id": "100", "leadgen_id": "9002"}]'::jsonb) ->> 'unrouted'$q$), '1', 'A7 the Page''s later leads are nobody''s');
select is(pg_temp.disconnect('a_owner', 'a'), 'false', 'A8 a second press changes nothing');
select is((pg_temp.conn('b')).status, 'connected', 'A9 the other business is untouched');
select is(pg_temp.connect('a', 'a_owner', '100', 'person-1'), 'claimed', 'A10 the same business connects again');
select is((select count(*)::int from public.lead_sources where tenant_id = tests.tid('a') and kind = 'meta_lead_ads'), 1, 'A11 with its one source, on again');

-- B. Meta: the person removed the app
select is(pg_temp.val('a_owner', format($q$select public.scheduler_meta_leads_removed(%L)::text$q$, pg_temp.h('person-1'))), 'ERR:42501', 'B1 only the worker account records it');
select is(pg_temp.w(format($q$select public.scheduler_meta_leads_removed(%L, %L) ->> 'connections'$q$, pg_temp.h('person-1'), now() - interval '1 day')), '0', 'B2 a call made before this connection cuts nothing');
select is(pg_temp.w(format($q$select public.scheduler_meta_leads_removed(%L, %L) ->> 'connections'$q$, pg_temp.h('person-1'), now() + interval '5 seconds')), '1', 'B3 the person''s connection');
select is((pg_temp.conn('a')).status || '/' || (pg_temp.conn('a')).problem || '/' || (pg_temp.conn('a')).purge_token::text, 'needs_attention/removed/true', 'B4 needs the owner; the token is to be deleted; the Page stays held');
select is((pg_temp.conn('b')).status, 'connected', 'B5 another person''s connection is untouched');
select is(pg_temp.w(format($q$select public.scheduler_meta_leads_flag(%L, '100', 'token') ->> 'flagged'$q$, tests.tid('a'))), 'false', 'B6 "removed" is not overwritten');

-- C. Meta: delete this person's data
select is(pg_temp.val('b_owner', format($q$select public.scheduler_meta_leads_delete_data(%L, %L)::text$q$, pg_temp.h('person-2'), repeat('a', 32))), 'ERR:42501', 'C1 only the worker account records it');
select is(pg_temp.w(format($q$select public.scheduler_meta_leads_delete_data(%L, 'short')::text$q$, pg_temp.h('person-2'))), 'ERR:22023', 'C2 a code is 32 hex characters');
select is(pg_temp.w(format($q$select public.scheduler_meta_leads_delete_data(%L, %L) ->> 'connections'$q$, pg_temp.h('person-2'), repeat('a', 32))), '1', 'C3 recorded');
select is((select status || '|' || coalesce(page_id, '-') || '|' || coalesce(fb_user_hash, '-') || '|' || coalesce(signin_user_hash, '-') from integrations.meta_lead_connections where tenant_id = tests.tid('b')), 'disconnected|-|-|-', 'C4 nothing about the person is left on the connection');
select is(pg_temp.w(format($q$select public.scheduler_meta_leads_deletion_status(%L) ->> 'completed'$q$, repeat('a', 32))), 'false', 'C5 not complete while the token waits to be deleted');
select pg_temp.w(format($q$select public.scheduler_meta_leads_purged(%L, true, false)::text$q$, tests.tid('b')));
select is(pg_temp.w(format($q$select public.scheduler_meta_leads_deletion_status(%L) ->> 'completed'$q$, repeat('a', 32))), 'true', 'C6 complete once it is deleted');
select is(pg_temp.w(format($q$select public.scheduler_meta_leads_deletion_status(%L) ->> 'found'$q$, repeat('b', 32))), 'false', 'C7 an unknown code');
select is((select count(*)::int from information_schema.columns where table_schema = 'integrations' and table_name = 'meta_lead_deletions' and column_name ~ 'user|person|hash'), 0, 'C8 the record keeps nothing about the person');
select is((select count(*)::int from unnest(array['anon', 'authenticated', 'service_role']) r, unnest(array['SELECT', 'INSERT', 'UPDATE', 'DELETE']) p where has_table_privilege(r, 'integrations.meta_lead_deletions', p)), 0, 'C9 no client role reaches it');

-- D. the daily look
select is(pg_temp.connect('b', 'b_owner', '200', 'person-2'), 'claimed', 'D0 (setup) B connects again');
update integrations.meta_lead_connections set checked_at = now() - interval '25 hours' where tenant_id = tests.tid('b');
select is(pg_temp.val('b_owner', $q$select public.scheduler_meta_leads_checks_due(5)::text$q$), 'ERR:42501', 'D1 only the worker account');
select is(pg_temp.w($q$select public.scheduler_meta_leads_checks_due(5)::text$q$)::jsonb, jsonb_build_array(jsonb_build_object('tenant_id', tests.tid('b'), 'page_id', '200')), 'D2 the one not looked at for a day (A needs attention already)');
select is(pg_temp.w($q$select public.scheduler_meta_leads_checks_due(5)::text$q$), '[]', 'D3 once a day');

select * from finish();
rollback;
