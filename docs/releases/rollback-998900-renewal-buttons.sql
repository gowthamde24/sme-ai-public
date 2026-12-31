-- ROLLBACK of migration 20261231998900_renewal_buttons.sql. NOT a migration: by hand on the planner's word, AFTER the API is back on a version without the
-- two number routes. Order: 998904, 998903, 998902, 998901, then this, then 998899 (998900 reads 998899's ops.voicelink_expiries). Payments already taken stay.
begin;
drop function public.number_renew_now(uuid, uuid);
drop function public.number_renewal_set(uuid, uuid, boolean);
drop function app.number_plan_json(uuid);
commit;
