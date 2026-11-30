-- The staff register screen (30 Nov 2026): the list carries the tax split, the buyer's state, which credit notes an invoice already has and how much can still be credited; it filters by kind and by business or number,
-- and answers the totals of the WHOLE filtered period (invoices, credit notes, and net of them). Owner and finance staff only; every read is logged. The five-argument read is replaced.
drop function public.admin_money_invoices(date, date, integer, timestamptz, uuid);

create function public.admin_money_invoices(p_from date, p_to date, p_limit integer default 50, p_after_at timestamptz default null, p_after_id uuid default null, p_kind text default null, p_q text default null) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff  admin.staff;
  v_from   timestamptz;
  v_to     timestamptz;
  v_q      text := nullif(btrim(coalesce(p_q, '')), '');
  v_items  jsonb;
  v_next   jsonb;
  v_totals jsonb;
begin
  v_staff := admin.staff_check(array['owner', 'finance']);
  if p_from is null or p_to is null or p_to < p_from or p_to - p_from > 366 or p_limit is null or p_limit not between 1 and 200 or ((p_after_at is null) <> (p_after_id is null))
     or (p_kind is not null and p_kind not in ('subscription', 'topup', 'payg_fee', 'credit_note')) or char_length(coalesce(v_q, '')) > 80 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_from := (p_from::timestamp at time zone 'Asia/Kolkata');
  v_to := ((p_to + 1)::timestamp at time zone 'Asia/Kolkata');
  perform admin.log(v_staff.user_id, 'read', null, null, null, null, 'invoice', null, false);

  -- (the business's name or the invoice's number contains what was typed, taken literally: strpos, no pattern)
  with hit as (
    select i.*, t.name as business_name, bp.gstin as shop_gstin
      from pricing.invoices i join public.tenants t on t.id = i.tenant_id left join public.business_profile bp on bp.tenant_id = i.tenant_id
     where i.issued_at >= v_from and i.issued_at < v_to and (p_kind is null or i.kind = p_kind)
       and (v_q is null or strpos(lower(t.name), lower(v_q)) > 0 or strpos(lower(i.number), lower(v_q)) > 0)),
  page as (
    select h.*, row_number() over (order by h.issued_at desc, h.id desc) as rn from hit h
     where p_after_at is null or (h.issued_at, h.id) < (p_after_at, p_after_id)
     order by h.issued_at desc, h.id desc limit p_limit + 1),
  rows as (
    select p.rn, jsonb_build_object('id', p.id, 'number', p.number, 'kind', p.kind, 'tenant_id', p.tenant_id, 'business_name', p.business_name, 'shop_gstin', p.shop_gstin, 'buyer_state_code', p.buyer_state_code,
             'subtotal_paise', p.subtotal_paise, 'cgst_paise', coalesce(p.cgst_paise, 0), 'sgst_paise', coalesce(p.sgst_paise, 0), 'igst_paise', coalesce(p.igst_paise, 0), 'gst_paise', p.gst_paise, 'total_paise', p.total_paise,
             'issued_at', p.issued_at, 'against_number', p.against_number, 'credit_notes', c.numbers, 'credited_paise', c.total,
             'creditable_paise', case when p.kind = 'credit_note' then 0 else greatest(p.total_paise - c.total, 0) end) as item, p.issued_at, p.id
      from page p cross join lateral (
        select coalesce(jsonb_agg(n.number order by n.number), '[]'::jsonb) as numbers, coalesce(sum(n.total_paise), 0)::bigint as total
          from pricing.invoices n where n.tenant_id = p.tenant_id and n.kind = 'credit_note' and n.against_number = p.number and p.kind <> 'credit_note') c)
  select coalesce(jsonb_agg(r.item order by r.rn) filter (where r.rn <= p_limit), '[]'::jsonb),
         (select jsonb_build_object('after_at', q.issued_at, 'after_id', q.id) from rows q where q.rn = p_limit and exists (select 1 from rows z where z.rn = p_limit + 1))
    into v_items, v_next from rows r;

  with hit as (
    select i.* from pricing.invoices i join public.tenants t on t.id = i.tenant_id
     where i.issued_at >= v_from and i.issued_at < v_to and (p_kind is null or i.kind = p_kind)
       and (v_q is null or strpos(lower(t.name), lower(v_q)) > 0 or strpos(lower(i.number), lower(v_q)) > 0)),
  sums as (
    select (h.kind = 'credit_note') as is_note, count(*) as n, sum(h.subtotal_paise) as sub, sum(coalesce(h.cgst_paise, 0)) as c, sum(coalesce(h.sgst_paise, 0)) as s, sum(coalesce(h.igst_paise, 0)) as ig,
           sum(h.gst_paise) as g, sum(h.total_paise) as tot
      from hit h group by 1),
  pick as (
    select k.is_note, coalesce(s.n, 0) as n, coalesce(s.sub, 0) as sub, coalesce(s.c, 0) as c, coalesce(s.s, 0) as s, coalesce(s.ig, 0) as ig, coalesce(s.g, 0) as g, coalesce(s.tot, 0) as tot
      from (values (false), (true)) k(is_note) left join sums s on s.is_note = k.is_note)
  select jsonb_build_object(
    'invoices', (select jsonb_build_object('count', n, 'subtotal_paise', sub, 'cgst_paise', c, 'sgst_paise', s, 'igst_paise', ig, 'gst_paise', g, 'total_paise', tot) from pick where not is_note),
    'credit_notes', (select jsonb_build_object('count', n, 'subtotal_paise', sub, 'cgst_paise', c, 'sgst_paise', s, 'igst_paise', ig, 'gst_paise', g, 'total_paise', tot) from pick where is_note),
    'net', (select jsonb_build_object('subtotal_paise', a.sub - b.sub, 'cgst_paise', a.c - b.c, 'sgst_paise', a.s - b.s, 'igst_paise', a.ig - b.ig, 'gst_paise', a.g - b.g, 'total_paise', a.tot - b.tot)
              from pick a, pick b where not a.is_note and b.is_note))
    into v_totals;
  return jsonb_build_object('items', v_items, 'next', v_next, 'totals', v_totals);
end $$;
revoke all on function public.admin_money_invoices(date, date, integer, timestamptz, uuid, text, text) from public, anon;
grant execute on function public.admin_money_invoices(date, date, integer, timestamptz, uuid, text, text) to authenticated;
