-- ROLLBACK of migration 20261231998902_numbers_list_rent_status.sql. NOT a migration: by hand on the planner's word (the API reads named keys, so either
-- order with the API is safe). Order of the renewal rollbacks: 998904, 998903, then this, then 998901, 998900, 998899.
begin;
set local lock_timeout = '5s';
do $$
declare
  v_def text := pg_get_functiondef('public.numbers_list(uuid)'::regprocedure);
  v_i integer := position(E'           r.paid_until, coalesce(r.renew, true) as renews, r.status as rent_status,\n' in v_def);
  v_j integer := position(E' as release_on\n      from public.phone_numbers n' in v_def);
  v_new2 constant text := E'(select s.extra_number_paise from pricing.settings s), null::timestamptz, true, null::text, null::text, null::text\n';
begin
  if v_i = 0 or v_j = 0 or position(v_new2 in v_def) = 0 then
    raise exception 'numbers_list is not the 998902 form: nothing rolled back';
  end if;
  v_def := substr(v_def, 1, v_i - 1) || E'           r.paid_until, coalesce(r.renew, true) as renews\n      from public.phone_numbers n'
        || substr(v_def, v_j + length(E' as release_on\n      from public.phone_numbers n'));
  execute replace(v_def, v_new2, E'(select s.extra_number_paise from pricing.settings s), null::timestamptz, true\n');
end $$;
commit;
