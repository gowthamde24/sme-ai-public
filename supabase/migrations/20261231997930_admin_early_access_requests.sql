-- Staff console, "Early access requests" (9 Dec 2026; API switch ADMIN_CONSOLE and web switch STAFF_CONSOLE, both off by default): a READ-ONLY list of the people who asked for early access on the public site (`privacy.waitlist_entries`).
--   * `public.admin_early_access_requests`: owner and support staff only (finance is refused), second factor and live session proven first by `admin.staff_check`, like every admin function.
--   * It returns the name, the kind of business, the town, the language, the day they asked and whether the hello e-mail went out, 50 a page (newest first, paged by a marker), and two counters (by kind of business, by language) over ALL entries.
--   * The phone number, the e-mail address and the repeat key are NEVER selected: the function names its columns one by one and no `select *` is allowed in it. Staff read those in the hello inbox, where the worker sent them.
--   * Every call writes one row to `admin.audit` (action `list`, target kind `business`, target `early_access`), exactly as the contact-requests list does. No search on personal fields: the only filter is the page marker.
-- No table, no column, no policy is added; the table stays closed to every client role. Rollback = drop the function.
-- Personal data: this is a new READ path of existing data (name and town); documented in docs/data-inventory.md.

create function public.admin_early_access_requests(p_limit integer default 50, p_after_at timestamptz default null, p_after_id uuid default null) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_staff admin.staff;
  v_items jsonb;
  v_next  jsonb;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_limit is null or p_limit not between 1 and 50 or ((p_after_at is null) <> (p_after_id is null)) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  with page as (
    select w.id, w.name, w.business_type, w.city, w.language, w.created_at, (w.inbox_sent_at is not null) as hello_sent,
           row_number() over (order by w.created_at desc, w.id desc) as rn
      from privacy.waitlist_entries w
     where p_after_at is null or (w.created_at, w.id) < (p_after_at, p_after_id)
     order by w.created_at desc, w.id desc
     limit p_limit + 1)
  select coalesce(jsonb_agg(jsonb_build_object('id', p.id, 'name', p.name, 'business_type', p.business_type, 'city', p.city, 'language', p.language, 'created_at', p.created_at, 'hello_sent', p.hello_sent) order by p.rn)
                    filter (where p.rn <= p_limit), '[]'::jsonb),
         (select jsonb_build_object('after_at', q.created_at, 'after_id', q.id) from page q where q.rn = p_limit and exists (select 1 from page z where z.rn = p_limit + 1))
    into v_items, v_next
    from page p;
  perform admin.log(v_staff.user_id, 'list', null, null, null, null, 'business', 'early_access', false);
  return jsonb_build_object(
    'items', v_items,
    'next', v_next,
    'total', (select count(*) from privacy.waitlist_entries),
    'hello_pending', (select count(*) from privacy.waitlist_entries w where w.inbox_sent_at is null),
    'by_business_type', coalesce((select jsonb_agg(jsonb_build_object('key', x.k, 'count', x.n) order by x.n desc, x.k)
                                    from (select w.business_type as k, count(*) as n from privacy.waitlist_entries w group by w.business_type) x), '[]'::jsonb),
    'by_language', coalesce((select jsonb_agg(jsonb_build_object('key', x.k, 'count', x.n) order by x.n desc, x.k)
                               from (select w.language as k, count(*) as n from privacy.waitlist_entries w group by w.language) x), '[]'::jsonb));
end $$;
revoke all on function public.admin_early_access_requests(integer, timestamptz, uuid) from public, anon;
grant execute on function public.admin_early_access_requests(integer, timestamptz, uuid) to authenticated;
comment on function public.admin_early_access_requests(integer, timestamptz, uuid) is 'Staff console (owner, support; second factor): who asked for early access, 50 a page, with counters. Never returns a phone number, e-mail address or contact key. Every call is written to admin.audit.';
