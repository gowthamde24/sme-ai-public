-- Price replies (migration 20261231998864): when a customer asks about a price, the automatic reply may state the prices the shop wrote itself, exactly, and nothing else.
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
-- the shop's own words: one saree at Rs 12,500, an approved price fact with a range, and a wholesale tier that is never stated
insert into public.catalogue_items (id, tenant_id, name, fabric, colours, price_band, price_paise, active, created_by)
values (tests.rid('saree1'), tests.tid('a'), 'Kanchi silk, red', 'kanchi_pattu', array['red'], '10k_25k', 1250000, false, tests.uid('a_owner'));
insert into public.catalogue_items (id, tenant_id, name, fabric, colours, price_band, price_paise, active, created_by)
values (tests.rid('tea1'), tests.tid('a'), 'Masala tea', 'kanchi_pattu', array['red'], 'under_5k', 2000, false, tests.uid('a_owner')),
       (tests.rid('consult1'), tests.tid('a'), 'Consultation', 'kanchi_pattu', array['red'], 'under_5k', 40000, false, tests.uid('a_owner')),
       (tests.rid('dup1'), tests.tid('a'), 'Mysore silk', 'kanchi_pattu', array['red'], '5k_10k', 800000, false, tests.uid('a_owner')),
       (tests.rid('dup2'), tests.tid('a'), 'mysore silk ', 'kanchi_pattu', array['red'], '5k_10k', 850000, false, tests.uid('a_owner'));
set local session_replication_role = replica;   -- an item needs a photo before it is active: the test skips the photo
update public.catalogue_items set active = true where id in (tests.rid('saree1'), tests.rid('tea1'), tests.rid('consult1'), tests.rid('dup1'), tests.rid('dup2'));
update public.catalogue_items set gst_included = true where tenant_id = tests.tid('a');   -- 998869: a price is told only when the shop answered its GST (here: included)
set local session_replication_role = origin;
insert into public.knowledge_facts (id, tenant_id, kind, text, status, created_by, decided_by, decided_at)
values (tests.rid('fact1'), tests.tid('a'), 'price', 'Silk sarees from Rs 1,500 to Rs 1,00,000', 'approved', tests.uid('a_owner'), tests.uid('a_owner'), now()),
       (tests.rid('fact2'), tests.tid('a'), 'price', 'Cotton sarees from Rs 700', 'draft', tests.uid('a_owner'), null, null),
       (tests.rid('factb'), tests.tid('b'), 'price', 'Linen sarees Rs 2,222', 'approved', tests.uid('b_owner'), tests.uid('b_owner'), now());
insert into public.sell_lists (id, tenant_id, name, kind, created_by) values (tests.rid('fl'), tests.tid('a'), 'Fabric', 'products', tests.uid('a_owner'));
insert into public.sell_list_columns (id, tenant_id, list_id, key, label, type, role, billing_period) values (tests.rid('flc'), tests.tid('a'), tests.rid('fl'), 'per_metre', 'Price per metre', 'rupees', 'price', 'per_unit');
insert into public.sell_list_rows (id, tenant_id, list_id, name, cells, created_by) values (tests.rid('flr'), tests.tid('a'), tests.rid('fl'), 'Raw silk fabric', '{"per_metre": "45000"}', tests.uid('a_owner'));
update public.sell_lists set gst_included = true where id = tests.rid('fl');   -- 998869: the list's one GST answer
create temp table pe (k text, id uuid);
insert into pe values ('p1', pg_temp.inbound('p1', 'How much is the Kanchi silk saree?')), ('p2', pg_temp.inbound('p2', 'What is the price range of silk sarees?')),
                      ('p3', pg_temp.inbound('p3', 'Price of silk sarees?')), ('p4', pg_temp.inbound('p4', 'Rate please')), ('p5', pg_temp.inbound('p5', 'Do you have silk sarees?')),
                      ('p6', pg_temp.inbound('p6', 'how much?')), ('p7', pg_temp.inbound('p7', 'cost?')), ('p8', pg_temp.inbound('p8', 'price?')), ('p9', pg_temp.inbound('p9', 'Silk saree price?')),
                      ('p10', pg_temp.inbound('p10', 'कीमत क्या है?')),
                      ('p11', pg_temp.inbound('p11', 'What is the consultation fee?')), ('p12', pg_temp.inbound('p12', 'How much is tea?')), ('p13', pg_temp.inbound('p13', 'tea how much')), ('p14', pg_temp.inbound('p14', 'Mysore silk price?')), ('p15', pg_temp.inbound('p15', 'keemat batao')), ('p16', pg_temp.inbound('p16', 'raw silk yenta')), ('p17', pg_temp.inbound('p17', 'ಎಷ್ಟಕ್ಕೆ ಕೊಡ್ತೀರಾ'));
create function pg_temp.e(p text) returns uuid language sql as $$ select id from pe where k = p $$;

-- A. the parts
select is(app.reply_amounts('Rs 1,500 to Rs 1,00,000, open at 10:30'), array[1500, 100000]::bigint[], 'A1: amounts read with Indian commas; hours under 100 are not amounts');
select is(app.reply_amounts('₹१२,५००'), array[12500]::bigint[], 'A2: Indic digits are digits');
select ok(app.reply_amounts('about 1.5 lakh') is null, 'A3: a figure in lakh is never read as safe');
select ok(app.reply_amounts('Rs 1499.50') is null, 'A4: a decimal amount is never safe');
select ok(app.price_reply_amounts(tests.tid('a')) @> array[12500]::bigint[], 'A5: the catalogue price is the shop''s own');
select ok(not (app.price_reply_amounts(tests.tid('a')) && array[700, 1500, 100000, 2222]::bigint[]), 'A6: price facts (approved, draft, another shop''s) are not a source (PRICE-REPLIES names three)');
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'scheduler_price_reply_submit'
            and p.prosecdef and p.proconfig @> array['search_path=""'] and not has_function_privilege('anon', p.oid, 'execute')), 1::bigint, 'A7: SECURITY DEFINER, empty search_path, not for anon');
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname in ('reply_amounts', 'price_reply_amounts', 'price_reply_sources', 'outbox_flag_text')
            and (has_function_privilege('authenticated', p.oid, 'execute') or has_function_privilege('anon', p.oid, 'execute'))), 0::bigint, 'A8: the helpers are callable by no client role');

select ok((pg_temp.sc('outsider', format($q$select public.scheduler_price_reply_facts(%L)::text$q$, tests.tid('a'))))::jsonb -> 'items' @> '[{"name": "Kanchi silk, red", "rupees": 12500}]', 'A9: the scheduler reads the shop''s own prices for the prompt');
select is((pg_temp.sc('outsider', format($q$select public.scheduler_price_reply_facts(%L)::text$q$, tests.tid('a'))))::jsonb -> 'facts', '[]'::jsonb, 'A10: facts stay an empty list (the shape stays)');
select is(pg_temp.sc('a_owner', format($q$select public.scheduler_price_reply_facts(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'A11: only the scheduler reads it');

select is(app.reply_amounts('tea Rs 20, coffee ₹ 30, open 10 to 8'), array[20, 30]::bigint[], 'A12: a small amount counts when it carries a currency sign or word; hours do not');
select ok(not exists (select 1 from jsonb_array_elements((pg_temp.sc('outsider', format($q$select public.scheduler_price_reply_facts(%L)::text$q$, tests.tid('a'))))::jsonb -> 'items') i
                      where coalesce((i ->> 'tax_bps')::integer, 0) > 0 and (i ->> 'gst' is distinct from 'extra' or (i ->> 'gst_bps')::integer <> (i ->> 'tax_bps')::integer)),
          'A13: an item with tax on top is gst ''extra'' at its tax rate (998869: answerable only with "+ X% GST", never bare: A14)');
select ok(not exists (select 1 from jsonb_array_elements((pg_temp.sc('outsider', format($q$select public.scheduler_price_reply_facts(%L)::text$q$, tests.tid('a'))))::jsonb -> 'items') i
                      where coalesce((i ->> 'tax_bps')::integer, 0) > 0 and (i ->> 'rupees')::bigint = any (app.price_reply_amounts(tests.tid('a')))
                        and not exists (select 1 from jsonb_array_elements((pg_temp.sc('outsider', format($q$select public.scheduler_price_reply_facts(%L)::text$q$, tests.tid('a'))))::jsonb -> 'items') j
                                         where (j ->> 'answerable')::boolean and j ->> 'rupees' = i ->> 'rupees')), 'A14: ...and its amount is not accepted (unless an item without tax has the same)');
select ok((pg_temp.sc('outsider', format($q$select public.scheduler_price_reply_facts(%L)::text$q$, tests.tid('a'))))::jsonb -> 'items' -> 0 ? 'label'
          and (pg_temp.sc('outsider', format($q$select public.scheduler_price_reply_facts(%L)::text$q$, tests.tid('a'))))::jsonb -> 'items' -> 0 ? 'period', 'A15: each item carries its label and period');

-- B. asked, and only the shop's own amounts: it goes by itself
select is(pg_temp.o(pg_temp.price(pg_temp.e('p11'), 'The consultation fee is Rs 400.')), 'submitted', 'B5: a fee (clinics, schools)');
select is(pg_temp.state('p11'), 'queued/auto_allowed', 'B6: it goes by itself');
select is(pg_temp.o(pg_temp.price(pg_temp.e('p12'), 'Masala tea is Rs 20.')), 'submitted', 'B7: a small amount the shop wrote');
select is(pg_temp.state('p12'), 'queued/auto_allowed', 'B8: it goes by itself');
select ok(pg_temp.price(pg_temp.e('p13'), 'Masala tea is Rs 25.') like 'ERR:%', 'B9: a WRONG small amount is refused');
select ok(pg_temp.price(pg_temp.e('p14'), 'Mysore silk is Rs 8,000.') like 'ERR:%', 'B10: the same thing with two different amounts in the shop''s stores: held, not told');
select ok(not (app.price_reply_amounts(tests.tid('a')) && array[8000, 8500]::bigint[]), 'B11: neither of the two amounts is accepted');
select is(pg_temp.o(pg_temp.price(pg_temp.e('p15'), 'The red Kanchi silk is Rs 12,500.')), 'submitted', 'B12: "keemat batao" asks about a price');
select is(pg_temp.o(pg_temp.price(pg_temp.e('p16'), 'Raw silk fabric is Rs 450 per metre.')), 'submitted', 'B13: "yenta" asks; per metre is the unit the shop wrote for Rs 450');
select ok(pg_temp.price(pg_temp.e('p17'), 'The red Kanchi silk is Rs 12,500 per metre.') like 'ERR:%', 'B14: a unit the shop did not write for that amount is refused');
select is(pg_temp.o(pg_temp.price(pg_temp.e('p17'), 'The red Kanchi silk is Rs 12,500.')), 'submitted', 'B15: "ಎಷ್ಟಕ್ಕೆ" asks about a price');
select is(pg_temp.o(pg_temp.price(pg_temp.e('p1'), 'Our red Kanchi silk saree is Rs 12,500.')), 'submitted', 'B1: the price of a saree the shop wrote');
select is(pg_temp.state('p1'), 'queued/auto_allowed', 'B2: it goes by itself (the shop sends automatically)');
select ok(pg_temp.price(pg_temp.e('p2'), 'Our silk sarees range from Rs 1,500 up to Rs 1,00,000.') like 'ERR:%', 'B3: a range that stands only in a price fact is refused');
select ok(pg_temp.state('p2') is null, 'B4: nothing was submitted for it');

-- C. everything else: refused here (the reply code then submits it the normal way, held)
select ok(pg_temp.price(pg_temp.e('p3'), 'Silk sarees are Rs 12,000.') like 'ERR:%', 'C1: an amount the shop never wrote');
select ok(pg_temp.price(pg_temp.e('p3'), 'Silk sarees from Rs 1,501.') like 'ERR:%', 'C2: a range bound off by one');
select ok(pg_temp.price(pg_temp.e('p4'), 'Rs 12,500, and 10% discount today.') like 'ERR:%', 'C3: a discount');
select ok(pg_temp.price(pg_temp.e('p4'), 'Two sarees total Rs 25,000.') like 'ERR:%', 'C4: a total');
select ok(pg_temp.price(pg_temp.e('p6'), 'Wholesale rate is Rs 12,500.') like 'ERR:%', 'C5: a wholesale price');
select ok(pg_temp.price(pg_temp.e('p5'), 'Yes! The red Kanchi silk is Rs 12,500.') like 'ERR:%', 'C6: nobody asked about a price');
select ok(pg_temp.price(pg_temp.e('p7'), 'Linen sarees are Rs 2,222.') like 'ERR:%', 'C7: another shop''s price');
select ok(pg_temp.price(pg_temp.e('p7'), 'Cotton sarees from Rs 700.') like 'ERR:%', 'C8: a draft price fact');
select ok(pg_temp.price(pg_temp.e('p8'), 'Silk sarees are about 1 lakh.') like 'ERR:%', 'C9: an amount in lakh');
select ok(pg_temp.price(pg_temp.e('p8'), 'Our sarees are lovely, do visit.') like 'ERR:%', 'C10: a price reply without an amount');
select ok(pg_temp.price(pg_temp.e('p8'), 'Rs 12,500.', 'a_owner') like 'ERR:%', 'C11: only the scheduler');
select ok(pg_temp.price(pg_temp.e('p9'), 'The red Kanchi silk is Rs 12,500, we promise free delivery.') not like 'ERR:%', 'C12: a promise passes this check...');
select is(pg_temp.state('p9'), 'needs_approval/commitment', 'C13: ...and is held for a person as before');
select is(pg_temp.o(pg_temp.plain(pg_temp.e('p10'), 'The red Kanchi silk is Rs 12,500.')), 'submitted', 'D1: the same words through the normal submit...');
select is(pg_temp.state('p10'), 'needs_approval/money', 'D2: ...are held for a person, as before');
select * from finish();
rollback;
