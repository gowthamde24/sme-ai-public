-- Way back for 20261231998908_school_templates.sql. Refuses while a school template is submitted or approved at Meta (those are the school's; ask before removing them).
-- Draft, refused and history rows of the school kinds are removed; every other template is untouched and its rules are as 978000 left them.
begin;
do $$
begin
  if exists (select 1 from integrations.wa_templates where purpose = 'school' and status in ('submitted', 'approved')) then
    raise exception 'school templates are with Meta or approved: not rolled back';
  end if;
end $$;
drop function if exists public.school_sending_facts(uuid);
drop function if exists public.school_template_set_category(uuid, uuid, text);
-- the three patched functions back to their words before 998908
do $undo$
declare
  v_def text;
begin
  v_def := pg_get_functiondef('public.scheduler_wa_templates_due(integer, integer)'::regprocedure);
  execute replace(replace(v_def, $q$, 'language', t.language, 'purpose', t.purpose, 'status', t.status)$q$, $q$, 'language', t.language)$q$),
                 $q$((t.status = 'submitted' and (t.checked_at is null or t.checked_at <= now() - make_interval(mins => p_minutes)))
                  or (t.purpose = 'school' and t.status = 'approved' and t.superseded_at is null and (t.checked_at is null or t.checked_at <= now() - interval '1 day')))$q$,
                 $q$t.status = 'submitted' and (t.checked_at is null or t.checked_at <= now() - make_interval(mins => p_minutes))$q$);
  v_def := pg_get_functiondef('app.today_templates_needing_change(uuid)'::regprocedure);
  execute replace(v_def, $q$ and t.superseded_at is null$q$, '');
  v_def := pg_get_functiondef('public.scheduler_wa_templates_decided(uuid, jsonb)'::regprocedure);
  execute replace(v_def, $q$
    if t.purpose = 'school' and d ->> 'category' in ('utility', 'marketing', 'authentication') and t.category is distinct from d ->> 'category' then
      update integrations.wa_templates set category = d ->> 'category', updated_at = now() where id = t.id;   -- 998908
    end if;$q$, '');
end
$undo$;
drop function if exists public.school_template_set_meta_name(uuid, uuid, text);
drop function if exists public.school_template_save(uuid, text, text, text, text[], boolean);
drop function if exists public.school_template_list(uuid);
drop function if exists app.school_template_json(integrations.wa_templates);
drop function if exists app.school_template_free_name(uuid, text, text);
delete from integrations.wa_templates where purpose = 'school';
drop index if exists integrations.wa_templates_school_live;
alter table integrations.wa_templates drop constraint if exists wa_templates_school_text_blank;
alter table integrations.wa_templates drop constraint wa_templates_body_check1;
alter table integrations.wa_templates add constraint wa_templates_body_check1
  check (body ~ '\{\{1\}\}' and body !~ '\{\{[4-9]\}\}' and body !~ '^\s*\{\{[123]\}\}' and body !~ '\{\{[123]\}\}\s*$' and body !~ '\}\}\s*\{\{' and (body !~ '\{\{3\}\}' or body ~ '\{\{2\}\}'));
drop function if exists app.school_template_body_ok(text, integer);
alter table integrations.wa_templates drop constraint if exists wa_templates_school_shape;
alter table integrations.wa_templates drop constraint wa_templates_purpose_check;
alter table integrations.wa_templates add constraint wa_templates_purpose_check check (purpose in ('visit', 'followup', 'order_status', 'info', 'reminder', 'lead', 'offer'));
alter table integrations.wa_templates drop column previous_reject_code, drop column superseded_at, drop column edited, drop column source, drop column blanks, drop column school_kind;
delete from supabase_migrations.schema_migrations where version = '20261231998908';
commit;
