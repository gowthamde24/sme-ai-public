-- ROLLBACK of migration 20261231998904_rent_pass_fair.sql. NOT a migration: by hand on the planner's word. Order of the renewal rollbacks, newest first:
-- 998904, 998903, 998902, 998901, 998900, then 998899 (998904 raises an alert kind and reads a table that 998899 makes). One transaction.
begin;
set local lock_timeout = '5s';
do $$
declare
  v_def text := pg_get_functiondef('public.number_rent_renew(integer)'::regprocedure);
  v_i   integer := position('for r in select * from pricing.number_rent x where x.paid_until <= now()' in v_def);
  v_j   integer := position('      continue;' || chr(10) || '    end if;' in v_def);
begin
  if v_i = 0 or v_j = 0 or position('money review: only rows this run can pay or must change' in v_def) = 0 then
    raise exception 'number_rent_renew is not the 998904 form: nothing rolled back';
  end if;
  execute substr(v_def, 1, v_i - 1)
       || $q$for r in select * from pricing.number_rent x where x.paid_until <= now() and (x.renew or x.status <> 'held') order by x.paid_until, x.phone_number_id limit p_limit for update skip locked loop$q$
       || substr(v_def, v_j + length('      continue;' || chr(10) || '    end if;'));
end $$;
commit;
