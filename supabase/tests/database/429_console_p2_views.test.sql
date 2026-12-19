-- More views of a business (migration 20261231998530, staff console P2-A): public.admin_business_more under the 15-minute profile grant (none: SM944), owner or support only (finance and
-- the shop refused), exactly the ten groups and their keys, this business's rows only, no e-mail address or phone number anywhere in the answer, one read row the shop does not see per
-- read, not STABLE; and the shop's own public.phone_assistant_knows still answers as before (its counts now come from the shared helper). Real functions, rolled back.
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
create function pg_temp.sc(p_user text, p_sql text) returns text language plpgsql as $$
declare v text;
begin
  perform set_config('request.jwt.claims', json_build_object('sub', tests.uid(p_user), 'role', 'authenticated', 'aal', 'aal2', 'session_id', 'sess-' || p_user || '-0001',
    'amr', json_build_array(json_build_object('method', 'password', 'timestamp', extract(epoch from now())::bigint - 9000), json_build_object('method', 'totp', 'timestamp', extract(epoch from now())::bigint - 10)))::text, true);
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
create function pg_temp.more(p_user text, p_tenant text, p_access uuid) returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.admin_business_more(%L, %L)::text$q$, tests.tid(p_tenant), p_access))
$$;
create function pg_temp.grant_for(p_user text, p_tenant text) returns uuid language sql as $$
  select (pg_temp.sc(p_user, format($q$select public.admin_access_open(%L, 'profile', 'support_ticket', 'The shop asked why its voice changed')::text$q$, tests.tid(p_tenant)))::jsonb ->> 'access_id')::uuid
$$;
create function pg_temp.reads() returns bigint language sql as $$
  select count(*) from admin.audit where action = 'read' and tenant_id = tests.tid('a') and staff_id = tests.uid('s_support') and not customer_visible
$$;

-- business a: a bit of everything; business b: one of each, that must never show under a. Test numbers start +00; the e-mail addresses are canaries.
insert into workspace.profiles (tenant_id, languages, phone) values (tests.tid('a'), array['en', 'te'], '+00 90000 00001')
  on conflict (tenant_id) do update set languages = excluded.languages, phone = excluded.phone;
insert into workspace.call_voice_gender (workspace_id, gender) values (tests.tid('a'), 'male');
insert into workspace.call_voice_choices (workspace_id, language, voice_id) values (tests.tid('a'), 'te', 'te-arjun'), (tests.tid('b'), 'hi', 'hi-bvoicezz');
insert into workspace.pronunciation_words (workspace_id, id, word, sounds_like, language, created_at)
values (tests.tid('a'), tests.rid('pw1'), 'Kanchipuram', 'kaan-chee-pu-ram', 'te', now() - interval '2 minutes'),
       (tests.tid('a'), tests.rid('pw2'), '+00 98765 43210', 'a number', null, now() - interval '1 minute'),
       (tests.tid('b'), tests.rid('pwb'), 'Bwordzz', 'bee-word', null, now());
insert into workspace.call_takeover_settings (workspace_id, enabled) values (tests.tid('a'), true);

insert into public.outreach_rules (id, tenant_id, source, action, goal, channel, language, approved_by)
select tests.rid(n), tests.tid(t), 'src_' || n, 'call_within_minutes', 'general', 'call', 'en', tests.uid(t || '_owner')
  from (values ('or1', 'a'), ('or2', 'a'), ('orb', 'b')) v(n, t);
update public.outreach_rules set active = false, paused_reason = 'owner', paused_at = app.outbox_now() where id = tests.rid('or2');
insert into public.campaigns (id, tenant_id, name, kind, language, message_text, steps, created_by, status, approved_by, approved_at)
select tests.rid(n), tests.tid(t), 'Campaign ' || n, 'payment_due', 'en', 'Dear {{name}}, reminder', '[{"offset_days": 0, "time": "10:00"}]'::jsonb, tests.uid(t || '_owner'),
       st, case when st = 'draft' then null else tests.uid(t || '_owner') end, case when st = 'draft' then null else now() end
  from (values ('cmp1', 'a', 'running'), ('cmpd', 'a', 'draft'), ('cmpb', 'b', 'running')) v(n, t, st);
insert into public.tasks (id, tenant_id, instruction, language, created_by, status, approved_by, approved_at)
select tests.rid(n), tests.tid(t), 'Call the new leads ' || n, 'en', tests.uid(t || '_owner'), 'running', tests.uid(t || '_owner'), now()
  from (values ('tk1', 'a'), ('tkb', 'b')) v(n, t);

insert into integrations.import_jobs (id, tenant_id, kind, status, file_sha256, mapping, mapping_sha256, rows_total, created_by, completed_at)
select tests.rid(n), tests.tid(t), 'customers', 'completed', repeat('1', 64), '{}'::jsonb, repeat('2', 64), 12, tests.uid(t || '_owner'), now()
  from (values ('ij1', 'a'), ('ijb', 'b')) v(n, t);
insert into public.lead_intakes (id, tenant_id, import_id, part, kind, source_tag, content_sha, rows_read, counts, created_by)
values (tests.rid('li1'), tests.tid('a'), tests.rid('lim1'), 1, 'paste', 'pasted_list', repeat('7', 64), 7, '{}'::jsonb, tests.uid('a_owner'));
insert into privacy.data_exports (id, user_id, tenant_id, scope, status)
values (tests.rid('ex1'), tests.uid('a_owner'), tests.tid('a'), 'workspace', 'queued'),
       (tests.rid('exp'), tests.uid('a_owner'), null, 'person', 'queued'),
       (tests.rid('exb'), tests.uid('b_owner'), tests.tid('b'), 'workspace', 'queued');

insert into public.companies (id, tenant_id, name) values (tests.rid('co_a'), tests.tid('a'), 'Canary Co A'), (tests.rid('co_b'), tests.tid('b'), 'Canary Co B');
insert into public.contacts (id, tenant_id, company_id, full_name, email, phone, marketing_consent, marketing_consent_at, marketing_consent_via)
values (tests.rid('ct1'), tests.tid('a'), tests.rid('co_a'), 'Zed Qxjv', 'zed.qxjv@canary.test', '+00 90000 00081', 'granted', now(), 'form_tick'),
       (tests.rid('ct2'), tests.tid('a'), tests.rid('co_a'), 'Yan Qxjv', 'yan.qxjv@canary.test', '+00 90000 00082', 'withdrawn', now(), 'customer_link'),
       (tests.rid('ct3'), tests.tid('a'), tests.rid('co_a'), 'Xi Qxjv', 'xi.qxjv@canary.test', '+00 90000 00083', 'unknown', null, null),
       (tests.rid('ctb'), tests.tid('b'), tests.rid('co_b'), 'Wu Qxjv', 'wu.qxjv@canary.test', '+00 90000 00084', 'granted', now(), 'form_tick');
insert into notify.push_subscriptions (user_id, endpoint, p256dh, auth, last_success_at)
values (tests.uid('a_sales'), 'https://push.example.com/send/a-sales-device', repeat('B', 87), repeat('a', 22), now()),
       (tests.uid('b_owner'), 'https://push.example.com/send/b-owner-device', repeat('B', 87), repeat('a', 22), now());

-- A. who may, and the grant
select is(pg_temp.more('s_support', 'a', gen_random_uuid()), 'ERR:SM944', 'A1: no reason grant, no read');
select is(pg_temp.more('s_finance', 'a', gen_random_uuid()), 'ERR:42501', 'A2: finance may not');
select is(pg_temp.more('a_owner', 'a', gen_random_uuid()), 'ERR:SM941', 'A3: the shop is refused (it reads its own screens, not this)');
select is(has_function_privilege('anon', 'public.admin_business_more(uuid, uuid)', 'execute'), false, 'A4: closed to anon');
create temp table gb as select pg_temp.grant_for('s_support', 'b') as id;
select is(pg_temp.more('s_support', 'a', (select id from gb)), 'ERR:SM944', 'A5: a grant for business b does not open business a');
select is(pg_temp.reads(), 0::bigint, 'A6: no read row for a refusal');
select is((select provolatile from pg_proc where oid = 'public.admin_business_more(uuid, uuid)'::regprocedure), 'v'::"char", 'A7: not STABLE (it writes the staff log)');

-- B. the groups and their keys
create temp table ga as select pg_temp.grant_for('s_support', 'a') as id;
create temp table m as select pg_temp.more('s_support', 'a', (select id from ga))::jsonb as j;
select is((select string_agg(k, ',' order by k) from m, jsonb_object_keys(j) k),
          'employees,exports,imports,jobs,knowledge,live_takeover,marketing_consent,pronunciations,push,voices', 'B1: exactly the ten groups');
select is((select string_agg(g || '.' || k, ',' order by g, k) from m, unnest(array['voices', 'pronunciations', 'jobs', 'knowledge', 'marketing_consent', 'push', 'live_takeover']) g, jsonb_object_keys(j -> g) k),
          'jobs.campaigns,jobs.offers,jobs.outreach_rules,jobs.tasks,knowledge.catalogue_items,knowledge.faq_answers,knowledge.notes_lines,knowledge.price_rows,knowledge.sell_list_rows,'
          || 'live_takeover.enabled,live_takeover.updated_at,marketing_consent.granted,marketing_consent.unknown,marketing_consent.withdrawn,pronunciations.count,pronunciations.items,'
          || 'push.last_at,push.subscriptions,voices.gender,voices.languages,voices.per_language', 'B2: the keys of each object group');
select is((select string_agg(distinct k, ',' order by k) from m, jsonb_array_elements(j -> 'employees') e, jsonb_object_keys(e) k), 'active,joined_at,role,user_id', 'B3: a person: no e-mail, no name');
select is((select string_agg(distinct k, ',' order by k) from m, jsonb_array_elements(j -> 'imports') e, jsonb_object_keys(e) k), 'created_at,id,kind,rows,status', 'B4: an import run');
select is((select string_agg(distinct k, ',' order by k) from m, jsonb_array_elements(j -> 'exports') e, jsonb_object_keys(e) k), 'created_at,id,status', 'B5: an export');
select is((select string_agg(distinct k, ',' order by k) from m, jsonb_array_elements(j -> 'pronunciations' -> 'items') e, jsonb_object_keys(e) k), 'created_at,id,language,source,word', 'B6: a pronunciation word');
select is((select string_agg(distinct k, ',' order by k) from m, jsonb_array_elements(j -> 'voices' -> 'per_language') e, jsonb_object_keys(e) k), 'gender,language,voice_id', 'B7: a language''s voice');
select is((select string_agg(k, ',' order by k) from m, jsonb_object_keys(j -> 'jobs' -> 'outreach_rules') k), 'active,paused,paused_reasons', 'B8: the standing rules');

-- C. the values are business a's own
select is((select j -> 'voices' ->> 'gender' from m), 'male', 'C1: the voice gender');
select is((select j -> 'voices' -> 'languages' from m), '["en", "te"]'::jsonb, 'C2: the business''s languages');
select is((select jsonb_agg(x order by x ->> 'language') from m, jsonb_array_elements(j -> 'voices' -> 'per_language') x),
          '[{"gender": "male", "language": "en", "voice_id": null}, {"gender": "male", "language": "te", "voice_id": "te-arjun"}]'::jsonb, 'C3: per language, the chosen voice (null = the default)');
select is((select (j -> 'pronunciations' ->> 'count')::int from m), 2, 'C4: two words');
select is((select jsonb_agg(x ->> 'word' order by x ->> 'created_at' desc) from m, jsonb_array_elements(j -> 'pronunciations' -> 'items') x), '[null, "Kanchipuram"]'::jsonb,
          'C5: newest first; the word as the shop sees it, but never one that looks like a phone number');
select is((select j -> 'jobs' -> 'outreach_rules' from m), '{"active": 1, "paused": 1, "paused_reasons": {"owner": 1}}'::jsonb, 'C6: rules on and off, and why');
select is((select j -> 'jobs' -> 'campaigns' from m), '{"draft": 1, "running": 1}'::jsonb, 'C7: campaigns by status');
select is((select j -> 'jobs' -> 'tasks' from m), '{"running": 1}'::jsonb, 'C8: plans by status');
select is((select jsonb_array_length(j -> 'employees') from m), 6, 'C9: every member of a');
select is((select (j -> 'employees' -> 0 ->> 'active')::boolean from m), true, 'C10: an active login');
select is((select j -> 'knowledge' from m),
          (pg_temp.sc('a_owner', format($q$select public.phone_assistant_knows(%L)::text$q$, tests.tid('a')))::jsonb - 'has_hours') || '{"sell_list_rows": 0}'::jsonb,
          'C11: the knowledge counts are the shop''s own readiness counts (plus the sell list rows)');
select is((select jsonb_agg(x ->> 'kind' order by x ->> 'kind') from m, jsonb_array_elements(j -> 'imports') x), '["customers", "leads_paste"]'::jsonb, 'C12: a customer file and a pasted lead list');
select is((select x ->> 'rows' from m, jsonb_array_elements(j -> 'imports') x where x ->> 'kind' = 'leads_paste'), '7', 'C13: ...with its rows');
select is((select jsonb_agg(x ->> 'id') from m, jsonb_array_elements(j -> 'exports') x), jsonb_build_array(tests.rid('ex1')), 'C14: the business''s export only (a person''s own export is not listed)');
select is((select j -> 'marketing_consent' from m), '{"granted": 1, "unknown": 1, "withdrawn": 1}'::jsonb, 'C15: marketing consent counts');
select is((select (j -> 'push' ->> 'subscriptions')::int from m), 1, 'C16: one device of a member');
select is((select j -> 'push' ->> 'last_at' is not null from m), true, 'C17: ...and when a push last reached it');
select is((select (j -> 'live_takeover' ->> 'enabled')::boolean from m), true, 'C18: the live take-over switch as the shop set it');

-- D. another business's rows are absent
select is((select count(*) from m, unnest(array['pwb', 'orb', 'cmpb', 'tkb', 'ijb', 'exb', 'ctb']) n where position(tests.rid(n)::text in j::text) > 0), 0::bigint, 'D1: no id of business b');
select is((select count(*) from m, unnest(array['b_owner', 'b_admin', 'b_sales', 'b_viewer']) n where position(tests.uid(n)::text in j::text) > 0), 0::bigint, 'D2: no person of business b');
select is((select position('Bwordzz' in j::text) + position('hi-bvoicezz' in j::text) from m), 0, 'D3: no word or voice of business b');

-- E. no e-mail address and no phone number anywhere (ids stripped first: a UUID may hold a run of digits)
create temp table mt as select regexp_replace(j::text, '[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', '', 'g') as t from m;
select is((select t ~ '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}' from mt), false, 'E1: no e-mail address');
select is((select t ~ '[0-9]{8,}' or t ~ '[0-9]{5}[ -][0-9]{5}' or t ~ '\+00 ?9' from mt), false, 'E2: no phone number (a timestamp''s +00:00 is not one)');
select is((select position('canary' in t) + position('push.example.com' in t) + position('Qxjv' in t) from mt), 0, 'E3: no customer, no device address');

-- F. one read row per read, that the shop does not see
select is(pg_temp.reads(), 1::bigint, 'F1: one read row for the read');
select is(pg_temp.more('s_owner', 'a', (select id from ga)), 'ERR:SM944', 'F2: the grant is the staff member''s own (another staff member cannot use it)');
select is(pg_temp.more('s_support', 'a', (select id from ga))::jsonb ? 'voices', true, 'F3: a second read');
select is(pg_temp.reads(), 2::bigint, 'F4: ...writes a second row');
select is((select count(*) from admin.audit where action = 'read' and tenant_id = tests.tid('a') and customer_visible), 0::bigint, 'F5: the shop never sees a read row');

-- G. the shop's own readiness counts still answer as before
select is((select string_agg(k, ',' order by k) from jsonb_object_keys(pg_temp.sc('a_owner', format($q$select public.phone_assistant_knows(%L)::text$q$, tests.tid('a')))::jsonb) k),
          'catalogue_items,faq_answers,has_hours,notes_lines,price_rows', 'G1: phone_assistant_knows keeps its keys');
select is(pg_temp.sc('outsider', format($q$select public.phone_assistant_knows(%L)::text$q$, tests.tid('a'))), 'ERR:42501', 'G2: ...and refuses a non-member');
select is(has_function_privilege('authenticated', 'app.phone_assistant_knows_counts(uuid)', 'execute'), false, 'G3: the shared helper is callable by no client');

select * from finish();
rollback;
