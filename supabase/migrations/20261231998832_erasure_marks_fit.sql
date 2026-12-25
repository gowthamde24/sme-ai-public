-- Erasing a person failed as a whole when a column refused the mark the erasure writes there (found 25 Dec 2026). The sweep writes `erased-1` in place of a number, address or host it finds inside a value, and
-- `erased:1` over a field that equals the person's NAME (a caller saved without a name is saved under the number). Nothing was ever half erased: the refusal (23514) undid the request, but the person could not be erased.
--   1. CHECKs that now also take the marks, and nothing else more than before:
--        the ordinary erasure failed:       prospects.phone, prospects.phone_key, call_handover_rules.phone, developer_sandbox_leads.phone, developer_sandbox_leads.email
--        saved under the value as the name: call_back_numbers.caller_phone, commerce_orders.phone, commerce_checkouts.phone, business_profile.billing_pin, students.admission_no, companies.gstin, evidence.url
--        a choice whose code is a number:   custom_field_values.value_choices
--   2. employee_call_people_phone_idx: a mark is not a phone number. The SECOND person of one employee's call list could not be erased (23505, the same mark twice).
--   3. app.call_settings_doc leaves out a hand-over rule without a real number: the API takes real numbers only, so a mark there would have stopped the shop's call settings from being read. Such a rule reaches nobody.
-- LOCKS: per table the new CHECK is added NOT VALID (no scan), the old one dropped, the new one renamed. The scans (validate) come last, together. The migration is one transaction, so the short exclusive locks last until its
--   end, scans included: these are small tables (one row per shop, person or saved item). lock_timeout: if a table is busy the migration gives up after 5 seconds with nothing changed instead of making every request wait behind
--   it; run it again. Every row passed the old CHECK and each new one takes all that the old one took, so validate cannot fail.
-- ORDER: before or after the API. No row is changed. pgTAP 486 also guards every column that is added to the sweep later.
-- Way back: the old CHECKs (only while no row holds a mark), the old index, call_settings_doc of 20261130090200.
set local lock_timeout = '5s';

do $$
declare
  r record;
begin
  for r in select * from (values
    ('call_back_numbers',       'call_back_numbers_caller_phone_check',       $c$caller_phone is null or caller_phone ~ '^\+[0-9]{8,15}$' or caller_phone ~ 'erased[:-]1'$c$),
    ('commerce_orders',         'commerce_orders_phone_check',                $c$phone ~ '^\+[0-9]{8,15}$' or phone ~ 'erased[:-]1'$c$),
    ('commerce_checkouts',      'commerce_checkouts_phone_check',             $c$phone ~ '^\+[0-9]{8,15}$' or phone ~ 'erased[:-]1'$c$),
    ('call_handover_rules',     'call_handover_rules_phone_check',            $c$phone is null or phone ~ '^\+?[0-9]{7,15}$' or phone ~ 'erased[:-]1'$c$),
    ('prospects',               'prospects_phone_check',                      $c$phone is null or phone ~ '^\+?[0-9 ()-]{6,20}$' or phone ~ 'erased[:-]1'$c$),
    ('prospects',               'prospects_phone_key_check',                  $c$phone_key is null or phone_key ~ '^[0-9]{6,15}$' or phone_key ~ 'erased[:-]1'$c$),
    ('developer_sandbox_leads', 'developer_sandbox_leads_phone_check',        $c$phone ~ '^\+91[6-9][0-9]{9}$' or phone ~ 'erased[:-]1'$c$),
    ('developer_sandbox_leads', 'developer_sandbox_leads_email_check',        $c$char_length(email) between 3 and 254 and (email ~ '^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$' or email ~ 'erased[:-]1')$c$),
    ('business_profile',        'business_profile_billing_pin_check',         $c$billing_pin is null or billing_pin ~ '^[1-9][0-9]{5}$' or billing_pin = 'erased:1'$c$),
    ('students',                'students_admission_no_check',                $c$admission_no ~ '^[A-Za-z0-9][A-Za-z0-9/._-]{0,29}$' or admission_no = 'erased:1'$c$),
    ('companies',               'companies_gstin_check',                      $c$gstin is null or (app.gstin_is_valid(gstin) and app.text_is_clean(gstin)) or gstin = 'erased:1'$c$),
    ('evidence',                'evidence_url_check',                         $c$(char_length(url) between 8 and 2048 and url ~* '^https?://[^/?#@[:space:][:cntrl:]<>"''\\]+([/?#][^[:space:][:cntrl:]<>"''\\]*)?$' and app.text_is_clean(url)) or url = 'erased:1'$c$),
    ('custom_field_values',     'custom_field_values_value_choices_check',    $c$app.cf_codes_ok(array_remove(value_choices, 'erased-1')) and app.text_is_clean(value_choices)$c$)
  ) v(tbl, con, expr) loop
    -- the CHECK must be there under its name, on one column: anything else is not the database this was written for
    if not exists (select 1 from pg_catalog.pg_constraint c where c.conrelid = ('public.' || r.tbl)::regclass and c.conname = r.con and c.contype = 'c' and cardinality(c.conkey) = 1) then
      raise exception 'erasure marks: % has no CHECK %', r.tbl, r.con;
    end if;
    execute format('alter table public.%I add constraint %I check (%s) not valid', r.tbl, r.con || '_n', r.expr);
    execute format('alter table public.%I drop constraint %I', r.tbl, r.con);
    execute format('alter table public.%I rename constraint %I to %I', r.tbl, r.con || '_n', r.con);
  end loop;
end $$;

create unique index employee_call_people_phone_idx_n on public.employee_call_people (tenant_id, employee_id, phone) where phone is not null and phone !~ 'erased';
drop index public.employee_call_people_phone_idx;
alter index public.employee_call_people_phone_idx_n rename to employee_call_people_phone_idx;

-- as in 20261130090200, plus the last condition of the inner query
create or replace function app.call_settings_doc(p_tenant uuid) returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  select s.settings || jsonb_build_object('handover', coalesce((select jsonb_agg(jsonb_build_object('topic', h.topic, 'person_name', h.person_name, 'phone', coalesce(h.phone, '')) order by h.topic)
                                                              from public.call_handover_rules h where h.tenant_id = p_tenant and h.phone is not null and h.phone !~ 'erased'), '[]'::jsonb))
    from public.call_settings s where s.tenant_id = p_tenant and s.campaign_id is null
$$;

alter table public.call_back_numbers       validate constraint call_back_numbers_caller_phone_check;
alter table public.commerce_orders         validate constraint commerce_orders_phone_check;
alter table public.commerce_checkouts      validate constraint commerce_checkouts_phone_check;
alter table public.call_handover_rules     validate constraint call_handover_rules_phone_check;
alter table public.prospects               validate constraint prospects_phone_check;
alter table public.prospects               validate constraint prospects_phone_key_check;
alter table public.developer_sandbox_leads validate constraint developer_sandbox_leads_phone_check;
alter table public.developer_sandbox_leads validate constraint developer_sandbox_leads_email_check;
alter table public.business_profile        validate constraint business_profile_billing_pin_check;
alter table public.students                validate constraint students_admission_no_check;
alter table public.companies               validate constraint companies_gstin_check;
alter table public.evidence                validate constraint evidence_url_check;
alter table public.custom_field_values     validate constraint custom_field_values_value_choices_check;
