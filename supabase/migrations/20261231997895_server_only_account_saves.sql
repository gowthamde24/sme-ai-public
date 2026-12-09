-- A WhatsApp account, a phone-number registration and a phone number are bound to a workspace by the SERVER, after it has checked with the other side that they are the workspace's own. Until now an Owner could
-- call the database functions directly with any ids. Three new functions (…_for) are for the server's own identity only (the scheduler account, which the phone server already uses); they take the person on whose
-- behalf it acts and check that person is an Owner of the workspace. The three old functions refuse a person unless the switch `client_account_saves` is on (OFF; the database tests turn it on, as they call the old
-- functions as an Owner). The new functions are made from the old ones' own text (so they are the same rules), exact-text patches; each refuses to run when the text is not what it expects.
-- Reverse: drop the three …_for functions and app.acting_owner, and take the switch check out of the three old functions (reports file).
alter table public.platform_flags drop constraint platform_flags_key_check;
alter table public.platform_flags add constraint platform_flags_key_check check (key in ('agents_enabled', 'selftest_enabled', 'research_enabled', 'requirement_enabled', 'assistant_enabled', 'outbox_enabled',
  'billing_enforced', 'lapse_erasure', 'testing_open_hours', 'legacy_billing_selfserve', 'terms_required_for_workspace', 'client_account_saves'));
insert into public.platform_flags (key, enabled) values ('client_account_saves', false) on conflict (key) do nothing;

create function app.client_saves_allowed() returns boolean
language sql stable security definer set search_path = ''
as $$ select coalesce((select f.enabled from public.platform_flags f where f.key = 'client_account_saves'), false) $$;
revoke all on function app.client_saves_allowed() from public, anon, authenticated, service_role;

create function app.acting_owner(p_user uuid, p_tenant uuid) returns boolean
language sql stable security definer set search_path = ''
as $$ select app.is_scheduler() and p_user is not null and exists (select 1 from public.memberships m where m.tenant_id = p_tenant and m.user_id = p_user and m.role = 'owner') $$;
revoke all on function app.acting_owner(uuid, uuid) from public, anon, authenticated, service_role;

create function app.make_server_variant(p_old regprocedure, p_old_name text, p_new_name text, p_first_param text, p_check_old text, p_check_new text, p_extra jsonb) returns void
language plpgsql set search_path = ''
as $$
declare
  v_def text := pg_get_functiondef(p_old);
  v_pair jsonb;
begin
  if position(p_check_old in v_def) = 0 then
    raise exception 'server variant: % is not the function this migration expects', p_old_name;
  end if;
  v_def := replace(v_def, 'public.' || p_old_name || '(' || p_first_param, 'public.' || p_new_name || '(p_user uuid, ' || p_first_param);
  v_def := replace(v_def, p_check_old, p_check_new);
  for v_pair in select * from jsonb_array_elements(p_extra) loop
    if position(v_pair ->> 0 in v_def) = 0 then
      raise exception 'server variant: % lacks %', p_old_name, v_pair ->> 0;
    end if;
    v_def := replace(v_def, v_pair ->> 0, v_pair ->> 1);
  end loop;
  execute v_def;
end
$$;
revoke all on function app.make_server_variant(regprocedure, text, text, text, text, text, jsonb) from public, anon, authenticated, service_role;

select app.make_server_variant('public.whatsapp_account_save(uuid, text, text, text, boolean, text)'::regprocedure, 'whatsapp_account_save', 'whatsapp_account_save_for', 'p_tenant_id uuid',
  'auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array[''owner'']::public.app_role[])', 'p_user is null or p_tenant_id is null or not app.acting_owner(p_user, p_tenant_id)',
  jsonb_build_array(jsonb_build_array(E'  perform app.require_aal2();\n', ''), jsonb_build_array('auth.uid()', 'p_user')));
select app.make_server_variant('public.phone_kyc_save(uuid, uuid, text, text, text, text, text)'::regprocedure, 'phone_kyc_save', 'phone_kyc_save_for', 'p_tenant_id uuid',
  'v_uid is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array[''owner'']::public.app_role[])', 'v_uid is null or p_tenant_id is null or not app.acting_owner(p_user, p_tenant_id)',
  jsonb_build_array(jsonb_build_array(E'  perform app.require_aal2();\n', ''), jsonb_build_array('v_uid uuid := auth.uid();', 'v_uid uuid := p_user;')));
select app.make_server_variant('public.phone_number_attach(uuid, text, text, text)'::regprocedure, 'phone_number_attach', 'phone_number_attach_for', 'p_tenant_id uuid',
  'auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array[''owner'']::public.app_role[])', 'p_user is null or p_tenant_id is null or not app.acting_owner(p_user, p_tenant_id)',
  jsonb_build_array(jsonb_build_array(E'  perform app.require_aal2();\n', '')));
drop function app.make_server_variant(regprocedure, text, text, text, text, text, jsonb);

revoke all on function public.whatsapp_account_save_for(uuid, uuid, text, text, text, boolean, text) from public, anon;
grant execute on function public.whatsapp_account_save_for(uuid, uuid, text, text, text, boolean, text) to authenticated;
revoke all on function public.phone_kyc_save_for(uuid, uuid, uuid, text, text, text, text, text) from public, anon;
grant execute on function public.phone_kyc_save_for(uuid, uuid, uuid, text, text, text, text, text) to authenticated;
revoke all on function public.phone_number_attach_for(uuid, uuid, text, text, text) from public, anon;
grant execute on function public.phone_number_attach_for(uuid, uuid, text, text, text) to authenticated;

-- the three old functions: a person may call them directly only while the switch is on
do $patch$
declare
  v_old constant text := E'  perform app.require_aal2();';
  v_new constant text := E'  if not app.client_saves_allowed() then\n    raise exception ''not allowed'' using errcode = ''42501'';\n  end if;\n  perform app.require_aal2();';
  v_def text;
begin
  foreach v_def in array array[pg_get_functiondef('public.whatsapp_account_save(uuid, text, text, text, boolean, text)'::regprocedure), pg_get_functiondef('public.phone_kyc_save(uuid, uuid, text, text, text, text, text)'::regprocedure),
                               pg_get_functiondef('public.phone_number_attach(uuid, text, text, text)'::regprocedure)] loop
    if position('client_saves_allowed' in v_def) > 0 then
      continue;
    end if;
    if position(v_old in v_def) = 0 then
      raise exception 'account saves: a function is not the one this migration expects';
    end if;
    execute replace(v_def, v_old, v_new);
  end loop;
end
$patch$;
