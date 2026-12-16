-- 16 Dec 2026 (owner: customers and launch settings are handled in the staff console, never in a terminal; planner's console audit): the sign-up settings that were SQL or operator functions get a change function for the staff console.
-- READING needs nothing new: public.admin_launch_status() already answers phone_required, free_start_paise, email_only_paise, free_start_daily_cap, email_only_daily_cap and free_starts_today.
--   * public.admin_launch_settings_set(changes, confirm, reason)   OWNER only: changes ONE OR MORE of phone_required, free_start_paise (pricing.settings), email_only_paise, free_start_daily_cap (= signup.settings.trial_daily_cap) and
--                                                                   email_only_daily_cap; the typed word LAUNCH-SETTINGS, a reason in words, the same step-up as the other owner actions (admin.second_confirm: a code only when the owner's
--                                                                   staff setting asks for it), every value range-checked like the tables' own CHECKs, ONE audit row (launch_settings_set) naming each setting with its old and new value.
--                                                                   `open` (the LAUNCH button's) and the policy versions are refused here.
-- Additive: one function and one audit word. Way back: drop the function (the settings stay as they were left).

do $do$
declare v_def text; v_name text;
begin
  select c.conname, pg_get_constraintdef(c.oid) into strict v_name, v_def from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%analysis%';
  if position('launch_settings_set' in v_def) > 0 then
    return;
  end if;
  execute format('alter table admin.audit drop constraint %I', v_name);
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''analysis''::text', '''analysis''::text, ''launch_settings_set''::text');
end $do$;

create function public.admin_launch_settings_set(p_changes jsonb, p_confirm text, p_reason_text text) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_text  text;
  s       signup.settings;
  v_free  bigint;
  n_s     signup.settings;
  n_free  bigint;
  k       text;
  v       jsonb;
  v_note  text := '';
  v_max   integer;
  v_keys  text[] := '{}';
begin
  v_staff := admin.staff_check(array['owner']);
  if p_changes is null or jsonb_typeof(p_changes) <> 'object' or p_changes = '{}'::jsonb then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason('other', p_reason_text);
  perform admin.act_confirm(p_confirm, 'LAUNCH-SETTINGS');
  perform admin.second_confirm();
  select * into s from signup.settings for update;
  select p.free_start_paise into v_free from pricing.settings p for update;
  n_s := s;
  n_free := v_free;
  for k, v in select e.key, e.value from jsonb_each(p_changes) e order by e.key loop
    if k = 'phone_required' then
      if jsonb_typeof(v) <> 'boolean' then raise exception 'invalid input' using errcode = '22023'; end if;
      n_s.phone_required := (v #>> '{}')::boolean;
      v_note := v_note || k || ' ' || s.phone_required::text || '>' || n_s.phone_required::text || '; ';
    elsif k in ('free_start_daily_cap', 'email_only_paise', 'email_only_daily_cap') then
      -- business limits (16 Dec 2026, review): a typo must not be able to give away a fortune: an e-mail-only start up to Rs 500, daily caps up to 5,000
      v_max := case when k = 'email_only_paise' then 50000 else 5000 end;
      if jsonb_typeof(v) <> 'number' or (v #>> '{}') !~ '^[0-9]{1,6}$' or (v #>> '{}')::int > v_max then raise exception 'invalid input' using errcode = '22023'; end if;
      if k = 'free_start_daily_cap' then n_s.trial_daily_cap := (v #>> '{}')::int; v_note := v_note || k || ' ' || s.trial_daily_cap || '>' || n_s.trial_daily_cap || '; ';
      elsif k = 'email_only_paise' then n_s.email_only_paise := (v #>> '{}')::int; v_note := v_note || k || ' ' || s.email_only_paise || '>' || n_s.email_only_paise || '; ';
      else n_s.email_only_daily_cap := (v #>> '{}')::int; v_note := v_note || k || ' ' || s.email_only_daily_cap || '>' || n_s.email_only_daily_cap || '; '; end if;
    elsif k = 'free_start_paise' then
      if jsonb_typeof(v) <> 'number' or (v #>> '{}') !~ '^[0-9]{1,9}$' or (v #>> '{}')::bigint > 50000 then raise exception 'invalid input' using errcode = '22023'; end if;
      n_free := (v #>> '{}')::bigint;
      v_note := v_note || k || ' ' || v_free || '>' || n_free || '; ';
    else
      raise exception 'invalid input' using errcode = '22023';   -- includes `open` (the LAUNCH button is the only way to open or close sign-up) and the policy versions
    end if;
    v_keys := v_keys || k;
  end loop;
  update signup.settings set phone_required = n_s.phone_required, trial_daily_cap = n_s.trial_daily_cap, email_only_paise = n_s.email_only_paise, email_only_daily_cap = n_s.email_only_daily_cap, updated_at = now();
  update pricing.settings set free_start_paise = n_free;
  perform admin.log(v_staff.user_id, 'launch_settings_set', null, null, 'other', left(btrim(v_note) || ' | ' || v_text, 300), 'business', 'launch_settings', false);
  return jsonb_build_object(
    'phone_required', n_s.phone_required, 'free_start_paise', n_free, 'email_only_paise', n_s.email_only_paise,
    'free_start_daily_cap', n_s.trial_daily_cap, 'email_only_daily_cap', n_s.email_only_daily_cap,
    'free_starts_today', (select count(*) from pricing.free_starts f where f.granted_at >= date_trunc('day', now())),
    'changed', to_jsonb(v_keys));
end $$;

revoke all on function public.admin_launch_settings_set(jsonb, text, text) from public, anon;
grant execute on function public.admin_launch_settings_set(jsonb, text, text) to authenticated;
