-- The night rule for what a PERSON sends (23 Dec 2026; owner via the planner, help sentence 3 unchanged): a message a person typed or approved goes at once, at any
-- hour, while the WhatsApp window of the person who RECEIVES it is open (their own last WhatsApp message under 24 hours ago). Found: a hand-sent catalogue photo is category 'info',
-- which kept the old 30-minute rule and waited for 09:00 (and could then fail as window_closed / template_required).
--
-- What changes:
--   * app.outbox_person_window(tenant, contact, category, at): the category is one a person may send at night (reply_to_inbound, info, visit, order_status, other; never
--     followup or campaign_reminder) and the RECEIVING contact's own last WhatsApp message (enquiry or touch) is under 24 hours before `at`. The contact, not the lead:
--     a trip update carries the customer's lead but goes to the site contact, whose window the customer's messages do not open.
--   * app.outbox_submit_core (make): a message the Owner/Admin/Sales typed (source 'owner') that the content rules would only hold for quiet hours goes at once
--     inside that window (reason auto_allowed). Money, promise or complaint flags, the 24-hour reply rule, opt-outs and every block are decided exactly as before.
--   * public.outbox_decide (approve): a person's approval sends at once inside that window.
--   * app.outbox_claim_due_core (send): a message a person typed or decided is not held for quiet hours again inside that window (looked at at the moment of sending:
--     a window that closed meanwhile holds it, as before). The order there is unchanged: quiet hours first, and a message they let through then meets the blocks
--     (opt-out, "Not a customer", erasure, daily limit) before it is handed over; a message held for the night meets them in the morning.
--   * public.conversation_template_send: a template a person picks whose stored category (integrations.wa_templates.category) is 'marketing' goes into the outbox as a
--     'followup', whatever its purpose: a follow-up is never sent in quiet hours, so it waits for the morning at make, approve and send alike.
--   Everything automatic (source assistant or system, never decided by a person) keeps today's rule. Outside the window nothing changes.
-- No setting, no new error code.
-- Way back: patch the four functions back (replace each new text with its old one, exactly once), then drop function app.outbox_person_window(uuid, uuid, text, timestamptz).

create function app.outbox_person_window(p_tenant uuid, p_contact uuid, p_category text, p_at timestamptz) returns boolean
language sql stable set search_path = '' as $$
  select p_category in ('reply_to_inbound', 'info', 'visit', 'order_status', 'other')
     and coalesce(greatest(
           (select max(e.received_at) from public.enquiries e where e.tenant_id = p_tenant and e.contact_id = p_contact and e.channel = 'whatsapp' and e.received_at <= p_at),
           (select max(t.occurred_at) from public.lead_touches t where t.tenant_id = p_tenant and t.contact_id = p_contact and t.direction = 'in' and t.channel = 'whatsapp' and t.occurred_at <= p_at))
         > p_at - interval '24 hours', false)
$$;
comment on function app.outbox_person_window(uuid, uuid, text, timestamptz) is 'Whether a message a person typed or approved may go at night: an allowed category and the receiving contact''s own WhatsApp window open (their last message under 24 hours ago).';
revoke all on function app.outbox_person_window(uuid, uuid, text, timestamptz) from public, anon, authenticated, service_role;

create function pg_temp.patch_998740(p_sig regprocedure, p_pairs text[][], p_mark text) returns void language plpgsql as $$
declare
  v_def text := pg_get_functiondef(p_sig);
  i int;
begin
  if position(p_mark in v_def) > 0 then
    raise exception 'night rule: % already has the change', p_sig;
  end if;
  for i in 1 .. array_length(p_pairs, 1) loop
    if (length(v_def) - length(replace(v_def, p_pairs[i][1], ''))) / length(p_pairs[i][1]) <> 1 then
      raise exception 'night rule: % is not the function this migration expects (anchor %)', p_sig, i;
    end if;
    v_def := replace(v_def, p_pairs[i][1], p_pairs[i][2]);
  end loop;
  execute v_def;
end $$;

-- ------------------------------------------------------------------------------------------------------------------------------ 1. make
select pg_temp.patch_998740('app.outbox_submit_core(uuid,uuid,uuid,uuid,text,text,text,text,text,boolean,boolean,uuid[],boolean,text)'::regprocedure, array[
  array[$q$    v_sched := nullif(v_dec ->> 'scheduled_for', '')::timestamptz;
  end if;$q$,
        $q$    v_sched := nullif(v_dec ->> 'scheduled_for', '')::timestamptz;
    -- 998740: what a person typed is not held for the night inside the receiving contact's open WhatsApp window
    if v_status = 'queued' and v_reason = 'quiet_hours' and p_source = 'owner' and app.outbox_person_window(p_tenant_id, v_contact.id, p_category, v_now) then
      v_reason := 'auto_allowed';
      v_sched := null;
    end if;
  end if;$q$]], 'app.outbox_person_window');

-- ------------------------------------------------------------------------------------------------------------------------------ 2. approve
select pg_temp.patch_998740('public.outbox_decide(uuid,uuid,text)'::regprocedure, array[
  array[$q$scheduled_for = case when app.outbox_active_conversation(p_tenant_id, m.lead_id, m.category, v_now) then v_now else app.outbox_next_open(v_now, p_tenant_id) end$q$,
        $q$scheduled_for = case when app.outbox_active_conversation(p_tenant_id, m.lead_id, m.category, v_now) or app.outbox_person_window(p_tenant_id, m.contact_id, m.category, v_now) then v_now else app.outbox_next_open(v_now, p_tenant_id) end$q$]],
  'app.outbox_person_window');

-- ------------------------------------------------------------------------------------------------------------------------------ 3. send
select pg_temp.patch_998740('app.outbox_claim_due_core(uuid,integer,boolean)'::regprocedure, array[
  array[$q$if app.outbox_in_quiet_hours(v_now, p_tenant_id) and not app.outbox_active_conversation(p_tenant_id, r.lead_id, r.category, coalesce(r.decided_at, r.created_at)) then$q$,
        $q$if app.outbox_in_quiet_hours(v_now, p_tenant_id) and not app.outbox_active_conversation(p_tenant_id, r.lead_id, r.category, coalesce(r.decided_at, r.created_at))
       and not ((r.source = 'owner' or r.decided_by is not null) and app.outbox_person_window(p_tenant_id, r.contact_id, r.category, v_now)) then   -- 998740$q$]],
  'app.outbox_person_window');

-- ------------------------------------------------------------------------------------------------------------------------------ 4. a marketing template picked in a chat
select pg_temp.patch_998740('public.conversation_template_send(uuid,uuid,uuid,uuid)'::regprocedure, array[
  array[$q$    case t.purpose when 'visit' then$q$,
        $q$    -- 998740: a marketing template never goes at night: it is a follow-up for the outbox, whatever its purpose
    case when t.category = 'marketing' then 'followup' else case t.purpose when 'visit' then$q$],
  array[$q$else 'info' end,$q$, $q$else 'info' end end,$q$]], '998740');

drop function pg_temp.patch_998740(regprocedure, text[], text);
