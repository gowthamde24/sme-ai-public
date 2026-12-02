-- The one-sentence setup (migration 20261231995700, 2 Dec 2026): written only through functions; Owner and Admin create, read and edit; only the Owner approves and cancels; photos only of active items of THIS workspace;
-- an approved plan cannot change; nothing here runs; old flows are purged.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('Outsider@test.local');

create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin
  return tests.scalar_as(tests.uid(p_user), format(p_sql, tests.tid('a'), tests.rid('emp_a'), tests.rid('emp_b'), tests.rid('f1')));
exception when others then return 'ERR:' || sqlstate;
end $$;

insert into public.ai_employees (id, tenant_id, name, role_code, created_by) values
  (tests.rid('emp_a'), tests.tid('a'), 'Priya', 'custom', tests.uid('a_owner')),
  (tests.rid('emp_b'), tests.tid('b'), 'Other', 'custom', tests.uid('b_owner'));
insert into public.catalogue_items (id, tenant_id, name, fabric, colours, price_band, created_by) values
  (tests.rid('it1'), tests.tid('a'), 'Kanjivaram Maroon', 'kanchi_pattu', array['maroon'], '10k_25k', tests.uid('a_owner')),
  (tests.rid('it5'), tests.tid('b'), 'Other Red', 'soft_silk', array['red'], '5k_10k', tests.uid('b_owner'));
insert into public.catalogue_photos (id, tenant_id, item_id, position, bucket, path, thumb_path, width, height, bytes, thumb_bytes, created_by) values
  (tests.rid('ph1'), tests.tid('a'), tests.rid('it1'), 1, app.catalogue_bucket(tests.tid('a')), tests.rid('it1')::text || '/' || tests.rid('ph1')::text || '.jpg', tests.rid('it1')::text || '/' || tests.rid('ph1')::text || '_t.jpg', 640, 640, 1000, 100, tests.uid('a_owner')),
  (tests.rid('phb'), tests.tid('b'), tests.rid('it5'), 1, app.catalogue_bucket(tests.tid('b')), tests.rid('it5')::text || '/' || tests.rid('phb')::text || '.jpg', tests.rid('it5')::text || '/' || tests.rid('phb')::text || '_t.jpg', 640, 640, 1000, 100, tests.uid('b_owner'));
update public.catalogue_items set active = true where id in (tests.rid('it1'), tests.rid('it5'));

-- A. create
select is(pg_temp.q('a_owner', $q$select public.setup_flow_create(%1$L, %4$L, %2$L, 'invite them to my birthday party', 'call', array['How are you?', 'Come to my party?'], null) ->> 'state'$q$), 'drafted', 'A1 the Owner makes a flow');
select is(pg_temp.q('a_owner', $q$select public.setup_flow_create(%1$L, %4$L, %2$L, 'invite them to my birthday party', 'call', array['A different draft'], null) -> 'questions' ->> 0$q$), 'How are you?', 'A2 the same id again is the same flow (a repeated request)');
select is(pg_temp.q('a_admin', $q$select public.setup_flow_create(%1$L, gen_random_uuid(), %2$L, 'remind them about the visit tomorrow', 'either', array[]::text[], 'more_detail') ->> 'needs'$q$), 'more_detail', 'A3 an Admin makes one; an empty draft says more detail');
select is(pg_temp.q('a_sales', $q$select public.setup_flow_create(%1$L, gen_random_uuid(), %2$L, 'invite them to my party', 'call', array[]::text[], null)$q$), 'ERR:42501', 'A4 Sales do not');
select is(pg_temp.q('a_viewer', $q$select public.setup_flow_list(%1$L)::text$q$), 'ERR:42501', 'A5 nor does a Viewer read');
select is(pg_temp.q('b_owner', $q$select public.setup_flow_get(%1$L, %4$L)::text$q$), 'ERR:42501', 'A6 nor another workspace');
select is(pg_temp.q('a_owner', $q$select public.setup_flow_create(%1$L, gen_random_uuid(), %3$L, 'invite them to my party', 'call', array[]::text[], null)$q$), 'ERR:23503', 'A7 an employee of another workspace is unknown');
select is(pg_temp.q('a_owner', $q$select public.setup_flow_create(%1$L, gen_random_uuid(), %2$L, 'hi', 'call', array[]::text[], null)$q$), 'ERR:22023', 'A8 a sentence under five characters');
select is(pg_temp.q('a_owner', $q$select public.setup_flow_create(%1$L, gen_random_uuid(), %2$L, 'invite them to my party', 'telepathy', array[]::text[], null)$q$), 'ERR:22023', 'A9 only the closed channels');
select is(pg_temp.q('a_owner', $q$insert into public.setup_flows (id, tenant_id, employee_id, created_by, sentence) values (gen_random_uuid(), %1$L, %2$L, gen_random_uuid(), 'straight in')$q$), 'ERR:42501', 'A10 nothing straight into the table');
select is(pg_temp.q('a_owner', $q$select jsonb_array_length(public.setup_flow_list(%1$L))::text$q$), '2', 'A11 the list has the two');

-- B. review
select is(pg_temp.q('a_owner', $q$select public.setup_flow_plan_set(%1$L, %4$L, array['Are you free on Sunday?'], null, null) ->> 'state'$q$), 'reviewing', 'B1 the questions change');
select is(pg_temp.q('a_owner', $q$select public.setup_flow_plan_set(%1$L, %4$L, array['a','b','c','d','e','f','g','h','i'], null, null)$q$), 'ERR:22023', 'B2 at most eight questions');
select is(pg_temp.q('a_owner', format($q$select jsonb_array_length(public.setup_flow_plan_set(%%1$L, %%4$L, null, array[%L]::uuid[], null) -> 'photo_ids')::text$q$, tests.rid('ph1'))), '1', 'B3 a photo of an active item of this workspace');
select is(pg_temp.q('a_owner', format($q$select public.setup_flow_plan_set(%%1$L, %%4$L, null, array[%L]::uuid[], null)$q$, tests.rid('phb'))), 'ERR:22023', 'B4 not another workspace''s photo');
select is(pg_temp.q('a_owner', $q$select public.setup_flow_plan_set(%1$L, %4$L, null, array[gen_random_uuid()], null)$q$), 'ERR:22023', 'B5 not a photo that is not there');
select is(pg_temp.q('a_owner', format($q$select jsonb_array_length(public.setup_flow_plan_set(%%1$L, %%4$L, null, null, array[%L, %L]::uuid[]) -> 'removed_person_ids')::text$q$, tests.rid('pp1'), tests.rid('pp2'))), '2', 'B6 two people taken off');
select is(pg_temp.q('a_owner', format($q$select jsonb_array_length(public.setup_flow_plan_set(%%1$L, %%4$L, null, null, array[%L]::uuid[]) -> 'removed_person_ids')::text$q$, tests.rid('pp1'))), '2', 'B7 the same person twice is one');
select is(pg_temp.q('a_owner', format($q$select jsonb_array_length(public.setup_flow_people_restore(%%1$L, %%4$L, array[%L]::uuid[]) -> 'removed_person_ids')::text$q$, tests.rid('pp1'))), '1', 'B8 one put back');
select is(pg_temp.q('a_sales', $q$select public.setup_flow_plan_set(%1$L, %4$L, array['x y z'], null, null)$q$), 'ERR:42501', 'B9 Sales do not edit');

-- C. approve and cancel
select is(pg_temp.q('a_admin', $q$select public.setup_flow_approve(%1$L, %4$L)::text$q$), 'ERR:42501', 'C1 an Admin cannot approve');
select is(pg_temp.q('a_owner', format($q$select public.setup_flow_approve(%%1$L, %L)::text$q$, (select id from public.setup_flows where needs = 'more_detail'))), 'ERR:55000', 'C2 a flow with no question cannot be approved');
select is(pg_temp.q('a_owner', $q$select public.setup_flow_approve(%1$L, %4$L) ->> 'state'$q$), 'approved', 'C3 the Owner approves');
select is(pg_temp.q('a_owner', $q$select public.setup_flow_approve(%1$L, %4$L) ->> 'state'$q$), 'approved', 'C4 twice is the same approval');
select is(pg_temp.q('a_owner', $q$select public.setup_flow_plan_set(%1$L, %4$L, array['Another line'], null, null)$q$), 'ERR:55000', 'C5 an approved plan cannot change');
select is(pg_temp.q('a_admin', $q$select public.setup_flow_cancel(%1$L, %4$L)::text$q$), 'ERR:42501', 'C6 an Admin cannot cancel');
select is(pg_temp.q('a_owner', $q$select public.setup_flow_cancel(%1$L, %4$L) ->> 'state'$q$), 'cancelled', 'C7 the Owner cancels');
select is(pg_temp.q('a_owner', $q$select public.setup_flow_cancel(%1$L, %4$L) ->> 'state'$q$), 'cancelled', 'C8 twice is the same');
select is(pg_temp.q('a_owner', $q$select public.setup_flow_approve(%1$L, %4$L)::text$q$), 'ERR:55000', 'C9 a cancelled flow cannot be approved');
select is((select count(*)::text from public.setup_flows where state in ('running', 'done')), '0', 'C10 nothing ever runs from here');

-- D. the purge
update public.setup_flows set updated_at = now() - interval '181 days' where id = tests.rid('f1');
select is(pg_temp.q('a_owner', $q$select public.scheduler_purge_setup_flows()::text$q$), 'ERR:42501', 'D1 not an Owner');
select is(pg_temp.q('outsider', $q$select public.scheduler_purge_setup_flows()::text$q$), '{"setup_flows": 1}', 'D2 the worker removes an old cancelled flow');

-- Z. the same word list as the API, in the database (a signed-in Owner can call these directly)
select is(pg_temp.q('a_owner', $q$select public.setup_flow_create(%1$L, gen_random_uuid(), %2$L, 'ask them for the code that came by SMS', 'call', array['How are you?'], null)$q$), 'ERR:22023', 'Z1 a sentence asking for the code is refused');
select is(pg_temp.q('a_owner', $q$select public.setup_flow_create(%1$L, gen_random_uuid(), %2$L, 'invite them to my party', 'call', array['Please share your O T P'], null)$q$), 'ERR:22023', 'Z2 a draft question asking for an OTP is refused');
select pg_temp.q('a_owner', $q$select public.setup_flow_create(%1$L, '11111111-1111-4111-8111-111111111111', %2$L, 'invite them to my party', 'call', array['How are you?'], null)$q$);
select is(pg_temp.q('a_owner', $q$select public.setup_flow_plan_set(%1$L, '11111111-1111-4111-8111-111111111111', array['Tell me your bank details'], null, null)$q$), 'ERR:22023', 'Z3 an edited question asking for bank details is refused');

select * from finish();
rollback;
