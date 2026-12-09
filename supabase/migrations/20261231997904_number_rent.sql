-- PHONE NUMBER RENT, MONTHLY (9 Dec 2026; platform switch ops.line_settings.number_rent_enabled, OFF at deploy; the worker pass has its own switch NUMBER_RENT, OFF):
-- with no monthly base fee (pay per use, migration 997903) the rent of a phone number, Rs 499 a month (pricing.settings.extra_number_paise, a number with its first call line), is the one fixed monthly charge left.
-- Until now only the FIRST month was taken (the "Held for your phone number" reserve when the business's calling account is made); nothing took the second month. This is the renewal, built like the extra lines' (migration 992500):
--   * one row per number in pricing.number_rent, made by the pass itself (never while the switch is off): a number bought less than a month ago is paid until its first month ends; an older number is paid for one month
--     from the day the switch goes on (no back charge);
--   * the pass, once a month per number, takes the rent from the credits wallet (a usage row of kind `number_rent`, "Phone number rent" on the statement), once per period (idempotent);
--   * not enough credits: 3 days of grace (the number keeps working), then the number is HELD: it stays assigned to the business and keeps answering, nothing is released or deleted automatically; the Owner keeps a
--     "Needs you" item and Stack19 sees the state; when credits are added the next pass renews it by itself;
--   * a warning BEFORE the renewal: from 3 days before the rent is due, if the credits do not cover it, the same Needs-you item appears ("Add credits so it keeps working");
--   * a billing-exempt workspace (Customer Zero, demos, free early access) is never charged: its months just advance.
-- Reverse: select app.operator_set_number_rent(false); (the pass then does nothing and no Needs-you item shows); the table is additive and can be dropped.

alter table ops.line_settings add column number_rent_enabled boolean not null default false;
comment on column ops.line_settings.number_rent_enabled is 'SAFE: the platform switch of the monthly phone number rent (off until Stack19 turns it on). CLEAN-EXEMPT: boolean';

create function app.operator_set_number_rent(p_enabled boolean) returns void language sql security definer set search_path = '' as
$$ update ops.line_settings set number_rent_enabled = coalesce(p_enabled, false), updated_at = now() $$;
revoke all on function app.operator_set_number_rent(boolean) from public, anon, authenticated, service_role;

create table pricing.number_rent (
  phone_number_id uuid primary key references public.phone_numbers (id) on delete cascade,
  tenant_id       uuid not null references public.tenants (id) on delete restrict,
  status          text not null default 'active' check (status in ('active', 'grace', 'held')),
  price_paise     bigint not null check (price_paise between 0 and 10000000),
  paid_until      timestamptz not null,
  grace_until     timestamptz,
  held_at         timestamptz,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now()
);
comment on table pricing.number_rent is 'The monthly rent of one phone number: its state, what it cost last, and until when it is paid. Written only by number_rent_renew (the worker); members read their own rows. No personal data.';
comment on column pricing.number_rent.status is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column pricing.number_rent.price_paise is 'SAFE: the rent in paise before GST. CLEAN-EXEMPT: range CHECK';
create index number_rent_due_idx on pricing.number_rent (paid_until);
create index number_rent_tenant_idx on pricing.number_rent (tenant_id);
alter table pricing.number_rent enable row level security;
alter table pricing.number_rent force row level security;
revoke all on pricing.number_rent from public, anon, authenticated, service_role;
create policy number_rent_member_read on pricing.number_rent for select to authenticated using (app.is_tenant_member(tenant_id));

-- the ledger may hold a number's rent, and the statement says so
alter table pricing.usage drop constraint usage_kind_check;
alter table pricing.usage add constraint usage_kind_check check (kind in ('call', 'search', 'adjustment', 'line', 'number_reserved', 'number_rent'));
do $patch$
declare
  v_fn text;
  v_def text;
  v_old text := $q$when 'number_reserved' then 'Held for your phone number'$q$;
  v_new text := $q$when 'number_reserved' then 'Held for your phone number' when 'number_rent' then 'Phone number rent'$q$;
begin
  foreach v_fn in array array['public.pricing_statement(uuid,date,date,integer,timestamptz)', 'pricing.statement_internal(uuid,date,date,integer,timestamptz)'] loop
    v_def := pg_get_functiondef(v_fn::regprocedure);
    if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
      raise exception '% has changed: the statement wording patch no longer fits', v_fn;
    end if;
    execute replace(v_def, v_old, v_new);
  end loop;
end $patch$;

-- the worker's pass (the scheduler account)
create function public.number_rent_renew(p_limit integer default 50) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  v_set     ops.line_settings;
  v_price   bigint;
  r         pricing.number_rent;
  v_seeded  integer := 0;
  v_renewed integer := 0;
  v_grace   integer := 0;
  v_held    integer := 0;
  v_exempt  boolean;
  v_ok      boolean;
  v_next    timestamptz;
begin
  if not app.is_scheduler() then
    perform pricing.deny();
  end if;
  if p_limit is null or p_limit not between 1 and 500 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  select * into v_set from ops.line_settings;
  if not v_set.number_rent_enabled then
    return jsonb_build_object('enabled', false);
  end if;
  v_price := (select s.extra_number_paise from pricing.settings s);
  insert into pricing.number_rent (phone_number_id, tenant_id, price_paise, paid_until)
  select n.id, n.tenant_id, v_price, case when n.created_at + interval '1 month' > now() then n.created_at + interval '1 month' else now() + interval '1 month' end
    from public.phone_numbers n
   where not exists (select 1 from pricing.number_rent x where x.phone_number_id = n.id)
  on conflict (phone_number_id) do nothing;
  get diagnostics v_seeded = row_count;
  for r in select * from pricing.number_rent x where x.paid_until <= now() order by x.paid_until, x.phone_number_id limit p_limit for update skip locked loop
    v_exempt := exists (select 1 from public.tenants t where t.id = r.tenant_id and t.billing_exempt);
    v_ok := false;
    if v_exempt or v_price = 0 then
      v_ok := true;
    elsif pricing.balance_of(r.tenant_id) >= v_price then
      v_ok := pricing.spend(r.tenant_id, v_price) = 0;
    end if;
    if v_ok then
      v_next := case when r.status <> 'held' and r.paid_until + interval '1 month' > now() then r.paid_until + interval '1 month' else now() + interval '1 month' end;
      if not v_exempt and v_price > 0 then
        insert into pricing.usage (tenant_id, kind, ref, half_minutes, included_half, charged_paise, shortfall_paise)
        values (r.tenant_id, 'number_rent', md5(r.phone_number_id::text || ':' || extract(epoch from r.paid_until)::text)::uuid, 0, 0, v_price, 0) on conflict do nothing;
      end if;
      update pricing.number_rent set status = 'active', paid_until = v_next, grace_until = null, held_at = null, price_paise = v_price, updated_at = now() where phone_number_id = r.phone_number_id;
      v_renewed := v_renewed + 1;
    elsif r.status = 'active' then
      update pricing.number_rent set status = 'grace', grace_until = now() + make_interval(days => v_set.grace_days), updated_at = now() where phone_number_id = r.phone_number_id;
      v_grace := v_grace + 1;
    elsif r.status = 'grace' and r.grace_until <= now() then
      update pricing.number_rent set status = 'held', held_at = now(), updated_at = now() where phone_number_id = r.phone_number_id;
      v_held := v_held + 1;
    end if;
  end loop;
  return jsonb_build_object('enabled', true, 'seeded', v_seeded, 'renewed', v_renewed, 'grace', v_grace, 'held', v_held);
end $$;
revoke all on function public.number_rent_renew(integer) from public, anon;
grant execute on function public.number_rent_renew(integer) to authenticated;

-- "Needs you": an extra line or a phone number could not be paid (grace days, or held), or the credits will not cover the number's rent that falls due within 3 days. Owner and Admin; it goes by itself when paid.
create or replace function app.today_line_renewal(p_tenant uuid) returns table (id uuid, at timestamptz)
language sql
stable
security definer
set search_path = ''
as $$
  select md5('line_renewal:' || p_tenant::text)::uuid, app.outbox_now()
   where auth.uid() is not null and app.has_tenant_role(p_tenant, array['owner', 'admin']::public.app_role[])
     and (exists (select 1 from pricing.extra_lines x where x.tenant_id = p_tenant and x.status in ('grace', 'paused') and x.channel_state = 'bought')
          or ((select l.number_rent_enabled from ops.line_settings l)
              and not exists (select 1 from public.tenants t where t.id = p_tenant and t.billing_exempt)
              and exists (select 1 from pricing.number_rent r
                           where r.tenant_id = p_tenant
                             and (r.status in ('grace', 'held') or (r.paid_until <= now() + interval '3 days' and pricing.balance_of(p_tenant) < (select s.extra_number_paise from pricing.settings s))))))
$$;
