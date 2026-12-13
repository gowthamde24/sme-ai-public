-- "Get help" (migration 20261231997960): who may write, what the shop is shown (never a note, never a staff member), the limits, and that "Have us set it up" does not see these. Real functions, rolled back.
begin;
select no_plan();
select tests.seed_two_tenants();
create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.make(p_user text, p_topic text, p_message text, p_tenant text default 'a') returns text language sql as $$
  select pg_temp.q(p_user, format($q$select public.help_ticket_create(%L, %L, %L)::text$q$, tests.tid(p_tenant), p_topic, p_message))
$$;
create function pg_temp.add(p_user text, p_id text, p_message text, p_tenant text default 'a') returns text language sql as $$
  select pg_temp.q(p_user, format($q$select public.help_ticket_message(%L, %L, %L)::text$q$, tests.tid(p_tenant), p_id, p_message))
$$;
create function pg_temp.get(p_user text, p_id text, p_tenant text default 'a') returns text language sql as $$
  select pg_temp.q(p_user, format($q$select public.help_ticket_get(%L, %L)::text$q$, tests.tid(p_tenant), p_id))
$$;
create function pg_temp.js(p_json text, p_path text) returns text language sql as $$ select (p_json::jsonb) #>> string_to_array(p_path, '.') $$;

-- A. the catalog
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname in ('help_ticket_create', 'help_ticket_message', 'help_tickets_list', 'help_ticket_get') and p.prosecdef
  and p.proconfig @> array['search_path=""'] and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 4::bigint, 'A1 four security-definer functions, search path locked, not for anon');

-- B. writing is closed until the operator opens it, even for an Owner calling the database directly
select is(pg_temp.js(pg_temp.make('a_owner', 'other', 'hello'), 'status'), 'off', 'B0 closed until opened');
select is(pg_temp.q('a_owner', 'select app.operator_set_help_tickets(true)::text'), 'ERR:42501', 'B0b a shop cannot open it');
select app.operator_set_help_tickets(true);

-- B. who may write
create temp table made as select pg_temp.make('a_owner', 'calls', E'Calls do not ring.\nSince this morning.') as j;
select is(pg_temp.js((select j from made), 'status'), 'created', 'B1 an Owner may, and a line break is fine');
select is(pg_temp.js(pg_temp.make('a_admin', 'billing', 'A question on my bill'), 'status'), 'created', 'B2 an Admin may');
select is(pg_temp.make('a_sales', 'other', 'x'), 'ERR:42501', 'B3 a Sales member may not');
select is(pg_temp.make('a_viewer', 'other', 'x'), 'ERR:42501', 'B4 a viewer may not');
select is(pg_temp.make('b_owner', 'other', 'x', 'a'), 'ERR:42501', 'B5 another workspace''s Owner may not write for this one');
select is(pg_temp.make('anon', 'other', 'x'), 'ERR:42501', 'B6 nobody who is not signed in');
select is(pg_temp.make('a_owner', 'sales', 'x'), 'ERR:22023', 'B7 a topic that is not on the list');
select is(pg_temp.make('a_owner', 'other', E' \n '), 'ERR:22023', 'B8 no words');
select is(pg_temp.make('a_owner', 'other', repeat('x', 1001)), 'ERR:22023', 'B9 too long');

create temp table one as select k.id::text as id from admin.support_tickets k where k.tenant_id = tests.tid('a') and k.subject = 'Help: calls';
select is((select k.channel || '|' || coalesce(k.tool, 'none') || '|' || k.status || '|' || (k.requested_by = tests.uid('a_owner'))::text from admin.support_tickets k, one where k.id::text = one.id), 'app|none|open|true', 'B10 a ticket in the queue: channel app, no tool, who asked');
select is(pg_temp.js((select j from made), 'ticket.topic'), 'calls', 'B11 the topic comes back');
select is(pg_temp.js((select j from made), 'ticket.messages.0.from'), 'shop', 'B12 their words are theirs');

-- C. our answer and our note
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid('s_support'), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 's_support@staff.test', now(), jsonb_build_object('display_name', 's_support'), now(), now();
select app.operator_register_staff('s_support@staff.test', 'Anu Support', 'support');
create function pg_temp.sup(p_sql text) returns text language plpgsql as $$
declare v text;
begin
  perform set_config('request.jwt.claims', json_build_object('sub', tests.uid('s_support'), 'role', 'authenticated', 'aal', 'aal2', 'session_id', 'sess-help-0001')::text, true);
  perform set_config('request.jwt.claim.sub', tests.uid('s_support')::text, true);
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
select is(pg_temp.sup(format($q$select public.admin_ticket_reply(%L, 'We are looking at your number now.', 'reply') ->> 'status'$q$, (select id from one))), 'waiting', 'C1 staff reply on the ticket');
select is(pg_temp.sup(format($q$select public.admin_ticket_reply(%L, 'INTERNAL check the trunk', 'note') ->> 'status'$q$, (select id from one))), 'waiting', 'C2 and leave a note');
select is(pg_temp.sup(format($q$select string_agg(x ->> 'delivered', ',' order by x ->> 'at') from jsonb_array_elements(public.admin_ticket_get(%L) -> 'messages') x$q$, (select id from one))), 'false,true,false', 'C3 staff are told: only the answer reaches the shop');

create temp table seen as select pg_temp.get('a_admin', (select id from one)) as j;
select is(pg_temp.js((select j from seen), 'ticket.state'), 'answered', 'C4 the shop sees it was answered');
select is(jsonb_array_length((select j::jsonb -> 'ticket' -> 'messages' from seen)), 2, 'C5 two messages: theirs and ours, no note');
select is(pg_temp.js((select j from seen), 'ticket.messages.1.from'), 'stack19', 'C6 ours is ours');
select ok(position('INTERNAL' in (select j from seen)) = 0 and position('Anu' in (select j from seen)) = 0 and position(tests.uid('s_support')::text in (select j from seen)) = 0, 'C7 no note, no name, no staff id');

-- D. they write back
select is(pg_temp.js(pg_temp.add('a_owner', (select id from one), 'Still the same.'), 'ticket.state'), 'open', 'D1 their answer opens it again');
select is((select k.status from admin.support_tickets k, one where k.id::text = one.id), 'open', 'D2 and the queue shows it open');
select is(pg_temp.add('a_sales', (select id from one), 'x'), 'ERR:42501', 'D3 a Sales member may not write');
select is(pg_temp.get('a_sales', (select id from one)), 'ERR:42501', 'D4 or read');
select is(pg_temp.js(pg_temp.get('b_owner', (select id from one), 'b'), 'status'), 'not_found', 'D5 another workspace cannot read it');
select is(pg_temp.js(pg_temp.add('b_owner', (select id from one), 'x', 'b'), 'status'), 'not_found', 'D6 or write on it');
select is(pg_temp.get('b_owner', (select id from one), 'a'), 'ERR:42501', 'D7 or ask in this workspace''s name');
select is(pg_temp.add('a_owner', (select id from one), '  '), 'ERR:22023', 'D8 no words');
update admin.support_tickets set status = 'closed', closed_at = now() where id::text = (select id from one);
select is(pg_temp.js(pg_temp.add('a_owner', (select id from one), 'one more'), 'status'), 'closed', 'D9 a closed ticket takes nothing more');
select is(pg_temp.js(pg_temp.get('a_owner', (select id from one)), 'ticket.state'), 'closed', 'D10 and says closed');

-- E. the two kinds of app ticket stay apart
select is(pg_temp.js(pg_temp.q('a_owner', format($q$select public.support_request_create(%L, 'hubspot', null)::text$q$, tests.tid('a'))), 'status'), 'created', 'E1 a setup request');
select is(pg_temp.q('a_owner', format($q$select jsonb_array_length(public.support_requests_list(%L))::text$q$, tests.tid('a'))), '1', 'E2 the setup list has only that');
select is(pg_temp.q('a_owner', format($q$select jsonb_array_length(public.help_tickets_list(%L))::text$q$, tests.tid('a'))), '2', 'E3 the help list has only the two help tickets');
select is(pg_temp.js(pg_temp.get('a_owner', (select k.id::text from admin.support_tickets k where k.tool = 'hubspot')), 'status'), 'not_found', 'E4 a setup request is not a help ticket');
select is(pg_temp.q('b_owner', format($q$select public.help_tickets_list(%L)::text$q$, tests.tid('b'))), '[]', 'E5 another workspace sees none of them');

-- F. limits: five new an hour, ten open, twenty messages an hour
select is((select count(*)::int from generate_series(1, 3) g where pg_temp.js(pg_temp.make('a_owner', 'other', 'again ' || g), 'status') = 'created'), 3, 'F1 up to the fifth');
select is(pg_temp.js(pg_temp.make('a_owner', 'other', 'sixth'), 'status'), 'rate', 'F2 the sixth within the hour is held back');
select is(pg_temp.js(pg_temp.make('b_owner', 'other', 'hello', 'b'), 'status'), 'created', 'F3 per workspace');
update admin.support_tickets set created_at = now() - interval '2 hours' where tenant_id = tests.tid('a');
select is((select count(*)::int from generate_series(1, 5) g where pg_temp.js(pg_temp.make('a_owner', 'other', 'more ' || g), 'status') = 'created'), 5, 'F4 five more later');
update admin.support_tickets set created_at = now() - interval '2 hours' where tenant_id = tests.tid('a');
select is((select count(*)::int from generate_series(1, 2) g where pg_temp.js(pg_temp.make('a_owner', 'other', 'last ' || g), 'status') = 'created'), 1, 'F5 the tenth open one is the last');
select is(pg_temp.js(pg_temp.make('a_owner', 'other', 'eleventh'), 'status'), 'too_many', 'F6 then: close one first');
create temp table open_one as select k.id::text as id from admin.support_tickets k where k.tenant_id = tests.tid('a') and k.tool is null and k.status = 'open' limit 1;
create temp table written as select count(*)::int as n from generate_series(1, 25) g where pg_temp.js(pg_temp.add('a_owner', (select id from open_one), 'm ' || g), 'status') = 'added';
select is((select count(*)::int from admin.ticket_messages m join admin.support_tickets k on k.id = m.ticket_id where k.tenant_id = tests.tid('a') and k.tool is null and m.kind = 'request' and m.created_at > now() - interval '1 hour'), 20, 'F7 never more than twenty of their messages in an hour');
select is(pg_temp.js(pg_temp.add('a_owner', (select id from open_one), 'too many'), 'status'), 'rate', 'F8 then they wait');

-- G. what a shop typed can be removed, and only that
select is((select count(*)::int from admin.ticket_messages where kind = 'request' and body <> '[removed]' and author_id is not null) > 0, true, 'G0 there are words to remove');
select is(pg_temp.q('a_owner', format($q$select app.operator_redact_ticket(%L, 'asked')::text$q$, (select id from one))), 'ERR:42501', 'G1 a shop cannot');
select cmp_ok(app.operator_redact_ticket((select id::uuid from one), 'a privacy request'), '>=', 2, 'G2 the operator removes one ticket''s words');
select is((select count(*)::int from admin.ticket_messages m, one where m.ticket_id::text = one.id and m.kind = 'request' and (m.body <> '[removed]' or m.author_id is not null)), 0, 'G3 gone');
select is((select count(*)::int from admin.ticket_messages m, one where m.ticket_id::text = one.id and m.kind <> 'request' and m.body = '[removed]'), 0, 'G4 our replies and notes stay');
select throws_ok($q$update admin.ticket_messages set body = '[removed]' where kind = 'request'$q$, '42501', null, 'G5 outside the function nothing may be edited');
select throws_ok($q$delete from admin.ticket_messages$q$, '42501', null, 'G6 or deleted');

insert into privacy.deletion_requests (id, kind, user_id, requested_at, execute_after) values (gen_random_uuid(), 'account', tests.uid('a_owner'), now() - interval '8 days', now() - interval '1 day');
update privacy.deletion_requests set status = 'executed', executed_at = now() where kind = 'account' and user_id = tests.uid('a_owner');
select is((select count(*)::int from admin.ticket_messages where author_id = tests.uid('a_owner')) + (select count(*)::int from admin.support_tickets where requested_by = tests.uid('a_owner')), 0, 'G7 deleting an account removes its words and its id');
select ok((select count(*) from admin.ticket_messages m join admin.support_tickets k on k.id = m.ticket_id where k.tenant_id = tests.tid('b') and m.kind = 'request' and m.body <> '[removed]') > 0, 'G8 another workspace''s words are untouched');

insert into public.erasure_requests (id, tenant_id, scope, requested_by, execute_after) values (gen_random_uuid(), tests.tid('b'), 'tenant', tests.uid('b_owner'), now());
update public.erasure_requests set status = 'executed', executed_by = tests.uid('b_owner'), executed_at = now() where tenant_id = tests.tid('b') and scope = 'tenant';
select is((select count(*)::int from admin.ticket_messages m join admin.support_tickets k on k.id = m.ticket_id where k.tenant_id = tests.tid('b') and m.kind = 'request' and m.body <> '[removed]'), 0, 'G9 erasing a workspace removes its words');
select is(pg_temp.js(pg_temp.make('b_owner', 'other', 'old words', 'b'), 'status'), 'created', 'G10 (a new one, to age)');
update admin.support_tickets set status = 'closed', closed_at = now() - interval '13 months' where tenant_id = tests.tid('b');
select is(admin.redact_old_requests(), 1, 'G11 twelve months after closing they go');
select ok(position('admin.redact_old_requests' in pg_get_functiondef('public.privacy_worker_purge_logs()'::regprocedure)) > 0, 'G12 the daily purge does it');
select * from finish();
rollback;
