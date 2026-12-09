-- RECURRING, GENERIC REMINDERS (9 Dec 2026; item 4 of the flexibility audit). A workspace of ANY business type can set a reminder that REPEATS (monthly rent or fee due on day N, a yearly renewal, a 6-monthly
-- check-up, a weekly class) for a list of its own customers. It is NOT a second engine: it is a standing RULE that, shortly before each due date, makes ONE ordinary reminder campaign (the machinery of migrations
-- 20261124090100 and 20261124090200: list, steps, runner, outbox, call list) and hands it to that machinery. Everything that protects a customer stays where it was and is checked PER MESSAGE by the outbox:
-- consent, STOP, the suppression key, quiet hours, the daily limit, the global kill switch and the business's automatic-sending switch. This migration adds no bypass.
--
--   public.recurring_reminders      the rule: name, channel (a WhatsApp message through an approved reminder template, or a call task on the call list), the fixed words with merge fields (name, due_date, reference,
--                                   business), how it repeats (every N weeks, months or years from a first due date; "on day 31" means the last day of a short month), the steps (offsets from each due date and a time),
--                                   the customers (up to 500 contact ids, each with an optional short reference), its state (active, paused, deleted) and where it is (next_k: the number of the next due date not yet made)
--   app.recurring_due_on            the due date of occurrence number k (pure)
--   app.recurring_materialise       the idempotent step: the occurrence's campaign gets a DERIVED id (rule and due date), so a retry, a second worker or a second tick can never make it twice
--   public.scheduler_recurring_run  the worker's entry (the scheduler principal; both switches on; module campaigns)
--   public.recurring_reminder_save / _get / recurring_reminders_list / _set_state   the Owner's and Admin's doors (create, read, pause, resume, delete)
--
-- THE MONEY RULE STAYS WITH THE OWNER'S APPROVAL OF A MONEY CAMPAIGN: a recurring reminder carries NO amount and NO money, promise or complaint word (the same text check as every non-money campaign kind); a reminder that
-- names an amount is a payment-due or fee-due campaign with its own approval. The rule's author (an Owner) is the approver of the campaigns it makes (campaigns.approved_by).
-- Occurrences are campaigns of the existing kind `event` (a dated occasion): the Campaigns screens and contracts keep their closed list of kinds; the rule's own screens read the rule.
--
-- Who: ONLY THE OWNER, with a second factor, creates a rule (it is a standing approval: every due date's campaign is made already approved, as public.campaign_approve does for one campaign); Owner and Admin pause, resume and
-- delete (as public.campaign_set_state); Owner, Admin and Sales read. The worker pauses a rule whose author is no longer an Owner of the workspace (a new Owner resumes it and becomes the approver). Nobody writes the table: every write is a SECURITY DEFINER function that proves the role first. Module `campaigns` (and `call_list`
-- for the call channel), which every business type has. SQLSTATEs as for campaigns: 22023 invalid, 42501 not allowed, 23503 not found, 23505 id reused for another rule, SM701 module off, SM801 not in a state that
-- allows this, SM803 not ready (DETAIL names the first problem as a closed word).

create function app.recurring_error(p_kind text, p_detail text default null) returns void
language plpgsql
set search_path = ''
as $$
begin
  case p_kind
    when 'invalid'   then raise exception 'invalid input' using errcode = '22023';
    when 'reference' then raise exception 'not found' using errcode = '23503';
    when 'conflict'  then raise exception 'id already used for another record' using errcode = '23505';
    when 'state'     then raise exception 'the reminder is not in a state that allows this' using errcode = 'SM801';
    when 'ready'     then raise exception 'the reminder is not ready' using errcode = 'SM803', detail = p_detail;
    else raise exception 'not allowed' using errcode = '42501';
  end case;
end;
$$;
revoke all on function app.recurring_error(text, text) from public, anon, authenticated, service_role;

-- ---------------------------------------------------------------------------------------------------------------------------------
-- pure helpers
-- ---------------------------------------------------------------------------------------------------------------------------------
-- The due date of occurrence number k (0 = the anchor itself). Weeks add 7 x every x k days. Months and years keep the anchor's DAY of the month, clamped to the last day of a shorter month (31 Jan, 28 Feb, 31 Mar ...);
-- a year is twelve months, so 29 Feb falls on 28 Feb in a common year.
create function app.recurring_due_on(p_anchor date, p_unit text, p_every integer, p_k integer) returns date
language sql
immutable
set search_path = ''
as $$
  select case p_unit
           when 'week' then p_anchor + (7 * p_every * p_k)
           else (select (m.first_day + (least(extract(day from p_anchor)::integer, extract(day from (m.first_day + interval '1 month' - interval '1 day'))::integer) - 1))::date
                   from (select (date_trunc('month', p_anchor::timestamp) + make_interval(months => p_every * p_k * (case p_unit when 'year' then 12 else 1 end)))::date as first_day) m)
         end
$$;
revoke all on function app.recurring_due_on(date, text, integer, integer) from public, anon, authenticated, service_role;

-- the number of the first occurrence whose due date is on or after p_from
create function app.recurring_first_k(p_anchor date, p_unit text, p_every integer, p_from date) returns integer
language sql
immutable
set search_path = ''
as $$ select coalesce(min(k), 3000) from generate_series(0, 3000) k where app.recurring_due_on(p_anchor, p_unit, p_every, k) >= p_from $$;
revoke all on function app.recurring_first_k(date, text, integer, date) from public, anon, authenticated, service_role;

-- the id of the campaign that is occurrence `due` of rule `p_reminder`: the same rule and due date make the same id on every worker
create function app.recurring_campaign_id(p_reminder uuid, p_due date) returns uuid
language sql
immutable
set search_path = ''
as $$ select app.agent_derived_id(p_reminder, 'due:' || p_due::text, 'recurring_occurrence') $$;
revoke all on function app.recurring_campaign_id(uuid, date) from public, anon, authenticated, service_role;

-- ---------------------------------------------------------------------------------------------------------------------------------
-- the table
-- ---------------------------------------------------------------------------------------------------------------------------------
create table public.recurring_reminders (
  id             uuid primary key,
  tenant_id      uuid not null references public.tenants (id) on delete restrict,
  name           text not null check (char_length(btrim(name)) between 1 and 100 and app.text_is_clean(name)),
  channel        text not null check (channel in ('whatsapp', 'call')),
  language       text not null check (language in ('en', 'te', 'hi', 'kn', 'ta', 'ml', 'mr')),
  wa_template_id uuid,
  message_text   text not null check (char_length(message_text) between 8 and 600 and app.text_is_clean(message_text)),
  repeat_unit    text not null check (repeat_unit in ('week', 'month', 'year')),
  repeat_every   smallint not null check (repeat_every between 1 and 24),
  anchor_date    date not null check (anchor_date between date '2020-01-01' and date '2100-12-31'),
  steps          jsonb not null check (app.campaign_steps_valid(steps) and app.text_is_clean(steps)),
  contacts       jsonb not null default '[]'::jsonb check (jsonb_typeof(contacts) = 'array' and jsonb_array_length(contacts) <= 500 and app.text_is_clean(contacts)),
  status         text not null default 'active' check (status in ('active', 'paused', 'deleted')),
  next_k         integer not null default 0 check (next_k between 0 and 3000),
  last_due_date  date,
  occurrences    integer not null default 0 check (occurrences >= 0),
  request_sha256 text not null check (request_sha256 ~ '^[0-9a-f]{64}$'),
  created_by     uuid not null,
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now(),
  paused_at      timestamptz,
  deleted_at     timestamptz,
  unique (tenant_id, id),
  check (channel <> 'whatsapp' or wa_template_id is not null),
  check (channel <> 'call' or jsonb_array_length(steps) = 1),
  check ((status = 'deleted') = (deleted_at is not null))
);
create index recurring_reminders_keyset_idx on public.recurring_reminders (tenant_id, created_at, id);
create index recurring_reminders_active_idx on public.recurring_reminders (tenant_id, id) where status = 'active';
comment on column public.recurring_reminders.name is 'PII: the name the owner gave the reminder; it can name a person. Erased by the tenant scope and swept (ADR 0014).';
comment on column public.recurring_reminders.message_text is 'PII: the fixed text with merge fields, written by the owner; it can name a person. Erased by the tenant scope and swept (ADR 0014).';
comment on column public.recurring_reminders.channel is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column public.recurring_reminders.language is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column public.recurring_reminders.repeat_unit is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column public.recurring_reminders.status is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column public.recurring_reminders.steps is 'SAFE: up to five {offset_days, time} pairs, shape checked by a CHECK function';
comment on column public.recurring_reminders.contacts is 'SAFE: the ids of the business''s own customers (contact ids) and an optional short reference of letters, digits and / . _ - (checked by the save function); no name, number or text';
comment on column public.recurring_reminders.request_sha256 is 'SAFE: a hash. CLEAN-EXEMPT: hex digits only';

-- a rule is never deleted (it is marked deleted and its list is emptied) and a deleted rule stays deleted
create function app.recurring_reminders_guard() returns trigger
language plpgsql
set search_path = ''
as $$
begin
  if tg_op in ('DELETE', 'TRUNCATE') then
    raise exception 'a recurring reminder is never deleted: use the delete action' using errcode = '42501';
  end if;
  if old.status = 'deleted' and new.status <> 'deleted' then
    raise exception 'a deleted recurring reminder stays deleted' using errcode = '42501';
  end if;
  return new;
end;
$$;
revoke all on function app.recurring_reminders_guard() from public, anon, authenticated, service_role;
create trigger recurring_reminders_guard before update or delete on public.recurring_reminders for each row execute function app.recurring_reminders_guard();
create trigger recurring_reminders_no_truncate before truncate on public.recurring_reminders for each statement execute function app.recurring_reminders_guard();
create trigger recurring_reminders_forbid_tenant_id_change before update on public.recurring_reminders for each row execute function app.forbid_tenant_id_change();
create trigger recurring_reminders_set_updated_at before update on public.recurring_reminders for each row execute function app.set_updated_at();
create trigger audit_recurring_reminders after insert or update or delete on public.recurring_reminders for each row execute function app.audit_row_change('recurring_reminder', 'name,message_text');

alter table public.recurring_reminders enable row level security;
alter table public.recurring_reminders force row level security;
revoke all on public.recurring_reminders from public, anon, authenticated, service_role;
grant select on public.recurring_reminders to authenticated;
create policy recurring_reminders_select on public.recurring_reminders for select to authenticated
  using (tenant_id = any (((select app.my_tenant_ids_with_role(array['owner', 'admin', 'sales']::public.app_role[])))::uuid[]));

-- erasure (ADR 0014): the owner's words in the name and the text, in the tenant scope and the sweep
insert into erasure.registry (table_name, column_name, scope, strategy, replacement) values
  ('recurring_reminders', 'name',         'tenant', 'tombstone', 'erased:1'),
  ('recurring_reminders', 'message_text', 'tenant', 'tombstone', 'erased:1'),
  ('recurring_reminders', 'name',         'sweep',  'substring', 'erased:1'),
  ('recurring_reminders', 'message_text', 'sweep',  'substring', 'erased:1');

-- ---------------------------------------------------------------------------------------------------------------------------------
-- the rule as JSON (no phone number, no message text of a customer)
-- ---------------------------------------------------------------------------------------------------------------------------------
create function app.recurring_json(r public.recurring_reminders) returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  select jsonb_build_object(
    'id', r.id, 'name', r.name, 'channel', r.channel, 'language', r.language, 'wa_template_id', r.wa_template_id, 'message_text', r.message_text,
    'repeat', jsonb_build_object('unit', r.repeat_unit, 'every', r.repeat_every, 'anchor_date', r.anchor_date),
    'steps', r.steps, 'status', r.status, 'contacts_count', jsonb_array_length(r.contacts),
    'next_due', case when r.status = 'deleted' then null else app.recurring_due_on(r.anchor_date, r.repeat_unit, r.repeat_every, r.next_k) end,
    'last_due_date', r.last_due_date, 'occurrences', r.occurrences,
    'last_campaign_id', case when r.last_due_date is null then null else app.recurring_campaign_id(r.id, r.last_due_date) end,
    'created_by', r.created_by, 'created_at', r.created_at, 'updated_at', r.updated_at, 'paused_at', r.paused_at, 'deleted_at', r.deleted_at)
$$;
revoke all on function app.recurring_json(public.recurring_reminders) from public, anon, authenticated, service_role;

-- ---------------------------------------------------------------------------------------------------------------------------------
-- create, OWNER ONLY with a second factor (the caller's id makes a retry safe: the same id and the same words give the same rule back)
-- ---------------------------------------------------------------------------------------------------------------------------------
-- p_contacts: [{contact_id, reference?}], 1 to 500, each a contact of this business that is not erased, listed once.
create function public.recurring_reminder_save(
  p_tenant_id uuid, p_reminder_id uuid, p_name text, p_channel text, p_language text, p_wa_template_id uuid, p_message_text text,
  p_repeat_unit text, p_repeat_every integer, p_anchor_date date, p_steps jsonb, p_contacts jsonb
) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid     uuid := auth.uid();
  v_today   date := (app.outbox_now() at time zone 'Asia/Kolkata')::date;
  v_name    text := btrim(coalesce(p_name, ''));
  v_text    text := btrim(coalesce(p_message_text, ''));
  v_tpl     uuid := case when p_channel = 'whatsapp' then p_wa_template_id else null end;
  v_sha     text;
  v_old     public.recurring_reminders;
  r         public.recurring_reminders;
  t         integrations.wa_templates;
  v_word    text;
  v_fields  text[];
  v_row     jsonb;
  v_id      uuid;
  v_ref     text;
  v_clean   jsonb := '[]'::jsonb;
  v_seen    uuid[] := '{}';
  v_nsteps  integer;
  v_last    integer;
begin
  if v_uid is null or p_tenant_id is null or p_reminder_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform app.recurring_error('deny');
  end if;
  perform app.require_module(p_tenant_id, 'campaigns');
  perform app.require_aal2();   -- a standing approval needs the Owner's second factor, as public.campaign_approve does
  if p_channel is null or p_channel not in ('whatsapp', 'call') or p_language is null or p_language not in ('en', 'te', 'hi', 'kn', 'ta', 'ml', 'mr')
     or p_repeat_unit is null or p_repeat_unit not in ('week', 'month', 'year') or p_repeat_every is null or p_repeat_every not between 1 and 24
     or p_anchor_date is null or p_anchor_date not between date '2020-01-01' and date '2100-12-31'
     or p_steps is null or p_contacts is null or jsonb_typeof(p_contacts) <> 'array' or jsonb_array_length(p_contacts) not between 1 and 500
     or char_length(v_name) not between 1 and 100 or char_length(v_text) not between 8 and 600 then
    perform app.recurring_error('invalid');
  end if;
  v_sha := encode(sha256(convert_to(concat_ws('|', p_tenant_id, v_name, p_channel, p_language, coalesce(v_tpl::text, ''), v_text, p_repeat_unit, p_repeat_every, p_anchor_date, p_steps::text, p_contacts::text), 'UTF8')), 'hex');
  select * into v_old from public.recurring_reminders x where x.id = p_reminder_id;
  if found then
    if v_old.tenant_id <> p_tenant_id or v_old.request_sha256 <> v_sha then
      perform app.recurring_error('conflict');
    end if;
    return jsonb_build_object('reminder', app.recurring_json(v_old), 'created', false);
  end if;
  if p_channel = 'call' then
    perform app.require_module(p_tenant_id, 'call_list');
  end if;
  -- the steps: valid, 1 to 3 (one for a call task), from 60 days before to 30 days after the due date
  if not app.campaign_steps_valid(p_steps) then
    perform app.recurring_error('invalid');
  end if;
  v_nsteps := jsonb_array_length(p_steps);
  if v_nsteps > 3 or (p_channel = 'call' and v_nsteps <> 1)
     or exists (select 1 from jsonb_array_elements(p_steps) e where (e ->> 'offset_days')::integer not between -60 and 30) then
    perform app.recurring_error('invalid');
  end if;
  v_last := (p_steps -> (v_nsteps - 1) ->> 'offset_days')::integer;
  -- the words: the same text check as every campaign that is not about money (no amount, no money, promise or complaint word, no link, one line)
  v_word := app.campaign_text_check('event', v_text);
  if v_word is not null then
    perform app.recurring_error('ready', v_word);
  end if;
  v_fields := app.campaign_fields(v_text);
  -- the template: an approved reminder template in the rule's language
  if p_channel = 'whatsapp' then
    if v_tpl is null then
      perform app.recurring_error('ready', 'no_template');
    end if;
    select * into t from integrations.wa_templates w where w.tenant_id = p_tenant_id and w.id = v_tpl;
    if not found then
      perform app.recurring_error('ready', 'no_template');
    elsif t.status <> 'approved' then
      perform app.recurring_error('ready', 'template_not_approved');
    elsif t.language <> p_language then
      perform app.recurring_error('ready', 'template_language');
    elsif t.purpose <> 'reminder' then
      perform app.recurring_error('ready', 'template_purpose');
    end if;
    if exists (select 1 from jsonb_array_elements(p_steps) e where app.outbox_in_quiet_hours(((date '2026-01-05' + (e ->> 'time')::time) at time zone 'Asia/Kolkata'), p_tenant_id)) then
      perform app.recurring_error('ready', 'step_in_quiet_hours');
    end if;
  end if;
  -- the customers
  for v_row in select value from jsonb_array_elements(p_contacts) loop
    begin
      if jsonb_typeof(v_row) <> 'object' or nullif(v_row ->> 'contact_id', '') is null then
        perform app.recurring_error('invalid');
      end if;
      v_id := (v_row ->> 'contact_id')::uuid;
      v_ref := nullif(btrim(coalesce(v_row ->> 'reference', '')), '');
      if v_id = any (v_seen) or (v_ref is not null and v_ref !~ '^[A-Za-z0-9][A-Za-z0-9/._ -]{0,39}$')
         or not exists (select 1 from public.contacts ct where ct.tenant_id = p_tenant_id and ct.id = v_id and ct.erased_at is null) then
        perform app.recurring_error('invalid');
      end if;
      if 'reference' = any (v_fields) and v_ref is null then
        perform app.recurring_error('ready', 'contact_missing_reference');
      end if;
      v_seen := array_append(v_seen, v_id);
      v_clean := v_clean || jsonb_build_array(case when v_ref is null then jsonb_build_object('contact_id', v_id) else jsonb_build_object('contact_id', v_id, 'reference', v_ref) end);
    exception when invalid_text_representation then
      perform app.recurring_error('invalid');
    end;
  end loop;
  begin
    insert into public.recurring_reminders
      (id, tenant_id, name, channel, language, wa_template_id, message_text, repeat_unit, repeat_every, anchor_date, steps, contacts, next_k, request_sha256, created_by)
    values
      (p_reminder_id, p_tenant_id, v_name, p_channel, p_language, v_tpl, v_text, p_repeat_unit, p_repeat_every::smallint, p_anchor_date, p_steps, v_clean,
       -- the first occurrence that still has a step to send: its last step is today or later
       app.recurring_first_k(p_anchor_date, p_repeat_unit, p_repeat_every, v_today - v_last), v_sha, v_uid)
    returning * into r;
  exception when check_violation then
    perform app.recurring_error('invalid');
  end;
  perform app.write_audit_event(p_tenant_id, 'recurring_reminder.created', 'recurring_reminder', r.id, null,
                                jsonb_build_object('channel', r.channel, 'unit', r.repeat_unit, 'every', r.repeat_every, 'contacts', jsonb_array_length(r.contacts)));
  return jsonb_build_object('reminder', app.recurring_json(r), 'created', true);
end;
$$;
revoke all on function public.recurring_reminder_save(uuid, uuid, text, text, text, uuid, text, text, integer, date, jsonb, jsonb) from public, anon;
grant execute on function public.recurring_reminder_save(uuid, uuid, text, text, text, uuid, text, text, integer, date, jsonb, jsonb) to authenticated;

-- ---------------------------------------------------------------------------------------------------------------------------------
-- read
-- ---------------------------------------------------------------------------------------------------------------------------------
-- one rule, with its customers (by name; an erased customer shows no name) and its next three due dates
create function public.recurring_reminder_get(p_tenant_id uuid, p_reminder_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  r public.recurring_reminders;
begin
  if auth.uid() is null or p_tenant_id is null or p_reminder_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.recurring_error('deny');
  end if;
  select * into r from public.recurring_reminders x where x.tenant_id = p_tenant_id and x.id = p_reminder_id;
  if not found then
    perform app.recurring_error('reference');
  end if;
  return app.recurring_json(r) || jsonb_build_object(
    'upcoming', case when r.status = 'deleted' then '[]'::jsonb
                     else (select coalesce(jsonb_agg(app.recurring_due_on(r.anchor_date, r.repeat_unit, r.repeat_every, r.next_k + g.n) order by g.n), '[]'::jsonb) from generate_series(0, 2) g(n)) end,
    'contacts', coalesce((select jsonb_agg(jsonb_build_object('contact_id', x.e ->> 'contact_id', 'reference', x.e -> 'reference', 'name', case when ct.erased_at is null then ct.full_name end) order by x.ord)
                            from jsonb_array_elements(r.contacts) with ordinality as x(e, ord)
                            left join public.contacts ct on ct.tenant_id = r.tenant_id and ct.id = (x.e ->> 'contact_id')::uuid), '[]'::jsonb));
end;
$$;
revoke all on function public.recurring_reminder_get(uuid, uuid) from public, anon;
grant execute on function public.recurring_reminder_get(uuid, uuid) to authenticated;

-- the rules, newest first; deleted ones only when asked for
create function public.recurring_reminders_list(p_tenant_id uuid, p_status text default null, p_limit integer default 50, p_after_at timestamptz default null, p_after_id uuid default null) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.recurring_error('deny');
  end if;
  if (p_status is not null and p_status not in ('active', 'paused', 'deleted')) or p_limit is null or p_limit not between 1 and 100 or ((p_after_at is null) <> (p_after_id is null)) then
    perform app.recurring_error('invalid');
  end if;
  return coalesce((
    select jsonb_agg(z.j order by z.ca desc, z.rid desc)
      from (select app.recurring_json(x) as j, x.created_at as ca, x.id as rid from public.recurring_reminders x
             where x.tenant_id = p_tenant_id
               and ((p_status is null and x.status <> 'deleted') or x.status = p_status)
               and (p_after_at is null or (x.created_at, x.id) < (p_after_at, p_after_id))
             order by x.created_at desc, x.id desc limit p_limit) z), '[]'::jsonb);
end;
$$;
revoke all on function public.recurring_reminders_list(uuid, text, integer, timestamptz, uuid) from public, anon;
grant execute on function public.recurring_reminders_list(uuid, text, integer, timestamptz, uuid) to authenticated;

-- ---------------------------------------------------------------------------------------------------------------------------------
-- pause, resume, delete
-- ---------------------------------------------------------------------------------------------------------------------------------
-- The campaigns that the last twelve due dates of a rule made and that are still open follow the rule (the same three moves as public.campaign_set_state): pausing the rule pauses them; resuming it resumes them (a step
-- that is more than a day late is skipped, never sent in a burst); deleting it cancels them. Returns how many campaigns moved.
create function app.recurring_campaigns_apply(p_reminder public.recurring_reminders, p_action text) returns integer
language plpgsql
set search_path = ''
as $$
declare
  v_i   integer;
  v_k   integer;
  v_c   public.campaigns;
  v_now timestamptz := app.outbox_now();
  v_n   integer := 0;
begin
  for v_i in 1..12 loop
    v_k := p_reminder.next_k - v_i;
    exit when v_k < 0;
    select * into v_c from public.campaigns x
     where x.tenant_id = p_reminder.tenant_id and x.id = app.recurring_campaign_id(p_reminder.id, app.recurring_due_on(p_reminder.anchor_date, p_reminder.repeat_unit, p_reminder.repeat_every, v_k))
       and x.status in ('approved', 'running', 'paused')
       for update;
    if not found then
      continue;
    end if;
    if p_action = 'pause' and v_c.status in ('approved', 'running') then
      update public.campaigns set status = 'paused', paused_at = now() where id = v_c.id;
      v_n := v_n + 1;
    elsif p_action = 'resume' and v_c.status = 'paused' then
      update public.campaign_steps set status = 'skipped', reason = 'missed', materialised_at = v_now
       where tenant_id = v_c.tenant_id and campaign_id = v_c.id and status = 'planned' and scheduled_for < v_now - interval '24 hours';
      update public.campaigns set status = case when exists (select 1 from public.campaign_steps s where s.tenant_id = v_c.tenant_id and s.campaign_id = v_c.id and s.status = 'submitted') then 'running' else 'approved' end,
                                  paused_at = null
       where id = v_c.id;
      v_n := v_n + 1;
    elsif p_action = 'delete' then
      update public.campaign_steps set status = 'skipped', reason = 'cancelled', materialised_at = v_now where tenant_id = v_c.tenant_id and campaign_id = v_c.id and status = 'planned';
      update public.campaigns set status = 'cancelled', cancelled_at = now() where id = v_c.id;
      v_n := v_n + 1;
    end if;
  end loop;
  return v_n;
end;
$$;
revoke all on function app.recurring_campaigns_apply(public.recurring_reminders, text) from public, anon, authenticated, service_role;

-- pause | resume | delete. Owner or Admin. A repeat of the move the rule is already in answers the rule as it is (a retry is safe); a deleted rule allows nothing.
create function public.recurring_reminder_set_state(p_tenant_id uuid, p_reminder_id uuid, p_action text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_today date := (app.outbox_now() at time zone 'Asia/Kolkata')::date;
  v_last  integer;
  r       public.recurring_reminders;
begin
  if auth.uid() is null or p_tenant_id is null or p_reminder_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.recurring_error('deny');
  end if;
  if p_action is null or p_action not in ('pause', 'resume', 'delete') then
    perform app.recurring_error('invalid');
  end if;
  select * into r from public.recurring_reminders x where x.tenant_id = p_tenant_id and x.id = p_reminder_id for update;
  if not found then
    perform app.recurring_error('reference');
  end if;
  if r.status = 'deleted' then
    if p_action = 'delete' then
      return jsonb_build_object('reminder', app.recurring_json(r), 'campaigns_moved', 0);
    end if;
    perform app.recurring_error('state');
  end if;
  if p_action = 'pause' then
    if r.status = 'paused' then
      return jsonb_build_object('reminder', app.recurring_json(r), 'campaigns_moved', 0);
    end if;
    update public.recurring_reminders set status = 'paused', paused_at = now() where id = r.id returning * into r;
  elsif p_action = 'resume' then
    if r.status = 'active' then
      return jsonb_build_object('reminder', app.recurring_json(r), 'campaigns_moved', 0);
    end if;
    -- the dates that went by while it was paused are not made up: the next one is the first that still has a step to send
    v_last := (r.steps -> (jsonb_array_length(r.steps) - 1) ->> 'offset_days')::integer;
    -- if the author is no longer an Owner of this workspace, only an Owner may resume it, and then becomes the approver (a standing approval is an Owner's)
    if not exists (select 1 from public.memberships m where m.tenant_id = r.tenant_id and m.user_id = r.created_by and m.role = 'owner') then
      if not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
        perform app.recurring_error('deny');
      end if;
      update public.recurring_reminders set created_by = auth.uid() where id = r.id returning * into r;
    end if;
    update public.recurring_reminders set status = 'active', paused_at = null,
           next_k = greatest(next_k, app.recurring_first_k(anchor_date, repeat_unit, repeat_every, v_today - v_last))
     where id = r.id returning * into r;
  else
    update public.recurring_reminders set status = 'deleted', deleted_at = now(), contacts = '[]'::jsonb where id = r.id returning * into r;
  end if;
  perform app.write_audit_event(p_tenant_id, 'recurring_reminder.' || p_action, 'recurring_reminder', r.id, null, jsonb_build_object('status', r.status));
  return jsonb_build_object('reminder', app.recurring_json(r), 'campaigns_moved', app.recurring_campaigns_apply(r, p_action));
end;
$$;
revoke all on function public.recurring_reminder_set_state(uuid, uuid, text) from public, anon;
grant execute on function public.recurring_reminder_set_state(uuid, uuid, text) to authenticated;

-- ---------------------------------------------------------------------------------------------------------------------------------
-- the scheduler step: ONE occurrence of ONE rule
-- ---------------------------------------------------------------------------------------------------------------------------------
-- When the first step of the next due date is today or earlier: make that occurrence's campaign, already approved (by the rule's author, an Owner), with its steps planned (a WhatsApp reminder) or its call tasks on the call list
-- (a call task), exactly as public.campaign_approve and app.campaign_calls_run do, and move the rule to the next due date. Returns:
--   wait     the next due date's first step is not due yet (nothing changes)
--   created  the campaign was made
--   exists   a campaign with that derived id was already there (a retry): the rule only moves on, nothing is made twice
--   skipped  the due date is already over (every step of it is more than a day old) or nobody on the list can be reminded: the rule moves on, nothing is sent
--   ended    the rule ran past the year 2100 and was paused
-- The caller holds the rule's row lock. Nothing here sends: the existing runner sends each step at its time under every per-message rule.
create function app.recurring_materialise(p_actor uuid, r public.recurring_reminders) returns text
language plpgsql
set search_path = ''
as $$
declare
  v_now     timestamptz := app.outbox_now();
  v_today   date := (v_now at time zone 'Asia/Kolkata')::date;
  v_due     date := app.recurring_due_on(r.anchor_date, r.repeat_unit, r.repeat_every, r.next_k);
  v_first   integer := (r.steps -> 0 ->> 'offset_days')::integer;
  v_last    integer := (r.steps -> (jsonb_array_length(r.steps) - 1) ->> 'offset_days')::integer;
  v_id      uuid := app.recurring_campaign_id(r.id, v_due);
  v_biz     text;
  v_n       integer;
  x         record;
  v_lead    uuid;
  v_req     uuid;
  v_script  text;
  v_sha     text;
  v_after   timestamptz;
begin
  if v_due > date '2100-12-31' then
    update public.recurring_reminders set status = 'paused', paused_at = now() where id = r.id;
    return 'ended';
  end if;
  if v_today < v_due + v_first then
    return 'wait';
  end if;
  if v_due + v_last < v_today - 1 then
    update public.recurring_reminders set next_k = next_k + 1 where id = r.id;
    return 'skipped';
  end if;
  if exists (select 1 from public.campaigns c where c.id = v_id) then
    update public.recurring_reminders set next_k = next_k + 1 where id = r.id;
    return 'exists';
  end if;
  select t.name into v_biz from public.tenants t where t.id = r.tenant_id;
  insert into public.campaigns (id, tenant_id, name, kind, language, wa_template_id, message_text, steps, created_by)
  values (v_id, r.tenant_id, left(r.name, 78) || ' - ' || to_char(v_due, 'DD Mon YYYY'), 'event', r.language, r.wa_template_id, r.message_text, r.steps, r.created_by);
  -- the list: the rule's customers that are still there; a customer that has no lead and no company to hang a message on is left out
  for x in
    select (e.v ->> 'contact_id')::uuid as contact_id, nullif(e.v ->> 'reference', '') as reference, ct.full_name
      from jsonb_array_elements(r.contacts) with ordinality as e(v, ord)
      join public.contacts ct on ct.tenant_id = r.tenant_id and ct.id = (e.v ->> 'contact_id')::uuid and ct.erased_at is null
     order by e.ord
  loop
    v_lead := app.campaign_lead_for(r.tenant_id, x.contact_id);
    if v_lead is null then
      continue;
    end if;
    insert into public.campaign_recipients (tenant_id, campaign_id, contact_id, lead_id, due_date, amount_paise, reference, row_hash, created_by)
    values (r.tenant_id, v_id, x.contact_id, v_lead, v_due, null, x.reference,
            encode(sha256(convert_to(concat_ws('|', x.contact_id, v_due, '', coalesce(x.reference, ''), ''), 'UTF8')), 'hex'), r.created_by)
    on conflict (tenant_id, campaign_id, contact_id, due_date) do nothing;
  end loop;
  select count(*) into v_n from public.campaign_recipients rc where rc.tenant_id = r.tenant_id and rc.campaign_id = v_id;
  if v_n = 0 then
    update public.campaigns set status = 'cancelled', cancelled_at = now() where id = v_id;
    update public.recurring_reminders set next_k = next_k + 1 where id = r.id;
    return 'skipped';
  end if;
  if r.channel = 'whatsapp' then
    -- the steps, as public.campaign_approve plans them; a step more than a day old is recorded as skipped (the runner would skip it too), never sent late
    insert into public.campaign_steps (tenant_id, campaign_id, recipient_id, step_no, scheduled_for, status, reason, materialised_at)
    select r.tenant_id, v_id, rc.id, s.n::smallint, s.at,
           case when s.at < v_now - interval '24 hours' then 'skipped' else 'planned' end,
           case when s.at < v_now - interval '24 hours' then 'missed' end,
           case when s.at < v_now - interval '24 hours' then v_now end
      from public.campaign_recipients rc
      cross join lateral (select e.ord as n, (((rc.due_date + (e.v ->> 'offset_days')::integer) + (e.v ->> 'time')::time) at time zone 'Asia/Kolkata') as at
                            from jsonb_array_elements(r.steps) with ordinality as e(v, ord)) s
     where rc.tenant_id = r.tenant_id and rc.campaign_id = v_id
    on conflict (tenant_id, recipient_id, step_no) do nothing;
  else
    -- a call task: an approved call request and an item on the call list for each customer who can still be called; staff place the call through the bridge (its hours and contact checks run then)
    v_after := (((v_due + v_first) + (r.steps -> 0 ->> 'time')::time) at time zone 'Asia/Kolkata');
    for x in
      select rc.id as recipient_id, rc.lead_id, rc.contact_id, rc.reference, ct.full_name, l.company_id
        from public.campaign_recipients rc
        join public.contacts ct on ct.tenant_id = rc.tenant_id and ct.id = rc.contact_id
        join public.leads l on l.tenant_id = rc.tenant_id and l.id = rc.lead_id
       where rc.tenant_id = r.tenant_id and rc.campaign_id = v_id
         and ct.erased_at is null and ct.suppressed_at is null and ct.phone is not null and ct.phone_consent <> 'withdrawn'
       order by rc.seq
    loop
      v_req := gen_random_uuid();
      v_script := app.campaign_render(r.message_text, x.full_name, null, v_due, x.reference, v_biz);
      v_sha := encode(sha256(convert_to(concat_ws('|', x.lead_id, r.language, 'recurring', x.recipient_id, v_script), 'UTF8')), 'hex');
      insert into public.call_requests (id, tenant_id, lead_id, contact_id, company_id, reason, script_draft, language, status, request_sha256, requested_by, decided_by, decided_at, decision_note)
      values (v_req, r.tenant_id, x.lead_id, x.contact_id, x.company_id, 'Recurring reminder: the date is coming up', v_script, r.language, 'approved', v_sha, p_actor, r.created_by, v_now, 'approved with the recurring reminder');
      insert into public.call_list_items (tenant_id, campaign_id, recipient_id, call_request_id, lead_id, contact_id, step_no, call_after)
      values (r.tenant_id, v_id, x.recipient_id, v_req, x.lead_id, x.contact_id, 1, v_after);
    end loop;
  end if;
  update public.campaigns set status = 'approved', approved_by = r.created_by, approved_at = now(), content_sha256 = app.campaign_content_sha(r.tenant_id, v_id),
                              approved_recipients = v_n, approved_total_paise = 0
   where id = v_id;
  update public.recurring_reminders set next_k = next_k + 1, last_due_date = v_due, occurrences = occurrences + 1 where id = r.id;
  perform app.write_audit_event(r.tenant_id, 'recurring_reminder.occurrence', 'recurring_reminder', r.id, null,
                                jsonb_build_object('due_date', v_due, 'recipients', v_n, 'channel', r.channel, 'campaign_id', v_id));
  return 'created';
end;
$$;
revoke all on function app.recurring_materialise(uuid, public.recurring_reminders) from public, anon, authenticated, service_role;

-- ---------------------------------------------------------------------------------------------------------------------------------
-- the worker's entry
-- ---------------------------------------------------------------------------------------------------------------------------------
-- One pass over the active rules whose next due date has its first step today or earlier (at most p_limit rules, the oldest due date first, each in its own sub-transaction so one odd rule cannot hold back the others).
-- A rule whose author is no longer an Owner of the workspace is paused (counted in off). A rule is touched only while BOTH switches are on for its business (the global outbox switch and the business's automatic sending) and its modules are on. A rule that fell behind catches up at most three due dates a pass;
-- a due date that is already over is skipped, never sent late. Counts only; no words, no names.
create function public.scheduler_recurring_run(p_limit integer default 100) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid     uuid := auth.uid();
  v_today   date := (app.outbox_now() at time zone 'Asia/Kolkata')::date;
  r         public.recurring_reminders;
  v_what    text;
  v_i       integer;
  v_created integer := 0;
  v_skipped integer := 0;
  v_off     integer := 0;
  v_errors  integer := 0;
begin
  if not app.is_scheduler() then
    perform app.recurring_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 500 then
    perform app.recurring_error('invalid');
  end if;
  for r in
    select x.* from public.recurring_reminders x
     where x.status = 'active'
       and app.recurring_due_on(x.anchor_date, x.repeat_unit, x.repeat_every, x.next_k) + ((x.steps -> 0 ->> 'offset_days')::integer) <= v_today
     order by app.recurring_due_on(x.anchor_date, x.repeat_unit, x.repeat_every, x.next_k), x.id
     limit p_limit
       for update of x skip locked
  loop
    -- the author stamped as approver on every campaign must still be an Owner of this workspace; if not, the rule is paused (a new Owner resumes it)
    if not exists (select 1 from public.memberships m where m.tenant_id = r.tenant_id and m.user_id = r.created_by and m.role = 'owner') then
      update public.recurring_reminders set status = 'paused', paused_at = now() where id = r.id;
      v_off := v_off + 1;
      continue;
    end if;
    if not app.scheduler_tenant_on(r.tenant_id) or not app.module_enabled(r.tenant_id, 'campaigns') or (r.channel = 'call' and not app.module_enabled(r.tenant_id, 'call_list')) then
      v_off := v_off + 1;
      continue;
    end if;
    begin
      for v_i in 1..3 loop
        v_what := app.recurring_materialise(v_uid, r);
        case v_what when 'created' then v_created := v_created + 1; when 'skipped' then v_skipped := v_skipped + 1; else null; end case;
        exit when v_what in ('wait', 'created', 'ended');
        select * into r from public.recurring_reminders x where x.id = r.id;
      end loop;
    exception when others then
      v_errors := v_errors + 1;
    end;
  end loop;
  return jsonb_build_object('created', v_created, 'skipped', v_skipped, 'off', v_off, 'errors', v_errors);
end;
$$;
revoke all on function public.scheduler_recurring_run(integer) from public, anon;
grant execute on function public.scheduler_recurring_run(integer) to authenticated;
