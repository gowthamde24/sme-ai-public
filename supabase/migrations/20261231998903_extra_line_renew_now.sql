-- Number renewal, part 4b (31 Dec 2026): "Renew now" for an extra line, beside the existing cancel / keep (owner's decision 30 Dec 2026: the same for extra lines).
--   public.extra_line_renew_now(t, line id): Owner + second factor. Takes the line's month now from the credits, the whole price or nothing (SM957, the same
--   refusal as buying a line, with detail short_<paise>). Grace -> active (one month further from its paid-until date, or from now when that is past);
--   paused -> resumes through 'checking' exactly as the monthly pass does (its channel was given back while paused); active and due within 7 days -> one month
--   further; paid more than 7 days ahead -> nothing taken (a double press, two tabs, the monthly pass at the same moment: one month only). A line set to end
--   is kept again. Its own statement key per charge. Ended: SM958.
-- Never for an archived business (SM958). Rollback: docs/releases/rollback-998903-extra-line-renew-now.sql

set local lock_timeout = '5s';

create function public.extra_line_renew_now(p_tenant_id uuid, p_id uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $f$
declare
  r        pricing.extra_lines;
  v_exempt boolean;
  v_next   timestamptz;
begin
  if auth.uid() is null or p_tenant_id is null or p_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform pricing.deny();
  end if;
  perform app.require_aal2();
  select * into r from pricing.extra_lines x where x.id = p_id and x.tenant_id = p_tenant_id for update;
  if not found or r.status = 'ended' or r.channel_state not in ('bought', 'checking')
     or exists (select 1 from public.tenants t where t.id = p_tenant_id and t.archived_at is not null) then   -- money review C2: never for an archived business
    raise exception 'no such line' using errcode = 'SM958';
  end if;
  if r.status = 'active' and r.paid_until > now() + interval '7 days' then
    if r.cancel_at_period_end then
      update pricing.extra_lines set cancel_at_period_end = false, updated_at = now() where id = r.id returning * into r;
      perform app.write_audit_event(p_tenant_id, 'extra_line.kept', 'workspace', p_tenant_id, null, jsonb_build_object('status', r.status));
    end if;
    return app.extra_line_json(r, false);
  end if;
  v_exempt := exists (select 1 from public.tenants t where t.id = p_tenant_id and t.billing_exempt);
  if not v_exempt and r.price_paise > 0 and not (pricing.balance_of(p_tenant_id) >= r.price_paise and pricing.spend_whole(p_tenant_id, r.price_paise)) then
    raise exception 'not enough credits' using errcode = 'SM957', detail = 'short_' || greatest(r.price_paise - greatest(pricing.balance_of(p_tenant_id), 0), 1)::text;
  end if;
  v_next := case when r.status <> 'paused' and r.paid_until > now() then r.paid_until + interval '1 month' else now() + interval '1 month' end;
  if not v_exempt and r.price_paise > 0 then
    insert into pricing.usage (tenant_id, kind, ref, half_minutes, included_half, charged_paise, shortfall_paise)
    values (p_tenant_id, 'line', md5(r.id::text || ':now:' || extract(epoch from r.paid_until)::text || ':' || extract(epoch from v_next)::text)::uuid, 0, 0, r.price_paise, 0);
  end if;
  update pricing.extra_lines set status = 'active', paid_until = v_next, grace_until = null, paused_at = null, cancel_at_period_end = false, updated_at = now(),
         channel_state = case when r.status = 'paused' then 'checking' else channel_state end,
         checking_since = case when r.status = 'paused' then now() else checking_since end,
         channel_ref = case when r.status = 'paused' then 'resume-' || to_char(now(), 'YYYYMMDDHH24MISS') else channel_ref end
   where id = r.id returning * into r;
  perform app.write_audit_event(p_tenant_id, 'extra_line.renewed_now', 'workspace', p_tenant_id, null, jsonb_build_object('status', r.status));
  return app.extra_line_json(r, false);
end
$f$;
revoke all on function public.extra_line_renew_now(uuid, uuid) from public, anon;
grant execute on function public.extra_line_renew_now(uuid, uuid) to authenticated;
