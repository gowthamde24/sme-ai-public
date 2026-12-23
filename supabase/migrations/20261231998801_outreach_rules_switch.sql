-- The switch of "call new enquiries" (23 Dec 2026): all standing rules of a workspace at once, in one transaction.
--   Fault: a shop can hold an old paused rule A and its replacement B for the same enquiry source (only one may be ON: outreach_rules_one_active_per_source). The API resumed the paused rules one by one, oldest first:
--   A started, B was refused, and the assistant called with the OLD questions while the screen said off.
--   * public.outreach_rules_switch(tenant, on): Owner or Admin, like outreach_rule_state.
--       off = every rule that is on pauses (`owner`), and a rule that waits for tomorrow (`cap_calls`, the day's limit) becomes the owner's pause too: scheduler_outreach_run lifts only `cap_calls`, so nothing starts again
--             by itself after an Off. Its paused_at stays (it says when the rule was on last). A minutes limit (`cap_minutes`) and the plan (`billing`) keep their word: only the Owner's new limit or the plan lifts those.
--       on  = per source only the NEWEST rule (the one that was on last: paused_at, then approved_at), and only when no rule of that source is on and the newest was paused by the owner or by support (`staff`: the shop resumes
--             it, migration 20261231998450). When the plan or a limit holds the newest one, the source stays off: an older rule is never started in its place.
--     All or nothing: a clash with a change made at the same moment is SM811 and nothing is written. Answers the counts below plus `changed`.
--   * public.outreach_rules_counts(tenant): every member (Sales and Viewer may not read the rules or the calling policy, and still have to be told truly whether anything runs). Numbers only, one rule per source:
--     {running, paused, running_call, running_message, paused_owner, paused_staff, paused_limit, paused_plan}. running_message = a rule that only sends a message (channel `whatsapp`): none can exist since
--     20261231140000 (its trigger refuses channel `whatsapp` and the actions whatsapp_first and whatsapp_then_call), so it is 0 and running_call = running until message-only rules come back.
-- outreach_rule_state (one rule, the rules screen) is NOT changed. No row changes when this migration runs.
-- Way back: drop public.outreach_rules_switch, public.outreach_rules_counts, app.outreach_rules_count and app.outreach_current_rules after the API that calls them is gone.

-- one rule per source: the one that is on, else the one that was on last. An older rule it replaced is history.
create function app.outreach_current_rules(p_tenant uuid) returns setof public.outreach_rules
language sql
stable
set search_path = ''
as $$
  select distinct on (x.source) x.* from public.outreach_rules x where x.tenant_id = p_tenant order by x.source, x.active desc, x.paused_at desc nulls last, x.approved_at desc, x.id desc
$$;
revoke all on function app.outreach_current_rules(uuid) from public;

create function app.outreach_rules_count(p_tenant uuid) returns jsonb
language sql
stable
set search_path = ''
as $$
  select jsonb_build_object(
    'running', count(*) filter (where c.active), 'paused', count(*) filter (where not c.active),
    'running_call', count(*) filter (where c.active and c.channel <> 'whatsapp'), 'running_message', count(*) filter (where c.active and c.channel = 'whatsapp'),
    'paused_owner', count(*) filter (where c.paused_reason = 'owner'), 'paused_staff', count(*) filter (where c.paused_reason = 'staff'),
    'paused_limit', count(*) filter (where c.paused_reason in ('cap_calls', 'cap_minutes')), 'paused_plan', count(*) filter (where c.paused_reason = 'billing'))
  from app.outreach_current_rules(p_tenant) c
$$;
revoke all on function app.outreach_rules_count(uuid) from public;

create function public.outreach_rules_counts(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_tenant_member(p_tenant_id) then
    perform app.outreach_error('deny');
  end if;
  return app.outreach_rules_count(p_tenant_id);
end;
$$;
revoke all on function public.outreach_rules_counts(uuid) from public, anon;
grant execute on function public.outreach_rules_counts(uuid) to authenticated;
comment on function public.outreach_rules_counts(uuid) is 'How many standing rules run and how many are paused, one per lead source, for every member: numbers only (no source, question or text).';

create function public.outreach_rules_switch(p_tenant_id uuid, p_on boolean) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_now     timestamptz := app.outbox_now();
  v_changed integer;
begin
  if auth.uid() is null or p_tenant_id is null or p_on is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.outreach_error('deny');
  end if;
  perform pg_advisory_xact_lock(hashtextextended('outreach_rule:' || p_tenant_id::text, 0));   -- the same lock as outreach_rule_save
  if p_on then
    -- leads that came while it was paused are not called afterwards (as outreach_rule_state: last_scan_at is now)
    update public.outreach_rules r set active = true, paused_reason = null, paused_at = null, last_scan_at = v_now
     where r.tenant_id = p_tenant_id and not r.active and r.paused_reason in ('owner', 'staff')
       and r.id in (select c.id from app.outreach_current_rules(p_tenant_id) c);
  else
    update public.outreach_rules r set active = false, paused_reason = 'owner', paused_at = case when r.active then v_now else r.paused_at end
     where r.tenant_id = p_tenant_id and (r.active or r.paused_reason = 'cap_calls');
  end if;
  get diagnostics v_changed = row_count;
  return app.outreach_rules_count(p_tenant_id) || jsonb_build_object('changed', v_changed);
exception when unique_violation then
  perform app.outreach_error('state');   -- a rule of the same source was started at this moment: nothing was written
  return null;
end;
$$;
revoke all on function public.outreach_rules_switch(uuid, boolean) from public, anon;
grant execute on function public.outreach_rules_switch(uuid, boolean) to authenticated;
comment on function public.outreach_rules_switch(uuid, boolean) is 'The switch of the speed-to-lead job: pauses every rule that is on (and one that waits for tomorrow), or starts the newest rule of each source (never an older one it replaced), all or nothing.';
