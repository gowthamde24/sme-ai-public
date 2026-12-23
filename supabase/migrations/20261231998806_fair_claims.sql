-- Every shop gets its turn in the worker's passes over all shops, and a row that fails does not hold the front (24 Dec 2026). On top of 20261231998803, which did the same for the outreach calls.
--   * public.scheduler_auto_reply_pending and public.scheduler_away_reply_pending took the 5 oldest waiting messages of ALL shops. A message whose handling failed was not written down, so it came back every minute for 24 hours: five of
--     them, or one busy shop, stopped the replies of everybody. Now: turns per shop, and a failed message waits (below).
--   * public.scheduler_lead_reads_pending dropped a lead without usable words AFTER the limit of 3 and forgot a read that gave nothing. Now: only leads with words are chosen, turns per shop, and a read that gave nothing waits.
--   * public.scheduler_line_reserves_due took 50 held first months and THEN dropped those of verified shops. The same conditions are now asked before the limit. Nothing about the amount, the conditions or the refund itself changes.
--   * public.scheduler_gcal_links and public.scheduler_cal_outlook_links gave the first 50 shops by id, due or not: the 51st shop was never synced. Now: only shops with something to do, the one synced longest ago first.
--   * workspace.claim_waits + public.scheduler_claim_failed(kind, ref): the worker says that a row failed; it waits 2, 4, 8 ... minutes (a reply and a calendar at most an hour, a lead read at most three hours) and is then offered again.
--     It is never dropped: a reply is offered until its 24 hours are over, and every failure is an ERROR line of the worker. A reply still goes out once: the submit functions and their one row per message are unchanged.
--   * The search of the replies, the lead reads and the calendars begins with another shop every pass and ends after 4 seconds with what it found: the scheduler's statements end at 8 seconds, and a pass that is cut off gives nobody anything.
--   * public.scheduler_outreach_run: a closed shop with more than 500 due calls keeps their order (see the last block).
-- WHO may be answered, read or refunded is not changed by one condition. An old worker works as before (it does not report failures). Grants are unchanged (the functions are patched where they stand). No row changes when this runs.
-- Way back: deploy the previous worker, undo the six functions by their latest definitions (auto and away reply: 20261231998730; lead reads: 20261231998730; reserves: 20261231992650; calendars: 20261231800000, 20261231992360), then
--   drop function public.scheduler_claim_failed(text, uuid); drop table workspace.claim_waits; drop index public.enquiries_whatsapp_received_idx; scheduler_outreach_run again as 20261231998803 leaves it (the two replacements of the last block turned around). (20261231998803 does not depend on this one.)

create table workspace.claim_waits (
  kind         text not null check (kind in ('auto_reply', 'away_reply', 'lead_read', 'google_calendar', 'outlook')),
  ref          uuid not null,
  workspace_id uuid not null references public.tenants (id) on delete restrict,
  tries        integer not null default 1 check (tries >= 1),
  last_at      timestamptz not null default now(),
  next_at      timestamptz not null,
  primary key (kind, ref)
);
create index claim_waits_last_idx on workspace.claim_waits (last_at);
create index claim_waits_workspace_idx on workspace.claim_waits (workspace_id);
alter table workspace.claim_waits enable row level security;
alter table workspace.claim_waits force row level security;
revoke all on workspace.claim_waits from public, anon, authenticated, service_role;
comment on table workspace.claim_waits is 'Rows of the worker''s passes that failed and wait for their next try: the id of a message, a lead or a shop, a count and two times. No word, name or number. Kept 3 days after the last failure.';

create index enquiries_whatsapp_received_idx on public.enquiries (tenant_id, received_at, id) where channel = 'whatsapp';

create function public.scheduler_claim_failed(p_kind text, p_ref uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_now    timestamptz := case when p_kind in ('auto_reply', 'away_reply') then app.outbox_now() else now() end;   -- the clock its pass reads
  v_tenant uuid;
  w        workspace.claim_waits;
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_ref is null or p_kind is null or p_kind not in ('auto_reply', 'away_reply', 'lead_read', 'google_calendar', 'outlook') then
    perform app.scheduler_error('invalid');
  end if;
  v_tenant := case
    when p_kind in ('auto_reply', 'away_reply') then (select e.tenant_id from public.enquiries e where e.id = p_ref)
    when p_kind = 'lead_read' then (select l.tenant_id from public.leads l where l.id = p_ref)
    else (select t.id from public.tenants t where t.id = p_ref) end;
  if v_tenant is null then
    perform app.scheduler_error('reference');
  end if;
  delete from workspace.claim_waits x where x.last_at < now() - interval '3 days';
  insert into workspace.claim_waits as x (kind, ref, workspace_id, tries, last_at, next_at) values (p_kind, p_ref, v_tenant, 1, v_now, v_now + interval '2 minutes')
  on conflict (kind, ref) do update set
    -- a success since the last failure starts the count anew: a lead that was read, a calendar that was quiet for a day
    tries = case when (p_kind = 'lead_read' and exists (select 1 from public.lead_profiles p where p.lead_id = x.ref and p.ai_read_at > x.last_at)) or x.last_at < v_now - interval '1 day' then 1 else x.tries + 1 end,
    last_at = v_now
  returning * into w;
  update workspace.claim_waits x
     set next_at = v_now + least(power(2, least(w.tries, 10)), case when p_kind = 'lead_read' then 180 else 60 end) * interval '1 minute'
   where x.kind = p_kind and x.ref = p_ref returning * into w;
  return jsonb_build_object('tries', w.tries, 'next_at', w.next_at);
end;
$$;
revoke all on function public.scheduler_claim_failed(text, uuid) from public, anon;
grant execute on function public.scheduler_claim_failed(text, uuid) to authenticated;
comment on function public.scheduler_claim_failed(text, uuid) is 'The worker could not handle this row: it waits 2, 4, 8 ... minutes before it is offered again. The scheduler account only.';

-- the six functions: the part that chooses is replaced; it must be exactly the part this migration was written against (md5), else the migration stops
do $patch$
declare
  v_def text := pg_get_functiondef('public.scheduler_auto_reply_pending(integer)'::regprocedure);
  v_old text := substr(v_def, position($q$  for r in
    select e.id as enquiry_id, e.tenant_id, e.lead_id, e.body, e.received_at, l.contact_id$q$ in v_def), 1558);
begin
  if md5(v_old) <> '71d1e2e9b9a9b61e7780a188f29f806c' then
    raise exception 'public.scheduler_auto_reply_pending has changed: this patch no longer fits';
  end if;
  v_def := replace(v_def, v_old, $q$  -- turns: the shops one by one, in another order every pass; of each its own first rows. Enough shops with something to do, or 4 seconds, end the search (the scheduler's statements end at 8 seconds)
  for v_shop in
    select a.workspace_id from workspace.auto_reply a where a.enabled order by md5(a.workspace_id::text || v_now::text)
  loop
    exit when v_shops >= p_limit or clock_timestamp() > statement_timestamp() + interval '4 seconds';
    continue when not app.agent_switches_on(v_shop, 'assistant') or (select count(*) from workspace.auto_reply_done d2 where d2.workspace_id = v_shop and d2.handled_at > now() - interval '24 hours') >= 200;
    select array_agg(n.id order by n.place) into v_more from (
      select e.id as id, row_number() over (order by e.received_at, e.id) as place
      from public.enquiries e
      join public.leads l on l.tenant_id = e.tenant_id and l.id = e.lead_id and l.archived_at is null
      where e.tenant_id = v_shop and e.channel = 'whatsapp'
        and e.received_at > v_now - interval '24 hours' and e.received_at <= v_now
        and e.body is not null and left(e.body, 1) <> '[' and char_length(btrim(e.body)) >= 1
        and not exists (select 1 from workspace.auto_reply_done d where d.enquiry_id = e.id)
        and e.received_at = (select max(x.received_at) from public.enquiries x where x.tenant_id = e.tenant_id and x.lead_id = e.lead_id and x.channel = 'whatsapp' and x.received_at <= v_now)
        and not exists (select 1 from public.outbox_messages m where m.tenant_id = e.tenant_id and m.lead_id = e.lead_id and m.created_at >= e.received_at)
        and not app.wa_person_on_phone(e.tenant_id, e.lead_id, e.received_at - interval '4 hours')
        and not app.contact_unconfirmed(e.tenant_id, e.lead_id)
        and not exists (select 1 from integrations.wa_conversation_state cs where cs.tenant_id = e.tenant_id and cs.lead_id = e.lead_id and not cs.assistant_enabled)
        and not exists (select 1 from workspace.claim_waits q where q.kind = 'auto_reply' and q.ref = e.id and q.next_at > v_now)   -- failed a moment ago: not before its time
       order by e.received_at, e.id
       limit p_limit) n;
    continue when v_more is null;
    v_shops := v_shops + 1;
    v_ids := v_ids || v_more;
    v_turns := v_turns || (select array_agg(g) from generate_series(1, cardinality(v_more)) g);
  end loop;
  for r in
    select e.id as enquiry_id, e.tenant_id, e.lead_id, e.body, e.received_at, l.contact_id
      from unnest(v_ids, v_turns) with ordinality as p (id, turn, place)
      join public.enquiries e on e.id = p.id
      join public.leads l on l.tenant_id = e.tenant_id and l.id = e.lead_id
     order by p.turn, p.place
     limit p_limit
  loop$q$);
  if array_length(string_to_array(v_def, E'\ndeclare\n'), 1) <> 2 then
    raise exception 'public.scheduler_auto_reply_pending has changed: this patch no longer fits';
  end if;
  v_def := replace(v_def, E'\ndeclare\n', E'\ndeclare\n' || $q$  v_shop  uuid;
  v_ids   uuid[] := '{}';      -- the rows found, shop by shop
  v_turns integer[] := '{}';   -- and which one of its shop each of them is
  v_more  uuid[];
  v_shops integer := 0;
$q$);
  execute v_def;
end;
$patch$;

do $patch$
declare
  v_def text := pg_get_functiondef('public.scheduler_away_reply_pending(integer)'::regprocedure);
  v_old text := substr(v_def, position($q$  for r in
    select e.id as enquiry_id, e.tenant_id, e.lead_id, w.texts$q$ in v_def), 2104);
begin
  if md5(v_old) <> 'c94650d50837469f714dd5cdb6d49719' then
    raise exception 'public.scheduler_away_reply_pending has changed: this patch no longer fits';
  end if;
  v_def := replace(v_def, v_old, $q$  -- turns: the shops one by one, in another order every pass; of each its own first rows. Enough shops with something to do, or 4 seconds, end the search (the scheduler's statements end at 8 seconds)
  for v_shop in
    select w.workspace_id from workspace.away_reply w where w.enabled order by md5(w.workspace_id::text || v_now::text)
  loop
    exit when v_shops >= p_limit or clock_timestamp() > statement_timestamp() + interval '4 seconds';
    continue when (select count(*) from workspace.away_reply_done d4 where d4.workspace_id = v_shop and d4.handled_at > now() - interval '24 hours') >= 200;
    select array_agg(n.id order by n.place) into v_more from (
      select e.id as id, row_number() over (order by e.received_at, e.id) as place
      from public.enquiries e
      join public.leads l on l.tenant_id = e.tenant_id and l.id = e.lead_id and l.archived_at is null
      where e.tenant_id = v_shop and e.channel = 'whatsapp'
        and e.received_at > v_now - interval '24 hours' and e.received_at <= v_now
        and e.body is not null and left(e.body, 1) <> '[' and char_length(btrim(e.body)) >= 1
        and not exists (select 1 from workspace.away_reply_done d where d.enquiry_id = e.id)
        and not exists (select 1 from workspace.auto_reply_done d3 where d3.enquiry_id = e.id)
        and not exists (select 1 from workspace.away_reply_done d2 where d2.workspace_id = e.tenant_id and d2.lead_id = e.lead_id and d2.result = 'sent' and d2.handled_at > now() - interval '12 hours')
        and e.received_at = (select max(x.received_at) from public.enquiries x where x.tenant_id = e.tenant_id and x.lead_id = e.lead_id and x.channel = 'whatsapp' and x.received_at <= v_now)
        and not exists (select 1 from public.outbox_messages m where m.tenant_id = e.tenant_id and m.lead_id = e.lead_id and m.created_at >= e.received_at)
        and not app.wa_person_on_phone(e.tenant_id, e.lead_id, e.received_at - interval '4 hours')
        and not app.contact_unconfirmed(e.tenant_id, e.lead_id)
        -- only when nothing is going to answer by itself: the automatic reply is off, or the assistant is paused, or this chat is handed to a person
        and not (exists (select 1 from workspace.auto_reply a where a.workspace_id = e.tenant_id and a.enabled)
                 and app.agent_switches_on(e.tenant_id, 'assistant')
                 and not exists (select 1 from integrations.wa_conversation_state cs where cs.tenant_id = e.tenant_id and cs.lead_id = e.lead_id and not cs.assistant_enabled))
        and not exists (select 1 from workspace.claim_waits q where q.kind = 'away_reply' and q.ref = e.id and q.next_at > v_now)   -- failed a moment ago: not before its time
       order by e.received_at, e.id
       limit p_limit) n;
    continue when v_more is null;
    v_shops := v_shops + 1;
    v_ids := v_ids || v_more;
    v_turns := v_turns || (select array_agg(g) from generate_series(1, cardinality(v_more)) g);
  end loop;
  for r in
    select e.id as enquiry_id, e.tenant_id, e.lead_id, w.texts
      from unnest(v_ids, v_turns) with ordinality as p (id, turn, place)
      join public.enquiries e on e.id = p.id
      join workspace.away_reply w on w.workspace_id = e.tenant_id
     order by p.turn, p.place
     limit p_limit
  loop$q$);
  if array_length(string_to_array(v_def, E'\ndeclare\n'), 1) <> 2 then
    raise exception 'public.scheduler_away_reply_pending has changed: this patch no longer fits';
  end if;
  v_def := replace(v_def, E'\ndeclare\n', E'\ndeclare\n' || $q$  v_shop  uuid;
  v_ids   uuid[] := '{}';      -- the rows found, shop by shop
  v_turns integer[] := '{}';   -- and which one of its shop each of them is
  v_more  uuid[];
  v_shops integer := 0;
$q$);
  execute v_def;
end;
$patch$;

do $patch$
declare
  v_def text := pg_get_functiondef('public.scheduler_lead_reads_pending(integer)'::regprocedure);
  v_old text := substr(v_def, position($q$  for r in
    select l.tenant_id, l.id as lead_id, app.lead_words(l.tenant_id, l.id) as words, app.lead_usable_messages(l.tenant_id, l.id) as messages$q$ in v_def), 1157);
begin
  if md5(v_old) <> '4d131c17faac45db52a7bab2e8a40fcf' then
    raise exception 'public.scheduler_lead_reads_pending has changed: this patch no longer fits';
  end if;
  v_def := replace(v_def, v_old, $q$  -- turns: the shops one by one, in another order every pass; of each its own first rows. Enough shops with something to do, or 4 seconds, end the search (the scheduler's statements end at 8 seconds)
  for v_shop in
    select s.id from public.tenants s
     where exists (select 1 from public.enquiries e where e.tenant_id = s.id and e.channel = 'whatsapp' and e.received_at > now() - interval '24 hours')
     order by md5(s.id::text || now()::text)
  loop
    exit when v_shops >= p_limit or clock_timestamp() > statement_timestamp() + interval '4 seconds';
    continue when not app.lead_reader_allowed(v_shop);
    select array_agg(n.id order by n.place) into v_more from (
      select l.id as id, row_number() over (order by l.created_at desc, l.id desc) as place
      from public.leads l
      left join public.lead_profiles p on p.tenant_id = l.tenant_id and p.lead_id = l.id
      where l.tenant_id = v_shop and l.source = 'whatsapp' and l.archived_at is null
        and exists (select 1 from public.enquiries e where e.tenant_id = l.tenant_id and e.lead_id = l.id and e.channel = 'whatsapp' and e.received_at > now() - interval '24 hours')
        and app.lead_usable_messages(l.tenant_id, l.id) > coalesce(p.ai_read_messages, 0)
        and coalesce(p.ai_reads, 0) < 5
        -- a NEW lead is read at its first message; a later message only while the key fields are still empty
        and (coalesce(p.ai_read_messages, 0) = 0 or p.need is null or p.quantity is null)
        and not (coalesce(p.fixed, '{}'::text[]) @> array['need', 'quantity'])
        and not app.contact_unconfirmed(l.tenant_id, l.id)   -- 998730: the AI does not read a chat nobody confirmed as a customer
        and app.lead_words(l.tenant_id, l.id) is not null   -- nothing to read: it takes no place
        -- the reader got nothing out of it, or its answer was refused, a moment ago: not before its time (a read that went well since then starts anew)
        and not exists (select 1 from workspace.claim_waits q where q.kind = 'lead_read' and q.ref = l.id and q.next_at > now() and q.last_at > coalesce(p.ai_read_at, '-infinity'))
       order by l.created_at desc, l.id desc
       limit p_limit) n;
    continue when v_more is null;
    v_shops := v_shops + 1;
    v_ids := v_ids || v_more;
    v_turns := v_turns || (select array_agg(g) from generate_series(1, cardinality(v_more)) g);
  end loop;
  for r in
    select l.tenant_id, l.id as lead_id, app.lead_words(l.tenant_id, l.id) as words, app.lead_usable_messages(l.tenant_id, l.id) as messages
      from unnest(v_ids, v_turns) with ordinality as p (id, turn, place)
      join public.leads l on l.id = p.id
     order by p.turn, p.place
     limit p_limit
  loop$q$);
  if array_length(string_to_array(v_def, E'\ndeclare\n'), 1) <> 2 then
    raise exception 'public.scheduler_lead_reads_pending has changed: this patch no longer fits';
  end if;
  v_def := replace(v_def, E'\ndeclare\n', E'\ndeclare\n' || $q$  v_shop  uuid;
  v_ids   uuid[] := '{}';      -- the rows found, shop by shop
  v_turns integer[] := '{}';   -- and which one of its shop each of them is
  v_more  uuid[];
  v_shops integer := 0;
$q$);
  execute v_def;
end;
$patch$;

do $patch$
declare
  v_def text := pg_get_functiondef('public.scheduler_line_reserves_due(integer)'::regprocedure);
  v_old text := substr(v_def, position($q$(select * from telephony.line_reserves r where r.state = 'held' order by r.due_at limit least(greatest(coalesce(p_limit, 50), 1), 200)) x$q$ in v_def), 366);
begin
  if md5(v_old) <> '56dd0cad7e79fc0e104425e4f42cd452' then
    raise exception 'public.scheduler_line_reserves_due has changed: this patch no longer fits';
  end if;
  v_def := replace(v_def, v_old, $q$(select r.tenant_id, r.due_at from telephony.line_reserves r left join telephony.business_clients c on c.tenant_id = r.tenant_id
                            where r.state = 'held' and (c.state is null or c.state <> 'verified') and (r.due_at < app.outbox_now() or c.state = 'stuck')   -- the same conditions as before, now asked before the limit
                            order by r.due_at, r.tenant_id limit least(greatest(coalesce(p_limit, 50), 1), 200)) x
                     left join telephony.business_clients b on b.tenant_id = x.tenant_id), '[]'::jsonb);$q$);
  execute v_def;
end;
$patch$;

do $patch$
declare
  v_def text := pg_get_functiondef('public.scheduler_gcal_links(integer)'::regprocedure);
  v_old text := substr(v_def, position($q$  return coalesce((select jsonb_agg(x order by x.tenant_id) from ($q$ in v_def), 1350);
begin
  if md5(v_old) <> 'e3a88d49a4242e06b97b8f87da0d6567' then
    raise exception 'public.scheduler_gcal_links has changed: this patch no longer fits';
  end if;
  v_def := replace(v_def, v_old, $q$  -- only a shop with something to do, the one that was synced longest ago first; one whose pass failed a moment ago waits for its time.
  -- The links are looked at in another order every pass, for 4 seconds at most (the scheduler's statements end at 8 seconds): with very many of them it is not always the same ones that wait
  declare
    v_shop uuid;
    v_row  jsonb;
    v_rows jsonb := '[]'::jsonb;
  begin
    for v_shop in
      select l.tenant_id from integrations.google_calendar_links l
       where not exists (select 1 from workspace.claim_waits q where q.kind = 'google_calendar' and q.ref = l.tenant_id and q.next_at > now())
       order by md5(l.tenant_id::text || now()::text)
    loop
      exit when clock_timestamp() > statement_timestamp() + interval '4 seconds';
      select to_jsonb(d) into v_row from (
        select l.busy_refreshed_at as synced_at, l.tenant_id, l.status, l.calendar_id, l.write_events, l.block_busy, app.gcal_secret_name(l.tenant_id) as secret_name,
               l.channel_id, l.channel_resource_id, l.channel_expires_at, (l.google_email is null) as email_unknown,
               exists (select 1 from public.erasure_requests e where e.tenant_id = l.tenant_id and e.scope = 'tenant' and e.status = 'executed' and e.executed_at >= l.connected_at) as erase,
               (l.status = 'connected' and l.block_busy and coalesce(l.busy_next_at, '-infinity') <= now()
                  and (l.busy_refreshed_at is null or l.busy_refreshed_at < now() - interval '30 minutes'
                       or (l.busy_requested_at > l.busy_refreshed_at and l.busy_refreshed_at < now() - interval '60 seconds'))) as busy_due,
               (l.status = 'connected' and l.block_busy and coalesce(l.channel_next_at, '-infinity') <= now()
                  and (l.channel_id is null or l.channel_expires_at < now() + interval '1 day')) as channel_due,
               (l.status = 'connected' and l.write_events and jsonb_array_length(public.scheduler_gcal_visits_due(l.tenant_id, 1)) > 0) as events_due   -- no Google call when nothing is due
          from integrations.google_calendar_links l
         where l.tenant_id = v_shop
      ) d where d.erase or d.busy_due or d.channel_due or d.events_due;
      if found then
        v_rows := v_rows || jsonb_build_array(v_row);
      end if;
    end loop;
    return coalesce((select jsonb_agg(x.j - 'synced_at' order by x.place) from (
      select j, row_number() over (order by (j ->> 'synced_at')::timestamptz nulls first, j ->> 'tenant_id') as place from jsonb_array_elements(v_rows) j order by place limit p_limit) x), '[]'::jsonb);
  end;$q$);
  execute v_def;
end;
$patch$;

do $patch$
declare
  v_def text := pg_get_functiondef('public.scheduler_cal_outlook_links(integer)'::regprocedure);
  v_old text := substr(v_def, position($q$  return coalesce((select jsonb_agg(x order by x.tenant_id) from ($q$ in v_def), 636);
begin
  if md5(v_old) <> '95a605903ebf71a7cec989cbb08e6cda' then
    raise exception 'public.scheduler_cal_outlook_links has changed: this patch no longer fits';
  end if;
  v_def := replace(v_def, v_old, $q$  -- only a shop with something to do, the one that was synced longest ago first; one whose pass failed a moment ago waits for its time.
  -- The links are looked at in another order every pass, for 4 seconds at most (the scheduler's statements end at 8 seconds): with very many of them it is not always the same ones that wait
  declare
    v_shop uuid;
    v_row  jsonb;
    v_rows jsonb := '[]'::jsonb;
  begin
    for v_shop in
      select l.tenant_id from integrations.calendar_connections l
       where l.kind = 'outlook' and not exists (select 1 from workspace.claim_waits q where q.kind = 'outlook' and q.ref = l.tenant_id and q.next_at > now())
       order by md5(l.tenant_id::text || now()::text)
    loop
      exit when clock_timestamp() > statement_timestamp() + interval '4 seconds';
      select to_jsonb(d) into v_row from (
        select l.busy_refreshed_at as synced_at, l.tenant_id, l.status, l.write_events, l.block_busy,
               (l.status = 'connected' and l.block_busy and coalesce(l.busy_next_at, '-infinity') <= now()
                  and (l.busy_refreshed_at is null or l.busy_refreshed_at < now() - interval '30 minutes')) as busy_due,
               (l.status = 'connected' and l.write_events and jsonb_array_length(public.scheduler_cal_visits_due(l.tenant_id, 1)) > 0) as events_due
          from integrations.calendar_connections l
         where l.kind = 'outlook'
           and l.tenant_id = v_shop
      ) d where d.busy_due or d.events_due;
      if found then
        v_rows := v_rows || jsonb_build_array(v_row);
      end if;
    end loop;
    return coalesce((select jsonb_agg(x.j - 'synced_at' order by x.place) from (
      select j, row_number() over (order by (j ->> 'synced_at')::timestamptz nulls first, j ->> 'tenant_id') as place from jsonb_array_elements(v_rows) j order by place limit p_limit) x), '[]'::jsonb);
  end;$q$);
  execute v_def;
end;
$patch$;

-- a closed shop's calls (998803) keep their order also above 500: each group of 500 is placed after the calls that already wait in the opening minute, and who is not in the group stays for the next pass (they take no place)
do $patch$
declare
  v_def text := pg_get_functiondef('public.scheduler_outreach_run(integer)'::regprocedure);
  v_a text := $q$(y.place - 1) * interval '1 millisecond'$q$;
  v_b text := $q$        update public.outreach_items set next_at = app.outreach_slot(i.tenant_id, v_now) where id = i.id;
        continue;$q$;
begin
  if array_length(string_to_array(v_def, v_a), 1) <> 2 or array_length(string_to_array(v_def, v_b), 1) <> 2 then
    raise exception 'public.scheduler_outreach_run has changed: this patch no longer fits';
  end if;
  v_def := replace(v_def, v_a, $q$(y.place - 1 + (select count(*) from public.outreach_items o cross join (select app.outreach_slot(v_row.tenant_id, v_now) as at) s
              where o.tenant_id = v_row.tenant_id and o.status = 'waiting' and o.next_at >= s.at and o.next_at < s.at + interval '1 minute')) * interval '1 millisecond'$q$);
  execute replace(v_def, v_b, $q$        continue;   -- the next pass moves them, in their order (the closed shops, above)$q$);
end;
$patch$;
