-- Staff console account requests (migration 20261231998470): cancel a plan, cancel a deletion, remove a member, change the owner. Each app copy writes the same rows as the shop's own function
-- (tenant a: the shop's own call; tenant b: the staff call). Last-owner protection, staff-login refusal, the words, the staff log. Real functions, rolled back.
begin;
select no_plan();
update admin.step_up_settings set required = true;   -- (14 Dec 2026) these tests prove the step-up itself: it is off by default, on here
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_owner', 's_support', 's_finance']) n;
select app.operator_register_staff('s_owner@staff.test', 'Gowtham R', 'owner');
select app.operator_register_staff('s_support@staff.test', 'Anu Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');

create function pg_temp.try(p_sql text) returns text language plpgsql as $$ begin execute p_sql; return 'ok'; exception when others then return sqlstate; end $$;
-- a signed-in call with a fresh authenticator code (p_age seconds old); returns the text of the answer or ERR:<state>
create function pg_temp.sc(p_user text, p_age integer, p_sql text) returns text language plpgsql as $$
declare v text;
begin
  perform set_config('request.jwt.claims', json_build_object('sub', tests.uid(p_user), 'role', 'authenticated', 'aal', 'aal2', 'session_id', 'sess-' || p_user || '-0001',
    'amr', json_build_array(json_build_object('method', 'password', 'timestamp', extract(epoch from now())::bigint - 9000), json_build_object('method', 'totp', 'timestamp', extract(epoch from now())::bigint - p_age)))::text, true);
  perform set_config('request.jwt.claim.sub', tests.uid(p_user)::text, true);
  perform set_config('role', 'authenticated', true);
  execute p_sql into v;
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return v;
exception when others then
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return 'ERR:' || sqlstate;
end $$;
-- the shop's own audit rows of one tenant, without who and when (the actor differs by design: the owner vs the staff member)
create function pg_temp.trail(p_tenant text, p_action text) returns text[] language sql as $$
  select coalesce(array_agg(e.action || '/' || e.entity_type || '/' || coalesce(e.old_values::text, '-') || '/' || coalesce(e.new_values::text, '-') || '/' || coalesce(e.metadata::text, '-') order by e.created_at, e.id), '{}')
    from public.audit_events e where e.tenant_id = tests.tid(p_tenant) and e.action = p_action
$$;

-- every app copy is closed to every client role
select is(has_function_privilege('authenticated', 'app.pricing_cancel_as_staff(uuid, uuid)', 'execute'), false, 'Z1: the plan-cancel copy is closed to clients');
select is(has_function_privilege('authenticated', 'app.deletion_cancel_as_staff(uuid, uuid)', 'execute'), false, 'Z2: the deletion-cancel copy is closed to clients');
select is(has_function_privilege('authenticated', 'app.cancel_erasure_as_staff(uuid, uuid)', 'execute'), false, 'Z3: the erasure-cancel copy is closed to clients');
select is(has_function_privilege('authenticated', 'app.remove_member_as_staff(uuid, uuid, text, uuid)', 'execute'), false, 'Z4: the member-remove copy is closed to clients');
select is(app.support_action_word('plan_cancel') || app.support_action_word('deletion_cancel') || app.support_action_word('member_remove') || app.support_action_word('owner_change'),
          'plan_canceldeletion_cancelmember_removeowner_change', 'Z5: the shop''s activity log names each of the four');
select is(app.support_action_word('dnc_add') || app.support_action_word('access') || app.support_action_word('stock_told'), 'dnc_addviewstock_told', 'Z6: the older words and the other P1 words stay');

-- A. cancel a plan ---------------------------------------------------------------------------------------------------------------
select is(pg_temp.sc('s_finance', 10, format($q$select public.admin_plan_cancel(%L, 'customer_asked', 'Owner asked on ticket 5521', 'CANCEL')::text$q$, tests.tid('b'))), 'ERR:23503', 'A1: no plan, nothing to cancel');
insert into pricing.subscriptions (tenant_id, plan_id, interval, status, provider, provider_ref, period_start, period_end) values
  (tests.tid('a'), 'sales_assistant', 'monthly', 'active', 'razorpay', 'sub_TESTA0427', now() - interval '3 days', now() + interval '27 days'),
  (tests.tid('b'), 'sales_assistant', 'monthly', 'active', 'razorpay', 'sub_TESTB0427', now() - interval '3 days', now() + interval '27 days');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_plan_cancel(%L, 'customer_asked', 'Owner asked on ticket 5521', 'CANCEL')::text$q$, tests.tid('b'))), 'ERR:42501', 'A2: support may not');
select is(pg_temp.sc('b_owner', 10, format($q$select public.admin_plan_cancel(%L, 'customer_asked', 'Owner asked on ticket 5521', 'CANCEL')::text$q$, tests.tid('b'))), 'ERR:SM941', 'A3: the shop owner uses the shop''s own button');
select is(pg_temp.sc('s_finance', 10, format($q$select public.admin_plan_cancel(%L, 'customer_asked', 'Owner asked on ticket 5521', 'cancel')::text$q$, tests.tid('b'))), 'ERR:SM901', 'A4: the word CANCEL');
select is(pg_temp.sc('s_finance', 10, format($q$select public.admin_plan_cancel(%L, 'customer_asked', 'x', 'CANCEL')::text$q$, tests.tid('b'))), 'ERR:SM946', 'A5: a reason');
select is(pg_temp.sc('s_finance', 600, format($q$select public.admin_plan_cancel(%L, 'customer_asked', 'Owner asked on ticket 5521', 'CANCEL')::text$q$, tests.tid('b'))), 'ERR:SM948', 'A6: a fresh code');
select is((select cancel_at_period_end from pricing.subscriptions where tenant_id = tests.tid('b')), false, 'A7: nothing changed on a refusal');
-- the shop's own cancel on a, the staff cancel on b
create temp table shop_cancel as select pg_temp.sc('a_owner', 10, format($q$select public.pricing_cancel(%L)::text$q$, tests.tid('a'))) as t;
create temp table staff_cancel as select pg_temp.sc('s_owner', 10, format($q$select public.admin_plan_cancel(%L, 'customer_asked', 'Owner asked on ticket 5521', 'CANCEL')::text$q$, tests.tid('b'))) as t;
select is((select t::jsonb ->> 'provider' || ':' || (t::jsonb ->> 'provider_ref') from staff_cancel), 'razorpay:sub_TESTB0427', 'A8: the API is given the provider and its reference, as pricing_cancel gives them');
select is((select array(select jsonb_object_keys(t::jsonb) order by 1) from staff_cancel), (select array(select jsonb_object_keys(t::jsonb) order by 1) from shop_cancel), 'A9: the same answer shape as the shop''s own cancel');
select is((select array[status, cancel_at_period_end::text, provider, plan_id] from pricing.subscriptions where tenant_id = tests.tid('b')),
          (select array[status, cancel_at_period_end::text, provider, plan_id] from pricing.subscriptions where tenant_id = tests.tid('a')), 'A10: the same subscription row (cancel at the end of the period)');
select is(pg_temp.trail('b', 'billing.cancel_requested'), pg_temp.trail('a', 'billing.cancel_requested'), 'A11: the same audit_events row as the shop''s own cancel');
select is(cardinality(pg_temp.trail('b', 'billing.cancel_requested')), 1, 'A12: exactly one');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_plan_cancel(%L, 'customer_asked', 'Owner asked on ticket 5521', 'CANCEL')::text$q$, tests.tid('b'))), 'ERR:SM904', 'A13: not twice');
select is((select count(*) from admin.audit where action = 'plan_cancel' and customer_visible and tenant_id = tests.tid('b')), 1::bigint, 'A14: one staff-log row the shop sees');
select is((select count(*) from pricing.wallet_lots where tenant_id = tests.tid('b')), 0::bigint, 'A15: nothing refunded');
select throws_ok(format($q$select app.pricing_cancel_as_staff(%L, %L)$q$, tests.tid('a'), tests.uid('a_owner')), '42501', null, 'A16: the copy is only for an active staff member');

-- B. cancel a deletion request ---------------------------------------------------------------------------------------------------
insert into privacy.deletion_requests (id, kind, user_id, tenant_id, requested_at, execute_after) values
  (tests.rid('del_a'), 'workspace', tests.uid('a_owner'), tests.tid('a'), now() - interval '1 day', now() + interval '13 days'),
  (tests.rid('del_b'), 'workspace', tests.uid('b_owner'), tests.tid('b'), now() - interval '1 day', now() + interval '13 days'),
  (tests.rid('del_p'), 'account', tests.uid('a_viewer'), null, now() - interval '1 day', now() + interval '13 days'),
  (tests.rid('del_q'), 'account', tests.uid('b_viewer'), null, now() - interval '1 day', now() + interval '13 days');
insert into public.erasure_requests (id, tenant_id, scope, status, requested_by, execute_after) values
  (tests.rid('del_a'), tests.tid('a'), 'tenant', 'pending', tests.uid('a_owner'), now() + interval '1 day'),
  (tests.rid('del_b'), tests.tid('b'), 'tenant', 'pending', tests.uid('b_owner'), now() + interval '1 day');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_deletion_cancel(%L, %L, 'customer_asked', 'Owner wrote to us: ticket 4411', 'Tenant B')::text$q$, tests.tid('b'), tests.rid('del_b'))), 'ERR:42501', 'B1: support may not');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_deletion_cancel(%L, %L, 'customer_asked', 'Owner wrote to us: ticket 4411', 'Tenant b')::text$q$, tests.tid('b'), tests.rid('del_b'))), 'ERR:SM901', 'B2: the business''s exact name');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_deletion_cancel(%L, %L, 'customer_asked', 'Owner wrote to us: ticket 4411', 'Tenant A')::text$q$, tests.tid('a'), tests.rid('del_b'))), 'ERR:23503', 'B3: only a request of this business');
select is(pg_temp.sc('s_owner', 600, format($q$select public.admin_deletion_cancel(%L, %L, 'customer_asked', 'Owner wrote to us: ticket 4411', 'Tenant B')::text$q$, tests.tid('b'), tests.rid('del_b'))), 'ERR:SM948', 'B4: a fresh code');
select pg_temp.sc('a_owner', 10, format($q$select public.deletion_cancel(%L)::text$q$, tests.rid('del_a')));
select is((pg_temp.sc('s_owner', 10, format($q$select public.admin_deletion_cancel(%L, %L, 'customer_asked', 'Owner wrote to us: ticket 4411', 'Tenant B')::text$q$, tests.tid('b'), tests.rid('del_b')))::jsonb ->> 'status'), 'cancelled', 'B5: staff cancel it');
select is((select status || ':' || (cancelled_at is not null)::text from privacy.deletion_requests where id = tests.rid('del_b')),
          (select status || ':' || (cancelled_at is not null)::text from privacy.deletion_requests where id = tests.rid('del_a')), 'B6: the same deletion row as the shop''s own cancel');
select is((select status::text from public.erasure_requests where id = tests.rid('del_b')), (select status::text from public.erasure_requests where id = tests.rid('del_a')), 'B7: the same erasure row');
select is((select cancelled_by from public.erasure_requests where id = tests.rid('del_b')), tests.uid('s_owner'), 'B8: cancelled by the staff member');
select is(pg_temp.trail('b', 'deletion.cancelled'), pg_temp.trail('a', 'deletion.cancelled'), 'B9: the same audit_events row');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_deletion_cancel(%L, %L, 'customer_asked', 'Owner wrote to us: ticket 4411', 'Tenant B')::text$q$, tests.tid('b'), tests.rid('del_b'))), 'ERR:SM904', 'B10: not twice');
-- a member's own account request: the word CANCEL-DELETION, and only a member of this business
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_deletion_cancel(%L, %L, 'customer_asked', 'Viewer wrote to us: ticket 4412', 'Tenant A')::text$q$, tests.tid('a'), tests.rid('del_p'))), 'ERR:SM901', 'B11: an account request takes the word CANCEL-DELETION');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_deletion_cancel(%L, %L, 'customer_asked', 'Viewer wrote to us: ticket 4412', 'CANCEL-DELETION')::text$q$, tests.tid('a'), tests.rid('del_q'))), 'ERR:23503', 'B12: not a member of this business');
select is((pg_temp.sc('s_owner', 10, format($q$select public.admin_deletion_cancel(%L, %L, 'customer_asked', 'Viewer wrote to us: ticket 4412', 'CANCEL-DELETION')::text$q$, tests.tid('a'), tests.rid('del_p')))::jsonb ->> 'status'), 'cancelled', 'B13: the account request is cancelled');
select is((select count(*) from public.audit_events where action = 'deletion.cancelled' and entity_id = tests.rid('del_p')), 1::bigint, 'B14: and its row in the member''s workspace trail');
select is((select count(*) from admin.audit where action = 'deletion_cancel' and customer_visible), 2::bigint, 'B15: one staff-log row per cancel, seen by the shop');

-- C. remove a member -------------------------------------------------------------------------------------------------------------
insert into team.invitations (id, tenant_id, role, code_sha256, created_by, expires_at) values
  (tests.rid('inv_a'), tests.tid('a'), 'viewer', repeat('a', 64), tests.uid('a_sales'), now() + interval '7 days'),
  (tests.rid('inv_b'), tests.tid('b'), 'viewer', repeat('b', 64), tests.uid('b_sales'), now() + interval '7 days');
insert into public.memberships (tenant_id, user_id, role) values (tests.tid('b'), tests.uid('s_support'), 'viewer');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_member_remove(%L, %L, 'customer_asked', 'Owner asked: ticket 4413', 'b***@test.local')::text$q$, tests.tid('b'), tests.uid('b_sales'))), 'ERR:42501', 'C1: support may not');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_member_remove(%L, %L, 'customer_asked', 'Owner asked: ticket 4413', 'b_sales@test.local')::text$q$, tests.tid('b'), tests.uid('b_sales'))), 'ERR:SM901', 'C2: the masked e-mail, as the screen shows it');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_member_remove(%L, %L, 'customer_asked', 'Owner asked: ticket 4413', 's***@staff.test')::text$q$, tests.tid('b'), tests.uid('s_support'))), 'ERR:SM907', 'C3: never a staff login');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_member_remove(%L, %L, 'customer_asked', 'Owner asked: ticket 4413', 'b***@test.local')::text$q$, tests.tid('b'), tests.uid('b_owner'))), 'ERR:SM907', 'C4: never an owner (the owner change is the way)');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_member_remove(%L, %L, 'customer_asked', 'Owner asked: ticket 4413', 'a***@test.local')::text$q$, tests.tid('b'), tests.uid('a_sales'))), 'ERR:23503', 'C5: only a member of this business');
select is(pg_temp.sc('s_owner', 600, format($q$select public.admin_member_remove(%L, %L, 'customer_asked', 'Owner asked: ticket 4413', 'b***@test.local')::text$q$, tests.tid('b'), tests.uid('b_sales'))), 'ERR:SM948', 'C6: a fresh code');
select pg_temp.sc('a_owner', 10, format($q$select public.remove_member(%L, %L, 'other')::text$q$, tests.tid('a'), tests.uid('a_sales')));
select is((pg_temp.sc('s_owner', 10, format($q$select public.admin_member_remove(%L, %L, 'customer_asked', 'Owner asked: ticket 4413', 'b***@test.local')::text$q$, tests.tid('b'), tests.uid('b_sales')))::jsonb ->> 'invitations_revoked'), '1', 'C7: staff remove the member, with the side effects');
select is((select count(*) from public.memberships where user_id in (tests.uid('a_sales'), tests.uid('b_sales'))), 0::bigint, 'C8: both gone');
select is(pg_temp.trail('b', 'member.removed'), pg_temp.trail('a', 'member.removed'), 'C9: the same audit_events row as the shop''s own removal');
select is((select status from team.invitations where id = tests.rid('inv_b')), (select status from team.invitations where id = tests.rid('inv_a')), 'C10: the same invitation row');
select is((select revoked_by from team.invitations where id = tests.rid('inv_b')), tests.uid('s_owner'), 'C11: revoked by the staff member');
select is((select reason_text like 'Removed a member (b***@test.local)%' from admin.audit where action = 'member_remove'), true, 'C12: the staff-log row names only the masked e-mail');
select is((select count(*) from admin.audit where action = 'member_remove' and customer_visible), 1::bigint, 'C13: one row the shop sees');
select throws_ok(format($q$select app.remove_member_as_staff(%L, %L, 'other', %L)$q$, tests.tid('a'), tests.uid('a_viewer'), tests.uid('a_owner')), '42501', null, 'C14: the copy is only for an active staff member');
select throws_ok(format($q$select app.remove_member_as_staff(%L, %L, 'other', %L)$q$, tests.tid('b'), tests.uid('b_owner'), tests.uid('s_owner')), 'SM242', null, 'C15: the copy never removes an owner');

-- D. change the owner ------------------------------------------------------------------------------------------------------------
create function pg_temp.oc(p_user text, p_tenant text, p_new text, p_old text, p_remove boolean, p_text text, p_name text, p_word text, p_age integer default 10) returns text language sql as $$
  select pg_temp.sc(p_user, p_age, format($q$select public.admin_owner_change(%L, %L, %L, %L, 'support_ticket', %L, %L, %L)::text$q$, tests.tid(p_tenant), tests.uid(p_new), tests.uid(p_old), p_remove, p_text, p_name, p_word))
$$;
select is(pg_temp.oc('s_support', 'b', 'b_admin', 'b_owner', false, 'Verified on ticket 7781 with the GST papers', 'Tenant B', 'OWNER'), 'ERR:42501', 'D1: support may not');
select is(pg_temp.oc('s_owner', 'b', 'b_admin', 'b_owner', false, 'ticket 7781', 'Tenant B', 'OWNER'), 'ERR:SM946', 'D2: the reason names the verification in 20 characters or more');
select is(pg_temp.oc('s_owner', 'b', 'b_admin', 'b_owner', false, 'Verified on ticket 7781 with the GST papers', 'Tenant A', 'OWNER'), 'ERR:SM901', 'D3: the business''s exact name');
select is(pg_temp.oc('s_owner', 'b', 'b_admin', 'b_owner', false, 'Verified on ticket 7781 with the GST papers', 'Tenant B', 'owner'), 'ERR:SM901', 'D4: and the word OWNER');
select is(pg_temp.oc('s_owner', 'b', 'b_admin', 'b_owner', false, 'Verified on ticket 7781 with the GST papers', 'Tenant B', 'OWNER', 600), 'ERR:SM948', 'D5: a fresh code');
select is(pg_temp.oc('s_owner', 'b', 'outsider', 'b_owner', false, 'Verified on ticket 7781 with the GST papers', 'Tenant B', 'OWNER'), 'ERR:23503', 'D6: the new owner must already be a member');
select is(pg_temp.oc('s_owner', 'b', 's_support', 'b_owner', false, 'Verified on ticket 7781 with the GST papers', 'Tenant B', 'OWNER'), 'ERR:SM907', 'D7: never a staff login');
select is(pg_temp.oc('s_owner', 'b', 'b_viewer', 'b_admin', false, 'Verified on ticket 7781 with the GST papers', 'Tenant B', 'OWNER'), 'ERR:22023', 'D8: the old one must be an owner');
select is(pg_temp.oc('s_owner', 'b', 'b_owner', 'b_owner', false, 'Verified on ticket 7781 with the GST papers', 'Tenant B', 'OWNER'), 'ERR:22023', 'D9: two different people');
select is((select role::text from public.memberships where tenant_id = tests.tid('b') and user_id = tests.uid('b_owner')), 'owner', 'D10: nothing changed on a refusal');
-- the last-owner trigger still guards everyone: the only owner of b cannot simply be demoted
select is(pg_temp.try(format($q$update public.memberships set role = 'admin' where tenant_id = %L and user_id = %L$q$, tests.tid('b'), tests.uid('b_owner'))), '23514', 'D11: the last owner is protected by the trigger');
select is((pg_temp.oc('s_owner', 'b', 'b_admin', 'b_owner', false, 'Verified on ticket 7781 with the GST papers', 'Tenant B', 'OWNER'))::jsonb ->> 'old_owner_now', 'admin', 'D12: promoted first, then the old owner demoted: the trigger passes');
select is((select string_agg(u || '=' || role::text, ',' order by u) from (select case when user_id = tests.uid('b_admin') then 'new' else 'old' end u, role from public.memberships
             where tenant_id = tests.tid('b') and user_id in (tests.uid('b_admin'), tests.uid('b_owner'))) x), 'new=owner,old=admin', 'D13: the new owner owns it, the old one is an admin');
select is(cardinality(pg_temp.trail('b', 'member.role_changed')), 2, 'D14: two role changes in the shop''s own trail');
select is((pg_temp.oc('s_owner', 'a', 'a_admin', 'a_owner2', true, 'Verified on ticket 7790: partner left the firm', 'Tenant A', 'OWNER'))::jsonb ->> 'old_owner_now', 'removed', 'D15: the old owner can also be removed');
select is((select count(*) from public.memberships where tenant_id = tests.tid('a') and user_id = tests.uid('a_owner2')), 0::bigint, 'D16: gone, through the shop''s own removal');
select is((select count(*) from public.memberships where tenant_id = tests.tid('a') and role = 'owner' and user_id = tests.uid('a_admin')), 1::bigint, 'D17: the new owner owns it');
select is((select count(*) from admin.audit where action = 'owner_change' and customer_visible), 2::bigint, 'D18: one staff-log row per change, seen by the shop');

select * from finish();
rollback;
