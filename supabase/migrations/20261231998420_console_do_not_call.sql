-- Staff console P0: support adds a number to a business's do-not-call list after a complaint to Stack19 (18 Dec 2026; reports/staff-console-p0-spec-18dec.md, PR-4; planner decision (a)).
--   * app.suppress_contact_as_staff(...): the same ledger row and contact columns as public.suppress_contact, line for line, WITHOUT its workspace-role check (a staff member holds no
--     workspace role). public.suppress_contact itself is NOT changed. Not callable by any client role.
--   * reason 'complained' with evidence 'dnc:stack19_complaint' (contacts) or a 'complained' key event made by a staff member (numbers with no contact): the shop's list shows the closed word
--     `stack19_complaint` ("added after a complaint to Stack19") and the shop's do_not_call_remove refuses it (SM986 not_removable), as it refuses every entry the owner did not add.
--   * public.admin_do_not_call_add(tenant, phone, keys, reason, confirm): owner or support, the typed word DO-NOT-CALL, a reason; ADD only (there is no staff remove); one staff-log row the shop sees.
-- Way back: drop the three functions, put back the two reason functions of migration 20261231986900. Rows already written stay (they are consent records; append-only).

do $do$
declare v_def text; v_name text;
begin
  select c.conname, pg_get_constraintdef(c.oid) into strict v_name, v_def from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%analysis%';
  if position('dnc_add' in v_def) > 0 then
    return;
  end if;
  execute format('alter table admin.audit drop constraint %I', v_name);
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''analysis''::text', '''analysis''::text, ''dnc_add''::text');
end $do$;

-- the body of public.suppress_contact (20261005110000) with p_actor in place of auth.uid() and without the workspace-role check
create function app.suppress_contact_as_staff(
  p_tenant_id     uuid,
  p_contact_id    uuid,
  p_reason        public.suppression_reason,
  p_evidence_type public.evidence_type,
  p_evidence_ref  text,
  p_actor         uuid
) returns uuid
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_contact   public.contacts;
  v_id        uuid;
  v_withdraws boolean;
  v_was_withdrawing boolean;
  v_new_event boolean;
  v_ch        public.consent_channel;
begin
  if p_actor is null or not exists (select 1 from admin.staff s where s.user_id = p_actor and s.active) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_tenant_id is null or p_contact_id is null or p_reason is null then
    raise exception 'tenant, contact and reason are required' using errcode = '22023';
  end if;

  select * into v_contact from public.contacts
   where id = p_contact_id and tenant_id = p_tenant_id for update;
  if not found then
    raise exception 'contact not found' using errcode = 'P0002';
  end if;

  v_withdraws := p_reason in ('opted_out', 'complained', 'legal');
  v_was_withdrawing := v_contact.suppression_reason in ('opted_out', 'complained', 'legal');
  v_new_event := v_contact.suppressed_at is null or (v_withdraws and not v_was_withdrawing);

  if not v_new_event and not (v_withdraws
        and 'granted' in (v_contact.email_consent, v_contact.whatsapp_consent, v_contact.phone_consent)) then
    select e.id into v_id from public.consent_events e
     where e.tenant_id = p_tenant_id and e.contact_id = p_contact_id and e.event_type = 'suppressed'
     order by e.created_at desc, e.id desc limit 1;
    return v_id;
  end if;

  update public.contacts set
    suppressed_at      = coalesce(suppressed_at, now()),
    suppression_reason = case when v_new_event then p_reason else suppression_reason end,
    email_consent      = case when v_withdraws and email_consent = 'granted' then 'withdrawn' else email_consent end,
    whatsapp_consent   = case when v_withdraws and whatsapp_consent = 'granted' then 'withdrawn' else whatsapp_consent end,
    phone_consent      = case when v_withdraws and phone_consent = 'granted' then 'withdrawn' else phone_consent end
   where id = p_contact_id;

  if v_new_event then
    insert into public.consent_events
      (tenant_id, contact_id, event_type, suppression_reason, evidence_type, evidence_ref, recorded_by)
    values
      (p_tenant_id, p_contact_id, 'suppressed', p_reason, p_evidence_type, p_evidence_ref, p_actor)
    returning id into v_id;
  else
    select e.id into v_id from public.consent_events e
     where e.tenant_id = p_tenant_id and e.contact_id = p_contact_id and e.event_type = 'suppressed'
     order by e.created_at desc, e.id desc limit 1;
  end if;

  if v_withdraws then
    foreach v_ch in array enum_range(null::public.consent_channel) loop
      if (case v_ch when 'email' then v_contact.email_consent
                    when 'whatsapp' then v_contact.whatsapp_consent
                    else v_contact.phone_consent end) = 'granted' then
        insert into public.consent_events
          (tenant_id, contact_id, event_type, channel, evidence_type, evidence_ref, recorded_by)
        values
          (p_tenant_id, p_contact_id, 'withdrawn', v_ch, p_evidence_type, p_evidence_ref, p_actor);
      end if;
    end loop;
  end if;

  return v_id;
end;
$$;
revoke all on function app.suppress_contact_as_staff(uuid, uuid, public.suppression_reason, public.evidence_type, text, uuid) from public, anon, authenticated, service_role;

-- the reason words: a complaint to Stack19 has its own closed word (never removable by the shop, like every entry the owner did not add)
create or replace function app.dnc_reason_of(p_reason text, p_ref text) returns text
language sql
immutable
set search_path = ''
as $$
  select case when p_reason = 'complained' and p_ref = 'dnc:stack19_complaint' then 'stack19_complaint'
              when p_reason = 'opted_out' and p_ref like 'whatsapp:%' then 'stop_whatsapp'
              when p_reason = 'opted_out' and (p_ref like 'call:%' or p_ref like 'call-list:%') then 'asked_on_call'
              when p_reason = 'manual' then 'added_by_owner'
              else 'other' end
$$;
revoke all on function app.dnc_reason_of(text, text) from public, anon, authenticated, service_role;

create or replace function app.dnc_key_reason(p_tenant uuid, p_hmac text) returns text
language sql
stable
set search_path = ''
as $$
  with since as (
    select coalesce((select max(l.seq) from suppression.key_events l where l.tenant_id = p_tenant and l.kind = 'phone' and l.key_hmac = p_hmac and l.event = 'lifted'), 0) as seq
  )
  select case when exists (select 1 from suppression.key_events e, since
                            where e.tenant_id = p_tenant and e.kind = 'phone' and e.key_hmac = p_hmac and e.event = 'suppressed' and e.reason = 'complained' and e.seq > since.seq
                              and exists (select 1 from admin.staff s where s.user_id = e.created_by))
              then 'stack19_complaint'
              when exists (select 1 from suppression.key_events e, since
                            where e.tenant_id = p_tenant and e.kind = 'phone' and e.key_hmac = p_hmac and e.event = 'suppressed' and e.reason <> 'manual' and e.seq > since.seq)
              then 'other' else 'added_by_owner' end
$$;
revoke all on function app.dnc_key_reason(uuid, text) from public, anon, authenticated, service_role;

create function public.admin_do_not_call_add(p_tenant_id uuid, p_phone text, p_keys jsonb, p_reason_code text, p_reason_text text, p_confirm text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_text  text;
  v_norm  text := app.phone_norm(p_phone);
  v_hmac  text;
  v_ver   smallint;
  c       record;
  v_id    uuid;
  v_found boolean := false;
  v_last  suppression.key_events;
  v_entry jsonb;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_tenant_id is null or v_norm is null or p_keys is null or jsonb_typeof(p_keys) <> 'object' or p_keys ? 'email' or (p_keys ->> 'phone') is null
     or not app.suppression_keys_ok(p_keys, '{}'::jsonb) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  perform admin.act_confirm(p_confirm, 'DO-NOT-CALL');
  if not exists (select 1 from public.tenants t where t.id = p_tenant_id and t.archived_at is null) then
    raise exception 'not found' using errcode = '23503';
  end if;
  v_hmac := p_keys ->> 'phone';
  v_ver := (p_keys ->> 'version')::smallint;
  for c in
    select x.id from public.contacts x
     where x.tenant_id = p_tenant_id and x.erased_at is null and app.phone_norm(x.phone) = v_norm order by x.created_at, x.id
  loop
    v_found := true;
    v_id := coalesce(v_id, c.id);
    perform app.suppress_contact_as_staff(p_tenant_id, c.id, 'complained'::public.suppression_reason, 'other'::public.evidence_type, 'dnc:stack19_complaint', v_staff.user_id);
  end loop;
  if not v_found then
    perform pg_advisory_xact_lock(hashtextextended('suppression_key:' || p_tenant_id::text || ':phone:' || v_hmac, 0));
    select * into v_last from suppression.key_events e where e.tenant_id = p_tenant_id and e.kind = 'phone' and e.key_hmac = v_hmac order by e.seq desc limit 1;
    if not (found and v_last.event = 'suppressed' and v_last.reason = 'complained' and v_last.last4 is not null) then
      insert into suppression.key_events (tenant_id, kind, key_hmac, key_version, event, reason, source_contact_id, created_by, last4)
      values (p_tenant_id, 'phone', v_hmac, v_ver, 'suppressed', 'complained', null, v_staff.user_id, right(v_norm, 4)) returning * into v_last;
    end if;
    v_id := v_last.id;
  end if;
  select x.e_json into v_entry from app.dnc_entries(p_tenant_id, false) x where x.e_id = v_id;
  perform admin.log(v_staff.user_id, 'dnc_add', p_tenant_id, null, p_reason_code, 'Added a number ending ' || right(v_norm, 3) || ' to the do-not-call list: ' || v_text, 'business', p_tenant_id::text, true);
  return coalesce(v_entry, jsonb_build_object('id', v_id, 'state', 'active', 'reason', 'stack19_complaint'));
end $$;
revoke all on function public.admin_do_not_call_add(uuid, text, jsonb, text, text, text) from public, anon;
grant execute on function public.admin_do_not_call_add(uuid, text, jsonb, text, text, text) to authenticated;
