-- Google Calendar: the Owner may choose WHICH calendar the visits go to (connectors v2, 5 Dec 2026).
-- Until now the calendar was always the account's own ("primary"), enforced by a CHECK on both tables. This lets it be another calendar the account can write to (a "Stack19 visits" calendar,
-- a shared team calendar): its id looks like an e-mail address (abc123@group.calendar.google.com, or the address of a person's calendar). No new Google permission is needed: the
-- calendar.events and calendar.freebusy permissions already work on any calendar the person can reach, the id is typed by the Owner (Google Calendar, Settings of that calendar, "Integrate calendar").
--
--   1. both CHECKs accept 'primary' or a calendar id of that shape
--   2. public.google_calendar_choose(tenant, calendar_id, calendar_name): the Owner changes it. Busy blocks of the old calendar are dropped and read again from the new one; the old push channel is
--      returned so the API stops it at Google; events already written stay where they are (each event link keeps its own calendar_id, so a later move or cancel still reaches them); only NEW
--      visits go to the new calendar. Audited. Additive: with no call to the function nothing changes.

alter table integrations.google_calendar_links drop constraint if exists google_calendar_links_calendar_id_check;
alter table integrations.google_calendar_links add constraint google_calendar_links_calendar_id_check
  check (calendar_id = 'primary' or calendar_id ~ '^[A-Za-z0-9._%+-]{1,100}@[A-Za-z0-9.-]{3,200}$');
alter table integrations.google_event_links drop constraint if exists google_event_links_calendar_id_check;
alter table integrations.google_event_links add constraint google_event_links_calendar_id_check
  check (calendar_id = 'primary' or calendar_id ~ '^[A-Za-z0-9._%+-]{1,100}@[A-Za-z0-9.-]{3,200}$');

comment on column integrations.google_calendar_links.calendar_id is 'SAFE: ''primary'' or the id of a calendar the Owner chose (an address-shaped id). CLEAN-EXEMPT: check constraint';
comment on column integrations.google_calendar_links.calendar_name is 'SAFE: a display name of the calendar, typed by the Owner when choosing one.';
comment on column integrations.google_event_links.calendar_id is 'SAFE: the calendar this event was written to (it stays when the Owner later chooses another one). CLEAN-EXEMPT: check constraint';

create function public.google_calendar_choose(p_tenant_id uuid, p_calendar_id text, p_calendar_name text default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  l integrations.google_calendar_links;
  v_id text := btrim(coalesce(p_calendar_id, ''));
  v_name text := nullif(btrim(coalesce(p_calendar_name, '')), '');
  v_stop jsonb := null;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform app.gcal_error('deny');
  end if;
  if not (v_id = 'primary' or v_id ~ '^[A-Za-z0-9._%+-]{1,100}@[A-Za-z0-9.-]{3,200}$')
     or (v_name is not null and (char_length(v_name) > 200 or not app.text_is_clean(v_name))) then
    perform app.gcal_error('invalid');
  end if;
  select * into l from integrations.google_calendar_links x where x.tenant_id = p_tenant_id for update;
  if not found then
    perform app.gcal_error('not_connected');
  end if;
  if l.calendar_id = v_id then
    -- the same calendar: only its display name may change
    update integrations.google_calendar_links set calendar_name = v_name where tenant_id = p_tenant_id;
    return app.gcal_status_json(p_tenant_id) || jsonb_build_object('stop_channel', null);
  end if;
  -- the busy blocks belong to the old calendar; the push channel watches it: both are dropped and made again from the new one
  delete from public.calendar_busy where tenant_id = p_tenant_id;
  if l.channel_id is not null then
    v_stop := jsonb_build_object('channel_id', l.channel_id, 'channel_resource_id', l.channel_resource_id);
  end if;
  update integrations.google_calendar_links
     set calendar_id = v_id, calendar_name = v_name,
         channel_id = null, channel_resource_id = null, channel_expires_at = null, channel_next_at = null, busy_next_at = null,
         busy_requested_at = case when block_busy then now() else busy_requested_at end,
         last_error_code = null
   where tenant_id = p_tenant_id;
  perform app.write_audit_event(p_tenant_id, 'google_calendar.choose', 'google_calendar_link', l.id, jsonb_build_object('calendar', case when l.calendar_id = 'primary' then 'primary' else 'other' end),
                                jsonb_build_object('calendar', case when v_id = 'primary' then 'primary' else 'other' end), '{}'::jsonb);
  return app.gcal_status_json(p_tenant_id) || jsonb_build_object('stop_channel', v_stop);
end;
$$;

revoke all on function public.google_calendar_choose(uuid, text, text) from public, anon;
grant execute on function public.google_calendar_choose(uuid, text, text) to authenticated;
