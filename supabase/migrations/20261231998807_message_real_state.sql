-- A list and a "Call people" report say what became of the WhatsApp message, not what was planned (wave 9, 24 Dec 2026).
--   A list's step and a task's row kept the word of the moment the message was handed to the outbox ("sent", "queued"). It can wait for hours after that, be stopped, or fail.
--   * app.message_truth(tenant, message)   the outbox message's state now and the closed word that says why it did not go (the same words as a chat's "not sent": services/ai-api/app/whatsapp/not_sent.py). Never the text.
--   * public.task_report                   each row's message_status is the state now, plus message_reason
--   * public.outreach_items_list           each item gets message_status and message_reason of its latest WhatsApp step; last_result no longer says "sent" for a message that did not go
--   * app.outreach_progress               a new count beside the others, messages_not_sent: people whose latest WhatsApp message finally failed or was stopped (one that still waits does not count). "done" keeps its meaning:
--                                          we are finished with this person
-- Only added fields: the API from before this migration leaves them out, and the new API works without them. Same signatures, roles and grants. Nothing stored is changed.
-- Way back: create or replace public.task_report from 20261207090000 and public.outreach_items_list from 20261206090000 (their first migrations; nothing changed them in between); app.outreach_progress from its live
--   definition without the lines of messages_not_sent; then drop function app.message_truth(uuid, uuid). The new API and web work without the fields.

create function app.message_truth(p_tenant uuid, p_message uuid) returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  select case
    when m.status = 'sent' and (s.status = 'failed' or (s.error_word is not null and s.status not in ('delivered', 'read')))
      then jsonb_build_object('message_status', 'failed', 'message_reason', coalesce(s.error_word, 'other_error'))
    else jsonb_build_object('message_status', m.status, 'message_reason',
      case when m.status = 'failed' then coalesce(m.failure_code, 'send_failed')
           when m.status = 'blocked' then m.reason
           -- a list's or an approved message keeps its own reason at night (campaign_approved, owner_approved) and only its time is the morning; a hold of some seconds is not the morning
           when m.status = 'queued' and (m.reason = 'quiet_hours' or (app.outbox_in_quiet_hours(app.outbox_now(), m.tenant_id) and m.scheduled_for >= app.outbox_next_open(app.outbox_now(), m.tenant_id))) then 'quiet_hours' end)
    end
    from public.outbox_messages m left join integrations.wa_message_status s on s.tenant_id = m.tenant_id and s.message_id = m.id
   where m.tenant_id = p_tenant and m.id = p_message
$$;
revoke all on function app.message_truth(uuid, uuid) from public, anon, authenticated, service_role;
comment on function app.message_truth(uuid, uuid) is 'The state of an outbox message now and the closed word why it did not go. Closed words only, never the text or the person. Null when there is no such message.';

create or replace function public.task_report(p_tenant_id uuid, p_task_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  t public.tasks;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales', 'viewer']::public.app_role[]) then
    perform app.task_error('deny');
  end if;
  select * into t from public.tasks x where x.id = p_task_id and x.tenant_id = p_tenant_id;
  if not found then
    perform app.task_error('reference');
  end if;
  return app.task_json(t) || jsonb_build_object('rows', coalesce((
    select jsonb_agg(app.task_contact_json(c, k) || jsonb_build_object('transcript', c.transcript, 'recording_ref', c.recording_ref, 'cost_paise', c.cost_paise)
                     || coalesce(app.message_truth(c.tenant_id, c.message_id), '{}'::jsonb) order by c.seq)
      from public.task_contacts c join public.contacts k on k.id = c.contact_id where c.task_id = t.id and c.status <> 'excluded'), '[]'::jsonb));
end;
$$;
revoke all on function public.task_report(uuid, uuid) from public, anon;
grant execute on function public.task_report(uuid, uuid) to authenticated;

create or replace function public.outreach_items_list(p_tenant_id uuid, p_batch_id uuid, p_limit integer default 50, p_after_at timestamptz default null, p_after_id uuid default null) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.outreach_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 200 or not exists (select 1 from public.outreach_batches b where b.tenant_id = p_tenant_id and b.id = p_batch_id) then
    perform app.outreach_error('reference');
  end if;
  return coalesce((select jsonb_agg(jsonb_build_object('id', x.id, 'contact_id', x.contact_id, 'lead_id', x.lead_id, 'name', x.full_name, 'status', x.status, 'reason', x.reason, 'attempts', x.attempts,
                                                        'next_action', x.next_action, 'next_at', x.next_at, 'last_result', case when x.last_result = 'sent' then coalesce(w.said ->> 'message_status', x.last_result) else x.last_result end,
                                                        'created_at', x.created_at, 'message_status', w.said ->> 'message_status', 'message_reason', w.said ->> 'message_reason') order by x.created_at, x.id)
                     from (select i.*, c.full_name from public.outreach_items i join public.contacts c on c.tenant_id = i.tenant_id and c.id = i.contact_id
                            where i.tenant_id = p_tenant_id and i.batch_id = p_batch_id and (p_after_at is null or (i.created_at, i.id) > (p_after_at, p_after_id))
                            order by i.created_at, i.id limit p_limit) x
                     left join lateral (
                       select coalesce(app.message_truth(a.tenant_id, a.message_id), jsonb_build_object('message_status', case when a.result = 'blocked' then 'blocked' end)) as said
                         from public.outreach_attempts a where a.tenant_id = x.tenant_id and a.item_id = x.id and a.channel = 'whatsapp' order by a.n desc limit 1) w on true), '[]'::jsonb);
end;
$$;
revoke all on function public.outreach_items_list(uuid, uuid, integer, timestamptz, uuid) from public, anon;
grant execute on function public.outreach_items_list(uuid, uuid, integer, timestamptz, uuid) to authenticated;

-- The counts of a list: patched in its LIVE definition (20261210090200 changed it in place), so every other line stays as it is.
do $patch$
declare
  v_def text := pg_get_functiondef('app.outreach_progress(public.outreach_batches)'::regprocedure);
  v_old constant text := $q$  select jsonb_build_object(
    'total', $q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'message real state: outreach_progress is not the one this migration expects';
  end if;
  execute replace(v_def, v_old, $q$  select jsonb_build_object(
    -- the same condition as app.message_truth, joined here because a page counts up to 100 lists of 2,000 people (test 467 G compares the two)
    'messages_not_sent', (select count(*)
                            from (select distinct on (a.item_id) a.tenant_id, a.message_id, a.result from public.outreach_attempts a join public.outreach_items i on i.tenant_id = a.tenant_id and i.id = a.item_id
                                   where i.tenant_id = b.tenant_id and i.batch_id = b.id and a.channel = 'whatsapp' order by a.item_id, a.n desc) w
                            left join public.outbox_messages m on m.tenant_id = w.tenant_id and m.id = w.message_id
                            left join integrations.wa_message_status s on s.tenant_id = m.tenant_id and s.message_id = m.id
                           where case when m.id is null then w.result = 'blocked'
                                      when m.status = 'sent' then s.status = 'failed' or (s.error_word is not null and s.status not in ('delivered', 'read'))
                                      else m.status in ('failed', 'blocked') end),
    'total', $q$);
end
$patch$;
