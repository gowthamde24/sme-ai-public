-- 21 Dec 2026 (C2, on staging): the approve card said "2 people" over five names, some of them people who are left out. public.task_get's sample now holds only people the plan is for (not excluded by the owner, not skipped).
-- The people who are left out come with their reason in plan.skipped_sample (the API). Nothing else changes. Way back: the body of 20261207090000.
do $patch$
declare
  v_def text := pg_get_functiondef('public.task_get(uuid,uuid)'::regprocedure);
  v_old constant text := 'x.status <> ''excluded'' order by x.seq limit 5';
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'task_get has changed: the sample patch no longer fits';
  end if;
  execute replace(v_def, v_old, 'x.status not in (''excluded'', ''skipped'') order by x.seq limit 5');
end $patch$;
