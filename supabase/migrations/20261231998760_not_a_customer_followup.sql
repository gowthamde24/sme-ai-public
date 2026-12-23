-- Follow-up of "Not a customer" (migration 20261231998730) and of the number takeover (998720), 23 Dec 2026.
--
-- What changes:
--   * app.erase_tenant: the workspace erasure also deletes the workspace's rows of workspace.customer_checks and workspace.ignored_numbers. docs/data-inventory.md said so; the
--     function did not. Every caller is covered (public.execute_erasure and the lapsed-workspace erasure both end here). The counts of the answer get `customer_checks.deleted` and
--     `ignored_numbers.deleted`, only when something was deleted. A contact's own erasure is unchanged: the ignored number stays then, on purpose.
--   * integrations.whatsapp_accounts.disconnect_reason gets the word 'owner': public.whatsapp_account_set_status writes it when an Owner switches the account off, and clears the
--     reason when an Owner switches it on. app.wa_forget_disconnect_reason (which forgets a reason nobody gave again) keeps 'owner' while the account stays off, so pressing
--     Disconnect twice does not lose it.
--   * app.wa_account_json: `disconnect_reason`, additive: while the account is off 'by_owner' (switched off in Stack19) or 'by_meta' (Meta told us the connection ended: removed or
--     offboarded), else null; null too for an account switched off before this migration, whose reason was never written.
-- Whether Meta may switch an account on again is decided as before: only from 'offboarded', so never one an Owner switched off.
-- No setting, no new error code.
-- Way back: patch the four functions back (replace each new text with its old one, exactly once), then update integrations.whatsapp_accounts set disconnect_reason = null where
-- disconnect_reason = 'owner', and put the check back to ('offboarded', 'removed', 'moved'). Rows an erasure deleted stay deleted.

create function pg_temp.patch_998760(p_sig regprocedure, p_old text, p_new text) returns void language plpgsql as $$
declare
  v_def text := pg_get_functiondef(p_sig);
begin
  if position(p_new in v_def) > 0 then
    raise exception 'not a customer follow-up: % already has the change', p_sig;
  end if;
  if (length(v_def) - length(replace(v_def, p_old, ''))) / length(p_old) <> 1 then
    raise exception 'not a customer follow-up: % is not the function this migration expects', p_sig;
  end if;
  execute replace(v_def, p_old, p_new);
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ 1. the workspace erasure
select pg_temp.patch_998760('app.erase_tenant(public.erasure_requests)'::regprocedure,
  $q$  return jsonb_build_object('counts', v_counts, 'review', '[]'::jsonb, 'review_truncated', false);$q$,
  $q$  -- 998760: "Is this a customer?" and "Not a customer" (998730) go with the workspace
  delete from workspace.customer_checks where tenant_id = r.tenant_id;
  get diagnostics n = row_count;
  v_counts := app.erasure_add(v_counts, 'customer_checks.deleted', n);
  delete from workspace.ignored_numbers where tenant_id = r.tenant_id;
  get diagnostics n = row_count;
  v_counts := app.erasure_add(v_counts, 'ignored_numbers.deleted', n);
  return jsonb_build_object('counts', v_counts, 'review', '[]'::jsonb, 'review_truncated', false);$q$);

-- ------------------------------------------------------------------------------------------------------------------------------ 2. who switched the WhatsApp account off
alter table integrations.whatsapp_accounts drop constraint whatsapp_accounts_disconnect_reason_check;
alter table integrations.whatsapp_accounts add constraint whatsapp_accounts_disconnect_reason_check check (disconnect_reason in ('offboarded', 'removed', 'moved', 'owner'));
comment on column integrations.whatsapp_accounts.disconnect_reason is 'SAFE: a closed word (offboarded | removed | moved | owner). CLEAN-EXEMPT: closed CHECK list';

select pg_temp.patch_998760('app.wa_forget_disconnect_reason()'::regprocedure,
  $q$  if new.disconnect_reason is not distinct from old.disconnect_reason then$q$,
  $q$  if new.disconnect_reason is not distinct from old.disconnect_reason
     and not (new.status = 'disabled' and new.disconnect_reason is not distinct from 'owner') then   -- 998760: off by the Owner and still off$q$);
select pg_temp.patch_998760('public.whatsapp_account_set_status(uuid,text)'::regprocedure,
  $q$set status = p_status, updated_at = now() where$q$,
  $q$set status = p_status, disconnect_reason = case when p_status = 'disabled' then 'owner' end, updated_at = now() where$q$);
select pg_temp.patch_998760('app.wa_account_json(integrations.whatsapp_accounts)'::regprocedure,
  $q$'number_use', a.number_use)$q$,
  $q$'number_use', a.number_use,
                            'disconnect_reason', case when a.status = 'disabled' then case when a.disconnect_reason = 'owner' then 'by_owner' when a.disconnect_reason in ('offboarded', 'removed') then 'by_meta' end end)$q$);

drop function pg_temp.patch_998760(regprocedure, text, text);
