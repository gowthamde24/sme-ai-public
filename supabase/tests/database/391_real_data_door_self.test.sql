-- The real-data door, option A (migration 20261231998110): the platform references, the Owner's four ticks, and what stays shut.
begin;
select no_plan();
select tests.seed_two_tenants();

create function pg_temp.code(p_user text, p_sql text) returns text language sql as $$ select split_part(tests.error_full_as(tests.uid(p_user), p_sql), '|', 1) $$;
create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$ begin return tests.scalar_as(tests.uid(p_user), p_sql); end $$;

delete from signup.platform_door;
delete from public.tenant_data_policy where tenant_id = tests.tid('a');

-- A. nothing is available until the operator records the platform's references
select is(pg_temp.q('a_owner', format('select (public.real_data_door_status(%L)->>''available'')', tests.tid('a'))), 'false', 'A1 before the operator records the references: not available');
select is(pg_temp.code('a_owner', format('select public.real_data_door_accept(%L, %L, array[true,true,true,true])', tests.tid('a'), 'v1')), 'SM402', 'A2 ... and the ticks are refused');
select is(has_function_privilege('authenticated', 'app.operator_set_platform_door(text,text,text,text,text)', 'execute'), false, 'A3 no client can write the platform references');

select app.operator_set_platform_door('erasure:runbook-privacy-rights', 'hosting:gcp-mumbai-supabase', 'dpdp:lawyer-14dec', 'restore:drill-14dec', 'v1');
select is((select statements_version from signup.platform_door), 'v1', 'B1 the operator recorded version v1');
select is(pg_temp.q('a_owner', format('select (public.real_data_door_status(%L)->>''available'')', tests.tid('a'))), 'true', 'B2 now available');
select is(pg_temp.q('a_owner', format('select (public.real_data_door_status(%L)->>''open'')', tests.tid('a'))), 'false', 'B3 and the door is still shut');

-- C. who may tick, and what is refused
select is(pg_temp.code('a_owner', format('select public.real_data_door_accept(%L, %L, array[true,true,true])', tests.tid('a'), 'v1')), '22023', 'C1 three ticks are not enough');
select is(pg_temp.code('a_owner', format('select public.real_data_door_accept(%L, %L, array[true,true,false,true])', tests.tid('a'), 'v1')), '22023', 'C2 an untouched box is refused');
select is(pg_temp.code('a_owner', format('select public.real_data_door_accept(%L, %L, array[true,true,true,true])', tests.tid('a'), 'v0')), '22023', 'C3 old words (another version) are refused');
select is(pg_temp.code('b_owner', format('select public.real_data_door_accept(%L, %L, array[true,true,true,true])', tests.tid('a'), 'v1')), '42501', 'C4 another business''s Owner cannot tick for this one');
select is((select real_data_allowed from public.tenant_data_policy where tenant_id = tests.tid('a')) is not true, true, 'C5 nothing opened by the refusals');

-- D. the four ticks open the door with the platform's references
select is(pg_temp.q('a_owner', format('select (public.real_data_door_accept(%L, %L, array[true,true,true,true])->>''open'')', tests.tid('a'), 'v1')), 'true', 'D1 four ticks: the door is open');
select is((select erasure_ref || '|' || hosting_ref from public.tenant_data_policy where tenant_id = tests.tid('a')), 'erasure:runbook-privacy-rights|hosting:gcp-mumbai-supabase', 'D2 it carries the platform references');
select is((select count(*) from signup.real_data_acceptances where tenant_id = tests.tid('a') and statements_version = 'v1'), 1::bigint, 'D3 the acceptance is recorded (who, when, which words)');
select is(pg_temp.q('a_owner', format('select (public.real_data_door_accept(%L, %L, array[true,true,true,true])->>''accepted_version'')', tests.tid('a'), 'v1')), 'v1', 'D4 ticking twice changes nothing');
select is((select count(*) from signup.real_data_acceptances where tenant_id = tests.tid('a')), 1::bigint, 'D5 ... still one record');

-- E. staff can close it again
update public.tenant_data_policy set real_data_allowed = false, closed_at = now() where tenant_id = tests.tid('a');
select is(pg_temp.q('a_owner', format('select (public.real_data_door_status(%L)->>''open'')', tests.tid('a'))), 'false', 'E1 closed: shows closed');
select is(pg_temp.q('a_owner', format('select (public.real_data_door_accept(%L, %L, array[true,true,true,true])->>''open'')', tests.tid('a'), 'v1')), 'true', 'E2 the Owner can tick again to reopen (a staff close for cause is done by deleting the platform row or the reason in the console)');

-- F. clients never read or write the base tables
select is(has_table_privilege('authenticated', 'signup.platform_door', 'select'), false, 'F1 no client reads the platform row');
select is(has_table_privilege('authenticated', 'signup.real_data_acceptances', 'select'), false, 'F2 no client reads the acceptances');
select is(has_function_privilege('anon', 'public.real_data_door_accept(uuid,text,boolean[])', 'execute'), false, 'F3 not for visitors');

select * from finish();
rollback;
