-- Agreement to be PHONED is the person's answer to words that say so (owner, 30 Nov 2026). A lead form's ticked box (Meta, our website form, a connected tool) records phone agreement only when the wording the person ticked mentions a
-- phone call; "I accept the terms" or "you may WhatsApp me" does not. WhatsApp is recorded as before, and the wording is kept as evidence either way. Without it the lead is shown and not called.
create function app.consent_words_mention_a_call(p_text text) returns boolean language sql immutable set search_path = '' as
$$
  select coalesce(
    p_text ~* '(\mcall(s|ed|ing)?\M|\mring me\M|\mphone me\M|\m(by|over|via|on) (the |my )?(tele)?phone\M)'
    or p_text ~ '(కాల్|ఫోన్ చే|ఫోన్‌ చే|कॉल|फ़ोन कर|फोन कर|ಕರೆ ಮಾಡ|ಕಾಲ್|அழைக்|கால் செய|വിളിക്ക|കോൾ)', false)
$$;
revoke all on function app.consent_words_mention_a_call(text) from public, anon, authenticated, service_role;

do $do$
declare
  v_old constant text := $q$      continue when v_current = 'granted';
$q$;
  v_new constant text := $q$      continue when v_current = 'granted';
      continue when v_channel = 'phone' and not app.consent_words_mention_a_call(p_item ->> 'disclaimer');
$q$;
  v_f record;
  v_done int := 0;
begin
  for v_f in select p.oid, p.prosrc from pg_proc p join pg_namespace n on n.oid = p.pronamespace
              where n.nspname = 'app' and p.proname in ('meta_consent_apply', 'web_consent_apply')
  loop
    if (length(v_f.prosrc) - length(replace(v_f.prosrc, v_old, ''))) <> length(v_old) then
      raise exception 'a consent function does not read as expected';
    end if;
    execute replace(pg_get_functiondef(v_f.oid), v_old, v_new);
    v_done := v_done + 1;
  end loop;
  if v_done <> 2 then
    raise exception 'expected the two consent functions, found %', v_done;
  end if;
end $do$;
