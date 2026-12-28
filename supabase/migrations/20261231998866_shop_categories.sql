-- Categories: the shop's OWN words for what it sells (owner, 28 Dec 2026: "different types of varieties like kanchipuram pattu, dharmavaram pattu, to be organised user need categories, not only this business, but for other businesses also").
-- Contract: docs/contracts/categories.md. One set of words per business, for every business type; nothing is made for the business by itself.
--   1. public.sell_categories (at most 60 live ones; unique without case and spaces) and category_id (or none) on catalogue_items and sell_entries. A list of the shop ("Your lists") keeps the word in its Category column: the same word
--      (without case and spaces) IS the category: counted with it and renamed with it.
--   2. Functions: list, create, rename, order, remove (never an item: they become "without a category", and the answer says how many), assign (1 to 200 items, all or nothing) and the raw material of the proposals (read only).
--   3. Readers: app.catalogue_item_json, catalogue_search (a filter), sell_entry_list (a filter) / _get / _put carry the category. sell_rows_import takes a new word of a sheet into the list's Category column.
--   4. phone_fact_pack: a product's category, and a new key `categories` (names only, never a number), present only when there is one: a business without categories has the pack it had, key for key.
-- NO PRICE is read into anything new or changed. NO ROW of a table is changed by this file: every category starts empty.
-- Setting a category is not "a change of the item": updated_at stays, because the order of the newest items on a call hangs on it.
-- PATCHES of live definitions: who may read, search_path and every earlier patch stay. Each stops if its line is not there as often as expected.
-- Release: this file, the API, then the web. The old API works on it unchanged.
-- WAY BACK (the API first): the reverse replaces of the three do blocks (catalogue_search and sell_entry_list with their two last arguments dropped again), drop the functions below, then the two columns, then the table.

set local lock_timeout = '5s';

-- ------------------------------------------------------------------------------------------------------------------------------ 1. the table
-- two words are the same category when only case, spaces or the invisible joiners differ
create function app.category_key(p text) returns text
language sql
immutable
set search_path = ''
as $$ select lower(regexp_replace(replace(replace(normalize(coalesce(p, ''), NFC), U&'\200C', ''), U&'\200D', ''), '\s+', '', 'g')) $$;
revoke all on function app.category_key(text) from public, anon, authenticated, service_role;

create table public.sell_categories (
  id         uuid not null,
  tenant_id  uuid not null references public.tenants (id) on delete restrict,
  name       text not null check (char_length(name) between 1 and 60 and app.text_is_clean(name) and not app.text_has_contact(name)),
  sort_order integer not null default 0,
  created_by uuid not null,
  created_at timestamptz not null default now(),
  updated_by uuid,
  updated_at timestamptz not null default now(),
  removed_at timestamptz,
  primary key (tenant_id, id)
);
create unique index sell_categories_name_live on public.sell_categories (tenant_id, app.category_key(name)) where removed_at is null;
comment on table public.sell_categories is 'The shop''s own categories of what it sells. Written only by SECURITY DEFINER functions (Owner and Admin); every member reads.';
comment on column public.sell_categories.name is 'SAFE: the shop''s own word for a kind of thing it sells; no personal data intended; passes app.text_is_clean and holds no phone number or e-mail address';
comment on column public.sell_categories.sort_order is 'SAFE: the shop''s own order. CLEAN-EXEMPT: a number';

create trigger sell_categories_forbid_tenant_id_change before update on public.sell_categories for each row execute function app.forbid_tenant_id_change();
create trigger audit_sell_categories after insert or update or delete on public.sell_categories for each row execute function app.audit_row_change('sell_category');
alter table public.sell_categories enable row level security;
alter table public.sell_categories force row level security;
revoke all on public.sell_categories from public, anon, authenticated;
grant select on public.sell_categories to authenticated;
create policy sell_categories_select on public.sell_categories for select to authenticated using (tenant_id = any (((select app.my_tenant_ids()))::uuid[]));

alter table public.catalogue_items add column category_id uuid;
alter table public.catalogue_items add constraint catalogue_items_category_fkey foreign key (tenant_id, category_id) references public.sell_categories (tenant_id, id);
create index catalogue_items_category_idx on public.catalogue_items (tenant_id, category_id) where category_id is not null;
comment on column public.catalogue_items.category_id is 'SAFE: the shop''s own category of the item, or none';
alter table public.sell_entries add column category_id uuid;
alter table public.sell_entries add constraint sell_entries_category_fkey foreign key (tenant_id, category_id) references public.sell_categories (tenant_id, id);
create index sell_entries_category_idx on public.sell_entries (tenant_id, category_id) where category_id is not null;
comment on column public.sell_entries.category_id is 'SAFE: the shop''s own category of the entry, or none';

drop trigger catalogue_items_set_updated_at on public.catalogue_items;
create trigger catalogue_items_set_updated_at before update on public.catalogue_items for each row when (old.category_id is not distinct from new.category_id) execute function app.set_updated_at();

-- ------------------------------------------------------------------------------------------------------------------------------ 2. the functions
create function app.category_error(p_kind text) returns void
language plpgsql
set search_path = ''
as $$
begin
  case p_kind
    when 'name_taken'    then raise exception 'name already used' using errcode = 'SM965';
    when 'limit'         then raise exception 'too many categories' using errcode = 'SM966';
    when 'order_changed' then raise exception 'not the present set' using errcode = 'SM967';
    when 'name_long'     then raise exception 'too long for a list column' using errcode = 'SM968';
    when 'invalid'       then raise exception 'invalid input' using errcode = '22023';
    when 'reference'     then raise exception 'not found' using errcode = '23503';
    else raise exception 'not allowed' using errcode = '42501';
  end case;
end;
$$;
revoke all on function app.category_error(text) from public, anon, authenticated, service_role;

-- who may write, and one writer at a time per business (the limit, the order and the names hold under two people saving at once)
create function app.category_writer(p_tenant uuid) returns uuid
language plpgsql
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant is null or not app.has_tenant_role(p_tenant, array['owner', 'admin']::public.app_role[]) then
    perform app.category_error('deny');
  end if;
  perform pg_advisory_xact_lock(hashtextextended('sell_categories:' || p_tenant::text, 0));
  return auth.uid();
end;
$$;
revoke all on function app.category_writer(uuid) from public, anon, authenticated, service_role;

create function app.sell_category_ref(p_tenant uuid, p_id uuid) returns jsonb
language sql
stable
security definer
set search_path = ''
as $$ select jsonb_build_object('id', c.id, 'name', c.name) from public.sell_categories c where c.tenant_id = p_tenant and c.id = p_id and c.removed_at is null $$;
revoke all on function app.sell_category_ref(uuid, uuid) from public, anon, authenticated, service_role;

-- the active lines of the live lists that hold a word in their Category column
create function app.sell_category_lines(p_tenant uuid) returns table (list_id uuid, row_id uuid, row_name text, word text, word_key text)
language sql
stable
security definer
set search_path = ''
as $$
  select r.list_id, r.id, r.name, r.cells ->> c.key, app.category_key(r.cells ->> c.key)
    from public.sell_list_rows r
    join public.sell_lists l on l.tenant_id = r.tenant_id and l.id = r.list_id and l.removed_at is null
    join public.sell_list_columns c on c.tenant_id = r.tenant_id and c.list_id = r.list_id and c.removed_at is null and c.role = 'category'
   where r.tenant_id = p_tenant and r.removed_at is null and r.active and coalesce(r.cells ->> c.key, '') <> ''
$$;
revoke all on function app.sell_category_lines(uuid) from public, anon, authenticated, service_role;

create function app.sell_categories_json(p_tenant uuid) returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  with lines as materialized (select x.word_key, count(*) as n from app.sell_category_lines(p_tenant) x group by x.word_key),
       prod as materialized (select i.category_id, count(*) as n from public.catalogue_items i where i.tenant_id = p_tenant group by i.category_id),
       entr as materialized (select e.category_id, count(*) as n from public.sell_entries e where e.tenant_id = p_tenant and e.removed_at is null group by e.category_id)
  select jsonb_build_object(
    'items', coalesce((select jsonb_agg(jsonb_build_object('id', c.id, 'name', c.name, 'order', c.place, 'products', coalesce(p.n, 0), 'entries', coalesce(e.n, 0), 'list_items', coalesce(l.n, 0)) order by c.place)
                         from (select x.id, x.name, row_number() over (order by x.sort_order, x.created_at, x.id) as place from public.sell_categories x where x.tenant_id = p_tenant and x.removed_at is null) c
                         left join prod p on p.category_id = c.id
                         left join entr e on e.category_id = c.id
                         left join lines l on l.word_key = app.category_key(c.name)), '[]'::jsonb),
    'without_category', jsonb_build_object('products', coalesce((select p.n from prod p where p.category_id is null), 0), 'entries', coalesce((select e.n from entr e where e.category_id is null), 0)),
    'limit', 60)
$$;
revoke all on function app.sell_categories_json(uuid) from public, anon, authenticated, service_role;

create function public.sell_categories_list(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_tenant_member(p_tenant_id) then
    perform app.category_error('deny');
  end if;
  return app.sell_categories_json(p_tenant_id);
end;
$$;
revoke all on function public.sell_categories_list(uuid) from public, anon;
grant execute on function public.sell_categories_list(uuid) to authenticated;

create function app.sell_category_one(p_tenant uuid, p_id uuid) returns jsonb
language sql
stable
security definer
set search_path = ''
as $$ select e from jsonb_array_elements(app.sell_categories_json(p_tenant) -> 'items') e where e ->> 'id' = p_id::text $$;
revoke all on function app.sell_category_one(uuid, uuid) from public, anon, authenticated, service_role;

-- internal: a new category at the end (the caller has the lock and the right)
create function app.sell_category_add(p_tenant uuid, p_uid uuid, p_id uuid, p_name text) returns void
language plpgsql
security definer
set search_path = ''
as $$
begin
  if char_length(p_name) not between 1 and 60 or app.category_key(p_name) = '' or not app.text_is_clean(p_name) or app.text_has_contact(p_name) then
    perform app.category_error('invalid');
  end if;
  if exists (select 1 from public.sell_categories c where c.tenant_id = p_tenant and c.removed_at is null and app.category_key(c.name) = app.category_key(p_name)) then
    perform app.category_error('name_taken');
  end if;
  if (select count(*) from public.sell_categories c where c.tenant_id = p_tenant and c.removed_at is null) >= 60 then
    perform app.category_error('limit');
  end if;
  insert into public.sell_categories (id, tenant_id, name, sort_order, created_by)
  values (p_id, p_tenant, p_name, (select coalesce(max(c.sort_order), 0) + 1 from public.sell_categories c where c.tenant_id = p_tenant and c.removed_at is null), p_uid);
end;
$$;
revoke all on function app.sell_category_add(uuid, uuid, uuid, text) from public, anon, authenticated, service_role;

create function public.sell_category_create(p_tenant_id uuid, p_id uuid, p_name text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid  uuid := app.category_writer(p_tenant_id);
  v_name text := regexp_replace(btrim(coalesce(p_name, '')), '\s+', ' ', 'g');
  v_old  public.sell_categories;
begin
  if p_id is null then
    perform app.category_error('invalid');
  end if;
  select * into v_old from public.sell_categories c where c.tenant_id = p_tenant_id and c.id = p_id;
  if found then   -- the same id again is a retry
    if v_old.removed_at is not null then
      perform app.category_error('reference');
    elsif app.category_key(v_old.name) <> app.category_key(v_name) then
      perform app.category_error('invalid');
    end if;
    return jsonb_build_object('item', app.sell_category_one(p_tenant_id, p_id), 'created', false);
  end if;
  perform app.sell_category_add(p_tenant_id, v_uid, p_id, v_name);
  return jsonb_build_object('item', app.sell_category_one(p_tenant_id, p_id), 'created', true);
end;
$$;
revoke all on function public.sell_category_create(uuid, uuid, text) from public, anon;
grant execute on function public.sell_category_create(uuid, uuid, text) to authenticated;

-- the word changes in the lists' Category columns too: products and lists never drift apart. Two different words of a list are never made one (name_taken), and a list's word holds 40 characters (name_long)
create function public.sell_category_rename(p_tenant_id uuid, p_id uuid, p_name text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid  uuid := app.category_writer(p_tenant_id);
  v_name text := regexp_replace(btrim(coalesce(p_name, '')), '\s+', ' ', 'g');
  v_new  text := app.category_key(p_name);
  v_old  text;
  v_was  text;
  col    record;
begin
  select c.name, app.category_key(c.name) into v_was, v_old from public.sell_categories c where c.tenant_id = p_tenant_id and c.id = p_id and c.removed_at is null for update;
  if not found then
    perform app.category_error('reference');
  end if;
  if char_length(v_name) not between 1 and 60 or v_new = '' or not app.text_is_clean(v_name) or app.text_has_contact(v_name) then
    perform app.category_error('invalid');
  end if;
  if exists (select 1 from public.sell_categories c where c.tenant_id = p_tenant_id and c.id <> p_id and c.removed_at is null and app.category_key(c.name) = v_new) then
    perform app.category_error('name_taken');
  end if;
  if v_was = v_name then
    return app.sell_category_one(p_tenant_id, p_id);
  end if;
  for col in
    select c.id, c.list_id, c.key, c.choices from public.sell_list_columns c join public.sell_lists l on l.tenant_id = c.tenant_id and l.id = c.list_id and l.removed_at is null
     where c.tenant_id = p_tenant_id and c.removed_at is null and c.role = 'category' and exists (select 1 from unnest(c.choices) w where app.category_key(w) = v_old)
     order by c.list_id for update of c
  loop
    if char_length(v_name) > 40 then
      perform app.category_error('name_long');
    end if;
    if v_new <> v_old and exists (select 1 from unnest(col.choices) w where app.category_key(w) = v_new) then
      perform app.category_error('name_taken');
    end if;
    update public.sell_list_columns c
       set choices = array(select n.word from (select case when app.category_key(w.word) = v_old then v_name else w.word end as word, min(w.at) as at from unnest(col.choices) with ordinality w(word, at) group by 1) n order by n.at)
     where c.tenant_id = p_tenant_id and c.id = col.id;
    update public.sell_list_rows r set cells = jsonb_set(r.cells, array[col.key], to_jsonb(v_name)), updated_by = v_uid, updated_at = now()
     where r.tenant_id = p_tenant_id and r.list_id = col.list_id and r.removed_at is null and app.category_key(r.cells ->> col.key) = v_old;
  end loop;
  update public.sell_categories c set name = v_name, updated_by = v_uid, updated_at = now() where c.tenant_id = p_tenant_id and c.id = p_id;
  return app.sell_category_one(p_tenant_id, p_id);
end;
$$;
revoke all on function public.sell_category_rename(uuid, uuid, text) from public, anon;
grant execute on function public.sell_category_rename(uuid, uuid, text) to authenticated;

create function public.sell_categories_order(p_tenant_id uuid, p_ids uuid[]) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid uuid := app.category_writer(p_tenant_id);
begin
  if p_ids is null
     or array(select x from unnest(p_ids) x order by x) is distinct from array(select c.id from public.sell_categories c where c.tenant_id = p_tenant_id and c.removed_at is null order by c.id) then
    perform app.category_error('order_changed');
  end if;
  update public.sell_categories c set sort_order = o.place, updated_by = v_uid, updated_at = now()
    from unnest(p_ids) with ordinality o(id, place)
   where c.tenant_id = p_tenant_id and c.id = o.id and c.sort_order is distinct from o.place;
  return app.sell_categories_json(p_tenant_id);
end;
$$;
revoke all on function public.sell_categories_order(uuid, uuid[]) from public, anon;
grant execute on function public.sell_categories_order(uuid, uuid[]) to authenticated;

create function public.sell_category_remove(p_tenant_id uuid, p_id uuid) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid      uuid := app.category_writer(p_tenant_id);
  v_products integer;
  v_entries  integer;
begin
  perform 1 from public.sell_categories c where c.tenant_id = p_tenant_id and c.id = p_id;
  if not found then
    perform app.category_error('reference');
  end if;
  update public.catalogue_items i set category_id = null where i.tenant_id = p_tenant_id and i.category_id = p_id;
  get diagnostics v_products = row_count;
  -- entries the shop removed before let go of it too, but only the ones it can see are counted
  select count(*) into v_entries from public.sell_entries e where e.tenant_id = p_tenant_id and e.category_id = p_id and e.removed_at is null;
  update public.sell_entries e set category_id = null where e.tenant_id = p_tenant_id and e.category_id = p_id;
  update public.sell_categories c set removed_at = now(), updated_by = v_uid, updated_at = now() where c.tenant_id = p_tenant_id and c.id = p_id and c.removed_at is null;
  return jsonb_build_object('removed', true, 'products', v_products, 'entries', v_entries);
end;
$$;
revoke all on function public.sell_category_remove(uuid, uuid) from public, anon;
grant execute on function public.sell_category_remove(uuid, uuid) to authenticated;

-- many items at once, all or nothing: {"refused": [...]} and nothing changed when one of them is not this business's
create function public.sell_category_assign(p_tenant_id uuid, p_category_id uuid, p_name text, p_items jsonb) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid     uuid := app.category_writer(p_tenant_id);
  v_name    text := nullif(regexp_replace(btrim(coalesce(p_name, '')), '\s+', ' ', 'g'), '');
  v_id      uuid := p_category_id;
  v_made    boolean := false;
  v_refused jsonb;
  v_total   integer;
  v_changed integer;
  v_n       integer;
begin
  if (p_category_id is not null and p_name is not null) or (p_name is not null and v_name is null) or p_items is null or jsonb_typeof(p_items) <> 'array' or jsonb_array_length(p_items) not between 1 and 200
     or exists (select 1 from jsonb_array_elements(p_items) x where jsonb_typeof(x) <> 'object' or coalesce(x ->> 'kind', '') not in ('product', 'entry')
                                                                 or coalesce(x ->> 'id', '') !~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') then
    perform app.category_error('invalid');
  end if;
  if v_id is not null and not exists (select 1 from public.sell_categories c where c.tenant_id = p_tenant_id and c.id = v_id and c.removed_at is null) then
    perform app.category_error('reference');
  end if;
  select count(*) filter (where w.found), jsonb_agg(jsonb_build_object('kind', w.kind, 'id', w.id, 'reason', 'not_found') order by w.at) filter (where not w.found) into v_total, v_refused
    from (select x.kind, x.id, x.at,
                 case x.kind when 'product' then exists (select 1 from public.catalogue_items i where i.tenant_id = p_tenant_id and i.id = x.id)
                             else exists (select 1 from public.sell_entries e where e.tenant_id = p_tenant_id and e.id = x.id and e.removed_at is null) end as found
            from (select e.v ->> 'kind' as kind, (e.v ->> 'id')::uuid as id, min(e.at) as at from jsonb_array_elements(p_items) with ordinality e(v, at) group by 1, 2) x) w;
  if v_refused is not null then
    return jsonb_build_object('refused', v_refused);
  end if;
  if v_name is not null then
    select c.id into v_id from public.sell_categories c where c.tenant_id = p_tenant_id and c.removed_at is null and app.category_key(c.name) = app.category_key(v_name);
    if not found then
      v_id := gen_random_uuid();
      perform app.sell_category_add(p_tenant_id, v_uid, v_id, v_name);
      v_made := true;
    end if;
  end if;
  update public.catalogue_items i set category_id = v_id
   where i.tenant_id = p_tenant_id and i.category_id is distinct from v_id and i.id in (select (x ->> 'id')::uuid from jsonb_array_elements(p_items) x where x ->> 'kind' = 'product');
  get diagnostics v_changed = row_count;
  update public.sell_entries e set category_id = v_id
   where e.tenant_id = p_tenant_id and e.removed_at is null and e.category_id is distinct from v_id and e.id in (select (x ->> 'id')::uuid from jsonb_array_elements(p_items) x where x ->> 'kind' = 'entry');
  get diagnostics v_n = row_count;
  v_changed := v_changed + v_n;
  return jsonb_build_object('category', app.sell_category_ref(p_tenant_id, v_id), 'changed', v_changed, 'unchanged', v_total - v_changed, 'created', v_made);
end;
$$;
revoke all on function public.sell_category_assign(uuid, uuid, text, jsonb) from public, anon;
grant execute on function public.sell_category_assign(uuid, uuid, text, jsonb) to authenticated;

-- what the API makes its proposals of: words the shop already has or its business type starts with, and the items without a category. READ ONLY: a proposal becomes real only through sell_category_assign
create function public.sell_category_material(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.category_error('deny');
  end if;
  return jsonb_build_object(
    'yours', coalesce((select jsonb_agg(jsonb_build_object('id', c.id, 'name', c.name) order by c.sort_order, c.created_at, c.id) from public.sell_categories c where c.tenant_id = p_tenant_id and c.removed_at is null), '[]'::jsonb),
    'lists', coalesce((select jsonb_agg(w.word order by l.sort_order, l.id, w.at)
                         from public.sell_list_columns c join public.sell_lists l on l.tenant_id = c.tenant_id and l.id = c.list_id and l.removed_at is null, unnest(c.choices) with ordinality w(word, at)
                        where c.tenant_id = p_tenant_id and c.removed_at is null and c.role = 'category' and l.id <> all ((select app.sell_people_lists(p_tenant_id))::uuid[])), '[]'::jsonb),
    'starters', coalesce((select jsonb_agg(w.word order by s.ord, w.at)
                            from packs.workspace_pack p join public.sell_list_starters s on s.pack_code = p.pack_code, jsonb_array_elements(s.columns) c,
                                 jsonb_array_elements_text(case when jsonb_typeof(c -> 'choices') = 'array' then c -> 'choices' else '[]'::jsonb end) with ordinality w(word, at)
                           where p.tenant_id = p_tenant_id and c ->> 'role' = 'category'), '[]'::jsonb),
    'items', coalesce((select jsonb_agg(jsonb_build_object('kind', x.kind, 'id', x.id, 'name', x.name, 'fabric', x.fabric) order by x.kind desc, x.name, x.id)
                         from (select 'product' as kind, i.id, i.name, i.fabric from public.catalogue_items i where i.tenant_id = p_tenant_id and i.category_id is null
                               union all
                               select 'entry', e.id, e.name, null from public.sell_entries e where e.tenant_id = p_tenant_id and e.category_id is null and e.removed_at is null
                                order by 1 desc, 3, 2 limit 1000) x), '[]'::jsonb),
    'possible_same', coalesce((select jsonb_agg(x.pair order by x.name, x.row_id)
                                 from (select i.name, r.id as row_id, jsonb_build_object('product', jsonb_build_object('id', i.id, 'name', i.name), 'list', jsonb_build_object('id', l.id, 'name', l.name), 'row', jsonb_build_object('id', r.id, 'name', r.name)) as pair
                                         from public.catalogue_items i
                                         join public.sell_list_rows r on r.tenant_id = i.tenant_id and r.removed_at is null and app.category_key(r.name) = app.category_key(i.name)
                                         join public.sell_lists l on l.tenant_id = r.tenant_id and l.id = r.list_id and l.removed_at is null
                                        where i.tenant_id = p_tenant_id and l.id <> all ((select app.sell_people_lists(p_tenant_id))::uuid[])
                                        order by i.name, r.id limit 50) x), '[]'::jsonb));
end;
$$;
revoke all on function public.sell_category_material(uuid) from public, anon;
grant execute on function public.sell_category_material(uuid) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ 3. a sheet's new words for a list's Category column (at most 20 words in all, as always)
create function app.sell_list_take_words(p_tenant uuid, p_list uuid, p_rows jsonb) returns void
language plpgsql
security definer
set search_path = ''
as $$
declare
  c   public.sell_list_columns;
  w   text;
begin
  select * into c from public.sell_list_columns x where x.tenant_id = p_tenant and x.list_id = p_list and x.removed_at is null and x.role = 'category' for update;
  if not found then
    return;
  end if;
  for w in
    select v.word from (select e.x -> 'cells' ->> c.key as word, min(e.at) as at from jsonb_array_elements(p_rows) with ordinality e(x, at)
                         where jsonb_typeof(e.x) = 'object' and jsonb_typeof(e.x -> 'cells') = 'object' and jsonb_typeof(e.x -> 'cells' -> c.key) = 'string' group by 1) v order by v.at
  loop
    if cardinality(c.choices) < 20 and w = btrim(w) and char_length(w) between 1 and 40 and app.text_is_clean(w) and not app.text_has_contact(w)
       and not exists (select 1 from unnest(c.choices) h where app.category_key(h) = app.category_key(w)) then
      c.choices := c.choices || w;
    end if;
  end loop;
  update public.sell_list_columns x set choices = c.choices where x.tenant_id = p_tenant and x.id = c.id and x.choices is distinct from c.choices;
end;
$$;
revoke all on function app.sell_list_take_words(uuid, uuid, jsonb) from public, anon, authenticated, service_role;

-- ------------------------------------------------------------------------------------------------------------------------------ 4. what the phone and the WhatsApp answer may know: names only, never a number
create function app.phone_categories(p_tenant uuid) returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  with things as materialized (
    select i.category_id, i.name, 1 as rank from public.catalogue_items i where i.tenant_id = p_tenant and i.category_id is not null and i.assistant_may_tell and i.stock_status <> 'out_of_stock'
    union all
    select e.category_id, e.name, 2 from public.sell_entries e where e.tenant_id = p_tenant and e.category_id is not null and e.removed_at is null and e.data ->> 'status' is distinct from 'sold'
  ), lines as materialized (
    select distinct x.word_key from app.sell_category_lines(p_tenant) x where x.list_id <> all ((select app.sell_people_lists(p_tenant))::uuid[])
  )
  select case when count(*) = 0 then '{}'::jsonb else jsonb_build_object('categories', jsonb_agg(jsonb_build_object('name', c.name, 'names', c.names) order by c.sort_order, c.created_at, c.id)) end
    from (select k.id, k.name, k.sort_order, k.created_at,
                 coalesce((select jsonb_agg(t.name order by t.rank, t.name) from (select h.name, h.rank from things h where h.category_id = k.id order by h.rank, h.name limit 6) t), '[]'::jsonb) as names,
                 exists (select 1 from lines n where n.word_key = app.category_key(k.name)) as in_lists
            from public.sell_categories k where k.tenant_id = p_tenant and k.removed_at is null) c
   where c.in_lists or jsonb_array_length(c.names) > 0
$$;
revoke all on function app.phone_categories(uuid) from public, anon, authenticated, service_role;
comment on function app.phone_categories(uuid) is 'The shop''s categories that hold something it has, each with at most 6 names, for the assistant''s facts. Never a number of items. Internal: called only by public.phone_fact_pack.';

-- ------------------------------------------------------------------------------------------------------------------------------ 5. the readers
do $patch$
declare
  p     record;
  v_def text;
begin
  for p in select * from (values
    (1, 'app.catalogue_item_json(public.catalogue_items)', 1, '''updated_at'', m.updated_at,',
        '''updated_at'', m.updated_at, ''category'', (select jsonb_build_object(''id'', k.id, ''name'', k.name) from public.sell_categories k where k.tenant_id = m.tenant_id and k.id = m.category_id),'),
    (2, 'public.catalogue_search(uuid,text,text[],text[],text[],boolean,boolean,integer,integer,text,uuid,text)', 1, 'p_item_kind text DEFAULT NULL::text)',
        'p_item_kind text DEFAULT NULL::text, p_category uuid DEFAULT NULL::uuid, p_no_category boolean DEFAULT false)'),
    (3, 'public.sell_entry_list(uuid,text,integer,text)', 1, 'p_after text DEFAULT NULL::text)', 'p_after text DEFAULT NULL::text, p_category uuid DEFAULT NULL::uuid, p_no_category boolean DEFAULT false)'),
    (4, 'public.catalogue_search(uuid,text,text[],text[],text[],boolean,boolean,integer,integer,text,uuid,text,uuid,boolean)', 1, 'and (p_fabric is null or x.fabric = p_fabric)',
        'and (p_fabric is null or x.fabric = p_fabric) and (p_category is null or x.category_id = p_category) and (p_no_category is not true or x.category_id is null)'),
    (5, 'public.sell_entry_list(uuid,text,integer,text,uuid,boolean)', 3, 'x.style = p_style and x.removed_at is null',
        'x.style = p_style and x.removed_at is null and (p_category is null or x.category_id = p_category) and (p_no_category is not true or x.category_id is null)'),
    (6, 'public.sell_entry_list(uuid,text,integer,text,uuid,boolean)', 1, 'app.sell_item(p.id, p.name, p.data)', 'app.sell_item(p.id, p.name, p.data) || jsonb_build_object(''category'', app.sell_category_ref(p_tenant_id, p.category_id))'),
    (7, 'public.sell_entry_list(uuid,text,integer,text,uuid,boolean)', 1, 'select x.id, x.name, x.data, x.created_at from', 'select x.id, x.name, x.data, x.category_id, x.created_at from'),
    (8, 'public.sell_entry_get(uuid,text,uuid)', 1, 'app.sell_item(e.id, e.name, e.data)', 'app.sell_item(e.id, e.name, e.data) || jsonb_build_object(''category'', app.sell_category_ref(e.tenant_id, e.category_id))'),
    (9, 'public.sell_entry_put(uuid,text,uuid,text,jsonb)', 1, 'app.sell_item(e.id, e.name, e.data)', 'app.sell_item(e.id, e.name, e.data) || jsonb_build_object(''category'', app.sell_category_ref(e.tenant_id, e.category_id))'),
    (10, 'public.sell_rows_import(uuid,uuid,jsonb,text,jsonb)', 1, 'for e in select x from jsonb_array_elements(p_rows) x loop', 'perform app.sell_list_take_words(p_tenant_id, p_list_id, p_rows);
  for e in select x from jsonb_array_elements(p_rows) x loop'),
    (11, 'public.phone_fact_pack(uuid)', 1, 'jsonb_agg(jsonb_build_object(''name'', c.name, ''fabric'', c.fabric,', 'jsonb_agg(case when c.category is null then ''{}''::jsonb else jsonb_build_object(''category'', c.category) end || jsonb_build_object(''name'', c.name, ''fabric'', c.fabric,'),
    (12, 'public.phone_fact_pack(uuid)', 1, 'from (select x.name, x.fabric,', 'from (select (select k.name from public.sell_categories k where k.tenant_id = x.tenant_id and k.id = x.category_id) as category, x.name, x.fabric,'),
    (13, 'public.phone_fact_pack(uuid)', 1, 'jsonb_build_object(''notes'', v_notes,', 'app.phone_categories(p_tenant_id) || jsonb_build_object(''notes'', v_notes,')
  ) t (n, fn, times, was, becomes) order by t.n
  loop
    v_def := pg_get_functiondef(p.fn::regprocedure);
    if (length(v_def) - length(replace(v_def, p.was, ''))) / length(p.was) <> p.times then
      raise exception '% has changed: patch % no longer fits', p.fn, p.n;
    end if;
    execute replace(v_def, p.was, p.becomes);
  end loop;
end;
$patch$;

-- the two that took two more arguments: the old ones go, the new ones have the same rights
drop function public.catalogue_search(uuid, text, text[], text[], text[], boolean, boolean, integer, integer, text, uuid, text);
revoke all on function public.catalogue_search(uuid, text, text[], text[], text[], boolean, boolean, integer, integer, text, uuid, text, uuid, boolean) from public, anon;
grant execute on function public.catalogue_search(uuid, text, text[], text[], text[], boolean, boolean, integer, integer, text, uuid, text, uuid, boolean) to authenticated;
drop function public.sell_entry_list(uuid, text, integer, text);
revoke all on function public.sell_entry_list(uuid, text, integer, text, uuid, boolean) from public, anon;
grant execute on function public.sell_entry_list(uuid, text, integer, text, uuid, boolean) to authenticated;
