-- The report "sales by product" shows the quantity a customer bought, not a hundred times it (23 Dec 2026, api-web-mismatches third round).
--
-- A quote line worked out by AREA and sold by the square foot or square metre is billed in HUNDREDTHS of a unit (material_quote_lines.billed_quantity 105000 = 1,050 sq ft; app.construction_quote,
-- 20261123090400). The quote screen and the customer's text divide by 100; the report added the raw numbers, so 1,050 sq ft stood there as 1,05,000. Money was never wrong.
--   public.construction_report   (20261126090100): the newest body, word for word, with ONE line changed: such a line counts billed_quantity / 100. Pieces and lines sold directly stay as they are.
-- Rights stay as they are (create or replace keeps them).
--
-- WAY BACK (a new migration with "create or replace" and the older body; no data changes, so nothing else has to be undone):
--   this migration, public.construction_report             : the body in 20261126090100_cv_reports.sql
--   20261231998790, app.quote_create_price_version         : the body in 20261017090000_t009_withdrawal_collation_repeat_flag.sql
--   20261231998790, public.pick_requirement_line_product   : the body in 20261016090100_t009_picks_and_quotes.sql
-- Price lists saved with another unit than piece or set stay valid after that, but no new one can be made and no such product can be picked: put the API back first.

create or replace function public.construction_report(p_tenant_id uuid, p_code text, p_from date default null, p_to date default null) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_today date := (app.outbox_now() at time zone 'Asia/Kolkata')::date;
  v_to    date := coalesce(p_to, v_today);
  v_from  date;
  v_kpis  jsonb;
  v_tabs  jsonb := '[]'::jsonb;
  v_ser   jsonb := '[]'::jsonb;
begin
  if auth.uid() is null or p_tenant_id is null or p_code is null or app.report_role(p_tenant_id) not in ('owner', 'admin', 'sales') then
    perform app.report_error('deny');
  end if;
  if p_code not in ('construction.quotes', 'construction.revenue_by_product', 'construction.trips_per_day', 'construction.dues_ageing', 'construction.top_customers')
     or v_to > v_today or (p_from is not null and p_from > v_to) or v_to - coalesce(p_from, v_to - 29) > 366 then
    perform app.report_error('invalid');
  end if;
  perform app.require_module(p_tenant_id, 'reports');
  v_from := coalesce(p_from, v_to - 29);

  if p_code = 'construction.quotes' then
    perform app.require_module(p_tenant_id, 'materials');
    with q as (
      select m.*, m.approved_at is not null and exists (select 1 from public.orders o where o.tenant_id = m.tenant_id and o.material_quote_id = m.id) as won   -- won = an APPROVED quote that became an order
        from public.material_quotes m
       where m.tenant_id = p_tenant_id and (m.created_at at time zone 'Asia/Kolkata')::date between v_from and v_to)
    select jsonb_build_array(
             jsonb_build_object('key', 'quotes_made', 'value', count(*), 'unit', 'count'),
             jsonb_build_object('key', 'quotes_approved', 'value', count(*) filter (where approved_at is not null), 'unit', 'count'),
             jsonb_build_object('key', 'quotes_won', 'value', count(*) filter (where won), 'unit', 'count'),
             jsonb_build_object('key', 'win_rate_pct', 'value', app.report_pct(count(*) filter (where won), count(*) filter (where approved_at is not null)), 'unit', 'percent'),
             jsonb_build_object('key', 'approved_value_paise', 'value', coalesce(sum(total_paise) filter (where approved_at is not null), 0), 'unit', 'paise'),
             jsonb_build_object('key', 'won_value_paise', 'value', coalesce(sum(total_paise) filter (where won), 0), 'unit', 'paise'))
      into v_kpis from q;
    v_tabs := jsonb_build_array(jsonb_build_object('key', 'by_status',
      'columns', jsonb_build_array(jsonb_build_object('key', 'status', 'type', 'text'), jsonb_build_object('key', 'quotes', 'type', 'count'), jsonb_build_object('key', 'total_paise', 'type', 'paise')),
      'rows', coalesce((select jsonb_agg(jsonb_build_array(z.status::text, z.n, z.total) order by z.status::text)
                          from (select m.status, count(*) as n, sum(m.total_paise) as total from public.material_quotes m
                                 where m.tenant_id = p_tenant_id and (m.created_at at time zone 'Asia/Kolkata')::date between v_from and v_to group by m.status) z), '[]'::jsonb)));
    v_ser := jsonb_build_array(jsonb_build_object('key', 'quotes_by_day', 'points', coalesce((
      select jsonb_agg(jsonb_build_object('day', y.d, 'value', y.n) order by y.d)
        from (select (m.created_at at time zone 'Asia/Kolkata')::date as d, count(*) as n from public.material_quotes m
               where m.tenant_id = p_tenant_id and (m.created_at at time zone 'Asia/Kolkata')::date between v_from and v_to group by 1) y), '[]'::jsonb)));

  elsif p_code = 'construction.revenue_by_product' then
    perform app.require_module(p_tenant_id, 'materials');
    perform app.require_module(p_tenant_id, 'orders');
    with won as (
      select o.* from public.orders o
       where o.tenant_id = p_tenant_id and o.material_quote_id is not null and o.state not in ('declined', 'expired', 'cancelled')
         and (o.created_at at time zone 'Asia/Kolkata')::date between v_from and v_to)
    select jsonb_build_array(
             jsonb_build_object('key', 'orders', 'value', (select count(*) from won), 'unit', 'count'),
             jsonb_build_object('key', 'order_value_paise', 'value', (select coalesce(sum(order_total_paise), 0) from won), 'unit', 'paise'),
             jsonb_build_object('key', 'material_paise', 'value', (select coalesce(sum(l.material_paise), 0) from public.material_quote_lines l join won w on w.tenant_id = l.tenant_id and w.material_quote_id = l.quote_id), 'unit', 'paise'))
      into v_kpis;
    v_tabs := jsonb_build_array(jsonb_build_object('key', 'by_product',
      'columns', jsonb_build_array(jsonb_build_object('key', 'product', 'type', 'text'), jsonb_build_object('key', 'unit', 'type', 'text'), jsonb_build_object('key', 'quantity', 'type', 'count'), jsonb_build_object('key', 'revenue_paise', 'type', 'paise')),
      'rows', coalesce((select jsonb_agg(jsonb_build_array(z.name, z.unit, z.qty, z.rev) order by z.rev desc, z.name)
                          from (select l.name, l.sold_per as unit, trim_scale(sum(case when l.mode = 'area' and l.sold_per <> 'piece' then l.billed_quantity / 100.0 else l.billed_quantity end)) as qty, sum(l.material_paise) as rev
                                  from public.material_quote_lines l
                                  join public.orders o on o.tenant_id = l.tenant_id and o.material_quote_id = l.quote_id
                                 where o.tenant_id = p_tenant_id and o.state not in ('declined', 'expired', 'cancelled') and (o.created_at at time zone 'Asia/Kolkata')::date between v_from and v_to
                                 group by l.catalogue_item_id, l.name, l.sold_per order by rev desc, l.name limit 50) z), '[]'::jsonb)));

  elsif p_code = 'construction.trips_per_day' then
    perform app.require_module(p_tenant_id, 'deliveries');
    select jsonb_build_array(
             jsonb_build_object('key', 'trips', 'value', count(*), 'unit', 'count'),
             jsonb_build_object('key', 'delivered', 'value', count(*) filter (where t.status = 'delivered'), 'unit', 'count'),
             jsonb_build_object('key', 'problems', 'value', count(*) filter (where t.status = 'problem'), 'unit', 'count'),
             jsonb_build_object('key', 'cancelled', 'value', count(*) filter (where t.status = 'cancelled'), 'unit', 'count'),
             jsonb_build_object('key', 'delivered_pct', 'value', app.report_pct(count(*) filter (where t.status = 'delivered'), count(*) filter (where t.status <> 'cancelled')), 'unit', 'percent'))
      into v_kpis from public.delivery_trips t where t.tenant_id = p_tenant_id and t.planned_date between v_from and v_to;
    v_tabs := jsonb_build_array(jsonb_build_object('key', 'by_status',
      'columns', jsonb_build_array(jsonb_build_object('key', 'status', 'type', 'text'), jsonb_build_object('key', 'trips', 'type', 'count')),
      'rows', coalesce((select jsonb_agg(jsonb_build_array(z.status, z.n) order by z.status)
                          from (select t.status, count(*) as n from public.delivery_trips t where t.tenant_id = p_tenant_id and t.planned_date between v_from and v_to group by t.status) z), '[]'::jsonb)));
    v_ser := jsonb_build_array(
      jsonb_build_object('key', 'trips_by_day', 'points', coalesce((select jsonb_agg(jsonb_build_object('day', y.d, 'value', y.n) order by y.d)
                          from (select t.planned_date as d, count(*) as n from public.delivery_trips t where t.tenant_id = p_tenant_id and t.planned_date between v_from and v_to and t.status <> 'cancelled' group by 1) y), '[]'::jsonb)),
      jsonb_build_object('key', 'delivered_by_day', 'points', coalesce((select jsonb_agg(jsonb_build_object('day', y.d, 'value', y.n) order by y.d)
                          from (select t.planned_date as d, count(*) as n from public.delivery_trips t where t.tenant_id = p_tenant_id and t.planned_date between v_from and v_to and t.status = 'delivered' group by 1) y), '[]'::jsonb)));

  elsif p_code = 'construction.dues_ageing' then
    perform app.require_module(p_tenant_id, 'dues');
    perform app.require_module(p_tenant_id, 'companies');
    v_from := v_to;
    select jsonb_build_array(
             jsonb_build_object('key', 'outstanding_paise', 'value', coalesce(sum(open_paise), 0), 'unit', 'paise'),
             jsonb_build_object('key', 'overdue_paise', 'value', coalesce(sum(open_paise) filter (where due_date < v_to), 0), 'unit', 'paise'),
             jsonb_build_object('key', 'customers_owing', 'value', count(distinct company_id), 'unit', 'count'),
             jsonb_build_object('key', 'overdue_pct', 'value', app.report_pct(coalesce(sum(open_paise) filter (where due_date < v_to), 0), sum(open_paise)), 'unit', 'percent'))
      into v_kpis from app.company_open_items(p_tenant_id, v_to);
    v_tabs := jsonb_build_array(
      jsonb_build_object('key', 'ageing',
        'columns', jsonb_build_array(jsonb_build_object('key', 'bucket', 'type', 'text'), jsonb_build_object('key', 'paise', 'type', 'paise')),
        'rows', jsonb_build_array(
          jsonb_build_array('not_due', (select coalesce(sum(open_paise) filter (where due_date >= v_to), 0) from app.company_open_items(p_tenant_id, v_to))),
          jsonb_build_array('d1_30', (select coalesce(sum(open_paise) filter (where v_to - due_date between 1 and 30), 0) from app.company_open_items(p_tenant_id, v_to))),
          jsonb_build_array('d31_60', (select coalesce(sum(open_paise) filter (where v_to - due_date between 31 and 60), 0) from app.company_open_items(p_tenant_id, v_to))),
          jsonb_build_array('d61_90', (select coalesce(sum(open_paise) filter (where v_to - due_date between 61 and 90), 0) from app.company_open_items(p_tenant_id, v_to))),
          jsonb_build_array('d90_plus', (select coalesce(sum(open_paise) filter (where v_to - due_date > 90), 0) from app.company_open_items(p_tenant_id, v_to))))),
      jsonb_build_object('key', 'top_debtors',
        'columns', jsonb_build_array(jsonb_build_object('key', 'customer', 'type', 'text'), jsonb_build_object('key', 'outstanding_paise', 'type', 'paise'), jsonb_build_object('key', 'overdue_paise', 'type', 'paise')),
        'rows', coalesce((select jsonb_agg(jsonb_build_array(z.name, z.out, z.over) order by z.out desc, z.name)
                            from (select c.name, sum(i.open_paise) as out, coalesce(sum(i.open_paise) filter (where i.due_date < v_to), 0) as over
                                    from app.company_open_items(p_tenant_id, v_to) i join public.companies c on c.tenant_id = p_tenant_id and c.id = i.company_id
                                   group by c.id, c.name order by sum(i.open_paise) desc, c.name limit 10) z), '[]'::jsonb)));

  else  -- construction.top_customers
    perform app.require_module(p_tenant_id, 'materials');
    perform app.require_module(p_tenant_id, 'orders');
    perform app.require_module(p_tenant_id, 'companies');
    select jsonb_build_array(
             jsonb_build_object('key', 'customers', 'value', count(distinct l.company_id), 'unit', 'count'),
             jsonb_build_object('key', 'orders', 'value', count(*), 'unit', 'count'),
             jsonb_build_object('key', 'order_value_paise', 'value', coalesce(sum(o.order_total_paise), 0), 'unit', 'paise'))
      into v_kpis
      from public.orders o join public.leads l on l.tenant_id = o.tenant_id and l.id = o.lead_id
     where o.tenant_id = p_tenant_id and o.state not in ('declined', 'expired', 'cancelled') and (o.created_at at time zone 'Asia/Kolkata')::date between v_from and v_to and l.company_id is not null;
    v_tabs := jsonb_build_array(jsonb_build_object('key', 'top_customers',
      'columns', jsonb_build_array(jsonb_build_object('key', 'customer', 'type', 'text'), jsonb_build_object('key', 'orders', 'type', 'count'), jsonb_build_object('key', 'revenue_paise', 'type', 'paise')),
      'rows', coalesce((select jsonb_agg(jsonb_build_array(z.name, z.n, z.rev) order by z.rev desc, z.name)
                          from (select c.name, count(*) as n, sum(o.order_total_paise) as rev
                                  from public.orders o join public.leads l on l.tenant_id = o.tenant_id and l.id = o.lead_id join public.companies c on c.tenant_id = l.tenant_id and c.id = l.company_id
                                 where o.tenant_id = p_tenant_id and o.state not in ('declined', 'expired', 'cancelled') and (o.created_at at time zone 'Asia/Kolkata')::date between v_from and v_to
                                 group by c.id, c.name order by sum(o.order_total_paise) desc, c.name limit 10) z), '[]'::jsonb)));
  end if;
  return jsonb_build_object('report', p_code, 'as_of', v_to, 'from', v_from, 'to', v_to, 'kpis', v_kpis, 'tables', v_tabs, 'series', v_ser);
end;
$$;
