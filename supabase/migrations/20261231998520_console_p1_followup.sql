-- Staff console P1 follow-up (19 Dec 2026). Functions only: no table, no column, no data change; every existing call answers as before.
--   A. The shop's activity log (public.activity_log): the twelve staff console P1 words (staff_pause, call_hangup, key_revoke, calendar_revoke, sessions_end, plan_cancel, deletion_cancel,
--      member_remove, owner_change, profile_fix, stock_told, number_release) each get their own plain English `summary`, the same way the older words got theirs (20261231992350, 20261231998390):
--      a text patch of the function's own summary CASE. Before, they all read "Stack19 support made a change to your account". The staff member's reason stays in its own `reason` key, never in
--      the sentence. The `action` word and every other key are unchanged (the web keeps drawing its own four-language line from the word).
--   B. public.admin_business_billing_details(tenant, access): the business's current GSTIN and billing details (legal name, address, city, state code, PIN), read from public.business_profile
--      (the row the shop's own billing details read and business_profile_set_billing write), so the staff profile fix can prefill all five billing fields. Owner or support (the roles of
--      public.admin_profile_fix) under the business access with a reason (admin.require_access, as every staff business read). One staff `read` row the shop does not see. Not STABLE (it calls
--      admin.staff_check and writes the log row).
--   C. public.phone_line_for_tenant (the line a business's OUTBOUND calls come from): a number that staff released at VoiceLink (admin_number_release, 20261231998510, marks its purchase
--      ops.number_purchases.state = 'released') is never chosen. A business whose only line was released gets null, the existing "no line" answer (the API refuses the call as before); with
--      another usable line, that one is used. Held rent alone (unpaid, or renewal stopped) does NOT exclude a line: a held number stays with the business and keeps working (20261231997904,
--      20261231998410). Same signature, same keys; a text patch of the function's own select.
-- Way back: put back the activity_log and phone_line_for_tenant bodies of before (each is one exact text patch, reversible by the reverse replace); drop admin_business_billing_details.

-- A. ------------------------------------------------------------------------------------------------------------------------------
do $patch$
declare
  v_def text := pg_get_functiondef('public.activity_log(uuid,integer,timestamptz,text,text)'::regprocedure);
  v_old text := $q$else 'Stack19 support made a change to your account' end$q$;
  v_new text := $q$when 'staff_pause' then 'Stack19 support paused something that was sending too much; you can switch it back on'$q$
             || $q$ when 'call_hangup' then 'Stack19 support ended a live call'$q$
             || $q$ when 'key_revoke' then 'Stack19 support stopped one of your API keys'$q$
             || $q$ when 'calendar_revoke' then 'Stack19 support stopped a calendar link'$q$
             || $q$ when 'sessions_end' then 'Stack19 support signed a person out on every device'$q$
             || $q$ when 'plan_cancel' then 'Stack19 support cancelled your plan at your request; it stops at the end of the paid period'$q$
             || $q$ when 'deletion_cancel' then 'Stack19 support cancelled a deletion request at your request'$q$
             || $q$ when 'member_remove' then 'Stack19 support removed a member from your business at your request'$q$
             || $q$ when 'owner_change' then 'Stack19 support changed the owner of your business after a verified request'$q$
             || $q$ when 'profile_fix' then 'Stack19 support corrected your business details'$q$
             || $q$ when 'stock_told' then 'Stack19 support told you that phone numbers are available again'$q$
             || $q$ when 'number_release' then 'Stack19 support gave back one of your phone numbers; calls to it stop'$q$
             || $q$ else 'Stack19 support made a change to your account' end$q$;
begin
  if position($q$'Stack19 support ended a live call'$q$ in v_def) > 0 then
    return;   -- already patched
  end if;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'activity_log has changed: the staff sentences no longer fit';
  end if;
  execute replace(v_def, v_old, v_new);
end $patch$;

-- B. ------------------------------------------------------------------------------------------------------------------------------
-- The values in clear (staff retype them otherwise): only under a live business access of one's own, and the look is in the staff log.
create function public.admin_business_billing_details(p_tenant_id uuid, p_access_id uuid) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_bp    public.business_profile;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  perform admin.require_access(v_staff.user_id, p_tenant_id, p_access_id);
  select * into v_bp from public.business_profile b where b.tenant_id = p_tenant_id;
  perform admin.log(v_staff.user_id, 'read', p_tenant_id, 'profile', null, null, 'business', p_tenant_id::text, false);
  return jsonb_build_object(
    'gstin', v_bp.gstin,
    'billing', jsonb_build_object('legal_name', v_bp.legal_name, 'address', v_bp.billing_address, 'city', v_bp.billing_city, 'state_code', v_bp.billing_state_code, 'pin', v_bp.billing_pin));
end $$;
revoke all on function public.admin_business_billing_details(uuid, uuid) from public, anon;
grant execute on function public.admin_business_billing_details(uuid, uuid) to authenticated;

-- C. ------------------------------------------------------------------------------------------------------------------------------
do $patch$
declare
  v_def text := pg_get_functiondef('public.phone_line_for_tenant(uuid,text)'::regprocedure);
  v_old text := $q$where x.tenant_id = p_tenant_id and x.provider = p_provider order by x.inbound_on desc$q$;
  v_new text := $q$where x.tenant_id = p_tenant_id and x.provider = p_provider$q$
             || $q$ and not exists (select 1 from ops.number_purchases r where r.tenant_id = x.tenant_id and r.number = x.number and r.state = 'released')$q$
             || $q$ order by x.inbound_on desc$q$;
begin
  if position('ops.number_purchases' in v_def) > 0 then
    return;   -- already patched
  end if;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'phone_line_for_tenant has changed: the released-number patch no longer fits';
  end if;
  execute replace(v_def, v_old, v_new);
end $patch$;
