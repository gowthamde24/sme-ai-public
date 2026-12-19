-- Staff console P1, PR-7 "Stop and revoke" (19 Dec 2026; reports/staff-console-p1p2-spec-19dec.md, PR-7). Each is a staff function with a reason and one staff-log row the shop sees:
--   * hang up a live call (owner, support): public.admin_call_hangup_prepare (a staff read of the call: state, direction, live; never a number, a name or a provider id),
--     public.admin_call_command_push (a copy of public.call_command_push for kind 'hang_up' only, created_by = the staff member; it writes the log row) and
--     public.admin_call_command_status (did the instance that holds the call end it?). Never a whisper, never a take-over.
--   * revoke a developer API key (owner, the word REVOKE, a fresh code): public.admin_developer_key_revoke, a copy of public.developer_key_revoke.
--   * revoke one member's calendar feed link (owner, the word REVOKE): public.admin_calendar_feed_revoke; the shop's own calendar_feed_revoke only revokes the caller's own link.
--   * sign a person out everywhere (owner, support): public.admin_sessions_end, the body of admin_person_reset_mfa WITHOUT the two-step delete: a member of THAT business, never a staff login.
-- The customer functions are NOT changed. Audit words call_hangup, key_revoke, calendar_revoke, sessions_end; app.support_action_word names every P1 word (PR-6 to PR-12 each re-create it with the full list).
--   * the picker for the screens: public.admin_business_access_items (owner, support, under the 15-minute profile grant): the business's developer keys (display hints only) and each member's calendar link.
-- Way back: drop the seven functions; put back app.support_action_word of 20261231998390. The audit words stay (rows may use them).

do $do$
declare v_def text; v_name text;
begin
  select c.conname, pg_get_constraintdef(c.oid) into strict v_name, v_def from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%analysis%';
  if position('call_hangup' in v_def) > 0 then
    return;
  end if;
  execute format('alter table admin.audit drop constraint %I', v_name);
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''analysis''::text', '''analysis''::text, ''call_hangup''::text, ''key_revoke''::text, ''calendar_revoke''::text, ''sessions_end''::text');
end $do$;

-- ------------------------------------------------------------------------------------------------------------------------------ 1. hang up a live call
-- the staff read: is this call this business's, and is it live? (the API also asks whether this process holds its line)
create function public.admin_call_hangup_prepare(p_tenant_id uuid, p_call_id uuid) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  c       public.phone_calls;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_tenant_id is null or p_call_id is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  select * into c from public.phone_calls x where x.tenant_id = p_tenant_id and x.id = p_call_id;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  return jsonb_build_object('call_id', c.id, 'state', c.state, 'direction', c.direction, 'live', app.phone_call_is_live(c), 'answered', c.answered_at is not null);
end $$;

-- the body of public.call_command_push (20261231990900) for 'hang_up' only, with the staff member in place of auth.uid() and the staff check in place of the workspace role.
-- p_held_here = true: the API process that asks holds the call's line and ends it itself; then only the log row is written (before it does).
create function public.admin_call_command_push(p_tenant_id uuid, p_call_id uuid, p_reason_code text, p_reason_text text, p_held_here boolean default false) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_text  text;
  v_id    uuid := gen_random_uuid();
  c       public.phone_calls;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_tenant_id is null or p_call_id is null or p_held_here is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  select * into c from public.phone_calls x where x.tenant_id = p_tenant_id and x.id = p_call_id;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  if not p_held_here and not app.phone_call_is_live(c) then
    return jsonb_build_object('queued', false, 'reason', 'not_live');
  end if;
  perform admin.log(v_staff.user_id, 'call_hangup', p_tenant_id, null, p_reason_code, left('Ended a live call: ' || v_text, 300), 'call', p_call_id::text, true);
  if p_held_here then
    return jsonb_build_object('queued', false, 'logged', true);
  end if;
  insert into telephony.call_commands (id, tenant_id, call_id, kind, body, created_by) values (v_id, p_tenant_id, p_call_id, 'hang_up', null, v_staff.user_id);
  delete from telephony.call_commands where created_at < now() - interval '1 day';
  return jsonb_build_object('queued', true, 'id', v_id);
end $$;

-- the body of public.call_command_status for staff (owner, support)
create function public.admin_call_command_status(p_tenant_id uuid, p_id uuid) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  c       telephony.call_commands;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_tenant_id is null or p_id is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  select * into c from telephony.call_commands x where x.id = p_id and x.tenant_id = p_tenant_id;
  if not found then
    return jsonb_build_object('done', false, 'ok', false, 'known', false);
  end if;
  return jsonb_build_object('done', c.done_at is not null, 'ok', coalesce(c.ok, false), 'known', true);
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ 2. revoke a developer API key
-- public.developer_key_revoke (20261231210000) with the staff check in place of the workspace role (staff_check already demands aal2)
create function public.admin_developer_key_revoke(p_tenant_id uuid, p_key_id uuid, p_reason_code text, p_reason_text text, p_confirm text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_text  text;
  v       public.developer_api_keys;
begin
  v_staff := admin.staff_check(array['owner']);
  if p_tenant_id is null or p_key_id is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  perform admin.act_confirm(p_confirm, 'REVOKE');
  perform admin.second_confirm();
  select * into v from public.developer_api_keys k where k.tenant_id = p_tenant_id and k.id = p_key_id for update;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  if v.revoked_at is not null then
    raise exception 'nothing to change' using errcode = 'SM904';
  end if;
  update public.developer_api_keys k set revoked_at = coalesce(k.revoked_at, now()) where k.tenant_id = p_tenant_id and k.id = p_key_id returning * into v;
  perform admin.log(v_staff.user_id, 'key_revoke', p_tenant_id, null, p_reason_code, left('Revoked the developer API key ending ' || v.last4 || ': ' || v_text, 300), 'business', p_tenant_id::text, true);
  return app.developer_key_json(v);
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ 3. revoke one member's calendar feed link
create function public.admin_calendar_feed_revoke(p_tenant_id uuid, p_user_id uuid, p_reason_code text, p_reason_text text, p_confirm text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_text  text;
  v_n     integer;
begin
  v_staff := admin.staff_check(array['owner']);
  if p_tenant_id is null or p_user_id is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  perform admin.act_confirm(p_confirm, 'REVOKE');
  update integrations.calendar_tokens set revoked_at = now() where tenant_id = p_tenant_id and user_id = p_user_id and revoked_at is null;
  get diagnostics v_n = row_count;
  if v_n = 0 then
    raise exception 'nothing to change' using errcode = 'SM904';   -- no active link for that person in that business
  end if;
  -- the business's own trail, as the shop's revoke writes it (a system actor: the staff member's name is in admin.audit, never in the shop's trail)
  insert into public.audit_events (tenant_id, actor_user_id, actor_type, action, entity_type, entity_id, new_values, metadata)
  values (p_tenant_id, null, 'system', 'calendar_feed.revoke', 'calendar_feed', null, jsonb_build_object('user_id', p_user_id), jsonb_build_object('reason', v_text, 'by', 'operator'));
  perform admin.log(v_staff.user_id, 'calendar_revoke', p_tenant_id, null, p_reason_code, left('Revoked a calendar feed link: ' || v_text, 300), 'business', p_tenant_id::text, true);
  return jsonb_build_object('user_id', p_user_id, 'active', false, 'revoked', v_n);
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ 4. sign a person out everywhere
-- public.admin_person_reset_mfa (20261231998000) WITHOUT the two-step delete, owner or support, no typed word
create function public.admin_sessions_end(p_tenant_id uuid, p_user_id uuid, p_reason_code text, p_reason_text text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_text text; v_n integer;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_tenant_id is null or p_user_id is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  -- only a member of THIS business, and never a staff login (a staff member's sessions are the operator's)
  if not exists (select 1 from public.memberships m where m.tenant_id = p_tenant_id and m.user_id = p_user_id) then
    raise exception 'not found' using errcode = '23503';
  end if;
  if exists (select 1 from admin.staff s where s.user_id = p_user_id) then
    raise exception 'not allowed for a staff login' using errcode = 'SM907';
  end if;
  delete from auth.sessions where user_id = p_user_id;
  get diagnostics v_n = row_count;
  insert into public.audit_events (tenant_id, actor_user_id, actor_type, action, entity_type, entity_id, new_values, metadata)
  values (p_tenant_id, null, 'system', 'member.signed_out_by_operator', 'user', p_user_id, jsonb_build_object('sessions_ended', v_n), jsonb_build_object('reason', v_text));
  perform admin.log(v_staff.user_id, 'sessions_end', p_tenant_id, null, p_reason_code, left('Signed a person out everywhere: ' || v_text, 300), 'business', p_tenant_id::text, true);
  return jsonb_build_object('user_id', p_user_id, 'sessions_ended', v_n);
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ 5. what there is to revoke (the console's picker)
-- under the 15-minute profile grant (as admin_business_settings); one read row the shop does not see. Display hints only: never a key, its hash, its scopes or its IP list, never a calendar token or its hash.
create function public.admin_business_access_items(p_tenant_id uuid, p_access_id uuid) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_keys jsonb; v_links jsonb;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  perform admin.require_access(v_staff.user_id, p_tenant_id, p_access_id);
  select coalesce(jsonb_agg(jsonb_build_object('id', k.id, 'name', k.name, 'mode', k.mode, 'prefix', k.prefix, 'last4', k.last4, 'created_at', k.created_at,
                                               'last_used_at', (select max(u.minute) from integrations.developer_api_usage u where u.key_id = k.id), 'revoked_at', k.revoked_at)
                            order by k.revoked_at is not null, k.created_at desc, k.id desc), '[]'::jsonb)
    into v_keys
    from public.developer_api_keys k where k.tenant_id = p_tenant_id;
  -- every member, with their newest calendar link (active = a link that is not revoked); at most 200 members
  select coalesce(jsonb_agg(jsonb_build_object('user_id', m.user_id, 'email', admin.mask_email(u.email),
                                               'active', exists (select 1 from integrations.calendar_tokens c where c.tenant_id = p_tenant_id and c.user_id = m.user_id and c.revoked_at is null),
                                               'created_at', t.created_at, 'last_used_at', t.last_used_at)
                            order by m.created_at, m.user_id), '[]'::jsonb)
    into v_links
    from (select x.user_id, x.created_at from public.memberships x where x.tenant_id = p_tenant_id order by x.created_at, x.user_id limit 200) m
    join auth.users u on u.id = m.user_id
    left join lateral (select c.created_at, c.last_used_at from integrations.calendar_tokens c where c.tenant_id = p_tenant_id and c.user_id = m.user_id
                        order by c.revoked_at is null desc, c.created_at desc limit 1) t on true;
  perform admin.log(v_staff.user_id, 'read', p_tenant_id, 'profile', null, null, 'business', p_tenant_id::text, false);
  return jsonb_build_object('developer_keys', v_keys, 'calendar_links', v_links);
end $$;

do $do$
declare f text;
begin
  for f in select unnest(array[
    'public.admin_business_access_items(uuid, uuid)',
    'public.admin_call_hangup_prepare(uuid, uuid)',
    'public.admin_call_command_push(uuid, uuid, text, text, boolean)',
    'public.admin_call_command_status(uuid, uuid)',
    'public.admin_developer_key_revoke(uuid, uuid, text, text, text)',
    'public.admin_calendar_feed_revoke(uuid, uuid, text, text, text)',
    'public.admin_sessions_end(uuid, uuid, text, text)']) loop
    execute format('revoke all on function %s from public, anon', f);
    execute format('grant execute on function %s to authenticated', f);
  end loop;
end $do$;

-- ------------------------------------------------------------------------------------------------------------------------------ the shop's activity log names each word (every P1 word, so the PRs of P1 can land in any order)
create or replace function app.support_action_word(p_action text) returns text language sql immutable set search_path = '' as
$$
  select case p_action
           when 'access' then 'view' when 'read' then 'view'
           when 'pause' then 'pause' when 'resume' then 'resume'
           when 'credit' then 'credit' when 'debit' then 'debit' when 'credit_note' then 'credit_note' when 'resend_invoice' then 'resend_invoice'
           when 'unmask' then 'unmask'
           when 'number_state' then 'number_state' when 'kyc_reset' then 'kyc_reset' when 'number_renewal' then 'number_renewal' when 'dnc_add' then 'dnc_add'
           -- staff console P1 (PR-6 to PR-12, 19 Dec 2026)
           when 'staff_pause' then 'staff_pause'
           when 'call_hangup' then 'call_hangup' when 'key_revoke' then 'key_revoke' when 'calendar_revoke' then 'calendar_revoke' when 'sessions_end' then 'sessions_end'
           when 'plan_cancel' then 'plan_cancel' when 'deletion_cancel' then 'deletion_cancel' when 'member_remove' then 'member_remove' when 'owner_change' then 'owner_change'
           when 'profile_fix' then 'profile_fix'
           when 'stock_told' then 'stock_told' when 'number_release' then 'number_release'
           else 'change' end
$$;
revoke all on function app.support_action_word(text) from public, anon, authenticated, service_role;
