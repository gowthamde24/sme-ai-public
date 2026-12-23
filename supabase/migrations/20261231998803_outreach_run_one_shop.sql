-- One shop's problem never stops the calls of the others (23 Dec 2026).
--   Fault: every minute public.scheduler_outreach_run lifts the rules and lists that yesterday's daily limit paused, for ALL shops in one statement. A shop with a rule A paused by the limit and an active rule B for the same
--   enquiry source (only one may be ON: outreach_rules_one_active_per_source) made that statement fail (23505), and with it the whole pass: no shop was called, on every pass, until somebody repaired the row.
--   Second fault: the pass took the oldest due people of ALL shops (5 in production) and passed over those whose list or rule is paused, or whose shop is read-only, without moving them. Five such people filled every pass, and
--   nobody else was called.
--   * Only people of a running list or an active rule, in a shop that is not read-only, are chosen; a paused list's people keep their time and take no place. A shop outside its calling hours has its due calls moved to its next
--     opening before the choice, in the order they waited (500 a pass; whoever may not be called is closed at once, as before). The limit counts the calls and messages that go out, not the people looked at: whoever is passed over, moved, stopped or held (consent, STOP, no channel, weekly limit, minutes, the day's
--     limit, an error) takes no place either. At most 500 people are looked at in one pass, and at most 100 of one list or rule.
--     After 4 seconds the pass ends with what it has: the scheduler's statement limit (8 seconds) would undo all of it, every minute again.
--   * Turns: the first due person of every shop, then the second of every shop, and so on; oldest first inside a shop. Which shop comes first changes every pass, so more busy shops than places cannot keep one shop waiting for ever.
--     Two indexes make this cheap: only the first due people of each running list or rule are read, however many wait.
--   * Lifting is one rule at a time. Only the CURRENT rule of its source is lifted (app.outreach_current_rules: the one that is on, else the one that was on last). A rule that was replaced never starts again with its old
--     questions: it becomes the owner's pause (`owner`), so it no longer counts as waiting for tomorrow. A clash with a change made at the same moment leaves the rule paused.
--   * Lists are lifted one at a time, and the people who wait for minutes one shop at a time.
--   * One person's step that fails is undone, counted, and tried again after 10 minutes (as long as a claimed call); the others go on.
--   * The answer has two more fields: `failed` (how many of these failed) and `failed_codes` (the database's error codes; no name, number, id or text).
--   Consent, calling hours, the day's limit, the minutes, STOP and the weekly limit are the same lines as before.
--   * public.outreach_caps_set: raising the limit of a rule that was replaced is SM811 (409), not a raw error, and does not start the old rule. It takes the same lock as approving and switching.
-- The two functions are patched where they stand (they were patched before); a patch that no longer fits stops the migration. No row changes when it runs.
-- This migration uses app.outreach_current_rules of 20261231998801: to go back, undo THIS one first, then 998801.
-- Way back: run the two definitions from 20261231975000 with the patch of 20261231983400, and from 20261206090000; then drop index public.outreach_items_batch_next, public.outreach_items_rule_next.

create index outreach_items_batch_next on public.outreach_items (batch_id, next_at, id) where status = 'waiting' and batch_id is not null;
create index outreach_items_rule_next on public.outreach_items (rule_id, next_at, id) where status = 'waiting' and rule_id is not null;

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
$q$  for i in select * from public.outreach_items x where x.status = 'waiting' and x.next_at <= v_now order by x.next_at, x.id limit p_limit for update skip locked loop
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
  v_shops   uuid[] := '{}';
begin
$q$,
$q$  -- one at a time, each in its own block: one shop's row never stops the others
  for v_row in select b.id from public.outreach_batches b where b.status = 'paused' and b.paused_reason = 'cap_calls' and b.paused_at < v_today0 order by b.id for update skip locked loop
    begin
      update public.outreach_batches set status = 'running', paused_reason = null, paused_at = null where id = v_row.id and status = 'paused' and paused_reason = 'cap_calls' and paused_at < v_today0;
    exception when others then
      v_failed := v_failed + 1; v_codes := v_codes || sqlstate::text;
    end;
  end loop;
  for v_row in select r.id, r.tenant_id from public.outreach_rules r where not r.active and r.paused_reason = 'cap_calls' and r.paused_at < v_today0 order by r.id for update skip locked loop
    begin
      -- only the current rule of its source starts; a rule that was replaced (another one is on, or was on after it) is history: the owner's pause
      if exists (select 1 from app.outreach_current_rules(v_row.tenant_id) x where x.id = v_row.id) then
        update public.outreach_rules set active = true, paused_reason = null, paused_at = null where id = v_row.id and not active and paused_reason = 'cap_calls' and paused_at < v_today0;
      else
        update public.outreach_rules set paused_reason = 'owner' where id = v_row.id and not active and paused_reason = 'cap_calls' and paused_at < v_today0;
      end if;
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
        update public.outreach_items set status = 'waiting'
         where id in (select q.id from public.outreach_items q where q.tenant_id = v_row.tenant_id and q.status = 'waiting_for_minutes' for update skip locked) and status = 'waiting_for_minutes';
      end if;
    exception when others then
      v_failed := v_failed + 1; v_codes := v_codes || sqlstate::text;
    end;
  end loop;
  -- the shops with somebody due in a running list or an active rule. Not a read-only shop; and one outside its calling hours has its due calls moved to its next opening, so they take no place
  for v_row in
    select s.tenant_id from (
    select b.tenant_id from public.outreach_batches b where b.status = 'running' and exists (select 1 from public.outreach_items x where x.batch_id = b.id and x.status = 'waiting' and x.next_at <= v_now)
    union
    select r.tenant_id from public.outreach_rules r where r.active and exists (select 1 from public.outreach_items x where x.rule_id = r.id and x.status = 'waiting' and x.next_at <= v_now)) s
     order by md5(s.tenant_id::text || v_now::text)   -- another order every pass: when the time below runs out, it is not always the same shops that wait
  loop
    exit when clock_timestamp() > statement_timestamp() + interval '4 seconds';   -- the scheduler's statements end at 8 seconds and would take the whole pass with them
    begin
      continue when app.billing_read_only(v_row.tenant_id);
      if not app.outreach_in_hours(v_row.tenant_id, v_now) then
        -- in the order they waited (a millisecond apart), 500 at a time (the loop below moves the rest). Somebody who may not be called (STOP, no consent, no number) is left for the loop, which closes them at once
        update public.outreach_items t set next_at = (select app.outreach_slot(v_row.tenant_id, v_now)) + (y.place - 1) * interval '1 millisecond'
          from (select w.id, row_number() over (order by w.next_at, w.id) as place
                  from (select x.id, x.next_at from public.outreach_items x
                       where x.tenant_id = v_row.tenant_id and x.status = 'waiting' and x.next_action = 'call' and x.next_at <= v_now
                         and (exists (select 1 from public.outreach_batches b where b.id = x.batch_id and b.status = 'running') or exists (select 1 from public.outreach_rules r where r.id = x.rule_id and r.active))
                         and exists (select 1 from public.contacts ct where ct.tenant_id = x.tenant_id and ct.id = x.contact_id and app.outreach_skip(ct, 'call') is null)
                       order by x.next_at, x.id limit 500 for update skip locked) w) y
         where t.id = y.id and t.status = 'waiting';
      end if;
      v_shops := v_shops || v_row.tenant_id;
    exception when others then
      v_failed := v_failed + 1; v_codes := v_codes || sqlstate::text;
    end;
  end loop;
$q$,
$q$  for i in
    select x.* from public.outreach_items x
      join (select d.id, row_number() over (partition by d.tenant_id order by d.next_at, d.id) as turn
              from (select n.id, n.tenant_id, n.next_at from public.outreach_batches b
                      cross join lateral (select q.id, q.tenant_id, q.next_at from public.outreach_items q where q.batch_id = b.id and q.status = 'waiting' and q.next_at <= v_now order by q.next_at, q.id limit greatest(p_limit, 100)) n
                     where b.status = 'running' and b.tenant_id = any (v_shops)
                    union all
                    select n.id, n.tenant_id, n.next_at from public.outreach_rules r
                      cross join lateral (select q.id, q.tenant_id, q.next_at from public.outreach_items q where q.rule_id = r.id and q.status = 'waiting' and q.next_at <= v_now order by q.next_at, q.id limit greatest(p_limit, 100)) n
                     where r.active and r.tenant_id = any (v_shops)) d) t on t.id = x.id
     where x.status = 'waiting' and x.next_at <= v_now
     order by t.turn, md5(x.tenant_id::text || v_now::text), x.id limit 500 for update of x skip locked
  loop
    exit when jsonb_array_length(v_work) + v_sent >= p_limit;   -- the places are for what goes out, not for who is looked at
    exit when clock_timestamp() > statement_timestamp() + interval '4 seconds';   -- what was done so far is kept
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
