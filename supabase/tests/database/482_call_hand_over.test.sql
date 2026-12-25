-- Migration 20261231998829: "connect the caller to my phone". A defaults and who reads  B who sets it and what is refused  C the workspace's own line  D the phone server's read  E the number's trail and erasure
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('Outsider@test.local');
create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.get(p_user text, p_key text, p_tenant text default 'a') returns text language sql as $$
  select pg_temp.q(p_user, format('select public.call_hand_over_get(%L) ->> %L', tests.tid(p_tenant), p_key)) $$;
create function pg_temp.setit(p_user text, p_on boolean, p_phone text, p_days text default '{1,2,3}', p_from integer default 600, p_to integer default 1140, p_tenant text default 'a') returns text language sql as $$
  select pg_temp.q(p_user, format('select public.call_hand_over_set(%L, %L, %L, %L::integer[], %L, %L) ->> ''phone''', tests.tid(p_tenant), p_on, p_phone, p_days, p_from, p_to)) $$;
create function pg_temp.forcall(p_user text, p_tenant text default 'a') returns text language sql as $$
  select pg_temp.q(p_user, format('select public.call_hand_over_for_call(%L) ->> ''phone''', tests.tid(p_tenant))) $$;

select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname in ('call_hand_over_get', 'call_hand_over_set', 'call_hand_over_for_call')
  and p.prosecdef and p.proconfig @> array['search_path=""'] and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 3::bigint, 'A1 three definer functions, closed to anon');
select is(pg_temp.get('a_owner', 'enabled'), 'false', 'A2 off by default');
select is(pg_temp.get('a_admin', 'phone'), null, 'A3 an Admin reads it');
select is(pg_temp.get('a_sales', 'enabled'), 'ERR:42501', 'A4 Sales does not');
select is(pg_temp.get('b_owner', 'enabled'), 'ERR:42501', 'A5 nor another workspace');

select is(pg_temp.setit('a_admin', true, '+919000000011'), 'ERR:42501', 'B1 an Admin does not set it');
select is(pg_temp.setit('b_owner', true, '+919000000011'), 'ERR:42501', 'B2 nor another workspace''s Owner');
select is(pg_temp.setit('a_owner', true, null), 'ERR:22023', 'B3 on needs a number');
select is(pg_temp.setit('a_owner', true, '+914045903172'), 'ERR:22023', 'B4 a landline is refused');
select is(pg_temp.setit('a_owner', true, '+491701234567'), 'ERR:22023', 'B5 a number outside India is refused');
select is(pg_temp.setit('a_owner', true, '9000000011'), 'ERR:22023', 'B6 one shape only');
select is(pg_temp.setit('a_owner', true, '+919000000011', '{}'), 'ERR:22023', 'B7 at least one day');
select is(pg_temp.setit('a_owner', true, '+919000000011', '{0,1}'), 'ERR:22023', 'B8 only days 1 to 7');
select is(pg_temp.setit('a_owner', true, '+919000000011', '{1}', 1140, 600), 'ERR:22023', 'B9 the end is after the start');
select is(pg_temp.setit('a_owner', true, '+919000000011'), '+919000000011', 'B10 the Owner sets it');
select is(pg_temp.get('a_admin', 'enabled'), 'true', 'B11 and it is on');
select is(pg_temp.get('b_owner', 'enabled', 'b'), 'false', 'B12 the other workspace is untouched');

insert into public.phone_numbers (tenant_id, number) values (tests.tid('a'), '+919000000022'), (tests.tid('b'), '+919000000033');
select is(pg_temp.setit('a_owner', true, '+919000000022'), 'ERR:SM524', 'C1 a line of this workspace is refused');
select is(pg_temp.setit('a_owner', true, '+919000000033'), 'ERR:SM525', 'C1b another workspace''s line too, in its own word');
select is(pg_temp.setit('a_owner', false, '+919000000033'), 'ERR:SM525', 'C1c also while it is off');
select is(pg_temp.get('a_owner', 'phone'), '+919000000011', 'C2 and the number from before stays');

select is(pg_temp.forcall('outsider'), '+919000000011', 'D1 the phone server reads it');
select is(pg_temp.forcall('a_owner'), 'ERR:42501', 'D2 nobody else does');
select is(pg_temp.forcall('outsider', 'b'), null, 'D3 nothing for a workspace that did not choose it');
insert into public.phone_numbers (tenant_id, number) values (tests.tid('a'), '+919000000011');
select is(pg_temp.forcall('outsider'), null, 'D4 a number that became a line of the workspace is never called');
delete from public.phone_numbers where number = '+919000000011';
insert into public.phone_numbers (tenant_id, number) values (tests.tid('b'), '+919000000011');
select is(pg_temp.forcall('outsider'), null, 'D4b nor one that became another workspace''s line');
delete from public.phone_numbers where number = '+919000000011';
select is(pg_temp.forcall('outsider'), '+919000000011', 'D4c and a line of nobody is called again');
select is(pg_temp.setit('a_owner', false, '+919000000011'), '+919000000011', 'D5 the Owner turns it off, the number stays');
select is(pg_temp.forcall('outsider'), null, 'D6 off is nothing for the phone server');

select is((select count(*) from public.audit_events where tenant_id = tests.tid('a') and entity_type = 'call_hand_over_setting'), 2::bigint, 'E1 every change is in the trail');
select is((select count(*) from public.audit_events where coalesce(old_values::text, '') || coalesce(new_values::text, '') like '%9000000011%' and entity_type = 'call_hand_over_setting'), 0::bigint, 'E2 without the number');
select is((select count(*) from erasure.registry where table_name = 'call_hand_over_settings' and column_name = 'phone'), 2::bigint, 'E3 the number leaves with the workspace');
select is(pg_temp.q('a_owner', format('insert into public.call_hand_over_settings (tenant_id) values (%L) returning tenant_id::text', tests.tid('a'))), 'ERR:42501', 'E4 nobody writes the table directly');

-- F a person whose own mobile is the hand-over number is erased: the erasure goes through and the number is gone. Two ways the sweep writes: the number found as a number becomes `erased-1`,
--   and a field equal to the person's NAME (a caller saved without a name is saved under the number) becomes `erased:1`. The CHECK of `phone` takes both.
select tests.seed_crm();
select tests.open_gate('a');
create function pg_temp.handover_row(p_tenant text) returns text language sql as $$ select enabled::text || '/' || coalesce(phone, 'null') from public.call_hand_over_settings where tenant_id = tests.tid(p_tenant) $$;
create function pg_temp.erase(p_contact text) returns text language sql as $$
  select pg_temp.q('a_owner', format('select public.request_erasure(%L, %L, ''contact'', %L)::text', tests.rid('er_' || p_contact), tests.tid('a'), tests.rid(p_contact)));
  select pg_temp.q('a_owner', format('select public.execute_erasure(%L, false) ->> ''status''', tests.rid('er_' || p_contact))) $$;
insert into public.contacts (id, tenant_id, full_name, phone) values (tests.rid('ho_phone'), tests.tid('a'), 'Hov Qxjv', '+919000000011');
insert into public.contacts (id, tenant_id, full_name) values (tests.rid('ho_name'), tests.tid('a'), '+919000000044');
select is(pg_temp.setit('b_owner', true, '+919000000011', '{1,2,3}', 600, 1140, 'b'), '+919000000011', 'F0 another workspace has the same person''s number');
select is(pg_temp.setit('a_owner', true, '+919000000011'), '+919000000011', 'F1 the person''s mobile is the hand-over number');
select isnt(pg_temp.q('a_owner', format($q$select public.record_contact_keys(%L, jsonb_build_object('version', 1, 'phone', %L))::text$q$, tests.rid('ho_phone'), md5('ho1') || md5('ho2'))), 'ERR:22023', 'F2 the keys of the contact are recorded');
select is(pg_temp.erase('ho_phone'), 'executed', 'F3 the person is erased');
select is(pg_temp.handover_row('a'), 'true/erased-1', 'F4 the number is gone from the setting');
select is(pg_temp.get('a_owner', 'phone'), null, 'F5 the Owner sees no number');
select is(pg_temp.forcall('outsider'), null, 'F6 and no call is connected to it');
select is(pg_temp.handover_row('b'), 'true/+919000000011', 'F7 the other workspace keeps its own setting');
select is(pg_temp.setit('a_owner', true, '+919000000044'), '+919000000044', 'F8 the Owner sets another number over the erased one');
select is(pg_temp.erase('ho_name'), 'executed', 'F9 a person saved under the number as their name is erased');
select is(pg_temp.handover_row('a'), 'true/erased:1', 'F10 the number is gone here too');
select is(pg_temp.forcall('outsider'), null, 'F11 and no call is connected');
select is(pg_temp.q('a_owner', format('select count(*)::text from public.call_hand_over_settings where tenant_id = %L and phone like ''%%9000000%%''', tests.tid('a'))), '0', 'F12 nothing of either number is left');
select * from finish();
rollback;
