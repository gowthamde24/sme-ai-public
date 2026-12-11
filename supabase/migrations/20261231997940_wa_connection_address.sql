-- A WhatsApp number that reaches us through the shop's own provider (docs/contracts/wa-providers.md; first provider: 360dialog) gets its OWN inbound address: `POST /v1/webhooks/wa/<connection id>`. The workspace
-- is found ONLY from that connection (a random 128-bit id plus a per-connection secret), never from what the message body says about itself. Additive, behind WA_PROVIDERS (off): the existing account row gains
-- three columns; a Meta account keeps provider 'meta' with no connection id and no secret, exactly as before.
--   provider             'meta' (every row today) or '360dialog'
--   connection_id        the random id in the address; null for Meta
--   webhook_secret_hash  SHA-256 (hex) of the connection's secret; the secret itself is only ever in the provider's webhook settings, never in the database
-- A trigger resets a row whose token reference no longer names its connection (a Meta save over it) to a plain Meta account. Three functions: wa_connection_for (the channel account only: the webhook receiver finds the connection by its id), wa_connection_bind_for (the server's own identity, for an Owner: binds or rotates), and
-- wa_connection_get (Owner, Admin: what to show). The provider's API key is NOT here: it lives in the workspace secrets store under a workspace-prefixed name.
-- Reverse: drop the trigger, the four functions, the constraint and the three columns.
alter table integrations.whatsapp_accounts add column provider text not null default 'meta' check (provider in ('meta', '360dialog'));
alter table integrations.whatsapp_accounts add column connection_id uuid unique;
alter table integrations.whatsapp_accounts add column webhook_secret_hash text check (webhook_secret_hash ~ '^[0-9a-f]{64}$');
alter table integrations.whatsapp_accounts add constraint whatsapp_accounts_connection_shape check (
  (provider = 'meta' and connection_id is null and webhook_secret_hash is null) or (provider <> 'meta' and connection_id is not null and webhook_secret_hash is not null));
comment on column integrations.whatsapp_accounts.provider is 'SAFE: a closed word (meta, 360dialog). CLEAN-EXEMPT: closed CHECK list';
comment on column integrations.whatsapp_accounts.connection_id is 'SAFE: a random id (the inbound address of a provider connection). Never a secret on its own: the per-connection secret must match too.';
comment on column integrations.whatsapp_accounts.webhook_secret_hash is 'SAFE: SHA-256 of the connection secret; the secret itself is never stored here. CLEAN-EXEMPT: strict hex pattern';

-- a save that takes the account's token reference away from the connection (the existing Meta save is an upsert on the workspace) makes the row a plain Meta account again: no provider, no connection id, no secret hash.
-- Whatever path writes the row gets the same result, so a row never claims a provider it no longer has.
create function app.wa_provider_reset() returns trigger
language plpgsql
set search_path = ''
as $$
begin
  if new.provider <> 'meta' and new.token_ref is distinct from 'conn:' || new.connection_id::text then
    new.provider := 'meta';
    new.connection_id := null;
    new.webhook_secret_hash := null;
  end if;
  return new;
end;
$$;
revoke all on function app.wa_provider_reset() from public;
create trigger whatsapp_accounts_provider_reset before update on integrations.whatsapp_accounts for each row execute function app.wa_provider_reset();

-- the webhook receiver (the registered channel account only) finds a connection by its id. Only a connection whose row is still the provider's (its token reference names the connection) and whose number is switched on
-- is answered; anything else is null, so an unknown id, a disabled number and a row taken over by a Meta save look the same.
create function public.wa_connection_for(p_connection_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  a integrations.whatsapp_accounts;
begin
  if not app.is_channel_agent() then
    perform app.wa_error('deny');
  end if;
  select * into a from integrations.whatsapp_accounts x
   where x.connection_id = p_connection_id and x.provider <> 'meta' and x.status = 'active' and x.token_ref = 'conn:' || x.connection_id::text;
  if not found then
    return null;
  end if;
  return jsonb_build_object('tenant_id', a.tenant_id, 'provider', a.provider, 'waba_id', a.waba_id, 'phone_number_id', a.phone_number_id, 'display_phone', a.display_phone, 'secret_hash', a.webhook_secret_hash);
end;
$$;
revoke all on function public.wa_connection_for(uuid) from public, anon;
grant execute on function public.wa_connection_for(uuid) to authenticated;

-- the server binds (or rotates the secret of) a workspace's provider connection, on behalf of an Owner, after it has checked with the provider that the key belongs to that account. A workspace with a Meta account
-- that is ACTIVE is never switched silently (SM621); one that is not live (pending, or switched off by the Owner, for example after a disconnect and a Meta save) may be replaced, and comes back pending. A changed number is not live until the Owner switches it on again (the existing activate route).
create function public.wa_connection_bind_for(p_user uuid, p_tenant_id uuid, p_provider text, p_waba_id text, p_phone_number_id text, p_display_phone text, p_coexistence boolean, p_secret_hash text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  a integrations.whatsapp_accounts;
  v_id uuid;
  v_exists boolean;
begin
  if p_user is null or p_tenant_id is null or not app.acting_owner(p_user, p_tenant_id) then
    perform app.wa_error('deny');
  end if;
  if p_provider is null or p_provider not in ('360dialog') or p_waba_id is null or p_phone_number_id is null or p_secret_hash is null or p_coexistence is null then
    perform app.wa_error('invalid');
  end if;
  select * into a from integrations.whatsapp_accounts x where x.tenant_id = p_tenant_id for update;
  v_exists := found;
  if v_exists and a.provider = 'meta' and a.status = 'active' then
    perform app.wa_error('state');
  end if;
  begin
    if v_exists then
      v_id := coalesce(a.connection_id, gen_random_uuid());
      update integrations.whatsapp_accounts x
         set provider = p_provider, connection_id = v_id, token_ref = 'conn:' || v_id::text, waba_id = btrim(p_waba_id), phone_number_id = btrim(p_phone_number_id),
             display_phone = nullif(btrim(coalesce(p_display_phone, '')), ''), coexistence = p_coexistence, webhook_secret_hash = p_secret_hash, updated_at = now(),
             status = case when x.provider = 'meta' or x.phone_number_id is distinct from btrim(p_phone_number_id) then 'pending' else x.status end
       where x.tenant_id = p_tenant_id
      returning x.* into a;
    else
      v_id := gen_random_uuid();
      insert into integrations.whatsapp_accounts as x (tenant_id, waba_id, phone_number_id, display_phone, coexistence, token_ref, provider, connection_id, webhook_secret_hash, created_by)
      values (p_tenant_id, btrim(p_waba_id), btrim(p_phone_number_id), nullif(btrim(coalesce(p_display_phone, '')), ''), p_coexistence, 'conn:' || v_id::text, p_provider, v_id, p_secret_hash, p_user)
      returning x.* into a;
    end if;
  exception
    when unique_violation then perform app.wa_error('used');
    when check_violation then perform app.wa_error('invalid');
  end;
  perform app.write_audit_event(p_tenant_id, 'whatsapp.connection_saved', 'whatsapp_account', p_tenant_id, null, jsonb_build_object('provider', a.provider, 'status', a.status));
  return jsonb_build_object('configured', true, 'connection_id', a.connection_id, 'provider', a.provider, 'status', a.status, 'waba_id', a.waba_id, 'phone_number_id', a.phone_number_id,
                            'display_phone', a.display_phone, 'coexistence', a.coexistence);
end;
$$;
revoke all on function public.wa_connection_bind_for(uuid, uuid, text, text, text, text, boolean, text) from public, anon;
grant execute on function public.wa_connection_bind_for(uuid, uuid, text, text, text, text, boolean, text) to authenticated;

-- what the Owner and Admin see: the provider and the state of the connection (never the secret or its hash)
create function public.wa_connection_get(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  a integrations.whatsapp_accounts;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  select * into a from integrations.whatsapp_accounts x where x.tenant_id = p_tenant_id and x.provider <> 'meta';
  if not found then
    return jsonb_build_object('configured', false);
  end if;
  return jsonb_build_object('configured', true, 'connection_id', a.connection_id, 'provider', a.provider, 'status', a.status, 'waba_id', a.waba_id, 'phone_number_id', a.phone_number_id,
                            'display_phone', a.display_phone, 'coexistence', a.coexistence, 'updated_at', a.updated_at);
end;
$$;
revoke all on function public.wa_connection_get(uuid) from public, anon;
grant execute on function public.wa_connection_get(uuid) to authenticated;
