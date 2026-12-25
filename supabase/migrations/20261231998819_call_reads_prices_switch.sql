-- The owner's switch "Answer prices" works on calls (25 Dec 2026). For the main assistant it was shown and stored (public.assistant_settings.may_answer_prices), but the phone server's account could not read it, so the
-- listed prices were said whatever the owner had chosen.
--   1. public.call_sound_for_call(tenant)   also answers `may_answer_prices` of that one workspace; null when it has saved no settings (prices may then be said, as before)
--      The definition of 20261231998818 word for word, with that one key added.
--   2. public.employee_update(tenant, id, patch)   an `autonomy` patch is laid over the saved object instead of replacing it. The app sends only the keys that changed, so any later save (a discount, a hand-over rule)
--      deleted an earlier "prices off". The definition of 20261231992750 word for word, with that one line changed.
--   3. app.assistant_locked(tenant)   a school's `may_answer_prices` is no longer held at false (owner, 25 Dec 2026; changes the school rule of 25 Oct 2026 in this ONE point): a school's assistant may tell the
--      general fees in the school's price list, when a parent asks (fees in its notes stay out). Everything else of the rule stays: no dues, marks or details of one child on calls or chats, no discount, no order limit, no sales or dues calls.
-- Same signatures, owner, security definer, search_path and rights (create or replace keeps them; nothing is granted). No table and no data change, no extra read.
-- Run it before the newer API: that one suggests prices ON to a school, which the old lock would refuse on save. For every other business type any order works (an older API does not look at the key; a newer one without this
-- migration says prices as before).
-- Way back: run the `create or replace function public.call_sound_for_call` of 20261231998818_call_start_language.sql again and `public.employee_update` of 20261231992750_ai_employees.sql and `app.assistant_locked` of 20261129090300_dm_assistant_settings.sql (both as create or replace).
--           (A school that has saved prices ON by then must be saved OFF before its settings can be saved again.)

create or replace function public.call_sound_for_call(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return app.call_voice_json(p_tenant_id)
    || coalesce((select jsonb_build_object('speed', s.speed, 'style', s.style) from public.assistant_settings s where s.tenant_id = p_tenant_id), '{}'::jsonb)
    || coalesce((select jsonb_build_object('pack_id', w.pack_code) from packs.workspace_pack w where w.tenant_id = p_tenant_id), '{}'::jsonb)
    || jsonb_build_object('main_language', (select s.main_language from public.assistant_settings s where s.tenant_id = p_tenant_id))
    || jsonb_build_object('may_answer_prices', (select s.may_answer_prices from public.assistant_settings s where s.tenant_id = p_tenant_id));
end;
$$;

create or replace function public.employee_update(p_tenant_id uuid, p_id uuid, p_patch jsonb) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid  uuid := auth.uid();
  e      public.ai_employees;
  k      text;
  v_name text;
  v_arr  text[];
  v_def_keys constant text[] := array['name', 'role_code', 'role_title', 'responsibilities', 'extra_instructions', 'never_say'];
  v_all_keys constant text[] := array['name', 'role_code', 'role_title', 'responsibilities', 'extra_instructions', 'never_say', 'languages', 'auto_switch_language', 'allow_english_mixing', 'style', 'speed', 'opening_line', 'autonomy', 'ask_first', 'hours'];
  v_from integer;
  v_to   integer;
begin
  if v_uid is null or p_tenant_id is null or p_id is null or p_patch is null or jsonb_typeof(p_patch) <> 'object'
     or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    perform app.employee_error('deny');
  end if;
  select * into e from public.ai_employees x where x.tenant_id = p_tenant_id and x.id = p_id and x.status <> 'archived' for update;
  if not found then
    perform app.employee_error('reference');
  end if;
  for k in select jsonb_object_keys(p_patch) loop
    if not (k = any (v_all_keys)) then
      perform app.employee_error('invalid');
    end if;
    if e.is_default and not (k = any (v_def_keys)) then
      perform app.employee_error('settings_elsewhere');
    end if;
  end loop;
  if p_patch ? 'name' then
    v_name := btrim(coalesce(p_patch ->> 'name', ''));
    if char_length(v_name) not between 1 and 24 or not app.text_is_clean(v_name) or v_name ~ '[<>{}@/\\|]' then
      perform app.employee_error('invalid');
    end if;
    if exists (select 1 from public.ai_employees x where x.tenant_id = p_tenant_id and x.id <> p_id and x.status <> 'archived' and lower(x.name) = lower(v_name)) then
      perform app.employee_error('name_taken');
    end if;
    e.name := v_name;
    if e.is_default then   -- the default employee's name IS the assistant's name
      update public.assistant_settings set assistant_name = v_name, updated_by = v_uid, updated_at = now() where tenant_id = p_tenant_id;
    end if;
  end if;
  if p_patch ? 'role_code' then
    if p_patch ->> 'role_code' not in ('receptionist', 'sales', 'follow_up', 'collections', 'support', 'appointments', 'custom') then
      perform app.employee_error('invalid');
    end if;
    e.role_code := p_patch ->> 'role_code';
  end if;
  if p_patch ? 'role_title' then
    e.role_title := nullif(btrim(coalesce(p_patch ->> 'role_title', '')), '');
  end if;
  if p_patch ? 'responsibilities' then
    if jsonb_typeof(p_patch -> 'responsibilities') <> 'array' then perform app.employee_error('invalid'); end if;
    v_arr := array(select jsonb_array_elements_text(p_patch -> 'responsibilities'));
    if cardinality(v_arr) > 20 or exists (select 1 from unnest(v_arr) r where r !~ '^[a-z][a-z0-9_]{1,40}$') then perform app.employee_error('invalid'); end if;
    e.responsibilities := v_arr;
  end if;
  if p_patch ? 'extra_instructions' then
    e.extra_instructions := nullif(btrim(coalesce(p_patch ->> 'extra_instructions', '')), '');
  end if;
  if p_patch ? 'never_say' then
    if jsonb_typeof(p_patch -> 'never_say') <> 'array' then perform app.employee_error('invalid'); end if;
    v_arr := array(select btrim(w) from jsonb_array_elements_text(p_patch -> 'never_say') w where btrim(w) <> '');
    if cardinality(v_arr) > 30 or exists (select 1 from unnest(v_arr) w where char_length(w) > 60 or not app.text_is_clean(w)) then perform app.employee_error('invalid'); end if;
    e.never_say := v_arr;
  end if;
  if p_patch ? 'languages' then
    if jsonb_typeof(p_patch -> 'languages') <> 'array' then perform app.employee_error('invalid'); end if;
    v_arr := array(select jsonb_array_elements_text(p_patch -> 'languages'));
    if cardinality(v_arr) not between 1 and 7 or not (v_arr <@ array['en', 'te', 'hi', 'kn', 'ta', 'ml', 'mr']) then perform app.employee_error('invalid'); end if;
    e.languages := v_arr;
  end if;
  if p_patch ? 'auto_switch_language' then e.auto_switch_language := coalesce((p_patch ->> 'auto_switch_language')::boolean, true); end if;
  if p_patch ? 'allow_english_mixing' then e.allow_english_mixing := coalesce((p_patch ->> 'allow_english_mixing')::boolean, true); end if;
  if p_patch ? 'style' then e.style := nullif(p_patch ->> 'style', ''); end if;
  if p_patch ? 'speed' then e.speed := nullif(p_patch ->> 'speed', '')::numeric; end if;
  if p_patch ? 'opening_line' then
    if jsonb_typeof(p_patch -> 'opening_line') <> 'object'
       or exists (select 1 from jsonb_each_text(p_patch -> 'opening_line') o where o.key not in ('en', 'te', 'hi', 'kn', 'ta', 'ml', 'mr') or char_length(btrim(o.value)) not between 10 and 300 or not app.text_is_clean(o.value) or o.value ~ '[<>]') then
      perform app.employee_error('invalid');
    end if;
    e.opening_line := p_patch -> 'opening_line';
  end if;
  if p_patch ? 'autonomy' then
    if jsonb_typeof(p_patch -> 'autonomy') <> 'object'
       or exists (select 1 from jsonb_object_keys(p_patch -> 'autonomy') a where a not in ('may_answer_prices', 'may_book_visits', 'may_send_media', 'may_talk_dues', 'max_discount_percent', 'handover_owner_asked', 'handover_upset', 'handover_order_above_paise')) then
      perform app.employee_error('invalid');
    end if;
    if (p_patch -> 'autonomy' ? 'max_discount_percent' and ((p_patch -> 'autonomy' ->> 'max_discount_percent')::integer not between 0 and 100))
       or (p_patch -> 'autonomy' ? 'handover_order_above_paise' and ((p_patch -> 'autonomy' ->> 'handover_order_above_paise')::bigint not between 0 and 100000000000)) then
      perform app.employee_error('invalid');
    end if;
    e.autonomy := coalesce(e.autonomy, '{}'::jsonb) || (p_patch -> 'autonomy');   -- the keys sent, on top of the saved ones: the app sends only what changed
  end if;
  if p_patch ? 'ask_first' then
    if jsonb_typeof(p_patch -> 'ask_first') <> 'array' then perform app.employee_error('invalid'); end if;
    v_arr := array(select jsonb_array_elements_text(p_patch -> 'ask_first'));
    if not (v_arr <@ array['send_message', 'make_call', 'give_discount', 'promise_date', 'book_visit', 'share_price', 'send_media']) then perform app.employee_error('invalid'); end if;
    e.ask_first := v_arr;
  end if;
  if p_patch ? 'hours' then
    if p_patch -> 'hours' = 'null'::jsonb then
      e.hours := null;
    else
      v_from := (p_patch -> 'hours' ->> 'from_minute')::integer;
      v_to := (p_patch -> 'hours' ->> 'to_minute')::integer;
      if jsonb_typeof(p_patch -> 'hours') <> 'object' or jsonb_typeof(p_patch -> 'hours' -> 'days') <> 'array' or v_from is null or v_to is null or v_from >= v_to
         or exists (select 1 from jsonb_array_elements_text(p_patch -> 'hours' -> 'days') d where d !~ '^[1-7]$') or jsonb_array_length(p_patch -> 'hours' -> 'days') not between 1 and 7 then
        perform app.employee_error('invalid');
      end if;
      if v_from < 600 or v_to > 1260 then   -- never wider than the legal calling window (10:00 to 21:00)
        perform app.employee_error('hours_wider');
      end if;
      e.hours := jsonb_build_object('days', p_patch -> 'hours' -> 'days', 'from_minute', v_from, 'to_minute', v_to);
    end if;
  end if;
  update public.ai_employees x set name = e.name, role_code = e.role_code, role_title = e.role_title, responsibilities = e.responsibilities, extra_instructions = e.extra_instructions,
         never_say = e.never_say, languages = e.languages, auto_switch_language = e.auto_switch_language, allow_english_mixing = e.allow_english_mixing, style = e.style, speed = e.speed,
         opening_line = e.opening_line, autonomy = e.autonomy, ask_first = e.ask_first, hours = e.hours, updated_by = v_uid, updated_at = now()
   where x.tenant_id = p_tenant_id and x.id = p_id;
  return app.employee_json(p_tenant_id, p_id);
end;
$$;

-- the fields a business type may not change, with the value they are held at: a school's assistant does not talk about one child's dues or marks, gives no discount and has no order limit (the general fees it may tell)
create or replace function app.assistant_locked(p_tenant uuid) returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  select case when exists (select 1 from packs.workspace_pack w where w.tenant_id = p_tenant and w.pack_code = 'education')
              then jsonb_build_object('may_talk_dues', false, 'max_discount_percent', 0, 'handover_order_above_paise', null)
              else '{}'::jsonb end
$$;
