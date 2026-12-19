-- Staff console P1, PR-10 "Platform settings in the console" (19 Dec 2026; reports/staff-console-p1p2-spec-19dec.md, PR-10). Until now these were SQL in the operator's terminal, with no staff identity
-- and no staff-log row. Each is the staff OWNER only, a typed word, a reason and the step-up (admin.second_confirm); each writes the same row as the operator's function and one staff-log row.
--   A. public.admin_terms_required_set(enabled, reason, confirm): the terms gate for a new workspace. Word TERMS. Same row as app.operator_set_terms_required.
--   B. public.admin_billing_switch_set(key, enabled, reason, confirm): billing_enforced or lapse_erasure. Word BILLING_ENFORCED or LAPSE_ERASURE. Same rows as app.operator_set_billing_enforced and
--      app.operator_set_lapse_erasure. Both stay OFF by the owner's settled decision: the tool exists, and changing either is the OWNER'S typed decision (money and data deletion).
--   C. public.admin_plan_allowance_set(plan, call_minutes, messages, reason, confirm): a plan's allowances in billing.plan_overrides. Word ALLOWANCE. Same row and bounds as app.operator_set_plan_allowance.
-- Prices stay view-only (the platform read). None of these is customer-visible (platform), so app.support_action_word is not changed.
-- Functions only; the operator functions stay for the terminal. Way back: drop the three functions; the staff log keeps its rows.

-- the staff log knows the three new actions
do $do$
declare v_def text; v_name text;
begin
  select c.conname, pg_get_constraintdef(c.oid) into strict v_name, v_def from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%analysis%';
  if position('terms_set' in v_def) > 0 then
    return;
  end if;
  execute format('alter table admin.audit drop constraint %I', v_name);
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''analysis''::text', '''analysis''::text, ''terms_set''::text, ''billing_switch_set''::text, ''allowance_set''::text');
end $do$;

-- A. ------------------------------------------------------------------------------------------------------------------------------
create function public.admin_terms_required_set(p_enabled boolean, p_reason_code text, p_reason_text text, p_confirm text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_text text;
begin
  v_staff := admin.staff_check(array['owner']);
  if p_enabled is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  perform admin.act_confirm(p_confirm, 'TERMS');
  perform admin.second_confirm();
  update public.platform_flags set enabled = p_enabled where key = 'terms_required_for_workspace';
  if not found then
    raise exception 'the terms switch is missing' using errcode = '23503';   -- never report success for a change that changed nothing
  end if;
  perform admin.log(v_staff.user_id, 'terms_set', null, null, p_reason_code,
                    left((case when p_enabled then 'Terms record required for a new workspace: ' else 'Terms record no longer required for a new workspace: ' end) || v_text, 300), 'business', 'terms', false);
  return jsonb_build_object('enabled', p_enabled);
end $$;

-- B. ------------------------------------------------------------------------------------------------------------------------------
create function public.admin_billing_switch_set(p_key text, p_enabled boolean, p_reason_code text, p_reason_text text, p_confirm text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_text text;
begin
  v_staff := admin.staff_check(array['owner']);
  if p_key is null or p_key not in ('billing_enforced', 'lapse_erasure') or p_enabled is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  perform admin.act_confirm(p_confirm, upper(p_key));
  perform admin.second_confirm();
  update public.platform_flags set enabled = p_enabled where key = p_key;
  if not found then
    raise exception 'the billing switch is missing' using errcode = '23503';
  end if;
  perform admin.log(v_staff.user_id, 'billing_switch_set', null, null, p_reason_code,
                    left(p_key || (case when p_enabled then ' on: ' else ' off: ' end) || v_text, 300), 'business', p_key, false);
  return jsonb_build_object('key', p_key, 'enabled', p_enabled);
end $$;
comment on function public.admin_billing_switch_set(text, boolean, text, text, text) is
  'The staff owner turns billing_enforced or lapse_erasure on or off (word BILLING_ENFORCED / LAPSE_ERASURE, a reason, the step-up, one staff-log row). Both are OFF by the owner''s settled decision: changing either is the OWNER''S typed decision (money and data deletion), never a routine staff action.';

-- C. ------------------------------------------------------------------------------------------------------------------------------
create function public.admin_plan_allowance_set(p_plan text, p_call_minutes integer, p_messages integer, p_reason_code text, p_reason_text text, p_confirm text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_text text; v_row billing.plan_overrides;
begin
  v_staff := admin.staff_check(array['owner']);
  -- the bounds of billing.plan_overrides itself (call_minutes 0 to 100,000; whatsapp_messages 0 to 1,000,000)
  if p_plan is null or p_plan !~ '^[a-z][a-z0-9_]{1,40}$' or p_call_minutes is null or p_call_minutes not between 0 and 100000 or p_messages is null or p_messages not between 0 and 1000000 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  perform admin.act_confirm(p_confirm, 'ALLOWANCE');
  perform admin.second_confirm();
  update billing.plan_overrides set call_minutes = p_call_minutes, whatsapp_messages = p_messages, updated_at = now() where plan_id = p_plan returning * into v_row;
  if not found then
    raise exception 'unknown plan' using errcode = '23503';
  end if;
  perform admin.log(v_staff.user_id, 'allowance_set', null, null, p_reason_code,
                    left(p_plan || ': ' || p_call_minutes || ' call minutes, ' || p_messages || ' messages: ' || v_text, 300), 'business', 'allowance:' || p_plan, false);
  return jsonb_build_object('plan', v_row.plan_id, 'call_minutes', v_row.call_minutes, 'messages', v_row.whatsapp_messages);
end $$;

revoke all on function public.admin_terms_required_set(boolean, text, text, text), public.admin_billing_switch_set(text, boolean, text, text, text),
                       public.admin_plan_allowance_set(text, integer, integer, text, text, text) from public, anon;
grant execute on function public.admin_terms_required_set(boolean, text, text, text), public.admin_billing_switch_set(text, boolean, text, text, text),
                          public.admin_plan_allowance_set(text, integer, integer, text, text, text) to authenticated;
