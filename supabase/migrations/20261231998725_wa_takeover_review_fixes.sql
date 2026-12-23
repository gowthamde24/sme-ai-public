-- Review fixes for 20261231998710 and 20261231998720 (independent review of #1715, 23 Dec 2026, reports/review-1715-23dec.md). Ships with them.
--   1. A moved account must not be able to touch the Meta account the number moved to. Its waba_id becomes a tombstone too (as its phone_number_id), so Meta's account events
--      (wa_ingest_account_event looks up by waba_id) never find it, and the API cannot unsubscribe or use templates on the real account through it. Plus
--      public.whatsapp_waba_in_use_elsewhere(user, tenant, waba) (server only): the API asks it before it ever unsubscribes our app from an account (after a refused connect, and on disconnect),
--      so a workspace never cuts the webhooks of another workspace that uses the same Meta account actively (that was older code on main: a refused connect unsubscribed).
--   2. "Moved" is decided from the tombstone (a phone_number_id that starts with 0 is never Meta's), not from disconnect_reason, which app.wa_forget_disconnect_reason clears on any
--      status change; whatsapp_account_set_status locks the row before it looks.
--   2b. A workspace in the middle of connecting (saved, not switched on, in the last 15 minutes) keeps the number: it is not taken over (the same rule as the in-use check).
--   3. The old workspace's audit line names no actor (it used to carry the person in the NEW workspace who connected).
--   4. conversation_list `last_by` is the word of a SENT message only: while the newest outgoing message waits (needs_approval, queued) it is null.
--   5. A phone message taken back on the phone reads "[message deleted]" in the history, as in the chat.
-- Way back (in this order: 998725, then 998720, then 998710): patch each function back by replacing its inserted text (v_new) with its anchor (v_old), the same exactly-once way; drop function
-- public.whatsapp_waba_in_use_elsewhere(uuid, uuid, text). The way back of 998720 also drops app.wa_number_take_over(uuid, text) (its header named three patched functions: there are four,
-- whatsapp_account_save, whatsapp_account_save_for, whatsapp_account_set_status, app.wa_account_json).

create function pg_temp.patch(p_sig regprocedure, p_pairs text[][], p_mark text) returns void language plpgsql as $$
declare
  v_def text := pg_get_functiondef(p_sig);
  i int;
begin
  if position(p_mark in v_def) > 0 then
    raise exception 'takeover fixes: % already has the fix', p_sig;
  end if;
  for i in 1 .. array_length(p_pairs, 1) loop
    if (length(v_def) - length(replace(v_def, p_pairs[i][1], ''))) / length(p_pairs[i][1]) <> 1 then
      raise exception 'takeover fixes: % is not the function this migration expects (anchor %)', p_sig, i;
    end if;
    v_def := replace(v_def, p_pairs[i][1], p_pairs[i][2]);
  end loop;
  execute v_def;
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ 1 + 3. the takeover
select pg_temp.patch('app.wa_number_take_over(uuid,text)'::regprocedure, array[
  array[$q$     set phone_number_id = '0' || lpad(floor(random() * 1e15)::bigint::text, 15, '0') || lpad(floor(random() * 1e14)::bigint::text, 14, '0'),$q$,
        $q$     set phone_number_id = '0' || lpad(floor(random() * 1e15)::bigint::text, 15, '0') || lpad(floor(random() * 1e14)::bigint::text, 14, '0'),
         waba_id = '0' || lpad(floor(random() * 1e15)::bigint::text, 15, '0') || lpad(floor(random() * 1e14)::bigint::text, 14, '0'),   -- 998725: nothing reaches the real account through this row$q$],
  array[$q$   where x.phone_number_id = btrim(p_phone_number_id) and x.tenant_id <> p_tenant_id and x.status <> 'active'$q$,
        $q$   where x.phone_number_id = btrim(p_phone_number_id) and x.tenant_id <> p_tenant_id
     and (x.status = 'disabled' or (x.status = 'pending' and x.updated_at <= now() - interval '15 minutes'))   -- 998725: a workspace in the middle of connecting keeps it$q$],
  array[$q$  perform app.write_audit_event(o.tenant_id, 'whatsapp.number_moved', 'whatsapp_account', o.tenant_id, null, '{}'::jsonb);$q$,
        $q$  insert into public.audit_events (tenant_id, actor_user_id, actor_type, action, entity_type, entity_id)   -- 998725: no actor (the person is in the other workspace)
  values (o.tenant_id, null, 'system', 'whatsapp.number_moved', 'whatsapp_account', o.tenant_id);$q$]],
  '998725');

-- ------------------------------------------------------------------------------------------------------------------------------ 2. moved = the tombstone, row locked first
select pg_temp.patch('public.whatsapp_account_set_status(uuid,text)'::regprocedure, array[
  array[$q$  if p_status = 'active' and exists (select 1 from integrations.whatsapp_accounts x where x.tenant_id = p_tenant_id and x.disconnect_reason = 'moved') then$q$,
        $q$  if p_status = 'active' and coalesce((select x.phone_number_id like '0%' from integrations.whatsapp_accounts x where x.tenant_id = p_tenant_id for update), false) then   -- 998725$q$]],
  '998725');
select pg_temp.patch('app.wa_account_json(integrations.whatsapp_accounts)'::regprocedure, array[
  array[$q$'number_moved', a.disconnect_reason is not distinct from 'moved')$q$,
        $q$'number_moved', coalesce(a.phone_number_id like '0%', false))$q$]],
  $q$a.phone_number_id like '0%'$q$);

-- ------------------------------------------------------------------------------------------------------------------------------ 1. is this Meta account used actively elsewhere?
create function public.whatsapp_waba_in_use_elsewhere(p_user uuid, p_tenant_id uuid, p_waba_id text) returns boolean
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  -- server only (review of #1715): the server asks, for the Owner who connects or disconnects; a person cannot call it
  if p_user is null or p_tenant_id is null or not app.acting_owner(p_user, p_tenant_id) then
    perform app.wa_error('deny');
  end if;
  -- whether ANOTHER workspace receives through this Meta account now, or is in the middle of connecting to it (saved, not yet switched on, in the last 15 minutes). Never which one.
  return exists (select 1 from integrations.whatsapp_accounts x
                  where x.waba_id = btrim(coalesce(p_waba_id, '')) and x.tenant_id <> p_tenant_id
                    and (x.status = 'active' or (x.status = 'pending' and x.updated_at > now() - interval '15 minutes')));
end;
$$;
comment on function public.whatsapp_waba_in_use_elsewhere(uuid, uuid, text) is 'Server only: whether another workspace receives through this Meta account now (or is connecting to it): the API never unsubscribes our app from it then. Never says which workspace.';
revoke all on function public.whatsapp_waba_in_use_elsewhere(uuid, uuid, text) from public, anon, service_role;
grant execute on function public.whatsapp_waba_in_use_elsewhere(uuid, uuid, text) to authenticated;   -- callable, but refused unless the caller is the server acting for an Owner

-- rows already moved before this migration (a takeover by 998720 alone): their Meta account id becomes a tombstone too
update integrations.whatsapp_accounts
   set waba_id = '0' || lpad(floor(random() * 1e15)::bigint::text, 15, '0') || lpad(floor(random() * 1e14)::bigint::text, 14, '0')
 where phone_number_id like '0%' and waba_id not like '0%';

-- ------------------------------------------------------------------------------------------------------------------------------ 4. last_by: sent messages only
select pg_temp.patch('public.conversation_list(uuid,integer,timestamptz)'::regprocedure, array[
  array[$q$case when m.source = 'system' then 'system' when m.source = 'owner' or m.edited_by is not null then 'owner' else 'assistant' end as by_word$q$,
        $q$case when m.status <> 'sent' then null when m.source = 'system' then 'system' when m.source = 'owner' or m.edited_by is not null then 'owner' else 'assistant' end as by_word$q$]],
  $q$when m.status <> 'sent' then null$q$);

-- ------------------------------------------------------------------------------------------------------------------------------ 5. a deleted phone message in the history
select pg_temp.patch('public.customer_timeline(uuid,uuid,timestamptz,integer)'::regprocedure, array[
  array[$q$select 'message_out', p.sent_at, left(coalesce(p.body, ''), 200), jsonb_build_object('type', 'phone_message', 'id', p.id),$q$,
        $q$select 'message_out', p.sent_at, left(coalesce(p.body, '[message deleted]'), 200), jsonb_build_object('type', 'phone_message', 'id', p.id),$q$]],
  $q$'[message deleted]'), 200), jsonb_build_object('type', 'phone_message'$q$);
