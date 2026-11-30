-- "Do not call me" said on a call is on the do-not-call list (migration 20261231993100): recorded by the phone server only; a contact is suppressed; a number that is no contact is listed by its
-- keyed hash; a clear request can never be removed; an unclear one can be taken off by the Owner after looking.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.open_gate('a');
select app.operator_register_scheduler('x5@test.local');

insert into public.companies (id, tenant_id, name, created_by) values (tests.uid('dnc_co'), tests.tid('a'), 'Buyer', tests.uid('a_owner'));
insert into public.contacts (id, tenant_id, company_id, full_name, phone, phone_consent, created_by)
  values (tests.uid('dnc_c1'), tests.tid('a'), tests.uid('dnc_co'), 'Asha', '+91 90000 00001', 'granted', tests.uid('a_owner'));
insert into public.phone_calls (id, tenant_id, direction, provider, sandbox, purpose, state, language, ai_disclosed, ended_at)
  values (tests.uid('dnc_k1'), tests.tid('a'), 'inbound', 'voicelink', true, 'inbound', 'completed', 'te', true, now()),
         (tests.uid('dnc_k2'), tests.tid('a'), 'inbound', 'voicelink', true, 'inbound', 'completed', 'te', true, now());

create function pg_temp.rec(p_user text, p_call uuid, p_phone text, p_keys jsonb, p_unsure boolean, p_t text default 'a') returns text language plpgsql as $$
begin
  perform tests.as_aal('aal2');
  return tests.scalar_as(tests.uid(p_user), format('select public.phone_do_not_call_record(%L, %L, %L, %L::jsonb, %L)::text', tests.tid(p_t), p_call, p_phone, p_keys, p_unsure));
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.keys(p_hex text) returns jsonb language sql as $$ select jsonb_build_object('version', 1, 'phone', rpad(p_hex, 64, p_hex)) $$;

-- ---- only the phone server -------------------------------------------------------------------------------------------------------------------------
select matches(pg_temp.rec('a_owner', tests.uid('dnc_k1'), '+919000000001', pg_temp.keys('a'), false), '^ERR:', 'A1 not the Owner through this function');
select matches(pg_temp.rec('a_sales', tests.uid('dnc_k1'), '+919000000001', pg_temp.keys('a'), false), '^ERR:', 'A2 nor Sales: a person''s own "no" cannot be written by a member');
select matches(pg_temp.rec('x5', tests.uid('dnc_k1'), '+919000000001', pg_temp.keys('a'), false, 'b'), '^ERR:', 'A3 the call must be that workspace''s');
select matches(pg_temp.rec('x5', tests.uid('dnc_k1'), 'not a number', pg_temp.keys('a'), false), '^ERR:', 'A4 a number is needed');

-- ---- a contact, clearly: suppressed, consent withdrawn, "asked on a call", never removable ---------------------------------------------------------
select is((pg_temp.rec('x5', tests.uid('dnc_k1'), '+919000000001', pg_temp.keys('a'), false)::jsonb) ->> 'contacts', '1', 'B1 the contact with that number is suppressed');
select ok((select c.suppressed_at is not null and c.suppression_reason = 'opted_out' and c.phone_consent = 'withdrawn' from public.contacts c where c.id = tests.uid('dnc_c1')), 'B2 suppressed and consent withdrawn');
select is((select app.dnc_reason_of(e.suppression_reason::text, e.evidence_ref) from public.consent_events e where e.contact_id = tests.uid('dnc_c1') and e.event_type = 'suppressed' order by e.created_at desc limit 1), 'asked_on_call', 'B3 the list says: asked on a call');
select ok(not app.can_contact(tests.uid('dnc_c1'), 'phone'), 'B4 the outbound check refuses this person');
select is((pg_temp.rec('x5', tests.uid('dnc_k1'), '+919000000001', pg_temp.keys('a'), false)::jsonb) ->> 'recorded', 'true', 'B5 a repeat is harmless');

-- ---- a number that is no contact ---------------------------------------------------------------------------------------------------------------------
select is((pg_temp.rec('x5', tests.uid('dnc_k2'), '+919000000077', pg_temp.keys('b'), false)::jsonb) ->> 'listed_by_number', 'true', 'C1 listed by its keyed hash');
select ok((select e.event = 'suppressed' and e.reason = 'opted_out' and e.last4 = '0077' from suppression.key_events e where e.tenant_id = tests.tid('a') and e.key_hmac = rpad('b', 64, 'b') order by e.seq desc limit 1), 'C2 with its last four digits for the list');
select is((select count(*)::int from app.dnc_entries(tests.tid('a'), false) x where x.e_last4 = '0077'), 1, 'C3 the Owner''s do-not-call list shows it');
select isnt(app.dnc_key_reason(tests.tid('a'), rpad('b', 64, 'b')), 'added_by_owner', 'C4 not an entry the Owner may remove');
select matches(pg_temp.rec('x5', tests.uid('dnc_k2'), '+919000000088', null, false), '^ERR:', 'C5 no contact and no key: said loudly, never silently nothing');

-- ---- not sure: on the list, and the Owner may take it off after looking ----------------------------------------------------------------------------
select is((pg_temp.rec('x5', tests.uid('dnc_k2'), '+919000000099', pg_temp.keys('c'), true)::jsonb) ->> 'unsure', 'true', 'D1 recorded as not sure');
select is(app.dnc_key_reason(tests.tid('a'), rpad('c', 64, 'c')), 'added_by_owner', 'D2 the Owner can remove it after looking');
select is((pg_temp.rec('x5', tests.uid('dnc_k2'), '+919000000077', pg_temp.keys('b'), true)::jsonb) ->> 'recorded', 'true', 'D3 an unsure one after a clear one ...');
select isnt(app.dnc_key_reason(tests.tid('a'), rpad('b', 64, 'b')), 'added_by_owner', 'D4 ... never weakens it');

select * from finish();
rollback;
