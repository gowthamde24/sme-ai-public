-- The caller's number, kept ONLY when a call raised a to-do that somebody must call back (1 Dec 2026; docs/contracts/caller-number.md; proposal reports/proposal-caller-number.md, the owner said yes).
--   * until now an incoming call kept the last 3 digits of the caller's number and nothing else, so "the team will call you back" opened an item with no number to call;
--   * a table of its own (a finished call can never change, a column would travel with the audit trail, webhooks and screens that read the call);
--   * written only by the phone server (scheduler account), for an incoming call that is not a do-not-call, when it raises a to-do; never for a hidden number;
--   * read by Owner, Admin and Sales (a row policy, which the workspace export also uses; a row older than 14 days or emptied is not seen), through one function for the screens;
--   * emptied when somebody marks the call dealt with (phone_call_handled), removed after 14 days by the worker (scheduler_purge_caller_numbers; the same job now also removes the missed-call numbers older than
--     14 days: their own purge only ran when a new missed call arrived);
--   * no dialer, campaign, rule or WhatsApp send reads it: nothing in the database or the application refers to it except these functions (a test holds the application to that).
-- Not matched to a contact, no lead made: an incoming call is not permission to market.
alter table public.phone_calls add constraint phone_calls_tenant_id_id_key unique (tenant_id, id);   -- (id is already unique: this only lets a table of ours point at a call of ITS workspace)
create table public.call_back_numbers (
  id             uuid primary key default gen_random_uuid(),
  tenant_id      uuid not null references public.tenants (id) on delete restrict,
  call_id        uuid not null unique,
  caller_phone   text check (caller_phone is null or caller_phone ~ '^\+[0-9]{8,15}$' or caller_phone ~ 'erased-1'),
  on_do_not_call boolean not null default false,
  created_at     timestamptz not null default now(),
  cleared_at     timestamptz,
  check (cleared_at is null or caller_phone is null),
  foreign key (tenant_id, call_id) references public.phone_calls (tenant_id, id)
);
comment on table public.call_back_numbers is '1 Dec 2026: the full number of a caller whose incoming call raised a call-back to-do. Written only by the phone server; emptied when the to-do is marked done; removed after 14 days.';
comment on column public.call_back_numbers.caller_phone is 'PII: the caller''s number, +digits. Only while a person has to call back; null once done. Erased with the workspace; an erased person''s number is replaced by the marker. CLEAN-EXEMPT: a strict +digits pattern, written only by the phone server';
create index call_back_numbers_tenant_idx on public.call_back_numbers (tenant_id, created_at);
create index call_back_numbers_tenant_call_idx on public.call_back_numbers (tenant_id, call_id);
create trigger call_back_numbers_forbid_tenant_id_change before update on public.call_back_numbers for each row execute function app.forbid_tenant_id_change();
create trigger audit_call_back_numbers after insert or update or delete on public.call_back_numbers for each row execute function app.audit_row_change('call_back_number', 'caller_phone');   -- the audit trail never holds the number
alter table public.call_back_numbers enable row level security;
alter table public.call_back_numbers force row level security;
revoke all on public.call_back_numbers from public, anon, authenticated, service_role;
grant select on public.call_back_numbers to authenticated;
create policy call_back_numbers_select on public.call_back_numbers for select to authenticated
  using (tenant_id = any (((select app.my_tenant_ids_with_role(array['owner', 'admin', 'sales']::public.app_role[])))::uuid[]) and cleared_at is null and created_at > now() - interval '14 days');

insert into erasure.registry (table_name, column_name, scope, strategy, replacement) values
  ('call_back_numbers', 'caller_phone', 'tenant', 'null',      'erased:1'),
  ('call_back_numbers', 'caller_phone', 'sweep',  'substring', 'erased:1');

-- the phone server keeps the number of a call that raised a to-do. `p_keys` (the same keyed scramble the do-not-call list uses, never the number) lets the row say that the number is on the do-not-call list.
create function public.phone_call_back_number_record(p_tenant_id uuid, p_call_id uuid, p_phone text, p_keys jsonb default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  c     public.phone_calls;
  v_dnc boolean := false;
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  if p_call_id is null or p_phone is null or p_phone !~ '^\+[0-9]{8,15}$'
     or (p_keys is not null and (jsonb_typeof(p_keys) <> 'object' or p_keys ? 'email' or (p_keys ->> 'phone') is null or not app.suppression_keys_ok(p_keys, '{}'::jsonb))) then
    perform app.phone_error('invalid');
  end if;
  select * into c from public.phone_calls x where x.id = p_call_id and x.tenant_id = p_tenant_id;
  if not found then
    perform app.phone_error('reference');
  end if;
  if c.direction <> 'inbound' or c.category = 'do_not_call' then
    return jsonb_build_object('kept', false, 'why', 'not_eligible');
  end if;
  if p_keys is not null then
    v_dnc := app.key_active(p_tenant_id, 'phone', p_keys ->> 'phone');
  end if;
  insert into public.call_back_numbers (call_id, tenant_id, caller_phone, on_do_not_call) values (p_call_id, p_tenant_id, p_phone, v_dnc)
  on conflict (call_id) do nothing;
  return jsonb_build_object('kept', true, 'on_do_not_call', v_dnc);
end;
$$;
revoke all on function public.phone_call_back_number_record(uuid, uuid, text, jsonb) from public, anon;
grant execute on function public.phone_call_back_number_record(uuid, uuid, text, jsonb) to authenticated;

-- the caller then said "do not call me again": nothing is kept
create function public.phone_call_back_number_clear(p_tenant_id uuid, p_call_id uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_n integer;
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  delete from public.call_back_numbers where tenant_id = p_tenant_id and call_id = p_call_id;
  get diagnostics v_n = row_count;
  return jsonb_build_object('removed', v_n);
end;
$$;
revoke all on function public.phone_call_back_number_clear(uuid, uuid) from public, anon;
grant execute on function public.phone_call_back_number_clear(uuid, uuid) to authenticated;

-- the screens: the numbers of these calls (Owner, Admin, Sales; at most 100 calls), only while not done and under 14 days old. A call without a row is simply absent.
create function public.call_back_numbers_for(p_tenant_id uuid, p_call_ids uuid[]) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_call_ids is null or cardinality(p_call_ids) > 100 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  return coalesce((select jsonb_agg(jsonb_build_object('call_id', n.call_id, 'phone', n.caller_phone, 'on_do_not_call', n.on_do_not_call, 'expires_at', n.created_at + interval '14 days'))
                     from public.call_back_numbers n
                    where n.tenant_id = p_tenant_id and n.call_id = any (p_call_ids) and n.cleared_at is null and n.caller_phone is not null and n.created_at > now() - interval '14 days'), '[]'::jsonb);
end;
$$;
revoke all on function public.call_back_numbers_for(uuid, uuid[]) from public, anon;
grant execute on function public.call_back_numbers_for(uuid, uuid[]) to authenticated;

-- marking the call dealt with empties the number (the row stays for the log, without it)
do $do$
declare
  v_def  text := pg_get_functiondef('public.phone_call_handled(uuid, uuid)'::regprocedure);
  v_anchor constant text := E'  return jsonb_build_object(''call_id'', c.id, ''handled_at'', c.handled_at);';
begin
  if (length(v_def) - length(replace(v_def, v_anchor, ''))) <> length(v_anchor) then
    raise exception 'phone_call_handled does not read as this migration expects';
  end if;
  execute replace(v_def, v_anchor, E'  update public.call_back_numbers set caller_phone = null, cleared_at = now() where tenant_id = p_tenant_id and call_id = c.id and cleared_at is null;\n' || v_anchor);
end
$do$;

-- the worker: nothing is kept past 14 days, here or in the missed-call list
create function public.scheduler_purge_caller_numbers() returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_calls  integer;
  v_missed integer;
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  delete from public.call_back_numbers where created_at < now() - interval '14 days';
  get diagnostics v_calls = row_count;
  delete from integrations.missed_calls where created_at < now() - interval '14 days';
  get diagnostics v_missed = row_count;
  return jsonb_build_object('call_back_numbers', v_calls, 'missed_calls', v_missed);
end;
$$;
revoke all on function public.scheduler_purge_caller_numbers() from public, anon;
grant execute on function public.scheduler_purge_caller_numbers() to authenticated;
