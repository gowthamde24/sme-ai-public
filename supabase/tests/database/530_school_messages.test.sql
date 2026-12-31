-- School messages A1 (migration 20261231998898): simulated sending for demo businesses (workspace.message_simulations), the kinds ptm and info, absent today in the marks log, real school
-- sending kept off. Invented data only.
begin;
select no_plan();
create function pg_temp.q(p_value anyelement) returns void language plpgsql as $$ begin end $$;
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.cp_pack('a', 'education');
select tests.cp_pack('b', 'education');
select app.operator_set_outbox(true);
select app.operator_register_scheduler('outsider@test.local');
select app.operator_set_demo(tests.tid('a'), true);
update public.platform_flags set enabled = true where key = 'demo_simulations';   -- review A1: switched on as the last release step

create function pg_temp.try(p_user text, p_sql text) returns text language plpgsql as $$
declare r text;
begin perform tests.as_aal('aal2'); r := tests.sqlstate_as(tests.uid(p_user), p_sql); return r; end $$;
create function pg_temp.val(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid(p_user), p_sql); exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.sc(p_sql text) returns text language plpgsql as $$ begin execute p_sql; return 'ok'; exception when others then return sqlstate; end $$;
create function pg_temp.sch(p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal2'); return tests.scalar_as(tests.uid('outsider'), p_sql); exception when others then return 'ERR:' || sqlstate; end $$;

-- a class with two children in each business (the guardians are the contacts; children are never contacts)
select app.edu_edit(true);
insert into public.programmes (id, tenant_id, name, kind, group_kind, created_by) values
  (tests.rid('pa'), tests.tid('a'), 'Class 5', 'class', 'none', tests.uid('a_owner')),
  (tests.rid('pb'), tests.tid('b'), 'Class 5', 'class', 'none', tests.uid('b_owner'));
insert into public.contacts (id, tenant_id, full_name, phone) values
  (tests.rid('ga1'), tests.tid('a'), 'Rao Parent', '+00 90050 00001'), (tests.rid('ga2'), tests.tid('a'), 'Reddy Parent', '+00 90050 00002'),
  (tests.rid('gb1'), tests.tid('b'), 'Sita Parent', '+00 90050 00003');
insert into public.students (id, tenant_id, contact_id, is_adult, child_label, programme_id, created_by) values
  (tests.rid('sa1'), tests.tid('a'), tests.rid('ga1'), false, 'Asha', tests.rid('pa'), tests.uid('a_owner')),
  (tests.rid('sa2'), tests.tid('a'), tests.rid('ga2'), false, 'Bala', tests.rid('pa'), tests.uid('a_owner')),
  (tests.rid('sb1'), tests.tid('b'), tests.rid('gb1'), false, 'Chitra', tests.rid('pb'), tests.uid('b_owner'));
select app.edu_edit(false);

-- A. the table: the database's own, and only for a demo business
select is(pg_temp.try('a_owner', format($q$insert into workspace.message_simulations (tenant_id, kind, campaign_id, contact_id, language, body) values (%L, 'info', gen_random_uuid(), %L, 'en', 'x')$q$, tests.tid('a'), tests.rid('ga1'))),
          '42501', 'A1 a member cannot write a simulated message');
select is(pg_temp.sc(format($q$insert into workspace.message_simulations (tenant_id, kind, campaign_id, contact_id, language, body) values (%L, 'info', gen_random_uuid(), %L, 'en', 'Hello')$q$, tests.tid('b'), tests.rid('gb1'))),
          'SM709', 'A2 a REAL business can never have a simulated message');
select is(pg_temp.sc(format($q$insert into workspace.message_simulations (tenant_id, kind, batch_id, contact_id, language, body) values (%L, 'marks', gen_random_uuid(), %L, 'en', 'Asha scored 90')$q$, tests.tid('a'), tests.rid('ga1'))),
          '23514', 'A3 a marks row can never hold text (also in a demo business)');
select is(pg_temp.sc(format($q$insert into workspace.message_simulations (tenant_id, kind, batch_id, contact_id, language) values (%L, 'absent', gen_random_uuid(), %L, 'en')$q$, tests.tid('a'), tests.rid('ga1'))),
          'ok', 'A4 an absent row: kind, language, batch and contact only');

-- B. a demo school's parent meeting, the whole way, simulated
select pg_temp.q(pg_temp.try('a_owner', format($q$select public.campaign_save(%L, %L, 'Parent meeting', 'ptm', 'en', null, %L, '[{"offset_days": 0, "time": "10:00"}]'::jsonb, null, 24)$q$,
       tests.rid('c1'), tests.tid('a'), 'Dear {{name}}, the parent-teacher meeting is on {{due_date}}. Please come.')));
select is((select kind from public.campaigns where id = tests.rid('c1')), 'ptm', 'B1 the new kind ptm is saved');
select is(pg_temp.val('a_owner', format($q$select (public.campaign_recipients_from_students(%L, %L, %L::jsonb) ->> 'added')$q$, tests.tid('a'), tests.rid('c1'),
          jsonb_build_object('scope', 'programme', 'programme_id', tests.rid('pa'), 'date', (app.dues_today() + 5)::text)::text)), '2', 'B2 the class: two parents');
select is(array_to_string(app.campaign_issues(tests.tid('a'), tests.rid('c1')), ','), '', 'B3 a demo business needs no WhatsApp template');
select is(pg_temp.try('a_owner', format($q$select public.campaign_approve(%L, %L, (public.campaign_preview(%L, %L)->>'samples_sha256'))$q$, tests.tid('a'), tests.rid('c1'), tests.tid('a'), tests.rid('c1'))), 'ok', 'B4 the Owner approves it');
-- the clock moves to just after the steps' time (the step guard lets a step move only forward from planned)
create function pg_temp.pin(p_instant timestamptz) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant::text);
end $fn$;
select pg_temp.pin((select max(scheduled_for) + interval '1 minute' from public.campaign_steps where campaign_id = tests.rid('c1')));
select is(position(tests.tid('a')::text in pg_temp.sch('select public.scheduler_tenants()::text')) > 0, true, 'B5 the worker visits a demo business with a running campaign');
select pg_temp.q(pg_temp.sch(format('select public.scheduler_campaign_run(%L, 50)::text', tests.tid('a'))));
select is((select string_agg(status, ',' order by status) from public.campaign_steps where campaign_id = tests.rid('c1')), 'simulated,simulated', 'B6 both steps are simulated');
select is((select count(*)::int from public.outbox_messages where tenant_id = tests.tid('a') and category = 'campaign_reminder'), 0, 'B7 no outbox message: nothing can be sent');
select is((select count(*)::int from workspace.message_simulations where campaign_id = tests.rid('c1') and body like 'Dear %parent-teacher meeting%'), 2, 'B8 two simulated messages with the text each parent would get');
select is(pg_temp.val('a_sales', format($q$select jsonb_array_length(public.message_simulations_list(%L, %L))::text$q$, tests.tid('a'), tests.rid('c1'))), '2', 'B8b the list of simulated messages (Sales may read it)');
select is(pg_temp.val('a_viewer', format($q$select public.message_simulations_list(%L, %L)::text$q$, tests.tid('a'), tests.rid('c1'))), 'ERR:42501', 'B8c a Viewer may not');
select is(pg_temp.val('a_owner', format($q$select (public.campaign_results(%L, %L) -> 'by_state' ->> 'simulated')$q$, tests.tid('a'), tests.rid('c1'))), '2', 'B9 the results: simulated is its own number');
select is(pg_temp.val('a_owner', format($q$select coalesce(public.campaign_results(%L, %L) -> 'by_state' ->> 'sent', '0')$q$, tests.tid('a'), tests.rid('c1'))), '0', 'B10 and never sent');
select is(pg_temp.sc(format($q$select app.campaign_submit(tests.uid('a_owner'), gen_random_uuid(), %L, (select lead_id from public.campaign_recipients where campaign_id = %L limit 1), 'Hello there', 'en', true)$q$, tests.tid('a'), tests.rid('c1'))),
          'SM709', 'B11 a demo business never reaches the real sender, whatever the switches say');

-- C. a REAL business: the new kinds are not available yet
select pg_temp.q(pg_temp.try('b_owner', format($q$select public.campaign_save(%L, %L, 'Parent meeting', 'ptm', 'en', null, %L, '[{"offset_days": 0, "time": "10:00"}]'::jsonb, null, 24)$q$,
       tests.rid('c2'), tests.tid('b'), 'Dear {{name}}, the parent-teacher meeting is on {{due_date}}. Please come.')));
select is('not_available_yet' = any (app.campaign_issues(tests.tid('b'), tests.rid('c2'))), true, 'C1 a real business: ptm says not available yet');
update public.platform_flags set enabled = true where key = 'school_messages_real';
select is('not_available_yet' = any (app.campaign_issues(tests.tid('b'), tests.rid('c2'))), false, 'C2 only the platform switch would open it');
update public.platform_flags set enabled = false where key = 'school_messages_real';

-- D. info: the school's own note, at most 300 characters and one https link
create function pg_temp.info(p_id text, p_text text) returns text language plpgsql as $$
begin
  perform pg_temp.try('a_owner', format($q$select public.campaign_save(%L, %L, 'Note', 'info', 'en', null, %L, '[{"offset_days": 0, "time": "10:00"}]'::jsonb, null, 24)$q$, tests.rid(p_id), tests.tid('a'), p_text));
  return array_to_string(array_remove(app.campaign_issues(tests.tid('a'), tests.rid(p_id)), 'no_recipients'), ',');   -- (no audience in these notes)
end $$;
select is(pg_temp.info('i1', 'Dear {{name}}, tomorrow bring the science notebook. Form: https://forms.example.test/abc'), '', 'D1 one https link is fine');
select is(pg_temp.info('i2', 'Dear {{name}}, see https://a.example.test/x and https://b.example.test/y today please.'), 'info_one_link', 'D2 two links: refused');
select is(pg_temp.info('i3', 'Dear {{name}}, the form is at http://forms.example.test/abc for you.'), 'info_link_https', 'D3 http: refused');
select is(pg_temp.info('i4', 'Dear {{name}}, the test is at https://bit.ly/abc123 for everyone.'), 'info_link_shortener', 'D4 a link shortener: refused');
select is(position('info_too_long' in pg_temp.info('i5', 'Dear {{name}}, ' || repeat('homework ', 40))) > 0, true, 'D5 more than 300 characters: refused');

-- E. marks and absent today: simulated in a demo business, never a text, never "sent"
select is(pg_temp.val('a_owner', format($q$select (public.marks_send_begin(%L, %L, %L::jsonb) ->> 'simulated')$q$, tests.tid('a'), tests.rid('mb1'),
          jsonb_build_array(jsonb_build_object('seq', 1, 'contact_id', tests.rid('ga1'), 'template_id', 'absent.en'), jsonb_build_object('seq', 2, 'contact_id', tests.rid('ga2'), 'template_id', 'marks.te'))::text)), 'true',
          'E1 the database says: this batch is simulated');
select is(pg_temp.val('a_owner', format($q$select public.marks_send_finish(%L, %L, '[{"seq": 1, "status": "sent"}]'::jsonb)::text$q$, tests.tid('a'), tests.rid('mb1'))), 'ERR:22023', 'E2 a demo business can never record "sent"');
select is(pg_temp.val('a_owner', format($q$select (public.marks_send_finish(%L, %L, '[{"seq": 1, "status": "simulated"}, {"seq": 2, "status": "simulated"}]'::jsonb) ->> 'updated')$q$, tests.tid('a'), tests.rid('mb1'))), '2', 'E3 both lines simulated');
select is((select string_agg(template_id || ':' || status, ',' order by seq) from public.marks_send_log where batch_id = tests.rid('mb1')), 'marks.te:simulated', 'E4 the marks line says simulated, never sent; the absent line is gone once the batch is finished');
select is((select total || '/' || simulated from workspace.absent_batches where batch_id = tests.rid('mb1')), '1/1', 'E4b only the absent batch''s counts remain (no parent, no name)');
select is((select count(*)::int from public.audit_events where action = 'absent.batch_closed'), 1, 'E4c the audit has the counts only');
select is((select string_agg(kind || '.' || language || ':' || coalesce(body, 'no text'), ',' order by kind) from workspace.message_simulations where batch_id = tests.rid('mb1')), 'marks.te:no text', 'E5 kind and language only: no text, no name, no marks, no date');
select is(pg_temp.val('b_owner', format($q$select public.marks_send_begin(%L, %L, %L::jsonb)::text$q$, tests.tid('b'), gen_random_uuid(), jsonb_build_array(jsonb_build_object('seq', 1, 'contact_id', tests.rid('gb1'), 'template_id', 'marks.en'))::text)),
          'ERR:SM710', 'E6 a REAL business: marks are not available yet');

-- F. simulated messages live 30 days
insert into workspace.message_simulations (tenant_id, kind, batch_id, contact_id, language, made_at) values (tests.tid('a'), 'absent', gen_random_uuid(), tests.rid('ga1'), 'en', now() - interval '40 days');
select pg_temp.q(pg_temp.sch('select public.privacy_worker_run_retention(10)::text'));
select is((select count(*)::int from workspace.message_simulations where made_at < now() - interval '30 days'), 0, 'F1 the retention job removes simulated messages older than 30 days');
select is((select count(*)::int from workspace.message_simulations where tenant_id = tests.tid('a')), 4, 'F2 and keeps the newer ones');

-- G erasure
select ok(position('message_simulations' in pg_get_functiondef('app.erase_tenant(public.erasure_requests)'::regprocedure)) > 0, 'G1 erasing a workspace deletes its simulated messages');
create function pg_temp.erase(p_request text, p_target uuid) returns text language plpgsql as $$
begin
  perform pg_temp.val('a_owner', format('select public.request_erasure(%L, %L, %L, %L)::text', tests.rid(p_request), tests.tid('a'), 'contact', p_target));
  update public.erasure_requests set execute_after = now() - interval '1 minute' where id = tests.rid(p_request);
  perform pg_temp.val('a_owner', format('select public.allow_erasure_without_key(%L)::text', tests.rid(p_request)));   -- invented contacts have no suppression key
  return pg_temp.val('a_owner', format('select (public.execute_erasure(%L, false) ->> ''status'')', tests.rid(p_request)));
end $$;
select is(pg_temp.erase('er1', tests.rid('ga1')), 'executed', 'G1b a parent is erased');
select is((select count(*)::int from workspace.message_simulations m join public.contacts c on c.id = m.contact_id where c.erased_at is not null), 0, 'G2 erasing a person deletes their simulated messages');

-- H review round: links parsed properly, the other checks read the note without its link, a note that looks like marks
select is(pg_temp.info('h1', 'Dear {{name}}, the form is at https://www.school.in/form please fill it today.'), '', 'H1 https://www.school.in/form is fine (counted once)');
select is(pg_temp.info('h2', 'Dear {{name}}, see bit.ly/abc today.'), 'info_link_https', 'H2 a bare bit.ly link: refused');
select is(pg_temp.info('h3', 'Dear {{name}}, see example.com/abc today.'), 'info_link_https', 'H3 a bare example.com link: refused');
select is(pg_temp.info('h4', 'Dear {{name}}, see www.school.in today.'), 'info_link_https', 'H4 www without https: refused');
select is(pg_temp.info('h5', 'Dear {{name}}, see https://a.school.in/x or school.in/y today.'), 'info_one_link', 'H5 two links, one of them bare: refused');
select is(pg_temp.info('h6', 'Dear {{name}}, see https://bit.ly?x today.'), 'info_link_shortener', 'H6 a shortener with a query: refused');
select is(pg_temp.info('h7', 'Dear {{name}}, see https://school.in:443/x today.'), 'info_link_bad', 'H7 a port: refused');
select is(pg_temp.info('h8', 'Dear {{name}}, see https://user@school.in/x today.'), 'info_link_bad', 'H8 a user part: refused');
select is(pg_temp.info('h9', 'Dear {{name}}, see https://t.ly/x or nothing.'), 'info_link_shortener', 'H9 t.ly: refused');
select is(pg_temp.info('h10', 'Dear {{name}}, see https://wa.link/x today.'), 'info_link_shortener', 'H10 wa.link: refused');
select is(pg_temp.info('h11', 'Dear {{name}}, see https://ѕchool.in/x today.'), 'info_link_bad', 'H11 a Cyrillic look-alike host: refused');
select is(pg_temp.info('h12', 'Dear {{name}}, see https://xn--school-abc.in/x today.'), 'info_link_bad', 'H12 punycode: refused');
select is(pg_temp.info('h13', 'Dear {{name}}, see https://sch' || chr(8205) || 'ool.in/x today.'), 'info_link_bad', 'H13 a zero-width joiner: refused');
select is(pg_temp.info('h14', 'Dear {{name}}, see https://school.in./x today.'), 'info_link_bad', 'H14 a trailing dot in the host: refused');
select is(position('info_looks_like_marks' in pg_temp.info('h15', 'Dear {{name}}, Marks: Asha 45/100 in Maths.')) > 0, true, 'H15 a note that looks like marks: refused (marks go the special way)');
select is(pg_temp.info('h16', 'Dear {{name}}, see https://school.in/x and pay Rs 500 now.') ~ 'text_words', true, 'H16 the money check still reads the text next to a link');

-- I review A1: with the platform switch off, a demo business is not simulated (the live API never meets a simulated row)
update public.platform_flags set enabled = false where key = 'demo_simulations';
select is(pg_temp.val('a_owner', format($q$select public.marks_send_begin(%L, %L, %L::jsonb)::text$q$, tests.tid('a'), gen_random_uuid(), jsonb_build_array(jsonb_build_object('seq', 1, 'contact_id', tests.rid('ga2'), 'template_id', 'marks.en'))::text)),
          'ERR:SM710', 'I1 switch off: a demo school is treated like a real one (not available yet), nothing simulated');
update public.platform_flags set enabled = true where key = 'demo_simulations';

select * from finish();
rollback;
