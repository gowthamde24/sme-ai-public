-- Developer LIVE keys, part 2 (5 Dec 2026): the processing log (12 months) and the purge of the refusal counters.
-- The log records what a live key DID, never the lead's data: the time, the key, the action, the purpose, the result of the gates, the consent text version and a hash of the number. It is kept 12 months from each entry, even after an erasure request (decision 8: the minimal processing log).
-- Additive. Written only through developer_live_log_add (the program door's account).

create table integrations.developer_live_log (
  id               uuid primary key default gen_random_uuid(),
  tenant_id        uuid not null references public.tenants (id),
  key_id           uuid not null references public.developer_api_keys (id),
  at               timestamptz not null default now(),
  action           text not null check (action in ('lead_received', 'lead_refused', 'lead_not_callable', 'lead_read', 'calls_read', 'usage_read', 'activity_read')),
  purpose          text not null check (purpose in ('enquiry_follow_up', 'read_back', 'account')),
  gate_result      text not null check (gate_result ~ '^[a-z_]{1,40}$'),
  consent_version  text check (consent_version is null or consent_version ~ '^[A-Za-z0-9._-]{1,40}$'),
  number_hash      text check (number_hash is null or number_hash ~ '^[0-9a-f]{64}$')
);
comment on table integrations.developer_live_log is 'The processing log of live developer keys: one row per action (time, key, action, purpose, the gates'' result, the consent text version, a keyed hash of the number). Never a name, number, e-mail or text. Kept 12 months; a client cannot read it.';
comment on column integrations.developer_live_log.id is 'SAFE: row id. CLEAN-EXEMPT: uuid';
comment on column integrations.developer_live_log.tenant_id is 'SAFE: the workspace. CLEAN-EXEMPT: uuid';
comment on column integrations.developer_live_log.key_id is 'SAFE: the key. CLEAN-EXEMPT: uuid';
comment on column integrations.developer_live_log.at is 'SAFE: when. CLEAN-EXEMPT: timestamp';
comment on column integrations.developer_live_log.action is 'SAFE: closed list. CLEAN-EXEMPT: closed CHECK list';
comment on column integrations.developer_live_log.purpose is 'SAFE: closed list. CLEAN-EXEMPT: closed CHECK list';
comment on column integrations.developer_live_log.gate_result is 'SAFE: a closed word such as ok, consent_required, outside_hours, no_enquiry. CLEAN-EXEMPT: strict anchored pattern';
comment on column integrations.developer_live_log.consent_version is 'SAFE: the version id of the consent text shown to the person. CLEAN-EXEMPT: strict anchored pattern';
comment on column integrations.developer_live_log.number_hash is 'SAFE: a keyed SHA-256 of the number, never the number. CLEAN-EXEMPT: strict anchored pattern';
alter table integrations.developer_live_log enable row level security;
alter table integrations.developer_live_log force row level security;
revoke all on integrations.developer_live_log from public, anon, authenticated, service_role;
create index developer_live_log_tenant on integrations.developer_live_log (tenant_id, at desc);

-- written by the program door after it has checked the key (never by a person)
create function public.developer_live_log_add(p_key_hash text, p_action text, p_purpose text, p_gate_result text, p_consent_version text, p_number_hash text) returns boolean
language plpgsql
security definer
set search_path = ''
as $$
declare
  k public.developer_api_keys;
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  select * into k from public.developer_api_keys x where x.key_hash = p_key_hash and x.revoked_at is null and x.mode = 'live';
  if k.id is null then
    return false;
  end if;
  insert into integrations.developer_live_log (tenant_id, key_id, action, purpose, gate_result, consent_version, number_hash) values (k.tenant_id, k.id, p_action, p_purpose, p_gate_result, p_consent_version, p_number_hash);
  return true;
exception when check_violation or invalid_text_representation then
  return false;
end;
$$;
revoke all on function public.developer_live_log_add(text, text, text, text, text, text) from public, anon;
grant execute on function public.developer_live_log_add(text, text, text, text, text, text) to authenticated;

-- the clean-up the worker calls once an hour: the processing log after 12 months, the refusal counters after 40 days
create function public.scheduler_developer_live_purge() returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_log integer;
  v_ref integer;
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  delete from integrations.developer_live_log where at < now() - interval '12 months';
  get diagnostics v_log = row_count;
  delete from integrations.developer_live_refusals where minute < now() - interval '40 days';
  get diagnostics v_ref = row_count;
  return jsonb_build_object('live_log', v_log, 'refusals', v_ref);
end;
$$;
revoke all on function public.scheduler_developer_live_purge() from public, anon;
grant execute on function public.scheduler_developer_live_purge() to authenticated;
