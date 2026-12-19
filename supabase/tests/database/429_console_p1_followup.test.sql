-- Staff console P1 follow-up (migration 20261231998520): A. the shop's activity log has its own plain sentence for each of the twelve P1 staff words (never the staff member's reason);
-- B. the staff read of a business's billing details for the profile fix (owner or support, under the business access, one read row the shop does not see);
-- C. the outbound line choice never picks a number staff released at VoiceLink. Test numbers only (+91 9000000xxx). Real functions, rolled back.
begin;
select no_plan();
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_owner', 's_support', 's_finance']) n;
select app.operator_register_staff('s_owner@staff.test', 'The Owner', 'owner');
select app.operator_register_staff('s_support@staff.test', 'Sia Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');
select app.operator_register_scheduler('outsider@test.local');

-- a signed-in call (aal2, an authenticator code p_age seconds old); returns the text of the answer or ERR:<state>
create function pg_temp.sc(p_user text, p_age integer, p_sql text) returns text language plpgsql as $$
declare v text;
begin
  perform set_config('request.jwt.claims', json_build_object('sub', tests.uid(p_user), 'role', 'authenticated', 'aal', 'aal2', 'session_id', 'sess-' || p_user || '-0001',
    'amr', json_build_array(json_build_object('method', 'password', 'timestamp', extract(epoch from now())::bigint - 60), json_build_object('method', 'totp', 'timestamp', extract(epoch from now())::bigint - p_age)))::text, true);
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

-- A. the shop's activity sentences ------------------------------------------------------------------------------------------------
create temp table words (action text, sentence text);
insert into words values
  ('staff_pause', 'Stack19 support paused something that was sending too much; you can switch it back on'),
  ('call_hangup', 'Stack19 support ended a live call'),
  ('key_revoke', 'Stack19 support stopped one of your API keys'),
  ('calendar_revoke', 'Stack19 support stopped a calendar link'),
  ('sessions_end', 'Stack19 support signed a person out on every device'),
  ('plan_cancel', 'Stack19 support cancelled your plan at your request; it stops at the end of the paid period'),
  ('deletion_cancel', 'Stack19 support cancelled a deletion request at your request'),
  ('member_remove', 'Stack19 support removed a member from your business at your request'),
  ('owner_change', 'Stack19 support changed the owner of your business after a verified request'),
  ('profile_fix', 'Stack19 support corrected your business details'),
  ('stock_told', 'Stack19 support told you that phone numbers are available again'),
  ('number_release', 'Stack19 support gave back one of your phone numbers; calls to it stop');
insert into admin.audit (staff_id, action, tenant_id, reason_code, reason_text, target_kind, target_id, customer_visible, at)
select tests.uid('s_owner'), w.action, tests.tid('a'), 'customer_asked', 'Ticket 4411 the owner phoned us', 'business', tests.tid('a')::text, true, now() - make_interval(secs => row_number() over (order by w.action))
  from words w;
create temp table feed as
  select x from jsonb_array_elements(pg_temp.sc('a_owner', 10, format($q$select (public.activity_log(%L, 50, null, null, 'support') -> 'items')::text$q$, tests.tid('a')))::jsonb) x;
select is((select count(*) from feed), 12::bigint, 'A1 (setup) the shop sees the twelve staff rows');
select is((select coalesce(string_agg(w.action || ' -> ' || coalesce(f.x ->> 'summary', '(none)'), '; ' order by w.action), '')
             from words w left join feed f on f.x ->> 'action' = w.action
            where f.x is null or f.x ->> 'summary' is distinct from w.sentence), '', 'A2: each word reads its own plain sentence');
select is((select count(*) from feed where x ->> 'summary' like '%made a change%'), 0::bigint, 'A3: none of them reads the generic "made a change"');
select is((select count(*) from feed where x ->> 'summary' like '%4411%'), 0::bigint, 'A4: the staff member''s reason is never in the sentence');
select is((select count(*) from feed where x ->> 'reason' = 'Ticket 4411 the owner phoned us'), 12::bigint, 'A5: it stays in its own reason key, as before');
select is((select count(distinct x ->> 'summary') from feed), 12::bigint, 'A6: twelve different sentences');
select is((select coalesce(string_agg(w, ', ' order by w), '')
             from unnest(array['staff_pause', 'call_hangup', 'key_revoke', 'calendar_revoke', 'sessions_end', 'plan_cancel', 'deletion_cancel', 'member_remove', 'owner_change', 'profile_fix', 'stock_told', 'number_release']) w
            where app.support_action_word(w) <> w), '', 'A7: the words themselves are unchanged');

-- B. the billing details read --------------------------------------------------------------------------------------------------------
insert into public.business_profile (tenant_id, gstin, legal_name, billing_address, billing_city, billing_state_code, billing_pin)
values (tests.tid('a'), '27AAPFU0939F1ZV', 'Lakshmi Silks Pvt Ltd', '12 Brodipet Main Road', 'Guntur', '37', '522002'),
       (tests.tid('b'), null, 'Other Shop Traders', '4 MG Road Market', 'Vijayawada', '37', '520001');
create function pg_temp.bill(p_user text, p_tenant text, p_access uuid) returns text language sql as $$
  select pg_temp.sc(p_user, 10, format($q$select public.admin_business_billing_details(%L, %L)::text$q$, tests.tid(p_tenant), p_access))
$$;
select is(pg_temp.bill('s_support', 'a', gen_random_uuid()), 'ERR:SM944', 'B1: no grant, no billing details');
select is(pg_temp.bill('s_finance', 'a', gen_random_uuid()), 'ERR:42501', 'B2: finance does not (the roles of the profile fix: owner, support)');
select is(pg_temp.bill('a_owner', 'a', gen_random_uuid()), 'ERR:SM941', 'B3: nor the shop itself (not staff)');
create temp table g as select (pg_temp.sc('s_support', 10, format($q$select public.admin_access_open(%L, 'profile', 'customer_asked', 'The owner asked us to fix the invoice address')::text$q$, tests.tid('a')))::jsonb ->> 'access_id')::uuid as id;
select isnt((select id from g), null, 'B4 (setup) support opened a grant with a reason');
create temp table reads_before as select count(*) as n from admin.audit a where a.action = 'read' and a.tenant_id = tests.tid('a') and a.staff_id = tests.uid('s_support');
create temp table r as select pg_temp.bill('s_support', 'a', (select id from g)) as t;
select is((select t::jsonb from r), jsonb_build_object('gstin', '27AAPFU0939F1ZV', 'billing', jsonb_build_object('legal_name', 'Lakshmi Silks Pvt Ltd', 'address', '12 Brodipet Main Road', 'city', 'Guntur',
          'state_code', '37', 'pin', '522002')), 'B5: with the grant, the GSTIN and all five billing fields, exactly the profile fix''s shape');
select is((select position('Other Shop' in t) + position('520001' in t) from r), 0, 'B6: nothing of another business');
select is((select count(*) from admin.audit a where a.action = 'read' and a.tenant_id = tests.tid('a') and a.staff_id = tests.uid('s_support')) - (select n from reads_before), 1::bigint, 'B7: one read row for the look');
select is((select count(*) from admin.audit a where a.action = 'read' and a.tenant_id = tests.tid('a') and a.customer_visible), 0::bigint, 'B8: the shop does not see it');
select pg_temp.bill('s_support', 'a', (select id from g));
select is((select count(*) from admin.audit a where a.action = 'read' and a.tenant_id = tests.tid('a') and a.staff_id = tests.uid('s_support')) - (select n from reads_before), 2::bigint, 'B9: one row per read');
select is(pg_temp.bill('s_support', 'b', (select id from g)), 'ERR:SM944', 'B10: the grant is not good for another business');
select is(pg_temp.bill('s_owner', 'a', (select id from g)), 'ERR:SM944', 'B11: nor for another staff member');
delete from public.business_profile where tenant_id = tests.tid('a');
select is(pg_temp.bill('s_support', 'a', (select id from g))::jsonb, '{"gstin": null, "billing": {"pin": null, "city": null, "address": null, "legal_name": null, "state_code": null}}'::jsonb,
          'B12: a business with no details yet reads as nulls (the same keys)');
update admin.access_grants set created_at = now() - interval '1 hour', expires_at = now() - interval '1 minute' where id = (select id from g);
select is(pg_temp.bill('s_support', 'a', (select id from g)), 'ERR:SM944', 'B13: an expired grant shows nothing');
select is((select p.provolatile::text || ':' || p.prosecdef::text from pg_proc p where p.oid = 'public.admin_business_billing_details(uuid,uuid)'::regprocedure), 'v:true',
          'B14: volatile (it calls staff_check and writes the log row), security definer');
select is(has_function_privilege('anon', 'public.admin_business_billing_details(uuid,uuid)', 'execute'), false, 'B15: never anon');

-- C. the outbound line skips released numbers ---------------------------------------------------------------------------------------
insert into ops.number_purchases (tenant_id, requested_by, number, kind, state, created_at, updated_at) values
  (tests.tid('a'), tests.uid('a_owner'), '+919000000081', 'mobile', 'attached', now() - interval '40 days', now() - interval '40 days'),
  (tests.tid('b'), tests.uid('b_owner'), '+919000000082', 'mobile', 'attached', now() - interval '40 days', now() - interval '40 days'),
  (tests.tid('b'), tests.uid('b_owner'), '+919000000083', 'mobile', 'attached', now() - interval '30 days', now() - interval '30 days');
insert into public.phone_numbers (tenant_id, number, provider, inbound_on, created_at) values
  (tests.tid('a'), '+919000000081', 'voicelink', true, now() - interval '40 days'),
  (tests.tid('b'), '+919000000082', 'voicelink', true, now() - interval '40 days'),
  (tests.tid('b'), '+919000000083', 'voicelink', false, now() - interval '30 days');
create function pg_temp.line(p_tenant text) returns text language sql as $$
  select coalesce(pg_temp.sc('outsider', 10, format($q$select public.phone_line_for_tenant(%L, 'voicelink')::jsonb ->> 'number'$q$, tests.tid(p_tenant))), '(no line)')
$$;
create function pg_temp.rel(p_tenant text, p_number text) returns text language sql as $$
  select pg_temp.sc('s_owner', 10, format($q$select public.admin_number_release(%L, %L, 'customer_asked', 'The owner asked us to give this number back: ticket 8810', %L)::jsonb ->> 'released'$q$,
                                         tests.tid(p_tenant), p_number, right(p_number, 4)))
$$;
select is(pg_temp.line('a'), '+919000000081', 'C1 (setup) the business''s only line places its calls');
select is(pg_temp.line('b'), '+919000000082', 'C2 (setup) with two lines, the one that answers comes first');
select is(pg_temp.rel('a', '+919000000081'), 'true', 'C3 (setup) staff release that number (VoiceLink released it)');
select is(pg_temp.line('a'), '(no line)', 'C4: a business whose only line was released has no line (the existing "no line" refusal), never the released number');
select is(pg_temp.sc('a_owner', 10, format($q$select coalesce(public.phone_line_for_tenant(%L, 'voicelink')::text, 'null')$q$, tests.tid('a'))), 'null', 'C5: the shop''s own read says the same');
-- a held rent alone (unpaid) keeps the number working: it is still chosen
insert into pricing.number_rent (phone_number_id, tenant_id, price_paise, paid_until, status, held_at)
select n.id, n.tenant_id, 29900, now() - interval '1 day', 'held', now() from public.phone_numbers n where n.number = '+919000000083';
select is(pg_temp.rel('b', '+919000000082'), 'true', 'C6 (setup) staff release the answering line of the second business');
select is(pg_temp.line('b'), '+919000000083', 'C7: the other, usable line places its calls (a held rent alone does not stop a number)');
select is((select count(*) from public.phone_numbers where number in ('+919000000081', '+919000000082')), 2::bigint, 'C8: nothing is deleted: the released lines stay as rows');

select * from finish();
rollback;
