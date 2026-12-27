-- "Did they ask not to be called?" (27 Dec 2026). A call in which that is NOT sure used to put the number on the do-not-call list, and lost its summary and visit. Now it ends as every other call and carries one open question for the
-- business (`phone_calls.refusal_check` = 'open'). While it is open no automatic call goes to that number, and Today shows it as an item of its own (`refusal_to_check`), for as long as it holds calls back. It ends ONLY by an answer of the
-- Owner or an Admin (they can read the call): 'asked' (the same entry on the do-not-call list as a clear "do not call me") or 'fine'. "Done" on the call, or on its visit, does not touch it. WhatsApp is not touched while it is open.
--   * public.phone_call_finish: the phone server hands the question over as `captured.refusal_to_check` (the place in the transcript, or '?'); it is taken out of `captured` and kept in the columns. A column, because the words of a call
--     can be erased after some days and the question must outlive them. Calls from before this migration have NULL: nobody is held back by surprise.
--   * app.refusal_to_check(tenant, number): is there an open one? By the number kept for the call (14 days, then an unsaved caller is free again) or by the person the call is tied to (until it is answered).
--   * public.call_facts (every automatic call): `can_contact` is false then, so the gate says `no_consent`. app.return_call_why (the one call back after a hang-up): 'stopped'.
--   * public.phone_call_handled, public.phone_visit_ask_close (the caller asks for another time in a later call): the number of an open question is not cleared by them. Our one call back to a person who hung up keeps a copy of the number
--     of its own (phone_call_finish), because the entry of their call goes when somebody marks it done or they are helped. public.today_summary: the item; these items do not count against the list's 20, so newer work never pushes one out.
-- Additive; an API from before it writes such calls onto the list, as before. Each patch refuses to run when the text is not the one it expects.
-- WAY BACK (a new migration): replace the inserted texts (v_new) with the old ones (v_old), then drop public.call_refusal_answer, public.call_refusal_state, the app.refusal_* functions, the index and the columns.
set local lock_timeout = '5s';

alter table public.phone_calls
  add column refusal_check text check (refusal_check is null or refusal_check in ('open', 'asked', 'fine')),
  add column refusal_line smallint check (refusal_line is null or refusal_line >= 0),
  add column refusal_answered_by uuid,
  add column refusal_answered_at timestamptz;
comment on column public.phone_calls.refusal_check is 'SAFE: a closed word: did they ask not to be called? open | asked | fine; null: no such question. CLEAN-EXEMPT: closed CHECK list';
comment on column public.phone_calls.refusal_line is 'Which line of the transcript (from 0) the question is about; null: not known';
comment on column public.phone_calls.refusal_answered_by is 'SAFE: the id of the member who answered refusal_check. CLEAN-EXEMPT: uuid';
comment on column public.phone_calls.refusal_answered_at is 'When refusal_check was answered';

create index phone_calls_refusal_open_idx on public.phone_calls (tenant_id) where refusal_check = 'open';

-- whose number is it? the one kept for the call, else the one of the person the call is tied to. No row: nobody can be called because of this call
create function app.refusal_number(p_tenant uuid, p_call uuid) returns table (phone text, listed boolean, kept boolean)
language sql stable security definer set search_path = '' as
$$
  select x.phone, x.listed, x.kept from (
    select n.caller_phone as phone, n.on_do_not_call or exists (select 1 from public.contacts k where k.tenant_id = p_tenant and k.erased_at is null and k.suppressed_at is not null and app.phone_norm(k.phone) = app.phone_norm(n.caller_phone)) as listed, true as kept
      from public.call_back_numbers n
     where n.tenant_id = p_tenant and n.call_id = p_call and n.cleared_at is null and n.caller_phone is not null and n.created_at > now() - app.call_back_days(n.why)
    union all
    select k.phone, k.suppressed_at is not null, false
      from public.phone_calls c join public.contacts k on k.tenant_id = c.tenant_id and k.id = c.contact_id
     where c.tenant_id = p_tenant and c.id = p_call and k.erased_at is null and k.phone is not null) x
   order by x.kept desc limit 1
$$;

create function app.refusal_to_check(p_tenant uuid, p_phone text) returns boolean
language sql stable security definer set search_path = '' as
$$
  select app.phone_norm(p_phone) is not null and exists (
    select 1 from public.phone_calls c
     where c.tenant_id = p_tenant and c.refusal_check = 'open' and not coalesce(c.simulated, false)
       and (exists (select 1 from public.contacts k where k.tenant_id = p_tenant and k.id = c.contact_id and k.phone is not null and app.phone_norm(k.phone) = app.phone_norm(p_phone))
            or exists (select 1 from public.call_back_numbers n where n.tenant_id = p_tenant and n.call_id = c.id and n.cleared_at is null and n.caller_phone is not null and n.created_at > now() - app.call_back_days(n.why)
                          and app.phone_norm(n.caller_phone) = app.phone_norm(p_phone))))
$$;
comment on function app.refusal_to_check(uuid, text) is 'An open call of this number in which the person perhaps asked not to be called: no automatic call until the Owner or an Admin has answered it.';

-- the open questions Today shows: every one that holds calls back, and for 7 days also one without a number (nobody is held back, the words are still to be read). Not when the number is on the do-not-call list already
create function app.today_refusals_to_check(p_tenant uuid) returns table (id uuid, customer text, at timestamptz)
language sql stable security definer set search_path = '' as
$$
  select c.id, k.full_name, coalesce(c.ended_at, c.created_at)
    from public.phone_calls c
    left join public.contacts k on k.tenant_id = c.tenant_id and k.id = c.contact_id
    left join lateral app.refusal_number(c.tenant_id, c.id) n on true
   where app.has_tenant_role(p_tenant, array['owner', 'admin']::public.app_role[])
     and c.tenant_id = p_tenant and c.refusal_check = 'open' and not coalesce(c.simulated, false) and k.erased_at is null and not coalesce(n.listed, false)
     and (n.phone is not null or c.created_at >= now() - interval '7 days')
$$;
revoke all on function app.refusal_number(uuid, uuid), app.refusal_to_check(uuid, text), app.today_refusals_to_check(uuid) from public, anon, authenticated, service_role;
grant execute on function app.today_refusals_to_check(uuid) to authenticated;   -- (public.today_summary runs as the person who asks)

-- what the call's page shows about it (Owner, Admin, Sales); null: there is no such question
create function public.call_refusal_state(p_tenant_id uuid, p_call_id uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as
$$
declare
  c public.phone_calls;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.phone_error('deny');
  end if;
  select * into c from public.phone_calls x where x.tenant_id = p_tenant_id and x.id = p_call_id;
  if not found then
    perform app.phone_error('reference');
  end if;
  if c.refusal_check is null then
    return null;
  end if;
  return jsonb_build_object('state', c.refusal_check, 'line', c.refusal_line, 'answered_at', c.refusal_answered_at,
                            'holds_calls', c.refusal_check = 'open' and not coalesce(c.simulated, false) and exists (select 1 from app.refusal_number(c.tenant_id, c.id)));
end $$;

-- the answer. 'asked': the person's own word, so the same entry as on the call itself (it cannot be taken off again); 'fine': automatic calls may go on. The same answer again replays; 'fine' may still become 'asked', never the other way
create function public.call_refusal_answer(p_tenant_id uuid, p_call_id uuid, p_answer text, p_keys jsonb default null) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_uid    uuid := auth.uid();
  c        public.phone_calls;
  n        record;
  k        record;
  v_last   suppression.key_events;
  v_listed boolean := false;
  v_saved  boolean := false;
begin
  if v_uid is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.phone_error('deny');
  end if;
  if p_answer is null or p_answer not in ('asked', 'fine')
     or (p_keys is not null and (jsonb_typeof(p_keys) <> 'object' or p_keys ? 'email' or (p_keys ->> 'phone') is null or not app.suppression_keys_ok(p_keys, '{}'::jsonb))) then
    perform app.phone_error('invalid');
  end if;
  select * into c from public.phone_calls x where x.tenant_id = p_tenant_id and x.id = p_call_id for update;
  if not found then
    perform app.phone_error('reference');
  end if;
  if c.refusal_check is null then
    perform app.phone_error('state');   -- there is no such question on this call
  end if;
  if c.refusal_check = p_answer then
    return jsonb_build_object('call_id', c.id, 'answer', c.refusal_check, 'answered_at', c.refusal_answered_at, 'on_do_not_call', null, 'replayed', true);
  end if;
  if c.refusal_check = 'asked' then
    perform app.jobs_error('stopped');   -- their own word stands
  end if;
  if p_answer = 'asked' then
    select * into n from app.refusal_number(p_tenant_id, p_call_id);
    if found then
      for k in select x.id from public.contacts x where x.tenant_id = p_tenant_id and x.erased_at is null and app.phone_norm(x.phone) = app.phone_norm(n.phone) order by x.created_at, x.id loop
        perform app.wa_suppress_contact(p_tenant_id, k.id, 'opted_out'::public.suppression_reason, 'call:' || replace(p_call_id::text, '-', ''), v_uid);
        v_saved := true;
      end loop;
      v_listed := v_saved;
      if p_keys is not null then
        perform pg_advisory_xact_lock(hashtextextended('suppression_key:' || p_tenant_id::text || ':phone:' || (p_keys ->> 'phone'), 0));
        select * into v_last from suppression.key_events e where e.tenant_id = p_tenant_id and e.kind = 'phone' and e.key_hmac = p_keys ->> 'phone' order by e.seq desc limit 1;
        if not (found and v_last.event = 'suppressed' and v_last.reason = 'opted_out') then
          insert into suppression.key_events (tenant_id, kind, key_hmac, key_version, event, reason, source_contact_id, created_by, last4)
          values (p_tenant_id, 'phone', p_keys ->> 'phone', (p_keys ->> 'version')::smallint, 'suppressed', 'opted_out', null, v_uid, case when not v_saved then right(app.phone_norm(n.phone), 4) end);
        end if;
        v_listed := true;
      end if;
      if not v_listed then
        perform app.phone_error('invalid');   -- there is a number and it could not be listed: said, never swallowed
      end if;
    end if;
  end if;
  update public.phone_calls set refusal_check = p_answer, refusal_answered_by = v_uid, refusal_answered_at = now() where id = c.id returning * into c;
  -- the number was kept for this question: gone with the answer, unless somebody still has to call back
  update public.call_back_numbers x set caller_phone = null, cleared_at = now()
   where x.tenant_id = p_tenant_id and x.call_id in (c.id, case when p_answer = 'asked' then c.returns_call_id end) and x.cleared_at is null
     and (p_answer = 'asked' or c.handled_at is not null
          or not (x.why is not null or coalesce(c.end_reason, '') = 'handover' or c.callback_at is not null or coalesce(c.captured ->> 'follow_up', c.follow_up, '') <> ''
                  or coalesce(c.captured ?| array['handover', 'visit_at', 'visit_day', 'visit_time'], false)));
  perform app.write_audit_event(p_tenant_id, 'calls.refusal_answered', 'phone_call', c.id, null, jsonb_build_object('answer', p_answer, 'on_do_not_call', v_listed));
  return jsonb_build_object('call_id', c.id, 'answer', c.refusal_check, 'answered_at', c.refusal_answered_at, 'on_do_not_call', v_listed, 'replayed', false);
end $$;
revoke all on function public.call_refusal_state(uuid, uuid), public.call_refusal_answer(uuid, uuid, text, jsonb) from public, anon;
grant execute on function public.call_refusal_state(uuid, uuid), public.call_refusal_answer(uuid, uuid, text, jsonb) to authenticated;

do $patch$
declare
  r     record;
  v_def text;
begin
  for r in select * from (values
    ('public.call_facts(uuid,uuid,text)',
     $a$'can_contact', coalesce(v_contact.id is not null and $a$,
     $b$'can_contact', coalesce(v_contact.id is not null and not app.refusal_to_check(p_tenant_id, p_number) and $b$),
    ('app.return_call_why(uuid,uuid,text,jsonb,jsonb)',
     $a$if n.on_do_not_call or app.lead_keys_blocked(p_tenant, p_keys, p_also)$a$,
     $b$if n.on_do_not_call or app.refusal_to_check(p_tenant, p_phone) or app.lead_keys_blocked(p_tenant, p_keys, p_also)$b$),
    ('public.phone_call_handled(uuid,uuid)',
     $a$where tenant_id = p_tenant_id and call_id = c.id and cleared_at is null;$a$,
     $b$where tenant_id = p_tenant_id and call_id = c.id and cleared_at is null and c.refusal_check is distinct from 'open';$b$),
    ('public.phone_call_finish(uuid,uuid,text,text,text,text,timestamptz,jsonb,text,jsonb,bigint)',
     $a$captured = p_captured, $a$,
     $b$captured = case when p_captured ? 'refusal_to_check' then nullif(p_captured - 'refusal_to_check', '{}'::jsonb) else p_captured end,
           refusal_check = case when p_captured ? 'refusal_to_check' then 'open' end,
           refusal_line = case when p_captured ->> 'refusal_to_check' ~ '^[0-9]{1,4}$' then (p_captured ->> 'refusal_to_check')::smallint end, $b$),
    ('public.phone_call_finish(uuid,uuid,text,text,text,text,timestamptz,jsonb,text,jsonb,bigint)',
     $a$  return app.phone_call_json(c, false);$a$,
     $b$  if c.refusal_check = 'open' and c.returns_call_id is not null then
    insert into public.call_back_numbers (call_id, tenant_id, caller_phone, on_do_not_call)
    select c.id, n.tenant_id, n.caller_phone, n.on_do_not_call from public.call_back_numbers n where n.tenant_id = c.tenant_id and n.call_id = c.returns_call_id and n.caller_phone is not null and n.cleared_at is null
    on conflict (call_id) do nothing;
  end if;
  return app.phone_call_json(c, false);$b$),
    ('public.phone_visit_ask_close(uuid,uuid,text,uuid)',
     $a$and call_id = o.id and cleared_at is null;$a$,
     $b$and call_id = o.id and cleared_at is null and o.refusal_check is distinct from 'open';$b$),
    ('app.phone_calls_guard()',
     $a$'heartbeat_at'];$a$,
     $b$'heartbeat_at', 'refusal_check', 'refusal_answered_by', 'refusal_answered_at'];$b$),
    ('app.phone_calls_guard()',
     $a$or (old.handled_at is not null and $a$,
     $b$or (old.refusal_check is distinct from new.refusal_check and (coalesce(old.refusal_check, 'asked') = 'asked' or coalesce(new.refusal_check, 'open') = 'open'))
            or (old.handled_at is not null and $b$),
    ('public.today_summary(uuid)',
     $a$select * from items order by at desc, id limit 20$a$,
     $b$(select * from items where kind <> 'refusal_to_check' order by at desc, id limit 20) union all (select * from items where kind = 'refusal_to_check' order by at desc, id limit 20)$b$),
    ('public.today_summary(uuid)',
     E'    select ''visit_requested'', pc.id,',
     E'    select ''refusal_to_check'', rc.id, coalesce(rc.customer, ''A caller''), null::text, ''followup_desk'', ''call'', null::bigint, rc.at, ''phone_call'', rc.id\n'
       || E'      from app.today_refusals_to_check(p_tenant_id) rc\n     where v_decider\n    union all\n    select ''visit_requested'', pc.id,')) as t(f, v_old, v_new)
  loop
    v_def := pg_get_functiondef(r.f::regprocedure);
    if (length(v_def) - length(replace(v_def, r.v_old, ''))) <> length(r.v_old) then
      raise exception '% does not read as this migration expects', r.f;
    end if;
    execute replace(v_def, r.v_old, r.v_new);
  end loop;
end
$patch$;
