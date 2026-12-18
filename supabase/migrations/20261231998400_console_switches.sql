-- Staff console P0 switches (18 Dec 2026; reports/staff-console-p0-spec-18dec.md, PR-2). Until now these were SQL in the operator's terminal, with no staff identity and no staff-log row.
--   A. public.admin_picker_set(enabled, daily_cap, reason, confirm): the number picker and its daily cap. Staff owner, the word PICKER, a fresh code. Same row as app.operator_set_number_picker.
--   B. public.admin_outbox_set(enabled, reason, confirm): stop or restart ALL WhatsApp sending. Staff owner, the word WHATSAPP-OFF or WHATSAPP-ON, a fresh code. Same row as app.operator_set_outbox.
--   C. public.admin_outbound_pause(paused, reason, confirm): the outbound pause now checks the typed word PAUSE or RESUME in the database too (S14).
--      The two-argument version stays for the API that runs today and goes in the next release's migration (a migration must never break the running API).
-- Functions only; the two operator functions stay for the terminal. Way back: drop the three new functions; the staff log keeps its rows.

-- the staff log knows the two new actions
do $do$
declare v_def text; v_name text;
begin
  select c.conname, pg_get_constraintdef(c.oid) into strict v_name, v_def from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%analysis%';
  if position('picker_set' in v_def) > 0 then
    return;
  end if;
  execute format('alter table admin.audit drop constraint %I', v_name);
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''analysis''::text', '''analysis''::text, ''picker_set''::text, ''outbox_set''::text');
end $do$;

-- A. ------------------------------------------------------------------------------------------------------------------------------
create function public.admin_picker_set(p_enabled boolean, p_daily_cap integer, p_reason_code text, p_reason_text text, p_confirm text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_text  text;
  v_day   timestamptz := date_trunc('day', now() at time zone 'Asia/Kolkata') at time zone 'Asia/Kolkata';
begin
  v_staff := admin.staff_check(array['owner']);
  if p_enabled is null or p_daily_cap is null or p_daily_cap not between 1 and 50 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  perform admin.act_confirm(p_confirm, 'PICKER');
  perform admin.second_confirm();
  update ops.picker_settings set enabled = p_enabled, daily_cap = p_daily_cap, updated_at = now();
  if not found then
    raise exception 'the picker settings row is missing' using errcode = '23503';   -- never report success for a change that changed nothing
  end if;
  perform admin.log(v_staff.user_id, 'picker_set', null, null, p_reason_code, (case when p_enabled then 'On' else 'Off' end) || ', cap ' || p_daily_cap || ': ' || v_text, 'business', 'picker', false);
  return (select jsonb_build_object('enabled', p.enabled, 'daily_cap', p.daily_cap,
                                    'today', (select count(*) from ops.number_purchases x where x.state not in ('failed', 'released') and x.created_at >= v_day))
            from ops.picker_settings p);
end $$;

-- B. ------------------------------------------------------------------------------------------------------------------------------
create function public.admin_outbox_set(p_enabled boolean, p_reason_code text, p_reason_text text, p_confirm text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_text text;
begin
  v_staff := admin.staff_check(array['owner']);
  if p_enabled is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  perform admin.act_confirm(p_confirm, case when p_enabled then 'WHATSAPP-ON' else 'WHATSAPP-OFF' end);
  perform admin.second_confirm();
  update public.platform_flags set enabled = p_enabled where key = 'outbox_enabled';
  if not found then
    raise exception 'the outbox switch is missing' using errcode = '23503';
  end if;
  perform admin.log(v_staff.user_id, 'outbox_set', null, null, p_reason_code, (case when p_enabled then 'WhatsApp sending on: ' else 'WhatsApp sending stopped: ' end) || v_text, 'business', 'outbox', false);
  return jsonb_build_object('enabled', p_enabled);
end $$;

-- C. ------------------------------------------------------------------------------------------------------------------------------
create function public.admin_outbound_pause(p_paused boolean, p_reason text, p_confirm text) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_text  text := nullif(btrim(coalesce(p_reason, '')), '');
begin
  v_staff := admin.staff_check(array['owner']);
  if p_paused is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  if v_text is null or char_length(v_text) not between 3 and 300 or not app.text_is_clean(v_text) then
    raise exception 'a reason is required' using errcode = 'SM946';
  end if;
  perform admin.act_confirm(p_confirm, case when p_paused then 'PAUSE' else 'RESUME' end);
  update ops.outbound_controls set paused = p_paused, paused_reason = case when p_paused then v_text else null end, paused_by = case when p_paused then v_staff.user_id else null end,
         paused_at = case when p_paused then now() else null end, updated_at = now();
  if not found then
    raise exception 'the outbound controls row is missing' using errcode = '23503';
  end if;
  perform admin.log(v_staff.user_id, 'outbound_pause', null, null, 'other', (case when p_paused then 'Paused: ' else 'Resumed: ' end) || v_text, 'business', 'outbound', false);
  return jsonb_build_object('paused', p_paused);
end $$;

revoke all on function public.admin_picker_set(boolean, integer, text, text, text), public.admin_outbox_set(boolean, text, text, text), public.admin_outbound_pause(boolean, text, text) from public, anon;
grant execute on function public.admin_picker_set(boolean, integer, text, text, text), public.admin_outbox_set(boolean, text, text, text), public.admin_outbound_pause(boolean, text, text) to authenticated;
