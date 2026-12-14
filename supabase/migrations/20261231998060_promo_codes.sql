-- 14 Dec 2026 (owner): PROMO CODES. A business that writes to us, a reel, a friend: a code gives free credit in the same wallet (pricing.wallet_lots, 1 credit = Rs 1), as a new lot source `promo`.
--   pricing.promo_codes        the codes: the credit (paise), how long it lasts (null = never ends, owner 10 Dec), the dates the code can be used, how many times, an optional lock to one business or one e-mail (kept as the
--                              sign-up's own keyed hash, never the address), a note, active | paused, who made it.
--   pricing.promo_redemptions  who used which code for which business, when, and the wallet lot it made. One per code and business, and one per code and person. This is also the audit trail of a redemption.
--   pricing.promo_attempts     (none: the anti-guessing count is the sign-up's own hourly counter signup.hit: 10 tries an hour per person, 30 per business)
-- public.promo_redeem(tenant, code)        the Owner of the business redeems a code: atomic, replay-safe (the same business and code again answers redeemed:true, replayed:true), closed plain reasons.
-- public.admin_promo_list / _create / _set_status / _redemptions   staff roles owner and support; a reason for each change; one audit row each.
-- The credit is a lot like any other: spent BEFORE paid top-ups (free credit goes first), not refundable (a refund works on top-ups only), shown on the statement as "Free credit", no invoice (an invoice
-- is made only for a top-up). Free credit pays no old debt (only top-ups, refunds and adjustments do). Whether a call paid from free credit is a taxable supply is a question for the CA.
-- Additive only: three tables of data, functions, two exact-text patches (the wallet's source list, the statement's label) that stop if the text is not found, and the audit list gets four words.
-- SQLSTATE added: SM909 a code with that word already exists.

-- ------------------------------------------------------------------------------------------------------------------------------ the wallet knows the source
do $do$
declare v_name text;
begin
  select c.conname into v_name from pg_constraint c where c.conrelid = 'pricing.wallet_lots'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%free_start%' and pg_get_constraintdef(c.oid) like '%topup%';
  if v_name is null then
    raise exception 'promo codes: the wallet source list was not found';
  end if;
  execute format('alter table pricing.wallet_lots drop constraint %I', v_name);
  alter table pricing.wallet_lots add constraint wallet_lots_source_check check (source in ('free_start', 'topup', 'refund', 'adjustment', 'promo'));
end $do$;

-- the statement says "Free credit" (it said "Refund to your balance" for any other word); the label is written in two functions (the shop's own statement and the internal one)
do $patch$
declare
  v_sig text;
  v_def text;
  v_old constant text := $o$when 'adjustment' then 'Added by Stack19' else$o$;
  v_new constant text := $n$when 'adjustment' then 'Added by Stack19' when 'promo' then 'Free credit' else$n$;
begin
  foreach v_sig in array array['public.pricing_statement(uuid,date,date,integer,timestamp with time zone)', 'pricing.statement_internal(uuid,date,date,integer,timestamp with time zone)'] loop
    v_def := pg_get_functiondef(v_sig::regprocedure);
    if position('''promo''' in v_def) = 0 then
      if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
        raise exception 'promo codes: % is not the function this migration expects', v_sig;
      end if;
      execute replace(v_def, v_old, v_new);
    end if;
  end loop;
end $patch$;

-- ------------------------------------------------------------------------------------------------------------------------------ the audit trail knows the actions
do $do$
declare v_def text; v_name text;
begin
  select c.conname, pg_get_constraintdef(c.oid) into strict v_name, v_def from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%analysis%';
  if position('promo_create' in v_def) > 0 then
    return;
  end if;
  execute format('alter table admin.audit drop constraint %I', v_name);
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''analysis''::text', '''analysis''::text, ''promo_create''::text, ''promo_pause''::text, ''promo_resume''::text');
end $do$;

-- ------------------------------------------------------------------------------------------------------------------------------ tables (no client privilege)
create table pricing.promo_codes (
  code            text primary key check (code ~ '^[A-Z0-9]{4,20}$'),
  credit_paise    bigint not null check (credit_paise between 100 and 5000000),
  credit_days     integer check (credit_days is null or credit_days between 1 and 3650),
  valid_from      timestamptz,
  valid_until     timestamptz,
  max_redemptions integer not null check (max_redemptions between 1 and 1000000),
  redeemed_count  integer not null default 0 check (redeemed_count between 0 and 1000000),
  lock_tenant_id  uuid references public.tenants (id) on delete restrict,
  lock_email_key  text check (lock_email_key is null or lock_email_key ~ '^[0-9a-f]{64}$'),
  note            text not null check (char_length(note) between 3 and 300 and app.text_is_clean(note)),
  status          text not null default 'active' check (status in ('active', 'paused')),
  created_by      uuid not null,
  created_at      timestamptz not null default now(),
  changed_at      timestamptz,
  check (valid_until is null or valid_from is null or valid_until > valid_from),
  check (redeemed_count <= max_redemptions)
);
comment on column pricing.promo_codes.note is 'SAFE: a staff-written reason for the code (text_is_clean). CLEAN-EXEMPT: staff text, length-limited CHECK';
comment on column pricing.promo_codes.lock_email_key is 'PII-FREE: the sign-up''s sha256 key of a normalised e-mail address (signup.email_key), never the address. CLEAN-EXEMPT: strict hex CHECK';
alter table pricing.promo_codes enable row level security;
alter table pricing.promo_codes force row level security;
revoke all on pricing.promo_codes from public, anon, authenticated, service_role;

create table pricing.promo_redemptions (
  id            uuid primary key default gen_random_uuid(),
  code          text not null references pricing.promo_codes (code) on delete restrict,
  tenant_id     uuid not null references public.tenants (id) on delete restrict,
  user_id       uuid not null,
  credit_paise  bigint not null check (credit_paise > 0),
  lot_ref       text not null,
  redeemed_at   timestamptz not null default now(),
  unique (code, tenant_id),
  unique (code, user_id)
);
create index promo_redemptions_tenant_idx on pricing.promo_redemptions (tenant_id, redeemed_at);
comment on column pricing.promo_redemptions.user_id is 'PII: the signed-in person who redeemed (an id, no name). CLEAN-EXEMPT: uuid';
comment on column pricing.promo_redemptions.lot_ref is 'SAFE: our own idempotency word of the wallet lot. CLEAN-EXEMPT: generated';
alter table pricing.promo_redemptions enable row level security;
alter table pricing.promo_redemptions force row level security;
revoke all on pricing.promo_redemptions from public, anon, authenticated, service_role;

-- ------------------------------------------------------------------------------------------------------------------------------ the shop owner redeems a code
create function public.promo_redeem(p_tenant_id uuid, p_code text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_me    record;
  v_code  text := upper(btrim(coalesce(p_code, '')));
  c       pricing.promo_codes;
  v_prev  pricing.promo_redemptions;
  v_ref   text;
  v_until timestamptz;
begin
  select * into v_me from signup.me();
  if p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  -- anti-guessing: every try counts, a wrong one as much as a right one
  if not signup.hit('prmu:' || encode(sha256(convert_to('promo-user|' || v_me.id::text, 'UTF8')), 'hex'), 10)
     or not signup.hit('prmt:' || encode(sha256(convert_to('promo-tenant|' || p_tenant_id::text, 'UTF8')), 'hex'), 30) then
    return jsonb_build_object('redeemed', false, 'reason', 'too_many_tries');
  end if;
  if v_code !~ '^[A-Z0-9]{4,20}$' then
    return jsonb_build_object('redeemed', false, 'reason', 'unknown_code');
  end if;
  select * into c from pricing.promo_codes p where p.code = v_code for update;
  if not found then
    return jsonb_build_object('redeemed', false, 'reason', 'unknown_code');
  end if;
  -- the same business and code again is the same answer (a retry after a lost reply)
  select * into v_prev from pricing.promo_redemptions r where r.code = v_code and r.tenant_id = p_tenant_id;
  if found then
    return jsonb_build_object('redeemed', true, 'replayed', true, 'credit_paise', v_prev.credit_paise, 'balance_paise', pricing.balance_of(p_tenant_id));
  end if;
  if c.status <> 'active' then
    return jsonb_build_object('redeemed', false, 'reason', 'paused');
  end if;
  if c.valid_from is not null and c.valid_from > now() then
    return jsonb_build_object('redeemed', false, 'reason', 'not_started');
  end if;
  if c.valid_until is not null and c.valid_until <= now() then
    return jsonb_build_object('redeemed', false, 'reason', 'expired');
  end if;
  if exists (select 1 from pricing.promo_redemptions r where r.code = v_code and r.user_id = v_me.id) then
    return jsonb_build_object('redeemed', false, 'reason', 'already_used');
  end if;
  if c.redeemed_count >= c.max_redemptions then
    return jsonb_build_object('redeemed', false, 'reason', 'used_up');
  end if;
  if (c.lock_tenant_id is not null and c.lock_tenant_id <> p_tenant_id)
     or (c.lock_email_key is not null and c.lock_email_key is distinct from signup.email_key(v_me.email)) then
    return jsonb_build_object('redeemed', false, 'reason', 'not_for_this_business');
  end if;
  v_ref := 'promo:' || v_code || ':' || p_tenant_id::text;
  v_until := case when c.credit_days is null then now() + interval '36500 days' else now() + make_interval(days => c.credit_days) end;
  insert into pricing.wallet_lots (tenant_id, source, ref, amount_paise, remaining_paise, expires_at)
  values (p_tenant_id, 'promo', v_ref, c.credit_paise, c.credit_paise, v_until)
  on conflict (tenant_id, source, ref) do nothing;
  insert into pricing.promo_redemptions (code, tenant_id, user_id, credit_paise, lot_ref) values (v_code, p_tenant_id, v_me.id, c.credit_paise, v_ref);
  update pricing.promo_codes set redeemed_count = redeemed_count + 1 where code = v_code;
  return jsonb_build_object('redeemed', true, 'replayed', false, 'credit_paise', c.credit_paise, 'balance_paise', pricing.balance_of(p_tenant_id));
end $$;
revoke all on function public.promo_redeem(uuid, text) from public, anon;
grant execute on function public.promo_redeem(uuid, text) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ staff: codes
create function admin.promo_json(c pricing.promo_codes) returns jsonb language sql stable set search_path = '' as
$$
  select jsonb_build_object('code', c.code, 'credit_paise', c.credit_paise, 'credit_days', c.credit_days, 'valid_from', c.valid_from, 'valid_until', c.valid_until,
    'max_redemptions', c.max_redemptions, 'redeemed_count', c.redeemed_count, 'locked_to_business', c.lock_tenant_id is not null, 'locked_to_email', c.lock_email_key is not null,
    'note', c.note, 'status', c.status, 'created_at', c.created_at, 'changed_at', c.changed_at)
$$;
revoke all on function admin.promo_json(pricing.promo_codes) from public, anon, authenticated, service_role;

create function public.admin_promo_list() returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff;
begin
  v_staff := admin.staff_check(array['owner', 'support', 'finance']);
  return jsonb_build_object('items', coalesce((select jsonb_agg(admin.promo_json(c) order by c.created_at desc, c.code) from (select * from pricing.promo_codes order by created_at desc, code limit 500) c), '[]'::jsonb));
end $$;

create function public.admin_promo_create(p_code text, p_credit_paise bigint, p_credit_days integer, p_valid_from timestamptz, p_valid_until timestamptz, p_max_redemptions integer,
                                          p_lock_email text, p_lock_tenant_id uuid, p_note text, p_reason_code text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff; v_code text; v_text text := btrim(coalesce(p_note, '')); c pricing.promo_codes; v_try integer := 0;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_credit_paise is null or p_credit_paise not between 100 and 5000000 or p_max_redemptions is null or p_max_redemptions not between 1 and 1000000
     or (p_credit_days is not null and p_credit_days not between 1 and 3650)
     or (p_valid_from is not null and p_valid_until is not null and p_valid_until <= p_valid_from)
     or (p_lock_email is not null and p_lock_email !~ '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  perform admin.act_reason(p_reason_code, v_text);
  if p_lock_tenant_id is not null and not exists (select 1 from public.tenants t where t.id = p_lock_tenant_id) then
    raise exception 'not found' using errcode = '23503';
  end if;
  if p_code is not null and btrim(p_code) <> '' then
    v_code := upper(btrim(p_code));
    if v_code !~ '^[A-Z0-9]{4,20}$' then
      raise exception 'invalid input' using errcode = '22023';
    end if;
    if exists (select 1 from pricing.promo_codes p where p.code = v_code) then
      raise exception 'that code already exists' using errcode = 'SM909';
    end if;
  else
    -- a random code of ten letters and digits (no 0, O, 1, I), made until one is free
    loop
      v_try := v_try + 1;
      v_code := (select string_agg(substr('ABCDEFGHJKLMNPQRSTUVWXYZ23456789', 1 + (get_byte(b, i) % 32), 1), '' order by i)
                   from (select sha256(convert_to(gen_random_uuid()::text || clock_timestamp()::text, 'UTF8')) as b) x, generate_series(0, 9) i);
      exit when not exists (select 1 from pricing.promo_codes p where p.code = v_code) or v_try > 5;
    end loop;
  end if;
  insert into pricing.promo_codes (code, credit_paise, credit_days, valid_from, valid_until, max_redemptions, lock_tenant_id, lock_email_key, note, created_by)
  values (v_code, p_credit_paise, p_credit_days, p_valid_from, p_valid_until, p_max_redemptions, p_lock_tenant_id,
          case when p_lock_email is null then null else signup.email_key(p_lock_email) end, v_text, v_staff.user_id)
  returning * into c;
  perform admin.log(v_staff.user_id, 'promo_create', p_lock_tenant_id, null, p_reason_code, v_text, 'business', 'promo:' || v_code, false);
  return admin.promo_json(c);
end $$;

create function public.admin_promo_set_status(p_code text, p_status text, p_reason_code text, p_reason_text text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_text text; c pricing.promo_codes;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_code is null or p_status is null or p_status not in ('active', 'paused') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_text := admin.act_reason(p_reason_code, p_reason_text);
  select * into c from pricing.promo_codes p where p.code = upper(btrim(p_code)) for update;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  if c.status = p_status then
    raise exception 'nothing to change' using errcode = 'SM904';
  end if;
  update pricing.promo_codes set status = p_status, changed_at = now() where code = c.code returning * into c;
  perform admin.log(v_staff.user_id, case when p_status = 'paused' then 'promo_pause' else 'promo_resume' end, null, null, p_reason_code, v_text, 'business', 'promo:' || c.code, false);
  return admin.promo_json(c);
end $$;

create function public.admin_promo_redemptions(p_code text, p_limit integer default 100) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_code text := upper(btrim(coalesce(p_code, '')));
begin
  v_staff := admin.staff_check(array['owner', 'support', 'finance']);
  if p_limit is null or p_limit not between 1 and 500 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  if not exists (select 1 from pricing.promo_codes p where p.code = v_code) then
    raise exception 'not found' using errcode = '23503';
  end if;
  return jsonb_build_object('code', v_code, 'items', coalesce((
    select jsonb_agg(jsonb_build_object('tenant_id', r.tenant_id, 'business', t.name, 'credit_paise', r.credit_paise, 'redeemed_at', r.redeemed_at) order by r.redeemed_at desc)
      from (select * from pricing.promo_redemptions x where x.code = v_code order by x.redeemed_at desc limit p_limit) r join public.tenants t on t.id = r.tenant_id), '[]'::jsonb));
end $$;

do $grants$
declare f text;
begin
  foreach f in array array['public.admin_promo_list()', 'public.admin_promo_create(text, bigint, integer, timestamptz, timestamptz, integer, text, uuid, text, text)', 'public.admin_promo_set_status(text, text, text, text)', 'public.admin_promo_redemptions(text, integer)'] loop
    execute format('revoke all on function %s from public, anon', f);
    execute format('grant execute on function %s to authenticated', f);
  end loop;
end $grants$;
