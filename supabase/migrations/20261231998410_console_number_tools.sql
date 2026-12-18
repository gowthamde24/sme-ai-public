-- Staff console P0 number tools (18 Dec 2026; reports/staff-console-p0-spec-18dec.md, PR-3). None of these talk to VoiceLink; numbers are never attached by hand (owner, 18 Dec).
--   A. public.admin_number_state_set(tenant, number, state, reason, confirm):
--        needs_team  (owner, support)  a purchase stuck in bought/mapped/routed goes to the team: the shop's list says "we are on it"
--        retry       (owner, support)  a purchase with the team goes back to `bought`: the worker's finisher runs its set-up again (safe to repeat: it reads what exists, makes nothing twice)
--        ready       (owner, the word READY)  an attached number waiting for proof is marked working ONLY when the database itself finds the proof: a completed, answered call of at least
--                    10 seconds on that number's line in the last 14 days (a 2-second hang-up is no proof). Otherwise it is refused with SM964 no_call_evidence.
--   B. public.admin_kyc_reset(tenant, to, reason): a stuck or submitted verification goes back to in_progress, or a stuck one to created, so the shop can continue. Never a document, never the
--      VoiceLink client, never a verified one.
--   C. public.admin_number_renewal_set(tenant, number, renew, reason, confirm): owner or finance, the word STOP or RENEW, a fresh code. A new column pricing.number_rent.renew (default true): the
--      monthly rent pass neither charges nor extends a number that is not to renew; at its paid-until date it is held (the existing held state: never released). VoiceLink's own auto-renew is not
--      changed here. The shop's numbers list carries `renews`.
-- Each change: a reason, one staff-log row that the shop sees in its activity. Way back: drop the three functions; `renew` stays true for every number; the two patches are one exact text each.

-- the staff log knows the three new actions
do $do$
declare v_def text; v_name text;
begin
  select c.conname, pg_get_constraintdef(c.oid) into strict v_name, v_def from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%analysis%';
  if position('number_state' in v_def) > 0 then
    return;
  end if;
  execute format('alter table admin.audit drop constraint %I', v_name);
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''analysis''::text', '''analysis''::text, ''number_state''::text, ''kyc_reset''::text, ''number_renewal''::text');
end $do$;

alter table pricing.number_rent add column renew boolean not null default true;
comment on column pricing.number_rent.renew is 'SAFE: false = staff stopped renewing this number (a dispute); the rent pass then holds it at paid_until without charging. CLEAN-EXEMPT: boolean';

-- A. ------------------------------------------------------------------------------------------------------------------------------
create function public.admin_number_state_set(p_tenant_id uuid, p_number text, p_state text, p_reason_code text, p_reason_text text, p_confirm text default null) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_text  text;
  v_line  uuid;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_tenant_id is null or p_number is null or p_state is null or p_state not in ('needs_team', 'retry', 'ready') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  if p_state = 'needs_team' then
    update ops.number_purchases set state = 'needs_team', reason = 'staff_marked', needs_team_since = coalesce(needs_team_since, now()), updated_at = now()
     where tenant_id = p_tenant_id and number = p_number and state in ('bought', 'mapped', 'routed');
    if not found then
      raise exception 'not a number that is being set up' using errcode = '22023';
    end if;
  elsif p_state = 'retry' then
    update ops.number_purchases set state = 'bought', reason = null, needs_team_since = null, last_attempt_at = null, updated_at = now()
     where tenant_id = p_tenant_id and number = p_number and state = 'needs_team';
    if not found then
      raise exception 'not a number with the team' using errcode = '22023';
    end if;
  else
    if v_staff.role <> 'owner' then
      raise exception 'not allowed' using errcode = '42501';
    end if;
    perform admin.act_confirm(p_confirm, 'READY');
    select n.id into v_line from public.phone_numbers n
     where n.tenant_id = p_tenant_id and n.number = p_number and n.activated_at is null
       and exists (select 1 from ops.number_purchases x where x.number = n.number and x.tenant_id = p_tenant_id and x.state = 'attached')
       for update;
    if v_line is null then
      raise exception 'not a number waiting for proof' using errcode = '22023';
    end if;
    if not exists (select 1 from public.phone_calls c where c.line_id = v_line and c.state = 'completed' and c.answered_at is not null
                    and coalesce(c.duration_s, 0) >= 10 and c.created_at > now() - interval '14 days') then
      raise exception 'no_call_evidence' using errcode = 'SM964';
    end if;
    update public.phone_numbers set activated_at = now() where id = v_line;
  end if;
  perform admin.log(v_staff.user_id, 'number_state', p_tenant_id, null, p_reason_code, p_state || ' (number ending ' || right(p_number, 4) || '): ' || v_text, 'business', p_tenant_id::text, true);
  return jsonb_build_object('last4', right(p_number, 4), 'state', p_state);
end $$;

-- B. ------------------------------------------------------------------------------------------------------------------------------
create function public.admin_kyc_reset(p_tenant_id uuid, p_to text, p_reason_code text, p_reason_text text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_text  text;
  b       telephony.business_clients;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_tenant_id is null or p_to is null or p_to not in ('in_progress', 'created') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  select * into b from telephony.business_clients x where x.tenant_id = p_tenant_id for update;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  if b.state = 'verified' or (p_to = 'in_progress' and b.state not in ('stuck', 'submitted')) or (p_to = 'created' and b.state <> 'stuck') then
    raise exception 'that move is not allowed from here' using errcode = '22023';
  end if;
  update telephony.business_clients set state = p_to, reason = null, updated_at = now() where tenant_id = p_tenant_id;
  perform admin.log(v_staff.user_id, 'kyc_reset', p_tenant_id, null, p_reason_code, 'Verification back to ' || replace(p_to, '_', ' ') || ': ' || v_text, 'business', p_tenant_id::text, true);
  return jsonb_build_object('state', p_to);
end $$;

-- C. ------------------------------------------------------------------------------------------------------------------------------
create function public.admin_number_renewal_set(p_tenant_id uuid, p_number text, p_renew boolean, p_reason_code text, p_reason_text text, p_confirm text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_text  text;
begin
  v_staff := admin.staff_check(array['owner', 'finance']);
  if p_tenant_id is null or p_number is null or p_renew is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  perform admin.act_confirm(p_confirm, case when p_renew then 'RENEW' else 'STOP' end);
  perform admin.second_confirm();
  update pricing.number_rent r set renew = p_renew, updated_at = now()
    from public.phone_numbers n where n.id = r.phone_number_id and n.tenant_id = p_tenant_id and n.number = p_number;
  if not found then
    raise exception 'not found' using errcode = '23503';   -- no rent row yet (the rent pass makes it): nothing to stop
  end if;
  perform admin.log(v_staff.user_id, 'number_renewal', p_tenant_id, null, p_reason_code,
                    (case when p_renew then 'Renewal kept' else 'Renewal stopped' end) || ' (number ending ' || right(p_number, 4) || '): ' || v_text, 'business', p_tenant_id::text, true);
  return jsonb_build_object('last4', right(p_number, 4), 'renews', p_renew);
end $$;

revoke all on function public.admin_number_state_set(uuid, text, text, text, text, text), public.admin_kyc_reset(uuid, text, text, text),
                       public.admin_number_renewal_set(uuid, text, boolean, text, text, text) from public, anon;
grant execute on function public.admin_number_state_set(uuid, text, text, text, text, text), public.admin_kyc_reset(uuid, text, text, text),
                          public.admin_number_renewal_set(uuid, text, boolean, text, text, text) to authenticated;

-- the rent pass: a number that is not to renew is held at its paid-until date, never charged; a held one is not picked again (so it never starves the others)
do $patch$
declare
  v_def text := pg_get_functiondef('public.number_rent_renew(integer)'::regprocedure);
  v_old1 text := 'for r in select * from pricing.number_rent x where x.paid_until <= now() order by';
  v_new1 text := 'for r in select * from pricing.number_rent x where x.paid_until <= now() and (x.renew or x.status <> ''held'') order by';
  v_old2 text := E'    v_exempt := exists (select 1 from public.tenants t where t.id = r.tenant_id and t.billing_exempt);\n';
  v_new2 text := E'    if not r.renew then\n'
              || E'      update pricing.number_rent set status = ''held'', held_at = now(), grace_until = null, updated_at = now() where phone_number_id = r.phone_number_id;\n'
              || E'      v_held := v_held + 1;\n'
              || E'      continue;\n'
              || E'    end if;\n'
              || v_old2;
begin
  if (length(v_def) - length(replace(v_def, v_old1, ''))) / length(v_old1) <> 1 or (length(v_def) - length(replace(v_def, v_old2, ''))) / length(v_old2) <> 1 then
    raise exception 'number_rent_renew has changed: the renewal stop no longer fits';
  end if;
  execute replace(replace(v_def, v_old1, v_new1), v_old2, v_new2);
end $patch$;

-- the shop's numbers list says whether each number renews (an added key; every existing key and value is unchanged)
do $patch$
declare
  v_def text := pg_get_functiondef('public.numbers_list(uuid)'::regprocedure);
  v_old1 text := E'           r.paid_until\n      from public.phone_numbers n';
  v_new1 text := E'           r.paid_until, coalesce(r.renew, true) as renews\n      from public.phone_numbers n';
  v_old2 text := E'(select s.extra_number_paise from pricing.settings s), null::timestamptz\n';
  v_new2 text := E'(select s.extra_number_paise from pricing.settings s), null::timestamptz, true\n';
begin
  if (length(v_def) - length(replace(v_def, v_old1, ''))) / length(v_old1) <> 1 or (length(v_def) - length(replace(v_def, v_old2, ''))) / length(v_old2) <> 1 then
    raise exception 'numbers_list has changed: the renews key no longer fits';
  end if;
  execute replace(replace(v_def, v_old1, v_new1), v_old2, v_new2);
end $patch$;
