-- ROLLBACK of migration 20261231998901_renewal_notices.sql. NOT a migration: run by hand on the planner's word, AFTER the worker is back on a version without
-- NumberNotices. Order of the renewal rollbacks: 998904, 998903, 998902, then this, then 998900, 998899. One transaction: waiting mail_number rows are deleted first (the kind leaves the check), then the two lists lose the kind, then the objects.
begin;
set local lock_timeout = '5s';
delete from workspace.claim_waits where kind = 'mail_number';
do $$
declare
  v_def text := (select pg_get_constraintdef(c.oid) from pg_constraint c where c.conrelid = 'workspace.claim_waits'::regclass and c.conname = 'claim_waits_kind_check');
  v_fn  text := pg_get_functiondef('public.scheduler_mail_failed(text, uuid, uuid, integer)'::regprocedure);
begin
  if position('''mail_number''::text, ' in v_def) = 0 or position($q$p_kind not in ('mail_number', 'mail_lapse'$q$ in v_fn) = 0 then
    raise exception 'claim_waits_kind_check or scheduler_mail_failed is not the 998901 form: nothing rolled back';
  end if;
  alter table workspace.claim_waits drop constraint claim_waits_kind_check;
  execute 'alter table workspace.claim_waits add constraint claim_waits_kind_check ' || replace(v_def, '''mail_number''::text, ', '');
  execute replace(v_fn, $q$p_kind not in ('mail_number', 'mail_lapse'$q$, $q$p_kind not in ('mail_lapse'$q$);
end $$;
drop function public.scheduler_number_notice_mark(uuid, text, timestamptz);
drop function public.scheduler_number_notices_due(integer);
drop function app.number_release_on(pricing.number_rent);
drop function app.operator_set_number_notices(text);
drop table pricing.number_notices;
alter table ops.line_settings drop column number_release_enabled;
alter table ops.line_settings drop column number_notices;
commit;
