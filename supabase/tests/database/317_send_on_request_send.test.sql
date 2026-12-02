-- Send on request, the sending side for photos and the catalogue (migration 20261231995500, 2 Dec 2026): the worker reads a workspace's active items with their photos and puts ONE message with photos into the outbox as the
-- reply to a WhatsApp message, once, for photos of an active item of THAT workspace only. THE CLOCK is pinned (app.outbox_now) to Monday 2026-10-05 14:00 IST.
begin;
select no_plan();
select tests.seed_two_tenants();
insert into public.talk_training (tenant_id, doc, updated_by) values (tests.tid('a'), '{"say_ai_when_greeting": true}', gen_random_uuid());   -- 21 Nov 2026: the AI line follows the business's setting (default OFF); this business turned it on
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
create function pg_temp.mk(p_label text, p_tenant text default 'a') returns void language plpgsql as $$
begin
  insert into public.contacts (id, tenant_id, company_id, full_name, phone)
  values (tests.rid(p_label || '_c'), tests.tid(p_tenant), tests.rid(p_tenant || '_company'), 'Contact ' || p_label, '+00 9' || lpad((abs(hashtext(p_label)) % 100000)::text, 5, '0'));
  insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid(p_label), tests.tid(p_tenant), tests.rid(p_tenant || '_company'), tests.rid(p_label || '_c'));
  if p_tenant = 'a' then
    perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, tests.rid(p_label || '_c'), jsonb_build_object('version', 1, 'phone', pg_temp.h(p_label || '_p'))::text));
    perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_consent(%L, %L, 'whatsapp', 'granted', 'explicit_consent', 'web_form', 'form:bb')$q$, tests.tid(p_tenant), tests.rid(p_label || '_c')));
  end if;
end $$;
create function pg_temp.sch(p_sql text) returns text language sql as $$ select pg_temp.sc('outsider', p_sql) $$;
create function pg_temp.inbound(p_lead text, p_at text, p_body text default 'Is the green saree in stock?', p_tenant text default 'a') returns uuid language plpgsql as $$
declare v uuid := gen_random_uuid();
begin
  insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via) values (v, tests.tid(p_tenant), tests.rid(p_lead), 'whatsapp', p_at::timestamptz, p_body, 'manual');
  return v;
end $$;
create function pg_temp.pending() returns jsonb language plpgsql as $$
declare r text;
begin r := pg_temp.sch('select public.scheduler_auto_reply_pending(10)::text'); return case when r like 'ERR:%' then jsonb_build_array(r) else r::jsonb end; end $$;
create function pg_temp.has(p_enq uuid) returns boolean language sql as $$ select exists (select 1 from jsonb_array_elements(pg_temp.pending()) e where e ->> 'enquiry_id' = p_enq::text) $$;
create function pg_temp.sub(p_enq uuid, p_text text, p_hold boolean default false) returns text language sql as $$
  select pg_temp.sch(format($q$select public.scheduler_auto_reply_submit(%L, %L, 'en', 'gloss', %L)::text$q$, p_enq, p_text, p_hold)) $$;



select pg_temp.pin(timestamptz '2026-10-05 14:00:00+05:30');
select pg_temp.sc('a_owner', format($q$select public.auto_reply_set(%L, true)::text$q$, tests.tid('a')));

-- the catalogue: two active items of A with photos (the first has five), one inactive item, one item with no photo, and an active item of B
insert into public.catalogue_items (id, tenant_id, name, fabric, colours, price_band, created_by) values
  (tests.rid('it1'), tests.tid('a'), 'Kanjivaram Maroon', 'kanchi_pattu', array['maroon'], '10k_25k', tests.uid('a_owner')),
  (tests.rid('it2'), tests.tid('a'), 'Banarasi Green', 'banarasi', array['green'], '5k_10k', tests.uid('a_owner')),
  (tests.rid('it3'), tests.tid('a'), 'Inactive Blue', 'soft_silk', array['blue'], '5k_10k', tests.uid('a_owner')),
  (tests.rid('it4'), tests.tid('a'), 'No Photo Pink', 'uppada', array['pink'], '5k_10k', tests.uid('a_owner')),
  (tests.rid('it5'), tests.tid('b'), 'Other Business Red', 'soft_silk', array['red'], '5k_10k', tests.uid('b_owner'));
insert into public.catalogue_photos (id, tenant_id, item_id, position, bucket, path, thumb_path, width, height, bytes, thumb_bytes, created_by)
select tests.rid('ph' || n::text), tests.tid('a'), tests.rid('it1'), n, app.catalogue_bucket(tests.tid('a')), tests.rid('it1')::text || '/' || tests.rid('ph' || n::text)::text || '.jpg', tests.rid('it1')::text || '/' || tests.rid('ph' || n::text)::text || '_t.jpg', 640, 640, 1000, 100, tests.uid('a_owner') from generate_series(1, 5) n;
insert into public.catalogue_photos (id, tenant_id, item_id, position, bucket, path, thumb_path, width, height, bytes, thumb_bytes, created_by) values
  (tests.rid('phg'), tests.tid('a'), tests.rid('it2'), 1, app.catalogue_bucket(tests.tid('a')), tests.rid('it2')::text || '/' || tests.rid('phg')::text || '.jpg', tests.rid('it2')::text || '/' || tests.rid('phg')::text || '_t.jpg', 640, 640, 1000, 100, tests.uid('a_owner')),
  (tests.rid('phi'), tests.tid('a'), tests.rid('it3'), 1, app.catalogue_bucket(tests.tid('a')), tests.rid('it3')::text || '/' || tests.rid('phi')::text || '.jpg', tests.rid('it3')::text || '/' || tests.rid('phi')::text || '_t.jpg', 640, 640, 1000, 100, tests.uid('a_owner')),
  (tests.rid('phb'), tests.tid('b'), tests.rid('it5'), 1, app.catalogue_bucket(tests.tid('b')), tests.rid('it5')::text || '/' || tests.rid('phb')::text || '.jpg', tests.rid('it5')::text || '/' || tests.rid('phb')::text || '_t.jpg', 640, 640, 1000, 100, tests.uid('b_owner'));
update public.catalogue_items set active = true where id in (tests.rid('it1'), tests.rid('it2'), tests.rid('it5'));   -- an item goes live once it has a photo (the inactive and the photo-less ones stay off)

-- A. the worker reads the items
select is(pg_temp.sc('a_owner', format($q$select public.scheduler_send_on_request_items(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'A1 an Owner is not the worker');
select is(pg_temp.sch(format($q$select jsonb_array_length(public.scheduler_send_on_request_items(%L))::text$q$, tests.tid('a'))), '2', 'A2 two active items with photos');
select is(pg_temp.sch(format($q$select string_agg(x ->> 'name', ',' order by x ->> 'name') from jsonb_array_elements(public.scheduler_send_on_request_items(%L)) x$q$, tests.tid('a'))), 'Banarasi Green,Kanjivaram Maroon', 'A3 not the inactive item, not the one with no photo, not the other business');
select is(pg_temp.sch(format($q$select jsonb_array_length(x -> 'photos')::text from jsonb_array_elements(public.scheduler_send_on_request_items(%L)) x where x ->> 'name' = 'Kanjivaram Maroon'$q$, tests.tid('a'))), '4', 'A4 at most four photo ids an item');
select is(pg_temp.sch(format($q$select (public.scheduler_send_on_request_items(%L)::text like '%%.jpg%%')::text$q$, tests.tid('a'))), 'false', 'A5 never a path');
select is(pg_temp.sch(format($q$select (public.scheduler_send_on_request_items(%L) -> 0 ->> 'name') || ':' || jsonb_array_length(public.scheduler_send_on_request_items(%L))::text$q$, tests.tid('b'), tests.tid('b'))), 'Other Business Red:1', 'A6 another workspace reads its own, and only its own');

-- B. the worker puts photos into the outbox as the reply
select pg_temp.mk('sr1');
select pg_temp.mk('sr2');
create temp table sr_e (k text primary key, id uuid) on commit drop;
insert into sr_e values ('sr1', pg_temp.inbound('sr1', '2026-10-05 13:55:00+05:30', 'photos of kanjivaram maroon'));
insert into sr_e values ('sr2', pg_temp.inbound('sr2', '2026-10-05 13:56:00+05:30', 'photos of kanjivaram maroon'));
create function pg_temp.subm(p_enq uuid, p_kind text, p_photos text) returns text language sql as $$
  select pg_temp.sch(format($q$select public.scheduler_send_on_request_submit(%L, %L, 'Here are the photos of Kanjivaram Maroon.', 'en', null, %s)::text$q$, p_enq, p_kind, p_photos)) $$;
select is(pg_temp.sc('a_owner', format($q$select public.scheduler_send_on_request_submit(%L, 'photos', 'x', 'en', null, array[%L]::uuid[])::text$q$, (select id from sr_e where k = 'sr1'), tests.rid('ph1'))), 'ERR:42501', 'B1 an Owner is not the worker');
select ok(pg_temp.subm((select id from sr_e where k = 'sr1'), 'quote', format('array[%L]::uuid[]', tests.rid('ph1'))) like 'ERR:%', 'B2 only photos or the catalogue');
select ok(pg_temp.subm((select id from sr_e where k = 'sr1'), 'photos', 'array[]::uuid[]') like 'ERR:%', 'B3 at least one photo');
select ok(pg_temp.subm((select id from sr_e where k = 'sr1'), 'photos', format('array[%L,%L,%L,%L,%L]::uuid[]', tests.rid('ph1'), tests.rid('ph2'), tests.rid('ph3'), tests.rid('ph4'), tests.rid('ph5'))) like 'ERR:%', 'B4 at most four');
select ok(pg_temp.subm((select id from sr_e where k = 'sr1'), 'photos', format('array[%L,%L]::uuid[]', tests.rid('ph1'), tests.rid('ph1'))) like 'ERR:%', 'B5 no photo twice');
select ok(pg_temp.subm((select id from sr_e where k = 'sr1'), 'photos', format('array[%L]::uuid[]', tests.rid('phb'))) like 'ERR:%', 'B6 not another business''s photo');
select ok(pg_temp.subm((select id from sr_e where k = 'sr1'), 'photos', format('array[%L]::uuid[]', tests.rid('phi'))) like 'ERR:%', 'B7 not the photo of an inactive item');
select ok(pg_temp.subm((select id from sr_e where k = 'sr1'), 'photos', format('array[%L]::uuid[]', gen_random_uuid())) like 'ERR:%', 'B8 not a photo that is not there');
select is((select count(*)::text from public.outbox_messages where tenant_id = tests.tid('a') and lead_id = tests.rid('sr1')), '0', 'B9 every refusal left nothing in the outbox');
select is((pg_temp.subm((select id from sr_e where k = 'sr1'), 'photos', format('array[%L,%L]::uuid[]', tests.rid('ph1'), tests.rid('ph2')))::jsonb) ->> 'outcome', 'submitted', 'B10 two photos of an active item go');
select is((select count(*)::text from public.outbox_messages where tenant_id = tests.tid('a') and lead_id = tests.rid('sr1')), '1', 'B11 one message');
select is((select count(*)::text from public.outbox_message_media m join public.outbox_messages o on o.id = m.message_id where o.lead_id = tests.rid('sr1')), '2', 'B12 with its two photos');
select is((pg_temp.subm((select id from sr_e where k = 'sr1'), 'photos', format('array[%L]::uuid[]', tests.rid('ph1')))::jsonb) ->> 'outcome', 'not_pending', 'B13 once only: the message is answered');
select is((select count(*)::text from public.outbox_messages where tenant_id = tests.tid('a') and lead_id = tests.rid('sr1')), '1', 'B14 still one message');
select is((pg_temp.subm((select id from sr_e where k = 'sr2'), 'catalogue', format('array[%L,%L]::uuid[]', tests.rid('ph1'), tests.rid('phg')))::jsonb) ->> 'outcome', 'submitted', 'B15 the catalogue: one photo of two different items');
select ok((select result from workspace.auto_reply_done where enquiry_id = (select id from sr_e where k = 'sr2')) in ('answered', 'held_for_owner'), 'B16 the message counts as answered (held for approval while the workspace does not auto-send)');

-- C. a removed photo is never sent, and a refusal never silences the usual reply (2 Dec review)
select pg_temp.mk('sr3');
insert into sr_e values ('sr3', pg_temp.inbound('sr3', '2026-10-05 13:57:00+05:30', 'photos of kanjivaram maroon'));
update public.catalogue_photos set removed_at = now(), removed_by = tests.uid('a_owner') where id = tests.rid('ph3');
select is(pg_temp.sch(format($q$select (select count(*) from jsonb_array_elements(x -> 'photos') p where p #>> '{}' = %L)::text from jsonb_array_elements(public.scheduler_send_on_request_items(%L)) x where x ->> 'name' = 'Kanjivaram Maroon'$q$, tests.rid('ph3'), tests.tid('a'))), '0', 'C1 a removed photo is not offered');
select ok(pg_temp.subm((select id from sr_e where k = 'sr3'), 'photos', format('array[%L]::uuid[]', tests.rid('ph3'))) like 'ERR:%', 'C2 and cannot be submitted');
select is((select count(*)::text from workspace.auto_reply_done where enquiry_id = (select id from sr_e where k = 'sr3')), '0', 'C3 the refusal marked nothing done: the usual reply can still go');

select * from finish();
rollback;
