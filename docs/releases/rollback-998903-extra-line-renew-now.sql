-- ROLLBACK of migration 20261231998903_extra_line_renew_now.sql. NOT a migration: by hand on the planner's word, AFTER the API is back on a version without
-- POST /extra-lines/{id}/renew-now. Order: 998904, then this, then 998902, 998901, 998900, 998899. Payments already taken stay (each has its statement line).
begin;
drop function public.extra_line_renew_now(uuid, uuid);
commit;
