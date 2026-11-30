-- A follow-up that was promised is on Today (1 Dec 2026). Until now an incoming call became a to-do only when the caller asked for a person or gave a visit time: "call me back" and "we will ask and tell you" left only the call in the history.
-- The call now carries `captured.follow_up` (set by the API: asked_to_be_called | question); Today shows it until the call is marked handled.
do $do$
declare
  v_marker constant text := E'    select ''visit_requested'', pc.id,';
  v_branch constant text := E'    select ''follow_up_owed'', pc.id, coalesce(k.full_name, ''A caller''), null::text, ''followup_desk'',\n'
    || E'           (pc.captured ->> ''follow_up'') || ''|'' || coalesce(to_char(pc.callback_at at time zone ''utc'', ''YYYY-MM-DD"T"HH24:MI:SS"+00:00"''), ''''), null::bigint, coalesce(pc.ended_at, pc.created_at), ''phone_call'', pc.id\n'
    || E'      from public.phone_calls pc\n'
    || E'      left join public.contacts k on k.tenant_id = pc.tenant_id and k.id = pc.contact_id\n'
    || E'     where v_reader and pc.tenant_id = p_tenant_id and pc.captured ->> ''follow_up'' in (''asked_to_be_called'', ''question'') and pc.handled_at is null and pc.direction = ''inbound'' and not coalesce(pc.simulated, false)\n'
    || E'       and coalesce(pc.end_reason, '''') <> ''handover'' and not pc.captured ? ''visit_at'' and coalesce(pc.category, '''') <> ''do_not_call'' and pc.created_at >= now() - interval ''7 days''\n'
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
  v_new_where constant text := $q$and (c.end_reason = 'handover' or (c.captured ? 'visit_at' and coalesce(c.end_reason, '') <> 'handover') or (c.captured ->> 'follow_up' in ('asked_to_be_called', 'question') and c.direction = 'inbound' and not coalesce(c.simulated, false)))$q$;
  v_def text;
begin
  select pg_get_functiondef(p.oid) into strict v_def from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'ai_team_day_core';
  if position(v_label in v_def) = 0 or position(v_where in v_def) = 0 then
    raise exception 'the team''s day does not read as expected';
  end if;
  execute replace(replace(v_def, v_label, v_new_label), v_where, v_new_where);
end $do$;
