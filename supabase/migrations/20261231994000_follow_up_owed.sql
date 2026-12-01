-- A follow-up that was promised is on Today (1 Dec 2026). Until now an incoming call became a to-do only when the caller asked for a person or gave a visit time: "call me back" and "we will ask and tell you" left only the call in the history.
-- The call now carries `captured.follow_up` (set by the API when the call ends: asked_to_be_called | question) and `follow_up` (written DURING the call, before the assistant is allowed to say that somebody will find out or call back:
-- a promise that could not be written down is not spoken). Today shows either until the call is marked handled.
alter table public.phone_calls add column follow_up text check (follow_up is null or follow_up in ('asked_to_be_called', 'question'));
comment on column public.phone_calls.follow_up is 'SAFE: a closed word: a follow-up promised during the call. CLEAN-EXEMPT: closed CHECK list';

create function public.phone_follow_up_record(p_tenant_id uuid, p_call_id uuid, p_why text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
begin
  if not app.phone_may_write(p_tenant_id) then
    perform app.phone_error('deny');
  end if;
  if p_why is null or p_why not in ('asked_to_be_called', 'question') then
    perform app.phone_error('invalid');
  end if;
  update public.phone_calls c set follow_up = coalesce(c.follow_up, p_why)
   where c.tenant_id = p_tenant_id and c.id = p_call_id and not coalesce(c.simulated, false) and c.ended_at is null;
  return jsonb_build_object('recorded', found);
end $$;
revoke all on function public.phone_follow_up_record(uuid, uuid, text) from public, anon;
grant execute on function public.phone_follow_up_record(uuid, uuid, text) to authenticated;
do $do$
declare
  v_marker constant text := E'    select ''visit_requested'', pc.id,';
  v_branch constant text := E'    select ''follow_up_owed'', pc.id, coalesce(k.full_name, ''A caller''), null::text, ''followup_desk'',\n'
    || E'           coalesce(pc.captured ->> ''follow_up'', pc.follow_up) || ''|'' || coalesce(to_char(pc.callback_at at time zone ''utc'', ''YYYY-MM-DD"T"HH24:MI:SS"+00:00"''), ''''), null::bigint, coalesce(pc.ended_at, pc.created_at), ''phone_call'', pc.id\n'
    || E'      from public.phone_calls pc\n'
    || E'      left join public.contacts k on k.tenant_id = pc.tenant_id and k.id = pc.contact_id\n'
    || E'     where v_reader and pc.tenant_id = p_tenant_id and (pc.follow_up is not null or (pc.direction = ''inbound'' and pc.captured ->> ''follow_up'' in (''asked_to_be_called'', ''question''))) and pc.handled_at is null and not coalesce(pc.simulated, false)\n'
    || E'       and coalesce(pc.end_reason, '''') <> ''handover'' and not coalesce(pc.captured ? ''visit_at'', false) and coalesce(pc.category, '''') <> ''do_not_call'' and pc.created_at >= now() - interval ''7 days''\n'
    || E'    union all\n';
  v_def text;
begin
  select pg_get_functiondef(p.oid) into strict v_def from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'today_summary';
  if (length(v_def) - length(replace(v_def, v_marker, ''))) <> length(v_marker) then
    raise exception 'Today does not read as expected';
  end if;
  execute replace(v_def, v_marker, v_branch || v_marker);
end $do$;

-- the same rows in the AI team's day
do $do$
declare
  v_label constant text := $q$case when c.end_reason = 'handover' then ' · asked for a person' else ' · asked for a visit' end$q$;
  v_new_label constant text := $q$case when c.end_reason = 'handover' then ' · asked for a person' when c.captured ? 'visit_at' then ' · asked for a visit' else ' · follow-up owed' end$q$;
  v_where constant text := $q$and (c.end_reason = 'handover' or (c.captured ? 'visit_at' and coalesce(c.end_reason, '') <> 'handover'))$q$;
  v_new_where constant text := $q$and (c.end_reason = 'handover' or (c.captured ? 'visit_at' and coalesce(c.end_reason, '') <> 'handover') or ((c.follow_up is not null or (c.direction = 'inbound' and c.captured ->> 'follow_up' in ('asked_to_be_called', 'question'))) and not coalesce(c.simulated, false)))$q$;
  v_def text;
begin
  select pg_get_functiondef(p.oid) into strict v_def from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'ai_team_day_core';
  if position(v_label in v_def) = 0 or position(v_where in v_def) = 0 then
    raise exception 'the team''s day does not read as expected';
  end if;
  execute replace(replace(v_def, v_label, v_new_label), v_where, v_new_where);
end $do$;

-- a call also learns the business type's code: who the assistant says will follow up starts from it (a clinic or a school: the team; a shop: the owner)
create or replace function public.call_sound_for_call(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return app.call_voice_json(p_tenant_id)
    || coalesce((select jsonb_build_object('speed', s.speed, 'style', s.style) from public.assistant_settings s where s.tenant_id = p_tenant_id), '{}'::jsonb)
    || coalesce((select jsonb_build_object('pack_id', w.pack_code) from packs.workspace_pack w where w.tenant_id = p_tenant_id), '{}'::jsonb);
end;
$$;

