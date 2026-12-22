-- WhatsApp coexistence, the two requests Meta wants within 24 hours (migration 20261231998700): the order, each once only, what is asked again and what never is, who may, when everything starts fresh, and the reason on the account.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('x5@test.local');
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid('channel'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'channel@staff.test', now(), jsonb_build_object('display_name', 'channel'), now(), now();
select app.operator_register_channel_agent('channel@staff.test');

create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin
  perform tests.as_aal('aal2');
  return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.save(p_tenant text, p_waba text, p_number text, p_coexistence boolean) returns text language sql as $$
  select pg_temp.q('x5', format($q$select public.whatsapp_account_save_for(%L, %L, %L, %L, null, %L, 'default') ->> 'status'$q$, tests.uid(p_tenant || '_owner'), tests.tid(p_tenant), p_waba, p_number, p_coexistence)) $$;
create function pg_temp.status(p_tenant text, p_status text) returns text language sql as $$
  select pg_temp.q(p_tenant || '_owner', format($q$select public.whatsapp_account_set_status(%L, %L) ->> 'status'$q$, tests.tid(p_tenant), p_status)) $$;
create function pg_temp.event(p_event text) returns text language sql as $$
  select pg_temp.q('channel', format($q$select public.wa_ingest_account_event('100000000000009', %L) ->> 'outcome'$q$, p_event)) $$;
-- the last thing handed out, so that an answer can name it
create temp table claimed (j jsonb);
create function pg_temp.claim(p_tenant text default null) returns text language plpgsql as $$
declare v text := pg_temp.q('x5', format('select public.scheduler_wa_sync_claim(%L)::text', case when p_tenant is not null then tests.tid(p_tenant) end));
begin
  if v is null or v like 'ERR:%' then return coalesce(v, 'nothing'); end if;
  delete from claimed;
  insert into claimed values (v::jsonb);
  return v::jsonb ->> 'step';
end $$;
create function pg_temp.done(p_outcome text, p_request text default null) returns text language sql as $$
  select pg_temp.q('x5', format('select public.scheduler_wa_sync_done(%L, %L, %L, %L, %L) ->> ''outcome''', j ->> 'tenant_id', j ->> 'step', j ->> 'asked_at', p_outcome, p_request)) from claimed $$;
create function pg_temp.acc(p_tenant text) returns integrations.whatsapp_accounts language sql as $$ select a from integrations.whatsapp_accounts a where a.tenant_id = tests.tid(p_tenant) $$;

-- A. who may
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname in ('scheduler_wa_sync_claim', 'scheduler_wa_sync_done') and p.prosecdef
  and p.proconfig @> array['search_path=""'] and not has_function_privilege('anon', p.oid, 'execute')), 2::bigint, 'A1 two security-definer functions with a fixed path, not for anon');
select is(pg_temp.q(u, 'select public.scheduler_wa_sync_claim()::text'), 'ERR:42501', 'A2 ' || u || ' is handed nothing') from unnest(array['a_owner', 'a_admin', 'b_owner', 'outsider', 'channel']) u;
select is(pg_temp.q(u, format('select public.scheduler_wa_sync_done(%L, ''contacts'', now(), ''accepted'', ''r'')::text', tests.tid('a'))), 'ERR:42501', 'A3 ' || u || ' marks nothing') from unnest(array['a_owner', 'a_admin', 'b_owner', 'outsider', 'channel']) u;
select ok(pg_temp.q('anon', 'select public.scheduler_wa_sync_claim()::text') like 'ERR:%', 'A4 nobody signed out');
select ok(not has_table_privilege('authenticated', 'integrations.whatsapp_accounts', 'update') and not has_table_privilege('authenticated', 'integrations.whatsapp_accounts', 'select'), 'A5 no client reads or writes the marks');
select is(pg_temp.q('x5', format('select public.scheduler_wa_sync_done(%L, %L, now(), %L, %L)::text', tests.tid('a'), s, o, r)), 'ERR:22023', 'A6 not an answer: ' || s || ' ' || o)
  from (values ('chats', 'accepted', null), ('contacts', 'maybe', null), ('contacts', 'refused', 'id'), ('contacts', 'accepted', 'two words')) x(s, o, r);

-- B. the order, and once only
select is(pg_temp.save('a', '100000000000009', '200000000000001', true), 'pending', 'B1 a number that stays in the phone app');
select is(pg_temp.claim(), 'nothing', 'B2 nothing is asked before it is on');
select is(pg_temp.status('a', 'active'), 'active', 'B3 on');
select is(pg_temp.claim('b'), 'nothing', 'B4 another business has nothing to ask');
select is(pg_temp.claim('a'), 'contacts', 'B5 the contacts first');
select is((select j - 'asked_at' from claimed), jsonb_build_object('tenant_id', tests.tid('a'), 'phone_number_id', '200000000000001', 'token_ref', 'default', 'step', 'contacts'), 'B6 with what the request needs');
select is(pg_temp.claim(), 'nothing', 'B7 a second worker gets nothing while the first one asks');
select is(pg_temp.done('accepted', 'REQ-1'), 'settled', 'B8 Meta took it');
select is(pg_temp.done('accepted', 'REQ-1'), 'already', 'B9 the same answer twice changes nothing');
select is(pg_temp.done('refused'), 'already', 'B10 and a settled request is never opened again');
select is(pg_temp.claim(), 'history', 'B11 then the chats');
select is(pg_temp.done('not_shared'), 'settled', 'B12 a shop that does not share them is a normal answer');
select is(pg_temp.claim(), 'nothing', 'B13 nothing is left');
select ok((select (x).contacts_sync_at is not null and (x).contacts_sync_request_id = 'REQ-1' and (x).history_sync_at is not null and (x).history_sync_request_id is null from pg_temp.acc('a') x), 'B14 both marks, and Meta''s id');
select is(pg_temp.save('a', '100000000000009', '200000000000001', true), 'active', 'B15 the same number connected again');
select is(pg_temp.claim(), 'nothing', 'B16 is not asked for again');
update integrations.whatsapp_accounts set sync_window_at = now() - interval '3 days' where tenant_id = tests.tid('a');
select pg_temp.save('a', '100000000000009', '200000000000001', true);
select is(pg_temp.claim(), 'nothing', 'B17 also days later');

-- C. taken off and back: fresh
select is(pg_temp.event('ACCOUNT_OFFBOARDED'), 'applied', 'C1 Meta takes it off');
select is(pg_temp.q('a_owner', format('select public.whatsapp_account_get(%L) ->> ''disconnect_reason''', tests.tid('a'))), 'offboarded', 'C2 the account says why');
select is(pg_temp.q('b_owner', format('select public.whatsapp_account_get(%L)::text', tests.tid('a'))), 'ERR:42501', 'C3 not to another business');
select ok((select (x).contacts_sync_asked_at is null and (x).contacts_sync_at is null and (x).contacts_sync_request_id is null and (x).history_sync_at is null and (x).sync_window_at is null from pg_temp.acc('a') x), 'C4 the old marks are gone');
select is(pg_temp.claim(), 'nothing', 'C5 nothing is asked while it is off');
select is(pg_temp.event('ACCOUNT_RECONNECTED'), 'applied', 'C6 it comes back');
select ok(pg_temp.q('a_owner', format('select public.whatsapp_account_get(%L)::text', tests.tid('a')))::jsonb @> '{"disconnect_reason": null}', 'C7 no reason any more, the word is still there');
select is(pg_temp.claim(), 'contacts', 'C8 and both are asked for again');
create temp table old_claim as select j from claimed;
select is(pg_temp.done('accepted', 'REQ-2'), 'settled', 'C9 the first');
select is(pg_temp.save('a', '100000000000009', '200000000000001', true), 'active', 'C10 Connect finishes after Meta''s event');
select is(pg_temp.claim(), 'history', 'C11 and the first is not asked twice');
select is(pg_temp.status('a', 'disabled'), 'disabled', 'C12 an Owner switches it off');
select is(pg_temp.event('PARTNER_REMOVED'), 'nothing_to_do', 'C13 then the shop disconnects in the app');
select is(pg_temp.done('accepted', 'REQ-3'), 'stale', 'C14 a late answer about the old link marks nothing');
select pg_temp.save('a', '100000000000009', '200000000000001', true), pg_temp.status('a', 'active');
select is(pg_temp.claim(), 'contacts', 'C15 connected again: fresh');
update claimed set j = (select j from old_claim);
select is(pg_temp.done('accepted', 'REQ-2'), 'stale', 'C16 an answer to an older request does not mark the new one');

-- D. asked, and no answer: never again, and the chats go on
select is(pg_temp.claim(), 'nothing', 'D1 the process died after asking for the contacts');
update integrations.whatsapp_accounts set contacts_sync_asked_at = now() - interval '11 minutes' where tenant_id = tests.tid('a');
select is(pg_temp.claim(), 'history', 'D2 after ten minutes the chats are asked for, not the contacts again');
update integrations.whatsapp_accounts set history_sync_asked_at = now() - interval '5 hours' where tenant_id = tests.tid('a');
select is(pg_temp.claim(), 'nothing', 'D3 and those neither');

-- E. refused: later, and not after 23 hours
select is(pg_temp.save('a', '100000000000009', '200000000000002', true), 'pending', 'E1 another number starts fresh');
select pg_temp.status('a', 'active');
select is(pg_temp.claim(), 'contacts', 'E2 asked');
select is(pg_temp.done('refused'), 'later', 'E3 Meta said no');
select is(pg_temp.claim(), 'nothing', 'E4 not at once');
select ok((select (x).contacts_sync_asked_at is null and (x).contacts_sync_at is null and (x).sync_failures = 1 and (x).sync_next_at between clock_timestamp() + interval '1 minute' and clock_timestamp() + interval '2 minutes' from pg_temp.acc('a') x), 'E5 after two minutes');
update integrations.whatsapp_accounts set sync_next_at = now(), sync_failures = 9 where tenant_id = tests.tid('a');
select is(pg_temp.claim(), 'contacts', 'E6 the contacts again, never the chats before them');
select pg_temp.done('refused');
select ok((select (x).sync_next_at between clock_timestamp() + interval '59 minutes' and clock_timestamp() + interval '60 minutes' from pg_temp.acc('a') x), 'E7 at most an hour apart');
update integrations.whatsapp_accounts set sync_next_at = null, sync_window_at = now() - interval '22 hours 50 minutes' where tenant_id = tests.tid('a');
select is(pg_temp.claim(), 'contacts', 'E8 still inside the time');
select pg_temp.done('refused');
update integrations.whatsapp_accounts set sync_next_at = null, sync_window_at = now() - interval '23 hours 1 minute' where tenant_id = tests.tid('a');
select is(pg_temp.claim(), 'nothing', 'E9 after 23 hours nothing is asked');
select pg_temp.save('a', '100000000000009', '200000000000002', true);
select is(pg_temp.claim(), 'contacts', 'E10 a new sign-up has a new day for what was never taken');
select pg_temp.done('refused');

-- F. a number that is not in the phone app, and two businesses
select is(pg_temp.save('b', '100000000000008', '200000000000008', false), 'pending', 'F1 a Cloud API number');
select pg_temp.status('b', 'active');
select is(pg_temp.claim('b'), 'nothing', 'F2 is never asked about');
select ok((select (x).sync_window_at is null from pg_temp.acc('b') x), 'F3 and nothing is written on it');
select pg_temp.save('b', '100000000000008', '200000000000008', true);
select is(pg_temp.claim('b'), 'contacts', 'F4 the same number, now with the phone app');
select is(pg_temp.done('accepted', 'REQ-B'), 'settled', 'F5 settled');
select ok((select (x).contacts_sync_at is null from pg_temp.acc('a') x), 'F6 one business''s answer marks nothing on the other');
select * from finish();
rollback;
