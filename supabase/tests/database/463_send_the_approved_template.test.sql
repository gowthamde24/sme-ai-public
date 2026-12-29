-- What was approved is what goes (migration 20261231998804): a message made from a template remembers it and its values; paused = it fails; the purpose fallback is only for messages that never had one,
-- and never a marketing template without marketing consent.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.seed_t008();

create function pg_temp.pin(p_instant timestamptz) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant::text);
end $fn$;
select pg_temp.pin('2026-11-12T14:00:00+05:30');
create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select md5(p) || md5(p || 'x') $$;
select app.operator_register_channel_agent('x6@test.local');
select pg_temp.sc('a_owner', format($q$select public.whatsapp_account_save(%L, '200000000000001', '100000000000001', '+91 98765 43210', true, 'shop_a')$q$, tests.tid('a')));
select pg_temp.sc('a_owner', format($q$select public.whatsapp_account_set_status(%L, 'active')$q$, tests.tid('a')));
create temp table ct as select (pg_temp.sc('x6', format($q$select public.wa_ingest_inbound('100000000000001', 'wamid.C1', '0091234567831', 'Kavitha Gowda', 'text', 'Semi silk tissue price?', '2026-11-12T14:00:00+05:30', %L, 1, false)::text$q$, pg_temp.h('0091234567831'))))::jsonb as r;
create function pg_temp.lead() returns text language sql as $$ select r ->> 'lead_id' from ct $$;
create function pg_temp.contact() returns text language sql as $$ select r ->> 'contact_id' from ct $$;
create function pg_temp.mk(p_id text, p_name text, p_cat text, p_purpose text, p_body text, p_at timestamptz) returns void language plpgsql as $$
begin
  perform pg_temp.sc('a_owner', format($q$select public.wa_template_save(%L, %L, %L, 'en', %L, %L, %L, null)$q$, tests.rid(p_id), tests.tid('a'), p_name, p_cat, p_purpose, p_body));
  perform pg_temp.sc('a_owner', format($q$select public.wa_template_set_status(%L, %L, 'submitted')$q$, tests.tid('a'), tests.rid(p_id)));
  perform pg_temp.sc('a_owner', format($q$select public.wa_template_set_status(%L, %L, 'approved')$q$, tests.tid('a'), tests.rid(p_id)));
  update integrations.wa_templates set created_at = p_at where id = tests.rid(p_id);
end $$;
-- the OLDEST approved follow-up template is a marketing one: what the fallback used to take
select pg_temp.mk('t1', 'followup_nudge', 'marketing', 'followup', 'Hello {{1}}, new sarees are here at {{2}}. Come and see them.', '2026-10-01T10:00:00+05:30');
select pg_temp.mk('t2', 'continue_chat', 'utility', 'followup', 'Hi {{1}}, you contacted {{2}} about {{3}}. Reply here if you would like to continue.', '2026-10-02T10:00:00+05:30');
update public.platform_flags set enabled = true where key = 'outbox_enabled';
insert into public.lead_profiles (tenant_id, lead_id, language, need) values (tests.tid('a'), pg_temp.lead()::uuid, 'en', 'Kanjivaram sarees') on conflict (tenant_id, lead_id) do update set language = 'en', need = excluded.need;
create function pg_temp.send(p_msg text, p_tpl text) returns text language sql as $$
  select pg_temp.sc('a_owner', format($q$select public.conversation_template_send(%L, %L, %L, %L)::text$q$, tests.rid(p_msg), tests.tid('a'), pg_temp.lead(), tests.rid(p_tpl))) $$;
create function pg_temp.row(p_msg text) returns public.outbox_messages language sql as $$ select m from public.outbox_messages m where m.id = tests.rid(p_msg) $$;
create function pg_temp.ctx(p_msg text, p_at timestamptz default '2026-11-15T09:30:00+05:30') returns jsonb language sql as $$ select app.wa_send_context(pg_temp.row(p_msg), p_at) $$;
-- the words Meta would show: the template with the values the sender gets
create function pg_temp.goes(p_msg text) returns text language sql as $$
  select replace(replace(replace(c ->> 'body', '{{1}}', c -> 'variables' ->> 0), '{{2}}', c -> 'variables' ->> 1), '{{3}}', coalesce(c -> 'variables' ->> 2, '{{3}}')) from (select pg_temp.ctx(p_msg) -> 'template' as c) x $$;

-- A. the values are read back out of the words
select is(app.wa_template_values('Hi {{1}}, from {{2}}.', 'Hi Asha, from Shop, from A.', array[4, 12, 0]), array['Asha', 'Shop, from A'], 'A1 a value may hold the words around it');
select is(app.wa_template_values('Hi {{1}}, from {{2}}.', 'Hi Asha, from Shop.', array[4, 5, 0]), null::text[], 'A2 a length that does not fit gives nothing');
select is(app.wa_template_values('Hi {{1}}, from {{2}}.', 'Hello Asha, from Shop.', array[4, 4, 0]), null::text[], 'A3 other words give nothing');
select is(app.wa_template_values('{{2}}: hi {{1}} {{1}}', 'Shop: hi Asha Asha', array[4, 4, 0]), array['Asha', 'Shop'], 'A4 any order, a value twice');
select is(app.wa_template_values('{{2}}: hi {{1}} {{1}}', 'Shop: hi Asha Usha', array[4, 4, 0]), null::text[], 'A5 ... but the same one');
select is(app.wa_template_values('Hello.', 'Hello.', array[4, 4, 0]), '{}'::text[], 'A6 a template without values');
select is(app.wa_template_values(null, 'Hello.', array[4, 4, 0]), null::text[], 'A7 no template, nothing');
select is(app.wa_template_values('Hi {{1}}, about {{3}}.', 'Hi Asha, about sarees.', array[4, 4]), null::text[], 'A8 a value without a length: nothing');
select is(app.wa_template_values('నమస్కారం {{1}} గారు! {{2}} నుండి {{3}} గురించి.', 'నమస్కారం లక్ష్మి గారు! శ్రీ సిల్క్స్ 🌸 నుండి కంచి పట్టు 👩‍👧 గురించి.', array[char_length('లక్ష్మి'), char_length('శ్రీ సిల్క్స్ 🌸'), char_length('కంచి పట్టు 👩‍👧')]),
          array['లక్ష్మి', 'శ్రీ సిల్క్స్ 🌸', 'కంచి పట్టు 👩‍👧'], 'A9 Telugu and emoji');

-- B. picked in the chat, sent days later: the same words, whatever changed
select is(pg_temp.send('m1', 't2') like '{%', true, 'B1 a template is picked');
select is((pg_temp.row('m1')).wa_template_id, tests.rid('t2'), 'B2 the message remembers it');
create temp table made as select (pg_temp.row('m1')).body as b;
select is(pg_temp.goes('m1'), (select b from made), 'B3 what goes is what was made');
select is(pg_temp.send('m1', 't2')::jsonb ->> 'replayed', 'true', 'B4 the same id again is the same message');
select is(pg_temp.goes('m1'), (select b from made), 'B5 ... and it changes nothing');
update public.lead_profiles set need = 'cotton sarees' where lead_id = pg_temp.lead()::uuid;
select is(pg_temp.goes('m1'), (select b from made), 'B6 they asked about something else since: the approved words go');
update public.contacts set full_name = 'Kavya Gowda' where id = pg_temp.contact()::uuid;
select is(pg_temp.goes('m1'), (select b from made), 'B7 their name changed: the approved words go');
update public.tenants set name = 'Another Shop Name' where id = tests.tid('a');
select is(pg_temp.goes('m1'), (select b from made), 'B8 the business name changed: the approved words go');
select is(pg_temp.ctx('m1') -> 'template' ->> 'name', 'continue_chat', 'B9 ... with the template that was picked, not the older marketing one');

-- C. the template is paused, or its words change: nothing goes
update integrations.wa_templates set status = 'paused' where id = tests.rid('t2');
select is(pg_temp.ctx('m1') -> 'template', 'null'::jsonb, 'C1 paused: no template (the sender marks it failed), and not another one');
select is(pg_temp.ctx('m1', '2026-11-12T15:00:00+05:30') ->> 'window_open', 'false', 'C2 ... inside the 24 hours its words do not go as plain text either');
update integrations.wa_templates set status = 'approved' where id = tests.rid('t2');
select is(pg_temp.ctx('m1', '2026-11-12T15:00:00+05:30') ->> 'window_open', 'true', 'C3 (control) approved: inside the 24 hours the words go');
update integrations.wa_templates set body = 'Hi {{1}}, {{2}} here about {{3}}. Reply to continue.' where id = tests.rid('t2');
select is(pg_temp.ctx('m1') -> 'template', 'null'::jsonb, 'C4 the template has other words now: nothing goes');
update integrations.wa_templates set body = 'Hi {{1}}, you contacted {{2}} about {{3}}. Reply here if you would like to continue.' where id = tests.rid('t2');
select is(pg_temp.goes('m1'), (select b from made), 'C5 (control) as it was');
select is((pg_temp.row('m1')).status, 'needs_approval', 'C6 (the setup) it still waits for its OK');
select is(pg_temp.sc('a_owner', format($q$select public.outbox_edit(%L, %L, 'Hi, please call us about the sarees.')::text$q$, tests.tid('a'), tests.rid('m1'))) like '{%', true, 'C7 the Owner edits the words');
select is(pg_temp.ctx('m1') -> 'template', 'null'::jsonb, 'C8 ... a template cannot carry them: nothing goes when the 24 hours are over');
select is(pg_temp.ctx('m1', '2026-11-12T15:00:00+05:30') ->> 'window_open', 'true', 'C9 ... inside the 24 hours the Owner''s words go');

-- D. marketing consent is asked when it goes
select is(pg_temp.sc('a_owner', format($q$select public.marketing_consent_set(%L, %L, 'said yes in shop')::text$q$, tests.tid('a'), pg_temp.contact())) like '%granted%', true, 'D1 the customer agreed to marketing');
select is(pg_temp.send('m2', 't1') like '{%', true, 'D2 the marketing template can be picked');
select is(pg_temp.ctx('m2') -> 'template' ->> 'name', 'followup_nudge', 'D3 it goes');
select pg_temp.sc('a_owner', format($q$select public.marketing_consent_withdraw(%L, %L)::text$q$, tests.tid('a'), pg_temp.contact()));
select is(pg_temp.ctx('m2') -> 'template', 'null'::jsonb, 'D4 withdrawn since: it does not');
select is(pg_temp.ctx('m2', '2026-11-12T15:00:00+05:30') ->> 'window_open', 'false', 'D5 ... nor its words as plain text');

-- E. a message that never had a template: the fallback by purpose, never a marketing one without consent
select pg_temp.sc('a_owner', format($q$select public.outbox_submit(%L, %L, %L, 'whatsapp', 'We are here if you need us.', 'en', 'followup', 'system')::text$q$, tests.rid('m3'), tests.tid('a'), pg_temp.lead()));
select is((pg_temp.row('m3')).wa_template_id, null::uuid, 'E1 an automatic follow-up has no template of its own');
select is(pg_temp.ctx('m3') -> 'template' ->> 'name', 'continue_chat', 'E2 it takes the approved utility template, not the older marketing one');
update integrations.wa_templates set status = 'paused' where id = tests.rid('t2');
select is(pg_temp.ctx('m3') -> 'template', 'null'::jsonb, 'E3 only the marketing one is left: nothing goes');
select pg_temp.sc('a_owner', format($q$select public.marketing_consent_set(%L, %L, 'said yes again')::text$q$, tests.tid('a'), pg_temp.contact()));
select is(pg_temp.ctx('m3') -> 'template' ->> 'name', 'followup_nudge', 'E4 with marketing consent it may be used, as before');
update integrations.wa_templates set status = 'approved' where id = tests.rid('t2');

-- G. words a person wrote or approved: never another template's words in their place
select pg_temp.mk('t3', 'lead_ack', 'utility', 'order_status', 'Hello {{1}}, there is news about your order at {{2}}. Reply here to know more.', '2026-10-03T10:00:00+05:30');
create function pg_temp.sub(p_msg text, p_text text, p_cat text, p_source text) returns text language sql as $$
  select pg_temp.sc('a_owner', format($q$select public.outbox_submit(%L, %L, %L, 'whatsapp', %L, 'en', %L, %L)::text$q$, tests.rid(p_msg), tests.tid('a'), pg_temp.lead(), p_text, p_cat, p_source)) $$;
select is(pg_temp.sub('g1', 'Please pay here: https://pay.example.test/l/1', 'order_status', 'owner') like '{%', true, 'G1 (the setup) a payment link');
select is(pg_temp.ctx('g1') -> 'template', 'null'::jsonb, 'G2 after the 24 hours it fails: the order template would go without the link');
select is(pg_temp.ctx('g1', '2026-11-12T15:00:00+05:30') ->> 'window_open', 'true', 'G3 ... inside them the link goes');
select is(pg_temp.sub('g2', 'We kept the blue one for you.', 'followup', 'owner') like '{%', true, 'G4 (the setup) a typed message');
select is(pg_temp.ctx('g2') -> 'template', 'null'::jsonb, 'G5 ... never another template''s words');
select is(pg_temp.sub('g3', 'Shall we call you this week?', 'followup', 'assistant') like '{%', true, 'G6 (the setup) the approved words of a job');
select is(pg_temp.ctx('g3') -> 'template', 'null'::jsonb, 'G7 ... neither');
select is(pg_temp.sub('g4', 'Your order is on its way.', 'order_status', 'system') like '{%', true, 'G8 (the setup) an automatic order update');
select is(pg_temp.ctx('g4') -> 'template' ->> 'name', 'lead_ack', 'G9 ... takes the approved template of its kind, as before');
select pg_temp.mk('t4', 'shop_news', 'utility', 'order_status', 'News from our shop: {{1}} Reply STOP to stop these messages.', '2026-10-04T10:00:00+05:30');
select is(pg_temp.ctx('g1') -> 'template', 'null'::jsonb, 'G10 a template with one variable does not take the shop''s own words either');
select pg_temp.mk('t5', 'payment_reminder', 'utility', 'info', 'Hello {{1}}, a small reminder that a payment is pending with us. Reply here if you have already paid.', '2026-10-05T10:00:00+05:30');
select is(pg_temp.sub('g5', 'Yes, the blue saree is in stock.', 'info', 'assistant') like '{%', true, 'G11 (the setup) an answer in the assistant''s own words');
select is(pg_temp.ctx('g5') -> 'template', 'null'::jsonb, 'G11b ... never becomes a payment reminder');
select is(pg_temp.ctx('g4') -> 'template' ->> 'name', 'lead_ack', 'G12 ... an automatic one still takes the oldest');

-- H. an automatic message never goes inside a template the business wrote itself (migration 20261231998885)
update integrations.wa_templates set status = 'paused' where id = tests.rid('t3');
select is((select w.status || '/' || w.name from integrations.wa_templates w where w.id = tests.rid('t4')), 'approved/shop_news', 'H1 (the setup) only the business''s own words are left for an order update');
select is(pg_temp.ctx('g4') -> 'template', 'null'::jsonb, 'H2 ... they do not take the automatic message: nothing goes');
select is(pg_temp.ctx('g4', '2026-11-12T15:00:00+05:30') ->> 'window_open', 'true', 'H3 ... inside the 24 hours its words go as they are');
select pg_temp.mk('t6', 'our_visit_words', 'utility', 'visit', 'Hello {{1}}, we are open on Sunday too. Reply here to know more.', '2026-10-01T09:00:00+05:30');
select pg_temp.mk('t7', 'our_visit_words_two', 'utility', 'visit', 'Hello {{1}}, {{2}} has moved to the main road. Reply here to know more.', '2026-10-01T09:30:00+05:30');
select is(pg_temp.sub('h1', 'Your visit is tomorrow at eleven.', 'visit', 'system') like '{%', true, 'H4 (the setup) an automatic visit reminder');
select is(pg_temp.ctx('h1') -> 'template', 'null'::jsonb, 'H5 neither one with only the name nor one with the name and the business is used for it');
select pg_temp.mk('t8', 'visit_booked', 'utility', 'visit', 'Hello {{1}}, your visit is noted. Reply here to change the time.', '2026-10-01T09:40:00+05:30');
select is(pg_temp.ctx('h1') -> 'template', 'null'::jsonb, 'H6 nor one of ours whose words were changed so that the business''s name is gone: the whole message would stand in {{1}}');
select pg_temp.mk('t9', 'visit_confirmation', 'utility', 'visit', 'Hello {{1}}, thank you! {{2}} is looking forward to your visit. See you soon.', '2026-10-06T10:00:00+05:30');
select is(pg_temp.ctx('h1') -> 'template' ->> 'name', 'visit_confirmation', 'H7 one of ours is, though it is the youngest');
select is(jsonb_array_length(pg_temp.ctx('h1') -> 'template' -> 'variables'), 2, 'H8 ... with the name and the business as its values');
select is(pg_temp.send('h2', 't6') like '{%', true, 'H9 a person may still pick the business''s own words in the chat');
select is(pg_temp.ctx('h2') -> 'template' -> 'variables' ->> 0, (select app.wa_first_name(pg_temp.contact()::uuid, 'en')), 'H10 ... they go with the name in them');
select is(jsonb_array_length(pg_temp.ctx('h2') -> 'template' -> 'variables'), 1, 'H11 ... and nothing else');

select pg_temp.mk('t10', 'missed_call_followup', 'utility', 'info', 'Hello {{1}}, {{2}} tried to call you but could not reach you. Reply here and we will call back.', '2026-10-06T11:00:00+05:30');
select is(pg_temp.sub('h3', 'We are closed on Monday.', 'info', 'system') like '{%', true, 'H12 (the setup) an automatic message of the kind info');
select is(pg_temp.ctx('h3') -> 'template', 'null'::jsonb, 'H13 it never says "we tried to call you": no template fits it');

-- F. waiting since before the migration, and no template has its words: the empty id
update public.outbox_messages set wa_template_id = '00000000-0000-0000-0000-000000000000', wa_template_lengths = null where id = tests.rid('m1');
select is(pg_temp.ctx('m1') -> 'template', 'null'::jsonb, 'F1 it fails, it does not take another template');
select is(pg_temp.ctx('m1', '2026-11-12T15:00:00+05:30') ->> 'window_open', 'true', 'F2 inside the 24 hours the words the person approved go, as before');
select is((select count(*)::int from pg_proc p where p.pronamespace = 'app'::regnamespace and p.proname in ('wa_template_values', 'wa_template_value_lengths') and (has_function_privilege('authenticated', p.oid, 'execute') or has_function_privilege('service_role', p.oid, 'execute'))), 0, 'F3 no role calls the helpers');

select * from finish();
rollback;
