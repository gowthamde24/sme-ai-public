-- More included call lines for ONE shop, set by a Stack19 operator (24 Dec 2026; planner and owner: the owner's own shop keeps two calls at once when the extra lines are switched on,
-- until its number has a VoiceLink account of its own).
--
-- Since 20261231998780 every shop with a number has ONE included line (app.included_lines). With EXTRA_LINES on, a shop's calls at once = its included lines + its working extra lines.
--   ops.line_caps.included_lines: null = the default (1); 2 to 5 = this shop's own number. A column of the existing per-shop platform row (no new table; no personal data).
--   app.included_lines(tenant): the shop's own number when it has one, else 1 (0 for a shop without a number, as before).
--   app.operator_set_included_lines(tenant, n, reason): operators only (the SQL editor; no client role may call it), n from 1 to 5 (1 puts the default back), a reason of 10 to 200
--   plain characters, one audit event `extra_line.included_set` with the old and new number and the reason.
-- Included lines are not extra lines: no row in pricing.extra_lines, no charge, never on the bill or the statement, never in the "Rs 199 a month" text (extra_lines_get gives
-- `included` and `extra` apart, as before). The extra-lines cap still counts them (included + extra <= the shop's cap).
-- Fewer included lines later never cut a running call: the limit is checked only when a call starts.
-- Nothing is written to VoiceLink: the shop's channels are set by hand (the one-writer worker only looks after shops with a verified business account of their own).
-- Review of #1756: the console's "no own limit" (admin_business_limits_set with lines null) deleted the whole ops.line_caps row, so a shop with more included lines silently fell
-- back to 1. It now keeps a row that holds included lines and clears only its limit (max_lines null = the default cap, as app.line_cap already reads it); a row without
-- included lines is deleted as before. ops.line_caps.max_lines may be null for that reason, and the operator's function leaves it null on a new row, so a later change of
-- the default cap reaches that shop too.
-- No setting, no new error code. Setting it for the owner's shop is part of the owner's typed line EXTRA-LINES-ON, not this migration.
-- Way back: drop function app.operator_set_included_lines(uuid, integer, text); patch app.included_lines and public.admin_business_limits_set back (v_new -> v_old, exactly once);
-- delete from ops.line_caps where max_lines is null; alter table ops.line_caps alter column max_lines set not null, drop column included_lines.

alter table ops.line_caps add column included_lines integer check (included_lines is null or included_lines between 2 and 5);
alter table ops.line_caps alter column max_lines drop not null;   -- null = the default cap (app.line_cap reads it so): a row may exist only for its included lines
comment on column ops.line_caps.included_lines is 'Platform data: this shop''s included call lines when a Stack19 operator set more than the default 1 (null = 1). Never charged.';

do $patch$
declare
  v_def text := pg_get_functiondef('app.included_lines(uuid)'::regprocedure);
  v_old constant text := $q$select case when exists (select 1 from public.phone_numbers n where n.tenant_id = p_tenant) then 1 else 0 end$q$;
  v_new constant text := $q$select case when exists (select 1 from public.phone_numbers n where n.tenant_id = p_tenant) then coalesce((select c.included_lines from ops.line_caps c where c.tenant_id = p_tenant), 1) else 0 end   -- 998805: an operator's number for this shop$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 or position('998805' in v_def) > 0 then
    raise exception 'included lines override: app.included_lines is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

do $patch$
declare
  v_def text := pg_get_functiondef('public.admin_business_limits_set(uuid,jsonb,text,text)'::regprocedure);
  v_old constant text := $q$      delete from ops.line_caps where tenant_id = p_tenant_id;$q$;
  v_new constant text := $q$      update ops.line_caps set max_lines = null, updated_at = now() where tenant_id = p_tenant_id and included_lines is not null;   -- 998805: an operator's included lines stay
      delete from ops.line_caps where tenant_id = p_tenant_id and included_lines is null;$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 or position('998805' in v_def) > 0 then
    raise exception 'included lines override: admin_business_limits_set is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

create function app.operator_set_included_lines(p_tenant uuid, p_n integer, p_reason text) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  v_old integer;
begin
  if p_tenant is null or not exists (select 1 from public.tenants t where t.id = p_tenant) then
    raise exception 'no such workspace' using errcode = 'SM958';
  end if;
  if p_n is null or p_n not between 1 and 5 then
    raise exception 'included lines are 1 to 5' using errcode = '22023';
  end if;
  if p_reason is null or p_reason !~ '^[A-Za-z0-9 ,.:;()_-]{10,200}$' then
    raise exception 'a reason is required (10 to 200 plain characters)' using errcode = '22023';
  end if;
  v_old := coalesce((select c.included_lines from ops.line_caps c where c.tenant_id = p_tenant), 1);
  insert into ops.line_caps (tenant_id, max_lines, included_lines)
  values (p_tenant, null, case when p_n = 1 then null else p_n end)   -- a new row keeps the default cap (null): a later change of the default reaches this shop
  on conflict (tenant_id) do update set included_lines = excluded.included_lines, updated_at = now();
  delete from ops.line_caps c where c.tenant_id = p_tenant and c.max_lines is null and c.included_lines is null;   -- back to the default in both: no row is left behind
  perform app.write_audit_event(p_tenant, 'extra_line.included_set', 'workspace', p_tenant, jsonb_build_object('included', v_old), jsonb_build_object('included', p_n), jsonb_build_object('reason', p_reason));
  return jsonb_build_object('tenant_id', p_tenant, 'included', p_n, 'was', v_old);
end $$;
comment on function app.operator_set_included_lines(uuid, integer, text) is 'Operator only: this shop''s included call lines (1 to 5; 1 = the default), with a reason; audited. Never charged.';
revoke all on function app.operator_set_included_lines(uuid, integer, text) from public, anon, authenticated, service_role;
