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

-- G. the count (its own join) and app.message_truth (what a person's row says) never drift apart: one list per state, both asked for the same person
create function pg_temp.drift(p_name text, p_status text, p_wa text, p_word text, p_result text default 'sent') returns text language plpgsql as $$
declare v_b uuid := gen_random_uuid(); v_i uuid := gen_random_uuid(); v_m uuid := gen_random_uuid(); v_row text; v_n text;
begin
  insert into public.outreach_batches (id, tenant_id, name, goal, channel, language, message_text, status, plan_sha256, created_by, approved_by, approved_at)
  values (v_b, tests.tid('a'), p_name, 'general', 'whatsapp', 'en', 'Shall we call you this week?', 'running', repeat('b', 64), tests.uid('a_owner'), tests.uid('a_owner'), now());
  insert into public.outreach_items (id, tenant_id, batch_id, contact_id, lead_id, status, last_result) values (v_i, tests.tid('a'), v_b, tests.rid('a_contact'), tests.rid('a_lead'), 'done', p_result);
  if p_status is not null then
    insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, channel, body, language, category, status, reason, request_sha256, created_by)
    values (v_m, tests.tid('a'), tests.rid('a_lead'), tests.rid('a_contact'), 'whatsapp', 'Shall we call you this week?', 'en', 'followup', case when p_status in ('sent', 'failed') then 'queued' else p_status end,
            case p_status when 'blocked' then 'stopped' when 'needs_approval' then 'auto_off' else 'auto_allowed' end, repeat('a', 64), tests.uid('a_owner'));
    if p_status = 'sent' then
      update public.outbox_messages set status = 'sent', sent_at = now(), adapter = 'fake', adapter_message_id = v_m::text, attempts = 1 where id = v_m;
    elsif p_status = 'failed' then
      update public.outbox_messages set status = 'failed', reason = 'send_failed', failure_code = 'template_required', attempts = 1 where id = v_m;
    end if;
    if p_wa is not null then
      insert into integrations.wa_message_status (message_id, tenant_id, wamid, status, error_word) values (v_m, tests.tid('a'), 'wamid.' || v_m, p_wa, p_word);
    end if;
  end if;
  insert into public.outreach_attempts (tenant_id, item_id, n, channel, at, result, message_id) values (tests.tid('a'), v_i, 1, 'whatsapp', now(), p_result, case when p_status is not null then v_m end);
  v_row := pg_temp.val('a_sales', format('select public.outreach_items_list(%L, %L) -> 0 ->> ''message_status''', tests.tid('a'), v_b));
  v_n := pg_temp.val('a_sales', format('select public.outreach_batch_get(%L, %L) -> ''progress'' ->> ''messages_not_sent''', tests.tid('a'), v_b));
  return case when coalesce(v_row, '') in ('failed', 'blocked') then '1' else '0' end || '/' || v_n;
end $$;
select is(pg_temp.drift(x.name, x.status, x.wa, x.word, x.result), x.want || '/' || x.want, 'G ' || x.name || ': the row and the count agree')
  from (values ('waits for an OK', 'needs_approval', null, null, 'sent', '0'), ('queued', 'queued', null, null, 'sent', '0'), ('failed', 'failed', null, null, 'sent', '1'), ('stopped', 'blocked', null, null, 'sent', '1'),
               ('sent, WhatsApp silent', 'sent', null, null, 'sent', '0'), ('sent, on its way', 'sent', 'sent', null, 'sent', '0'), ('sent, on its way with an error', 'sent', 'sent', 'unreachable', 'sent', '1'),
               ('delivered', 'sent', 'delivered', null, 'sent', '0'), ('delivered after an error', 'sent', 'delivered', 'unreachable', 'sent', '0'), ('read after an error', 'sent', 'read', 'unreachable', 'sent', '0'),
               ('not delivered', 'sent', 'failed', 'unreachable', 'sent', '1'), ('not delivered, no word', 'sent', 'failed', null, 'sent', '1'),
               ('refused before a message', null, null, null, 'blocked', '1'), ('no message, not refused', null, null, null, 'sent', '0')) x(name, status, wa, word, result, want);

-- H. the night: a list's message keeps the reason campaign_approved (an approved one owner_approved) and only its time is the morning
create function pg_temp.clock(p_instant text) returns void language plpgsql as $$
begin execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant); end $$;
create function pg_temp.night(p_id text) returns text language sql as $$
  select coalesce(app.message_truth(tests.tid('a'), tests.rid(p_id)) ->> 'message_status', '-') || '/' || coalesce(app.message_truth(tests.tid('a'), tests.rid(p_id)) ->> 'message_reason', '-') $$;
select pg_temp.clock('2026-11-02 22:30:00+05:30');
select pg_temp.msg('n1', 'queued', 'campaign_approved');
select pg_temp.msg('n2', 'queued', 'owner_approved');
select pg_temp.msg('n3', 'queued', 'owner_approved');
update public.outbox_messages set scheduled_for = app.outbox_next_open(app.outbox_now(), tenant_id) where id in (tests.rid('n1'), tests.rid('n2'));
update public.outbox_messages set scheduled_for = app.outbox_now() + interval '10 seconds' where id = tests.rid('n3');
select is((select scheduled_for from public.outbox_messages where id = tests.rid('n1')), timestamptz '2026-11-03 09:00:00+05:30', 'H1 (setup) it is due tomorrow at nine');
select is(pg_temp.night('n1'), 'queued/quiet_hours', 'H2 a list''s message at night waits for the morning');
select is(pg_temp.night('n2'), 'queued/quiet_hours', 'H3 so does an approved one');
select is(pg_temp.night('n3'), 'queued/-', 'H4 a hold of ten seconds at night is not the morning');
select pg_temp.clock('2026-11-03 06:00:00+05:30');
select is(pg_temp.night('n1'), 'queued/quiet_hours', 'H5 before nine it still waits');
select pg_temp.clock('2026-11-03 09:00:30+05:30');
select is(pg_temp.night('n1'), 'queued/-', 'H6 after nine it is simply on its way');
-- the real door: the function that lists use at night
select pg_temp.clock('2026-11-02 22:30:00+05:30');
update public.platform_flags set enabled = true where key = 'outbox_enabled';
insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid('h1'), tests.tid('a'), tests.rid('a_company'), 'Night person', '+00 90009 00001');
insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid('h1_l'), tests.tid('a'), tests.rid('a_company'), tests.rid('h1'));
select tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, tests.rid('h1'), jsonb_build_object('version', 1, 'phone', repeat('c', 64))::text));
select tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_consent(%L, %L, 'whatsapp', 'granted', 'explicit_consent', 'web_form', 'form:cp')$q$, tests.tid('a'), tests.rid('h1')));
select is(app.campaign_submit(tests.uid('a_owner'), tests.rid('h1_m'), tests.tid('a'), tests.rid('h1_l'), 'Hello, a template body exactly.', 'en', true) ->> 'reason', 'campaign_approved', 'H7 a list makes its message at night with the reason campaign_approved');
select is(pg_temp.night('h1_m'), 'queued/quiet_hours', 'H8 ... and it reads as waiting for the morning');

select * from finish();
rollback;
