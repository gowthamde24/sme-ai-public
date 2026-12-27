-- "Remember callers" (migration 20261231998854): what the phone server may read about a returning caller, and the shop's own switch. Made-up people and numbers only.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.seed_t008();
select tests.seed_t009();
select app.operator_register_scheduler('outsider@test.local');
create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal1') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.who(p_id text, p_name text, p_phone text, p_tenant text default 'a') returns void language sql as $$
  insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid(p_id), tests.tid(p_tenant), tests.rid(p_tenant || '_company'), p_name, p_phone) $$;
create function pg_temp.lead(p_id text, p_contact text, p_tenant text default 'a') returns void language sql as $$
  insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid(p_id), tests.tid(p_tenant), tests.rid(p_tenant || '_company'), tests.rid(p_contact)) $$;
create function pg_temp.call(p_id text, p_contact text, p_ago interval, p_said text, p_captured jsonb default null, p_category text default null) returns void language sql as $$
  insert into public.phone_calls (id, tenant_id, contact_id, direction, provider, sandbox, purpose, language, ai_disclosed, state, end_reason, category, summary, captured, answered_at, ended_at)
  values (tests.rid(p_id), tests.tid('a'), tests.rid(p_contact), 'inbound', 'voicelink', false, 'inbound', 'te', true, 'completed', 'goodbye', p_category, p_said, p_captured, now() - p_ago - interval '2 minutes', now() - p_ago) $$;
create function pg_temp.visit(p_id text, p_lead text, p_contact text, p_day integer, p_status text) returns void language sql as $$
  insert into public.store_visits (id, tenant_id, lead_id, contact_id, visit_date, starts_at, ends_at, purpose, note, status, created_by, request_sha256)
  select tests.rid(p_id), tests.tid('a'), tests.rid(p_lead), tests.rid(p_contact), d.day, (d.day + time '11:00') at time zone 'Asia/Kolkata', (d.day + time '11:30') at time zone 'Asia/Kolkata', 'Knee pain secret', 'Lives at secret street', 'booked', tests.uid('a_owner'), md5(p_id) || md5(p_id)
    from (select (app.visit_now() at time zone 'Asia/Kolkata')::date + p_day as day) d;
  update public.store_visits set status = p_status, confirmed_at = case when p_status = 'confirmed' then now() end, closed_at = case when p_status = 'cancelled' then now() end where id = tests.rid(p_id) and p_status <> 'booked' $$;
create function pg_temp.know(p_phone text, p_path text default null, p_user text default 'outsider', p_tenant text default 'a') returns text language sql as $$
  select pg_temp.sc(p_user, format('select %s from (select public.phone_caller_memory(%L, %L) as j) x', case when p_path is null then 'j::text' else 'j #>> ' || quote_literal(p_path) end, tests.tid(p_tenant), p_phone)) $$;
create function pg_temp.put(p_on text, p_user text default 'a_owner', p_tenant text default 'a') returns text language sql as $$
  select pg_temp.sc(p_user, format('select public.caller_memory_set(%L, %s) ->> ''enabled''', tests.tid(p_tenant), p_on)) $$;

-- A. a known caller
select pg_temp.who('p1', 'Lata Fake', '+0091000001'), pg_temp.lead('l1', 'p1'), pg_temp.lead('l1b', 'p1');
select is(pg_temp.know('+0091000001', '{known}') || '|' || pg_temp.know('+0091000001', '{name}'), 'true|Lata Fake', 'A1 the name of the one person with this number');
select is(pg_temp.know('+0091000001', '{visits}') || pg_temp.know('+0091000001', '{orders}') || pg_temp.know('+0091000001', '{quotes}') || pg_temp.know('+0091000001', '{talks}'), '[][][][]', 'A2 and nothing else when there is nothing');
select pg_temp.visit('v1', 'l1b', 'p1', 1, 'confirmed'), pg_temp.visit('v2', 'l1', 'p1', 2, 'cancelled'), pg_temp.visit('v3', 'l1', 'p1', 3, 'booked');
select is(pg_temp.know('+0091000001', '{visits,0,status}') || ',' || pg_temp.know('+0091000001', '{visits,1,status}') || ',' || pg_temp.know('+0091000001', '{visits,2,status}'), 'confirmed,cancelled,booked', 'A3 the visits to come, the next one first, a cancelled one as cancelled');
select ok(pg_temp.know('+0091000001') !~* 'secret|knee', 'A4 never a visit''s purpose or note');
select pg_temp.call('k1', 'p1', '1 hour', 'One'), pg_temp.call('k2', 'p1', '2 days', 'Two', '{"name": "Somebody"}'), pg_temp.call('k3', 'p1', '3 days', 'Three'), pg_temp.call('k4', 'p1', '4 days', 'Four'), pg_temp.call('k5', 'p1', '5 minutes', 'Stop calling', null, 'do_not_call');
select is(pg_temp.know('+0091000001', '{talks,0,on}') is not null and jsonb_array_length(pg_temp.know('+0091000001', '{talks}')::jsonb) = 3, true, 'A5 the last three calls, not a do-not-call');
select is(pg_temp.know('+0091000001', '{talks,1,name}') || pg_temp.know('+0091000001', '{said}'), 'Somebody["Somebody"]', 'A6 with the name that was said then: the phone server leaves out a call of somebody else');
select ok(pg_temp.know('+0091000001') !~ 'One|Two|Three|transcript|phone|0091000001|paise|summary|said":"', 'A7 no word of a summary, no number or amount in the answer');
-- what a call was about is never told, also not when it is the name of a product
insert into public.item_types (tenant_id, code, name, created_by, created_via) values (tests.tid('a'), 'k_hiv', 'HIV test', tests.uid('a_owner'), 'manual'), (tests.tid('a'), 'k_silk', 'Silk Sarees', tests.uid('a_owner'), 'manual');
select pg_temp.who('t1', 'Topic Fake', '+0091000011'), pg_temp.call('t1a', 't1', '1 hour', 'Asked for an HIV test and silk sarees, owes 500, do not trust. Code is 4821'), pg_temp.call('t1b', 't1', '2 hours', 'Root canal pain'), pg_temp.call('t1c', 't1', '89 days', 'Silk Sarees'), pg_temp.call('t1d', 't1', '91 days', 'Silk Sarees');
select is((select string_agg(k, ',' order by k) from jsonb_object_keys(pg_temp.know('+0091000011', '{talks,0}')::jsonb) k), 'how,name,on', 'A8 of an earlier call: the day, how, and the name said then');
select ok(pg_temp.know('+0091000011') !~* 'hiv|silk|saree|owes|500|trust|code|4821|root|canal|pain', 'A9 and no word of what it was about, a product or not');
select is(jsonb_array_length(pg_temp.know('+0091000011', '{talks}')::jsonb), 3, 'A10 nothing older than 90 days');
insert into public.enquiries (id, tenant_id, lead_id, contact_id, channel, received_at, body, body_sha256) select tests.rid('e1'), tests.tid('a'), tests.rid('l1'), tests.rid('p1'), 'whatsapp', now() - interval '10 minutes', 'My own secret words', encode(sha256('x'), 'hex');
update public.lead_profiles set need = 'Green sarees for a secret party' where lead_id = tests.rid('l1');
insert into public.lead_profiles (tenant_id, lead_id, need) select tests.tid('a'), tests.rid('l1'), 'Green sarees for a secret party' where not exists (select 1 from public.lead_profiles where lead_id = tests.rid('l1'));
select is(pg_temp.know('+0091000001', '{talks,0,how}') || coalesce(pg_temp.know('+0091000001', '{talks,0,name}'), '-'), 'chat-', 'A14 a chat: the same');
select ok(pg_temp.know('+0091000001') !~* 'secret|green', 'A15 never the messages or what was read from them');
select is((select count(*)::int from public.contacts where tenant_id = tests.tid('a') and phone like '%91000099'), 0, 'setup');

-- B. nobody, several people, another shop, put away, erased
select is(pg_temp.know('+0091000099'), '{"why": "nobody", "known": false}', 'B1 an unknown caller');
select is((select count(*)::int from public.contacts where tenant_id = tests.tid('a') and phone like '%91000099'), 0, 'B2 and nothing is made');
select pg_temp.who('p2', 'Mother Fake', '+0091000002'), pg_temp.who('p3', 'Son Fake', '+0091000002');
select is(pg_temp.know('+0091000002'), '{"why": "nobody", "known": false}', 'B3 one number, two people: no memory');
select pg_temp.who('p4', 'Same Fake', '+0091000004'), pg_temp.who('p5', ' same  fake', '+0091000004');
select pg_temp.call('k6', 'p5', '1 hour', 'On the second card');
select is(jsonb_array_length(pg_temp.know('+0091000004', '{talks}')::jsonb), 1, 'B4 the same person saved twice is one person');
select is(pg_temp.know('+0091000001', null, 'outsider', 'b'), '{"why": "nobody", "known": false}', 'B5 another shop knows nothing of them');
select pg_temp.who('p6', 'Away Fake', '+0091000006');
update public.contacts set archived_at = now() where id = tests.rid('p6');
select is(pg_temp.know('+0091000006', '{known}'), 'false', 'B6 a contact put away');
select pg_temp.who('p7', 'Caller ending 007', '+0091000007'), pg_temp.lead('l7', 'p7');
select is(pg_temp.know('+0091000007', '{known}') || coalesce(pg_temp.know('+0091000007', '{name}'), '-'), 'true-', 'B7 a made-up name is no name');
select pg_temp.who('p8', 'Erase Fake', '+0091000008'), pg_temp.lead('l8', 'p8'), pg_temp.call('k8', 'p8', '1 hour', 'Before the erasure');
select is(jsonb_array_length(pg_temp.know('+0091000008', '{talks}')::jsonb), 1, 'setup: known');
select tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, tests.rid('p8'), jsonb_build_object('version', 1, 'phone', md5('p8') || md5('8p'))::text));
select ok(pg_temp.sc('a_owner', format($q$select public.request_erasure(%L, %L, 'contact', %L)::text$q$, tests.rid('er8'), tests.tid('a'), tests.rid('p8')), 'aal2') not like 'ERR%', 'setup: the erasure is asked for');
select is(pg_temp.sc('a_owner', format($q$select public.execute_erasure(%L, false) ->> 'status'$q$, tests.rid('er8')), 'aal2'), 'executed', 'setup: and done');
select is(pg_temp.know('+0091000008'), '{"why": "nobody", "known": false}', 'B8 an erased person has no memory');

-- C. quotes and orders as a word
select tests.seed_orders();
update public.contacts set full_name = 'Order Fake', phone = '+0091000020' where id = (select contact_id from public.leads where id = tests.rid('a_lead'));
select is(pg_temp.know('+0091000020', '{orders}') || pg_temp.know('+0091000020', '{quotes}'), '["quote_approved"][]', 'C1 an open order as its state; its quote is not told a second time');
select ok(pg_temp.know('+0091000020') !~ 'paise|_no', 'C2 without amount or number');

-- D. who may ask
select is(pg_temp.know('+0091000001', null, 'a_owner'), 'ERR:42501', 'D1 not a person of the shop');
select is(pg_temp.know('91000001'), 'ERR:22023', 'D2 a whole number only');
select ok(not has_function_privilege('anon', 'public.phone_caller_memory(uuid,text)', 'execute') and not has_function_privilege('service_role', 'public.phone_caller_memory(uuid,text)', 'execute')
          and not has_table_privilege('authenticated', 'workspace.caller_memory_settings', 'select'), 'D3 no other door');

-- E. the shop's switch
select is(pg_temp.sc('a_owner', format('select public.caller_memory_get(%L)::text', tests.tid('a'))), '{"enabled": true, "updated_at": null}', 'E1 on unless the shop says otherwise');
select is(pg_temp.put('true'), 'true', 'E2 pressing on again');
select is((select count(*)::int from public.audit_events where tenant_id = tests.tid('a') and action = 'phone.caller_memory'), 0, 'E3 is no change in the audit log');
select is(pg_temp.put('false', 'a_admin'), 'false', 'E4 an Admin switches it off, without a second factor');
select is(pg_temp.know('+0091000001'), '{"why": "off", "known": false}', 'E5 off: nothing is read');
select is((select old_values::text || new_values::text from public.audit_events where tenant_id = tests.tid('a') and action = 'phone.caller_memory'), '{"enabled": true}{"enabled": false}', 'E6 the change is in the audit log');
select is(pg_temp.put('true', 'a_sales') || pg_temp.put('true', 'b_owner') || pg_temp.sc('a_sales', format('select public.caller_memory_get(%L)::text', tests.tid('a'))), 'ERR:42501ERR:42501ERR:42501', 'E7 Sales and another shop may not');
select is(pg_temp.put('null'), 'ERR:22023', 'E8 yes or no');
select is(pg_temp.put('true'), 'true', 'E9 on again');
select is(pg_temp.know('+0091000001', '{known}'), 'true', 'E10 the next call knows them');
insert into public.call_settings (tenant_id, campaign_id, settings, updated_by) values (tests.tid('b'), null, '{"contact_memory": false}', tests.uid('b_owner'));
select is(app.caller_memory_on(tests.tid('b')), false, 'E11 what the saved call settings say counts until the shop chooses here');
select is(pg_temp.put('true', 'b_owner', 'b'), 'true', 'E12 and then its choice counts');
select is(position('workspace.caller_memory_settings' in pg_get_functiondef('app.erase_tenant(public.erasure_requests)'::regprocedure)) > 0, true, 'F1 gone with the workspace');
-- the workspace's erasure deletes the rows of that workspace only, and counts them
insert into workspace.caller_memory_settings (tenant_id, enabled, updated_by) values (tests.tid('a'), false, tests.uid('a_owner')), (tests.tid('b'), false, tests.uid('b_owner')) on conflict (tenant_id) do nothing;
select ok(pg_temp.sc('a_owner', format($q$select public.request_erasure(%L, %L, 'tenant')::text$q$, tests.rid('et'), tests.tid('a')), 'aal2') not like 'ERR%', 'setup: the workspace erasure is asked for');
update public.erasure_requests set execute_after = now() - interval '1 minute' where id = tests.rid('et');
create temp table res as select pg_temp.sc('a_owner', format($q$select public.execute_erasure(%L, false)::text$q$, tests.rid('et')), 'aal2') as r;
select is((select r::jsonb ->> 'status' from res), 'executed', 'setup: and it runs');
select is((select count(*)::int from workspace.caller_memory_settings where tenant_id = tests.tid('a')) + 10 * (select count(*)::int from workspace.caller_memory_settings where tenant_id = tests.tid('b')), 10, 'F2 gone, and the other workspace keeps its own');
select is((select r::jsonb -> 'counts' ->> 'caller_memory_settings.deleted' from res), '1', 'F3 and it is counted');
select * from finish();
rollback;
