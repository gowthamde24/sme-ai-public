-- An extra channel made true at VoiceLink (23 Dec 2026; owner: shops may buy a second channel, "they might have 2 employees"). EXTRA_LINES stays off.
--
-- The owner's price and rule: an extra channel is Rs 199 a month (199 credits) from the shop's credits, and every shop has ONE channel included, whatever the number of its
-- numbers (all numbers of a shop share its VoiceLink client's channels).
--   ops.line_settings: price_paise 19900 (was 14900), included_per_number and included_per_new_number 1 (was 2 and 1);
--   app.included_lines(tenant): 1 for a shop with at least one number, else 0 (was the sum per number). Number rent does not read either, and no extra line exists yet.
--
-- ONE writer, ONE number to reach (planner's design after the second review of #1736, 23 Dec):
--   The API never writes to VoiceLink. It checks (the shop's verified client holds its numbers and only them, a free channel in our pool), charges, and the line starts
--   'checking' (paid, not counted for calls). Only the worker writes, in ONE pass at a time (ops.extra_channel_slots 'pass', renewed before each write).
--   Per client the database keeps `channel_base` (the client's channels before our first change, saved BEFORE the first write). Wanted = base + the shop's lines that are
--   checking or working (active, grace). Each pass reads the client, records what it saw (extra_channel_observe), and writes only when the count differs from wanted (never
--   below the shop's calls going on when lowering). A lost answer, a crash, a late change, a failed put-back and two purchases all come right in a later pass, up AND down.
--   observe settles the lines: a checking line becomes working when a read shows wanted reached (oldest first; its month starts then); after 15 minutes without that it is
--   refunded once and no longer counts; an ended line's channel is 'released' once a read shows the client down. A clear refusal of a raise refunds the NEWEST checking lines
--   at once (extra_channel_refuse_newest). A cancel while checking refunds at once (extra_line_cancel).
--   A hand change (a count that is neither the last seen, the last tried nor wanted) stops writing for that client (channel_hold 'hand_change') and tells the team; only
--   app.operator_extra_channel_rebase(tenant, reason) (audited, refused while a line is checking) takes the current count as the new base. A client that holds another
--   shop's number, or none of ours, is held too ('client_mismatch'), checked before base is saved and before every write.
--   The team is told through admin.alerts kind 'extra_channel', one key per client and word (public.ops_extra_channel_report); ordinary refusals send nothing.
--   The daily comparison takes the 'daily' slot once a day and reports too few AND too many.
--
-- pricing.extra_lines: channel_state gains 'checking' (+ checking_since). telephony.business_clients: channel_base, channel_seen, channel_prev, channel_tried (last few), channel_odd, channel_short_since, channel_over_since, channel_seen_at, channel_hold.
-- ops.extra_channel_slots: two rows ('pass', 'daily'). admin.alerts: kind 'extra_channel'. No setting, no new error code.
--
-- Way back (only while no line is 'checking'; first delete the admin.alerts rows of kind 'extra_channel'): drop the functions below; patch extra_line_buy, extra_line_cancel,
-- extra_line_channel_result, extra_lines_renew and app.included_lines back (v_new -> v_old, exactly once);
-- drop table ops.extra_channel_slots; alter table telephony.business_clients drop the nine channel_ columns (channel_base, channel_seen, channel_prev, channel_tried, channel_odd, channel_short_since,
-- channel_over_since, channel_seen_at, channel_hold); alter table pricing.extra_lines drop column checking_since and put
-- the channel_state check back without 'checking'; put the alerts kind check back without 'extra_channel'; update ops.line_settings set price_paise = 14900,
-- included_per_number = 2, included_per_new_number = 1.

-- ------------------------------------------------------------------------------------------------------------------------------ the price and one included channel per shop
update ops.line_settings set price_paise = 19900, included_per_number = 1, included_per_new_number = 1, updated_at = now() where only_row;

create function pg_temp.patch_998780(p_fn regprocedure, p_old text, p_new text) returns void language plpgsql as $$
declare
  v_def text := pg_get_functiondef(p_fn);
begin
  if (length(v_def) - length(replace(v_def, p_old, ''))) / length(p_old) <> 1 or position(p_new in v_def) > 0 then   -- the old text exactly once, the new one not yet
    raise exception 'extra channel: % is not the function this migration expects', p_fn;
  end if;
  execute replace(v_def, p_old, p_new);
end $$;

select pg_temp.patch_998780('app.included_lines(uuid)'::regprocedure,
  $q$select coalesce(sum(coalesce(n.included_lines, (select s.included_per_number from ops.line_settings s))), 0)::integer from public.phone_numbers n where n.tenant_id = p_tenant$q$,
  $q$select case when exists (select 1 from public.phone_numbers n where n.tenant_id = p_tenant) then 1 else 0 end   -- 998780: one channel per shop, its numbers share it$q$);

-- ------------------------------------------------------------------------------------------------------------------------------ the tables
alter table pricing.extra_lines drop constraint extra_lines_channel_state_check;
alter table pricing.extra_lines add constraint extra_lines_channel_state_check check (channel_state in ('pending', 'checking', 'bought', 'failed', 'released'));
alter table pricing.extra_lines add column checking_since timestamptz;
comment on column pricing.extra_lines.checking_since is 'Since when the line waits for VoiceLink to show its channel (the worker confirms it, or refunds it after 15 minutes).';

alter table telephony.business_clients
  add column channel_base integer check (channel_base is null or channel_base between 0 and 1000),
  add column channel_seen integer check (channel_seen is null or channel_seen between 0 and 1000),
  add column channel_tried integer[] check (channel_tried is null or cardinality(channel_tried) <= 5),
  add column channel_odd integer check (channel_odd is null or channel_odd between 0 and 1000),
  add column channel_prev integer check (channel_prev is null or channel_prev between 0 and 1000),
  add column channel_short_since timestamptz,
  add column channel_over_since timestamptz,
  add column channel_seen_at timestamptz,
  add column channel_hold text check (channel_hold is null or channel_hold in ('hand_change', 'client_mismatch'));
comment on column telephony.business_clients.channel_base is 'The client''s channels before our first change (saved before the first write): wanted = base + the shop''s checking and working lines.';
comment on column telephony.business_clients.channel_seen is 'The client''s channel count as the worker last read it (or wrote and read back).';
comment on column telephony.business_clients.channel_tried is 'The last few counts the worker tried to write, newest first (so a lost answer is not taken for a change by hand).';
comment on column telephony.business_clients.channel_prev is 'The count the client held before the last change the worker saw (for the team and a way back).';
comment on column telephony.business_clients.channel_short_since is 'Since when the client holds fewer channels than the shop''s working lines need (an alert after one hour).';
comment on column telephony.business_clients.channel_over_since is 'Since when the client holds more channels than wanted and more than the calls going on need (a lowering that never works: an alert after one hour).';
comment on column telephony.business_clients.channel_odd is 'An unexpected count seen once: only the same count on the next read is taken for a change by hand.';
comment on column telephony.business_clients.channel_seen_at is 'When the worker last read the client.';
comment on column telephony.business_clients.channel_hold is 'SAFE: a closed word (hand_change | client_mismatch): the worker writes nothing to this client until it is cleared. CLEAN-EXEMPT: closed CHECK list';

create table ops.extra_channel_slots (
  name    text primary key check (name in ('pass', 'daily')),
  holder  uuid,
  until   timestamptz,
  done_at timestamptz
);
comment on table ops.extra_channel_slots is 'One worker pass at a time over the extra channels (''pass''), and the daily comparison with VoiceLink (''daily''). No business data.';
comment on column ops.extra_channel_slots.name is 'SAFE: a closed word (pass | daily). CLEAN-EXEMPT: closed CHECK list';
alter table ops.extra_channel_slots enable row level security;
alter table ops.extra_channel_slots force row level security;
revoke all on ops.extra_channel_slots from public, anon, authenticated, service_role;
insert into ops.extra_channel_slots (name) values ('pass'), ('daily');

do $kind$
declare
  v_def text := (select pg_get_constraintdef(c.oid) from pg_constraint c where c.conrelid = 'admin.alerts'::regclass and c.conname = 'alerts_kind_check');
begin
  if v_def is null or position('ARRAY[' in v_def) = 0 or position('extra_channel' in v_def) > 0 then
    raise exception 'extra channel: the alerts kind check is not what this migration expects';
  end if;
  execute 'alter table admin.alerts drop constraint alerts_kind_check';
  execute 'alter table admin.alerts add constraint alerts_kind_check ' || replace(v_def, 'ARRAY[', 'ARRAY[''extra_channel''::text, ');
end
$kind$;

-- one refund per paid month of a line: the first month's key is the old one (xline:<id>); a month paid on resuming a paused line carries its resume mark (channel_ref)
create function app.extra_line_refund(r pricing.extra_lines) returns void language plpgsql set search_path = '' as
$$
begin
  if r.price_paise > 0 and not exists (select 1 from public.tenants t where t.id = r.tenant_id and t.billing_exempt) then
    perform pricing.credit(r.tenant_id, 'refund', 'xline:' || r.id::text || coalesce(':' || r.channel_ref, ''), r.price_paise);
  end if;
end $$;
revoke all on function app.extra_line_refund(pricing.extra_lines) from public, anon, authenticated, service_role;

-- ------------------------------------------------------------------------------------------------------------------------------ what the client should hold
create function app.extra_channel_lines(p_tenant uuid) returns integer language sql stable set search_path = '' as
$$ select count(*)::integer from pricing.extra_lines x where x.tenant_id = p_tenant and x.channel_state in ('checking', 'bought') and x.status in ('active', 'grace') $$;
revoke all on function app.extra_channel_lines(uuid) from public, anon, authenticated, service_role;

create function app.extra_channel_state(p_tenant uuid) returns jsonb language sql stable set search_path = '' as
$$
  select jsonb_build_object(
    'tenant_id', p_tenant,
    'client_id', b.client_id,
    'base', b.channel_base,
    'seen', b.channel_seen,
    'tried', b.channel_tried,
    'hold', b.channel_hold,
    'prev', b.channel_prev,
    'short_minutes', case when b.channel_short_since is null then null else floor(extract(epoch from now() - b.channel_short_since) / 60)::integer end,
    'over_minutes', case when b.channel_over_since is null then null else floor(extract(epoch from now() - b.channel_over_since) / 60)::integer end,
    'wanted', case when b.channel_base is null then null else b.channel_base + app.extra_channel_lines(p_tenant) end,
    'lines', app.extra_channel_lines(p_tenant),
    'checking', (select count(*)::integer from pricing.extra_lines x where x.tenant_id = p_tenant and x.channel_state = 'checking'),
    'live', (select count(*)::integer from public.phone_calls c where c.tenant_id = p_tenant and app.phone_call_is_live(c)),
    'numbers', coalesce((select jsonb_agg(regexp_replace(n.number, '[^0-9]', '', 'g') order by n.created_at) from public.phone_numbers n where n.tenant_id = p_tenant and n.provider = 'voicelink'), '[]'::jsonb))
  from telephony.business_clients b where b.tenant_id = p_tenant and b.state = 'verified'
$$;
revoke all on function app.extra_channel_state(uuid) from public, anon, authenticated, service_role;

-- the API's check before a charge (the billing account) and the worker
create function public.extra_lines_channel_target(p_tenant_id uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
  if auth.uid() is null or p_tenant_id is null or not (app.is_scheduler() or app.is_billing_webhook()) then
    perform pricing.deny();
  end if;
  return coalesce(app.extra_channel_state(p_tenant_id), jsonb_build_object('tenant_id', p_tenant_id, 'client_id', null));
end $$;
comment on function public.extra_lines_channel_target(uuid) is 'The shop''s verified VoiceLink client, its numbers, base, last seen and wanted channels and its calls now (client_id null: no verified client). Worker or billing account.';
revoke all on function public.extra_lines_channel_target(uuid) from public, anon, service_role;
grant execute on function public.extra_lines_channel_target(uuid) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ the purchase starts 'checking'; a cancel while checking refunds
select pg_temp.patch_998780('public.extra_line_buy(uuid,text)'::regprocedure, 'paid_until, buy_key, created_by)', 'paid_until, buy_key, created_by, channel_state, checking_since)   -- 998780: checking until VoiceLink shows it');
select pg_temp.patch_998780('public.extra_line_buy(uuid,text)'::regprocedure, 'p_key, auth.uid())', 'p_key, auth.uid(), ''checking'', now())');
select pg_temp.patch_998780('public.extra_line_cancel(uuid,uuid,boolean)'::regprocedure, 'if p_cancel and r.status = ''paused'' then',
$q$if p_cancel and r.channel_state = 'checking' then   -- 998780: not set up yet: it ends now and the first month goes back whole
    update pricing.extra_lines set status = 'ended', channel_state = 'failed', ended_at = now(), cancel_at_period_end = true, checking_since = null, updated_at = now() where id = r.id returning * into r;
    perform app.extra_line_refund(r);
  elsif p_cancel and r.status = 'paused' then$q$);

-- a paused line that is paid again resumes through 'checking' (its channel was given back while paused), never straight to working
select pg_temp.patch_998780('public.extra_lines_renew(integer)'::regprocedure,
  $q$update pricing.extra_lines set status = 'active', paid_until = v_next, grace_until = null, paused_at = null, updated_at = now() where id = r.id;$q$,
  $q$update pricing.extra_lines set status = 'active', paid_until = v_next, grace_until = null, paused_at = null, updated_at = now(),   -- 998780: a paused line resumes through checking
             channel_state = case when r.status = 'paused' then 'checking' else channel_state end,
             checking_since = case when r.status = 'paused' then now() else checking_since end,
             channel_ref = case when r.status = 'paused' then 'resume-' || to_char(now(), 'YYYYMMDDHH24MISS') else channel_ref end where id = r.id;$q$);

-- the server's own report (kept for the billing account and tests): it settles a 'checking' line too
select pg_temp.patch_998780('public.extra_line_channel_result(uuid,boolean,text)'::regprocedure, $q$if r.channel_state <> 'pending' then$q$,
  $q$if r.channel_state not in ('pending', 'checking') then   -- 998780: a checking line is settled too$q$);

-- a repeated press (the same key) is answered with the line it already made, BEFORE any check: a lost answer never charges twice
create function public.extra_line_by_key(p_tenant_id uuid, p_key text) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare
  r pricing.extra_lines;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform pricing.deny();
  end if;
  if p_key is null or p_key !~ '^[A-Za-z0-9_-]{8,64}$' then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  select * into r from pricing.extra_lines x where x.tenant_id = p_tenant_id and x.buy_key = p_key;
  return case when found then app.extra_line_json(r, true) else null end;
end $$;
comment on function public.extra_line_by_key(uuid, text) is 'The line a press with this key already made (or null), so a repeated press is never checked or charged again. The shop''s Owner.';
revoke all on function public.extra_line_by_key(uuid, text) from public, anon, service_role;
grant execute on function public.extra_line_by_key(uuid, text) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ the worker: one pass at a time
create function public.extra_channel_slot_take(p_name text, p_holder uuid, p_seconds integer) returns boolean
language plpgsql security definer set search_path = '' as $$
declare
  v_got boolean;
begin
  if not app.is_scheduler() then
    perform pricing.deny();
  end if;
  if p_name is null or p_holder is null or p_seconds is null or p_seconds not between 30 and 900 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  update ops.extra_channel_slots s set holder = p_holder, until = now() + make_interval(secs => p_seconds)
   where s.name = p_name and (s.holder is null or s.holder = p_holder or s.until <= now())
     and (p_name <> 'daily' or s.holder = p_holder or s.done_at is null or s.done_at <= now() - interval '1 day')
  returning true into v_got;
  return coalesce(v_got, false);
end $$;
comment on function public.extra_channel_slot_take(text, uuid, integer) is 'Takes (or renews) the worker''s slot for the extra channels: one pass at a time; the daily comparison once a day. Scheduler only.';
revoke all on function public.extra_channel_slot_take(text, uuid, integer) from public, anon, service_role;
grant execute on function public.extra_channel_slot_take(text, uuid, integer) to authenticated;

create function public.extra_channel_slot_done(p_name text, p_holder uuid) returns void
language plpgsql security definer set search_path = '' as $$
begin
  if not app.is_scheduler() then
    perform pricing.deny();
  end if;
  update ops.extra_channel_slots s set holder = null, until = null, done_at = now() where s.name = p_name and s.holder = p_holder;
end $$;
comment on function public.extra_channel_slot_done(text, uuid) is 'Frees the worker''s slot (only its holder) and notes when the pass ended. Scheduler only.';
revoke all on function public.extra_channel_slot_done(text, uuid) from public, anon, service_role;
grant execute on function public.extra_channel_slot_done(text, uuid) to authenticated;

create function public.extra_channel_clients() returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
  if not app.is_scheduler() then
    perform pricing.deny();
  end if;
  return coalesce((select jsonb_agg(app.extra_channel_state(b.tenant_id) order by b.channel_seen_at nulls first, b.tenant_id) from telephony.business_clients b
                    where b.state = 'verified' and (b.channel_base is not null or exists (select 1 from pricing.extra_lines x where x.tenant_id = b.tenant_id and x.channel_state in ('checking', 'bought')))), '[]'::jsonb);
end $$;
comment on function public.extra_channel_clients() is 'The shops whose VoiceLink client the worker looks after (a base saved, or a line checking or holding a channel), with what each should hold. Scheduler only.';
revoke all on function public.extra_channel_clients() from public, anon, service_role;
grant execute on function public.extra_channel_clients() to authenticated;

-- what a read showed: base saved before the first write; a change by hand stops writing; checking lines confirmed (oldest first) or refunded after 15 minutes; ended lines released
create function public.extra_channel_observe(p_tenant_id uuid, p_seen integer, p_written boolean default false) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  b          telephony.business_clients;
  r          pricing.extra_lines;
  v_wanted   integer;
  v_covered  integer;
  v_confirm  integer := 0;
  v_refund   integer := 0;
  v_release  integer := 0;
begin
  if not app.is_scheduler() then
    perform pricing.deny();
  end if;
  if p_tenant_id is null or p_seen is null or p_seen not between 0 and 1000 or p_written is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  select * into b from telephony.business_clients x where x.tenant_id = p_tenant_id and x.state = 'verified' for update;
  if not found then
    raise exception 'no such client' using errcode = 'SM958';
  end if;
  perform pg_advisory_xact_lock(hashtextextended('extra_lines:' || p_tenant_id::text, 0));   -- the same lock as a purchase: a line bought meanwhile is counted next time
  if b.channel_base is null then
    b.channel_base := greatest(p_seen - (select count(*)::integer from pricing.extra_lines x where x.tenant_id = p_tenant_id and x.channel_state = 'bought' and x.status in ('active', 'grace')), 1);
    b.channel_odd := null;
  elsif p_written or b.channel_seen is null or p_seen = b.channel_seen or p_seen = any(coalesce(b.channel_tried, '{}'::integer[]))
        or p_seen = b.channel_prev or p_seen = b.channel_base + app.extra_channel_lines(p_tenant_id) then
    b.channel_odd := null;   -- an expected count (the last seen, the one before it, one we tried, or wanted)
  elsif b.channel_hold is null and b.channel_odd is not distinct from p_seen then
    b.channel_hold := 'hand_change';   -- the same unexpected count twice in a row: changed by hand
    b.channel_odd := null;             -- confirmed: it becomes the last seen (a rebase starts from it)
  elsif b.channel_hold is null then
    b.channel_odd := p_seen;           -- once: read again next pass before deciding (and write nothing now)
  end if;
  -- an unexpected count seen once is not "last seen" yet (else the second read would look normal); once confirmed (held) it is, so a rebase starts from it
  update telephony.business_clients x set channel_base = b.channel_base, channel_seen = case when b.channel_odd is not null then b.channel_seen else p_seen end,
         channel_prev = case when b.channel_odd is null and b.channel_seen is distinct from p_seen then b.channel_seen else x.channel_prev end,
         channel_short_since = case when b.channel_odd is not null then x.channel_short_since
                                    when p_seen < b.channel_base + (select count(*)::integer from pricing.extra_lines w where w.tenant_id = p_tenant_id and w.channel_state = 'bought' and w.status in ('active', 'grace'))
                                    then coalesce(x.channel_short_since, now()) else null end,
         channel_over_since = case when b.channel_odd is not null then x.channel_over_since   -- above wanted AND above the calls going on (a lowering the calls hold up is not timed)
                                   when p_seen > greatest(b.channel_base + app.extra_channel_lines(p_tenant_id), 1,
                                                          (select count(*)::integer from public.phone_calls c where c.tenant_id = p_tenant_id and app.phone_call_is_live(c)))
                                   then coalesce(x.channel_over_since, now()) else null end,
         channel_seen_at = now(), channel_hold = b.channel_hold, channel_odd = b.channel_odd where x.tenant_id = p_tenant_id;
  if b.channel_odd is not null then   -- read again next pass before settling anything on an odd count
    return app.extra_channel_state(p_tenant_id) || jsonb_build_object('confirmed', 0, 'refunded', 0, 'released', 0, 'odd', true);
  end if;

  -- confirm the oldest checking lines that the client's count covers (their month starts now)
  v_covered := p_seen - b.channel_base - (select count(*)::integer from pricing.extra_lines x where x.tenant_id = p_tenant_id and x.channel_state = 'bought' and x.status in ('active', 'grace'));
  for r in select * from pricing.extra_lines x where x.tenant_id = p_tenant_id and x.channel_state = 'checking' order by x.checking_since, x.id loop
    exit when v_covered <= 0;
    update pricing.extra_lines set channel_state = 'bought', checking_since = null, paid_until = now() + interval '1 month', updated_at = now() where id = r.id;
    perform app.write_audit_event(p_tenant_id, 'extra_line.working', 'workspace', p_tenant_id, null, '{}'::jsonb);
    v_covered := v_covered - 1;
    v_confirm := v_confirm + 1;
  end loop;
  -- (15 minutes without VoiceLink showing it: extra_channel_expire refunds it, one line per call, at the start of every pass)
  -- an ended (or paused) line's channel is given back once the client shows it down
  v_wanted := b.channel_base + app.extra_channel_lines(p_tenant_id);
  if p_seen <= v_wanted then
    update pricing.extra_lines x set channel_state = 'released', updated_at = now() where x.tenant_id = p_tenant_id and x.channel_state = 'bought' and x.status = 'ended';
    get diagnostics v_release = row_count;
  end if;
  return app.extra_channel_state(p_tenant_id) || jsonb_build_object('confirmed', v_confirm, 'refunded', v_refund, 'released', v_release, 'odd', b.channel_odd is not null);
end $$;
comment on function public.extra_channel_observe(uuid, integer, boolean) is 'What a read of the shop''s VoiceLink client showed: saves the base before the first write, holds on a change by hand, confirms or refunds checking lines, releases ended ones. Scheduler only.';
revoke all on function public.extra_channel_observe(uuid, integer, boolean) from public, anon, service_role;
grant execute on function public.extra_channel_observe(uuid, integer, boolean) to authenticated;

-- 15 minutes without VoiceLink showing it: refunded at the start of every pass, without needing a read (a failed read, a held or unlisted client)
create function public.extra_channel_expire() returns integer
language plpgsql security definer set search_path = '' as $$
declare
  r pricing.extra_lines;
begin
  if not app.is_scheduler() then
    perform pricing.deny();
  end if;
  -- the oldest due line first; one that fails (its refund raises) is skipped, so it never blocks the others; one refund per call (the worker calls again)
  for r in select * from pricing.extra_lines x where x.channel_state = 'checking' and x.checking_since <= now() - interval '15 minutes' order by x.checking_since limit 50 for update skip locked loop
    begin
      update pricing.extra_lines set channel_state = 'failed', status = 'ended', ended_at = now(), checking_since = null, updated_at = now() where id = r.id;
      perform app.extra_line_refund(r);
      perform app.write_audit_event(r.tenant_id, 'extra_line.failed', 'workspace', r.tenant_id, null, jsonb_build_object('reason', 'channel_not_shown'));
      return 1;
    exception when others then
      raise warning 'extra_channel_expire: a line could not be refunded (%), skipped', sqlstate;   -- the sub-transaction is rolled back: the line stays checking
    end;
  end loop;
  return 0;
end $$;
comment on function public.extra_channel_expire() is 'Refunds ONE line that waited 15 minutes for VoiceLink to show its channel (1, or 0 when none is due), without needing a read; the worker calls again. Scheduler only.';
revoke all on function public.extra_channel_expire() from public, anon, service_role;
grant execute on function public.extra_channel_expire() to authenticated;

create function public.extra_channel_trying(p_tenant_id uuid, p_count integer) returns boolean
language plpgsql security definer set search_path = '' as $$
begin
  if not app.is_scheduler() then
    perform pricing.deny();
  end if;
  if p_tenant_id is null or p_count is null or p_count not between 1 and 1000 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  update telephony.business_clients x set channel_tried = (array[p_count] || coalesce(x.channel_tried, '{}'::integer[]))[1:5]
   where x.tenant_id = p_tenant_id and x.state = 'verified' and x.channel_base is not null and x.channel_hold is null and x.channel_odd is null;
  return found;
end $$;
comment on function public.extra_channel_trying(uuid, integer) is 'Notes the count the worker is about to write (only with a saved base and no hold: false means do not write). Scheduler only.';
revoke all on function public.extra_channel_trying(uuid, integer) from public, anon, service_role;
grant execute on function public.extra_channel_trying(uuid, integer) to authenticated;

create function public.extra_channel_refuse_newest(p_tenant_id uuid) returns integer
language plpgsql security definer set search_path = '' as $$
declare
  r     pricing.extra_lines;
  v_n   integer := 0;
begin
  if not app.is_scheduler() then
    perform pricing.deny();
  end if;
  if p_tenant_id is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  perform pg_advisory_xact_lock(hashtextextended('extra_lines:' || p_tenant_id::text, 0));
  for r in select * from pricing.extra_lines x where x.tenant_id = p_tenant_id and x.channel_state = 'checking' order by x.checking_since desc, x.id desc limit 1 for update loop   -- one refund per call
    update pricing.extra_lines set channel_state = 'failed', status = 'ended', ended_at = now(), checking_since = null, updated_at = now() where id = r.id;
    perform app.extra_line_refund(r);
    perform app.write_audit_event(p_tenant_id, 'extra_line.failed', 'workspace', p_tenant_id, null, jsonb_build_object('reason', 'no_free_channel'));
    v_n := v_n + 1;
  end loop;
  return v_n;
end $$;
comment on function public.extra_channel_refuse_newest(uuid) is 'VoiceLink clearly refused the raise: the NEWEST checking line gets its month back whole at once (one per call; the worker calls once per channel short). Scheduler only.';
revoke all on function public.extra_channel_refuse_newest(uuid) from public, anon, service_role;
grant execute on function public.extra_channel_refuse_newest(uuid) to authenticated;

create function public.extra_channel_hold(p_tenant_id uuid, p_hold text) returns void
language plpgsql security definer set search_path = '' as $$
begin
  if not app.is_scheduler() then
    perform pricing.deny();
  end if;
  if p_tenant_id is null or (p_hold is not null and p_hold <> 'client_mismatch') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  -- the worker sets or clears ONLY client_mismatch; a hand change is cleared by the operator's rebase alone
  update telephony.business_clients x set channel_hold = p_hold, channel_seen_at = now()   -- a held shop does not stay first in the next pass's order
   where x.tenant_id = p_tenant_id and (x.channel_hold is null or x.channel_hold = 'client_mismatch');
end $$;
comment on function public.extra_channel_hold(uuid, text) is 'The shop''s VoiceLink client holds another shop''s number or none of ours (client_mismatch), or no longer (null): nothing is written while held. Scheduler only.';
revoke all on function public.extra_channel_hold(uuid, text) from public, anon, service_role;
grant execute on function public.extra_channel_hold(uuid, text) to authenticated;

create function public.extra_channel_touch(p_tenant_id uuid) returns void
language plpgsql security definer set search_path = '' as $$
begin
  if not app.is_scheduler() then
    perform pricing.deny();
  end if;
  update telephony.business_clients x set channel_seen_at = now() where x.tenant_id = p_tenant_id;
end $$;
comment on function public.extra_channel_touch(uuid) is 'A shop the pass could not settle (its step failed): marked as looked at, so it does not stay first in the next pass''s order. Scheduler only.';
revoke all on function public.extra_channel_touch(uuid) from public, anon, service_role;
grant execute on function public.extra_channel_touch(uuid) to authenticated;

create function public.ops_extra_channel_report(p_tenant_id uuid, p_word text, p_detail text) returns void
language plpgsql security definer set search_path = '' as $$
declare
  v_client integer := (select b.client_id from telephony.business_clients b where b.tenant_id = p_tenant_id);
begin
  perform ops.system_only();
  if p_tenant_id is null or p_word is null or p_word !~ '^[a-z][a-z_]{2,30}$' or p_detail is null or char_length(p_detail) not between 1 and 500 or v_client is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  -- one alert per client and word while it is not acknowledged (never shared with the recording check)
  if not exists (select 1 from admin.alerts a where a.kind = 'extra_channel' and a.key like 'xchan:' || v_client || ':' || p_word || ':%' and a.acknowledged_at is null) then
    insert into admin.alerts (key, kind, severity, title, detail)
    values ('xchan:' || v_client || ':' || p_word || ':' || to_char(app.agent_utc_today(), 'YYYYMMDD'), 'extra_channel', 'warn', 'An extra channel needs a look', p_detail)
    on conflict (key) do nothing;
  end if;
end $$;
comment on function public.ops_extra_channel_report(uuid, text, text) is 'Tells the team about one shop''s VoiceLink client (a closed word and a sentence with counts only): one alert per client and word. Scheduler only.';
revoke all on function public.ops_extra_channel_report(uuid, text, text) from public, anon, service_role;
grant execute on function public.ops_extra_channel_report(uuid, text, text) to authenticated;

-- the operator's way out of a hold: the current count becomes the new base (audited, with a reason; refused while a line is checking)
create function app.operator_extra_channel_rebase(p_tenant uuid, p_reason text) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  b        telephony.business_clients;
  v_held   integer;
begin
  if p_tenant is null or p_reason is null or p_reason !~ '^[A-Za-z0-9 ,.:;()_-]{10,200}$' then
    raise exception 'a reason is required (10 to 200 plain characters)' using errcode = '22023';
  end if;
  select * into b from telephony.business_clients x where x.tenant_id = p_tenant and x.state = 'verified' for update;
  if not found or b.channel_seen is null then
    raise exception 'no client read yet' using errcode = 'SM958';
  end if;
  perform pg_advisory_xact_lock(hashtextextended('extra_lines:' || p_tenant::text, 0));
  if b.channel_hold is null then
    raise exception 'nothing is held for this shop: no rebase needed' using errcode = 'SM954';
  end if;
  if exists (select 1 from pricing.extra_lines x where x.tenant_id = p_tenant and x.channel_state = 'checking') then
    raise exception 'a line is being set up: wait until it is confirmed or refunded' using errcode = 'SM954';
  end if;
  v_held := (select count(*)::integer from pricing.extra_lines x where x.tenant_id = p_tenant and x.channel_state = 'bought' and x.status in ('active', 'grace'));
  if b.channel_seen < 1 + v_held then   -- the client holds fewer than the shop's own channel and its paid lines: raise it in the portal first, never rebase below them
    raise exception 'the client holds fewer channels than the shop pays for: raise it first' using errcode = 'SM954';
  end if;
  update telephony.business_clients x set channel_base = b.channel_seen - v_held, channel_tried = null, channel_odd = null, channel_hold = null where x.tenant_id = p_tenant;
  perform app.write_audit_event(p_tenant, 'extra_line.rebased', 'workspace', p_tenant, null,
                                jsonb_build_object('reason', p_reason, 'old_base', b.channel_base, 'new_base', b.channel_seen - v_held, 'hold', b.channel_hold));
  return app.extra_channel_state(p_tenant);
end $$;
comment on function app.operator_extra_channel_rebase(uuid, text) is 'Operator only: takes the shop''s current VoiceLink count as the new base and clears a hold (audited with the reason; refused while a line is being set up).';
revoke all on function app.operator_extra_channel_rebase(uuid, text) from public, anon, authenticated, service_role;

drop function pg_temp.patch_998780(regprocedure, text, text);
