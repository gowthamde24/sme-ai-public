-- Search v2 (27 Nov 2026, IA step 1): `limit` (1 to 10, default 5) and four more groups: call, chat, item (what you sell), campaign. The old kinds are unchanged.
-- SECURITY INVOKER as before: the person's own row-level security decides every row; a group the role cannot read is left out. Phone numbers are only ever "..." plus the last four digits.
drop function public.workspace_search(uuid, text);
create function public.workspace_search(p_tenant_id uuid, p_q text, p_limit integer default 5) returns jsonb
language plpgsql
stable
set search_path = ''
as $$
declare
  v_q      text := btrim(coalesce(p_q, ''));
  v_key    text;
  v_like   text;
  v_digits text := regexp_replace(coalesce(p_q, ''), '[^0-9]', '', 'g');
  v_phone  boolean;
  v_number integer;
  v_groups jsonb := '[]'::jsonb;
  v_items  jsonb;
  v_lim    integer := coalesce(p_limit, 5);
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_tenant_member(p_tenant_id) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if v_lim not between 1 and 10 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  if char_length(v_q) < 2 or char_length(v_q) > 80 or not app.text_is_clean(v_q) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  v_key := app.search_key(v_q);
  v_like := '%' || replace(replace(replace(v_key, '\', '\\'), '%', '\%'), '_', '\_') || '%';
  v_phone := v_q ~ '^[0-9 +().-]+$' and char_length(v_digits) >= 4;
  v_number := case when v_q ~* '^\s*(q|o|#|no\.?|quote|order)?\s*#?\s*[0-9]{1,9}\s*$' then nullif(regexp_replace(v_q, '[^0-9]', '', 'g'), '')::integer end;

  -- leads
  begin
    select coalesce(jsonb_agg(jsonb_build_object('id', z.id, 'title', z.title, 'sub', z.sub, 'at', z.created_at) order by z.created_at desc, z.id desc), '[]'::jsonb) into v_items
      from (select l.id, l.created_at, coalesce(k.full_name, c.name, 'Lead') as title,
                   concat_ws(' · ', case when k.full_name is not null then c.name end, c.city,
                             case when k.phone is not null then '…' || right(regexp_replace(k.phone, '[^0-9]', '', 'g'), 4) end) as sub
              from public.leads l
              left join public.companies c on c.tenant_id = l.tenant_id and c.id = l.company_id
              left join public.contacts k on k.tenant_id = l.tenant_id and k.id = l.contact_id
             where l.tenant_id = p_tenant_id and l.archived_at is null
               and case when v_phone then k.phone is not null and right(regexp_replace(k.phone, '[^0-9]', '', 'g'), char_length(v_digits)) = v_digits
                        else app.search_key(k.full_name) like v_like escape '\' or app.search_key(c.name) like v_like escape '\' end
             order by l.created_at desc, l.id desc limit v_lim) z;
    if jsonb_array_length(v_items) > 0 then v_groups := v_groups || jsonb_build_object('kind', 'lead', 'items', v_items); end if;
  exception when insufficient_privilege then null;
  end;

  -- customers (companies)
  if not v_phone then
    begin
      select coalesce(jsonb_agg(jsonb_build_object('id', z.id, 'title', z.name, 'sub', z.city) order by z.created_at desc, z.id desc), '[]'::jsonb) into v_items
        from (select c.id, c.name, c.city, c.created_at from public.companies c
               where c.tenant_id = p_tenant_id and app.search_key(c.name) like v_like escape '\'
               order by c.created_at desc, c.id desc limit v_lim) z;
      if jsonb_array_length(v_items) > 0 then v_groups := v_groups || jsonb_build_object('kind', 'customer', 'items', v_items); end if;
    exception when insufficient_privilege then null;
    end;
  end if;

  -- quotes (by number or by the customer's name)
  begin
    select coalesce(jsonb_agg(jsonb_build_object('id', z.id, 'title', 'Quote ' || z.quote_no, 'sub', concat_ws(' · ', z.name, z.status), 'at', z.created_at) order by z.created_at desc, z.id desc), '[]'::jsonb)
      into v_items
      from (select q.id, q.quote_no, q.status::text as status, q.created_at, c.name from public.quotes q
              left join public.leads l on l.tenant_id = q.tenant_id and l.id = q.lead_id
              left join public.companies c on c.tenant_id = l.tenant_id and c.id = l.company_id
             where q.tenant_id = p_tenant_id and ((v_number is not null and q.quote_no = v_number) or (not v_phone and app.search_key(c.name) like v_like escape '\'))
             order by q.created_at desc, q.id desc limit v_lim) z;
    if jsonb_array_length(v_items) > 0 then v_groups := v_groups || jsonb_build_object('kind', 'quote', 'items', v_items); end if;
  exception when insufficient_privilege then null;
  end;

  -- orders (by number or by the customer's name)
  begin
    select coalesce(jsonb_agg(jsonb_build_object('id', z.id, 'title', 'Order ' || z.order_no, 'sub', concat_ws(' · ', z.name, z.state), 'at', z.created_at) order by z.created_at desc, z.id desc), '[]'::jsonb)
      into v_items
      from (select o.id, o.order_no, o.state::text as state, o.created_at, c.name from public.orders o
              left join public.leads l on l.tenant_id = o.tenant_id and l.id = o.lead_id
              left join public.companies c on c.tenant_id = l.tenant_id and c.id = l.company_id
             where o.tenant_id = p_tenant_id and ((v_number is not null and o.order_no = v_number) or (not v_phone and app.search_key(c.name) like v_like escape '\'))
             order by o.created_at desc, o.id desc limit v_lim) z;
    if jsonb_array_length(v_items) > 0 then v_groups := v_groups || jsonb_build_object('kind', 'order', 'items', v_items); end if;
  exception when insufficient_privilege then null;
  end;


  -- calls (by the person's or the company's name, or the end of the number)
  begin
    select coalesce(jsonb_agg(jsonb_build_object('id', z.id, 'title', z.title, 'sub', z.sub, 'at', z.created_at) order by z.created_at desc, z.id desc), '[]'::jsonb) into v_items
      from (select p.id, p.created_at, coalesce(k.full_name, c.name, 'Call') as title,
                   concat_ws(' · ', case p.direction when 'inbound' then 'Incoming' else 'Outgoing' end, case when p.state in ('no_answer', 'busy', 'voicemail', 'failed') then 'Not answered' end,
                             to_char(p.created_at at time zone 'Asia/Kolkata', 'DD Mon'), case when k.phone is not null then '…' || right(regexp_replace(k.phone, '[^0-9]', '', 'g'), 4) end) as sub
              from public.phone_calls p
              left join public.contacts k on k.tenant_id = p.tenant_id and k.id = p.contact_id
              left join public.leads l on l.tenant_id = p.tenant_id and l.id = p.lead_id
              left join public.companies c on c.tenant_id = l.tenant_id and c.id = l.company_id
             where p.tenant_id = p_tenant_id and p.state <> 'refused'
               and case when v_phone then k.phone is not null and right(regexp_replace(k.phone, '[^0-9]', '', 'g'), char_length(v_digits)) = v_digits
                        else app.search_key(k.full_name) like v_like escape '\' or app.search_key(c.name) like v_like escape '\' end
             order by p.created_at desc, p.id desc limit v_lim) z;
    if jsonb_array_length(v_items) > 0 then v_groups := v_groups || jsonb_build_object('kind', 'call', 'items', v_items); end if;
  exception when insufficient_privilege then null;
  end;

  -- chats (a customer with a WhatsApp conversation: the lead's id opens it)
  begin
    select coalesce(jsonb_agg(jsonb_build_object('id', z.id, 'title', z.title, 'sub', z.sub, 'at', z.created_at) order by z.created_at desc, z.id desc), '[]'::jsonb) into v_items
      from (select l.id, l.created_at, coalesce(k.full_name, c.name, 'Chat') as title,
                   concat_ws(' · ', case when k.full_name is not null then c.name end, case when k.phone is not null then '…' || right(regexp_replace(k.phone, '[^0-9]', '', 'g'), 4) end) as sub
              from public.leads l
              join public.contacts k on k.tenant_id = l.tenant_id and k.id = l.contact_id
              left join public.companies c on c.tenant_id = l.tenant_id and c.id = l.company_id
             where l.tenant_id = p_tenant_id and l.archived_at is null and k.erased_at is null
               and (exists (select 1 from public.enquiries e where e.tenant_id = l.tenant_id and e.lead_id = l.id and e.channel = 'whatsapp')
                    or exists (select 1 from public.outbox_messages m where m.tenant_id = l.tenant_id and m.lead_id = l.id and m.status in ('sent', 'queued', 'needs_approval')))
               and case when v_phone then k.phone is not null and right(regexp_replace(k.phone, '[^0-9]', '', 'g'), char_length(v_digits)) = v_digits
                        else app.search_key(k.full_name) like v_like escape '\' or app.search_key(c.name) like v_like escape '\' end
             order by l.created_at desc, l.id desc limit v_lim) z;
    if jsonb_array_length(v_items) > 0 then v_groups := v_groups || jsonb_build_object('kind', 'chat', 'items', v_items); end if;
  exception when insufficient_privilege then null;
  end;

  -- what you sell (catalogue items by name)
  if not v_phone then
    begin
      select coalesce(jsonb_agg(jsonb_build_object('id', z.id, 'title', z.name, 'sub', z.sub, 'at', z.created_at) order by z.created_at desc, z.id desc), '[]'::jsonb) into v_items
        from (select i.id, i.name, i.created_at, replace(i.fabric, '_', ' ') as sub from public.catalogue_items i
               where i.tenant_id = p_tenant_id and app.search_key(i.name) like v_like escape '\'
               order by i.created_at desc, i.id desc limit v_lim) z;
      if jsonb_array_length(v_items) > 0 then v_groups := v_groups || jsonb_build_object('kind', 'item', 'items', v_items); end if;
    exception when insufficient_privilege then null;
    end;

    -- campaigns (by name)
    begin
      select coalesce(jsonb_agg(jsonb_build_object('id', z.id, 'title', z.name, 'sub', z.status, 'at', z.created_at) order by z.created_at desc, z.id desc), '[]'::jsonb) into v_items
        from (select g.id, g.name, g.status::text as status, g.created_at from public.campaigns g
               where g.tenant_id = p_tenant_id and app.search_key(g.name) like v_like escape '\'
               order by g.created_at desc, g.id desc limit v_lim) z;
      if jsonb_array_length(v_items) > 0 then v_groups := v_groups || jsonb_build_object('kind', 'campaign', 'items', v_items); end if;
    exception when insufficient_privilege then null;
    end;
  end if;

  -- students (school pack only)
  if app.search_is_school(p_tenant_id) then
    begin
      select coalesce(jsonb_agg(jsonb_build_object('id', z.id, 'title', z.title, 'sub', z.sub, 'at', z.created_at) order by z.created_at desc, z.id desc), '[]'::jsonb) into v_items
        from (select s.id, s.created_at, coalesce(s.child_label, k.full_name, 'Student') as title, case when s.admission_no is not null then 'Adm. ' || s.admission_no end as sub
                from public.students s
                left join public.contacts k on k.tenant_id = s.tenant_id and k.id = s.contact_id
               where s.tenant_id = p_tenant_id and s.erased_at is null
                 and (app.search_key(coalesce(s.child_label, k.full_name)) like v_like escape '\' or lower(s.admission_no) = lower(v_q))
               order by s.created_at desc, s.id desc limit v_lim) z;
      if jsonb_array_length(v_items) > 0 then v_groups := v_groups || jsonb_build_object('kind', 'student', 'items', v_items); end if;
    exception when insufficient_privilege then null;
    end;
  end if;

  return jsonb_build_object('q', v_q, 'groups', v_groups);
end;
$$;
revoke all on function public.workspace_search(uuid, text, integer) from public, anon;
grant execute on function public.workspace_search(uuid, text, integer) to authenticated;
