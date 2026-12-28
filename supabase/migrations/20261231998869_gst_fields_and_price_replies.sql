-- GST fields and price replies, part 1: the database (owner-approved, 28 Dec 2026: "GST, GST included, minimum quantity" on an item; the planner's decision, owner-approved
-- wording: "hold a price whose GST is not clear").
-- A. GST fields, all nullable and never defaulted or guessed (every existing row stays NULL = "not said"):
--      public.catalogue_items and public.sell_entries: gst_bps integer 0..10000 (the GST rate in basis points: 500 = 5%), gst_included boolean (NULL = not said, true = the
--      typed price includes GST, false = GST is extra), min_qty integer 1..10000 (the smallest quantity sold at that price);
--      public.sell_lists: gst_bps and gst_included only, ONE answer per list for every price of the list (its rows' price columns and its from / up-to ranges).
--    * public.price_quote_fields_set(tenant, request_id, items[{kind: catalogue | entry | list, id, gst_bps?, gst_included?, min_qty?}]), 1 to 100 rows: the Owner only
--      (second factor when turned on, app.require_aal2), ALL OR NOTHING (every row is checked first; one refused row: ok false, per-row result and reason, nothing written),
--      REPEATABLE (the same request_id with the same rows answers the saved result again, from the new table workspace.price_field_saves; other rows under the same id:
--      invalid), one save of a shop at a time (the advisory lock of public.prices_set). It writes ONLY those fields (and updated_by/updated_at); the tables' own audit triggers
--      record it. A price-list ENTRY (rates by quantity) is refused ('not_a_price_row'); a list takes no minimum quantity (min_qty absent or null, else 'not_for_a_list').
--      Each of the three keys may be left out: a LEFT-OUT key keeps the saved value, an explicit JSON null clears it (at least one key: gst_bps or gst_included, or min_qty
--      on an item or entry). The answer of each row gives the three values as they are after the save. (#1854 review: nothing is wiped by accident.)
--    * public.prices_gst_shop(tenant, preview, gst_included, gst_bps, replace_answered default false): the shop's ONE GST question, the same Owner rule. The three answers:
--      included (gst_included true), extra at a rate (false + gst_bps > 0), "we do not charge GST" (gst_bps 0); extra without a rate is refused ({ok: false, reason:
--      'rate_needed'}, nothing written). It NEVER touches min_qty (a wholesale minimum stays). By default it fills only the rows whose GST is unanswered (gst_included and
--      gst_bps both NULL); rows already answered keep their answer unless replace_answered is true (then all NULL also clears). preview true: only the counts
--      ({catalogue, entries, lists, list_prices, already_answered, replace_answered}: the catalogue items, entries (not removed, not a price-list entry) and live lists with a
--      live price column (lists of people excluded) that WOULD be set, the active priced rows of those lists, and how many items, entries and lists already have an
--      answer); preview false: sets them and answers the same counts and how many rows actually changed.
-- D. AUTOMATIC WhatsApp price replies (998864) tell a price ONLY when its GST is answered. Replaced with full bodies (every rule of 998864 kept unless named here):
--    app.reply_amounts, app.price_reply_sources, app.price_reply_amounts, public.scheduler_price_reply_submit, app.outbox_flag_text; app.outbox_content_flags is PATCHED
--    (exact text, exactly once). Calls, drafts and typed messages are not touched.
--    1. Every item and range of app.price_reply_sources carries gst and gst_bps, from its own row (catalogue item, entry) or its list (list prices, ranges):
--         gst_bps = 0 ("we do not charge GST", whatever gst_included says)  -> gst 'none', told as it stands;
--         gst_included true                                                 -> gst 'included', told as it stands;
--         gst_included false and gst_bps > 0                                -> gst 'extra', told ONLY with "+ X% GST" (see 4);
--         anything else                                                     -> held (gst null).
--       A price-list item (quote store) keeps its tax_bps: tax_bps > 0 is 'extra' at that rate, tax_bps = 0 is 'none'.
--       app.phone_exact_prices / app.phone_price_ranges carry no row id (their JSON goes into every call's fact pack, so they are NOT widened here): a catalogue item or entry
--       (tax_bps null, no label) is matched back by exact name, amount and unit, a list price (label set) by name (with its category), amount, column label and period, a range
--       by name and from-amount. When the matching rows give different GST answers the row is held ('gst_unclear').
--    2. 'answerable' false comes with a machine reason, 'hold' (null when answerable), first match wins:
--         'wholesale'     a minimum order above 1 (price-list minimum order, item / entry min_qty): never stated by itself (before: left out of the list entirely);
--         'two_prices'    the same name, label and period with two different amounts;
--         'gst_unclear'   a GST answer that is not one of the three (a rate without gst_included, gst_included false without a rate) or matching rows that differ;
--         'name_silenced' another row or range of the same name (lower(btrim(name)), label and period ignored) is 'two_prices' or 'gst_unclear': one place is unsure, so no
--                         row and no range of that name is told, even at equal amounts;
--         'gst_not_said'  the ONLY thing missing is the GST answer: this row's (gst_included and gst_bps both null), or that of another row of the same name (the app shows the
--                         one GST question).
--       A 'wholesale' row silences nobody and is not counted for 'two_prices' (as before, when it was left out).
--    3. Ranges carry unit: the unit word (app.price_unit_words: metre, kg, gram, dozen, set, pair, litre, box, packet) that the labels of the range's price columns name
--       ("From, per kg" -> kg), else null; and answerable / hold / gst / gst_bps as items.
--    4. An amount with gst 'extra' is accepted ONLY with "+ <rate>% GST" behind it (rate = gst_bps / 100, whole or one decimal: 5, 2.5; the word GST, जीएसटी, ಜಿಎಸ್ಟಿ or
--       ಜಿಎಸ್‌ಟಿ): "Rs 90 per kg + 5% GST", "కిలోకి Rs 90 + 5% GST", "एक किलो का Rs 90 + 5% जीएसटी" (a unit before the amount, or up to 30 characters of words between the
--       amount and the addition); a range ONCE at its end ("Rs 5,000 to Rs 20,000 per kg + 18% GST", "Rs 5,000 నుంచి Rs 20,000 వరకు + 18% GST"; the range word to, -, నుంచి,
--       నుండి, से, ರಿಂದ, nunchi, se, inda). A range with the addition only behind its first amount leaves the second bare and is refused. The same amount without the addition is refused, and an addition
--       behind an amount whose gst is 'included' or 'none' is refused. A total with GST is never accepted (it is not one of the shop's amounts). app.outbox_flag_text's price
--       branch also blanks these "+ X% GST" additions (only there), so they raise no money flag; GST words anywhere else still flag (and are refused by the submit).
--    5. Asking words: फीस, fee(s), rate, ఫీజు, ರೇಟ್, ಶುಲ್ಕ, शुल्क count as asking about a price ("फीस क्या है", "ರೇಟ್ ಹೇಳಿ").
--    6. Lakshmi: the scale words లక్ష / ಲಕ್ಷ no longer match inside లక్ష్ / ಲಕ್ಷ್ (లక్ష్మి, ಲಕ್ಷ್ಮಿ) in app.reply_amounts and in the money list of app.outbox_content_flags. Hindi लाख
--       stays money; लक्ष्मी never was.
--    7. public.scheduler_price_reply_facts is unchanged: the same {items, ranges, facts} shape, plus the new keys above.
-- E. WHY a price reply waits reaches the app (planner, 28 Dec 2026: "Only one answer is missing: do your prices include GST?" with a button):
--    * public.outbox_messages.reason also takes the hold codes 'gst_not_said', 'gst_unclear', 'two_prices', 'name_silenced', 'wholesale' (the database's own words for a
--      price it does not let be told) and 'other_unit' (the customer asked for another unit or period than the saved price: "laddu kg entha?" of a laddu saved per piece) and
--      'changed' (the shop's prices changed between the reply's reading and its sending), set by the reply code (the CHECK is replaced with the old list plus these seven).
--    * public.scheduler_auto_reply_submit(enquiry, text, language, gloss, hold, hold_reason): a NEW overload (the five-argument one stays exactly as it is, so the database can be
--      released before the worker). hold_reason is NULL or one of the seven codes, anything else: invalid. It does what the five-argument one does; when the message comes back
--      needs_approval and a code is given, the waiting message's reason becomes that code (the update guard lets a waiting message's reason change), the answer says it, and
--      workspace.auto_reply_done.note holds it. The message stays needs_approval until a person decides: no automatic path releases these reasons (only 'auto_off' is released
--      by app.queued_reply_release / app.queued_hello_send, and those only for their own messages). Same security definer, search_path, grants.
-- WAY BACK (a new migration): drop the six-argument public.scheduler_auto_reply_submit; put back the reason CHECK of outbox_messages without the seven codes (after setting the
-- reason of any waiting message that has one of them back to 'uncertain'); restore app.reply_amounts, app.price_reply_sources, app.price_reply_amounts, public.scheduler_price_reply_submit and app.outbox_flag_text from
-- 20261231998864; put the two money-list words of app.outbox_content_flags back (లక్ష, ಲಕ್ಷ without the guard); drop public.price_quote_fields_set, public.prices_gst_shop,
-- app.price_unit_words and workspace.price_field_saves; drop the new columns of the three tables (their values are lost: export them first if the owner wants them kept).
set local lock_timeout = '5s';
-- A. the fields ------------------------------------------------------------------------------------------------------------------------------------------------
alter table public.catalogue_items
  add column gst_bps integer check (gst_bps between 0 and 10000),
  add column gst_included boolean,
  add column min_qty integer check (min_qty between 1 and 10000);
alter table public.sell_entries
  add column gst_bps integer check (gst_bps between 0 and 10000),
  add column gst_included boolean,
  add column min_qty integer check (min_qty between 1 and 10000);
comment on column public.catalogue_items.gst_bps is 'SAFE: the GST rate in basis points (500 = 5%); null = not said, never guessed (998869). CLEAN-EXEMPT: a number with a range CHECK';
comment on column public.catalogue_items.gst_included is 'SAFE: true = the price includes GST, false = GST is extra, null = not said (998869). CLEAN-EXEMPT: a yes/no';
comment on column public.catalogue_items.min_qty is 'SAFE: the smallest quantity sold at this price; null = not said (998869). CLEAN-EXEMPT: a number with a range CHECK';
comment on column public.sell_entries.gst_bps is 'SAFE: the GST rate in basis points (500 = 5%); null = not said, never guessed (998869). CLEAN-EXEMPT: a number with a range CHECK';
comment on column public.sell_entries.gst_included is 'SAFE: true = the price includes GST, false = GST is extra, null = not said (998869). CLEAN-EXEMPT: a yes/no';
comment on column public.sell_entries.min_qty is 'SAFE: the smallest quantity sold at this price; null = not said (998869). CLEAN-EXEMPT: a number with a range CHECK';
alter table public.sell_lists
  add column gst_bps integer check (gst_bps between 0 and 10000),
  add column gst_included boolean;
comment on column public.sell_lists.gst_bps is 'SAFE: the GST rate in basis points of every price in this list (500 = 5%); null = not said, never guessed (998869). CLEAN-EXEMPT: a number with a range CHECK';
comment on column public.sell_lists.gst_included is 'SAFE: true = the list''s prices include GST, false = GST is extra, null = not said (998869). CLEAN-EXEMPT: a yes/no';

create table workspace.price_field_saves (
  tenant_id      uuid not null references public.tenants (id) on delete restrict,
  request_id     uuid not null,
  request_sha256 text not null check (request_sha256 ~ '^[0-9a-f]{64}$'),
  result         jsonb not null,
  created_by     uuid not null,
  created_at     timestamptz not null default now(),
  primary key (tenant_id, request_id)
);
comment on table workspace.price_field_saves is 'SAFE: one row per completed save of GST / GST included / minimum quantity (998869), so a retry with the same request_id answers the same result. Written only by public.price_quote_fields_set.';
comment on column workspace.price_field_saves.request_sha256 is 'SAFE: the hash of the rows asked for. CLEAN-EXEMPT: strict hex pattern CHECK';
comment on column workspace.price_field_saves.result is 'SAFE: the per-row results (kind, id, result, reason, the three values). CLEAN-EXEMPT: machine-made JSON';
alter table workspace.price_field_saves enable row level security;
alter table workspace.price_field_saves force row level security;
revoke all on workspace.price_field_saves from public, anon, authenticated, service_role;

create function public.price_quote_fields_set(p_tenant_id uuid, p_request_id uuid, p_items jsonb) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid    uuid := auth.uid();
  v_sha    text;
  v_old    workspace.price_field_saves;
  r        jsonb;
  v_kind   text;
  v_id     uuid;
  v_bps    integer;
  v_inc    boolean;
  v_min    integer;
  c_bps    integer;
  c_inc    boolean;
  c_min    integer;
  v_style  text;
  v_res    text;
  v_why    text;
  v_seen   text[] := '{}';
  v_rows   jsonb := '[]'::jsonb;
  v_bad    boolean := false;
  v_out    jsonb;
begin
  if v_uid is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform app.catalogue_error('deny');
  end if;
  perform app.require_aal2();
  if p_request_id is null or p_items is null or jsonb_typeof(p_items) <> 'array' or jsonb_array_length(p_items) not between 1 and 100 then
    perform app.catalogue_error('invalid');
  end if;
  v_sha := encode(extensions.digest(p_items::text, 'sha256'), 'hex');
  perform pg_advisory_xact_lock(hashtextextended('prices:' || p_tenant_id::text, 0));   -- the lock of public.prices_set: one save of a shop at a time
  select * into v_old from workspace.price_field_saves s where s.tenant_id = p_tenant_id and s.request_id = p_request_id;
  if found then
    if v_old.request_sha256 <> v_sha then
      perform app.catalogue_error('invalid');   -- the same request id with other rows
    end if;
    return v_old.result || jsonb_build_object('replayed', true);
  end if;

  -- 1. check every row (nothing is written yet)
  for r in select * from jsonb_array_elements(p_items) loop
    if jsonb_typeof(r) <> 'object' or coalesce(r ->> 'kind', '') not in ('catalogue', 'entry', 'list') or coalesce(r ->> 'id', '') !~ '^[0-9a-fA-F-]{36}$'
       or not (r ? 'gst_bps' or r ? 'gst_included' or (r ? 'min_qty' and r ->> 'kind' <> 'list'))   -- at least one field; a left-out key keeps the saved value
       or coalesce(jsonb_typeof(r -> 'gst_bps'), 'null') not in ('number', 'null') or coalesce(jsonb_typeof(r -> 'gst_included'), 'null') not in ('boolean', 'null')
       or coalesce(jsonb_typeof(r -> 'min_qty'), 'null') not in ('number', 'null') then
      perform app.catalogue_error('invalid');
    end if;
    v_kind := r ->> 'kind'; v_id := (r ->> 'id')::uuid; v_res := null; v_why := null; v_style := null; c_bps := null; c_inc := null; c_min := null;
    v_inc := (r ->> 'gst_included')::boolean;
    v_bps := null; v_min := null;
    if jsonb_typeof(r -> 'gst_bps') = 'number' then
      if (r ->> 'gst_bps')::numeric <> trunc((r ->> 'gst_bps')::numeric) or (r ->> 'gst_bps')::numeric not between 0 and 10000 then
        v_why := 'invalid_rate';
      else
        v_bps := (r ->> 'gst_bps')::numeric::integer;
      end if;
    end if;
    if jsonb_typeof(r -> 'min_qty') = 'number' then
      if v_kind = 'list' then
        v_why := coalesce(v_why, 'not_for_a_list');   -- one GST answer per list; a minimum quantity belongs to an item
      elsif (r ->> 'min_qty')::numeric <> trunc((r ->> 'min_qty')::numeric) or (r ->> 'min_qty')::numeric not between 1 and 10000 then
        v_why := coalesce(v_why, 'invalid_min_qty');
      else
        v_min := (r ->> 'min_qty')::numeric::integer;
      end if;
    end if;
    if v_why is null and (v_kind || ':' || v_id::text) = any (v_seen) then
      v_why := 'duplicate';   -- the same row twice in one save: which one would win is not clear
    end if;
    v_seen := v_seen || (v_kind || ':' || v_id::text);
    if v_why is null and v_kind = 'catalogue' then
      select i.gst_bps, i.gst_included, i.min_qty into c_bps, c_inc, c_min from public.catalogue_items i where i.tenant_id = p_tenant_id and i.id = v_id;
      if not found then
        v_why := 'not_found';
      end if;
    elsif v_why is null and v_kind = 'entry' then
      select e.style, e.gst_bps, e.gst_included, e.min_qty into v_style, c_bps, c_inc, c_min
        from public.sell_entries e where e.tenant_id = p_tenant_id and e.id = v_id and e.removed_at is null;
      if not found then
        v_why := case when exists (select 1 from public.sell_entries e where e.tenant_id = p_tenant_id and e.id = v_id) then 'removed' else 'not_found' end;
      elsif v_style = 'pricelist' then
        v_why := 'not_a_price_row';   -- a price-list entry's rates by quantity are a quote's
      end if;
    elsif v_why is null then
      select l.gst_bps, l.gst_included into c_bps, c_inc from public.sell_lists l where l.tenant_id = p_tenant_id and l.id = v_id and l.removed_at is null;
      if not found then
        v_why := case when exists (select 1 from public.sell_lists l where l.tenant_id = p_tenant_id and l.id = v_id) then 'removed' else 'not_found' end;
      end if;
    end if;
    if v_why is null then   -- a left-out key: the saved value stays (an explicit null clears)
      v_bps := case when r ? 'gst_bps' then v_bps else c_bps end;
      v_inc := case when r ? 'gst_included' then v_inc else c_inc end;
      v_min := case when r ? 'min_qty' then v_min else c_min end;
    end if;
    if v_why is not null then
      v_bad := true; v_res := 'refused';
    else
      v_res := case when c_bps is not distinct from v_bps and c_inc is not distinct from v_inc and c_min is not distinct from v_min then 'unchanged' else 'saved' end;
    end if;
    v_rows := v_rows || jsonb_build_array(jsonb_strip_nulls(jsonb_build_object('kind', v_kind, 'id', v_id, 'result', v_res, 'reason', v_why))
                                          || jsonb_build_object('gst_bps', to_jsonb(v_bps), 'gst_included', to_jsonb(v_inc))
                                          || case when v_kind = 'list' then '{}'::jsonb else jsonb_build_object('min_qty', to_jsonb(v_min)) end);
  end loop;
  if v_bad then
    return jsonb_build_object('request_id', p_request_id, 'replayed', false, 'ok', false,
                              'items', (select jsonb_agg(case when x ->> 'result' = 'refused' then x else x - 'result' || jsonb_build_object('result', 'not_saved') end) from jsonb_array_elements(v_rows) x));
  end if;

  -- 2. write (only these fields)
  for r in select * from jsonb_array_elements(v_rows) loop
    continue when r ->> 'result' <> 'saved';
    v_id := (r ->> 'id')::uuid; v_bps := (r ->> 'gst_bps')::integer; v_inc := (r ->> 'gst_included')::boolean; v_min := (r ->> 'min_qty')::integer;
    if r ->> 'kind' = 'catalogue' then
      update public.catalogue_items i set gst_bps = v_bps, gst_included = v_inc, min_qty = v_min, updated_by = v_uid, updated_at = now()
       where i.tenant_id = p_tenant_id and i.id = v_id;
    elsif r ->> 'kind' = 'entry' then
      update public.sell_entries e set gst_bps = v_bps, gst_included = v_inc, min_qty = v_min, updated_by = v_uid, updated_at = now()
       where e.tenant_id = p_tenant_id and e.id = v_id and e.style <> 'pricelist';
    else
      update public.sell_lists l set gst_bps = v_bps, gst_included = v_inc, updated_by = v_uid, updated_at = now()
       where l.tenant_id = p_tenant_id and l.id = v_id and l.removed_at is null;
    end if;
  end loop;
  v_out := jsonb_build_object('request_id', p_request_id, 'replayed', false, 'ok', true, 'items', v_rows);
  insert into workspace.price_field_saves (tenant_id, request_id, request_sha256, result, created_by) values (p_tenant_id, p_request_id, v_sha, v_out, v_uid);
  return v_out;
end;
$$;
revoke all on function public.price_quote_fields_set(uuid, uuid, jsonb) from public, anon;
grant execute on function public.price_quote_fields_set(uuid, uuid, jsonb) to authenticated;
comment on function public.price_quote_fields_set(uuid, uuid, jsonb) is 'GST rate, GST included and minimum quantity of catalogue items and sell entries, and the GST answer of a list (998869): only those fields, all or nothing, repeatable by request_id. Owner (second factor if turned on).';

create function public.prices_gst_shop(p_tenant_id uuid, p_preview boolean, p_gst_included boolean, p_gst_bps integer, p_replace_answered boolean default false) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid uuid := auth.uid();
  v_all boolean;
  v_cat bigint;
  v_ent bigint;
  v_lists uuid[];
  v_fill uuid[];
  v_list_prices bigint;
  v_answered bigint;
  v_cat_changed bigint := 0;
  v_ent_changed bigint := 0;
  v_list_changed bigint := 0;
begin
  if v_uid is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform app.catalogue_error('deny');
  end if;
  perform app.require_aal2();
  if p_preview is null or p_gst_bps not between 0 and 10000 then
    perform app.catalogue_error('invalid');
  end if;
  if p_gst_included is false and p_gst_bps is null then
    return jsonb_build_object('ok', false, 'reason', 'rate_needed', 'preview', p_preview);   -- "GST is extra" needs its rate: nothing is written
  end if;
  v_all := coalesce(p_replace_answered, false);   -- false: only the rows whose GST is unanswered; an answer the Owner gave stays
  perform pg_advisory_xact_lock(hashtextextended('prices:' || p_tenant_id::text, 0));
  -- the live lists with a live price column (lists of people never carry prices for customers)
  select coalesce(array_agg(l.id), '{}'), coalesce(array_agg(l.id) filter (where v_all or (l.gst_included is null and l.gst_bps is null)), '{}')
    into v_lists, v_fill
    from public.sell_lists l
   where l.tenant_id = p_tenant_id and l.removed_at is null and l.id <> all ((select app.sell_people_lists(p_tenant_id))::uuid[])
     and exists (select 1 from public.sell_list_columns c where c.tenant_id = l.tenant_id and c.list_id = l.id and c.removed_at is null and c.role = 'price');
  select count(*) filter (where v_all or (i.gst_included is null and i.gst_bps is null)), count(*) filter (where i.gst_included is not null or i.gst_bps is not null)
    into v_cat, v_answered from public.catalogue_items i where i.tenant_id = p_tenant_id;
  select count(*) filter (where v_all or (e.gst_included is null and e.gst_bps is null)), v_answered + count(*) filter (where e.gst_included is not null or e.gst_bps is not null)
    into v_ent, v_answered from public.sell_entries e where e.tenant_id = p_tenant_id and e.removed_at is null and e.style <> 'pricelist';
  v_answered := v_answered + (select count(*) from public.sell_lists l where l.id = any (v_lists) and (l.gst_included is not null or l.gst_bps is not null));
  select count(*) into v_list_prices
    from public.sell_list_rows r
   where r.tenant_id = p_tenant_id and r.list_id = any (v_fill) and r.removed_at is null and r.active
     and exists (select 1 from public.sell_list_columns c where c.tenant_id = r.tenant_id and c.list_id = r.list_id and c.removed_at is null and c.role = 'price' and (r.cells ->> c.key) ~ '^[0-9]+$');
  if not p_preview then
    -- only the two GST fields: a minimum quantity (a wholesale price) is never touched by the shop's question
    update public.catalogue_items i set gst_bps = p_gst_bps, gst_included = p_gst_included, updated_by = v_uid, updated_at = now()
     where i.tenant_id = p_tenant_id and (v_all or (i.gst_included is null and i.gst_bps is null))
       and (i.gst_bps, i.gst_included) is distinct from (p_gst_bps, p_gst_included);   -- an unchanged row is not rewritten (no empty audit rows)
    get diagnostics v_cat_changed = row_count;
    update public.sell_entries e set gst_bps = p_gst_bps, gst_included = p_gst_included, updated_by = v_uid, updated_at = now()
     where e.tenant_id = p_tenant_id and e.removed_at is null and e.style <> 'pricelist' and (v_all or (e.gst_included is null and e.gst_bps is null))
       and (e.gst_bps, e.gst_included) is distinct from (p_gst_bps, p_gst_included);
    get diagnostics v_ent_changed = row_count;
    update public.sell_lists l set gst_bps = p_gst_bps, gst_included = p_gst_included, updated_by = v_uid, updated_at = now()
     where l.tenant_id = p_tenant_id and l.id = any (v_fill)
       and (l.gst_bps, l.gst_included) is distinct from (p_gst_bps, p_gst_included);
    get diagnostics v_list_changed = row_count;
  end if;
  return jsonb_build_object('ok', true, 'preview', p_preview, 'replace_answered', v_all, 'catalogue', v_cat, 'entries', v_ent, 'lists', cardinality(v_fill),
                            'list_prices', v_list_prices, 'already_answered', v_answered)
         || case when p_preview then '{}'::jsonb
                 else jsonb_build_object('changed', jsonb_build_object('catalogue', v_cat_changed, 'entries', v_ent_changed, 'lists', v_list_changed)) end;
end;
$$;
revoke all on function public.prices_gst_shop(uuid, boolean, boolean, integer, boolean) from public, anon;
grant execute on function public.prices_gst_shop(uuid, boolean, boolean, integer, boolean) to authenticated;
comment on function public.prices_gst_shop(uuid, boolean, boolean, integer, boolean) is 'The shop''s one GST question (998869): included / extra at a rate / no GST (rate 0) for the catalogue items, non-removed non-price-list entries and lists with prices whose GST is unanswered (all of them with replace_answered); never touches min_qty; extra without a rate: rate_needed. Preview counts only, with already_answered. Owner (second factor if turned on).';

-- D. price replies ---------------------------------------------------------------------------------------------------------------------------------------------
-- D6: లక్ష / ಲಕ್ಷ never inside లక్ష్ / ಲಕ್ಷ್ (Lakshmi); the rest is 998864's body
create or replace function app.reply_amounts(p_text text) returns bigint[]
language plpgsql
immutable
set search_path = ''
as $$
declare
  t   text := translate(coalesce(p_text, ''), '०१२३४५६७८९౦౧౨౩౪౫౬౭౮౯೦೧೨೩೪೫೬೭೮೯௦௧௨௩௪௫௬௭௮௯൦൧൨൩൪൫൬൭൮൯', '01234567890123456789012345678901234567890123456789');
  m   text[];
  n   text;
  out bigint[] := '{}';
begin
  if t ~* '[0-9]\s*(lakh|lakhs|lac|crore|cr\M|k\M)' or t ~* '(లక్ష(?!్)|కోటి|लाख|करोड़|ಲಕ್ಷ(?!್)|ಕೋಟಿ|லட்சம்|கோடி|ലക്ഷം|കോടി|कोटी)' then
    return null;
  end if;
  for m in select regexp_matches(t, '([0-9][0-9,]*)(\.[0-9]+)?', 'g') loop
    n := replace(m[1], ',', '');
    if n !~ '^[0-9]{1,12}$' then
      return null;
    end if;
    if n::bigint < 100 then
      continue;   -- an hour, a day, a count: not an amount
    end if;
    if m[2] is not null and m[2] !~ '^\.0+$' then
      return null;   -- a decimal amount: never stated by itself
    end if;
    out := out || n::bigint;
  end loop;
  -- an amount under Rs 100 counts when it carries a currency sign or word ("tea Rs 20"), so a wrong small amount is refused as well
  for m in select regexp_matches(t, '(?:₹|\mrs\M\.?|\minr\M|రూ\.?|रु\.?|रू\.?|ರೂ\.?|ரூ\.?|രൂ\.?)\s*([0-9][0-9,]*)(\.[0-9]+)?', 'gi')
           union all
           select regexp_matches(t, '([0-9][0-9,]*)(\.[0-9]+)?\s*(?:/-|₹|\mrs\M|\mrupees?\M|\mrupaye\M|రూపాయ|रुपय|रुपए|रुपये|ರೂಪಾಯಿ|ரூபாய்|രൂപ)', 'gi') loop
    n := replace(m[1], ',', '');
    if n !~ '^[0-9]{1,12}$' then
      return null;
    end if;
    if n::bigint >= 100 then
      continue;   -- counted above
    end if;
    if m[2] is not null and m[2] !~ '^\.0+$' then
      return null;
    end if;
    if n::bigint > 0 then
      out := out || n::bigint;
    end if;
  end loop;
  return out;
end;
$$;
revoke all on function app.reply_amounts(text) from public, anon, authenticated, service_role;

-- D3: the unit words a reply may name (the list of scheduler_price_reply_submit since 998864), normalised: "Price per metre" -> {metre}
create function app.price_unit_words(p_text text) returns text[]
language sql
immutable
set search_path = ''
as $$
  select coalesce(array_agg(distinct case u[1] when 'meter' then 'metre' when 'meters' then 'metre' when 'metres' then 'metre' when 'mtr' then 'metre' when 'kgs' then 'kg' when 'kilo' then 'kg'
                                               when 'dozens' then 'dozen' when 'sets' then 'set' when 'pairs' then 'pair' when 'grams' then 'gram' when 'litres' then 'litre' else u[1] end), '{}')
    from regexp_matches(lower(coalesce(p_text, '')), '\m(metre|metres|meter|meters|mtr|kg|kgs|kilo|gram|grams|dozen|dozens|set|sets|pair|pairs|litre|litres|box|packet)\M', 'g') u
$$;
revoke all on function app.price_unit_words(text) from public, anon, authenticated, service_role;

-- D1-D3: GST per item and range, the hold reasons, the name rule, ranges with unit
create or replace function app.price_reply_sources(p_tenant uuid) returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  with x0 as (
    select e ->> 'name' as name, e ->> 'unit' as unit, (e ->> 'paise')::bigint as paise, e ->> 'label' as label, e ->> 'period' as period, (e ->> 'tax_bps')::integer as tax_bps,
           coalesce((e ->> 'moq')::integer, 1) as moq
      from jsonb_array_elements(app.phone_exact_prices(p_tenant, 1000)) e
     where not coalesce((e ->> 'tier')::boolean, false) and (e ->> 'paise')::bigint % 100 = 0
  ), x1 as (
    -- the GST answer of the row: phone_exact_prices carries no row id, so the row is matched back. Every item of that name and amount counts, also one the assistant may
    -- not tell: one more row can only hold the reply, never let it through (and the way-back test of 998810, 470 G4, wants no other function to read that column).
    select x0.*, m.n, m.variants, m.gst_included, m.gst_bps, m.min_qty
      from x0
      cross join lateral (
        select count(*) as n, count(distinct coalesce(s.inc::text, '-') || '|' || coalesce(s.bps::text, '-')) as variants,
               (array_agg(s.inc))[1] as gst_included, (array_agg(s.bps))[1] as gst_bps, max(s.mq) as min_qty
          from (-- a catalogue item (tax_bps null, no label): exact name, amount and unit
                select c.gst_included as inc, c.gst_bps as bps, c.min_qty as mq
                  from public.catalogue_items c
                 where x0.tax_bps is null and x0.label is null
                   and c.tenant_id = p_tenant and c.name = x0.name and c.price_paise = x0.paise and coalesce(c.sell_unit::text, 'piece') = x0.unit
                union all
                -- an entry: exact name, amount and the unit word of its style
                select e.gst_included, e.gst_bps, e.min_qty
                  from public.sell_entries e
                 where x0.tax_bps is null and x0.label is null
                   and e.tenant_id = p_tenant and e.removed_at is null and e.style in ('services', 'courses', 'properties') and e.name = x0.name
                   and (case e.style when 'courses' then e.data ->> 'fee_paise' else e.data ->> 'price_paise' end) = x0.paise::text
                   and (case e.style when 'services' then 'service' when 'courses' then 'course' else 'listing' end) = x0.unit
                union all
                -- a list price (label set): its list's one answer; exact name (with its category), amount, column label and period
                select l.gst_included, l.gst_bps, null::integer
                  from public.sell_list_rows r
                  join public.sell_lists l on l.tenant_id = r.tenant_id and l.id = r.list_id and l.removed_at is null
                  join public.sell_list_columns c on c.tenant_id = r.tenant_id and c.list_id = r.list_id and c.removed_at is null and c.role = 'price'
                                                 and c.label = x0.label and c.billing_period is not distinct from x0.period
                  left join public.sell_list_columns cat on cat.tenant_id = r.tenant_id and cat.list_id = r.list_id and cat.removed_at is null and cat.role = 'category'
                 where x0.tax_bps is null and x0.label is not null
                   and r.tenant_id = p_tenant and r.removed_at is null and r.active
                   and r.name || coalesce(' (' || (r.cells ->> cat.key) || ')', '') = x0.name and r.cells ->> c.key = x0.paise::text) s
      ) m
  ), x as (
    select x1.name, x1.unit, x1.paise / 100 as rupees, x1.label, x1.period, x1.tax_bps,
           case when x1.tax_bps is not null then case when x1.tax_bps > 0 then 'extra' else 'none' end   -- a price-list item: its tax is GST on top (0: none)
                when x1.variants > 1 then null
                when x1.gst_bps = 0 then 'none'                                -- "we do not charge GST"
                when x1.gst_included then 'included'
                when not x1.gst_included and x1.gst_bps > 0 then 'extra' end as gst,
           case when x1.tax_bps is not null then x1.tax_bps when x1.variants > 1 then null else x1.gst_bps end as gst_bps,
           case when x1.moq > 1 or coalesce(x1.min_qty, 1) > 1 then 'wholesale'   -- a minimum order above 1: a wholesale price, never stated by itself
                when x1.tax_bps is not null then null
                when x1.variants > 1 then 'gst_unclear'                        -- matching rows answered GST differently
                when x1.gst_bps = 0 or x1.gst_included or (not x1.gst_included and x1.gst_bps > 0) then null
                when x1.gst_included is null and x1.gst_bps is null then 'gst_not_said'
                else 'gst_unclear' end as own,                                 -- a rate without "included", or "extra" without a rate
           lower(btrim(x1.name)) || '|' || coalesce(x1.label, '') || '|' || coalesce(x1.period, '') as k,
           lower(btrim(x1.name)) as nk
      from x1
  ), twice as (
    select k from x where own is distinct from 'wholesale' group by k having count(distinct rupees) > 1   -- the same thing with two different amounts: held, not told
  ), rg0 as (
    select v.ord, v.v ->> 'name' as name, (v.v ->> 'from_paise')::bigint / 100 as from_rupees,
           case when (v.v ->> 'up_to_paise') ~ '^[0-9]+$' and (v.v ->> 'up_to_paise')::bigint % 100 = 0 then (v.v ->> 'up_to_paise')::bigint / 100 end as up_to_rupees,
           m.unit, m.n, m.variants, m.gst_included, m.gst_bps
      from jsonb_array_elements(app.phone_price_ranges(p_tenant, 200)) with ordinality v(v, ord)
      cross join lateral (
        -- the range's row(s), matched back by name (with its category) and from-amount: the list's one GST answer and the unit its price columns name
        select count(distinct r.id) as n,
               count(distinct coalesce(l.gst_included::text, '-') || '|' || coalesce(l.gst_bps::text, '-')) as variants,
               (array_agg(l.gst_included))[1] as gst_included, (array_agg(l.gst_bps))[1] as gst_bps,
               (select case when count(distinct w) = 1 then min(w) end
                  from public.sell_list_columns c2, unnest(app.price_unit_words(c2.label)) w
                 where c2.tenant_id = p_tenant and c2.list_id = any (array_agg(r.list_id)) and c2.removed_at is null and c2.role = 'price' and c2.billing_period in ('from', 'up_to')) as unit
          from public.sell_list_rows r
          join public.sell_lists l on l.tenant_id = r.tenant_id and l.id = r.list_id and l.removed_at is null
          left join public.sell_list_columns cat on cat.tenant_id = r.tenant_id and cat.list_id = r.list_id and cat.removed_at is null and cat.role = 'category'
         where r.tenant_id = p_tenant and r.removed_at is null and r.active
           and r.name || coalesce(' (' || (r.cells ->> cat.key) || ')', '') = v.v ->> 'name'
           and exists (select 1 from public.sell_list_columns f where f.tenant_id = r.tenant_id and f.list_id = r.list_id and f.removed_at is null and f.role = 'price'
                          and f.billing_period = 'from' and r.cells ->> f.key = v.v ->> 'from_paise')
      ) m
     where (v.v ->> 'from_paise') ~ '^[0-9]+$' and (v.v ->> 'from_paise')::bigint % 100 = 0
  ), rg as (
    -- a range follows the same three answers as an item; one with nothing said is held like an item with nothing said (gst_not_said)
    select rg0.*,
           case when rg0.variants > 1 then null when rg0.gst_bps = 0 then 'none' when rg0.gst_included then 'included'
                when not rg0.gst_included and rg0.gst_bps > 0 then 'extra' end as gst,
           case when rg0.variants > 1 then null else rg0.gst_bps end as gst_bps_out,
           case when rg0.variants > 1 then 'gst_unclear'
                when rg0.gst_bps = 0 or rg0.gst_included or (not rg0.gst_included and rg0.gst_bps > 0) then null
                when rg0.gst_included is null and rg0.gst_bps is null then 'gst_not_said'
                else 'gst_unclear' end as own,
           lower(btrim(rg0.name)) as nk
      from rg0
  ), own_all as (
    select nk, case when k in (select k from twice) and own is distinct from 'wholesale' then 'two_prices' else own end as own from x
    union all
    select nk, own from rg
  ), hard as (
    select distinct nk from own_all where own in ('two_prices', 'gst_unclear')      -- one row of a name is unsure: no row and no range of that name is told
  ), soft as (
    select distinct nk from own_all where own = 'gst_not_said'                      -- one row of a name waits for the GST answer: so do the others
  ), xh as (
    select x.*, case when x.own = 'wholesale' then 'wholesale'
                     when x.k in (select k from twice) then 'two_prices'
                     when x.own = 'gst_unclear' then 'gst_unclear'
                     when x.nk in (select nk from hard) then 'name_silenced'
                     when x.own = 'gst_not_said' or x.nk in (select nk from soft) then 'gst_not_said' end as hold
      from x
  ), rh as (
    select rg.*, case when rg.own = 'gst_unclear' then 'gst_unclear'
                      when rg.nk in (select nk from hard) then 'name_silenced'
                      when rg.own = 'gst_not_said' or rg.nk in (select nk from soft) then 'gst_not_said' end as hold
      from rg
  )
  select jsonb_build_object(
    'items', coalesce((
      select jsonb_agg(jsonb_build_object('name', xh.name, 'unit', xh.unit, 'rupees', xh.rupees, 'label', xh.label, 'period', xh.period, 'tax_bps', xh.tax_bps,
                                          'gst', xh.gst, 'gst_bps', xh.gst_bps,
                                          'two_prices', xh.k in (select k from twice),
                                          'answerable', xh.hold is null, 'hold', xh.hold))
        from xh), '[]'::jsonb),
    'ranges', coalesce((
      select jsonb_agg(jsonb_build_object('name', rh.name, 'from_rupees', rh.from_rupees, 'up_to_rupees', rh.up_to_rupees, 'unit', rh.unit,
                                          'gst', rh.gst, 'gst_bps', rh.gst_bps_out, 'answerable', rh.hold is null, 'hold', rh.hold) order by rh.ord)
        from rh), '[]'::jsonb),
    'facts', '[]'::jsonb)   -- the owner's line PRICE-REPLIES names three sources (price list, items, what we sell): price facts are not one of them yet
$$;
revoke all on function app.price_reply_sources(uuid) from public, anon, authenticated, service_role;

-- the amounts a reply may state AS THEY STAND (without "+ X% GST"): answerable items without GST on top, and the bounds of answerable ranges
create or replace function app.price_reply_amounts(p_tenant uuid) returns bigint[]
language sql
stable
security definer
set search_path = ''
as $$
  -- exactly the amounts of app.price_reply_sources, so the reply's prompt and this check never differ
  with s as (select app.price_reply_sources(p_tenant) as j)
  select coalesce(array_agg(distinct a), '{}')
    from (
      select (i ->> 'rupees')::bigint as a from s, jsonb_array_elements(s.j -> 'items') i where (i ->> 'answerable')::boolean and (i ->> 'gst') is distinct from 'extra'
      union all
      select (r ->> k)::bigint from s, jsonb_array_elements(s.j -> 'ranges') r, unnest(array['from_rupees', 'up_to_rupees']) k
       where r ->> k is not null and (r ->> 'answerable')::boolean and (r ->> 'gst') is distinct from 'extra'
    ) x
   where a is not null and a > 0
$$;
revoke all on function app.price_reply_amounts(uuid) from public, anon, authenticated, service_role;

create or replace function public.scheduler_price_reply_submit(p_enquiry_id uuid, p_text text, p_language text, p_gloss_en text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  -- D4: an amount, or a range, with "+ <rate>% GST" ONCE at its end. The words between the (last) amount and the addition (a unit, the word that ends a range: "per kg",
  -- "వరకు", "तक", "ವರೆಗೆ") stay in the text for every other check; they hold no digit, plus, percent sign, comma, colon or semicolon, and at most 30 characters.
  c_amt    constant text := '([0-9](?:[0-9,]*[0-9])?)(\.[0-9]+)?(?:\s*/-)?';
  c_tail   constant text := '([^0-9+%,:;\n]{0,30})';
  c_add    constant text := '\+\s*([0-9]{1,3}(?:\.[0-9])?)\s*%\s*(?:gst\M|जीएसटी|ಜಿಎಸ್ಟಿ|ಜಿಎಸ್' || chr(8204) || 'ಟಿ)';
  c_to     constant text := '(\s*(?:(?:to|nunchi|se|inda)\M|-|–|నుంచి|నుండి|से|ರಿಂದ)\s*(?:rs\.?|₹)?\s*)';
  -- a range: 1 the first amount, 2 its decimals, 3 the range word, 4 the second amount, 5 its decimals, 6 the words behind it, 7 the rate
  c_range  constant text := c_amt || c_to || c_amt || c_tail || c_add;
  -- one amount (also "from Rs 4,000 + 18% GST", "Rs 4,000 నుంచి + 18% GST"): 1 the amount, 2 its decimals, 3 the words behind it, 4 the rate
  c_plus   constant text := c_amt || c_tail || c_add;
  v_tenant uuid;
  v_body   text;
  v_src    jsonb;
  v_t      text;
  v_bare   text;
  m        text[];
  v_n      text;
  v_plus   text[] := '{}';   -- 'amount:bps' of every amount said with GST on top
  v_plus_a bigint[] := '{}';
  v_got    bigint[];
  v_unit   text;
  v_out    jsonb;
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_enquiry_id is null or p_text is null then
    perform app.scheduler_error('invalid');
  end if;
  select e.tenant_id, e.body into v_tenant, v_body from public.enquiries e where e.id = p_enquiry_id and e.channel = 'whatsapp';
  if not found then
    return jsonb_build_object('outcome', 'not_pending');
  end if;
  if not 'money' = any (app.outbox_content_flags(v_body))
     and v_body !~* ('(\mhow much\M|\mkitna\M|\mkitne\M|\mkitni\M|\mentha\M|\menta\M|\myenta\M|\meshtu\M|\mkeemat\M|\mkimat\M|\mkeemath\M|\mdaam\M|\mdam kya\M|ఎంత|ఎంతా|कितन|ಎಷ್ಟು|ಎಷ್ಟಕ್ಕೆ|ಎಷ್ಟ|எவ்வளவு|എത്ര'
                     || '|फीस|\mfees?\M|\mrate\M|ఫీజు|ರೇಟ್|ಶುಲ್ಕ|शुल्क)') then   -- 998869: fee / rate words of hi, te, kn ("फीस क्या है", "ರೇಟ್ ಹೇಳಿ")
    perform app.scheduler_error('invalid');   -- nobody asked about a price: never by itself
  end if;
  v_src := app.price_reply_sources(v_tenant);
  v_t := translate(p_text, '०१२३४५६७८९౦౧౨౩౪౫౬౭౮౯೦೧೨೩೪೫೬೭೮೯௦௧௨௩௪௫௬௭௮௯൦൧൨൩൪൫൬൭൮൯', '01234567890123456789012345678901234567890123456789');
  -- D4: every amount said with "+ X% GST" (the amounts and the rate all read exactly): first the ranges (both amounts carry the one addition), then single amounts; the text
  -- keeps the words between them (range word, unit) for every other check. An addition behind only the first amount of a range leaves the second bare: refused below.
  for m in select regexp_matches(v_t, c_range, 'gi') loop
    foreach v_n in array array[m[1] || coalesce(m[2], ''), m[4] || coalesce(m[5], '')] loop
      v_n := replace(v_n, ',', '');
      if v_n !~ '^[0-9]{1,12}(\.0+)?$' or v_n::numeric = 0 then
        perform app.scheduler_error('invalid');
      end if;
      v_plus := v_plus || (trunc(v_n::numeric)::bigint::text || ':' || round(m[7]::numeric * 100)::integer::text);
      v_plus_a := v_plus_a || trunc(v_n::numeric)::bigint;
    end loop;
  end loop;
  v_bare := regexp_replace(v_t, c_range, ' \3 \6 ', 'gi');
  for m in select regexp_matches(v_bare, c_plus, 'gi') loop
    v_n := replace(m[1], ',', '');
    if v_n !~ '^[0-9]{1,12}$' or v_n::bigint = 0 or (m[2] is not null and m[2] !~ '^\.0+$') then
      perform app.scheduler_error('invalid');
    end if;
    v_plus := v_plus || (v_n::bigint::text || ':' || round(m[4]::numeric * 100)::integer::text);
    v_plus_a := v_plus_a || v_n::bigint;
  end loop;
  v_bare := regexp_replace(v_bare, c_plus, ' \3 ', 'gi');
  if v_bare ~* ('(%|\m(percent|percentage|discount|discounts|off|offer|offers|sale|deal|total|totals|altogether|wholesale|bulk|negotiable|negotiate|bargain|best price|lowest|last price|final price|special price|gst|tax|taxes|advance|emi)\M'
                || '|తగ్గింపు|డిస్కౌంట్|మొత్తం|హోల్‌సేల్|హోల్ సేల్|టోకు|छूट|डिस्काउंट|कुल|थोक|होलसेल|ರಿಯಾಯಿತಿ|ಡಿಸ್ಕೌಂಟ್|ಒಟ್ಟು|ಸಗಟು|தள்ளுபடி|மொத்தம்|മൊത്തം|കിഴിവ്|सवलत|एकूण|घाऊक'
                || '|जीएसटी|ಜಿಎಸ್ಟಿ|ಜಿಎಸ್' || chr(8204) || 'ಟಿ|జీఎస్టీ)') then
    perform app.scheduler_error('invalid');   -- a discount, a total, a wholesale or a negotiated price, or GST anywhere but behind an amount, waits for a person
  end if;
  v_got := app.reply_amounts(v_bare);
  if v_got is null or cardinality(v_got) + cardinality(v_plus) not between 1 and 6 or not (v_got <@ app.price_reply_amounts(v_tenant)) then
    perform app.scheduler_error('invalid');   -- only amounts the shop wrote itself, exactly (an amount with GST on top never stands alone)
  end if;
  if cardinality(v_plus) > 0 and not (v_plus <@ (
       select coalesce(array_agg(a), '{}') from (
         select (i ->> 'rupees') || ':' || (i ->> 'gst_bps') as a from jsonb_array_elements(v_src -> 'items') i where (i ->> 'answerable')::boolean and i ->> 'gst' = 'extra'
         union all
         select (r ->> k) || ':' || (r ->> 'gst_bps') from jsonb_array_elements(v_src -> 'ranges') r, unnest(array['from_rupees', 'up_to_rupees']) k
          where r ->> k is not null and (r ->> 'answerable')::boolean and r ->> 'gst' = 'extra') z)) then
    perform app.scheduler_error('invalid');   -- "+ X% GST" only behind an amount of an item with that very rate on top
  end if;
  -- a unit in the reply (per metre, a kg, a dozen, a set ...) only when it is the unit or label of an item (or the unit of a range) of the shop with one of these very amounts
  for v_unit in select unnest(app.price_unit_words(p_text)) loop
    if not exists (select 1 from jsonb_array_elements(v_src -> 'items') i
                    where (i ->> 'answerable')::boolean and (i ->> 'rupees')::bigint = any (v_got || v_plus_a)
                      and replace(replace(lower(coalesce(i ->> 'unit', '') || ' ' || coalesce(i ->> 'label', '')), 'meter', 'metre'), 'kilo', 'kg') like '%' || v_unit || '%')
       and not exists (select 1 from jsonb_array_elements(v_src -> 'ranges') r
                        where (r ->> 'answerable')::boolean and r ->> 'unit' = v_unit
                          and ((r ->> 'from_rupees')::bigint = any (v_got || v_plus_a) or (r ->> 'up_to_rupees')::bigint = any (v_got || v_plus_a))) then
      perform app.scheduler_error('invalid');   -- a unit the shop did not write for that amount
    end if;
  end loop;
  perform set_config('app.price_reply_tenant', v_tenant::text, true);
  v_out := public.scheduler_auto_reply_submit(p_enquiry_id, p_text, p_language, p_gloss_en, false);
  perform set_config('app.price_reply_tenant', '', true);
  return v_out;
end;
$$;
revoke all on function public.scheduler_price_reply_submit(uuid, text, text, text) from public, anon;
grant execute on function public.scheduler_price_reply_submit(uuid, text, text, text) to authenticated;
comment on function public.scheduler_price_reply_submit(uuid, text, text, text) is 'The scheduler only: an automatic reply that states prices the customer asked for, every amount one the shop wrote itself, GST on top only as "+ X% GST" behind the amount (998864, 998869). Anything else: invalid, and the reply code submits it the normal way, held for a person.';

-- D4: the price branch also blanks "+ X% GST" behind an amount (before the digits go); the rest is 998864's body
create or replace function app.outbox_flag_text(p_tenant uuid, p_body text) returns text
language plpgsql
stable
set search_path = ''
as $function$
declare
  v text := p_body;
  x text;
begin
  if p_body is null or p_tenant is null then
    return p_body;
  end if;
  if coalesce(current_setting('app.price_reply_tenant', true), '') = p_tenant::text then   -- 998864: the shop's own prices, checked in scheduler_price_reply_submit
    v := translate(v, '०१२३४५६७८९౦౧౨౩౪౫౬౭౮౯೦೧೨೩೪೫೬೭೮೯௦௧௨௩௪௫௬௭௮௯൦൧൨൩൪൫൬൭൮൯', '01234567890123456789012345678901234567890123456789');
    v := regexp_replace(v, '\+\s*[0-9]{1,3}(\.[0-9])?\s*%\s*(gst\M|जीएसटी|ಜಿಎಸ್ಟಿ|ಜಿಎಸ್' || chr(8204) || 'ಟಿ)', ' ', 'gi');   -- 998869: "+ 5% GST", checked by the submit
    v := regexp_replace(v, '[0-9][0-9,]*(\.0+)?', ' ', 'g');
    v := regexp_replace(v, '(₹|/-|\mrs\M\.?|\minr\M|\mrupees?\M|\mrupaye\M|\mrupaiyan?\M|\mrupayee\M|\mmrp\M|\m(price|prices|pricing|priced|rate|rates|cost|costs|costing|fee|fees|charge|charges)\M'
                        || '|రూపాయ[^\s]*|రూ\.|ధర[^\s]*|రేటు|రేట్|ఖరీదు|रुपय[^\s]*|रुपए|रूपय[^\s]*|रू\.|कीमत|दाम|भाव|रेट|ರೂಪಾಯಿ[^\s]*|ರೂ\.|ಬೆಲೆ[^\s]*|ದರ[^\s]*'
                        || '|ரூபாய்[^\s]*|ரூ\.|விலை[^\s]*|രൂപ[^\s]*|രൂ\.|വില[^\s]*|നിരക്ക്|किंमत|रुपये|रुपया|शुल्क|फीस|ಶುಲ್ಕ|ಫೀಸ್|ఫీజు|రుసుము|கட்டணம்|ഫീസ്)', ' ', 'gi');
    return v;
  end if;
  if coalesce(current_setting('app.location_reply_tenant', true), '') <> p_tenant::text then
    return p_body;
  end if;
  for x in
    select btrim(v_part) from workspace.profiles p, unnest(array[p.maps_url, p.address_line, p.area, p.town, p.pincode]) v_part
     where p.tenant_id = p_tenant and v_part is not null and char_length(btrim(v_part)) >= 2
     order by char_length(btrim(v_part)) desc
  loop
    v := replace(v, x, ' ');
  end loop;
  return v;
end;
$function$;
revoke all on function app.outbox_flag_text(uuid, text) from public, anon, authenticated, service_role;

-- D6: the live money list of app.outbox_content_flags, patched (each old text must stand exactly once)
do $do$
declare
  r record;
  v_def text;
begin
  for r in select * from (values
    ($a$|లక్ష|కోటి'$a$, $b$|లక్ష(?!్)|కోటి'$b$),
    ($a$|ಲಕ್ಷ|ಕೋಟಿ'$a$, $b$|ಲಕ್ಷ(?!್)|ಕೋಟಿ'$b$)
  ) as t(v_old, v_new)
  loop
    v_def := pg_get_functiondef('app.outbox_content_flags(text)'::regprocedure);
    if (char_length(v_def) - char_length(replace(v_def, r.v_old, ''))) / char_length(r.v_old) <> 1 then
      raise exception 'app.outbox_content_flags does not read as this migration expects';
    end if;
    execute replace(v_def, r.v_old, r.v_new);
  end loop;
end;
$do$;

-- E. the hold reason of a price reply, on the waiting message --------------------------------------------------------------------------------------------------------
alter table public.outbox_messages drop constraint outbox_messages_reason_check;
alter table public.outbox_messages add constraint outbox_messages_reason_check check (reason = any (array[
  'auto_allowed', 'quiet_hours', 'owner_approved', 'money', 'commitment', 'complaint', 'model_flagged', 'uncertain', 'category_other', 'no_inbound_window', 'auto_off', 'switch_off',
  'no_contact', 'no_phone', 'stopped', 'erased', 'no_opt_in', 'no_key', 'daily_limit', 'owner_rejected', 'send_failed', 'campaign_approved', 'not_confirmed', 'auto_limit',
  'gst_not_said', 'gst_unclear', 'two_prices', 'name_silenced', 'wholesale', 'other_unit', 'changed']::text[]));   -- 998869: why a price reply waits (the reply code's hold, prices.HELD)

create function public.scheduler_auto_reply_submit(p_enquiry_id uuid, p_text text, p_language text, p_gloss_en text, p_hold boolean, p_hold_reason text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_out jsonb;
  v_msg uuid;
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_hold_reason is not null and p_hold_reason not in ('gst_not_said', 'gst_unclear', 'two_prices', 'name_silenced', 'wholesale', 'other_unit', 'changed') then
    perform app.scheduler_error('invalid');   -- a closed word, never free text
  end if;
  v_out := public.scheduler_auto_reply_submit(p_enquiry_id, p_text, p_language, p_gloss_en, p_hold);
  if p_hold_reason is null or v_out ->> 'outcome' <> 'submitted' or v_out -> 'message' ->> 'status' <> 'needs_approval' then
    return v_out;
  end if;
  v_msg := md5('auto-reply:' || p_enquiry_id::text)::uuid;   -- the message id of the five-argument submit
  update public.outbox_messages set reason = p_hold_reason where id = v_msg and status = 'needs_approval';
  update workspace.auto_reply_done set note = p_hold_reason where enquiry_id = p_enquiry_id and outbox_message_id = v_msg;
  return jsonb_set(v_out, '{message,reason}', to_jsonb(p_hold_reason));
end;
$$;
revoke all on function public.scheduler_auto_reply_submit(uuid, text, text, text, boolean, text) from public, anon;
grant execute on function public.scheduler_auto_reply_submit(uuid, text, text, text, boolean, text) to authenticated;
comment on function public.scheduler_auto_reply_submit(uuid, text, text, text, boolean, text) is 'The scheduler only: the automatic reply as the five-argument submit, and when it waits for a person, the reply code''s hold reason (gst_not_said, gst_unclear, two_prices, name_silenced, wholesale, other_unit, changed) as the waiting message''s reason and the auto_reply_done note (998869). The message stays waiting until a person decides.';
