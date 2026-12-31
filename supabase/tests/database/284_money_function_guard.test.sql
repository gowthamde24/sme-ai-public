-- Guard: every SECURITY DEFINER function a signed-in user can execute that writes a money or entitlement table (or calls a money helper) is on the list below, with what guards it. A new one, or one
-- that no longer matches, fails here: look at WHO may call it and what it can give them, then add its line (or remove a stale one). Money is recorded only for a server identity or for staff.
begin;
select no_plan();

create temp table allowed (fn text primary key, guard text not null);
insert into allowed (fn, guard) values
  -- the billing server account only
  ('pricing_order_create', 'billing account'), ('pricing_order_settle', 'billing account'), ('pricing_order_note_method', 'billing account'), ('pricing_subscribe', 'billing account'),
  ('pricing_change_apply', 'billing account'), ('pricing_free_start_grant', 'billing account'), ('pricing_topup_credit', 'billing account'),
  -- other server identities (worker, channel agent, billing account)
  ('pricing_charge_call', 'worker or channel agent'), ('pricing_charge_search', 'worker or channel agent'), ('pricing_provider_event', 'worker, channel agent or billing account'),
  ('billing_apply_event', 'channel agent'), ('billing_record_usage', 'channel agent'), ('extra_lines_renew', 'worker'), ('extra_line_released', 'worker'),
  ('extra_channel_observe', 'worker: settles checking lines (confirm or refund) from a read of the VoiceLink client'), ('extra_channel_refuse_newest', 'worker: refunds the newest checking lines when VoiceLink refused the raise'),
  ('extra_channel_expire', 'worker: refunds lines that waited 15 minutes'),
  ('extra_line_channel_result', 'worker or billing account'), ('number_claim_finish', 'worker or billing account'), ('number_claim_release_system', 'worker: gives the first month back once for a number that could not be set up in 3 days'), ('number_claim_progress', 'worker: moves a purchase along its closed states'), ('number_claims_stuck', 'worker: lists the unfinished purchases it now owns (a lease); writes only the time of the try'), ('number_claim_attach_system', 'worker: makes the line row of a number that was bought and routed'), ('number_activated', 'worker: marks a number as proven working'), ('number_audio_refused', 'worker: switches a line off when its audio is wrong'), ('scheduler_billing_pending_mark', 'worker'), ('scheduler_billing_reminder_mark', 'worker'),
  ('scheduler_billing_topup_tick', 'worker'), ('scheduler_billing_trial_clock_mark', 'worker'), ('scheduler_billing_trial_mark', 'worker'), ('scheduler_phone_line_removed', 'worker'),
  ('scheduler_receipt_mark', 'worker'), ('scheduler_usage_alert_mark', 'worker'), ('ops_signup_set', 'system accounts'), ('signup_ticket_issue', 'the scheduler account only: writes a one-time sign-up ticket (hashes), sets no plan, balance or limit'),
  -- Stack19 staff
  ('admin_goodwill_credit', 'staff role and fresh second factor'), ('admin_topup_refund_begin', 'staff role and fresh second factor'), ('admin_topup_refund_pending', 'staff role: records the provider''s refund id on a pending refund, moves no money'), ('admin_topup_refund_finish', 'staff role'),
  ('admin_invoice_credit_note', 'staff role and fresh second factor'), ('pricing_plan_order_record', 'the billing server account only'), ('scheduler_billing_paid_unmatched', 'the billing server account only'), ('scheduler_billing_refund_seen', 'the billing server account only'),
  ('admin_wallet_debit', 'staff role and fresh second factor'),
  -- promo codes (migration 20261231998060): the Owner of the business redeems a code (once per business and person, tries limited, the credit is the code's own amount); staff owner or support make and pause codes (a reason, one audit row)
  -- the launch switch (migration 20261231998070): the OWNER staff account only, typed word LAUNCH or CLOSE and a reason; it opens or closes sign-up (signup.settings) and the assistant's allow-list, never a balance
  ('real_data_door_accept', 'Owner: ticks four statements for the current version; opens a door, never sets a plan, balance or limit'),
  ('signup_ad_measurement', 'the person: records an ad consent for a sign-up event; no plan, balance or limit is set'),
  ('admin_launch_set', 'staff owner, typed word LAUNCH or CLOSE, a reason, one audit row'), ('admin_launch_settings_set', 'staff owner, a reason and the owner step-up; sets the free-start amount and the sign-up limits, one audit row, never a balance'),
  ('promo_redeem', 'Owner: a staff-made code, once per business and per person, ten tries an hour'), ('admin_promo_create', 'staff owner or support, a reason'), ('admin_promo_set_status', 'staff owner or support, a reason'),
  -- console buttons (migration 20261231998000): owner only, typed confirmation and a fresh authenticator code; they set an exemption, a limit, the platform number-rent switch and the archive state of a business, never a balance
  ('admin_business_billing_exempt', 'owner, typed name and fresh second factor'), ('admin_business_limits_set', 'owner and fresh second factor'), ('admin_number_rent_set', 'owner, typed word and fresh second factor'),
  -- staff console switches (migration 20261231998400): the platform WhatsApp outbox flag (owner, WHATSAPP-OFF/ON, fresh code); sets no plan, balance or limit
  ('admin_outbox_set', 'owner, typed word and fresh second factor'),
  -- staff console account requests (migration 20261231998470): the shop owner's own plan cancel, made by staff on the owner's request (app.pricing_cancel_as_staff = pricing_cancel without the Owner check); cancel at period end, nothing refunded
  ('admin_plan_cancel', 'staff owner or finance, typed word CANCEL, a reason and fresh second factor; cancel at period end only, never a refund'),
  -- staff console platform settings (migration 20261231998490): the staff OWNER only, a typed word, a reason and the step-up; platform rows only (no business's balance), one staff-log row each
  ('admin_terms_required_set', 'owner, typed word TERMS and fresh second factor: the terms gate for a new workspace (platform_flags), never a balance'),
  ('admin_billing_switch_set', 'owner, typed word BILLING_ENFORCED or LAPSE_ERASURE and fresh second factor: the two billing switches (platform_flags); changing either is the owner''s typed decision'),
  ('admin_plan_allowance_set', 'owner, typed word ALLOWANCE and fresh second factor: a plan''s call minutes and messages in billing.plan_overrides within the table''s bounds, never a balance'),
  -- staff console platform defaults (migration 20261231998550): which EXISTING offered plan a new workspace starts on (signup.settings.new_tenant_plan); never a price, an allowance or a balance
  ('admin_signup_default_plan_set', 'staff owner, typed word PLAN, a reason and fresh second factor; switches between existing offered plans for NEW workspaces only, never a price, allowance or balance'),
  -- staff console numbers (migration 20261231998510): after VoiceLink released the number (the API calls release_did first), the line is closed, the rent held and never renewed, the purchase released; no refund
  ('admin_number_release', 'staff owner, last 4 digits, a 20-character reason and fresh second factor; refused for a line used in 14 days unless RELEASE-ACTIVE; stops rent, never a refund'),
  -- staff console number tools (migration 20261231998410): never a VoiceLink call; the purchase state and a proven number's activation (owner READY only with a real answered call), and one number's renewal (owner or finance, STOP/RENEW, fresh code)
  ('admin_number_state_set', 'owner or support with a reason; ready = owner, READY and a real answered call'), ('admin_number_renewal_set', 'owner or finance, typed word and fresh second factor'), ('admin_business_archive', 'owner, typed name and fresh second factor'),
  -- the older billing system: Owner, second factor, AND the operator's switch (off)
  ('billing_start_trial', 'operator switch legacy_billing_selfserve'), ('billing_resume', 'operator switch legacy_billing_selfserve'), ('billing_upgrade', 'operator switch legacy_billing_selfserve'),
  ('billing_topup_buy', 'operator switch legacy_billing_selfserve'), ('billing_topup_settings_set', 'operator switch legacy_billing_selfserve'),
  -- a member's own call that can only spend, reduce or record, never give itself anything unpaid
  ('billing_cancel', 'Owner: ends or schedules the end of a plan'), ('pricing_cancel', 'Owner: cancel at period end'), ('pricing_order_failed', 'Owner or billing account: marks an unpaid order failed'),
  ('pricing_invoice_resend_take', 'Owner or Admin: counts an invoice e-mail, at most 3'), ('extra_line_buy', 'Owner: paid from the wallet at the database price'), ('scheduler_number_notice_mark', 'worker (scheduler account only): records that a renewal notice e-mail went out; takes nothing'), ('extra_line_renew_now', 'Owner + second factor: one month of an extra line from the wallet, the whole price or nothing'), ('number_renewal_set', 'Owner + second factor: stops or keeps a number''s automatic monthly rent (takes nothing itself)'), ('number_renew_now', 'Owner + second factor: one month''s number rent from the wallet, the whole price or nothing, the rent pass''s own usage key'), ('number_rent_renew', 'worker: the scheduler account only; takes a number''s monthly rent from the credits, once a period'), ('extra_line_cancel', 'Owner: cancels or keeps a paid line'), ('extra_lines_room', 'worker or billing account: the most extra lines that may be sold to all shops'),
  ('line_reserve_place', 'Owner with second factor: paid from the wallet at the database price'), ('outreach_item_result', 'member or worker: records a call result; can only add usage'),
  -- numbers: a pending request, or a purchase a server already reported
  ('number_claim_begin', 'Owner with second factor: a pending request, nothing granted'), ('number_claim_attach', 'Owner: only a purchase a server marked routed'),
  ('phone_number_attach_for', 'the server account, for an Owner of the workspace (the API has checked the Owner and the number)'), ('phone_number_attach', 'Owner with second factor after accepted KYC (the number itself is checked by the API: follow-up)'), ('phone_number_detach', 'Owner with second factor: removes a line'),
  ('employee_phone_set', 'Owner or Admin: assigns the workspace''s own number'), ('number_answered_by_set', 'Owner or Admin: writes only which of the workspace''s own employees answers the workspace''s own number; no line, rent, plan or limit is made or changed'), ('employee_status_set', 'Owner or Admin: turns an employee on or off'),
  -- sign-up and the workspace's own records (no plan, balance or limit is set from the caller's input)
  ('signup_trial_claim', 'Owner: the sign-up rules (switch, once per person and identity, daily caps)'), ('signup_consent_record', 'the person: current policy versions'),
  ('signup_phone_start', 'not executable by signed-in users'), ('signup_phone_verify', 'the person: a code a server created'),
  ('create_tenant', 'signed-in user: a new workspace on the default plan'), ('complete_setup', 'signed-in user: one workspace per person'),
  ('workspace_business_set', 'Owner: business details'), ('workspace_profile_save', 'Owner or Admin: name, town, languages'),
  -- mail events (2 Dec 2026): a worker records the mail provider's signed events as hashes and purges them; nothing of money or entitlement is set
  ('scheduler_mail_event_record', 'worker: hashes of a signed provider event only'), ('scheduler_purge_mail_events', 'worker: removes old hashes'),
  ('scheduler_welcome_mail_mark', 'worker: marks one founder welcome mail sent or failed; sets no plan, balance or limit');

create temp view money_functions as
select distinct p.proname::text as fn
  from pg_proc p
 where p.pronamespace = 'public'::regnamespace and p.prosecdef and p.prokind = 'f' and has_function_privilege('authenticated', p.oid, 'execute')
   and (regexp_replace(p.prosrc, '--[^\n]*', '', 'g') ~* '\m(insert\s+into|update|delete\s+from)\s+(pricing\.[a-z_]+|billing\.[a-z_]+|public\.billing_[a-z_]+|public\.tenants\M|public\.phone_numbers\M|public\.platform_flags\M|signup\.[a-z_]+|ops\.(line|number|google|provider)[a-z_]*)'
        or regexp_replace(p.prosrc, '--[^\n]*', '', 'g') ~* '\m(pricing\.(credit|spend|invoice|order_settle|apply_change|free_start_grant)|app\.(topup_buy|invoice_make|billing_edit|billing_apply|billing_record|pricing_cancel_as_staff))\s*\(');

select is((select coalesce(string_agg(m.fn, ', ' order by m.fn), '') from money_functions m where not exists (select 1 from allowed a where a.fn = m.fn)), '',
  'no money or entitlement function a signed-in user can execute is missing from the reviewed list');
select is((select coalesce(string_agg(a.fn, ', ' order by a.fn), '') from allowed a where a.fn <> 'signup_phone_start' and not exists (select 1 from money_functions m where m.fn = a.fn)), '',
  'the reviewed list has no stale line');
select is(has_function_privilege('authenticated', 'public.signup_phone_start(text,text,text)', 'execute'), false, 'the phone check is opened through the server function only');
select cmp_ok((select count(*) from money_functions), '>=', 40::bigint, 'the guard is not vacuous');

-- the functions that must answer only a server identity carry that check
select is((select coalesce(string_agg(p.proname, ', ' order by p.proname), '') from pg_proc p
            where p.pronamespace = 'public'::regnamespace and p.proname in (select a.fn from allowed a where a.guard = 'billing account')
              and not (p.prosrc ~ 'pricing\.webhook_only\(\)' or p.prosrc ~ 'not app\.is_billing_webhook\(\)')), '', 'each billing-account function checks for that account');
select is((select coalesce(string_agg(p.proname, ', ' order by p.proname), '') from pg_proc p
            where p.pronamespace = 'public'::regnamespace and p.proname in (select a.fn from allowed a where a.guard = 'operator switch legacy_billing_selfserve')
              and p.prosrc !~ 'app\.require_legacy_billing\(\)'), '', 'each older purchase function checks the operator switch');

select * from finish();
rollback;
