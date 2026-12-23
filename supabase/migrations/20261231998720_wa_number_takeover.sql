-- A WhatsApp number disconnected in one workspace can be connected in another (23 Dec 2026; planner, after the coexistence test of 23 Dec: the number tested in "Stack19 practice"
-- is to move to the shop's own workspace).
-- Until now integrations.whatsapp_accounts.phone_number_id was unique over ALL workspaces whatever the status, so a number stayed with the first workspace for good, even disconnected:
-- connecting it anywhere else was refused as 'used' (23505).
--
-- What changes:
--   * public.whatsapp_account_save and public.whatsapp_account_save_for (the connect, after Meta's sign-up proved the new workspace controls the number: app/whatsapp/routes.py
--     connect_whatsapp): when the number is held by ANOTHER workspace whose account is NOT active (disabled or pending), the connect takes it over in the same transaction.
--     The old row keeps everything else (its chats are not touched); its phone_number_id becomes a tombstone that can never be a real Meta id ('0' and 29 digits: Meta ids never
--     start with 0) and disconnect_reason becomes 'moved'. So no webhook lookup can find the old workspace again (wa_account_for and every wa_ingest_* read by phone_number_id) and
--     the unique index stays as it is. An ACTIVE account elsewhere is still refused ('used'). Both connects take a lock on the number first, so two at once give one winner.
--     The old workspace is told only that the number moved (an audit line 'whatsapp.number_moved' with no detail, and `number_moved: true` on its account); never which workspace has it.
--   * public.whatsapp_account_set_status: a 'moved' account cannot be switched on again ('state', SM621): only a new Meta sign-up in that workspace can claim the number back, by the
--     same rule (the other workspace's account must not be active).
--   * app.wa_account_json: `number_moved` (boolean), additive.
--   * the closed list of integrations.whatsapp_accounts.disconnect_reason gets 'moved'.
-- No setting, no new error code. docs/contracts/whatsapp-coexistence.md.
-- Way back: patch the three functions back by replacing each inserted text (v_new) with its anchor (v_old), the same exactly-once way; then (only once no row says 'moved')
-- alter table integrations.whatsapp_accounts drop constraint whatsapp_accounts_disconnect_reason_check, add constraint whatsapp_accounts_disconnect_reason_check
-- check (disconnect_reason in ('offboarded', 'removed')). A tombstoned row stays tombstoned (its number now belongs to the other workspace).

-- ------------------------------------------------------------------------------------------------------------------------------ 1. the closed list
alter table integrations.whatsapp_accounts drop constraint whatsapp_accounts_disconnect_reason_check;
alter table integrations.whatsapp_accounts add constraint whatsapp_accounts_disconnect_reason_check check (disconnect_reason in ('offboarded', 'removed', 'moved'));
comment on column integrations.whatsapp_accounts.disconnect_reason is 'SAFE: a closed word (offboarded | removed | moved). CLEAN-EXEMPT: closed CHECK list';

-- ------------------------------------------------------------------------------------------------------------------------------ 2. the takeover (one helper, called by both saves)
create function app.wa_number_take_over(p_tenant_id uuid, p_phone_number_id text) returns void
language plpgsql
set search_path = ''
as $$
declare
  o integrations.whatsapp_accounts;
begin
  -- one connect at a time per number: the second waits, then finds the number taken (active) or already free
  perform pg_advisory_xact_lock(hashtextextended('wa_number:' || coalesce(btrim(p_phone_number_id), ''), 0));
  select * into o from integrations.whatsapp_accounts x
   where x.phone_number_id = btrim(p_phone_number_id) and x.tenant_id <> p_tenant_id and x.status <> 'active'
   for update;
  if not found then
    return;   -- free, ours already, or active elsewhere (the insert then says 'used')
  end if;
  update integrations.whatsapp_accounts
     set phone_number_id = '0' || lpad(floor(random() * 1e15)::bigint::text, 15, '0') || lpad(floor(random() * 1e14)::bigint::text, 14, '0'),
         disconnect_reason = 'moved', updated_at = now()
   where tenant_id = o.tenant_id;
  perform app.write_audit_event(o.tenant_id, 'whatsapp.number_moved', 'whatsapp_account', o.tenant_id, null, '{}'::jsonb);
end;
$$;
comment on function app.wa_number_take_over(uuid, text) is 'The connect of a number another workspace holds but does not use (not active): that row''s number becomes a tombstone, disconnect_reason moved. Internal.';
revoke all on function app.wa_number_take_over(uuid, text) from public, anon, authenticated, service_role;

do $patch$
declare
  v_sig regprocedure;
  v_def text;
  v_old constant text := $q$  begin
    insert into integrations.whatsapp_accounts as x (tenant_id, waba_id, phone_number_id, display_phone, coexistence, token_ref, created_by)$q$;
  v_new constant text := $q$  perform app.wa_number_take_over(p_tenant_id, p_phone_number_id);
  begin
    insert into integrations.whatsapp_accounts as x (tenant_id, waba_id, phone_number_id, display_phone, coexistence, token_ref, created_by)$q$;
begin
  foreach v_sig in array array['public.whatsapp_account_save(uuid,text,text,text,boolean,text)'::regprocedure,
                               'public.whatsapp_account_save_for(uuid,uuid,text,text,text,boolean,text)'::regprocedure] loop
    v_def := pg_get_functiondef(v_sig);
    if position('app.wa_number_take_over' in v_def) > 0 then
      raise exception 'number takeover: % already takes numbers over', v_sig;
    end if;
    if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
      raise exception 'number takeover: % is not the function this migration expects', v_sig;
    end if;
    execute replace(v_def, v_old, v_new);
  end loop;
end
$patch$;

-- ------------------------------------------------------------------------------------------------------------------------------ 3. a moved account is not switched on again
do $patch$
declare
  v_def text := pg_get_functiondef('public.whatsapp_account_set_status(uuid,text)'::regprocedure);
  v_old constant text := $q$  update integrations.whatsapp_accounts set status = p_status, updated_at = now() where tenant_id = p_tenant_id returning * into a;$q$;
  v_new constant text := $q$  if p_status = 'active' and exists (select 1 from integrations.whatsapp_accounts x where x.tenant_id = p_tenant_id and x.disconnect_reason = 'moved') then
    perform app.wa_error('state');   -- the number now belongs to another workspace: only a new Meta sign-up here claims it back
  end if;
  update integrations.whatsapp_accounts set status = p_status, updated_at = now() where tenant_id = p_tenant_id returning * into a;$q$;
begin
  if position($q$disconnect_reason = 'moved'$q$ in v_def) > 0 then
    raise exception 'number takeover: whatsapp_account_set_status already knows moved accounts';
  end if;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'number takeover: whatsapp_account_set_status is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

-- ------------------------------------------------------------------------------------------------------------------------------ 4. the account says the number moved
do $patch$
declare
  v_def text := pg_get_functiondef('app.wa_account_json(integrations.whatsapp_accounts)'::regprocedure);
  v_old constant text := $q$'updated_at', a.updated_at)$q$;
  v_new constant text := $q$'updated_at', a.updated_at, 'number_moved', a.disconnect_reason is not distinct from 'moved')$q$;
begin
  if position('number_moved' in v_def) > 0 then
    raise exception 'number takeover: wa_account_json already has number_moved';
  end if;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'number takeover: wa_account_json is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;
