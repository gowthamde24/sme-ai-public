-- Number renewal, part 4 (31 Dec 2026): the customer's own buttons. "Stop renewing" / "Keep renewing" and "Renew now" (owner's decision 30 Dec 2026).
--
--   public.number_renewal_set(t, number id, renew)  Owner + second factor. Stops or keeps the automatic monthly renewal from the credits. A number that is
--       waiting for credits (grace or held) cannot stop renewing (SM976: add credits first; the same words as the web's ren.err.held). No rent row (rent not
--       switched on, or never seeded): SM977.
--   public.number_renew_now(t, number id)           Owner + second factor. Takes the month NOW from the credits, the whole price or nothing (SM978 with the
--       amount missing). A grace or held number is active again at once, paid one month from now; an active one due within 7 days is paid one month
--       further (from its paid-until date: no day lost); one paid more than 7 days ahead takes nothing (a second press, two tabs, or the automatic rent at
--       the same moment: one month only; the row lock orders them). Renewing also means keep renewing. One statement line per press that takes money.
--   app.number_plan_json(number id): the shape the web already reads (lib/phone-picker/renewal.ts, parsePlanned): id, number, type, lifecycle
--       (active | ending | held), renewal (on | off), renews_on / ends_on (India dates), rent_text, plus rent_paise, paid_until, rent_state
--       (active | due_soon | grace | held | released) and release_on (India date, held or stopped).
-- Both refuse (SM979, 'released') a number that is released, whose business is archived, or that is past its VoiceLink end as last read (998899's
-- ops.voicelink_expiries): never a charge or a promise for a dead number (money review M6).
-- Nothing here releases a number (part 5, behind its own switch, off) and nothing pays VoiceLink.
-- Way back: drop function public.number_renew_now(uuid, uuid); drop function public.number_renewal_set(uuid, uuid, boolean); drop function app.number_plan_json(uuid).

set local lock_timeout = '5s';

create function app.number_plan_json(p_number_id uuid) returns jsonb language sql stable security definer set search_path = '' as
$$
  select jsonb_build_object(
           'id', n.id, 'number', n.number,
           'type', coalesce((select pu.kind from ops.number_purchases pu where pu.number = n.number and pu.state <> 'failed' order by pu.created_at desc limit 1),
                            case when n.number ~ '^\+91[6-9]' then 'mobile' else 'landline' end),
           'lifecycle', case when r.status = 'held' then 'held' when not r.renew then 'ending' else 'active' end,
           'renewal', case when r.renew then 'on' else 'off' end,
           'renews_on', case when r.renew and r.status <> 'held' then to_char(r.paid_until at time zone 'Asia/Kolkata', 'YYYY-MM-DD') end,
           'ends_on', case when not r.renew then to_char(r.paid_until at time zone 'Asia/Kolkata', 'YYYY-MM-DD') end,
           'rent_paise', r.price_paise,
           'rent_text', '₹' || to_char(r.price_paise / 100.0, 'FM999999990') || ' a month',
           'paid_until', r.paid_until,
           'rent_state', case when exists (select 1 from ops.number_purchases px where px.number = n.number and px.state = 'released') then 'released'
                when r.status = 'held' then 'held' when r.status = 'grace' then 'grace'
                when r.status = 'active' and r.paid_until <= now() + interval '7 days' then 'due_soon' else 'active' end,   -- the renewal state (its own key: `state` keeps its meaning, the number's calls)
           'release_on', case when r.status = 'held' then to_char(date_trunc('month', ((coalesce(r.held_at, now()) + interval '7 days') at time zone 'Asia/Kolkata')) + interval '1 month - 1 day', 'YYYY-MM-DD')
                when not r.renew then to_char(r.paid_until at time zone 'Asia/Kolkata', 'YYYY-MM-DD') end)
    from public.phone_numbers n join pricing.number_rent r on r.phone_number_id = n.id
   where n.id = p_number_id
$$;
revoke all on function app.number_plan_json(uuid) from public, anon, authenticated, service_role;

create function public.number_renewal_set(p_tenant_id uuid, p_number_id uuid, p_renew boolean) returns jsonb
language plpgsql
security definer
set search_path = ''
as $f$
declare
  r pricing.number_rent;
begin
  if auth.uid() is null or p_tenant_id is null or p_number_id is null or p_renew is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform pricing.deny();
  end if;
  perform app.require_aal2();
  select x.* into r from pricing.number_rent x where x.phone_number_id = p_number_id and x.tenant_id = p_tenant_id for update;
  if not found then
    raise exception 'no rent for this number' using errcode = 'SM977';
  end if;
  if exists (select 1 from public.tenants t where t.id = p_tenant_id and t.archived_at is not null)
     or exists (select 1 from public.phone_numbers n join ops.number_purchases x on x.number = n.number where n.id = p_number_id and x.state = 'released')
     or exists (select 1 from public.phone_numbers n join ops.voicelink_expiries e on e.number = n.number where n.id = p_number_id and e.expiry < (now() at time zone 'Asia/Kolkata')::date and (select max(x.seen_at) from ops.voicelink_expiries x) > greatest(now() - interval '2 days', ((e.expiry + 1)::timestamp at time zone 'Asia/Kolkata'))) then   -- money check 4: a dead number leaves the list and its own seen_at stops; the pass itself being fresh is what counts
    raise exception 'this number is released' using errcode = 'SM979';   -- review M6: released, the business archived, or past its VoiceLink end: never a charge for a dead number
  end if;
  if not p_renew and r.status in ('grace', 'held') then
    raise exception 'add credits first: a number waiting for credits cannot stop renewing' using errcode = 'SM976';
  end if;
  if r.renew is distinct from p_renew then
    update pricing.number_rent set renew = p_renew, updated_at = now() where phone_number_id = r.phone_number_id;
    perform app.write_audit_event(p_tenant_id, case when p_renew then 'number.renewal_kept' else 'number.renewal_stopped' end, 'workspace', p_tenant_id, null,
                                  jsonb_build_object('last4', right((select n.number from public.phone_numbers n where n.id = p_number_id), 4)));
  end if;
  return app.number_plan_json(p_number_id);
end
$f$;
revoke all on function public.number_renewal_set(uuid, uuid, boolean) from public, anon;
grant execute on function public.number_renewal_set(uuid, uuid, boolean) to authenticated;

create function public.number_renew_now(p_tenant_id uuid, p_number_id uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $f$
declare
  r        pricing.number_rent;
  v_price  bigint := (select s.extra_number_paise from pricing.settings s);
  v_exempt boolean;
  v_next   timestamptz;
  v_short  bigint;
begin
  if auth.uid() is null or p_tenant_id is null or p_number_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform pricing.deny();
  end if;
  perform app.require_aal2();
  select x.* into r from pricing.number_rent x where x.phone_number_id = p_number_id and x.tenant_id = p_tenant_id for update;
  if not found or not coalesce((select s.number_rent_enabled from ops.line_settings s), false) then
    raise exception 'no rent for this number' using errcode = 'SM977';
  end if;
  if exists (select 1 from public.tenants t where t.id = p_tenant_id and t.archived_at is not null)
     or exists (select 1 from public.phone_numbers n join ops.number_purchases x on x.number = n.number where n.id = p_number_id and x.state = 'released')
     or exists (select 1 from public.phone_numbers n join ops.voicelink_expiries e on e.number = n.number where n.id = p_number_id and e.expiry < (now() at time zone 'Asia/Kolkata')::date and (select max(x.seen_at) from ops.voicelink_expiries x) > greatest(now() - interval '2 days', ((e.expiry + 1)::timestamp at time zone 'Asia/Kolkata'))) then   -- money check 4: a dead number leaves the list and its own seen_at stops; the pass itself being fresh is what counts
    raise exception 'this number is released' using errcode = 'SM979';   -- review M6: released, the business archived, or past its VoiceLink end: never a charge for a dead number
  end if;
  if r.status = 'active' and r.paid_until > now() + interval '7 days' then
    -- already paid well ahead: nothing is taken (a second press, a second tab, or the automatic rent just before: ONE month only); it keeps renewing
    if not r.renew then
      update pricing.number_rent set renew = true, updated_at = now() where phone_number_id = r.phone_number_id;
      perform app.write_audit_event(p_tenant_id, 'number.renewal_kept', 'workspace', p_tenant_id, null,
                                    jsonb_build_object('last4', right((select n.number from public.phone_numbers n where n.id = p_number_id), 4)));
    end if;
    return app.number_plan_json(p_number_id);
  end if;
  v_exempt := exists (select 1 from public.tenants t where t.id = p_tenant_id and t.billing_exempt);
  if not v_exempt and v_price > 0 and not (pricing.balance_of(p_tenant_id) >= v_price and pricing.spend_whole(p_tenant_id, v_price)) then
    v_short := greatest(v_price - greatest(pricing.balance_of(p_tenant_id), 0), 1);
    raise exception 'credits short' using errcode = 'SM978', detail = 'short_' || v_short::text;   -- the API reads the amount from the word
  end if;
  v_next := case when r.status = 'active' and r.paid_until > now() then r.paid_until + interval '1 month' else now() + interval '1 month' end;
  if not v_exempt and v_price > 0 then
    -- its own key (the month it pays for, by its end), never the rent pass's (by its start): a held number restarting at the same instant must still get its line
    insert into pricing.usage (tenant_id, kind, ref, half_minutes, included_half, charged_paise, shortfall_paise)
    values (p_tenant_id, 'number_rent', md5(r.phone_number_id::text || ':now:' || extract(epoch from r.paid_until)::text || ':' || extract(epoch from v_next)::text)::uuid, 0, 0, v_price, 0);
  end if;
  update pricing.number_rent set status = 'active', renew = true, paid_until = v_next, grace_until = null, held_at = null, price_paise = v_price, updated_at = now()
   where phone_number_id = r.phone_number_id;
  perform app.write_audit_event(p_tenant_id, 'number.renewed_now', 'workspace', p_tenant_id, null,
                                jsonb_build_object('last4', right((select n.number from public.phone_numbers n where n.id = p_number_id), 4), 'was', r.status));
  return app.number_plan_json(p_number_id);
end
$f$;
revoke all on function public.number_renew_now(uuid, uuid) from public, anon;
grant execute on function public.number_renew_now(uuid, uuid) to authenticated;
