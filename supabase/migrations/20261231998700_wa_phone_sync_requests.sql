-- WhatsApp coexistence, the two requests Meta wants (docs/contracts/whatsapp-coexistence.md). Within 24 hours after a shop connected a number that stays in its WhatsApp Business app, Meta has to be asked for the phone's
-- contacts and then its chats, each ONCE; otherwise the number has to be taken off again. We ask, and we do not take the answer: those notifications are not subscribed to and are dropped at our door. Nothing of them is kept.
--   * whatsapp_accounts keeps, for each of the two: when we asked (`*_sync_asked_at`, written BEFORE Meta is asked), when Meta answered (`*_sync_at`) and Meta's id of the request;
--   * public.scheduler_wa_sync_claim(tenant or null): the next request to make, or null. Two workers never get the same one (row lock, skip locked, and the mark is written in the same transaction);
--   * public.scheduler_wa_sync_done(...): Meta's answer. accepted / not_shared settle the request for good; refused (Meta said no, or the request never left) lets it be made again later: after 2, 4, 8 ... at most 60 minutes;
--   * asked and never answered (the process died, the answer was lost) is NOT asked again: Meta may have taken it. After ten minutes the chats are asked for all the same;
--   * a number that comes back after Meta took it off, another number, or another account starts fresh. The same number saved again keeps its marks.
-- Only the server's own scheduler account may call the two functions.
-- Way back: `drop function public.scheduler_wa_sync_claim(uuid); drop function public.scheduler_wa_sync_done(uuid, text, timestamptz, text, text); drop trigger whatsapp_accounts_sync_saved on
-- integrations.whatsapp_accounts; drop trigger whatsapp_accounts_sync_back on integrations.whatsapp_accounts;`
-- (or only WHATSAPP_COEXISTENCE=false: nothing asks then). The columns, the app.wa_sync_* functions and `disconnect_reason` in the account's JSON can stay.

alter table integrations.whatsapp_accounts
  add column sync_window_at           timestamptz,
  add column contacts_sync_asked_at   timestamptz,
  add column contacts_sync_at         timestamptz,
  add column contacts_sync_request_id text check (contacts_sync_request_id ~ '^[A-Za-z0-9_.:=/+-]{1,200}$'),
  add column history_sync_asked_at    timestamptz,
  add column history_sync_at          timestamptz,
  add column history_sync_request_id  text check (history_sync_request_id ~ '^[A-Za-z0-9_.:=/+-]{1,200}$'),
  add column sync_failures            integer not null default 0 check (sync_failures >= 0),
  add column sync_next_at             timestamptz;
comment on column integrations.whatsapp_accounts.sync_window_at is 'SAFE: when Meta''s 24 hours began (coexistence only; null = nothing to ask). CLEAN-EXEMPT: a time';
comment on column integrations.whatsapp_accounts.contacts_sync_asked_at is 'SAFE: when we began to ask Meta for the phone''s contacts. Set without contacts_sync_at = no answer known, never asked again. CLEAN-EXEMPT: a time';
comment on column integrations.whatsapp_accounts.contacts_sync_at is 'SAFE: when Meta answered that request. CLEAN-EXEMPT: a time';
comment on column integrations.whatsapp_accounts.contacts_sync_request_id is 'SAFE: Meta''s id of our request, for their support; never logged. CLEAN-EXEMPT: pattern CHECK';
comment on column integrations.whatsapp_accounts.history_sync_asked_at is 'SAFE: when we began to ask Meta for the phone''s chats. Set without history_sync_at = no answer known, never asked again. CLEAN-EXEMPT: a time';
comment on column integrations.whatsapp_accounts.history_sync_at is 'SAFE: when Meta answered that request (also when the shop shares no chats). CLEAN-EXEMPT: a time';
comment on column integrations.whatsapp_accounts.history_sync_request_id is 'SAFE: Meta''s id of our request, for their support; never logged. CLEAN-EXEMPT: pattern CHECK';
comment on column integrations.whatsapp_accounts.sync_failures is 'SAFE: how often Meta refused in a row. CLEAN-EXEMPT: a count';
comment on column integrations.whatsapp_accounts.sync_next_at is 'SAFE: not asked again before this. CLEAN-EXEMPT: a time';

-- ---------------------------------------------------------------------------------------------------------------------------------
-- 1. when the 24 hours begin, and when everything starts fresh
-- ---------------------------------------------------------------------------------------------------------------------------------
create function app.wa_sync_forget(a integrations.whatsapp_accounts) returns integrations.whatsapp_accounts
language plpgsql
immutable
set search_path = ''
as $$
begin
  a.sync_window_at := null;
  a.contacts_sync_asked_at := null;
  a.contacts_sync_at := null;
  a.contacts_sync_request_id := null;
  a.history_sync_asked_at := null;
  a.history_sync_at := null;
  a.history_sync_request_id := null;
  a.sync_failures := 0;
  a.sync_next_at := null;
  return a;
end;
$$;
revoke all on function app.wa_sync_forget(integrations.whatsapp_accounts) from public, anon, authenticated, service_role;

-- Connect saved the number (only a save names the number in its UPDATE; a change of status does not)
create function app.wa_sync_saved() returns trigger
language plpgsql
set search_path = ''
as $$
begin
  if tg_op = 'INSERT' or not new.coexistence then
    new := app.wa_sync_forget(new);
  elsif new.phone_number_id <> old.phone_number_id or new.waba_id <> old.waba_id or not old.coexistence then
    new := app.wa_sync_forget(new);
  end if;
  if new.coexistence and (new.sync_window_at is null
                          -- connected again after the time ran out with something never asked for: the new sign-up has a new day (what was asked for stays asked for)
                          or (new.sync_window_at <= now() - interval '23 hours' and (new.contacts_sync_asked_at is null or new.history_sync_asked_at is null))) then
    new.sync_window_at := now();
    new.sync_failures := 0;
    new.sync_next_at := null;
  end if;
  return new;
end;
$$;
revoke all on function app.wa_sync_saved() from public, anon, authenticated, service_role;
create trigger whatsapp_accounts_sync_saved before insert or update of phone_number_id on integrations.whatsapp_accounts for each row execute function app.wa_sync_saved();

-- Meta says the number came back (ACCOUNT_RECONNECTED): its marks went when it was taken off, so a new day begins
create function app.wa_sync_back() returns trigger
language plpgsql
set search_path = ''
as $$
begin
  if new.coexistence and new.status = 'active' and old.status = 'disabled' and old.disconnect_reason = 'offboarded' and new.sync_window_at is null then
    new.sync_window_at := now();
  end if;
  return new;
end;
$$;
revoke all on function app.wa_sync_back() from public, anon, authenticated, service_role;
create trigger whatsapp_accounts_sync_back before update of status on integrations.whatsapp_accounts for each row execute function app.wa_sync_back();

-- Meta took the number off: what was asked for belongs to the old link, also when an Owner had already switched the account off here
do $patch$
declare
  v_def text := pg_get_functiondef('public.wa_ingest_account_event(text,text)'::regprocedure);
  v_old constant text := $o$    if p_event = 'ACCOUNT_OFFBOARDED' and a.status = 'active' then$o$;
  v_new constant text := $n$    if p_event in ('ACCOUNT_OFFBOARDED', 'PARTNER_REMOVED') and a.coexistence then
      update integrations.whatsapp_accounts set sync_window_at = null, contacts_sync_asked_at = null, contacts_sync_at = null, contacts_sync_request_id = null,
        history_sync_asked_at = null, history_sync_at = null, history_sync_request_id = null, sync_failures = 0, sync_next_at = null where tenant_id = a.tenant_id;
    end if;
$n$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'phone sync: wa_ingest_account_event is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new || v_old);
end
$patch$;

-- numbers connected in the last 23 hours, before this migration
update integrations.whatsapp_accounts set sync_window_at = connected_at where coexistence and status = 'active' and connected_at > now() - interval '23 hours';

-- ---------------------------------------------------------------------------------------------------------------------------------
-- 2. the next request, and Meta's answer
-- ---------------------------------------------------------------------------------------------------------------------------------
create function public.scheduler_wa_sync_claim(p_tenant_id uuid default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  a      integrations.whatsapp_accounts;
  v_step text;
  v_now  timestamptz := clock_timestamp();
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.wa_error('deny');
  end if;
  select * into a from integrations.whatsapp_accounts x
   where x.coexistence and x.status = 'active' and (p_tenant_id is null or x.tenant_id = p_tenant_id)
     and x.sync_window_at > v_now - interval '23 hours' and (x.sync_next_at is null or x.sync_next_at <= v_now)
     and (x.contacts_sync_asked_at is null
          or (x.history_sync_asked_at is null and (x.contacts_sync_at is not null or x.contacts_sync_asked_at <= v_now - interval '10 minutes')))
   order by x.sync_window_at
   limit 1
   for update skip locked;
  if not found then
    return null;
  end if;
  if a.contacts_sync_asked_at is null then
    v_step := 'contacts';
    update integrations.whatsapp_accounts set contacts_sync_asked_at = v_now where tenant_id = a.tenant_id;
  else
    v_step := 'history';
    update integrations.whatsapp_accounts set history_sync_asked_at = v_now where tenant_id = a.tenant_id;
  end if;
  return jsonb_build_object('tenant_id', a.tenant_id, 'phone_number_id', a.phone_number_id, 'token_ref', a.token_ref, 'step', v_step, 'asked_at', v_now);
end;
$$;
revoke all on function public.scheduler_wa_sync_claim(uuid) from public, anon;
grant execute on function public.scheduler_wa_sync_claim(uuid) to authenticated;

-- `p_asked_at` is the claim's own time: an answer to a request of an older link changes nothing
create function public.scheduler_wa_sync_done(p_tenant_id uuid, p_step text, p_asked_at timestamptz, p_outcome text, p_request_id text default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  a       integrations.whatsapp_accounts;
  v_now   timestamptz := clock_timestamp();
  v_asked timestamptz;
  v_mark  timestamptz;
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.wa_error('deny');
  end if;
  if p_tenant_id is null or p_asked_at is null or p_step is null or p_step not in ('contacts', 'history') or p_outcome is null or p_outcome not in ('accepted', 'not_shared', 'refused')
     or (p_request_id is not null and (p_outcome <> 'accepted' or p_request_id !~ '^[A-Za-z0-9_.:=/+-]{1,200}$')) then
    perform app.wa_error('invalid');
  end if;
  select * into a from integrations.whatsapp_accounts x where x.tenant_id = p_tenant_id for update;
  v_asked := case p_step when 'contacts' then a.contacts_sync_asked_at else a.history_sync_asked_at end;
  v_mark := case p_step when 'contacts' then a.contacts_sync_at else a.history_sync_at end;
  if v_asked is distinct from p_asked_at then
    return jsonb_build_object('outcome', 'stale');
  elsif v_mark is not null then
    return jsonb_build_object('outcome', 'already');
  end if;
  if p_outcome = 'refused' then
    update integrations.whatsapp_accounts
       set contacts_sync_asked_at = case when p_step = 'contacts' then null else contacts_sync_asked_at end,
           history_sync_asked_at = case when p_step = 'history' then null else history_sync_asked_at end,
           sync_failures = sync_failures + 1, sync_next_at = v_now + make_interval(mins => least(60, (2 ^ least(sync_failures + 1, 6))::integer))
     where tenant_id = p_tenant_id;
  elsif p_step = 'contacts' then
    update integrations.whatsapp_accounts set contacts_sync_at = v_now, contacts_sync_request_id = p_request_id, sync_failures = 0, sync_next_at = null where tenant_id = p_tenant_id;
  else
    update integrations.whatsapp_accounts set history_sync_at = v_now, history_sync_request_id = p_request_id, sync_failures = 0, sync_next_at = null where tenant_id = p_tenant_id;
  end if;
  return jsonb_build_object('outcome', case p_outcome when 'refused' then 'later' else 'settled' end);
end;
$$;
revoke all on function public.scheduler_wa_sync_done(uuid, text, timestamptz, text, text) from public, anon;
grant execute on function public.scheduler_wa_sync_done(uuid, text, timestamptz, text, text) to authenticated;

-- ---------------------------------------------------------------------------------------------------------------------------------
-- 3. the account says why Meta switched it off (additive)
-- ---------------------------------------------------------------------------------------------------------------------------------
do $patch$
declare
  v_def text := pg_get_functiondef('app.wa_account_json(integrations.whatsapp_accounts)'::regprocedure);
  v_old constant text := $o$'status', a.status,$o$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'phone sync: wa_account_json is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_old || $n$ 'disconnect_reason', a.disconnect_reason,$n$);
end
$patch$;
