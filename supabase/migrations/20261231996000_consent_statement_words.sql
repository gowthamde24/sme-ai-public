-- The consent record says WHICH WORDS the owner saw (2 Dec 2026; planner and owner: "a legal record that names the old version is wrong").
-- The one-screen "Add leads" asks "Did these people ask you to contact them?" and the owner presses "Yes, they asked us to contact them". The record of that press must carry the version of THOSE words and the
-- words themselves, not the version of the 27 Oct wording that `app.lead_consent_store` writes ('dr-2026-10-27').
--   * a new nullable column `statement_text` (the exact English words shown, 10 to 800 characters; null on every older record);
--   * a NEW internal function `app.lead_consent_store_v2` and a NEW public function `public.lead_consent_confirm_v2` (the Owner or an Admin, a second factor is not asked, as with the first); the closed list of
--     versions it accepts is 'dr-2026-10-27' and 'dr-2026-12-02-asked';
--   * NOTHING existing is changed or dropped: the old functions keep their signature and behaviour (an older API, and every other caller, are untouched). A "keep only" choice stores no record, so it has no version.
alter table public.lead_consents add column statement_text text check (statement_text is null or (char_length(statement_text) between 10 and 800 and app.text_is_clean(statement_text)));
comment on column public.lead_consents.statement_text is 'SAFE: the exact English words of the question and the answer the owner pressed (server wording, not customer text). Null on records made before 2 Dec 2026.';

create function app.lead_consent_store_v2(p_tenant uuid, p_id uuid, p_source uuid, p_list text, p_purpose text, p_basis text, p_how text, p_actor uuid, p_version text, p_text text) returns public.lead_consents
language plpgsql
security definer
set search_path = ''
as $$
declare
  c public.lead_consents;
begin
  if p_id is null or p_list is null or p_purpose is null or p_basis is null or p_how is null
     or p_basis not in ('explicit_consent', 'legitimate_use', 'contractual')
     or p_version is null or p_version not in ('dr-2026-10-27', 'dr-2026-12-02-asked')
     or p_text is null or char_length(btrim(p_text)) not between 10 and 800 or not app.text_is_clean(p_text)
     or char_length(btrim(p_list)) not between 1 and 120 or char_length(btrim(p_purpose)) not between 1 and 300 or char_length(btrim(p_how)) not between 1 and 300
     or not app.text_is_clean(p_list) or not app.text_is_clean(p_purpose) or not app.text_is_clean(p_how) then
    perform app.lead_error('invalid');
  end if;
  select * into c from public.lead_consents x where x.tenant_id = p_tenant and x.id = p_id;
  if found then
    if c.list_name <> btrim(p_list) or c.purpose <> btrim(p_purpose) or c.basis::text <> p_basis or c.how_collected <> btrim(p_how) or c.source_id is distinct from p_source
       or c.statement_version <> p_version or c.statement_text is distinct from btrim(p_text) then
      perform app.lead_error('conflict');
    end if;
    return c;
  end if;
  insert into public.lead_consents (id, tenant_id, source_id, list_name, purpose, basis, how_collected, statement_version, statement_text, confirmed_by)
  values (p_id, p_tenant, p_source, btrim(p_list), btrim(p_purpose), p_basis::public.consent_basis, btrim(p_how), p_version, btrim(p_text), p_actor)
  returning * into c;
  return c;
end;
$$;
revoke all on function app.lead_consent_store_v2(uuid, uuid, uuid, text, text, text, text, uuid, text, text) from public, anon, authenticated;

create function public.lead_consent_confirm_v2(p_tenant_id uuid, p_id uuid, p_list_name text, p_purpose text, p_basis text, p_how_collected text, p_statement_version text, p_statement_text text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  c public.lead_consents;
begin
  -- the consent is the OWNER's word: an Owner or an Admin confirms it (a Sales member keeps the people and nothing is sent to them)
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.lead_error('deny');
  end if;
  c := app.lead_consent_store_v2(p_tenant_id, p_id, null, p_list_name, p_purpose, p_basis, p_how_collected, auth.uid(), p_statement_version, p_statement_text);
  return app.lead_consent_json(c);
end;
$$;
revoke all on function public.lead_consent_confirm_v2(uuid, uuid, text, text, text, text, text, text) from public, anon;
grant execute on function public.lead_consent_confirm_v2(uuid, uuid, text, text, text, text, text, text) to authenticated;
