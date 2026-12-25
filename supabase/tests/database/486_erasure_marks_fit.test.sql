-- Migration 20261231998832: a person's erasure must never fail because a column refuses the mark it writes.
-- The sweep (app.erasure_sweep) writes two marks: `erased-1` in place of a number, address or host found inside a text, and the registry's replacement (`erased:1`) for a field that equals the person's NAME
-- (a caller saved without a name is saved under the number). One refusal (23514, 23505) undoes the whole erasure.
-- A  THE GUARD: every column of the sweep takes both marks, or is named below with the reason why that mark can never be written there. A new column of erasure.registry is caught here
-- B  the ordinary erasure: the person's number or e-mail stands in the table  C  a person saved under the number as their name  D  two people of one call list  E  the CHECKs still refuse anything else
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.er_plant('a');
create function pg_temp.q(p_sql text) returns text language plpgsql as $$ begin return tests.scalar_as(tests.uid('a_owner'), p_sql); exception when others then return 'ERR:' || sqlstate || ' ' || sqlerrm; end $$;
-- makes a contact and erases it the real way (the Owner, with the number's key recorded)
create function pg_temp.erase(p_key text, p_name text, p_phone text default null, p_email text default null) returns text language plpgsql as $$
begin
  insert into public.contacts (id, tenant_id, full_name, phone, email) values (tests.rid(p_key), tests.tid('a'), p_name, p_phone, p_email);
  if p_phone is not null or p_email is not null then
    perform pg_temp.q(format('select public.record_contact_keys(%L, %L::jsonb)::text', tests.rid(p_key),
      jsonb_strip_nulls(jsonb_build_object('version', 1, 'phone', case when p_phone is not null then md5(p_key) || md5(p_key || 'x') end, 'email', case when p_email is not null then md5(p_key || 'e') || md5(p_key || 'y') end))));
  end if;
  perform pg_temp.q(format('select public.request_erasure(%L, %L, ''contact'', %L)::text', tests.rid('r_' || p_key), tests.tid('a'), tests.rid(p_key)));
  return pg_temp.q(format('select public.execute_erasure(%L, false) ->> ''status''', tests.rid('r_' || p_key)));
end $$;
create function pg_temp.held(p_table text, p_column text, p_value text) returns bigint language plpgsql as $$
declare n bigint;
begin execute format('select count(*) from public.%I where tenant_id = $1 and %I = $2', p_table, p_column) into n using tests.tid('a'), p_value; return n; end $$;

-- ============================================================================ A. the guard
create temp table never_written (col text, mark text, why text);
insert into never_written values
  ('consent_events.evidence_ref', 'erased-1', 'a reference begins with a word and a colon: only the number after them is replaced, the whole is never the mark'),
  ('evidence.reference', 'erased-1', 'the same'),
  ('evidence.url', 'erased-1', 'an address begins with http(s)://: only what follows is replaced'),
  ('students.child_label', 'erased-1', 'a label may hold no digit and no @: no number or address can be found in it'),
  ('own_voices.consent_sentence', 'erased-1', 'the sentence has at least 20 characters around the number'),
  ('own_voices.consent_sentence', 'erased:1', 'a whole sentence of 20 characters is nobody''s name'),
  ('companies.gstin', 'erased-1', 'a tax number holds letters between its digits: no phone number, address or host fits into it'),
  ('business_profile.billing_pin', 'erased-1', 'six digits: a phone number has at least seven');
create temp table refused (col text, mark text, err text);
insert into public.erasure_requests (id, tenant_id, scope, subject_id, requested_by, status, execute_after) values (tests.rid('marks'), tests.tid('a'), 'contact', tests.rid('a_contact'), tests.uid('a_owner'), 'executing', now());
select set_config('app.erasure_request', tests.rid('marks')::text, true) is not null as door_open \gset
do $$
declare r record; v text; n bigint;
begin
  for r in select g.table_name t, g.column_name c, g.strategy = 'substring_array' as arr, g.replacement from erasure.registry g where g.scope = 'sweep' loop
    foreach v in array array['erased-1', r.replacement] loop
      begin
        execute format('update public.%1$I set %2$I = %3$s where ctid = (select ctid from public.%1$I where tenant_id = $1 and %2$I is not null limit 1)', r.t, r.c, case when r.arr then format('array[%L]', v) else format('%L', v) end)
          using tests.tid('a');
        get diagnostics n = row_count;
        raise exception 'undo' using errcode = 'ZZ001';
      exception
        when sqlstate 'ZZ001' then
          if n = 0 then insert into refused values (r.t || '.' || r.c, v, 'no row planted'); end if;
        when others then
          insert into refused values (r.t || '.' || r.c, v, sqlstate || ' ' || sqlerrm);
      end;
    end loop;
  end loop;
end $$;
select set_config('app.erasure_request', '', true) is not null as door_shut \gset
delete from public.erasure_requests where id = tests.rid('marks');
select is((select coalesce(string_agg(distinct f.col || ' ' || f.mark || ': ' || f.err, '; '), '') from refused f where not exists (select 1 from never_written w where w.col = f.col and w.mark = f.mark)), '',
  'A1 every column of the sweep takes what the erasure writes (else erasing a person fails as a whole)');
select is((select coalesce(string_agg(w.col || ' ' || w.mark, '; '), '') from never_written w where not exists (select 1 from refused f where f.col = w.col and f.mark = w.mark)), '', 'A2 the list of reasons has no stale line');

-- ============================================================================ B. the person's number or e-mail stands in the table
update public.prospects set phone = '+91 90000 00061', phone_key = '919000000061' where tenant_id = tests.tid('a') and phone is not null;
select is(pg_temp.erase('b1', 'Pros Qxjv', '+919000000061'), 'executed', 'B1 a person Lead Finder also found is erased');
select is(pg_temp.held('prospects', 'phone', 'erased-1') || '/' || pg_temp.held('prospects', 'phone_key', 'erased-1'), '1/1', 'B2 the number is gone from the prospect');
update public.call_handover_rules set phone = '+919000000062' where tenant_id = tests.tid('a');
insert into public.call_settings (tenant_id, settings, updated_by) select tests.tid('a'), '{}'::jsonb, tests.uid('a_owner') where not exists (select 1 from public.call_settings where tenant_id = tests.tid('a') and campaign_id is null);
select is(jsonb_array_length(app.call_settings_doc(tests.tid('a')) -> 'handover'), 1, 'B3 the hand-over person is in the call settings');
select is(pg_temp.erase('b2', 'Rule Qxjv', '+919000000062'), 'executed', 'B4 a person who is a hand-over person is erased');
select is(pg_temp.held('call_handover_rules', 'phone', 'erased-1'), 1::bigint, 'B5 the number is gone from the rule');
select is(app.call_settings_doc(tests.tid('a')) -> 'handover', '[]'::jsonb, 'B6 a rule without a number is no rule: the call settings can still be read (the API takes real numbers only)');
update public.developer_sandbox_leads set phone = '+919000000063', email = 'dev.qxjv@canary.test' where tenant_id = tests.tid('a');
select is(pg_temp.erase('b3', 'Dev Qxjv', '+919000000063', 'dev.qxjv@canary.test'), 'executed', 'B7 a person a program posted as a test lead is erased');
select is(pg_temp.held('developer_sandbox_leads', 'phone', 'erased-1') || '/' || pg_temp.held('developer_sandbox_leads', 'email', 'erased-1'), '1/1', 'B8 number and e-mail are gone from the test lead');

-- ============================================================================ C. saved under the number as the name
create temp table by_name (n int, t text, c text, v text);
insert into by_name values (1, 'call_back_numbers', 'caller_phone', '+919000000071'), (2, 'commerce_orders', 'phone', '+919000000072'), (3, 'commerce_checkouts', 'phone', '+919000000073'), (4, 'call_handover_rules', 'phone', '+919000000074'),
  (5, 'prospects', 'phone', '+919000000075'), (6, 'prospects', 'phone_key', '919000000076'), (7, 'developer_sandbox_leads', 'phone', '+919000000077'), (8, 'developer_sandbox_leads', 'email', 'name.qxjv@canary.test'),
  (9, 'business_profile', 'billing_pin', '515671');
create function pg_temp.by_name(p_n int) returns text language plpgsql as $$
declare b by_name; v text;
begin
  select * into b from by_name where n = p_n;
  execute format('update public.%1$I set %2$I = $2 where ctid = (select ctid from public.%1$I where tenant_id = $1 and %2$I is not null limit 1)', b.t, b.c) using tests.tid('a'), b.v;
  v := pg_temp.held(b.t, b.c, b.v)::text;
  return v || ' ' || pg_temp.erase('c' || p_n, b.v) || ' ' || pg_temp.held(b.t, b.c, b.v) || ' ' || pg_temp.held(b.t, b.c, 'erased:1');
end $$;
select is(pg_temp.by_name(b.n), '1 executed 0 1', format('C%s a person saved as the value of %s.%s is erased: it was there, now the mark is', b.n, b.t, b.c)) from by_name b order by b.n;

-- ============================================================================ D. two people of one employee's call list
insert into public.employee_call_people (tenant_id, employee_id, name, phone, agreed_how, agreed_on, agreed_words) values
  (tests.tid('a'), tests.rid('a_er_emp'), 'Eca Qxjv', '+919000000081', 'phone', date '2026-11-20', 'said yes'), (tests.tid('a'), tests.rid('a_er_emp'), 'Ecb Qxjv', '+919000000082', 'phone', date '2026-11-20', 'said yes');
select is(pg_temp.erase('d1', 'Eca Qxjv', '+919000000081'), 'executed', 'D1 the first person of the list is erased');
select is(pg_temp.erase('d2', 'Ecb Qxjv', '+919000000082'), 'executed', 'D2 and the second: two marks are not the same number twice');
insert into public.employee_call_people (tenant_id, employee_id, name, phone) values (tests.tid('a'), tests.rid('a_er_emp'), 'Ecc', '+919000000083');
select throws_ok(format('insert into public.employee_call_people (tenant_id, employee_id, name, phone) values (%L, %L, ''Ecd'', ''+919000000083'')', tests.tid('a'), tests.rid('a_er_emp')), '23505', null, 'D3 a real number still stands once in a list');

-- ============================================================================ E. nothing else is let in
create function pg_temp.put(p_table text, p_column text, p_value text) returns text language plpgsql as $$
begin
  execute format('update public.%1$I set %2$I = $2 where ctid = (select ctid from public.%1$I where tenant_id = $1 limit 1)', p_table, p_column) using tests.tid('a'), p_value;
  return 'taken';
exception when others then return sqlstate; end $$;
select is(pg_temp.put(x.t, x.c, x.v), '23514', format('E %s.%s refuses "%s"', x.t, x.c, x.v))
  from (select b.t, b.c, w.v from by_name b, (values ('call me'), ('erased'), ('12')) w(v)) x order by x.t, x.c, x.v;
select is((select count(*) from pg_constraint c where c.contype = 'c' and not c.convalidated and c.conrelid in (select ('public.' || table_name)::regclass from erasure.registry where scope = 'sweep') and c.conname ~ '(phone|email|pin|gstin|url|choices|admission)'), 0::bigint, 'E9 every widened CHECK is validated');
select * from finish();
rollback;
