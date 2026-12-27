-- New words for an approved template (migration 20261231998851): the old one is used until the new one is approved in that language, then the new one by itself; refused, paused or waiting = the old one.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.seed_t008();
select tests.seed_t009();
select tests.open_gate('a');
select app.operator_register_scheduler('outsider@test.local');
update public.platform_flags set enabled = true where key = 'outbox_enabled';
create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '' as $b$ select timestamptz '2026-11-02T11:00:00+05:30' $b$;

create function pg_temp.t(p_name text, p_lang text, p_status text default 'approved') returns void language sql as $$
  insert into integrations.wa_templates (id, tenant_id, name, language, category, purpose, body, status)
  values (gen_random_uuid(), tests.tid('a'), p_name, p_lang, 'utility', 'visit', 'Hello {{1}}, ' || replace(p_name, '_', ' ') || ' of {{2}} for {{3}} is here.', p_status)
  on conflict (tenant_id, name, language) do update set status = excluded.status $$;
-- which template the automatic confirmation takes, which one the reminder and a hand-made confirmation
create function pg_temp.confirms(p_lang text) returns text language sql as $$
  select coalesce((select w.name || '/' || w.language from integrations.wa_templates w where w.id = (c ->> 'template')::uuid), c ->> 'reason')
    from app.visit_confirmation_check(tests.tid('a'), tests.rid('tv_c'), tests.rid('tv'), '+919800000001', true, 'agreed', false, p_lang, app.outbox_now()) c $$;
create function pg_temp.sends(p_msg text, p_lang text) returns text language plpgsql as $$
declare m public.outbox_messages;
begin
  select * into m from public.outbox_messages where id = tests.rid(p_msg);
  m.language := p_lang;
  return app.wa_send_context(m, app.outbox_now()) -> 'template' ->> 'name';
end $$;
create function pg_temp.offered(p_lang text) returns text language sql as $$
  select string_agg(x.name, ',' order by x.name) from app.conversation_template_rows_in(tests.tid('a'), tests.rid('tv'), p_lang) x $$;

insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid('tv_c'), tests.tid('a'), tests.rid('a_company'), 'Ravi Test', '+919800000001');
insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid('tv'), tests.tid('a'), tests.rid('a_company'), tests.rid('tv_c'));
insert into public.outbox_settings (tenant_id, auto_send_enabled, per_customer_daily_limit, quiet_start_hour, quiet_end_hour, updated_by) values (tests.tid('a'), true, 5, 21, 9, tests.uid('a_owner')) on conflict (tenant_id) do update set auto_send_enabled = true;
insert into integrations.whatsapp_accounts (tenant_id, waba_id, phone_number_id, token_ref, status) values (tests.tid('a'), '1234567890', '9876543210', 'WA_TOKEN_A', 'active');
insert into public.store_visits (id, tenant_id, lead_id, contact_id, visit_date, starts_at, ends_at, status, request_sha256, created_by)
values (tests.rid('v'), tests.tid('a'), tests.rid('tv'), tests.rid('tv_c'), '2026-11-04', '2026-11-04T15:00:00+05:30', '2026-11-04T15:30:00+05:30', 'booked', repeat('a', 64), tests.uid('a_owner'));
insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, channel, body, language, category, status, reason, source, created_by, scheduled_for, request_sha256)
select tests.rid(x), tests.tid('a'), tests.rid('tv'), tests.rid('tv_c'), 'whatsapp', 'About your visit.', 'te', 'visit', 'queued', 'auto_allowed', 'system', tests.uid('a_owner'), app.outbox_now(), repeat('b', 64) from unnest(array['rem', 'conf']) x;
update public.store_visits set status = 'confirmed', confirmed_at = now() where id = tests.rid('v');
update public.store_visits set reminder_message_id = tests.rid('rem'), confirmation_message_id = tests.rid('conf') where id = tests.rid('v');

-- A. the old ones are approved in every language, as for a business of today
select pg_temp.t(n, l) from unnest(array['visit_reminder', 'visit_confirmation', 'visit_booked']) n, unnest(array['en', 'te', 'hi', 'kn']) l;
select is(pg_temp.confirms(l) || ' ' || pg_temp.sends('rem', l) || ' ' || pg_temp.sends('conf', l), 'visit_booked/' || l || ' visit_reminder visit_confirmation', 'A1 the old words are used: ' || l) from unnest(array['en', 'te', 'hi', 'kn']) l;

-- B. the new ones are there and not approved: nothing changes, in no language
do $$ declare s text; l text; n text; begin
  create temp table seen (state text, lang text, got text);
  foreach s in array array['draft', 'submitted', 'rejected', 'paused', 'disabled'] loop
    foreach l in array array['te', 'hi', 'kn'] loop
      foreach n in array array['visit_reminder', 'visit_confirmation', 'visit_booked'] loop perform pg_temp.t(n || '_spoken', l, s); end loop;
      insert into seen values (s, l, pg_temp.confirms(l) || ' ' || pg_temp.sends('rem', l) || ' ' || pg_temp.sends('conf', l) || ' ' || pg_temp.offered(l));
    end loop;
  end loop;
end $$;
select is(got, 'visit_booked/' || lang || ' visit_reminder visit_confirmation visit_booked,visit_confirmation,visit_reminder', 'B1 ' || state || ': the old words stay: ' || lang) from seen;

-- C. Telugu is approved, Hindi still waits, Kannada was refused
select pg_temp.t(n || '_spoken', 'te', 'approved'), pg_temp.t(n || '_spoken', 'hi', 'submitted'), pg_temp.t(n || '_spoken', 'kn', 'rejected') from unnest(array['visit_reminder', 'visit_confirmation', 'visit_booked']) n;
select is(pg_temp.confirms('te') || ' ' || pg_temp.sends('rem', 'te') || ' ' || pg_temp.sends('conf', 'te'), 'visit_booked_spoken/te visit_reminder_spoken visit_confirmation_spoken', 'C1 te approved: the new words, by themselves');
select is(pg_temp.confirms('hi') || ' ' || pg_temp.sends('rem', 'hi') || ' ' || pg_temp.sends('conf', 'hi'), 'visit_booked/hi visit_reminder visit_confirmation', 'C2 hi waits: the old ones');
select is(pg_temp.confirms('kn') || ' ' || pg_temp.sends('rem', 'kn') || ' ' || pg_temp.sends('conf', 'kn'), 'visit_booked/kn visit_reminder visit_confirmation', 'C3 kn refused: the old ones');
select is(pg_temp.confirms('en') || ' ' || pg_temp.sends('rem', 'en') || ' ' || pg_temp.sends('conf', 'en'), 'visit_booked/en visit_reminder visit_confirmation', 'C4 English has no new words');
select is(pg_temp.offered('te'), 'visit_booked_spoken,visit_confirmation_spoken,visit_reminder_spoken', 'C5 a person picks from the new ones only');
select is(pg_temp.offered('hi'), 'visit_booked,visit_confirmation,visit_reminder', 'C6 and in Hindi from the old ones');

-- D. then the others are approved too; a new one that WhatsApp stops later gives the old one back
select pg_temp.t(n || '_spoken', l) from unnest(array['visit_reminder', 'visit_confirmation', 'visit_booked']) n, unnest(array['hi', 'kn']) l;
select is(pg_temp.confirms(l) || ' ' || pg_temp.sends('rem', l) || ' ' || pg_temp.sends('conf', l), 'visit_booked_spoken/' || l || ' visit_reminder_spoken visit_confirmation_spoken', 'D1 approved: the new words: ' || l) from unnest(array['te', 'hi', 'kn']) l;
select pg_temp.t('visit_booked_spoken', 'te', 'paused');
select is(pg_temp.confirms('te'), 'visit_booked/te', 'D2 paused: the old booking confirmation again, not the general one');
select pg_temp.t('visit_booked', 'te', 'paused');
select is(pg_temp.confirms('te'), 'visit_confirmation_spoken/te', 'D3 no booking confirmation at all: the general one, in its new words');

-- E. a business that connected after the new words: only those in te / hi / kn, English as before
delete from integrations.wa_templates w where w.tenant_id = tests.tid('a') and w.language <> 'en' and w.name not like '%\_spoken';
select pg_temp.t('visit_booked_spoken', 'te');
select is(pg_temp.confirms(l) || ' ' || pg_temp.sends('rem', l), 'visit_booked_spoken/' || l || ' visit_reminder_spoken', 'E1 ' || l) from unnest(array['te', 'hi', 'kn']) l;
delete from integrations.wa_templates w where w.tenant_id = tests.tid('a') and w.name not in ('visit_booked_spoken');
select is(app.visit_confirmation_setting(tests.tid('a')) ->> 'visit_confirmation_blocked_by', null, 'E2 the settings do not say "not approved" when only the new one is');

-- F. a message made from the old template before the change goes with exactly that one
select pg_temp.t('visit_booked', 'te');
select pg_temp.t('visit_booked_spoken', 'te');
insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, channel, body, language, category, status, reason, source, created_by, scheduled_for, request_sha256, wa_template_id, wa_template_lengths)
select tests.rid('made'), tests.tid('a'), tests.rid('tv'), tests.rid('tv_c'), 'whatsapp', 'Hello Ravi, visit booked of City Dental for Wed is here.', 'te', 'visit', 'queued', 'auto_allowed', 'system', tests.uid('a_owner'), app.outbox_now(), repeat('c', 64), w.id, array[4, 11, 3]
  from integrations.wa_templates w where w.tenant_id = tests.tid('a') and w.name = 'visit_booked' and w.language = 'te';
select is(pg_temp.sends('made', 'te'), 'visit_booked', 'F1 it keeps its template, also when the new one is approved');

-- G. the reason of a refusal reaches the page; nobody calls the helper from outside
update integrations.wa_templates set status = 'rejected', reject_code = 'INVALID_FORMAT' where tenant_id = tests.tid('a') and name = 'visit_booked_spoken' and language = 'te';
select is((select app.wa_template_json(w) ->> 'reject_code' from integrations.wa_templates w where w.tenant_id = tests.tid('a') and w.name = 'visit_booked_spoken' and w.language = 'te'), 'INVALID_FORMAT', 'G1 the closed reason word');
select ok(not has_function_privilege('authenticated', 'app.wa_template_newer(text)', 'execute'), 'G2 internal');
select * from finish();
rollback;
