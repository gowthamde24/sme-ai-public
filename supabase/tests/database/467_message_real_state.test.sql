-- A list and a "Call people" report say what became of the message NOW (migration 20261231998807): waiting, stopped or failed is never "sent"; closed words only.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();

create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.msg(p_id text, p_status text, p_reason text) returns void language sql as $$
  insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, channel, body, language, category, status, reason, request_sha256, created_by)
  values (tests.rid(p_id), tests.tid('a'), tests.rid('a_lead'), tests.rid('a_contact'), 'whatsapp', 'Shall we call you this week?', 'en', 'followup', p_status, p_reason, repeat('a', 64), tests.uid('a_owner')) $$;

-- one list and one task, each with one person
insert into public.outreach_batches (id, tenant_id, name, goal, channel, language, message_text, status, plan_sha256, created_by, approved_by, approved_at)
values (tests.rid('b1'), tests.tid('a'), 'List one', 'general', 'whatsapp', 'en', 'Shall we call you this week?', 'running', repeat('b', 64), tests.uid('a_owner'), tests.uid('a_owner'), now());
insert into public.outreach_items (id, tenant_id, batch_id, contact_id, lead_id, status, last_result) values (tests.rid('i1'), tests.tid('a'), tests.rid('b1'), tests.rid('a_contact'), tests.rid('a_lead'), 'done', 'sent');
select is(pg_temp.val('a_sales', format($q$select public.task_save(%L, %L, 'Ask them for a time', 'en', 'planned', 'supplier_price_enquiry', null, null,
  '{"channel": "whatsapp", "goal": "Ask for a time", "questions": [], "script_notes": "", "message_text": "Shall we call you this week?", "window": {"date": "2026-11-02", "from_minute": 600, "to_minute": 1140}, "follow_up": {"kind": "none", "after_days": null}}'::jsonb,
  '{"contacts": 1, "calls": 0, "messages": 1, "minutes": 0, "cost_paise": 80, "basis": "fake"}'::jsonb, 80, %L::jsonb) ->> 'status'$q$, tests.tid('a'), tests.rid('t1'),
  format('[{"contact_id": "%s", "lead_id": "%s"}]', tests.rid('a_contact'), tests.rid('a_lead')))), 'planned', 'S1 (setup) a task');

create function pg_temp.item(p_key text, p_user text default 'a_sales') returns text language sql as $$
  select pg_temp.val(p_user, format('select public.outreach_items_list(%L, %L) -> 0 ->> %L', tests.tid('a'), tests.rid('b1'), p_key)) $$;
create function pg_temp.rep(p_key text, p_user text default 'a_viewer') returns text language sql as $$
  select pg_temp.val(p_user, format('select public.task_report(%L, %L) -> ''rows'' -> 0 ->> %L', tests.tid('a'), tests.rid('t1'), p_key)) $$;
-- the step and the task's row point at this message; what they stored at that moment is "sent"
create function pg_temp.point(p_msg text, p_n integer) returns void language sql as $$
  insert into public.outreach_attempts (tenant_id, item_id, n, channel, at, result, message_id) values (tests.tid('a'), tests.rid('i1'), p_n, 'whatsapp', now(), 'sent', tests.rid(p_msg));
  update public.task_contacts set message_id = tests.rid(p_msg), message_status = 'sent' where task_id = tests.rid('t1') $$;

-- the count beside "done": people whose latest message finally did not go / done
create function pg_temp.cnt(p_user text default 'a_sales') returns text language sql as $$
  select pg_temp.val(p_user, format('select (p ->> ''messages_not_sent'') || ''/'' || (p ->> ''done'') from (select public.outreach_batch_get(%L, %L) -> ''progress'' as p) x', tests.tid('a'), tests.rid('b1'))) $$;

-- A. no message yet
select is(pg_temp.item('message_status'), null, 'A1 no WhatsApp step: no state');
select is(pg_temp.rep('message_status'), null, 'A2 no message: no state');
select is(pg_temp.cnt(), '0/1', 'A3 no message: nothing did not go; the person is done');

-- B. it waits
select pg_temp.msg('m1', 'needs_approval', 'auto_off');
select pg_temp.point('m1', 1);
select is(pg_temp.item('message_status'), 'needs_approval', 'B1 the list says that it waits for an OK');
select is(pg_temp.item('last_result'), 'needs_approval', 'B2 ... and its last result is not "sent"');
select is(pg_temp.rep('message_status'), 'needs_approval', 'B3 so does the report');
select is(pg_temp.cnt(), '0/1', 'B3b a message that waits for an OK is not counted');
select pg_temp.msg('m2', 'queued', 'quiet_hours');
select pg_temp.point('m2', 2);
select is(pg_temp.item('message_status') || '/' || pg_temp.item('message_reason'), 'queued/quiet_hours', 'B4 the latest step counts: it waits for the morning');
select is(pg_temp.rep('message_status') || '/' || pg_temp.rep('message_reason'), 'queued/quiet_hours', 'B5 the same in the report');
select is(pg_temp.cnt(), '0/1', 'B6 nor one that waits for the morning');

-- C. it did not go
update public.outbox_messages set status = 'failed', reason = 'send_failed', failure_code = 'template_required', attempts = 1 where id = tests.rid('m2');
select is(pg_temp.item('message_status') || '/' || pg_temp.item('message_reason'), 'failed/template_required', 'C1 the list says that it failed, and why');
select is(pg_temp.rep('message_status') || '/' || pg_temp.rep('message_reason'), 'failed/template_required', 'C2 so does the report');
select is(pg_temp.item('last_result'), 'failed', 'C3 never "sent"');
select is(pg_temp.cnt(), '1/1', 'C3b a failed message is counted, and "done" keeps its meaning');
select pg_temp.msg('m3', 'blocked', 'stopped');
select pg_temp.point('m3', 3);
select is(pg_temp.rep('message_status') || '/' || pg_temp.rep('message_reason'), 'blocked/stopped', 'C4 stopped, with the reason');
select is(pg_temp.cnt(), '1/1', 'C5 a stopped message is counted; one person is counted once');

-- D. it went; then WhatsApp says that it was not delivered
select pg_temp.msg('m4', 'queued', 'auto_allowed');
select pg_temp.point('m4', 4);
update public.outbox_messages set status = 'sent', sent_at = now(), adapter = 'fake', adapter_message_id = 'x-4', attempts = 1 where id = tests.rid('m4');
select is(pg_temp.item('message_status'), 'sent', 'D1 sent is sent');
select is(pg_temp.rep('message_reason'), null, 'D2 ... without a reason');
select is(pg_temp.cnt(), '0/1', 'D2b a later message went: nothing is counted any more');
insert into integrations.wa_message_status (message_id, tenant_id, wamid, status, failed_at, error_word) values (tests.rid('m4'), tests.tid('a'), 'wamid.x4', 'failed', now(), 'unreachable');
select is(pg_temp.item('message_status') || '/' || pg_temp.item('message_reason'), 'failed/unreachable', 'D3 not delivered: the list says so');
select is(pg_temp.rep('message_status') || '/' || pg_temp.rep('message_reason'), 'failed/unreachable', 'D4 and the report');
select is(pg_temp.cnt(), '1/1', 'D5 not delivered is counted');

-- E. a step that was refused before any message was made
insert into public.outreach_attempts (tenant_id, item_id, n, channel, at, result) values (tests.tid('a'), tests.rid('i1'), 5, 'whatsapp', now(), 'blocked');
select is(pg_temp.item('message_status'), 'blocked', 'E1 blocked, without a message');
select is(pg_temp.cnt(), '1/1', 'E2 and it is counted');
select is(pg_temp.val('a_sales', format('select public.outreach_batches_list(%L) -> 0 -> ''progress'' ->> ''messages_not_sent''', tests.tid('a'))), '1', 'E3 the list of lists says the same');
select ok(pg_temp.val('a_sales', format('select public.outreach_batch_get(%L, %L) -> ''progress''', tests.tid('a'), tests.rid('b1')))::jsonb ?& array['total', 'waiting', 'waiting_for_minutes', 'done', 'calls_made', 'connected', 'interested', 'minutes_used'], 'E4 every count from before is still there');

-- F. the doors
select is(pg_temp.item('message_status', 'a_viewer'), 'ERR:42501', 'F1 a Viewer does not read a list, as before');
select is(pg_temp.rep('message_status', 'b_owner'), 'ERR:42501', 'F2 another business reads nothing');
select is(app.message_truth(tests.tid('b'), tests.rid('m4')), null::jsonb, 'F3 a message of another business is not found');
select is((select count(*)::int from pg_proc p where p.oid = 'app.message_truth(uuid, uuid)'::regprocedure and (has_function_privilege('authenticated', p.oid, 'execute') or has_function_privilege('service_role', p.oid, 'execute'))), 0, 'F4 no role calls the helper');

select * from finish();
rollback;
