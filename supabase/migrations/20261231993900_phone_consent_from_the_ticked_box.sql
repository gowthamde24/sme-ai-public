-- Agreement to be phoned from a Meta lead form (30 Nov 2026, completes 20261231993400): a Meta form's stored wording is the whole disclaimer (heading, paragraph and every box), so a paragraph that mentions a call let
-- "I accept the terms" record agreement to be phoned. Only the words of the BOX the person ticked count (`box_text`, sent by the API; none means no). The earlier intake function, which had no wording rule at all, follows it too.
do $do$
declare
  v_old constant text := $q$app.consent_words_mention_a_call(p_item ->> 'disclaimer')$q$;
  v_def text;
begin
  select pg_get_functiondef(p.oid) into strict v_def from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'meta_consent_apply';
  if (length(v_def) - length(replace(v_def, v_old, ''))) <> length(v_old) then
    raise exception 'the Meta consent function does not read as expected';
  end if;
  execute replace(v_def, v_old, $q$app.consent_words_mention_a_call(p_item ->> 'box_text')$q$);
end $do$;

do $do$
declare
  v_old constant text := $q$        continue when v_current = 'granted';
$q$;
  v_new constant text := $q$        continue when v_current = 'granted';
        continue when v_channel = 'phone' and not app.consent_words_mention_a_call(v_item ->> 'box_text');
$q$;
  v_def text;
begin
  select pg_get_functiondef(p.oid) into strict v_def from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'scheduler_lead_meta_consent';
  if (length(v_def) - length(replace(v_def, v_old, ''))) <> length(v_old) then
    raise exception 'the earlier Meta consent function does not read as expected';
  end if;
  execute replace(v_def, v_old, v_new);
end $do$;
