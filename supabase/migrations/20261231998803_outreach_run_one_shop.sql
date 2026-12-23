-- One shop's problem never stops the calls of the others (23 Dec 2026).
--   Fault: every minute public.scheduler_outreach_run lifts the rules and lists that yesterday's daily limit paused, for ALL shops in one statement. A shop with a rule A paused by the limit and an active rule B for the same
--   enquiry source (only one may be ON: outreach_rules_one_active_per_source) made that statement fail (23505), and with it the whole pass: no shop was called, on every pass, until somebody repaired the row.
--   * Lifting is one rule at a time. Only the CURRENT rule of its source is lifted (app.outreach_current_rules: the one that is on, else the one that was on last), so a rule that was replaced stays paused and never starts
--     again with its old questions. A clash with a change made at the same moment leaves the rule paused.
--   * Lists are lifted one at a time, and the people who wait for minutes one shop at a time.
--   * One person's step that fails is undone, counted, and tried again after 10 minutes (as long as a claimed call); the others go on.
--   * The answer has two more fields: `failed` (how many of these failed) and `failed_codes` (the database's error codes; no name, number, id or text).
--   Consent, calling hours, the day's limit, the minutes, STOP and the weekly limit are the same lines as before.
--   * public.outreach_caps_set: raising the limit of a rule that was replaced is SM811 (409), not a raw error, and does not start the old rule. It takes the same lock as approving and switching.
-- The two functions are patched where they stand (they were patched before); a patch that no longer fits stops the migration. No row changes when it runs.
-- Way back: run the two definitions from 20261231975000 with the patch of 20261231983400, and from 20261206090000.

do $patch$
declare
  v_def text := pg_get_functiondef('public.scheduler_outreach_run(integer)'::regprocedure);
  v_from text[] := array[
$q$  v_tstatus text;
begin
$q$,
$q$  update public.outreach_batches set status = 'running', paused_reason = null, paused_at = null where status = 'paused' and paused_reason = 'cap_calls' and paused_at < v_today0;
  update public.outreach_rules set active = true, paused_reason = null, paused_at = null where not active and paused_reason = 'cap_calls' and paused_at < v_today0;
  update public.outreach_items q set status = 'waiting' where q.status = 'waiting_for_minutes' and not app.billing_stopped(q.tenant_id, 'call_minutes');
$q$,
$q$ for update skip locked loop
    o := app.outreach_owner(i);
$q$,
$q$  end loop;
  return jsonb_build_object('calls', v_work, 'whatsapp', v_sent, 'paused', v_paused);
$q$];
  v_to text[] := array[
$q$  v_tstatus text;
  v_row     record;
  v_before  integer;
  v_failed  integer := 0;
  v_codes   text[] := '{}';
begin
$q$,
$q$  -- one at a time, each in its own block: one shop's row never stops the others
  for v_row in select b.id from public.outreach_batches b where b.status = 'paused' and b.paused_reason = 'cap_calls' and b.paused_at < v_today0 order by b.id loop
    begin
      update public.outreach_batches set status = 'running', paused_reason = null, paused_at = null where id = v_row.id and status = 'paused' and paused_reason = 'cap_calls' and paused_at < v_today0;
    exception when others then
      v_failed := v_failed + 1; v_codes := v_codes || sqlstate::text;
    end;
  end loop;
  for v_row in select r.id, r.tenant_id from public.outreach_rules r where not r.active and r.paused_reason = 'cap_calls' and r.paused_at < v_today0 order by r.id loop
    begin
      -- only the current rule of its source: a rule that was replaced (another one is on, or was on after it) stays paused
      update public.outreach_rules set active = true, paused_reason = null, paused_at = null
       where id = v_row.id and not active and paused_reason = 'cap_calls' and paused_at < v_today0
         and exists (select 1 from app.outreach_current_rules(v_row.tenant_id) x where x.id = v_row.id);
    exception
      when unique_violation then
        null;   -- another rule of this source started at this moment: that one is the current one
      when others then
        v_failed := v_failed + 1; v_codes := v_codes || sqlstate::text;
    end;
  end loop;
  for v_row in select distinct q.tenant_id from public.outreach_items q where q.status = 'waiting_for_minutes' loop
    begin
      if not app.billing_stopped(v_row.tenant_id, 'call_minutes') then
        update public.outreach_items set status = 'waiting' where tenant_id = v_row.tenant_id and status = 'waiting_for_minutes';
      end if;
    exception when others then
      v_failed := v_failed + 1; v_codes := v_codes || sqlstate::text;
    end;
  end loop;
$q$,
$q$ for update skip locked loop
    v_before := v_sent;
    begin   -- one person's step: an error in it is undone, counted and tried again later; the others go on
    o := app.outreach_owner(i);
$q$,
$q$    exception when others then
      v_sent := v_before;
      v_failed := v_failed + 1; v_codes := v_codes || sqlstate::text;
      begin   -- not first in the queue again on the next pass
        update public.outreach_items set next_at = v_now + interval '10 minutes' where id = i.id;
      exception when others then
        null;
      end;
    end;
  end loop;
  return jsonb_build_object('calls', v_work, 'whatsapp', v_sent, 'paused', v_paused, 'failed', v_failed, 'failed_codes', (select coalesce(jsonb_agg(distinct x), '[]'::jsonb) from unnest(v_codes) x));
$q$];
begin
  for n in 1 .. array_length(v_from, 1) loop
    if (length(v_def) - length(replace(v_def, v_from[n], ''))) <> length(v_from[n]) then
      raise exception 'scheduler_outreach_run has changed: part % of the one-shop patch no longer fits', n;
    end if;
    v_def := replace(v_def, v_from[n], v_to[n]);
  end loop;
  execute v_def;
end;
$patch$;

do $patch$
declare
  v_def text := pg_get_functiondef('public.outreach_caps_set(uuid,text,uuid,integer,integer)'::regprocedure);
  v_from text[] := array[
$q$  update public.outreach_rules set max_calls_per_day = p_max_calls_per_day,$q$,
$q$   where tenant_id = p_tenant_id and id = p_id returning * into r;
  if not found then
    perform app.outreach_error('reference');
  end if;
$q$];
  v_to text[] := array[
$q$  perform pg_advisory_xact_lock(hashtextextended('outreach_rule:' || p_tenant_id::text, 0));
  -- a new limit starts a rule that a limit stopped; a rule that was replaced does not start again (the current rule of its source is another one)
  if exists (select 1 from public.outreach_rules x where x.tenant_id = p_tenant_id and x.id = p_id and not x.active and x.paused_reason in ('cap_calls', 'cap_minutes'))
     and not exists (select 1 from app.outreach_current_rules(p_tenant_id) x where x.id = p_id) then
    perform app.outreach_error('state');
  end if;
  begin
  update public.outreach_rules set max_calls_per_day = p_max_calls_per_day,$q$,
$q$   where tenant_id = p_tenant_id and id = p_id returning * into r;
  if not found then
    perform app.outreach_error('reference');
  end if;
  exception when unique_violation then
    perform app.outreach_error('state');
  end;
$q$];
begin
  for n in 1 .. array_length(v_from, 1) loop
    if (length(v_def) - length(replace(v_def, v_from[n], ''))) <> length(v_from[n]) then
      raise exception 'outreach_caps_set has changed: part % of the one-shop patch no longer fits', n;
    end if;
    v_def := replace(v_def, v_from[n], v_to[n]);
  end loop;
  execute v_def;
end;
$patch$;
