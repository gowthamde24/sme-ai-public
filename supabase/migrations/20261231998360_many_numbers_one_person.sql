-- Many numbers, one verified person (18 Dec 2026; owner: "they take as many numbers as they need, with the same PAN and Aadhaar"):
--   * the one-number limit is gone: a workspace may hold as many numbers as it needs up to a PLATFORM maximum (ops.picker_settings.max_per_workspace, default 10, changed without a release by app.operator_set_number_max);
--   * the first number's first month is held at the calling-account step (migration 992650); every FURTHER number's first month (pricing.settings.extra_number_paise, Rs 499) is taken from the customer's credits when the claim starts,
--     written on the purchase (`charged_paise`), and given back if the claim fails or the number cannot be set up in 3 days; with too few credits nothing starts (SM936, "credits needed");
--   * the same person's other workspace reuses the verified VoiceLink client: public.business_client_reusable(tenant) names the client of ANOTHER workspace in which the same signed-in login is also an Owner and whose business
--     client is verified (the same person is proven by the login, never by a PAN, which we do not hold); two workspaces may now point at one client (telephony.business_clients.client_id is no longer unique).
-- Functions, one setting column and one counter column; nothing is deleted. Way back: the previous bodies (migration 988800) and `alter table telephony.business_clients add unique (client_id)` while no two rows share a client.

alter table ops.picker_settings add column max_per_workspace integer not null default 10 check (max_per_workspace between 1 and 100);
comment on column ops.picker_settings.max_per_workspace is 'SAFE: the most VoiceLink numbers one workspace may hold (platform data, set by the operator). CLEAN-EXEMPT: range CHECK';
create or replace function app.operator_set_number_max(p_max integer) returns void language sql security definer set search_path = '' as
$$ update ops.picker_settings set max_per_workspace = p_max, updated_at = now() $$;
revoke all on function app.operator_set_number_max(integer) from public, anon, authenticated, service_role;

alter table ops.number_purchases add column charged_paise bigint not null default 0 check (charged_paise >= 0);
comment on column ops.number_purchases.charged_paise is 'SAFE: the first month taken from the customer''s credits for this number when the claim started (0 for the first number of a workspace, whose month was held earlier). CLEAN-EXEMPT: range CHECK';

alter table telephony.business_clients drop constraint business_clients_client_id_key;
create index business_clients_client_idx on telephony.business_clients (client_id);

-- why a workspace cannot claim a number right now (null = it can)
create or replace function app.number_claim_reason(p_tenant_id uuid) returns text language plpgsql stable security definer set search_path = '' as
$$
declare
  v_set  ops.picker_settings;
  v_have integer;
begin
  select * into v_set from ops.picker_settings;
  if not v_set.enabled then
    return 'paused';
  end if;
  select (select count(*) from public.phone_numbers n where n.tenant_id = p_tenant_id and n.provider = 'voicelink')
       + (select count(*) from ops.number_purchases x where x.tenant_id = p_tenant_id and x.state in ('started', 'bought', 'mapped', 'routed', 'needs_team'))
    into v_have;
  if v_have >= v_set.max_per_workspace then
    return 'not_on_plan';
  end if;
  if (select count(*) from ops.number_purchases x where x.state not in ('failed', 'released') and x.created_at >= (date_trunc('day', now() at time zone 'Asia/Kolkata') at time zone 'Asia/Kolkata')) >= v_set.daily_cap then
    return 'daily_limit';
  end if;
  return null;
end $$;

-- the Owner starts a claim: every platform rule is checked here, atomically with the row that records it; a further number's first month is taken from the credits
create or replace function public.number_claim_begin(p_tenant_id uuid, p_number text, p_kind text) returns uuid language plpgsql security definer set search_path = '' as
$$
declare
  v_reason text;
  v_id     uuid;
  v_have   integer;
  v_price  bigint := (select s.extra_number_paise from pricing.settings s);
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform app.phone_error('deny');
  end if;
  perform app.require_aal2();
  if p_number is null or p_number !~ '^\+91[0-9]{10}$' or p_kind is null or p_kind not in ('mobile', 'landline') then
    perform app.phone_error('invalid');
  end if;
  perform 1 from public.tenants t where t.id = p_tenant_id for update;   -- one claim at a time per workspace: two clicks cannot both pass the checks
  v_reason := app.number_claim_reason(p_tenant_id);
  if v_reason = 'paused' then
    raise exception 'numbers cannot be added now' using errcode = 'SM933';
  elsif v_reason = 'not_on_plan' then
    raise exception 'number limit reached' using errcode = 'SM931';
  elsif v_reason = 'daily_limit' then
    raise exception 'daily limit' using errcode = 'SM934';
  end if;
  if exists (select 1 from ops.number_purchases x where x.number = p_number and x.state not in ('failed', 'released')) or exists (select 1 from public.phone_numbers n where n.number = p_number) then
    raise exception 'number taken' using errcode = 'SM935';
  end if;
  select (select count(*) from public.phone_numbers n where n.tenant_id = p_tenant_id and n.provider = 'voicelink')
       + (select count(*) from ops.number_purchases x where x.tenant_id = p_tenant_id and x.state in ('started', 'bought', 'mapped', 'routed', 'needs_team'))
    into v_have;
  if v_have = 0 or exists (select 1 from public.tenants t where t.id = p_tenant_id and t.billing_exempt) then
    v_price := 0;   -- the first number's month was held at the calling-account step; an exempt workspace pays nothing
  elsif pricing.balance_of(p_tenant_id) < v_price or pricing.spend(p_tenant_id, v_price) > 0 then
    raise exception 'credits needed' using errcode = 'SM936';
  end if;
  insert into ops.number_purchases (tenant_id, requested_by, number, kind, charged_paise) values (p_tenant_id, auth.uid(), p_number, p_kind, v_price) returning id into v_id;
  if v_price > 0 then
    insert into pricing.usage (tenant_id, kind, ref, half_minutes, included_half, charged_paise, shortfall_paise) values (p_tenant_id, 'number_reserved', v_id, 0, 0, v_price, 0);
  end if;
  perform app.write_audit_event(p_tenant_id, 'number.claim_started', 'workspace', p_tenant_id, null, jsonb_build_object('kind', p_kind));
  return v_id;
end $$;

-- how far the claim got; a failed claim gives a further number's first month back, once
create or replace function public.number_claim_finish(p_id uuid, p_state text, p_reason text default null, p_cost_paise bigint default null, p_order_number text default null) returns void language plpgsql security definer set search_path = '' as
$$
declare
  r ops.number_purchases;
begin
  select * into r from ops.number_purchases x where x.id = p_id;
  if not found or auth.uid() is null or not app.has_tenant_role(r.tenant_id, array['owner']::public.app_role[]) then
    perform app.phone_error('deny');
  end if;
  if p_state is null or p_state not in ('bought', 'mapped', 'routed', 'failed') or r.state in ('attached', 'failed') then
    perform app.phone_error('state');
  end if;
  update ops.number_purchases set state = p_state, reason = coalesce(p_reason, reason), cost_paise = coalesce(p_cost_paise, cost_paise), order_number = coalesce(p_order_number, order_number), updated_at = now() where id = p_id;
  if p_state = 'failed' then
    if r.charged_paise > 0 then
      perform pricing.credit(r.tenant_id, 'refund', 'nclaim:' || p_id::text, r.charged_paise);
    end if;
    perform app.write_audit_event(r.tenant_id, 'number.claim_failed', 'workspace', r.tenant_id, null, jsonb_build_object('reason', coalesce(p_reason, 'unknown')));
  end if;
end $$;

-- 3 days without a working number: the first month goes back (the held first month of a workspace's first number, or the further number's charge) and the purchase ends in "released"
create or replace function public.number_claim_release_system(p_id uuid) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  r ops.number_purchases;
  v_amount bigint := 0;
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
  if r.charged_paise > 0 then
    v_amount := r.charged_paise;
    perform pricing.credit(r.tenant_id, 'refund', 'nfail:' || r.id::text, v_amount);
  else
    select l.amount_paise into v_amount from telephony.line_reserves l where l.tenant_id = r.tenant_id and l.state = 'applied' and l.amount_paise > 0 for update;
    if found then
      perform pricing.credit(r.tenant_id, 'refund', 'nfail:' || r.id::text, v_amount);
      update telephony.line_reserves set state = 'refunded', closed_at = now(), reason = 'number_failed' where tenant_id = r.tenant_id;
    else
      v_amount := 0;
    end if;
  end if;
  update ops.number_purchases set state = 'released', reason = 'not_set_up', updated_at = now() where id = p_id;
  perform app.write_audit_event(r.tenant_id, 'number.released', 'workspace', r.tenant_id, null, jsonb_build_object('reason', 'not_set_up'));
  return jsonb_build_object('released', true, 'replayed', false, 'refunded_paise', coalesce(v_amount, 0));
end $$;

-- the client of ANOTHER workspace of the same signed-in Owner whose business client is verified (the same login = the same person), or null; oldest first
create or replace function public.business_client_reusable(p_tenant_id uuid) returns integer language plpgsql stable security definer set search_path = '' as
$$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return (select b.client_id
            from telephony.business_clients b
            join public.memberships m on m.tenant_id = b.tenant_id and m.user_id = auth.uid() and m.role = 'owner'
           where b.tenant_id <> p_tenant_id and b.state = 'verified'
           order by b.created_at limit 1);
end $$;
revoke all on function public.business_client_reusable(uuid) from public, anon;
grant execute on function public.business_client_reusable(uuid) to authenticated;

-- the list also carries what a number costs a month and until when it is paid (the monthly rent job fills paid_until once NUMBER_RENT is on; until then it is null)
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
           n.label, n.created_at,
           coalesce(r.price_paise, (select s.extra_number_paise from pricing.settings s)) as monthly_price_paise,
           r.paid_until
      from public.phone_numbers n
      left join ops.number_purchases x on x.number = n.number and x.state = 'attached'
      left join pricing.number_rent r on r.phone_number_id = n.id
     where n.tenant_id = p_tenant_id and n.provider = 'voicelink'
    union all
    select null::uuid, x.number, x.kind, 'getting_ready',
           case when x.state = 'needs_team' then 'we_are_on_it' else 'setting_up' end, 'VoiceLink', x.created_at,
           (select s.extra_number_paise from pricing.settings s), null::timestamptz
      from ops.number_purchases x where x.tenant_id = p_tenant_id and x.state in ('started', 'bought', 'mapped', 'routed', 'needs_team')) t), '[]'::jsonb);
end $$;

-- the assistant status also says how the phone number stands: none, getting_ready (bought and being set up, or waiting for the phone network to switch it on) or ready (a working call proved it, or it is a WhatsApp account); `phone_number_ok` is unchanged
do $patch$
declare
  v_def text := pg_get_functiondef('app.assistant_facts(uuid)'::regprocedure);
  v_old text := E'\'voice_saved\',';
  v_new text := E'\'phone_number_state\', (case'
    || E' when exists (select 1 from public.phone_numbers n where n.tenant_id = p_tenant and n.activated_at is not null) or exists (select 1 from integrations.whatsapp_accounts a where a.tenant_id = p_tenant and a.status = \'active\') then \'ready\''
    || E' when exists (select 1 from public.phone_numbers n where n.tenant_id = p_tenant) or exists (select 1 from ops.number_purchases x where x.tenant_id = p_tenant and x.state in (\'started\', \'bought\', \'mapped\', \'routed\', \'attached\', \'needs_team\')) then \'getting_ready\''
    || E' else \'none\' end),\n    \'voice_saved\',';
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'assistant_facts has changed: the phone number state no longer fits';
  end if;
  execute replace(v_def, v_old, v_new);
end $patch$;
