-- Number renewal, part 1 (31 Dec 2026, review round 1): VoiceLink is paid for a number or a line ONLY when the customer's month reaches the VoiceLink end.
--
-- Owner's rule: renewal stays automatic from the customer's credits; we pay VoiceLink only after the customer's month is paid. Until now the worker's renewal
-- pass (VOICELINK_RENEWALS=renew; production stays 'alert') paid every VoiceLink item ending within 3 days and never looked at the customer.
-- Planner's money review (31 Dec): NO early rent; renew when the customer's paid-until reaches the VoiceLink end day; a rent that falls due before the end and
-- stays unpaid gets ONE renewal at our cost (we accept losing up to one VoiceLink month per leaving customer); pay per customer with a per-payment and a
-- monthly limit; demo businesses never; billing-exempt ones only from our own list.
--
--   A  ops.renew_allowlist: our own short list (our own test numbers): renewed at our cost. Empty; written by hand only.
--   B  ops.voicelink_own_cost: the ONE renewal at our cost of a number whose rent is unpaid: one row per number and unpaid month, never a second.
--   C  ops.voicelink_expiries: the VoiceLink end of each number as last read (the worker's pass writes it through the gate); Renew now refuses a number past it.
--   D  ops.voicelink_renewal_payments: each payment to VoiceLink (who for, how much, how many items) for the monthly limit and the team.
--   E  public.scheduler_voicelink_renew_gate(dids, channels): per VoiceLink number (and the business it is for):
--        own_list (renew) | setting_up: bought for a business and not attached yet, the first month paid at the purchase (renew) |
--        no_business | archived | demo | exempt_not_listed | released (no) | rent_off (no: rent not on or no rent row) |
--        stopped_paid (renew: stopped, but paid through the end day) | stopped (no) | paid (renew: paid-until reaches the end day) |
--        own_cost (renew once: the rent fell due before the end and is unpaid; grace or held) | not_paid (no: own cost used) |
--        not_yet (no: the rent falls due before the end and is not due yet; asked again next hour)
--      Channels (lines): VoiceLink does not say whose a channel is, so the count decides: as many as there are lines paid through their end (each paying
--      number's included line + each paid extra line), never for demo, archived or unlisted exempt businesses; the rest: channel_unpaid.
--   F  public.scheduler_voicelink_renewal_paid(tenant, total, purchase ids, ends, own-cost numbers, their unpaid months, ends): after VoiceLink confirmed
--      one payment: records it, marks its items paid, and the own-cost renewals in it. public.scheduler_voicelink_renewal_month(): what was paid this month (India), for the monthly limit.
--   G  public.scheduler_voicelink_slot_claim also takes the kind 'renewals' (the pass runs at most once an hour; a failed hour is tried again the next).
--   H  review round 2: ops.voicelink_renewal_items (one row per VoiceLink purchase and end, written BEFORE the payment: pending -> paid; a row that is
--      not paid is never paid again by itself: unknown, red), a lease for the whole pass (ops.voicelink_pass_lease), every end written on every pass
--      (scheduler_voicelink_expiries_set), the team alert kinds of the new words, own cost only within 7 days after the hold, setting_up only once,
--      one channel counted per number the gate renews.
-- Nothing here pays VoiceLink: the worker does, only with VOICELINK_RENEWALS=renew (the owner's own yes with a monthly limit). Nothing here releases a number.
-- Rollback: docs/releases/rollback-998899-renewal-customer-first.sql
-- patched-in-place-ok: public.scheduler_voicelink_slot_claim (exact-once text check)

set local lock_timeout = '5s';

-- ------------------------------------------------------------------------------------------------------------------------------ A. our own short list
create table ops.renew_allowlist (
  number     text primary key check (number ~ '^\+91[0-9]{10}$'),
  note       text not null check (char_length(note) between 1 and 120),
  added_at   timestamptz not null default now()
);
comment on table ops.renew_allowlist is 'Platform data: OUR OWN numbers (tests, demos) that VoiceLink renews at our cost without a paying customer. Never a customer''s number. Written by hand only.';
comment on column ops.renew_allowlist.number is 'SAFE: a business phone number we bought. CLEAN-EXEMPT: pattern';
comment on column ops.renew_allowlist.note is 'SAFE: why it is ours, written by staff. CLEAN-EXEMPT: bounded staff text';
alter table ops.renew_allowlist enable row level security;
alter table ops.renew_allowlist force row level security;
revoke all on ops.renew_allowlist from public, anon, authenticated, service_role;

-- ------------------------------------------------------------------------------------------------------------------------------ B. one renewal at our cost
create table ops.voicelink_own_cost (
  phone_number_id uuid not null references public.phone_numbers (id) on delete cascade,
  tenant_id       uuid not null references public.tenants (id) on delete restrict,
  unpaid_from     timestamptz not null,      -- the rent row's paid_until when it was renewed: names the unpaid month
  expiry          date not null,             -- the VoiceLink end that was renewed
  at              timestamptz not null default now(),
  primary key (phone_number_id, unpaid_from)
);
create index voicelink_own_cost_tenant_idx on ops.voicelink_own_cost (tenant_id);
comment on table ops.voicelink_own_cost is 'Platform data: a number whose rent was unpaid and whose VoiceLink month we renewed once at our cost. One row per number and unpaid month: never twice.';
alter table ops.voicelink_own_cost enable row level security;
alter table ops.voicelink_own_cost force row level security;
revoke all on ops.voicelink_own_cost from public, anon, authenticated, service_role;

-- ------------------------------------------------------------------------------------------------------------------------------ C. the VoiceLink end as last read
create table ops.voicelink_expiries (
  number  text primary key check (number ~ '^\+91[0-9]{10}$'),
  expiry  date not null,
  seen_at timestamptz not null default now()
);
comment on table ops.voicelink_expiries is 'Platform data: the VoiceLink end of each business number, as the renewal pass last read it. No personal data.';
comment on column ops.voicelink_expiries.number is 'SAFE: a business phone number we bought. CLEAN-EXEMPT: pattern';
alter table ops.voicelink_expiries enable row level security;
alter table ops.voicelink_expiries force row level security;
revoke all on ops.voicelink_expiries from public, anon, authenticated, service_role;

-- ------------------------------------------------------------------------------------------------------------------------------ D. payments
create table ops.voicelink_renewal_payments (
  id         uuid primary key default gen_random_uuid(),
  tenant_id  uuid references public.tenants (id) on delete restrict,   -- null: channels, or our own list
  total_inr  numeric(12, 2) not null check (total_inr between 0 and 1000000),
  items      integer not null check (items between 1 and 500),
  at         timestamptz not null default now()
);
create index voicelink_renewal_payments_at_idx on ops.voicelink_renewal_payments (at);
create index voicelink_renewal_payments_tenant_idx on ops.voicelink_renewal_payments (tenant_id);
comment on table ops.voicelink_renewal_payments is 'Platform data: each renewal payment to VoiceLink from our wallet (for whom, how much, how many items). No personal data.';
alter table ops.voicelink_renewal_payments enable row level security;
alter table ops.voicelink_renewal_payments force row level security;
revoke all on ops.voicelink_renewal_payments from public, anon, authenticated, service_role;

-- the moment a VoiceLink end date ends: midnight after it, India time
create function app.voicelink_end(p_expiry date) returns timestamptz language sql immutable set search_path = '' as
$$ select ((p_expiry + 1)::timestamp at time zone 'Asia/Kolkata') $$;
revoke all on function app.voicelink_end(date) from public, anon, authenticated, service_role;

-- ------------------------------------------------------------------------------------------------------------------------------ E. the gate
create function public.scheduler_voicelink_renew_gate(p_dids jsonb, p_channels jsonb) returns jsonb
language plpgsql
security definer
set search_path = ''
as $f$
declare
  v_set    ops.line_settings;
  d        record;
  c        record;
  r        pricing.number_rent;
  t        public.tenants;
  v_pid    uuid;
  v_ptid   uuid;
  v_end    timestamptz;
  v_why    text;
  v_renew  boolean;
  v_own    boolean;
  v_tenant uuid;
  v_out    jsonb := '[]'::jsonb;
  v_ch     jsonb := '[]'::jsonb;
  v_paid   integer;
  v_used   jsonb := '{}'::jsonb;
  v_key    text;
  v_extra  integer := 0;
  v_given  integer := 0;
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if jsonb_typeof(coalesce(p_dids, 'null')) <> 'array' or jsonb_typeof(coalesce(p_channels, 'null')) <> 'array'
     or jsonb_array_length(p_dids) > 500 or jsonb_array_length(p_channels) > 500 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  select * into v_set from ops.line_settings;

  for d in select x->>'number' as number, (x->>'expiry')::date as expiry from jsonb_array_elements(p_dids) x loop
    if d.number is null or d.number !~ '^\+91[0-9]{10}$' or d.expiry is null then
      raise exception 'invalid input' using errcode = '22023';
    end if;
    insert into ops.voicelink_expiries (number, expiry) values (d.number, d.expiry)
    on conflict (number) do update set expiry = excluded.expiry, seen_at = now();
    v_end := app.voicelink_end(d.expiry);
    v_renew := false; v_own := false; v_why := null; v_tenant := null; r := null; t := null; v_pid := null; v_ptid := null;
    select n.id, n.tenant_id into v_pid, v_tenant from public.phone_numbers n where n.number = d.number;
    if v_pid is null then
      select x.tenant_id into v_ptid from ops.number_purchases x where x.number = d.number and x.state in ('started', 'bought', 'mapped', 'routed', 'needs_team') order by x.created_at desc limit 1;
      v_tenant := v_ptid;
    end if;
    if v_tenant is not null then
      select * into t from public.tenants x where x.id = v_tenant;
    end if;
    if exists (select 1 from ops.renew_allowlist a where a.number = d.number) then
      v_renew := true; v_why := 'own_list';
    elsif v_tenant is null then
      v_why := 'no_business';
    elsif t.archived_at is not null then
      v_why := 'archived';
    elsif coalesce(t.demo, false) then
      v_why := 'demo';
    elsif t.billing_exempt then
      v_why := 'exempt_not_listed';
    elsif v_pid is null then
      if exists (select 1 from ops.voicelink_renewal_items i where i.number = d.number and i.why = 'setting_up') then
        v_why := 'setting_up_long';   -- renewed once while being set up; never twice by itself: the team looks (red)
      else
        v_renew := true; v_why := 'setting_up';   -- bought for this business (the first month paid at the purchase), not attached yet
      end if;
    elsif exists (select 1 from ops.number_purchases x where x.number = d.number and x.state = 'released') then
      v_why := 'released';
    else
      select x.* into r from pricing.number_rent x where x.phone_number_id = v_pid;
      if not coalesce(v_set.number_rent_enabled, false) or r.phone_number_id is null then
        v_why := 'rent_off';
      elsif (r.paid_until at time zone 'Asia/Kolkata')::date >= d.expiry then
        v_renew := true; v_why := case when r.renew then 'paid' else 'stopped_paid' end;
      elsif not r.renew then
        v_why := 'stopped';
      elsif r.status = 'grace' or (r.status = 'active' and r.paid_until <= now())
            or (r.status = 'held' and v_end <= coalesce(r.held_at, now()) + interval '7 days') then   -- review B4: held, only when the end falls within the 7 days we promise
        if not exists (select 1 from ops.voicelink_own_cost o where o.phone_number_id = r.phone_number_id and o.unpaid_from = r.paid_until) then
          v_renew := true; v_own := true; v_why := 'own_cost';
        else
          v_why := 'not_paid';
        end if;
      elsif r.status in ('grace', 'held') or r.paid_until <= now() then
        v_why := 'not_paid';   -- held long before the end: no renewal at our cost (a leaver never costs two months); released later (part 5)
      else
        v_why := 'not_yet';
      end if;
    end if;
    if v_renew then
      v_extra := v_extra + case when v_why in ('own_cost', 'own_list', 'setting_up') then 1 else 0 end;   -- review B3: each renewed number keeps its included line
    end if;
    v_out := v_out || jsonb_build_object('number', d.number, 'renew', v_renew, 'why', v_why, 'own_cost', v_own,
                                         'tenant_id', case when v_why = 'own_list' then null else v_tenant end,
                                         'unpaid_from', case when v_own then r.paid_until end);
  end loop;

  for c in select (x->>'purchase_id')::bigint as purchase_id, (x->>'expiry')::date as expiry from jsonb_array_elements(p_channels) x order by 2 desc, 1 loop   -- review 3 G: latest end first, one count for all
    if c.purchase_id is null or c.expiry is null then
      raise exception 'invalid input' using errcode = '22023';
    end if;
    v_key := c.expiry::text;
    v_paid := (select count(*) from pricing.extra_lines l join public.tenants tt on tt.id = l.tenant_id
                where l.status = 'active' and not l.cancel_at_period_end and l.channel_state = 'bought' and (l.paid_until at time zone 'Asia/Kolkata')::date >= c.expiry
                  and tt.archived_at is null and not coalesce(tt.demo, false) and not tt.billing_exempt)
            + (select count(*) from pricing.number_rent x join public.tenants tt on tt.id = x.tenant_id
                where coalesce(v_set.number_rent_enabled, false) and x.status = 'active' and (x.paid_until at time zone 'Asia/Kolkata')::date >= c.expiry
                  and tt.archived_at is null and not coalesce(tt.demo, false) and not tt.billing_exempt);
    v_paid := v_paid + v_extra
              - (select count(*) from ops.voicelink_renewal_items i where i.kind = 'channel' and i.expiry = c.expiry and i.state in ('paid', 'pending', 'unknown')
                   and i.purchase_id <> c.purchase_id);   -- money check 4: channels of this end renewed by an earlier pass already use their lines
    v_paid := v_paid + (select count(*) from ops.voicelink_renewal_items i where i.kind = 'did' and i.expiry = c.expiry and i.state in ('paid', 'pending', 'unknown')
                          and i.why in ('own_cost', 'own_list', 'setting_up')
                          and i.number not in (select x->>'number' from jsonb_array_elements(p_dids) x where x->>'number' is not null));   -- N1: an own-line number of this end renewed in an earlier pass keeps its included line
    if v_given < v_paid then   -- a line paid through a later end also covers an earlier one, but each line covers ONE channel in all
      v_given := v_given + 1;
      v_ch := v_ch || jsonb_build_object('purchase_id', c.purchase_id, 'renew', true, 'why', 'paid');
    else
      v_ch := v_ch || jsonb_build_object('purchase_id', c.purchase_id, 'renew', false, 'why', 'channel_unpaid');
    end if;
  end loop;
  return jsonb_build_object('dids', v_out, 'channels', v_ch);
end
$f$;
comment on function public.scheduler_voicelink_renew_gate(jsonb, jsonb) is 'The worker asks before paying VoiceLink: which numbers and channels have a customer whose month reaches the VoiceLink end (or are ours), and for which business. Takes no money. Scheduler only.';
revoke all on function public.scheduler_voicelink_renew_gate(jsonb, jsonb) from public, anon;
grant execute on function public.scheduler_voicelink_renew_gate(jsonb, jsonb) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ F. after a payment; the month so far
create function public.scheduler_voicelink_renewal_paid(p_tenant_id uuid, p_total_inr numeric, p_purchase_ids bigint[], p_kinds text[], p_expiries date[],
                                                        p_own_numbers text[], p_own_unpaid_from timestamptz[], p_own_expiries date[]) returns jsonb
language plpgsql
security definer
set search_path = ''
as $f$
declare
  i      integer;
  v_pay  uuid;
  v_n    integer := 0;
  v_pid  uuid;
  v_tid  uuid;
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_total_inr is null or p_total_inr < 0 or p_purchase_ids is null or p_expiries is null or p_kinds is null or cardinality(p_purchase_ids) <> cardinality(p_expiries) or cardinality(p_kinds) <> cardinality(p_expiries)
     or cardinality(p_purchase_ids) not between 1 and 50
     or coalesce(cardinality(p_own_numbers), 0) <> coalesce(cardinality(p_own_expiries), 0) or coalesce(cardinality(p_own_numbers), 0) <> coalesce(cardinality(p_own_unpaid_from), 0) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  insert into ops.voicelink_renewal_payments (tenant_id, total_inr, items) values (p_tenant_id, p_total_inr, cardinality(p_purchase_ids)) returning id into v_pay;
  update ops.voicelink_renewal_items x set state = 'paid', payment_id = v_pay, updated_at = now() from unnest(p_purchase_ids, p_kinds, p_expiries) u(pid, k, ex)
   where x.purchase_id = u.pid and x.kind = u.k and x.expiry = u.ex and x.state in ('pending', 'unknown');
  for i in 1 .. coalesce(cardinality(p_own_numbers), 0) loop
    select n.id, n.tenant_id into v_pid, v_tid from public.phone_numbers n where n.number = p_own_numbers[i];
    if v_pid is not null and p_own_unpaid_from[i] is not null then   -- the unpaid month the gate named (review: passed through, never read again after the payment)
      insert into ops.voicelink_own_cost (phone_number_id, tenant_id, unpaid_from, expiry) values (v_pid, v_tid, p_own_unpaid_from[i], p_own_expiries[i]) on conflict do nothing;
      v_n := v_n + 1;
    end if;
  end loop;
  return jsonb_build_object('payment_id', v_pay, 'own_cost', v_n);
end
$f$;
revoke all on function public.scheduler_voicelink_renewal_paid(uuid, numeric, bigint[], text[], date[], text[], timestamptz[], date[]) from public, anon;
grant execute on function public.scheduler_voicelink_renewal_paid(uuid, numeric, bigint[], text[], date[], text[], timestamptz[], date[]) to authenticated;

create function public.scheduler_voicelink_renewal_month() returns numeric
language plpgsql
stable
security definer
set search_path = ''
as $f$
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return coalesce((select sum(p.total_inr) from ops.voicelink_renewal_payments p
                    where p.at >= (date_trunc('month', now() at time zone 'Asia/Kolkata') at time zone 'Asia/Kolkata')), 0)
       + coalesce((select sum(i.amount_inr) from ops.voicelink_renewal_items i
                    where i.payment_id is null and i.state in ('pending', 'unknown')
                      and i.created_at >= (date_trunc('month', now() at time zone 'Asia/Kolkata') at time zone 'Asia/Kolkata')), 0);   -- review 3 A: written down, maybe paid
end
$f$;
revoke all on function public.scheduler_voicelink_renewal_month() from public, anon;
grant execute on function public.scheduler_voicelink_renewal_month() to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ H. review round 2
-- one row per VoiceLink purchase and end, written BEFORE the payment (the unique key is the guard: two passes can never pay the same item twice)
create table ops.voicelink_renewal_items (
  purchase_id bigint not null,
  expiry      date not null,
  kind        text not null check (kind in ('did', 'channel')),
  number      text check (number is null or number ~ '^\+91[0-9]{10}$'),
  tenant_id   uuid references public.tenants (id) on delete restrict,
  why         text not null check (why ~ '^[a-z_]{2,30}$'),
  amount_inr  numeric(12, 2) not null default 0 check (amount_inr between 0 and 1000000),   -- what it costs, from VoiceLink's price answer (money check 4), written before the payment
  unpaid_from timestamptz,   -- an own-cost renewal: the unpaid month it is for
  state       text not null default 'pending' check (state in ('pending', 'paid', 'unknown', 'not_paid')),
  payment_id  uuid references ops.voicelink_renewal_payments (id) on delete restrict,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now(),
  primary key (purchase_id, kind, expiry)   -- review 3 D: a number and a channel may share a purchase id
);
create index voicelink_renewal_items_tenant_idx on ops.voicelink_renewal_items (tenant_id);
create index voicelink_renewal_items_payment_idx on ops.voicelink_renewal_items (payment_id);
create index voicelink_renewal_items_number_idx on ops.voicelink_renewal_items (number);
comment on table ops.voicelink_renewal_items is 'Platform data: each VoiceLink item a renewal payment is for, written before the payment. pending -> paid; pending left behind or unknown: never paid again by itself (the team decides). No personal data.';
alter table ops.voicelink_renewal_items enable row level security;
alter table ops.voicelink_renewal_items force row level security;
revoke all on ops.voicelink_renewal_items from public, anon, authenticated, service_role;

-- the lease of the whole pass (one pass at a time, whatever the clock hour)
create table ops.voicelink_pass_lease (
  kind         text primary key check (kind in ('renewals')),
  token        uuid not null,
  leased_until timestamptz not null
);
alter table ops.voicelink_pass_lease enable row level security;
alter table ops.voicelink_pass_lease force row level security;
revoke all on ops.voicelink_pass_lease from public, anon, authenticated, service_role;

create function public.scheduler_voicelink_lease(p_token uuid, p_minutes integer) returns boolean
language plpgsql security definer set search_path = '' as
$f$
declare v_rows integer;
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_token is null or p_minutes is null or p_minutes not between 1 and 60 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  insert into ops.voicelink_pass_lease (kind, token, leased_until) values ('renewals', p_token, now() + make_interval(mins => p_minutes))
  on conflict (kind) do update set token = excluded.token, leased_until = excluded.leased_until
   where ops.voicelink_pass_lease.leased_until < now() or ops.voicelink_pass_lease.token = excluded.token;
  get diagnostics v_rows = row_count;
  return v_rows = 1;
end $f$;
revoke all on function public.scheduler_voicelink_lease(uuid, integer) from public, anon;
grant execute on function public.scheduler_voicelink_lease(uuid, integer) to authenticated;

create function public.scheduler_voicelink_lease_end(p_token uuid) returns void
language plpgsql security definer set search_path = '' as
$f$
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  delete from ops.voicelink_pass_lease where kind = 'renewals' and token = p_token;
end $f$;
revoke all on function public.scheduler_voicelink_lease_end(uuid) from public, anon;
grant execute on function public.scheduler_voicelink_lease_end(uuid) to authenticated;

-- BEFORE a payment: the items it is for. Returns the purchase ids that may be paid now (rows just written); an item that already has a row (paid this end,
-- pending from a pass that stopped, or unknown) is NOT returned: it is never paid again by itself.
create function public.scheduler_voicelink_renewal_begin(p_items jsonb) returns jsonb
language plpgsql security definer set search_path = '' as
$f$
declare
  x       jsonb;
  v_rows  integer;
  v_ok    jsonb := '[]'::jsonb;
  v_held  jsonb := '[]'::jsonb;
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if jsonb_typeof(coalesce(p_items, 'null')) <> 'array' or jsonb_array_length(p_items) not between 1 and 50 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  for x in select * from jsonb_array_elements(p_items) loop
    insert into ops.voicelink_renewal_items (purchase_id, expiry, kind, number, tenant_id, why, amount_inr, unpaid_from)
    values ((x->>'purchase_id')::bigint, (x->>'expiry')::date, x->>'kind', nullif(x->>'number', ''), nullif(x->>'tenant_id', '')::uuid, coalesce(x->>'why', 'paid'),
            coalesce((x->>'amount_inr')::numeric, 0), nullif(x->>'unpaid_from', '')::timestamptz)
    on conflict (purchase_id, kind, expiry) do nothing;
    get diagnostics v_rows = row_count;
    if v_rows = 1 then
      v_ok := v_ok || jsonb_build_object('purchase_id', (x->>'purchase_id')::bigint, 'kind', x->>'kind');
    else
      v_held := v_held || jsonb_build_object('purchase_id', (x->>'purchase_id')::bigint, 'kind', x->>'kind');
    end if;
  end loop;
  return jsonb_build_object('pay', v_ok, 'already', v_held,
                            'unknown', (select count(*) from ops.voicelink_renewal_items i where i.state = 'unknown' or (i.state = 'pending' and i.created_at < now() - interval '15 minutes')),
                            'not_applied', (select count(*) from ops.voicelink_renewal_items i join jsonb_array_elements(p_items) y on (y->>'purchase_id')::bigint = i.purchase_id
                                             and y->>'kind' = i.kind and (y->>'expiry')::date = i.expiry where i.state = 'paid' and i.updated_at < now() - interval '1 hour'));   -- review 3 B
end $f$;
revoke all on function public.scheduler_voicelink_renewal_begin(jsonb) from public, anon;
grant execute on function public.scheduler_voicelink_renewal_begin(jsonb) to authenticated;

-- money check 4: which items already have a row (asked BEFORE pricing, so nothing is written down until the price is known)
create function public.scheduler_voicelink_renewal_known(p_items jsonb) returns jsonb
language plpgsql stable security definer set search_path = '' as
$f$
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if jsonb_typeof(coalesce(p_items, 'null')) <> 'array' or jsonb_array_length(p_items) > 500 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  return coalesce((select jsonb_agg(jsonb_build_object('purchase_id', i.purchase_id, 'kind', i.kind, 'state', i.state))
                     from ops.voicelink_renewal_items i join jsonb_array_elements(p_items) y
                       on (y->>'purchase_id')::bigint = i.purchase_id and y->>'kind' = i.kind and (y->>'expiry')::date = i.expiry), '[]'::jsonb);
end $f$;
revoke all on function public.scheduler_voicelink_renewal_known(jsonb) from public, anon;
grant execute on function public.scheduler_voicelink_renewal_known(jsonb) to authenticated;

-- a payment that was refused BEFORE VoiceLink took money (priced too dear, over a limit, wallet floor): its rows go, so a later pass may try again
create function public.scheduler_voicelink_renewal_cancel(p_purchase_ids bigint[], p_kinds text[], p_expiries date[]) returns integer
language plpgsql security definer set search_path = '' as
$f$
declare v_rows integer;
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_purchase_ids is null or p_expiries is null or p_kinds is null or cardinality(p_purchase_ids) <> cardinality(p_expiries) or cardinality(p_kinds) <> cardinality(p_expiries) or cardinality(p_purchase_ids) > 50 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  delete from ops.voicelink_renewal_items i using unnest(p_purchase_ids, p_kinds, p_expiries) u(pid, k, ex)
   where i.purchase_id = u.pid and i.kind = u.k and i.expiry = u.ex and i.state = 'pending';
  get diagnostics v_rows = row_count;
  return v_rows;
end $f$;
revoke all on function public.scheduler_voicelink_renewal_cancel(bigint[], text[], date[]) from public, anon;
grant execute on function public.scheduler_voicelink_renewal_cancel(bigint[], text[], date[]) to authenticated;

-- a confirm whose answer is unclear (an error after it was sent): unknown, never paid again by itself
create function public.scheduler_voicelink_renewal_unknown(p_purchase_ids bigint[], p_kinds text[], p_expiries date[]) returns integer
language plpgsql security definer set search_path = '' as
$f$
declare v_rows integer;
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_purchase_ids is null or p_expiries is null or p_kinds is null or cardinality(p_purchase_ids) <> cardinality(p_expiries) or cardinality(p_kinds) <> cardinality(p_expiries) or cardinality(p_purchase_ids) > 50 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  update ops.voicelink_renewal_items i set state = 'unknown', updated_at = now() from unnest(p_purchase_ids, p_kinds, p_expiries) u(pid, k, ex)
   where i.purchase_id = u.pid and i.kind = u.k and i.expiry = u.ex and i.state = 'pending';
  get diagnostics v_rows = row_count;
  return v_rows;
end $f$;
revoke all on function public.scheduler_voicelink_renewal_unknown(bigint[], text[], date[]) from public, anon;
grant execute on function public.scheduler_voicelink_renewal_unknown(bigint[], text[], date[]) to authenticated;

-- every pass: the end of EVERY number we hold there (not only those ending soon), so Renew now never refuses a living number
create function public.scheduler_voicelink_expiries_set(p_items jsonb) returns integer
language plpgsql security definer set search_path = '' as
$f$
declare v_rows integer;
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if jsonb_typeof(coalesce(p_items, 'null')) <> 'array' or jsonb_array_length(p_items) > 2000 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  insert into ops.voicelink_expiries (number, expiry)
  select x->>'number', (x->>'expiry')::date from jsonb_array_elements(p_items) x
   where x->>'number' ~ '^\+91[0-9]{10}$' and x->>'expiry' is not null
  on conflict (number) do update set expiry = greatest(ops.voicelink_expiries.expiry, excluded.expiry), seen_at = now();
  get diagnostics v_rows = row_count;
  return v_rows;
end $f$;
revoke all on function public.scheduler_voicelink_expiries_set(jsonb) from public, anon;
grant execute on function public.scheduler_voicelink_expiries_set(jsonb) to authenticated;

-- the team alert kinds of the words the renewal pass now uses
do $patch$
declare
  v_def text := (select pg_get_constraintdef(c.oid) from pg_constraint c where c.conrelid = 'ops.voicelink_alerts'::regclass and c.conname = 'voicelink_alerts_kind_check');
begin
  if v_def is null or (length(v_def) - length(replace(v_def, 'ARRAY[', ''))) / length('ARRAY[') <> 1 or position('customer_lapse' in v_def) > 0 then
    raise exception 'renewal gate: voicelink_alerts_kind_check is not what this migration expects';
  end if;
  alter table ops.voicelink_alerts drop constraint voicelink_alerts_kind_check;
  execute 'alter table ops.voicelink_alerts add constraint voicelink_alerts_kind_check ' || replace(v_def, 'ARRAY[',
    'ARRAY[''renew_unpaid''::text, ''auto_renew_unpaid''::text, ''gate_failed''::text, ''customer_lapse''::text, ''list_empty''::text, ''expiry_unread''::text, '
    || '''auto_renew_unknown''::text, ''renew_month_limit''::text, ''renew_record_failed''::text, ''renewal_unknown''::text, ''setting_up_long''::text, ''rent_skipped_dead''::text, ''renewal_not_applied''::text, ''renew_stopped''::text, ');
end
$patch$;

-- ------------------------------------------------------------------------------------------------------------------------------ G. hourly slots for the pass
alter table ops.voicelink_slots drop constraint voicelink_slots_kind_check;
alter table ops.voicelink_slots add constraint voicelink_slots_kind_check check (kind in ('channels', 'renewals'));
do $patch$
declare
  v_def text := pg_get_functiondef('public.scheduler_voicelink_slot_claim(text, integer)'::regprocedure);
  v_old constant text := $q$p_kind not in ('channels')$q$;
  v_new constant text := $q$p_kind not in ('channels', 'renewals')$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'renewal gate: scheduler_voicelink_slot_claim is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

-- ------------------------------------------------------------------------------------------------------------------------------ I. review round 3
-- C: a team alert is told again when its count rises (the second lapsing customer of a day), and a mail that failed is tried again on the next pass
alter table ops.voicelink_alerts add column n integer check (n is null or n >= 0);
alter table ops.voicelink_alerts add column mailed_at timestamptz;
drop function public.scheduler_voicelink_alert_raise(text, text, text, text);
alter table ops.voicelink_alerts add column keys text[];   -- (9) which items today's alert told about: a NEW one (a second customer the same day) is told again
comment on column ops.voicelink_alerts.keys is 'SAFE: VoiceLink purchase ids (numbers), no personal data';
create function public.scheduler_voicelink_alert_raise(p_kind text, p_title text, p_detail text, p_severity text default 'warn', p_count integer default null, p_keys text[] default null) returns boolean
language plpgsql security definer set search_path = '' as
$$
declare v_rows integer;
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_kind is null or p_title is null or p_detail is null or p_severity not in ('warn', 'over') or not app.text_is_clean(p_detail) or not app.text_is_clean(p_title)
     or (p_count is not null and p_count < 0) or coalesce(cardinality(p_keys), 0) > 500 or exists (select 1 from unnest(p_keys) k where k !~ '^[0-9]{1,18}$') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  insert into ops.voicelink_alerts (kind, title, detail, severity, n, keys) values (p_kind, p_title, p_detail, p_severity, p_count, p_keys)
  on conflict (kind, raised_on) do update set detail = excluded.detail, title = excluded.title, severity = excluded.severity, n = excluded.n, raised_at = now(),
         keys = (select array_agg(distinct k order by k) from unnest(coalesce(ops.voicelink_alerts.keys, '{}') || coalesce(excluded.keys, '{}')) k), mailed_at = null
   where coalesce(excluded.n, 0) > coalesce(ops.voicelink_alerts.n, 0) or ops.voicelink_alerts.mailed_at is null
      or not (coalesce(excluded.keys, '{}') <@ coalesce(ops.voicelink_alerts.keys, '{}'));   -- (9) a customer not told about today: told again
  get diagnostics v_rows = row_count;
  return v_rows = 1;   -- true: new today, a higher count, or not mailed yet: the worker (re)sends the mail
end $$;
revoke all on function public.scheduler_voicelink_alert_raise(text, text, text, text, integer, text[]) from public, anon;
grant execute on function public.scheduler_voicelink_alert_raise(text, text, text, text, integer, text[]) to authenticated;

create function public.scheduler_voicelink_alert_mailed(p_kind text) returns void
language plpgsql security definer set search_path = '' as
$$
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  update ops.voicelink_alerts set mailed_at = now() where kind = p_kind and raised_on = (now() at time zone 'Asia/Kolkata')::date;
end $$;
revoke all on function public.scheduler_voicelink_alert_mailed(text) from public, anon;
grant execute on function public.scheduler_voicelink_alert_mailed(text) to authenticated;

do $patch$
declare v_def text := (select pg_get_constraintdef(c.oid) from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.conname = 'audit_action_check');
begin
  if position('voicelink_renewal' in coalesce(v_def, '')) > 0 then
    return;   -- (L4) already allowed: a rollback leaves the word (admin.audit is append-only), so this step can run again
  end if;
  if v_def is null or (length(v_def) - length(replace(v_def, '''analysis''::text', ''))) / length('''analysis''::text') <> 1 then
    raise exception 'renewal gate: admin.audit action check is not what this migration expects';
  end if;
  alter table admin.audit drop constraint audit_action_check;
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''analysis''::text', '''analysis''::text, ''voicelink_renewal''::text');
end
$patch$;

-- the shop's activity log shows this staff action with the word it already knows for a number's renewal (test 417 D2); a rollback leaves it, like the allowed audit word above
create or replace function app.support_action_word(p_action text) returns text language sql immutable set search_path = '' as
$$
  select case p_action
           when 'access' then 'view' when 'read' then 'view'
           when 'pause' then 'pause' when 'resume' then 'resume'
           when 'credit' then 'credit' when 'debit' then 'debit' when 'credit_note' then 'credit_note' when 'resend_invoice' then 'resend_invoice'
           when 'unmask' then 'unmask'
           when 'number_state' then 'number_state' when 'kyc_reset' then 'kyc_reset' when 'number_renewal' then 'number_renewal' when 'voicelink_renewal' then 'number_renewal' when 'dnc_add' then 'dnc_add'
           when 'staff_pause' then 'staff_pause' when 'call_hangup' then 'call_hangup' when 'key_revoke' then 'key_revoke' when 'calendar_revoke' then 'calendar_revoke'
           when 'sessions_end' then 'sessions_end' when 'plan_cancel' then 'plan_cancel' when 'deletion_cancel' then 'deletion_cancel' when 'member_remove' then 'member_remove'
           when 'owner_change' then 'owner_change' when 'profile_fix' then 'profile_fix' when 'stock_told' then 'stock_told' when 'number_release' then 'number_release'
           when 'pack_fix' then 'pack_fix'
           else 'change' end
$$;

-- F: staff close an unclear renewal after checking it in VoiceLink: 'paid' (it went through) or 'not_paid' (the row goes; a later pass may try again)
create function public.admin_voicelink_renewal_resolve(p_purchase_id bigint, p_kind text, p_expiry date, p_result text, p_reason_code text, p_reason_text text, p_confirm text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_text  text;
  v_rows  integer;
  i       ops.voicelink_renewal_items;
  v_pay   uuid;
begin
  v_staff := admin.staff_check(array['owner', 'finance']);
  if p_purchase_id is null or p_kind not in ('did', 'channel') or p_expiry is null or p_result not in ('paid', 'not_paid') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  perform admin.act_confirm(p_confirm, case when p_result = 'paid' then 'PAID' else 'NOT PAID' end);
  perform admin.second_confirm();
  select x.* into i from ops.voicelink_renewal_items x
   where x.purchase_id = p_purchase_id and x.kind = p_kind and x.expiry = p_expiry
     and (x.state = 'unknown' or (x.state = 'pending' and x.created_at < now() - interval '15 minutes'))   -- money check 4: never a row a pass may still be paying
   for update;
  if not found then
    raise exception 'not found' using errcode = '23503';   -- also a paid row: it is never reopened
  end if;
  if p_result = 'paid' then
    insert into ops.voicelink_renewal_payments (tenant_id, total_inr, items) values (i.tenant_id, i.amount_inr, 1) returning id into v_pay;   -- it counts in the month
    update ops.voicelink_renewal_items set state = 'paid', payment_id = v_pay, updated_at = now() where purchase_id = i.purchase_id and kind = i.kind and expiry = i.expiry;
    if i.why = 'own_cost' and i.unpaid_from is not null and i.number is not null then
      insert into ops.voicelink_own_cost (phone_number_id, tenant_id, unpaid_from, expiry)
      select n.id, n.tenant_id, i.unpaid_from, i.expiry from public.phone_numbers n where n.number = i.number on conflict do nothing;
    end if;
  else
    delete from ops.voicelink_renewal_items where purchase_id = i.purchase_id and kind = i.kind and expiry = i.expiry;
  end if;
  perform admin.log(v_staff.user_id, 'voicelink_renewal', i.tenant_id, null, p_reason_code,
                    'Unclear VoiceLink renewal ' || p_purchase_id || ' (' || p_kind || ', Rs ' || i.amount_inr || ') closed as ' || p_result || ': ' || v_text,
                    case when i.tenant_id is not null then 'business' end, i.tenant_id::text, true);
  return jsonb_build_object('result', p_result);
end $$;
revoke all on function public.admin_voicelink_renewal_resolve(bigint, text, date, text, text, text, text) from public, anon;
grant execute on function public.admin_voicelink_renewal_resolve(bigint, text, date, text, text, text, text) to authenticated;
