-- Instagram DMs (migrations 20261231994700-994900; docs/contracts/instagram-dm.md): no client reaches the tables; only the worker account ties an account to a business and stores messages; one business per
-- account and per Page, Facebook lead ads included; a message is an enquiry and no consent; STOP stops; a deleted message is deleted; a person's reply only inside 24 hours; erasure removes the data.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.open_gate('a');
select tests.open_gate('b');
select app.operator_register_scheduler('Outsider@test.local');
update public.platform_flags set enabled = true where key = 'outbox_enabled';

create function pg_temp.pin(p_instant text) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant);
end $fn$;
-- the pinned days stay in the PAST: an enquiry may not be received later than the real clock
select pg_temp.pin('2026-11-29T10:00:00+05:30');
create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.w(p_sql text) returns text language sql as $$ select pg_temp.val('outsider', p_sql) $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select encode(sha256(convert_to(p, 'UTF8')), 'hex') $$;
create function pg_temp.start(p_user text, p_t text) returns text language sql as $$ select pg_temp.val(p_user, format($q$select public.instagram_connect_start(%L)::text$q$, tests.tid(p_t))) $$;
create function pg_temp.signin(p_t text, p_member text, p_hash text) returns text language plpgsql as $$
declare v_n uuid;
begin
  v_n := (pg_temp.start(p_member, p_t)::jsonb ->> 'nonce')::uuid;
  perform pg_temp.w(format($q$select public.scheduler_instagram_state_use(%L, %L, %L)::text$q$, v_n, tests.tid(p_t), tests.uid(p_member)));
  return pg_temp.w(format($q$select public.scheduler_instagram_authorized(%L, %L, %L, %L) ->> 'status'$q$, tests.tid(p_t), tests.uid(p_member), pg_temp.h(p_hash), v_n));
end $$;
create function pg_temp.claim(p_t text, p_member text, p_ig text, p_page text) returns text language sql as $$
  select pg_temp.w(format($q$select public.scheduler_instagram_claim(%L, %L, %L, %L, 'invented.shop') ->> 'result'$q$, tests.tid(p_t), tests.uid(p_member), p_ig, p_page)) $$;
create function pg_temp.status(p_user text, p_t text) returns jsonb language sql as $$ select pg_temp.val(p_user, format($q$select public.instagram_status(%L)::text$q$, tests.tid(p_t)))::jsonb $$;
create function pg_temp.dm(p_ig text, p_mid text, p_from text, p_text text, p_stop boolean default false, p_kind text default 'text') returns jsonb language plpgsql as $$
declare v text;
begin
  v := pg_temp.w(format($q$select public.scheduler_instagram_inbound(%L, %L, %L, %L, %L, %L, %L)::text$q$, p_ig, p_mid, p_from, p_kind, p_text, app.outbox_now(), p_stop));
  if v like 'ERR:%' then return jsonb_build_object('outcome', v); end if;
  return v::jsonb;
end $$;
create function pg_temp.echo(p_ig text, p_mid text, p_to text, p_text text) returns text language sql as $$
  select pg_temp.w(format($q$select public.scheduler_instagram_echo(%L, %L, %L, 'text', %L, %L) ->> 'outcome'$q$, p_ig, p_mid, p_to, p_text, app.outbox_now())) $$;
create function pg_temp.reply(p_user text, p_t text, p_lead uuid, p_text text, p_key uuid) returns jsonb language plpgsql as $$
declare v text;
begin
  v := pg_temp.val(p_user, format($q$select public.instagram_reply_begin(%L, %L, %L, %L)::text$q$, tests.tid(p_t), p_lead, p_text, p_key));
  if v like 'ERR:%' then return jsonb_build_object('outcome', v); end if;
  return v::jsonb;
end $$;
create function pg_temp.finish(p_id uuid, p_status text, p_mid text default null, p_failure text default null) returns text language sql as $$
  select pg_temp.w(format($q$select public.scheduler_instagram_reply_finish(%L, %L, %L, %L) ->> 'recorded'$q$, p_id, p_status, p_mid, p_failure)) $$;

-- A. nothing of this is reachable from a client; every table is closed
select is((select count(*)::int from pg_class c join pg_namespace n on n.oid = c.relnamespace where n.nspname = 'integrations' and c.relname like 'instagram\_%' and c.relkind = 'r' and c.relrowsecurity and c.relforcerowsecurity), 5, 'A1 five tables, row security forced');
select is((select count(*)::int from unnest(array['integrations.instagram_connections', 'integrations.instagram_states', 'integrations.instagram_people', 'integrations.instagram_replies', 'integrations.instagram_events']) t,
           unnest(array['anon', 'authenticated', 'service_role']) r, unnest(array['select', 'insert', 'update', 'delete']) p where has_table_privilege(r, t, p)), 0, 'A2 no client role holds any right on them');
select is((select count(*)::int from information_schema.columns where table_schema = 'integrations' and table_name like 'instagram\_%' and column_name ~* '(secret|password|access_token|page_token)'), 0, 'A3 no column holds a token');

-- B. connecting: who may start, only the server claims
select is(pg_temp.status('a_owner', 'a') ->> 'status', 'not_connected', 'B1 nothing yet');
select is(pg_temp.start('a_sales', 'a'), 'ERR:42501', 'B2 Sales does not start');
select is(pg_temp.start('b_owner', 'a'), 'ERR:42501', 'B3 nor another business');
select is(pg_temp.val('a_sales', format($q$select public.instagram_status(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'B4 Sales does not read the connection');
select is(pg_temp.signin('a', 'a_owner', 'fb-a'), 'pending', 'B5 the sign-in is recorded');
select is(pg_temp.val('a_owner', format($q$select public.scheduler_instagram_claim(%L, %L, '900', '100', 'mine')::text$q$, tests.tid('a'), tests.uid('a_owner'))), 'ERR:42501', 'B6 an Owner cannot claim an account by naming it');
select is(pg_temp.claim('a', 'a_sales', '900', '100'), 'ERR:42501', 'B7 the member must be Owner or Admin');
select is(pg_temp.claim('a', 'a_owner', '900', '100'), 'claimed', 'B8 the server ties the account to the business');
select is(pg_temp.status('a_owner', 'a') ->> 'username', 'invented.shop', 'B9 its public name is shown');
select ok(position(pg_temp.h('fb-a') in pg_temp.status('a_owner', 'a')::text) = 0, 'B10 the status holds no person''s hash');
select is(pg_temp.signin('b', 'b_owner', 'fb-b'), 'pending', 'B11 another business signs in');
select is(pg_temp.claim('b', 'b_owner', '900', '101'), 'taken', 'B12 the same account is not another business''s');
select is(pg_temp.claim('b', 'b_owner', '901', '100'), 'taken', 'B13 nor the same Page');
select is(pg_temp.w(format($q$select public.scheduler_meta_leads_page_free(%L, '100')::text$q$, tests.tid('b'))), 'false', 'B14 the Page is not free for another business''s lead ads either');
select is(pg_temp.w(format($q$select public.scheduler_meta_leads_page_free(%L, '100')::text$q$, tests.tid('a'))), 'true', 'B15 but it is for the same business''s lead ads');
select is(pg_temp.w(format($q$select public.scheduler_meta_page_uses(%L, '100')::text$q$, tests.tid('a')))::jsonb, '{"leads": false, "instagram": true}'::jsonb, 'B16 which features hold the Page');
select is(pg_temp.val('a_owner', format($q$select public.scheduler_meta_page_uses(%L, '100')::text$q$, tests.tid('a'))), 'ERR:42501', 'B17 only the worker asks that');
select is(pg_temp.claim('a', 'a_owner', '902', '102'), 'ERR:SM922', 'B18 the sign-in is used up: no second account');

-- C. a message in
create temp table m1 on commit drop as select pg_temp.dm('900', 'mid-1', '5550001', 'Do you have silk sarees? call me on 98765 43210') as r;
select is((select r ->> 'outcome' from m1), 'stored', 'C1 stored');
select is((select e.channel::text || '|' || l.source from public.enquiries e join public.leads l on l.id = e.lead_id where e.id = (select (r ->> 'enquiry_id')::uuid from m1)), 'instagram|instagram_dm', 'C2 an Instagram enquiry on an instagram_dm lead');
select ok((select e.body !~ '98765' and e.body ~ 'silk sarees' from public.enquiries e where e.id = (select (r ->> 'enquiry_id')::uuid from m1)), 'C3 the phone number is taken out of the words, the words are kept');
select is((select c.full_name || '|' || coalesce(c.phone, 'none') || '|' || c.phone_consent::text || '|' || c.whatsapp_consent::text from public.contacts c where c.id = (select (r ->> 'contact_id')::uuid from m1)), 'Instagram 0001|none|unknown|unknown', 'C4 a placeholder name, no number, NO consent');
select is((select count(*)::int from public.consent_events where contact_id = (select (r ->> 'contact_id')::uuid from m1)), 0, 'C5 and nothing in the consent ledger');
select is(pg_temp.dm('900', 'mid-1', '5550001', 'again') ->> 'outcome', 'duplicate', 'C6 the same message again is stored once');
create temp table m2 on commit drop as select pg_temp.dm('900', 'mid-2', '5550001', 'blue ones') as r;
select is((select r ->> 'lead_id' from m2), (select r ->> 'lead_id' from m1), 'C7 the same person: the same lead');
select is((select r ->> 'new_contact' from m2), 'false', 'C8 and the same contact');
select is(pg_temp.dm('999', 'mid-x', '5550001', 'hi') ->> 'outcome', 'unknown_account', 'C9 an account nobody holds stores nothing');
select is(pg_temp.val('a_owner', $q$select public.scheduler_instagram_inbound('900', 'mid-z', '5550009', 'text', 'x', now(), false)::text$q$), 'ERR:42501', 'C10 only the worker stores');
select is(pg_temp.w(format($q$select public.scheduler_instagram_person_name(%L, %L, 'Invented Customer', 'invented_customer') ->> 'named'$q$, tests.tid('a'), (select r ->> 'lead_id' from m1))), 'true', 'C11 the public name replaces the placeholder');
update public.contacts set full_name = 'Typed By Owner' where id = (select (r ->> 'contact_id')::uuid from m1);
select pg_temp.w(format($q$select public.scheduler_instagram_person_name(%L, %L, 'Other Name', null)::text$q$, tests.tid('a'), (select r ->> 'lead_id' from m1)));
select is((select full_name from public.contacts where id = (select (r ->> 'contact_id')::uuid from m1)), 'Typed By Owner', 'C12 never a name a person typed');
select ok(app.call_back_proof(tests.tid('a'), (select (r ->> 'contact_id')::uuid from m1)) is null, 'C13 an Instagram message is no call-back proof');
select is((select count(*)::int from app.instant_arrivals(tests.tid('a')) i where i.source = 'instagram_dm'), 1, 'C14 it is in Instant leads once, as Instagram');

-- D. Chats
create temp table lst on commit drop as select pg_temp.val('a_sales', format($q$select public.conversation_list(%L)::text$q$, tests.tid('a')))::jsonb as j;
select is((select j -> 0 ->> 'channel' from lst), 'instagram', 'D1 the conversation says its channel');
select is((select (j -> 0 ->> 'handled_by') || '|' || (j -> 0 ->> 'assistant_enabled') || '|' || (j -> 0 ->> 'window_open') || '|' || (j -> 0 ->> 'unread') from lst), 'needs_you|false|true|true', 'D2 yours to answer, the assistant is not on it, the window is open');
select is((select count(*)::int from jsonb_array_elements(pg_temp.val('a_sales', format($q$select public.conversation_thread(%L, %L)::text$q$, tests.tid('a'), (select r ->> 'lead_id' from m1)))::jsonb -> 'items') x where x ->> 'channel' = 'instagram' and x ->> 'direction' = 'in'), 2, 'D3 both messages in the thread');
select is((pg_temp.val('a_owner', format($q$select public.nav_counts(%L)::text$q$, tests.tid('a')))::jsonb ->> 'unread_chats'), '1', 'D4 the sidebar counts it as unread');
select is(pg_temp.val('b_owner', format($q$select public.conversation_list(%L)::text$q$, tests.tid('b'))), '[]', 'D5 another business sees nothing');

-- E. a person''s reply
create temp table k on commit drop as select gen_random_uuid() as a, gen_random_uuid() as b, gen_random_uuid() as c, gen_random_uuid() as d;
create temp table r1 on commit drop as select pg_temp.reply('a_sales', 'a', (select (r ->> 'lead_id')::uuid from m1), 'Yes, we have blue silk sarees.', (select a from k)) as r;
select is((select (r ->> 'outcome') || '|' || (r ->> 'to') || '|' || (r ->> 'page_id') from r1), 'ready|5550001|100', 'E1 ready: to this person, from this Page');
select is(pg_temp.reply('a_sales', 'a', (select (r ->> 'lead_id')::uuid from m1), 'Yes, we have blue silk sarees.', (select a from k)) ->> 'outcome', 'replayed', 'E2 the same press again starts nothing new');
select is(pg_temp.reply('a_viewer', 'a', (select (r ->> 'lead_id')::uuid from m1), 'x', (select b from k)) ->> 'outcome', 'ERR:42501', 'E3 a Viewer sends nothing');
select is(pg_temp.reply('b_owner', 'a', (select (r ->> 'lead_id')::uuid from m1), 'x', (select b from k)) ->> 'outcome', 'ERR:42501', 'E4 nor another business');
select is(pg_temp.reply('a_owner', 'a', (select (r ->> 'lead_id')::uuid from m1), repeat('అ', 334), (select b from k)) ->> 'outcome', 'ERR:22023', 'E5 more than 1000 bytes is refused');
select is(pg_temp.val('a_owner', format($q$select public.scheduler_instagram_reply_finish(%L, 'sent', 'mid-r1', null)::text$q$, (select r ->> 'reply_id' from r1))), 'ERR:42501', 'E6 only the server says how a send went');
select is(pg_temp.finish((select (r ->> 'reply_id')::uuid from r1), 'sent', 'mid-r1'), 'true', 'E7 sent');
select is(pg_temp.echo('900', 'mid-r1', '5550001', 'Yes, we have blue silk sarees.'), 'duplicate', 'E8 its echo adds nothing');
create temp table r2 on commit drop as select pg_temp.reply('a_owner', 'a', (select (r ->> 'lead_id')::uuid from m1), 'We open at ten.', (select b from k)) as r;
select is(pg_temp.echo('900', 'mid-r2', '5550001', 'We open at ten.'), 'matched', 'E9 an echo that comes before the answer is matched to our reply');
select is(pg_temp.finish((select (r ->> 'reply_id')::uuid from r2), 'sent', 'mid-r2'), 'false', 'E10 which is then settled already');
select is(pg_temp.echo('900', 'mid-app', '5550001', 'Typed in the app'), 'stored', 'E11 a reply typed in the Instagram app is kept');
select is(pg_temp.echo('900', 'mid-stranger', '7770000', 'hello stranger'), 'unknown_person', 'E12 not a message to somebody who never wrote');
select is((select count(*)::int from integrations.instagram_replies where tenant_id = tests.tid('a')), 3, 'E13 three replies, none twice');
select is((select pg_temp.val('a_sales', format($q$select public.conversation_list(%L)::text$q$, tests.tid('a')))::jsonb -> 0 ->> 'channel'), 'instagram', 'E14 still an Instagram conversation after the replies');
select pg_temp.pin('2026-11-30T10:01:00+05:30');
select is(pg_temp.reply('a_owner', 'a', (select (r ->> 'lead_id')::uuid from m1), 'Are you still looking?', (select c from k)) ->> 'outcome', 'window_closed', 'E15 not after 24 hours since THEIR last message');
select pg_temp.dm('900', 'mid-3', '5550001', 'yes still');
update public.platform_flags set enabled = false where key = 'outbox_enabled';
select is(pg_temp.reply('a_owner', 'a', (select (r ->> 'lead_id')::uuid from m1), 'Good.', (select c from k)) ->> 'outcome', 'switched_off', 'E16 the platform''s sending switch stops it');
update public.platform_flags set enabled = true where key = 'outbox_enabled';

-- F. a message deleted on Instagram is deleted here, and nothing else can be edited that way
select is(pg_temp.w($q$select public.scheduler_instagram_unsent('900', 'mid-2') ->> 'outcome'$q$), 'deleted', 'F1 deleted');
select is((select body from public.enquiries where id = (select (r ->> 'enquiry_id')::uuid from m2)), '[message deleted]', 'F2 the words are gone');
select is(pg_temp.w($q$select public.scheduler_instagram_unsent('900', 'mid-app') ->> 'outcome'$q$), 'deleted', 'F3 a reply deleted in the app too');
select is((select body from integrations.instagram_replies where mid = 'mid-app'), '[message deleted]', 'F4 its words are gone');
select throws_ok(format($q$update public.enquiries set body = 'rewritten' where id = %L$q$, (select r ->> 'enquiry_id' from m1)), '42501', null, 'F5 an enquiry still cannot be rewritten');
select set_config('app.unsent_enquiry', (select r ->> 'enquiry_id' from m1), true);
select throws_ok(format($q$update public.enquiries set body = 'rewritten' where id = %L$q$, (select r ->> 'enquiry_id' from m1)), '42501', null, 'F6 not even with the word set: only the fixed text');
select set_config('app.unsent_enquiry', '', true);

-- G. STOP
create temp table s1 on commit drop as select pg_temp.dm('900', 'mid-s1', '5550002', 'hello') as r;
select pg_temp.dm('900', 'mid-s2', '5550002', 'STOP', true);
select is((select c.suppression_reason::text from public.contacts c where c.id = (select (r ->> 'contact_id')::uuid from s1)), 'opted_out', 'G1 STOP stops the person in the same call');
select is(pg_temp.reply('a_owner', 'a', (select (r ->> 'lead_id')::uuid from s1), 'Sorry to bother', (select d from k)) ->> 'outcome', 'stopped', 'G2 nothing is sent to them');

-- H. erasing the contact removes the Instagram data
create temp table er on commit drop as select gen_random_uuid() as id;
select pg_temp.val('a_owner', format($q$select public.request_erasure(%L, %L, 'contact', %L)::text$q$, (select id from er), tests.tid('a'), (select r ->> 'contact_id' from m1)));
select ok(pg_temp.val('a_owner', format($q$select public.execute_erasure(%L, false)::text$q$, (select id from er))) not like 'ERR:%', 'H0 the contact is erased the real way');
select is((select count(*)::int from integrations.instagram_people where tenant_id = tests.tid('a') and igsid = '5550001'), 0, 'H1 the person''s Instagram id and name are gone');
select is((select count(*)::int from integrations.instagram_replies where contact_id = (select (r ->> 'contact_id')::uuid from m1) and (body <> '[removed]' or mid is not null)), 0, 'H2 what was sent to them is gone');
select is((select count(*)::int from integrations.instagram_events where mid in ('mid-1', 'mid-3', 'mid-r1', 'mid-r2')), 0, 'H3 and the message ids');
select is(pg_temp.dm('900', 'mid-after', '5550001', 'hello again') ->> 'new_contact', 'true', 'H4 if they write again they are a new person to us');

-- I. disconnect, and Meta''s removal calls
select is(pg_temp.val('a_sales', format($q$select public.instagram_disconnect(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'I1 Sales does not disconnect');
select is(pg_temp.w(format($q$select public.scheduler_instagram_removed(%L)::text$q$, pg_temp.h('fb-a')))::jsonb ->> 'connections', '1', 'I2 the person removed the app');
select is(pg_temp.status('a_owner', 'a') ->> 'problem', 'permission_removed', 'I3 the business is asked to connect again');
select is(pg_temp.val('a_owner', format($q$select public.instagram_disconnect(%L) ->> 'disconnected'$q$, tests.tid('a'))), 'true', 'I4 disconnected');
select is(pg_temp.status('a_owner', 'a') - 'conversations_7d' - 'last_message_at' - 'signin_at' - 'connected_at', '{"status": "disconnected", "ig_id": null, "page_id": null, "username": null, "problem": null, "signin": false}'::jsonb, 'I5 nothing of the account is kept');
select ok((select bool_and((x ->> 'token')::boolean) from jsonb_array_elements(pg_temp.w($q$select public.scheduler_instagram_purges(20)::text$q$)::jsonb) x where x ->> 'tenant_id' = tests.tid('a')::text), 'I6 the Page token is marked for deletion');
select is(pg_temp.dm('900', 'mid-late', '5550003', 'anyone?') ->> 'outcome', 'unknown_account', 'I7 nothing is stored after a disconnect');
select is(pg_temp.claim('b', 'b_owner', '900', '100'), 'ERR:SM922', 'I8a a day-old sign-in no longer claims anything');
select is(pg_temp.signin('b', 'b_owner', 'fb-b'), 'pending', 'I8b signs in again');
select is(pg_temp.claim('b', 'b_owner', '900', '100'), 'claimed', 'I8 the account and Page are free for another business now');
select is(pg_temp.w(format($q$select public.scheduler_instagram_delete_data(%L)::text$q$, pg_temp.h('fb-b')))::jsonb ->> 'connections', '1', 'I9 a data-deletion call gives the connection up');

select * from finish();
rollback;
