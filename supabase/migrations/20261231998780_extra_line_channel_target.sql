-- A paid extra line made true at the phone company (23 Dec 2026; owner: shops may buy a second channel, "they might have 2 employees"). EXTRA_LINES stays off.
-- The VoiceLink adapter (app/extra_lines/channel.py) sets the shop's client to the channels it should hold, after reading the client back and comparing; it needs ONE number
-- from the database, the same in the API (the Owner's purchase) and in the worker (retry, give back), and how many calls the shop has right now (never below them).
--
-- public.extra_lines_channel_target(tenant) (the worker's scheduler account, or the shop's Owner): {target, live}
--   target = 1 (every shop's own channel, in the number's price) + its extra lines that hold or are getting a channel (not ended; channel pending or bought);
--   live   = the shop's calls going on now (app.phone_call_is_live: the same rule as the call limit);
--   numbers = the digits of the shop's VoiceLink numbers (the adapter raises only the client that really holds them; 23 Dec: our table and VoiceLink differed for the practice workspace).
-- The owner's price and rule (23 Dec 2026): an extra channel is Rs 199 a month (199 credits) from the shop's credits, and every shop has ONE channel included, whatever
-- the number of its numbers (all numbers of a shop share its client's channels):
--   ops.line_settings: price_paise 19900 (was 14900), included_per_number and included_per_new_number 1 (was 2 and 1);
--   app.included_lines(tenant): 1 for a shop with at least one number, else 0 (was the sum per number, 2 for the numbers attached before 26 Nov).
--   Number rent does not read either (pricing.settings.extra_number_paise), and no extra line exists yet (EXTRA_LINES is off), so no shop is charged differently today.
-- Review of #1736 (planner, 23 Dec): no line ever waits. A purchase works at once, or the money goes back at once; only an UNKNOWN answer (timeout, 5xx, a read-back not
-- showing it yet) puts the line in a short 'checking' state, which the worker settles within 15 minutes (confirmed, or put back and refunded; a cancel while checking: refunded).
--   pricing.extra_lines.channel_state gains 'checking' (+ checking_since). The line does not count for calls until 'bought'.
--   channel_ref says what we did at VoiceLink: vl-add-chN (we raised the client to N), vl-had-chN (it already held N: nothing written), vl-try-chN (a raise to N whose
--   answer is unknown). A give-back lowers the client by ONE only for vl-add (or a vl-try that shows): channels raised by hand are never taken back.
--   One lock per shop, shared by the API and the worker (never a held transaction): telephony.business_clients.channel_lease / channel_lease_until, taken by
--   public.extra_lines_channel_lease(tenant, holder, seconds) and freed by public.extra_lines_channel_unlease(tenant, holder). Server identities only.
--   public.extra_line_channel_checking(id, ref): pending -> checking (server identities). extra_line_channel_result now also settles a 'checking' line.
--   extra_lines_renew also lists 'checking' lines (with their ref, cancel flag and age) and gives the ref of each line to give back.
--   public.extra_lines_channel_shops(): the shops whose client should hold extra channels, for the worker's daily comparison with VoiceLink (scheduler only).
--   The target also gives the shop's VoiceLink client (verified business client), so the worker needs no Owner-only read.
-- No new table, no setting, no new error code.
-- Way back: drop function public.extra_lines_channel_target(uuid), public.extra_lines_channel_lease(uuid,uuid,integer), public.extra_lines_channel_unlease(uuid,uuid),
-- public.extra_line_channel_checking(uuid,text), public.extra_lines_channel_shops(); patch extra_line_channel_result and extra_lines_renew back (v_new -> v_old, exactly once);
-- alter table telephony.business_clients drop column channel_lease, drop column channel_lease_until; alter table pricing.extra_lines drop column checking_since and put the
-- channel_state check back without 'checking' (only while no line is 'checking'); update ops.line_settings set price_paise = 14900, included_per_number = 2, included_per_new_number = 1;
-- patch app.included_lines back (replace v_new with v_old, exactly once).

create function public.extra_lines_channel_target(p_tenant_id uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
  if auth.uid() is null or p_tenant_id is null or not (app.is_scheduler() or app.is_billing_webhook() or app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[])) then
    perform pricing.deny();
  end if;
  return jsonb_build_object(
    'target', 1 + (select count(*)::integer from pricing.extra_lines x where x.tenant_id = p_tenant_id and x.status <> 'ended' and x.channel_state in ('pending', 'checking', 'bought')),
    'client_id', (select b.client_id from telephony.business_clients b where b.tenant_id = p_tenant_id and b.state = 'verified'),
    'live', (select count(*)::integer from public.phone_calls c where c.tenant_id = p_tenant_id and app.phone_call_is_live(c)),
    'numbers', coalesce((select jsonb_agg(regexp_replace(n.number, '[^0-9]', '', 'g') order by n.created_at) from public.phone_numbers n where n.tenant_id = p_tenant_id and n.provider = 'voicelink'), '[]'::jsonb));
end;
$$;
comment on function public.extra_lines_channel_target(uuid) is 'How many channels the shop''s phone-company client should hold (1 + its extra lines that hold or are getting one), its client and how many calls it has now. Worker, billing account or Owner.';
revoke all on function public.extra_lines_channel_target(uuid) from public, anon, service_role;
grant execute on function public.extra_lines_channel_target(uuid) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ checking, the lock, the daily comparison
alter table pricing.extra_lines drop constraint extra_lines_channel_state_check;
alter table pricing.extra_lines add constraint extra_lines_channel_state_check check (channel_state in ('pending', 'checking', 'bought', 'failed', 'released'));
alter table pricing.extra_lines add column checking_since timestamptz;
comment on column pricing.extra_lines.checking_since is 'When the phone company''s answer about this line''s channel became unknown (the worker settles it within 15 minutes).';

alter table telephony.business_clients add column channel_lease uuid, add column channel_lease_until timestamptz;
comment on column telephony.business_clients.channel_lease is 'Who is changing this client''s channels now (a random id of one API or worker step), so two changes never overwrite each other.';
comment on column telephony.business_clients.channel_lease_until is 'When that lock lapses by itself (a step that died never blocks the shop for long).';

create function public.extra_lines_channel_lease(p_tenant_id uuid, p_holder uuid, p_seconds integer default 60) returns boolean
language plpgsql security definer set search_path = '' as $$
declare
  v_got boolean;
begin
  if auth.uid() is null or not (app.is_scheduler() or app.is_billing_webhook()) then
    perform pricing.deny();
  end if;
  if p_tenant_id is null or p_holder is null or p_seconds is null or p_seconds not between 5 and 300 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  update telephony.business_clients b set channel_lease = p_holder, channel_lease_until = now() + make_interval(secs => p_seconds)
   where b.tenant_id = p_tenant_id and (b.channel_lease is null or b.channel_lease = p_holder or b.channel_lease_until <= now())
  returning true into v_got;
  return coalesce(v_got, false);
end $$;
comment on function public.extra_lines_channel_lease(uuid, uuid, integer) is 'Takes the shop''s channel lock for a few seconds (true) or says another step holds it (false). Worker or billing account.';
revoke all on function public.extra_lines_channel_lease(uuid, uuid, integer) from public, anon, service_role;
grant execute on function public.extra_lines_channel_lease(uuid, uuid, integer) to authenticated;

create function public.extra_lines_channel_unlease(p_tenant_id uuid, p_holder uuid) returns void
language plpgsql security definer set search_path = '' as $$
begin
  if auth.uid() is null or not (app.is_scheduler() or app.is_billing_webhook()) then
    perform pricing.deny();
  end if;
  update telephony.business_clients b set channel_lease = null, channel_lease_until = null where b.tenant_id = p_tenant_id and b.channel_lease = p_holder;
end $$;
comment on function public.extra_lines_channel_unlease(uuid, uuid) is 'Frees the shop''s channel lock, only by the step that holds it. Worker or billing account.';
revoke all on function public.extra_lines_channel_unlease(uuid, uuid) from public, anon, service_role;
grant execute on function public.extra_lines_channel_unlease(uuid, uuid) to authenticated;

create function public.extra_line_channel_checking(p_id uuid, p_ref text default null) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  r pricing.extra_lines;
begin
  if auth.uid() is null or not (app.is_scheduler() or app.is_billing_webhook()) then
    perform pricing.deny();
  end if;
  if p_id is null or (p_ref is not null and p_ref !~ '^vl-try-ch[0-9]{1,3}$') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  update pricing.extra_lines x set channel_state = 'checking', checking_since = coalesce(x.checking_since, now()), channel_ref = coalesce(p_ref, x.channel_ref), updated_at = now()
   where x.id = p_id and x.channel_state in ('pending', 'checking') returning * into r;
  if not found then
    select * into r from pricing.extra_lines x where x.id = p_id;
    if not found then
      raise exception 'no such line' using errcode = 'SM958';
    end if;
    return app.extra_line_json(r, true);
  end if;
  return app.extra_line_json(r, false);
end $$;
comment on function public.extra_line_channel_checking(uuid, text) is 'The phone company''s answer about a paid line''s channel is unknown: the line waits up to 15 minutes in ''checking'' (not counted, not refunded yet). Worker or billing account.';
revoke all on function public.extra_line_channel_checking(uuid, text) from public, anon, service_role;
grant execute on function public.extra_line_channel_checking(uuid, text) to authenticated;

create function public.extra_lines_channel_shops() returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
  if not app.is_scheduler() then
    perform pricing.deny();
  end if;
  return coalesce((select jsonb_agg(distinct x.tenant_id) from pricing.extra_lines x where x.status <> 'ended' and x.channel_state in ('checking', 'bought')), '[]'::jsonb);
end $$;
comment on function public.extra_lines_channel_shops() is 'The shops whose phone-company client should hold extra channels now: the worker compares them with VoiceLink once a day. Scheduler only.';
revoke all on function public.extra_lines_channel_shops() from public, anon, service_role;
grant execute on function public.extra_lines_channel_shops() to authenticated;

do $patch$
declare
  v_def text;
  v_old text;
  v_new text;
begin
  v_def := pg_get_functiondef('public.extra_line_channel_result(uuid,boolean,text)'::regprocedure);
  v_old := $q$if r.channel_state <> 'pending' then$q$;
  v_new := $q$if r.channel_state not in ('pending', 'checking') then   -- 998780: a 'checking' line is settled too$q$;
  if position('998780' in v_def) > 0 or (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'extra channel: extra_line_channel_result is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);

  v_def := pg_get_functiondef('public.extra_lines_renew(integer)'::regprocedure);
  v_old := $q$'release', coalesce((select jsonb_agg(jsonb_build_object('id', x.id, 'tenant_id', x.tenant_id)) from (select e.id, e.tenant_id from pricing.extra_lines e where e.status = 'ended' and e.channel_state = 'bought' order by e.ended_at limit 50) x), '[]'::jsonb));$q$;
  v_new := $q$'release', coalesce((select jsonb_agg(jsonb_build_object('id', x.id, 'tenant_id', x.tenant_id, 'ref', x.channel_ref)) from (select e.id, e.tenant_id, e.channel_ref from pricing.extra_lines e where e.status = 'ended' and e.channel_state = 'bought' order by e.ended_at limit 50) x), '[]'::jsonb),
    -- 998780: the lines whose channel answer is unknown, for the worker to settle (confirmed, or put back and refunded after 15 minutes or a cancel)
    'checking', coalesce((select jsonb_agg(jsonb_build_object('id', x.id, 'tenant_id', x.tenant_id, 'ref', x.channel_ref, 'cancelled', x.cancel_at_period_end or x.status = 'ended',
                                                               'expired', x.checking_since <= now() - interval '15 minutes')) from (select c.id, c.tenant_id, c.channel_ref, c.cancel_at_period_end, c.status, c.checking_since from pricing.extra_lines c where c.channel_state = 'checking' order by c.checking_since limit 50) x), '[]'::jsonb));$q$;
  if position('998780' in v_def) > 0 or (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'extra channel: extra_lines_renew is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

-- ------------------------------------------------------------------------------------------------------------------------------ the price and one included channel per shop
update ops.line_settings set price_paise = 19900, included_per_number = 1, included_per_new_number = 1, updated_at = now() where only_row;

do $patch$
declare
  v_def text := pg_get_functiondef('app.included_lines(uuid)'::regprocedure);
  v_old constant text := $q$select coalesce(sum(coalesce(n.included_lines, (select s.included_per_number from ops.line_settings s))), 0)::integer from public.phone_numbers n where n.tenant_id = p_tenant$q$;
  v_new constant text := $q$select case when exists (select 1 from public.phone_numbers n where n.tenant_id = p_tenant) then 1 else 0 end   -- 998780: one channel per shop, its numbers share it$q$;
begin
  if position('998780' in v_def) > 0 then
    raise exception 'extra channel: app.included_lines already counts one per shop';
  end if;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'extra channel: app.included_lines is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;
