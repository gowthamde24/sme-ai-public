-- School templates per kind AND language (migration 20261231998908): the shape rules, the 15 Nov rule kept for every other template, save / change the wording / locked, one live row, roles, the set-up facts.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('outsider@test.local');

create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.err(p_sql text) returns text language plpgsql as $$ begin execute p_sql; return 'ok'; exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.save(p_user text, p_tenant text, p_kind text, p_lang text, p_body text, p_blanks text) returns text language sql as $$
  select pg_temp.sc(p_user, format('select public.school_template_save(%L, %L, %L, %L, %L::text[])::text', tests.tid(p_tenant), p_kind, p_lang, p_body, p_blanks)) $$;

-- the 15 Nov rule for every other template stands word for word
select is(pg_temp.err(format($q$insert into integrations.wa_templates (id, tenant_id, name, language, category, purpose, body) values (gen_random_uuid(), %L, 'shop_one', 'en', 'utility', 'info', 'Hello {{1}}, from {{2}} about {{3}} ok.')$q$, tests.tid('a'))),
          'ok', 'R1 a shop template with {{1}}..{{3}} is still allowed');
select is(pg_temp.err(format($q$insert into integrations.wa_templates (id, tenant_id, name, language, category, purpose, body) values (gen_random_uuid(), %L, 'shop_four', 'en', 'utility', 'info', 'Hi {{1}} {{2}} and {{3}} then {{4}} ok.')$q$, tests.tid('a'))),
          'ERR:23514', 'R2 a shop template with {{4}} is still refused');
select is(pg_temp.err(format($q$insert into integrations.wa_templates (id, tenant_id, name, language, category, purpose, body, school_kind) values (gen_random_uuid(), %L, 'shop_kind', 'en', 'utility', 'info', 'Hello {{1}} there.', 'exam')$q$, tests.tid('a'))),
          'ERR:23514', 'R3 only a school row has a school kind');
select is(pg_temp.err(format($q$insert into integrations.wa_templates (id, tenant_id, name, language, category, purpose, body, school_kind, blanks, source) values (gen_random_uuid(), %L, 'school_fee_due', 'en', 'utility', 'school', 'Hello from {{1}}. Rs {{2}} due {{3}}, note {{4}} please.', 'fee_due', '{school,amount,due_date,text}', 'ready')$q$, tests.tid('a'))),
          'ERR:23514', 'R4 free words fill a blank only in info, exam, event and holiday');

-- save
select ok(pg_temp.save('a_owner', 'a', 'fee_due', 'te', 'నమస్తే, {{1}} నుండి. fee Rs {{2}}, {{3}} లోపు. STOP అని reply చేయండి.', '{school,amount,due_date}') like '%"name": "school_fee_due"%"status": "draft"%', 'S1 the Owner saves our words: a draft named school_fee_due');
select is(pg_temp.save('a_sales', 'a', 'exam', 'en', 'Hello from {{1}}. Exams for {{2}} on {{3}}. {{4}} ok.', '{school,class,date,text}'), 'ERR:42501', 'S2 Sales cannot save');
select is(pg_temp.save('b_owner', 'a', 'exam', 'en', 'Hello from {{1}}. Exams for {{2}} on {{3}}. {{4}} ok.', '{school,class,date,text}'), 'ERR:42501', 'S3 another business cannot save here');
select is(pg_temp.save('a_owner', 'a', 'exam', 'en', 'Hello from {{1}}. Exams for {{2}} soon. Thanks ok.', '{school,class,date,text}'), 'ERR:22023', 'S4 a blank left out is refused');
select is(pg_temp.save('a_owner', 'a', 'exam', 'en', '{{1}}: exams for {{2}} on {{3}}. {{4}} ok.', '{school,class,date,text}'), 'ERR:22023', 'S5 a blank at the start is refused');
select is(pg_temp.save('a_owner', 'a', 'exam', 'ta', 'Hello from {{1}}. Exams for {{2}} on {{3}}. {{4}} ok.', '{school,class,date,text}'), 'ERR:22023', 'S6 only en, te, hi, kn');
select ok(pg_temp.save('a_owner', 'a', 'fee_due', 'te', 'నమస్తే, {{1}}. fee Rs {{2}}, {{3}} లోపు కట్టండి. STOP అని reply చేయండి.', '{school,amount,due_date}') like '%"name": "school_fee_due"%', 'S7 a draft changes in place');
select is((select count(*)::int from integrations.wa_templates where tenant_id = tests.tid('a') and purpose = 'school'), 1, 'S8 still one row');

-- change the wording of a refused one
update integrations.wa_templates set status = 'rejected', reject_code = 'INVALID_FORMAT' where tenant_id = tests.tid('a') and purpose = 'school';
select ok(pg_temp.save('a_admin', 'a', 'fee_due', 'te', 'నమస్తే, {{1}} నుండి మెసేజ్. Rs {{2}} ను {{3}} లోపు కట్టండి. STOP అని reply చేయండి.', '{school,amount,due_date}')
          like '%"name": "school_fee_due_v2"%', 'W1 a refused one gets a new name');
select is((select string_agg(status || '/' || (superseded_at is not null)::text || '/' || edited::text || '/' || coalesce(previous_reject_code, '-'), ',' order by created_at) from integrations.wa_templates where tenant_id = tests.tid('a') and purpose = 'school'),
          'rejected/true/false/-,draft/false/false/INVALID_FORMAT', 'W2 the refused row is history; the new one remembers Meta''s reason (edited only when the API says the words differ)');
select is(pg_temp.sc('a_sales', format('select jsonb_array_length(public.school_template_list(%L))::text', tests.tid('a'))), '1', 'W3 the list shows one row per kind and language (Sales may read it)');
select is(pg_temp.sc('b_owner', format('select public.school_template_list(%L)::text', tests.tid('a'))), 'ERR:42501', 'W4 another business cannot read it');

-- locked while with Meta or approved
update integrations.wa_templates set status = 'approved' where tenant_id = tests.tid('a') and purpose = 'school' and superseded_at is null;
select is(pg_temp.save('a_owner', 'a', 'fee_due', 'te', 'నమస్తే, {{1}}. Rs {{2}} ను {{3}} లోపు. STOP అని reply చేయండి.', '{school,amount,due_date}'), 'ERR:SM621', 'L1 approved words are never changed');
select is(pg_temp.err(format($q$insert into integrations.wa_templates (id, tenant_id, name, language, category, purpose, body, school_kind, blanks, source) values (gen_random_uuid(), %L, 'school_fee_due_x', 'te', 'utility', 'school', 'Hello from {{1}}. Rs {{2}} due {{3}} please.', 'fee_due', '{school,amount,due_date}', 'ready')$q$, tests.tid('a'))),
          'ERR:23505', 'L2 never two live rows of one kind and language');

-- the Meta name
select ok(pg_temp.save('a_owner', 'a', 'holiday', 'en', 'Hello from {{1}}. {{2}} is a holiday. Details: {{3}}. Reply STOP to stop.', '{school,date,text}') like '%school_holiday%', 'M0 a holiday draft');
select ok(pg_temp.sc('a_owner', format('select public.school_template_set_meta_name(%L, %L, %L)::text', tests.tid('a'), (select id from integrations.wa_templates where tenant_id = tests.tid('a') and school_kind = 'holiday'), 'school_holiday_v2'))
          like '%"name": "school_holiday_v2"%', 'M1 the name Meta took is kept and shown');

-- the set-up facts
select is(pg_temp.sc('a_sales', format('select (public.school_sending_facts(%L) - ''parent_languages'')::text', tests.tid('a'))), '{"demo": false, "real_on": false}', 'F1 real school sending is off; a real business');
select is(pg_temp.sc('b_owner', format('select public.school_sending_facts(%L)::text', tests.tid('a'))), 'ERR:42501', 'F2 another business cannot read them');

-- a name the business already uses is skipped
insert into integrations.wa_templates (id, tenant_id, name, language, category, purpose, body) values (gen_random_uuid(), tests.tid('a'), 'school_info', 'en', 'utility', 'info', 'Hello {{1}}, a note for you.');
select ok(pg_temp.save('a_owner', 'a', 'info', 'en', 'Hello from {{1}}. A message for {{2}}: {{3}}. Reply STOP to stop.', '{school,class,text}') like '%"name": "school_info_v2"%', 'N1 school_info taken by the shop: school_info_v2');

-- Meta's category
select ok(pg_temp.sc('a_owner', format('select public.school_template_set_category(%L, %L, %L)::text', tests.tid('a'), (select id from integrations.wa_templates where tenant_id = tests.tid('a') and school_kind = 'info'), 'marketing')) like '%true%', 'C1 Meta''s category is kept');
select is(pg_temp.sc('a_owner', format('select public.school_template_set_category(%L, %L, %L)::text', tests.tid('a'), (select id from integrations.wa_templates where tenant_id = tests.tid('a') and name = 'school_info'), 'marketing')), '{"changed": false}', 'C2 never on a shop template');
update integrations.wa_templates set status = 'submitted' where tenant_id = tests.tid('a') and school_kind = 'holiday';
select ok(pg_get_functiondef('public.scheduler_wa_templates_due(integer, integer)'::regprocedure) like '%''purpose'', t.purpose%', 'C3 the worker''s list carries the purpose');
select pg_temp.sc('outsider', format($q$select public.scheduler_wa_templates_decided(%L, %L::jsonb)::text$q$, tests.tid('a'), jsonb_build_array(jsonb_build_object('id', (select id from integrations.wa_templates where tenant_id = tests.tid('a') and school_kind = 'holiday'), 'status', 'approved', 'category', 'marketing'))));
select is((select status || '/' || category from integrations.wa_templates where tenant_id = tests.tid('a') and school_kind = 'holiday'), 'approved/marketing', 'C4 the worker records status and category of a school template');
update integrations.wa_templates set status = 'submitted' where tenant_id = tests.tid('a') and name = 'shop_one';
select pg_temp.sc('outsider', format($q$select public.scheduler_wa_templates_decided(%L, %L::jsonb)::text$q$, tests.tid('a'), jsonb_build_array(jsonb_build_object('id', (select id from integrations.wa_templates where tenant_id = tests.tid('a') and name = 'shop_one'), 'status', 'approved', 'category', 'marketing'))));
select is((select category from integrations.wa_templates where tenant_id = tests.tid('a') and name = 'shop_one'), 'utility', 'C5 a shop template keeps its category');

-- Today: a reworded refusal is not asked about again
select is((select count(*)::int from integrations.wa_templates t where t.tenant_id = tests.tid('a') and t.purpose = 'school' and t.status = 'rejected' and t.superseded_at is not null), 1, 'T0 one refused row is history');
select is(tests.scalar_as(tests.uid('a_owner'), format('select count(*)::text from app.today_templates_needing_change(%L) x where x.name like %L', tests.tid('a'), 'school_%')), '0', 'T1 Today does not ask about a refused row that was reworded');

-- N2: approved school templates are asked about again once a day
select ok(pg_get_functiondef('public.scheduler_wa_templates_due(integer, integer)'::regprocedure) like '%t.purpose = ''school'' and t.status = ''approved'' and t.superseded_at is null%interval ''1 day''%', 'D1 the worker holds approved school templates once a day');
select ok(pg_get_functiondef('public.scheduler_wa_templates_due(integer, integer)'::regprocedure) like '%''status'', t.status%', 'D2 and says their status, so a template Meta does not list stays approved');

select * from finish();
rollback;
