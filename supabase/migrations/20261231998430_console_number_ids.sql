-- Staff console P0, PR-5 (18 Dec 2026; planner decision (a) on C2's contract gap): the support view's number rows carry a row id, and the number tools may be given that id instead of
-- the full number (the read shows only the last four digits).
--   * admin_business_settings: numbers.items[] gain `id` (public.phone_numbers.id) and `renews` (pricing.number_rent.renew; true when there is no rent row yet), and numbers.setting_up[] gain `id`
--     (ops.number_purchases.id). One exact-text patch each; nothing else changes.
--   * public.admin_number_of(tenant, id): {number} of that row ONLY when the id is a phone line or a purchase of THAT business, else {number: null}. Owner, support or finance; reads only; no log row
--     (the action that follows writes its own). The API resolves an id with it and then calls the unchanged number tools with the number.
-- Way back: drop admin_number_of; the read's two keys can stay (an added key).

create function public.admin_number_of(p_tenant_id uuid, p_id uuid) returns jsonb language plpgsql stable security definer set search_path = '' as
$$
declare v_staff admin.staff;
begin
  v_staff := admin.staff_check(array['owner', 'support', 'finance']);
  if p_tenant_id is null or p_id is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  return jsonb_build_object('number', coalesce((select n.number from public.phone_numbers n where n.id = p_id and n.tenant_id = p_tenant_id),
                                               (select x.number from ops.number_purchases x where x.id = p_id and x.tenant_id = p_tenant_id)));
end $$;
revoke all on function public.admin_number_of(uuid, uuid) from public, anon;
grant execute on function public.admin_number_of(uuid, uuid) to authenticated;

do $patch$
declare
  v_def  text := pg_get_functiondef('public.admin_business_settings(uuid,uuid)'::regprocedure);
  v_old1 text := $q$jsonb_build_object(
                                  'last4', right(n.number, 4),$q$;
  v_new1 text := $q$jsonb_build_object(
                                  'id', n.id, 'last4', right(n.number, 4),$q$;
  v_old2 text := $q$jsonb_build_object('last4', right(x.number, 4), 'state', x.state$q$;
  v_new2 text := $q$jsonb_build_object('id', x.id, 'last4', right(x.number, 4), 'state', x.state$q$;
  v_old3 text := $q$'rent_status', r.status, 'paid_until', r.paid_until, 'price_paise', r.price_paise)$q$;
  v_new3 text := $q$'rent_status', r.status, 'paid_until', r.paid_until, 'price_paise', r.price_paise, 'renews', coalesce(r.renew, true))$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old1, ''))) / length(v_old1) <> 1 or (length(v_def) - length(replace(v_def, v_old2, ''))) / length(v_old2) <> 1
     or (length(v_def) - length(replace(v_def, v_old3, ''))) / length(v_old3) <> 1 then
    raise exception 'admin_business_settings has changed: the row ids no longer fit';
  end if;
  execute replace(replace(replace(v_def, v_old1, v_new1), v_old2, v_new2), v_old3, v_new3);
end $patch$;
