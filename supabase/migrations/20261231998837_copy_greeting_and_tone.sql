-- A copy of the main assistant may have its OWN greeting and its OWN tone (owner, 25 Dec 2026: "change an employee on its own page, by voice or typing"). Until now both were the shop's for everybody.
-- No new column: a copy never used `opening_line` ({language: text}) and `style` of its row. They now hold its own greeting and tone; empty = the shop's, exactly as before.
--   ai_employees.style                     takes the seven tones of a call (app/telephony/tone.py CHOICES), not only the first four words
--   employee_json                          a copy says `own_talk: true`: the API offers a greeting or a tone of its own only where a call would really use it (this migration is there)
--   employee_runtime (what a call reads)   the key `copy` also has `greeting` and `tone`, each only when the copy has one. The main assistant, the older role type and a copy without them: the same record to the letter
-- Writing goes through employee_update as before (Owner/Admin of the workspace, words checked there).
-- Way back: employee_json and employee_runtime of 20261231998827 (create or replace); the wider check can stay.

-- If somebody saves an AI employee at that moment, give up after 5 seconds with nothing changed instead of making every request wait behind it.
set local lock_timeout = '5s';
alter table public.ai_employees drop constraint if exists ai_employees_style_check;
alter table public.ai_employees add constraint ai_employees_style_check
  check (style is null or style in ('friendly', 'respectful', 'quick', 'casual', 'professional', 'calm_caring', 'cheerful', 'confident'));

do $patch$
declare
  v_def text := pg_get_functiondef('app.employee_json(uuid,uuid)'::regprocedure);
  v_old text := $q$jsonb_build_object('copy_of_main', true,$q$;
  v_new text := $q$jsonb_build_object('copy_of_main', true, 'own_talk', true,$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'copy greeting and tone: employee_json is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

do $patch$
declare
  v_def text := pg_get_functiondef('public.employee_runtime(uuid,uuid,text)'::regprocedure);
  v_old text := $q$'copy', jsonb_build_object(
    'main_id', v_main,$q$;
  v_new text := $q$'copy', case when v_copy.opening_line <> '{}'::jsonb then jsonb_build_object('greeting', v_copy.opening_line) else '{}'::jsonb end
    || case when v_copy.style is not null then jsonb_build_object('tone', v_copy.style) else '{}'::jsonb end
    || jsonb_build_object(
    'main_id', v_main,$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'copy greeting and tone: employee_runtime is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;
