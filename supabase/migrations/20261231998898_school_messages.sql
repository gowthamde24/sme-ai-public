-- school messages, part A1 (30 Dec 2026; owner: "Build everything needed for schools and institutions"; planner's decisions of 30 Dec): simulated sending for DEMO businesses, two new campaign kinds,
-- "absent today" in the marks log, and real school sending kept OFF.
--   workspace.message_simulations   what a demo business "sent": one row per parent. Written only by the database's own functions and only for a demo business (a trigger refuses any other); for
--                                marks, report_ready and absent the row has NO text, child's name, marks or date: only kind, language, batch, contact and time (the owner's rule has no demo
--                                exception). Campaign kinds keep the rendered text (no child's data in a campaign). Rows are deleted after 30 days by the retention job.
--   campaign kinds ptm (parent meeting) and info (the school's own short note: at most 300 characters and one https link, no shortener; no AI), both in the programmes module.
--   campaign steps: a demo business's step becomes `simulated` (its own number in the results, never sent / delivered / read) and NEVER an outbox message: decided in the step's transaction;
--                   app.campaign_submit refuses a demo business outright (SM709), so a demo business can never reach the real sender, whatever the switches say. This branch is in the one step
--                   runner, so EVERY campaign kind (offers, dues, fee reminders) can be tried in a demo business.
--   real sending: the new kinds ptm / info and marks / report_ready / absent of a REAL business answer "not available yet" (campaign issue not_available_yet; marks SM710) until the platform flag
--                 school_messages_real is on (it is off). Existing kinds (fee_due, event, exam, holiday) keep today's real path.
--   marks_send_log: status `simulated` (demo only, never `sent`), and the templates absent.<lang>.
--   the worker: a demo business with an approved or running campaign is in public.scheduler_tenants, so its steps run (simulated); in the worker's tally a simulated step counts as skipped.
-- Way back: docs/releases/rollback-998898-school-messages.sql.

-- patched-in-place-ok: app.campaign_kind_module (started from its LIVE definition read on production on 30 Dec 2026, md5(prosrc) e8021e8fb324eb55c23bd022879042a1)
-- patched-in-place-ok: app.campaign_step_run (started from its LIVE definition read on production on 30 Dec 2026, md5(prosrc) 80805661316a7d66b93d5c7c37924bb5)
-- patched-in-place-ok: app.campaign_submit (started from its LIVE definition read on production on 30 Dec 2026, md5(prosrc) 9fb3bbeecc37c930c0f3d4328a5d9596)
-- patched-in-place-ok: app.campaign_issues (started from its LIVE definition read on production on 30 Dec 2026, md5(prosrc) 27a1df89f432934c70ffd98f9dfa7a38)
-- patched-in-place-ok: public.campaign_results (started from its LIVE definition read on production on 30 Dec 2026, md5(prosrc) d240b01fd6e06939bb3f10d0250d514c)
-- patched-in-place-ok: public.marks_send_begin (started from its LIVE definition read on production on 30 Dec 2026, md5(prosrc) aab93364c560fd9744756dd6985f10aa)
-- patched-in-place-ok: public.marks_send_finish (started from its LIVE definition read on production on 30 Dec 2026, md5(prosrc) 594d14844e460151677f7a0f73c1c470)
-- patched-in-place-ok: public.privacy_worker_run_retention (started from its LIVE definition read on production on 30 Dec 2026, md5(prosrc) 592422d9f043d88a560127a4366626dc)

-- patched-in-place-ok: public.scheduler_tenants (started from its LIVE definition read on production on 30 Dec 2026, md5(prosrc) e46255d672387fffd952d7ed3c4d2856)
-- patched-in-place-ok: public.scheduler_campaign_run (md5(prosrc) d581dee25fd8bf894e954632cca806fb, from its only definition, 20261124090200; TO CHECK against production read-only before release)
-- patched-in-place-ok: app.marks_send_log_guard (exact-once text check; only defined in 20261130090000)
-- patched-in-place-ok: app.erase_tenant (exact-once text check, the same anchor 998890 used)
-- patched-in-place-ok: public.marks_send_batches (exact-once text check; only defined in 20261130090000), the audit trigger on marks_send_log (recreated with a WHEN)

set local lock_timeout = '5s';

do $$
begin
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'campaign_kind_module') is distinct from 'e8021e8fb324eb55c23bd022879042a1' then
    raise exception '20261231998898: app.campaign_kind_module is not the body this migration started from (md5 e8021e8f...): stopping';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'campaign_step_run') is distinct from '80805661316a7d66b93d5c7c37924bb5' then
    raise exception '20261231998898: app.campaign_step_run is not the body this migration started from (md5 80805661...): stopping';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'campaign_submit') is distinct from '9fb3bbeecc37c930c0f3d4328a5d9596' then
    raise exception '20261231998898: app.campaign_submit is not the body this migration started from (md5 9fb3bbee...): stopping';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'campaign_issues') is distinct from '27a1df89f432934c70ffd98f9dfa7a38' then
    raise exception '20261231998898: app.campaign_issues is not the body this migration started from (md5 27a1df89...): stopping';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'campaign_results') is distinct from 'd240b01fd6e06939bb3f10d0250d514c' then
    raise exception '20261231998898: public.campaign_results is not the body this migration started from (md5 d240b01f...): stopping';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'marks_send_begin') is distinct from 'aab93364c560fd9744756dd6985f10aa' then
    raise exception '20261231998898: public.marks_send_begin is not the body this migration started from (md5 aab93364...): stopping';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'marks_send_finish') is distinct from '594d14844e460151677f7a0f73c1c470' then
    raise exception '20261231998898: public.marks_send_finish is not the body this migration started from (md5 594d1484...): stopping';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'privacy_worker_run_retention') is distinct from '592422d9f043d88a560127a4366626dc' then
    raise exception '20261231998898: public.privacy_worker_run_retention is not the body this migration started from (md5 592422d9...): stopping';
  end if;
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'scheduler_tenants') is distinct from 'e46255d672387fffd952d7ed3c4d2856' then
    raise exception '20261231998898: public.scheduler_tenants is not the body this migration started from (md5 e46255d6...): stopping';
  end if;
end $$;

-- the switch of real school messages: one for the whole platform, off (the key check is the one that stands, with one more key; as 998852 did)
do $patch$
declare
  v_def text := (select pg_get_constraintdef(c.oid) from pg_constraint c where c.conrelid = 'public.platform_flags'::regclass and c.conname = 'platform_flags_key_check');
begin
  if v_def is null or (length(v_def) - length(replace(v_def, 'ARRAY[', ''))) / length('ARRAY[') <> 1 then
    raise exception 'school messages: platform_flags_key_check is not the check this migration expects';
  end if;
  alter table public.platform_flags drop constraint platform_flags_key_check;
  execute 'alter table public.platform_flags add constraint platform_flags_key_check ' || replace(v_def, 'ARRAY[', 'ARRAY[''school_messages_real''::text, ''demo_simulations''::text, ');
end
$patch$;
insert into public.platform_flags (key, enabled) values ('school_messages_real', false), ('demo_simulations', false) on conflict (key) do nothing;

-- review A3/A4: the links of an info note, parsed properly. A link is anything with a scheme (x://), anything starting www., or a bare host with a common
-- ending (example.com, bit.ly, school.in ...), each counted once. The one allowed link: https only, a plain ASCII host (letters, digits, dots, hyphens; no
-- punycode, no trailing dot), no user part, no port, not a link shortener. The money, line-break, promise and complaint checks read the text WITHOUT its link.
create function app.info_link_pattern() returns text language sql immutable set search_path = '' as
$$ select '([^\s]*[a-z][a-z0-9+.-]*://[^\s]*|[^\s]*www\.[^\s]*|[^\s/@]+\.(com|in|org|net|edu|co|io|ly|me|app|info|biz|asia|xyz|online|site|link|gl|gd|at|cc|id|to|ae|us|uk|ai|li|sh|gg|ws|tk|ml|ga|cf|gq)(/[^\s]*)?)' $$;
revoke all on function app.info_link_pattern() from public, anon, authenticated, service_role;

create function app.info_links(p_text text) returns text[] language sql immutable set search_path = '' as
$$ select coalesce(array_agg(distinct lower(regexp_replace(m[1], '[.,;:!?)\]]+$', ''))), '{}')
     from regexp_matches(coalesce(p_text, ''), app.info_link_pattern(), 'gi') m $$;
revoke all on function app.info_links(text) from public, anon, authenticated, service_role;

create function app.info_text_without_links(p_text text) returns text language sql immutable set search_path = '' as
$$ select regexp_replace(coalesce(p_text, ''), app.info_link_pattern(), ' ', 'gi') $$;
revoke all on function app.info_text_without_links(text) from public, anon, authenticated, service_role;

create function app.info_link_problem(p_text text) returns text language plpgsql immutable set search_path = '' as
$$
declare
  v_links text[] := app.info_links(p_text);
  v_host  text;
begin
  if cardinality(v_links) = 0 then
    return null;
  end if;
  if cardinality(v_links) > 1 then
    return 'info_one_link';
  end if;
  if v_links[1] !~ '^https://' then
    return 'info_link_https';
  end if;
  v_host := substring(v_links[1] from '^https://([^/?#]*)');
  if v_host is null or v_host ~ '[@:]' or v_host !~ '^[a-z0-9-]+(\.[a-z0-9-]+)+$' or v_host ~ '(^|\.)xn--' or v_host ~ '(^|\.)-|-(\.|$)' then
    return 'info_link_bad';
  end if;
  if regexp_replace(v_host, '^www\.', '') = any (array['bit.ly', 'tinyurl.com', 'goo.gl', 't.co', 'is.gd', 'v.gd', 'cutt.ly', 'rb.gy', 'shorturl.at', 'shorturl.asia', 'ow.ly',
                                                       'buff.ly', 'tiny.cc', 's.id', 't.ly', 'wa.link', 'rebrand.ly', 'lnkd.in', 'bl.ink', 'short.io', 'tiny.one', 'qr.ae',
                                                       'shorte.st', 'adf.ly', 'clck.ru', 'u.to', 'x.co', 'soo.gd', 'surl.li', 'tinyurl.is']) then
    return 'info_link_shortener';
  end if;
  return null;
end $$;
revoke all on function app.info_link_problem(text) from public, anon, authenticated, service_role;

-- a note that looks like marks: never in a campaign (marks go the special way, nothing kept); the Owner rewrites it
create function app.info_looks_like_marks(p_text text) returns boolean language sql immutable set search_path = '' as
$$ select app.info_text_without_links(p_text) ~* '(\m(marks?|scored?|grades?|percentage|rank)\M|\d+(\.\d+)?\s*/\s*\d+|\d+(\.\d+)?\s*%|మార్కు|మార్కులు|अंक|मार्क्स|ಅಂಕ|ಮಾರ್ಕ್)' $$;
revoke all on function app.info_looks_like_marks(text) from public, anon, authenticated, service_role;

-- review A1: a demo business simulates only once the platform switch demo_simulations is on. It is turned on as the LAST release step, after the API that
-- knows the 'simulated' states is live (the live API's strict models would refuse a simulated step); until then a demo business behaves as before.
create function app.demo_simulates(p_tenant uuid) returns boolean language sql stable security definer set search_path = '' as
$$ select coalesce((select tn.demo from public.tenants tn where tn.id = p_tenant), false)
      and coalesce((select f.enabled from public.platform_flags f where f.key = 'demo_simulations'), false) $$;
revoke all on function app.demo_simulates(uuid) from public, anon, authenticated, service_role;

alter table public.campaigns drop constraint campaigns_kind_check;
alter table public.campaigns add constraint campaigns_kind_check check (kind in ('payment_due', 'delivery_update', 'fee_due', 'event', 'exam', 'holiday', 'offer', 'ptm', 'info'));
alter table public.campaign_steps drop constraint campaign_steps_status_check;
alter table public.campaign_steps add constraint campaign_steps_status_check check (status in ('planned', 'submitted', 'skipped', 'simulated'));
alter table public.campaign_steps drop constraint campaign_steps_reason_check;
alter table public.campaign_steps add constraint campaign_steps_reason_check
  check (reason in ('past', 'missed', 'changed', 'cancelled', 'recipient_closed', 'promised', 'paid', 'balance_changed', 'template', 'no_marketing_consent', 'frequency_cap', 'stopped', 'not_available'));
alter table public.marks_send_log drop constraint marks_send_log_status_check;
alter table public.marks_send_log add constraint marks_send_log_status_check check (status in ('pending', 'sent', 'blocked', 'failed', 'simulated'));
alter table public.marks_send_log drop constraint marks_send_log_template_id_check;
alter table public.marks_send_log add constraint marks_send_log_template_id_check check (template_id ~ '^(marks|report_ready|absent)\.(en|te|hi|kn)$');

create table workspace.message_simulations (
  id          uuid primary key default gen_random_uuid(),
  tenant_id   uuid not null references public.tenants (id) on delete restrict,
  kind        text not null check (kind in ('payment_due', 'delivery_update', 'fee_due', 'event', 'exam', 'holiday', 'offer', 'ptm', 'info', 'marks', 'report_ready', 'absent')),
  campaign_id uuid,
  step_id     uuid unique,
  batch_id    uuid,
  contact_id  uuid not null,
  language    text not null check (language in ('en', 'te', 'hi', 'kn', 'ta', 'ml', 'mr')),
  body        text check (body is null or char_length(body) <= 1500),
  made_at     timestamptz not null default now(),
  foreign key (tenant_id, contact_id) references public.contacts (tenant_id, id),
  check ((kind in ('marks', 'report_ready', 'absent')) = (batch_id is not null)),
  check (kind not in ('marks', 'report_ready', 'absent') or body is null),          -- children's data: never stored, also not in a demo business
  check ((kind in ('marks', 'report_ready', 'absent')) or (campaign_id is not null and body is not null))
);
create index message_simulations_campaign_idx on workspace.message_simulations (tenant_id, campaign_id) where campaign_id is not null;
create index message_simulations_batch_idx on workspace.message_simulations (tenant_id, batch_id) where batch_id is not null;
create index message_simulations_made_idx on workspace.message_simulations (made_at);
comment on table workspace.message_simulations is 'What a DEMO business "sent" (998898): nothing left, nothing charged or counted. Marks/report_ready/absent rows hold no text. Deleted after 30 days.';
comment on column workspace.message_simulations.body is 'PII: the rendered campaign text of a demo business (never for marks, report_ready or absent). 30 days.';
create index message_simulations_contact_idx on workspace.message_simulations (tenant_id, contact_id);
alter table workspace.message_simulations enable row level security;
alter table workspace.message_simulations force row level security;
revoke all on workspace.message_simulations from public, anon, authenticated, service_role;   -- a tenant table outside public: only the functions below touch it

-- the simulated messages of one campaign or one marks / absent batch, for the results page (Owner, Admin, Sales): marks / absent rows have no text (only kind, language, contact, time)
create function public.message_simulations_list(p_tenant_id uuid, p_campaign_id uuid default null, p_batch_id uuid default null) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $f$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if (p_campaign_id is null) = (p_batch_id is null) then
    raise exception 'one of campaign or batch' using errcode = '22023';
  end if;
  return coalesce((select jsonb_agg(jsonb_build_object('id', m.id, 'kind', m.kind, 'contact_id', m.contact_id, 'contact_name', c.full_name, 'language', m.language, 'text', m.body, 'made_at', m.made_at)
                                     order by m.made_at, m.id)
                     from workspace.message_simulations m left join public.contacts c on c.tenant_id = m.tenant_id and c.id = m.contact_id
                    where m.tenant_id = p_tenant_id and (m.campaign_id = p_campaign_id or m.batch_id = p_batch_id)), '[]'::jsonb);
end
$f$;
revoke all on function public.message_simulations_list(uuid, uuid, uuid) from public, anon;
grant execute on function public.message_simulations_list(uuid, uuid, uuid) to authenticated;
create trigger message_simulations_forbid_tenant_id_change before update on workspace.message_simulations for each row execute function app.forbid_tenant_id_change();

-- a real business can never have a simulated message
create function app.message_simulations_demo_only() returns trigger
language plpgsql
security definer
set search_path = ''
as $f$
begin
  if not coalesce((select tn.demo from public.tenants tn where tn.id = new.tenant_id), false) then
    raise exception 'only a demo business has simulated messages' using errcode = 'SM709';
  end if;
  return new;
end
$f$;
revoke all on function app.message_simulations_demo_only() from public, anon, authenticated, service_role;
create trigger message_simulations_demo_only before insert or update on workspace.message_simulations for each row execute function app.message_simulations_demo_only();

CREATE OR REPLACE FUNCTION app.campaign_kind_module(p_kind text)
 RETURNS text
 LANGUAGE sql
 IMMUTABLE
 SET search_path TO ''
AS $function$ select case p_kind when 'payment_due' then 'dues' when 'delivery_update' then 'deliveries' when 'fee_due' then 'fees' when 'event' then 'programmes' when 'exam' then 'programmes' when 'holiday' then 'programmes' when 'ptm' then 'programmes' when 'info' then 'programmes' when 'offer' then 'campaigns' end $function$;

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
  v_demo boolean;
  v_text text;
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
  -- 998898: a DEMO business sends nothing: decided here, in the step's own transaction (no WhatsApp template is needed for a simulated message)
  v_demo := app.demo_simulates(s.tenant_id);   -- review A1: only with the platform switch on
  if not v_demo and c.kind in ('ptm', 'info') and not coalesce((select f.enabled from public.platform_flags f where f.key = 'school_messages_real'), false) then
    perform app.campaign_step_skip(s.id, 'not_available'); return 'skipped';   -- review A5: a business that stopped being demo mid-campaign sends nothing real
  end if;
  select w.status into v_tpl from integrations.wa_templates w where w.tenant_id = s.tenant_id and w.id = c.wa_template_id;
  if not v_demo and v_tpl is distinct from 'approved' then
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
    if not v_demo and (select w.category from integrations.wa_templates w where w.tenant_id = s.tenant_id and w.id = c.wa_template_id) is distinct from 'marketing' then
      perform app.campaign_step_skip(s.id, 'template'); return 'skipped';
    end if;
    if (select count(*) from public.campaign_steps x2
          join public.campaigns c2 on c2.tenant_id = x2.tenant_id and c2.id = x2.campaign_id and c2.kind = 'offer'
          join public.outbox_messages o on o.tenant_id = x2.tenant_id and o.id = x2.outbox_message_id
         where x2.tenant_id = s.tenant_id and o.contact_id = r.contact_id and o.status in ('queued', 'needs_approval', 'sent') and o.created_at > v_now - interval '7 days') >= c.weekly_cap then
      perform app.campaign_step_skip(s.id, 'frequency_cap'); return 'skipped';
    end if;
  end if;
  if v_demo then
    -- simulated: one row in workspace.message_simulations (the rendered text: a campaign never names a child's marks or absence), no outbox message, nothing sent, charged or counted
    if ct.id is null or ct.erased_at is not null or ct.suppressed_at is not null or ct.whatsapp_consent = 'withdrawn' then
      perform app.campaign_step_skip(s.id, 'stopped'); return 'skipped';
    end if;
    v_text := app.campaign_render(c.message_text, case when ct.erased_at is not null then '' when c.kind = 'offer' then app.wa_first_name(ct.id, c.language) else ct.full_name end, r.amount_paise, r.due_date, r.reference, v_biz);
    insert into workspace.message_simulations (tenant_id, kind, campaign_id, step_id, contact_id, language, body)
    values (s.tenant_id, c.kind, c.id, s.id, r.contact_id, c.language, v_text);
    update public.campaign_steps set status = 'simulated', materialised_at = v_now where id = s.id;
    if c.status = 'approved' then
      update public.campaigns set status = 'running' where id = c.id;
    end if;
    return 'simulated';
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
  if (select tn.demo from public.tenants tn where tn.id = p_tenant) then
    raise exception 'a demo business never reaches the real sender (998898)' using errcode = 'SM709';
  end if;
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
  if app.demo_simulates(p_tenant) then
    null;   -- 998898: a demo business needs no WhatsApp template: its messages are simulated
  elsif c.kind in ('ptm', 'info') and not coalesce((select f.enabled from public.platform_flags f where f.key = 'school_messages_real'), false) then
    v_out := array_append(v_out, 'not_available_yet');   -- 998898: real school messages of the new kinds stay off
  elsif c.wa_template_id is null then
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
  if c.kind = 'info' then   -- 998898: the school's own short note: at most 300 characters and at most ONE https link (no shortener)
    if char_length(c.message_text) > 300 then
      v_out := array_append(v_out, 'info_too_long');
    end if;
    if app.info_link_problem(c.message_text) is not null then
      v_out := array_append(v_out, app.info_link_problem(c.message_text));   -- review A3: info_one_link | info_link_https | info_link_bad | info_link_shortener
    end if;
    if app.info_looks_like_marks(c.message_text) then
      v_out := array_append(v_out, 'info_looks_like_marks');   -- marks go the special way (nothing kept), never in a note
    end if;
  end if;
  v_word := app.campaign_text_check(c.kind, case when c.kind = 'info' then app.info_text_without_links(c.message_text) else c.message_text end);   -- review A4: every other check reads the note without its link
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
           case when s.status = 'planned' then 'planned' when s.status = 'skipped' then 'skipped' when s.status = 'simulated' then 'simulated'   -- 998898: its own number, never sent / delivered / read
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
  if not app.demo_simulates(p_tenant_id) and not coalesce((select f.enabled from public.platform_flags f where f.key = 'school_messages_real'), false) then
    raise exception 'real school messages are not available yet' using errcode = 'SM710';   -- 998898: a real business sends nothing until real sending exists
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
  return jsonb_build_object('to_send', to_jsonb(v_seqs), 'blocked', v_blocked, 'already', v_already)
         || case when app.demo_simulates(p_tenant_id) then jsonb_build_object('simulated', true) else '{}'::jsonb end;   -- 998898: only a demo business's answer says simulated (a real answer is unchanged for the live API's strict model)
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
  v_demo boolean;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform app.marks_error('deny');
  end if;
  perform app.require_aal2();
  if not app.module_enabled(p_tenant_id, 'programmes') then
    perform app.marks_error('module_off');
  end if;
  v_demo := app.demo_simulates(p_tenant_id);
  if p_batch_id is null or p_results is null or jsonb_typeof(p_results) <> 'array' or jsonb_array_length(p_results) not between 1 and 500 then
    perform app.marks_error('invalid');
  end if;
  for v_item in select * from jsonb_array_elements(p_results) loop
    if jsonb_typeof(v_item) <> 'object' or jsonb_typeof(v_item -> 'seq') is distinct from 'number' or (v_item ->> 'seq') !~ '^[0-9]{1,4}$'
       or (v_item ->> 'status') is null or (v_item ->> 'status') not in ('sent', 'failed', 'simulated')
       or ((v_item ->> 'status') = 'simulated') <> v_demo   -- 998898: a demo business only simulates, a real one never does
       or ((v_item ->> 'status') = 'simulated' and (v_item ->> 'reason') is not null)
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
    if v_n = 1 and v_item ->> 'status' = 'simulated' then   -- 998898: kind, language and batch only: never the text, the child's name, marks or a date
      insert into workspace.message_simulations (tenant_id, kind, batch_id, contact_id, language)
      select l.tenant_id, split_part(l.template_id, '.', 1), l.batch_id, l.contact_id, split_part(l.template_id, '.', 2)
        from public.marks_send_log l where l.tenant_id = p_tenant_id and l.batch_id = p_batch_id and l.seq = (v_item ->> 'seq')::integer;
    end if;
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
  if app.is_scheduler() then
    delete from workspace.message_simulations where made_at < now() - interval '30 days';   -- 998898: simulated messages live 30 days
  end if;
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
                           select m.tenant_id from public.outbox_messages m where m.status = 'queued' and m.reason = 'owner_approved'
                           union   -- 998898: a DEMO business with an approved campaign: its steps are simulated (nothing of the outbox is released for it beyond today's rule)
                           select c.tenant_id from public.campaigns c where app.demo_simulates(c.tenant_id) and c.status in ('approved', 'running')) z
                    where not app.billing_read_only(z.tenant_id)), '[]'::jsonb);
end;
$function$;

-- the scheduler's campaign pass also visits a DEMO business with automatic sending off (a demo never sends: campaign_step_run simulates every step),
-- and never makes calls for one (998898)
do $patch$
declare
  v_def text := pg_get_functiondef('public.scheduler_campaign_run(uuid, integer)'::regprocedure);
  v_old1 constant text := $q$  if not app.scheduler_tenant_on(p_tenant_id) or not app.module_enabled(p_tenant_id, 'campaigns') then$q$;
  v_new1 constant text := $q$  if not (app.scheduler_tenant_on(p_tenant_id) or app.demo_simulates(p_tenant_id)) or not app.module_enabled(p_tenant_id, 'campaigns') then   -- 998898: a demo business is simulated$q$;
  v_old2 constant text := $q$    v_calls := app.campaign_calls_run(v_uid, p_tenant_id, p_limit);$q$;
  v_new2 constant text := $q$    if not coalesce((select tn.demo from public.tenants tn where tn.id = p_tenant_id), false) then   -- 998898: never calls for a demo business
      v_calls := app.campaign_calls_run(v_uid, p_tenant_id, p_limit);
    end if;$q$;
begin
  if (select md5(p.prosrc) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'scheduler_campaign_run') is distinct from 'd581dee25fd8bf894e954632cca806fb'
     or (length(v_def) - length(replace(v_def, v_old1, ''))) / length(v_old1) <> 1 or (length(v_def) - length(replace(v_def, v_old2, ''))) / length(v_old2) <> 1 then
    raise exception 'school messages: public.scheduler_campaign_run is not the function this migration expects';
  end if;
  execute replace(replace(v_def, v_old1, v_new1), v_old2, v_new2);
end
$patch$;

-- the send log's own guard also lets a pending row become 'simulated' (marks_send_finish above allows that only for a demo business)
do $patch$
declare
  v_def text := pg_get_functiondef('app.marks_send_log_guard()'::regprocedure);
  v_old constant text := $q$new.status not in ('sent', 'failed')$q$;
  v_new constant text := $q$new.status not in ('sent', 'failed', 'simulated')$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'school messages: app.marks_send_log_guard is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

-- erasure (review: a campaign's simulated message holds the rendered text, with the parent's name): with the person, and with the workspace
create function app.message_simulations_forget() returns trigger language plpgsql security definer set search_path = '' as
$$
begin
  delete from workspace.message_simulations m where m.tenant_id = new.tenant_id and m.contact_id = new.id;
  return null;
end $$;
revoke all on function app.message_simulations_forget() from public, anon, authenticated, service_role;
create trigger contacts_message_simulations_forget after update of erased_at on public.contacts
  for each row when (old.erased_at is null and new.erased_at is not null) execute function app.message_simulations_forget();

do $patch$
declare
  v_def text := pg_get_functiondef('app.erase_tenant(public.erasure_requests)'::regprocedure);
  v_at constant text := $a$  delete from workspace.visit_asks where workspace_id = r.tenant_id;$a$;
begin
  if (length(v_def) - length(replace(v_def, v_at, ''))) / length(v_at) <> 1 or position('message_simulations' in v_def) > 0 then
    raise exception 'school messages: app.erase_tenant is not the function this migration expects';
  end if;
  execute replace(v_def, v_at, $b$  delete from workspace.message_simulations where tenant_id = r.tenant_id;   -- 998898: what a demo business would have sent
  get diagnostics n = row_count;
  v_counts := app.erasure_add(v_counts, 'message_simulations.deleted', n);
$b$ || v_at);
end
$patch$;

-- ------------------------------------------------------------------------------------------------------------------------------ absence: never kept
-- The owner's rule (absence is never stored), as the planner decided it: a send-log line 'absent.xx' with a parent and a time IS an absence record. So the
-- per-parent lines of an absent batch (and its simulations) live only until the sending is finished, at most 7 days; then only the batch with its counts
-- remains (no parent, no name). Until then only the Owner and an Admin see them (marks_send_batch[es] are Owner/Admin already). The audit log gets counts only.
create table workspace.absent_batches (
  batch_id    uuid primary key,
  tenant_id   uuid not null references public.tenants (id) on delete restrict,
  started_at  timestamptz not null,
  approved_by uuid,
  templates   text[] not null default '{}',
  total       integer not null default 0,
  sent        integer not null default 0,
  blocked     integer not null default 0,
  failed      integer not null default 0,
  simulated   integer not null default 0,
  closed_at   timestamptz not null default now()
);
create index absent_batches_tenant_idx on workspace.absent_batches (tenant_id, started_at desc);
comment on table workspace.absent_batches is 'An absent-today batch after it was finished (998898): counts only, no parent, no child, no name. The per-parent lines are gone.';
alter table workspace.absent_batches enable row level security;
alter table workspace.absent_batches force row level security;
revoke all on workspace.absent_batches from public, anon, authenticated, service_role;

-- the send log's guard lets ONLY the closing of an absent batch delete its lines (a setting the closing function sets for its own transaction)
do $patch$
declare
  v_def text := pg_get_functiondef('app.marks_send_log_guard()'::regprocedure);
  v_old constant text := $q$  if tg_op = 'DELETE' or tg_op = 'TRUNCATE' then$q$;
  v_new constant text := $q$  if tg_op = 'DELETE' and old.template_id like 'absent.%' and current_setting('app.absent_close', true) = 'on' then
    return old;   -- 998898: an absent line goes when its batch is closed (only its counts remain)
  end if;
  if tg_op = 'DELETE' or tg_op = 'TRUNCATE' then$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'school messages: app.marks_send_log_guard is not the function this migration expects (absent)';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

-- no per-parent audit row for an absent line (the audit gets the batch's counts when it closes)
drop trigger audit_marks_send_log on public.marks_send_log;
create trigger audit_marks_send_log after insert or update on public.marks_send_log for each row when (new.template_id not like 'absent.%')
  execute function app.audit_row_change('marks_send', '');

-- close the absent batches that are finished (nothing pending) or 7 days old: counts kept, lines and simulations gone
create function app.absent_close_batches(p_tenant uuid default null, p_batch uuid default null) returns integer language plpgsql security definer set search_path = '' as
$$
declare
  b   record;
  v_n integer := 0;
begin
  for b in select l.tenant_id, l.batch_id, min(l.created_at) as started_at, (array_agg(l.approved_by order by l.created_at))[1] as approved_by,
                  array_agg(distinct l.template_id) as templates, count(*) as total, count(*) filter (where l.status = 'sent') as sent,
                  count(*) filter (where l.status = 'blocked') as blocked, count(*) filter (where l.status = 'failed') as failed,
                  count(*) filter (where l.status = 'simulated') as simulated
             from public.marks_send_log l
            where l.template_id like 'absent.%' and (p_tenant is null or l.tenant_id = p_tenant) and (p_batch is null or l.batch_id = p_batch)
            group by l.tenant_id, l.batch_id
           having count(*) filter (where l.status = 'pending') = 0 or min(l.created_at) < now() - interval '7 days' loop
    insert into workspace.absent_batches (batch_id, tenant_id, started_at, approved_by, templates, total, sent, blocked, failed, simulated)
    values (b.batch_id, b.tenant_id, b.started_at, b.approved_by, b.templates, b.total, b.sent, b.blocked, b.failed, b.simulated)
    on conflict (batch_id) do update set total = workspace.absent_batches.total + excluded.total, sent = workspace.absent_batches.sent + excluded.sent,
      blocked = workspace.absent_batches.blocked + excluded.blocked, failed = workspace.absent_batches.failed + excluded.failed,
      simulated = workspace.absent_batches.simulated + excluded.simulated, closed_at = now();
    perform set_config('app.absent_close', 'on', true);
    delete from public.marks_send_log l where l.tenant_id = b.tenant_id and l.batch_id = b.batch_id and l.template_id like 'absent.%';
    perform set_config('app.absent_close', 'off', true);
    delete from workspace.message_simulations m where m.tenant_id = b.tenant_id and m.batch_id = b.batch_id and m.kind = 'absent';
    perform app.write_audit_event(b.tenant_id, 'absent.batch_closed', 'workspace', b.tenant_id, null,
                                  jsonb_build_object('total', b.total, 'sent', b.sent, 'blocked', b.blocked, 'failed', b.failed, 'simulated', b.simulated));
    v_n := v_n + 1;
  end loop;
  return v_n;
end $$;
revoke all on function app.absent_close_batches(uuid, uuid) from public, anon, authenticated, service_role;

-- closed at once when its sending is finished (marks_send_finish), and by the daily retention run (the 7-day limit)
do $patch$
declare
  v_def text := pg_get_functiondef('public.marks_send_finish(uuid, uuid, jsonb)'::regprocedure);
  v_old constant text := $q$  return jsonb_build_object('updated', v_done);$q$;
  v_new constant text := $q$  perform app.absent_close_batches(p_tenant_id, p_batch_id);   -- 998898: an absent batch keeps only its counts once nothing is pending
  return jsonb_build_object('updated', v_done);$q$;
  v_ret text := pg_get_functiondef('public.privacy_worker_run_retention(integer)'::regprocedure);
  v_rold constant text := $q$    delete from workspace.message_simulations where made_at < now() - interval '30 days';$q$;
  v_rnew constant text := $q$    perform app.absent_close_batches();   -- 998898: absent lines at most 7 days
    delete from workspace.message_simulations where made_at < now() - interval '30 days';$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 or (length(v_ret) - length(replace(v_ret, v_rold, ''))) / length(v_rold) <> 1 then
    raise exception 'school messages: marks_send_finish or privacy_worker_run_retention is not the function this migration expects (absent)';
  end if;
  execute replace(v_def, v_old, v_new);
  execute replace(v_ret, v_rold, v_rnew);
end
$patch$;

-- the batch list also shows the closed absent batches (counts only)
do $patch$
declare
  v_def text := pg_get_functiondef('public.marks_send_batches(uuid, integer, timestamp with time zone)'::regprocedure);
  v_old constant text := $q$              from public.marks_send_log l where l.tenant_id = p_tenant_id group by l.batch_id) g$q$;
  v_new constant text := $q$              from public.marks_send_log l where l.tenant_id = p_tenant_id group by l.batch_id
            union all   -- 998898: a closed absent batch: its counts only
            select a.batch_id, a.started_at, a.approved_by, a.total::bigint, a.sent::bigint, a.blocked::bigint, a.failed::bigint, 0::bigint, to_jsonb(a.templates)
              from workspace.absent_batches a where a.tenant_id = p_tenant_id) g$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'school messages: marks_send_batches is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

