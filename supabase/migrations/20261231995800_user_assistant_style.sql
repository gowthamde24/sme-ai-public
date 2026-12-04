-- "How the assistant talks to ME" (2 Dec 2026; docs/contracts/voice-styles.md section 1, setting B): the speaking style of the owner's own assistant, saved per USER, not per workspace. One small table, one row a person.
-- A person reads and writes only their own row, through two functions that also check they are a member of the workspace they ask from. The value is one of the seven style words; null removes the row (back to the business default).
create table public.user_assistant_style (
  user_id    uuid primary key,
  value      text not null check (value in ('friendly', 'respectful', 'quick', 'professional', 'calm_caring', 'cheerful', 'confident')),
  updated_at timestamptz not null default now()
);
comment on table public.user_assistant_style is '2 Dec 2026: the speaking style of a person''s own assistant. One row a person; read and written only by that person through the functions.';
comment on column public.user_assistant_style.value is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
alter table public.user_assistant_style enable row level security;
alter table public.user_assistant_style force row level security;
revoke all on public.user_assistant_style from public, anon, authenticated, service_role;
grant select on public.user_assistant_style to authenticated;
create policy user_assistant_style_select on public.user_assistant_style for select to authenticated using (user_id = (select auth.uid()));

create function public.me_assistant_style_get(p_tenant_id uuid) returns text
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_tenant_member(p_tenant_id) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return (select s.value from public.user_assistant_style s where s.user_id = auth.uid());
end;
$$;
revoke all on function public.me_assistant_style_get(uuid) from public, anon;
grant execute on function public.me_assistant_style_get(uuid) to authenticated;

create function public.me_assistant_style_set(p_tenant_id uuid, p_value text) returns text
language plpgsql
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_tenant_member(p_tenant_id) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_value is null then
    delete from public.user_assistant_style where user_id = auth.uid();
    return null;
  end if;
  begin
    insert into public.user_assistant_style as s (user_id, value) values (auth.uid(), p_value)
    on conflict (user_id) do update set value = excluded.value, updated_at = now();
  exception when check_violation then
    raise exception 'invalid input' using errcode = '22023';
  end;
  return p_value;
end;
$$;
revoke all on function public.me_assistant_style_set(uuid, text) from public, anon;
grant execute on function public.me_assistant_style_set(uuid, text) to authenticated;
