-- An incoming call starts in the language the SHOP chose (25 Dec 2026). Until now every shop's calls started in the one language of the phone server (TELEPHONY_INBOUND_LANGUAGE), although each shop's choice is stored
-- (public.assistant_settings.main_language) and the app says "the call starts in ...". The phone server's account could not read it.
--   public.call_sound_for_call(tenant)   also answers `main_language` of that one workspace; null when it has saved no settings (the call then starts in the phone server's language, as before)
-- The definition of 20261231994000 word for word, with that one key added. Same signature, owner, security definer, search_path and rights (create or replace keeps them; nothing is granted). It still answers only the
-- scheduler account, and every call reads it already: no extra read. No table and no data change.
-- Any release order works: an older API does not look at the key; a newer API without this migration starts in the phone server's language.
-- Way back: run the `create or replace function public.call_sound_for_call` of 20261231994000_follow_up_owed.sql again.

create or replace function public.call_sound_for_call(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return app.call_voice_json(p_tenant_id)
    || coalesce((select jsonb_build_object('speed', s.speed, 'style', s.style) from public.assistant_settings s where s.tenant_id = p_tenant_id), '{}'::jsonb)
    || coalesce((select jsonb_build_object('pack_id', w.pack_code) from packs.workspace_pack w where w.tenant_id = p_tenant_id), '{}'::jsonb)
    || jsonb_build_object('main_language', (select s.main_language from public.assistant_settings s where s.tenant_id = p_tenant_id));
end;
$$;
