-- A paid extra line made true at the phone company (23 Dec 2026; owner: shops may buy a second channel, "they might have 2 employees"). EXTRA_LINES stays off.
-- The VoiceLink adapter (app/extra_lines/channel.py) sets the shop's client to the channels it should hold, after reading the client back and comparing; it needs ONE number
-- from the database, the same in the API (the Owner's purchase) and in the worker (retry, give back), and how many calls the shop has right now (never below them).
--
-- public.extra_lines_channel_target(tenant) (the worker's scheduler account, or the shop's Owner): {target, live}
--   target = 1 (every shop's own channel, in the number's price) + its extra lines that hold or are getting a channel (not ended; channel pending or bought);
--   live   = the shop's calls going on now (app.phone_call_is_live: the same rule as the call limit);
--   numbers = the digits of the shop's VoiceLink numbers (the adapter raises only the client that really holds them; 23 Dec: our table and VoiceLink differed for the practice workspace).
-- The owner's price and rule (23 Dec 2026): an extra channel is Rs 199 a month (199 credits) from the shop's credits, and every shop has ONE channel included, whatever
-- the number of its numbers (all numbers of a shop share its client's channels):
--   ops.line_settings: price_paise 19900 (was 14900), included_per_number and included_per_new_number 1 (was 2 and 1);
--   app.included_lines(tenant): 1 for a shop with at least one number, else 0 (was the sum per number, 2 for the numbers attached before 26 Nov).
--   Number rent does not read either (pricing.settings.extra_number_paise), and no extra line exists yet (EXTRA_LINES is off), so no shop is charged differently today.
-- No table, no setting, no new error code.
-- Way back: drop function public.extra_lines_channel_target(uuid); update ops.line_settings set price_paise = 14900, included_per_number = 2, included_per_new_number = 1;
-- patch app.included_lines back (replace v_new with v_old, exactly once).

create function public.extra_lines_channel_target(p_tenant_id uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
  if auth.uid() is null or p_tenant_id is null or not (app.is_scheduler() or app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[])) then
    perform pricing.deny();
  end if;
  return jsonb_build_object(
    'target', 1 + (select count(*)::integer from pricing.extra_lines x where x.tenant_id = p_tenant_id and x.status <> 'ended' and x.channel_state in ('pending', 'bought')),
    'live', (select count(*)::integer from public.phone_calls c where c.tenant_id = p_tenant_id and app.phone_call_is_live(c)),
    'numbers', coalesce((select jsonb_agg(regexp_replace(n.number, '[^0-9]', '', 'g') order by n.created_at) from public.phone_numbers n where n.tenant_id = p_tenant_id and n.provider = 'voicelink'), '[]'::jsonb));
end;
$$;
comment on function public.extra_lines_channel_target(uuid) is 'How many channels the shop''s phone-company client should hold (1 + its extra lines that hold or are getting one) and how many calls it has now. Worker or Owner.';
revoke all on function public.extra_lines_channel_target(uuid) from public, anon, service_role;
grant execute on function public.extra_lines_channel_target(uuid) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ the price and one included channel per shop
update ops.line_settings set price_paise = 19900, included_per_number = 1, included_per_new_number = 1, updated_at = now() where only_row;

do $patch$
declare
  v_def text := pg_get_functiondef('app.included_lines(uuid)'::regprocedure);
  v_old constant text := $q$select coalesce(sum(coalesce(n.included_lines, (select s.included_per_number from ops.line_settings s))), 0)::integer from public.phone_numbers n where n.tenant_id = p_tenant$q$;
  v_new constant text := $q$select case when exists (select 1 from public.phone_numbers n where n.tenant_id = p_tenant) then 1 else 0 end   -- 998780: one channel per shop, its numbers share it$q$;
begin
  if position('998780' in v_def) > 0 then
    raise exception 'extra channel: app.included_lines already counts one per shop';
  end if;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'extra channel: app.included_lines is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;
