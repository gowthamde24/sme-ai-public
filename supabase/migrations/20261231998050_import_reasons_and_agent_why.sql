-- 14 Dec 2026: two plain answers where the product said a catch-all.
--
-- 1. The company-list importer (public.import_lead_rows) answered "data_rejected" for ANY failure it had not named. Two of them are common and say something the person can act on:
--      module_off      this business type does not keep a list of companies (SM701; a salon, a clinic, a school): add the people instead
--      real_data_gate  the workspace is not yet open for real people (SM401 from the contacts trigger): only a +00 phone and an example.test e-mail are taken until it is opened
--    The importer's own checks of the same door still say contact_domain_not_reserved / contact_phone_not_reserved (unchanged). Everything else stays data_rejected.
--    Done as an exact-text patch of the live function (it was patched several times since it was made): the one `when others` branch gets two branches before it, and the migration stops if the text is not found once.
-- 2. The helpers' status (public.agents_status) said only whether a helper is on. It now also says WHY it is off, in closed words, so the app can say what is true:
--      platform_off            the system's own switch (agents_enabled, or the helper's flag) is off
--      not_open_for_workspace  the helper is allow-listed per workspace (agent_definitions.allowed_tenants) and this workspace is not on the list yet
--      workspace_off           the workspace's own switch is off (the first-run state: the Owner or an Admin turns it on)
--      helper_off              the Owner switched this one helper off
--    null when the helper is on (or the caller is not a member). New key `why_off` next to `switched_on`; nothing else in the answer changes.
-- Additive only: two enum values, one new helper function, two patched functions. Reverse: the two exact-text patches back (the `module_off` / `real_data_gate` branches out, `why_off` out); the enum values and the helper may stay.

alter type public.import_reason add value if not exists 'module_off';
alter type public.import_reason add value if not exists 'real_data_gate';

do $$
declare
  v_def text := pg_get_functiondef('public.import_lead_rows(uuid, uuid, jsonb, text, boolean)'::regprocedure);
  v_old constant text := E'        when others then\n          v_outcome := ''rejected''; v_reason := ''data_rejected'';\n';
  v_new constant text := $n$        when sqlstate 'SM701' then
          v_outcome := 'rejected'; v_reason := 'module_off';
          v_co_created := false; v_ct_created := false; v_written := 0; v_kept := 0;
          v_company_id := null; v_contact_id := null; v_lead_id := null;
        when sqlstate 'SM401' then
          v_outcome := 'rejected'; v_reason := 'real_data_gate';
          v_co_created := false; v_ct_created := false; v_written := 0; v_kept := 0;
          v_company_id := null; v_contact_id := null; v_lead_id := null;
$n$ || E'        when others then\n          v_outcome := ''rejected''; v_reason := ''data_rejected'';\n';
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'import_lead_rows: the data_rejected branch was not found exactly once';
  end if;
  execute replace(v_def, v_old, v_new);
end $$;

-- why a helper is off (closed words); a stranger gets null, never a hint about another workspace
create function app.agent_why_off(p_tenant uuid, p_agent text) returns text
language sql
stable
security definer
set search_path = ''
as $$
  select case
    when not app.is_tenant_member(p_tenant) then null
    when not coalesce((select f.enabled from public.platform_flags f where f.key = 'agents_enabled'), false) then 'platform_off'
    when d.agent_name is null then 'platform_off'
    when d.requires_flag is not null and not coalesce((select f.enabled from public.platform_flags f where f.key = d.requires_flag), false) then 'platform_off'
    when d.allowed_tenants is not null and not (p_tenant = any (d.allowed_tenants)) then 'not_open_for_workspace'
    when not coalesce((select s.enabled from public.tenant_agent_settings s where s.tenant_id = p_tenant), false) then 'workspace_off'
    when not coalesce((select w.enabled from public.tenant_agent_switches w where w.tenant_id = p_tenant and w.agent_name = p_agent), true) then 'helper_off'
    else null
  end
  from (select 1) one left join public.agent_definitions d on d.agent_name = p_agent
$$;
revoke all on function app.agent_why_off(uuid, text) from public, anon;
grant execute on function app.agent_why_off(uuid, text) to authenticated;

do $$
declare
  v_def text := pg_get_functiondef('public.agents_status(uuid)'::regprocedure);
  v_old constant text := E'''switched_on'', app.agent_switch_on(p_tenant_id, a.name),';
  v_new constant text := v_old || E'\n           ''why_off'', app.agent_why_off(p_tenant_id, a.name),';
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 3 then
    raise exception 'agents_status: the switched_on line was not found three times (main, research, requirement)';
  end if;
  execute replace(v_def, v_old, v_new);
end $$;
