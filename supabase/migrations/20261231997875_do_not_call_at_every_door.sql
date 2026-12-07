-- Do-Not-Call holds at the exit and at every door (7 Dec 2026; release blocker found by C1, planner approved). A number listed before the person existed was blocked only where the intake recorded the contact's
-- keyed hashes: the CRM pull and the live developer intake did not, and the call gate reads only contacts.suppressed_at.
--  1. public.suppression_exit_check: asked by the API and the worker before EVERY call and message with the number's keys (every key version). True = listed: and when it was found by its key, every contact that holds the number and is not
--     yet flagged is flagged there and then (consent withdrawn), so the screens tell the truth afterwards. The API refuses to dial or send when it cannot ask (fail closed).
--     It also compares the plain number with every contact already marked do-not-contact, so an entry that never got a key is still found; and public.do_not_call_add now records the key of every contact it marks,
--     so every entry the Owner adds from now on is on the keyed list too (before, a number somebody already held was marked on the person only).
--  2. the live developer intake and the CRM pull hand the keys on to the shared intake core, which already stores NOTHING for a listed number (outcome blocked, reason opted_out) and keys everyone else.
-- Additive: one function and exact-text patches of public.developer_live_lead_create, public.scheduler_crm_pull_apply and public.do_not_call_add; each refuses to run when the text is not what it expects and does nothing when already
-- patched. No table, column or data change.

create function public.suppression_exit_check(p_tenant_id uuid, p_phone text, p_keys jsonb) returns boolean
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid  uuid := auth.uid();
  v_norm text := app.phone_norm(p_phone);
  h      text;
  v_hit  text;
  v_key  text;   -- the listed key that matched, to be recorded on the contacts flagged here
  c      record;
begin
  if v_uid is null or p_tenant_id is null or not (app.is_scheduler() or app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[])) then
    perform app.suppression_error('deny');
  end if;
  if v_norm is null or p_keys is null or jsonb_typeof(p_keys) <> 'array' or jsonb_array_length(p_keys) not between 1 and 8 then
    perform app.suppression_error('invalid');   -- never answered "not listed"
  end if;
  for h in select jsonb_array_elements_text(p_keys) loop
    if h is null or not app.is_hex64(h) then
      perform app.suppression_error('invalid');
    end if;
    if app.key_active(p_tenant_id, 'phone', h) then
      v_hit := coalesce(v_hit, app.key_reason(p_tenant_id, 'phone', h));
      v_key := coalesce(v_key, h);
    end if;
  end loop;
  if v_hit is null then
    -- the number itself: a person already marked do-not-contact whose keys were never recorded (marked before keys existed, or keying failed) holds no key to find
    select coalesce(x.suppression_reason::text, 'manual') into v_hit from public.contacts x
     where x.tenant_id = p_tenant_id and x.erased_at is null and x.suppressed_at is not null and x.phone is not null and app.phone_norm(x.phone) = v_norm order by x.suppressed_at limit 1;
  end if;
  if v_hit is null then
    return false;
  end if;
  if v_key is null then
    return true;   -- found by the plain number only (somebody with it is already marked): blocked, and nobody else is marked, so an Owner's Remove for another person with the number is not undone by an attempt to call
  end if;
  for c in select x.id from public.contacts x where x.tenant_id = p_tenant_id and x.erased_at is null and x.suppressed_at is null and x.phone is not null and app.phone_norm(x.phone) = v_norm
      -- never mark again a person the Owner took off the list themselves (the number stays blocked while another entry for it stands; an attempt to call must not undo the Owner's Remove)
      and not exists (select 1 from public.consent_events ev where ev.tenant_id = p_tenant_id and ev.contact_id = x.id and ev.event_type = 'suppression_lifted' and ev.evidence_ref = 'dnc:owner_removed') loop
    perform app.wa_suppress_contact(p_tenant_id, c.id, v_hit::public.suppression_reason, 'system:suppression-key', v_uid);
    -- tie the person to the listed key: ONE entry on the Do-Not-Call page, and Remove (where allowed) lifts the number with the person
    perform app.contact_keys_record(c.id, jsonb_build_object('version', (select e.key_version from suppression.key_events e where e.tenant_id = p_tenant_id and e.kind = 'phone' and e.key_hmac = v_key order by e.seq desc limit 1), 'phone', v_key), '{}'::jsonb, v_uid, false);
  end loop;
  return true;
end;
$$;
revoke all on function public.suppression_exit_check(uuid, text, jsonb) from public, anon;
grant execute on function public.suppression_exit_check(uuid, text, jsonb) to authenticated;

-- the live developer intake hands the number's keys to the intake core
do $patch$
declare
  v_def text := pg_get_functiondef('public.developer_live_lead_create(text, text, text, jsonb)'::regprocedure);
  v_old constant text := $o$'external_id', v_ext, 'received_at', coalesce(v_enq, v_now))), true);$o$;
  v_new constant text := $n$'external_id', v_ext, 'received_at', coalesce(v_enq, v_now), 'keys', p_lead -> 'keys', 'also', p_lead -> 'also')), true);$n$;
begin
  if position($n$'keys', p_lead -> 'keys'$n$ in v_def) > 0 then
    return;
  end if;
  if position(v_old in v_def) = 0 then
    raise exception 'do not call: public.developer_live_lead_create is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

-- so does the CRM pull
do $patch$
declare
  v_def text := pg_get_functiondef('public.scheduler_crm_pull_apply(uuid, jsonb, timestamp with time zone)'::regprocedure);
  v_old constant text := $o$'received_at', coalesce(nullif(e ->> 'created_at', ''), to_char(now(), 'YYYY-MM-DD"T"HH24:MI:SSOF'))));$o$;
  v_new constant text := $n$'received_at', coalesce(nullif(e ->> 'created_at', ''), to_char(now(), 'YYYY-MM-DD"T"HH24:MI:SSOF')), 'keys', e -> 'keys', 'also', e -> 'also'));$n$;
begin
  if position($n$'keys', e -> 'keys'$n$ in v_def) > 0 then
    return;
  end if;
  if position(v_old in v_def) = 0 then
    raise exception 'do not call: public.scheduler_crm_pull_apply is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

-- an Owner's entry for a number somebody already holds is keyed too (so it stands for the NEXT person with that number, and Remove lifts it again)
do $patch$
declare
  v_def text := pg_get_functiondef('public.do_not_call_add(uuid, text, jsonb)'::regprocedure);
  v_old constant text := $o$'other'::public.evidence_type, 'dnc:owner_added');
    end if;
$o$;
  v_new constant text := $n$'other'::public.evidence_type, 'dnc:owner_added');
    end if;
    perform app.contact_keys_record(c.id, p_keys, '{}'::jsonb, v_uid, false);
$n$;
begin
  if position($n$app.contact_keys_record(c.id, p_keys$n$ in v_def) > 0 then
    return;
  end if;
  if position(v_old in v_def) = 0 then
    raise exception 'do not call: public.do_not_call_add is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;
