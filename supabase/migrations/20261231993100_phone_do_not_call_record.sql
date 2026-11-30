-- What a person says on a call is recorded (30 Nov 2026). Until now a call that heard "do not call me again" only labelled its own row: nothing put the number on the do-not-call list.
-- The phone server records it through this one function: every contact with the number is suppressed; a number that is no contact is listed by its keyed hash with its last four digits.
--   clear ("do not call me again", or yes to the one question): reason opted_out, reference call:<call>  -> "asked_on_call", never removable (the person's own word)
--   not sure (asked once, no clear answer): reason manual, reference dnc:call_unsure          -> on the list all the same; the Owner can take it off after looking at the call
create function public.phone_do_not_call_record(p_tenant_id uuid, p_call_id uuid, p_phone text, p_keys jsonb default null, p_unsure boolean default false) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid    uuid := auth.uid();
  v_norm   text := app.phone_norm(p_phone);
  v_reason public.suppression_reason := case when coalesce(p_unsure, false) then 'manual' else 'opted_out' end;
  v_ref    text;
  c        record;
  v_n      integer := 0;
  v_listed boolean := false;
  v_hmac   text;
  v_last   suppression.key_events;
begin
  -- the phone server only: an entry that is the person's own word can never be removed, so no member of a business writes one through here
  if v_uid is null or p_tenant_id is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  if v_norm is null or (p_keys is not null and (jsonb_typeof(p_keys) <> 'object' or p_keys ? 'email' or (p_keys ->> 'phone') is null or not app.suppression_keys_ok(p_keys, '{}'::jsonb))) then
    perform app.phone_error('invalid');
  end if;
  if not exists (select 1 from public.phone_calls x where x.tenant_id = p_tenant_id and x.id = p_call_id) then
    perform app.phone_error('reference');
  end if;
  v_ref := case when coalesce(p_unsure, false) then 'dnc:call_unsure' else 'call:' || replace(p_call_id::text, '-', '') end;
  for c in
    select x.id from public.contacts x where x.tenant_id = p_tenant_id and x.erased_at is null and app.phone_norm(x.phone) = v_norm order by x.created_at, x.id
  loop
    perform app.wa_suppress_contact(p_tenant_id, c.id, v_reason, v_ref, v_uid);
    v_n := v_n + 1;
  end loop;
  if p_keys is not null then
    v_hmac := p_keys ->> 'phone';
    perform pg_advisory_xact_lock(hashtextextended('suppression_key:' || p_tenant_id::text || ':phone:' || v_hmac, 0));
    select * into v_last from suppression.key_events e where e.tenant_id = p_tenant_id and e.kind = 'phone' and e.key_hmac = v_hmac order by e.seq desc limit 1;
    -- a stronger entry that already stands is not weakened by an unsure one, and a repeat adds nothing
    if not (found and v_last.event = 'suppressed' and (coalesce(p_unsure, false) or v_last.reason = v_reason::text)) then
      insert into suppression.key_events (tenant_id, kind, key_hmac, key_version, event, reason, source_contact_id, created_by, last4)
      values (p_tenant_id, 'phone', v_hmac, (p_keys ->> 'version')::smallint, 'suppressed', v_reason::text, null, v_uid, case when v_n = 0 then right(v_norm, 4) end);
    end if;
    v_listed := true;
  end if;
  if v_n = 0 and not v_listed then
    perform app.phone_error('invalid');   -- nothing could be recorded: the caller must hear about it
  end if;
  return jsonb_build_object('recorded', true, 'contacts', v_n, 'listed_by_number', v_listed, 'unsure', coalesce(p_unsure, false));
end;
$$;
revoke all on function public.phone_do_not_call_record(uuid, uuid, text, jsonb, boolean) from public, anon;
grant execute on function public.phone_do_not_call_record(uuid, uuid, text, jsonb, boolean) to authenticated;
