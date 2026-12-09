-- Migration 20261231997899: public.today_morning, the owner's morning page in one read: today's and yesterday's numbers, what is coming up, a few facts about the set-up. Any member reads; the timeline is
-- for Owner, Admin and Sales; a person of another workspace and a signed-out caller are refused; nothing personal beyond names is returned.
begin;
select no_plan();
select tests.seed_two_tenants();

create function pg_temp.q(p_user text, p_tenant text) returns jsonb language plpgsql as $$
begin
  perform tests.as_aal('aal2');
  return tests.scalar_as(tests.uid(p_user), format($q$select public.today_morning(%L)::text$q$, tests.tid(p_tenant)))::jsonb;
end $$;
create function pg_temp.err(p_user text, p_tenant text) returns text language plpgsql as $$
begin
  perform tests.as_aal('aal2');
  perform tests.scalar_as(tests.uid(p_user), format($q$select public.today_morning(%L)::text$q$, tests.tid(p_tenant)));
  return 'ok';
exception when others then return sqlstate;
end $$;

-- A: who may read
select is(pg_temp.err('a_owner', 'a'), 'ok', 'A1 the Owner reads');
select is(pg_temp.err('a_admin', 'a'), 'ok', 'A2 an Admin reads');
select is(pg_temp.err('a_sales', 'a'), 'ok', 'A3 Sales reads');
select is(pg_temp.err('a_viewer', 'a'), 'ok', 'A4 a Viewer reads');
select is(pg_temp.err('b_owner', 'a'), '42501', 'A5 another workspace''s Owner is refused');
select is(pg_temp.err('a_owner', 'b'), '42501', 'A6 nor can an Owner read another workspace');
select ok(not has_function_privilege('anon', 'public.today_morning(uuid)', 'execute'), 'A7 a signed-out caller cannot call it');
select ok(not has_function_privilege('authenticated', 'app.today_morning_numbers(uuid, timestamptz, timestamptz)', 'execute'), 'A8 the counting helper is not callable by a client');

-- B: the shape
select is((select array_agg(k order by k)::text from jsonb_object_keys(pg_temp.q('a_owner', 'a')) k), '{coming_up,date,facts,numbers,whatsapp_waiting}', 'B1 the keys');
select is((select array_agg(k order by k)::text from jsonb_object_keys(pg_temp.q('a_owner', 'a') -> 'numbers' -> 'today') k), '{calls_answered,calls_missed,new_enquiries,visits_booked,whatsapp_sent}', 'B2 the five numbers of today');
select is((select array_agg(k order by k)::text from jsonb_object_keys(pg_temp.q('a_owner', 'a') -> 'numbers' -> 'yesterday') k), '{calls_answered,calls_missed,new_enquiries,visits_booked,whatsapp_sent}', 'B3 and of yesterday');
select is((select array_agg(k order by k)::text from jsonb_object_keys(pg_temp.q('a_owner', 'a') -> 'facts') k),
          '{has_connections,has_phone_number,has_products,has_test_call,members_on,members_total,quiet_now,sending_on,whatsapp_connected}', 'B4 the facts');
select is(pg_temp.q('a_owner', 'a') ->> 'date', ((now() at time zone 'Asia/Kolkata')::date)::text, 'B5 the India day');
select is(jsonb_typeof(pg_temp.q('a_owner', 'a') -> 'coming_up'), 'array', 'B6 coming_up is a list');
select is(jsonb_array_length(pg_temp.q('a_viewer', 'a') -> 'coming_up'), 0, 'B7 a Viewer gets no timeline');
select ok(pg_temp.q('a_owner', 'a')::text !~* '"(phone|email|display_phone|phone_number)"', 'B8 no phone or e-mail field anywhere in the answer');

-- C: the numbers are the rows
select is((pg_temp.q('a_owner', 'a') -> 'numbers' -> 'today' ->> 'calls_answered')::int,
          (select count(*)::int from public.phone_calls c where c.tenant_id = tests.tid('a') and c.direction = 'inbound' and c.answered_at is not null
              and c.created_at >= ((now() at time zone 'Asia/Kolkata')::date)::timestamp at time zone 'Asia/Kolkata'), 'C1 calls answered = the rows');
select is((pg_temp.q('a_owner', 'a') -> 'numbers' -> 'today' ->> 'whatsapp_sent')::int,
          (select count(*)::int from public.outbox_messages o where o.tenant_id = tests.tid('a') and o.status = 'sent'
              and o.sent_at >= ((now() at time zone 'Asia/Kolkata')::date)::timestamp at time zone 'Asia/Kolkata'), 'C2 WhatsApp sent = the rows');
select is((pg_temp.q('a_owner', 'a') ->> 'whatsapp_waiting')::int, (select count(*)::int from public.outbox_messages o where o.tenant_id = tests.tid('a') and o.status = 'needs_approval'), 'C3 waiting = the rows');
select is((pg_temp.q('a_owner', 'a') -> 'facts' ->> 'members_total')::int, (select count(*)::int from public.ai_employees e where e.tenant_id = tests.tid('a') and e.status <> 'archived'), 'C4 team members counted');
select is((pg_temp.q('a_owner', 'a') -> 'facts' ->> 'whatsapp_connected')::boolean, false, 'C5 no WhatsApp account yet');
-- a connected WhatsApp account turns the fact on, for that workspace only
insert into integrations.whatsapp_accounts (tenant_id, waba_id, phone_number_id, token_ref, status) values (tests.tid('a'), '200000000000771', '100000000000771', 'default', 'active');
select is((pg_temp.q('a_owner', 'a') -> 'facts' ->> 'whatsapp_connected')::boolean, true, 'C6 an active account turns it on');
select is((pg_temp.q('b_owner', 'b') -> 'facts' ->> 'whatsapp_connected')::boolean, false, 'C7 and only for that workspace');
select * from finish();
rollback;
