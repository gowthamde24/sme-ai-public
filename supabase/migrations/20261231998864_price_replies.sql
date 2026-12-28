-- Price replies (owner, 28 Dec 2026: "so we have to tell them about price ranges and varieties we have"). When a customer ASKS about a price, the automatic WhatsApp reply may answer
-- by itself with the prices or price ranges the shop wrote itself, and ONLY amounts that stand there exactly. It is checked here in the database, not only in the reply code, the way
-- scheduler_location_reply_submit checks the shop's own address.
--   * app.price_reply_amounts(tenant): the rupee amounts the shop wrote. These come from the exact prices of the phone pack (app.phone_exact_prices: price list, catalogue,
--     what-you-sell entries), without quantity tiers and without minimum orders above 1 (wholesale), whole rupees only, and only an amount with no tax on top (tax_bps: the item is listed for the prompt with answerable false), and not when the same name (and label, period) has two different amounts in the shop's stores (two_prices: held, not told); and the bounds of its price ranges
--     (app.phone_price_ranges). Exactly the three sources of the owner's line PRICE-REPLIES (price list, items, what we sell): price facts are not counted. The free notes of the assistant are NOT a source: they may hold what the shop never tells a
--     customer (a cost price, a floor), and nothing marks a line of them as meant for customers.
--   * app.reply_amounts(text): every amount of 100 or more in a text, and a smaller one that carries a currency sign or word ("tea Rs 20") (Indic digits read as digits, Indian commas allowed); NULL when the text has an amount that cannot be read
--     safely (a decimal that is not .00, or a figure written with lakh / crore / k).
--   * public.scheduler_price_reply_facts(tenant): the scheduler only, the same sources as JSON for the reply's prompt ({items: name, unit, rupees; ranges: name, from_rupees,
--     up_to_rupees; facts: the approved price facts' words}); app.price_reply_amounts reads its amounts from the very same JSON, so prompt and check never differ.
--   * public.scheduler_price_reply_submit(enquiry, text, language, gloss): the scheduler only. It refuses ('invalid') unless the customer's message carries the money flag or asks "how much" (they asked),
--     the reply holds 1 to 6 amounts, every one of which the shop wrote, and none of the words of a discount, a total, wholesale or bulk, a percentage or a negotiated price. It then
--     marks the session (app.price_reply_tenant) and submits through scheduler_auto_reply_submit. Every other rule stays: the 24-hour window, quiet hours, the daily limit, stop,
--     do-not-contact, a promise or complaint flag, and the shop's automatic sending (off: the reply waits for a person, reason auto_off).
--   * app.outbox_flag_text: with that mark for this shop it also blanks the checked amounts and the plain price words (price, rate, cost, ₹, Rs, rupees and the same words in te/hi/kn/ta/ml/mr),
--     and fee / charge words (schools, clinics), so those alone raise no money flag. Every other money word (discount, total, advance, payment, wholesale, lakh, ...) still flags, so such a reply is held.
-- WAY BACK (a new migration): drop the five new functions and restore app.outbox_flag_text from 20261231998680.
set local lock_timeout = '5s';

create function app.reply_amounts(p_text text) returns bigint[]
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
  if t ~* '[0-9]\s*(lakh|lakhs|lac|crore|cr\M|k\M)' or t ~* '(లక్ష|కోటి|लाख|करोड़|ಲಕ್ಷ|ಕೋಟಿ|லட்சம்|கோடி|ലക്ഷം|കോടി|कोटी)' then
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

create function app.price_reply_sources(p_tenant uuid) returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
  select jsonb_build_object(
    'items', coalesce((
      with x as (
        select e ->> 'name' as name, e ->> 'unit' as unit, (e ->> 'paise')::bigint / 100 as rupees, e ->> 'label' as label, e ->> 'period' as period, (e ->> 'tax_bps')::integer as tax_bps,
               lower(btrim(e ->> 'name')) || '|' || coalesce(e ->> 'label', '') || '|' || coalesce(e ->> 'period', '') as k
          from jsonb_array_elements(app.phone_exact_prices(p_tenant, 1000)) e
         where not coalesce((e ->> 'tier')::boolean, false) and coalesce((e ->> 'moq')::integer, 1) <= 1 and (e ->> 'paise')::bigint % 100 = 0
      ), twice as (
        select k from x group by k having count(distinct rupees) > 1   -- the same thing with two different amounts (a catalogue item and a list row, say): held, not told
      )
      select jsonb_agg(jsonb_build_object('name', x.name, 'unit', x.unit, 'rupees', x.rupees, 'label', x.label, 'period', x.period, 'tax_bps', x.tax_bps,
                                          'two_prices', x.k in (select k from twice),
                                          -- tax on top that the amount does not include, or two different amounts for the same thing: the reply waits for a person
                                          'answerable', coalesce(x.tax_bps, 0) = 0 and x.k not in (select k from twice)))
        from x), '[]'::jsonb),
    'ranges', coalesce((select jsonb_agg(jsonb_build_object('name', v ->> 'name', 'from_rupees', (v ->> 'from_paise')::bigint / 100,
                                                            'up_to_rupees', case when (v ->> 'up_to_paise') ~ '^[0-9]+$' and (v ->> 'up_to_paise')::bigint % 100 = 0 then (v ->> 'up_to_paise')::bigint / 100 end))
                          from jsonb_array_elements(app.phone_price_ranges(p_tenant, 200)) v
                         where (v ->> 'from_paise') ~ '^[0-9]+$' and (v ->> 'from_paise')::bigint % 100 = 0), '[]'::jsonb),
    'facts', '[]'::jsonb)   -- the owner's line PRICE-REPLIES names three sources (price list, items, what we sell): price facts are not one of them yet
$$;
revoke all on function app.price_reply_sources(uuid) from public, anon, authenticated, service_role;

create function app.price_reply_amounts(p_tenant uuid) returns bigint[]
language sql
stable
security definer
set search_path = ''
as $$
  -- exactly the amounts of app.price_reply_sources, so the reply's prompt and this check never differ
  with s as (select app.price_reply_sources(p_tenant) as j)
  select coalesce(array_agg(distinct a), '{}')
    from (
      select (i ->> 'rupees')::bigint as a from s, jsonb_array_elements(s.j -> 'items') i where (i ->> 'answerable')::boolean
      union all
      select (r ->> k)::bigint from s, jsonb_array_elements(s.j -> 'ranges') r, unnest(array['from_rupees', 'up_to_rupees']) k where r ->> k is not null
    ) x
   where a is not null and a > 0
$$;
revoke all on function app.price_reply_amounts(uuid) from public, anon, authenticated, service_role;

create function public.scheduler_price_reply_facts(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_tenant_id is null then
    perform app.scheduler_error('invalid');
  end if;
  return app.price_reply_sources(p_tenant_id);
end;
$$;
revoke all on function public.scheduler_price_reply_facts(uuid) from public, anon;
grant execute on function public.scheduler_price_reply_facts(uuid) to authenticated;
comment on function public.scheduler_price_reply_facts(uuid) is 'The scheduler only: the prices one shop wrote itself, for the reply''s prompt ({items, ranges, facts}); exactly the set scheduler_price_reply_submit accepts (998864).';

create function public.scheduler_price_reply_submit(p_enquiry_id uuid, p_text text, p_language text, p_gloss_en text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_tenant uuid;
  v_body   text;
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
     and v_body !~* '(\mhow much\M|\mkitna\M|\mkitne\M|\mkitni\M|\mentha\M|\menta\M|\myenta\M|\meshtu\M|\mkeemat\M|\mkimat\M|\mkeemath\M|\mdaam\M|\mdam kya\M|ఎంత|ఎంతా|कितन|ಎಷ್ಟು|ಎಷ್ಟಕ್ಕೆ|ಎಷ್ಟ|எவ்வளவு|എത്ര)' then
    perform app.scheduler_error('invalid');   -- nobody asked about a price: never by itself
  end if;
  if p_text ~* ('(%|\m(percent|percentage|discount|discounts|off|offer|offers|sale|deal|total|totals|altogether|wholesale|bulk|negotiable|negotiate|bargain|best price|lowest|last price|final price|special price|gst|tax|taxes|advance|emi)\M'
                || '|తగ్గింపు|డిస్కౌంట్|మొత్తం|హోల్‌సేల్|హోల్ సేల్|టోకు|छूट|डिस्काउंट|कुल|थोक|होलसेल|ರಿಯಾಯಿತಿ|ಡಿಸ್ಕೌಂಟ್|ಒಟ್ಟು|ಸಗಟು|தள்ளுபடி|மொத்தம்|മൊത്തം|കിഴിവ്|सवलत|एकूण|घाऊक)') then
    perform app.scheduler_error('invalid');   -- a discount, a total, a wholesale or a negotiated price waits for a person
  end if;
  v_got := app.reply_amounts(p_text);
  if v_got is null or cardinality(v_got) not between 1 and 6 or not (v_got <@ app.price_reply_amounts(v_tenant)) then
    perform app.scheduler_error('invalid');   -- only amounts the shop wrote itself, exactly
  end if;
  -- a unit in the reply (per metre, a kg, a dozen, a set ...) only when it is the unit or label of an item of the shop with one of these very amounts
  for v_unit in select distinct case u[1] when 'meter' then 'metre' when 'meters' then 'metre' when 'metres' then 'metre' when 'mtr' then 'metre' when 'kgs' then 'kg' when 'kilo' then 'kg'
                                              when 'dozens' then 'dozen' when 'sets' then 'set' when 'pairs' then 'pair' when 'grams' then 'gram' else u[1] end
                  from regexp_matches(lower(p_text), '\m(metre|metres|meter|meters|mtr|kg|kgs|kilo|gram|grams|dozen|dozens|set|sets|pair|pairs|litre|litres|box|packet)\M', 'g') u loop
    if not exists (select 1 from jsonb_array_elements(app.price_reply_sources(v_tenant) -> 'items') i
                    where (i ->> 'answerable')::boolean and (i ->> 'rupees')::bigint = any (v_got)
                      and replace(replace(lower(coalesce(i ->> 'unit', '') || ' ' || coalesce(i ->> 'label', '')), 'meter', 'metre'), 'kilo', 'kg') like '%' || v_unit || '%') then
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
comment on function public.scheduler_price_reply_submit(uuid, text, text, text) is 'The scheduler only: an automatic reply that states prices the customer asked for, every amount one the shop wrote itself (998864). Anything else: invalid, and the reply code submits it the normal way, held for a person.';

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
    v := regexp_replace(translate(v, '०१२३४५६७८९౦౧౨౩౪౫౬౭౮౯೦೧೨೩೪೫೬೭೮೯௦௧௨௩௪௫௬௭௮௯൦൧൨൩൪൫൬൭൮൯', '01234567890123456789012345678901234567890123456789'),
                        '[0-9][0-9,]*(\.0+)?', ' ', 'g');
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
