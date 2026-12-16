-- 15 Dec 2026 (owner: the sign-in captcha moved from Supabase to OUR code, because Supabase's captcha also blocks the scheduler's own password sign-in):
-- the SIGN-UP TICKET. Our API issues a one-time ticket only after Cloudflare Turnstile passed on OUR server (POST /v1/public/signup-ticket); a Supabase "Before User Created" Auth Hook
-- (public.hook_before_user_created) then refuses a new e-mail account that does not carry a valid ticket for that address. Someone calling Supabase's sign-up with the public key directly gets a refusal.
--   * the ticket is random (two uuids), single use, valid 10 minutes, bound to the address (only a hash of the lower-cased address and a hash of the ticket are kept: no address, no ticket),
--     one outstanding ticket per address (a new one replaces the old one);
--   * only the scheduler account can issue one (public.signup_ticket_issue): a caller with the public key alone cannot make tickets;
--   * the hook applies to the e-mail provider ONLY: Google (and any other provider) is not asked for a ticket;
--   * refusals the web reads (HTTP 400, message): signup_ticket_required, signup_ticket_invalid (unknown, used or another address), signup_ticket_expired.
-- Additive. The hook does nothing until it is enabled in the Supabase dashboard (Authentication, Hooks, Before User Created, Postgres function public.hook_before_user_created).
-- Way back: switch the hook OFF in the dashboard; `drop function public.hook_before_user_created(jsonb), public.signup_ticket_issue(text); drop table signup.signup_tickets;`

create table signup.signup_tickets (
  ticket_hash text primary key check (ticket_hash ~ '^[0-9a-f]{64}$'),
  email_hash  text not null check (email_hash ~ '^[0-9a-f]{64}$'),
  expires_at  timestamptz not null,
  used_at     timestamptz,
  created_at  timestamptz not null default now()
);
comment on table signup.signup_tickets is 'One-time sign-up tickets (hashes only: no address, no ticket). Written by public.signup_ticket_issue, read and used by public.hook_before_user_created.';
comment on column signup.signup_tickets.ticket_hash is 'SAFE: a sha256 hash. CLEAN-EXEMPT: strict pattern CHECK';
comment on column signup.signup_tickets.email_hash is 'SAFE: a sha256 hash. CLEAN-EXEMPT: strict pattern CHECK';
create index signup_tickets_email_idx on signup.signup_tickets (email_hash);
alter table signup.signup_tickets enable row level security;
revoke all on table signup.signup_tickets from public, anon, authenticated, service_role;

create function public.signup_ticket_issue(p_email text) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_email text; v_hash text; v_ticket text; v_expires timestamptz;
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  v_email := lower(btrim(coalesce(p_email, '')));
  if char_length(v_email) not between 5 and 254 or v_email !~ '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$' then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_hash := encode(sha256(convert_to(v_email, 'utf8')), 'hex');
  delete from signup.signup_tickets where created_at < now() - interval '1 day';
  delete from signup.signup_tickets where email_hash = v_hash and used_at is null;
  v_ticket := replace(gen_random_uuid()::text, '-', '') || replace(gen_random_uuid()::text, '-', '');
  v_expires := now() + interval '10 minutes';
  insert into signup.signup_tickets (ticket_hash, email_hash, expires_at) values (encode(sha256(convert_to(v_ticket, 'utf8')), 'hex'), v_hash, v_expires);
  return jsonb_build_object('ticket', v_ticket, 'expires_at', v_expires);
end $$;

-- the Auth Hook: Supabase calls it before it creates a user; `{}` lets it through, {"error": {...}} refuses it
create function public.hook_before_user_created(event jsonb) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_provider text; v_email text; v_ticket text; v_row signup.signup_tickets;
begin
  v_provider := lower(coalesce(event -> 'user' -> 'app_metadata' ->> 'provider', 'email'));
  if v_provider <> 'email' then
    return '{}'::jsonb;   -- Google and the others have no check box: they are not asked
  end if;
  v_email := lower(btrim(coalesce(event -> 'user' ->> 'email', '')));
  v_ticket := btrim(coalesce(event -> 'user' -> 'user_metadata' ->> 'signup_ticket', ''));
  if v_ticket = '' then
    return jsonb_build_object('error', jsonb_build_object('http_code', 400, 'message', 'signup_ticket_required'));
  end if;
  select * into v_row from signup.signup_tickets t where t.ticket_hash = encode(sha256(convert_to(v_ticket, 'utf8')), 'hex') for update;
  if not found or v_row.used_at is not null or v_row.email_hash <> encode(sha256(convert_to(v_email, 'utf8')), 'hex') then
    return jsonb_build_object('error', jsonb_build_object('http_code', 400, 'message', 'signup_ticket_invalid'));
  end if;
  if v_row.expires_at <= now() then
    return jsonb_build_object('error', jsonb_build_object('http_code', 400, 'message', 'signup_ticket_expired'));
  end if;
  update signup.signup_tickets set used_at = now() where ticket_hash = v_row.ticket_hash;
  return '{}'::jsonb;
end $$;

revoke all on function public.signup_ticket_issue(text) from public, anon;
grant execute on function public.signup_ticket_issue(text) to authenticated;
revoke all on function public.hook_before_user_created(jsonb) from public, anon, authenticated;
grant execute on function public.hook_before_user_created(jsonb) to supabase_auth_admin;
