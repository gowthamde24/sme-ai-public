-- "Which leads to send" (7 Dec 2026; owner's product question, planner-approved plan): each CRM or sheet connection chooses WHICH leads it receives.
--   send_which 'all' (the default: today's behaviour, plus the 997850 rule that a lead brought IN from a CRM is not sent on),
--              'sources' (only leads whose source word is in send_sources; `crm_import` listed on purpose lets pulled leads go to THIS connection, never back to the CRM they came from),
--              'consented' (only people who have granted consent on at least one channel).
-- Where it is enforced (all in the database): app.crm_enqueue (a pulled lead is queued only for a connection that listed crm_import) and, at the moment the worker claims its deliveries, app.crm_delivery_wanted:
-- a delivery that the connection's choice leaves out is recorded as `skipped` (the log says so), and a pulled lead is never sent back to the CRM named in its own id (that id is only known after the lead trigger fired).
-- Calls and outcomes follow the lead they belong to; one whose lead cannot be found is sent only under 'all'. Nothing changes for a connection until its Owner or Admin picks something else (second factor).
-- Additive: two columns, one helper, one public function (the choice), exact-text patches of app.crm_enqueue (the 997850 block), public.crm_deliveries_claim and app.crm_connection_json; each refuses to run when the text is not what it expects and does nothing when already patched.

alter table public.crm_connections
  add column send_which text not null default 'all' check (send_which in ('all', 'sources', 'consented')),
  add column send_sources text[] not null default '{}'::text[] check (cardinality(send_sources) <= 8 and send_sources <@ array['manual', 'website_form', 'meta_lead_ads', 'indiamart', 'justdial', 'excel_upload', 'google_sheet', 'pasted_list', 'vcard', 'walk_in', 'whatsapp', 'phone_call', 'developer_api', 'developer_api_unproven', 'crm_import']::text[]),
  add constraint crm_connections_send_sources_when_sources check (send_which = 'sources' or cardinality(send_sources) = 0);
comment on column public.crm_connections.send_which is 'SAFE: which leads this connection receives (all, sources, consented). CLEAN-EXEMPT: closed CHECK list';
comment on column public.crm_connections.send_sources is 'SAFE: the source words a sources-only connection receives. CLEAN-EXEMPT: closed CHECK list of source words';

-- the connection as shown carries the choice
do $patch$
declare
  v_def text := pg_get_functiondef('app.crm_connection_json(public.crm_connections)'::regprocedure);
  v_old constant text := $o$'read_now_at', c.pull_read_now_at)$o$;
  v_new constant text := $n$'read_now_at', c.pull_read_now_at), 'send', jsonb_build_object('which', c.send_which, 'sources', to_jsonb(c.send_sources))$n$;
begin
  if position('''send'', jsonb_build_object' in v_def) > 0 then
    return;
  end if;
  if position(v_old in v_def) = 0 then
    raise exception 'crm which leads: app.crm_connection_json is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

-- does this connection want this delivery? (read at claim time: the lead's own row, its consent and the CRM it was pulled from all exist by then)
create function app.crm_delivery_wanted(p_tenant uuid, p_connection uuid, p_event text, p_kind text, p_subject uuid) returns boolean
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  c public.crm_connections;
  v_lead uuid;
  v_source text;
  v_origin text;
begin
  select * into c from public.crm_connections x where x.tenant_id = p_tenant and x.id = p_connection;
  if c.id is null then
    return true;
  end if;
  if p_kind = 'lead' then
    v_lead := p_subject;
  else
    v_lead := nullif(app.crm_data(p_event, p_kind, p_subject, p_tenant) ->> 'lead_id', '')::uuid;
  end if;
  if v_lead is null then
    return c.send_which = 'all';
  end if;
  select i.external_id into v_origin from integrations.lead_items i where i.tenant_id = p_tenant and i.lead_id = v_lead and i.source_tag = 'crm_import' limit 1;
  if v_origin is not null and split_part(v_origin, ':', 1) = c.type then
    return false;   -- never back to the CRM it came from
  end if;
  if c.send_which = 'all' then
    return true;
  end if;
  select l.source into v_source from public.leads l where l.tenant_id = p_tenant and l.id = v_lead;
  if c.send_which = 'sources' then
    return coalesce(v_source, 'manual') = any (c.send_sources);
  end if;
  return exists (select 1 from public.leads l join public.contacts k on k.id = l.contact_id
                  where l.tenant_id = p_tenant and l.id = v_lead and 'granted' in (k.phone_consent::text, k.whatsapp_consent::text, k.email_consent::text));
end;
$$;
revoke all on function app.crm_delivery_wanted(uuid, uuid, text, text, uuid) from public;

-- the shop picks (Owner or Admin, second factor)
create function public.crm_send_set(p_tenant_id uuid, p_type text, p_which text, p_sources text[] default '{}'::text[]) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  c public.crm_connections;
  v_sources text[] := coalesce(p_sources, '{}'::text[]);
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  perform app.require_aal2();
  if p_type is null or p_which is null or p_which not in ('all', 'sources', 'consented') or cardinality(v_sources) > 8
     or (p_which = 'sources' and cardinality(v_sources) = 0) or (p_which <> 'sources' and cardinality(v_sources) > 0) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  select * into c from public.crm_connections x where x.tenant_id = p_tenant_id and x.type = p_type for update;
  if c.id is null then
    return null;
  end if;
  begin
    update public.crm_connections set send_which = p_which, send_sources = (select coalesce(array_agg(distinct s order by s), '{}'::text[]) from unnest(v_sources) s), updated_at = now() where id = c.id returning * into c;
  exception when check_violation then
    raise exception 'invalid input' using errcode = '22023';
  end;
  return app.crm_connection_json(c);
end;
$$;
revoke all on function public.crm_send_set(uuid, text, text, text[]) from public, anon;
grant execute on function public.crm_send_set(uuid, text, text, text[]) to authenticated;

-- enqueue: a lead brought in from a CRM (997850) is queued only for a connection that listed crm_import on purpose
do $patch$
declare
  v_def  text := pg_get_functiondef('app.crm_enqueue(uuid, text, text, uuid)'::regprocedure);
  v_ret  constant text := E'  if p_kind = ''lead'' and exists (select 1 from public.leads l where l.id = p_subject and l.tenant_id = p_tenant and l.source = ''crm_import'') then\n    return;   -- brought in from a CRM: never sent back, never fanned out\n  end if;\n';
  v_old  constant text := E'      from public.crm_connections c where c.tenant_id = p_tenant and c.active and p_event = any (c.events)\n    on conflict';
  v_new  constant text := E'      from public.crm_connections c where c.tenant_id = p_tenant and c.active and p_event = any (c.events)\n       and (p_kind <> ''lead'' or not exists (select 1 from public.leads l where l.id = p_subject and l.tenant_id = p_tenant and l.source = ''crm_import'')\n            or (c.send_which = ''sources'' and ''crm_import'' = any (c.send_sources)))   -- a pulled lead goes only where the shop asked for it (and never back: checked when the worker claims it)\n    on conflict';
begin
  if position('send_which' in v_def) > 0 then
    return;
  end if;
  if position(v_ret in v_def) = 0 or position(v_old in v_def) = 0 then
    raise exception 'crm which leads: app.crm_enqueue is not the function this migration expects';
  end if;
  execute replace(replace(v_def, v_ret, ''), v_old, v_new);
end
$patch$;

-- claim: what a connection's choice leaves out is recorded as skipped before the worker sees it
do $patch$
declare
  v_def    text := pg_get_functiondef('public.crm_deliveries_claim(integer)'::regprocedure);
  v_marker constant text := E'  with due as (\n    select d.id from public.crm_deliveries d';
  v_add    constant text := E'  update public.crm_deliveries d set status = ''skipped'', claimed_until = null, result = ''skipped''\n    from public.crm_connections c\n   where c.tenant_id = d.tenant_id and c.id = d.connection_id and c.active and c.send_which <> ''all'' and d.status in (''pending'', ''retrying'') and d.next_attempt_at <= v_now\n     and (d.claimed_until is null or d.claimed_until < v_now) and not app.crm_delivery_wanted(d.tenant_id, d.connection_id, d.event, d.subject_kind, d.subject_id);\n';
begin
  if position('crm_delivery_wanted' in v_def) > 0 then
    return;
  end if;
  if position(v_marker in v_def) = 0 then
    raise exception 'crm which leads: public.crm_deliveries_claim is not the function this migration expects';
  end if;
  execute replace(v_def, v_marker, v_add || v_marker);
end
$patch$;
