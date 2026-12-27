-- "Remember callers" (27 Dec 2026, CALLER_MEMORY, off by default): at the start of an INCOMING call the phone assistant may know who rings, as background (docs/contracts/caller-memory.md).
--   workspace.caller_memory_settings   the shop's own choice, one row per workspace that made one. No customer words, no number
--   app.caller_memory_on               the choice; without one: what the saved call settings say (`contact_memory`), else on, a school off
--   public.caller_memory_get / _set    Owner and Admin
--   public.phone_caller_memory         the phone server only: one read at the start of a call. The number is compared here and stored nowhere, and nothing is written
-- What is read: the person's name; the visits that are still to come (a cancelled one too); open quotes and orders as a status word; the last three calls or chats of the last 90 days: ONLY the day, and whether it was a call or a chat.
-- What any of them was about never leaves the database: no summary, no transcript, no product, no amount, no payment, no address, no purpose or note of a visit, no note about a customer. (A topic may come later as one more field of
-- `talks`; version 1 has none: a catalogue name can be "HIV test".)
-- Whose number: app.call_person (998852): exactly one live person. Nobody, several names, an erased or put-away contact: no memory.
-- Adds one table and functions; it needs 998852. The API asks for it only with CALLER_MEMORY=true, so it may run before the API.
-- Way back: drop the functions and the table, and take the two lines out of app.erase_tenant.

create table workspace.caller_memory_settings (
  tenant_id  uuid primary key references public.tenants (id),
  enabled    boolean not null,
  updated_by uuid not null,
  updated_at timestamptz not null default now()
);
comment on table workspace.caller_memory_settings is 'Whether the phone assistant remembers returning callers: the shop''s own choice; no row = the default of app.caller_memory_on. Read and written only through functions.';
alter table workspace.caller_memory_settings enable row level security;
alter table workspace.caller_memory_settings force row level security;
revoke all on workspace.caller_memory_settings from public, anon, authenticated, service_role;

create function app.caller_memory_on(p_tenant uuid) returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select coalesce((select s.enabled from workspace.caller_memory_settings s where s.tenant_id = p_tenant),
                  (select (c.settings ->> 'contact_memory')::boolean from public.call_settings c where c.tenant_id = p_tenant and c.campaign_id is null),
                  not exists (select 1 from packs.workspace_pack w where w.tenant_id = p_tenant and w.pack_code in ('education', 'preschool')))
$$;
comment on function app.caller_memory_on(uuid) is 'Does this shop''s phone assistant remember callers? Its own choice, else the saved call settings, else yes (a school: no).';
revoke all on function app.caller_memory_on(uuid) from public, anon, authenticated, service_role;

create function public.caller_memory_get(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.phone_error('deny');
  end if;
  return jsonb_build_object('enabled', app.caller_memory_on(p_tenant_id), 'updated_at', (select s.updated_at from workspace.caller_memory_settings s where s.tenant_id = p_tenant_id));
end;
$$;
comment on function public.caller_memory_get(uuid) is 'Owner and Admin: does the phone assistant remember returning callers?';
revoke all on function public.caller_memory_get(uuid) from public, anon, authenticated, service_role;
grant execute on function public.caller_memory_get(uuid) to authenticated;

create function public.caller_memory_set(p_tenant_id uuid, p_enabled boolean) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_old boolean;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.phone_error('deny');
  end if;
  if p_enabled is null then
    perform app.phone_error('invalid');
  end if;
  perform pg_advisory_xact_lock(hashtextextended('caller_memory:' || p_tenant_id::text, 0));
  v_old := app.caller_memory_on(p_tenant_id);
  insert into workspace.caller_memory_settings (tenant_id, enabled, updated_by) values (p_tenant_id, p_enabled, auth.uid())
  on conflict (tenant_id) do update set enabled = excluded.enabled, updated_by = excluded.updated_by, updated_at = now()
    where caller_memory_settings.enabled <> excluded.enabled;   -- the same press again changes nothing
  if v_old <> p_enabled then
    perform app.write_audit_event(p_tenant_id, 'phone.caller_memory', 'tenant', p_tenant_id, jsonb_build_object('enabled', v_old), jsonb_build_object('enabled', p_enabled));
  end if;
  return public.caller_memory_get(p_tenant_id);
end;
$$;
comment on function public.caller_memory_set(uuid, boolean) is 'Owner and Admin switch "Remember callers" on or off; every change is in the audit log.';
revoke all on function public.caller_memory_set(uuid, boolean) from public, anon, authenticated, service_role;
grant execute on function public.caller_memory_set(uuid, boolean) to authenticated;

create function public.phone_caller_memory(p_tenant_id uuid, p_phone text) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_person uuid;
  v_name   text;
  v_people uuid[];
  v_leads  uuid[];
  v_now    timestamptz := app.visit_now();
  v_since  timestamptz := now() - interval '90 days';
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  if p_phone is null or p_phone !~ '^\+[0-9]{8,15}$' then
    perform app.phone_error('invalid');
  end if;
  if not app.caller_memory_on(p_tenant_id) then
    return '{"known": false, "why": "off"}'::jsonb;
  end if;
  v_person := app.call_person(p_tenant_id, p_phone);
  if v_person is null or app.erasure_running(p_tenant_id) then
    return '{"known": false, "why": "nobody"}'::jsonb;   -- nobody, or several people: which of the two is not said
  end if;
  select case when app.is_made_up_contact_name(k.full_name, k.phone) then null else left(k.full_name, 80) end into v_name from public.contacts k where k.tenant_id = p_tenant_id and k.id = v_person;
  -- the same person saved twice (same number, same name) is one person
  select array_agg(k.id) into v_people from public.contacts k
   where k.tenant_id = p_tenant_id and k.erased_at is null and k.archived_at is null and k.phone is not null and app.phone_norm(k.phone) = app.phone_norm(p_phone);
  select coalesce(array_agg(l.id), '{}') into v_leads from public.leads l where l.tenant_id = p_tenant_id and l.contact_id = any (v_people);
  return jsonb_build_object(
    'known', true,
    'name', v_name,
    -- the names this person said themselves on their own calls (as heard, not as anybody corrected them): only for comparing, and to know that a name is really theirs
    'said', (select coalesce(jsonb_agg(x.name order by x.last desc), '[]'::jsonb)
               from (select left(c.captured ->> 'name', 80) as name, max(c.created_at) as last from public.phone_calls c
                      where c.tenant_id = p_tenant_id and c.contact_id = any (v_people) and c.direction = 'inbound' and not c.simulated and c.created_at > v_since and nullif(btrim(c.captured ->> 'name'), '') is not null
                      group by 1 order by 2 desc limit 5) x),
    'visits', (select coalesce(jsonb_agg(jsonb_build_object('at', x.starts_at, 'status', x.status) order by x.starts_at), '[]'::jsonb)
                 from (select v.starts_at, v.status from public.store_visits v
                        where v.tenant_id = p_tenant_id and (v.contact_id = any (v_people) or v.lead_id = any (v_leads)) and v.status in ('booked', 'confirmed', 'arrived', 'cancelled')
                          and v.starts_at > case when v.status = 'cancelled' then v_now else v_now - interval '2 hours' end
                        order by v.starts_at limit 3) x),
    'orders', (select coalesce(jsonb_agg(x.state order by x.created_at desc), '[]'::jsonb)
                 from (select o.state, o.created_at from public.orders o where o.tenant_id = p_tenant_id and o.lead_id = any (v_leads) and o.closed_at is null and o.created_at > v_since order by o.created_at desc limit 2) x),
    'quotes', (select coalesce(jsonb_agg(x.status order by x.created_at desc), '[]'::jsonb)
                 from (select q.status::text, q.created_at from public.quotes q
                        where q.tenant_id = p_tenant_id and q.lead_id = any (v_leads) and q.status in ('draft', 'approved') and q.created_at > v_since and (q.valid_until is null or q.valid_until >= (v_now at time zone 'Asia/Kolkata')::date)
                          and not exists (select 1 from public.orders o where o.tenant_id = p_tenant_id and o.quote_id = q.id)
                       union all
                       select m.status::text, m.created_at from public.material_quotes m
                        where m.tenant_id = p_tenant_id and m.lead_id = any (v_leads) and m.status in ('draft', 'approved') and m.created_at > v_since and (m.valid_until is null or m.valid_until >= (v_now at time zone 'Asia/Kolkata')::date)
                          and not exists (select 1 from public.orders o where o.tenant_id = p_tenant_id and o.material_quote_id = m.id)
                        order by 2 desc limit 2) x),
    'talks', (select coalesce(jsonb_agg(jsonb_build_object('on', (x.at at time zone 'Asia/Kolkata')::date, 'how', x.how, 'name', x.name) order by x.at desc), '[]'::jsonb)
                from (select * from (
                        select c.ended_at as at, 'call' as how, left(coalesce(c.captured_corrected ->> 'name', c.captured ->> 'name'), 80) as name
                          from public.phone_calls c
                         where c.tenant_id = p_tenant_id and c.id in (select a.id from public.phone_calls a where a.tenant_id = p_tenant_id and a.contact_id = any (v_people)
                                                                      union select b.id from public.phone_calls b where b.tenant_id = p_tenant_id and b.lead_id = any (v_leads))
                           and c.ended_at > v_since and c.state = 'completed' and not c.simulated and c.summary is not null and coalesce(c.category, '') not in ('do_not_call', 'wrong_number', 'wrong_person')
                        union all
                        select max(n.received_at), 'chat', null from public.enquiries n
                         where n.tenant_id = p_tenant_id and n.lead_id = any (v_leads) and n.channel = 'whatsapp' and n.received_at > v_since group by n.lead_id
                      ) t order by t.at desc limit 3) x));
end;
$$;
comment on function public.phone_caller_memory(uuid, text) is 'The phone server, at the start of an incoming call: what the assistant may know about this caller. The number is compared here and stored nowhere; nothing is written.';
revoke all on function public.phone_caller_memory(uuid, text) from public, anon, authenticated, service_role;
grant execute on function public.phone_caller_memory(uuid, text) to authenticated;

do $patch$
declare
  v_def text := pg_get_functiondef('app.erase_tenant(public.erasure_requests)'::regprocedure);
  v_at constant text := $a$  delete from workspace.customer_checks where tenant_id = r.tenant_id;$a$;
begin
  if (length(v_def) - length(replace(v_def, v_at, ''))) / length(v_at) <> 1 then
    raise exception 'caller memory: app.erase_tenant is not the function this migration expects';
  end if;
  execute replace(v_def, v_at, $b$  delete from workspace.caller_memory_settings where tenant_id = r.tenant_id;   -- 998854
  get diagnostics n = row_count;
  v_counts := app.erasure_add(v_counts, 'caller_memory_settings.deleted', n);
$b$ || v_at);
end
$patch$;
