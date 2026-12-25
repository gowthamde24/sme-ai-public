-- The Lead Desk knows how many (25 Dec 2026, planner, for the web's pages and status tabs). A NEW function public.lead_desk_page2: the same rows, filters, rights and lead JSON as
-- public.lead_desk_page (definition as live after 20261231985400), and in the same answer:
--   * total:  how many leads match EVERY filter given (status, source, urgency, dates, q, new, junk, archived), whatever page is shown;
--   * counts: per lead status for the same filters WITHOUT the status filter, plus "all" (the status tabs); every status is present, 0 when none;
--   * p_offset: skip that many leads (0 to 10000) as an alternative to the cursor; both together are refused ('invalid'). The order stays (created_at desc, id desc), so a lead
--     is never shown twice or skipped while nothing new arrives.
-- One round trip: the filtered rows are read once (the workspace's index leads_tenant_created_idx (tenant_id, created_at desc, id) serves the order and the offset).
-- public.lead_desk_page is NOT changed: an older API keeps calling it, so any release order works. Rights as lead_desk_page: members of the workspace only (app.is_tenant_member),
-- the search in arrival messages only for owner, admin and sales.
-- Way back: drop function public.lead_desk_page2(uuid, integer, timestamptz, uuid, integer, boolean, text, text, text, timestamptz, timestamptz, text, boolean, text);

create function public.lead_desk_page2(
  p_tenant_id uuid, p_limit integer, p_cursor_at timestamptz, p_cursor_id uuid, p_offset integer, p_include_archived boolean, p_status text, p_source text, p_urgency text,
  p_from timestamptz, p_to timestamptz, p_q text, p_new boolean, p_junk text
) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_uid    uuid := auth.uid();
  v_limit  integer := least(greatest(coalesce(p_limit, 50), 1), 100);
  v_full   boolean;
  v_like   text;
  v_digits text;
  v_items  jsonb;
  v_more   boolean;
  v_total  bigint;
  v_counts jsonb;
begin
  if v_uid is null or p_tenant_id is null or not app.is_tenant_member(p_tenant_id) then
    perform app.lead_error('deny');
  end if;
  if (p_status is not null and p_status not in ('new', 'in_review', 'qualified', 'disqualified')) or (p_urgency is not null and p_urgency not in ('low', 'normal', 'high'))
     or (p_junk is not null and p_junk not in ('only', 'hide')) or (p_q is not null and char_length(p_q) > 100)
     or (p_offset is not null and (p_offset < 0 or p_offset > 10000)) or (p_offset is not null and p_cursor_at is not null)
     or ((p_cursor_at is null) <> (p_cursor_id is null)) then
    perform app.lead_error('invalid');
  end if;
  v_full := app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]);
  if p_q is not null and btrim(p_q) <> '' then
    v_like := '%' || replace(replace(replace(btrim(p_q), '\', '\\'), '%', '\%'), '_', '\_') || '%';
    v_digits := regexp_replace(p_q, '[^0-9]', '', 'g');
    if char_length(v_digits) < 4 then
      v_digits := null;
    end if;
  end if;
  -- ONE statement (the function is stable and runs read-only): `base` = every filter but the status, the cursor and the offset, read once; the counts, the total and the page come from it
  with base as materialized (
    select l.id as lead_id, l.created_at, l.status::text as status
      from public.leads l
      left join public.lead_profiles p on p.tenant_id = l.tenant_id and p.lead_id = l.id
      left join public.contacts c on c.tenant_id = l.tenant_id and c.id = l.contact_id
     where l.tenant_id = p_tenant_id
       and (p_include_archived or l.archived_at is null)
       and (p_source is null or l.source = p_source)
       and (p_urgency is null or p.urgency = p_urgency)
       and (p_from is null or l.created_at >= p_from)
       and (p_to is null or l.created_at < p_to)
       and (p_new is not true or p.id is null or not (v_uid = any (p.opened_by)))
       and (p_junk is null or (p_junk = 'only' and p.junk_reason is not null) or (p_junk = 'hide' and p.junk_reason is null))
       and (v_like is null
            or c.full_name ilike v_like or c.email ilike v_like or c.phone ilike v_like or p.need ilike v_like or p.area ilike v_like or p.city ilike v_like
            or (v_digits is not null and regexp_replace(coalesce(c.phone, ''), '[^0-9]', '', 'g') like '%' || v_digits || '%')
            or (v_full and exists (select 1 from public.lead_arrivals a where a.tenant_id = l.tenant_id and a.lead_id = l.id and a.message ilike v_like)))
  ), page as (
    select b.lead_id, b.created_at
      from base b
     where (p_status is null or b.status = p_status)
       and (p_cursor_at is null or (b.created_at, b.lead_id) < (p_cursor_at, p_cursor_id))
     order by b.created_at desc, b.lead_id desc
     offset coalesce(p_offset, 0)
     limit v_limit + 1
  ), shown as (select * from page order by created_at desc, lead_id desc limit v_limit)
  select (select coalesce(jsonb_agg(app.lead_desk_json(l, p, c, v_uid, v_full) order by l.created_at desc, l.id desc), '[]'::jsonb)
            from shown s
            join public.leads l on l.tenant_id = p_tenant_id and l.id = s.lead_id
            left join public.lead_profiles p on p.tenant_id = l.tenant_id and p.lead_id = l.id
            left join public.contacts c on c.tenant_id = l.tenant_id and c.id = l.contact_id),
         (select count(*) from page) > v_limit,
         (select count(*) from base b where p_status is null or b.status = p_status),
         (select jsonb_build_object(
                   'all', count(*),
                   'new', count(*) filter (where b.status = 'new'),
                   'in_review', count(*) filter (where b.status = 'in_review'),
                   'qualified', count(*) filter (where b.status = 'qualified'),
                   'disqualified', count(*) filter (where b.status = 'disqualified'))
            from base b)
    into v_items, v_more, v_total, v_counts;
  return jsonb_build_object('items', v_items, 'more', v_more, 'total', v_total, 'counts', v_counts);
end;
$$;

revoke all on function public.lead_desk_page2(uuid, integer, timestamptz, uuid, integer, boolean, text, text, text, timestamptz, timestamptz, text, boolean, text) from public, anon;
grant execute on function public.lead_desk_page2(uuid, integer, timestamptz, uuid, integer, boolean, text, text, text, timestamptz, timestamptz, text, boolean, text) to authenticated;
comment on function public.lead_desk_page2(uuid, integer, timestamptz, uuid, integer, boolean, text, text, text, timestamptz, timestamptz, text, boolean, text) is
  'The Lead Desk page with total (every filter) and counts per status (every filter but the status); cursor OR offset (0..10000). Members only, as lead_desk_page.';
