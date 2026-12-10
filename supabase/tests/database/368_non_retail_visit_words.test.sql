-- Non-retail visit words (migrations 20261231997953 to 20261231997955): real estate, clinic and coaching version 3 and digital products version 2 carry the Telugu, Hindi and Kannada visit words;
-- a workspace on the version before is moved up; the "digital" list no longer offers "Collect in shop".
begin;
select no_plan();
select tests.seed_two_tenants();

select is((select count(*) from packs.pack_versions where (code, version) in (('real_estate', 3), ('clinic', 3), ('coaching', 3), ('digital_products', 2))), 4::bigint, 'A1: the four new pack versions are there');
select is((select manifest -> 'labels' -> 'te' ->> 'word.visit' from packs.pack_versions where code = 'real_estate' and version = 3), 'సైట్ విజిట్', 'A2: real estate, Telugu: site visit');
select is((select manifest -> 'labels' -> 'hi' ->> 'word.visits' from packs.pack_versions where code = 'real_estate' and version = 3), 'साइट विज़िट', 'A3: real estate, Hindi');
select is((select manifest -> 'labels' -> 'kn' ->> 'nav.item.visits' from packs.pack_versions where code = 'coaching' and version = 3), 'ಕೌನ್ಸೆಲಿಂಗ್', 'A4: coaching, Kannada');
select is((select manifest -> 'labels' -> 'te' ->> 'nav.tab.visits' from packs.pack_versions where code = 'digital_products' and version = 2), 'కాల్స్', 'A5: digital products, Telugu: calls');
select is((select manifest -> 'labels' -> 'en' ->> 'word.visit' from packs.pack_versions where code = 'clinic' and version = 3), (select manifest -> 'labels' -> 'en' ->> 'word.visit' from packs.pack_versions where code = 'clinic' and version = 2), 'A6: the English words did not change');
select is((select (manifest -> 'modules') from packs.pack_versions where code = 'clinic' and version = 3), (select (manifest -> 'modules') from packs.pack_versions where code = 'clinic' and version = 2), 'A7: the modules did not change');

update packs.workspace_pack set pack_code = 'clinic', pack_version = 2 where tenant_id = tests.tid('a');
update packs.workspace_pack w
   set pack_version = case w.pack_code when 'digital_products' then 2 else 3 end
 where ((w.pack_code in ('real_estate', 'clinic', 'coaching') and w.pack_version = 2) or (w.pack_code = 'digital_products' and w.pack_version = 1))
   and exists (select 1 from packs.pack_versions v where v.code = w.pack_code and v.version = case w.pack_code when 'digital_products' then 2 else 3 end);
select is((select pack_code || ' ' || pack_version from packs.workspace_pack where tenant_id = tests.tid('a')), 'clinic 3', 'B1: a workspace on clinic version 2 is on version 3 (the migration''s own statement)');

select is(position('Collect in shop' in pg_get_functiondef('public.sell_list_create(uuid,uuid,text,text)'::regprocedure)), 0, 'C1: the digital list does not offer Collect in shop');
select ok(position('Collect in person' in pg_get_functiondef('public.sell_list_create(uuid,uuid,text,text)'::regprocedure)) > 0, 'C2: it offers Collect in person');

select * from finish();
rollback;
