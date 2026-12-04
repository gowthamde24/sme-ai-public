-- Sign-up e-mail bounces (2 Dec 2026; docs/contracts/signup-bounces.md). The mail provider's events (bounced, complained, delivered, delayed) as KEYED HASHES of the recipient (never an address, a subject or a
-- bounce text), and a sending block list of hashes (a permanent bounce or a complaint). Written only by the phone/web server's scheduler account (the signed webhook receiver); every sender asks
-- `scheduler_mail_suppressed` before a send; a signed-in person reads only the delivery WORD of the address hash their own token carries. Events are removed after 90 days, a block after 12 months.
create table signup.mail_events (
  id                bigint generated always as identity primary key,
  provider_event_id text not null unique check (char_length(provider_event_id) between 1 and 140),
  kind              text not null check (kind in ('bounced_permanent', 'bounced_temporary', 'complained', 'delivered', 'delayed')),
  email_hash        text not null check (email_hash ~ '^[0-9a-f]{64}$'),
  purpose           text check (purpose is null or purpose ~ '^[a-z_]{1,30}$'),
  created_at        timestamptz not null default now()
);
create index mail_events_hash_idx on signup.mail_events (email_hash, created_at desc);
create index mail_events_age_idx on signup.mail_events (created_at);
create table signup.mail_suppressions (
  email_hash text primary key check (email_hash ~ '^[0-9a-f]{64}$'),
  reason     text not null check (reason in ('bounced_permanent', 'complained')),
  created_at timestamptz not null default now()
);
create index mail_suppressions_age_idx on signup.mail_suppressions (created_at);
alter table signup.mail_events enable row level security;
alter table signup.mail_events force row level security;
alter table signup.mail_suppressions enable row level security;
alter table signup.mail_suppressions force row level security;
revoke all on signup.mail_events from public, anon, authenticated, service_role;
revoke all on signup.mail_suppressions from public, anon, authenticated, service_role;
comment on table signup.mail_events is '2 Dec 2026: what the mail provider said about a message, by keyed hash of the recipient; no address, no text. Removed after 90 days.';
comment on table signup.mail_suppressions is '2 Dec 2026: addresses (by keyed hash) we no longer send to after a permanent bounce or a complaint. Removed after 12 months.';

create function public.scheduler_mail_event_record(p_event_id text, p_kind text, p_email_hash text, p_purpose text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_new boolean;
begin
  if auth.uid() is null or not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_event_id is null or p_kind is null or p_email_hash is null or p_kind not in ('bounced_permanent', 'bounced_temporary', 'complained', 'delivered', 'delayed') or p_email_hash !~ '^[0-9a-f]{64}$' then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  insert into signup.mail_events (provider_event_id, kind, email_hash, purpose) values (p_event_id, p_kind, p_email_hash, p_purpose)
  on conflict (provider_event_id) do nothing;
  get diagnostics v_new = row_count;   -- 1 = a new event
  if v_new and p_kind in ('bounced_permanent', 'complained') then
    insert into signup.mail_suppressions (email_hash, reason) values (p_email_hash, p_kind) on conflict (email_hash) do nothing;
  end if;
  return jsonb_build_object('recorded', v_new);
end;
$$;
revoke all on function public.scheduler_mail_event_record(text, text, text, text) from public, anon;
grant execute on function public.scheduler_mail_event_record(text, text, text, text) to authenticated;

create function public.scheduler_mail_suppressed(p_email_hash text) returns boolean
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return p_email_hash ~ '^[0-9a-f]{64}$' and exists (select 1 from signup.mail_suppressions s where s.email_hash = p_email_hash);
end;
$$;
revoke all on function public.scheduler_mail_suppressed(text) from public, anon;
grant execute on function public.scheduler_mail_suppressed(text) to authenticated;

-- NOTE (2 Dec 2026): the sign-up confirmation mail is sent by the sign-in provider, so our code cannot tag it: an event with NO purpose counts as the sign-up mail too (a tagged event of another purpose does not).
-- the sign-up screen's word for the signed-in person's own address (the API computes the keyed hash from the token's e-mail; without the server's key nobody can ask about another address)
create function public.mail_delivery_state(p_email_hash text) returns text
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_kind text;
begin
  if auth.uid() is null then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_email_hash is null or p_email_hash !~ '^[0-9a-f]{64}$' then
    return 'unknown';
  end if;
  if exists (select 1 from signup.mail_events e where e.email_hash = p_email_hash and (e.purpose is null or e.purpose = 'signup_confirm') and e.kind in ('bounced_permanent', 'complained') and e.created_at > now() - interval '7 days') then
    return 'bounced';
  end if;
  if exists (select 1 from signup.mail_suppressions s where s.email_hash = p_email_hash) then
    return 'blocked';
  end if;
  select e.kind into v_kind from signup.mail_events e where e.email_hash = p_email_hash and (e.purpose is null or e.purpose = 'signup_confirm') and e.created_at > now() - interval '7 days' order by e.created_at desc, e.id desc limit 1;
  return case v_kind when 'delivered' then 'delivered' when 'delayed' then 'delayed' when 'bounced_temporary' then 'delayed' else 'unknown' end;
end;
$$;
revoke all on function public.mail_delivery_state(text) from public, anon;
grant execute on function public.mail_delivery_state(text) to authenticated;

create function public.scheduler_purge_mail_events() returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_events integer;
  v_blocks integer;
begin
  if auth.uid() is null or not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  delete from signup.mail_events where created_at < now() - interval '90 days';
  get diagnostics v_events = row_count;
  delete from signup.mail_suppressions where created_at < now() - interval '12 months';
  get diagnostics v_blocks = row_count;
  return jsonb_build_object('mail_events', v_events, 'mail_suppressions', v_blocks);
end;
$$;
revoke all on function public.scheduler_purge_mail_events() from public, anon;
grant execute on function public.scheduler_purge_mail_events() to authenticated;
