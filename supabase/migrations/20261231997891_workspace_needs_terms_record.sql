-- A workspace can be required to have a terms record behind it, whichever way it is made (9 Dec 2026, for the opening of sign-up). The first-time setup already refuses without one; this covers every insert a
-- signed-in person causes. OFF unless the operator switches it on (app.operator_set_terms_required(true)), so scripts, tests and existing paths work as before. Operator and server inserts (no signed-in person)
-- are never asked. SM308 -> the API's existing "accept the terms first" answer.
-- Reverse: drop the trigger and the two functions; the switch row may stay.
alter table public.platform_flags drop constraint platform_flags_key_check;
alter table public.platform_flags add constraint platform_flags_key_check check (key in ('agents_enabled', 'selftest_enabled', 'research_enabled', 'requirement_enabled', 'assistant_enabled', 'outbox_enabled',
  'billing_enforced', 'lapse_erasure', 'testing_open_hours', 'legacy_billing_selfserve', 'terms_required_for_workspace'));
insert into public.platform_flags (key, enabled) values ('terms_required_for_workspace', false) on conflict (key) do nothing;

create function app.workspace_needs_terms() returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid uuid := auth.uid();
begin
  if v_uid is not null
     and coalesce((select f.enabled from public.platform_flags f where f.key = 'terms_required_for_workspace'), false)
     and not exists (select 1 from public.terms_acceptances a where a.user_id = v_uid)
     and not exists (select 1 from integrations.policy_acceptances a where a.user_id = v_uid and a.kind = 'terms') then
    raise exception 'the terms were not accepted' using errcode = 'SM308';
  end if;
  return new;
end;
$$;
revoke all on function app.workspace_needs_terms() from public, anon, authenticated, service_role;

create trigger tenants_need_terms before insert on public.tenants for each row execute function app.workspace_needs_terms();

create function app.operator_set_terms_required(p_enabled boolean) returns void
language sql
set search_path = ''
as $$ update public.platform_flags set enabled = coalesce(p_enabled, false) where key = 'terms_required_for_workspace' $$;
revoke all on function app.operator_set_terms_required(boolean) from public, anon, authenticated, service_role;
