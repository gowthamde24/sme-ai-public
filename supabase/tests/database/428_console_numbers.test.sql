-- Staff console numbers (migration 20261231998510): "tell them now" (the owners' addresses only for a business whose stock alert is on; the tick cleared as the worker clears it) and releasing one
-- number after VoiceLink released it (owner, last 4 digits, fresh code, 20-character reason, refused for a line with calls in the last 14 days unless RELEASE-ACTIVE; no refund; the rent pass never
-- charges it again). Test numbers only (+91 9000000xxx). Real functions, rolled back.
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
-- the same, but the refusal's closed detail word (recent_calls, not_attached) instead of the state
create function pg_temp.why(p_user text, p_sql text) returns text language plpgsql as $$
declare v text; d text;
begin
  perform set_config('request.jwt.claims', json_build_object('sub', tests.uid(p_user), 'role', 'authenticated', 'aal', 'aal2', 'session_id', 'sess-' || p_user || '-0001',
    'amr', json_build_array(json_build_object('method', 'totp', 'timestamp', extract(epoch from now())::bigint - 10)))::text, true);
  perform set_config('request.jwt.claim.sub', tests.uid(p_user)::text, true);
  perform set_config('role', 'authenticated', true);
  execute p_sql into v;
  reset role;
  return 'ok';
exception when others then
  get stacked diagnostics d = pg_exception_detail;
  reset role;
  return sqlstate || ':' || coalesce(d, '-');
end $$;
create function pg_temp.rel(p_user text, p_tenant text, p_number text, p_confirm text, p_text text default 'The owner asked us to give this number back: ticket 8810',
                            p_force text default null, p_dry boolean default false, p_age integer default 10) returns text language sql as $$
  select pg_temp.sc(p_user, p_age, format($q$select public.admin_number_release(%L, %L, 'customer_asked', %L, %L, %L, %L)::text$q$, tests.tid(p_tenant), p_number, p_text, p_confirm, p_force, p_dry))
$$;

-- A. "tell them now" ---------------------------------------------------------------------------------------------------------------
select is(pg_temp.sc('s_finance', 10, format($q$select public.admin_stock_alert_owners(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'A1: finance may not');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_stock_alert_owners(%L)::text$q$, tests.tid('a'))), 'ERR:23503', 'A2: no addresses for a business that is not waiting');
insert into admin.number_stock_alerts (tenant_id, kind, enabled, set_by) values (tests.tid('a'), 'mobile', true, tests.uid('a_owner')), (tests.tid('b'), 'mobile', true, tests.uid('b_owner'));
update auth.users set email_confirmed_at = null where id = tests.uid('dual');
create temp table owners_read as select pg_temp.sc('s_support', 10, format($q$select public.admin_stock_alert_owners(%L)::text$q$, tests.tid('a'))) as t;
select is((select t::jsonb ->> 'tenant_name' from owners_read), 'Tenant A', 'A3: the business''s name');
select is((select array_agg(x order by x collate "C") from owners_read, jsonb_array_elements_text(t::jsonb -> 'emails') x), array['a_owner2@test.local', 'a_owner@test.local'], 'A4: its Owners'' confirmed addresses only (not an unconfirmed one, not an admin)');
select is((select count(*) from admin.audit where action = 'read' and tenant_id = tests.tid('a') and not customer_visible and staff_id = tests.uid('s_support')), 1::bigint, 'A5: the look is in the staff log (not shown to the shop)');
select is((select enabled from admin.number_stock_alerts where tenant_id = tests.tid('a')), true, 'A6: reading changes nothing');
select is(pg_temp.sc('a_owner', 10, format($q$select public.admin_stock_alert_told(%L, 'other', 'Stock is back on the portal')::text$q$, tests.tid('a'))), 'ERR:SM941', 'A7: never the shop itself');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_stock_alert_told(%L, 'other', 'x')::text$q$, tests.tid('a'))), 'ERR:SM946', 'A8: a reason');
select is((pg_temp.sc('s_support', 10, format($q$select public.admin_stock_alert_told(%L, 'other', 'Stock is back on the portal')::text$q$, tests.tid('a')))::jsonb ->> 'done'), 'true', 'A9: support clears the tick');
select is(app.operator_register_scheduler('outsider@test.local'), tests.uid('outsider'), 'A10 (setup) the worker account is registered');
select pg_temp.sc('outsider', 10, format($q$select public.scheduler_number_stock_alert_done(%L, 'mobile')::text$q$, tests.tid('b')));
select is((select enabled::text || ':' || (told_at is not null)::text from admin.number_stock_alerts where tenant_id = tests.tid('a')),
          (select enabled::text || ':' || (told_at is not null)::text from admin.number_stock_alerts where tenant_id = tests.tid('b')), 'A11: the same row as the worker''s own "done"');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_stock_alert_told(%L, 'other', 'Stock is back on the portal')::text$q$, tests.tid('a'))), 'ERR:23503', 'A12: told once');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_stock_alert_owners(%L)::text$q$, tests.tid('a'))), 'ERR:23503', 'A13: and its addresses are no longer given');
select is((select count(*) from admin.audit where action = 'stock_told' and customer_visible and tenant_id = tests.tid('a')), 1::bigint, 'A14: one staff-log row the shop sees');
select is(app.support_action_word('stock_told') || ':' || app.support_action_word('number_release') || ':' || app.support_action_word('plan_cancel') || ':' || app.support_action_word('dnc_add'),
          'stock_told:number_release:plan_cancel:dnc_add', 'A15: the shop''s activity log names them (and keeps the other words)');

-- A2. which businesses wait (the platform Numbers page): owner, support and finance, no grant, no e-mail, no phone number, newest asked first
select is(pg_temp.sc('a_owner', 10, $q$select public.admin_stock_waiting()::text$q$), 'ERR:SM941', 'W1: never the shop itself');
update admin.number_stock_alerts set enabled = true, told_at = null, set_at = now() - interval '2 days' where tenant_id = tests.tid('a');
update admin.number_stock_alerts set enabled = true, told_at = null, set_at = now() - interval '1 day' where tenant_id = tests.tid('b');
create temp table waiting as select pg_temp.sc('s_finance', 10, $q$select public.admin_stock_waiting()::text$q$) as t;
select is((select array(select x ->> 'business_name' from jsonb_array_elements(t::jsonb -> 'items') x) from waiting), array['Tenant B', 'Tenant A'], 'W2: finance sees who waits, newest asked first');
select is((select array(select distinct k from jsonb_array_elements(t::jsonb -> 'items') x, jsonb_object_keys(x) k order by 1) from waiting), array['asked_at', 'business_name', 'tenant_id'], 'W3: only the business, its id and when it asked');
select is((select position('@' in t) + position('+91' in t) from waiting), 0, 'W4: no e-mail address, no phone number');
update admin.number_stock_alerts set enabled = false where tenant_id = tests.tid('b');
update public.tenants set archived_at = now() where id = tests.tid('a');
select is((pg_temp.sc('s_support', 10, $q$select public.admin_stock_waiting()::text$q$))::jsonb -> 'items', '[]'::jsonb, 'W5: a tick that is off, or an archived business, is not listed');
update public.tenants set archived_at = null where id = tests.tid('a');
select is((select count(*) from admin.audit where staff_id = tests.uid('s_finance')), 0::bigint, 'W6: the polling page writes no log row');

-- B. release one number --------------------------------------------------------------------------------------------------------
insert into ops.number_purchases (id, tenant_id, requested_by, number, kind, state, created_at, updated_at) values
  ('41111111-1111-1111-1111-111111111111', tests.tid('a'), tests.uid('a_owner'), '+919000000071', 'mobile', 'attached', now() - interval '40 days', now() - interval '40 days'),
  ('42222222-2222-2222-2222-222222222222', tests.tid('a'), tests.uid('a_owner'), '+919000000072', 'mobile', 'attached', now() - interval '40 days', now() - interval '40 days'),
  ('43333333-3333-3333-3333-333333333333', tests.tid('a'), tests.uid('a_owner'), '+919000000073', 'mobile', 'mapped', now() - interval '1 hour', now() - interval '1 hour'),
  ('44444444-4444-4444-4444-444444444444', tests.tid('b'), tests.uid('b_owner'), '+919000000074', 'mobile', 'attached', now() - interval '40 days', now() - interval '40 days');
insert into public.phone_numbers (id, tenant_id, number, provider, inbound_on) values
  ('51111111-1111-1111-1111-111111111111', tests.tid('a'), '+919000000071', 'voicelink', true),
  ('52222222-2222-2222-2222-222222222222', tests.tid('a'), '+919000000072', 'voicelink', true),
  ('54444444-4444-4444-4444-444444444444', tests.tid('b'), '+919000000074', 'voicelink', true);
insert into pricing.number_rent (phone_number_id, tenant_id, price_paise, paid_until) values ('51111111-1111-1111-1111-111111111111', tests.tid('a'), 29900, now() + interval '20 days');
insert into public.phone_calls (id, tenant_id, direction, provider, state, line_id, answered_at, ended_at, duration_s, created_at)
values (gen_random_uuid(), tests.tid('a'), 'inbound', 'voicelink', 'completed', '52222222-2222-2222-2222-222222222222', now() - interval '2 days', now() - interval '2 days', 40, now() - interval '2 days'),
       (gen_random_uuid(), tests.tid('a'), 'inbound', 'voicelink', 'completed', '51111111-1111-1111-1111-111111111111', now() - interval '30 days', now() - interval '30 days', 40, now() - interval '30 days');
create temp table money_before as select pricing.balance_of(tests.tid('a')) as b;

select is(pg_temp.rel('s_support', 'a', '+919000000071', '0071'), 'ERR:42501', 'B1: support may not');
select is(pg_temp.rel('s_finance', 'a', '+919000000071', '0071'), 'ERR:42501', 'B2: nor finance');
select is(pg_temp.rel('s_owner', 'a', '+919000000071', '+919000000071'), 'ERR:SM901', 'B3: the confirmation is the last 4 digits');
select is(pg_temp.rel('s_owner', 'a', '+919000000071', '0071', 'owner asked'), 'ERR:SM946', 'B4: a reason of 20 characters or more');
select is(pg_temp.rel('s_owner', 'a', '+919000000071', '0071', p_age => 600), 'ERR:SM948', 'B5: a fresh code');
select is(pg_temp.why('s_owner', format($q$select public.admin_number_release(%L, '+919000000074', 'customer_asked', 'The owner asked us to give this number back: ticket 8810', '0074')::text$q$, tests.tid('a'))),
          '22023:not_attached', 'B6: never another business''s number');
select is(pg_temp.why('s_owner', format($q$select public.admin_number_release(%L, '+919000000073', 'customer_asked', 'The owner asked us to give this number back: ticket 8810', '0073')::text$q$, tests.tid('a'))),
          '22023:not_attached', 'B7: only an attached number (one still being set up is the finisher''s)');
select is(pg_temp.why('s_owner', format($q$select public.admin_number_release(%L, '+919000000072', 'customer_asked', 'The owner asked us to give this number back: ticket 8810', '0072', null, true)::text$q$, tests.tid('a'))),
          '22023:recent_calls', 'B8: a line with a call in the last 14 days is refused');
select is(pg_temp.rel('s_owner', 'a', '+919000000072', '0072', p_force => 'release-active', p_dry => true), 'ERR:22023', 'B9: unless the exact word RELEASE-ACTIVE');
select is((pg_temp.rel('s_owner', 'a', '+919000000072', '0072', p_force => 'RELEASE-ACTIVE', p_dry => true))::jsonb ->> 'recent_calls', 'true', 'B10: with it, the check passes');
select is((pg_temp.rel('s_owner', 'a', '+919000000071', '0071', p_dry => true))::jsonb ->> 'dry_run', 'true', 'B11: the dry run (the API asks before VoiceLink) passes');
select is((select inbound_on::text || ':' || (select state from ops.number_purchases where number = '+919000000071') || ':' || (select status from pricing.number_rent where phone_number_id = n.id)
             from public.phone_numbers n where n.number = '+919000000071'), 'true:attached:active', 'B12: and writes nothing');
select is((select count(*) from admin.audit where action = 'number_release'), 0::bigint, 'B13: no log row for a check');
-- VoiceLink released it: the API now closes it here
select is((pg_temp.rel('s_owner', 'a', '+919000000071', '0071'))::jsonb ->> 'refunded_paise', '0', 'B14: released, nothing refunded');
select is((select inbound_on from public.phone_numbers where number = '+919000000071'), false, 'B15: the line is closed');
select is((select status || ':' || renew::text || ':' || (held_at is not null)::text from pricing.number_rent where phone_number_id = '51111111-1111-1111-1111-111111111111'), 'held:false:true', 'B16: the rent is held and never renews');
select is((select state || ':' || reason from ops.number_purchases where number = '+919000000071'), 'released:staff_released', 'B17: the purchase is released by staff');
select is((select count(*) from public.audit_events where tenant_id = tests.tid('a') and action = 'number.released' and new_values ->> 'reason' = 'staff_released'), 1::bigint, 'B18: the shop''s own trail has it');
select is((select count(*) from admin.audit where action = 'number_release' and customer_visible and tenant_id = tests.tid('a')), 1::bigint, 'B19: one staff-log row the shop sees');
select is((select reason_text like 'Released the number ending 0071 %' from admin.audit where action = 'number_release'), true, 'B20: it names only the last four digits');
select is(pg_temp.rel('s_owner', 'a', '+919000000071', '0071'), 'ERR:22023', 'B21: not twice');
select is((pg_temp.rel('s_owner', 'a', '+919000000072', '0072', p_force => 'RELEASE-ACTIVE'))::jsonb ->> 'released', 'true', 'B22: a line in use, with RELEASE-ACTIVE');
select is((select status || ':' || renew::text from pricing.number_rent where phone_number_id = '52222222-2222-2222-2222-222222222222'), 'held:false', 'B23: a number with no rent row gets a held one (the rent pass never seeds and charges it)');
select is(pricing.balance_of(tests.tid('a')), (select b from money_before), 'B24: no money moved');
-- the monthly rent pass never charges a released number again
update ops.line_settings set number_rent_enabled = true;
update pricing.number_rent set paid_until = now() - interval '1 minute' where phone_number_id in ('51111111-1111-1111-1111-111111111111', '52222222-2222-2222-2222-222222222222');
select pg_temp.sc('outsider', 10, $q$select public.number_rent_renew(50)::text$q$);
select is((select string_agg(status, ',' order by phone_number_id) from pricing.number_rent where phone_number_id in ('51111111-1111-1111-1111-111111111111', '52222222-2222-2222-2222-222222222222')), 'held,held', 'B25: the rent pass leaves them held');
select is(pricing.balance_of(tests.tid('a')), (select b from money_before), 'B26: and takes no money for them');

select * from finish();
rollback;
