-- Staff console P0 reads (18 Dec 2026; reports/staff-console-p0-spec-18dec.md, PR-1).
--   A. Support may acknowledge alerts: the Alerts page opens for owner and support, but admin_alert_ack allowed only owner and finance (finance is kept).
--   B. A look at a business that the shop sees in its activity ("Stack19 support viewed your account") always carries a typed reason (3 to 300 characters): before, any code but `other` could go without one.
--   C. public.admin_business_settings(tenant, access): every setting the support view needs, masked, under the 15-minute reason grant, one read row per look.
--   D. public.admin_platform_settings(): the platform's switches, versions and charged prices, read-only (no log row: the screen polls). The API adds its own flag names next to it.
-- Functions only; nothing is changed or deleted. Way back: the previous bodies of admin_alert_ack (998180) and admin_access_open (610000); the two new read functions can stay unused.

-- A. ------------------------------------------------------------------------------------------------------------------------------
create or replace function public.admin_alert_ack(p_id uuid) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff;
begin
  v_staff := admin.staff_check(array['owner', 'support', 'finance']);
  if p_id is null then raise exception 'invalid input' using errcode = '22023'; end if;
  -- support acknowledges only what its own Alerts list shows it (the stored kinds kept for owner/finance, and the computed rows of its role)
  if v_staff.role = 'support'
     and not exists (select 1 from admin.alerts x where x.id = p_id and x.kind not in ('google_cap', 'credential_expiry', 'plivo_balance', 'telephony_setting'))
     and not exists (select 1 from jsonb_array_elements(admin.computed_alerts('support') || admin.webhook_alerts('support') || admin.refund_note_alerts('support') || admin.payment_alerts('support') || admin.provider_expiry_alerts('support')) e
                      where (e ->> 'id')::uuid = p_id) then
    raise exception 'not found' using errcode = '23503';
  end if;
  update admin.alerts set acknowledged_at = coalesce(acknowledged_at, now()), acknowledged_by = coalesce(acknowledged_by, v_staff.user_id) where id = p_id;
  if not found then
    if not exists (select 1 from jsonb_array_elements(admin.computed_alerts('owner') || admin.webhook_alerts('owner') || admin.refund_note_alerts('owner') || admin.payment_alerts('owner') || admin.provider_expiry_alerts('owner')) e
                    where (e ->> 'id')::uuid = p_id) then
      raise exception 'not found' using errcode = '23503';
    end if;
    insert into admin.alert_acks (alert_id, acked_by) values (p_id, v_staff.user_id)
    on conflict (alert_id) do update set acked_by = excluded.acked_by, acked_at = now();
  end if;
  perform admin.log(v_staff.user_id, 'status', null, null, null, null, 'business', null, false);
  return jsonb_build_object('id', p_id, 'acknowledged', true);
end $$;

-- B. ------------------------------------------------------------------------------------------------------------------------------
create or replace function public.admin_access_open(p_tenant_id uuid, p_scope text, p_reason_code text, p_reason_text text default null) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_text  text := nullif(btrim(coalesce(p_reason_text, '')), '');
  v_id    uuid;
  v_exp   timestamptz := now() + interval '15 minutes';
begin
  v_staff := admin.staff_check(case when p_scope = 'billing' then array['owner', 'finance'] else array['owner', 'support'] end);
  if p_tenant_id is null or p_scope is null or p_scope not in ('profile', 'billing') or p_reason_code is null
     or p_reason_code not in ('support_ticket', 'customer_asked', 'privacy_request', 'incident', 'billing_dispute', 'other') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  -- no reason, no data: the shop sees this look in its activity, so a typed reason is always required (18 Dec 2026)
  if v_text is null or char_length(v_text) not between 3 and 300 or not app.text_is_clean(v_text) then
    raise exception 'a reason is required' using errcode = 'SM946';
  end if;
  if not exists (select 1 from public.tenants t where t.id = p_tenant_id and t.archived_at is null) then
    raise exception 'not found' using errcode = '23503';
  end if;
  -- the business asked to be asked first: it needs the shop owner's OK within the last 30 minutes
  if coalesce((select s.require_ok from admin.tenant_support_settings s where s.tenant_id = p_tenant_id), false)
     and not exists (select 1 from admin.access_approvals a where a.tenant_id = p_tenant_id and a.expires_at > now()) then
    raise exception 'the shop owner must approve first' using errcode = 'SM945';
  end if;
  insert into admin.access_grants (staff_id, tenant_id, scope, expires_at) values (v_staff.user_id, p_tenant_id, p_scope, v_exp) returning id into v_id;
  perform admin.log(v_staff.user_id, 'access', p_tenant_id, p_scope, p_reason_code, v_text, 'business', p_tenant_id::text, true);
  return jsonb_build_object('access_id', v_id, 'tenant_id', p_tenant_id, 'scope', p_scope, 'expires_at', v_exp);
end $$;

-- C. ------------------------------------------------------------------------------------------------------------------------------
-- Every setting the support view needs (audit rows 2, 4, 5, 7, 27-29, 40, 41, 43, 49-52, 66, 69, 76-78, 82, 85, 86, 88, 93): closed words, counts, dates and masked
-- values only. Never a PAN, Aadhaar, token, key, password, message or template text, transcript, client id or full phone number.
create function public.admin_business_settings(p_tenant_id uuid, p_access_id uuid) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_owner uuid;
  v_facts jsonb;
  v_nil   uuid := '00000000-0000-0000-0000-000000000000';
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  perform admin.require_access(v_staff.user_id, p_tenant_id, p_access_id);
  select m.user_id into v_owner from public.memberships m where m.tenant_id = p_tenant_id and m.role = 'owner' order by m.created_at limit 1;
  v_facts := app.assistant_facts(p_tenant_id);
  perform admin.log(v_staff.user_id, 'read', p_tenant_id, 'profile', null, null, 'business', p_tenant_id::text, false);
  return jsonb_build_object(
    'account', jsonb_build_object(
      'owner_email_confirmed', (select u.email_confirmed_at is not null from auth.users u where u.id = v_owner),
      'signed_up_at', (select u.created_at from auth.users u where u.id = v_owner),
      'sign_in_provider', (select u.raw_app_meta_data ->> 'provider' from auth.users u where u.id = v_owner),
      'policies', coalesce((select jsonb_object_agg(c.kind, jsonb_build_object('version', c.version, 'accepted_at', c.accepted_at))
                              from (select distinct on (x.kind) x.kind, x.version, x.accepted_at from signup.consents x where x.user_id = v_owner order by x.kind, x.accepted_at desc) c), '{}'::jsonb),
      'setup', jsonb_build_object('business_name', v_facts -> 'business_name_ok', 'phone_number', v_facts -> 'phone_number_ok', 'phone_number_state', v_facts -> 'phone_number_state',
                                  'voice_saved', v_facts -> 'voice_saved', 'rules_saved', v_facts -> 'rules_saved')),
    'privacy', jsonb_build_object(
      'exports_open', coalesce((select jsonb_agg(jsonb_build_object('scope', e.scope, 'status', e.status, 'requested_at', e.requested_at) order by e.requested_at desc)
                                  from privacy.data_exports e
                                 where e.status in ('queued', 'running')
                                   and (e.tenant_id = p_tenant_id or (e.tenant_id is null and e.user_id in (select m.user_id from public.memberships m where m.tenant_id = p_tenant_id)))), '[]'::jsonb),
      'deletions_open', coalesce((select jsonb_agg(jsonb_build_object('kind', d.kind, 'status', d.status, 'requested_at', d.requested_at, 'due_at', d.execute_after, 'blocked_reason', d.blocked_reason)
                                         order by d.requested_at desc)
                                    from privacy.deletion_requests d
                                   where d.status in ('scheduled', 'blocked')
                                     and (d.tenant_id = p_tenant_id or (d.kind = 'account' and d.user_id in (select m.user_id from public.memberships m where m.tenant_id = p_tenant_id)))), '[]'::jsonb)),
    'assistant', jsonb_build_object(
      'live', coalesce((select l.live from workspace.assistant_live l where l.workspace_id = p_tenant_id), false),
      'paused_by', (select case when l.staff_hold then 'support' when not l.live then 'shop' end from workspace.assistant_live l where l.workspace_id = p_tenant_id),
      'changed_at', (select l.changed_at from workspace.assistant_live l where l.workspace_id = p_tenant_id),
      'helpers_on', coalesce((select s.enabled from public.tenant_agent_settings s where s.tenant_id = p_tenant_id), false),
      'helpers_switched_off', coalesce((select jsonb_agg(w.agent_name order by w.agent_name) from public.tenant_agent_switches w where w.tenant_id = p_tenant_id and not w.enabled), '[]'::jsonb),
      'name', (select a.assistant_name from public.assistant_settings a where a.tenant_id = p_tenant_id),
      'opening_line_languages', coalesce((select jsonb_agg(o.language order by o.language) from workspace.opening_lines o where o.workspace_id = p_tenant_id and o.campaign_key = v_nil), '[]'::jsonb),
      'mentions_ai', coalesce((select o.mention_ai from workspace.opening_settings o where o.workspace_id = p_tenant_id and o.campaign_key = v_nil), true)),
    'calling', jsonb_build_object(
      'days', (select to_jsonb(a.call_days) from public.assistant_settings a where a.tenant_id = p_tenant_id),
      'from_minute', (select a.call_from_minute from public.assistant_settings a where a.tenant_id = p_tenant_id),
      'to_minute', (select a.call_to_minute from public.assistant_settings a where a.tenant_id = p_tenant_id),
      'main_language', (select a.main_language from public.assistant_settings a where a.tenant_id = p_tenant_id),
      'shop_daily_call_limit', (select s.max_calls_per_day from public.outbox_settings s where s.tenant_id = p_tenant_id),
      'platform_daily_cap', (select o.daily_cap_default from ops.outbound_controls o limit 1),
      'platform_paused', (select o.paused from ops.outbound_controls o limit 1)),
    'whatsapp', jsonb_build_object(
      'auto_reply', coalesce((select r.enabled from workspace.auto_reply r where r.workspace_id = p_tenant_id), false),
      'away_reply', coalesce((select r.enabled from workspace.away_reply r where r.workspace_id = p_tenant_id), false),
      'account', (select jsonb_build_object('status', a.status, 'display_phone', admin.mask_phone(a.display_phone), 'connected_at', a.connected_at, 'disconnect_reason', a.disconnect_reason)
                    from integrations.whatsapp_accounts a where a.tenant_id = p_tenant_id),
      'templates', coalesce((select jsonb_agg(jsonb_build_object('name', t.name, 'language', t.language, 'category', t.category, 'status', t.status, 'reject_code', t.reject_code, 'checked_at', t.checked_at)
                                     order by t.created_at desc)
                                from (select * from integrations.wa_templates x where x.tenant_id = p_tenant_id order by x.created_at desc limit 50) t), '[]'::jsonb)),
    'team', jsonb_build_object(
      'members', coalesce((select jsonb_agg(jsonb_build_object('role', m.role, 'email', admin.mask_email(u.email),
                                                               'two_step_on', exists (select 1 from auth.mfa_factors f where f.user_id = m.user_id and f.status = 'verified'),
                                                               'last_sign_in_at', u.last_sign_in_at) order by m.created_at)
                              from (select * from public.memberships x where x.tenant_id = p_tenant_id order by x.created_at limit 50) m left join auth.users u on u.id = m.user_id), '[]'::jsonb),
      'invitations_open', coalesce((select jsonb_agg(jsonb_build_object('role', i.role, 'created_at', i.created_at, 'expires_at', i.expires_at) order by i.created_at desc)
                                      from team.invitations i where i.tenant_id = p_tenant_id and i.status = 'pending' and i.expires_at > now()), '[]'::jsonb)),
    'numbers', jsonb_build_object(
      'items', coalesce((select jsonb_agg(jsonb_build_object(
                                  'last4', right(n.number, 4), 'provider', n.provider, 'inbound_on', n.inbound_on, 'bought_at', n.created_at,
                                  'state', case when exists (select 1 from ops.number_purchases x where x.number = n.number and x.state = 'attached') and n.activated_at is null then 'getting_ready'
                                                when n.inbound_on then 'calls_on' else 'calls_off' end,
                                  'activated_at', n.activated_at,
                                  'rent_status', r.status, 'paid_until', r.paid_until, 'price_paise', r.price_paise) order by n.created_at)
                           from public.phone_numbers n left join pricing.number_rent r on r.phone_number_id = n.id where n.tenant_id = p_tenant_id), '[]'::jsonb),
      'setting_up', coalesce((select jsonb_agg(jsonb_build_object('last4', right(x.number, 4), 'state', x.state, 'reason', x.reason, 'attempts', x.attempts, 'started_at', x.created_at) order by x.created_at)
                                from ops.number_purchases x where x.tenant_id = p_tenant_id and x.state in ('started', 'bought', 'mapped', 'routed', 'needs_team')), '[]'::jsonb),
      'lines', coalesce((select jsonb_agg(jsonb_build_object('status', l.status, 'channel_state', l.channel_state, 'price_paise', l.price_paise, 'paid_until', l.paid_until,
                                                             'ends_at_period_end', l.cancel_at_period_end) order by l.created_at)
                           from pricing.extra_lines l where l.tenant_id = p_tenant_id and l.status <> 'ended'), '[]'::jsonb)),
    'verification', (select jsonb_build_object('state', b.state, 'reason', b.reason, 'account_type', b.account_type, 'updated_at', b.updated_at,
                                               'client_reused', exists (select 1 from telephony.business_clients o where o.client_id = b.client_id and o.tenant_id <> b.tenant_id))
                       from telephony.business_clients b where b.tenant_id = p_tenant_id),
    'billing', jsonb_build_object(
      'subscription', (select jsonb_build_object('plan_id', s.plan_id, 'interval', s.interval, 'status', s.status, 'next_charge_at', s.period_end, 'ends_at_period_end', s.cancel_at_period_end)
                         from pricing.subscriptions s where s.tenant_id = p_tenant_id),
      'last_payment_failure_at', (select max(e.at) from pricing.events e where e.tenant_id = p_tenant_id and e.kind in ('charge_failed', 'halted')),
      'free_start_used_at', (select f.granted_at from pricing.free_starts f where f.tenant_id = p_tenant_id),
      'ai_daily_cap_micros', (select s.daily_cost_cap_micros from public.tenant_agent_settings s where s.tenant_id = p_tenant_id)),
    'sources', jsonb_build_object(
      'lead_sources', coalesce((select jsonb_agg(jsonb_build_object('kind', s.kind, 'status', s.status, 'last_lead_at', s.last_received_at, 'leads', s.received_count) order by s.created_at)
                                  from (select * from public.lead_sources x where x.tenant_id = p_tenant_id order by x.created_at limit 20) s), '[]'::jsonb),
      'meta_lead_ads', coalesce((select jsonb_agg(jsonb_build_object('status', c.status, 'problem', c.problem, 'last_lead_at', c.last_lead_at) order by c.created_at)
                                   from integrations.meta_lead_connections c where c.tenant_id = p_tenant_id), '[]'::jsonb),
      'sheets', coalesce((select jsonb_agg(jsonb_build_object('status', l.status, 'last_synced_at', l.last_synced_at, 'last_error', l.last_error) order by l.created_at)
                            from (select * from public.lead_sheet_links x where x.tenant_id = p_tenant_id order by x.created_at limit 20) l), '[]'::jsonb)));
end $$;
revoke all on function public.admin_business_settings(uuid, uuid) from public, anon;
grant execute on function public.admin_business_settings(uuid, uuid) to authenticated;

-- D. ------------------------------------------------------------------------------------------------------------------------------
-- The platform's switches, versions and charged prices, read-only. No secret, no seller identity number. No log row (the screen polls).
create function public.admin_platform_settings() returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_day   timestamptz := date_trunc('day', now() at time zone 'Asia/Kolkata') at time zone 'Asia/Kolkata';
begin
  v_staff := admin.staff_check(array['owner', 'support', 'finance']);
  return jsonb_build_object(
    'flags', coalesce((select jsonb_object_agg(f.key, f.enabled) from public.platform_flags f), '{}'::jsonb),
    'picker', (select jsonb_build_object('enabled', p.enabled, 'daily_cap', p.daily_cap, 'max_per_workspace', p.max_per_workspace,
                                         'today', (select count(*) from ops.number_purchases x where x.state not in ('failed', 'released') and x.created_at >= v_day))
                 from ops.picker_settings p),
    'outbound', (select jsonb_build_object('paused', o.paused, 'daily_cap_default', o.daily_cap_default) from ops.outbound_controls o limit 1),
    'number_rent_on', (select l.number_rent_enabled from ops.line_settings l limit 1),
    'signup', (select jsonb_build_object('open', s.open, 'phone_required', s.phone_required, 'trial_daily_cap', s.trial_daily_cap, 'email_only_paise', s.email_only_paise,
                                         'email_only_daily_cap', s.email_only_daily_cap, 'terms_version', s.terms_version, 'privacy_version', s.privacy_version, 'aup_version', s.aup_version)
                 from signup.settings s limit 1),
    'door', (select jsonb_build_object('statements_version', d.statements_version, 'recorded_at', d.recorded_at) from signup.platform_door d limit 1),
    'prices', jsonb_build_object(
      'plans', coalesce((select jsonb_agg(jsonb_build_object('id', p.id, 'name', p.name, 'monthly_paise', p.monthly_paise, 'yearly_paise', p.yearly_paise, 'included_minutes', p.included_minutes,
                                                             'rate_paise_per_minute', p.rate_paise_per_minute, 'numbers_included', p.numbers_included) order by p.sort)
                           from pricing.plans p), '[]'::jsonb),
      'settings', (select jsonb_build_object('gst_bps', s.gst_bps, 'free_start_paise', s.free_start_paise, 'extra_number_paise', s.extra_number_paise, 'inbound_floor_paise', s.inbound_floor_paise,
                                             'topup_min_paise', s.topup_min_paise, 'topup_max_paise', s.topup_max_paise)
                     from pricing.settings s limit 1)));
end $$;
revoke all on function public.admin_platform_settings() from public, anon;
grant execute on function public.admin_platform_settings() to authenticated;

-- E. ------------------------------------------------------------------------------------------------------------------------------
-- The shop's activity log names WHAT support did on every row the shop sees, as a closed word (`action`) next to the English summary: before, every row that was not a pause, a resume,
-- a credit, an unmask, a debit or a resend read "Stack19 support viewed your account". The web turns the word into its four-language line; an unknown word reads "support made a change".
create function app.support_action_word(p_action text) returns text language sql immutable set search_path = '' as
$$
  select case p_action
           when 'access' then 'view' when 'read' then 'view'
           when 'pause' then 'pause' when 'resume' then 'resume'
           when 'credit' then 'credit' when 'debit' then 'debit' when 'credit_note' then 'credit_note' when 'resend_invoice' then 'resend_invoice'
           when 'unmask' then 'unmask'
           when 'number_state' then 'number_state' when 'kyc_reset' then 'kyc_reset' when 'number_renewal' then 'number_renewal' when 'dnc_add' then 'dnc_add'
           else 'change' end
$$;
revoke all on function app.support_action_word(text) from public, anon, authenticated, service_role;

do $patch$
declare
  v_def  text := pg_get_functiondef('public.activity_log(uuid,integer,timestamptz,text,text)'::regprocedure);
  v_old1 text := $q$'reason', admin.reason_label(a.reason_code, a.reason_text), 'waiting', false$q$;
  v_new1 text := $q$'action', app.support_action_word(a.action), 'reason', admin.reason_label(a.reason_code, a.reason_text), 'waiting', false$q$;
  v_old2 text := $q$else 'Stack19 support viewed your account' end$q$;
  v_new2 text := $q$when 'credit_note' then 'Stack19 issued a credit note on your invoice' when 'number_state' then 'Stack19 support changed how your phone number is being set up'$q$
              || $q$ when 'kyc_reset' then 'Stack19 support moved your verification back a step so you can continue' when 'number_renewal' then 'Stack19 changed whether your phone number renews'$q$
              || $q$ when 'dnc_add' then 'Stack19 support added a number to your do-not-call list after a complaint' when 'access' then 'Stack19 support viewed your account' when 'read' then 'Stack19 support viewed your account'$q$
              || $q$ else 'Stack19 support made a change to your account' end$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old1, ''))) / length(v_old1) <> 1 or (length(v_def) - length(replace(v_def, v_old2, ''))) / length(v_old2) <> 1 then
    raise exception 'activity_log has changed: the support action word no longer fits';
  end if;
  execute replace(replace(v_def, v_old1, v_new1), v_old2, v_new2);
end $patch$;
