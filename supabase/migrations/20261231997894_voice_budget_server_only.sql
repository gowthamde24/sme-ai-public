-- The shared voice budget (the day's characters of our paid voice) is reserved and given back by the phone server's own identity only. Until now any signed-in account could call these two functions
-- and use the day's budget up. Exact-text patches of the 20261231300000 versions; each refuses to run when the text is not what it expects and does nothing when already patched.
-- Callers: the phone server (app/voice/budget.py) signs in as the scheduler account; nothing else calls them.
-- Reverse: put back "if auth.uid() is null then" in both (reports file).
do $patch$
declare
  v_old constant text := E'  if auth.uid() is null then\n    raise exception ''not signed in'' using errcode = ''42501'';\n  end if;';
  v_new constant text := E'  if auth.uid() is null or not app.is_scheduler() then\n    raise exception ''not signed in'' using errcode = ''42501'';\n  end if;';
  v_def text;
begin
  foreach v_def in array array[pg_get_functiondef('public.voice_budget_reserve(text, integer, text)'::regprocedure), pg_get_functiondef('public.voice_budget_release(uuid, integer)'::regprocedure)] loop
    if position('app.is_scheduler()' in v_def) > 0 then
      continue;
    end if;
    if position(v_old in v_def) = 0 then
      raise exception 'voice budget: a function is not the one this migration expects';
    end if;
    execute replace(v_def, v_old, v_new);
  end loop;
end
$patch$;
