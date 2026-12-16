-- 15 Dec 2026 (owner: the founder welcome mail, English only, Mail 1 goes in before launch): one e-mail, once, right after a person's account setup is finished.
-- The worker asks which people are due (public.scheduler_welcome_mail_due), sends, and marks the outcome (public.scheduler_welcome_mail_mark). Both are for the scheduler login only (app.is_scheduler()).
-- Due = account setup finished in the last 3 days, the e-mail confirmed, the person is the Owner of the workspace the setup made, not Stack19 staff, and the workspace is not billing-exempt, demo or archived
-- (so the pilot shops and the practice workspace never get it). Never twice: a person with a 'sent' row is never due again; a failed try is tried again at most 3 times, 10 minutes apart, then left alone.
-- Nothing is sent unless the worker setting WELCOME_MAIL is on (default off). The table holds no address, no name and no text: only the person's id, the outcome and counts.
-- Additive. Way back: set WELCOME_MAIL off (nothing more is sent); `drop table signup.welcome_mails; drop function public.scheduler_welcome_mail_due(integer), public.scheduler_welcome_mail_mark(uuid, boolean);`

create table signup.welcome_mails (
  user_id    uuid primary key references auth.users (id) on delete cascade,
  outcome    text not null check (outcome in ('sent', 'failed')),
  attempts   integer not null default 1 check (attempts between 1 and 3),
  updated_at timestamptz not null default now()
);
comment on table signup.welcome_mails is 'The founder welcome mail: one row per person once it was sent (or tried). No address, no name, no text. Written only by public.scheduler_welcome_mail_mark.';
comment on column signup.welcome_mails.outcome is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
alter table signup.welcome_mails enable row level security;
revoke all on table signup.welcome_mails from public, anon, authenticated, service_role;

create function public.scheduler_welcome_mail_due(p_limit integer default 20) returns jsonb language plpgsql stable security definer set search_path = '' as
$$
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return jsonb_build_object('items', coalesce((
    select jsonb_agg(x.item order by x.at) from (
      select a.created_at as at, jsonb_build_object(
               'user_id', u.id,
               'tenant_id', t.id,
               'email', u.email,
               'first_name', left(split_part(btrim(coalesce(p.display_name, '')), ' ', 1), 40),
               'business_name', t.name,
               'business_type', a.business_type,
               'language', a.language,
               'credit_paise', coalesce((select sum(l.amount_paise) from pricing.wallet_lots l where l.tenant_id = t.id and l.source = 'free_start'), 0)) as item
        from public.account_setups a
        join auth.users u on u.id = a.user_id
        join public.tenants t on t.id = a.created_tenant_id
        left join public.users p on p.id = u.id
       where a.created_at > now() - interval '3 days'
         and u.email_confirmed_at is not null and u.email is not null
         and not exists (select 1 from admin.staff s where s.user_id = u.id)
         and not t.billing_exempt and not t.demo and t.archived_at is null
         and exists (select 1 from public.memberships m where m.tenant_id = t.id and m.user_id = u.id and m.role = 'owner')
         and not exists (select 1 from signup.welcome_mails w where w.user_id = u.id and (w.outcome = 'sent' or w.attempts >= 3 or w.updated_at > now() - interval '10 minutes'))
       order by a.created_at
       limit greatest(1, least(coalesce(p_limit, 20), 50))) x), '[]'::jsonb));
end $$;

create function public.scheduler_welcome_mail_mark(p_user_id uuid, p_sent boolean) returns void language plpgsql security definer set search_path = '' as
$$
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_user_id is null or p_sent is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  insert into signup.welcome_mails as w (user_id, outcome, attempts, updated_at)
  values (p_user_id, case when p_sent then 'sent' else 'failed' end, 1, now())
  on conflict (user_id) do update
    set outcome = case when w.outcome = 'sent' or p_sent then 'sent' else 'failed' end,
        attempts = case when w.outcome = 'sent' or p_sent then w.attempts else least(w.attempts + 1, 3) end,
        updated_at = now();
end $$;

revoke all on function public.scheduler_welcome_mail_due(integer), public.scheduler_welcome_mail_mark(uuid, boolean) from public, anon;
grant execute on function public.scheduler_welcome_mail_due(integer), public.scheduler_welcome_mail_mark(uuid, boolean) to authenticated;
