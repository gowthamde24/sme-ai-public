-- 2 Jan 2027 (owner: "We sell our product", "Also remember the template language"): a school's WhatsApp templates per message kind AND language, on the school's own account.
--   integrations.wa_templates gets school rows (purpose 'school'):
--     school_kind            fee_due, exam, event, holiday, ptm, info
--     blanks                 which of our fields fills {{1}}, {{2}}, ... (in the order of the numbers): school, class, date, time, place, amount, due_date, text
--     source                 'ready' (our ready-made words, possibly edited by the school) or 'own' (a template the school made at Meta and mapped to our fields)
--     edited                 the school changed our words ("Change the wording")
--     superseded_at          an older row of the same kind and language (a refused one that was reworded, or one replaced by the school's own): kept as history, never used
--     previous_reject_code   Meta's closed reason of the row this one replaced
--   At most ONE live row (not superseded) per business, kind and language. Meta approves every language on its own, so the status is per kind and language.
--   Existing templates and their approvals are untouched: every new column is NULL / false for them and their own rules stand word for word.
--   A school row's body: {{1}}..{{n}} with n = the number of blanks, each at least once, no other number, never at the start or the end, never two side by side (Meta's rules).
--   Nothing here sends anything. Real school sending stays behind the platform switch school_messages_real (off).

set local lock_timeout = '5s';   -- never wait long behind the senders for the table lock

alter table integrations.wa_templates add column school_kind text check (school_kind is null or school_kind in ('fee_due', 'exam', 'event', 'holiday', 'ptm', 'info'));
alter table integrations.wa_templates add column blanks text[] check (blanks is null or (cardinality(blanks) between 1 and 6
  and blanks <@ array['school', 'class', 'date', 'time', 'place', 'amount', 'due_date', 'text']::text[]));
alter table integrations.wa_templates add column source text check (source is null or source in ('ready', 'own'));
alter table integrations.wa_templates add column edited boolean not null default false;
alter table integrations.wa_templates add column superseded_at timestamptz;
alter table integrations.wa_templates add column previous_reject_code text check (previous_reject_code is null or previous_reject_code ~ '^[A-Z][A-Z0-9_]{1,39}$');
comment on column integrations.wa_templates.school_kind is 'SAFE: closed word (school message kind). CLEAN-EXEMPT: closed CHECK list.';
comment on column integrations.wa_templates.blanks is 'SAFE: closed field words. CLEAN-EXEMPT: closed CHECK list.';
comment on column integrations.wa_templates.source is 'SAFE: closed word. CLEAN-EXEMPT: closed CHECK list.';
comment on column integrations.wa_templates.previous_reject_code is 'SAFE: Meta''s own closed reason word. CLEAN-EXEMPT: pattern CHECK.';

-- the purpose list gets 'school' (the rest word for word as 978000 left it)
alter table integrations.wa_templates drop constraint wa_templates_purpose_check;
alter table integrations.wa_templates add constraint wa_templates_purpose_check check (purpose in ('visit', 'followup', 'order_status', 'info', 'reminder', 'lead', 'offer', 'school'));

-- a school row has its kind, blanks and source; nothing else has them
alter table integrations.wa_templates add constraint wa_templates_school_shape check (
  (purpose = 'school') = (school_kind is not null)
  and (purpose = 'school') = (blanks is not null)
  and (purpose = 'school') = (source is not null)
  and (purpose = 'school' or (not edited and superseded_at is null and previous_reject_code is null)));

-- the body rule of a school row: {{1}}..{{n}}, n = the number of blanks
create function app.school_template_body_ok(p_body text, p_blanks integer) returns boolean
language sql
immutable
set search_path = ''
as $$
  select p_body is not null and p_blanks between 1 and 6
     and p_body !~ '^\s*\{\{' and p_body !~ '\}\}\s*$' and p_body !~ '\}\}\s*\{\{'
     and p_body !~ '\{\{(?![1-9]\}\})'                         -- every {{ is a plain one-digit number
     and (select coalesce(array_agg(distinct m[1]::integer order by m[1]::integer), '{}') from regexp_matches(p_body, '\{\{([1-9])\}\}', 'g') as m)
         = (select array_agg(g order by g) from generate_series(1, p_blanks) as g)
$$;
revoke all on function app.school_template_body_ok(text, integer) from public, anon, authenticated, service_role;

-- the body rule: a school row by its own rule, every other row by 978000's rule word for word
alter table integrations.wa_templates drop constraint wa_templates_body_check1;
alter table integrations.wa_templates add constraint wa_templates_body_check1 check (
  case when purpose = 'school' then app.school_template_body_ok(body, cardinality(blanks))
       else (body ~ '\{\{1\}\}' and body !~ '\{\{[4-9]\}\}' and body !~ '^\s*\{\{[123]\}\}' and body !~ '\{\{[123]\}\}\s*$' and body !~ '\}\}\s*\{\{' and (body !~ '\{\{3\}\}' or body ~ '\{\{2\}\}'))
  end);

-- free words in a blank: only the school's own typed text, only in these four school kinds (a template variable otherwise never holds free message text, 15 Nov 2026 rule, kept for
-- every other template by wa_templates_body_check1). One named constraint, so it can be taken out on its own.
alter table integrations.wa_templates add constraint wa_templates_school_text_blank check (
  purpose <> 'school' or not ('text' = any(blanks)) or school_kind in ('info', 'exam', 'event', 'holiday'));

create unique index wa_templates_school_live on integrations.wa_templates (tenant_id, school_kind, language) where purpose = 'school' and superseded_at is null;

-- ------------------------------------------------------------------------------------------------------------------------------
-- a school row as the web reads it
-- ------------------------------------------------------------------------------------------------------------------------------
create function app.school_template_json(t integrations.wa_templates) returns jsonb
language sql
stable
set search_path = ''
as $$
  select jsonb_build_object('kind', t.school_kind, 'language', t.language, 'source', t.source, 'edited', t.edited, 'template_id', t.id, 'name', coalesce(t.meta_name, t.name),
                            'status', t.status, 'reject_code', t.reject_code, 'previous_reject_code', t.previous_reject_code, 'category', t.category, 'body', t.body,
                            'blanks', to_jsonb(t.blanks), 'updated_at', t.updated_at)
$$;
revoke all on function app.school_template_json(integrations.wa_templates) from public, anon, authenticated, service_role;

create function public.school_template_list(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  return coalesce((select jsonb_agg(app.school_template_json(t) order by t.school_kind, t.language)
                     from integrations.wa_templates t where t.tenant_id = p_tenant_id and t.purpose = 'school' and t.superseded_at is null), '[]'::jsonb);
end;
$$;
revoke all on function public.school_template_list(uuid) from public, anon;
grant execute on function public.school_template_list(uuid) to authenticated;

-- the first free name for a new school row of this kind and language: school_<kind>, then _v2, _v3 .. (a name the business already uses in that language, its own or an older
-- school row, is skipped; Meta may still hold one: the submit then renames as today)
create function app.school_template_free_name(p_tenant uuid, p_kind text, p_language text) returns text
language sql
stable
set search_path = ''
as $$
  select n from (select 'school_' || p_kind || case when g = 1 then '' else '_v' || g end as n, g from generate_series(1, 60) as g) c
   where not exists (select 1 from integrations.wa_templates x where x.tenant_id = p_tenant and x.language = p_language and (x.name = c.n or x.meta_name = c.n))
   order by g limit 1
$$;
revoke all on function app.school_template_free_name(uuid, text, text) from public, anon, authenticated, service_role;

-- ------------------------------------------------------------------------------------------------------------------------------
-- save a ready-made row's words (Owner or Admin): the first draft, a change of a draft, or "Change the wording" of a refused or paused one
--   none                 -> a new draft named school_<kind> (Meta's name gets _v2.. when taken, as today)
--   draft                -> the words change in place
--   rejected / paused / disabled -> the old row is superseded (history); a new draft school_<kind>_v<n> remembers Meta's reason
--   submitted / approved -> refused (state): words under review or approved are never changed
--   an own template live -> refused (state): the school goes back to ours first
-- p_blanks must be the ready-made blanks of this kind and language (the API passes them); the body must keep every blank.
-- ------------------------------------------------------------------------------------------------------------------------------
create function public.school_template_save(p_tenant_id uuid, p_kind text, p_language text, p_body text, p_blanks text[], p_edited boolean default false) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  cur integrations.wa_templates;
  t   integrations.wa_templates;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  if p_kind is null or p_language is null or p_body is null or p_blanks is null or p_language not in ('en', 'te', 'hi', 'kn')
     or not app.school_template_body_ok(btrim(p_body), cardinality(p_blanks)) then
    perform app.wa_error('invalid');
  end if;
  perform pg_advisory_xact_lock(hashtextextended('school_template:' || p_tenant_id || ':' || p_kind || ':' || p_language, 0));
  select * into cur from integrations.wa_templates x
   where x.tenant_id = p_tenant_id and x.purpose = 'school' and x.school_kind = p_kind and x.language = p_language and x.superseded_at is null for update;
  begin
    if not found then
      insert into integrations.wa_templates (id, tenant_id, name, language, category, purpose, body, school_kind, blanks, source, edited, created_by)
      values (gen_random_uuid(), p_tenant_id, app.school_template_free_name(p_tenant_id, p_kind, p_language), p_language, 'utility', 'school', btrim(p_body), p_kind, p_blanks, 'ready', coalesce(p_edited, false), auth.uid())
      returning * into t;
    elsif cur.source = 'own' or cur.status in ('submitted', 'approved') then
      perform app.wa_error('state');
    elsif cur.status = 'draft' then
      update integrations.wa_templates set body = btrim(p_body), blanks = p_blanks, edited = coalesce(p_edited, false), updated_at = now() where id = cur.id returning * into t;   -- our words again: not edited
    else   -- rejected, paused or disabled: a new name, the old row kept as history
      update integrations.wa_templates set superseded_at = now(), updated_at = now() where id = cur.id;
      insert into integrations.wa_templates (id, tenant_id, name, language, category, purpose, body, school_kind, blanks, source, edited, previous_reject_code, created_by)
      values (gen_random_uuid(), p_tenant_id, app.school_template_free_name(p_tenant_id, p_kind, p_language), p_language, 'utility', 'school', btrim(p_body), p_kind, p_blanks, 'ready',
              coalesce(p_edited, false), cur.reject_code, auth.uid())   -- the same words again are not "edited" (they go to Meta under a new name)
      returning * into t;
    end if;
  exception
    when unique_violation then perform app.wa_error('used');
    when check_violation then perform app.wa_error('invalid');
  end;
  perform app.write_audit_event(p_tenant_id, 'whatsapp.school_template_saved', 'wa_template', t.id, null,
                                jsonb_build_object('kind', t.school_kind, 'language', t.language, 'edited', t.edited));
  return app.school_template_json(t);
end;
$$;
revoke all on function public.school_template_save(uuid, text, text, text, text[], boolean) from public, anon;
grant execute on function public.school_template_save(uuid, text, text, text, text[], boolean) to authenticated;

-- the name Meta took a school row under (when school_<kind> was taken in that language: _v2 ..), as wa_template_save keeps it for the other rows
create function public.school_template_set_meta_name(p_tenant_id uuid, p_id uuid, p_meta_name text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  t integrations.wa_templates;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  if p_meta_name is null or p_meta_name !~ '^[a-z][a-z0-9_]{0,59}$' then
    perform app.wa_error('invalid');
  end if;
  update integrations.wa_templates set meta_name = p_meta_name, updated_at = now()
   where tenant_id = p_tenant_id and id = p_id and purpose = 'school' and superseded_at is null and status = 'draft'
  returning * into t;
  if not found then
    perform app.wa_error('reference');
  end if;
  return app.school_template_json(t);
end;
$$;
revoke all on function public.school_template_set_meta_name(uuid, uuid, text) from public, anon;
grant execute on function public.school_template_set_meta_name(uuid, uuid, text) to authenticated;

-- what the set-up read needs besides the WhatsApp account: demo or real, the platform switch, the languages the school's parents use (Owner, Admin, Sales)
create function public.school_sending_facts(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  return jsonb_build_object(
    'demo', coalesce((select tn.demo from public.tenants tn where tn.id = p_tenant_id), false),
    'real_on', coalesce((select f.enabled from public.platform_flags f where f.key = 'school_messages_real'), false),
    'parent_languages', coalesce((select to_jsonb(p.parent_languages) from public.institution_profiles p where p.tenant_id = p_tenant_id), '[]'::jsonb));
end;
$$;
revoke all on function public.school_sending_facts(uuid) from public, anon;
grant execute on function public.school_sending_facts(uuid) to authenticated;

-- Meta's category of a school row (Meta may make a utility template marketing when it reviews it): the runner sends only utility. Owner or Admin (the API, after Meta answered).
create function public.school_template_set_category(p_tenant_id uuid, p_id uuid, p_category text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  t integrations.wa_templates;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  if p_category is null or p_category not in ('utility', 'marketing', 'authentication') then
    perform app.wa_error('invalid');
  end if;
  update integrations.wa_templates set category = p_category, updated_at = now()
   where tenant_id = p_tenant_id and id = p_id and purpose = 'school' and category is distinct from p_category
  returning * into t;
  return jsonb_build_object('changed', found);
end;
$$;
revoke all on function public.school_template_set_category(uuid, uuid, text) from public, anon;
grant execute on function public.school_template_set_category(uuid, uuid, text) to authenticated;

-- the worker's sync also records Meta's category of a school row (`category` in a decision; other rows keep theirs)
do $patch$
declare
  v_def text := pg_get_functiondef('public.scheduler_wa_templates_decided(uuid, jsonb)'::regprocedure);
  v_old text := $q$    continue when not found or t.status = 'draft';$q$;
  v_new text := $q$    continue when not found or t.status = 'draft';
    if t.purpose = 'school' and d ->> 'category' in ('utility', 'marketing', 'authentication') and t.category is distinct from d ->> 'category' then
      update integrations.wa_templates set category = d ->> 'category', updated_at = now() where id = t.id;   -- 998908
    end if;$q$;
begin
  if md5(v_def) is null or (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'scheduler_wa_templates_decided has changed: the 998908 category patch no longer fits';
  end if;
  execute replace(v_def, v_old, v_new);
end;
$patch$;

-- Today's "Needs you": a refused school row that was reworded (history) is not asked about again
do $patch$
declare
  v_def text := pg_get_functiondef('app.today_templates_needing_change(uuid)'::regprocedure);
  v_old text := $q$     and t.status in ('rejected', 'paused', 'disabled') and t.updated_at > now() - interval '30 days'$q$;
  v_new text := $q$     and t.status in ('rejected', 'paused', 'disabled') and t.updated_at > now() - interval '30 days' and t.superseded_at is null$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'today_templates_needing_change has changed: the 998908 patch no longer fits';
  end if;
  execute replace(v_def, v_old, v_new);
end;
$patch$;

-- the worker's list of templates to ask Meta about carries the purpose and status (a school template is matched only by its exact language code: en_US is not our en),
-- and holds approved school templates once a day
do $patch$
declare
  v_def text := pg_get_functiondef('public.scheduler_wa_templates_due(integer, integer)'::regprocedure);
  v_old text := $q$jsonb_build_object('id', t.id, 'name', t.name, 'meta_name', t.meta_name, 'language', t.language)$q$;
  v_new text := $q$jsonb_build_object('id', t.id, 'name', t.name, 'meta_name', t.meta_name, 'language', t.language, 'purpose', t.purpose, 'status', t.status)$q$;
  -- N2: an APPROVED school template is asked about again once a day (Meta may pause it or make it marketing, or make it utility again): the same two places
  v_due_old text := $q$t.status = 'submitted' and (t.checked_at is null or t.checked_at <= now() - make_interval(mins => p_minutes))$q$;
  v_due_new text := $q$((t.status = 'submitted' and (t.checked_at is null or t.checked_at <= now() - make_interval(mins => p_minutes)))
                  or (t.purpose = 'school' and t.status = 'approved' and t.superseded_at is null and (t.checked_at is null or t.checked_at <= now() - interval '1 day')))$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 or (length(v_def) - length(replace(v_def, v_due_old, ''))) / length(v_due_old) <> 2 then
    raise exception 'scheduler_wa_templates_due has changed: the 998908 patch no longer fits';
  end if;
  execute replace(replace(v_def, v_old, v_new), v_due_old, v_due_new);
end;
$patch$;
