-- A verification that needs a person is kept until a person has looked (migration 20261231998817): the first month goes back after 14 days whatever the state and once, a stuck or submitted verification stays, the staff are told.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('outsider@test.local');
create function pg_temp.sch(p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid('outsider'), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.due() returns text language sql as $$ select coalesce((select string_agg(e ->> 'tenant_id' || ':' || coalesce(e ->> 'client_id', 'none'), ',') from jsonb_array_elements(pg_temp.sch('select public.scheduler_line_reserves_due(50)::text')::jsonb) e where e ->> 'tenant_id' = tests.tid('a')::text), '') $$;
create function pg_temp.told() returns bigint language sql as $$ select count(*) from jsonb_array_elements(admin.computed_alerts('support')) x where x ->> 'id' = md5('kyc_stuck')::uuid::text $$;

-- A. stuck: not before the 14 days, then the money only
insert into telephony.business_clients (tenant_id, client_id, account_type, state, created_by) values (tests.tid('a'), 7401, 'individual', 'in_progress', tests.uid('a_owner'));
insert into telephony.line_reserves (tenant_id, amount_paise, state, ref, due_at) values (tests.tid('a'), 49900, 'held', gen_random_uuid(), app.outbox_now() + interval '13 days');
select is(pg_temp.told(), 0::bigint, 'A1: nobody is stuck: no alert');
update telephony.business_clients set state = 'stuck', reason = 'pan_already_used', updated_at = now() where tenant_id = tests.tid('a');
select is(pg_temp.due(), '', 'A2: a stuck verification is not taken away by the next pass');
update telephony.line_reserves set due_at = app.outbox_now() - interval '1 minute' where tenant_id = tests.tid('a');
select is(pg_temp.due(), tests.tid('a')::text || ':none', 'A3: after the 14 days its money is due, and no client is named to be deleted');
select is(pg_temp.sch(format($q$select (public.scheduler_line_reserve_refund(%L, 'expired') ->> 'refunded')$q$, tests.tid('a'))), 'true', 'A4: the money goes back');
select is(pg_temp.sch(format($q$select (public.scheduler_line_reserve_refund(%L, 'expired') ->> 'refunded')$q$, tests.tid('a'))), 'false', 'A5: once');
select is(pricing.balance_of(tests.tid('a')), 49900::bigint, 'A6: the whole first month');
select is((select state from telephony.business_clients where tenant_id = tests.tid('a')), 'stuck', 'A7: and the verification is kept');
select is(pg_temp.due(), '', 'A8: nothing is due any more');

-- B. the other states after the 14 days
update telephony.business_clients set state = 'submitted' where tenant_id = tests.tid('a');
select is(pg_temp.sch(format($q$select public.scheduler_line_reserve_refund(%L, 'expired')::text$q$, tests.tid('a'))) like 'ERR%', false, 'B1: a submitted one');
select is((select count(*) from telephony.business_clients where tenant_id = tests.tid('a')), 1::bigint, 'B2: is kept');
update telephony.business_clients set state = 'in_progress' where tenant_id = tests.tid('a');
select is(pg_temp.sch(format($q$select public.scheduler_line_reserve_refund(%L, 'expired')::text$q$, tests.tid('a'))) like 'ERR%', false, 'B3: one that was begun and left');
select is((select count(*) from telephony.business_clients where tenant_id = tests.tid('a')), 0::bigint, 'B4: is forgotten, as before');

-- C. the staff are told, without a name
insert into telephony.business_clients (tenant_id, client_id, account_type, state, reason, created_by) values (tests.tid('a'), 7401, 'individual', 'stuck', 'submit_refused', tests.uid('a_owner'));
select is(pg_temp.told(), 1::bigint, 'C1: an alert for support');
select is((select count(*) from jsonb_array_elements(admin.computed_alerts('finance')) x where x ->> 'id' = md5('kyc_stuck')::uuid::text), 0::bigint, 'C2: not for finance');
select is((select x ->> 'kind' from jsonb_array_elements(admin.computed_alerts('owner')) x where x ->> 'id' = md5('kyc_stuck')::uuid::text), 'kyc_pending', 'C3: a kind that every API version knows');
select is((select (x ->> 'detail') like '1 business(es)%client 7401)%' and position((select t.name from public.tenants t where t.id = tests.tid('a')) in x ->> 'detail') = 0 from jsonb_array_elements(admin.computed_alerts('owner')) x where x ->> 'id' = md5('kyc_stuck')::uuid::text), true, 'C4: a count and the client id, no name');
select is(pg_temp.sch($q$select (public.scheduler_staff_notice_due() -> 'kyc_stuck_ids')::text$q$), jsonb_build_array(tests.tid('a'))::text, 'C5: and for the e-mail');
update telephony.business_clients set updated_at = now() - interval '4 days' where tenant_id = tests.tid('a');
select is(pg_temp.sch($q$select (public.scheduler_staff_notice_due() ->> 'kyc_stuck_ids')$q$), '[]', 'C6: for three days');
select is(pg_temp.told(), 1::bigint, 'C7: the console keeps saying it');
select is(tests.scalar_as(tests.uid('a_owner'), $q$select has_function_privilege('anon', 'public.scheduler_line_reserves_due(integer)', 'execute')::text$q$), 'false', 'C8: the grants are as they were');

-- D. the first number is free at the claim only while a month is held; the amounts are what the claim wrote and what left the balance
create function pg_temp.claim(p_number text) returns text language plpgsql as $$
declare v text; b bigint := pricing.balance_of(tests.tid('b'));
begin
  perform tests.as_aal('aal2');
  v := tests.scalar_as(tests.uid('b_owner'), format('select public.number_claim_begin(%L, %L, ''mobile'')::text', tests.tid('b'), p_number));
  return (select charged_paise from ops.number_purchases where id = v::uuid) || ' ' || (b - pricing.balance_of(tests.tid('b')));
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.gone() returns void language sql as $$ update ops.number_purchases set state = 'released' where tenant_id = tests.tid('b') $$;   -- the shop has no number any more
select app.operator_set_number_picker(true, 50);
update pricing.settings set extra_number_paise = 49900;
select is(pg_temp.claim('+919000000071'), 'ERR:SM936', 'D1: never held and no credits: refused, credits needed');
select pricing.credit(tests.tid('b'), 'adjustment', 'test-grant', 300000);
select is(pg_temp.claim('+919000000071'), '49900 49900', 'D2: never held: charged like a normal number');
select pg_temp.gone();
insert into telephony.line_reserves (tenant_id, amount_paise, state, ref) values (tests.tid('b'), 49900, 'held', gen_random_uuid());
select is(pg_temp.claim('+919000000072'), '0 0', 'D3: held: already paid, nothing is taken twice');
select pg_temp.gone();
update telephony.line_reserves set state = 'applied', closed_at = now() where tenant_id = tests.tid('b');
select is(pg_temp.claim('+919000000073'), '49900 49900', 'D4: used up by a number that is gone: the next one is charged');
select pg_temp.gone();
update telephony.line_reserves set state = 'refunded' where tenant_id = tests.tid('b');
select is(pg_temp.claim('+919000000074'), '49900 49900', 'D5: given back meanwhile: charged');
select pg_temp.gone();
update public.tenants set billing_exempt = true where id = tests.tid('b');
select is(pg_temp.claim('+919000000075'), '0 0', 'D6: a billing-exempt shop pays nothing');

-- E. the worker asks also about a refused final submit, last, and an approval closes the alert
create function pg_temp.asked(p_limit int) returns text language sql as $$ select coalesce(string_agg(e ->> 'client_id', ',' order by n), '') from jsonb_array_elements(pg_temp.sch(format('select public.business_client_pending(%s)::text', p_limit))::jsonb) with ordinality x(e, n) $$;
delete from telephony.business_clients where tenant_id in (tests.tid('a'), tests.tid('b'));
insert into telephony.business_clients (tenant_id, client_id, account_type, state, reason, created_by, updated_at) values
  (tests.tid('a'), 7501, 'individual', 'stuck', 'submit_refused', tests.uid('a_owner'), now() - interval '9 days'), (tests.tid('b'), 7502, 'individual', 'submitted', null, tests.uid('b_owner'), now() - interval '1 hour');
select is(pg_temp.asked(50), '7502,7501', 'E1: a refused submit is asked about, after the submitted one though it is older');
select is(pg_temp.asked(1), '7502', 'E2: and never takes its place');
update telephony.business_clients set reason = 'photo_sent' where client_id = 7501;
select is(pg_temp.asked(50), '7502,7501', 'E3: also when its photo was sent');
update telephony.business_clients set reason = 'pan_already_used' where client_id = 7501;
select is(pg_temp.asked(50), '7502', 'E4: not a PAN of another account');
update telephony.business_clients set reason = null where client_id = 7501;
select is(pg_temp.asked(50), '7502', 'E5: nor a stuck one without a reason');
update telephony.business_clients set reason = 'submit_refused', updated_at = now() - interval '61 days' where client_id = 7501;
select is(pg_temp.asked(50), '7502', 'E6: for 60 days, like the others');
update telephony.business_clients set updated_at = now() where client_id = 7501;
select is((select state || ':' || reason from telephony.business_clients where client_id = 7501), 'stuck:submit_refused', 'E7: being asked about changes nothing');
select is(pg_temp.told(), 1::bigint, 'E8: the team is still told');
select pg_temp.sch(format($q$select public.business_client_mark_verified(%L)::text$q$, tests.tid('a')));
select is((select state || ':' || coalesce(reason, 'none') from telephony.business_clients where client_id = 7501), 'verified:none', 'E9: an approval makes it verified');
select is(pg_temp.told(), 0::bigint, 'E10: and closes the alert');
select is(pg_temp.sch($q$select (public.scheduler_staff_notice_due() ->> 'kyc_stuck_ids')$q$), '[]', 'E11: and the e-mail');
select is(pg_temp.asked(50), '7502', 'E12: it is not asked about again');
select is((select has_function_privilege('anon', 'public.business_client_pending(integer)', 'execute')), false, 'E13: the grants are as they were');

select * from finish();
rollback;
