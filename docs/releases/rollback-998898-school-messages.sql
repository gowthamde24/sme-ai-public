-- ROLLBACK of migration 20261231998898_school_messages.sql. NOT a migration: run by hand on the planner's word, AFTER the API is back on a version without
-- the simulations routes and the ptm / info kinds. One transaction; it stops, and changes nothing, unless every function 998898 replaced is exactly its body.
-- Then: the nine functions as they were on production before 998898 (live bodies read 30 Dec 2026), scheduler_campaign_run and the send log guard back,
-- the simulations table and its functions dropped, the constraints and the platform flag back. Campaigns of kind ptm / info and 'simulated' rows must not
-- exist any more: it stops if they do (delete them by hand first, they are demo data).
begin;
set local lock_timeout = '5s';
do $$
begin
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'campaign_kind_module') is distinct from '9b0c3ddc191bedd4656c2b898477b446' then
    raise exception 'app.campaign_kind_module is not the body 998898 made: nothing rolled back';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'campaign_step_run') is distinct from '240189e481d10acbfac8cbce7ef9325e' then
    raise exception 'app.campaign_step_run is not the body 998898 made: nothing rolled back';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'campaign_submit') is distinct from '9ed356da60c23d7b27269613bc6bc11a' then
    raise exception 'app.campaign_submit is not the body 998898 made: nothing rolled back';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'campaign_issues') is distinct from 'b0062e4a23c924439152da2c35f765cb' then
    raise exception 'app.campaign_issues is not the body 998898 made: nothing rolled back';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'campaign_results') is distinct from 'e5d0bc1d920ec502f90934f77421d1ab' then
    raise exception 'public.campaign_results is not the body 998898 made: nothing rolled back';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'marks_send_begin') is distinct from 'c6456440ac2dfcbdbf479eee137d957d' then
    raise exception 'public.marks_send_begin is not the body 998898 made: nothing rolled back';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'marks_send_finish') is distinct from 'f4bff95e810f735851afb7c0dbcc7550' then
    raise exception 'public.marks_send_finish is not the body 998898 made: nothing rolled back';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'privacy_worker_run_retention') is distinct from 'd1cb2c0be8ace45d16c604a273f4ea39' then
    raise exception 'public.privacy_worker_run_retention is not the body 998898 made: nothing rolled back';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'scheduler_tenants') is distinct from '72d27fcdaf89add39f9e7472c51dce2c' then
    raise exception 'public.scheduler_tenants is not the body 998898 made: nothing rolled back';
  end if;
  if position('998898: a demo business is simulated' in pg_get_functiondef('public.scheduler_campaign_run(uuid, integer)'::regprocedure)) = 0
     or position($q$new.status not in ('sent', 'failed', 'simulated')$q$ in pg_get_functiondef('app.marks_send_log_guard()'::regprocedure)) = 0 then
    raise exception 'scheduler_campaign_run or marks_send_log_guard is not the 998898 form: nothing rolled back';
  end if;
  if exists (select 1 from public.campaigns where kind in ('ptm', 'info')) or exists (select 1 from public.campaign_steps where status = 'simulated' or reason in ('stopped', 'not_available'))
     or exists (select 1 from public.marks_send_log where status = 'simulated' or template_id like 'absent.%') then
    raise exception 'ptm / info campaigns or simulated rows still exist: delete them first (demo data)';
  end if;
end $$;

CREATE OR REPLACE FUNCTION app.campaign_kind_module(p_kind text)
 RETURNS text
 LANGUAGE sql
 IMMUTABLE
 SET search_path TO ''
AS $function$ select case p_kind when 'payment_due' then 'dues' when 'delivery_update' then 'deliveries' when 'fee_due' then 'fees' when 'event' then 'programmes' when 'exam' then 'programmes' when 'holiday' then 'programmes' when 'offer' then 'campaigns' end $function$;

CREATE OR REPLACE FUNCTION app.campaign_step_run(p_actor uuid, s campaign_steps)
 RETURNS text
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare
  v_now  timestamptz := app.outbox_now();
  c      public.campaigns;
  r      public.campaign_recipients;
  ct     public.contacts;
  v_tpl  text;
  v_out  bigint;
  v_biz  text;
  v_id   uuid;
  v_res  jsonb;
begin
  select * into c from public.campaigns x where x.tenant_id = s.tenant_id and x.id = s.campaign_id for update;
  if c.status not in ('approved', 'running') then
    return 'skipped';  -- paused, cancelled or finished since the list was read
  end if;
  -- the campaign is still exactly what the Owner approved, or nothing is sent and it goes back to draft
  if app.campaign_content_sha(s.tenant_id, s.campaign_id) is distinct from c.content_sha256 then
    perform app.campaign_reset(s.tenant_id, s.campaign_id, 'content_changed');
    return 'reset';
  end if;
  select * into r from public.campaign_recipients x where x.tenant_id = s.tenant_id and x.id = s.recipient_id;
  -- a person who was closed (paid, wrong number, stopped) gets nothing more; a PROMISE silences only the reminders before its date (those were skipped when it was recorded), later ones still go
  if r.closed_at is not null and r.closed_reason <> 'promised' then
    perform app.campaign_step_skip(s.id, 'recipient_closed'); return 'skipped';
  end if;
  if s.scheduled_for < v_now - interval '24 hours' then
    perform app.campaign_step_skip(s.id, 'missed'); return 'skipped';
  end if;
  select w.status into v_tpl from integrations.wa_templates w where w.tenant_id = s.tenant_id and w.id = c.wa_template_id;
  if v_tpl is distinct from 'approved' then
    perform app.campaign_step_skip(s.id, 'template'); return 'skipped';
  end if;
  -- a list made from the LEDGER is checked against it again: paid since, or paid in part, is not reminded of the old amount
  if r.account_id is not null and r.amount_paise is not null then
    v_out := app.recipient_outstanding(s.tenant_id, r.account_id, r.contact_id, r.ledger_scope, app.dues_today());
    if v_out = 0 then
      perform app.campaign_step_skip(s.id, 'paid'); return 'skipped';
    elsif v_out < r.amount_paise then
      perform app.campaign_step_skip(s.id, 'balance_changed'); return 'skipped';
    end if;
  end if;
  select * into ct from public.contacts x where x.tenant_id = s.tenant_id and x.id = r.contact_id;
  select t.name into v_biz from public.tenants t where t.id = s.tenant_id;
  if c.kind = 'offer' then
    -- marketing goes only to a customer who said yes to marketing, only as an approved marketing template, and at most `weekly_cap` times in 7 days
    if ct.id is null or ct.erased_at is not null or ct.marketing_consent is distinct from 'granted' then
      perform app.campaign_step_skip(s.id, 'no_marketing_consent'); return 'skipped';
    end if;
    if (select w.category from integrations.wa_templates w where w.tenant_id = s.tenant_id and w.id = c.wa_template_id) is distinct from 'marketing' then
      perform app.campaign_step_skip(s.id, 'template'); return 'skipped';
    end if;
    if (select count(*) from public.campaign_steps x2
          join public.campaigns c2 on c2.tenant_id = x2.tenant_id and c2.id = x2.campaign_id and c2.kind = 'offer'
          join public.outbox_messages o on o.tenant_id = x2.tenant_id and o.id = x2.outbox_message_id
         where x2.tenant_id = s.tenant_id and o.contact_id = r.contact_id and o.status in ('queued', 'needs_approval', 'sent') and o.created_at > v_now - interval '7 days') >= c.weekly_cap then
      perform app.campaign_step_skip(s.id, 'frequency_cap'); return 'skipped';
    end if;
  end if;
  v_id := app.campaign_message_id(s.campaign_id, s.recipient_id, s.step_no, r.due_date);
  v_res := app.campaign_submit(p_actor, v_id, s.tenant_id, r.lead_id,
                               app.campaign_render(c.message_text, case when ct.erased_at is not null then '' when c.kind = 'offer' then app.wa_first_name(ct.id, c.language) else ct.full_name end, r.amount_paise, r.due_date, r.reference, v_biz, c.offer_label), c.language, c.kind = 'offer');
  update public.campaign_steps set status = 'submitted', outbox_message_id = v_id, materialised_at = v_now where id = s.id;
  if c.status = 'approved' then
    update public.campaigns set status = 'running' where id = c.id;
  end if;
  return case v_res ->> 'status' when 'queued' then 'queued' when 'needs_approval' then 'held' else 'blocked' end;
end;
$function$;

CREATE OR REPLACE FUNCTION app.campaign_submit(p_actor uuid, p_message_id uuid, p_tenant uuid, p_lead uuid, p_body text, p_language text, p_template boolean DEFAULT false)
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare
  v_now     timestamptz := app.outbox_now();
  v_text    text := btrim(coalesce(p_body, ''));
  v_lead    public.leads;
  v_contact public.contacts;
  v_sha     text;
  v_old     public.outbox_messages;
  v_hard    text;
  v_body    text;
  v_disc    text;
  v_added   boolean := false;
  v_status  text;
  v_reason  text;
  v_flags   text[];
  v_sched   timestamptz;
  m         public.outbox_messages;
begin
  if p_actor is null or p_message_id is null or p_tenant is null or p_lead is null or char_length(v_text) not between 2 and 3000 or p_language is null or p_language not in ('en', 'te', 'hi', 'kn', 'ta', 'ml', 'mr')
     or not app.text_is_clean(v_text) then
    perform app.campaign_error('invalid');
  end if;
  v_sha := encode(sha256(convert_to(concat_ws('|', p_lead, 'whatsapp', 'campaign_reminder', p_language, 'system', false, false, v_text), 'UTF8')), 'hex');
  select * into v_old from public.outbox_messages x where x.id = p_message_id;
  if found then
    if v_old.tenant_id <> p_tenant or v_old.request_sha256 <> v_sha then
      perform app.campaign_error('conflict');
    end if;
    return app.outbox_row_json(v_old, true);
  end if;
  select * into v_lead from public.leads l where l.id = p_lead and l.tenant_id = p_tenant;
  if not found then
    perform app.campaign_error('reference');
  end if;
  if v_lead.contact_id is not null then
    perform pg_advisory_xact_lock(hashtextextended('outbox:' || v_lead.contact_id::text, 0));
    select * into v_contact from public.contacts c where c.id = v_lead.contact_id and c.tenant_id = p_tenant;
  end if;
  v_body := v_text;
  if v_contact.id is not null and not coalesce(p_template, false) then   -- a template send stores exactly the template's words
    v_disc := case when app.outbox_mention_ai(p_tenant) then app.outbox_disclosure(p_language) end;
    if not exists (select 1 from public.outbox_messages x where x.tenant_id = p_tenant and x.contact_id = v_contact.id and x.disclosure_added and x.status in ('queued', 'needs_approval', 'sent') and not app.message_lost(x.tenant_id, x.id))
       and v_disc is not null and app.outbox_disclosure_in(v_body, p_language) is null then
      v_body := v_body || E'\n\n' || v_disc;
      v_added := true;
    end if;
  end if;
  v_hard := case when v_contact.id is null then (case when app.outbox_switch_on() then 'no_contact' else 'switch_off' end)
                 else app.outbox_hard_block(p_tenant, v_contact, null, v_now) end;
  v_flags := app.outbox_content_flags(v_text);
  if v_hard is not null then
    v_status := 'blocked'; v_reason := v_hard; v_sched := null;
  elsif 'commitment' = any (v_flags) or 'complaint' = any (v_flags) then
    v_status := 'needs_approval'; v_reason := case when 'commitment' = any (v_flags) then 'commitment' else 'complaint' end; v_sched := null;
  else
    v_status := 'queued'; v_reason := 'campaign_approved';
    v_sched := case when app.outbox_in_quiet_hours(v_now, p_tenant) and not app.outbox_active_conversation(p_tenant, p_lead, 'campaign_reminder', v_now) then app.outbox_next_open(v_now, p_tenant) else v_now end;
  end if;
  insert into public.outbox_messages
    (id, tenant_id, lead_id, contact_id, company_id, channel, body, language, category, source, status, reason, flags, model_flagged, uncertain,
     disclosure_added, request_sha256, scheduled_for, created_by, created_at)
  values
    (p_message_id, p_tenant, p_lead, v_contact.id, v_lead.company_id, 'whatsapp', v_body, p_language, 'campaign_reminder', 'system', v_status, v_reason, v_flags,
     false, false, v_added, v_sha, v_sched, p_actor, v_now)
  returning * into m;
  return app.outbox_row_json(m, false);
end;
$function$;

CREATE OR REPLACE FUNCTION app.campaign_issues(p_tenant uuid, p_campaign uuid)
 RETURNS text[]
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  c        public.campaigns;
  t        integrations.wa_templates;
  v_out    text[] := '{}';
  v_fields text[];
  v_word   text;
  v_n      integer;
begin
  select * into c from public.campaigns x where x.tenant_id = p_tenant and x.id = p_campaign;
  select count(*) into v_n from public.campaign_recipients r where r.tenant_id = p_tenant and r.campaign_id = p_campaign;
  if v_n = 0 then
    v_out := array_append(v_out, 'no_recipients');
  elsif v_n > 5000 then
    v_out := array_append(v_out, 'too_many_recipients');
  end if;
  if c.wa_template_id is null then
    v_out := array_append(v_out, 'no_template');
  else
    select * into t from integrations.wa_templates w where w.tenant_id = p_tenant and w.id = c.wa_template_id;
    if not found then
      v_out := array_append(v_out, 'no_template');
    elsif t.status <> 'approved' then
      v_out := array_append(v_out, 'template_not_approved');
    elsif t.language <> c.language then
      v_out := array_append(v_out, 'template_language');
    elsif t.purpose <> (case when c.kind = 'offer' then 'offer' else 'reminder' end) then
      v_out := array_append(v_out, 'template_purpose');
    end if;
  end if;
  if c.kind = 'offer' then
    if c.offer_label is null or app.offer_label_problem(c.offer_label) is not null then
      v_out := array_append(v_out, 'offer_label');
    end if;
    if t.id is not null and c.message_text is distinct from replace(replace(replace(t.body, '{{1}}', '{{name}}'), '{{2}}', '{{business}}'), '{{3}}', '{{label}}') then
      v_out := array_append(v_out, 'text_not_template');
    end if;
  end if;
  v_word := app.campaign_text_check(c.kind, c.message_text);
  if v_word is not null then
    v_out := v_out || v_word;
  end if;
  v_fields := app.campaign_fields(c.message_text);
  if 'amount' = any (v_fields) and exists (select 1 from public.campaign_recipients r where r.tenant_id = p_tenant and r.campaign_id = p_campaign and r.amount_paise is null) then
    v_out := array_append(v_out, 'recipient_missing_amount');
  end if;
  if 'reference' = any (v_fields) and exists (select 1 from public.campaign_recipients r where r.tenant_id = p_tenant and r.campaign_id = p_campaign and r.reference is null) then
    v_out := array_append(v_out, 'recipient_missing_reference');
  end if;
  if not app.campaign_money_kind(c.kind) and exists (select 1 from public.campaign_recipients r where r.tenant_id = p_tenant and r.campaign_id = p_campaign and r.amount_paise is not null) then
    v_out := array_append(v_out, 'amount_not_allowed');
  end if;
  if exists (select 1 from jsonb_array_elements(c.steps) e where app.outbox_in_quiet_hours(((date '2026-01-05' + (e ->> 'time')::time) at time zone 'Asia/Kolkata'), p_tenant)) then
    v_out := array_append(v_out, 'step_in_quiet_hours');
  end if;
  if c.call_after_step is not null and (not app.campaign_money_kind(c.kind) or c.call_after_step > jsonb_array_length(c.steps)) then
    v_out := array_append(v_out, 'call_plan_invalid');
  end if;
  if v_n > 0 and not exists (select 1 from public.campaign_recipients r cross join jsonb_array_elements(c.steps) e
                              where r.tenant_id = p_tenant and r.campaign_id = p_campaign and r.closed_at is null
                                and (((r.due_date + (e ->> 'offset_days')::int) + (e ->> 'time')::time) at time zone 'Asia/Kolkata') > app.outbox_now()) then
    v_out := array_append(v_out, 'no_future_step');
  end if;
  return v_out;
end;
$function$;

CREATE OR REPLACE FUNCTION public.campaign_results(p_tenant_id uuid, p_campaign_id uuid)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  c        public.campaigns;
  v_out    jsonb;
begin
  if auth.uid() is null or p_tenant_id is null or p_campaign_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.campaign_error('deny');
  end if;
  perform app.require_module(p_tenant_id, 'campaigns');
  select * into c from public.campaigns x where x.tenant_id = p_tenant_id and x.id = p_campaign_id;
  if not found then
    perform app.campaign_error('reference');
  end if;
  with st as (
    select s.recipient_id, s.scheduled_for,
           case when s.status = 'planned' then 'planned' when s.status = 'skipped' then 'skipped'
                when m.status = 'needs_approval' then 'held' when m.status = 'queued' then 'waiting'
                when m.status = 'sent' then case when w.status in ('delivered', 'read') then w.status when app.message_lost(s.tenant_id, m.id) then 'failed' else 'sent' end
                when m.status = 'failed' then 'failed' else 'blocked' end as state,
           case when s.status = 'skipped' then s.reason when m.status in ('blocked', 'needs_approval') then m.reason end as why,
           case when not app.message_lost(s.tenant_id, m.id) then m.sent_at end as sent_at
      from public.campaign_steps s
      left join public.outbox_messages m on m.tenant_id = s.tenant_id and m.id = s.outbox_message_id
      left join integrations.wa_message_status w on w.tenant_id = s.tenant_id and w.message_id = s.outbox_message_id
     where s.tenant_id = p_tenant_id and s.campaign_id = p_campaign_id),
  states as (select coalesce(jsonb_object_agg(state, n), '{}'::jsonb) as j from (select state, count(*) as n from st group by state) x),
  reasons as (select coalesce(jsonb_object_agg(why, n), '{}'::jsonb) as j from (select why, count(*) as n from st where why is not null group by why) x),
  days as (select coalesce(jsonb_agg(jsonb_build_object('day', d, 'states', stt) order by d), '[]'::jsonb) as j
             from (select y.d, jsonb_object_agg(y.state, y.n) as stt
                     from (select (scheduled_for at time zone 'Asia/Kolkata')::date as d, state, count(*) as n from st group by 1, 2) y group by y.d) z),
  first_sent as (select r.id, r.lead_id, r.account_id, r.contact_id, r.ledger_scope, r.amount_paise, r.closed_reason, min(st.sent_at) as at
                   from public.campaign_recipients r join st on st.recipient_id = r.id and st.sent_at is not null
                  where r.tenant_id = p_tenant_id and r.campaign_id = p_campaign_id group by r.id),
  settled as (select f.*, (f.closed_reason = 'paid' or (f.account_id is not null and app.recipient_outstanding(p_tenant_id, f.account_id, f.contact_id, f.ledger_scope, app.dues_today()) = 0
                                                         and app.recipient_outstanding(p_tenant_id, f.account_id, f.contact_id, f.ledger_scope, (f.at at time zone 'Asia/Kolkata')::date) > 0)) as paid
                from first_sent f),
  closed as (select coalesce(jsonb_object_agg(closed_reason, n), '{}'::jsonb) as j
               from (select r.closed_reason, count(*) as n from public.campaign_recipients r
                      where r.tenant_id = p_tenant_id and r.campaign_id = p_campaign_id and r.closed_reason is not null group by 1) x),
  calls as (select jsonb_build_object(
                     'open', count(*) filter (where i.status = 'open'), 'done', count(*) filter (where i.status = 'done'),
                     'outcomes', coalesce((select jsonb_object_agg(o.outcome, o.n) from (select i2.outcome, count(*) as n from public.call_list_items i2
                                            where i2.tenant_id = p_tenant_id and i2.campaign_id = p_campaign_id and i2.outcome is not null group by 1) o), '{}'::jsonb)) as j
              from public.call_list_items i where i.tenant_id = p_tenant_id and i.campaign_id = p_campaign_id)
  select jsonb_build_object(
           'campaign_id', c.id, 'status', c.status,
           'recipients', (select count(*) from public.campaign_recipients r where r.tenant_id = p_tenant_id and r.campaign_id = p_campaign_id),
           'by_state', (select j from states), 'by_reason', (select j from reasons), 'by_day', (select j from days),
           'delivered_total', coalesce(((select j from states) ->> 'delivered')::int, 0) + coalesce(((select j from states) ->> 'read')::int, 0),
           'replied', (select count(*) from settled f where app.campaign_replied(p_tenant_id, f.lead_id, f.at)),
           'paid_after_reminder', jsonb_build_object('recipients', (select count(*) from settled where paid), 'amount_paise', (select coalesce(sum(amount_paise), 0) from settled where paid)),
           'closed', (select j from closed), 'calls', (select j from calls))
    into v_out;
  return v_out;
end;
$function$;

CREATE OR REPLACE FUNCTION public.marks_send_begin(p_tenant_id uuid, p_batch_id uuid, p_items jsonb)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  v_uid     uuid := auth.uid();
  v_item    jsonb;
  v_contact public.contacts;
  v_reason  text;
  v_new     integer;
  v_seqs    integer[] := '{}';
  v_blocked integer := 0;
  v_already integer := 0;
  v_status  text;
begin
  if v_uid is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform app.marks_error('deny');
  end if;
  perform app.require_aal2();
  if not app.module_enabled(p_tenant_id, 'programmes') then
    perform app.marks_error('module_off');
  end if;
  if p_batch_id is null or p_items is null or jsonb_typeof(p_items) <> 'array' or jsonb_array_length(p_items) not between 1 and 500 then
    perform app.marks_error('invalid');
  end if;
  for v_item in select * from jsonb_array_elements(p_items) loop
    if jsonb_typeof(v_item) <> 'object' or jsonb_typeof(v_item -> 'seq') is distinct from 'number' or jsonb_typeof(v_item -> 'contact_id') is distinct from 'string'
       or jsonb_typeof(v_item -> 'template_id') is distinct from 'string' or (v_item ->> 'seq') !~ '^[0-9]{1,4}$' or (v_item ->> 'contact_id') !~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' then
      perform app.marks_error('invalid');
    end if;
    select c.* into v_contact from public.contacts c where c.tenant_id = p_tenant_id and c.id = (v_item ->> 'contact_id')::uuid;
    if not found then
      perform app.marks_error('reference');
    end if;
    v_reason := app.marks_blocked_reason(v_contact);
    v_status := case when v_reason is null then 'pending' else 'blocked' end;
    begin
      insert into public.marks_send_log (tenant_id, batch_id, seq, contact_id, template_id, status, reason, approved_by)
      values (p_tenant_id, p_batch_id, (v_item ->> 'seq')::integer, v_contact.id, v_item ->> 'template_id', v_status, v_reason, v_uid)
      on conflict (tenant_id, batch_id, seq) do nothing;
    exception when check_violation then
      perform app.marks_error('invalid');
    end;
    get diagnostics v_new = row_count;
    if v_new = 0 then
      v_already := v_already + 1;
    elsif v_status = 'pending' then
      v_seqs := v_seqs || (v_item ->> 'seq')::integer;
    else
      v_blocked := v_blocked + 1;
    end if;
  end loop;
  return jsonb_build_object('to_send', to_jsonb(v_seqs), 'blocked', v_blocked, 'already', v_already);
end;
$function$;

CREATE OR REPLACE FUNCTION public.marks_send_finish(p_tenant_id uuid, p_batch_id uuid, p_results jsonb)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  v_item jsonb;
  v_n    integer;
  v_done integer := 0;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform app.marks_error('deny');
  end if;
  perform app.require_aal2();
  if not app.module_enabled(p_tenant_id, 'programmes') then
    perform app.marks_error('module_off');
  end if;
  if p_batch_id is null or p_results is null or jsonb_typeof(p_results) <> 'array' or jsonb_array_length(p_results) not between 1 and 500 then
    perform app.marks_error('invalid');
  end if;
  for v_item in select * from jsonb_array_elements(p_results) loop
    if jsonb_typeof(v_item) <> 'object' or jsonb_typeof(v_item -> 'seq') is distinct from 'number' or (v_item ->> 'seq') !~ '^[0-9]{1,4}$'
       or (v_item ->> 'status') is null or (v_item ->> 'status') not in ('sent', 'failed')
       or ((v_item ->> 'status') = 'sent' and (v_item ->> 'reason') is not null)
       or ((v_item ->> 'status') = 'failed' and ((v_item ->> 'reason') is null or (v_item ->> 'reason') not in ('provider_refused', 'provider_unreachable'))) then
      perform app.marks_error('invalid');
    end if;
    update public.marks_send_log l
       set status = v_item ->> 'status',
           reason = case when v_item ->> 'status' = 'failed' then v_item ->> 'reason' end,
           sent_at = case when v_item ->> 'status' = 'sent' then app.outbox_now() end
     where l.tenant_id = p_tenant_id and l.batch_id = p_batch_id and l.seq = (v_item ->> 'seq')::integer and l.status = 'pending';
    get diagnostics v_n = row_count;
    v_done := v_done + v_n;
  end loop;
  return jsonb_build_object('updated', v_done);
end;
$function$;

CREATE OR REPLACE FUNCTION public.privacy_worker_run_retention(p_limit integer DEFAULT 20)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  s privacy.retention_settings;
  v_counts jsonb;
  v_done integer := 0;
  v_now timestamptz := app.outbox_now();
begin
  if not app.is_scheduler() then
    perform app.privacy_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 200 then
    perform app.privacy_error('invalid');
  end if;
  for s in select * from privacy.retention_settings x
            where (x.chats_days is not null or x.voice_days is not null or x.enquiries_days is not null or x.scheduler_days is not null or x.audit_days is not null)
              and (x.last_run_at is null or x.last_run_at <= v_now - interval '1 hour')
            order by x.last_run_at nulls first, x.tenant_id limit p_limit for update skip locked loop
    begin
      v_counts := app.retention_run_tenant(s.tenant_id, s);
      insert into privacy.retention_runs (tenant_id, ran_at, counts) values (s.tenant_id, v_now, v_counts);
      update privacy.retention_settings set last_run_at = v_now where tenant_id = s.tenant_id;
      perform app.write_audit_event(s.tenant_id, 'retention.run', 'retention_settings', s.tenant_id, null, v_counts);
      v_done := v_done + 1;
    exception when others then
      -- one workspace's trouble does not stop the others; it is tried again in an hour
      perform set_config('app.retention_tenant', '', true);
      perform set_config('app.retention_purge', '', true);
      update privacy.retention_settings set last_run_at = v_now where tenant_id = s.tenant_id;
    end;
  end loop;
  return jsonb_build_object('workspaces', v_done);
end;
$function$;

CREATE OR REPLACE FUNCTION public.scheduler_tenants()
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO ''
AS $function$
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if not app.outbox_switch_on() then
    return '[]'::jsonb;
  end if;
  -- a business that switched automatic sending on, and a business with a message its Owner APPROVED that waits to be released (approval is the Owner's consent to send);
  -- never a business that is read-only (its trial ended unpaid) or still waiting for WhatsApp: nothing of theirs is released, reminded, planned or run
  return coalesce((select jsonb_agg(z.tenant_id order by z.tenant_id)
                     from (select s.tenant_id from public.outbox_settings s where s.auto_send_enabled
                           union
                           select m.tenant_id from public.outbox_messages m where m.status = 'queued' and m.reason = 'owner_approved') z
                    where not app.billing_read_only(z.tenant_id)), '[]'::jsonb);
end;
$function$;

do $$
declare
  v_def text := pg_get_functiondef('public.scheduler_campaign_run(uuid, integer)'::regprocedure);
  v_g   text := pg_get_functiondef('app.marks_send_log_guard()'::regprocedure);
  v_k   text := (select pg_get_constraintdef(c.oid) from pg_constraint c where c.conrelid = 'public.platform_flags'::regclass and c.conname = 'platform_flags_key_check');
  v_r   text := (select pg_get_constraintdef(c.oid) from pg_constraint c where c.conrelid = 'public.campaign_steps'::regclass and c.conname = 'campaign_steps_reason_check');
begin
  v_def := replace(v_def, $q$  if not (app.scheduler_tenant_on(p_tenant_id) or app.demo_simulates(p_tenant_id)) or not app.module_enabled(p_tenant_id, 'campaigns') then   -- 998898: a demo business is simulated$q$,
                          $q$  if not app.scheduler_tenant_on(p_tenant_id) or not app.module_enabled(p_tenant_id, 'campaigns') then$q$);
  v_def := replace(v_def, $q$    if not coalesce((select tn.demo from public.tenants tn where tn.id = p_tenant_id), false) then   -- 998898: never calls for a demo business
      v_calls := app.campaign_calls_run(v_uid, p_tenant_id, p_limit);
    end if;$q$, $q$    v_calls := app.campaign_calls_run(v_uid, p_tenant_id, p_limit);$q$);
  execute v_def;
  v_g := replace(v_g, $q$new.status not in ('sent', 'failed', 'simulated')$q$, $q$new.status not in ('sent', 'failed')$q$);
  v_g := replace(v_g, $q$  if tg_op = 'DELETE' and old.template_id like 'absent.%' and current_setting('app.absent_close', true) = 'on' then
    return old;   -- 998898: an absent line goes when its batch is closed (only its counts remain)
  end if;
$q$, '');
  execute v_g;
  execute replace(pg_get_functiondef('public.marks_send_batches(uuid, integer, timestamp with time zone)'::regprocedure), $q$
            union all   -- 998898: a closed absent batch: its counts only
            select a.batch_id, a.started_at, a.approved_by, a.total::bigint, a.sent::bigint, a.blocked::bigint, a.failed::bigint, 0::bigint, to_jsonb(a.templates)
              from workspace.absent_batches a where a.tenant_id = p_tenant_id$q$, '');
  alter table public.platform_flags drop constraint platform_flags_key_check;
  delete from public.platform_flags where key in ('school_messages_real', 'demo_simulations');
  execute 'alter table public.platform_flags add constraint platform_flags_key_check ' || replace(v_k, '''school_messages_real''::text, ''demo_simulations''::text, ', '');
  alter table public.campaign_steps drop constraint campaign_steps_reason_check;
  execute 'alter table public.campaign_steps add constraint campaign_steps_reason_check ' || replace(replace(v_r, ', ''not_available''::text', ''), ', ''stopped''::text', '');
end $$;
drop trigger contacts_message_simulations_forget on public.contacts;
drop function app.message_simulations_forget();
do $$
declare
  v_def text := pg_get_functiondef('app.erase_tenant(public.erasure_requests)'::regprocedure);
  v_blk constant text := $b$  delete from workspace.message_simulations where tenant_id = r.tenant_id;   -- 998898: what a demo business would have sent
  get diagnostics n = row_count;
  v_counts := app.erasure_add(v_counts, 'message_simulations.deleted', n);
$b$;
begin
  if position(v_blk in v_def) = 0 then
    raise exception 'app.erase_tenant is not the 998898 form: nothing rolled back';
  end if;
  execute replace(v_def, v_blk, '');
end $$;
drop function public.message_simulations_list(uuid, uuid, uuid);
drop table workspace.message_simulations;
drop function app.absent_close_batches(uuid, uuid);
drop table workspace.absent_batches;   -- (closed absent batches: counts only; nothing personal is lost)
drop trigger audit_marks_send_log on public.marks_send_log;
create trigger audit_marks_send_log after insert or update on public.marks_send_log for each row execute function app.audit_row_change('marks_send', '');
drop function app.message_simulations_demo_only();
drop function app.demo_simulates(uuid);
drop function app.info_looks_like_marks(text);
drop function app.info_link_problem(text);
drop function app.info_text_without_links(text);
drop function app.info_links(text);
drop function app.info_link_pattern();
alter table public.campaigns drop constraint campaigns_kind_check;
alter table public.campaigns add constraint campaigns_kind_check check (kind in ('payment_due', 'delivery_update', 'fee_due', 'event', 'exam', 'holiday', 'offer'));
alter table public.campaign_steps drop constraint campaign_steps_status_check;
alter table public.campaign_steps add constraint campaign_steps_status_check check (status in ('planned', 'submitted', 'skipped'));
alter table public.marks_send_log drop constraint marks_send_log_status_check;
alter table public.marks_send_log add constraint marks_send_log_status_check check (status in ('pending', 'sent', 'blocked', 'failed'));
alter table public.marks_send_log drop constraint marks_send_log_template_id_check;
alter table public.marks_send_log add constraint marks_send_log_template_id_check check (template_id ~ '^(marks|report_ready)\.(en|te|hi|kn)$');
commit;
