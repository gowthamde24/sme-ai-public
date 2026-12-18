-- Staff console do-not-call add (migration 20261231998420): a complaint to Stack19, add only, the same ledger rows as suppress_contact, never removable by the shop. Real functions, rolled back.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_owner', 's_support', 's_finance']) n;
select app.operator_register_staff('s_owner@staff.test', 'Gowtham R', 'owner');
select app.operator_register_staff('s_support@staff.test', 'Anu Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');

create function pg_temp.try(p_sql text) returns text language plpgsql as $$ begin execute p_sql; return 'ok'; exception when others then return sqlstate; end $$;
-- a staff call with a fresh authenticator code (p_age seconds old); returns the text of the answer or ERR:<state>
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
create function pg_temp.h(p text) returns text language sql immutable as $$ select md5(p) || md5(p || 'x') $$;
create function pg_temp.keys(p_label text) returns text language sql as $$ select jsonb_build_object('version', 1, 'phone', pg_temp.h(p_label))::text $$;
create function pg_temp.add(p_user text, p_phone text, p_label text, p_word text default 'DO-NOT-CALL', p_text text default 'The person complained to Stack19 about calls') returns text language sql as $$
  select pg_temp.sc(p_user, 10, format($q$select public.admin_do_not_call_add(%L, %L, %L::jsonb, 'support_ticket', %L, %L)::text$q$, tests.tid('a'), p_phone, pg_temp.keys(p_label), p_text, p_word))
$$;
insert into public.contacts (id, tenant_id, company_id, full_name, phone) values
  (tests.rid('k1'), tests.tid('a'), tests.rid('a_company'), 'Contact one', '+00 90000 20001'),
  (tests.rid('k2'), tests.tid('a'), tests.rid('a_company'), 'Contact two', '+00 90000 20002'),
  (tests.rid('k3'), tests.tid('a'), tests.rid('a_company'), 'Contact three', '+00 90000 20003');
update public.contacts set whatsapp_consent = 'granted', phone_consent = 'granted' where id in (tests.rid('k1'), tests.rid('k2'), tests.rid('k3'));

-- A. who may, the word, the reason
select is(pg_temp.add('s_finance', '+00 90000 20001', 'k1'), 'ERR:42501', 'A1: finance may not');
select is(pg_temp.add('a_owner', '+00 90000 20001', 'k1'), 'ERR:SM941', 'A2: a shop owner uses the shop''s own list, not this');
select is(pg_temp.add('s_support', '+00 90000 20001', 'k1', 'dnc'), 'ERR:SM901', 'A3: the word DO-NOT-CALL');
select is(pg_temp.add('s_support', '+00 90000 20001', 'k1', 'DO-NOT-CALL', 'x'), 'ERR:SM946', 'A4: a reason');
select is((select suppressed_at is null from public.contacts where id = tests.rid('k1')), true, 'A5: nothing changed on a refusal');
select is(has_function_privilege('authenticated', 'app.suppress_contact_as_staff(uuid, uuid, public.suppression_reason, public.evidence_type, text, uuid)', 'execute'), false, 'A6: the internal function is closed to every client role');

-- B. a number that is a contact: the contact is suppressed as a complaint to Stack19, and the shop cannot take it off
select is((pg_temp.add('s_support', '+00 90000 20001', 'k1')::jsonb ->> 'reason'), 'stack19_complaint', 'B1: support adds it; the shop sees "added after a complaint to Stack19"');
select is((select suppression_reason::text || ':' || (suppressed_at is not null)::text || ':' || whatsapp_consent::text || ':' || phone_consent::text from public.contacts where id = tests.rid('k1')),
          'complained:true:withdrawn:withdrawn', 'B2: suppressed, every granted channel withdrawn');
select is((select count(*) from public.consent_events where contact_id = tests.rid('k1') and event_type = 'suppressed' and evidence_ref = 'dnc:stack19_complaint' and recorded_by = tests.uid('s_support')), 1::bigint, 'B3: one ledger row, by the staff member');
select is(pg_temp.sc('a_owner', 10, format($q$select public.do_not_call_remove(%L, %L)::text$q$, tests.tid('a'), tests.rid('k1'))), 'ERR:SM986', 'B4: the shop cannot remove it (not_removable)');
select is((select count(*) from admin.audit where action = 'dnc_add' and customer_visible and tenant_id = tests.tid('a')), 1::bigint, 'B5: one staff-log row, seen by the shop');
select is((select reason_text like 'Added a number ending 001 %' from admin.audit where action = 'dnc_add'), true, 'B6: the row names only the last three digits');

-- C. the internal function writes exactly what public.suppress_contact writes for the same input
select pg_temp.sc('a_owner', 10, format($q$select public.suppress_contact(%L, %L, 'complained', 'other', 'dnc:stack19_complaint')::text$q$, tests.tid('a'), tests.rid('k2')));
select app.suppress_contact_as_staff(tests.tid('a'), tests.rid('k3'), 'complained', 'other', 'dnc:stack19_complaint', tests.uid('s_support'));
select is((select array[suppression_reason::text, email_consent::text, whatsapp_consent::text, phone_consent::text, (suppressed_at is not null)::text] from public.contacts where id = tests.rid('k3')),
          (select array[suppression_reason::text, email_consent::text, whatsapp_consent::text, phone_consent::text, (suppressed_at is not null)::text] from public.contacts where id = tests.rid('k2')),
          'C1: the same contact columns');
select is((select array_agg(event_type::text || '/' || coalesce(channel::text, '-') || '/' || coalesce(suppression_reason::text, '-') || '/' || coalesce(evidence_type::text, '-') || '/' || coalesce(evidence_ref, '-') order by event_type, channel) from public.consent_events where contact_id = tests.rid('k3')),
          (select array_agg(event_type::text || '/' || coalesce(channel::text, '-') || '/' || coalesce(suppression_reason::text, '-') || '/' || coalesce(evidence_type::text, '-') || '/' || coalesce(evidence_ref, '-') order by event_type, channel) from public.consent_events where contact_id = tests.rid('k2')),
          'C2: the same ledger rows');
select is((select array_agg(distinct recorded_by) from public.consent_events where contact_id = tests.rid('k3')), array[tests.uid('s_support')], 'C3: recorded by the staff member');
select throws_ok(format($q$select app.suppress_contact_as_staff(%L, %L, 'complained', 'other', 'dnc:stack19_complaint', %L)$q$, tests.tid('a'), tests.rid('k3'), tests.uid('a_owner')), '42501', null, 'C4: only for an active staff member');

-- D. a number that is not a contact: kept as its key, the same closed word, idempotent, not removable
select is((pg_temp.add('s_support', '+00 90000 29999', 'n1')::jsonb ->> 'reason'), 'stack19_complaint', 'D1: a number with no contact');
select is(pg_temp.add('s_owner', '+00 90000 29999', 'n1') is not null, true, 'D2: added again (the same entry)');
select is((select count(*) from suppression.key_events where tenant_id = tests.tid('a') and key_hmac = pg_temp.h('n1') and event = 'suppressed'), 1::bigint, 'D3: one key event only');
select is((select reason || ':' || last4 from suppression.key_events where tenant_id = tests.tid('a') and key_hmac = pg_temp.h('n1')), 'complained:9999', 'D4: a complaint, last four digits only');
select is(pg_temp.sc('a_owner', 10, format($q$select public.do_not_call_remove(%L, %L)::text$q$, tests.tid('a'), (select id from suppression.key_events where tenant_id = tests.tid('a') and key_hmac = pg_temp.h('n1')))), 'ERR:SM986', 'D5: the shop cannot remove it');
select is(app.dnc_key_reason(tests.tid('a'), pg_temp.h('unknown')), 'added_by_owner', 'D6: the old words are unchanged for other keys');
select is(app.dnc_reason_of('manual', null), 'added_by_owner', 'D7: the owner''s own add keeps its word');

select * from finish();
rollback;
