-- 16 Dec 2026 (owner rule: customers and the platform are handled in the console, never in the terminal): the staff console reads the provider side of numbers and channels and sets a provider's expiry date.
-- Before this, the expiry date (the shop's number and its VoiceLink client end on 31 Dec 2026) could only be entered with a SQL statement.
--   * public.admin_telephony_stock_db(): owner, support, finance: the free channels the worker last saw (ops.channel_stock) and the provider balance the worker last recorded (ops.plivo_balance_checks). Read only.
--   * public.admin_provider_expiries_list(): the same three roles: every expiry date with its id and the days left (India date).
--   * public.admin_provider_expiry_set(provider, kind, label, date, reason) and public.admin_provider_expiry_remove(id, reason): the OWNER only; a reason in words; each is one row in the staff log (actions expiry_set and
--     expiry_remove). They wrap app.operator_provider_expiry_set / _remove of 998180.
-- The stock for sale at VoiceLink and its live wallet are read by the API with its own VoiceLink login (nothing of them is stored). Additive. Way back: drop the four functions (the audit words stay, harmless).

do $do$
declare v_def text; v_name text;
begin
  select c.conname, pg_get_constraintdef(c.oid) into strict v_name, v_def from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%analysis%';
  if position('expiry_set' in v_def) > 0 then
    return;
  end if;
  execute format('alter table admin.audit drop constraint %I', v_name);
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''analysis''::text', '''analysis''::text, ''expiry_set''::text, ''expiry_remove''::text');
end $do$;

create function public.admin_telephony_stock_db() returns jsonb language plpgsql stable security definer set search_path = '' as
$$
begin
  perform admin.staff_check(array['owner', 'support', 'finance']);
  return jsonb_build_object(
    'free_channels', (select s.free_channels from ops.channel_stock s),
    'channels_seen_at', (select s.seen_at from ops.channel_stock s),
    'wallet_inr', (select c.balance_inr from ops.plivo_balance_checks c where c.balance_inr is not null order by c.day desc limit 1),
    'wallet_seen_at', (select c.checked_at from ops.plivo_balance_checks c where c.balance_inr is not null order by c.day desc limit 1));
end $$;

create function public.admin_provider_expiries_list() returns jsonb language plpgsql stable security definer set search_path = '' as
$$
declare v_today date := (now() at time zone 'Asia/Kolkata')::date;
begin
  perform admin.staff_check(array['owner', 'support', 'finance']);
  return jsonb_build_object('items', coalesce((
    select jsonb_agg(jsonb_build_object('id', e.id, 'provider', e.provider, 'kind', e.kind, 'label', e.label, 'expires_on', e.expires_on, 'days_left', e.expires_on - v_today,
                                        'state', case when e.expires_on < v_today then 'past' when e.expires_on - v_today <= 7 then 'soon' when e.expires_on - v_today <= 14 then 'warn' else 'ok' end)
                     order by e.expires_on, e.label) from ops.provider_expiries e), '[]'::jsonb));
end $$;

create function public.admin_provider_expiry_set(p_provider text, p_kind text, p_label text, p_expires_on date, p_reason_text text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_reason text; v_id uuid; v_today date := (now() at time zone 'Asia/Kolkata')::date;
begin
  v_staff := admin.staff_check(array['owner']);
  if p_provider is null or p_kind is null or p_label is null or btrim(p_label) = '' or p_expires_on is null
     or p_provider not in ('voicelink', 'exotel', 'plivo', 'other') or p_kind not in ('did', 'client', 'channel', 'other')
     or char_length(btrim(p_label)) > 80 or btrim(p_label) ~ '[<>]'
     or p_expires_on < v_today - 365 or p_expires_on > v_today + 3650 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_reason := admin.act_reason('other', p_reason_text);
  v_id := app.operator_provider_expiry_set(p_provider, p_kind, btrim(p_label), p_expires_on);
  perform admin.log(v_staff.user_id, 'expiry_set', null, null, 'other', v_reason, 'business', v_id::text, false);
  return jsonb_build_object('id', v_id, 'provider', p_provider, 'kind', p_kind, 'label', btrim(p_label), 'expires_on', p_expires_on, 'days_left', p_expires_on - v_today);
end $$;

create function public.admin_provider_expiry_remove(p_id uuid, p_reason_text text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_reason text; v_row ops.provider_expiries;
begin
  v_staff := admin.staff_check(array['owner']);
  if p_id is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_reason := admin.act_reason('other', p_reason_text);
  select * into v_row from ops.provider_expiries e where e.id = p_id;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  perform app.operator_provider_expiry_remove(v_row.provider, v_row.kind, v_row.label);
  perform admin.log(v_staff.user_id, 'expiry_remove', null, null, 'other', v_reason, 'business', p_id::text, false);
  return jsonb_build_object('removed', true);
end $$;

revoke all on function public.admin_telephony_stock_db(), public.admin_provider_expiries_list(), public.admin_provider_expiry_set(text, text, text, date, text), public.admin_provider_expiry_remove(uuid, text) from public, anon;
grant execute on function public.admin_telephony_stock_db(), public.admin_provider_expiries_list(), public.admin_provider_expiry_set(text, text, text, date, text), public.admin_provider_expiry_remove(uuid, text) to authenticated;
