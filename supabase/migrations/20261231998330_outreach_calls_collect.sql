-- 16 Dec 2026 (review of the speed-to-lead dialer, blockers B1 and B2 and I1 to I5): a call placed for a speed-to-lead item is no longer waited for by the worker (a call can last minutes; the worker job has a short
-- task timeout, so it died mid-call, lost the result, and the item was dialled AGAIN 10 minutes later). The API places the call and answers at once; the call's row now carries the item; this migration lets the database
-- write the item's result from the row when the call has ended.
--   * phone_calls.outreach_collected_at: when the item's result was written from this row (null until then).
--   * public.phone_call_begin gains `p_outreach_item_id` (only the scheduler account may set it): the row is tied to its item, so the plan minutes are metered once (the allowance trigger skips rows that
--     belong to an item: the item's own result bills them) and the sweep finds it. The old ten-argument signature is dropped; callers by name are unchanged.
--   * app.phone_calls_guard lets the sweep's mark `outreach_collected_at` change on a finished call (nothing else).
--   * public.scheduler_outreach_call_open(item): true when the item has a call that is not refused and not yet collected (never a second call for it).
--   * public.scheduler_outreach_collect(limit): the worker's sweep. For every ended outbound call of an item that has not been collected: maps the row to the item's result exactly like the old blocking dialer did
--     (no_answer, busy, voicemail, connected with the outcome the call recorded, failed); a TRANSIENT refusal (staff pause, daily cap, OUTBOUND_REAL off, outside the window, billing, telephony off, live not
--     confirmed, too many calls, weekly limit, workspace paused) is NOT the lead's fault: no attempt is burned, the item's 10-minute claim lapses and it is tried again; other refusals count as a failed attempt as
--     before. If the database rejects the full outcome (a captured key or value it does not allow) the result is written once more without the outcome, so a call that happened is never redialled. A row still open after
--     45 minutes counts as failed.
-- Additive. Way back: drop the two functions and the column (and put the ten-argument phone_call_begin back from migration 987900).

alter table public.phone_calls add column outreach_collected_at timestamptz;
comment on column public.phone_calls.outreach_collected_at is 'SAFE: a timestamp: when the speed-to-lead item''s result was written from this call row.';
create index phone_calls_outreach_open_idx on public.phone_calls (outreach_item_id) where outreach_item_id is not null and outreach_collected_at is null;

do $patch$
declare
  v_old  constant text := 'public.phone_call_begin(uuid,text,text,boolean,uuid,text,text,uuid,boolean,text)';
  v_def  text;
  v_new  text;
  v_sig  constant text := 'p_refuse_reason text DEFAULT NULL::text';
  v_cols constant text := 'ai_disclosed, created_by, ended_at)';
  v_vals constant text := 'case when p_refuse_reason is null then null else app.outbox_now() end)';
  v_ins  constant text := E'  begin\n    insert into public.phone_calls (';
begin
  if to_regprocedure('public.phone_call_begin(uuid,text,text,boolean,uuid,text,text,uuid,boolean,text,uuid)') is not null then
    return;   -- already patched
  end if;
  v_def := pg_get_functiondef(v_old::regprocedure);
  if (length(v_def) - length(replace(v_def, v_sig, ''))) / length(v_sig) <> 1
     or (length(v_def) - length(replace(v_def, v_cols, ''))) / length(v_cols) <> 1
     or (length(v_def) - length(replace(v_def, v_vals, ''))) / length(v_vals) <> 1
     or (length(v_def) - length(replace(v_def, v_ins, ''))) / length(v_ins) <> 1 then
    raise exception 'outreach calls: public.phone_call_begin is not the function this migration expects';
  end if;
  v_new := replace(v_def, v_sig, v_sig || ', p_outreach_item_id uuid DEFAULT NULL::uuid');
  v_new := replace(v_new, v_cols, 'ai_disclosed, created_by, ended_at, outreach_item_id)');
  v_new := replace(v_new, v_vals, 'case when p_refuse_reason is null then null else app.outbox_now() end, p_outreach_item_id)');
  v_new := replace(v_new, v_ins, E'  if p_outreach_item_id is not null and not app.is_scheduler() then\n    perform app.phone_error(''deny'');   -- only the scheduler account (the API acting for the worker) ties a call to a speed-to-lead item\n  end if;\n' || v_ins);
  execute v_new;
  drop function public.phone_call_begin(uuid, text, text, boolean, uuid, text, text, uuid, boolean, text);
  revoke all on function public.phone_call_begin(uuid, text, text, boolean, uuid, text, text, uuid, boolean, text, uuid) from public, anon;
  grant execute on function public.phone_call_begin(uuid, text, text, boolean, uuid, text, text, uuid, boolean, text, uuid) to authenticated;
end
$patch$;

-- a finished call never changes (app.phone_calls_guard), except a short list of marks: the sweep's own mark joins it
do $guard$
declare
  v_def  text := pg_get_functiondef('app.phone_calls_guard()'::regprocedure);
  v_old  constant text := 'v_fixed text[] := array[''updated_at'',';
begin
  if position('outreach_collected_at' in v_def) > 0 then
    return;
  end if;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'outreach calls: app.phone_calls_guard is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, 'v_fixed text[] := array[''outreach_collected_at'', ''updated_at'',');
end
$guard$;

create function public.scheduler_outreach_call_open(p_item_id uuid) returns boolean language plpgsql stable security definer set search_path = '' as
$$
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.outreach_error('deny');
  end if;
  return exists (select 1 from public.phone_calls c where c.outreach_item_id = p_item_id and c.direction = 'outbound' and c.state <> 'refused' and c.outreach_collected_at is null and c.created_at > now() - interval '3 days');
end $$;

create function public.scheduler_outreach_collect(p_limit integer default 20) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  r           public.phone_calls;
  v_res       text;
  v_out       jsonb;
  v_min       numeric;
  v_stop      boolean;
  v_n         integer := 0;
  v_skipped   integer := 0;
  v_transient constant text[] := array['telephony_off', 'live_not_confirmed', 'outbound_not_real', 'outbound_paused_by_staff', 'workspace_paused', 'billing_blocked', 'outside_window', 'outside_hours', 'holiday',
                                         'daily_cap', 'weekly_limit', 'minutes_cap', 'already_calling', 'too_many_calls'];
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.outreach_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 100 then
    perform app.outreach_error('invalid');
  end if;
  for r in
    select * from public.phone_calls c
     where c.direction = 'outbound' and c.outreach_item_id is not null and c.outreach_collected_at is null and c.created_at > now() - interval '3 days'
       and (c.state not in ('queued', 'ringing', 'in_progress') or c.created_at < now() - interval '45 minutes')
     order by c.created_at limit p_limit for update skip locked
  loop
    if r.state = 'refused' and r.refuse_reason = any (v_transient) then
      update public.phone_calls set outreach_collected_at = now() where id = r.id;   -- not the lead's fault: no attempt is burned; the claim lapses and the item is tried again
      v_skipped := v_skipped + 1;
      continue;
    end if;
    v_stop := false;
    v_out := null;
    v_min := round(coalesce(r.duration_s, 0) / 60.0, 1);
    if r.state in ('no_answer', 'busy') then
      v_res := r.state;
      v_min := 0;
    elsif r.state = 'voicemail' then
      v_res := 'voicemail';
    elsif r.state = 'completed' then
      v_res := 'connected';
      v_out := nullif(jsonb_strip_nulls(jsonb_build_object('outcome', r.outcome, 'category', r.category, 'captured', r.captured, 'callback_at', r.callback_at, 'qualification', r.qualification)), '{}'::jsonb);
      v_stop := r.category in ('do_not_call', 'wrong_number');
    else
      v_res := 'failed';   -- refused for a reason that is the item's own, failed, cancelled, or a row still open after 45 minutes
      v_min := 0;
    end if;
    begin
      perform public.outreach_item_result(r.tenant_id, r.outreach_item_id, v_res, v_out, least(v_min, 120), v_stop);
    exception when others then
      begin   -- the database did not accept the whole outcome: write the result without it, so a call that happened is never dialled again
        perform public.outreach_item_result(r.tenant_id, r.outreach_item_id, v_res, null, least(v_min, 120), v_stop);
      exception when others then
        null;   -- the item has moved on already (not waiting any more): the row is collected all the same
      end;
    end;
    update public.phone_calls set outreach_collected_at = now() where id = r.id;
    v_n := v_n + 1;
  end loop;
  return jsonb_build_object('collected', v_n, 'skipped', v_skipped);
end $$;

revoke all on function public.scheduler_outreach_call_open(uuid), public.scheduler_outreach_collect(integer) from public, anon;
grant execute on function public.scheduler_outreach_call_open(uuid), public.scheduler_outreach_collect(integer) to authenticated;
