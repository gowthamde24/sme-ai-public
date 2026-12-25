-- "Connect the caller to my phone" (26 Dec 2026): what happens on an incoming call when the caller asks for a person.
--   public.call_hand_over_settings   one row per workspace. No row, or `enabled` false = as before: the assistant says that somebody will call back, and a to-do is kept. The to-do is kept in every case.
--   public.call_hand_over_get        Owner and Admin read it
--   public.call_hand_over_set        the Owner only: calls of real customers go to this number. An Indian mobile, never a number an assistant answers (the call would come back to one): SM524 for a line of this workspace, SM525 for anybody else's (the refusal does not say why)
--   public.call_hand_over_for_call   the phone server's account, at the start of an incoming call: the row while it is on, complete and still not a line of any workspace; else null
-- The days are 1 (Monday) to 7 (Sunday) and the times minutes of the day in India; `to_minute` is not included.
-- The number is a person's: never in the audit trail (the trail says that it changed), erased with the workspace, in the workspace export.
-- Adds one table and three functions; changes nothing that exists. It may run before or after the API (the API asks for it only with CALL_HAND_OVER=true).
-- Way back: drop the three functions, the two rows of erasure.registry and the table.
create table public.call_hand_over_settings (
  tenant_id   uuid primary key references public.tenants (id) on delete restrict,
  id          uuid not null default gen_random_uuid() unique,   -- a person's erasure names the rows it looked at by `id` (app.erasure_sweep): every table in the sweep has one
  enabled     boolean not null default false,
  phone       text check (phone is null or phone ~ '^\+91[6-9][0-9]{9}$' or phone ~ 'erased[:-]1'),
  days        smallint[] not null default '{1,2,3,4,5,6}' check (days <@ '{1,2,3,4,5,6,7}'::smallint[] and cardinality(days) between 1 and 7),
  from_minute smallint not null default 600 check (from_minute between 0 and 1439),
  to_minute   smallint not null default 1140 check (to_minute between 1 and 1440),
  set_by      uuid,
  updated_at  timestamptz not null default now(),
  check (from_minute < to_minute)
);
comment on table public.call_hand_over_settings is '26 Dec 2026: whether a caller who asks for a person is connected to the owner''s own phone, to which number, and when. No row = never (the team calls back). Written only by call_hand_over_set (Owner).';
comment on column public.call_hand_over_settings.phone is 'PII: the mobile number of the person callers are connected to. Erased with the workspace. CLEAN-EXEMPT: strict pattern CHECK (+91 and ten digits)';
comment on column public.call_hand_over_settings.id is 'SAFE: a random id, only for the erasure report. CLEAN-EXEMPT: uuid';
comment on column public.call_hand_over_settings.days is 'SAFE: ISO weekdays 1 to 7. CLEAN-EXEMPT: closed CHECK list';
comment on column public.call_hand_over_settings.set_by is 'SAFE: a user id. CLEAN-EXEMPT: uuid';
alter table public.call_hand_over_settings enable row level security;
alter table public.call_hand_over_settings force row level security;
revoke all on public.call_hand_over_settings from public, anon, authenticated, service_role;
grant select on public.call_hand_over_settings to authenticated;
create policy call_hand_over_settings_select on public.call_hand_over_settings for select to authenticated
  using (tenant_id = any (((select app.my_tenant_ids_with_role(array['owner', 'admin']::public.app_role[])))::uuid[]));
create trigger call_hand_over_settings_forbid_tenant_id_change before update on public.call_hand_over_settings for each row execute function app.forbid_tenant_id_change();
create trigger audit_call_hand_over_settings after insert or update or delete on public.call_hand_over_settings for each row execute function app.audit_row_change('call_hand_over_setting', 'phone');

insert into erasure.registry (table_name, column_name, scope, strategy, replacement) values
  ('call_hand_over_settings', 'phone', 'tenant', 'null',      'erased:1'),
  ('call_hand_over_settings', 'phone', 'sweep',  'substring', 'erased:1');

create function public.call_hand_over_get(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.phone_error('deny');
  end if;
  return coalesce((select jsonb_build_object('enabled', s.enabled, 'phone', case when s.phone ~ '^\+91[6-9][0-9]{9}$' then s.phone end, 'days', to_jsonb(s.days), 'from_minute', s.from_minute, 'to_minute', s.to_minute, 'updated_at', s.updated_at)
                     from public.call_hand_over_settings s where s.tenant_id = p_tenant_id),
                  jsonb_build_object('enabled', false, 'phone', null, 'days', '[1, 2, 3, 4, 5, 6]'::jsonb, 'from_minute', 600, 'to_minute', 1140, 'updated_at', null));
end;
$$;
revoke all on function public.call_hand_over_get(uuid) from public, anon;
grant execute on function public.call_hand_over_get(uuid) to authenticated;

create function public.call_hand_over_set(p_tenant_id uuid, p_enabled boolean, p_phone text, p_days integer[], p_from integer, p_to integer) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_days smallint[];
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform app.phone_error('deny');
  end if;
  select array_agg(distinct d::smallint order by d::smallint) into v_days from unnest(p_days) d where d between 1 and 7;
  if p_enabled is null or p_from is null or p_to is null or p_from < 0 or p_to > 1440 or p_from >= p_to
     or v_days is null or cardinality(v_days) <> cardinality(p_days)
     or (p_phone is not null and p_phone !~ '^\+91[6-9][0-9]{9}$') or (p_enabled and p_phone is null) then
    perform app.phone_error('invalid');
  end if;
  if exists (select 1 from public.phone_numbers n where n.tenant_id = p_tenant_id and n.number = p_phone) then
    raise exception 'this number is answered by the assistant' using errcode = 'SM524';
  end if;
  if exists (select 1 from public.phone_numbers n where n.number = p_phone) then   -- somebody else's line: not said
    raise exception 'callers cannot be connected to this number' using errcode = 'SM525';
  end if;
  insert into public.call_hand_over_settings (tenant_id, enabled, phone, days, from_minute, to_minute, set_by, updated_at)
  values (p_tenant_id, p_enabled, p_phone, v_days, p_from::smallint, p_to::smallint, auth.uid(), now())
  on conflict (tenant_id) do update set enabled = excluded.enabled, phone = excluded.phone, days = excluded.days, from_minute = excluded.from_minute, to_minute = excluded.to_minute,
    set_by = excluded.set_by, updated_at = excluded.updated_at;
  return public.call_hand_over_get(p_tenant_id);
end;
$$;
revoke all on function public.call_hand_over_set(uuid, boolean, text, integer[], integer, integer) from public, anon;
grant execute on function public.call_hand_over_set(uuid, boolean, text, integer[], integer, integer) to authenticated;

create function public.call_hand_over_for_call(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  return (select jsonb_build_object('enabled', true, 'phone', s.phone, 'days', to_jsonb(s.days), 'from_minute', s.from_minute, 'to_minute', s.to_minute)
            from public.call_hand_over_settings s
           where s.tenant_id = p_tenant_id and s.enabled and s.phone ~ '^\+91[6-9][0-9]{9}$'
             and not exists (select 1 from public.phone_numbers n where n.number = s.phone));
end;
$$;
revoke all on function public.call_hand_over_for_call(uuid) from public, anon;
grant execute on function public.call_hand_over_for_call(uuid) to authenticated;
