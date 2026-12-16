-- Consent evidence: the PAGE the person ticked on (owner decision "follow Outpero's approach", 15 Dec 2026; Release C).
-- The wording the person saw (disclaimer_text), when they agreed (consent_given_at) and the form's own name (form_name) are stored since 984500. What was missing is WHERE: the page address.
--   * public.lead_consent_evidence gets `page_url`: the address of the page the form stood on, WITHOUT any query string or fragment (those can hold a person's details), at most 300 characters, http(s) only.
--     A browser's own post carries it in its Referer header (the API cuts the query off); a connected tool may send it as `consent_page`.
--   * app.web_consent_apply stores it (an exact-text patch of the live function; it refuses to run when the text is not what it expects and does nothing when already patched).
-- Additive: one nullable column, one patched function. No data change. Outbound calling stays off in production.

alter table public.lead_consent_evidence add column page_url text check (page_url is null or (char_length(page_url) between 8 and 300 and page_url ~ '^https?://[^[:space:]?#]+$' and app.text_is_clean(page_url)));
comment on column public.lead_consent_evidence.page_url is 'SAFE: the address of the page the form stood on, no query and no fragment, http(s) only. CLEAN-EXEMPT: pattern CHECK';

do $patch$
declare
  v_def  text := pg_get_functiondef('app.web_consent_apply(uuid, uuid, uuid, text, jsonb)'::regprocedure);
  v_cols constant text := 'ticked, consent_given_at, form_name)';
  v_new  constant text := E'ticked, consent_given_at, form_name, page_url)';
  v_tail constant text := 'then v_form else null end);';
  v_with constant text := E'then v_form else null end,\n          case when coalesce(p_item ->> ''page'', '''') ~ ''^https?://[^[:space:]?#]+$'' and char_length(p_item ->> ''page'') between 8 and 300 and app.text_is_clean(p_item ->> ''page'') then p_item ->> ''page'' else null end);';
begin
  if position('page_url' in v_def) > 0 then
    return;
  end if;
  if position(v_cols in v_def) = 0 or position(v_tail in v_def) = 0 then
    raise exception 'consent page: app.web_consent_apply is not the function this migration expects';
  end if;
  execute replace(replace(v_def, v_cols, v_new), v_tail, v_with);
end
$patch$;
