-- The lead page's permission to contact, and "Test it" counting only its own press (migration 20261231998610).
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();

create function pg_temp.consent(p_user text, p_tenant text, p_lead uuid) returns jsonb language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), format('select public.lead_consent_read(%L, %L)::text', tests.tid(p_tenant), p_lead))::jsonb;
exception when others then return to_jsonb('ERR:' || sqlstate);
end $$;

-- a lead of business A whose person ticked a Facebook form box that names a call
create temp table t_lead on commit drop as
select l.id lead_id, l.contact_id from public.leads l where l.tenant_id = tests.tid('a') order by l.created_at limit 1;
grant select on t_lead to authenticated;
update public.contacts set phone_consent = 'granted', whatsapp_consent = 'granted' where id = (select contact_id from t_lead);
insert into public.consent_events (tenant_id, contact_id, event_type, channel, basis, evidence_type, evidence_ref)
select tests.tid('a'), contact_id, 'granted', 'phone', 'explicit_consent', 'web_form', 'meta_form:111-222' from t_lead;
insert into public.lead_consent_evidence (tenant_id, lead_id, contact_id, source_tag, form_id, leadgen_id, disclaimer_text, ticked, ticked_box_text)
select tests.tid('a'), lead_id, contact_id, 'meta_lead_ads', '111', '222', 'Contact consent. Yes, call me about my enquiry.', true, 'Yes, call me about my enquiry.' from t_lead;

select is((pg_temp.consent('a_owner', 'a', (select lead_id from t_lead))) - 'changed_at',
          '{"phone": "granted", "whatsapp": "granted", "via": "facebook_form", "words": "Yes, call me about my enquiry."}'::jsonb, 'A1 the Owner reads how and the exact words');
select ok((pg_temp.consent('a_owner', 'a', (select lead_id from t_lead))) ->> 'changed_at' is not null, 'A2 and when');
select is((pg_temp.consent('a_sales', 'a', (select lead_id from t_lead))) ->> 'words', 'Yes, call me about my enquiry.', 'A3 Sales too');
select ok((pg_temp.consent('b_owner', 'a', (select lead_id from t_lead))) is null or (pg_temp.consent('b_owner', 'a', (select lead_id from t_lead)))::text like '"ERR:%', 'A4 another business reads nothing');
select is(pg_temp.consent('a_owner', 'a', gen_random_uuid()), null, 'A5 a lead that is not there: null');
select ok(not has_function_privilege('anon', 'public.lead_consent_read(uuid, uuid)', 'execute'), 'A6 nobody without a login');

-- withdrawn: the words are no longer shown
update public.contacts set phone_consent = 'withdrawn', whatsapp_consent = 'withdrawn' where id = (select contact_id from t_lead);
select is((pg_temp.consent('a_owner', 'a', (select lead_id from t_lead))) ->> 'words', null, 'B1 after a withdrawal the words are not shown as a yes');
select is((pg_temp.consent('a_owner', 'a', (select lead_id from t_lead))) ->> 'phone', 'withdrawn', 'B2 and the state says so');

-- erased: unknown and nothing else
insert into public.erasure_requests (id, tenant_id, scope, status, requested_by, execute_after) values (tests.rid('lcr_erase'), tests.tid('a'), 'tenant', 'executing', tests.uid('a_owner'), now());
select set_config('app.erasure_request', tests.rid('lcr_erase')::text, true);
update public.contacts set erased_at = now() where id = (select contact_id from t_lead);
select set_config('app.erasure_request', '', true);
select is(pg_temp.consent('a_owner', 'a', (select lead_id from t_lead)), '{"phone": "unknown", "whatsapp": "unknown", "changed_at": null, "via": null, "words": null}'::jsonb, 'C1 an erased person: unknown only');

-- the counter of one press
select ok(has_function_privilege('authenticated', 'public.meta_leads_fetch_outcome_since(uuid, timestamptz)', 'execute') and not has_function_privilege('anon', 'public.meta_leads_fetch_outcome_since(uuid, timestamptz)', 'execute'), 'D1 the press counter: signed in only');
select ok(not has_function_privilege('authenticated', 'app.meta_leads_fetch_counts(uuid, timestamptz, timestamptz)', 'execute'), 'D2 its helper is not callable');

select * from finish();
rollback;
