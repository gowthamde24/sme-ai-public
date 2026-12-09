-- Migration 20261231997902: starter "What you sell" lists for more industry packs (data only). Every starter's column set must be accepted by the same function that saves a list's columns; the textiles starters and
-- the pack without starters are unchanged.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();

-- every starter row, made as a real list and its columns saved as the Owner would: a bad column set shows as pack/ord:SQLSTATE
create function pg_temp.check_all() returns text language plpgsql as $$
declare
  r record;
  v_list uuid;
  v_bad text := '';
  v_out text;
begin
  perform tests.as_aal('aal2');
  for r in select * from public.sell_list_starters where pack_code <> 'textiles' order by pack_code, ord loop
    v_list := gen_random_uuid();
    begin
      v_out := tests.scalar_as(tests.uid('a_owner'), format($q$select public.sell_list_create(%L, %L, %L, %L)::text$q$, tests.tid('a'), v_list, r.name, r.kind));
      v_out := tests.scalar_as(tests.uid('a_owner'), format($q$select public.sell_list_columns_put(%L, %L, %L::jsonb, true)::text$q$, tests.tid('a'), v_list, r.columns::text));
      v_out := tests.scalar_as(tests.uid('a_owner'), format($q$select public.sell_list_remove(%L, %L)::text$q$, tests.tid('a'), v_list));
    exception when others then
      v_bad := v_bad || r.pack_code || '/' || r.ord || ':' || sqlstate || ' ';
    end;
  end loop;
  return v_bad;
end $$;

select is(pg_temp.check_all(), '', 'A1: every new starter list is accepted by the list functions');
select cmp_ok((select count(distinct pack_code) from public.sell_list_starters where pack_code <> 'textiles'), '>=', 30::bigint, 'A2: the other packs have starters');
select is((select count(*)::int from public.sell_list_starters where pack_code = 'textiles'), 6, 'A3: the textiles starters are unchanged');
select is((select count(*)::int from public.sell_list_starters where pack_code = 'general_business'), 0, 'A4: a pack with no starters stays without');
select is((select kind || '/' || jsonb_array_length(columns)::text from public.sell_list_starters where pack_code = 'real_estate' and ord = 1), 'other/9', 'A5: a property has nine columns (price, type, BHK, area, location, availability, photo, brochure, description)');
select is((select count(*)::int from public.sell_list_starters s where not exists (select 1 from packs.pack_versions v where v.code = s.pack_code)), 0, 'A6: every starter belongs to a pack that exists');

-- B. a workspace on one of these packs gets its list from the Owner's button
update packs.workspace_pack set pack_code = 'real_estate', pack_version = (select max(v.version) from packs.pack_versions v where v.code = 'real_estate') where tenant_id = tests.tid('a');
select is((select tests.scalar_as(tests.uid('a_owner'), format($q$select (public.sell_lists_starters_make(%L)) ->> 'created'$q$, tests.tid('a')))), '["Properties"]', 'B1: a real estate workspace gets its Properties list');
select is((select tests.scalar_as(tests.uid('a_owner'), format($q$select (public.sell_lists_starters_make(%L)) ->> 'created'$q$, tests.tid('a')))), '[]', 'B2: a second press makes nothing twice');

select * from finish();
rollback;
