-- GST fields and price replies (migration 20261231998869): GST rate, GST included and minimum quantity on catalogue items and entries, one GST answer per list (one save,
-- shop-wide), and automatic price replies that tell a price only when its GST is answered ("+ X% GST" behind the amount when extra), hold the rest with a reason, and do not
-- read Lakshmi as lakh. All data is invented.
-- THE CLOCK is pinned (app.outbox_now) to Monday 2026-10-05 14:00 IST.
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
create function pg_temp.save(p_req text, p_items text, p_user text default 'a_owner', p_tenant text default 'a', p_aal text default 'aal2') returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.price_quote_fields_set(%L, %L, %L::jsonb)::text$q$, tests.tid(p_tenant), tests.rid(p_req), p_items), p_aal) $$;
create function pg_temp.shop(p_preview boolean, p_inc text, p_bps text, p_replace text default 'false', p_user text default 'a_owner', p_aal text default 'aal2') returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.prices_gst_shop(p_tenant_id => %L, p_preview => %L, p_gst_included => %s, p_gst_bps => %s, p_replace_answered => %s)::text$q$, tests.tid('a'), p_preview, p_inc, p_bps, p_replace), p_aal) $$;
create function pg_temp.j(p text, k text) returns text language sql as $$ select case when p like 'ERR:%' then p else (p::jsonb) ->> k end $$;
create function pg_temp.res(p text, i int) returns text language sql as $$ select case when p like 'ERR:%' then p else (p::jsonb) -> 'items' -> i ->> 'result' end $$;
create function pg_temp.why(p text, i int) returns text language sql as $$ select case when p like 'ERR:%' then p else (p::jsonb) -> 'items' -> i ->> 'reason' end $$;
create function pg_temp.f(p_id text) returns text language sql as $$
  select coalesce((select concat_ws('/', coalesce(gst_bps::text, '-'), coalesce(gst_included::text, '-'), coalesce(min_qty::text, '-')) from public.catalogue_items where id = tests.rid(p_id)),
                  (select concat_ws('/', coalesce(gst_bps::text, '-'), coalesce(gst_included::text, '-'), coalesce(min_qty::text, '-')) from public.sell_entries where id = tests.rid(p_id))) $$;
create function pg_temp.facts() returns jsonb language sql as $$ select (pg_temp.sc('outsider', format($q$select public.scheduler_price_reply_facts(%L)::text$q$, tests.tid('a'))))::jsonb $$;
create function pg_temp.item(p_name text) returns jsonb language sql as $$ select i from jsonb_array_elements(pg_temp.facts() -> 'items') i where i ->> 'name' = p_name limit 1 $$;

select pg_temp.pin(timestamptz '2026-10-05 14:00:00+05:30');
select pg_temp.sc('a_owner', format($q$select public.auto_reply_set(%L, true)::text$q$, tests.tid('a')));
insert into public.outbox_settings (tenant_id, auto_send_enabled, per_customer_daily_limit) values (tests.tid('a'), true, 5) on conflict (tenant_id) do update set auto_send_enabled = true;

-- ===== A. the three fields and their saves =====
insert into public.catalogue_items (id, tenant_id, name, fabric, colours, price_band, price_paise, active, created_by)
values (tests.rid('c1'), tests.tid('a'), 'Kanchi silk, red', 'kanchi_pattu', array['red'], '10k_25k', 1250000, false, tests.uid('a_owner')),
       (tests.rid('cb'), tests.tid('b'), 'Other shop saree', 'kanchi_pattu', array['red'], '10k_25k', 900000, false, tests.uid('b_owner'));
insert into public.sell_entries (id, tenant_id, style, name, data, created_by) values
  (tests.rid('e1'), tests.tid('a'), 'services', 'Blouse stitching', '{"price_paise": 50000}', tests.uid('a_owner')),
  (tests.rid('e2'), tests.tid('a'), 'courses', 'Saree draping class', '{"fee_paise": 150000}', tests.uid('a_owner')),
  (tests.rid('e3'), tests.tid('a'), 'pricelist', 'Wholesale', '{}', tests.uid('a_owner'));
insert into public.sell_entries (id, tenant_id, style, name, data, created_by, removed_at) values
  (tests.rid('e4'), tests.tid('a'), 'services', 'Old service', '{"price_paise": 10000}', tests.uid('a_owner'), now());

select is(pg_temp.f('c1') || ' ' || pg_temp.f('e1'), '-/-/- -/-/-', 'A1: a row says nothing until the Owner says it (NULL, never defaulted)');
select throws_ok(format($q$update public.catalogue_items set gst_bps = 10001 where id = %L$q$, tests.rid('c1')), '23514', null, 'A2: a rate above 100% is refused by the table');
select throws_ok(format($q$update public.sell_entries set min_qty = 0 where id = %L$q$, tests.rid('e1')), '23514', null, 'A3: a minimum quantity under 1 is refused by the table');

create temp table out1 as select pg_temp.save('q1', format('[{"kind":"catalogue","id":"%s","gst_bps":500,"gst_included":false,"min_qty":null},{"kind":"entry","id":"%s","gst_bps":1800,"gst_included":true,"min_qty":2},{"kind":"entry","id":"%s","gst_bps":null,"gst_included":null,"min_qty":null}]',
                                                    tests.rid('c1'), tests.rid('e1'), tests.rid('e2'))) as v;
select is(pg_temp.j((select v from out1), 'ok'), 'true', 'A4: the Owner saves GST fields for an item and two entries');
select is(array[pg_temp.res((select v from out1), 0), pg_temp.res((select v from out1), 1), pg_temp.res((select v from out1), 2)], array['saved', 'saved', 'unchanged'], 'A5: saved, saved, unchanged');
select is(pg_temp.f('c1') || ' ' || pg_temp.f('e1'), '500/false/- 1800/true/2', 'A6: the three fields are written');
select is((select price_paise from public.catalogue_items where id = tests.rid('c1')), 1250000::bigint, 'A7: the price is untouched');
select is((select data from public.sell_entries where id = tests.rid('e1')), '{"price_paise": 50000}'::jsonb, 'A8: the entry''s data is untouched');
select ok(exists (select 1 from public.audit_events a where a.entity_id = tests.rid('c1') and a.action = 'catalogue_item.update' and a.new_values ->> 'gst_bps' = '500'), 'A9: audited as an item update');
select is(pg_temp.j(pg_temp.save('q1', format('[{"kind":"catalogue","id":"%s","gst_bps":500,"gst_included":false,"min_qty":null},{"kind":"entry","id":"%s","gst_bps":1800,"gst_included":true,"min_qty":2},{"kind":"entry","id":"%s","gst_bps":null,"gst_included":null,"min_qty":null}]',
                                          tests.rid('c1'), tests.rid('e1'), tests.rid('e2'))), 'replayed'), 'true', 'A10: the same request again answers the saved result');
select is(pg_temp.save('q1', format('[{"kind":"catalogue","id":"%s","gst_bps":0,"gst_included":null,"min_qty":null}]', tests.rid('c1'))), 'ERR:22023', 'A11: the same request id with other rows is refused');
select is(pg_temp.f('c1'), '500/false/-', 'A12: ...and nothing changed');

create temp table out2 as select pg_temp.save('q2', format('[{"kind":"catalogue","id":"%s","gst_bps":1200,"gst_included":true,"min_qty":null},{"kind":"entry","id":"%s","gst_bps":500,"gst_included":true,"min_qty":null}]', tests.rid('c1'), tests.rid('e3'))) as v;
select is(pg_temp.j((select v from out2), 'ok'), 'false', 'A13: one bad row: nothing is saved');
select is(pg_temp.why((select v from out2), 1), 'not_a_price_row', 'A14: a price-list entry is refused, and the answer says which row');
select is(pg_temp.res((select v from out2), 0), 'not_saved', 'A15: the good row says not_saved');
select is(pg_temp.f('c1'), '500/false/-', 'A16: the item did not change');
select is(pg_temp.why(pg_temp.save('q3', format('[{"kind":"catalogue","id":"%s","gst_bps":10001,"gst_included":null,"min_qty":null}]', tests.rid('c1'))), 0), 'invalid_rate', 'A17: a rate above 10000 bps');
select is(pg_temp.why(pg_temp.save('q4', format('[{"kind":"catalogue","id":"%s","gst_bps":null,"gst_included":null,"min_qty":0}]', tests.rid('c1'))), 0), 'invalid_min_qty', 'A18: a minimum quantity of 0');
select is(pg_temp.why(pg_temp.save('q5', format('[{"kind":"catalogue","id":"%s","gst_bps":500,"gst_included":true,"min_qty":null}]', tests.rid('cb'))), 0), 'not_found', 'A19: another shop''s item is not found');
select is(pg_temp.f('cb'), '-/-/-', 'A20: ...and unchanged');
select is(pg_temp.why(pg_temp.save('q6', format('[{"kind":"entry","id":"%s","gst_bps":500,"gst_included":true,"min_qty":null}]', tests.rid('e4'))), 0), 'removed', 'A21: a removed entry');
select is(pg_temp.why(pg_temp.save('q7', format('[{"kind":"catalogue","id":"%s","gst_bps":500,"gst_included":true,"min_qty":null},{"kind":"catalogue","id":"%s","gst_bps":0,"gst_included":true,"min_qty":null}]', tests.rid('c1'), tests.rid('c1'))), 1), 'duplicate', 'A22: the same row twice in one save');
select is(pg_temp.save('q8', format('[{"kind":"catalogue","id":"%s"}]', tests.rid('c1'))), 'ERR:22023', 'A23: a row must say at least one field');
select is(pg_temp.save('q8', format('[{"kind":"list","id":"%s","min_qty":null}]', tests.rid('c1'))), 'ERR:22023', 'A23b: a list row with only min_qty says nothing');
-- #1854 review: a left-out key keeps the saved value, an explicit null clears it
create temp table out10 as select pg_temp.save('q10', format('[{"kind":"catalogue","id":"%s","min_qty":3}]', tests.rid('c1'))) as v;
select is(pg_temp.f('c1'), '500/false/3', 'A23c: only min_qty given: the GST answer stays');
select is(((select v from out10)::jsonb -> 'items' -> 0 ->> 'gst_bps') || '/' || ((select v from out10)::jsonb -> 'items' -> 0 ->> 'gst_included'), '500/false', 'A23d: the answer gives the values after the save');
select is(pg_temp.j(pg_temp.save('q11', format('[{"kind":"catalogue","id":"%s","gst_included":true}]', tests.rid('c1'))), 'ok'), 'true', 'A23e: only gst_included given...');
select is(pg_temp.f('c1'), '500/true/3', 'A23f: ...the rate and the minimum quantity stay');
select is(pg_temp.j(pg_temp.save('q12', format('[{"kind":"catalogue","id":"%s","min_qty":null,"gst_included":false}]', tests.rid('c1'))), 'ok'), 'true', 'A23g: an explicit null...');
select is(pg_temp.f('c1'), '500/false/-', 'A23h: ...clears min_qty');
select is(pg_temp.save('q8', format('[{"kind":"list_row","id":"%s","gst_bps":500,"gst_included":true,"min_qty":null}]', tests.rid('c1'))), 'ERR:22023', 'A24: only catalogue items and entries');
select is(pg_temp.save('q8', '[]'), 'ERR:22023', 'A25: an empty save is refused');
select is(pg_temp.save('q8', (select jsonb_agg(jsonb_build_object('kind', 'catalogue', 'id', tests.rid('c1'), 'gst_bps', null, 'gst_included', null, 'min_qty', null))::text from generate_series(1, 101))), 'ERR:22023', 'A26: more than 100 rows is refused');
select is(pg_temp.save('q9', format('[{"kind":"catalogue","id":"%s","gst_bps":0,"gst_included":null,"min_qty":null}]', tests.rid('c1')), 'a_admin'), 'ERR:42501', 'A27: an Admin cannot');
select is(pg_temp.save('q9', format('[{"kind":"catalogue","id":"%s","gst_bps":0,"gst_included":null,"min_qty":null}]', tests.rid('c1')), 'a_sales'), 'ERR:42501', 'A28: Sales cannot');
select is(pg_temp.save('q9', format('[{"kind":"catalogue","id":"%s","gst_bps":0,"gst_included":null,"min_qty":null}]', tests.rid('c1')), 'a_viewer'), 'ERR:42501', 'A29: a Viewer cannot');
select is(pg_temp.save('q9', format('[{"kind":"catalogue","id":"%s","gst_bps":0,"gst_included":null,"min_qty":null}]', tests.rid('c1')), 'b_owner', 'a'), 'ERR:42501', 'A30: another shop''s Owner cannot');
select is(pg_temp.save('q9', format('[{"kind":"catalogue","id":"%s","gst_bps":0,"gst_included":null,"min_qty":null}]', tests.rid('c1')), 'a_owner', 'a', 'aal1'), 'ERR:SM306', 'A31: the Owner with a second factor must use it (SM306)');
select is(pg_temp.f('c1'), '500/false/-', 'A32: none of them changed anything');
select ok(not has_table_privilege('authenticated', 'workspace.price_field_saves', 'select') and not has_table_privilege('anon', 'workspace.price_field_saves', 'select')
          and (select relrowsecurity and relforcerowsecurity from pg_class where oid = 'workspace.price_field_saves'::regclass), 'A33: the repeat memory: no client privilege, RLS on and forced');
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname in ('price_quote_fields_set', 'prices_gst_shop')
            and p.prosecdef and p.proconfig @> array['search_path=""'] and not has_function_privilege('anon', p.oid, 'execute') and has_function_privilege('authenticated', p.oid, 'execute')), 2::bigint,
          'A34: both saves are SECURITY DEFINER, empty search_path, for signed-in users only');

-- lists: one GST answer per list
insert into public.sell_lists (id, tenant_id, name, kind, created_by) values
  (tests.rid('la'), tests.tid('a'), 'Fabric by metre', 'products', tests.uid('a_owner')), (tests.rid('lt'), tests.tid('a'), 'Colours only', 'products', tests.uid('a_owner')),
  (tests.rid('lb'), tests.tid('b'), 'Other shop list', 'products', tests.uid('b_owner'));
insert into public.sell_lists (id, tenant_id, name, kind, created_by, removed_at) values (tests.rid('lr'), tests.tid('a'), 'Old list', 'products', tests.uid('a_owner'), now());
insert into public.sell_list_columns (id, tenant_id, list_id, key, label, type, role, billing_period) values
  (tests.rid('la_p'), tests.tid('a'), tests.rid('la'), 'price', 'Price per metre', 'rupees', 'price', 'per_unit'),
  (tests.rid('lt_c'), tests.tid('a'), tests.rid('lt'), 'colour', 'Colour', 'text', null, null),
  (tests.rid('lr_p'), tests.tid('a'), tests.rid('lr'), 'price', 'Price', 'rupees', 'price', 'one_time');
insert into public.sell_list_rows (id, tenant_id, list_id, name, cells, created_by, active) values
  (tests.rid('la_1'), tests.tid('a'), tests.rid('la'), 'Raw silk', '{"price": "45000"}', tests.uid('a_owner'), true),
  (tests.rid('la_2'), tests.tid('a'), tests.rid('la'), 'Tussar silk', '{"price": "55000"}', tests.uid('a_owner'), true),
  (tests.rid('la_3'), tests.tid('a'), tests.rid('la'), 'No price yet', '{}', tests.uid('a_owner'), true),
  (tests.rid('la_4'), tests.tid('a'), tests.rid('la'), 'Hidden silk', '{"price": "65000"}', tests.uid('a_owner'), false),
  (tests.rid('lt_1'), tests.tid('a'), tests.rid('lt'), 'Red', '{"colour": "red"}', tests.uid('a_owner'), true);
create function pg_temp.lf(p_id text) returns text language sql as $$
  select concat_ws('/', coalesce(gst_bps::text, '-'), coalesce(gst_included::text, '-')) from public.sell_lists where id = tests.rid(p_id) $$;
select is(pg_temp.j(pg_temp.save('ql1', format('[{"kind":"list","id":"%s","gst_bps":500,"gst_included":false}]', tests.rid('la'))), 'ok'), 'true', 'A47: the Owner saves a list''s one GST answer (min_qty may be left out)');
select is(pg_temp.lf('la'), '500/false', 'A48: ...written on the list');
select is(pg_temp.why(pg_temp.save('ql2', format('[{"kind":"list","id":"%s","gst_bps":500,"gst_included":true,"min_qty":5}]', tests.rid('la'))), 0), 'not_for_a_list', 'A49: a list takes no minimum quantity');
select is(pg_temp.j(pg_temp.save('ql3', format('[{"kind":"list","id":"%s","gst_bps":0,"gst_included":null,"min_qty":null}]', tests.rid('la'))), 'ok'), 'true', 'A50: min_qty null is fine for a list');
select is(pg_temp.why(pg_temp.save('ql4', format('[{"kind":"list","id":"%s","gst_bps":500,"gst_included":true}]', tests.rid('lr'))), 0), 'removed', 'A51: a removed list');
select is(pg_temp.why(pg_temp.save('ql5', format('[{"kind":"list","id":"%s","gst_bps":500,"gst_included":true}]', tests.rid('lb'))), 0), 'not_found', 'A52: another shop''s list is not found');
select is(pg_temp.save('ql6', format('[{"kind":"list","id":"%s","gst_bps":500,"gst_included":true}]', tests.rid('la')), 'a_admin'), 'ERR:42501', 'A53: an Admin cannot');
select is(pg_temp.save('ql6', format('[{"kind":"list","id":"%s","gst_bps":500,"gst_included":true}]', tests.rid('la')), 'a_owner', 'a', 'aal1'), 'ERR:SM306', 'A54: the Owner with a second factor must use it');
select is(pg_temp.lf('la') || ' ' || pg_temp.lf('lb'), '0/- -/-', 'A55: nothing else changed');

-- shop-wide: the one GST question (fills only unanswered rows, never touches min_qty; #1854 review)
update public.sell_entries set min_qty = 10 where id = tests.rid('e2');   -- a wholesale minimum on a row whose GST is unanswered
create temp table counts as select
  (select count(*) from public.catalogue_items where tenant_id = tests.tid('a') and gst_included is null and gst_bps is null) as cat_open,
  (select count(*) from public.sell_entries where tenant_id = tests.tid('a') and removed_at is null and style <> 'pricelist' and gst_included is null and gst_bps is null) as ent_open,
  (select count(*) from public.catalogue_items where tenant_id = tests.tid('a')) as cat,
  (select count(*) from public.sell_entries where tenant_id = tests.tid('a') and removed_at is null and style <> 'pricelist') as ent,
  (select count(*) from public.catalogue_items where tenant_id = tests.tid('a') and (gst_included is not null or gst_bps is not null))
   + (select count(*) from public.sell_entries where tenant_id = tests.tid('a') and removed_at is null and style <> 'pricelist' and (gst_included is not null or gst_bps is not null)) + 1 as answered;
select ok((select cat_open < cat and ent_open < ent and ent_open > 0 from counts), 'A35a: (the setup: some rows answered, some not)');
select is(pg_temp.shop(true, 'true', 'null'),
          jsonb_build_object('ok', true, 'preview', true, 'replace_answered', false, 'catalogue', (select cat_open from counts), 'entries', (select ent_open from counts), 'lists', 0,
                             'list_prices', 0, 'already_answered', (select answered from counts))::text,
          'A35: the preview counts only the rows whose GST is unanswered, and how many are already answered (the list with prices is answered: rate 0)');
select is(pg_temp.f('c1') || ' ' || pg_temp.f('e2') || ' ' || pg_temp.lf('la'), '500/false/- -/-/10 0/-', 'A36: the preview writes nothing');
select is(pg_temp.j(pg_temp.shop(false, 'true', 'null'), 'changed')::jsonb ->> 'entries', (select ent_open::text from counts), 'A37: the save sets the unanswered rows');
select is(pg_temp.f('c1') || ' ' || pg_temp.f('e1') || ' ' || pg_temp.lf('la'), '500/false/- 1800/true/2 0/-', 'A38: answers already given stay (Linen at + 12% does not become "included")');
select is(pg_temp.f('e2'), '-/true/10', 'A38b: the minimum quantity stays: a wholesale price is never told by itself after the shop''s answer');
select is(pg_temp.f('e3') || ' ' || pg_temp.f('e4') || ' ' || pg_temp.f('cb'), '-/-/- -/-/- -/-/-', 'A39: the price-list entry, the removed entry and the other shop are untouched');
select is(pg_temp.j(pg_temp.shop(true, 'false', '500', 'true'), 'catalogue'), (select cat::text from counts), 'A56a: replace_answered: the preview counts every row');
select is(pg_temp.j(pg_temp.shop(false, 'false', '500', 'true'), 'ok'), 'true', 'A56b: replace_answered sets every row...');
select is(pg_temp.f('c1') || ' ' || pg_temp.f('e1') || ' ' || pg_temp.f('e2') || ' ' || pg_temp.lf('la'), '500/false/- 500/false/2 500/false/10 500/false', 'A56c: ...answered ones too, and still never min_qty');
select is(pg_temp.lf('lt') || ' ' || pg_temp.lf('lr') || ' ' || pg_temp.lf('lb'), '-/- -/- -/-', 'A56: a list without a price column, a removed list and another shop''s are not set');
select is(pg_temp.shop(false, 'false', 'null', 'true'), '{"ok": false, "reason": "rate_needed", "preview": false}', 'A57: "GST is extra" without a rate: rate_needed');
select is(pg_temp.f('c1') || ' ' || pg_temp.lf('la'), '500/false/- 500/false', 'A58: ...and nothing was written');
select is(pg_temp.j(pg_temp.shop(false, 'null', '0', 'true'), 'ok'), 'true', 'A60: rate 0 ("we do not charge GST") is one of the three answers');
select is(pg_temp.f('c1') || ' ' || pg_temp.lf('la'), '0/-/- 0/-', 'A61: ...written');
select is(pg_temp.shop(false, 'true', '10001'), 'ERR:22023', 'A40: a rate above 10000 bps is refused');
select is((select pg_get_function_identity_arguments('public.prices_gst_shop'::regproc)), 'p_tenant_id uuid, p_preview boolean, p_gst_included boolean, p_gst_bps integer, p_replace_answered boolean',
          'A41: the shop question takes no minimum quantity');
select is(pg_temp.shop(true, 'true', '500', 'false', 'a_admin'), 'ERR:42501', 'A42: an Admin cannot, not even the preview');
select is(pg_temp.shop(false, 'true', '500', 'false', 'a_viewer'), 'ERR:42501', 'A43: a Viewer cannot');
select is(pg_temp.shop(false, 'true', '500', 'false', 'a_owner', 'aal1'), 'ERR:SM306', 'A44: the Owner with a second factor must use it (SM306)');
select is(pg_temp.j(pg_temp.shop(false, 'null', 'null'), 'changed')::jsonb ->> 'catalogue', '0', 'A45a: NULL without replace_answered changes nothing (no row is unanswered-and-different)');
select is(pg_temp.j(pg_temp.shop(false, 'null', 'null', 'true'), 'preview'), 'false', 'A45: NULL with replace_answered clears (not said)...');
select ok((select bool_and(gst_bps is null and gst_included is null) from public.catalogue_items where tenant_id = tests.tid('a')) and pg_temp.lf('la') = '-/-'
          and pg_temp.f('e1') = '-/-/2' and pg_temp.f('e2') = '-/-/10', 'A46: ...every item and the list say nothing again, and the minimum quantities stay');
update public.sell_lists set removed_at = now() where id = tests.rid('la');   -- out of the way of part D

-- ===== D. price replies: a price is told only when its GST is answered =====
-- (a) included: bare; (b) extra at a rate: only "+ X% GST"; (c) rate 0: bare; everything else held with a reason
insert into public.catalogue_items (id, tenant_id, name, fabric, colours, price_band, price_paise, active, created_by, gst_bps, gst_included)
values (tests.rid('d_gold'), tests.tid('a'), 'Gold zari saree', 'kanchi_pattu', array['red'], 'under_5k', 500000, false, tests.uid('a_owner'), 1200, true),
       (tests.rid('d_plain'), tests.tid('a'), 'Plain cotton saree', 'pure_cotton', array['red'], 'under_5k', 300000, false, tests.uid('a_owner'), null, null),
       (tests.rid('d_nogst'), tests.tid('a'), 'Handloom towel', 'pure_cotton', array['red'], 'under_5k', 35000, false, tests.uid('a_owner'), 0, false),
       (tests.rid('d_held'), tests.tid('a'), 'Held silk saree', 'soft_silk', array['red'], 'under_5k', 400000, false, tests.uid('a_owner'), 500, null),
       (tests.rid('d_norate'), tests.tid('a'), 'Norate saree', 'soft_silk', array['red'], 'under_5k', 410000, false, tests.uid('a_owner'), null, false),
       (tests.rid('d_half'), tests.tid('a'), 'Linen saree', 'other', array['red'], 'under_5k', 200000, false, tests.uid('a_owner'), 250, false),
       (tests.rid('d_kurta'), tests.tid('a'), 'Kurta', 'other', array['red'], 'under_5k', 160000, false, tests.uid('a_owner'), null, true),
       (tests.rid('d_lak'), tests.tid('a'), 'లక్ష్మి silk', 'other', array['red'], '5k_10k', 600000, false, tests.uid('a_owner'), null, true),
       (tests.rid('d_dup1'), tests.tid('a'), 'Mysore silk', 'mysore_silk', array['red'], '5k_10k', 800000, false, tests.uid('a_owner'), null, true),
       (tests.rid('d_dup2'), tests.tid('a'), 'mysore silk ', 'mysore_silk', array['red'], '5k_10k', 850000, false, tests.uid('a_owner'), null, true),
       (tests.rid('d_wh'), tests.tid('a'), 'Bulk saree', 'other', array['red'], 'under_5k', 100000, false, tests.uid('a_owner'), null, true),
       (tests.rid('d_wait'), tests.tid('a'), 'Banarasi saree', 'banarasi', array['red'], '5k_10k', 700000, false, tests.uid('a_owner'), null, true),
       (tests.rid('d_wait2'), tests.tid('a'), 'banarasi saree', 'banarasi', array['red'], '5k_10k', 700000, false, tests.uid('a_owner'), null, null);
update public.catalogue_items set min_qty = 10 where id = tests.rid('d_wh');
set local session_replication_role = replica;   -- a material item needs the materials module: the test skips the module guard
insert into public.catalogue_items (id, tenant_id, name, item_kind, sell_unit, price_paise, active, created_by, gst_bps, gst_included)
values (tests.rid('d_box'), tests.tid('a'), 'Tea powder', 'material', 'box', 9000, false, tests.uid('a_owner'), 500, false);
set local session_replication_role = origin;
insert into public.sell_entries (id, tenant_id, style, name, data, created_by, gst_bps, gst_included) values
  (tests.rid('d_kurta2'), tests.tid('a'), 'services', 'kurta ', '{"price_paise": 160000}', tests.uid('a_owner'), 500, null),
  (tests.rid('d_stitch'), tests.tid('a'), 'services', 'Fall and pico', '{"price_paise": 14000}', tests.uid('a_owner'), 0, null);
insert into public.sell_lists (id, tenant_id, name, kind, created_by, gst_bps, gst_included) values
  (tests.rid('rl'), tests.tid('a'), 'Rice', 'products', tests.uid('a_owner'), 500, false),           -- (b) a list with GST extra 5%
  (tests.rid('sl'), tests.tid('a'), 'Silks', 'products', tests.uid('a_owner'), null, true),          -- (a) a list with GST included
  (tests.rid('hl'), tests.tid('a'), 'Held fabrics', 'products', tests.uid('a_owner'), 500, null),    -- a rate saved, "included" not said: held
  (tests.rid('nl'), tests.tid('a'), 'Plain fabrics', 'products', tests.uid('a_owner'), null, null);  -- nothing said: held
insert into public.sell_list_columns (id, tenant_id, list_id, key, label, type, role, billing_period, sort_order) values
  (tests.rid('rl_f'), tests.tid('a'), tests.rid('rl'), 'from_kg', 'From, per kg', 'rupees', 'price', 'from', 1),
  (tests.rid('rl_u'), tests.tid('a'), tests.rid('rl'), 'upto_kg', 'Up to, per kg', 'rupees', 'price', 'up_to', 2),
  (tests.rid('rl_p'), tests.tid('a'), tests.rid('rl'), 'price_kg', 'Price per kg', 'rupees', 'price', 'per_unit', 3),
  (tests.rid('sl_f'), tests.tid('a'), tests.rid('sl'), 'lo', 'From', 'rupees', 'price', 'from', 1),
  (tests.rid('sl_u'), tests.tid('a'), tests.rid('sl'), 'hi', 'Up to', 'rupees', 'price', 'up_to', 2),
  (tests.rid('hl_p'), tests.tid('a'), tests.rid('hl'), 'price', 'Price per metre', 'rupees', 'price', 'per_unit', 1),
  (tests.rid('nl_p'), tests.tid('a'), tests.rid('nl'), 'price', 'Price per metre', 'rupees', 'price', 'per_unit', 1);
insert into public.sell_list_rows (id, tenant_id, list_id, name, cells, created_by) values
  (tests.rid('rl_r'), tests.tid('a'), tests.rid('rl'), 'Basmati rice', '{"from_kg": "8000", "upto_kg": "15000"}', tests.uid('a_owner')),
  (tests.rid('rl_r2'), tests.tid('a'), tests.rid('rl'), 'Sona masoori', '{"price_kg": "6200"}', tests.uid('a_owner')),
  (tests.rid('sl_r'), tests.tid('a'), tests.rid('sl'), 'Silk range', '{"lo": "710000", "hi": "910000"}', tests.uid('a_owner')),
  (tests.rid('hl_r'), tests.tid('a'), tests.rid('hl'), 'Held fabric', '{"price": "52000"}', tests.uid('a_owner')),
  (tests.rid('nl_r'), tests.tid('a'), tests.rid('nl'), 'Plain fabric', '{"price": "53000"}', tests.uid('a_owner'));
create temp table pe (k text, id uuid);
insert into pe values ('g1', pg_temp.inbound('g1', 'Tea powder price?')), ('g2', pg_temp.inbound('g2', 'Gold zari saree how much?')), ('g3', pg_temp.inbound('g3', 'Plain cotton saree price?')),
                      ('g4', pg_temp.inbound('g4', 'Held silk saree price?')), ('g5', pg_temp.inbound('g5', 'Linen saree rate?')), ('g6', pg_temp.inbound('g6', 'Product a price?')),
                      ('g7', pg_temp.inbound('g7', 'Kurta price?')), ('g8', pg_temp.inbound('g8', 'Basmati rice rate?')), ('g9', pg_temp.inbound('g9', 'లక్ష్మి silk ధర ఎంత?')),
                      ('g10', pg_temp.inbound('g10', 'फीस क्या है')), ('g11', pg_temp.inbound('g11', 'ರೇಟ್ ಹೇಳಿ')), ('g12', pg_temp.inbound('g12', 'ఫీజు ఎంత?')), ('g13', pg_temp.inbound('g13', 'లక్ష్మి గారు, నమస్తే')),
                      ('g14', pg_temp.inbound('g14', 'Bulk saree price?')), ('g15', pg_temp.inbound('g15', 'Tea powder price again?')), ('g16', pg_temp.inbound('g16', 'Silk range price?')),
                      ('g17', pg_temp.inbound('g17', 'ಶುಲ್ಕ ಎಷ್ಟು')), ('g18', pg_temp.inbound('g18', 'शुल्क बताइए')), ('g19', pg_temp.inbound('g19', 'What are your fees?')), ('g20', pg_temp.inbound('g20', 'Tea powder cost?')),
                      ('g21', pg_temp.inbound('g21', 'Towel price?')), ('g22', pg_temp.inbound('g22', 'Sona masoori rate?')), ('g23', pg_temp.inbound('g23', 'Fabric price?')),
                      ('g24', pg_temp.inbound('g24', 'Fall and pico charges?')), ('g25', pg_temp.inbound('g25', 'Basmati rate again?')), ('g26', pg_temp.inbound('g26', 'Banarasi price?'));
create function pg_temp.e(p text) returns uuid language sql as $$ select id from pe where k = p $$;
create function pg_temp.range(p_name text) returns jsonb language sql as $$ select r from jsonb_array_elements(pg_temp.facts() -> 'ranges') r where r ->> 'name' = p_name limit 1 $$;
create function pg_temp.hold(p_name text) returns text language sql as $$ select coalesce(pg_temp.item(p_name) ->> 'hold', pg_temp.range(p_name) ->> 'hold', 'told') $$;

-- D1: the answer of each row, and the reason when it is held
select is(pg_temp.item('Gold zari saree') ->> 'gst', 'included', 'D1: (a) GST included: gst included');
select is(pg_temp.item('Tea powder') ->> 'gst' || '/' || (pg_temp.item('Tea powder') ->> 'gst_bps'), 'extra/500', 'D2: (b) GST extra at a rate: gst extra and its rate');
select is(pg_temp.item('Handloom towel') ->> 'gst', 'none', 'D3: (c) rate 0 ("we do not charge GST"), whatever "included" says: gst none');
select is(pg_temp.item('Product a') ->> 'gst' || '/' || (pg_temp.item('Product a') ->> 'gst_bps'), 'extra/500', 'D4: a price-list item with tax: gst extra at its tax rate');
select is(pg_temp.hold('Plain cotton saree'), 'gst_not_said', 'D5: nothing said: held, gst_not_said (the only thing missing is the GST answer)');
select is(pg_temp.hold('Held silk saree'), 'gst_unclear', 'D6: a rate without "included": held, gst_unclear');
select is(pg_temp.hold('Norate saree'), 'gst_unclear', 'D7: "GST extra" without a rate: held, gst_unclear');
select is(pg_temp.hold('Bulk saree'), 'wholesale', 'D8: a minimum quantity above 1: held, wholesale');
select is(pg_temp.hold('Mysore silk'), 'two_prices', 'D9: the same thing at two amounts: held, two_prices');
select is(pg_temp.hold('Kurta'), 'name_silenced', 'D10: an item answered fine, silenced by an entry of the same name with an unclear GST (equal amounts): name_silenced');
select is(pg_temp.hold('Banarasi saree'), 'gst_not_said', 'D11: an item answered fine whose namesake waits for the GST answer: gst_not_said');
select is(pg_temp.hold('Held fabric'), 'gst_unclear', 'D12: a list with a rate but "included" not said: its price is held, gst_unclear');
select is(pg_temp.hold('Plain fabric'), 'gst_not_said', 'D13: a list with nothing said: gst_not_said');
select is(pg_temp.item('Sona masoori') ->> 'gst' || '/' || (pg_temp.item('Sona masoori') ->> 'gst_bps'), 'extra/500', 'D14: a list price takes its list''s answer (extra 5%)');
select is(pg_temp.range('Basmati rice') ->> 'gst' || '/' || (pg_temp.range('Basmati rice') ->> 'unit'), 'extra/kg', 'D15: a range takes its list''s answer, and the unit its columns name');
select is(pg_temp.range('Silk range') ->> 'gst' || '/' || coalesce(pg_temp.range('Silk range') ->> 'unit', 'null'), 'included/null', 'D16: a list with GST included; no unit named: unit null');
select ok(pg_temp.item('Gold zari saree') ? 'hold' and pg_temp.item('Gold zari saree') ->> 'hold' is null, 'D17: a told item carries hold null');
select ok(pg_temp.facts() ? 'items' and pg_temp.facts() ? 'ranges' and pg_temp.facts() -> 'facts' = '[]'::jsonb, 'D18: the facts keep their shape');

-- D4: "+ X% GST"
select is(pg_temp.o(pg_temp.price(pg_temp.e('g1'), 'Tea powder is Rs 90 per box + 5% GST.')), 'submitted', 'D19: (b) said as "Rs 90 per box + 5% GST"');
select is(pg_temp.state('g1'), 'queued/auto_allowed', 'D20: it goes by itself: the "+ 5% GST" raises no money flag in the price branch');
select ok(pg_temp.price(pg_temp.e('g15'), 'Tea powder is Rs 90 per box.') like 'ERR:%', 'D21: (b) the same amount WITHOUT the addition is refused');
select ok(pg_temp.price(pg_temp.e('g15'), 'Tea powder is Rs 90 per box + 18% GST.') like 'ERR:%', 'D22: another rate is refused');
select ok(pg_temp.price(pg_temp.e('g15'), 'Tea powder is Rs 90 per box, Rs 95 with GST.') like 'ERR:%', 'D23: the total with GST is never stated');
select ok(pg_temp.price(pg_temp.e('g15'), 'Tea powder is Rs 90 per box. GST 5% extra.') like 'ERR:%', 'D24: GST words anywhere but behind the amount are refused');
select is(pg_temp.o(pg_temp.price(pg_temp.e('g15'), 'टी पाउडर Rs 90 per box + 5% जीएसटी')), 'submitted', 'D25: the Hindi word for GST');
select is(pg_temp.o(pg_temp.price(pg_temp.e('g5'), 'Linen saree: Rs 2,000 + 2.5% GST.')), 'submitted', 'D26: a rate with one decimal (2.5%)');
select is(pg_temp.o(pg_temp.price(pg_temp.e('g6'), 'Product a is Rs 1,000 + 5% ಜಿಎಸ್ಟಿ.')), 'submitted', 'D27: a price-list item with tax, with the Kannada word for GST');
select ok(pg_temp.price(pg_temp.e('g2'), 'Gold zari saree is Rs 5,000 + 12% GST.') like 'ERR:%', 'D28: (a) included: an addition is refused');
select is(pg_temp.o(pg_temp.price(pg_temp.e('g2'), 'Gold zari saree is Rs 5,000.')), 'submitted', 'D29: (a) included: the amount as it stands');
select ok(pg_temp.price(pg_temp.e('g21'), 'Handloom towel is Rs 350 + 0% GST.') like 'ERR:%', 'D30: (c) no GST: an addition is refused');
select is(pg_temp.o(pg_temp.price(pg_temp.e('g21'), 'Handloom towel is Rs 350.')), 'submitted', 'D31: (c) no GST: the amount as it stands');
select is(pg_temp.o(pg_temp.price(pg_temp.e('g24'), 'Fall and pico is Rs 140.')), 'submitted', 'D32: (c) an entry with rate 0 and "included" not said is told (rate 0 decides)');
select ok(pg_temp.price(pg_temp.e('g3'), 'Plain cotton saree is Rs 3,000.') like 'ERR:%', 'D33: nothing said: held (refused as it stands)...');
select ok(pg_temp.price(pg_temp.e('g3'), 'Plain cotton saree is Rs 3,000 + 5% GST.') like 'ERR:%', 'D34: ...and with an addition');
select ok(pg_temp.price(pg_temp.e('g4'), 'Held silk saree is Rs 4,000.') like 'ERR:%' and pg_temp.price(pg_temp.e('g4'), 'Held silk saree is Rs 4,000 + 5% GST.') like 'ERR:%', 'D35: a rate without "included": held both ways');
select ok(pg_temp.price(pg_temp.e('g14'), 'Bulk saree is Rs 1,000.') like 'ERR:%', 'D36: a price with a minimum quantity is not stated by itself');
select ok(pg_temp.price(pg_temp.e('g15'), 'Rs 90 + 5% GST, Rs 90 + 5% GST, Rs 90 + 5% GST, Rs 90 + 5% GST, Rs 90 + 5% GST, Rs 90 + 5% GST, Rs 90 + 5% GST') like 'ERR:%', 'D37: still at most 6 amounts');
select ok(pg_temp.price(pg_temp.e('g26'), 'Banarasi saree is Rs 7,000.') like 'ERR:%', 'D38: a namesake waiting for the GST answer holds the price');

-- lists and ranges
select ok(pg_temp.price(pg_temp.e('g22'), 'Sona masoori is Rs 62 per kg.') like 'ERR:%', 'D39: a list with GST extra: its price bare is refused');
select is(pg_temp.o(pg_temp.price(pg_temp.e('g22'), 'Sona masoori is Rs 62 per kg + 5% GST.')), 'submitted', 'D40: ...told only with "+ 5% GST"');
select ok(pg_temp.price(pg_temp.e('g8'), 'Basmati rice is Rs 80 to Rs 150 per kg.') like 'ERR:%', 'D41: a range of that list, bare: refused');
select ok(pg_temp.price(pg_temp.e('g8'), 'Basmati rice is Rs 80 + 5% GST to Rs 150 per kg.') like 'ERR:%', 'D42: the addition behind only the first amount of a range: refused');
select ok(pg_temp.price(pg_temp.e('g8'), 'Basmati rice is Rs 80 to Rs 151 per kg + 5% GST.') like 'ERR:%', 'D42b: a range with an amount the shop did not write, even with the addition: refused');
select is(pg_temp.o(pg_temp.price(pg_temp.e('g8'), 'Basmati rice is Rs 80 to Rs 150 per kg + 5% GST.')), 'submitted', 'D43: the addition ONCE at the end of the range (after its unit): told');
select ok(pg_temp.price(pg_temp.e('g16'), 'Silk range is Rs 7,100 + 18% GST to Rs 9,100 + 18% GST.') like 'ERR:%', 'D44: a range of a list with GST included: an addition is refused');
select ok(pg_temp.price(pg_temp.e('g16'), 'Silk range is Rs 7,100 to Rs 9,100 per kg.') like 'ERR:%', 'D45: a unit the range''s columns do not name is refused');
select is(pg_temp.o(pg_temp.price(pg_temp.e('g16'), 'Silk range is Rs 7,100 to Rs 9,100.')), 'submitted', 'D46: ...told as it stands');
select ok(pg_temp.price(pg_temp.e('g23'), 'Held fabric is Rs 520 per metre.') like 'ERR:%' and pg_temp.price(pg_temp.e('g23'), 'Held fabric is Rs 520 per metre + 5% GST.') like 'ERR:%', 'D47: a list rate saved, "included" not said: held both ways');
select ok(pg_temp.price(pg_temp.e('g23'), 'Plain fabric is Rs 530 per metre.') like 'ERR:%', 'D48: a list with nothing said: held');

-- D2: one unsure row of a name silences the name
select ok(pg_temp.price(pg_temp.e('g7'), 'Kurta is Rs 1,600.') like 'ERR:%', 'D49: a silenced name: its amount is refused');
insert into public.catalogue_items (id, tenant_id, name, fabric, colours, price_band, price_paise, active, created_by, gst_bps, gst_included)
values (tests.rid('d_pa'), tests.tid('a'), 'product A', 'other', array['red'], 'under_5k', 100000, false, tests.uid('a_owner'), 500, null);
select is(pg_temp.hold('Product a'), 'name_silenced', 'D50: an unclear catalogue item at the SAME amount silences the price-list row of that name');
select ok(pg_temp.price(pg_temp.e('g25'), 'Product a is Rs 1,000 + 5% GST.') like 'ERR:%', 'D51: ...so even the right "+ 5% GST" is refused');

-- D5: asking words
select is(pg_temp.o(pg_temp.price(pg_temp.e('g10'), 'Gold zari saree is Rs 5,000.')), 'submitted', 'D52: "फीस क्या है" asks about a price');
select is(pg_temp.o(pg_temp.price(pg_temp.e('g11'), 'Gold zari saree is Rs 5,000.')), 'submitted', 'D53: "ರೇಟ್ ಹೇಳಿ" asks about a price');
select is(pg_temp.o(pg_temp.price(pg_temp.e('g12'), 'Gold zari saree is Rs 5,000.')), 'submitted', 'D54: "ఫీజు" asks about a price');
select is(pg_temp.o(pg_temp.price(pg_temp.e('g17'), 'Gold zari saree is Rs 5,000.')), 'submitted', 'D55: "ಶುಲ್ಕ" asks about a price');
select is(pg_temp.o(pg_temp.price(pg_temp.e('g18'), 'Gold zari saree is Rs 5,000.')), 'submitted', 'D56: "शुल्क" asks about a price');
select is(pg_temp.o(pg_temp.price(pg_temp.e('g19'), 'Gold zari saree is Rs 5,000.')), 'submitted', 'D57: "fees" asks about a price');

-- D6: Lakshmi is a name, lakh is money
select ok(not 'money' = any (app.outbox_content_flags('లక్ష్మి గారు, నమస్తే')), 'D58: లక్ష్మి is not money');
select ok(not 'money' = any (app.outbox_content_flags('ಲಕ್ಷ್ಮಿ')), 'D59: ಲಕ್ಷ್ಮಿ is not money');
select ok(not 'money' = any (app.outbox_content_flags('लक्ष्मी')), 'D60: लक्ष्मी is not money');
select ok('money' = any (app.outbox_content_flags('లక్ష రూపాయలు')) and 'money' = any (app.outbox_content_flags('ఒక లక్ష')), 'D61: లక్ష stays money');
select ok('money' = any (app.outbox_content_flags('ಒಂದು ಲಕ್ಷ')), 'D62: ಲಕ್ಷ stays money');
select ok('money' = any (app.outbox_content_flags('2 लाख')), 'D63: लाख stays money');
select is(app.reply_amounts('లక్ష్మి silk Rs 6,000, ಲಕ್ಷ್ಮಿ, लक्ष्मी'), array[6000]::bigint[], 'D64: an amount next to Lakshmi is read');
select ok(app.reply_amounts('ఒక లక్ష') is null and app.reply_amounts('ಒಂದು ಲಕ್ಷ') is null and app.reply_amounts('2 लाख') is null, 'D65: a figure in lakh is still never safe');
select ok(pg_temp.price(pg_temp.e('g13'), 'లక్ష్మి silk is Rs 6,000.') like 'ERR:%', 'D66: "లక్ష్మి గారు, నమస్తే" does not ask about a price');
select is(pg_temp.o(pg_temp.price(pg_temp.e('g9'), 'లక్ష్మి silk ధర Rs 6,000.')), 'submitted', 'D67: a saved item named లక్ష్మి is told...');
select is(pg_temp.state('g9'), 'queued/auto_allowed', 'D68: ...and goes by itself (no money flag from the name)');

-- D4: the flag text
select set_config('app.price_reply_tenant', tests.tid('a')::text, true);
select ok(not 'money' = any (app.outbox_content_flags(app.outbox_flag_text(tests.tid('a'), 'Rs 90 per box + 5% GST'))), 'D69: in the price branch "+ 5% GST" is blanked');
select ok('money' = any (app.outbox_content_flags(app.outbox_flag_text(tests.tid('a'), 'GST is extra'))), 'D70: GST words elsewhere still flag');
select set_config('app.price_reply_tenant', '', true);
select ok('money' = any (app.outbox_content_flags(app.outbox_flag_text(tests.tid('a'), 'Rs 90 per box + 5% GST'))), 'D71: outside the price branch "+ 5% GST" still flags');
select is(pg_temp.o(pg_temp.plain(pg_temp.e('g20'), 'Tea powder is Rs 90 per box + 5% GST.')), 'submitted', 'D72: the same words through the normal submit...');
select is(pg_temp.state('g20'), 'needs_approval/money', 'D73: ...are held for a person');
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'price_unit_words'
            and (has_function_privilege('authenticated', p.oid, 'execute') or has_function_privilege('anon', p.oid, 'execute'))), 0::bigint, 'D74: the unit helper is callable by no client role');

-- D4: the range and the unit in every language, once at the end; Hindi with the unit in front
create temp table re (k text primary key, id uuid);
insert into re values ('r1', pg_temp.inbound('r1', 'Basmati rate please?')), ('r2', pg_temp.inbound('r2', 'Basmati how much?')), ('r3', pg_temp.inbound('r3', 'Basmati rice cost?')),
                      ('r4', pg_temp.inbound('r4', 'Sona masoori how much?')), ('r5', pg_temp.inbound('r5', 'Sona masoori cost?'));
create function pg_temp.re(p text) returns uuid language sql as $$ select id from re where k = p $$;
select is(pg_temp.o(pg_temp.price(pg_temp.re('r1'), 'Basmati rice: Rs 80 నుంచి Rs 150 వరకు + 5% GST')), 'submitted', 'D75: Telugu range, the addition once after the range word');
select is(pg_temp.o(pg_temp.price(pg_temp.re('r2'), 'Basmati rice: Rs 80 से Rs 150 तक + 5% जीएसटी')), 'submitted', 'D76: Hindi range');
select is(pg_temp.o(pg_temp.price(pg_temp.re('r3'), 'Basmati rice: Rs 80 ರಿಂದ Rs 150 ವರೆಗೆ + 5% ಜಿಎಸ್ಟಿ')), 'submitted', 'D77: Kannada range');
select ok(pg_temp.price(pg_temp.re('r4'), 'Sona masoori: एक किलो का Rs 62') like 'ERR:%', 'D78: Hindi with the unit in front, bare: refused');
select is(pg_temp.o(pg_temp.price(pg_temp.re('r4'), 'Sona masoori: एक किलो का Rs 62 + 5% जीएसटी')), 'submitted', 'D79: Hindi with the unit in front and the addition: told');
select ok(pg_temp.price(pg_temp.re('r5'), 'Sona masoori: Rs 62 per kg, discount + 5% GST') like 'ERR:%', 'D80: words between the amount and the addition are still read (a discount)');

-- ===== E. the hold reason of a price reply reaches the waiting message =====
create temp table he (k text primary key, id uuid);
insert into he values ('h1', pg_temp.inbound('h1', 'Silk saree price?')), ('h2', pg_temp.inbound('h2', 'Silk cloth price?')), ('h3', pg_temp.inbound('h3', 'Silk saree rate?')),
                      ('h4', pg_temp.inbound('h4', 'Is the shop open?')), ('h5', pg_temp.inbound('h5', 'Silk saree cost?')),
                      ('h6', pg_temp.inbound('h6', 'Silk saree price per kg?')), ('h7', pg_temp.inbound('h7', 'Silk saree rate today?'));
create function pg_temp.he(p text) returns uuid language sql as $$ select id from he where k = p $$;
create function pg_temp.held(p_enq uuid, p_text text, p_reason text, p_hold boolean default true, p_user text default 'outsider') returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.scheduler_auto_reply_submit(p_enquiry_id => %L, p_text => %L, p_language => 'en', p_gloss_en => null, p_hold => %L, p_hold_reason => %L)::text$q$, p_enq, p_text, p_hold, p_reason)) $$;
create function pg_temp.done(p text) returns text language sql as $$ select result || '/' || coalesce(note, '-') from workspace.auto_reply_done where enquiry_id = pg_temp.he(p) $$;

create temp table e1 as select pg_temp.held(pg_temp.he('h1'), 'Thank you, the owner will tell you the price soon.', 'gst_not_said') as v;
select is(pg_temp.o((select v from e1)), 'submitted', 'E1: the six-argument submit, called by name with p_hold_reason, takes a held reply');
select is(((select v from e1)::jsonb -> 'message' ->> 'reason'), 'gst_not_said', 'E2: its answer carries the code');
select is(pg_temp.state('h1'), 'needs_approval/gst_not_said', 'E3: the waiting message''s reason is the code, and it stays waiting for a person');
select is(pg_temp.done('h1'), 'held_for_owner/gst_not_said', 'E4: auto_reply_done.note holds the code');
select is(pg_temp.o(pg_temp.sc('outsider', format($q$select public.scheduler_auto_reply_submit(p_enquiry_id => %L, p_text => %L, p_language => 'en', p_gloss_en => null, p_hold => true)::text$q$,
            pg_temp.he('h2'), 'Thank you, the owner will reply soon.'))), 'submitted', 'E5: the five-argument submit, called by name without p_hold_reason, works as before');
select ok(pg_temp.state('h2') like 'needs_approval/%' and pg_temp.state('h2') not similar to '%(gst_not_said|gst_unclear|two_prices|name_silenced|wholesale)', 'E6: ...held with its own reason, no code');
select ok(pg_temp.held(pg_temp.he('h3'), 'Thank you, the owner will reply soon.', 'GST is not said, please answer') like 'ERR:%', 'E7: free text as the reason is refused');
select is((select count(*) from public.outbox_messages where lead_id = tests.rid('h3')) + (select count(*) from workspace.auto_reply_done where enquiry_id = pg_temp.he('h3')), 0::bigint, 'E8: ...and nothing is written');
select ok(pg_temp.held(pg_temp.he('h3'), 'Thank you, the owner will reply soon.', 'money') like 'ERR:%', 'E9: an outbox reason that is not one of the five codes is refused too');
select is(pg_temp.o(pg_temp.held(pg_temp.he('h4'), 'Yes, we are open till 8 pm.', 'two_prices', false)), 'submitted', 'E10: a code with a reply that goes by itself...');
select is(pg_temp.state('h4'), 'queued/auto_allowed', 'E11: ...changes nothing: the code is only for a waiting message');
select is(pg_temp.done('h4'), 'answered/auto_allowed', 'E12: ...and the note stays as before');
select ok(pg_temp.held(pg_temp.he('h5'), 'Thank you.', 'gst_unclear', true, 'a_owner') like 'ERR:%', 'E13: only the scheduler account may call it');
select is(pg_temp.o(pg_temp.held(pg_temp.he('h5'), 'Thank you, the owner will reply soon.', 'wholesale')), 'submitted', 'E14: every code is taken (wholesale)');
select is(pg_temp.state('h5'), 'needs_approval/wholesale', 'E15: ...on the waiting message');
select throws_ok(format($q$update public.outbox_messages set reason = 'gst_maybe' where lead_id = %L$q$, tests.rid('h5')), '23514', null, 'E16: the table takes only the closed list');
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'scheduler_auto_reply_submit'
            and p.prosecdef and p.proconfig @> array['search_path=""'] and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 2::bigint,
          'E17: both signatures: security definer, search_path fixed, authenticated only');
select ok(pg_temp.sc('outsider', format($q$select public.outbox_decide(%L, %L, 'approve')::text$q$, tests.tid('a'), (select id from public.outbox_messages where lead_id = tests.rid('h1')))) like 'ERR:%', 'E18: the scheduler cannot release it');
select is(pg_temp.state('h1'), 'needs_approval/gst_not_said', 'E19: it is still waiting for a person');
select is(pg_temp.o(pg_temp.held(pg_temp.he('h6'), 'Thank you, the owner will reply soon.', 'other_unit')), 'submitted', 'E20: another unit than the saved price (other_unit)...');
select is(pg_temp.state('h6'), 'needs_approval/other_unit', 'E21: ...on the waiting message');
select is(pg_temp.o(pg_temp.held(pg_temp.he('h7'), 'Thank you, the owner will reply soon.', 'changed')), 'submitted', 'E22: the prices changed before sending (changed)...');
select is(pg_temp.state('h7') || ' ' || pg_temp.done('h7'), 'needs_approval/changed held_for_owner/changed', 'E23: ...on the waiting message and the note');
select * from finish();
rollback;
