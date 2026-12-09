-- The first month held for a phone number is given back by the server only (9 Dec 2026). Until now an Owner could place the hold and cancel it again by hand, repeatedly, and each cancel paid the money back
-- as a new credit lot with a fresh 90-day life. The cancel through the app is unchanged for the person: the server (the billing account) makes the call after it has checked the Owner. Marking the hold as
-- used by a bought number ('applied') stays with the Owner's own call (no money moves).
-- The patch refuses (raises) when the text it expects is not exactly there; applying it twice is a no-op.
do $do$
declare
  v_def  text;
  v_old  constant text := E'  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array[''owner'']::public.app_role[]) then\n    raise exception ''not allowed'' using errcode = ''42501'';\n  end if;\n  if p_outcome = ''refunded'' then\n';
  v_new  constant text := E'  if auth.uid() is null or p_tenant_id is null\n     or not (case when p_outcome = ''refunded'' then app.is_billing_webhook() else app.has_tenant_role(p_tenant_id, array[''owner'']::public.app_role[]) end) then\n    raise exception ''not allowed'' using errcode = ''42501'';\n  end if;\n  if p_outcome = ''refunded'' then\n';
begin
  select pg_get_functiondef('public.line_reserve_close(uuid,text)'::regprocedure) into strict v_def;
  if position('app.is_billing_webhook()' in v_def) > 0 then
    return;   -- already patched
  end if;
  if (length(v_def) - length(replace(v_def, v_old, ''))) <> length(v_old) then
    raise exception 'public.line_reserve_close does not read as expected';
  end if;
  execute replace(v_def, v_old, v_new);
end $do$;
