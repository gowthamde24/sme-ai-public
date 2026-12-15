-- 14 Dec 2026 (owner, "all recommended"): THE REAL-DATA DOOR, OPTION A. Public sign-up cannot wait for the operator to open each workspace's door with four written references. So:
--   * the four references become STACK19'S OWN platform facts, recorded once by the operator (signup.platform_door; app.operator_set_platform_door), with the version of the words the owner agrees to;
--   * each new owner ticks four statements in the app (public.real_data_door_accept): the Owner of the workspace only, all four ticks, the CURRENT version of the words; the door then opens at once for that
--     workspace with the platform's references, and the acceptance is recorded (who, when, which version) in signup.real_data_acceptances;
--   * staff can close any workspace's door with one click (the existing admin_business_real_data with p_on = false); closing deletes nothing.
-- What is KEPT of the old rules: a workspace with protected records (the programmes / children module) still opens only after the special review (SM816: the tick is refused); the erasure workflow must exist (SM402);
-- calling hours, do-not-call and consent are separate gates and are not touched. Nothing is open until the operator records the platform facts (before that the status says unavailable).
-- Additive: two tables, one operator function, two client functions. Way back: delete the platform row (select app.operator_clear_platform_door();): no one can tick, doors already open stay open (close them in the console).

create table signup.platform_door (
  only_row          boolean primary key default true check (only_row),
  erasure_ref       text not null check (erasure_ref ~ '^[a-z][a-z0-9_-]{1,19}:[A-Za-z0-9._#/-]{1,96}$'),
  hosting_ref       text not null check (hosting_ref ~ '^[a-z][a-z0-9_-]{1,19}:[A-Za-z0-9._#/-]{1,96}$'),
  dpdp_review_ref   text not null check (dpdp_review_ref ~ '^[a-z][a-z0-9_-]{1,19}:[A-Za-z0-9._#/-]{1,96}$'),
  restore_drill_ref text not null check (restore_drill_ref ~ '^[a-z][a-z0-9_-]{1,19}:[A-Za-z0-9._#/-]{1,96}$'),
  statements_version text not null check (statements_version ~ '^[a-z0-9][a-z0-9.-]{0,29}$'),
  recorded_at       timestamptz not null default now()
);
alter table signup.platform_door enable row level security;
alter table signup.platform_door force row level security;
revoke all on signup.platform_door from public, anon, authenticated, service_role;
comment on table signup.platform_door is 'One row: Stack19''s own four references (erasure, hosting, data-protection review, restore drill) and the version of the four statements a new owner ticks. Written only by the operator. SAFE: references are document labels, not personal data.';

create table signup.real_data_acceptances (
  id                 uuid primary key default gen_random_uuid(),
  tenant_id          uuid not null references public.tenants (id) on delete restrict,
  user_id            uuid not null,
  statements_version text not null check (statements_version ~ '^[a-z0-9][a-z0-9.-]{0,29}$'),
  accepted_at        timestamptz not null default now(),
  unique (tenant_id, statements_version)
);
alter table signup.real_data_acceptances enable row level security;
alter table signup.real_data_acceptances force row level security;
revoke all on signup.real_data_acceptances from public, anon, authenticated, service_role;
comment on column signup.real_data_acceptances.user_id is 'PII: the owner who ticked (an id, no name). CLEAN-EXEMPT: uuid';
comment on column signup.real_data_acceptances.statements_version is 'SAFE: a version label. CLEAN-EXEMPT: pattern CHECK';

create function app.operator_set_platform_door(p_erasure text, p_hosting text, p_dpdp text, p_restore text, p_version text) returns void
language plpgsql set search_path = '' as
$$
begin
  if auth.uid() is not null then
    raise exception 'operator only' using errcode = '42501';
  end if;
  insert into signup.platform_door as d (only_row, erasure_ref, hosting_ref, dpdp_review_ref, restore_drill_ref, statements_version, recorded_at)
  values (true, p_erasure, p_hosting, p_dpdp, p_restore, p_version, now())
  on conflict (only_row) do update set erasure_ref = excluded.erasure_ref, hosting_ref = excluded.hosting_ref, dpdp_review_ref = excluded.dpdp_review_ref,
    restore_drill_ref = excluded.restore_drill_ref, statements_version = excluded.statements_version, recorded_at = now();
end $$;
revoke all on function app.operator_set_platform_door(text, text, text, text, text) from public, anon, authenticated, service_role;

create function app.operator_clear_platform_door() returns void language sql set search_path = '' as
$$ select case when auth.uid() is not null then (select 1 / 0) end; delete from signup.platform_door; $$;
revoke all on function app.operator_clear_platform_door() from public, anon, authenticated, service_role;

-- what the screen needs: any member may read it
create function public.real_data_door_status(p_tenant_id uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as
$$
declare d signup.platform_door; p public.tenant_data_policy;
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_tenant_member(p_tenant_id) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  select * into d from signup.platform_door;
  select * into p from public.tenant_data_policy x where x.tenant_id = p_tenant_id;
  return jsonb_build_object(
    'open', coalesce(p.real_data_allowed, false),
    'available', d.only_row is not null,
    'statements_version', d.statements_version,
    'accepted_version', (select a.statements_version from signup.real_data_acceptances a where a.tenant_id = p_tenant_id order by a.accepted_at desc limit 1),
    'accepted_at', (select a.accepted_at from signup.real_data_acceptances a where a.tenant_id = p_tenant_id order by a.accepted_at desc limit 1),
    'needs_special_review', app.module_enabled(p_tenant_id, 'programmes'),
    'can_accept', app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]));
end $$;
revoke all on function public.real_data_door_status(uuid) from public, anon;
grant execute on function public.real_data_door_status(uuid) to authenticated;

-- the Owner's four ticks
create function public.real_data_door_accept(p_tenant_id uuid, p_version text, p_ticks boolean[]) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare d signup.platform_door; t public.tenants; v_open boolean;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  select * into d from signup.platform_door;
  if d.only_row is null then
    raise exception 'not available yet' using errcode = 'SM402';
  end if;
  if p_version is distinct from d.statements_version then
    raise exception 'the words have changed: read them again' using errcode = '22023';
  end if;
  if p_ticks is null or coalesce(array_length(p_ticks, 1), 0) <> 4 or false = any (p_ticks) or exists (select 1 from unnest(p_ticks) x where x is null) then
    raise exception 'all four statements must be ticked' using errcode = '22023';
  end if;
  select * into t from public.tenants x where x.id = p_tenant_id and x.archived_at is null for update;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  if app.module_enabled(t.id, 'programmes') then
    raise exception 'a workspace with student records opens only after the children''s data review' using errcode = 'SM816';
  end if;
  if to_regprocedure('public.execute_erasure(uuid, boolean)') is null or to_regprocedure('public.request_erasure(uuid, uuid, text, uuid)') is null then
    raise exception 'the erasure workflow is not installed' using errcode = 'SM402';
  end if;
  select coalesce(p.real_data_allowed, false) into v_open from public.tenant_data_policy p where p.tenant_id = t.id;
  if not coalesce(v_open, false) then
    insert into public.tenant_data_policy as p (tenant_id, real_data_allowed, erasure_ref, hosting_ref, dpdp_review_ref, restore_drill_ref, opened_at, closed_at, changed_at)
    values (t.id, true, d.erasure_ref, d.hosting_ref, d.dpdp_review_ref, d.restore_drill_ref, now(), null, now())
    on conflict (tenant_id) do update
      set real_data_allowed = true, erasure_ref = excluded.erasure_ref, hosting_ref = excluded.hosting_ref, dpdp_review_ref = excluded.dpdp_review_ref,
          restore_drill_ref = excluded.restore_drill_ref, opened_at = now(), closed_at = null, changed_at = now();
  end if;
  insert into signup.real_data_acceptances (tenant_id, user_id, statements_version) values (t.id, auth.uid(), d.statements_version) on conflict (tenant_id, statements_version) do nothing;
  return public.real_data_door_status(t.id);
end $$;
revoke all on function public.real_data_door_accept(uuid, text, boolean[]) from public, anon;
grant execute on function public.real_data_door_accept(uuid, text, boolean[]) to authenticated;
