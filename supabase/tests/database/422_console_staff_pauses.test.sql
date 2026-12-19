-- Staff pauses (migration 20261231998450, staff console PR-6): every kind pauses exactly as the shop's own pause does (a batch, a rule and a plan with the word `staff`), the wrong business and
-- the wrong state are refused, finance is refused and support is allowed, one staff-log row the shop sees per change, and the shop's own resume still works afterwards. Real functions, rolled back.
begin;
select no_plan();
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_owner', 's_support', 's_finance']) n;
select app.operator_register_staff('s_owner@staff.test', 'Gowtham R', 'owner');
select app.operator_register_staff('s_support@staff.test', 'Anu Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');

-- a call with a second factor and a fresh authenticator code; returns the text of the answer or ERR:<state>
create function pg_temp.sc(p_user text, p_age integer, p_sql text) returns text language plpgsql as $$
declare v text;
begin
  perform set_config('request.jwt.claims', json_build_object('sub', tests.uid(p_user), 'role', 'authenticated', 'aal', 'aal2', 'session_id', 'sess-' || p_user || '-0001',
    'amr', json_build_array(json_build_object('method', 'password', 'timestamp', extract(epoch from now())::bigint - 9000), json_build_object('method', 'totp', 'timestamp', extract(epoch from now())::bigint - p_age)))::text, true);
  perform set_config('request.jwt.claim.sub', tests.uid(p_user)::text, true);
  perform set_config('role', 'authenticated', true);
  execute p_sql into v;
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return v;
exception when others then
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return 'ERR:' || sqlstate;
end $$;
-- a staff pause of one row of business p_tenant
create function pg_temp.p(p_user text, p_kind text, p_row text, p_tenant text default 'a') returns text language sql as $$
  select pg_temp.sc(p_user, 10, format($q$select public.admin_pause(%L, %L, %L, 'incident', 'It floods the shop with calls')::text$q$, tests.tid(p_tenant), p_kind, tests.rid(p_row)))
$$;
-- the shop's own call, as its owner
create function pg_temp.shop(p_sql text) returns text language sql as $$ select pg_temp.sc('a_owner', 10, p_sql) $$;
create function pg_temp.logs() returns bigint language sql as $$ select count(*) from admin.audit where action = 'staff_pause' $$;

-- two of everything in business a (one for staff, one for the shop's own pause to compare with), one in business b
insert into public.lead_sources (id, tenant_id, kind, tag, label, token_hash, token_hint, created_by)
select tests.rid(n), tests.tid(t), 'webhook', 'webhook', 'Source ' || n, encode(sha256(convert_to(n, 'UTF8')), 'hex'), 'abcd', tests.uid(t || '_owner')
  from (values ('src1', 'a'), ('src2', 'a'), ('srcb', 'b')) v(n, t);
insert into public.lead_sheet_links (id, tenant_id, sheet_id, gid, mapping, header_sha, created_by)
select tests.rid(n), tests.tid(t), replace(tests.rid(n)::text, '-', 'a') || 'bcdefgh', null, '{}'::jsonb, repeat('8', 64), tests.uid(t || '_owner')
  from (values ('sl1', 'a'), ('sl2', 'a'), ('slb', 'b')) v(n, t);
insert into public.crm_connections (id, tenant_id, type, events, created_by)
select tests.rid(n), tests.tid(t), ty, array['lead.created'], tests.uid(t || '_owner')
  from (values ('crm1', 'a', 'zoho_crm'), ('crm2', 'a', 'kylas'), ('crmb', 'b', 'zoho_crm')) v(n, t, ty);
insert into public.webhook_endpoints (id, tenant_id, url, events, secret_last4, created_by, active)
select tests.rid(n), tests.tid(t), 'https://hooks.example.com/' || n, array['lead.created'], 'abcd', tests.uid(t || '_owner'), true
  from (values ('wh1', 'a'), ('wh2', 'a'), ('whb', 'b')) v(n, t);
insert into public.campaigns (id, tenant_id, name, kind, language, message_text, steps, created_by, status, approved_by, approved_at)
select tests.rid(n), tests.tid('a'), 'Campaign ' || n, 'payment_due', 'en', 'Dear {{name}}, reminder', '[{"offset_days": 0, "time": "10:00"}]'::jsonb, tests.uid('a_owner'),
       st, case when st = 'draft' then null else tests.uid('a_owner') end, case when st = 'draft' then null else now() end
  from (values ('cmp1', 'running'), ('cmp2', 'approved'), ('cmpd', 'draft')) v(n, st);
insert into public.outreach_batches (id, tenant_id, name, goal, channel, language, plan_sha256, created_by, status, approved_by, approved_at)
select tests.rid(n), tests.tid(t), 'Batch ' || n, 'general', 'call', 'en', repeat('a', 64), tests.uid(t || '_owner'), 'running', tests.uid(t || '_owner'), now()
  from (values ('ob1', 'a'), ('ob2', 'a'), ('obb', 'b')) v(n, t);
insert into public.outreach_rules (id, tenant_id, source, action, goal, channel, language, approved_by)
select tests.rid(n), tests.tid(t), 'src_' || n, 'call_within_minutes', 'general', 'call', 'en', tests.uid(t || '_owner')
  from (values ('or1', 'a'), ('or2', 'a'), ('orb', 'b')) v(n, t);
insert into public.tasks (id, tenant_id, instruction, language, created_by, status, approved_by, approved_at)
select tests.rid(n), tests.tid('a'), 'Call the new leads ' || n, 'en', tests.uid('a_owner'), st, case when st = 'planned' then null else tests.uid('a_owner') end, case when st = 'planned' then null else now() end
  from (values ('tk1', 'running'), ('tk2', 'approved'), ('tkp', 'planned')) v(n, st);

-- A. who may, the reason, the kind
select is(pg_temp.p('s_finance', 'outreach_batch', 'ob1'), 'ERR:42501', 'A1: finance may not');
select is(pg_temp.p('a_owner', 'outreach_batch', 'ob1'), 'ERR:SM941', 'A2: a shop owner uses the shop''s own button, not this');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_pause(%L, 'outreach_batch', %L, 'incident', 'x')::text$q$, tests.tid('a'), tests.rid('ob1'))), 'ERR:SM946', 'A3: a reason');
select is(pg_temp.p('s_support', 'assistant', 'ob1'), 'ERR:22023', 'A4: only the eight kinds');
select is(pg_temp.p('s_support', 'lead_source', 'ob1'), 'ERR:23503', 'A5: an id that is not of that kind is not found');
select is((select status from public.outreach_batches where id = tests.rid('ob1')), 'running', 'A6: nothing changed on a refusal');
select is(pg_temp.logs(), 0::bigint, 'A7: no staff-log row for a refusal');
select is(has_function_privilege('anon', 'public.admin_pause(uuid, text, uuid, text, text)', 'execute'), false, 'A8: closed to anon');

-- B. every kind pauses (support and the staff owner), exactly as the shop's own pause does
select is((pg_temp.p('s_support', 'lead_source', 'src1')::jsonb ->> 'paused'), 'true', 'B1: a lead source');
select unalike(pg_temp.shop(format($q$select public.lead_source_set_status(%L, %L, 'paused')::text$q$, tests.tid('a'), tests.rid('src2'))), 'ERR:%', 'the shop pauses its own twin row (1)');
select is((select array_agg(status order by id) from public.lead_sources where id in (tests.rid('src1'), tests.rid('src2'))), array['paused', 'paused'], 'B1b: ...the same status as the shop''s own pause');

select is((pg_temp.p('s_support', 'sheet_link', 'sl1')::jsonb ->> 'kind'), 'sheet_link', 'B2: a Google Sheet link');
select unalike(pg_temp.shop(format($q$select public.lead_sheet_link_action(%L, %L, 'pause')::text$q$, tests.tid('a'), tests.rid('sl2'))), 'ERR:%', 'the shop pauses its own twin row (2)');
select is((select array_agg(status order by id) from public.lead_sheet_links where id in (tests.rid('sl1'), tests.rid('sl2'))), array['paused', 'paused'], 'B2b: ...the same as the shop''s own pause');

select is((pg_temp.p('s_owner', 'crm_push', 'crm1')::jsonb ->> 'paused'), 'true', 'B3: the leads sent to a CRM (the connection named by its id)');
select unalike(pg_temp.shop(format($q$select public.crm_connection_update(%L, 'kylas', null, null, false)::text$q$, tests.tid('a'))), 'ERR:%', 'the shop pauses its own twin row (3)');
select is((select array_agg(active::text || ':' || (failing_since is null)::text order by id) from public.crm_connections where id in (tests.rid('crm1'), tests.rid('crm2'))),
          array['false:true', 'false:true'], 'B3b: ...the same as the shop''s own switch-off');

select is((pg_temp.p('s_support', 'webhook', 'wh1')::jsonb ->> 'paused'), 'true', 'B4: a webhook');
select unalike(pg_temp.shop(format($q$select public.webhook_endpoint_update(%L, %L, p_active => false)::text$q$, tests.tid('a'), tests.rid('wh2'))), 'ERR:%', 'the shop pauses its own twin row (4)');
select is((select array_agg(active order by id) from public.webhook_endpoints where id in (tests.rid('wh1'), tests.rid('wh2'))), array[false, false], 'B4b: ...the same as the shop''s own switch-off');

select is((pg_temp.p('s_support', 'campaign', 'cmp1')::jsonb ->> 'paused'), 'true', 'B5: a running campaign');
select unalike(pg_temp.shop(format($q$select public.campaign_set_state(%L, %L, 'pause')::text$q$, tests.tid('a'), tests.rid('cmp2'))), 'ERR:%', 'the shop pauses its own twin row (5)');
select is((select array_agg(status || ':' || (paused_at is not null)::text order by id) from public.campaigns where id in (tests.rid('cmp1'), tests.rid('cmp2'))),
          array['paused:true', 'paused:true'], 'B5b: ...the same as the shop''s own pause');
select is((select count(*) from public.audit_events where entity_id = tests.rid('cmp1') and action = 'campaign.pause' and new_values ->> 'status' = 'paused'), 1::bigint,
          'B5c: the shop''s audit row, like its own pause writes');

select is((pg_temp.p('s_support', 'outreach_batch', 'ob1')::jsonb ->> 'paused'), 'true', 'B6: a calling list');
select unalike(pg_temp.shop(format($q$select public.outreach_batch_state(%L, %L, 'pause')::text$q$, tests.tid('a'), tests.rid('ob2'))), 'ERR:%', 'the shop pauses its own twin row (6)');
select is((select array_agg(status || ':' || paused_reason || ':' || (paused_at is not null)::text order by id) from public.outreach_batches where id in (tests.rid('ob1'), tests.rid('ob2'))),
          (select array_agg(case id when tests.rid('ob1') then 'paused:staff:true' else 'paused:owner:true' end order by id) from public.outreach_batches where id in (tests.rid('ob1'), tests.rid('ob2'))),
          'B6b: ...the same as the shop''s own pause, with the word staff');

select is((pg_temp.p('s_support', 'outreach_rule', 'or1')::jsonb ->> 'paused'), 'true', 'B7: a standing rule');
select unalike(pg_temp.shop(format($q$select public.outreach_rule_state(%L, %L, 'pause')::text$q$, tests.tid('a'), tests.rid('or2'))), 'ERR:%', 'the shop pauses its own twin row (7)');
select is((select array_agg(active::text || ':' || paused_reason || ':' || (paused_at is not null)::text order by id) from public.outreach_rules where id in (tests.rid('or1'), tests.rid('or2'))),
          (select array_agg(case id when tests.rid('or1') then 'false:staff:true' else 'false:owner:true' end order by id) from public.outreach_rules where id in (tests.rid('or1'), tests.rid('or2'))),
          'B7b: ...the same as the shop''s own pause, with the word staff');

select is((pg_temp.p('s_support', 'task', 'tk1')::jsonb ->> 'paused'), 'true', 'B8: a plan');
select unalike(pg_temp.shop(format($q$select public.task_set_state(%L, %L, 'pause')::text$q$, tests.tid('a'), tests.rid('tk2'))), 'ERR:%', 'the shop pauses its own twin row (8)');
select is((select array_agg(status || ':' || pause_reason order by id) from public.tasks where id in (tests.rid('tk1'), tests.rid('tk2'))),
          (select array_agg(case id when tests.rid('tk1') then 'paused:staff' else 'paused:owner' end order by id) from public.tasks where id in (tests.rid('tk1'), tests.rid('tk2'))),
          'B8b: ...the same as the shop''s own pause, with the word staff');
select is((select count(*) from public.audit_events where entity_id = tests.rid('tk1') and action = 'task.pause'), 1::bigint, 'B8c: the shop''s audit row, like its own pause writes');

-- C. one staff-log row per change, seen by the shop, naming the kind and the reason
select is(pg_temp.logs(), 8::bigint, 'C1: one row for each of the eight pauses');
select is((select count(*) from admin.audit where action = 'staff_pause' and customer_visible and tenant_id = tests.tid('a') and target_kind = 'business' and reason_code = 'incident'), 8::bigint,
          'C2: every row is the shop''s to see');
select is((select count(*) from admin.audit where action = 'staff_pause' and reason_text = 'Paused a calling list: It floods the shop with calls' and staff_id = tests.uid('s_support')), 1::bigint,
          'C3: the row names the kind and carries the reason typed');
select is(app.support_action_word('staff_pause'), 'staff_pause', 'C4: the shop''s activity log names it with its own word');

-- D. the wrong business, the wrong state
select is(pg_temp.p('s_support', 'outreach_batch', 'obb'), 'ERR:23503', 'D1: a row of another business is not found');
select is(pg_temp.p('s_support', 'lead_source', 'srcb'), 'ERR:23503', 'D2: ...for a lead source too');
select is(pg_temp.p('s_support', 'webhook', 'wh1', 'b'), 'ERR:23503', 'D3: business a''s row named under business b is not found');
select is((select array_agg(status order by id) from public.lead_sources where id = tests.rid('srcb')), array['active'], 'D4: business b''s source is untouched');
select is(pg_temp.p('s_support', 'campaign', 'cmpd'), 'ERR:22023', 'D5: a draft campaign is not paused (only approved or running, as the shop''s own pause)');
select is(pg_temp.p('s_support', 'campaign', 'cmp1'), 'ERR:22023', 'D6: nor a paused one again');
select is(pg_temp.p('s_support', 'task', 'tkp'), 'ERR:22023', 'D7: a plan that is not approved is not paused');
select is(pg_temp.p('s_support', 'outreach_batch', 'ob1'), 'ERR:22023', 'D8: a calling list that is not running is not paused');
select is(pg_temp.p('s_support', 'outreach_rule', 'or1'), 'ERR:22023', 'D9: a rule that is off is not paused again');
select is(pg_temp.logs(), 8::bigint, 'D10: no staff-log row for a refusal');

-- E. the shop resumes a staff pause with its own button
select unalike(pg_temp.shop(format($q$select public.lead_source_set_status(%L, %L, 'active')::text$q$, tests.tid('a'), tests.rid('src1'))), 'ERR:%', 'E1: the shop resumes the lead source');
select is((select status from public.lead_sources where id = tests.rid('src1')), 'active', 'E1b: ...and it is on');
select unalike(pg_temp.shop(format($q$select public.task_set_state(%L, %L, 'resume')::text$q$, tests.tid('a'), tests.rid('tk1'))), 'ERR:%', 'E2: the shop resumes the plan');
select is((select status || ':' || coalesce(pause_reason, '-') from public.tasks where id = tests.rid('tk1')), 'running:-', 'E2b: ...and its pause word is gone');
select unalike(pg_temp.shop(format($q$select public.outreach_batch_state(%L, %L, 'resume')::text$q$, tests.tid('a'), tests.rid('ob1'))), 'ERR:%', 'E3: the shop resumes the calling list');
select is((select status || ':' || coalesce(paused_reason, '-') from public.outreach_batches where id = tests.rid('ob1')), 'running:-', 'E3b: ...and it is running again');
select unalike(pg_temp.shop(format($q$select public.outreach_rule_state(%L, %L, 'resume')::text$q$, tests.tid('a'), tests.rid('or1'))), 'ERR:%', 'E4: the shop resumes the rule');
select is((select active from public.outreach_rules where id = tests.rid('or1')), true, 'E4b: ...and it is on');

-- F. the pause words: `staff` is allowed, the coupled CHECKs still hold
select throws_ok(format($q$update public.tasks set pause_reason = 'staff' where id = %L$q$, tests.rid('tk1')), '23514', null, 'F1: a running plan cannot carry a pause word');
select throws_ok(format($q$update public.outreach_batches set paused_reason = 'nobody' where id = %L$q$, tests.rid('ob2')), '23514', null, 'F2: the closed list is still closed');

-- G. what can be paused (the console's list): under the reason grant, ids and states only, this business only
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_business_pausable(%L, %L)::text$q$, tests.tid('a'), gen_random_uuid())), 'ERR:SM944', 'G1: no reason grant, no list');
select is(pg_temp.sc('s_finance', 10, format($q$select public.admin_business_pausable(%L, %L)::text$q$, tests.tid('a'), gen_random_uuid())), 'ERR:42501', 'G2: finance may not');
create temp table g as select (pg_temp.sc('s_support', 10, format($q$select public.admin_access_open(%L, 'profile', 'support_ticket', 'The shop says the calls never stop')::text$q$, tests.tid('a')))::jsonb ->> 'access_id')::uuid as id;
create temp table pl as select pg_temp.sc('s_support', 10, format($q$select public.admin_business_pausable(%L, %L)::text$q$, tests.tid('a'), (select id from g)))::jsonb as j;
select is((select string_agg(k, ',' order by k) from pl, jsonb_object_keys(j) k), 'campaign,crm_push,lead_source,outreach_batch,outreach_rule,sheet_link,task,webhook', 'G3: the eight kinds');
select is((select string_agg(distinct kind || '.' || k, ',' order by kind || '.' || k) from pl, jsonb_each(j) e(kind, arr), jsonb_array_elements(arr) el, jsonb_object_keys(el) k),
          'campaign.id,campaign.status,crm_push.active,crm_push.failing_since,crm_push.id,crm_push.type,lead_source.id,lead_source.kind,lead_source.last_received_at,lead_source.status,'
          || 'outreach_batch.id,outreach_batch.paused_reason,outreach_batch.status,outreach_rule.active,outreach_rule.id,outreach_rule.paused_reason,sheet_link.id,sheet_link.last_error,'
          || 'sheet_link.last_synced_at,sheet_link.status,task.id,task.pause_reason,task.status,webhook.active,webhook.failing_since,webhook.id',
          'G4: ids and states only: never a URL, a secret, a label or a name');
select is((select position('hooks.example.com' in j::text) + position('Source ' in j::text) + position('Batch ' in j::text) from pl), 0, 'G5: no address and no label appears anywhere');
select is((select jsonb_array_length(j -> 'lead_source') + jsonb_array_length(j -> 'sheet_link') + jsonb_array_length(j -> 'crm_push') + jsonb_array_length(j -> 'webhook')
                + jsonb_array_length(j -> 'campaign') + jsonb_array_length(j -> 'outreach_batch') + jsonb_array_length(j -> 'outreach_rule') + jsonb_array_length(j -> 'task') from pl), 18,
          'G6: every row of this business is listed');
select is((select count(*) from pl, unnest(array['srcb', 'slb', 'crmb', 'whb', 'obb', 'orb']) n where position(tests.rid(n)::text in j::text) > 0), 0::bigint, 'G7: another business''s rows are absent');
select is((select x ->> 'paused_reason' from pl, jsonb_array_elements(j -> 'outreach_batch') x where x ->> 'id' = tests.rid('ob2')::text), 'owner', 'G8: the pause word is shown');
select is((select count(*) from admin.audit where action = 'read' and tenant_id = tests.tid('a') and staff_id = tests.uid('s_support') and not customer_visible), 1::bigint, 'G9: one read row the shop does not see');

select * from finish();
rollback;
