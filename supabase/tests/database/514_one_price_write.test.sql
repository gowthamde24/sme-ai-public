-- One price write (migration 20261231998867): the item page's save writes its price through app.price_apply, the same write as the one save for prices; who may is unchanged.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.save_item(p_user text, p_price text, p_change boolean, p_id text default 'i1') returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.catalogue_item_save(%L, %L, 'Kanchi silk, red', 'kanchi_pattu', array['red'], 'none', null, '{}', '10k_25k', 'in_stock', false, %s, %L, null)::text$q$,
                                   tests.rid(p_id), tests.tid('a'), p_price, p_change)) $$;
create function pg_temp.price(p_id text default 'i1') returns bigint language sql as $$ select price_paise from public.catalogue_items where id = tests.rid(p_id) $$;

select ok(pg_temp.save_item('a_owner', '1250000', true) not like 'ERR:%', 'A1: the Owner creates an item with a price');
select is(pg_temp.price(), 1250000::bigint, 'A2: the price is written');
select ok(pg_temp.save_item('a_owner', '1300000', true) not like 'ERR:%', 'A3: the Owner changes it on the item page');
select is(pg_temp.price(), 1300000::bigint, 'A4: the new price');
select ok(pg_temp.save_item('a_owner', 'null', false) not like 'ERR:%', 'A5: a save without a price change...');
select is(pg_temp.price(), 1300000::bigint, 'A6: ...keeps the price');
select ok(exists (select 1 from public.audit_events a where a.entity_id = tests.rid('i1') and a.action = 'catalogue_item.update'
                    and a.old_values ->> 'price_paise' = '1250000' and a.new_values ->> 'price_paise' = '1300000'), 'A7: the change is audited as an item update');
select ok(pg_temp.sc('a_owner', format($q$select public.catalogue_price_undo(%L, %L)::text$q$, tests.tid('a'), tests.rid('i1'))) not like 'ERR:%', 'A8: the 30-day undo still works');
select is(pg_temp.price(), 1250000::bigint, 'A9: the old price is back');
select is(pg_temp.save_item('a_admin', '1400000', true), 'ERR:42501', 'A10: an Admin still cannot change a price');
select is(pg_temp.price(), 1250000::bigint, 'A11: unchanged');
select ok(pg_temp.save_item('a_owner', '700000', true, 'i2') not like 'ERR:%', 'B1: a NEW item created with a price');
select is(pg_temp.price('i2'), 700000::bigint, 'B2: its price');
select is(pg_temp.sc('a_owner', format($q$select public.catalogue_price_undo(%L, %L)::text$q$, tests.tid('a'), tests.rid('i2'))), 'ERR:SM851', 'B3: its first price is not a change: nothing to undo');
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'price_apply'
            and (has_function_privilege('authenticated', p.oid, 'execute') or has_function_privilege('anon', p.oid, 'execute'))), 0::bigint, 'A12: the one write is callable by no client role');
select ok(position('app.price_apply' in pg_get_functiondef('public.prices_set(uuid,uuid,jsonb)'::regprocedure)) > 0
          and position('app.price_apply' in pg_get_functiondef('public.catalogue_item_save(uuid,uuid,text,text,text[],text,text,text[],text,text,boolean,bigint,boolean,boolean)'::regprocedure)) > 0,
          'A13: both the one save and the item page go through app.price_apply');
select * from finish();
rollback;
