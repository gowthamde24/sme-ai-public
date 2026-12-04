-- "Fetch recent leads" (docs/contracts/meta-lead-ads.md, 1 Dec 2026): the Owner or an Admin asks for the leads of the connected Page's forms since the connection, when Meta's webhook has not brought them.
-- The API reads only their ids and creation times and hands them to the SAME inbox as the webhook, so consent, duplicates, rate caps and the real-data gate are as ever. The one difference, decided here:
-- a FETCHED lead never starts an automatic call or message, however new it is. It is stored like a late webhook lead: every standing rule is told in the same transaction that this arrival is already
-- dealt with, and the arrival carries the time Meta says the lead was made, never today's (so nothing that asks "did they enquire lately" takes an old enquiry for new). If Meta's webhook announced the
-- lead first, it stays an ordinary webhook lead; the same lead is never stored twice.

alter table integrations.meta_lead_inbox add column fetched boolean not null default false;
comment on column integrations.meta_lead_inbox.fetched is 'SAFE: true when a person asked for it (fetch recent leads) and Meta did not announce it first. CLEAN-EXEMPT: boolean';

-- p_items: [{leadgen_id, form_id, created_at}], at most 50, for the one Page this business holds. A lead made before the connection (or in the future) is not taken. Answers numbers only.
create function public.scheduler_meta_leads_receive_fetched(p_tenant_id uuid, p_page_id text, p_items jsonb) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  c        integrations.meta_lead_connections;
  v_taken  integer;
  v_stored integer;
begin
  perform app.meta_leads_scheduler_gate();
  if p_tenant_id is null or p_page_id is null or p_page_id !~ '^[0-9]{1,32}$' or p_items is null or jsonb_typeof(p_items) <> 'array'
     or jsonb_array_length(p_items) not between 1 and 50 or octet_length(p_items::text) > 16384 then
    perform app.meta_leads_error('invalid');
  end if;
  select * into c from integrations.meta_lead_connections x where x.tenant_id = p_tenant_id and x.page_id = p_page_id and x.status = 'connected' for update;
  if not found then
    perform app.meta_leads_error('state');
  end if;
  with items as (
    select distinct on (e ->> 'leadgen_id') e ->> 'leadgen_id' as leadgen_id, case when e ->> 'form_id' ~ '^[0-9]{1,30}$' then e ->> 'form_id' end as form_id, (e ->> 'created_at')::timestamptz as made_at
      from jsonb_array_elements(p_items) e
     where jsonb_typeof(e) = 'object' and coalesce(e ->> 'leadgen_id', '') ~ '^[0-9]{1,30}$'
       and coalesce(e ->> 'created_at', '') ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\+00:00$'
     order by e ->> 'leadgen_id'
  ), taken as (
    select * from items i where i.made_at >= c.connected_at - interval '1 minute' and i.made_at <= app.outbox_now() + interval '5 minutes'
  ), stored as (
    insert into integrations.meta_lead_inbox (tenant_id, page_id, leadgen_id, form_id, received_at, fetched)
    select c.tenant_id, c.page_id, t.leadgen_id, t.form_id, least(t.made_at, app.outbox_now()), true from taken t
    on conflict (tenant_id, leadgen_id) do nothing
    returning 1
  )
  select (select count(*) from taken), (select count(*) from stored) into v_taken, v_stored;
  perform app.write_audit_event(c.tenant_id, 'meta_leads.fetch_recent', 'meta_lead_connection', c.id, null, null, jsonb_build_object('taken', v_taken, 'stored', v_stored));
  return jsonb_build_object('taken', v_taken, 'stored', v_stored, 'already', v_taken - v_stored);
end;
$$;
revoke all on function public.scheduler_meta_leads_receive_fetched(uuid, text, jsonb) from public, anon;
grant execute on function public.scheduler_meta_leads_receive_fetched(uuid, text, jsonb) to authenticated;

-- the one line of public.scheduler_meta_leads_apply that decides "late"
do $patch$
declare
  v_def text := pg_get_functiondef('public.scheduler_meta_leads_apply(uuid, jsonb)'::regprocedure);
  v_old constant text := 'v_late := i.received_at < app.outbox_now() - interval ''24 hours'';';
begin
  if position(v_old in v_def) = 0 then
    raise exception 'scheduler_meta_leads_apply has changed: the fetched-lead patch no longer fits';
  end if;
  execute replace(v_def, v_old, 'v_late := i.fetched or i.received_at < app.outbox_now() - interval ''24 hours'';');
end;
$patch$;
