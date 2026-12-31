-- ROLLBACK of migration 20261231998899_renewal_customer_first.sql. NOT a migration: run by hand on the planner's word, AFTER the worker is back on a version
-- without the customer check (the older worker never calls these functions), and AFTER the rollbacks of 998904, 998903, 998902, 998901 and 998900 (newest
-- first: 998900 and 998903 read ops.voicelink_expiries, 998904 raises the rent_skipped_dead alert). One transaction.
begin;
set local lock_timeout = '5s';
do $$
declare
  v_def text := pg_get_functiondef('public.scheduler_voicelink_slot_claim(text, integer)'::regprocedure);
begin
  if position($q$p_kind not in ('channels', 'renewals')$q$ in v_def) = 0 then
    raise exception 'scheduler_voicelink_slot_claim is not the 998899 form: nothing rolled back';
  end if;
  execute replace(v_def, $q$p_kind not in ('channels', 'renewals')$q$, $q$p_kind not in ('channels')$q$);
end $$;
delete from ops.voicelink_slots where kind = 'renewals';
alter table ops.voicelink_slots drop constraint voicelink_slots_kind_check;
alter table ops.voicelink_slots add constraint voicelink_slots_kind_check check (kind in ('channels'));
drop function public.scheduler_voicelink_renewal_month();
drop function public.scheduler_voicelink_renewal_paid(uuid, numeric, bigint[], text[], date[], text[], timestamptz[], date[]);
drop function public.admin_voicelink_renewal_resolve(bigint, text, date, text, text, text, text);
drop function public.scheduler_voicelink_renewal_known(jsonb);
-- (L4) admin.audit is append-only: the rows of staff closes and the allowed word 'voicelink_renewal' STAY (what staff did is never erased).
drop function public.scheduler_voicelink_alert_mailed(text);
drop function public.scheduler_voicelink_alert_raise(text, text, text, text, integer, text[]);
alter table ops.voicelink_alerts drop column keys;
create function public.scheduler_voicelink_alert_raise(p_kind text, p_title text, p_detail text, p_severity text default 'warn') returns boolean
language plpgsql security definer set search_path = '' as
$f$
declare v_rows integer;
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_kind is null or p_title is null or p_detail is null or p_severity not in ('warn', 'over') or not app.text_is_clean(p_detail) or not app.text_is_clean(p_title) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  insert into ops.voicelink_alerts (kind, title, detail, severity) values (p_kind, p_title, p_detail, p_severity) on conflict (kind, raised_on) do nothing;
  get diagnostics v_rows = row_count;
  return v_rows = 1;
end $f$;
revoke all on function public.scheduler_voicelink_alert_raise(text, text, text, text) from public, anon;
grant execute on function public.scheduler_voicelink_alert_raise(text, text, text, text) to authenticated;
alter table ops.voicelink_alerts drop column mailed_at;
alter table ops.voicelink_alerts drop column n;
drop function public.scheduler_voicelink_expiries_set(jsonb);
drop function public.scheduler_voicelink_renewal_unknown(bigint[], text[], date[]);
drop function public.scheduler_voicelink_renewal_cancel(bigint[], text[], date[]);
drop function public.scheduler_voicelink_renewal_begin(jsonb);
drop function public.scheduler_voicelink_lease_end(uuid);
drop function public.scheduler_voicelink_lease(uuid, integer);
drop table ops.voicelink_pass_lease;
drop table ops.voicelink_renewal_items;
do $$
declare v_def text := (select pg_get_constraintdef(c.oid) from pg_constraint c where c.conrelid = 'ops.voicelink_alerts'::regclass and c.conname = 'voicelink_alerts_kind_check');
begin
  delete from ops.voicelink_alerts where kind in ('renew_unpaid', 'auto_renew_unpaid', 'gate_failed', 'customer_lapse', 'list_empty', 'expiry_unread', 'auto_renew_unknown', 'renew_month_limit', 'renew_record_failed', 'renewal_unknown', 'setting_up_long', 'rent_skipped_dead', 'renewal_not_applied', 'renew_stopped');
  alter table ops.voicelink_alerts drop constraint voicelink_alerts_kind_check;
  execute 'alter table ops.voicelink_alerts add constraint voicelink_alerts_kind_check ' || regexp_replace(v_def, $r$'(renew_unpaid|auto_renew_unpaid|gate_failed|customer_lapse|list_empty|expiry_unread|auto_renew_unknown|renew_month_limit|renew_record_failed|renewal_unknown|setting_up_long|rent_skipped_dead|renewal_not_applied|renew_stopped)'::text, $r$, '', 'g');
end $$;
drop function public.scheduler_voicelink_renew_gate(jsonb, jsonb);
drop function app.voicelink_end(date);
drop table ops.voicelink_renewal_payments;
drop table ops.voicelink_expiries;
drop table ops.voicelink_own_cost;
drop table ops.renew_allowlist;
commit;
