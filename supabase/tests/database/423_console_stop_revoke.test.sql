-- Staff console "Stop and revoke" (migration 20261231998460): hang up a live call, revoke a developer API key, revoke one member's calendar feed link, sign a person out everywhere.
-- Roles, typed words, the fresh code where required, the wrong business, never a staff login, the rows changed and one staff-log row each. Real functions, rolled back.
begin;
select no_plan();
update admin.step_up_settings set required = true;   -- (14 Dec 2026) these tests prove the step-up itself: it is off by default, on here
select tests.seed_two_tenants();

insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_owner', 's_support', 's_finance']) n;
select app.operator_register_staff('s_owner@staff.test', 'Gowtham R', 'owner');
select app.operator_register_staff('s_support@staff.test', 'Anu Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');

-- a staff call with a fresh authenticator code (p_age seconds old); returns the text of the answer or ERR:<state>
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

-- setup: a live call of a, a finished call of a, a live call of b; a developer key of a; calendar links of a's owner and a's admin; sessions of a's admin
insert into public.phone_calls (id, tenant_id, direction, state, purpose, language, provider, created_by, created_at, heartbeat_at, ended_at) values
  ('41111111-1111-1111-1111-111111111111', tests.tid('a'), 'inbound', 'in_progress', 'inbound', 'te', 'plivo', tests.uid('a_owner'), now(), now(), null),
  ('41111111-1111-1111-1111-111111111112', tests.tid('b'), 'inbound', 'in_progress', 'inbound', 'te', 'plivo', tests.uid('b_owner'), now(), now(), null);
insert into public.phone_calls (id, tenant_id, direction, state, purpose, language, provider, created_by, created_at, heartbeat_at, ended_at, answered_at, duration_s) values
  ('41111111-1111-1111-1111-111111111113', tests.tid('a'), 'inbound', 'completed', 'inbound', 'te', 'plivo', tests.uid('a_owner'), now() - interval '1 hour', now() - interval '1 hour', now() - interval '50 minutes', now() - interval '1 hour', 600);
insert into public.developer_api_keys (id, tenant_id, name, key_hash, prefix, last4, scopes, created_by) values
  ('42222222-2222-2222-2222-222222222221', tests.tid('a'), 'Website', encode(sha256(convert_to('k-423-a', 'UTF8')), 'hex'), 'sk_test_abcd', 'wxyz', array['leads:read'], tests.uid('a_owner'));
insert into integrations.calendar_tokens (token_sha256, tenant_id, user_id) values
  (encode(sha256(convert_to('cal-423-owner', 'UTF8')), 'hex'), tests.tid('a'), tests.uid('a_owner')),
  (encode(sha256(convert_to('cal-423-admin', 'UTF8')), 'hex'), tests.tid('a'), tests.uid('a_admin'));
insert into auth.sessions (id, user_id, created_at, updated_at, aal) values
  (gen_random_uuid(), tests.uid('a_admin'), now(), now(), 'aal2'), (gen_random_uuid(), tests.uid('a_admin'), now(), now(), 'aal2'), (gen_random_uuid(), tests.uid('a_owner2'), now(), now(), 'aal2');

-- O. what the functions are
select is((select count(*) from pg_proc p where p.pronamespace = 'public'::regnamespace
            and p.proname in ('admin_call_hangup_prepare', 'admin_call_command_push', 'admin_call_command_status', 'admin_developer_key_revoke', 'admin_calendar_feed_revoke', 'admin_sessions_end', 'admin_business_access_items')
            and p.prosecdef and p.proconfig @> array['search_path=""'] and p.provolatile = 'v'
            and has_function_privilege('authenticated', p.oid, 'execute') and not has_function_privilege('anon', p.oid, 'execute')), 7::bigint,
          'O1: seven security-definer, volatile functions, signed-in callers only (the database proves the staff role)');
select is(app.support_action_word('call_hangup') || app.support_action_word('key_revoke') || app.support_action_word('calendar_revoke') || app.support_action_word('sessions_end'),
          'call_hangupkey_revokecalendar_revokesessions_end', 'O2: each new word is named in the shop''s activity log');
select is(app.support_action_word('dnc_add') || app.support_action_word('read') || app.support_action_word('staff_pause') || app.support_action_word('number_release'), 'dnc_addviewstaff_pausenumber_release',
          'O3: the older words are kept and every P1 word is named');

-- A. hang up a live call: owner or support with a reason; the business's own call; a command for the instance that holds it, made by the staff member
select is(pg_temp.sc('a_owner', 10, format($q$select public.admin_call_hangup_prepare(%L, %L)::text$q$, tests.tid('a'), '41111111-1111-1111-1111-111111111111')), 'ERR:SM941', 'A1: a shop owner is not staff');
select is(pg_temp.sc('s_finance', 10, format($q$select public.admin_call_hangup_prepare(%L, %L)::text$q$, tests.tid('a'), '41111111-1111-1111-1111-111111111111')), 'ERR:42501', 'A2: finance may not');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_call_hangup_prepare(%L, %L)::text$q$, tests.tid('a'), '41111111-1111-1111-1111-111111111112')), 'ERR:23503', 'A3: never another business''s call');
create temp table prep as select pg_temp.sc('s_support', 10, format($q$select public.admin_call_hangup_prepare(%L, %L)::text$q$, tests.tid('a'), '41111111-1111-1111-1111-111111111111'))::jsonb as j;
select is((select j ->> 'state' || ':' || (j ->> 'live') || ':' || (j ->> 'direction') from prep), 'in_progress:true:inbound', 'A4: support reads the call: live, in progress');
select is((select array(select k from jsonb_object_keys(j) k order by k collate "C") from prep), array['answered', 'call_id', 'direction', 'live', 'state'], 'A5: and nothing else (no number, no name, no provider id)');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_call_command_push(%L, %L, 'support_ticket', 'x')::text$q$, tests.tid('a'), '41111111-1111-1111-1111-111111111111')), 'ERR:SM946', 'A6: a reason');
select is(pg_temp.sc('s_support', 10, format($q$select (public.admin_call_command_push(%L, %L, 'incident', 'the call loops, the caller asked us to stop it') ->> 'queued')$q$, tests.tid('a'), '41111111-1111-1111-1111-111111111111')),
          'true', 'A7: support asks the holding instance to hang up');
select is((select count(*) from telephony.call_commands c where c.call_id = '41111111-1111-1111-1111-111111111111' and c.kind = 'hang_up' and c.body is null and c.created_by = tests.uid('s_support')), 1::bigint,
          'A8: one hang-up command, made by the staff member');
select is((select pg_temp.sc('s_support', 10, format($q$select public.admin_call_command_status(%L, %L)::text$q$, tests.tid('a'), c.id))::jsonb ->> 'known' from telephony.call_commands c where c.call_id = '41111111-1111-1111-1111-111111111111'),
          'true', 'A9: and staff can see whether it was done');
select is((select pg_temp.sc('s_support', 10, format($q$select public.admin_call_command_status(%L, %L)::text$q$, tests.tid('b'), c.id))::jsonb ->> 'known' from telephony.call_commands c where c.call_id = '41111111-1111-1111-1111-111111111111'),
          'false', 'A10: not through another business');
select is(pg_temp.sc('s_owner', 10, format($q$select (public.admin_call_command_push(%L, %L, 'incident', 'the call already ended') ->> 'reason')$q$, tests.tid('a'), '41111111-1111-1111-1111-111111111113')),
          'not_live', 'A11: a finished call is not queued');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_call_command_push(%L, %L, 'incident', 'the call loops, stop it')::text$q$, tests.tid('a'), '41111111-1111-1111-1111-111111111112')), 'ERR:23503', 'A12: nor another business''s call');
select is(pg_temp.sc('s_owner', 10, format($q$select (public.admin_call_command_push(%L, %L, 'incident', 'the call loops, this server ends it', true) ->> 'logged')$q$, tests.tid('a'), '41111111-1111-1111-1111-111111111111')),
          'true', 'A13: when this server holds the line, only the log row is written');
select is((select count(*) from telephony.call_commands c where c.call_id = '41111111-1111-1111-1111-111111111111'), 1::bigint, 'A14: no second command for that');
select is((select count(*) from admin.audit a where a.action = 'call_hangup' and a.customer_visible and a.tenant_id = tests.tid('a') and a.target_kind = 'call'), 2::bigint, 'A15: one row the shop sees per hang-up asked (none for a refusal)');

-- B. revoke a developer API key: owner, REVOKE, a fresh code
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_developer_key_revoke(%L, %L, 'incident', 'key leaked on a public page', 'REVOKE')::text$q$, tests.tid('a'), '42222222-2222-2222-2222-222222222221')), 'ERR:42501', 'B1: support may not');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_developer_key_revoke(%L, %L, 'incident', 'key leaked on a public page', 'revoke')::text$q$, tests.tid('a'), '42222222-2222-2222-2222-222222222221')), 'ERR:SM901', 'B2: the word REVOKE');
select is(pg_temp.sc('s_owner', 600, format($q$select public.admin_developer_key_revoke(%L, %L, 'incident', 'key leaked on a public page', 'REVOKE')::text$q$, tests.tid('a'), '42222222-2222-2222-2222-222222222221')), 'ERR:SM948', 'B3: a fresh code');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_developer_key_revoke(%L, %L, 'incident', 'key leaked on a public page', 'REVOKE')::text$q$, tests.tid('b'), '42222222-2222-2222-2222-222222222221')), 'ERR:23503', 'B4: never through another business');
select is((select revoked_at is null from public.developer_api_keys where id = '42222222-2222-2222-2222-222222222221'), true, 'B5: no refusal revoked it');
select is(pg_temp.sc('s_owner', 10, format($q$select ((public.admin_developer_key_revoke(%L, %L, 'incident', 'key leaked on a public page', 'REVOKE') ->> 'revoked_at') is not null)::text$q$, tests.tid('a'), '42222222-2222-2222-2222-222222222221')),
          'true', 'B6: the owner revokes it');
select is((select revoked_at is not null from public.developer_api_keys where id = '42222222-2222-2222-2222-222222222221'), true, 'B7: the key is revoked');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_developer_key_revoke(%L, %L, 'incident', 'key leaked on a public page', 'REVOKE')::text$q$, tests.tid('a'), '42222222-2222-2222-2222-222222222221')), 'ERR:SM904', 'B8: not twice');
select is((select count(*) from admin.audit a where a.action = 'key_revoke' and a.customer_visible and a.tenant_id = tests.tid('a') and a.reason_text like '%ending wxyz%'), 1::bigint, 'B9: one row the shop sees, naming the key by its last four');

-- C. revoke one member's calendar feed link: owner, REVOKE
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_calendar_feed_revoke(%L, %L, 'privacy_request', 'the link was shared by mistake', 'REVOKE')::text$q$, tests.tid('a'), tests.uid('a_admin'))), 'ERR:42501', 'C1: support may not');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_calendar_feed_revoke(%L, %L, 'privacy_request', 'the link was shared by mistake', 'yes')::text$q$, tests.tid('a'), tests.uid('a_admin'))), 'ERR:SM901', 'C2: the word REVOKE');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_calendar_feed_revoke(%L, %L, 'privacy_request', 'the link was shared by mistake', 'REVOKE')::text$q$, tests.tid('b'), tests.uid('a_admin'))), 'ERR:SM904', 'C3: nothing through another business');
select is(pg_temp.sc('s_owner', 10, format($q$select (public.admin_calendar_feed_revoke(%L, %L, 'privacy_request', 'the link was shared by mistake', 'REVOKE') ->> 'revoked')$q$, tests.tid('a'), tests.uid('a_admin'))), '1', 'C4: the owner revokes that person''s link');
select is((select count(*) from integrations.calendar_tokens t where t.tenant_id = tests.tid('a') and t.revoked_at is null), 1::bigint, 'C5: only that person''s: the shop owner''s own link stays');
select is((select count(*) from integrations.calendar_tokens t where t.user_id = tests.uid('a_admin') and t.revoked_at is not null), 1::bigint, 'C6: the person''s link is revoked');
select is(pg_temp.sc('s_owner', 10, format($q$select public.admin_calendar_feed_revoke(%L, %L, 'privacy_request', 'the link was shared by mistake', 'REVOKE')::text$q$, tests.tid('a'), tests.uid('a_admin'))), 'ERR:SM904', 'C7: not twice');
select is((select count(*) from public.audit_events e where e.tenant_id = tests.tid('a') and e.action = 'calendar_feed.revoke' and e.actor_type = 'system'), 1::bigint, 'C8: the shop''s own trail names it (a system actor)');
select is((select count(*) from admin.audit a where a.action = 'calendar_revoke' and a.customer_visible and a.tenant_id = tests.tid('a')), 1::bigint, 'C9: one row the shop sees');

-- D. sign a person out everywhere: owner or support, a reason, a member of that business, never a staff login; the two-step stays
insert into public.memberships (tenant_id, user_id, role) values (tests.tid('a'), tests.uid('s_finance'), 'viewer');   -- (a broken state on purpose: a staff login with a shop membership)
select is(pg_temp.sc('s_finance', 10, format($q$select public.admin_sessions_end(%L, %L, 'support_ticket', 'lost the phone, signed in there')::text$q$, tests.tid('a'), tests.uid('a_admin'))), 'ERR:42501', 'D1: finance may not');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_sessions_end(%L, %L, 'support_ticket', '')::text$q$, tests.tid('a'), tests.uid('a_admin'))), 'ERR:SM946', 'D2: a reason');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_sessions_end(%L, %L, 'support_ticket', 'lost the phone, signed in there')::text$q$, tests.tid('a'), tests.uid('b_owner'))), 'ERR:23503', 'D3: only a member of that business');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_sessions_end(%L, %L, 'support_ticket', 'lost the phone, signed in there')::text$q$, tests.tid('a'), tests.uid('s_finance'))), 'ERR:SM907', 'D4: never a staff login');
select is(pg_temp.sc('s_support', 10, format($q$select (public.admin_sessions_end(%L, %L, 'support_ticket', 'lost the phone, signed in there') ->> 'sessions_ended')$q$, tests.tid('a'), tests.uid('a_admin'))), '2', 'D5: support signs the person out');
select is((select count(*) from auth.sessions where user_id = tests.uid('a_admin')), 0::bigint, 'D6: every session of that person is gone');
select is((select count(*) from auth.sessions where user_id = tests.uid('a_owner2')), 1::bigint, 'D7: nobody else''s');
select is((select count(*) from public.audit_events e where e.tenant_id = tests.tid('a') and e.action = 'member.signed_out_by_operator' and e.actor_type = 'system' and e.entity_id = tests.uid('a_admin')), 1::bigint, 'D8: the shop''s own trail names it');
select is((select count(*) from admin.audit a where a.action = 'sessions_end' and a.customer_visible and a.tenant_id = tests.tid('a')), 1::bigint, 'D9: one row the shop sees');
select is((select position('mfa_factors' in p.prosrc) from pg_proc p where p.oid = 'public.admin_sessions_end(uuid, uuid, text, text)'::regprocedure), 0, 'D10: the two-step sign-in is never touched');

-- E. what there is to revoke (the screens' picker): owner or support, only under the 15-minute profile grant, display hints only, this business only, one read row the shop does not see
insert into public.developer_api_keys (id, tenant_id, name, key_hash, prefix, last4, scopes, created_by) values
  ('42222222-2222-2222-2222-222222222229', tests.tid('b'), 'B site', encode(sha256(convert_to('k-423-b', 'UTF8')), 'hex'), 'sk_test_bbbb', 'bbbb', array['leads:read'], tests.uid('b_owner'));
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_business_access_items(%L, %L)::text$q$, tests.tid('a'), gen_random_uuid())), 'ERR:SM944', 'E1: no grant, nothing shown');
select is(pg_temp.sc('s_finance', 10, format($q$select public.admin_business_access_items(%L, %L)::text$q$, tests.tid('a'), gen_random_uuid())), 'ERR:42501', 'E2: finance may not');
create temp table eg as select (pg_temp.sc('s_support', 10, format($q$select public.admin_access_open(%L, 'profile', 'support_ticket', 'The shop asked us to revoke a leaked key')::text$q$, tests.tid('a')))::jsonb ->> 'access_id')::uuid as id;
create temp table ei as select pg_temp.sc('s_support', 10, format($q$select public.admin_business_access_items(%L, %L)::text$q$, tests.tid('a'), (select id from eg))) as t;
select is(left((select t from ei), 4) <> 'ERR:', true, 'E3: with the grant the items come back');
select is((select array(select k from jsonb_object_keys(t::jsonb) k order by k collate "C") from ei), array['calendar_links', 'developer_keys'], 'E4: two lists');
select is((select array(select k from jsonb_object_keys(t::jsonb -> 'developer_keys' -> 0) k order by k collate "C") from ei),
          array['created_at', 'id', 'last4', 'last_used_at', 'mode', 'name', 'prefix', 'revoked_at'], 'E5: a key''s display hints only');
select is((select position('key_hash' in t) + position(encode(sha256(convert_to('k-423-a', 'UTF8')), 'hex') in t) + position('scopes' in t) from ei), 0, 'E6: never the key''s hash or scopes');
select is((select jsonb_array_length(t::jsonb -> 'developer_keys') from ei), 1, 'E7: only this business''s keys');
select is((select position('42222222-2222-2222-2222-222222222229' in t) from ei), 0, 'E8: another business''s key is absent');
select is((select array(select k from jsonb_object_keys(t::jsonb -> 'calendar_links' -> 0) k order by k collate "C") from ei), array['active', 'created_at', 'email', 'last_used_at', 'user_id'], 'E9: a member''s link');
select is((select count(*) from ei, jsonb_array_elements(t::jsonb -> 'calendar_links') x where (x ->> 'active')::boolean), 1::bigint, 'E10: the one active link (the shop owner''s; the admin''s was revoked above)');
select is((select bool_and(x ->> 'email' like '%***@%') from ei, jsonb_array_elements(t::jsonb -> 'calendar_links') x), true, 'E11: e-mails masked');
select is((select position('cal-423' in t) + position(encode(sha256(convert_to('cal-423-owner', 'UTF8')), 'hex') in t) from ei), 0, 'E12: never a calendar token or its hash');
select is((select count(*) from admin.audit a where a.action = 'read' and a.tenant_id = tests.tid('a') and a.staff_id = tests.uid('s_support') and not a.customer_visible), 1::bigint, 'E13: one read row, not shown to the shop');
select is(pg_temp.sc('s_support', 10, format($q$select public.admin_business_access_items(%L, %L)::text$q$, tests.tid('b'), (select id from eg))), 'ERR:SM944', 'E14: the grant is for that business only');

select * from finish();
rollback;
