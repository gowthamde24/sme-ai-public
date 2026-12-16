-- 15 Dec 2026 (owner: "everything should be ready before launch"): the NOTICE BOARD. Staff (owner and support) write short banners: info, planned maintenance or incident; for everyone or for chosen businesses;
-- with a start and an end time; text in English and, if wanted, Telugu, Hindi and Kannada. The customer app's top bar and the sign-in page read the live ones. Plain text only, no title, no delete: "End now" is the way out.
--   * public.admin_notice_create / admin_notice_end / admin_notices_list: staff only (owner, support), every write is in the staff log (actions notice_create and notice_end).
--   * public.public_notices(): what the sign-in page may show (audience "all", live now), for anyone; public.tenant_notices(tenant): the same plus the ones addressed to that workspace, for its members.
-- The tables hold staff-written text only: no customer data. A notice is at most 30 days long. Additive. Way back: `drop function` the five functions, `drop table ops.notices;` (the audit constraint keeps two extra words, harmless).

create table ops.notices (
  id         uuid primary key default gen_random_uuid(),
  kind       text not null check (kind in ('info', 'maintenance', 'incident')),
  audience   text not null check (audience in ('all', 'selected')),
  tenant_ids uuid[],
  starts_at  timestamptz not null,
  ends_at    timestamptz not null,
  text_en    text not null check (char_length(text_en) between 3 and 300 and app.text_is_clean(text_en)),
  text_te    text check (text_te is null or (char_length(text_te) between 3 and 300 and app.text_is_clean(text_te))),
  text_hi    text check (text_hi is null or (char_length(text_hi) between 3 and 300 and app.text_is_clean(text_hi))),
  text_kn    text check (text_kn is null or (char_length(text_kn) between 3 and 300 and app.text_is_clean(text_kn))),
  created_by uuid,
  created_at timestamptz not null default now(),
  ended_at   timestamptz,
  check (ends_at > starts_at and ends_at <= starts_at + interval '30 days'),
  check ((audience = 'all' and tenant_ids is null) or (audience = 'selected' and cardinality(tenant_ids) between 1 and 200))
);
comment on table ops.notices is 'Staff-written banners for the customer app and the sign-in page. Text written by staff only; no customer data.';
comment on column ops.notices.kind is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column ops.notices.audience is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column ops.notices.text_en is 'SAFE: staff-written notice text. CLEAN-EXEMPT: validated by app.text_is_clean and a length CHECK';
comment on column ops.notices.text_te is 'SAFE: staff-written notice text. CLEAN-EXEMPT: validated by app.text_is_clean and a length CHECK';
comment on column ops.notices.text_hi is 'SAFE: staff-written notice text. CLEAN-EXEMPT: validated by app.text_is_clean and a length CHECK';
comment on column ops.notices.text_kn is 'SAFE: staff-written notice text. CLEAN-EXEMPT: validated by app.text_is_clean and a length CHECK';
alter table ops.notices enable row level security;
alter table ops.notices force row level security;
revoke all on table ops.notices from public, anon, authenticated, service_role;

-- the audit trail knows the two new actions
do $do$
declare v_def text; v_name text;
begin
  select c.conname, pg_get_constraintdef(c.oid) into strict v_name, v_def from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%analysis%';
  if position('notice_create' in v_def) > 0 then
    return;
  end if;
  execute format('alter table admin.audit drop constraint %I', v_name);
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''analysis''::text', '''analysis''::text, ''notice_create''::text, ''notice_end''::text');
end $do$;

create function app.notice_json(n ops.notices) returns jsonb language sql stable set search_path = '' as
$$ select jsonb_build_object('id', n.id, 'kind', n.kind, 'ends_at', n.ends_at,
                             'text', jsonb_strip_nulls(jsonb_build_object('en', n.text_en, 'te', n.text_te, 'hi', n.text_hi, 'kn', n.text_kn))) $$;
revoke all on function app.notice_json(ops.notices) from public, anon, authenticated, service_role;

-- staff: every notice, newest first (100), with its state
create function public.admin_notices_list() returns jsonb language plpgsql stable security definer set search_path = '' as
$$
begin
  perform admin.staff_check(array['owner', 'support']);
  return jsonb_build_object('items', coalesce((
    select jsonb_agg(jsonb_strip_nulls(jsonb_build_object(
             'id', n.id, 'kind', n.kind, 'audience', n.audience, 'tenant_ids', to_jsonb(n.tenant_ids), 'starts_at', n.starts_at, 'ends_at', coalesce(n.ended_at, n.ends_at),
             'state', case when n.ended_at is not null or n.ends_at <= now() then 'ended' when n.starts_at > now() then 'scheduled' else 'live' end,
             'text', jsonb_strip_nulls(jsonb_build_object('en', n.text_en, 'te', n.text_te, 'hi', n.text_hi, 'kn', n.text_kn)), 'created_at', n.created_at)) order by n.created_at desc)
      from (select * from ops.notices order by created_at desc limit 100) n), '[]'::jsonb));
end $$;

create function public.admin_notice_create(p_kind text, p_audience text, p_tenant_ids uuid[], p_starts_at timestamptz, p_ends_at timestamptz, p_text jsonb, p_reason_text text default null) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_reason text; v_row ops.notices;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_kind is null or p_audience is null or p_starts_at is null or p_ends_at is null or p_text is null or jsonb_typeof(p_text) <> 'object' or p_ends_at <= now() then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  if p_audience = 'selected' and (p_tenant_ids is null or cardinality(p_tenant_ids) not between 1 and 200
       or exists (select 1 from unnest(p_tenant_ids) t(id) where not exists (select 1 from public.tenants x where x.id = t.id and x.archived_at is null))) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_reason := admin.act_reason('other', coalesce(nullif(btrim(coalesce(p_reason_text, '')), ''), 'Notice board'));
  begin
    insert into ops.notices (kind, audience, tenant_ids, starts_at, ends_at, text_en, text_te, text_hi, text_kn, created_by)
    values (p_kind, p_audience, case when p_audience = 'selected' then p_tenant_ids end, p_starts_at, p_ends_at, btrim(p_text ->> 'en'), nullif(btrim(coalesce(p_text ->> 'te', '')), ''),
            nullif(btrim(coalesce(p_text ->> 'hi', '')), ''), nullif(btrim(coalesce(p_text ->> 'kn', '')), ''), v_staff.user_id)
    returning * into v_row;
  exception when check_violation or not_null_violation then
    raise exception 'invalid input' using errcode = '22023';
  end;
  perform admin.log(v_staff.user_id, 'notice_create', null, null, 'other', v_reason, 'business', v_row.id::text, false);
  return jsonb_strip_nulls(jsonb_build_object('id', v_row.id, 'kind', v_row.kind, 'audience', v_row.audience, 'tenant_ids', to_jsonb(v_row.tenant_ids), 'starts_at', v_row.starts_at, 'ends_at', v_row.ends_at,
           'state', case when v_row.starts_at > now() then 'scheduled' else 'live' end,
           'text', jsonb_strip_nulls(jsonb_build_object('en', v_row.text_en, 'te', v_row.text_te, 'hi', v_row.text_hi, 'kn', v_row.text_kn)), 'created_at', v_row.created_at));
end $$;

create function public.admin_notice_end(p_id uuid) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_row ops.notices;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_id is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  update ops.notices set ended_at = now() where id = p_id and ended_at is null and ends_at > now() returning * into v_row;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  perform admin.log(v_staff.user_id, 'notice_end', null, null, 'other', 'Notice ended', 'business', p_id::text, false);
  return jsonb_strip_nulls(jsonb_build_object('id', v_row.id, 'kind', v_row.kind, 'audience', v_row.audience, 'tenant_ids', to_jsonb(v_row.tenant_ids), 'starts_at', v_row.starts_at, 'ends_at', v_row.ended_at,
           'state', 'ended', 'text', jsonb_strip_nulls(jsonb_build_object('en', v_row.text_en, 'te', v_row.text_te, 'hi', v_row.text_hi, 'kn', v_row.text_kn)), 'created_at', v_row.created_at));
end $$;

-- the sign-in page: the live notices for everyone (no sign-in needed)
create function public.public_notices() returns jsonb language sql stable security definer set search_path = '' as
$$ select jsonb_build_object('items', coalesce((
     select jsonb_agg(app.notice_json(n) order by case n.kind when 'incident' then 1 when 'maintenance' then 2 else 3 end, n.starts_at desc)
       from ops.notices n where n.audience = 'all' and n.ended_at is null and n.starts_at <= now() and n.ends_at > now()), '[]'::jsonb)) $$;

-- a workspace's members: the same, plus what was addressed to this workspace
create function public.tenant_notices(p_tenant uuid) returns jsonb language plpgsql stable security definer set search_path = '' as
$$
begin
  if auth.uid() is null or p_tenant is null or not app.has_tenant_role(p_tenant, array['owner', 'admin', 'sales', 'viewer']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return jsonb_build_object('items', coalesce((
    select jsonb_agg(app.notice_json(n) order by case n.kind when 'incident' then 1 when 'maintenance' then 2 else 3 end, n.starts_at desc)
      from ops.notices n where (n.audience = 'all' or p_tenant = any (n.tenant_ids)) and n.ended_at is null and n.starts_at <= now() and n.ends_at > now()), '[]'::jsonb));
end $$;

revoke all on function public.admin_notices_list(), public.admin_notice_create(text, text, uuid[], timestamptz, timestamptz, jsonb, text), public.admin_notice_end(uuid), public.tenant_notices(uuid) from public, anon;
grant execute on function public.admin_notices_list(), public.admin_notice_create(text, text, uuid[], timestamptz, timestamptz, jsonb, text), public.admin_notice_end(uuid), public.tenant_notices(uuid) to authenticated;
revoke all on function public.public_notices() from public;
grant execute on function public.public_notices() to anon, authenticated;
