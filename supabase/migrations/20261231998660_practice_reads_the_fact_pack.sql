-- Practice talks with the same facts as a real call (22 Dec 2026): POST /talk-training/practice built its prompt with facts=[] and no notes, so a typed practice answered "I don't know" to the address, the hours and
-- the prices that a real call has, and an owner would think the assistant is broken. public.phone_fact_pack answered only the phone server's account (app.is_scheduler()). Now the workspace's OWN Owner or Admin may read
-- it too (practice is Owner/Admin only): it holds nothing but that business's own notes, questions, hours, catalogue and prices. Any other member, another workspace and anyone signed out are still refused.
-- A PATCH of the live definition (the guard only; every patch before it, the shop hours of 998650 included, stays): it stops if the guard is not there exactly once. Way back: the reverse replace.
do $patch$
declare
  v_def text := pg_get_functiondef('public.phone_fact_pack(uuid)'::regprocedure);
  v_old text := $q$  if auth.uid() is null or not app.is_scheduler() or p_tenant_id is null then
    perform app.phone_error('deny');
  end if;$q$;
  v_new text := $q$  -- the phone server's account, or this workspace's own Owner or Admin (practice: the same facts a call has)
  if auth.uid() is null or p_tenant_id is null or not (app.is_scheduler() or app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[])) then
    perform app.phone_error('deny');
  end if;$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'phone_fact_pack has changed: the practice-door patch no longer fits';
  end if;
  execute replace(v_def, v_old, v_new);
end;
$patch$;
