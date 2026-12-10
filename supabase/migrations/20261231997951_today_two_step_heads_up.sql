-- TODAY HEADS-UP: TWO-STEP SIGN-IN IS OFF (10 Dec 2026, the 9 Dec app audit). Today's "Needs you" shows `two_step_off` to an OWNER who has not turned on an authenticator
-- ("Protect your account: turn on two-step sign-in", one button to Settings > Security). The second factor stays optional for everyone (ADR 0115): this is a nudge, never a block.
--   * public.person_heads_up: one row per person and kind that says "do not show this until <date>". Not tied to a workspace (a person's own choice), no client access (RLS forced, every grant revoked); it leaves
--     with the person's account (on delete cascade).
--   * public.heads_up_dismiss(kind, days): the signed-in person's own "Not now, don't remind me": 30 days by default, at most 365 (the nudge comes back by itself, so a forgotten choice never hides it for good).
--   * app.operator_exempt_heads_up(email, kind): the operator's exemption for an account that has chosen not to use the feature (until 'infinity'); never callable by a client role.
--   * app.today_two_step_off(tenant): one row for the signed-in caller when the caller is an Owner of the tenant, has no verified authenticator (app.second_factor_on) and has not dismissed it; the row's id is stable per
--     person and workspace (a state, not an event: it disappears the moment the factor is verified). It tells a person nothing but their own setting.
--   * public.today_summary gets the item by the same guarded patch as `credits_low` (992210): it stops with an error, changing nothing, when the function is not the text this migration expects.
-- The API shows the kind only with TODAY_TWO_STEP_HEADS_UP on (off by default); do not turn it on before the web offers "Not now"; the database always answers.
create table public.person_heads_up (
  user_id    uuid not null references auth.users (id) on delete cascade,
  kind       text not null check (kind in ('two_step_off')),
  until      timestamptz not null,
  created_at timestamptz not null default now(),
  primary key (user_id, kind)
);
comment on table public.person_heads_up is 'SAFE: a person''s own choice to hide one heads-up kind until a date. No client access; written only by public.heads_up_dismiss and app.operator_exempt_heads_up.';
comment on column public.person_heads_up.kind is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column public.person_heads_up.until is 'SAFE: a date. CLEAN-EXEMPT: a timestamp';
alter table public.person_heads_up enable row level security;
alter table public.person_heads_up force row level security;
revoke all on public.person_heads_up from public, anon, authenticated, service_role;

create function public.heads_up_dismiss(p_kind text, p_days integer default 30) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_until timestamptz;
begin
  if auth.uid() is null then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_kind is null or p_kind not in ('two_step_off') or p_days is null or p_days not between 1 and 365 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_until := now() + make_interval(days => p_days);
  insert into public.person_heads_up (user_id, kind, until) values (auth.uid(), p_kind, v_until)
  on conflict (user_id, kind) do update set until = excluded.until
    where public.person_heads_up.until <> 'infinity'::timestamptz;   -- an operator's exemption is never shortened by a button
  return jsonb_build_object('kind', p_kind, 'until', (select h.until from public.person_heads_up h where h.user_id = auth.uid() and h.kind = p_kind));
end $$;
revoke all on function public.heads_up_dismiss(text, integer) from public, anon;
grant execute on function public.heads_up_dismiss(text, integer) to authenticated;

create function app.operator_exempt_heads_up(p_email text, p_kind text) returns integer
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_n integer;
begin
  if p_kind is null or p_kind not in ('two_step_off') or p_email is null or btrim(p_email) = '' then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  insert into public.person_heads_up (user_id, kind, until)
    select u.id, p_kind, 'infinity'::timestamptz from auth.users u where lower(u.email) = lower(btrim(p_email))
  on conflict (user_id, kind) do update set until = 'infinity'::timestamptz;
  get diagnostics v_n = row_count;
  return v_n;   -- 1 = done, 0 = no such account (nothing changed)
end $$;
revoke all on function app.operator_exempt_heads_up(text, text) from public, anon, authenticated, service_role;

create function app.today_two_step_off(p_tenant uuid) returns table (id uuid, at timestamptz)
language sql
stable
security definer
set search_path = ''
as $$
  select md5('two_step_off:' || p_tenant::text || ':' || auth.uid()::text)::uuid, app.outbox_now()
   where auth.uid() is not null and app.has_tenant_role(p_tenant, array['owner']::public.app_role[])
     and not app.second_factor_on(auth.uid())
     and not exists (select 1 from public.person_heads_up h where h.user_id = auth.uid() and h.kind = 'two_step_off' and h.until > now())
$$;
revoke all on function app.today_two_step_off(uuid) from public;
grant execute on function app.today_two_step_off(uuid) to authenticated;   -- today_summary runs as the caller; this answers the caller's own row and only for an Owner of that workspace

do $patch$
declare
  v_def    text := pg_get_functiondef('public.today_summary(uuid)'::regprocedure);
  v_marker constant text := E'      from app.today_phone_needs_prices(p_tenant_id) pp\n     where v_decider\n';
  v_new    text;
begin
  if position(v_marker in v_def) = 0 or position('two_step_off' in v_def) > 0 then
    raise exception 'needs-you: the Today function is not the one this migration expects';
  end if;
  v_new := replace(v_def, v_marker, v_marker
    || E'    union all\n'
    || E'    select ''two_step_off'', ts.id, ''Your account''::text, null::text, ''followup_desk'', ''two_step'', null::bigint, ts.at, ''security'', p_tenant_id\n'
    || E'      from app.today_two_step_off(p_tenant_id) ts\n'
    || E'     where v_decider\n');
  execute v_new;
end
$patch$;
