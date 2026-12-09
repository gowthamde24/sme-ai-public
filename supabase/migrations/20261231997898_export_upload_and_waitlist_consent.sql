-- Two small closings (9 Dec 2026).
--   1. The person's export bucket and uploads exist only while that person has an export being made (queued or running). Until now the bucket could be created at any time and files of up to 50 MB put into it
--      without limit in number. The export flow is unchanged: begin, bucket, upload, finish.
--   2. A repeat join to the waitlist can only WITHDRAW marketing consent, never give it: a consent is given by the person on the form the first time, not by whoever types the same address again.
-- Every text patch refuses (raises) when the text it expects is not exactly there; applying twice is a no-op.

-- ------------------------------------------------------------------------------------------------------------------------------ 1. exports
create function app.export_upload_allowed() returns boolean language sql stable security definer set search_path = '' as
$$ select exists (select 1 from privacy.data_exports e where e.user_id = (select auth.uid()) and e.status in ('queued', 'running') and e.cleaned_at is null) $$;
revoke all on function app.export_upload_allowed() from public, anon, service_role;
grant execute on function app.export_upload_allowed() to authenticated;

drop policy exports_objects_insert on storage.objects;
create policy exports_objects_insert on storage.objects for insert to authenticated
  with check (app.export_bucket_owner(bucket_id) is not null and app.export_bucket_owner(bucket_id) = (select auth.uid()) and app.export_upload_allowed());

do $do$
declare
  v_def  text;
  v_old  constant text := E'  v_bucket := ''exp-'' || auth.uid()::text;\n';
  v_new  constant text := E'  if not app.export_upload_allowed() then\n    perform app.privacy_error(''deny'');\n  end if;\n';
begin
  select pg_get_functiondef('public.data_export_ensure_bucket()'::regprocedure) into strict v_def;
  if position('app.export_upload_allowed()' in v_def) > 0 then
    return;
  end if;
  if (length(v_def) - length(replace(v_def, v_old, ''))) <> length(v_old) then
    raise exception 'public.data_export_ensure_bucket does not read as expected';
  end if;
  execute replace(v_def, v_old, v_new || v_old);
end $do$;

-- ------------------------------------------------------------------------------------------------------------------------------ 2. waitlist
do $do$
declare
  v_def  text;
  v_old  constant text := E'    if w.marketing_opt_in is distinct from p_marketing_opt_in then\n';
  v_new  constant text := E'    if w.marketing_opt_in and not p_marketing_opt_in then\n';
  v_ret_old constant text := E'    return jsonb_build_object(''status'', ''already_joined'', ''marketing_opt_in'', p_marketing_opt_in);\n';
  v_ret_new constant text := E'    return jsonb_build_object(''status'', ''already_joined'', ''marketing_opt_in'', w.marketing_opt_in and p_marketing_opt_in);\n';
begin
  select pg_get_functiondef('public.waitlist_join(text,text,text,text,text,text,boolean,text)'::regprocedure) into strict v_def;
  if position('if w.marketing_opt_in and not p_marketing_opt_in then' in v_def) > 0 then
    return;
  end if;
  if (length(v_def) - length(replace(v_def, v_old, ''))) <> length(v_old) or (length(v_def) - length(replace(v_def, v_ret_old, ''))) <> length(v_ret_old) then
    raise exception 'public.waitlist_join does not read as expected';
  end if;
  execute replace(replace(v_def, v_old, v_new), v_ret_old, v_ret_new);
end $do$;
