-- Call back people who hung up (25 Dec 2026; docs/contracts/caller-number.md, "A caller who hung up"). Additive; an API from before it behaves exactly as today, because nothing but the two new functions writes such a row.
--   * public.call_back_numbers gets `why`: null = the caller asked for something (as before, 14 days); 'hung_up' = they hung up before they were helped; 'not_through' = we saw the call and could not take it. `calls` = how many such calls of this number the entry stands for.
--   * phone_hung_up_record: the phone server keeps the number for one purpose, that a person of the business can call back: 7 days or until done. Never for a number on the do-not-call list, a contact who said stop, somebody marked "Not a customer",
--     a call that raised a to-do of its own, or a call whose number cannot be checked. One entry per number: a new call replaces the older entry. A number that already waits with a to-do of its own gets no second entry.
--   * phone_hung_up_served: the same number called again and was helped: its entry goes by itself.
--   * Today ("Needs you") shows the entries, without the number (the API adds it for Owner, Admin and Sales). Nothing dials: no dialer, campaign, rule or message reads the table.
--   * read, shown and exported for 7 days (row policy, call_back_numbers_for), deleted hourly by the worker's existing scheduler_purge_caller_numbers, also while the switch HUNG_UP_CALL_BACK is off. Erasure: the column was already in the registry.
-- Way back: switch off HUNG_UP_CALL_BACK; `delete from public.call_back_numbers where why is not null` empties the list. The older definitions of the three replaced functions are in 20261231995200.

-- If somebody reads or writes the numbers to call back at that moment, give up after 5 seconds with nothing changed instead of making every request wait behind it.
set local lock_timeout = '5s';
alter table public.call_back_numbers
  add column why text check (why is null or why in ('hung_up', 'not_through')),
  add column seconds integer check (seconds is null or seconds between 0 and 86400),
  add column calls smallint not null default 1 check (calls between 1 and 999);
comment on column public.call_back_numbers.why is 'SAFE: a closed word: null = the caller asked to be called back; hung_up / not_through = nobody could help them, kept 7 days. CLEAN-EXEMPT: closed CHECK list';
comment on column public.call_back_numbers.seconds is 'SAFE: how long the caller was on the line, measured on the call itself (phone_calls.duration_s also holds the time our summary took). CLEAN-EXEMPT: a number';
comment on column public.call_back_numbers.calls is 'SAFE: how many unanswered or hung-up calls this entry stands for. CLEAN-EXEMPT: a number';

create function app.call_back_days(p_why text) returns interval
language sql
immutable
set search_path = ''
as $$ select case when p_why is null then interval '14 days' else interval '7 days' end $$;
revoke all on function app.call_back_days(text) from public, anon;
grant execute on function app.call_back_days(text) to authenticated;   -- (the row policy runs as the reader)

alter policy call_back_numbers_select on public.call_back_numbers
  using (tenant_id = any (((select app.my_tenant_ids_with_role(array['owner', 'admin', 'sales']::public.app_role[])))::uuid[]) and cleared_at is null and created_at > now() - app.call_back_days(why));

create function public.phone_hung_up_record(p_tenant_id uuid, p_call_id uuid, p_phone text, p_keys jsonb, p_also jsonb, p_why text, p_seconds integer) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  c       public.phone_calls;
  v_also  jsonb := coalesce(p_also, '{}'::jsonb);
  v_calls integer;
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_scheduler() then
    perform app.phone_error('deny');
  end if;
  if p_call_id is null or p_phone is null or p_phone !~ '^\+[0-9]{8,15}$' or p_why is null or p_why not in ('hung_up', 'not_through')
     or p_keys is null or jsonb_typeof(p_keys) <> 'object' or p_keys ? 'email' or (p_keys ->> 'phone') is null or jsonb_typeof(v_also) <> 'object' or v_also ? 'email' or not app.suppression_keys_ok(p_keys, v_also) then
    perform app.phone_error('invalid');
  end if;
  select * into c from public.phone_calls x where x.id = p_call_id and x.tenant_id = p_tenant_id;
  if not found then
    perform app.phone_error('reference');
  end if;
  if c.direction <> 'inbound' or coalesce(c.category, '') = 'do_not_call' or c.handled_at is not null or coalesce(c.simulated, false) then
    return jsonb_build_object('kept', false, 'why', 'not_eligible');
  end if;
  if app.lead_keys_blocked(p_tenant_id, p_keys, v_also)
     or exists (select 1 from public.contacts k where k.tenant_id = p_tenant_id and k.suppressed_at is not null and k.phone is not null and app.phone_norm(k.phone) = app.phone_norm(p_phone)) then
    return jsonb_build_object('kept', false, 'why', 'stopped');
  end if;
  if exists (select 1 from workspace.ignored_numbers n where n.tenant_id = p_tenant_id and (n.phone_hmac = p_keys ->> 'phone' or n.phone_hmac in (select jsonb_array_elements_text(coalesce(v_also -> 'phone', '[]'::jsonb))))) then
    return jsonb_build_object('kept', false, 'why', 'not_customer');
  end if;
  perform pg_advisory_xact_lock(hashtextextended('hung_up:' || p_tenant_id::text, 0));   -- two calls of one number at the same moment are still one entry
  if exists (select 1 from public.call_back_numbers n where n.call_id = p_call_id) then
    return jsonb_build_object('kept', true);   -- the same call told twice
  end if;
  if exists (select 1 from public.call_back_numbers n join public.phone_calls x on x.tenant_id = n.tenant_id and x.id = n.call_id
              where n.tenant_id = p_tenant_id and n.why is null and n.caller_phone = p_phone and n.cleared_at is null and x.handled_at is null and x.created_at >= now() - interval '7 days'
                and (x.end_reason = 'handover' or x.follow_up is not null or x.captured ? 'visit_at' or coalesce(x.captured ->> 'follow_up', '') in ('asked_to_be_called', 'question'))) then
    return jsonb_build_object('kept', false, 'why', 'already_waiting');   -- somebody already owes them a call, and Today says so
  end if;
  with gone as (
    delete from public.call_back_numbers n where n.tenant_id = p_tenant_id and n.why is not null and n.caller_phone = p_phone returning n.calls, n.created_at)
  select coalesce(sum(g.calls), 0) into v_calls from gone g where g.created_at > now() - interval '7 days';
  insert into public.call_back_numbers (call_id, tenant_id, caller_phone, why, seconds, calls) values (p_call_id, p_tenant_id, p_phone, p_why, least(greatest(coalesce(p_seconds, 0), 0), 86400), least(v_calls + 1, 999));
  return jsonb_build_object('kept', true);
end;
$$;
revoke all on function public.phone_hung_up_record(uuid, uuid, text, jsonb, jsonb, text, integer) from public, anon;
grant execute on function public.phone_hung_up_record(uuid, uuid, text, jsonb, jsonb, text, integer) to authenticated;

create function public.phone_hung_up_served(p_tenant_id uuid, p_phone text) returns jsonb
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
  if p_phone is null or p_phone !~ '^\+[0-9]{8,15}$' then
    perform app.phone_error('invalid');
  end if;
  delete from public.call_back_numbers n where n.tenant_id = p_tenant_id and n.why is not null and n.caller_phone = p_phone;
  get diagnostics v_n = row_count;
  return jsonb_build_object('closed', v_n);
end;
$$;
revoke all on function public.phone_hung_up_served(uuid, text) from public, anon;
grant execute on function public.phone_hung_up_served(uuid, text) to authenticated;

-- the screens: as before, and `why` (null for a to-do of the caller's own) with its shorter time
create or replace function public.call_back_numbers_for(p_tenant_id uuid, p_call_ids uuid[]) returns jsonb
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
  return coalesce((select jsonb_agg(jsonb_build_object('call_id', n.call_id, 'phone', n.caller_phone, 'on_do_not_call', n.on_do_not_call, 'expires_at', n.created_at + app.call_back_days(n.why))
                                    || case when n.why is null then '{}'::jsonb else jsonb_build_object('why', n.why) end)
                     from public.call_back_numbers n
                    where n.tenant_id = p_tenant_id and n.call_id = any (p_call_ids) and n.cleared_at is null and n.caller_phone is not null and n.created_at > now() - app.call_back_days(n.why)), '[]'::jsonb);
end;
$$;

-- the worker, hourly: 14 days, and 7 days for those who only hung up
create or replace function public.scheduler_purge_caller_numbers() returns jsonb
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
  delete from public.call_back_numbers n where n.created_at < now() - app.call_back_days(n.why);
  get diagnostics v_calls = row_count;
  delete from integrations.missed_calls where created_at < now() - interval '14 days';
  get diagnostics v_missed = row_count;
  return jsonb_build_object('call_back_numbers', v_calls, 'missed_calls', v_missed);
end;
$$;

-- Today: one row per number, for those who may see it. `ref` = why|seconds before the end|how many calls. A name only when the number is a contact's; a contact who said stop since then is not shown.
do $do$
declare
  v_marker constant text := E'    select ''visit_requested'', pc.id,';
  v_branch constant text := E'    select ''hung_up'', pc.id, coalesce(k.full_name, ''A caller''), null::text, ''followup_desk'',\n'
    || E'           n.why || ''|'' || coalesce(n.seconds, 0)::text || ''|'' || n.calls::text, null::bigint, coalesce(pc.ended_at, pc.created_at), ''phone_call'', pc.id\n'
    || E'      from public.call_back_numbers n\n'
    || E'      join public.phone_calls pc on pc.tenant_id = n.tenant_id and pc.id = n.call_id\n'
    || E'      left join lateral (select c.full_name, c.suppressed_at from public.contacts c where c.tenant_id = n.tenant_id and c.erased_at is null and c.archived_at is null and c.phone is not null\n'
    || E'                            and app.phone_norm(c.phone) = app.phone_norm(n.caller_phone) order by c.suppressed_at nulls last, c.created_at, c.id limit 1) k on true\n'
    || E'     where v_reader and n.tenant_id = p_tenant_id and n.why is not null and n.cleared_at is null and n.caller_phone ~ ''^\\+[0-9]{8,15}$'' and n.created_at > now() - app.call_back_days(n.why)\n'
    || E'       and pc.handled_at is null and k.suppressed_at is null\n'
    || E'    union all\n';
  v_def text;
begin
  select pg_get_functiondef(p.oid) into strict v_def from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'today_summary';
  if (length(v_def) - length(replace(v_def, v_marker, ''))) <> length(v_marker) or position('hung_up' in v_def) > 0 then
    raise exception 'Today does not read as this migration expects';
  end if;
  execute replace(v_def, v_marker, v_branch || v_marker);
end $do$;
