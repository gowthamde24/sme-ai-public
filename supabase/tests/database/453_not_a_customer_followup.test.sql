-- Follow-up of "Not a customer" (migration 20261231998760): the workspace erasure deletes both tables; the account says who switched it off.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid('channel'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'channel@staff.test', now(), jsonb_build_object('display_name', 'channel'), now(), now();
select app.operator_register_channel_agent('channel@staff.test');

create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.acc() returns text language sql as $$
  select ((j ->> 'status') || '/' || coalesce(j ->> 'disconnect_reason', 'null')) from (select pg_temp.q('a_owner', format($q$select public.whatsapp_account_get(%L)::text$q$, tests.tid('a')))::jsonb as j) x $$;
create function pg_temp.sw(p_status text) returns text language sql as $$
  select (pg_temp.q('a_owner', format($q$select public.whatsapp_account_set_status(%L, %L)::text$q$, tests.tid('a'), p_status))::jsonb) ->> 'disconnect_reason' $$;
create function pg_temp.meta(p_event text) returns text language sql as $$
  select pg_temp.q('channel', format($q$select public.wa_ingest_account_event('100000000000009', %L) ->> 'outcome'$q$, p_event)) $$;
create function pg_temp.n(p_tenant text) returns text language sql as $$
  select (select count(*) from workspace.customer_checks where tenant_id = tests.tid(p_tenant)) || '+' || (select count(*) from workspace.ignored_numbers where tenant_id = tests.tid(p_tenant)) $$;

-- A. who switched the account off
insert into integrations.whatsapp_accounts (tenant_id, waba_id, phone_number_id, coexistence, token_ref, status, created_by)
values (tests.tid('a'), '100000000000009', '200000000000001', true, 'default', 'active', tests.uid('a_owner'));
select ok(pg_temp.q('a_owner', format($q$select (public.whatsapp_account_get(%L) ? 'disconnect_reason')::text$q$, tests.tid('a'))) = 'true', 'A1 the field is always there for a connected number');
select is(pg_temp.acc(), 'active/null', 'A2 connected: null');
select is(pg_temp.sw('disabled'), 'by_owner', 'A3 the Owner switches it off');
select is(pg_temp.acc(), 'disabled/by_owner', 'A4 and the account says so');
select is(pg_temp.sw('disabled'), 'by_owner', 'A5 a second press does not lose it');
select is(pg_temp.meta('PARTNER_REMOVED'), 'nothing_to_do', 'A6 Meta''s notice after our own disconnect changes nothing');
select is(pg_temp.meta('ACCOUNT_RECONNECTED'), 'nothing_to_do', 'A7 and Meta never switches on what the Owner switched off');
select is(pg_temp.acc(), 'disabled/by_owner', 'A8 still by the Owner');
select is(pg_temp.sw('active'), null, 'A9 switched on: cleared');
select is(pg_temp.acc(), 'active/null', 'A10 null again');
select is(pg_temp.meta('PARTNER_REMOVED'), 'applied', 'setup: Meta removes it');
select is(pg_temp.acc(), 'disabled/by_meta', 'A11 removed by Meta');
select is(pg_temp.sw('active'), null, 'A12 connected again: cleared');
select is(pg_temp.meta('ACCOUNT_OFFBOARDED'), 'applied', 'setup: Meta offboards it');
select is(pg_temp.acc(), 'disabled/by_meta', 'A13 offboarded: by Meta too');
select is(pg_temp.meta('ACCOUNT_RECONNECTED'), 'applied', 'setup: Meta brings it back');
select is(pg_temp.acc(), 'active/null', 'A14 cleared');
update integrations.whatsapp_accounts set status = 'disabled' where tenant_id = tests.tid('a');   -- as an account switched off before this migration: no reason written
select is(pg_temp.acc(), 'disabled/null', 'A15 an old disconnected account: unknown');
select is((select jsonb_typeof(app.wa_account_json(x) -> 'disconnect_reason') from integrations.whatsapp_accounts x where x.tenant_id = tests.tid('a')), 'null', 'A16 null, not left out');

-- B. the workspace erasure deletes both tables' rows, of that workspace only
insert into public.contacts (id, tenant_id, company_id, full_name) values (tests.rid('ca'), tests.tid('a'), tests.rid('a_company'), 'Person A'), (tests.rid('cb'), tests.tid('b'), tests.rid('b_company'), 'Person B');
insert into workspace.customer_checks (tenant_id, contact_id, state) values (tests.tid('a'), tests.rid('ca'), 'ask'), (tests.tid('b'), tests.rid('cb'), 'ask');
insert into workspace.ignored_numbers (tenant_id, phone_hmac, key_version, last3, request_id, result, seq_before, erased_contacts, stop_before)
select tests.tid(t), md5(t) || md5(t || 'x'), 1, '001', gen_random_uuid(), '{}'::jsonb, 0, '{}'::uuid[], false from unnest(array['a', 'b']) t;
select is(pg_temp.n('a') || ' ' || pg_temp.n('b'), '1+1 1+1', 'setup: a row of each in both workspaces');
select ok(pg_temp.q('a_owner', format($q$select public.request_erasure(%L, %L, 'tenant')::text$q$, tests.rid('er'), tests.tid('a'))) not like 'ERR:%', 'setup: the Owner asks for the workspace erasure');
update public.erasure_requests set execute_after = now() - interval '1 minute' where id = tests.rid('er');
create temp table res as select pg_temp.q('a_owner', format($q$select public.execute_erasure(%L, false)::text$q$, tests.rid('er'))) as r;
select is((select (r::jsonb) ->> 'status' from res), 'executed', 'B1 the erasure runs');
select is(pg_temp.n('a'), '0+0', 'B2 nothing of either table is left for the erased workspace');
select is(pg_temp.n('b'), '1+1', 'B3 the other workspace keeps its rows');
select is((select ((r::jsonb) -> 'counts' ->> 'customer_checks.deleted') || '+' || ((r::jsonb) -> 'counts' ->> 'ignored_numbers.deleted') from res), '1+1', 'B4 and the answer counts them');

-- C. the patched functions keep who may call them
select ok(not has_function_privilege('authenticated', 'app.erase_tenant(public.erasure_requests)', 'execute') and not has_function_privilege('anon', 'public.whatsapp_account_set_status(uuid,text)', 'execute')
  and has_function_privilege('authenticated', 'public.whatsapp_account_set_status(uuid,text)', 'execute'), 'C1 permissions as before');

select * from finish();
rollback;
