-- The first number's reserve never takes a part of the price either (24 Dec 2026): the same fault as in 998813, in public.line_reserve_place. It answered "credits needed" and returned
-- normally, so what pricing.spend had taken stayed taken, without a statement row. It uses pricing.spend_whole (998813) now; the answer and every other line stay.
-- Way back: patch it back (not pricing.spend_whole(p_tenant_id, v_price) -> pricing.spend(p_tenant_id, v_price) > 0).
do $patch$
declare
  v_def text := pg_get_functiondef('public.line_reserve_place(uuid)'::regprocedure);
  v_old constant text := $q$if pricing.spend(p_tenant_id, v_price) > 0 then$q$;
  v_new constant text := $q$if not pricing.spend_whole(p_tenant_id, v_price) then$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 or position('spend_whole' in v_def) > 0 then
    raise exception 'never a partial take: line_reserve_place is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;
