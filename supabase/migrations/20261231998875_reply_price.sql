-- What an automatic WhatsApp reply costs the shop (29 Dec 2026, the owner's price). docs/contracts/reply-price.md.
--
--   300 automatic replies a month are free with a paid phone number (600 with two); after that 15 credits per 100, taken one reply at a time: 0.15 credit = 15 paise. Without a paid number the first one costs already.
--   ONE SETTING, OFF: pricing.settings.reply_price_since (null = off). app.operator_set_reply_price(true) puts the moment of now there: only replies written from then on count. The free amount and the price stand beside it.
--
-- WHAT COUNTS. A message in the outbox that the automatic reply wrote (workspace.auto_reply_done, 'answered'), that nobody approved or edited, and that WhatsApp ACCEPTED (status 'sent' by a dispatch, never 'manual').
--   Not: held drafts, approved drafts, what a person typed, templates, campaigns, the away message, a visit's booking / move / cancel / confirmation / reminder, photos after a call.
--   WhatsApp says later that it could not be delivered: the reply is taken out of the count and what it cost goes back to the wallet (a 'refund' lot).
-- THE MONTH (pricing.reply_months). It is opened by the first counted reply and stays as it was opened: until the paid month of the oldest paid number ends, or, without a number, until the 1st of the next month in India.
--   Free = 300 x the most paid numbers the shop had in that month. So it is never less than the shop paid for: a number that ends in the middle keeps its free replies until the month is over. The first number a shop buys opens a new month at once.
--   Only replies that took a FREE place are held against that amount (reply_months.free_used), so one number more is always 300 more free replies from that moment, however many were charged before; what was charged stays charged.
--   Days of grace count as paid: the first reply in them opens the number's next month, and that month stays until its end, also when the rent is paid late (no second new month) or never. Renewed after it: a new month at once.
--   Switched on in the middle of a month: the full free amount for what is left of it.
-- THE LEDGER. One row in pricing.usage per charged reply (kind 'auto_reply', ref = the message id: the primary key makes a second charge impossible), through pricing.spend_whole: whole or not at all, never a debt.
--   No block of 100: a block would have to be paid ahead or rounded. The statement shows one line a day.
-- NO CREDITS. When the free replies are used and the wallet does not hold one reply's price, the shop's messages are not handed to the worker: no model is asked. They stay in the chat for a person, and are not answered late in a burst
--   (written down as 'credits used up' after three minutes, as 998850 does for a shop that may not send). A reply that was already on its way goes out and is not charged.
--   A shop whose replies all wait for its approval (automatic sending off) is not touched: those are free, so the assistant goes on drafting, and no card about the price shows.
-- NOTICES. Today's Needs you, one card at a time: reply_free_80, reply_free_used, reply_free_used_add_credits, reply_credits_low, reply_credits_empty, and for a shop without a paid number
--   reply_paid_from_first (7 days). "Low" is the threshold of the low-balance notice that is there; its card
--   (credits_low) stands back while one of add_credits, low or empty shows. The message of the low balance to the shop's own channels (notify_scan_low_balance) is not changed.
-- Billing-exempt: counted, never charged, never stopped, no notice.
-- WAY BACK: select app.operator_set_reply_price(false); nothing is counted, charged, stopped or shown any more. The tables are additive.

set local lock_timeout = '5s';   -- a busy table: give up with nothing changed

-- ------------------------------------------------------------------------------------------------------------------------------ the settings
alter table pricing.settings
  add column reply_price_since          timestamptz,
  add column reply_free_per_number      integer not null default 300  check (reply_free_per_number between 0 and 1000000),
  add column reply_price_per_100_paise  integer not null default 1500 check (reply_price_per_100_paise between 0 and 1000000 and reply_price_per_100_paise % 100 = 0);
comment on column pricing.settings.reply_price_since is 'The switch of the price of automatic replies: null = off; else replies written from this moment count.';
comment on column pricing.settings.reply_free_per_number is 'Automatic replies a month that are free for each paid phone number.';
comment on column pricing.settings.reply_price_per_100_paise is 'The price of 100 automatic replies after the free ones, in paise; a multiple of 100, so one reply is whole paise.';

create function app.operator_set_reply_price(p_on boolean) returns void language sql security definer set search_path = '' as
$$ update pricing.settings set reply_price_since = case when coalesce(p_on, false) then coalesce(reply_price_since, app.outbox_now()) end where one $$;
comment on function app.operator_set_reply_price(boolean) is 'Automatic replies cost money from now on (true; a second true changes nothing), or not at all (false).';
revoke all on function app.operator_set_reply_price(boolean) from public, anon, authenticated, service_role;

-- ------------------------------------------------------------------------------------------------------------------------------ the month and the replies
create table pricing.reply_months (
  tenant_id     uuid not null references public.tenants (id) on delete restrict,
  starts_at     timestamptz not null,
  ends_at       timestamptz not null,
  numbers       integer not null check (numbers >= 0),
  used          integer not null default 0 check (used >= 0),
  free_used     integer not null default 0 check (free_used >= 0),
  charged_paise bigint not null default 0 check (charged_paise >= 0),
  told_80_at    timestamptz,
  told_100_at   timestamptz,
  primary key (tenant_id, starts_at),
  check (ends_at > starts_at)
);
comment on table pricing.reply_months is 'Automatic WhatsApp replies of a business per month: how many, the most paid numbers it had, what they cost, when the notices began. No personal data; no client role reads or writes it.';
create table pricing.auto_replies (
  message_id    uuid primary key,
  tenant_id     uuid not null references public.tenants (id) on delete restrict,
  month_start   timestamptz not null,
  state         text not null check (state in ('free', 'charged', 'unpaid', 'exempt', 'returned')),
  charged_paise bigint not null default 0 check (charged_paise >= 0),
  at            timestamptz not null,
  foreign key (tenant_id, month_start) references pricing.reply_months (tenant_id, starts_at) on delete restrict
);
comment on column pricing.reply_months.used is 'All replies that counted this month, free and paid.';
comment on column pricing.reply_months.free_used is 'Those that took a free place: only these are held against numbers x reply_free_per_number.';
comment on table pricing.auto_replies is 'One row per automatic reply that counted: the message id, never its words or its customer. No client role reads or writes it.';
comment on column pricing.auto_replies.state is 'SAFE: a closed word (unpaid = went out when the wallet was empty; returned = WhatsApp did not deliver it). CLEAN-EXEMPT: closed CHECK list';
create index auto_replies_month_idx on pricing.auto_replies (tenant_id, month_start, state, at);
alter table pricing.reply_months enable row level security;
alter table pricing.reply_months force row level security;
alter table pricing.auto_replies enable row level security;
alter table pricing.auto_replies force row level security;
revoke all on pricing.reply_months, pricing.auto_replies from public, anon, authenticated, service_role;
create index auto_reply_done_message_idx on workspace.auto_reply_done (outbox_message_id) where outbox_message_id is not null;

-- the numbers this business pays for now, and when the running month of each ends (the rent's day; without a rent row the day it was bought; days of grace count as the next month)
create function pricing.paid_numbers(p_tenant uuid) returns table (number_id uuid, bought_at timestamptz, month_end timestamptz) language sql stable set search_path = '' as
$$
  select n.id, n.created_at,
         (select min(b.base + make_interval(months => g)) from generate_series(0, 600) g where b.base + make_interval(months => g) > app.outbox_now())
    from public.phone_numbers n
    left join pricing.number_rent r on r.phone_number_id = n.id
    cross join lateral (select coalesce(r.paid_until, n.created_at) as base) b
   where n.tenant_id = p_tenant and (r.phone_number_id is null or (r.status <> 'held' and (r.renew or r.paid_until > app.outbox_now())))
$$;

-- the month that runs now: the open one (with the numbers of now, never fewer), else the one the next reply would open (not written)
create function pricing.reply_month(p_tenant uuid) returns pricing.reply_months language plpgsql stable set search_path = '' as
$$
declare
  v_now     timestamptz := app.outbox_now();
  v_since   timestamptz := (select s.reply_price_since from pricing.settings s);
  v_numbers integer;
  v_end     timestamptz;
  m         pricing.reply_months;
begin
  select count(*)::integer, (array_agg(p.month_end order by p.bought_at, p.number_id))[1] into v_numbers, v_end from pricing.paid_numbers(p_tenant) p;
  select * into m from pricing.reply_months x where x.tenant_id = p_tenant and x.ends_at > v_now and x.starts_at >= v_since order by x.starts_at desc limit 1;
  if found and (m.numbers > 0 or v_numbers = 0) then
    m.numbers := greatest(m.numbers, v_numbers);
    return m;
  end if;
  m := null;
  m.tenant_id := p_tenant;
  m.starts_at := v_now;
  m.ends_at := case when v_numbers > 0 then v_end else (date_trunc('month', v_now at time zone 'Asia/Kolkata') + interval '1 month') at time zone 'Asia/Kolkata' end;
  m.numbers := v_numbers;
  m.used := 0;
  m.free_used := 0;
  m.charged_paise := 0;
  return m;
end $$;

create function pricing.is_exempt(p_tenant uuid) returns boolean language sql stable set search_path = '' as
$$ select exists (select 1 from public.tenants t where t.id = p_tenant and t.billing_exempt) $$;

-- the threshold of the low-balance notice (pricing.is_low), without its included call minutes: those do not pay for replies
create function pricing.reply_low(p_tenant uuid) returns boolean language sql stable set search_path = '' as
$$ select not pricing.is_exempt(p_tenant) and pricing.balance_of(p_tenant) < greatest(s.low_balance_minutes::bigint * (pricing.plan_of(p_tenant)).rate_paise_per_minute, s.reply_price_per_100_paise) from pricing.settings s $$;

-- can a reply go out without a person? With automatic sending off every draft waits for an approval, and approved drafts are free
create function pricing.replies_go_alone(p_tenant uuid) returns boolean language sql stable set search_path = '' as
$$ select coalesce((select o.auto_send_enabled from public.outbox_settings o where o.tenant_id = p_tenant), false) $$;

-- true: replies go out by themselves, the free ones are used and the wallet does not hold the price of one more
create function pricing.reply_stopped(p_tenant uuid) returns boolean language plpgsql stable set search_path = '' as
$$
declare
  s pricing.settings;
  m pricing.reply_months;
begin
  select * into s from pricing.settings;
  if s.reply_price_since is null or s.reply_price_per_100_paise = 0 or pricing.balance_of(p_tenant) >= s.reply_price_per_100_paise / 100 or pricing.is_exempt(p_tenant)
     or not pricing.replies_go_alone(p_tenant) then
    return false;
  end if;
  m := pricing.reply_month(p_tenant);
  return m.free_used >= m.numbers * s.reply_free_per_number;
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ count one, take one back
create function pricing.reply_lock(p_tenant uuid) returns void language sql set search_path = '' as
$$ select pg_advisory_xact_lock(hashtextextended('reply-price:' || p_tenant::text, 0)) $$;

-- write the running month down, with the numbers of now
create function pricing.reply_month_keep(m pricing.reply_months) returns void language sql set search_path = '' as
$$
  insert into pricing.reply_months as x (tenant_id, starts_at, ends_at, numbers) values (m.tenant_id, m.starts_at, m.ends_at, m.numbers)
  on conflict (tenant_id, starts_at) do update set
    ends_at = excluded.ends_at, numbers = excluded.numbers,
    told_80_at = case when excluded.numbers = x.numbers then x.told_80_at end, told_100_at = case when excluded.numbers = x.numbers then x.told_100_at end;   -- one number more: a new free amount, told again
$$;

create function pricing.reply_count(p_tenant uuid, p_message uuid) returns void language plpgsql set search_path = '' as
$$
declare
  v_now   timestamptz := app.outbox_now();
  s       pricing.settings;
  m       pricing.reply_months;
  v_free  integer;
  v_price integer;
  v_state text;
  v_place integer;
begin
  perform pricing.reply_lock(p_tenant);   -- two workers: one after the other, so the 300th is the 300th
  if exists (select 1 from pricing.auto_replies a where a.message_id = p_message) then
    return;
  end if;
  select * into s from pricing.settings;
  if s.reply_price_since is null then
    return;
  end if;
  m := pricing.reply_month(p_tenant);
  v_free := m.numbers * s.reply_free_per_number;
  v_price := s.reply_price_per_100_paise / 100;
  perform pricing.reply_month_keep(m);
  if m.free_used < v_free or v_price = 0 then
    v_state := 'free';
  elsif pricing.is_exempt(p_tenant) then
    v_state := 'exempt';
  elsif pricing.spend_whole(p_tenant, v_price) then
    v_state := 'charged';
    insert into pricing.usage (tenant_id, kind, ref, half_minutes, included_half, charged_paise, shortfall_paise, at) values (p_tenant, 'auto_reply', p_message, 0, 0, v_price, 0, v_now);
  else
    v_state := 'unpaid';   -- it was on its way when the wallet ran empty: a gift, never a debt
  end if;
  v_place := case when v_state = 'free' then 1 else 0 end;
  insert into pricing.auto_replies (message_id, tenant_id, month_start, state, charged_paise, at) values (p_message, p_tenant, m.starts_at, v_state, case when v_state = 'charged' then v_price else 0 end, v_now);
  update pricing.reply_months x
     set used = x.used + 1, free_used = x.free_used + v_place, charged_paise = x.charged_paise + case when v_state = 'charged' then v_price else 0 end,
         told_80_at = coalesce(x.told_80_at, case when v_free > 0 and (x.free_used + v_place)::bigint * 100 >= v_free::bigint * 80 then v_now end),
         told_100_at = coalesce(x.told_100_at, case when v_free > 0 and x.free_used + v_place >= v_free then v_now end)
   where x.tenant_id = p_tenant and x.starts_at = m.starts_at;
end $$;

-- WhatsApp could not deliver it: it does not count. A charged one is paid back; when it was a free one, its place goes to the last charged reply of the same month, which is paid back
create function pricing.reply_return(p_tenant uuid, p_message uuid) returns void language plpgsql set search_path = '' as
$$
declare
  a pricing.auto_replies;
  c pricing.auto_replies;
begin
  perform pricing.reply_lock(p_tenant);
  select * into a from pricing.auto_replies x where x.message_id = p_message and x.tenant_id = p_tenant and x.state <> 'returned' for update;
  if not found then
    return;
  end if;
  if a.state = 'charged' then
    c := a;
  elsif a.state = 'free' then
    select * into c from pricing.auto_replies x where x.tenant_id = p_tenant and x.month_start = a.month_start and x.state = 'charged' order by x.at desc, x.message_id desc limit 1 for update;
  end if;
  if c.message_id is not null then
    perform pricing.credit(p_tenant, 'refund', 'reply:' || c.message_id::text, c.charged_paise);
    update pricing.auto_replies set state = 'free', charged_paise = 0 where message_id = c.message_id;
  end if;
  update pricing.auto_replies set state = 'returned', charged_paise = 0 where message_id = a.message_id;
  update pricing.reply_months x   -- a free place is empty again only when no charged reply took it over
     set used = greatest(x.used - 1, 0), free_used = greatest(x.free_used - case when a.state = 'free' and c.message_id is null then 1 else 0 end, 0),
         charged_paise = greatest(x.charged_paise - coalesce(c.charged_paise, 0), 0)
   where x.tenant_id = p_tenant and x.starts_at = a.month_start;
end $$;

-- is this message, just accepted by WhatsApp, an automatic reply that counts?
create function pricing.reply_counts(m public.outbox_messages) returns boolean language sql stable set search_path = '' as
$$
  select m.status = 'sent' and m.adapter is distinct from 'manual' and m.source = 'assistant' and m.category = 'reply_to_inbound' and m.wa_template_id is null and m.reason is distinct from 'owner_approved'
     and m.created_at >= (select s.reply_price_since from pricing.settings s)
     and app.outbox_auto_answer(m)   -- nobody approved or edited it, and it is not a visit's own message
     and not exists (select 1 from workspace.call_samples c where c.tenant_id = m.tenant_id and m.id in (c.message_id, c.hello_message_id))
     and exists (select 1 from workspace.auto_reply_done d join public.enquiries e on e.id = d.enquiry_id
                  where d.outbox_message_id = m.id and d.workspace_id = m.tenant_id and d.result = 'answered'
                    -- the short answer to a booking, a move or a cancel ("your visit is booked") belongs to the visit
                    and not exists (select 1 from public.store_visits v where v.tenant_id = m.tenant_id and v.lead_id = m.lead_id
                                      and (v.created_at between e.received_at and m.created_at or v.time_set_at between e.received_at and m.created_at or v.closed_at between e.received_at and m.created_at)))
$$;
revoke all on function pricing.paid_numbers(uuid), pricing.reply_month(uuid), pricing.is_exempt(uuid), pricing.reply_low(uuid), pricing.replies_go_alone(uuid), pricing.reply_stopped(uuid), pricing.reply_lock(uuid), pricing.reply_month_keep(pricing.reply_months), pricing.reply_count(uuid, uuid),
  pricing.reply_return(uuid, uuid), pricing.reply_counts(public.outbox_messages) from public, anon, authenticated, service_role;

-- a fault in the counting never stops or repeats a customer's message: it is a warning in the log and a reply that was free
create function app.reply_price_sent() returns trigger language plpgsql security definer set search_path = '' as
$$
begin
  begin
    if pricing.reply_counts(new) then
      perform pricing.reply_count(new.tenant_id, new.id);
    end if;
  exception when others then
    raise warning 'reply price: a reply was not counted (%)', sqlstate;
  end;
  return new;
end $$;
create function app.reply_price_not_delivered() returns trigger language plpgsql security definer set search_path = '' as
$$
begin
  begin
    perform pricing.reply_return(new.tenant_id, new.message_id);
  exception when others then
    raise warning 'reply price: an undelivered reply was not given back (%)', sqlstate;
  end;
  return new;
end $$;
-- a number is deleted: its month is written down first, also when no reply was counted in it. So its free replies stay until the month is over, and the end is known when the shop begins to pay from the first reply
create function app.reply_price_number_gone() returns trigger language plpgsql security definer set search_path = '' as
$$
declare
  m pricing.reply_months;
begin
  begin
    if (select s.reply_price_since from pricing.settings s) is not null then
      perform pricing.reply_lock(old.tenant_id);
      m := pricing.reply_month(old.tenant_id);
      if m.numbers > 0 then
        perform pricing.reply_month_keep(m);
      end if;
    end if;
  exception when others then
    raise warning 'reply price: the month of a deleted number was not kept (%)', sqlstate;
  end;
  return old;
end $$;
revoke all on function app.reply_price_sent(), app.reply_price_not_delivered(), app.reply_price_number_gone() from public, anon, authenticated, service_role;
create trigger outbox_messages_reply_price after update of status on public.outbox_messages for each row
  when (new.status = 'sent' and old.status is distinct from 'sent' and new.source = 'assistant' and new.category = 'reply_to_inbound') execute function app.reply_price_sent();
create trigger phone_numbers_reply_price before delete on public.phone_numbers for each row execute function app.reply_price_number_gone();
create trigger wa_message_status_reply_price after insert or update of status on integrations.wa_message_status for each row
  when (new.status = 'failed' and new.delivered_at is null and new.read_at is null) execute function app.reply_price_not_delivered();

-- ------------------------------------------------------------------------------------------------------------------------------ no credits: the messages wait for a person
create function app.reply_credits_close() returns void language plpgsql security definer set search_path = '' as
$$
declare
  v_now timestamptz := app.outbox_now();
begin
  if (select s.reply_price_since from pricing.settings s) is null or coalesce(current_setting('transaction_read_only', true), 'off') = 'on' then
    return;
  end if;
  insert into workspace.auto_reply_done (enquiry_id, workspace_id, result, note)
  select x.id, x.tenant_id, 'skipped', 'credits used up'
    from (select a.workspace_id as id from workspace.auto_reply a where a.enabled and pricing.reply_stopped(a.workspace_id)) s
    join public.enquiries x on x.tenant_id = s.id and x.channel = 'whatsapp' and x.received_at > v_now - interval '24 hours' and x.received_at <= v_now - interval '3 minutes'
   where not exists (select 1 from workspace.auto_reply_done d where d.enquiry_id = x.id)
  on conflict (enquiry_id) do nothing;
end $$;
comment on function app.reply_credits_close() is 'Messages that came while the free replies and the credits were used up are left for a person: written down, so they are not answered late when credits are added.';
revoke all on function app.reply_credits_close() from public, anon, authenticated, service_role;

-- ------------------------------------------------------------------------------------------------------------------------------ the answer for the web, and the notices
create function public.auto_reply_usage(p_tenant_id uuid) returns jsonb language plpgsql stable security definer set search_path = '' as
$$
declare
  s pricing.settings;
  m pricing.reply_months;
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_tenant_member(p_tenant_id) then
    perform pricing.deny();
  end if;
  select * into s from pricing.settings;
  m := pricing.reply_month(p_tenant_id);
  return jsonb_build_object('enabled', s.reply_price_since is not null, 'used', m.free_used, 'free_limit', m.numbers * s.reply_free_per_number, 'has_paid_number', exists (select 1 from pricing.paid_numbers(p_tenant_id)),
    'resets_on', (m.ends_at at time zone 'Asia/Kolkata')::date, 'price_paise_per_100', s.reply_price_per_100_paise, 'charged_paise', m.charged_paise,
    'balance_paise', pricing.balance_of(p_tenant_id), 'low_credits', pricing.reply_low(p_tenant_id));
end $$;
revoke all on function public.auto_reply_usage(uuid) from public, anon, service_role;
grant execute on function public.auto_reply_usage(uuid) to authenticated;

-- when a shop without a paid number began to pay from the first reply; the card stays 7 days from then. It is the price switched on or the end of its last number's month; or later, but only before the first reply was charged:
-- its automatic replies or its automatic sending switched on (updated_at moves with quiet hours and the daily limit too), or credits added. Once a reply was charged, none of these begins it again
create function pricing.reply_paid_since(p_tenant uuid) returns timestamptz language plpgsql stable set search_path = '' as
$$
declare
  v_start   timestamptz;
  v_charged timestamptz;
begin
  select greatest(s.reply_price_since, (select max(x.ends_at) from pricing.reply_months x where x.tenant_id = p_tenant and x.numbers > 0 and x.ends_at <= app.outbox_now()),
                  (select max(n.held_at) from pricing.number_rent n where n.tenant_id = p_tenant))
    into v_start from pricing.settings s;
  v_charged := coalesce((select min(u.at) from pricing.usage u where u.tenant_id = p_tenant and u.kind = 'auto_reply' and u.at >= v_start), 'infinity');
  return greatest(v_start, (select a.changed_at from workspace.auto_reply a where a.workspace_id = p_tenant and a.changed_at <= v_charged),
                  (select o.updated_at from public.outbox_settings o where o.tenant_id = p_tenant and o.updated_at <= v_charged),
                  (select max(l.created_at) from pricing.wallet_lots l where l.tenant_id = p_tenant and l.source <> 'refund' and l.created_at <= v_charged));
end $$;
revoke all on function pricing.reply_paid_since(uuid) from public, anon, authenticated, service_role;

-- one card at most. ref: used|free_limit|price_credits_per_100|wallet_credits|resets_on
create function app.today_reply_price(p_tenant uuid) returns table (kind text, id uuid, ref text, at timestamptz) language plpgsql stable security definer set search_path = '' as
$$
declare
  v_now   timestamptz := app.outbox_now();
  s       pricing.settings;
  m       pricing.reply_months;
  v_free  integer;
  v_bal   bigint;
  v_low   boolean;
  v_empty boolean;
  v_runs  boolean;   -- replies were charged since the free ones ran out (the last time: a second number begins anew)
  v_first timestamptz;
begin
  if auth.uid() is null or not app.has_tenant_role(p_tenant, array['owner', 'admin']::public.app_role[]) then
    return;
  end if;
  select * into s from pricing.settings;
  if s.reply_price_since is null or s.reply_price_per_100_paise = 0 or pricing.is_exempt(p_tenant) or not exists (select 1 from workspace.auto_reply a where a.workspace_id = p_tenant and a.enabled)
     or not pricing.replies_go_alone(p_tenant) then
    return;
  end if;
  m := pricing.reply_month(p_tenant);
  v_free := m.numbers * s.reply_free_per_number;
  v_bal := pricing.balance_of(p_tenant);
  v_low := pricing.reply_low(p_tenant);
  v_empty := v_bal < s.reply_price_per_100_paise / 100;
  v_runs := exists (select 1 from pricing.auto_replies a where a.tenant_id = p_tenant and a.month_start = m.starts_at and a.state = 'charged' and (v_free = 0 or a.at >= coalesce(m.told_100_at, m.starts_at)));
  if m.numbers = 0 then
    v_first := pricing.reply_paid_since(p_tenant);
  end if;
  kind := case
    when m.free_used < v_free then case when m.told_80_at > v_now - interval '7 days' and m.free_used::bigint * 100 >= v_free::bigint * 80 then 'reply_free_80' end
    when v_free > 0 and not v_runs and v_low then 'reply_free_used_add_credits'
    when v_empty then 'reply_credits_empty'
    when v_low and (v_runs or m.numbers = 0) then 'reply_credits_low'   -- without a number every reply is paid: one card about the credits, not two
    when v_free > 0 and m.told_100_at > v_now - interval '7 days' then 'reply_free_used'
    when v_first > v_now - interval '7 days' then 'reply_paid_from_first' end;
  if kind is null then
    return;
  end if;
  id := md5(kind || ':' || p_tenant::text || ':' || coalesce(v_first, m.ends_at)::text)::uuid;   -- ends_at: the same before and after the month's first reply
  at := case kind when 'reply_free_80' then m.told_80_at when 'reply_free_used' then m.told_100_at when 'reply_paid_from_first' then v_first else coalesce(m.told_100_at, v_now) end;
  ref := concat_ws('|', m.free_used, v_free, trim_scale(s.reply_price_per_100_paise / 100.0), trim_scale(v_bal / 100.0), (m.ends_at at time zone 'Asia/Kolkata')::date);
  return next;
end $$;
revoke all on function app.today_reply_price(uuid) from public, anon, service_role;
grant execute on function app.today_reply_price(uuid) to authenticated;   -- today_summary runs as the caller; this answers the Owner and Admin of the workspace only

-- ------------------------------------------------------------------------------------------------------------------------------ the ledger's word
alter table pricing.usage drop constraint usage_kind_check;
alter table pricing.usage add constraint usage_kind_check check (kind in ('call', 'search', 'adjustment', 'line', 'number_reserved', 'number_rent', 'auto_reply'));

-- ------------------------------------------------------------------------------------------------------------------------------ the functions that are there: each text must stand in them exactly once
do $patch$
declare
  v_def text;
  r     record;
  c_usage constant text := $a$u.charged_paise - u.shortfall_paise > 0
$a$;
  c_usage_new constant text := $b$u.charged_paise - u.shortfall_paise > 0 and u.kind <> 'auto_reply'
      union all   -- 998875: one line a day; ref: auto_replies:<day in India>:<how many>
      select max(u.at), 'usage', 'Automatic WhatsApp replies', -sum(u.charged_paise)::bigint, 'auto_replies:' || (u.at at time zone 'Asia/Kolkata')::date || ':' || count(*), null
        from pricing.usage u where u.tenant_id = p_tenant_id and u.kind = 'auto_reply' and u.charged_paise > 0 group by (u.at at time zone 'Asia/Kolkata')::date
$b$;
  c_back constant text := $a$else 'Refund to your balance' end as label$a$;
  c_back_new constant text := $b$else case when l.ref like 'reply:%' then 'Reply not delivered, credits back' else 'Refund to your balance' end end as label$b$;
begin
  for r in select * from (values
    ('public.pricing_statement(uuid,date,date,integer,timestamptz)'::regprocedure, c_usage, c_usage_new),
    ('public.pricing_statement(uuid,date,date,integer,timestamptz)'::regprocedure, c_back, c_back_new),
    ('pricing.statement_internal(uuid,date,date,integer,timestamptz)'::regprocedure, c_usage, c_usage_new),
    ('pricing.statement_internal(uuid,date,date,integer,timestamptz)'::regprocedure, c_back, c_back_new),
    ('public.scheduler_auto_reply_pending(integer)'::regprocedure,
     $a$  perform app.unpaid_messages_close();   -- 998850
$a$, $b$  perform app.unpaid_messages_close();   -- 998850
  perform app.reply_credits_close();   -- 998875
$b$),
    ('public.scheduler_auto_reply_pending(integer)'::regprocedure, $a$or app.billing_read_only(v_shop) or$a$, $b$or app.billing_read_only(v_shop) or pricing.reply_stopped(v_shop) or$b$),
    ('app.auto_reply_full(uuid)'::regprocedure, $a$d.note is distinct from 'shop may not send'$a$, $b$coalesce(d.note, '') not in ('shop may not send', 'credits used up')$b$),
    ('public.today_summary(uuid)'::regprocedure,
     $a$      from app.today_credits_low(p_tenant_id) cl
     where v_decider
$a$, $b$      from app.today_credits_low(p_tenant_id) cl
     where v_decider and not exists (select 1 from app.today_reply_price(p_tenant_id) rx where rx.kind in ('reply_free_used_add_credits', 'reply_credits_low', 'reply_credits_empty'))
    union all
    select rp.kind, rp.id, 'WhatsApp'::text, null::text, 'followup_desk', rp.ref, null::bigint, rp.at, 'billing', p_tenant_id
      from app.today_reply_price(p_tenant_id) rp
     where v_decider
$b$)) as x(fn, old, new) loop
    v_def := pg_get_functiondef(r.fn);
    if (char_length(v_def) - char_length(replace(v_def, r.old, ''))) / char_length(r.old) <> 1 then
      raise exception 'reply price: % is not the one this migration was written for: %', r.fn, left(r.old, 60);
    end if;
    execute replace(v_def, r.old, r.new);
  end loop;
end
$patch$;
