-- Migration 20261231998871: a price question next to a photo. The customer's photo or video is written on the enquiry (media_kind, also with a caption), and the pending answer of the automatic
-- reply says near_media when a photo or video of this chat (the customer's, ours or the shop phone's) is at most 24 hours older than the message. All data is invented.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.seed_t008();
select tests.seed_t009();
select app.operator_set_outbox(true);
select app.operator_register_scheduler('outsider@test.local');
select app.operator_register_channel_agent('X6@test.local');
select app.operator_enable_assistant((select slug from public.tenants where id = tests.tid('a')));
create function pg_temp.pin(p_instant timestamptz) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant::text);
end $fn$;
create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.sch(p_sql text) returns text language sql as $$ select pg_temp.sc('outsider', p_sql) $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select md5(p) || md5(p || 'x') $$;
create function pg_temp.ch(p_sql text) returns text language sql as $$ select pg_temp.sc('x6', p_sql) $$;
create function pg_temp.inb_raw(p_wamid text, p_from text, p_text text, p_kind text) returns text language sql as $$
  select pg_temp.ch(format($q$select public.wa_ingest_inbound('100000000000001', %L, %L, 'Test Customer', %L, %L, %L::timestamptz, %L, 1, false)::text$q$, p_wamid, p_from, p_kind, p_text, (app.outbox_now() - interval '5 minutes')::text, pg_temp.h(p_from))) $$;
create function pg_temp.inb(p_wamid text, p_from text, p_text text, p_kind text) returns jsonb language plpgsql as $$
declare v text := pg_temp.inb_raw(p_wamid, p_from, p_text, p_kind);
begin
  if v like 'ERR:%' then raise notice 'intake: %', v; return jsonb_build_object('outcome', v); end if;
  return v::jsonb;
end $$;
create function pg_temp.near(p_enq uuid) returns text language sql as $$
  select coalesce((select e ->> 'near_media' from jsonb_array_elements(pg_temp.sch('select public.scheduler_auto_reply_pending(20)::text')::jsonb) e where e ->> 'enquiry_id' = p_enq::text), 'not pending') $$;

select pg_temp.pin(now());
select is(pg_temp.sc('a_owner', format($q$select public.whatsapp_account_save(%L, '200000000000001', '100000000000001', '+91 98765 43210', true, 'shop_a')::text$q$, tests.tid('a'))) like 'ERR:%', false, 'setup: the shop has a WhatsApp account');
select pg_temp.sc('a_owner', format($q$select public.whatsapp_account_set_status(%L, 'active')::text$q$, tests.tid('a')));
select pg_temp.sc('a_owner', format($q$select public.auto_reply_set(%L, true)::text$q$, tests.tid('a')));

-- A. the intake writes the kind
create temp table n (k text primary key, r jsonb);
insert into n values ('photo', pg_temp.inb('wamid.N1', '0091234567801', 'price?', 'image'));
insert into n values ('text', pg_temp.inb('wamid.N2', '0091234567802', 'price?', 'text'));
insert into n values ('bare', pg_temp.inb('wamid.N3', '0091234567803', null, 'video'));
create function pg_temp.enq(p text) returns public.enquiries language sql as $$
  select e.* from public.enquiries e where e.tenant_id = tests.tid('a') and e.lead_id = ((select r from n where k = p) ->> 'lead_id')::uuid order by e.received_at desc limit 1 $$;
select is((select r ->> 'outcome' from n where k = 'photo') || '/' || (select r ->> 'outcome' from n where k = 'text'), 'stored/stored', 'A1: a photo with a caption and a text are stored');
select is((pg_temp.enq('photo')).media_kind || ' ' || (pg_temp.enq('photo')).body, 'image price?', 'A2: the photo''s caption is the body, and the enquiry says it was a photo');
select is((pg_temp.enq('text')).media_kind, null, 'A3: a text is no photo');
select is((pg_temp.enq('bare')).media_kind || ' ' || (pg_temp.enq('bare')).body, 'video [video]', 'A4: a video without a caption keeps its placeholder and says video');
select is((select count(*) from pg_proc p where p.proname in ('wa_ingest_inbound', 'wa_ingest_inbound_user') and pg_get_functiondef(p.oid) like '%media_kind%')::int, 2, 'A5: both intake functions write it');

create function pg_temp.shape(p_name text) returns text language sql as $$
  select p.prosecdef || ' ' || coalesce(array_to_string(p.proconfig, ','), '-') || ' ' || pg_get_userbyid(p.proowner) || ' '
         || string_agg(r || '=' || has_function_privilege(r, p.oid, 'execute'), ',' order by r)
    from pg_proc p, unnest(array['anon', 'authenticated', 'service_role', 'public']) r
   where p.pronamespace = 'public'::regnamespace and p.proname = p_name group by p.oid, p.prosecdef, p.proconfig, p.proowner $$;
select is(pg_temp.shape('wa_ingest_inbound'), pg_temp.shape('wa_ingest_phone_message'), 'A6: the patched intake keeps SECURITY DEFINER, search_path, owner and grants (as its unpatched sibling)');
select is(pg_temp.shape('wa_ingest_inbound_user'), pg_temp.shape('wa_ingest_phone_message'), 'A7: ...and so does the intake without a number');
select is(pg_temp.shape('scheduler_auto_reply_pending'), pg_temp.shape('scheduler_away_reply_pending'), 'A8: the patched pending function keeps them as its unpatched sibling');
select is(pg_temp.shape('wa_ingest_inbound') like 'true search_path=""%authenticated=true%', true, 'A9: definer, empty search_path, callable by the channel account');

-- B. near a photo or not: the helper, from the three sources
select is(app.chat_near_media(tests.tid('a'), (pg_temp.enq('photo')).lead_id, app.outbox_now()), true, 'B1: the customer''s own photo with "price?"');
select is(app.chat_near_media(tests.tid('a'), (pg_temp.enq('text')).lead_id, app.outbox_now()), false, 'B2: a chat without any photo');
select is(app.chat_near_media(tests.tid('a'), (pg_temp.enq('photo')).lead_id, app.outbox_now() + interval '25 hours'), false, 'B3: a photo more than 24 hours older does not count');
select is(app.chat_near_media(tests.tid('a'), (pg_temp.enq('photo')).lead_id, app.outbox_now() - interval '1 hour'), false, 'B4: a photo that came later does not count');
insert into integrations.wa_phone_messages (tenant_id, lead_id, contact_id, phone_hmac, wamid, kind, body, sent_at)
values (tests.tid('a'), (pg_temp.enq('text')).lead_id, (select l.contact_id from public.leads l where l.id = (pg_temp.enq('text')).lead_id), pg_temp.h('shop phone'), 'wamid.P1', 'image', '[image]',
        app.outbox_now() - interval '10 minutes');
select is(app.chat_near_media(tests.tid('a'), (pg_temp.enq('text')).lead_id, app.outbox_now()), true, 'B5: a photo the shop sent from its own phone before the question');
select is(app.chat_near_media(tests.tid('b'), (pg_temp.enq('photo')).lead_id, app.outbox_now()), false, 'B6: another workspace sees nothing of this chat');
select is(app.chat_near_media(tests.tid('a'), null, app.outbox_now()), false, 'B7: no chat: no');

-- C. the pending answer carries it
select is(pg_temp.near((pg_temp.enq('photo')).id), 'true', 'C1: the pending item of the photo''s "price?" says near_media true');
select is(pg_temp.near((pg_temp.enq('text')).id), 'not pending', 'C2: after a photo from the shop''s own phone the chat is not even offered: a person writes from the phone (998030, 4 hours)');
insert into n values ('later', pg_temp.inb('wamid.N4', '0091234567804', 'saree price?', 'text'));
select is(pg_temp.near((pg_temp.enq('later')).id), 'false', 'C3: a text in a chat without photos says false');
select is(has_function_privilege('authenticated', 'app.chat_near_media(uuid, uuid, timestamptz)', 'execute'), false, 'C4: nobody but the database''s own functions may call the helper');
select * from finish();
rollback;
