-- Price replies, 29 Dec 2026 (no migration): the database takes the reply that says one saved range ONCE behind several varieties of the same price, with GST on top,
-- in en, te, hi and kn, the names said without the count the owner typed into them; it still refuses a name holding a unit word ("1 gram") and a range nobody saved.
-- All data is invented. THE CLOCK is pinned (app.outbox_now) to Monday 2026-10-05 14:00 IST.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.seed_t008();
select tests.seed_t009();
select app.operator_set_outbox(true);
select app.operator_register_scheduler('outsider@test.local');
select app.operator_enable_assistant((select slug from public.tenants where id = tests.tid('a')));

create function pg_temp.pin(p_instant timestamptz) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant::text);
end $fn$;
create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select md5(p) || md5(p || 'x') $$;
create function pg_temp.mk(p_label text) returns void language plpgsql as $$
begin
  insert into public.contacts (id, tenant_id, company_id, full_name, phone)
  values (tests.rid(p_label || '_c'), tests.tid('a'), tests.rid('a_company'), 'Contact ' || p_label, '+00 9' || lpad((abs(hashtext(p_label)) % 100000)::text, 5, '0'));
  insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid(p_label), tests.tid('a'), tests.rid('a_company'), tests.rid(p_label || '_c'));
  perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, tests.rid(p_label || '_c'), jsonb_build_object('version', 1, 'phone', pg_temp.h(p_label || '_p'))::text));
  perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_consent(%L, %L, 'whatsapp', 'granted', 'explicit_consent', 'web_form', 'form:price')$q$, tests.tid('a'), tests.rid(p_label || '_c')));
end $$;
create function pg_temp.inbound(p_lead text, p_body text) returns uuid language plpgsql as $$
declare v uuid := gen_random_uuid();
begin
  perform pg_temp.mk(p_lead);
  insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via) values (v, tests.tid('a'), tests.rid(p_lead), 'whatsapp', timestamptz '2026-10-05 13:55:00+05:30', p_body, 'manual');
  return v;
end $$;
create function pg_temp.price(p_enq uuid, p_text text, p_user text default 'outsider') returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.scheduler_price_reply_submit(%L, %L, 'en', null)::text$q$, p_enq, p_text)) $$;
create function pg_temp.o(p text) returns text language sql as $$ select case when p like 'ERR:%' then p else (p::jsonb) ->> 'outcome' end $$;
create function pg_temp.plain(p_enq uuid, p_text text) returns text language sql as $$
  select pg_temp.sc('outsider', format($q$select public.scheduler_auto_reply_submit(%L, %L, 'en', null, false)::text$q$, p_enq, p_text)) $$;
create function pg_temp.state(p_lead text) returns text language sql as $$
  select status || '/' || reason from public.outbox_messages where lead_id = tests.rid(p_lead) $$;

select pg_temp.pin(timestamptz '2026-10-05 14:00:00+05:30');
select pg_temp.sc('a_owner', format($q$select public.auto_reply_set(%L, true)::text$q$, tests.tid('a')));
insert into public.outbox_settings (tenant_id, auto_send_enabled, per_customer_daily_limit) values (tests.tid('a'), true, 5) on conflict (tenant_id) do update set auto_send_enabled = true;
insert into public.sell_lists (id, tenant_id, name, kind, created_by, gst_bps, gst_included) values (tests.rid('sar'), tests.tid('a'), 'Sarees', 'products', tests.uid('a_owner'), 500, false);
insert into public.sell_list_columns (id, tenant_id, list_id, key, label, type, role, billing_period, sort_order) values
  (tests.rid('sar_f'), tests.tid('a'), tests.rid('sar'), 'lo', 'From', 'rupees', 'price', 'from', 1),
  (tests.rid('sar_u'), tests.tid('a'), tests.rid('sar'), 'hi', 'Up to', 'rupees', 'price', 'up_to', 2);
insert into public.sell_list_rows (id, tenant_id, list_id, name, cells, created_by) values
  (tests.rid('s1'), tests.tid('a'), tests.rid('sar'), 'Lightweight kanchi border sarees - about 50 pieces', '{"lo": "150000", "hi": "10000000"}', tests.uid('a_owner')),
  (tests.rid('s2'), tests.tid('a'), tests.rid('sar'), 'Pure silk 4 cord sarees', '{"lo": "150000", "hi": "10000000"}', tests.uid('a_owner')),
  (tests.rid('s3'), tests.tid('a'), tests.rid('sar'), 'Semi silk self gold sarees', '{"lo": "150000", "hi": "10000000"}', tests.uid('a_owner')),
  (tests.rid('s4'), tests.tid('a'), tests.rid('sar'), 'Pure silk 1 gram and 2 gram sarees', '{"lo": "150000", "hi": "10000000"}', tests.uid('a_owner'));
create temp table pe (k text, id uuid);
insert into pe values ('en', pg_temp.inbound('l_en', 'price?')), ('en2', pg_temp.inbound('l_en2', 'what sarees do you have and what are the prices')), ('te', pg_temp.inbound('l_te', 'ధర ఎంత?')),
                      ('hi', pg_temp.inbound('l_hi', 'कीमत?')), ('kn', pg_temp.inbound('l_kn', 'ಬೆಲೆ ಎಷ್ಟು?')), ('g', pg_temp.inbound('l_g', 'price?')), ('x', pg_temp.inbound('l_x', 'price?'));
create function pg_temp.e(p text) returns uuid language sql as $$ select id from pe where k = p $$;

select is(pg_temp.o(pg_temp.price(pg_temp.e('en'), E'Hello! Here are some of our prices:\nLightweight kanchi border sarees, Pure silk 4 cord sarees, Semi silk self gold sarees: Rs 1,500 to Rs 1,00,000 + 5% GST\nWhich one would you like?')),
          'submitted', 'L1: one range said once behind three varieties, GST on top (en)');
select is(pg_temp.o(pg_temp.price(pg_temp.e('en2'), E'Hello! Here are some of our prices:\nLightweight kanchi border sarees, Pure silk 4 cord sarees, Semi silk self gold sarees: Rs 1,500 to Rs 1,00,000 + 5% GST\nWhich one would you like?')),
          'submitted', 'L3: the same for "what do you have"');
select is(pg_temp.o(pg_temp.price(pg_temp.e('te'), E'నమస్తే అండి! మా దగ్గర కొన్ని prices ఇలా ఉన్నాయి:\nLightweight kanchi border sarees, Pure silk 4 cord sarees, Semi silk self gold sarees: Rs 1,500 నుంచి Rs 1,00,000 వరకు + 5% GST\nమీకు ఏది కావాలి?')),
          'submitted', 'L4: Telugu');
select is(pg_temp.o(pg_temp.price(pg_temp.e('hi'), E'नमस्ते जी! हमारे कुछ रेट ये हैं:\nLightweight kanchi border sarees, Pure silk 4 cord sarees, Semi silk self gold sarees: Rs 1,500 से Rs 1,00,000 तक + 5% जीएसटी\nआपको इनमें से क्या चाहिए?')),
          'submitted', 'L5: Hindi');
select is(pg_temp.o(pg_temp.price(pg_temp.e('kn'), E'ನಮಸ್ತೆ! ನಮ್ಮ ಕೆಲವು ಬೆಲೆಗಳು ಇಲ್ಲಿವೆ:\nLightweight kanchi border sarees, Pure silk 4 cord sarees, Semi silk self gold sarees: Rs 1,500 ರಿಂದ Rs 1,00,000 ವರೆಗೆ + 5% ಜಿಎಸ್ಟಿ\nನಿಮಗೆ ಯಾವುದು ಬೇಕು?')),
          'submitted', 'L6: Kannada');
select is(pg_temp.state('l_en') || ' ' || pg_temp.state('l_te') || ' ' || pg_temp.state('l_hi') || ' ' || pg_temp.state('l_kn'), 'queued/auto_allowed queued/auto_allowed queued/auto_allowed queued/auto_allowed', 'L2: ...and each goes by itself (no money flag)');
select is(left(pg_temp.o(pg_temp.price(pg_temp.e('g'), E'Hello! Here is the price:\nPure silk 1 gram and 2 gram sarees: Rs 1,500 to Rs 1,00,000 + 5% GST\nWould you like to know anything else?')), 4),
          'ERR:', 'L7: a name with a unit word ("gram") is refused: the reply code never writes it');
select is(left(pg_temp.o(pg_temp.price(pg_temp.e('x'), E'Hello! Here are some of our prices:\nPure silk 4 cord sarees, Semi silk self gold sarees: Rs 1,500 to Rs 2,00,000 + 5% GST\nWhich one would you like?')), 4),
          'ERR:', 'L8: a range nobody saved is refused');
select * from finish();
rollback;
