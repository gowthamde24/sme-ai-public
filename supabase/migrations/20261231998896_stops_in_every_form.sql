-- Stops in every form (31 Dec 2026, package 2): people who write only a stop are stopped and never become a lead, however they write it.
--
-- A third review of 998895 found:
--   1  a website / portal form whose text is only "STOP" from a person on a campaign list still made them a lead and an alert: app.lead_intake_core
--      calls app.contact_lead (which makes a lead of anything but a campaign list) BEFORE the arrival row whose stop check would have said no.
--   2  stops the API and the database did not know, so these people were not stopped at all: "నిలిపివేయండి", "STOP 🙏" (emoji around the word),
--      "don't send" (an apostrophe), "बंद करो।" (a danda).
--
--   A  app.text_is_only_a_stop: the same list as the API's whatsapp/optout.py (a test compares the lists AND the texts) and the same cleaning: NFKC,
--      lower case, apostrophes removed, invisible joiners and emoji selectors dropped, punctuation of every script, symbols and currency signs and
--      emoji turned into spaces; at most 60 characters after cleaning; politeness at either end dropped (please, pls, దయచేసి, कृपया, ದಯವಿಟ್ಟು ...);
--      a repeated word counted once ("STOP STOP"); "S T O P" joined; still the WHOLE text only ("please stop by tomorrow" is not a stop). Plus
--      'reschedule' / 'cancel' (replies to a visit message). A bare "don't send" / "mat bhejo" is NOT a stop (it can answer "Shall I send the
--      photos?"); the API holds the automatic reply to it and to a longer message that asks to stop (mentions_opt_out).
--   B  app.lead_intake_core: a form from a person whose newest lead is hidden (on a campaign list only) and whose text is only a stop keeps them hidden
--      (contact_lead is asked as for a campaign list, which never makes a lead); the arrival row is still written.
--   C  app.erase_tenant also deletes workspace.enquiry_not_asking (ids only).
-- patched-in-place-ok: app.text_is_only_a_stop (998895 md5(prosrc) 2d6d05f7fb3cbd956f182fc98c5a0949), app.lead_intake_core, app.erase_tenant (exact-once text checks)
-- Rollback: docs/releases/rollback-998896-stops-in-every-form.sql (after 998897's).

set local lock_timeout = '5s';

do $guard$
begin
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'text_is_only_a_stop') is distinct from '2d6d05f7fb3cbd956f182fc98c5a0949' then
    raise exception 'stops in every form: app.text_is_only_a_stop is not the 998895 body';
  end if;
end
$guard$;

-- ------------------------------------------------------------------------------------------------------------------------------ A
create or replace function app.text_is_only_a_stop(p_text text) returns boolean
language plpgsql
immutable
set search_path = ''
as $f$
declare
  v text;
  t text[];
  o text[] := '{}';
  k integer;
begin
  -- the same cleaning as whatsapp/optout.py: NFKC, lower case, apostrophes removed, invisible joiners and emoji selectors dropped; punctuation of every
  -- script, symbols ($+<=>^|~ too), currency signs and emoji become spaces
  v := regexp_replace(
         regexp_replace(
           regexp_replace(lower(normalize(coalesce(p_text, ''), NFKC)), '[''\u2019\u2018`\u00b4\u02bc]', '', 'g'),
           '[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\ufe00-\ufe0f\u20e3]', '', 'g'),
         '[[:punct:][:space:][:cntrl:]$+<=>^|~\u00a2-\u00a5\u20a0-\u20cf\u0964\u0965\u2000-\u206f\u2190-\u2bff\u3000-\u303f\U0001f000-\U0001faff]+', ' ', 'g');
  v := btrim(v);
  if v = '' or char_length(v) > 60 then
    return false;   -- a long message is never only a stop (the same limit as the API, after cleaning)
  end if;
  t := string_to_array(v, ' ');
  if cardinality(t) > 1 and not exists (select 1 from unnest(t) x where x !~ '^[a-z]$') then
    t := array[array_to_string(t, '')];   -- "S T O P"
  end if;
  while cardinality(t) > 0 and t[1] = any (array['dayachesi', 'dayavittu', 'kindly', 'kripaya', 'kripya', 'pl', 'please', 'pls', 'plss', 'plz', 'कृपया', 'దయచేసి', 'ದಯವಿಟ್ಟು']) loop
    t := t[2:];
  end loop;
  while cardinality(t) > 0 and t[cardinality(t)] = any (array['dayachesi', 'dayavittu', 'kindly', 'kripaya', 'kripya', 'pl', 'please', 'pls', 'plss', 'plz', 'कृपया', 'దయచేసి', 'ದಯವಿಟ್ಟು']) loop
    t := t[1:cardinality(t) - 1];
  end loop;
  for k in 1 .. coalesce(cardinality(t), 0) loop
    if cardinality(o) = 0 or o[cardinality(o)] <> t[k] then
      o := o || t[k];   -- "STOP STOP": counted once
    end if;
  end loop;
  return array_to_string(o, ' ') = any (array['aapandi', 'aapu', 'apandi', 'band kar do', 'band karein', 'band karo', 'band kijiye', 'cancel', 'do not message', 'do not message me', 'do not send messages', 'dont message', 'dont message me', 'dont send messages', 'message aapandi', 'message band karo', 'message cheyakandi', 'message nillisi', 'nilipiveyandi', 'nillisi', 'nillisu', 'no more messages', 'opt out', 'optout', 'quit', 'remove me', 'reschedule', 'ruko', 'stop', 'stop all', 'stop all messages', 'stop it', 'stop messages', 'stop messaging', 'stop messaging me', 'stop sending', 'stop sending me messages', 'stop sending messages', 'stopp', 'unsubscribe', 'unsubscribe me', 'अनसब्सक्राइब', 'बंद', 'बंद कर दो', 'बंद करें', 'बंद करो', 'बंद कीजिए', 'मैसेज बंद करो', 'मैसेज मत करो', 'मैसेज मत भेजो', 'रुको', 'रोको', 'संदेश बंद करो', 'सदस्यता रद्द', 'स्टाप', 'स्टॉप', 'అన్సబ్స్క్రైబ్', 'ఆపండి', 'ఆపు', 'ఆపేయండి', 'ఆపేయి', 'నిలిపివేయండి', 'నిలిపివేయి', 'మెసేజ్ ఆపండి', 'మెసేజ్ చేయకండి', 'మెసేజ్ పంపకండి', 'సందేశాలు ఆపండి', 'స్టాపు', 'స్టాప్', 'ನಿಲ್ಲಿಸಿ', 'ನಿಲ್ಲಿಸಿಬಿಡಿ', 'ನಿಲ್ಲಿಸು', 'ಮೆಸೇಜ್ ಕಳಿಸಬೇಡಿ', 'ಮೆಸೇಜ್ ನಿಲ್ಲಿಸಿ', 'ಸಂದೇಶ ನಿಲ್ಲಿಸಿ', 'ಸ್ಟಾಪ್']);
end
$f$;
revoke all on function app.text_is_only_a_stop(text) from public, anon, authenticated, service_role;

-- ------------------------------------------------------------------------------------------------------------------------------ B
do $patch$
declare
  v_def text := pg_get_functiondef('app.lead_intake_core(uuid, uuid, text, uuid, jsonb, boolean)'::regprocedure);
  v_old constant text := $q$      if v_found then
        v_lead := app.contact_lead(p_tenant, v_contact.id, p_tag);$q$;
  v_new constant text := $q$      if v_found then
        v_lead := app.contact_lead(p_tenant, v_contact.id,
                    case when app.text_is_only_a_stop(v_msg)
                               and coalesce((select l.audience_only from public.leads l where l.tenant_id = p_tenant and l.contact_id = v_contact.id and l.archived_at is null
                                              order by l.created_at desc, l.id desc limit 1), false)
                         then 'campaign' else p_tag end);   -- package 2: only a stop from a person on a campaign list: they stay hidden (contact_lead finds their lead, unchanged)$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'stops in every form: app.lead_intake_core is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

-- ------------------------------------------------------------------------------------------------------------------------------ C
do $patch$
declare
  v_def text := pg_get_functiondef('app.erase_tenant(public.erasure_requests)'::regprocedure);
  v_at constant text := $a$  delete from workspace.visit_asks where workspace_id = r.tenant_id;$a$;
begin
  if (length(v_def) - length(replace(v_def, v_at, ''))) / length(v_at) <> 1 or position('enquiry_not_asking' in v_def) > 0 then
    raise exception 'stops in every form: app.erase_tenant is not the function this migration expects';
  end if;
  execute replace(v_def, v_at, $b$  delete from workspace.enquiry_not_asking where tenant_id = r.tenant_id;   -- package 2: ids only
  get diagnostics n = row_count;
  v_counts := app.erasure_add(v_counts, 'enquiry_not_asking.deleted', n);
$b$ || v_at);
end
$patch$;
