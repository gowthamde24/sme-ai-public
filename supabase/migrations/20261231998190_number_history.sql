-- 16 Dec 2026 (owner: manage a bought number like the reference "Numbers & channels" page): the history of ONE number of the workspace: when it was bought, what its rent is and until when it is paid, and
-- how many calls it handled. Any member of the workspace may read it (the same people who see the number). No end-customer data: counts and dates only. Additive; way back: drop the function.
create function public.number_history(p_tenant_id uuid, p_number_id uuid) returns jsonb language plpgsql stable security definer set search_path = '' as
$$
declare
  v_n    public.phone_numbers;
  v_rent pricing.number_rent;
begin
  if auth.uid() is null or p_tenant_id is null or p_number_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales', 'viewer']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  select * into v_n from public.phone_numbers n where n.id = p_number_id and n.tenant_id = p_tenant_id;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  select * into v_rent from pricing.number_rent r where r.phone_number_id = p_number_id and r.tenant_id = p_tenant_id;
  return jsonb_build_object(
    'id', v_n.id, 'number', v_n.number, 'bought_on', v_n.created_at,
    'rent', case when v_rent.phone_number_id is null then null
                 else jsonb_strip_nulls(jsonb_build_object('status', v_rent.status, 'price_paise', v_rent.price_paise, 'paid_until', v_rent.paid_until, 'grace_until', v_rent.grace_until)) end,
    'calls', (select jsonb_strip_nulls(jsonb_build_object(
                'total', count(*), 'answered', count(*) filter (where c.answered_at is not null), 'last_30_days', count(*) filter (where c.created_at > now() - interval '30 days'),
                'inbound', count(*) filter (where c.direction = 'inbound'), 'outbound', count(*) filter (where c.direction = 'outbound'), 'last_at', max(c.created_at)))
                from public.phone_calls c
               where c.tenant_id = p_tenant_id and c.line_id = p_number_id and not c.simulated and c.state not in ('refused', 'cancelled', 'queued')));
end $$;
revoke all on function public.number_history(uuid, uuid) from public, anon;
grant execute on function public.number_history(uuid, uuid) to authenticated;
