-- Every shop gets its turn in the worker's passes, and a row that failed does not hold the front (migration 20261231998806). Shop a has many older rows, shop b (or the newest of 60 shops) has one.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.seed_t008();
select tests.seed_t009();
select tests.cn_guards_off();
select app.operator_set_outbox(true);
select app.operator_register_scheduler('outsider@test.local');
select app.operator_enable_assistant((select slug from public.tenants where id = tests.tid('a')));
select app.operator_enable_assistant((select slug from public.tenants where id = tests.tid('b')));
select tests.open_gate('a');
select tests.open_gate('b');
create function pg_temp.pin(p timestamptz) returns void language plpgsql as $fn$
begin execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p::text); end $fn$;
create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), p_sql); exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.sch(p_sql text) returns text language sql as $$ select pg_temp.sc('outsider', p_sql) $$;
create function pg_temp.failed(p_kind text, p_ref uuid) returns text language sql as $$ select pg_temp.sch(format('select public.scheduler_claim_failed(%L, %L)::text', p_kind, p_ref)) $$;
create function pg_temp.got(p_fn text, p_limit integer) returns text language plpgsql as $$
declare r text := pg_temp.sch(format('select public.%I(%s)::text', p_fn, p_limit));
begin
  if r like 'ERR:%' then return r; end if;
  return (select 'a' || count(*) filter (where e ->> 'tenant_id' = tests.tid('a')::text) || ' b' || count(*) filter (where e ->> 'tenant_id' = tests.tid('b')::text) from jsonb_array_elements(r::jsonb) e);
end $$;

select pg_temp.pin(now());
insert into public.contacts (id, tenant_id, company_id, full_name, phone)
select tests.rid('ca' || n), tests.tid('a'), tests.rid('a_company'), 'Person ' || n, '+91 97000 1' || lpad(n::text, 4, '0') from generate_series(1, 8) n
union all select tests.rid('cb'), tests.tid('b'), tests.rid('b_company'), 'Person b', '+91 97000 20001';
insert into public.leads (id, tenant_id, company_id, contact_id, source)
select tests.rid('la' || n), tests.tid('a'), tests.rid('a_company'), tests.rid('ca' || n), 'whatsapp' from generate_series(1, 8) n
union all select tests.rid('lb'), tests.tid('b'), tests.rid('b_company'), tests.rid('cb'), 'whatsapp';
insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via)
select tests.rid('ea' || n), tests.tid('a'), tests.rid('la' || n), 'whatsapp'::public.enquiry_channel, now() - interval '3 hours' + make_interval(mins => n), 'Is this in stock?', 'manual'::public.record_origin from generate_series(1, 8) n
union all select tests.rid('eb'), tests.tid('b'), tests.rid('lb'), 'whatsapp'::public.enquiry_channel, now() - interval '1 hour', 'Are you open today?', 'manual'::public.record_origin;
-- One scene: change the world, ask, and undo the changes. The answers live in a variable, so undoing them loses nothing, and every check (is) runs outside: pgTAP counts all of them
-- (a "rollback to savepoint" would also take back what pgTAP wrote down, and finish() would say "No tests run").
create function pg_temp.scene(p_change text, p_asks text[]) returns text[] language plpgsql as $scene$
declare
  v_ask text;
  v_one text;
  v_all text[] := '{}';
begin
  begin
    execute p_change;
    foreach v_ask in array p_asks loop
      if v_ask ~ '^(update|insert)' then
        execute v_ask;
        v_all := v_all || array[null::text];
        continue;
      end if;
      execute v_ask into v_one;
      v_all := v_all || array[v_one];
    end loop;
    raise exception 'undo the scene' using errcode = 'ZZ999';
  exception when sqlstate 'ZZ999' then
    null;
  end;
  return v_all;
end $scene$;

-- A. the assistant's replies
create temp table scene_1 as select pg_temp.scene($change$insert into workspace.auto_reply (workspace_id, enabled) values (tests.tid('a'), true), (tests.tid('b'), true);$change$, array[
  $a$select (pg_temp.got('scheduler_auto_reply_pending', 5))::text$a$,
  $a$select (pg_temp.got('scheduler_auto_reply_pending', 2))::text$a$,
  $a$select ((select string_agg(e ->> 'enquiry_id', ',' order by e ->> 'received_at') from jsonb_array_elements(pg_temp.sch('select public.scheduler_auto_reply_pending(5)::text')::jsonb) e where e ->> 'tenant_id' = tests.tid('a')::text))::text$a$,
  $a$select ((pg_temp.failed('auto_reply', tests.rid('ea1')))::jsonb ->> 'tries')::text$a$,
  $a$select (position(tests.rid('ea1')::text in pg_temp.sch('select public.scheduler_auto_reply_pending(20)::text')))::text$a$,
  $a$select (position(tests.rid('ea2')::text in pg_temp.sch('select public.scheduler_auto_reply_pending(20)::text')) > 0)::text$a$,
  $a$select (pg_temp.pin(now() + interval '3 minutes'))::text$a$,
  $a$select (position(tests.rid('ea1')::text in pg_temp.sch('select public.scheduler_auto_reply_pending(20)::text')) > 0)::text$a$,
  $a$select (pg_temp.failed('auto_reply', tests.rid('ea1')))::text$a$,
  $a$select ((select tries || ' ' || (next_at - last_at) from workspace.claim_waits where ref = tests.rid('ea1')))::text$a$,
  $a$update workspace.claim_waits set tries = 30 where ref = tests.rid('ea1')$a$,
  $a$select (pg_temp.failed('auto_reply', tests.rid('ea1')))::text$a$,
  $a$select ((select (next_at - last_at)::text from workspace.claim_waits where ref = tests.rid('ea1')))::text$a$,
  $a$select ((select count(*)::integer from workspace.auto_reply_done))::text$a$]) as got;
select is((select got[1] from scene_1), 'a4 b1', 'A1: eight older messages of one shop, 5 places: the other shop has its turn');
select is((select got[2] from scene_1), 'a1 b1', 'A2: two places, two shops: one each');
select is((select got[3] from scene_1), ((select string_agg(tests.rid('ea' || n)::text, ',' order by n) from generate_series(1, 4) n))::text, 'A3: inside a shop the oldest first');
select is((select got[4] from scene_1), '1', 'A4: a message that could not be handled is written down');
select is((select got[5] from scene_1), (0)::text, 'A5: it waits');
select is((select got[6] from scene_1), (true)::text, 'A6: the others do not');
select is((select got[8] from scene_1), (true)::text, 'A7: after 2 minutes it is offered again: no message is lost');
select is((select got[10] from scene_1), '2 00:04:00', 'A8: the second time it waits 4 minutes');
select is((select got[13] from scene_1), '00:15:00', 'A9: never more than a quarter of an hour');
select is((select got[14] from scene_1), (0)::text, 'A10: nothing is marked as answered');

-- B. the "we are away" reply
create temp table scene_2 as select pg_temp.scene($change$insert into workspace.away_reply (workspace_id, enabled) values (tests.tid('a'), true), (tests.tid('b'), true);$change$, array[
  $a$select (pg_temp.got('scheduler_away_reply_pending', 5))::text$a$,
  $a$select pg_temp.failed('away_reply', tests.rid('ea' || n)) from generate_series(1, 8) n$a$,
  $a$select (pg_temp.got('scheduler_away_reply_pending', 5))::text$a$,
  $a$select ((select count(*)::integer from workspace.claim_waits where kind = 'away_reply' and workspace_id = tests.tid('a')))::text$a$]) as got;
select is((select got[1] from scene_2), 'a4 b1', 'B1: every shop has its turn');
select is((select got[3] from scene_2), 'a0 b1', 'B2: messages that failed wait');
select is((select got[4] from scene_2), (8)::text, 'B3: with their shop');

-- C. the lead reader
create temp table scene_3 as select pg_temp.scene($change$select 1$change$, array[
  $a$select (pg_temp.got('scheduler_lead_reads_pending', 3))::text$a$,
  $a$select pg_temp.failed('lead_read', tests.rid('la' || n)) from generate_series(1, 8) n$a$,
  $a$select (pg_temp.got('scheduler_lead_reads_pending', 3))::text$a$,
  $a$update workspace.claim_waits set next_at = now() - interval '1 second' where ref = tests.rid('la1')$a$,
  $a$select (pg_temp.got('scheduler_lead_reads_pending', 3))::text$a$,
  $a$update workspace.claim_waits set tries = 30 where ref = tests.rid('la1')$a$,
  $a$select (pg_temp.failed('lead_read', tests.rid('la1')))::text$a$,
  $a$select ((select (next_at - last_at)::text from workspace.claim_waits where ref = tests.rid('la1')))::text$a$]) as got;
select is((select got[1] from scene_3), 'a2 b1', 'C1: eight leads of one shop, 3 places: every shop has its turn');
select is((select got[3] from scene_3), 'a0 b1', 'C2: a read that gave nothing waits');
select is((select got[5] from scene_3), 'a1 b1', 'C3: and is offered again');
select is((select got[8] from scene_3), '03:00:00', 'C4: a read waits three hours at most');

-- D. held first months: 55 older ones of verified shops, and two that are over their time, one of them of a shop whose papers are stuck (since 998817 a stuck one waits for its 14 days like the others)
insert into public.tenants (id, name, slug) select tests.rid('t' || n), 'Shop ' || n, 'fair-shop-' || n from generate_series(1, 57) n;
insert into telephony.line_reserves (tenant_id, amount_paise, state, ref, placed_at, due_at)
select tests.rid('t' || n), 49900, 'held', tests.rid('ref' || n), app.outbox_now() - interval '30 days', app.outbox_now() - interval '20 days' + make_interval(mins => case when n = 56 then 90 else n end) from generate_series(1, 57) n;
insert into telephony.business_clients (tenant_id, client_id, state, created_by) select tests.rid('t' || n), 1000 + n, case when n = 56 then 'stuck' else 'verified' end, tests.uid('a_owner') from generate_series(1, 56) n;
select is((select string_agg(e ->> 'tenant_id', ',') from jsonb_array_elements(pg_temp.sch('select public.scheduler_line_reserves_due(50)::text')::jsonb) e), tests.rid('t57') || ',' || tests.rid('t56'), 'D1: 55 verified shops take no place; exactly the two that are due, the oldest first');
select is((select e ->> 'client_id' from jsonb_array_elements(pg_temp.sch('select public.scheduler_line_reserves_due(50)::text')::jsonb) e where e ->> 'tenant_id' = tests.rid('t56')::text), null, 'D2: without the client: none is deleted at VoiceLink (998817)');
select is(pg_temp.failed('line_refund', tests.rid('t57'))::jsonb ->> 'tries', '1', 'D2a: a refund that failed is written down');
select is((select string_agg(e ->> 'tenant_id', ',') from jsonb_array_elements(pg_temp.sch('select public.scheduler_line_reserves_due(1)::text')::jsonb) e), tests.rid('t56')::text, 'D2b: it waits and the one place goes to the next');
select pg_temp.pin(now() + interval '3 minutes');
select is(jsonb_array_length(pg_temp.sch('select public.scheduler_line_reserves_due(50)::text')::jsonb), 2, 'D2c: after its wait it is offered again');
select pg_temp.pin(now());
update telephony.line_reserves set state = 'refunded', closed_at = now() where tenant_id in (tests.rid('t56'), tests.rid('t57'));
select is(pg_temp.sch('select public.scheduler_line_reserves_due(50)::text'), '[]', 'D3: what was given back is not offered again');

-- E. the calendars: 56 connected ones with nothing to do, and one that is due
insert into integrations.google_calendar_links (tenant_id, member_id, block_busy, write_events, busy_refreshed_at, channel_id, channel_resource_id, channel_expires_at)
select tests.rid('t' || n), tests.uid('a_owner'), true, true, now() - case when n = 57 then interval '2 hours' else interval '5 minutes' end, gen_random_uuid(), 'res' || n, now() + interval '6 days' from generate_series(1, 57) n;
select is((select string_agg(e ->> 'tenant_id', ',') from jsonb_array_elements(pg_temp.sch('select public.scheduler_gcal_links()::text')::jsonb) e), tests.rid('t57')::text, 'E1: only the calendar with something to do, whatever its id');
update integrations.google_calendar_links set busy_refreshed_at = now() - interval '3 hours' where tenant_id = tests.rid('t3');
select is((select e ->> 'tenant_id' from jsonb_array_elements(pg_temp.sch('select public.scheduler_gcal_links(1)::text')::jsonb) e), tests.rid('t3')::text, 'E2: one place: the calendar that was synced longest ago');
select is((select (e ? 'synced_at')::text || ' ' || (e ->> 'busy_due') || ' ' || (e ? 'secret_name')::text from jsonb_array_elements(pg_temp.sch('select public.scheduler_gcal_links(1)::text')::jsonb) e), 'false true true', 'E3: the same fields as before');
select pg_temp.failed('google_calendar', tests.rid('t3'));
select is((select string_agg(e ->> 'tenant_id', ',') from jsonb_array_elements(pg_temp.sch('select public.scheduler_gcal_links()::text')::jsonb) e), tests.rid('t57')::text, 'E4: a calendar whose pass failed waits, the other has its turn');
insert into integrations.calendar_connections (tenant_id, kind, block_busy, write_events, busy_refreshed_at)
select tests.rid('t' || n), 'outlook', true, true, now() - case when n in (3, 57) then make_interval(hours => n) else interval '5 minutes' end from generate_series(1, 57) n;
select is((select string_agg(e ->> 'tenant_id', ',') from jsonb_array_elements(pg_temp.sch('select public.scheduler_cal_outlook_links()::text')::jsonb) e), tests.rid('t57') || ',' || tests.rid('t3'), 'E5: Outlook: only those with something to do, the longest ago first');
select pg_temp.failed('outlook', tests.rid('t57'));
select is((select string_agg(e ->> 'tenant_id', ',') from jsonb_array_elements(pg_temp.sch('select public.scheduler_cal_outlook_links()::text')::jsonb) e), tests.rid('t3')::text, 'E6: and one that failed waits');

-- F. who may say that a row failed
select is(pg_temp.sc('a_owner', format('select public.scheduler_claim_failed(%L, %L)::text', 'auto_reply', tests.rid('ea1'))), 'ERR:42501', 'F1: the worker only');
select is(pg_temp.failed('something', tests.rid('ea1')), 'ERR:22023', 'F2: a closed list of kinds');
select is(pg_temp.failed('auto_reply', gen_random_uuid()), 'ERR:23503', 'F3: a row that is not there is refused');
select is((select count(*)::integer from information_schema.role_table_grants where table_schema = 'workspace' and table_name = 'claim_waits' and grantee in ('anon', 'authenticated', 'public', 'service_role')), 0, 'F4: nobody reads the table');
select is((select has_function_privilege('anon', 'public.scheduler_claim_failed(text, uuid)', 'execute')), false, 'F5: not without signing in');

-- G. the mails to the owners: both shops are on day 11 of their trial, one place
select app.billing_edit(true);
insert into public.billing_subscriptions (tenant_id, plan_id, catalogue_version, status, provider, provider_ref, payment_method_on_file, trial_started_at, trial_ends_at, updated_by)
select tests.tid(t), 'growth', (select max(version) from billing.catalogue_versions), 'trialing', 'fake', 'sub_fake_' || t, true, now() - interval '11 days 1 hour', now() + interval '2 days 23 hours', tests.uid(t || '_owner') from unnest(array['a', 'b']) t;
select app.billing_edit(false);
select app.operator_set_billing_enforced(true);
create function pg_temp.trial(p_limit integer) returns jsonb language sql as $$ select pg_temp.sch(format('select public.scheduler_billing_trial_due(%s)::text', p_limit))::jsonb $$;
create function pg_temp.mail_failed(p jsonb, p_sent integer) returns jsonb language sql as $$ select pg_temp.sch(format('select public.scheduler_mail_failed(%L, %L, %L, %s)::text', 'mail_trial', p ->> 'tenant_id', p ->> 'wait_ref', p_sent))::jsonb $$;
create temp table first_mail as select pg_temp.trial(1) -> 0 as r;
select is((select r ->> 'sent' from first_mail), '0', 'G1: nobody has the mail');
select is((select pg_temp.mail_failed(r, 1) ->> 'tries' from first_mail), '1', 'G2: one of the owners has it, the other mail was refused');
select isnt(pg_temp.trial(1) -> 0 ->> 'tenant_id', (select r ->> 'tenant_id' from first_mail), 'G3: the one place goes to the other shop');
select is(jsonb_array_length(pg_temp.trial(10)), 1, 'G4: and the first shop waits');
select pg_temp.pin(now() + interval '3 minutes');
select is((select e ->> 'sent' from jsonb_array_elements(pg_temp.trial(10)) e, first_mail f where e ->> 'tenant_id' = f.r ->> 'tenant_id'), '1', 'G5: it comes back with who has it');
select pg_temp.mail_failed(r, 2) from first_mail;
select pg_temp.mail_failed(r, 0) from first_mail;
select is((select sent || ' ' || tries from workspace.claim_waits where kind = 'mail_trial'), '2 2', 'G6: who has the mail is never forgotten; the count starts anew when more of them have it');
delete from workspace.claim_waits where kind = 'mail_trial';
select pg_temp.mail_failed(r, 0) from first_mail, generate_series(1, 4);
select is((select sent || ' ' || tries from workspace.claim_waits where kind = 'mail_trial'), '0 4', 'G6a: four tries, nobody has it');
select is((select pg_temp.mail_failed(r, 1) ->> 'tries' from first_mail), '1', 'G6b: the first owner has it: the tries before that do not count against the second');
select is((select pg_temp.mail_failed(r, 1) ->> 'tries' from first_mail), '2', 'G6c: from then on they do');
update workspace.claim_waits set tries = 30;
select pg_temp.mail_failed(r, 1) from first_mail;
select is((select (next_at - last_at)::text from workspace.claim_waits where kind = 'mail_trial'), '06:00:00', 'G7: a mail waits six hours at most');
select is((select pg_temp.sc('a_owner', format('select public.scheduler_mail_failed(%L, %L, %L, 0)::text', 'mail_trial', r ->> 'tenant_id', r ->> 'wait_ref')) from first_mail), 'ERR:42501', 'G8: the worker only');
select is(pg_temp.sch(format('select public.scheduler_mail_failed(%L, %L, %L, 3)::text', 'mail_trial', tests.tid('a'), gen_random_uuid())), 'ERR:22023', 'G9: 0, 1 or 2');
select is(pg_temp.sch(format('select public.scheduler_mail_failed(%L, %L, %L, 0)::text', 'mail_trial', gen_random_uuid(), gen_random_uuid())), 'ERR:23503', 'G10: a shop that is not there is refused');

-- H. receipts and the status of the templates
insert into pricing.invoices (tenant_id, number, kind, ref, subtotal_paise, gst_paise, total_paise, issued_at)
select tests.tid(t), 'S19-2627-9' || (case when t = 'a' then '00001' else '00002' end), 'topup', 'fair-' || t, 50000, 9000, 59000, now() - case when t = 'a' then interval '2 hours' else interval '1 hour' end from unnest(array['a', 'b']) t;
select is(pg_temp.got('scheduler_receipts_due', 1), 'a1 b0', 'H1: the older receipt first');
select pg_temp.sch(format('select public.scheduler_mail_failed(%L, %L, %L, 0)::text', 'mail_receipt', tests.tid('a'), pg_temp.sch('select public.scheduler_receipts_due(1)::text')::jsonb -> 0 ->> 'wait_ref'));
select is(pg_temp.got('scheduler_receipts_due', 1), 'a0 b1', 'H2: a receipt that cannot be sent leaves the place to the next one');
select is(pg_temp.failed('templates', tests.tid('a'))::jsonb ->> 'tries', '1', 'H3: a WhatsApp account that did not answer waits');

select * from finish();
rollback;
