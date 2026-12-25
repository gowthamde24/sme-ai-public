-- Migration 20261231998823: nothing of a list about people reaches the phone pack (calls, practice, the WhatsApp reply); for every other list the pack is what it was.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('outsider@test.local');
create function pg_temp.pack(p_tenant text, p_user text default 'outsider') returns jsonb language plpgsql as $$
begin return (tests.scalar_as(tests.uid(p_user), format($q$select public.phone_fact_pack(%L)::text$q$, tests.tid(p_tenant))))::jsonb;
exception when others then return to_jsonb('ERR:' || sqlstate); end $$;
-- one list with an item that has a name, an exact price, a range and a short description; every told text carries the mark, so the pack shows what is read. "Label:type|Label:type" are the owner's own columns
create function pg_temp.add_list(p_tenant text, p_mark text, p_title text, p_columns text default '') returns void language plpgsql as $$
declare v_list uuid := gen_random_uuid();
begin
  insert into public.sell_lists (id, tenant_id, name, kind, sort_order, created_by) values (v_list, tests.tid(p_tenant), p_title, 'other', (select count(*) + 1 from public.sell_lists where tenant_id = tests.tid(p_tenant)), tests.uid(p_tenant || '_owner'));
  insert into public.sell_list_columns (id, tenant_id, list_id, key, label, type, choices, role, billing_period, quote_default, sort_order) values
    (gen_random_uuid(), tests.tid(p_tenant), v_list, 'p', 'Price', 'rupees', '{}', 'price', 'one_time', true, 1), (gen_random_uuid(), tests.tid(p_tenant), v_list, 'f', 'From', 'rupees', '{}', 'price', 'from', false, 2),
    (gen_random_uuid(), tests.tid(p_tenant), v_list, 'u', 'Up to', 'rupees', '{}', 'price', 'up_to', false, 3), (gen_random_uuid(), tests.tid(p_tenant), v_list, 'd', 'About', 'text', '{}', 'description', null, false, 4);
  insert into public.sell_list_columns (id, tenant_id, list_id, key, label, type, sort_order) select gen_random_uuid(), tests.tid(p_tenant), v_list, 'x' || n, split_part(c, ':', 1), coalesce(nullif(split_part(c, ':', 2), ''), 'text'), 4 + n
    from unnest(string_to_array(nullif(p_columns, ''), '|')) with ordinality u(c, n);
  insert into public.sell_list_rows (id, tenant_id, list_id, name, cells, active, created_at, created_by) values
    (gen_random_uuid(), tests.tid(p_tenant), v_list, p_mark || ' exact', '{"p": 123400}', true, now(), tests.uid(p_tenant || '_owner')), (gen_random_uuid(), tests.tid(p_tenant), v_list, p_mark || ' range', '{"f": 567800, "u": 667800}', true, now(), tests.uid(p_tenant || '_owner')),
    (gen_random_uuid(), tests.tid(p_tenant), v_list, p_mark || ' about', '{"d": "words"}', true, now(), tests.uid(p_tenant || '_owner')), (gen_random_uuid(), tests.tid(p_tenant), v_list, p_mark || ' bare', '{}', true, now(), tests.uid(p_tenant || '_owner'));
end $$;
create function pg_temp.of_people(p_title text, p_columns text default '') returns boolean language plpgsql as $$   -- through the tables, one list at a time
declare v boolean;
begin
  delete from public.sell_list_rows where tenant_id = tests.tid('b'); delete from public.sell_list_columns where tenant_id = tests.tid('b'); delete from public.sell_lists where tenant_id = tests.tid('b');
  perform pg_temp.add_list('b', 'Mark', p_title, p_columns);
  return cardinality(app.sell_people_lists(tests.tid('b'))) = 1;
end $$;
set local session_replication_role = replica;   -- test data

-- ---- A: the title
select is((select string_agg(t, ', ' order by n) from unnest(array['Students', 'Patients', 'Members', 'Customers', 'Guests', 'Tenants', 'Staff', 'Leads', 'Admissions', 'Appointments', 'Visitors', 'Contacts', 'Udhaar list', 'Credit list', '10th class students', 'VIP customers', 'Hostel students',
    'Students (hostel)', 'Students of 10th class', 'Customer list 2026', 'Contact list', 'vidyarthulu list', 'విద్యార్థుల జాబితా', 'కస్టమర్లు', 'ఉద్దెర లిస్ట్', 'छात्रों की सूची', 'ग्राहक लिस्ट', 'उधार लिस्ट', 'ವಿದ್ಯಾರ್ಥಿಗಳ ಪಟ್ಟಿ', 'ಗ್ರಾಹಕರು', 'ಉದ್ರಿ ಪಟ್ಟಿ']) with ordinality u(t, n)
  where not pg_temp.of_people(t)), null, 'A1: a title that ends in a word for people, in four languages and in Latin letters');
select is((select string_agg(t, ', ' order by n) from unnest(array['Guest rooms', 'Student kits', 'Customer favourites', 'Kids wear', 'Gifts for customers', 'Courses for students', 'Staff uniforms', 'Student hostel', 'Membership plans', 'Contact lenses', 'Credit cards', 'Appointment types', 'Sarees', 'Flats', 'Class 10', 'List',
    'విద్యార్థుల పుస్తకాలు', 'పిల్లల బట్టలు', 'छात्रों की किताबें', 'छात्रों के लिए कोर्स', 'ಮಕ್ಕಳ ಬಟ್ಟೆ']) with ordinality u(t, n) where pg_temp.of_people(t)), null, 'A2: a title with goods after that word, or for people, is no list of people');

-- ---- B: the columns
select is((select string_agg(c, ', ' order by n) from unnest(array['Father''s name|Phone', 'Father''s name|Admission no.', 'Patient ID|Diagnosis', 'Student name|Marks:number', 'Customer name|Due amount:rupees', 'Student|Attendance:number', 'విద్యార్థి పేరు|మార్కులు:number', 'कस्टमर नाम|बकाया:rupees', 'ಗ್ರಾಹಕರ ಹೆಸರು|ಬಾಕಿ:rupees']) with ordinality u(c, n)
  where not pg_temp.of_people('10th A', c)), null, 'B1: a record of a person beside who it is');
select is((select string_agg(c, ', ' order by n) from unnest(array['Child age:number', 'Staff name', 'Guest entry', 'Member only:yes_no', 'Customer care number', 'Weaver name', 'Doctor name', 'Blood group', 'Father''s name', 'Marks:number', 'Student name', 'Due amount:rupees']) with ordinality u(c, n)
  where pg_temp.of_people('Things', c)), null, 'B2: one column alone never removes a list');
select is((select string_agg(c, ', ' order by n) from unnest(array['Child age:number|Staff name|Guest entry|Member only:yes_no|Customer care number|Weaver name|Doctor name|Blood group', 'Owner phone|Balance amount:rupees', 'Customer care number|Balance:number', 'Weaver name|Phone|Balance:number', 'Patient age:number|Blood group|Report time:duration',
    'Max marks:number|Student discount:number|Attendance required:yes_no']) with ordinality u(c, n) where pg_temp.of_people('Things', c)), null, 'B3: nor do several of those together');
select is((select string_agg(s.name, ', ') from public.sell_list_starters s where app.sell_title_is_people(s.name)), null, 'B4: no starter list of ours is one');

-- ---- C: the pack
select pg_temp.add_list('a', 'Goods', 'Sarees', 'Weaver name|Doctor name');
create temp table before_people as select pg_temp.pack('a') as p;
select ok((select p::text like '%Goods exact%' and p::text like '%Goods range%' and p::text like '%Goods about%' and p::text like '%Goods bare%' from before_people), 'C1: all four kinds of item of a goods list are read');
select pg_temp.add_list('a', 'Made-up Person', '10th class students'), pg_temp.add_list('a', 'Made-up Debtor', 'Shop book', 'Customer name|Due amount:rupees');
select is(pg_temp.pack('a'), (select p from before_people), 'C2: with two lists of people added the pack is the same to the letter: no name, item, price or range of them');
select pg_temp.add_list('a', 'More goods', 'Guest rooms', 'Member only:yes_no');
create temp table with_goods as select pg_temp.pack('a') as p;
select is(pg_temp.pack('a', 'b_owner'), '"ERR:42501"'::jsonb, 'C3: another shop is still refused');
select ok(not has_function_privilege('authenticated', 'app.sell_people_lists(uuid)', 'execute') and not has_function_privilege('anon', 'app.sell_people_lists(uuid)', 'execute'), 'C4: the new reader is internal');

-- ---- D: the way back, and with it the proof that lists not about people were always read like this
delete from public.sell_list_rows where tenant_id = tests.tid('a') and name like 'Made-up%';
do $back$
declare f text; v_def text; c_new constant text := ' and l.id <> all ((select app.sell_people_lists(p_tenant_id))::uuid[])';
begin
  foreach f in array array['app.phone_exact_prices(uuid,integer)', 'app.phone_price_ranges(uuid,integer)', 'app.phone_list_names(uuid,integer)', 'public.phone_fact_pack(uuid)'] loop
    v_def := pg_get_functiondef(f::regprocedure);
    if (length(v_def) - length(replace(v_def, c_new, ''))) / length(c_new) <> 1 then
      raise exception 'way back: % has changed', f;
    end if;
    execute replace(v_def, c_new, '');
  end loop;
end;
$back$;
select is(pg_temp.pack('a'), (select p from with_goods), 'D1: the readers of before give exactly the same pack for lists not about people');
select pg_temp.add_list('a', 'Made-up Person', 'VIP customers');
select ok(position('Made-up Person bare' in pg_temp.pack('a')::text) > 0, 'D2: and before this migration the names of a list of people were read');

select * from finish();
rollback;
