-- "What you sell" lists of the kind `digital` offered the delivery choice "Collect in shop" (10 Dec 2026, the non-retail first-run audit): a course, an e-book or a template is not collected in a shop. The choice
-- becomes "Collect in person". Two parts, both exact and both stopping with an error, changing nothing, if the text is not what they expect:
--   1. public.sell_list_create (the function that gives a new list its sensible columns) is patched by exact text;
--   2. the delivery columns that were already made from it say the new word (only the exact old element is replaced: a choice the owner added or renamed stays).
-- The WHAT_YOU_SELL_LISTS switch is OFF on production, so there are no such lists there yet; staging may have some.
do $patch$
declare
  v_def text := pg_get_functiondef('public.sell_list_create(uuid,uuid,text,text)'::regprocedure);
  v_old constant text := $q$array['Instant link', 'By post', 'Collect in shop', 'On a call', 'None']$q$;
  v_new constant text := $q$array['Instant link', 'By post', 'Collect in person', 'On a call', 'None']$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'sell_list_create has changed: the delivery-choice patch no longer fits';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

update public.sell_list_columns
   set choices = array_replace(choices, 'Collect in shop', 'Collect in person')
 where key = 'delivery' and type = 'choice' and choices @> array['Collect in shop'];
