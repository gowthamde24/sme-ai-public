-- Migration 20261231997940 (file 364): a provider connection (360dialog) has its own inbound address. The webhook receiver (the channel account) finds the workspace ONLY by the connection id; the server binds a connection for an
-- Owner; a Meta account is never switched silently; a row taken over by a Meta save stops answering.
--   A catalog   B who may call what   C bind and find   D the refusals   E a Meta save over the row   F connect, disconnect, Meta save, connect again
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('x5@test.local');
select app.operator_register_channel_agent('x6@test.local');

create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.j(p_json text, p_key text) returns text language sql as $$ select case when p_json like 'ERR:%' then p_json else (p_json::jsonb) ->> p_key end $$;
create function pg_temp.bind(p_server text, p_owner text, p_tenant text, p_pni text default '100000000000001', p_waba text default '200000000000001', p_hash text default repeat('a', 64)) returns text language sql as $$
  select pg_temp.sc(p_server, format($q$select public.wa_connection_bind_for(%L, %L, '360dialog', %L, %L, '+91 98765 43210', true, %L)$q$, tests.uid(p_owner), tests.tid(p_tenant), p_waba, p_pni, p_hash)) $$;

-- A. catalog
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname in ('wa_connection_for', 'wa_connection_bind_for', 'wa_connection_get')
            and p.prosecdef and p.proconfig @> array['search_path=""']), 3::bigint, 'A: the three functions are SECURITY DEFINER with an empty search_path');
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname in ('wa_connection_for', 'wa_connection_bind_for', 'wa_connection_get') and has_function_privilege('anon', p.oid, 'execute')),
          0::bigint, 'A: anon can execute none of them');
select is((select count(*) from integrations.whatsapp_accounts where provider <> 'meta'), 0::bigint, 'A: no existing account changed provider');

-- B. who may call what (nothing is bound yet)
select is(pg_temp.sc('a_owner', format($q$select public.wa_connection_for(%L)$q$, gen_random_uuid())), 'ERR:42501', 'B: an Owner is not the channel account');
select is(pg_temp.sc('x5', format($q$select public.wa_connection_for(%L)$q$, gen_random_uuid())), 'ERR:42501', 'B: nor is the scheduler account');
select is(pg_temp.sc('anon', format($q$select public.wa_connection_for(%L)$q$, gen_random_uuid())), 'ERR:42501', 'B: nor anon');
select is(pg_temp.sc('x6', format($q$select public.wa_connection_for(%L)$q$, gen_random_uuid())), null, 'B: the channel account asking for an unknown id gets null');
select is(pg_temp.bind('a_owner', 'a_owner', 'a'), 'ERR:42501', 'B: a person cannot bind, even naming themselves');
select is(pg_temp.bind('x6', 'a_owner', 'a'), 'ERR:42501', 'B: the channel account cannot bind');
select is(pg_temp.bind('x5', 'a_viewer', 'a'), 'ERR:42501', 'B: the server binds only for an Owner');
select is(pg_temp.bind('x5', 'b_owner', 'a'), 'ERR:42501', 'B: not for the Owner of another workspace');
select is(pg_temp.sc('x6', format('select public.wa_connection_get(%L)', tests.tid('a'))), 'ERR:42501', 'B: the channel account cannot read a workspace''s connection');
select is(pg_temp.sc('a_sales', format('select public.wa_connection_get(%L)', tests.tid('a'))), 'ERR:42501', 'B: Sales cannot read it');

-- C. bind and find
select is(pg_temp.j(pg_temp.sc('a_admin', format('select public.wa_connection_get(%L)', tests.tid('a'))), 'configured'), 'false', 'C: nothing is bound yet');
select is(pg_temp.j(pg_temp.bind('x5', 'a_owner', 'a'), 'status'), 'pending', 'C: the server binds it for the Owner: pending (not live)');
select is((select provider from integrations.whatsapp_accounts where tenant_id = tests.tid('a')), '360dialog', 'C: the row names the provider');
select is((select token_ref = 'conn:' || connection_id::text from integrations.whatsapp_accounts where tenant_id = tests.tid('a')), true, 'C: its token reference names the connection (no environment token is borrowed)');
select is(pg_temp.sc('x6', format($q$select public.wa_connection_for(%L)$q$, (select connection_id from integrations.whatsapp_accounts where tenant_id = tests.tid('a')))), null, 'C: a pending number is not found (nothing is received until the Owner switches it on)');
select is(pg_temp.j(pg_temp.sc('a_owner', format($q$select public.whatsapp_account_set_status(%L, 'active')$q$, tests.tid('a'))), 'status'), 'active', 'C: the Owner switches it on (the existing route)');
select is(pg_temp.j(pg_temp.sc('x6', format($q$select public.wa_connection_for(%L)$q$, (select connection_id from integrations.whatsapp_accounts where tenant_id = tests.tid('a')))), 'tenant_id'), tests.tid('a')::text, 'C: the channel account finds the workspace by the connection id');
select is(pg_temp.j(pg_temp.sc('x6', format($q$select public.wa_connection_for(%L)$q$, (select connection_id from integrations.whatsapp_accounts where tenant_id = tests.tid('a')))), 'phone_number_id'), '100000000000001', 'C: with the number it expects');
select is(pg_temp.j(pg_temp.sc('x6', format($q$select public.wa_connection_for(%L)$q$, (select connection_id from integrations.whatsapp_accounts where tenant_id = tests.tid('a')))), 'secret_hash'), repeat('a', 64), 'C: and the hash of its secret (never the secret)');
select is(pg_temp.sc('x6', $$select public.wa_connection_for('00000000-0000-4000-8000-000000000001')$$), null, 'C: another id finds nothing');
select is(pg_temp.j(pg_temp.sc('a_admin', format('select public.wa_connection_get(%L)', tests.tid('a'))), 'status'), 'active', 'C: the Admin reads the state');
select is(pg_temp.sc('a_admin', format('select public.wa_connection_get(%L)', tests.tid('a'))) ~ '(secret|hash|token)', false, 'C: and sees no secret, hash or token');
select is(pg_temp.j(pg_temp.bind('x5', 'a_owner', 'a', p_hash => repeat('b', 64)), 'status'), 'active', 'C: rotating the secret for the same number keeps the number live');
select is((select webhook_secret_hash from integrations.whatsapp_accounts where tenant_id = tests.tid('a')), repeat('b', 64), 'C: the new hash is stored');
select is(pg_temp.j(pg_temp.bind('x5', 'a_owner', 'a', '100000000000002'), 'status'), 'pending', 'C: a changed number is not live until switched on again');
select is((select count(*) from public.audit_events where tenant_id = tests.tid('a') and action = 'whatsapp.connection_saved'), 3::bigint, 'C: audited');
select is((select bool_and(new_values::text !~* '(aaaa|bbbb|98765|token)') from public.audit_events where tenant_id = tests.tid('a') and action = 'whatsapp.connection_saved'), true, 'C: the audit holds neither the hash nor the phone number');

-- D. the refusals
select is(pg_temp.bind('x5', 'b_owner', 'b', '100000000000002'), 'ERR:23505', 'D: a number belongs to one workspace (the one above holds it)');
select is(pg_temp.bind('x5', 'b_owner', 'b', 'abc'), 'ERR:22023', 'D: a malformed number id is invalid');
select is(pg_temp.bind('x5', 'b_owner', 'b', p_hash => 'nothex'), 'ERR:22023', 'D: a malformed secret hash is invalid');
select is(pg_temp.sc('x5', format($q$select public.wa_connection_bind_for(%L, %L, 'interakt', '200000000000009', '100000000000009', null, false, %L)$q$, tests.uid('b_owner'), tests.tid('b'), repeat('c', 64))), 'ERR:22023', 'D: an unknown provider is invalid');
select is((select count(*) from integrations.whatsapp_accounts where tenant_id = tests.tid('b')), 0::bigint, 'D: nothing was bound for the other workspace');

-- E. a Meta account is never switched silently, and a Meta save over a provider row stops it answering
insert into integrations.whatsapp_accounts (tenant_id, waba_id, phone_number_id, token_ref, status) values (tests.tid('b'), '200000000000003', '100000000000003', 'default', 'active');
select is(pg_temp.bind('x5', 'b_owner', 'b', '100000000000004'), 'ERR:SM621', 'E: a workspace with a Meta account is refused (SM621), not switched');
select is((select provider from integrations.whatsapp_accounts where tenant_id = tests.tid('b')), 'meta', 'E: and stays Meta');
select is(pg_temp.j(pg_temp.sc('a_owner', format($q$select public.whatsapp_account_set_status(%L, 'active')$q$, tests.tid('a'))), 'status'), 'active', 'E: (the first workspace is live again)');
update integrations.whatsapp_accounts set token_ref = 'default' where tenant_id = tests.tid('a');
select is(pg_temp.sc('x6', format($q$select public.wa_connection_for(%L)$q$, (select connection_id from integrations.whatsapp_accounts where tenant_id = tests.tid('a')))), null, 'E: a row a Meta save took over no longer answers to the connection id');
select is((select provider from integrations.whatsapp_accounts where tenant_id = tests.tid('a')), 'meta', 'E: the row is a plain Meta account again (the trigger cleared provider, id and hash)');
select is((select connection_id is null and webhook_secret_hash is null from integrations.whatsapp_accounts where tenant_id = tests.tid('a')), true, 'E: with no connection id and no secret hash');
select is(pg_temp.j(pg_temp.sc('a_admin', format('select public.wa_connection_get(%L)', tests.tid('a'))), 'configured'), 'false', 'E: and it no longer shows a provider connection');
select is(pg_temp.bind('x5', 'a_owner', 'a'), 'ERR:SM621', 'E: a LIVE Meta account is not switched silently');
-- F. connect, disconnect, a Meta save, connect again: the owner is never locked out of the provider
update integrations.whatsapp_accounts set status = 'disabled' where tenant_id = tests.tid('a');
create temp table f1 as select pg_temp.bind('x5', 'a_owner', 'a', '100000000000006') as j;
select is(pg_temp.j((select j from f1), 'status'), 'pending', 'F: a switched-off Meta account may be replaced by a provider connection (pending)');
create temp table f_id as select connection_id as id from integrations.whatsapp_accounts where tenant_id = tests.tid('a');
select is(pg_temp.j(pg_temp.sc('a_owner', format($q$select public.whatsapp_account_set_status(%L, 'active')$q$, tests.tid('a'))), 'status'), 'active', 'F: switched on');
select is(pg_temp.j(pg_temp.sc('x6', format($q$select public.wa_connection_for(%L)$q$, (select id from f_id))), 'tenant_id'), tests.tid('a')::text, 'F: found by its id');
select is(pg_temp.j(pg_temp.sc('a_owner', format($q$select public.whatsapp_account_set_status(%L, 'disabled')$q$, tests.tid('a'))), 'status'), 'disabled', 'F: disconnected (the row stays, switched off)');
select is(pg_temp.j(pg_temp.sc('x5', format($q$select public.whatsapp_account_save_for(%L, %L, '200000000000007', '100000000000007', '+91 98765 43210', false, 'default')$q$, tests.uid('a_owner'), tests.tid('a'))), 'configured'), 'true', 'F: a Meta account is saved over it');
select is((select provider from integrations.whatsapp_accounts where tenant_id = tests.tid('a')), 'meta', 'F: the row is Meta again');
select is(pg_temp.j(pg_temp.sc('a_admin', format('select public.wa_connection_get(%L)', tests.tid('a'))), 'configured'), 'false', 'F: no provider connection is shown');
select is(pg_temp.sc('x6', format($q$select public.wa_connection_for(%L)$q$, (select id from f_id))), null, 'F: the old connection id answers nothing');
select is(pg_temp.j(pg_temp.bind('x5', 'a_owner', 'a', '100000000000008'), 'status'), 'pending', 'F: connecting through the provider again works (that Meta account was not live)');
select is((select connection_id is not null and provider = '360dialog' and token_ref = 'conn:' || connection_id::text from integrations.whatsapp_accounts where tenant_id = tests.tid('a')), true, 'F: with a connection id and a token reference of its own');

select * from finish();
rollback;
