-- Connect with Facebook, receiving (migration 20261231994500; docs/contracts/meta-lead-ads.md pieces 2 and 6): a lead is routed by its Page to the one business that holds it; kept once; claimed only while
-- that business is connected; written only into that business, only under its own Meta id; retried and at last failed; a late one starts no call or message. All of it is the worker account's.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.open_gate('a');
select tests.open_gate('b');
select app.operator_register_scheduler('Outsider@test.local');
create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '' as $b$ select now() $b$;

create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.w(p_sql text) returns text language sql as $$ select pg_temp.val('outsider', p_sql) $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select encode(sha256(convert_to(p, 'UTF8')), 'hex') $$;
create function pg_temp.connect(p_t text, p_member text, p_page text) returns text language plpgsql as $$
declare v_n uuid;
begin
  v_n := (pg_temp.val(p_member, format($q$select public.meta_leads_connect_start(%L)::text$q$, tests.tid(p_t)))::jsonb ->> 'nonce')::uuid;
  perform pg_temp.w(format($q$select public.scheduler_meta_leads_state_use(%L, %L, %L)::text$q$, v_n, tests.tid(p_t), tests.uid(p_member)));
  perform pg_temp.w(format($q$select public.scheduler_meta_leads_authorized(%L, %L, %L, %L)::text$q$, tests.tid(p_t), tests.uid(p_member), pg_temp.h('fb-' || p_t), v_n));
  return pg_temp.w(format($q$select public.scheduler_meta_leads_claim_page(%L, %L, %L, 'Invented Page') ->> 'result'$q$, tests.tid(p_t), tests.uid(p_member), p_page));
end $$;
create function pg_temp.receive(p_items jsonb) returns jsonb language sql as $$ select pg_temp.w(format($q$select public.scheduler_meta_leads_receive(%L::jsonb)::text$q$, p_items::text))::jsonb $$;
create function pg_temp.claim(p_limit int default 20) returns jsonb language sql as $$ select pg_temp.w(format($q$select public.scheduler_meta_leads_claim(%s)::text$q$, p_limit))::jsonb $$;
create function pg_temp.item(p_lead text) returns integrations.meta_lead_inbox language sql as $$ select i from integrations.meta_lead_inbox i where i.leadgen_id = p_lead $$;
create function pg_temp.apply(p_lead text, p_row jsonb) returns jsonb language sql as $$
  select pg_temp.w(format($q$select public.scheduler_meta_leads_apply(%L, %L::jsonb)::text$q$, (pg_temp.item(p_lead)).id, p_row::text))::jsonb $$;
create function pg_temp.row(p_name text, p_phone text) returns jsonb language sql immutable as $$
  select jsonb_build_object('name', p_name, 'phone', p_phone, 'consent', jsonb_build_object('form_id', '77', 'ticked', true, 'disclaimer', 'You may call me about my enquiry.', 'box_text', 'You may call me about my enquiry.')) $$;
create function pg_temp.people(p_t text) returns text language sql as $$ select coalesce(string_agg(full_name, ',' order by full_name), '') from public.contacts where tenant_id = tests.tid(p_t) and full_name like 'Fb %' $$;

select is(pg_temp.connect('a', 'a_owner', '100'), 'claimed', 'A1 (setup) business A holds Page 100');
select is(pg_temp.connect('b', 'b_owner', '200'), 'claimed', 'A2 (setup) business B holds Page 200');

-- A. stored by Page, once, only for a Page somebody holds
select is(pg_temp.receive('[{"page_id": "100", "leadgen_id": "9001", "form_id": "77"}, {"page_id": "200", "leadgen_id": "9002"}, {"page_id": "999", "leadgen_id": "9003"}, {"page_id": "100", "leadgen_id": "9001"}, {"page_id": "x", "leadgen_id": "9004"}, 7]'::jsonb),
  '{"leads": 3, "stored": 2, "already": 0, "unrouted": 1}'::jsonb, 'A3 three leads: two stored, one for a Page nobody holds; the repeat and the junk are not counted');
select is((select string_agg(leadgen_id || ':' || (tenant_id = tests.tid('a'))::text, ',' order by leadgen_id) from integrations.meta_lead_inbox), '9001:true,9002:false', 'A4 each to the business that holds its Page');
select is(pg_temp.receive('[{"page_id": "100", "leadgen_id": "9001"}]'::jsonb) ->> 'already', '1', 'A5 the same lead again is not stored twice');
select is((select pg_temp.receive(jsonb_agg(jsonb_build_object('page_id', '100', 'leadgen_id', (500000 + n)::text))) ->> 'stored' from generate_series(1, 1000) n), '1000', 'A6 a thousand in one call are all kept');
select is(pg_temp.w($q$select public.scheduler_meta_leads_receive('[]'::jsonb)::text$q$), 'ERR:22023', 'A7 an empty list is invalid');
select is(pg_temp.w($q$select public.scheduler_meta_leads_receive((select jsonb_agg(jsonb_build_object('page_id', '100', 'leadgen_id', n::text)) from generate_series(1, 1001) n))::text$q$), 'ERR:22023', 'A8 more than a thousand in one call is invalid (the API sends parts)');
delete from integrations.meta_lead_inbox where leadgen_id::bigint between 500000 and 501001;

-- B. only the worker account
select is(pg_temp.val('a_owner', $q$select public.scheduler_meta_leads_receive('[{"page_id": "100", "leadgen_id": "1"}]'::jsonb)::text$q$), 'ERR:42501', 'B1 an Owner cannot put leads in');
select is(pg_temp.val('a_owner', $q$select public.scheduler_meta_leads_claim(20)::text$q$), 'ERR:42501', 'B2 nor take them');
select is(pg_temp.val('a_owner', format($q$select public.scheduler_meta_leads_apply(%L, '{"name": "x"}'::jsonb)::text$q$, (pg_temp.item('9001')).id)), 'ERR:42501', 'B3 nor store one');
select is(pg_temp.val('a_owner', format($q$select public.scheduler_meta_leads_fail(%L, 'refused', true)::text$q$, (pg_temp.item('9001')).id)), 'ERR:42501', 'B4 nor drop one');
select is(pg_temp.val('a_owner', format($q$select public.scheduler_meta_leads_defer(%L, 'rate', 60)::text$q$, (pg_temp.item('9001')).id)), 'ERR:42501', 'B5 nor hold one');

-- C. claimed only while connected and on; held for five minutes
update integrations.meta_lead_connections set status = 'needs_attention', problem = 'token' where tenant_id = tests.tid('b');
update public.lead_sources set status = 'paused' where tenant_id = tests.tid('a') and kind = 'meta_lead_ads';
select is(pg_temp.claim(), '[]'::jsonb, 'C1 nothing while one needs attention and the other is paused');
update public.lead_sources set status = 'active' where tenant_id = tests.tid('a') and kind = 'meta_lead_ads';
select is((select string_agg(x ->> 'leadgen_id', ',') from jsonb_array_elements(pg_temp.claim()) x), '9001', 'C2 only the connected one');
select is(pg_temp.claim(), '[]'::jsonb, 'C3 held: not claimed twice');

-- D. stored only into the holder, only under its own id; consent as for any arrival
select is(pg_temp.apply('9001', pg_temp.row('Fb Asha', '+919822240001') || '{"external_id": "424242"}'::jsonb) ->> 'status', 'received', 'D1 stored');
select is(pg_temp.people('a') || '|' || pg_temp.people('b'), 'Fb Asha|', 'D2 into business A and nowhere else');
select is((select count(*)::int from integrations.lead_items where tenant_id = tests.tid('a') and source_tag = 'meta_lead_ads' and external_id = '9001'), 1, 'D3 under the announced id, whatever the row said');
select is((select phone_consent::text || '/' || whatsapp_consent::text from public.contacts where tenant_id = tests.tid('a') and full_name = 'Fb Asha'), 'granted/granted', 'D4 the consent of the ticked words, applied with the arrival');
select is((pg_temp.item('9001')).status, 'done', 'D5 done');
select is(pg_temp.apply('9001', pg_temp.row('Fb Asha', '+919822240001')) ->> 'status', 'gone', 'D6 a finished one is not stored again');
select is((select count(*)::int from public.lead_source_activity a join integrations.meta_lead_connections c on c.tenant_id = a.tenant_id and c.source_id = a.source_id where a.tenant_id = tests.tid('a') and a.outcome = 'accepted'), 1, 'D7 the source''s activity list says it arrived');
select ok((select last_lead_at is not null from integrations.meta_lead_connections where tenant_id = tests.tid('a')), 'D8 the connection remembers its last lead');

-- E. a Page that changed hands: what was announced to A is never written into B
select pg_temp.receive('[{"page_id": "100", "leadgen_id": "9010"}]'::jsonb);
update integrations.meta_lead_connections set status = 'disconnected', problem = null, page_id = null where tenant_id = tests.tid('a');
update integrations.meta_lead_connections set status = 'connected', problem = null, page_id = '100' where tenant_id = tests.tid('b');
select is(pg_temp.apply('9010', pg_temp.row('Fb Moved', '+919822240010')) ->> 'status', 'deferred', 'E1 not stored: the business it was announced to no longer holds the Page');
select is(pg_temp.claim(), '[]'::jsonb, 'E2 and the new holder is not handed it');
select is(pg_temp.people('b'), '', 'E3 nothing in business B');
update integrations.meta_lead_connections set status = 'disconnected', page_id = null where tenant_id = tests.tid('b');
update integrations.meta_lead_connections set status = 'connected', page_id = '100' where tenant_id = tests.tid('a');

-- F. retries, giving up, dropping, waiting
select is(pg_temp.w(format($q$select public.scheduler_meta_leads_fail(%L, 'unreachable', false) ->> 'status'$q$, (pg_temp.item('9010')).id)), 'waiting', 'F1 tried again later');
select ok((pg_temp.item('9010')).attempts = 1 and (pg_temp.item('9010')).next_attempt_at > now(), 'F2 one try counted, not due at once');
select pg_temp.w(format($q$select public.scheduler_meta_leads_fail(%L, 'unreachable', false)::text$q$, (pg_temp.item('9010')).id)) from generate_series(1, 11);
select is((pg_temp.item('9010')).status || '/' || (pg_temp.item('9010')).attempts::text, 'failed/12', 'F3 after twelve it is shown as failed');
select is((pg_temp.val('a_owner', format($q$select public.meta_leads_status(%L)::text$q$, tests.tid('a')))::jsonb ->> 'failed'), '1', 'F4 the owner''s card counts it');
select is(pg_temp.connect('a', 'a_owner', '100'), 'claimed', 'F5 connecting again');
select is((pg_temp.item('9010')).status || '/' || (pg_temp.item('9010')).attempts::text, 'waiting/0', 'F6 queues it again');
select pg_temp.w(format($q$select public.scheduler_meta_leads_defer(%L, 'rate', 300)::text$q$, (pg_temp.item('9010')).id));
select ok((pg_temp.item('9010')).attempts = 0 and (pg_temp.item('9010')).next_attempt_at > now() + interval '4 minutes', 'F7 a wait counts no try');
select is(pg_temp.w(format($q$select public.scheduler_meta_leads_fail(%L, 'no_contact', true) ->> 'status'$q$, (pg_temp.item('9010')).id)), 'dropped', 'F8 one that never can be stored is dropped');
select pg_temp.receive('[{"page_id": "100", "leadgen_id": "9011"}]'::jsonb);
update integrations.meta_lead_inbox set queued_at = now() - interval '8 days', next_attempt_at = now() + interval '1 day' where leadgen_id = '9011';
select pg_temp.claim();
select is((pg_temp.item('9011')).status || '/' || (pg_temp.item('9011')).last_reason, 'failed/expired', 'F9 waiting seven days is failing');

-- G. a lead stored long after Meta announced it starts no call or message; a fresh one does
select is(pg_temp.val('a_owner', format($q$select public.outreach_rule_save(%L, jsonb_build_object('rule_id', %L, 'source', 'meta_lead_ads', 'action', 'call_within_minutes', 'within_minutes', 0, 'goal', 'callback', 'channel', 'call', 'language', 'en', 'questions', '[]'::jsonb))::text$q$, tests.tid('a'), tests.rid('r308')))::jsonb ->> 'within_minutes', '0', 'G0 (setup) a standing rule for Meta leads');
select pg_temp.receive('[{"page_id": "100", "leadgen_id": "9020"}, {"page_id": "100", "leadgen_id": "9021"}]'::jsonb);
update integrations.meta_lead_inbox set received_at = now() - interval '25 hours' where leadgen_id = '9021';
select is(pg_temp.apply('9020', pg_temp.row('Fb Fresh', '+919822240020')) ->> 'late', 'false', 'G1 fresh');
select is(pg_temp.apply('9021', pg_temp.row('Fb Late', '+919822240021')) ->> 'late', 'true', 'G2 late');
select pg_temp.w($q$select public.scheduler_outreach_scan(100)::text$q$);
select is((select string_agg(i.status || ':' || coalesce(i.reason, ''), ',') from public.outreach_items i join public.contacts k on k.id = i.contact_id where k.tenant_id = tests.tid('a') and k.full_name = 'Fb Late'), 'skipped:excluded', 'G3 the late one is dealt with: no call is planned, now or at a later scan');
select ok(exists (select 1 from public.outreach_items i join public.contacts k on k.id = i.contact_id where k.tenant_id = tests.tid('a') and k.full_name = 'Fb Fresh' and i.reason is distinct from 'excluded'), 'G4 the fresh one is the rule''s');
select is((select phone_consent::text from public.contacts where tenant_id = tests.tid('a') and full_name = 'Fb Late'), 'granted', 'G5 its consent is applied as for a live lead');
select ok((select a.received_at < now() - interval '24 hours' from public.lead_arrivals a join public.contacts k on k.id = a.contact_id where k.tenant_id = tests.tid('a') and k.full_name = 'Fb Late'), 'G6 its arrival carries the time Meta announced it, not today''s');
select ok((select a.received_at > now() - interval '1 hour' from public.lead_arrivals a join public.contacts k on k.id = a.contact_id where k.tenant_id = tests.tid('a') and k.full_name = 'Fb Fresh'), 'G7 a fresh one arrives now, whatever the row said');

select * from finish();
rollback;
