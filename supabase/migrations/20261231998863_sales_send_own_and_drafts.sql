-- Sales may approve, edit and reject single messages to customers (owner, 28 Dec 2026: "for sales staff also give all access", read by the planner as MESSAGES TO CUSTOMERS).
-- The approval path (CLAUDE.md rule 3; docs/contracts/outbox-approval.md): a message with a price or a promise goes to a customer only when a named person of the shop with the role
-- Owner, Admin or Sales wrote or approved it, recorded with their name (decided_by / edited_by, and the message's events).
--   * public.outbox_decide (approve / reject) and public.outbox_edit: Sales too, but ONLY for a message of a person or of the assistant (source owner | assistant) in a chat category
--     (reply_to_inbound, info, visit, followup, other). System rows (order updates, campaign reminders: one per recipient of a campaign) and payment requests (order_status) stay
--     Owner/Admin. The check is made on the locked row, after it is read; every other rule of both functions is unchanged (second factor for approve, blocks checked again).
--   * Viewers and other shops: refused as before (has_tenant_role).
-- Each patch refuses to run when the text is not the one it expects.
-- WAY BACK (a new migration): replace each v_new with its v_old.
set local lock_timeout = '5s';

do $do$
declare
  r record;
  v_def text;
begin
  for r in select * from (values
    ('public.outbox_decide(uuid,uuid,text)',
     $a$if v_uid is null or p_tenant_id is null or p_message_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then$a$,
     $b$if v_uid is null or p_tenant_id is null or p_message_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then$b$),
    ('public.outbox_decide(uuid,uuid,text)',
     $a$  if not found then
    perform app.outbox_error('reference');
  end if;
  if m.status <> 'needs_approval' then$a$,
     $b$  if not found then
    perform app.outbox_error('reference');
  end if;
  if not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[])
     and (m.source not in ('owner', 'assistant') or m.category not in ('reply_to_inbound', 'info', 'visit', 'followup', 'other')) then
    perform app.outbox_error('deny');   -- 998863: Sales decides only single chat messages of a person or of the assistant
  end if;
  if m.status <> 'needs_approval' then$b$),
    ('public.outbox_edit(uuid,uuid,text,text)',
     $a$if v_uid is null or p_tenant_id is null or p_message_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then$a$,
     $b$if v_uid is null or p_tenant_id is null or p_message_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then$b$),
    ('public.outbox_edit(uuid,uuid,text,text)',
     $a$  if not found then
    perform app.outbox_error('reference');
  end if;
  if m.status <> 'needs_approval' then$a$,
     $b$  if not found then
    perform app.outbox_error('reference');
  end if;
  if not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[])
     and (m.source not in ('owner', 'assistant') or m.category not in ('reply_to_inbound', 'info', 'visit', 'followup', 'other')) then
    perform app.outbox_error('deny');   -- 998863: Sales edits only single chat messages of a person or of the assistant
  end if;
  if m.status <> 'needs_approval' then$b$)
  ) as t(f, v_old, v_new)
  loop
    v_def := pg_get_functiondef(r.f::regprocedure);
    if (char_length(v_def) - char_length(replace(v_def, r.v_old, ''))) / char_length(r.v_old) <> 1 then
      raise exception '% does not read as this migration expects', r.f;
    end if;
    execute replace(v_def, r.v_old, r.v_new);
  end loop;
end;
$do$;
