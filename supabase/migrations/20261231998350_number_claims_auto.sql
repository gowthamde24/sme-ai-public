-- Numbers finish by themselves (18 Dec 2026). The first real purchase on production was bought and paid, and stopped at "mapped" because the routing to our bot failed (a bot belongs to ONE VoiceLink client);
-- nothing finished it and nobody was told. Now:
--   * a purchase that did not reach "attached" is picked up by the worker (scheduler account only), retried with a back-off, and ends in "attached" or in "needs_team" (a plain state staff can see);
--   * the number's line row gets `activated_at` only when a WORKING call leg proves the phone network switched the number on (set by the API, never by an event that only says a call was tried);
--   * the numbers list says "getting ready" (and why) until then, and "needs help" for a purchase the team must look at;
--   * staff alerts (derived from these rows, like the no-free-channels one): a paid purchase stuck for 30 minutes or in needs_team, a purchase never recorded after the buy, and a business waiting for a channel for more than 15 minutes.
-- Functions only, two columns and one wider state list; nothing is deleted and no data is changed except `activated_at`'s back-fill. Way back: the previous bodies (migrations 988800, 992790) and the columns can stay unused.

alter table ops.number_purchases drop constraint number_purchases_state_check;
alter table ops.number_purchases add constraint number_purchases_state_check check (state in ('started', 'bought', 'mapped', 'routed', 'attached', 'failed', 'needs_team', 'released'));
alter table ops.number_purchases add column attempts integer not null default 0 check (attempts >= 0);
alter table ops.number_purchases add column last_attempt_at timestamptz;
alter table ops.number_purchases add column needs_team_since timestamptz;
comment on column ops.number_purchases.attempts is 'SAFE: how many times the worker tried to finish the set-up. CLEAN-EXEMPT: counter';
comment on column ops.number_purchases.last_attempt_at is 'SAFE: when the worker last tried (also the lease: one runner owns a purchase per waiting window). CLEAN-EXEMPT: timestamp';
comment on column ops.number_purchases.needs_team_since is 'SAFE: when the purchase first needed the team (the 3 days before a refund and release are counted from here). CLEAN-EXEMPT: timestamp';

alter table public.phone_numbers add column activated_at timestamptz;
comment on column public.phone_numbers.activated_at is 'SAFE: when a working call leg first used this number (proof the phone network switched it on); null until then. CLEAN-EXEMPT: timestamp';
-- a number that was not bought through the picker (Customer Zero, the demos) works by definition: the first call it took, else when its row was made
update public.phone_numbers n set activated_at = coalesce((select min(c.created_at) from public.phone_calls c where c.line_id = n.id), n.created_at)
 where n.activated_at is null and not exists (select 1 from ops.number_purchases x where x.number = n.number);
-- a number the picker bought: proven only if a call already used it
update public.phone_numbers n set activated_at = (select min(c.created_at) from public.phone_calls c where c.line_id = n.id)
 where n.activated_at is null and exists (select 1 from ops.number_purchases x where x.number = n.number);

-- the worker's list, and its LEASE: what it returns it also claims (the try is stamped in the same statement, rows another runner holds are skipped), so two runners never work on the same purchase in the same waiting window.
-- Due: every 2 minutes in the first hour, 15 minutes up to a day, then hourly; a needs_team one once a day, for 7 days. A line the audio guard switched off (`bad_audio`) is never listed: the team looks at it.
create or replace function public.number_claims_stuck(p_limit integer default 20) returns jsonb language plpgsql volatile security definer set search_path = '' as
$$
declare
  v_out jsonb;
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  with due as (
    select x.id from ops.number_purchases x
     where x.state in ('bought', 'mapped', 'routed', 'needs_team')
       and x.reason is distinct from 'bad_audio'
       and x.created_at > now() - interval '8 days'
       and x.updated_at <= now() - interval '2 minutes'
       and (x.last_attempt_at is null
            or now() - x.last_attempt_at >= case when x.state = 'needs_team' then interval '1 day'
                                                 when now() - x.created_at < interval '1 hour' then interval '2 minutes'
                                                 when now() - x.created_at < interval '24 hours' then interval '15 minutes'
                                                 else interval '1 hour' end)
     order by x.created_at limit least(greatest(coalesce(p_limit, 20), 1), 100)
       for update skip locked
  ), claimed as (
    update ops.number_purchases x set last_attempt_at = now() from due where x.id = due.id
    returning x.id, x.tenant_id, x.number, x.kind, x.state, x.attempts, x.created_at, x.needs_team_since
  )
  select coalesce(jsonb_agg(jsonb_build_object('id', c.id, 'tenant_id', c.tenant_id, 'number', c.number, 'kind', c.kind, 'state', c.state, 'attempts', c.attempts,
                                               'age_minutes', (extract(epoch from now() - c.created_at) / 60)::integer,
                                               'needs_team_minutes', case when c.needs_team_since is null then null else (extract(epoch from now() - c.needs_team_since) / 60)::integer end,
                                               'client_id', (select b.client_id from telephony.business_clients b where b.tenant_id = c.tenant_id)) order by c.created_at), '[]'::jsonb)
    into v_out from claimed c;
  return v_out;
end $$;
revoke all on function public.number_claims_stuck(integer) from public, anon;
grant execute on function public.number_claims_stuck(integer) to authenticated;

-- the worker records how far a retry got (never moves an attached or failed purchase)
create or replace function public.number_claim_progress(p_id uuid, p_state text, p_reason text default null) returns void language plpgsql security definer set search_path = '' as
$$
declare
  r ops.number_purchases;
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  select * into r from ops.number_purchases x where x.id = p_id for update;
  if not found or p_state is null or p_state not in ('bought', 'mapped', 'routed', 'needs_team') or r.state not in ('bought', 'mapped', 'routed', 'needs_team') then
    perform app.phone_error('state');
  end if;
  if p_reason is not null and p_reason !~ '^[a-z_]{1,40}$' then
    perform app.phone_error('invalid');
  end if;
  update ops.number_purchases set state = p_state, reason = coalesce(p_reason, reason), attempts = attempts + 1, last_attempt_at = now(), updated_at = now(),
         needs_team_since = case when p_state = 'needs_team' then coalesce(needs_team_since, now()) else null end where id = p_id;
  if p_state = 'needs_team' and r.state <> 'needs_team' then
    perform app.write_audit_event(r.tenant_id, 'number.needs_team', 'workspace', r.tenant_id, null, jsonb_build_object('reason', coalesce(p_reason, 'unknown')));
  end if;
end $$;
revoke all on function public.number_claim_progress(uuid, text, text) from public, anon;
grant execute on function public.number_claim_progress(uuid, text, text) to authenticated;

-- the same attach as the Owner's (number_claim_attach), for the worker: the number works at VoiceLink (bought, given to the business's client, pointed at its bot) and becomes the workspace's line; safe to repeat
create or replace function public.number_claim_attach_system(p_id uuid) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  r ops.number_purchases;
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  select * into r from ops.number_purchases x where x.id = p_id for update;
  if not found then
    perform app.phone_error('state');
  end if;
  if r.state = 'attached' then
    return jsonb_build_object('attached', true, 'replayed', true);
  end if;
  if r.state <> 'routed' then
    perform app.phone_error('state');
  end if;
  insert into public.phone_numbers (tenant_id, number, label, inbound_on, provider, included_lines)
  select r.tenant_id, r.number, 'VoiceLink', exists (select 1 from telephony.business_clients b where b.tenant_id = r.tenant_id and b.state = 'verified'), 'voicelink', (select s.included_per_new_number from ops.line_settings s)
   where not exists (select 1 from public.phone_numbers n where n.number = r.number);
  update ops.number_purchases set state = 'attached', updated_at = now() where id = p_id;
  perform app.write_audit_event(r.tenant_id, 'number.claimed', 'workspace', r.tenant_id, null, jsonb_build_object('kind', r.kind));
  return jsonb_build_object('attached', true, 'replayed', false);
end $$;
revoke all on function public.number_claim_attach_system(uuid) from public, anon;
grant execute on function public.number_claim_attach_system(uuid) to authenticated;

-- after 3 days without a working number the first month goes back to the customer and the number is given back to VoiceLink by the worker (the API calls the release); the purchase ends in "released"
create or replace function public.number_claim_release_system(p_id uuid) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  r ops.number_purchases;
  v_amount bigint;
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  select * into r from ops.number_purchases x where x.id = p_id for update;
  if not found or r.state not in ('needs_team', 'released') then
    perform app.phone_error('state');
  end if;
  if r.state = 'released' then
    return jsonb_build_object('released', true, 'replayed', true);
  end if;
  -- only a purchase that never became a working line: not one that was attached (a bad_audio number is in use and stays with the team), and 3 days after it first needed the team
  if r.reason = 'bad_audio' or exists (select 1 from public.phone_numbers n where n.number = r.number) or coalesce(r.needs_team_since, r.updated_at) > now() - interval '3 days' then
    perform app.phone_error('state');
  end if;
  select l.amount_paise into v_amount from telephony.line_reserves l where l.tenant_id = r.tenant_id and l.state = 'applied' and l.amount_paise > 0 for update;
  if found then
    perform pricing.credit(r.tenant_id, 'refund', 'nfail:' || r.id::text, v_amount);
    update telephony.line_reserves set state = 'refunded', closed_at = now(), reason = 'number_failed' where tenant_id = r.tenant_id;
  end if;
  update ops.number_purchases set state = 'released', reason = 'not_set_up', updated_at = now() where id = p_id;
  perform app.write_audit_event(r.tenant_id, 'number.released', 'workspace', r.tenant_id, null, jsonb_build_object('reason', 'not_set_up'));
  return jsonb_build_object('released', true, 'replayed', false, 'refunded_paise', coalesce(v_amount, 0));
end $$;
revoke all on function public.number_claim_release_system(uuid) from public, anon;
grant execute on function public.number_claim_release_system(uuid) to authenticated;

-- a working call leg used this number: the phone network has switched it on (set once, never moved back)
create or replace function public.number_activated(p_number text) returns boolean language plpgsql security definer set search_path = '' as
$$
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  if p_number is null or p_number !~ '^\+[0-9]{10,15}$' then
    perform app.phone_error('invalid');
  end if;
  update public.phone_numbers set activated_at = now() where number = p_number and activated_at is null;
  return found;
end $$;
revoke all on function public.number_activated(text) from public, anon;
grant execute on function public.number_activated(text) to authenticated;

-- a call arrived on a number whose audio is not the A-law VoiceLink is supposed to send (a bot made by the API takes VoiceLink's default): the number takes no calls (they would hear noise), the purchase goes to needs_team with the closed reason `bad_audio`, and the staff alert fires
create or replace function public.number_audio_refused(p_number text) returns boolean language plpgsql security definer set search_path = '' as
$$
declare
  v_tenant uuid;
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  if p_number is null or p_number !~ '^\+[0-9]{10,15}$' then
    perform app.phone_error('invalid');
  end if;
  update public.phone_numbers set inbound_on = false where number = p_number and inbound_on and provider = 'voicelink' returning tenant_id into v_tenant;
  if v_tenant is null then
    return false;
  end if;
  update ops.number_purchases set state = 'needs_team', reason = 'bad_audio', needs_team_since = coalesce(needs_team_since, now()), updated_at = now() where number = p_number and state = 'attached';
  perform app.write_audit_event(v_tenant, 'number.needs_team', 'workspace', v_tenant, null, jsonb_build_object('reason', 'bad_audio'));
  return true;
end $$;
revoke all on function public.number_audio_refused(text) from public, anon;
grant execute on function public.number_audio_refused(text) to authenticated;

-- the list: "getting ready" (with the reason: activation_pending, setting_up, or we_are_on_it for a purchase the team looks at) until a working call proves the number; the state word stays one the web already knows; every other row is as before
create or replace function public.numbers_list(p_tenant_id uuid) returns jsonb language plpgsql stable security definer set search_path = '' as
$$
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_tenant_member(p_tenant_id) then
    perform app.phone_error('deny');
  end if;
  return coalesce((select jsonb_agg(row_to_json(t)::jsonb order by t.created_at) from (
    select n.id, n.number, coalesce(x.kind, 'mobile') as kind,
           case when x.id is not null and n.activated_at is null then 'getting_ready' when n.inbound_on then 'calls_on' else 'calls_off' end as state,
           case when x.id is not null and n.activated_at is null then 'activation_pending' end as ready_hint,
           n.label, n.created_at
      from public.phone_numbers n left join ops.number_purchases x on x.number = n.number and x.state = 'attached'
     where n.tenant_id = p_tenant_id and n.provider = 'voicelink'
    union all
    select null::uuid, x.number, x.kind, 'getting_ready',
           case when x.state = 'needs_team' then 'we_are_on_it' else 'setting_up' end, 'VoiceLink', x.created_at
      from ops.number_purchases x where x.tenant_id = p_tenant_id and x.state in ('started', 'bought', 'mapped', 'routed', 'needs_team')) t), '[]'::jsonb);
end $$;

-- the staff alerts
do $patch$
declare
  v_def text := pg_get_functiondef('admin.computed_alerts(text)'::regprocedure);
  v_old text := E'\n  ) x\n';
  v_new text := E'\n    union all\n'
    || E'    select 10, jsonb_build_object(''id'', md5(''number_setup_stuck'')::uuid, ''kind'', ''number_setup_stuck'', ''severity'', ''over'', ''title'', ''A phone number is bought but not working yet'',\n'
    || E'             ''detail'', c.n || '' number(s) were bought and paid but their set-up has not finished for more than 30 minutes (or needs the team). The worker keeps trying; look at the number in the VoiceLink portal if it stays.'',\n'
    || E'             ''created_at'', app.outbox_now(), ''acknowledged'', false)\n'
    || E'      from (select count(*) as n from ops.number_purchases x where (x.state in (''bought'', ''mapped'', ''routed'') and x.created_at < now() - interval ''30 minutes'') or x.state = ''needs_team'' or (x.state = ''started'' and x.created_at < now() - interval ''15 minutes'')) c\n'
    || E'     where p_role in (''owner'', ''support'') and c.n > 0\n'
    || E'    union all\n'
    || E'    select 11, jsonb_build_object(''id'', md5(''channel_wait_long'')::uuid, ''kind'', ''channel_wait_long'', ''severity'', ''over'', ''title'', ''A business has waited for a phone line for over 15 minutes'',\n'
    || E'             ''detail'', c.n || '' business(es) have been waiting for a free VoiceLink channel for more than 15 minutes. Buy a channel at VoiceLink (Buy DIDs and Channels > add a channel); they continue by themselves.'',\n'
    || E'             ''created_at'', app.outbox_now(), ''acknowledged'', false)\n'
    || E'      from (select count(*) as n from telephony.line_waits w where w.created_at < now() - interval ''15 minutes'') c\n'
    || E'     where p_role in (''owner'', ''support'') and c.n > 0\n'
    || E'  ) x\n';
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'computed_alerts has changed: the number alerts no longer fit';
  end if;
  execute replace(v_def, v_old, v_new);
end $patch$;
