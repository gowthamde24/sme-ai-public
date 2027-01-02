-- A demo business never sends a WhatsApp message (migrations 20261231998905 and 998907: rows being sent, the confirm): the one claim ends its queued messages at once (blocked, reason demo) and
-- hands nothing to the sender; a real business is unchanged.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select app.operator_set_outbox(true);
update public.outbox_settings set auto_send_enabled = true;

create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;

insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, channel, body, language, category, status, reason, request_sha256, created_by)
values (tests.rid('ma1'), tests.tid('a'), tests.rid('a_lead'), tests.rid('a_contact'), 'whatsapp', 'Your visit is tomorrow at 11.', 'en', 'info', 'queued', 'auto_allowed', repeat('a', 64), tests.uid('a_owner')),
       (tests.rid('ma2'), tests.tid('a'), tests.rid('a_lead'), tests.rid('a_contact'), 'whatsapp', 'Later reminder.', 'en', 'info', 'queued', 'auto_allowed', repeat('b', 64), tests.uid('a_owner')),
       (tests.rid('mb1'), tests.tid('b'), tests.rid('b_lead'), tests.rid('b_contact'), 'whatsapp', 'Your order is ready.', 'en', 'info', 'queued', 'auto_allowed', repeat('c', 64), tests.uid('b_owner'));
update public.outbox_messages set scheduled_for = now() + interval '2 days' where id = tests.rid('ma2');
insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, channel, body, language, category, status, reason, request_sha256, created_by)
values (tests.rid('ma3'), tests.tid('a'), tests.rid('a_lead'), tests.rid('a_contact'), 'whatsapp', 'Being sent right now.', 'en', 'info', 'queued', 'auto_allowed', repeat('d', 64), tests.uid('a_owner'));
update public.outbox_messages set claimed_at = app.outbox_now() - interval '1 minute' where id = tests.rid('ma3');   -- its sender took it a minute ago
create function pg_temp.err(p_sql text) returns text language plpgsql as $$ begin execute p_sql; return 'ok'; exception when others then return sqlstate || ': ' || sqlerrm; end $$;
select ok(pg_temp.err(format('select app.operator_set_demo(%L, true)', tests.tid('a'))) like 'P0001: this business (%) has 3 waiting message(s)%', 'D1 marking a business with waiting messages demo is refused and says how many');
select is((select demo from public.tenants where id = tests.tid('a')), false, 'D2 and nothing changed');
select ok(pg_temp.err(format('select app.operator_set_demo(%L, true)', gen_random_uuid())) like 'P0002: no business with the id%', 'D2b an unknown id says so');
select app.operator_set_demo(tests.tid('a'), true, p_confirm => true);
select is((select demo from public.tenants where id = tests.tid('a')), true, 'D3 with the confirm it is demo');

select is(pg_temp.sc('a_owner', format('select public.outbox_claim_due(%L, 10)::text', tests.tid('a'))), '[]', 'A1 a demo business: the claim hands nothing to the sender');
select is((select string_agg(status || '/' || reason, ',' order by id) from public.outbox_messages where tenant_id = tests.tid('a') and id <> tests.rid('ma3')), 'blocked/demo,blocked/demo',
          'A2 every queued message is ended at once (also one scheduled for later): never left waiting to go out late');
select is((select status from public.outbox_messages where id = tests.rid('ma3')), 'queued', 'A3 one its sender claimed a minute ago is left to the sender (not shown as not sent)');
select is((select count(*)::int from public.outbox_messages where tenant_id = tests.tid('a') and status = 'queued'), 1, 'A3b nothing else queued remains');
select is((select status from public.outbox_messages where id = tests.rid('mb1')), 'queued', 'B1 a real business is not touched');
select ok(pg_temp.sc('b_owner', format('select public.outbox_claim_due(%L, 10)::text', tests.tid('b'))) not like 'ERR:%', 'B2 its own claim runs as before');
select is((select coalesce(reason, '-') from public.outbox_messages where id = tests.rid('mb1')) <> 'demo', true, 'B3 and its message is never ended as a test business');

select * from finish();
rollback;
