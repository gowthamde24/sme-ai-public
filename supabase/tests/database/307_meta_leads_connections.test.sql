-- Connect with Facebook, the connection (migration 20261231994400; docs/contracts/meta-lead-ads.md pieces 4 and 5): no client reaches the tables; Owner and Admin start and read; only the registered worker
-- account ties a Page to a business; one active business per Page; the state is used once, in time, by the business and person it was made for; no token is anywhere in the database.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.open_gate('a');
select tests.open_gate('b');
select app.operator_register_scheduler('Outsider@test.local');

create function pg_temp.pin(p_instant text) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant);
end $fn$;
select pg_temp.pin('2026-12-01T10:00:00+05:30');
create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.w(p_sql text) returns text language sql as $$ select pg_temp.val('outsider', p_sql) $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select encode(sha256(convert_to(p, 'UTF8')), 'hex') $$;
create function pg_temp.start(p_user text, p_t text, p_version text default null) returns text language sql as $$
  select pg_temp.val(p_user, format($q$select public.meta_leads_connect_start(%L, %L)::text$q$, tests.tid(p_t), p_version)) $$;
create function pg_temp.nonce(p_json text) returns uuid language sql as $$ select (p_json::jsonb ->> 'nonce')::uuid $$;
create function pg_temp.use(p_nonce uuid, p_t text, p_member text) returns text language sql as $$
  select pg_temp.w(format($q$select public.scheduler_meta_leads_state_use(%L, %L, %L) ->> 'used'$q$, p_nonce, tests.tid(p_t), tests.uid(p_member))) $$;
create function pg_temp.authorized(p_t text, p_member text, p_hash text, p_nonce uuid) returns text language sql as $$
  select pg_temp.w(format($q$select public.scheduler_meta_leads_authorized(%L, %L, %L, %L) ->> 'status'$q$, tests.tid(p_t), tests.uid(p_member), pg_temp.h(p_hash), p_nonce)) $$;
create function pg_temp.claim(p_t text, p_member text, p_page text, p_name text default 'Invented Page') returns text language sql as $$
  select pg_temp.w(format($q$select public.scheduler_meta_leads_claim_page(%L, %L, %L, %L) ->> 'result'$q$, tests.tid(p_t), tests.uid(p_member), p_page, p_name)) $$;
create function pg_temp.status(p_user text, p_t text) returns jsonb language sql as $$ select pg_temp.val(p_user, format($q$select public.meta_leads_status(%L)::text$q$, tests.tid(p_t)))::jsonb $$;
-- start, use and record a sign-in in one go
create function pg_temp.signin(p_t text, p_member text, p_hash text, p_version text default null) returns text language plpgsql as $$
declare v_n uuid;
begin
  v_n := pg_temp.nonce(pg_temp.start(p_member, p_t, p_version));
  perform pg_temp.use(v_n, p_t, p_member);
  return pg_temp.authorized(p_t, p_member, p_hash, v_n);
end $$;

-- A. nothing of this is reachable from a client; every table is closed
select is((select count(*)::int from pg_class c join pg_namespace n on n.oid = c.relnamespace where n.nspname = 'integrations' and c.relname in ('meta_lead_connections', 'meta_lead_states', 'meta_lead_inbox') and c.relrowsecurity and c.relforcerowsecurity), 3, 'A1 row security on and forced');
select is((select count(*)::int from unnest(array['integrations.meta_lead_connections', 'integrations.meta_lead_states', 'integrations.meta_lead_inbox']) t, unnest(array['anon', 'authenticated', 'service_role']) r, unnest(array['SELECT', 'INSERT', 'UPDATE', 'DELETE']) p where has_table_privilege(r, t, p)), 0, 'A2 no client role has any privilege');
select is((select string_agg(column_name::text, ',' order by column_name::text) from information_schema.columns where table_schema = 'integrations' and table_name like 'meta\_lead%' and column_name ~* 'token|secret|password'), 'purge_token', 'A3 no column holds a token: the one named after it is the flag to delete it');
select is((select data_type::text from information_schema.columns where table_schema = 'integrations' and table_name = 'meta_lead_connections' and column_name = 'purge_token'), 'boolean', 'A4 ... a boolean');

-- B. who may start, and the state's one use
select is(pg_temp.status('a_owner', 'a') ->> 'status', 'not_connected', 'B1 nothing yet');
select ok(pg_temp.start('a_owner', 'a') like '{%nonce%', 'B2 the Owner starts');
select ok(pg_temp.start('a_admin', 'a') like '{%nonce%', 'B3 an Admin starts');
select is(pg_temp.start('a_sales', 'a'), 'ERR:42501', 'B4 Sales does not');
select is(pg_temp.start('a_viewer', 'a'), 'ERR:42501', 'B5 a Viewer does not');
select is(pg_temp.start('b_owner', 'a'), 'ERR:42501', 'B6 nor another business');
select is(pg_temp.val('a_sales', format($q$select public.meta_leads_status(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'B7 Sales does not read the status');
select is(pg_temp.start('a_owner', 'a', 'Bad Version!'), 'ERR:22023', 'B8 a malformed wording version is refused');
select pg_temp.start('a_owner', 'a') from generate_series(1, 3);
select is(pg_temp.start('a_owner', 'a'), 'ERR:SM921', 'B9 at most five open authorizations');
select pg_temp.pin('2026-12-01T10:20:00+05:30');

create temp table s on commit drop as select pg_temp.nonce(pg_temp.start('a_owner', 'a', 'lead-tick-1')) as n;
select is(pg_temp.use((select n from s), 'b', 'b_owner'), 'ERR:SM921', 'B10 not for another business');
select is(pg_temp.use((select n from s), 'a', 'a_admin'), 'ERR:SM921', 'B11 not for another person');
select is(pg_temp.use((select n from s), 'a', 'a_sales'), 'ERR:42501', 'B12 a person who is not Owner or Admin is refused');
select is(pg_temp.val('a_owner', format($q$select public.scheduler_meta_leads_state_use(%L, %L, %L)::text$q$, (select n from s), tests.tid('a'), tests.uid('a_owner'))), 'ERR:42501', 'B13 only the worker account uses a state');
select is(pg_temp.authorized('a', 'a_owner', 'fb-user-1', (select n from s)), 'ERR:SM921', 'B14 a sign-in needs a USED state');
select is(pg_temp.use((select n from s), 'a', 'a_owner'), 'true', 'B15 used');
select is(pg_temp.use((select n from s), 'a', 'a_owner'), 'ERR:SM921', 'B16 once only');
create temp table late on commit drop as select pg_temp.nonce(pg_temp.start('a_owner', 'a')) as n;
select pg_temp.pin('2026-12-01T10:31:00+05:30');
select is(pg_temp.use((select n from late), 'a', 'a_owner'), 'ERR:SM921', 'B17 not after ten minutes');
select pg_temp.pin('2026-12-01T10:25:00+05:30');
select is(pg_temp.authorized('a', 'a_owner', 'fb-user-1', (select n from s)), 'pending', 'B18 the sign-in is recorded');
select is(pg_temp.status('a_owner', 'a') ->> 'signin', 'true', 'B19 the business may choose a Page now');
select ok(position(pg_temp.h('fb-user-1') in pg_temp.status('a_owner', 'a')::text) = 0, 'B20 the status holds no person''s id or its hash');

-- C. only the server ties a Page to a business
select is(pg_temp.val('a_owner', format($q$select public.scheduler_meta_leads_claim_page(%L, %L, '100', 'Mine')::text$q$, tests.tid('a'), tests.uid('a_owner'))), 'ERR:42501', 'C1 an Owner cannot claim a Page by its id');
select is(pg_temp.val('a_owner', format($q$select public.scheduler_meta_leads_authorized(%L, %L, %L, %L)::text$q$, tests.tid('a'), tests.uid('a_owner'), pg_temp.h('x'), (select n from s))), 'ERR:42501', 'C2 nor record a sign-in');
select is(pg_temp.claim('b', 'b_owner', '100'), 'ERR:SM921', 'C3 no sign-in, no claim');
select is(pg_temp.claim('a', 'a_sales', '100'), 'ERR:42501', 'C4 the member must be Owner or Admin of the business');
select is(pg_temp.claim('a', 'b_owner', '100'), 'ERR:42501', 'C5 of THIS business');
select is(pg_temp.claim('a', 'a_owner', 'not-digits'), 'ERR:22023', 'C6 a Page id is digits');
select is(pg_temp.claim('a', 'a_owner', '100', E'  Invented\n Sample Page '), 'claimed', 'C7 claimed');
select is(pg_temp.status('a_owner', 'a') ->> 'status', 'connected', 'C8 connected');
select is(pg_temp.status('a_admin', 'a') ->> 'page_name', 'Invented Sample Page', 'C9 with its name, tidied');
select is((select count(*)::int from public.lead_sources s2 join integrations.meta_lead_connections c on c.tenant_id = s2.tenant_id and c.source_id = s2.id where s2.tenant_id = tests.tid('a') and s2.kind = 'meta_lead_ads' and s2.tag = 'meta_lead_ads' and s2.status = 'active' and s2.token_hash ~ '^[0-9a-f]{64}$'), 1, 'C10 one lead source behind it, with an address nobody knows');
select is((select consent_text_version || '|' || (consent_confirmed_by = tests.uid('a_owner'))::text from public.lead_sources where tenant_id = tests.tid('a') and kind = 'meta_lead_ads'), 'lead-tick-1|true', 'C11 the tick given at the start is kept on the source: who and which wording');
select is((select fb_user_hash from integrations.meta_lead_connections where tenant_id = tests.tid('a')), pg_temp.h('fb-user-1'), 'C12 the person is kept as a hash');

select is(pg_temp.status('a_owner', 'a') ->> 'signin', 'false', 'C13 once a Page is claimed the sign-in is spent');
select is(pg_temp.claim('a', 'a_owner', '100'), 'ERR:SM921', 'C14 it cannot be used again');

-- D. one active business per Page; one Page per business
select is(pg_temp.signin('b', 'b_owner', 'fb-user-2'), 'pending', 'D1 the other business signs in');
select is(pg_temp.w(format($q$select public.scheduler_meta_leads_page_free(%L, '100')::text$q$, tests.tid('b'))), 'false', 'D2 the Page is not free for it');
select is(pg_temp.w(format($q$select public.scheduler_meta_leads_page_free(%L, '100')::text$q$, tests.tid('a'))), 'true', 'D3 it is for the business that holds it');
select is(pg_temp.claim('b', 'b_owner', '100'), 'taken', 'D4 a second business cannot take it');
select is((select count(*)::int from public.lead_sources where tenant_id = tests.tid('b') and kind = 'meta_lead_ads'), 0, 'D5 and nothing was made for it');
select throws_ok(format($q$update integrations.meta_lead_connections set status = 'connected', page_id = '100' where tenant_id = %L$q$, tests.tid('b')), '23505', null, 'D6 the database itself refuses a second holder');
select pg_temp.signin('a', 'a_owner', 'fb-user-1');
select is(pg_temp.claim('a', 'a_owner', '200'), 'disconnect_first', 'D7 a business that holds a Page cannot take a second one');
select is(pg_temp.claim('a', 'a_owner', '100'), 'claimed', 'D8 claiming its own Page again renews it');
select is((select count(*)::int from public.lead_sources where tenant_id = tests.tid('a') and kind = 'meta_lead_ads'), 1, 'D9 with the same source');
select is((select consent_text_version from public.lead_sources where tenant_id = tests.tid('a') and kind = 'meta_lead_ads'), 'lead-tick-1', 'D10 an earlier tick is not lost by a renewal without one');

-- E. needs attention
select is(pg_temp.w(format($q$select public.scheduler_meta_leads_flag(%L, '200', 'token') ->> 'flagged'$q$, tests.tid('a'))), 'false', 'E1 a Page it does not hold flags nothing');
select is(pg_temp.val('a_owner', format($q$select public.scheduler_meta_leads_flag(%L, '100', 'token')::text$q$, tests.tid('a'))), 'ERR:42501', 'E2 only the worker account flags');
select is(pg_temp.w(format($q$select public.scheduler_meta_leads_flag(%L, '100', 'anything')::text$q$, tests.tid('a'))), 'ERR:22023', 'E3 a closed list of problems');
select is(pg_temp.w(format($q$select public.scheduler_meta_leads_flag(%L, '100', 'token') ->> 'flagged'$q$, tests.tid('a'))), 'true', 'E4 flagged');
select is((pg_temp.status('a_owner', 'a') ->> 'status') || '/' || (pg_temp.status('a_owner', 'a') ->> 'problem'), 'needs_attention/token', 'E5 the owner reads why');
select is(pg_temp.claim('b', 'b_owner', '100'), 'taken', 'E6 a Page that needs attention is still held');

-- G. what must be deleted from the secret store, and the sign-in's hour
create function pg_temp.purges() returns jsonb language sql as $$ select pg_temp.w($q$select public.scheduler_meta_leads_purges(20)::text$q$)::jsonb $$;
select is(pg_temp.val('a_owner', $q$select public.scheduler_meta_leads_purges(20)::text$q$), 'ERR:42501', 'G1 only the worker account lists them');
select is((select x ->> 'signin' || '/' || (x ->> 'token') from jsonb_array_elements(pg_temp.purges()) x where x ->> 'tenant_id' = tests.tid('a')::text), 'true/false', 'G2 a spent sign-in token waits to be deleted');
select pg_temp.w(format($q$select public.scheduler_meta_leads_purged(%L, false, true, %L)::text$q$, tests.tid('a'), '2000-01-01T00:00:00Z'));
select ok((select signin_at is not null from integrations.meta_lead_connections where tenant_id = tests.tid('a')), 'G3 a report about another sign-in forgets nothing');
select pg_temp.w(format($q$select public.scheduler_meta_leads_purged(%L, false, true, %L)::text$q$, tests.tid('a'), (select signin_at from integrations.meta_lead_connections where tenant_id = tests.tid('a'))));
select is((select (signin_at is null and signin_user_hash is null and not purge_signin)::text || '/' || status from integrations.meta_lead_connections where tenant_id = tests.tid('a')), 'true/needs_attention', 'G4 then it is forgotten and the connection stands');
select pg_temp.pin('2026-12-01T11:30:00+05:30');
select is((select x ->> 'signin' from jsonb_array_elements(pg_temp.purges()) x where x ->> 'tenant_id' = tests.tid('b')::text), 'true', 'G5 a sign-in older than an hour is to be deleted');
select is((select status from integrations.meta_lead_connections where tenant_id = tests.tid('b')), 'disconnected', 'G6 and a business that never chose a Page is not connected');
select is(pg_temp.claim('b', 'b_owner', '300'), 'ERR:SM921', 'G7 nor can it claim with it');

-- F. the audit trail names closed words only
select ok((select count(*) from public.audit_events where tenant_id = tests.tid('a') and action in ('meta_leads.signin', 'meta_leads.connect', 'meta_leads.needs_attention')) >= 3, 'F1 sign-in, connect and needs-attention are audited');
select is((select count(*)::int from public.audit_events where action like 'meta\_leads.%' and (coalesce(metadata::text, '') like '%' || pg_temp.h('fb-user-1') || '%' or coalesce(metadata::text, '') like '%Invented%')), 0, 'F2 no Page name and no person''s hash in them');

select * from finish();
rollback;
