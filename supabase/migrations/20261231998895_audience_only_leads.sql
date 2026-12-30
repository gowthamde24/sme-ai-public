-- campaign audiences are not new leads (30 Dec 2026, planner; the owner's test school showed it): a person put on a campaign list (fee and dues reminders, announcements, offers, recurring
-- reminders: every campaign_recipients_* writer and app.recurring_materialise go through app.contact_lead with source 'campaign') got a NEW lead when they had none, and appeared as a new
-- enquiry everywhere although they never asked anything. The lead row stays (outbox messages hang on a lead), but it is marked:
--   public.leads.audience_only   true only when app.contact_lead INSERTS a lead for source 'campaign'; a person who already has a live lead is untouched, as before
--   public.leads.became_lead_at  the moment such a row became a real lead (it then counts as new from that moment)
-- It becomes a lead (app.lead_became_real, once: false stays false) when the person really asks or staff works on it:
--   an enquiry on the lead (at COMMIT: a deferred trigger, so a STOP that suppresses the contact in the same transaction is seen), except STOP / UNSUBSCRIBE / RESCHEDULE / CANCEL alone,
--   a reaction, a deleted message or the marketing stop button, and never for a suppressed or erased contact; a lead arrival (first / again); an inbound call on the lead; a visit booked for
--   it; a call outcome with real interest (interested, visit booked, order likely, call back later); app.contact_lead asked for the same person by any source but 'campaign' (a form, a portal,
--   an import, "Add one person"); a status change or an assignment by staff (a BEFORE trigger on leads).
-- Not counted or listed while audience_only (each by its LIVE definition, md5-checked below): the Leads list and its counts (and with it "Look at this one first"), the menu's / Today's new
-- enquiries (nav_counts: also counted from became_lead_at), Performance (cohort from became_lead_at), the speed-to-lead report, lead search, the job plans' enquired calls, the outreach batch
-- audience by source, the standing rules' scan, the AI lead-profile seeding. The outbound webhook lead.created and the Slack/Telegram new-lead alert go out exactly ONCE, when the row becomes a
-- lead (triggers on the true -> false change; while audience_only no lead.updated goes out either). Unchanged on purpose: Chats (a sent reminder is a chat), replies and the 24 hour window,
-- follow-ups, the morning number, instant leads and the source cards (arrival based), exports, the developer API.
-- Backfill: existing 'campaign' leads with status new, no owner, not archived and nothing asked become audience_only; no webhook, alert or CRM push fires for it (no trigger reacts to that change).
-- Production on 30 Dec 2026 (read only): campaign leads only in the owner's demo test school: 16, of which 10 would be marked. Way back: docs/releases/rollback-998895-audience-only-leads.sql.

-- patched-in-place-ok: app.contact_lead (started from its LIVE definition read on production on 30 Dec 2026, md5(prosrc) 0f5e171a050a22c8c3356340ab24e0f8)
-- patched-in-place-ok: app.webhook_trg_lead (started from its LIVE definition read on production on 30 Dec 2026, md5(prosrc) a9e4cc8b9ababa4a0f66c9d14a733a7c)
-- patched-in-place-ok: app.notify_trg_lead (started from its LIVE definition read on production on 30 Dec 2026, md5(prosrc) 980eeaa855044d7d9883bd50fa7c576f)
-- patched-in-place-ok: public.lead_desk_page2 (started from its LIVE definition read on production on 30 Dec 2026, md5(prosrc) 28f9aa404cb4ccb90fec87bd3140dc92)
-- patched-in-place-ok: public.nav_counts (started from its LIVE definition read on production on 30 Dec 2026, md5(prosrc) 1ec9b37156fab3cad0aec51c61b28dc3)
-- patched-in-place-ok: public.performance_summary (started from its LIVE definition read on production on 30 Dec 2026, md5(prosrc) 4c55971062bdb5ca8973c603b21a5ebf)
-- patched-in-place-ok: public.outreach_report (started from its LIVE definition read on production on 30 Dec 2026, md5(prosrc) 1921e0fe0247a5b143c6e1adfdac4dfd)
-- patched-in-place-ok: public.lead_search (started from its LIVE definition read on production on 30 Dec 2026, md5(prosrc) 927d7b3d74e8e33e11db8e7552ea9887)
-- patched-in-place-ok: public.job_plan_audience (started from its LIVE definition read on production on 30 Dec 2026, md5(prosrc) 8e43c675a9089d89abd220afa5586e18)
-- patched-in-place-ok: public.outreach_batch_plan (started from its LIVE definition read on production on 30 Dec 2026, md5(prosrc) 646d4c3fbcb70a9b9a7c40d7aac192c7)
-- patched-in-place-ok: public.scheduler_outreach_scan (started from its LIVE definition read on production on 30 Dec 2026, md5(prosrc) 4ac7642731b84d07ef478ffc0429a8f1)
-- patched-in-place-ok: public.lead_profile_unseeded (started from its LIVE definition read on production on 30 Dec 2026, md5(prosrc) 162f9ac768ed9c8134dd530d25cf518a)

do $$
begin
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'contact_lead') is distinct from '0f5e171a050a22c8c3356340ab24e0f8' then
    raise exception '20261231998895: app.contact_lead is not the body this migration started from (md5 0f5e171a...): stopping';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'webhook_trg_lead') is distinct from 'a9e4cc8b9ababa4a0f66c9d14a733a7c' then
    raise exception '20261231998895: app.webhook_trg_lead is not the body this migration started from (md5 a9e4cc8b...): stopping';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'notify_trg_lead') is distinct from '980eeaa855044d7d9883bd50fa7c576f' then
    raise exception '20261231998895: app.notify_trg_lead is not the body this migration started from (md5 980eeaa8...): stopping';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'lead_desk_page2') is distinct from '28f9aa404cb4ccb90fec87bd3140dc92' then
    raise exception '20261231998895: public.lead_desk_page2 is not the body this migration started from (md5 28f9aa40...): stopping';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'nav_counts') is distinct from '1ec9b37156fab3cad0aec51c61b28dc3' then
    raise exception '20261231998895: public.nav_counts is not the body this migration started from (md5 1ec9b371...): stopping';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'performance_summary') is distinct from '4c55971062bdb5ca8973c603b21a5ebf' then
    raise exception '20261231998895: public.performance_summary is not the body this migration started from (md5 4c559710...): stopping';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'outreach_report') is distinct from '1921e0fe0247a5b143c6e1adfdac4dfd' then
    raise exception '20261231998895: public.outreach_report is not the body this migration started from (md5 1921e0fe...): stopping';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'lead_search') is distinct from '927d7b3d74e8e33e11db8e7552ea9887' then
    raise exception '20261231998895: public.lead_search is not the body this migration started from (md5 927d7b3d...): stopping';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'job_plan_audience') is distinct from '8e43c675a9089d89abd220afa5586e18' then
    raise exception '20261231998895: public.job_plan_audience is not the body this migration started from (md5 8e43c675...): stopping';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'outreach_batch_plan') is distinct from '646d4c3fbcb70a9b9a7c40d7aac192c7' then
    raise exception '20261231998895: public.outreach_batch_plan is not the body this migration started from (md5 646d4c3f...): stopping';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'scheduler_outreach_scan') is distinct from '4ac7642731b84d07ef478ffc0429a8f1' then
    raise exception '20261231998895: public.scheduler_outreach_scan is not the body this migration started from (md5 4ac76427...): stopping';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'lead_profile_unseeded') is distinct from '162f9ac768ed9c8134dd530d25cf518a' then
    raise exception '20261231998895: public.lead_profile_unseeded is not the body this migration started from (md5 162f9ac7...): stopping';
  end if;
end $$;

alter table public.leads add column audience_only boolean not null default false;
alter table public.leads add column became_lead_at timestamptz;
comment on column public.leads.audience_only is 'SAFE: a flag. True while the lead only exists because the person was put on a campaign list and never asked anything (998895).';
comment on column public.leads.became_lead_at is 'SAFE: a time. When an audience_only lead became a real lead (998895).';

-- the one way out of audience_only: false stays false (a concurrent second call finds nothing to change)
create function app.lead_became_real(p_tenant uuid, p_lead uuid) returns void
language sql
security definer
set search_path = ''
as $f$
  update public.leads set audience_only = false, became_lead_at = now() where tenant_id = p_tenant and id = p_lead and audience_only
$f$;
revoke all on function app.lead_became_real(uuid, uuid) from public, anon, authenticated, service_role;

-- staff work on it as a lead (a status change, an assignment): a lead now. Only the database's own functions may set the flag (a client cannot hide a lead).
create function app.leads_audience_only_guard() returns trigger
language plpgsql
set search_path = ''
as $f$
begin
  if tg_op = 'INSERT' then
    if new.audience_only and current_user <> 'postgres' then
      raise exception 'audience_only is set by the database only' using errcode = '42501';
    end if;
    return new;
  end if;
  if new.audience_only and not old.audience_only and current_user <> 'postgres' then
    raise exception 'audience_only is set by the database only' using errcode = '42501';
  end if;
  if old.audience_only and new.audience_only and (new.status is distinct from old.status or new.owner_user_id is distinct from old.owner_user_id) then
    new.audience_only := false;
    new.became_lead_at := now();
  end if;
  return new;
end
$f$;
revoke all on function app.leads_audience_only_guard() from public, anon, authenticated, service_role;
create trigger leads_audience_only_guard before insert or update on public.leads for each row execute function app.leads_audience_only_guard();

-- the person really asked: an enquiry (checked at commit), an arrival, an inbound call, a visit, a call outcome with interest
create function app.lead_asked_trg() returns trigger
language plpgsql
security definer
set search_path = ''
as $f$
declare
  v_word text;
begin
  if new.lead_id is null then
    return null;
  end if;
  if tg_table_name = 'enquiries' then
    v_word := upper(btrim(regexp_replace(coalesce(new.body, ''), '[[:punct:][:space:]]+', ' ', 'g')));
    if v_word in ('STOP', 'STOP ALL', 'UNSUBSCRIBE', 'RESCHEDULE', 'CANCEL') or new.body in ('[reaction]', '[revoke]', '[button marketing stop]') then
      return null;   -- a stop, a reply to a visit message, a reaction, a deleted message: not asking anything
    end if;
    if exists (select 1 from public.leads l join public.contacts c on c.tenant_id = l.tenant_id and c.id = l.contact_id
                where l.tenant_id = new.tenant_id and l.id = new.lead_id and (c.suppressed_at is not null or c.erased_at is not null)) then
      return null;   -- stopped (also by the STOP of this very message, seen at commit) or erased: never a new lead
    end if;
  elsif tg_table_name = 'lead_arrivals' then   -- (each table's own column, read only for that table: plpgsql does not short-circuit a field of another table)
    if new.kind not in ('first', 'again') then
      return null;
    end if;
  elsif tg_table_name = 'phone_calls' then
    if new.direction is distinct from 'inbound' then
      return null;
    end if;
  elsif tg_table_name = 'outcomes' then
    if new.category is null or new.category not in ('interested', 'visit_booked', 'order_likely', 'call_back_later') then
      return null;
    end if;
  end if;
  perform app.lead_became_real(new.tenant_id, new.lead_id);
  return null;
end
$f$;
revoke all on function app.lead_asked_trg() from public, anon, authenticated, service_role;
create constraint trigger enquiries_lead_asked after insert on public.enquiries deferrable initially deferred for each row execute function app.lead_asked_trg();
create trigger lead_arrivals_lead_asked after insert on public.lead_arrivals for each row execute function app.lead_asked_trg();
create trigger phone_calls_lead_asked after insert or update of lead_id on public.phone_calls for each row execute function app.lead_asked_trg();
create trigger store_visits_lead_asked after insert on public.store_visits for each row execute function app.lead_asked_trg();
create trigger outcomes_lead_asked after insert or update of category on public.outcomes for each row execute function app.lead_asked_trg();

-- lead.created and the new-lead alert: once, at the true -> false change (plain AFTER UPDATE with WHEN: an UPDATE OF column trigger would miss a change made by the BEFORE trigger)
create function app.webhook_trg_lead_became() returns trigger
language plpgsql
set search_path = ''
as $f$
begin
  perform app.webhook_enqueue(new.tenant_id, 'lead.created', 'lead', new.id);
  return new;
end
$f$;
revoke all on function app.webhook_trg_lead_became() from public, anon, authenticated, service_role;
create trigger webhook_lead_became after update on public.leads for each row when (old.audience_only and not new.audience_only) execute function app.webhook_trg_lead_became();
create trigger notify_lead_became after update on public.leads for each row when (old.audience_only and not new.audience_only) execute function app.notify_trg_lead();

CREATE OR REPLACE FUNCTION app.contact_lead(p_tenant uuid, p_contact uuid, p_source text DEFAULT NULL::text)
 RETURNS uuid
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  v_lead    uuid;
  v_company uuid;
  v_new     uuid := gen_random_uuid();
begin
  select l.id into v_lead from public.leads l where l.tenant_id = p_tenant and l.contact_id = p_contact and l.archived_at is null order by l.created_at desc, l.id desc limit 1;
  if v_lead is not null then
    if p_source is distinct from 'campaign' then
      perform app.lead_became_real(p_tenant, v_lead);   -- 998895: asked for by anything but a campaign list: a lead now
    end if;
    return v_lead;
  end if;
  select c.company_id into v_company from public.contacts c where c.tenant_id = p_tenant and c.id = p_contact and c.erased_at is null;
  if not found then
    return null;
  end if;
  if v_company is null then
    insert into public.companies (id, tenant_id, name, created_via) values (v_new, p_tenant, 'Enquiry ' || substr(replace(v_new::text, '-', ''), 1, 6), 'agent');
    update public.contacts set company_id = v_new where id = p_contact and tenant_id = p_tenant;
    v_company := v_new;
  end if;
  insert into public.leads (tenant_id, company_id, contact_id, source, audience_only) values (p_tenant, v_company, p_contact, p_source, p_source = 'campaign') returning id into v_lead;   -- 998895
  return v_lead;
end;
$function$;

CREATE OR REPLACE FUNCTION app.webhook_trg_lead()
 RETURNS trigger
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
begin
  if new.audience_only then
    return new;   -- 998895: not a lead yet (on a campaign list only): nothing goes out
  end if;
  if tg_op = 'UPDATE' and old.audience_only then
    return new;   -- 998895: it became a lead in this change: lead.created goes out once (trigger webhook_lead_became), not lead.updated
  end if;
  perform app.webhook_enqueue(new.tenant_id, case tg_op when 'INSERT' then 'lead.created' else 'lead.updated' end, 'lead', new.id);
  return new;
end;
$function$;

CREATE OR REPLACE FUNCTION app.notify_trg_lead()
 RETURNS trigger
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
begin
  if not coalesce(new.is_test, false) and not new.audience_only then   -- 998895: alerted once, when it becomes a lead
    perform app.notify_enqueue(new.tenant_id, 'new_lead', 'lead', new.id);
  end if;
  return new;
end;
$function$;

CREATE OR REPLACE FUNCTION public.lead_desk_page2(p_tenant_id uuid, p_limit integer, p_cursor_at timestamp with time zone, p_cursor_id uuid, p_offset integer, p_include_archived boolean, p_status text, p_source text, p_urgency text, p_from timestamp with time zone, p_to timestamp with time zone, p_q text, p_new boolean, p_junk text)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  v_uid    uuid := auth.uid();
  v_limit  integer := least(greatest(coalesce(p_limit, 50), 1), 100);
  v_full   boolean;
  v_like   text;
  v_digits text;
  v_items  jsonb;
  v_more   boolean;
  v_total  bigint;
  v_counts jsonb;
begin
  if v_uid is null or p_tenant_id is null or not app.is_tenant_member(p_tenant_id) then
    perform app.lead_error('deny');
  end if;
  if (p_status is not null and p_status not in ('new', 'in_review', 'qualified', 'disqualified')) or (p_urgency is not null and p_urgency not in ('low', 'normal', 'high'))
     or (p_junk is not null and p_junk not in ('only', 'hide')) or (p_q is not null and char_length(p_q) > 100)
     or (p_offset is not null and (p_offset < 0 or p_offset > 10000)) or (p_offset is not null and p_cursor_at is not null)
     or ((p_cursor_at is null) <> (p_cursor_id is null)) then
    perform app.lead_error('invalid');
  end if;
  v_full := app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]);
  if p_q is not null and btrim(p_q) <> '' then
    v_like := '%' || replace(replace(replace(btrim(p_q), '\', '\\'), '%', '\%'), '_', '\_') || '%';
    v_digits := regexp_replace(p_q, '[^0-9]', '', 'g');
    if char_length(v_digits) < 4 then
      v_digits := null;
    end if;
  end if;
  -- ONE statement (the function is stable and runs read-only): `base` = every filter but the status, the cursor and the offset, read once; the counts, the total and the page come from it
  with base as materialized (
    select l.id as lead_id, l.created_at, l.status::text as status
      from public.leads l
      left join public.lead_profiles p on p.tenant_id = l.tenant_id and p.lead_id = l.id
      left join public.contacts c on c.tenant_id = l.tenant_id and c.id = l.contact_id
     where l.tenant_id = p_tenant_id
       and (p_include_archived or l.archived_at is null)
       and not l.audience_only   -- 998895: on a campaign list only, never asked anything
       and (p_source is null or l.source = p_source)
       and (p_urgency is null or p.urgency = p_urgency)
       and (p_from is null or l.created_at >= p_from)
       and (p_to is null or l.created_at < p_to)
       and (p_new is not true or p.id is null or not (v_uid = any (p.opened_by)))
       and (p_junk is null or (p_junk = 'only' and p.junk_reason is not null) or (p_junk = 'hide' and p.junk_reason is null))
       and (v_like is null
            or c.full_name ilike v_like or c.email ilike v_like or c.phone ilike v_like or p.need ilike v_like or p.area ilike v_like or p.city ilike v_like
            or (v_digits is not null and regexp_replace(coalesce(c.phone, ''), '[^0-9]', '', 'g') like '%' || v_digits || '%')
            or (v_full and exists (select 1 from public.lead_arrivals a where a.tenant_id = l.tenant_id and a.lead_id = l.id and a.message ilike v_like)))
  ), page as (
    select b.lead_id, b.created_at
      from base b
     where (p_status is null or b.status = p_status)
       and (p_cursor_at is null or (b.created_at, b.lead_id) < (p_cursor_at, p_cursor_id))
     order by b.created_at desc, b.lead_id desc
     offset coalesce(p_offset, 0)
     limit v_limit + 1
  ), shown as (select * from page order by created_at desc, lead_id desc limit v_limit)
  select (select coalesce(jsonb_agg(app.lead_desk_json(l, p, c, v_uid, v_full) order by l.created_at desc, l.id desc), '[]'::jsonb)
            from shown s
            join public.leads l on l.tenant_id = p_tenant_id and l.id = s.lead_id
            left join public.lead_profiles p on p.tenant_id = l.tenant_id and p.lead_id = l.id
            left join public.contacts c on c.tenant_id = l.tenant_id and c.id = l.contact_id),
         (select count(*) from page) > v_limit,
         (select count(*) from base b where p_status is null or b.status = p_status),
         (select jsonb_build_object(
                   'all', count(*),
                   'new', count(*) filter (where b.status = 'new'),
                   'in_review', count(*) filter (where b.status = 'in_review'),
                   'qualified', count(*) filter (where b.status = 'qualified'),
                   'disqualified', count(*) filter (where b.status = 'disqualified'))
            from base b)
    into v_items, v_more, v_total, v_counts;
  return jsonb_build_object('items', v_items, 'more', v_more, 'total', v_total, 'counts', v_counts);
end;
$function$;

CREATE OR REPLACE FUNCTION public.nav_counts(p_tenant_id uuid)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  v_owner  boolean;
  v_admin  boolean;   -- Owner or Admin
  v_writer boolean;   -- Owner, Admin or Sales
  v_today  date := app.quote_today();   -- the India date
  v_needs  integer;
  v_out    jsonb;
  v_quotes    boolean;   -- the quotes / materials parts (asked once each, only for the Owner and an Admin)
  v_materials boolean;
  v_tasks_running bigint;
  v_tasks_planned bigint;
  v_tasks_paused  bigint;
  v_batches_running bigint;
  v_batches_planned bigint;
  v_summary jsonb;
  v_asked   uuid[];
  v_numbers jsonb;
  v_repeats integer;   -- the visit requests that only repeat another one (null = not counted: fewer than two things wait)
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_tenant_member(p_tenant_id) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  v_owner  := app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]);
  v_admin  := app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]);
  v_writer := app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]);

  -- fast-reads (998891): the parts are asked once each, and tasks and calling plans are counted in one pass each (the same rules, the same role gates)
  if v_admin then
    v_quotes    := app.module_enabled(p_tenant_id, 'quotes');
    v_materials := app.module_enabled(p_tenant_id, 'materials');
  end if;
  select count(*) filter (where k.status = 'running'),
         count(*) filter (where v_owner and k.status = 'planned' and k.origin = 'screen' and not app.plan_is_empty(k)),
         count(*) filter (where v_admin and k.status = 'paused' and k.pause_reason in ('cap', 'daily_limit'))
    into v_tasks_running, v_tasks_planned, v_tasks_paused
    from public.tasks k where k.tenant_id = p_tenant_id;
  select count(*) filter (where v_admin and b.status = 'running'),
         count(*) filter (where v_owner and b.status = 'planned')
    into v_batches_running, v_batches_planned
    from public.outreach_batches b where b.tenant_id = p_tenant_id;

  -- Today's own number (its role rules inside); the Lead Finder's prospects are NOT in it (the web adds them)
  v_summary := public.today_summary(p_tenant_id);
  v_needs := ((v_summary -> 'cards' ->> 'waiting'))::integer;

  -- fast-reads (998891): how many visit requests only repeat another one, as the API counted them with a second Today read (app/today/routes.py _rows_not_calls, service.visit_repeats): when two things or more
  -- wait, the visit requests from ONE kept number (call_back_numbers_for, as the caller: its roles, its expiry) for the same minute are one row. A call without a kept number is a person of its own.
  -- Fewer than two visit requests: 0. The ref is read as the API reads it (str(): a missing one is 'None'). needs_you stays the gross count; the API subtracts.
  if v_needs >= 2 then
    select array_agg((x -> 'target' ->> 'id')::uuid) into v_asked
      from jsonb_array_elements(v_summary -> 'needs_you') x
     where x ->> 'kind' = 'visit_requested' and x -> 'target' ->> 'type' = 'phone_call';
    if coalesce(cardinality(v_asked), 0) < 2 then
      v_repeats := 0;
    else
      begin
        v_numbers := public.call_back_numbers_for(p_tenant_id, v_asked);
      exception when others then
        v_numbers := '[]'::jsonb;   -- the API's read gives no numbers then (a Viewer, for one)
      end;
      select count(*) - count(distinct (k.phone, k.minute)) into v_repeats
        from (select z.phone, left(coalesce(x ->> 'ref', 'None'), 16) as minute
                from jsonb_array_elements(v_summary -> 'needs_you') x
                join lateral (select y ->> 'phone' as phone from jsonb_array_elements(v_numbers) y where y ->> 'call_id' = x -> 'target' ->> 'id' limit 1) z on true
               where x ->> 'kind' = 'visit_requested' and x -> 'target' ->> 'type' = 'phone_call') k;
    end if;
  end if;

  v_out := jsonb_build_object(
    'needs_you', v_needs,   -- the gross count, as before: the API subtracts visit_repeats (an API of before this file ignores the key and subtracts by itself)
    'visit_repeats', v_repeats,

    'prospects_needing_owner', case when v_writer and app.module_enabled(p_tenant_id, 'lead_finder') and app.entitled(p_tenant_id, 'lead_finder') then
        (select count(*) from public.prospects p where p.tenant_id = p_tenant_id and p.status = 'needs_owner' and (p.ask_after is null or p.ask_after <= now()))::integer end,

    -- arrived in the last 7 days, not archived, not junk, and THIS person has not opened it (lead_profiles.opened_by: POST /leads/{id}/seen)
    'new_leads', case when v_writer then
        (select count(*) from public.leads l
           left join public.lead_profiles lp on lp.tenant_id = l.tenant_id and lp.lead_id = l.id
          where l.tenant_id = p_tenant_id and l.archived_at is null and not l.is_test and not l.audience_only and l.status in ('new', 'in_review') and coalesce(l.became_lead_at, l.created_at) >= now() - interval '7 days'
            and (lp.id is null or (lp.junk_reason is null and not (auth.uid() = any (coalesce(lp.opened_by, '{}'::uuid[])))))
        )::integer end,

    'live_calls', case when v_writer then
        (select count(*) from public.phone_calls c where c.tenant_id = p_tenant_id and c.state in ('queued', 'ringing', 'in_progress') and c.ended_at is null
            and c.created_at >= now() - interval '1 day')::integer end,

    -- a WhatsApp conversation whose last inbound message is newer than the workspace's read mark (the rule of conversation_list)
    'unread_chats', case when v_writer then
        (select count(*) from (
            select e.lead_id, max(e.received_at) as last_in from public.enquiries e
             where e.tenant_id = p_tenant_id and e.channel in ('whatsapp', 'instagram') and e.lead_id is not null and e.body is distinct from '[revoke]' group by e.lead_id) x
           join public.leads l on l.tenant_id = p_tenant_id and l.id = x.lead_id and l.archived_at is null
           join public.contacts c on c.tenant_id = l.tenant_id and c.id = l.contact_id and c.erased_at is null
           left join integrations.wa_conversation_state s on s.tenant_id = p_tenant_id and s.lead_id = x.lead_id
          where x.last_in > coalesce(greatest(s.last_read_at, (select max(p.sent_at) from integrations.wa_phone_messages p where p.tenant_id = p_tenant_id and p.lead_id = x.lead_id)), '-infinity'::timestamptz))::integer end,

    -- follow-up drafts waiting for a decision (the honest database count: the due list itself runs the cadence engine in the API); capped at 99, the web shows "99+"
    'followups_due', case when v_writer then
        least(99, (select count(*) from public.followup_drafts d where d.tenant_id = p_tenant_id and d.status = 'draft'))::integer end,

    'visits_today', case when app.module_enabled(p_tenant_id, 'visits') then
        (select count(*) from public.store_visits v where v.tenant_id = p_tenant_id and v.visit_date = v_today and v.status in ('booked', 'confirmed', 'arrived'))::integer end,

    'quotes_waiting', case when v_admin and (v_quotes or v_materials) then
        ((case when v_quotes then (select count(*) from public.quotes q where q.tenant_id = p_tenant_id and q.status = 'draft') else 0 end)
         + (case when v_materials then (select count(*) from public.material_quotes m where m.tenant_id = p_tenant_id and m.status = 'draft') else 0 end))::integer end,

    -- helpers busy right now: agent runs (the Owner and an Admin see everyone's, others their own, as RLS), tasks and calling plans running, Lead Finder searches under way
    'ai_team_working',
        ((select count(*) from public.agent_runs r where r.tenant_id = p_tenant_id and r.status = 'running' and r.expires_at > now() and (v_admin or r.started_by = auth.uid()))
         + v_tasks_running
         + (case when v_admin then v_batches_running else 0 end)
         + (case when v_writer then (select count(*) from public.prospect_searches ps where ps.tenant_id = p_tenant_id and ps.state = 'approved') else 0 end))::integer,

    -- this billing period's call minutes (top-ups included; total null = no ceiling, pay as you go)
    'call_minutes', case when v_admin then
        jsonb_build_object('used', round(coalesce(app.billing_used(p_tenant_id, 'call_minutes'), 0) / 60.0)::integer,
                           'total', (select (a / 60)::integer from (select app.billing_allowance(p_tenant_id, 'call_minutes') as a) z)) end,

    -- this month's AI spend and allowance in paise (owner, 5 Nov 2026: shown in the sidebar's meter; Owner and Admin only)
    'ai_usage', case when v_admin then
        jsonb_build_object('used_paise', round(coalesce(app.agent_month_spend(p_tenant_id), 0) / 10000.0)::bigint,
                           'allowance_paise', (select (a / 10000)::bigint from (select app.ai_monthly_allowance(p_tenant_id) as a) z),
                           'period', 'month') end,

    'lead_desk_waiting',
        (case when v_owner then app.ask_first_count(p_tenant_id) + v_batches_planned
                              + v_tasks_planned else 0 end)
      + (case when v_admin then (select count(distinct i.batch_id) from public.outreach_items i where i.tenant_id = p_tenant_id and i.batch_id is not null and i.status = 'waiting'
                                   and i.next_action = 'call' and i.attempts >= 1 and i.last_result = 'connected' and i.next_at <= now())
                              + (select count(*) from public.outreach_rules r where r.tenant_id = p_tenant_id and not r.active and r.paused_reason in ('cap_calls', 'cap_minutes'))
                              + v_tasks_paused else 0 end)
      + (case when v_writer then (select count(*) from public.outreach_handoffs h where h.tenant_id = p_tenant_id and h.acted_at is null and h.reminder_sent_at is null
                                   and (v_admin or h.assigned_to = auth.uid())) else 0 end),
    'plan', (select t.plan from public.tenants t where t.id = p_tenant_id),
    'as_of', now()
  );
  return v_out;
end;
$function$;

CREATE OR REPLACE FUNCTION public.performance_summary(p_tenant_id uuid, p_days integer, p_include_test boolean DEFAULT false)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE
 SET search_path TO ''
AS $function$
declare
  v_from  timestamptz;
  v_limit constant integer := 3;
  v_out   jsonb;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_days is null or p_days not in (7, 30, 90) or p_include_test is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_from := now() - make_interval(days => p_days);
  with real_calls as (
    select c.id, c.lead_id, c.direction, c.created_at, c.answered_at, c.category, c.qualification
      from public.phone_calls c
     where c.tenant_id = p_tenant_id and c.state not in ('queued', 'ringing', 'in_progress', 'refused', 'cancelled') and (p_include_test or not (c.sandbox or c.simulated))
  ), period as (
    select * from real_calls where created_at >= v_from
  ), cohort as (
    select l.id, coalesce(l.became_lead_at, l.created_at) as created_at from public.leads l where l.tenant_id = p_tenant_id and not l.audience_only and coalesce(l.became_lead_at, l.created_at) >= v_from
  ), per_lead as (
    select k.id, k.created_at,
           (select min(r.created_at) from real_calls r where r.lead_id = k.id and r.direction = 'outbound') as first_dial,
           exists (select 1 from real_calls r where r.lead_id = k.id and r.answered_at is not null) as was_answered,
           exists (select 1 from real_calls r where r.lead_id = k.id and r.answered_at is not null and (case when r.qualification is not null then r.qualification = 'qualified' else coalesce(r.category in ('interested', 'visit_booked', 'order_likely'), false) end)) as was_qualified,
           exists (select 1 from real_calls r where r.lead_id = k.id and r.category = 'visit_booked') as visit_booked,
           (select min(r.created_at) from real_calls r where r.lead_id = k.id and r.answered_at is not null) as first_answer
      from cohort k
  ), attempts as (
    select p.id, (select count(*) from real_calls r where r.lead_id = p.id and r.direction = 'outbound' and r.created_at <= p.first_answer)::numeric as n
      from per_lead p where p.first_answer is not null
  ), never as (
    select r.lead_id from real_calls r
     where r.lead_id is not null and r.direction = 'outbound' and r.lead_id in (select p.lead_id from period p where p.lead_id is not null and p.direction = 'outbound')
     group by r.lead_id
    having count(*) >= v_limit and bool_and(r.answered_at is null)
       and not exists (select 1 from real_calls q where q.lead_id = r.lead_id and q.answered_at is not null)
  ), days as (
    select d::date as day from generate_series((now() at time zone 'Asia/Kolkata')::date - (p_days - 1), (now() at time zone 'Asia/Kolkata')::date, interval '1 day') d
  ), hours as (
    select h from generate_series(0, 23) h
  )
  select jsonb_build_object(
    'days', p_days, 'include_test', p_include_test, 'attempt_limit', v_limit,
    'calls', jsonb_build_object(
      'total', (select count(*) from period), 'answered', (select count(*) from period where answered_at is not null),
      'qualified', (select count(*) from period where answered_at is not null and (case when qualification is not null then qualification = 'qualified' else coalesce(category in ('interested', 'visit_booked', 'order_likely'), false) end)),
      'callbacks', (select count(*) from period where answered_at is not null and category = 'call_back_later'),
      'answer_rate', (select round(count(*) filter (where answered_at is not null)::numeric / nullif(count(*), 0), 4) from period where direction = 'outbound'),
      'qualified_rate', (select round(count(*) filter (where (case when qualification is not null then qualification = 'qualified' else coalesce(category in ('interested', 'visit_booked', 'order_likely'), false) end))::numeric / nullif(count(*), 0), 4) from period where answered_at is not null))
      -- only when an answered call has a result: the API that is running while this is applied refuses a key it does not know
      || case when exists (select 1 from period where answered_at is not null and qualification is not null) then jsonb_build_object('qualification', jsonb_build_object(
           'qualified', (select count(*) from period where answered_at is not null and qualification = 'qualified'),
           'rejected', (select count(*) from period where answered_at is not null and qualification = 'rejected'),
           'unclear', (select count(*) from period where answered_at is not null and qualification = 'unclear'))) else '{}'::jsonb end,
    'never_reached', (select count(*) from never),
    'speed_to_first_call_median_s', (select round((percentile_cont(0.5) within group (order by greatest(0, extract(epoch from p.first_dial - p.created_at))))::numeric) from per_lead p where p.first_dial is not null),
    'avg_attempts_to_reach', (select round(avg(n), 2) from attempts),
    'funnel', jsonb_build_object(
      'received', (select count(*) from per_lead), 'dialed', (select count(*) from per_lead where first_dial is not null), 'answered', (select count(*) from per_lead where was_answered),
      'qualified', (select count(*) from per_lead where was_qualified), 'visit_booked', (select count(*) from per_lead where visit_booked)),
    'by_day', (select coalesce(jsonb_agg(jsonb_build_object(
        'day', d.day, 'calls', (select count(*) from period x where (x.created_at at time zone 'Asia/Kolkata')::date = d.day),
        'answered', (select count(*) from period x where (x.created_at at time zone 'Asia/Kolkata')::date = d.day and x.answered_at is not null),
        'qualified', (select count(*) from period x where (x.created_at at time zone 'Asia/Kolkata')::date = d.day and x.answered_at is not null and (case when x.qualification is not null then x.qualification = 'qualified' else coalesce(x.category in ('interested', 'visit_booked', 'order_likely'), false) end))) order by d.day), '[]'::jsonb) from days d),
    'by_hour', (select jsonb_agg(jsonb_build_object(
        'hour', k.h, 'calls', (select count(*) from period x where extract(hour from x.created_at at time zone 'Asia/Kolkata')::integer = k.h),
        'answered', (select count(*) from period x where extract(hour from x.created_at at time zone 'Asia/Kolkata')::integer = k.h and x.answered_at is not null)) order by k.h) from hours k)
  ) into v_out;
  return v_out;
end;
$function$;

CREATE OR REPLACE FUNCTION public.outreach_report(p_tenant_id uuid, p_from date, p_to date)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  v_today date := (app.outbox_now() at time zone 'Asia/Kolkata')::date;
  v_from  date := coalesce(p_from, v_today - 29);
  v_to    date := coalesce(p_to, v_today);
  v_pol   jsonb;
  v_raw   jsonb;
  v_rows  jsonb;
  v_total jsonb;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales', 'viewer']::public.app_role[]) then
    perform app.outreach_error('deny');
  end if;
  if v_to < v_from or v_to - v_from > 366 then
    perform app.outreach_error('invalid');
  end if;
  v_pol := app.outreach_pol(p_tenant_id);
  -- one row per LEAD that arrived in the window (every lead of a source counts, called or not), with what the outreach did for it
  select coalesce(jsonb_agg(to_jsonb(g)), '[]'::jsonb) into v_raw from (
    select coalesce(l.source, '(none)') as source,
           count(*) as leads,
           percentile_cont(0.5) within group (order by it.ft_s) filter (where it.ft_s is not null) as ft,
           coalesce(sum(att.calls), 0)::bigint as calls,
           coalesce(sum(att.connected), 0)::bigint as connected,
           count(*) filter (where it.interested)::bigint as interested,
           coalesce(sum(bk.bookings), 0)::bigint as bookings,
           coalesce(sum(att.minutes), 0)::numeric as minutes,
           (coalesce(max(sc.cost_per_lead_paise), 0) * count(*))::bigint as lead_cost
      from public.leads l
      left join lateral (select min(extract(epoch from (i.first_touch_at - i.arrival_at))) filter (where i.first_touch_at is not null) as ft_s,
                                count(*) filter (where i.reason = 'interested') > 0 as interested
                           from public.outreach_items i where i.tenant_id = l.tenant_id and i.lead_id = l.id and i.status <> 'skipped') it on true
      left join lateral (select count(*) filter (where a.channel = 'call') as calls,
                                count(*) filter (where a.channel = 'call' and a.result = 'connected') as connected,
                                coalesce(sum(a.minutes), 0) as minutes
                           from public.outreach_attempts a join public.outreach_items i on i.tenant_id = a.tenant_id and i.id = a.item_id
                          where i.tenant_id = l.tenant_id and i.lead_id = l.id) att on true
      left join lateral (select count(*) as bookings
                           from public.outcomes oc
                           join public.outreach_attempts a on a.tenant_id = oc.tenant_id and a.id = oc.source_id
                           join public.outreach_items i on i.tenant_id = a.tenant_id and i.id = a.item_id
                          where i.tenant_id = l.tenant_id and i.lead_id = l.id and oc.category = 'visit_booked') bk on true
      left join public.lead_source_costs sc on sc.tenant_id = l.tenant_id and sc.source = l.source
     where l.tenant_id = p_tenant_id and l.archived_at is null and not l.is_test and not l.audience_only and (l.created_at at time zone 'Asia/Kolkata')::date between v_from and v_to
     group by coalesce(l.source, '(none)')) g;
  select coalesce(jsonb_agg(jsonb_build_object(
           'source', r.source, 'leads', r.leads, 'first_touch_median_seconds', round(r.ft)::bigint, 'calls', r.calls,
           'connected_rate', case when r.calls > 0 then round(r.connected::numeric / r.calls, 3) else 0 end,
           'interested_pct', case when r.connected > 0 then round(100.0 * r.interested / r.connected, 1) else 0 end,
           'bookings', r.bookings, 'call_cost_paise', round(r.minutes * (v_pol ->> 'call_paise_per_minute')::numeric)::bigint, 'lead_cost_paise', r.lead_cost,
           'cost_per_booking_paise', case when r.bookings > 0 then round((r.minutes * (v_pol ->> 'call_paise_per_minute')::numeric + r.lead_cost) / r.bookings)::bigint end) order by r.source), '[]'::jsonb)
    into v_rows from jsonb_to_recordset(v_raw) as r(source text, leads bigint, ft numeric, calls bigint, connected bigint, interested bigint, bookings bigint, minutes numeric, lead_cost bigint);
  select jsonb_build_object(
           'leads', coalesce(sum(r.leads), 0), 'calls', coalesce(sum(r.calls), 0),
           'connected_rate', case when sum(r.calls) > 0 then round(sum(r.connected)::numeric / sum(r.calls), 3) else 0 end,
           'interested_pct', case when sum(r.connected) > 0 then round(100.0 * sum(r.interested) / sum(r.connected), 1) else 0 end,
           'bookings', coalesce(sum(r.bookings), 0), 'call_cost_paise', round(coalesce(sum(r.minutes), 0) * (v_pol ->> 'call_paise_per_minute')::numeric)::bigint, 'lead_cost_paise', coalesce(sum(r.lead_cost), 0),
           'cost_per_booking_paise', case when sum(r.bookings) > 0 then round((coalesce(sum(r.minutes), 0) * (v_pol ->> 'call_paise_per_minute')::numeric + coalesce(sum(r.lead_cost), 0)) / sum(r.bookings))::bigint end)
    into v_total from jsonb_to_recordset(v_raw) as r(source text, leads bigint, ft numeric, calls bigint, connected bigint, interested bigint, bookings bigint, minutes numeric, lead_cost bigint);
  return jsonb_build_object('from_day', v_from, 'to_day', v_to, 'by_source', v_rows, 'total', v_total);
end;
$function$;

CREATE OR REPLACE FUNCTION public.lead_search(p_tenant_id uuid, p_q text, p_limit integer DEFAULT 20, p_after_created_at timestamp with time zone DEFAULT NULL::timestamp with time zone, p_after_id uuid DEFAULT NULL::uuid)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE
 SET search_path TO ''
AS $function$
declare
  v_q      text := btrim(coalesce(p_q, ''));
  v_digits text := regexp_replace(btrim(coalesce(p_q, '')), '[^0-9]', '', 'g');
  v_phone  boolean;
  v_like   text;
  v_out    jsonb;
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_tenant_member(p_tenant_id) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  v_phone := v_q ~ '^[0-9 +().-]+$' and char_length(v_digits) >= 4;
  if char_length(v_q) < 2 or char_length(v_q) > 60 or p_limit is null or p_limit not between 1 and 50 or not app.text_is_clean(v_q) or (v_digits <> '' and not v_phone and v_q ~ '^[0-9 +().-]+$')
     or ((p_after_created_at is null) <> (p_after_id is null)) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_like := '%' || replace(replace(replace(v_q, '\', '\\'), '%', '\%'), '_', '\_') || '%';
  select coalesce(jsonb_agg(r.j order by r.created_at desc, r.id desc), '[]'::jsonb) into v_out
    from (
      select l.id, l.created_at,
             jsonb_build_object('lead_id', l.id, 'company', c.name, 'city', c.city, 'contact_name', k.full_name,
                                'phone_last4', case when k.phone is null then null else right(regexp_replace(k.phone, '[^0-9]', '', 'g'), 4) end,
                                'created_at', l.created_at) as j
        from public.leads l
        left join public.companies c on c.tenant_id = l.tenant_id and c.id = l.company_id
        left join public.contacts k on k.tenant_id = l.tenant_id and k.id = l.contact_id
       where l.tenant_id = p_tenant_id and l.archived_at is null and not l.audience_only
         and (case when v_phone then k.phone is not null and right(regexp_replace(k.phone, '[^0-9]', '', 'g'), char_length(v_digits)) = v_digits
                   else c.name ilike v_like escape '\' or k.full_name ilike v_like escape '\' end)
         and (p_after_created_at is null or (l.created_at, l.id) < (p_after_created_at, p_after_id))
       order by l.created_at desc, l.id desc
       limit p_limit
    ) r;
  return v_out;
end;
$function$;

CREATE OR REPLACE FUNCTION public.job_plan_audience(p_tenant_id uuid, p_basis text)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  v_limit integer;
  v_out   jsonb;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.jobs_error('deny');
  end if;
  if p_basis is null or p_basis not in ('enquired_calls', 'consented_messages', 'said_yes_offer') then
    perform app.jobs_error('invalid');
  end if;
  select case when jsonb_typeof(s.settings -> 'max_calls_per_customer_per_week') = 'number' then greatest(1, (s.settings ->> 'max_calls_per_customer_per_week')::integer) end into v_limit
    from public.call_settings s where s.tenant_id = p_tenant_id and s.campaign_id is null;
  v_limit := coalesce(v_limit, 1);
  with recent as (   -- only these can have a request of the last 7 days: the proof itself is asked for each of them below
    select a.contact_id from public.lead_arrivals a where a.tenant_id = p_tenant_id and a.contact_id is not null and a.received_at > app.outbox_now() - interval '7 days'
    union select l.contact_id from public.leads l where l.tenant_id = p_tenant_id and l.contact_id is not null and not l.audience_only and l.created_at > app.outbox_now() - interval '7 days'
    union select e.contact_id from public.enquiries e where e.tenant_id = p_tenant_id and e.contact_id is not null and e.received_at > app.outbox_now() - interval '7 days'
  ), people as (
    select c.id, c.phone, c.phone_consent, c.suppressed_at from public.contacts c
     where c.tenant_id = p_tenant_id and c.archived_at is null and c.erased_at is null
       and case p_basis when 'enquired_calls' then c.id in (select r.contact_id from recent r) and app.call_back_proof(p_tenant_id, c.id, 7) is not null
                        when 'consented_messages' then c.whatsapp_consent = 'granted'
                        else c.marketing_consent = 'granted' end
  ), sorted as (
    select case
      when p.suppressed_at is not null then 'stopped'
      when app.phone_tail(p.phone) = '' then 'no_phone'
      when app.prospect_number_blocked(p_tenant_id, p.phone) then 'prospect'
      when p_basis = 'enquired_calls' and p.phone_consent <> 'granted' then 'no_consent'
      when p_basis = 'enquired_calls' and (select count(*) from public.phone_calls k where k.tenant_id = p_tenant_id and k.contact_id = p.id and k.direction = 'outbound' and k.state <> 'refused' and not k.simulated
                                              and k.created_at > app.outbox_now() - interval '7 days') >= v_limit then 'already_contacted_recently'
      end as reason
      from people p
  ), counted as (select s.reason, count(*)::integer as n from sorted s group by s.reason)
  select jsonb_build_object('total', coalesce(sum(n), 0), 'eligible', coalesce(sum(n) filter (where reason is null), 0),
                            'excluded', coalesce(jsonb_agg(jsonb_build_object('code', reason, 'count', n) order by n desc, reason) filter (where reason is not null), '[]'::jsonb)) into v_out from counted;
  return v_out;
end;
$function$;

CREATE OR REPLACE FUNCTION public.outreach_batch_plan(p_tenant_id uuid, p_doc jsonb)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  v_uid     uuid := auth.uid();
  v_id      uuid;
  v_who     jsonb;
  v_goal    text;
  v_channel text;
  v_lang    text;
  v_q       jsonb := coalesce(p_doc -> 'questions', '[]'::jsonb);
  v_msg     text := nullif(btrim(coalesce(p_doc ->> 'message_text', '')), '');
  v_window  integer := coalesce((p_doc ->> 'window_days')::integer, 7);
  v_calls   integer := (p_doc ->> 'max_calls_per_day')::integer;
  v_mins    integer := (p_doc ->> 'max_total_minutes')::integer;
  v_name    text := btrim(coalesce(p_doc ->> 'name', ''));
  v_ids     uuid[];
  b         public.outreach_batches;
  c         public.contacts;
  q         jsonb;
  k         text;
  v_skip    text;
  v_seen    text[] := '{}';
  v_digits  text;
  v_lead    uuid;
begin
  if v_uid is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.outreach_error('deny');
  end if;
  if p_doc is null or jsonb_typeof(p_doc) <> 'object' then
    perform app.outreach_error('invalid');
  end if;
  for k in select jsonb_object_keys(p_doc) loop
    if k not in ('batch_id', 'name', 'goal', 'channel', 'language', 'who', 'questions', 'message_text', 'window_days', 'max_calls_per_day', 'max_total_minutes') then
      perform app.outreach_error('invalid');
    end if;
  end loop;
  v_id := (p_doc ->> 'batch_id')::uuid;
  v_goal := p_doc ->> 'goal';
  v_channel := p_doc ->> 'channel';
  v_lang := p_doc ->> 'language';
  v_who := p_doc -> 'who';
  if v_id is null or char_length(v_name) not between 1 and 80 or not app.text_is_clean(v_name)
     or v_goal is null or v_goal not in ('site_visit', 'counselling', 'appointment', 'qualify', 'test_drive', 'site_measurement', 'quote', 'trial', 'callback', 'general')
     or v_channel is null or v_channel not in ('call', 'whatsapp', 'both') or v_lang is null or v_lang not in ('en', 'te', 'hi', 'kn', 'ta', 'ml', 'mr')
     or jsonb_typeof(v_q) <> 'array' or jsonb_array_length(v_q) > 8 or v_window not between 1 and 14
     or (v_msg is not null and (char_length(v_msg) not between 2 and 600 or not app.text_is_clean(v_msg)))
     or (v_calls is not null and v_calls not between 1 and 5000) or (v_mins is not null and v_mins not between 1 and 100000)
     or v_who is null or jsonb_typeof(v_who) <> 'object' or (select count(*) from jsonb_object_keys(v_who) x) <> 1
     or (v_channel in ('whatsapp', 'both') and v_msg is null) then
    perform app.outreach_error('invalid');
  end if;
  if app.task_is_school(p_tenant_id) and 'money' = any (app.outbox_content_flags(coalesce(v_msg, '') || ' ' || v_q::text)) then
    perform app.outreach_error('schools');
  end if;
  for q in select * from jsonb_array_elements(v_q) loop
    if jsonb_typeof(q) <> 'string' or char_length(q #>> '{}') not between 2 and 160 or not app.text_is_clean(q #>> '{}') then
      perform app.outreach_error('invalid');
    end if;
  end loop;
  -- a school's outreach is about admission only (the school rule: nothing about fees, marks or dues)
  if exists (select 1 from packs.workspace_pack w where w.tenant_id = p_tenant_id and w.pack_code = 'education') and v_goal not in ('counselling', 'site_visit', 'callback') then
    perform app.outreach_error('invalid');
  end if;
  -- who: the workspace's own contacts only
  if v_who ? 'contact_ids' then
    select coalesce(array_agg(distinct c2.id), '{}') into v_ids from public.contacts c2 where c2.tenant_id = p_tenant_id and c2.id = any (select jsonb_array_elements_text(v_who -> 'contact_ids')::uuid);
  elsif v_who ? 'lead_ids' then
    select coalesce(array_agg(distinct l.contact_id), '{}') into v_ids from public.leads l where l.tenant_id = p_tenant_id and l.contact_id is not null and l.id = any (select jsonb_array_elements_text(v_who -> 'lead_ids')::uuid);
  elsif v_who ? 'source' then
    if jsonb_typeof(v_who -> 'source') <> 'object' or (v_who -> 'source' ->> 'source') is null then
      perform app.outreach_error('invalid');
    end if;
    select coalesce(array_agg(distinct l.contact_id), '{}') into v_ids from public.leads l
     where l.tenant_id = p_tenant_id and l.contact_id is not null and l.archived_at is null and not l.audience_only   -- 998895: on a campaign list only, never asked anything
       and (v_who -> 'source' ->> 'status' is null or l.status::text = (v_who -> 'source' ->> 'status'))
       and (   (l.source = (v_who -> 'source' ->> 'source') and (v_who -> 'source' ->> 'since' is null or l.created_at >= (v_who -> 'source' ->> 'since')::date))
            -- imported first, asked later: an arrival through this source on the same lead (the gate's own proof of request)
            or exists (select 1 from public.lead_arrivals a
                        where a.tenant_id = p_tenant_id and a.lead_id = l.id and a.kind in ('first', 'again') and a.source_tag = (v_who -> 'source' ->> 'source')
                          and (v_who -> 'source' ->> 'since' is null or a.received_at >= (v_who -> 'source' ->> 'since')::date)));
  else
    perform app.outreach_error('invalid');
  end if;
  if coalesce(cardinality(v_ids), 0) not between 1 and 2000 then
    perform app.outreach_error('invalid');
  end if;
  perform pg_advisory_xact_lock(hashtextextended('outreach_batch:' || v_id::text, 0));
  select * into b from public.outreach_batches x where x.id = v_id;
  if found then
    if b.tenant_id <> p_tenant_id then
      perform app.outreach_error('reference');
    end if;
    if b.status <> 'planned' then
      perform app.outreach_error('state');
    end if;
    delete from public.outreach_items i where i.tenant_id = p_tenant_id and i.batch_id = v_id;
    update public.outreach_batches set name = v_name, goal = v_goal, channel = v_channel, language = v_lang, questions = v_q, message_text = v_msg, window_days = v_window,
           max_calls_per_day = v_calls, max_total_minutes = v_mins where id = v_id returning * into b;
  else
    insert into public.outreach_batches (id, tenant_id, name, goal, channel, language, questions, message_text, window_days, max_calls_per_day, max_total_minutes, plan_sha256, created_by)
    values (v_id, p_tenant_id, v_name, v_goal, v_channel, v_lang, v_q, v_msg, v_window, v_calls, v_mins, repeat('0', 64), v_uid) returning * into b;
  end if;
  for c in select * from public.contacts x where x.tenant_id = p_tenant_id and x.id = any (v_ids) order by x.created_at, x.id loop
    v_skip := app.outreach_skip(c, v_channel);
    v_digits := right(regexp_replace(coalesce(c.phone, ''), '[^0-9]', '', 'g'), 10);
    if v_skip is null and v_digits <> '' and v_digits = any (v_seen) then
      v_skip := 'duplicate';
    elsif v_skip is null and exists (select 1 from public.outreach_items r where r.tenant_id = p_tenant_id and r.contact_id = c.id and r.status = 'stopped' and r.reason = 'refused' and r.created_at > app.outbox_now() - interval '90 days') then
      v_skip := 'refused';
    end if;
    if v_skip is null and v_digits <> '' then
      v_seen := v_seen || v_digits;
    end if;
    select l.id into v_lead from public.leads l where l.tenant_id = p_tenant_id and l.contact_id = c.id and l.archived_at is null order by l.created_at desc, l.id limit 1;
    insert into public.outreach_items (tenant_id, batch_id, contact_id, lead_id, status, reason) values (p_tenant_id, v_id, c.id, v_lead, case when v_skip is null then 'planned' else 'skipped' end, v_skip);
  end loop;
  b := app.outreach_refresh(v_id);
  return jsonb_build_object('batch', app.outreach_batch_json(b), 'plan', b.plan);
exception when invalid_text_representation or datetime_field_overflow or invalid_datetime_format then
  perform app.outreach_error('invalid');
  return null;
end;
$function$;

CREATE OR REPLACE FUNCTION public.scheduler_outreach_scan(p_limit integer DEFAULT 200)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  v_now   timestamptz := app.outbox_now();
  r       public.outreach_rules;
  l       public.leads;
  a       public.lead_arrivals;
  c       public.contacts;
  s       record;
  v_skip  text;
  v_added integer := 0;
  v_last  timestamptz;
begin
  if not app.is_scheduler() then
    perform app.outreach_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 1000 then
    perform app.outreach_error('invalid');
  end if;
  for r in select * from public.outreach_rules x where x.active and not app.billing_read_only(x.tenant_id) order by x.tenant_id, x.id loop
    v_last := r.last_scan_at;
    for l in select * from public.leads x where x.tenant_id = r.tenant_id and x.source = r.source and x.created_at >= r.last_scan_at and x.created_at >= r.approved_at
                and x.archived_at is null and x.contact_id is not null and not x.audience_only order by x.created_at, x.id limit p_limit loop
      v_last := greatest(v_last, l.created_at);
      if exists (select 1 from public.outreach_items i where i.rule_id = r.id and i.lead_id = l.id) then
        continue;
      end if;
      select * into c from public.contacts x where x.tenant_id = r.tenant_id and x.id = l.contact_id;
      v_skip := app.outreach_skip(c, case when r.channel = 'whatsapp' or r.action in ('whatsapp_first', 'whatsapp_then_call') then 'whatsapp' else r.channel end);
      if v_skip is not null then
        insert into public.outreach_items (tenant_id, rule_id, contact_id, lead_id, status, reason, arrival_at) values (r.tenant_id, r.id, c.id, l.id, 'skipped', v_skip, l.created_at);
        continue;
      end if;
      select * into s from app.outreach_rule_step(r, greatest(l.created_at, v_now));
      insert into public.outreach_items (tenant_id, rule_id, contact_id, lead_id, status, next_action, next_at, then_action, then_at, arrival_at)
      values (r.tenant_id, r.id, c.id, l.id, 'waiting', s.next_action, s.next_at, s.then_action, s.then_at, l.created_at);
      v_added := v_added + 1;
    end loop;
    for a in select x.* from public.lead_arrivals x where x.tenant_id = r.tenant_id and x.source_tag = r.source and x.kind = 'again' and x.received_at >= r.last_scan_at and x.received_at >= r.approved_at
                order by x.received_at, x.id limit p_limit loop
      v_last := greatest(v_last, a.received_at);
      select * into l from public.leads x where x.tenant_id = r.tenant_id and x.id = a.lead_id and x.archived_at is null and x.contact_id is not null;
      if not found then
        continue;
      end if;
      if exists (select 1 from public.outreach_items i where i.rule_id = r.id and i.lead_id = l.id and (i.arrival_at = a.received_at or i.status in ('planned', 'waiting', 'waiting_for_minutes'))) then
        continue;   -- this arrival has its item, or an earlier item of the lead is still open (no second ladder)
      end if;
      select * into c from public.contacts x where x.tenant_id = r.tenant_id and x.id = l.contact_id;
      v_skip := app.outreach_skip(c, case when r.channel = 'whatsapp' or r.action in ('whatsapp_first', 'whatsapp_then_call') then 'whatsapp' else r.channel end);
      if v_skip is not null then
        insert into public.outreach_items (tenant_id, rule_id, contact_id, lead_id, status, reason, arrival_at) values (r.tenant_id, r.id, c.id, l.id, 'skipped', v_skip, a.received_at);
        continue;
      end if;
      select * into s from app.outreach_rule_step(r, greatest(a.received_at, v_now));
      insert into public.outreach_items (tenant_id, rule_id, contact_id, lead_id, status, next_action, next_at, then_action, then_at, arrival_at)
      values (r.tenant_id, r.id, c.id, l.id, 'waiting', s.next_action, s.next_at, s.then_action, s.then_at, a.received_at);
      v_added := v_added + 1;
    end loop;
    update public.outreach_rules set last_scan_at = v_last where id = r.id;
  end loop;
  return jsonb_build_object('added', v_added);
end;
$function$;

CREATE OR REPLACE FUNCTION public.lead_profile_unseeded(p_tenant_id uuid, p_limit integer)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO ''
AS $function$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.lead_error('deny');
  end if;
  return coalesce((select jsonb_agg(jsonb_build_object('lead_id', t.id, 'source', t.source, 'text', t.text, 'has_phone', t.has_phone, 'has_email', t.has_email) order by t.created_at desc, t.id desc)
                     from (select l.id, l.source, l.created_at,
                                  app.lead_words(l.tenant_id, l.id) as text,
                                  c.phone is not null as has_phone, c.email is not null as has_email
                             from public.leads l
                             left join public.contacts c on c.tenant_id = l.tenant_id and c.id = l.contact_id
                            where l.tenant_id = p_tenant_id and l.archived_at is null and not l.audience_only
                              and not exists (select 1 from public.lead_profiles p where p.tenant_id = l.tenant_id and p.lead_id = l.id and p.normalised_at is not null)
                            order by l.created_at desc, l.id desc
                            limit least(greatest(coalesce(p_limit, 50), 1), 200)) t), '[]'::jsonb);
end;
$function$;

-- backfill: existing campaign leads with status new, no owner, not archived, nothing asked (no trigger reacts to false -> true: no webhook, no alert, no CRM push)
update public.leads l set audience_only = true
 where l.source = 'campaign' and l.status = 'new' and l.owner_user_id is null and l.archived_at is null and l.became_lead_at is null and not l.audience_only
   and not exists (select 1 from public.enquiries e where e.tenant_id = l.tenant_id and e.lead_id = l.id)
   and not exists (select 1 from public.lead_arrivals a where a.tenant_id = l.tenant_id and a.lead_id = l.id and a.kind in ('first', 'again'))
   and not exists (select 1 from public.phone_calls c where c.tenant_id = l.tenant_id and c.lead_id = l.id and c.direction = 'inbound')
   and not exists (select 1 from public.store_visits v where v.tenant_id = l.tenant_id and v.lead_id = l.id)
   and not exists (select 1 from public.outcomes o where o.tenant_id = l.tenant_id and o.lead_id = l.id and o.category in ('interested', 'visit_booked', 'order_likely', 'call_back_later'));
