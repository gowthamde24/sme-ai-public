-- The fixed WhatsApp location reply and the content flags (migration 20261231998680, review of #1693): the workspace's OWN saved address and link in the fixed reply raise no flag, while any other word of
-- the same message, and every other message with the same words, is flagged as before. Only the scheduler account submits it, and only a text that holds the saved link. All data is invented.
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
  perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_consent(%L, %L, 'whatsapp', 'granted', 'explicit_consent', 'web_form', 'form:loc')$q$, tests.tid('a'), tests.rid(p_label || '_c')));
end $$;
create function pg_temp.inbound(p_lead text, p_body text default 'send location') returns uuid language plpgsql as $$
declare v uuid := gen_random_uuid();
begin
  perform pg_temp.mk(p_lead);
  insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via) values (v, tests.tid('a'), tests.rid(p_lead), 'whatsapp', timestamptz '2026-10-05 13:55:00+05:30', p_body, 'manual');
  return v;
end $$;
create function pg_temp.loc(p_enq uuid, p_text text, p_user text default 'outsider') returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.scheduler_location_reply_submit(%L, %L, 'en', null)::text$q$, p_enq, p_text)) $$;
create function pg_temp.plain(p_enq uuid, p_text text) returns text language sql as $$
  select pg_temp.sc('outsider', format($q$select public.scheduler_auto_reply_submit(%L, %L, 'en', null, false)::text$q$, p_enq, p_text)) $$;
create function pg_temp.state(p_lead text) returns text language sql as $$
  select status || '/' || reason || '/' || array_to_string(flags, ',') from public.outbox_messages where lead_id = tests.rid(p_lead) $$;

select pg_temp.pin(timestamptz '2026-10-05 14:00:00+05:30');
select pg_temp.sc('a_owner', format($q$select public.auto_reply_set(%L, true)::text$q$, tests.tid('a')));
insert into public.outbox_settings (tenant_id, auto_send_enabled, per_customer_daily_limit) values (tests.tid('a'), true, 5) on conflict (tenant_id) do update set auto_send_enabled = true;
-- the owner's saved address holds a money word (bank) and a complaint word (court)
insert into workspace.profiles (tenant_id, address_line, area, town, pincode, maps_url)
values (tests.tid('a'), 'Near Example Bank, Court Road', 'Test Market', 'Testtown', '500001', 'https://maps.app.goo.gl/TestPinA1')
on conflict (tenant_id) do update set address_line = excluded.address_line, area = excluded.area, town = excluded.town, pincode = excluded.pincode, maps_url = excluded.maps_url;
create temp table loc_e (k text, id uuid);
insert into loc_e values ('l1', pg_temp.inbound('l1')), ('l2', pg_temp.inbound('l2')), ('l3', pg_temp.inbound('l3')), ('l4', pg_temp.inbound('l4')), ('l5', pg_temp.inbound('l5')), ('l6', pg_temp.inbound('l6'));

-- A. catalog and who may call it
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'scheduler_location_reply_submit'
            and p.prosecdef and p.proconfig @> array['search_path=""'] and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 1::bigint,
          'A1: a SECURITY DEFINER function with an empty search_path, for authenticated callers only');
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'outbox_flag_text'
            and (has_function_privilege('authenticated', p.oid, 'execute') or has_function_privilege('anon', p.oid, 'execute'))), 0::bigint, 'A2: the helper is callable by no client role');
select is(pg_temp.loc((select id from loc_e where k = 'l1'), 'Our shop address: Near Example Bank, Court Road' || E'\n' || 'Google Maps: https://maps.app.goo.gl/TestPinA1', 'a_owner'), 'ERR:42501', 'A3: a workspace Owner cannot submit it');

-- B. a normal reply with the same address words is flagged as before
select pg_temp.plain((select id from loc_e where k = 'l1'), 'Our shop address: Near Example Bank, Court Road, Test Market, Testtown - 500001');
select is(split_part(pg_temp.state('l1'), '/', 1) || '/' || split_part(pg_temp.state('l1'), '/', 2), 'needs_approval/money', 'B1: an ordinary automatic reply with the address waits for the Owner, as before');

-- C. the fixed reply: the saved address and link raise no flag
select is((pg_temp.loc((select id from loc_e where k = 'l2'), 'Our shop address: Near Example Bank, Court Road, Test Market, Testtown - 500001' || E'\n' || 'Timings: Monday - Saturday, 10 AM - 8 PM' || E'\n' || 'Google Maps: https://maps.app.goo.gl/TestPinA1'))::jsonb ->> 'outcome', 'submitted', 'C1: the fixed reply is submitted');
select is(pg_temp.state('l2'), 'queued/auto_allowed/', 'C2: queued with no flag: the owner''s own address does not hold it');
select is((select result from workspace.auto_reply_done where enquiry_id = (select id from loc_e where k = 'l2')), 'answered', 'C3: recorded as answered, once (the same auto-reply record)');
select is(coalesce(current_setting('app.location_reply_tenant', true), ''), '', 'C4: the setting is off again after the call');

-- D. any OTHER word of the same message is still flagged
select pg_temp.loc((select id from loc_e where k = 'l3'), 'Our shop address: Near Example Bank, Court Road' || E'\n' || 'Discount today' || E'\n' || 'Google Maps: https://maps.app.goo.gl/TestPinA1');
select is(split_part(pg_temp.state('l3'), '/', 2), 'money', 'D1: a money word outside the saved address still holds it for the Owner');
select pg_temp.loc((select id from loc_e where k = 'l4'), 'Near Example Bank, Court Road, police complaint' || E'\n' || 'https://maps.app.goo.gl/TestPinA1');
select is(split_part(pg_temp.state('l4'), '/', 2), 'complaint', 'D2: a complaint word outside the saved address still holds it');

-- E. after a fixed reply, the same transaction flags an ordinary reply as before (the setting does not leak)
select pg_temp.plain((select id from loc_e where k = 'l5'), 'Our shop address: Near Example Bank, Court Road');
select is(split_part(pg_temp.state('l5'), '/', 2), 'money', 'E1: an ordinary reply after a fixed one is flagged as before');

-- F. only a text with the saved link goes this way
select is(pg_temp.loc((select id from loc_e where k = 'l6'), 'Our shop address: Near Example Bank, Court Road'), 'ERR:22023', 'F1: a text without the saved link is refused');
select is(pg_temp.loc((select id from loc_e where k = 'l6'), 'Google Maps: https://maps.app.goo.gl/SomeOtherPin'), 'ERR:22023', 'F2: another link is refused');
select is((select count(*) from public.outbox_messages where lead_id = tests.rid('l6')), 0::bigint, 'F3: nothing was submitted for them');
select is((pg_temp.loc(gen_random_uuid(), 'x https://maps.app.goo.gl/TestPinA1'))::jsonb ->> 'outcome', 'not_pending', 'F4: an unknown message is not pending');

select * from finish();
rollback;
