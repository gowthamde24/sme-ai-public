-- Migration 20261231998890: the photos customers send on WhatsApp: noted by the webhook, fetched by the worker, read by the members who read the chat, removed with an erasure and after 90 days. All data is invented.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.seed_t008();
select tests.seed_t009();
select app.operator_set_outbox(true);
select app.operator_register_scheduler('outsider@test.local');
select app.operator_register_channel_agent('X6@test.local');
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
create function pg_temp.inb(p_wamid text, p_from text, p_text text, p_kind text) returns jsonb language sql as $$
  select pg_temp.ch(format($q$select public.wa_ingest_inbound('100000000000001', %L, %L, 'Test Customer', %L, %L, %L::timestamptz, %L, 1, false)::text$q$, p_wamid, p_from, p_kind, p_text, (app.outbox_now() - interval '1 minute')::text, pg_temp.h(p_from)))::jsonb $$;
create temp table n (k text primary key, r jsonb);
create function pg_temp.enq(p text) returns uuid language sql as $$ select (r ->> 'enquiry_id')::uuid from n where k = p $$;
create function pg_temp.note(p text, p_media text) returns text language sql as $$ select pg_temp.ch(format('select public.wa_customer_photo(%L, %L, %L) ->> ''outcome''', tests.tid('a'), pg_temp.enq(p), p_media)) $$;
create function pg_temp.claim() returns jsonb language sql as $$ select pg_temp.sch('select public.scheduler_customer_photos_claim(20)::text')::jsonb $$;
create function pg_temp.file_of(p text) returns uuid language sql as $$ select file_id from workspace.customer_photos where enquiry_id = pg_temp.enq(p) $$;
create function pg_temp.state_of(p text) returns text language sql as $$ select state from workspace.customer_photos where enquiry_id = pg_temp.enq(p) $$;
create function pg_temp.store(p text) returns text language plpgsql as $$
declare f uuid := pg_temp.file_of(p);
begin
  insert into storage.objects (bucket_id, name, metadata) select 'customer-photos', tests.tid('a') || '/' || f || x, '{"mimetype": "image/jpeg"}' from unnest(array['.jpg', '_t.jpg']) x;
  return pg_temp.sch(format('select public.scheduler_customer_photo_stored(%L, %L, 1280, 960)::text', pg_temp.enq(p), f));
end $$;
create function pg_temp.sees(p_user text, p text) returns text language sql as $$
  select pg_temp.sc(p_user, format('select count(*)::text from storage.objects where bucket_id = ''customer-photos'' and name like %L', '%/' || pg_temp.file_of(p) || '%')) $$;
create function pg_temp.shown(p_user text, p text) returns jsonb language plpgsql as $$
declare v text := pg_temp.sc(p_user, format('select public.conversation_customer_photos(%L, array[%L]::uuid[])::text', tests.tid('a'), pg_temp.enq(p)));
begin return case when v like 'ERR:%' then to_jsonb(v) else v::jsonb -> 0 end; end $$;
create function pg_temp.removals() returns jsonb language sql as $$ select pg_temp.sch('select public.scheduler_customer_photo_removals(200)::text')::jsonb $$;
create function pg_temp.erase(p_request text, p_scope text, p_target uuid) returns jsonb language plpgsql as $$
declare r text;
begin
  perform pg_temp.sc('a_owner', format('select public.request_erasure(%L, %L, %L, %L)::text', tests.rid(p_request), tests.tid('a'), p_scope, p_target));
  update public.erasure_requests set execute_after = now() - interval '1 minute' where id = tests.rid(p_request);
  r := pg_temp.sc('a_owner', format('select public.execute_erasure(%L, false)::text', tests.rid(p_request)));
  return case when r like 'ERR:%' then jsonb_build_object('status', r) else r::jsonb end;
end $$;

select pg_temp.pin(now());
select pg_temp.sc('a_owner', format($q$select public.whatsapp_account_save(%L, '200000000000001', '100000000000001', '+91 98765 43210', true, 'shop_a')::text$q$, tests.tid('a')));
select is(pg_temp.sc('a_owner', format($q$select public.whatsapp_account_set_status(%L, 'active')::text$q$, tests.tid('a'))) like 'ERR:%', false, 'setup: the shop has a WhatsApp account');
insert into n values ('one', pg_temp.inb('wamid.P1', '0091234567801', null, 'image')), ('two', pg_temp.inb('wamid.P2', '0091234567802', 'do you have this?', 'image')), ('text', pg_temp.inb('wamid.P3', '0091234567803', 'hello', 'text')),
                     ('gone', pg_temp.inb('wamid.P4', '0091234567804', null, 'image')), ('ask', pg_temp.inb('wamid.P5', '0091234567805', null, 'image')), ('late', pg_temp.inb('wamid.P6', '0091234567806', null, 'image')),
                     ('old', pg_temp.inb('wamid.P7', '0091234567807', null, 'image')), ('last', pg_temp.inb('wamid.P9', '0091234567809', null, 'image'));

insert into n select 's' || i, pg_temp.inb('wamid.S' || i, '009123456781' || i, null, 'image') from generate_series(1, 4) i;
select pg_temp.sc('b_owner', format($q$select public.whatsapp_account_save(%L, '200000000000003', '100000000000003', '+91 98765 43212', true, 'shop_b')::text$q$, tests.tid('b')));
select pg_temp.sc('b_owner', format($q$select public.whatsapp_account_set_status(%L, 'active')::text$q$, tests.tid('b')));
insert into n values ('other', pg_temp.ch(format($q$select public.wa_ingest_inbound('100000000000003', 'wamid.B1', '0091234567821', 'Test Customer', 'image', null, %L::timestamptz, %L, 1, false)::text$q$, (app.outbox_now() - interval '1 minute')::text, pg_temp.h('0091234567821')))::jsonb);

-- A. closed
select is((select count(*) from pg_proc p where p.proname like '%customer\_photo%' and (not p.prosecdef and p.proname not in ('customer_photo_days') or p.proconfig is distinct from array['search_path=""'] or has_function_privilege('anon', p.oid, 'execute') or has_function_privilege('service_role', p.oid, 'execute'))), 0::bigint, 'A1 every function is a definer with a fixed search_path, and nobody signed out can call one');
select is((select count(*) from unnest(array['anon', 'authenticated', 'service_role']) r, unnest(array['workspace.customer_photos', 'workspace.customer_photo_files']) t where has_table_privilege(r, t, 'select') or has_table_privilege(r, t, 'insert') or has_table_privilege(r, t, 'delete')), 0::bigint, 'A2 no client role touches the tables');
select is((select public::text from storage.buckets where id = 'customer-photos'), 'false', 'A3 the bucket is private');
select is(pg_temp.sc('a_owner', format('select public.wa_customer_photo(%L, %L, ''12345678'')::text', tests.tid('a'), pg_temp.enq('one'))), 'ERR:42501', 'A4 an Owner cannot note a photo');
select is(pg_temp.sc('a_owner', f), 'ERR:42501', 'A5 nor do the worker''s part: ' || f) from unnest(array['select public.scheduler_customer_photos_claim(5)::text', 'select public.scheduler_customer_photo_removals(5)::text',
  'select public.scheduler_customer_photo_stored(gen_random_uuid(), gen_random_uuid(), 10, 10)::text', 'select public.scheduler_customer_photo_failed(gen_random_uuid(), gen_random_uuid(), true, false)::text', 'select public.scheduler_customer_photo_removed(gen_random_uuid(), true)::text']) f;

-- B. noted
select is(pg_temp.note('one', '1234567890') || ' ' || pg_temp.note('one', '1234567890') || ' ' || pg_temp.note('two', '1234567891'), 'noted duplicate noted', 'B1 a photo is noted once, with or without a caption');
select is(pg_temp.note('text', '1234567892'), 'not_a_photo', 'B2 a text has no photo');
select is(pg_temp.note('gone', '../v25.0/me') || ' ' || pg_temp.note('gone', '1234567893'), 'ERR:22023 noted', 'B3 an id that is not a number is refused');
select is(pg_temp.ch(format('select public.wa_customer_photo(%L, %L, ''1234567890'') ->> ''outcome''', tests.tid('b'), pg_temp.enq('ask'))), 'not_a_photo', 'B4 never under another business');
select pg_temp.note('ask', '1234567894');
insert into workspace.customer_checks (tenant_id, contact_id, state) select tests.tid('a'), (r ->> 'contact_id')::uuid, 'ask' from n where k = 'ask' on conflict (tenant_id, contact_id) do update set state = 'ask', answered_at = null, answered_by = null;
select is(pg_temp.shown('a_sales', 'one') ->> 'state', 'waiting', 'B5 the chat says it is coming');
select is(pg_temp.shown('a_sales', 'ask') ->> 'state', 'gone', 'B6 ...not for a person nobody has called a customer');

-- C. fetched
create temp table c1 as select pg_temp.claim() as j;
select is((select jsonb_array_length(j) from c1), 3, 'C1 the worker gets the three, not the person who may be private');
select is((select string_agg(distinct x ->> 'token_ref', ',') from c1, jsonb_array_elements(j) x), 'shop_a', 'C2 with the NAME of the shop''s own token');
select is((select string_agg(distinct x ->> 'phone_number_id', ',') from c1, jsonb_array_elements(j) x), '100000000000001', 'C2b and the number it was sent to');
select is((select count(*) from workspace.customer_photo_files where remove_after = app.outbox_now() + interval '1 hour'), 3::bigint, 'C3 every file is down for removal before it exists');
select is(jsonb_array_length(pg_temp.claim()), 0, 'C4 a second worker gets none of them');
select is(pg_temp.store('one') || ' ' || pg_temp.store('two'), 'true true', 'C5 two are stored');
select is((select count(*) from workspace.customer_photo_files where remove_after is null), 2::bigint, 'C6 and are kept');
select is((select media_id from workspace.customer_photos where enquiry_id = pg_temp.enq('one')), null, 'C7 Meta''s id is not kept');
select is(coalesce(pg_temp.sch(format('select public.scheduler_customer_photo_failed(%L, %L, false, false)::text', pg_temp.enq('gone'), pg_temp.file_of('gone'))), ''), '', 'C8 (one attempt fails)');
select is(pg_temp.state_of('gone') || ' ' || jsonb_array_length(pg_temp.claim()) || ' ' || jsonb_array_length(pg_temp.removals()), 'waiting 0 1', 'C9 it waits for its next time, and the files of the attempt are to be removed');
select pg_temp.pin(app.outbox_now() + interval '3 minutes');
select is(jsonb_array_length(pg_temp.claim()), 1, 'C10 tried again after two minutes');
select pg_temp.sch(format('select public.scheduler_customer_photo_failed(%L, %L, true, false)::text', pg_temp.enq('gone'), pg_temp.file_of('gone')));
select is(pg_temp.state_of('gone') || ' ' || (pg_temp.shown('a_owner', 'gone') ->> 'state'), 'gone gone', 'C11 Meta no longer has it: the chat keeps its line');
select is((select count(*) from workspace.customer_photos where state = 'gone' and (media_id is not null or file_id is not null)), 0::bigint, 'C12 nothing is left of it');

-- D. who sees it
select is(pg_temp.shown(u, 'one') ->> 'path', tests.tid('a') || '/' || pg_temp.file_of('one') || '.jpg', 'D1 the place of the photo: ' || u) from unnest(array['a_owner', 'a_admin', 'a_sales']) u;
select is(pg_temp.shown(u, 'one') #>> '{}', 'ERR:42501', 'D2 not for ' || u) from unnest(array['a_viewer', 'b_owner']) u;
select is(pg_temp.sees(u, 'one'), '2', 'D3 the storage rule lets both files be read: ' || u) from unnest(array['a_owner', 'a_admin', 'a_sales', 'outsider']) u;
select is(pg_temp.sees(u, 'one'), '0', 'D4 and not by ' || u) from unnest(array['a_viewer', 'b_owner', 'b_admin']) u;
select is(pg_temp.sc('a_owner', 'insert into storage.objects (bucket_id, name) values (''customer-photos'', ''x/y.jpg'') returning name') like 'ERR:%', true, 'D5 an Owner cannot put a file there');
select is(pg_temp.sc('b_owner', format('select public.conversation_customer_photos(%L, array[%L]::uuid[])::text', tests.tid('b'), pg_temp.enq('one'))), '[]', 'D6 another business that knows the message''s id gets nothing');
select is(app.customer_photo_readable('customer-photos') or app.customer_photo_readable('../x.jpg'), false, 'D7 another shape of name is no photo');

-- E. "Yes, a customer"
update workspace.customer_checks set state = 'yes', answered_at = now() where contact_id = (select (r ->> 'contact_id')::uuid from n where k = 'ask');
select is((select x ->> 'photo_id' from jsonb_array_elements(pg_temp.claim()) x), pg_temp.enq('ask')::text, 'E1 after "Yes" the photo is fetched');

-- F. one person is erased, one photo stored and one on its way
create temp table f as select pg_temp.file_of('one') as one, pg_temp.file_of('ask') as ask, pg_temp.file_of('two') as two;
select is(pg_temp.erase('e1', 'contact', (select (r ->> 'contact_id')::uuid from n where k = 'one')) ->> 'status', 'executed', 'F1 the person is erased');
select is((select count(*) from workspace.customer_photos where enquiry_id = pg_temp.enq('one')), 0::bigint, 'F2 the row is gone');
select is(pg_temp.sc('a_owner', format('select count(*)::text from storage.objects where name like %L', '%/' || (select one from f) || '%')), '0', 'F3 no address can be signed any more, before the file itself is removed');
select is((select count(*) from jsonb_array_elements(pg_temp.removals()) x where x ->> 'file_id' = (select one from f)::text), 1::bigint, 'F4 the worker is to remove the files');
select pg_temp.sch(format('select public.scheduler_customer_photo_removed(%L, false)::text', (select one from f)));
select is((select count(*) from jsonb_array_elements(pg_temp.removals()) x where x ->> 'file_id' = (select one from f)::text) || ' ' || (select count(*) from workspace.customer_photo_files where file_id = (select one from f)), '0 1', 'F5 storage refused: not forgotten, tried again later');
select pg_temp.pin(app.outbox_now() + interval '16 minutes');
select pg_temp.sch(format('select public.scheduler_customer_photo_removed(%L, true)::text', (select one from f)));
select is((select count(*) from workspace.customer_photo_files where file_id = (select one from f)), 0::bigint, 'F6 removed: the last trace goes');
select pg_temp.erase('e2', 'contact', (select (r ->> 'contact_id')::uuid from n where k = 'ask'));
select is(pg_temp.sch(format('select public.scheduler_customer_photo_stored(%L, %L, 100, 100)::text', pg_temp.enq('ask'), (select ask from f))), 'false', 'F7 a photo that arrives after the erasure is not kept');
select is((select remove_after is not null from workspace.customer_photo_files where file_id = (select ask from f)), true, 'F8 and its files stay down for removal');
select is(pg_temp.note('one', '1234567890'), 'not_a_photo', 'F9 an erased person''s photo cannot be noted again');
select is(pg_temp.sees('a_owner', 'two'), '2', 'F10 the other person''s photo stays');

-- I. a fair share between businesses; an upload that failed keeps its hour
select pg_temp.note('s' || i, '222222222' || i) from generate_series(1, 4) i;
select is(pg_temp.ch(format('select public.wa_customer_photo(%L, %L, ''2222222229'') ->> ''outcome''', tests.tid('b'), pg_temp.enq('other'))), 'noted', 'I1 (the other business has a photo too)');
update workspace.customer_photos set next_try_at = app.outbox_now() - interval '30 seconds' where enquiry_id in (select pg_temp.enq('s' || i) from generate_series(1, 4) i);
create temp table share as select pg_temp.sch('select public.scheduler_customer_photos_claim(5)::text')::jsonb as j;
select is((select string_agg(case when x ->> 'workspace_id' = tests.tid('b')::text then 'b' else 'a' end, '' order by o) from share, jsonb_array_elements(j) with ordinality e (x, o)), 'aaaba', 'I2 after three of one business the other one''s turn comes, although its photo is younger; with nobody else waiting the fourth is taken too');
create function pg_temp.fail(p text, p_uploading boolean) returns interval language plpgsql as $$
declare f uuid := pg_temp.file_of(p);
begin
  perform pg_temp.sch(format('select public.scheduler_customer_photo_failed(%L, %L, false, %L)::text', pg_temp.enq(p), f, p_uploading));
  return (select remove_after - app.outbox_now() from workspace.customer_photo_files where file_id = f);
end $$;
select is(pg_temp.fail('s1', false), interval '0', 'I3 nothing was sent to storage: the files can be forgotten now');
select is(pg_temp.fail('s2', true) || ' ' || pg_temp.state_of('s2') || ' ' || (pg_temp.file_of('s2') is null), '01:00:00 waiting true', 'I4 an upload that failed may still finish: looked for in an hour, and the photo is tried again with new files');

-- G. too late, too often, too old
select pg_temp.note('late', '1234567895'), pg_temp.note('old', '1234567896');
select pg_temp.pin(app.outbox_now() + interval '6 minutes');
select is(pg_temp.shown('a_owner', 'late') ->> 'state', 'gone', 'G1 a photo that takes long is not promised');
update workspace.customer_photos set attempts = 6, next_try_at = app.outbox_now() where enquiry_id = pg_temp.enq('late');
select is((select count(*) from jsonb_array_elements(pg_temp.claim()) x where x ->> 'photo_id' = pg_temp.enq('late')::text) || ' ' || pg_temp.state_of('late'), '0 gone', 'G2 six attempts, then no more');
select pg_temp.sch(format('select public.scheduler_customer_photo_failed(%L, %L, false, false)::text', pg_temp.enq('old'), pg_temp.file_of('old')));
select pg_temp.pin(app.outbox_now() + interval '7 days');
select is((select count(*) from jsonb_array_elements(pg_temp.claim()) x where x ->> 'photo_id' = pg_temp.enq('old')::text) || ' ' || pg_temp.state_of('old'), '0 gone', 'G3 after six days Meta has nothing: not asked');
select is((select count(*) from jsonb_array_elements(pg_temp.removals()) x where x ->> 'file_id' = (select two from f)::text), 0::bigint, 'G4 a week old photo is kept');
select pg_temp.pin(app.outbox_now() + interval '84 days');
select is((select count(*) from jsonb_array_elements(pg_temp.removals()) x where x ->> 'file_id' = (select two from f)::text) || ' ' || pg_temp.state_of('two'), '1 expired', 'G5 after 90 days its files are to be removed');
select is(pg_temp.shown('a_owner', 'two') - 'message_id', '{"state": "expired", "width": null, "height": null}'::jsonb, 'G6 the chat says so, without a place');

-- H. the whole business
select pg_temp.note('last', '1234567899');
select pg_temp.claim();
select is(pg_temp.store('last'), 'true', 'H1 (one more is stored)');
create temp table h as select pg_temp.file_of('last') as last, pg_temp.erase('e9', 'tenant', null) as r, (select count(*) from workspace.customer_photos where workspace_id = tests.tid('a')) as had;
select is((select r ->> 'status' from h), 'executed', 'H2 the workspace is erased');
select is((select jsonb_path_query_first(r, '$.**.counts') ->> 'customer_photos.deleted' from h), (select had::text from h), 'H3 every row is counted');
select is((select count(*) from workspace.customer_photos where workspace_id = tests.tid('a')), 0::bigint, 'H4 and gone');
select is((select count(*) from workspace.customer_photo_files where workspace_id = tests.tid('a') and remove_after is null) || ' ' || (select count(*) from jsonb_array_elements(pg_temp.removals()) x where x ->> 'file_id' = (select last from h)::text), '0 1', 'H5 no file is kept, the worker is to remove it');

select * from finish();
rollback;
