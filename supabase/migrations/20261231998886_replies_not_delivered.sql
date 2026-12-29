-- WhatsApp stops delivering for want of a payment method at Meta (131042): also for replies, and also when Meta says so at once (29 Dec 2026).
--
-- Since 1 October 2026 replies inside the customer's 24 hours are free only up to a monthly number; without a payment method Meta then stops delivering. Until now 131042 was known only for FIRST messages, reported by the webhook.
--   * outbox_messages.failure_code   takes the closed word 'payment_needed' (app.outbox_mark_core too): Meta refused the send itself with 131042.
--   * app.wa_payment_refusals(tenant) every message refused for payment, by the webhook or at the send, and whether the customer's 24 hours were open when it was made.
--   * app.wa_start_refused           reads its refusals there: as before, plus a first message refused at the send.
--   * app.wa_replies_refused(tenant) since when replies are not delivered: one was refused, nothing sent after it was delivered, and no person has written a new one since.
--   * app.today_whatsapp_payment_needed  still ONE item per business (the same id); its new `ref` is 'payment_replies' while replies are refused, else 'payment' (first messages only), and public.today_summary passes it on.
--   * app.call_samples_hello_spent   a refusal for payment at the send is the business's own trouble, not that person's (as it already was from the webhook).
-- The API must run WITH this migration before it reports 'payment_needed' (migrations go first in every release).
--
-- WAY BACK (a new migration): app.wa_replies_refused answering null for every business takes the replies off Today; the API's failure_of without 131042 stops the new word (rows that have it keep it, the CHECK stays wide).

set local lock_timeout = '5s';

alter table public.outbox_messages drop constraint outbox_messages_failure_code_check;
alter table public.outbox_messages add constraint outbox_messages_failure_code_check
  check (failure_code in ('adapter_error', 'timeout', 'rejected', 'window_closed', 'template_required', 'recipient_unreachable', 'rate_limited', 'not_configured', 'payment_needed')) not valid;   -- wider than before: every row passes, no scan under the lock
create index outbox_messages_payment_needed_idx on public.outbox_messages (tenant_id) where failure_code = 'payment_needed';

create function app.wa_payment_refusals(p_tenant uuid) returns table (message_id uuid, sent_at timestamptz, failed_at timestamptz, inside boolean)
language sql
stable
security definer
set search_path = ''
as $$
  select r.id, r.sent_at, r.failed_at, r.category = 'reply_to_inbound' or app.wa_window_open(p_tenant, r.lead_id, r.created_at)   -- a reply is only ever made inside them
    from (select m.id, m.lead_id, m.category, m.created_at, coalesce(m.sent_at, m.created_at) as sent_at, s.failed_at
            from integrations.wa_message_status s join public.outbox_messages m on m.tenant_id = s.tenant_id and m.id = s.message_id
           where s.tenant_id = p_tenant and s.status = 'failed' and s.error_code = 131042 and s.failed_at is not null and s.delivered_at is null and s.read_at is null
          union all
          select m.id, m.lead_id, m.category, m.created_at, coalesce(m.claimed_at, m.created_at), coalesce(m.claimed_at, m.created_at)
            from public.outbox_messages m
           where m.tenant_id = p_tenant and m.failure_code = 'payment_needed') r
$$;
revoke all on function app.wa_payment_refusals(uuid) from public, anon, authenticated, service_role;
comment on function app.wa_payment_refusals(uuid) is 'The messages Meta refused for want of a payment method (131042); inside = made while the customer''s 24 hours were open.';

create function app.wa_replies_refused(p_tenant uuid) returns timestamptz
language sql
stable
security definer
set search_path = ''
as $$
  select f.failed_at
    from (select r.sent_at, r.failed_at from app.wa_payment_refusals(p_tenant) r where r.inside order by r.failed_at desc limit 1) f
   where not exists (select 1 from integrations.wa_message_status s join public.outbox_messages m on m.tenant_id = s.tenant_id and m.id = s.message_id
                      where s.tenant_id = p_tenant and coalesce(s.delivered_at, s.read_at) is not null and m.sent_at > f.sent_at)   -- sent later and arrived: Meta delivers again
     and not exists (select 1 from public.outbox_messages m
                      where m.tenant_id = p_tenant and m.channel = 'whatsapp' and m.source = 'owner' and m.status in ('queued', 'sent') and m.created_at > f.failed_at)   -- a person tries again
$$;
revoke all on function app.wa_replies_refused(uuid) from public, anon, authenticated, service_role;
comment on function app.wa_replies_refused(uuid) is 'Since when Meta does not deliver this business''s replies for want of a payment method (131042). Null: they are delivered, as far as we know.';

create function pg_temp.swap_998886(p_def text, p_old text, p_new text) returns text language plpgsql as $$
begin
  if (length(p_def) - length(replace(p_def, p_old, ''))) / length(p_old) <> 1 then
    raise exception 'replies not delivered: a function is not what this migration expects (anchor %)', left(p_old, 80);
  end if;
  return replace(p_def, p_old, p_new);
end $$;

do $patch$
declare
  v text;
begin
  v := pg_get_functiondef('app.outbox_mark_core(uuid,uuid,text,text,text,text)'::regprocedure);
  v := pg_temp.swap_998886(v, $q$'recipient_unreachable', 'rate_limited', 'not_configured'))$q$, $q$'recipient_unreachable', 'rate_limited', 'not_configured', 'payment_needed'))$q$);
  execute v;

  v := pg_get_functiondef('app.wa_start_refused(uuid)'::regprocedure);
  v := pg_temp.swap_998886(v, $q$(select s.failed_at   -- the newest refusal for payment; a failure of another kind after it (a wrong number) does not end it
            from integrations.wa_message_status s join public.outbox_messages m on m.tenant_id = s.tenant_id and m.id = s.message_id
           where s.tenant_id = p_tenant and s.status = 'failed' and s.error_code = 131042 and s.failed_at is not null and s.delivered_at is null and s.read_at is null
             and not app.wa_window_open(m.tenant_id, m.lead_id, m.created_at)
           order by s.failed_at desc limit 1) f$q$, $q$(select r.failed_at   -- the newest refusal for payment; a failure of another kind after it (a wrong number) does not end it
            from app.wa_payment_refusals(p_tenant) r where not r.inside
           order by r.failed_at desc limit 1) f$q$);
  execute v;

  v := pg_get_functiondef('app.call_samples_hello_spent(uuid,uuid,timestamptz)'::regprocedure);
  v := pg_temp.swap_998886(v, $q$and w.error_code is distinct from 131042 $q$, $q$and w.error_code is distinct from 131042 and o.failure_code is distinct from 'payment_needed' $q$);
  execute v;
end;
$patch$;

-- Today: one item, and which of the two it is
drop function app.today_whatsapp_payment_needed(uuid);
create function app.today_whatsapp_payment_needed(p_tenant uuid) returns table (id uuid, at timestamptz, ref text)
language sql
stable
security definer
set search_path = ''
as $$
  select md5('whatsapp_payment_needed:' || p_tenant::text)::uuid, coalesce(x.replies, x.starts), case when x.replies is not null then 'payment_replies' else 'payment' end
    from (select app.wa_replies_refused(p_tenant) as replies, app.wa_start_refused(p_tenant) as starts where auth.uid() is not null and app.has_tenant_role(p_tenant, array['owner', 'admin']::public.app_role[])) x
   where coalesce(x.replies, x.starts) is not null and exists (select 1 from integrations.whatsapp_accounts a where a.tenant_id = p_tenant and a.status = 'active')
$$;
revoke all on function app.today_whatsapp_payment_needed(uuid) from public;
grant execute on function app.today_whatsapp_payment_needed(uuid) to authenticated;   -- today_summary runs as the caller; this answers the caller's own workspace and only for its Owner and Admin

do $patch$
begin
  execute pg_temp.swap_998886(pg_get_functiondef('public.today_summary(uuid)'::regprocedure),
    $q$'WhatsApp'::text, null::text, 'followup_desk', 'payment', null::bigint, wp.at,$q$, $q$'WhatsApp'::text, null::text, 'followup_desk', wp.ref, null::bigint, wp.at,$q$);
end;
$patch$;

drop function pg_temp.swap_998886(text, text, text);
