-- Staff console P1, PR-12 "Numbers" (19 Dec 2026; reports/staff-console-p1p2-spec-19dec.md, PR-12).
--   A. "Tell them now": staff confirm that mobile numbers are for sale again; the VoiceLink stock check of the worker's poll is skipped.
--      * public.admin_stock_alert_owners(tenant): owner or support. ONLY for a business whose stock alert is on: its name and its Owners' confirmed sign-in addresses (the shape the worker's
--        scheduler_number_stock_alerts_due gives one item). One staff `read` row (not shown to the shop). Changes nothing.
--      * public.admin_stock_alert_told(tenant, reason): owner or support, a reason. Turns the tick off and stamps told_at exactly as the worker's scheduler_number_stock_alert_done does; one
--        staff-log row the shop sees (`stock_told`). The API calls it ONLY after every e-mail of that business went (and sends nothing at all unless STAFF_STOCK_TELL_SEND is on).
--      * public.admin_stock_waiting(): owner, support or finance (the platform Numbers page; no business grant). WHICH businesses wait for mobile numbers: {items: [{tenant_id, business_name,
--        asked_at}]}, newest asked first, at most 100. Never an e-mail address or a phone number; no log row (a polling page, like the platform settings read).
--   B. public.admin_number_release(tenant, number, reason, confirm, force_word, dry_run): owner, confirm = the number's last 4 digits, a fresh code, a reason of 20 characters or more.
--      Only a number of THIS business that we bought and attached (ops.number_purchases state `attached`) and that still has its line row. Refused (22023, closed reason `recent_calls`) when the
--      line had a call in the last 14 days, unless force_word = RELEASE-ACTIVE. With dry_run every check runs and nothing is written: the API asks first, then calls VoiceLink's release_did,
--      and only when VoiceLink released it calls again without dry_run, which closes the line (phone_numbers.inbound_on = false), holds the rent (pricing.number_rent status `held`, held_at,
--      and renew = false so the rent pass never charges it again; a row is made held when the number had none), marks the purchase `released` (reason `staff_released`), writes the shop's
--      audit_events `number.released`, and one staff-log row the shop sees (`number_release`).
--      NO REFUND: rent simply stops at release (the spec's default). The refund policy for a staff release is the owner's decision (an OWNER LINE); nothing here moves money.
-- Way back: drop the four functions; put back app.support_action_word of 20261231998390. Rows already written stay.

-- the staff log knows the two new actions
do $do$
declare v_def text; v_name text;
begin
  select c.conname, pg_get_constraintdef(c.oid) into strict v_name, v_def from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%analysis%';
  if position('stock_told' in v_def) > 0 then
    return;
  end if;
  execute format('alter table admin.audit drop constraint %I', v_name);
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''analysis''::text', '''analysis''::text, ''stock_told''::text, ''number_release''::text');
end $do$;

-- the shop's activity log names each staff action as a closed word. Every P1 PR re-creates this with the FULL union of the P1 words, so whichever migration runs last leaves it complete.
create or replace function app.support_action_word(p_action text) returns text language sql immutable set search_path = '' as
$$
  select case p_action
           when 'access' then 'view' when 'read' then 'view'
           when 'pause' then 'pause' when 'resume' then 'resume'
           when 'credit' then 'credit' when 'debit' then 'debit' when 'credit_note' then 'credit_note' when 'resend_invoice' then 'resend_invoice'
           when 'unmask' then 'unmask'
           when 'number_state' then 'number_state' when 'kyc_reset' then 'kyc_reset' when 'number_renewal' then 'number_renewal' when 'dnc_add' then 'dnc_add'
           when 'staff_pause' then 'staff_pause' when 'call_hangup' then 'call_hangup' when 'key_revoke' then 'key_revoke' when 'calendar_revoke' then 'calendar_revoke'
           when 'sessions_end' then 'sessions_end' when 'plan_cancel' then 'plan_cancel' when 'deletion_cancel' then 'deletion_cancel' when 'member_remove' then 'member_remove'
           when 'owner_change' then 'owner_change' when 'profile_fix' then 'profile_fix' when 'stock_told' then 'stock_told' when 'number_release' then 'number_release'
           else 'change' end
$$;
revoke all on function app.support_action_word(text) from public, anon, authenticated, service_role;

-- A. ------------------------------------------------------------------------------------------------------------------------------
create function public.admin_stock_alert_owners(p_tenant_id uuid) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_out   jsonb;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_tenant_id is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  select jsonb_build_object('tenant_id', a.tenant_id, 'tenant_name', t.name,
           'emails', coalesce((select jsonb_agg(u.email order by u.email) from public.memberships m join auth.users u on u.id = m.user_id
                                where m.tenant_id = a.tenant_id and m.role = 'owner' and u.email is not null and u.email_confirmed_at is not null), '[]'::jsonb))
    into v_out
    from admin.number_stock_alerts a
    join public.tenants t on t.id = a.tenant_id
   where a.tenant_id = p_tenant_id and a.kind = 'mobile' and a.enabled and t.archived_at is null;
  if v_out is null then
    raise exception 'not waiting' using errcode = '23503';   -- no stock alert on: nobody to tell
  end if;
  perform admin.log(v_staff.user_id, 'read', p_tenant_id, null, null, null, 'business', p_tenant_id::text, false);
  return v_out;
end $$;

create function public.admin_stock_waiting() returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
begin
  v_staff := admin.staff_check(array['owner', 'support', 'finance']);
  return jsonb_build_object('items', coalesce((
    select jsonb_agg(jsonb_build_object('tenant_id', w.tenant_id, 'business_name', w.name, 'asked_at', w.set_at) order by w.set_at desc, w.tenant_id)
      from (select a.tenant_id, t.name, a.set_at
              from admin.number_stock_alerts a
              join public.tenants t on t.id = a.tenant_id
             where a.kind = 'mobile' and a.enabled and t.archived_at is null
             order by a.set_at desc, a.tenant_id
             limit 100) w), '[]'::jsonb));
end $$;

create function public.admin_stock_alert_told(p_tenant_id uuid, p_reason_code text, p_reason_text text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_text  text;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_tenant_id is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  -- exactly what the worker's scheduler_number_stock_alert_done writes
  update admin.number_stock_alerts set enabled = false, told_at = now() where tenant_id = p_tenant_id and kind = 'mobile' and enabled;
  if not found then
    raise exception 'not waiting' using errcode = '23503';
  end if;
  perform admin.log(v_staff.user_id, 'stock_told', p_tenant_id, null, p_reason_code, left('Told the owners that mobile numbers are for sale again: ' || v_text, 300), 'business', p_tenant_id::text, true);
  return jsonb_build_object('done', true);
end $$;

-- B. ------------------------------------------------------------------------------------------------------------------------------
create function public.admin_number_release(p_tenant_id uuid, p_number text, p_reason_code text, p_reason_text text, p_confirm text, p_force_word text default null, p_dry_run boolean default false)
returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  v_staff  admin.staff;
  v_text   text;
  v_line   public.phone_numbers;
  v_buy    ops.number_purchases;
  v_recent boolean;
begin
  v_staff := admin.staff_check(array['owner']);
  if p_tenant_id is null or p_number is null or p_number !~ '^\+[0-9]{10,15}$' or p_dry_run is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  if char_length(v_text) < 20 then
    raise exception 'a reason of at least 20 characters is needed to release a number' using errcode = 'SM946';
  end if;
  perform admin.act_confirm(p_confirm, right(p_number, 4));
  perform admin.second_confirm();
  select * into v_line from public.phone_numbers n where n.tenant_id = p_tenant_id and n.number = p_number for update;
  select * into v_buy from ops.number_purchases x where x.tenant_id = p_tenant_id and x.number = p_number and x.state = 'attached' for update;
  if v_line.id is null or v_buy.id is null then
    raise exception 'not_attached' using errcode = '22023', detail = 'not_attached';   -- only an attached number of THIS business that we bought
  end if;
  v_recent := exists (select 1 from public.phone_calls c where c.line_id = v_line.id and c.created_at > now() - interval '14 days');
  if v_recent and p_force_word is distinct from 'RELEASE-ACTIVE' then
    raise exception 'recent_calls' using errcode = '22023', detail = 'recent_calls';   -- in use: only with the word RELEASE-ACTIVE
  end if;
  if p_dry_run then
    return jsonb_build_object('last4', right(p_number, 4), 'dry_run', true, 'recent_calls', v_recent);
  end if;
  -- VoiceLink has released it (the API calls this only after release_did succeeded): close the line, stop the rent, mark the purchase. No refund (an OWNER LINE).
  update public.phone_numbers set inbound_on = false where id = v_line.id;
  insert into pricing.number_rent (phone_number_id, tenant_id, price_paise, paid_until, status, held_at, renew)
  values (v_line.id, p_tenant_id, coalesce((select s.extra_number_paise from pricing.settings s), 0), now(), 'held', now(), false)
  on conflict (phone_number_id) do update set status = 'held', held_at = now(), grace_until = null, renew = false, updated_at = now();
  update ops.number_purchases set state = 'released', reason = 'staff_released', updated_at = now() where id = v_buy.id;
  perform app.write_audit_event(p_tenant_id, 'number.released', 'workspace', p_tenant_id, null, jsonb_build_object('reason', 'staff_released'));
  perform admin.log(v_staff.user_id, 'number_release', p_tenant_id, null, p_reason_code,
                    left('Released the number ending ' || right(p_number, 4) || ' at VoiceLink (no refund)' || case when v_recent then ', although it had calls in the last 14 days' else '' end || ': ' || v_text, 300),
                    'business', p_tenant_id::text, true);
  return jsonb_build_object('last4', right(p_number, 4), 'released', true, 'refunded_paise', 0);
end $$;

revoke all on function public.admin_stock_waiting(), public.admin_stock_alert_owners(uuid), public.admin_stock_alert_told(uuid, text, text), public.admin_number_release(uuid, text, text, text, text, text, boolean) from public, anon;
grant execute on function public.admin_stock_waiting(), public.admin_stock_alert_owners(uuid), public.admin_stock_alert_told(uuid, text, text), public.admin_number_release(uuid, text, text, text, text, text, boolean) to authenticated;
