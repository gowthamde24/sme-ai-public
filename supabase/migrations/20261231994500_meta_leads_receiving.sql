-- "Connect with Facebook", receiving (docs/contracts/meta-lead-ads.md pieces 2 and 6; D1, D2, D3, D5). Meta sends ONE app's Page webhooks to ONE address; a lead is routed by its Page id to the one business
-- that holds the Page, and to nobody else.
--   * The ids (Page, lead, form) are stored BEFORE the webhook is answered; if they cannot be stored the answer is an error and Meta sends them again. Up to 1,000 in one call, the same lead once.
--   * Each waiting lead is then fetched (at once by the API, again by the worker). A fetch that fails is tried again, later each time; after 12 failures, or 7 days of waiting, it is shown as failed.
--   * A lead is written only through the arrival door every other source uses (public.scheduler_lead_intake_live), into the source of the connection that holds ITS Page, under ITS Meta id: consent,
--     duplicates, repeat enquiries, rate caps and the real-data gate are the same as ever.
--   * A lead stored more than 24 hours after Meta announced it (a long fault, a reconnect) starts NO automatic call or message: it is shown, and the business decides. Its arrival carries the time Meta
--     announced it, so the 7-day call-back proof counts from then.
-- All of it is the registered worker account's (app.is_scheduler()).

-- one more try later, or "failed" after the twelfth: 1, 5, 15 minutes, 1, 3, 6, 12 hours, then daily
create function app.meta_leads_retry(p_item uuid, p_reason text) returns text
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_status text;
begin
  update integrations.meta_lead_inbox
     set attempts = attempts + 1, last_reason = p_reason,
         status = case when attempts + 1 >= 12 then 'failed' else 'waiting' end,
         next_attempt_at = app.outbox_now() + make_interval(mins => (array[1, 5, 15, 60, 180, 360, 720, 1440, 1440, 1440, 1440, 1440])[least(attempts + 1, 12)])
   where id = p_item and status = 'waiting'
  returning status into v_status;
  return coalesce(v_status, 'gone');
end;
$$;
revoke all on function app.meta_leads_retry(uuid, text) from public, anon, authenticated, service_role;

-- p_items: [{page_id, leadgen_id, form_id}], at most 1,000. A Page no business holds is not stored (there is nobody it belongs to). Answers numbers only.
create function public.scheduler_meta_leads_receive(p_items jsonb) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_items  integer;
  v_routed integer;
  v_stored integer;
begin
  perform app.meta_leads_scheduler_gate();
  if p_items is null or jsonb_typeof(p_items) <> 'array' or jsonb_array_length(p_items) not between 1 and 1000 or octet_length(p_items::text) > 262144 then
    perform app.meta_leads_error('invalid');
  end if;
  with items as (
    select distinct on (e ->> 'page_id', e ->> 'leadgen_id') e ->> 'page_id' as page_id, e ->> 'leadgen_id' as leadgen_id, case when e ->> 'form_id' ~ '^[0-9]{1,30}$' then e ->> 'form_id' end as form_id
      from jsonb_array_elements(p_items) e
     where jsonb_typeof(e) = 'object' and coalesce(e ->> 'page_id', '') ~ '^[0-9]{1,32}$' and coalesce(e ->> 'leadgen_id', '') ~ '^[0-9]{1,30}$'
     order by e ->> 'page_id', e ->> 'leadgen_id'
  ), routed as (
    select c.tenant_id, i.page_id, i.leadgen_id, i.form_id from items i join integrations.meta_lead_connections c on c.page_id = i.page_id
  ), stored as (
    insert into integrations.meta_lead_inbox (tenant_id, page_id, leadgen_id, form_id) select r.tenant_id, r.page_id, r.leadgen_id, r.form_id from routed r
    on conflict (tenant_id, leadgen_id) do nothing
    returning 1
  )
  select (select count(*) from items), (select count(*) from routed), (select count(*) from stored) into v_items, v_routed, v_stored;
  return jsonb_build_object('leads', v_items, 'stored', v_stored, 'already', v_routed - v_stored, 'unrouted', v_items - v_routed);
end;
$$;

-- the waiting leads that are due and can be fetched now (their business is connected and the source is on), held for five minutes for this caller
create function public.scheduler_meta_leads_claim(p_limit integer default 20) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_out jsonb;
begin
  perform app.meta_leads_scheduler_gate();
  if p_limit is null or p_limit not between 1 and 50 then
    perform app.meta_leads_error('invalid');
  end if;
  update integrations.meta_lead_inbox set status = 'failed', last_reason = 'expired' where status = 'waiting' and queued_at < app.outbox_now() - interval '7 days';
  delete from integrations.meta_lead_inbox where status in ('done', 'dropped') and received_at < app.outbox_now() - interval '40 days';
  delete from integrations.meta_lead_inbox where status = 'failed' and received_at < app.outbox_now() - interval '90 days';
  with due as (
    select i.id from integrations.meta_lead_inbox i
      join integrations.meta_lead_connections c on c.tenant_id = i.tenant_id and c.page_id = i.page_id and c.status = 'connected'
      join public.lead_sources s on s.tenant_id = c.tenant_id and s.id = c.source_id and s.status = 'active'
     where i.status = 'waiting' and i.next_attempt_at <= app.outbox_now()
     order by i.next_attempt_at, i.received_at, i.id
     limit p_limit
     for update of i skip locked
  ), held as (
    update integrations.meta_lead_inbox i set next_attempt_at = app.outbox_now() + interval '5 minutes' from due where i.id = due.id returning i.*
  )
  select coalesce(jsonb_agg(jsonb_build_object('id', h.id, 'tenant_id', h.tenant_id, 'page_id', h.page_id, 'leadgen_id', h.leadgen_id, 'form_id', h.form_id, 'attempts', h.attempts) order by h.received_at, h.id), '[]'::jsonb)
    into v_out from held h;
  return v_out;
end;
$$;

-- the fetched lead is stored: only into the business that holds the item's Page now, only under the item's own Meta id
create function public.scheduler_meta_leads_apply(p_item_id uuid, p_row jsonb) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  i         integrations.meta_lead_inbox;
  c         integrations.meta_lead_connections;
  s         public.lead_sources;
  v_out     jsonb;
  v_ready   integer;
  v_again   integer;
  v_invalid integer;
  v_blocked integer;
  v_outcome text;
  v_reason  text;
  v_late    boolean;
begin
  perform app.meta_leads_scheduler_gate();
  if p_item_id is null or p_row is null or jsonb_typeof(p_row) <> 'object' or octet_length(p_row::text) > 32768 then
    perform app.meta_leads_error('invalid');
  end if;
  select * into i from integrations.meta_lead_inbox x where x.id = p_item_id;
  if not found then
    return jsonb_build_object('status', 'gone');
  end if;
  -- the connection first (a disconnect takes the same order), then the item
  select * into c from integrations.meta_lead_connections x where x.tenant_id = i.tenant_id and x.page_id = i.page_id and x.status = 'connected' for update;
  if not found then
    return jsonb_build_object('status', 'deferred');
  end if;
  select * into i from integrations.meta_lead_inbox x where x.id = p_item_id and x.tenant_id = c.tenant_id and x.page_id = c.page_id and x.status = 'waiting' for update;
  if not found then
    return jsonb_build_object('status', 'gone');
  end if;
  select * into s from public.lead_sources x where x.tenant_id = c.tenant_id and x.id = c.source_id and x.kind = 'meta_lead_ads' and x.status = 'active';
  if not found then
    return jsonb_build_object('status', 'paused');
  end if;
  -- stored long after Meta announced it (see below)? Then the arrival carries the time Meta announced it, never today's: what asks "did this person enquire in the last 7 days" must not take an old enquiry for new
  v_late := i.received_at < app.outbox_now() - interval '24 hours';
  v_out := public.scheduler_lead_intake_live(s.token_hash, jsonb_build_array((p_row - 'received_at') || jsonb_build_object('external_id', i.leadgen_id) || case when v_late then jsonb_build_object('received_at', i.received_at) else '{}'::jsonb end));
  if v_out ->> 'status' = 'rate' then
    update integrations.meta_lead_inbox set next_attempt_at = app.outbox_now() + interval '2 minutes', last_reason = 'rate' where id = i.id;
    return jsonb_build_object('status', 'rate');
  end if;
  if v_out ->> 'status' is distinct from 'received' then
    return jsonb_build_object('status', 'deferred');
  end if;
  v_ready := coalesce((v_out -> 'counts' ->> 'ready')::int, 0);
  v_again := coalesce((v_out ->> 'again')::int, 0);
  v_invalid := coalesce((v_out -> 'counts' ->> 'invalid')::int, 0);
  v_blocked := coalesce((v_out -> 'counts' ->> 'blocked')::int, 0);
  -- "row_refused" is also what an unexpected database fault inside the arrival becomes: it is tried again, not forgotten
  if v_invalid > 0 and exists (select 1 from jsonb_array_elements(coalesce(v_out -> 'problems', '[]'::jsonb)) p where p ->> 'reason' = 'row_refused') then
    return jsonb_build_object('status', app.meta_leads_retry(i.id, 'not_stored'));
  end if;
  update integrations.meta_lead_inbox set status = 'done', done_at = app.outbox_now(), last_reason = case when v_invalid > 0 then 'invalid' when v_blocked > 0 then 'blocked' end where id = i.id;
  update integrations.meta_lead_connections set last_lead_at = app.outbox_now() where tenant_id = c.tenant_id;
  -- the same closed words the other arrivals leave in the source's activity list
  if v_ready > 0 then
    v_outcome := 'accepted'; v_reason := 'new_lead';
  elsif v_again > 0 then
    v_outcome := 'accepted'; v_reason := 'known_customer';
  elsif coalesce((v_out -> 'counts' ->> 'no_consent')::int, 0) > 0 then
    v_outcome := 'accepted'; v_reason := 'ask_first';
  elsif coalesce((v_out -> 'counts' ->> 'duplicates_merged')::int, 0) + coalesce((v_out -> 'counts' ->> 'already_imported')::int, 0) > 0 then
    v_outcome := 'duplicate'; v_reason := 'duplicate';
  elsif v_blocked > 0 then
    v_outcome := 'refused'; v_reason := 'blocked';
  elsif v_invalid > 0 then
    v_outcome := 'refused'; v_reason := 'invalid';
  else
    v_outcome := 'refused'; v_reason := 'nothing_taken';
  end if;
  perform public.scheduler_lead_activity(s.token_hash, v_outcome, v_reason, false);
  -- late: every standing rule is told this arrival is already dealt with, in the same transaction, so no scan can plan a call or a message for it
  if v_late then
    insert into public.outreach_items (tenant_id, rule_id, contact_id, lead_id, status, reason, arrival_at)
    select l.tenant_id, r.id, l.contact_id, l.id, 'skipped', 'excluded', i.received_at
      from integrations.lead_items li
      join public.leads l on l.tenant_id = li.tenant_id and l.id = li.lead_id and l.contact_id is not null
      join public.outreach_rules r on r.tenant_id = l.tenant_id and r.source = s.tag
     where li.tenant_id = c.tenant_id and li.source_tag = s.tag and li.external_id = i.leadgen_id
    on conflict do nothing;
  end if;
  return jsonb_build_object('status', 'received', 'counts', v_out -> 'counts', 'again', v_again, 'late', v_late);
end;
$$;

-- a lead that could not be fetched: p_permanent = it never can be (no way to reach the person); otherwise it is tried again later
create function public.scheduler_meta_leads_fail(p_item_id uuid, p_reason text, p_permanent boolean) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_tenant uuid;
  v_hash   text;
begin
  perform app.meta_leads_scheduler_gate();
  if p_item_id is null or p_permanent is null or p_reason is null or p_reason !~ '^[a-z][a-z_]{1,30}$' then
    perform app.meta_leads_error('invalid');
  end if;
  if not p_permanent then
    return jsonb_build_object('status', app.meta_leads_retry(p_item_id, p_reason));
  end if;
  update integrations.meta_lead_inbox set status = 'dropped', last_reason = p_reason where id = p_item_id and status = 'waiting' returning tenant_id into v_tenant;
  if v_tenant is null then
    return jsonb_build_object('status', 'gone');
  end if;
  select s.token_hash into v_hash from integrations.meta_lead_connections c join public.lead_sources s on s.tenant_id = c.tenant_id and s.id = c.source_id where c.tenant_id = v_tenant;
  if v_hash is not null then
    perform public.scheduler_lead_activity(v_hash, 'refused', 'invalid', false);
  end if;
  return jsonb_build_object('status', 'dropped');
end;
$$;

-- wait without counting a try: Meta asked us to slow down, the key store did not answer, the connection needs the owner
create function public.scheduler_meta_leads_defer(p_item_id uuid, p_reason text, p_seconds integer) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
begin
  perform app.meta_leads_scheduler_gate();
  if p_item_id is null or p_reason is null or p_reason !~ '^[a-z][a-z_]{1,30}$' or p_seconds is null or p_seconds not between 30 and 86400 then
    perform app.meta_leads_error('invalid');
  end if;
  update integrations.meta_lead_inbox set next_attempt_at = app.outbox_now() + make_interval(secs => p_seconds), last_reason = p_reason where id = p_item_id and status = 'waiting';
  return jsonb_build_object('deferred', found);
end;
$$;

do $$
declare
  f text;
begin
  foreach f in array array['public.scheduler_meta_leads_receive(jsonb)', 'public.scheduler_meta_leads_claim(integer)', 'public.scheduler_meta_leads_apply(uuid, jsonb)',
                           'public.scheduler_meta_leads_fail(uuid, text, boolean)', 'public.scheduler_meta_leads_defer(uuid, text, integer)'] loop
    execute format('revoke all on function %s from public, anon', f);
    execute format('grant execute on function %s to authenticated', f);
  end loop;
end $$;
