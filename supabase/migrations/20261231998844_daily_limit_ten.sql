-- The daily limit of messages to one customer (27 Dec 2026, seen live: a hello and two photo messages went, and the Owner's own waiting text was refused with daily_limit. Owner: "Increase daily limit to more. Users can set that up").
--
-- 1. The usual is 10 a day, not 3, wherever nobody set it: the column's default, app.outbox_limit (no saved row), app.limits_json and public.limits_tighten (which writes the usual into a new row when another limit is tightened).
--    A saved 3 stays 3, with ONE exception. Saving automatic sending or the night hours writes the number that the page showed, so a saved 3 may be a choice or not: that cannot be told, and nothing overwrites it. But a row
--    that, by the log, only public.task_call_limit_set ever wrote (calls per day) got its 3 from the column's default, and no page of that call shows it: that one becomes 10. Every condition must hold, by the audit log, which keeps each
--    write that changed a value: the row's creation is there, every change of the row has its `calls.day_limit` event in the same transaction, and so has the last save (updated_at). A row whose creation is no longer in the log is left alone.
--    What this cannot see: the audit trigger skips a save that changes no value. If the Owner saved the message settings with an unchanged 3 and saved "calls per day" again later, only the "calls per day" saves are in the
--    log, and that 3, which may have been meant, becomes 10. Accepted: it is a higher limit, and the Owner can lower it again in Settings.
-- 2. A reply that a person typed (source 'owner', category 'reply_to_inbound': the chat's box, and the text that waited for the customer's answer) is not refused for the daily limit while the customer's WhatsApp window is open.
--    app.outbox_reply_typed says so; it is asked where the limit is applied to such a message: when it is made (app.outbox_submit_core), approved (public.outbox_decide) and sent (app.outbox_claim_due_core).
--    app.outbox_hard_block is not changed: it looks at the limit LAST, so 'daily_limit' means that the switch, STOP, erasure, the number and the consent were all in order. Quiet hours, the content rules (money, promises,
--    complaints wait for an OK) and the billing stop are as before. The typed reply still COUNTS: every automatic message, a template, a hello and a photo sent by hand keep the limit.
-- Order: any; the API needs no change, and the web only says "Recommended" beside 10. No role changes, no new setting.
--
-- WAY BACK (a new migration): each text that the patches below put in, replaced with its old one; the column's default 3; drop function app.outbox_reply_typed. The rows that became 10 are in the audit log (outbox_settings.update, actor system).

set local lock_timeout = '5s';   -- a busy table: give up with nothing changed

alter table public.outbox_settings alter column per_customer_daily_limit set default 10;

create function app.outbox_reply_typed(p_tenant uuid, p_contact uuid, p_source text, p_category text, p_at timestamptz) returns boolean
language sql
stable
set search_path = ''
as $$
  select coalesce(p_source = 'owner' and p_category = 'reply_to_inbound' and app.outbox_person_window(p_tenant, p_contact, p_category, p_at), false)
$$;
comment on function app.outbox_reply_typed(uuid, uuid, text, text, timestamptz) is 'A reply a person typed, inside the 24 hours after the customer''s own last WhatsApp message: the daily limit does not stop it (it counts for the others).';
revoke all on function app.outbox_reply_typed(uuid, uuid, text, text, timestamptz) from public, anon, authenticated, service_role;

do $patch$
declare
  v_def  text;
  v_pair text[];
  r      record;
begin
  for r in select * from (values
    ('app.outbox_limit(uuid)'::regprocedure, array[
      array[$a$where s.tenant_id = p_tenant), 3)::integer$a$, $b$where s.tenant_id = p_tenant), 10)::integer$b$]]),
    ('app.limits_json(uuid)'::regprocedure, array[
      array[$a$'value', coalesce(o.per_customer_daily_limit, 3), 'unit', 'messages', 'can_tighten', coalesce(o.per_customer_daily_limit, 3) > 1$a$,
            $b$'value', coalesce(o.per_customer_daily_limit, 10), 'unit', 'messages', 'can_tighten', coalesce(o.per_customer_daily_limit, 10) > 1$b$]]),
    ('public.limits_tighten(uuid, jsonb)'::regprocedure, array[
      array[$a$o.per_customer_daily_limit := 3;$a$, $b$o.per_customer_daily_limit := 10;$b$]]),
    ('app.outbox_submit_core(uuid, uuid, uuid, uuid, text, text, text, text, text, boolean, boolean, uuid[], boolean, text)'::regprocedure, array[
      array[$a$                 else app.outbox_hard_block(p_tenant_id, v_contact, null, v_now) end;
$a$, $b$                 else app.outbox_hard_block(p_tenant_id, v_contact, null, v_now) end;
  if v_hard = 'daily_limit' and app.outbox_reply_typed(p_tenant_id, v_contact.id, p_source, p_category, v_now) then
    v_hard := null;   -- 998844: a person's own reply in an open chat; the limit is the last rule, so every other one was in order
  end if;
$b$]]),
    ('public.outbox_decide(uuid, uuid, text)'::regprocedure, array[
      array[$a$app.outbox_hard_block(p_tenant_id, c, m.id, v_now) end;
$a$, $b$app.outbox_hard_block(p_tenant_id, c, m.id, v_now) end;
  if v_hard = 'daily_limit' and app.outbox_reply_typed(p_tenant_id, m.contact_id, m.source, m.category, v_now) then
    v_hard := null;   -- 998844
  end if;
$b$]]),
    ('app.outbox_claim_due_core(uuid, integer, boolean)'::regprocedure, array[
      array[$a$app.outbox_hard_block(p_tenant_id, c, r.id, v_now) end;
$a$, $b$app.outbox_hard_block(p_tenant_id, c, r.id, v_now) end;
    if v_hard = 'daily_limit' and app.outbox_reply_typed(p_tenant_id, r.contact_id, r.source, r.category, v_now) then
      v_hard := null;   -- 998844
    end if;
$b$]])
  ) as x(fn, pairs) loop
    v_def := pg_get_functiondef(r.fn);
    foreach v_pair slice 1 in array r.pairs loop
      if char_length(v_def) - char_length(replace(v_def, v_pair[1], '')) <> char_length(v_pair[1]) then
        raise exception 'daily limit: % is not the one this migration was written for: %', r.fn, left(v_pair[1], 60);
      end if;
      v_def := replace(v_def, v_pair[1], v_pair[2]);
    end loop;
    execute v_def;
  end loop;
end;
$patch$;

-- the rows that, by the audit log, only "calls per day" ever wrote (see 1, also for what the log does not show)
update public.outbox_settings s set per_customer_daily_limit = 10, updated_at = now()
 where s.per_customer_daily_limit = 3
   and exists (select 1 from public.audit_events e where e.tenant_id = s.tenant_id and e.entity_type = 'outbox_settings' and e.action = 'outbox_settings.create')
   and exists (select 1 from public.audit_events d where d.tenant_id = s.tenant_id and d.action = 'calls.day_limit' and d.created_at = s.updated_at)
   and not exists (select 1 from public.audit_events e
                    where e.tenant_id = s.tenant_id and e.entity_type = 'outbox_settings' and e.action like 'outbox\_settings.%'
                      and not exists (select 1 from public.audit_events d where d.tenant_id = s.tenant_id and d.action = 'calls.day_limit' and d.created_at = e.created_at));
