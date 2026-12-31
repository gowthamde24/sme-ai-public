-- Number renewal, part 3 (31 Dec 2026): the notices before a number's month renews, and before a number would be released (owner's decision 30 Dec 2026).
--
-- Kinds, per number and paid month (pricing.number_notices: one row each, so never twice):
--   due_7d      7 days before paid_until, while it renews (the date and the price)
--   due_2d      2 days before
--   grace       the rent could not be taken: add credits before {grace_until} (one mail during the grace days; no word about a release)
--   held        the rent could not be taken: "will be released on {release_on}" (the first notice of the 7 days we promise)
--   release_3d  3 days before release_on, still held
--   release_1d  1 day before (the last warning)
--   stopped     the Owner stopped renewing: one confirmation (works until paid_until, then released), no other notice
-- release_on (app.number_release_on): held: the last day of the month of (hold + 7 days), India date (VoiceLink months end on a month's last day; part 5 checks
-- the real VoiceLink end before anything is released); stopped: the paid-until date.
-- Its OWN switch, ops.line_settings.number_notices (app.operator_set_number_notices): 'off' (the default: nothing is sent), 'due_only' (the 7- and 2-day
-- notices and the grace mail, no word about a release), 'all' (also held, release warnings and the stop confirmation). 'all' is refused while
-- ops.line_settings.number_release_enabled (added here, false; part 5 switches it, after the Terms of 2027-01-02 are live) is false: no mail promises a
-- release the system does not make. And only while rent is on (number_rent_enabled), never for an archived, demo or billing-exempt workspace.
-- Never a date in the past (a release date already gone: no notice); the price is the one that will be charged (pricing.settings), not the last one.
-- No burst when it is switched on: one notice per number at a time, the nearest (2 days before 7, the last warning before the 3-day one before held); a stop
-- is confirmed only within 2 days of the press (rent row changed then), never for numbers stopped long before. E-mail to the Owners (the worker, through
-- the existing claim-wait machinery: send, then mark; a failed send waits and retries; kind 'mail_number'). The Today card and the bell come with C2's screens.
-- Rollback: docs/releases/rollback-998901-renewal-notices.sql
-- patched-in-place-ok: public.scheduler_mail_failed (exact-once text check), workspace.claim_waits_kind_check (one more kind, as 998852 did for its check)

set local lock_timeout = '5s';

alter table ops.line_settings add column number_notices text not null default 'off' check (number_notices in ('off', 'due_only', 'all'));
alter table ops.line_settings add column number_release_enabled boolean not null default false;
comment on column ops.line_settings.number_release_enabled is 'SAFE: a switch. Releasing numbers (number renewal part 5); false until that part and the Terms of 2027-01-02 are live. CLEAN-EXEMPT: boolean';
comment on column ops.line_settings.number_notices is 'SAFE: a closed word. The renewal notices: off / due_only (7 and 2 days before) / all (also held, release warnings, stop confirmation; only once the Terms of 2027-01-02 are live). CLEAN-EXEMPT: closed CHECK list';
create function app.operator_set_number_notices(p_mode text) returns void language plpgsql security definer set search_path = '' as
$$
begin
  if p_mode is null or p_mode not in ('off', 'due_only', 'all') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  if p_mode = 'all' and not coalesce((select s.number_release_enabled from ops.line_settings s), false) then
    raise exception 'release notices need the release part on' using errcode = '22023';
  end if;
  update ops.line_settings set number_notices = p_mode, updated_at = now() where only_row;
end $$;
revoke all on function app.operator_set_number_notices(text) from public, anon, authenticated, service_role;

create table pricing.number_notices (
  phone_number_id uuid not null references public.phone_numbers (id) on delete cascade,
  tenant_id       uuid not null references public.tenants (id) on delete restrict,
  kind            text not null check (kind in ('due_7d', 'due_2d', 'grace', 'held', 'release_3d', 'release_1d', 'stopped')),
  for_until       timestamptz not null,   -- the rent row's paid_until the notice was about: names the month
  at              timestamptz not null default now(),
  primary key (phone_number_id, kind, for_until)
);
create index number_notices_tenant_idx on pricing.number_notices (tenant_id);
comment on table pricing.number_notices is 'Platform data: which renewal notice went to a workspace for which number and month (one row each: never twice). No personal data.';
comment on column pricing.number_notices.kind is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
alter table pricing.number_notices enable row level security;
alter table pricing.number_notices force row level security;
revoke all on pricing.number_notices from public, anon, authenticated, service_role;

create function app.number_release_on(r pricing.number_rent) returns date language sql stable set search_path = '' as
$$
  select case
           when r.status = 'held' then (date_trunc('month', ((coalesce(r.held_at, now()) + interval '7 days') at time zone 'Asia/Kolkata')) + interval '1 month - 1 day')::date
           when not r.renew then (r.paid_until at time zone 'Asia/Kolkata')::date
         end
$$;
revoke all on function app.number_release_on(pricing.number_rent) from public, anon, authenticated, service_role;

-- the mail kind joins the claim-wait lists
do $patch$
declare
  v_def text := (select pg_get_constraintdef(c.oid) from pg_constraint c where c.conrelid = 'workspace.claim_waits'::regclass and c.conname = 'claim_waits_kind_check');
  v_fn  text := pg_get_functiondef('public.scheduler_mail_failed(text, uuid, uuid, integer)'::regprocedure);
  v_old constant text := $q$p_kind not in ('mail_lapse', 'mail_pending', 'mail_trial',$q$;
  v_new constant text := $q$p_kind not in ('mail_number', 'mail_lapse', 'mail_pending', 'mail_trial',$q$;
begin
  if v_def is null or (length(v_def) - length(replace(v_def, 'ARRAY[', ''))) / length('ARRAY[') <> 1 or position('mail_number' in v_def) > 0
     or (length(v_fn) - length(replace(v_fn, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'renewal notices: claim_waits_kind_check or scheduler_mail_failed is not what this migration expects';
  end if;
  alter table workspace.claim_waits drop constraint claim_waits_kind_check;
  execute 'alter table workspace.claim_waits add constraint claim_waits_kind_check ' || replace(v_def, 'ARRAY[', 'ARRAY[''mail_number''::text, ');
  execute replace(v_fn, v_old, v_new);
end
$patch$;

create function public.scheduler_number_notices_due(p_limit integer default 50) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $f$
declare
  v_now  timestamptz := app.outbox_now();
  v_mode text;
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 200 then
    perform app.scheduler_error('invalid');
  end if;
  select s.number_notices into v_mode from ops.line_settings s where coalesce(s.number_rent_enabled, false);
  if coalesce(v_mode, 'off') = 'off' then
    return '[]'::jsonb;
  end if;
  return coalesce((select jsonb_agg(to_jsonb(d)) from (
    select r.tenant_id, t.name as tenant_name, r.phone_number_id, k.kind, r.paid_until as for_until, right(n.number, 4) as last4,
           to_char(r.paid_until at time zone 'Asia/Kolkata', 'YYYY-MM-DD') as paid_until_on,
           app.number_release_on(r)::text as release_on, to_char(r.grace_until at time zone 'Asia/Kolkata', 'YYYY-MM-DD') as grace_until_on,
           (select s.extra_number_paise from pricing.settings s) as price_paise,
           app.billing_mail_language(r.tenant_id) as language,
           coalesce((select jsonb_agg(u.email order by u.email) from public.memberships m join auth.users u on u.id = m.user_id
                      where m.tenant_id = r.tenant_id and m.role = 'owner' and u.email is not null), '[]'::jsonb) as emails,
           k.wait_ref, coalesce((select q.sent from workspace.claim_waits q where q.kind = 'mail_number' and q.ref = k.wait_ref), 0) as sent
      from pricing.number_rent r
      join public.phone_numbers n on n.id = r.phone_number_id
      join public.tenants t on t.id = r.tenant_id
      cross join lateral (
        select w.kind, app.mail_ref('mail_number', r.tenant_id, r.phone_number_id::text || ':' || w.kind || ':' || extract(epoch from r.paid_until)::text) as wait_ref
          from (select case
                         when not r.renew and r.updated_at >= v_now - interval '2 days' then 'stopped'
                         when not r.renew then null
                         when r.status = 'held' and app.number_release_on(r) < (v_now at time zone 'Asia/Kolkata')::date then null   -- never a date already gone
                         when r.status = 'grace' and r.grace_until > v_now then 'grace'
                         when r.status = 'held' and v_now >= (app.number_release_on(r)::timestamp at time zone 'Asia/Kolkata') - interval '1 day' then 'release_1d'
                         when r.status = 'held' and v_now >= (app.number_release_on(r)::timestamp at time zone 'Asia/Kolkata') - interval '3 days' then 'release_3d'
                         when r.status = 'held' then 'held'
                         when r.status = 'active' and r.paid_until > v_now and r.paid_until <= v_now + interval '2 days' then 'due_2d'
                         when r.status = 'active' and r.paid_until > v_now and r.paid_until <= v_now + interval '7 days' then 'due_7d'
                       end as kind) w
         where w.kind is not null and (v_mode = 'all' or w.kind in ('due_7d', 'due_2d', 'grace'))
           and (v_mode <> 'all' or coalesce((select s.number_release_enabled from ops.line_settings s), false) or w.kind in ('due_7d', 'due_2d', 'grace'))) k
     where t.archived_at is null and not t.billing_exempt and not coalesce(t.demo, false)
       and not exists (select 1 from pricing.number_notices x where x.phone_number_id = r.phone_number_id and x.kind = k.kind and x.for_until = r.paid_until)
       and not (k.kind = 'due_7d' and exists (select 1 from pricing.number_notices x where x.phone_number_id = r.phone_number_id and x.kind = 'due_2d' and x.for_until = r.paid_until))
       and not exists (select 1 from workspace.claim_waits q where q.kind = 'mail_number' and q.ref = k.wait_ref and q.next_at > v_now)
     order by r.paid_until, r.phone_number_id
     limit p_limit) d), '[]'::jsonb);
end
$f$;
comment on function public.scheduler_number_notices_due(integer) is 'The worker: renewal notices due now (7 and 2 days before, held, 3 days and 1 day before the release, the stop confirmation), per number and paid month, with the Owners'' e-mail addresses. Scheduler only.';
revoke all on function public.scheduler_number_notices_due(integer) from public, anon;
grant execute on function public.scheduler_number_notices_due(integer) to authenticated;

create function public.scheduler_number_notice_mark(p_number_id uuid, p_kind text, p_for_until timestamptz) returns jsonb
language plpgsql
security definer
set search_path = ''
as $f$
declare
  v_tenant uuid;
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_number_id is null or p_for_until is null or p_kind is null or p_kind not in ('due_7d', 'due_2d', 'grace', 'held', 'release_3d', 'release_1d', 'stopped') then
    perform app.scheduler_error('invalid');
  end if;
  select n.tenant_id into v_tenant from public.phone_numbers n where n.id = p_number_id;
  if v_tenant is null then
    perform app.scheduler_error('reference');
  end if;
  insert into pricing.number_notices (phone_number_id, tenant_id, kind, for_until) values (p_number_id, v_tenant, p_kind, p_for_until) on conflict do nothing;
  delete from workspace.claim_waits q where q.kind = 'mail_number' and q.ref = app.mail_ref('mail_number', v_tenant, p_number_id::text || ':' || p_kind || ':' || extract(epoch from p_for_until)::text);
  return jsonb_build_object('marked', true);
end
$f$;
revoke all on function public.scheduler_number_notice_mark(uuid, text, timestamptz) from public, anon;
grant execute on function public.scheduler_number_notice_mark(uuid, text, timestamptz) to authenticated;
