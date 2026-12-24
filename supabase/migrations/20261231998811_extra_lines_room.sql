-- Never sell more extra lines than the phone server can carry (24 Dec 2026; owner: a shop starts with one call at a time and may have up to 10 in all). EXTRA_LINES stays off.
--
--   ops.line_settings.default_cap = 10: the most lines of a shop, included and extra together (was 20). A shop's own limit set by staff (ops.line_caps.max_lines) still goes first.
--   ops.line_settings.sold_max: how many extra lines may be sold to ALL shops together. The API keeps it true (TELEPHONY_MAX_CONCURRENT minus EXTRA_LINES_RESERVE, never below 0) with
--     its own server account before each purchase; an Owner can neither set it nor pass a number. null (no API has said it yet) = nothing is sold.
--   public.extra_line_buy: before anything is charged it takes ONE lock for all shops, counts the extra lines sold to all shops and refuses with SM959 (server_full) when one more
--     would pass sold_max. Two shops buying in the same second: the second waits for the first and then counts its line. Only this function takes that lock, always after the shop's
--     own lock, so the two can't wait for each other. The included lines are NOT counted; a paused line is (it comes back by itself when it is paid). A renewal is never refused.
--   public.extra_lines_room(max, warn, refused): the API's server account (the billing account) or the worker: stores the number, gives the count (and how many
--     channels our own pool ordered today and this month, so a refused press names a time only when an order is still possible), and tells the team once
--     (admin.alerts, kind extra_channel; counts only, no shop) when `warn` lines are sold or a purchase was refused for want of room.
--   public.extra_lines_get: last_not_added = in the last day a line of the shop got no channel and was refunded (not a cancel by the Owner), and nothing was bought since: the screen says the money came
--     back. Also a paused line that was paid again, and one of two lines bought together.
-- Way back: patch public.extra_lines_get back (remove 'last_not_added'); patch public.extra_line_buy back (remove the 998811 block); drop function public.extra_lines_room(integer, integer, boolean); drop function app.extra_lines_sold();
-- alter table ops.line_settings drop column sold_max, alter column default_cap set default 20; update ops.line_settings set default_cap = 20 where only_row.

alter table ops.line_settings add column sold_max integer check (sold_max is null or sold_max between 0 and 1000);
comment on column ops.line_settings.sold_max is 'Platform data: the most extra lines sold to all shops together (written by the API from its own settings; null = none may be sold).';
alter table ops.line_settings alter column default_cap set default 10;
update ops.line_settings set default_cap = 10, updated_at = now() where only_row;

create function app.extra_lines_sold() returns integer language sql stable set search_path = '' as
$$ select count(*)::integer from pricing.extra_lines x where x.status <> 'ended' and x.channel_state <> 'failed' $$;
comment on function app.extra_lines_sold() is 'The extra lines sold to all shops together: paid ones, also those being added and the paused ones. Included lines are no rows and not counted.';
revoke all on function app.extra_lines_sold() from public, anon, authenticated, service_role;

do $patch$
declare
  v_def text := pg_get_functiondef('public.extra_line_buy(uuid,text)'::regprocedure);
  v_old constant text := $q$  v_exempt := exists (select 1 from public.tenants t where t.id = p_tenant_id and t.billing_exempt);$q$;
  v_new constant text := $q$  perform pg_advisory_xact_lock(hashtextextended('extra_lines:room', 0));   -- 998811: one purchase at a time over all shops, so two can't take the last place
  if app.extra_lines_sold() + 1 > coalesce((select s.sold_max from ops.line_settings s), 0) then
    raise exception 'no room for another line' using errcode = 'SM959';   -- before any charge
  end if;
  v_exempt := exists (select 1 from public.tenants t where t.id = p_tenant_id and t.billing_exempt);$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 or position('998811' in v_def) > 0 then
    raise exception 'extra lines room: extra_line_buy is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

do $patch$
declare
  v_def text := pg_get_functiondef('public.extra_lines_get(uuid)'::regprocedure);
  v_old constant text := $q$'numbers', v_numbers, $q$;
  v_new constant text := $q$'numbers', v_numbers,
    'last_not_added', exists (select 1 from pricing.extra_lines x where x.tenant_id = p_tenant_id and x.status = 'ended' and x.channel_state = 'failed' and not x.cancel_at_period_end   -- 998811
                                 and x.ended_at > now() - interval '1 day' and not exists (select 1 from pricing.extra_lines y where y.tenant_id = p_tenant_id and y.started_at > x.ended_at)), $q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 or position('998811' in v_def) > 0 then
    raise exception 'extra lines room: extra_lines_get is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

create function public.extra_lines_room(p_max integer, p_warn integer, p_refused boolean default false) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  v_sold integer;
  v_word text;
  v_told integer := 0;
begin
  if auth.uid() is null or not (app.is_scheduler() or app.is_billing_webhook()) then
    perform pricing.deny();
  end if;
  if p_max is null or p_max not between 0 and 1000 or p_warn is null or p_warn not between 1 and 1000 or p_refused is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  update ops.line_settings s set sold_max = p_max, updated_at = now() where s.only_row and s.sold_max is distinct from p_max;
  v_sold := app.extra_lines_sold();
  v_word := case when p_refused then 'full' when v_sold >= p_warn then 'near' end;
  if v_word is not null and not exists (select 1 from admin.alerts a where a.kind = 'extra_channel' and a.key like 'xlines:' || v_word || ':%' and a.acknowledged_at is null) then
    insert into admin.alerts (key, kind, severity, title, detail)
    values ('xlines:' || v_word || ':' || to_char(app.agent_utc_today(), 'YYYYMMDD'), 'extra_channel', case when p_refused then 'over' else 'warn' end,
            case when p_refused then 'An extra line could not be sold: no room' else 'Many extra lines are sold' end,
            v_sold || ' extra lines are sold to all shops together; the most is ' || p_max || '. ' ||
            case when p_refused then 'A purchase was refused and nothing was charged. ' else '' end || 'More room needs a higher call limit on the phone server.')
    on conflict (key) do nothing;
    get diagnostics v_told = row_count;
  end if;
  return jsonb_build_object('sold', v_sold, 'max', p_max, 'told', v_told > 0,
    'orders_today', (select count(*) from ops.channel_buys b where b.bought_at >= date_trunc('day', now())),   -- as scheduler_channel_buy_stats counts them (998370)
    'channels_month', (select coalesce(sum(b.channels), 0) from ops.channel_buys b where b.bought_at >= date_trunc('month', now())));
end $$;
comment on function public.extra_lines_room(integer, integer, boolean) is 'The API''s server account or the worker: keeps the most extra lines that may be sold, gives how many are sold, tells the team once when many are sold or one was refused (counts only).';
revoke all on function public.extra_lines_room(integer, integer, boolean) from public, anon, service_role;
grant execute on function public.extra_lines_room(integer, integer, boolean) to authenticated;
