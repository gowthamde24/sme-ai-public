-- 14 Dec 2026 (migration 20261231998050): the company importer says WHY a row failed where the module is off (module_off) instead of data_rejected, and a helper that is off says why (why_off).
--   A the importer: a business type with no company list    B why a helper is off, layer by layer    C a stranger learns nothing
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.seed_agents();

create function pg_temp.set_pack(p_tenant text, p_code text) returns void language plpgsql as $$
begin
  update packs.workspace_pack set pack_code = p_code, pack_version = (select max(version) from packs.pack_versions where code = p_code) where tenant_id = tests.tid(p_tenant);
end $$;
create function pg_temp.why(p_user text, p_tenant text, p_agent text) returns text language sql as $$
  select coalesce(tests.scalar_as(tests.uid(p_user), format($q$select app.agent_why_off(%L, %L)$q$, tests.tid(p_tenant), p_agent)), 'null') $$;

-- ---- A. a salon (no company list): the row says module_off, and nothing is left behind
select pg_temp.set_pack('a', 'salon_beauty');
select is(
  ((tests.scalar_as(tests.uid('a_owner'), format($q$select public.import_lead_rows(%L, %L, '[{"company_name":"Test Salon One","city":"Pune","contact_name":"A Person","contact_phone":"+00 9000012345","contact_email":"t1@example.test"}]'::jsonb, 'x', false)$q$, tests.tid('a'), gen_random_uuid())))::jsonb -> 'rows' -> 0 ->> 'reason'),
  'module_off', 'A1 a business type with no company list: the reason is module_off, not data_rejected');
select is((select count(*) from public.companies where tenant_id = tests.tid('a') and name = 'Test Salon One'), 0::bigint, 'A2 ... and no company was left behind');
select is((select count(*) from public.contacts where tenant_id = tests.tid('a') and email = 't1@example.test'), 0::bigint, 'A3 ... nor a contact');
select is((select reason::text from public.import_rows where tenant_id = tests.tid('a') order by created_at desc limit 1), 'module_off', 'A4 the stored row record carries the same closed word');
select is((select count(*) from pg_enum e join pg_type t on t.oid = e.enumtypid where t.typname = 'import_reason' and e.enumlabel in ('module_off', 'real_data_gate')), 2::bigint, 'A5 both new words are in the closed list');

-- ---- B. why a helper is off, in the order a person would check it
update public.platform_flags set enabled = true where key in ('assistant_enabled');
update public.platform_flags set enabled = false where key = 'agents_enabled';
select is(pg_temp.why('a_owner', 'a', 'assistant'), 'platform_off', 'B1 the system switch is off: platform_off');
update public.platform_flags set enabled = true where key = 'agents_enabled';
update public.agent_definitions set allowed_tenants = array[tests.tid('b')] where agent_name = 'assistant';
select is(pg_temp.why('a_owner', 'a', 'assistant'), 'not_open_for_workspace', 'B2 the helper is allow-listed and this workspace is not on the list: not_open_for_workspace');
update public.agent_definitions set allowed_tenants = array[tests.tid('a')] where agent_name = 'assistant';
update public.tenant_agent_settings set enabled = false where tenant_id = tests.tid('a');
select is(pg_temp.why('a_owner', 'a', 'assistant'), 'workspace_off', 'B3 on the list but the workspace switch is off (first run): workspace_off');
update public.tenant_agent_settings set enabled = true where tenant_id = tests.tid('a');
select is(pg_temp.why('a_owner', 'a', 'assistant'), 'null', 'B4 all layers on: nothing to say');
insert into public.tenant_agent_switches (tenant_id, agent_name, enabled, updated_by) values (tests.tid('a'), 'assistant', false, tests.uid('a_owner'));
select is(pg_temp.why('a_owner', 'a', 'assistant'), 'helper_off', 'B5 the Owner switched this helper off: helper_off');
update public.platform_flags set enabled = false where key = 'assistant_enabled';
select is(pg_temp.why('a_owner', 'a', 'assistant'), 'platform_off', 'B6 the helper''s own flag is off: platform_off comes first');
select is(pg_temp.why('a_owner', 'a', 'no_such_helper'), 'platform_off', 'B7 a helper that does not exist is off at the platform');

-- ---- the status answer carries the same word
update public.platform_flags set enabled = true where key = 'assistant_enabled';
delete from public.tenant_agent_switches where tenant_id = tests.tid('a') and agent_name = 'assistant';
update public.agent_definitions set allowed_tenants = array[tests.tid('b')] where agent_name = 'assistant';
select is(tests.scalar_as(tests.uid('a_owner'), format($q$select (public.agents_status(%L) -> 'main') ->> 'why_off'$q$, tests.tid('a'))), 'not_open_for_workspace', 'B8 agents_status says why the Main helper is off');
update public.agent_definitions set allowed_tenants = array[tests.tid('a')] where agent_name = 'assistant';
select is(tests.scalar_as(tests.uid('a_owner'), format($q$select (public.agents_status(%L) -> 'main') ->> 'why_off'$q$, tests.tid('a'))), null, 'B9 ... and nothing when it is on');

-- ---- C. a stranger gets null, never a hint about another workspace
update public.agent_definitions set allowed_tenants = array[tests.tid('b')] where agent_name = 'assistant';
select is(pg_temp.why('b_owner', 'a', 'assistant'), 'null', 'C1 the owner of another workspace learns nothing about this one');
select is(has_function_privilege('anon', 'app.agent_why_off(uuid, text)', 'execute'), false, 'C2 not callable by anon');

select * from finish();
rollback;
