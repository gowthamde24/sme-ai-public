-- An employee that calls people the owner chose (2 Dec 2026; docs/contracts/outgoing-employee.md). Two tables and their functions:
--   * public.employee_call_goals: the employee's outgoing goal in the owner's own words (3 to 300 characters); the refusals of what a goal may ask for are the API's (app/outgoing/goal.py);
--   * public.employee_call_people: the owner's call list for one employee: a name and an Indian mobile number, and the AGREEMENT of that person (how, when, in their words). At most 50 a list.
-- A person is called only with an agreement and never when the number is on the do-not-call list (the API gives the keyed hash of the number; this table never holds a do-not-call decision of its own).
-- Written only through the functions below (Owner, Admin); read by Owner and Admin. Nothing here places a call: the calls are the dialer's, behind the outbound switches (OFF).
-- Personal data (name, number): removed by the owner, erased with the workspace, and removed by the hourly worker 180 days after they were added (scheduler_purge_call_lists).
-- the refusal word list, in the database too (2 Dec 2026): the API checks a goal or a question before it calls the database, but a signed-in Owner or Admin can call these functions directly, so the same best-effort filter lives here.
-- It is generated from services/ai-api/app/outgoing/goal.py (tests/test_goal_rules.py fails when the two differ). A word list is NOT a guarantee: the Owner reads the sentence before approving, and nothing is dialled.
create function app.goal_refused(p_text text) returns boolean
language sql
immutable
set search_path = ''
as $f$
  select btrim(regexp_replace(translate(lower(regexp_replace(normalize(coalesce(p_text, ''), NFKC), $inv$[\u00ad\u034f\u180e\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]$inv$, '', 'g')), U&'\043e\0440\0430\0435\0441\0445\0456', $lt$opaecxi$lt$), '\s+', ' ', 'g')) ~ $re$(^|[^a-z0-9])(o[ ._-]*t[ ._-]*p|c[ ._-]*v[ ._-]*v|c[ ._-]*v[ ._-]*c|m[ ._-]*p[ ._-]*i[ ._-]*n|t[ ._-]*p[ ._-]*i[ ._-]*n|i[ ._-]*f[ ._-]*s[ ._-]*c|u[ ._-]*p[ ._-]*i|u[ ._-]*i[ ._-]*d[ ._-]*a[ ._-]*i|q[ ._-]*r|a[ ._-]*t[ ._-]*m|k[ ._-]*y[ ._-]*c|one[ ._-]*time (code|password|pin|passcode)|(verification|security|secret|confirmation|login|sms|text|message|mobile|phone) (code|pin)|(4|5|6|8|four|five|six|eight) ?digits? (code|number|pin|otp|password|passcode)|digits? (code|pin|otp)|codes?( that| which| you| just| i)* (came|sent|received|got|get|receive|will get)|code[a-z]* (came|sent|received|you got|you receive|on your phone|on the phone|by sms|via sms|in the message|from the message)|(tell|read|share|give|send|say|dictate|provide|spell)( me| us)?( out)?( the| your| that| this)? codes?|(upi|atm|debit|credit|card|secret|security|bank|account) pins?|(tell|share|give|send|say|read|enter|dictate)( me| us)?( out)?( your| the| my)? pin|pin (number|no|kya|cheppandi|batao|bataiye|helu|ivvandi|bhejo|bhej)|pass ?words?|passwd|passcode|login (id|details|credentials)|credentials|bank[a-z]*|banking|net ?banking|internet banking|a/c|account (number|no|nummber|details|detail|info|statement|balance|holder|name)|(savings|current|salary|bank) accounts?|(debit|credit|atm|ration|voter|identity|id|pan|aadhaar|aadhar|adhaar|adhar|health|insurance|driving|licen[cs]e) cards?|card (number|no|details|detail|info|expiry)|expiry date|aadh?a+r+|adh?a+r+|pan (number|no|details|card)|passports?|voter ?id|driving licen[cs]es?|id proof|identity proof|address proof|id (number|no|details)|date of birth|dob|ssn|mother'?s maiden|(gpay|google pay|phonepe|paytm|bhim|amazon pay)|scan (and|&|n) pay|scan the (qr|code)|police|policemen|cops?|fir|legal (action|notice|case|steps|proceedings)|court (case|notice|order|summons|hearing|action)|in court|(go|going|take|taking|taken|move|moving|file|filing|drag|dragging|dragged|sue|suing)( you| them| him| her| it| this| a case)?( to| in| into)? court|lawyers?|advocates?|attorney|sue|sued|suing|arrest[a-z]*|jail[a-z]*|prison|case against|(file|filing|register|registered) (a )?(case|complaint)|complaint against|threat[a-z]*|harass[a-z]*|blackmail[a-z]*|or else|consequences|(legal|strict|serious|necessary) action|action will be (taken|initiated)|you will regret|teach (you )?a lesson|dhamk[a-z]*|vakil|kanooni|kanuni|dues|(amount|payment|balance|bill|fee|fees|rent|emi) (is |are )?(due|pending|overdue|outstanding)|(due|pending|overdue|outstanding|unpaid|remaining) (amount|payment|balance|bill|bills|fee|fees|rent|emi|invoice|invoices|installment|installments|instalment|instalments)|overdue|unpaid|owes?|owed|owing|debts?|debtors?|defaulters?|outstanding (amount|balance|payment|dues?|bill|invoice|fee|loan)|repay[a-z]*|recover(y)? (of )?(the |your |our |my )?(money|payment|amount|dues|loan|debt|balance)|recovery (agent|team|officer|calls?)|collect(ion|ing)? (of )?(the |your |our |my )?(money|payment|amount|dues|debt)|(settle|clear|close|pay off)( the| your| this| my)? (account|dues|payment|balance|bill|amount|loan|debt)|(return|give back|giving back|send back|refund)( me| us)?( the| my| your)? (money|amount|payment|cash)|loans?|lend[a-z]*|borrow[a-z]*|mortgage|udhaar|udhar|uddhar|karz[a]?|bakaya|bakaaya|pric(e|es|ed|ing|ey)|costs?|costly|costing|how much|how many (rupees|rs)|(what|whats|what's|what is|your|the|best|final|lowest|current|today'?s?|special|wholesale|retail|market|exact|actual|per) rates?|rates? (kya|entha|enti|cheppandi|batao|bataiye|helu|ede|yenthe|yentha|ketna|kitna|pata)|rates (are|list)|rate list|discount[a-z]*|offers|(special|best|festival|diwali|new|limited|any|an|the|our|this|latest|exclusive|great|good|big|exciting|attractive|today'?s?) offers?|offers? (price|rate|discount|deal)|[0-9]+ ?% ?(off|discount)|[0-9]+ ?percent off|deals?|(on|big|clearance|festival|season|flash|mega) sale|sale price|coupons?|vouchers?|cash ?back|free gift|bargain[a-z]*|negotiat[a-z]*|cheap[a-z]*|costlier|expensive|afford[a-z]*|budget|fees?|charges|charged|charging|payments?|payable|pay (me|us|back|up|the|your|now|today|immediately|by|via|through|online|in|at|for|him|her|them|it|rs|[0-9])|paid|pays|money|cash|cod|rupees?|rupaye|rupai|rupayalu|rs[. ]*[0-9]+|[0-9]+ ?rs|inr|[0-9]+ ?/-|[0-9]+ (ki|lo|ka|ko|ku) ?(ivvandi|dijiye|do|kodi|kodu|kodiri)|amounts?|emis?|installments?|instalments?|bills?|billing|invoices?|quot(e|es|ed|ation|ations)|advance (payment|amount|money|booking amount|booking)|pay(ing)? advance|token amount|deposits?|balance (amount|due|payment)|refunds?|refunded|wholesale|margin|profit|commission|dhara|daam|daamu|kimat|keemat|keematu|paisa|paise|paisalu|paisaa|dabbu|dabbulu|dabbul|kharchu|kharcha|bele|belay|chellinch[a-z]*|chellimp[a-z]*|tagginpu|taggimpu|medicines?|medication[a-z]*|medicinal|tablets?|pills?|capsules?|syrups?|injections?|doses?|dosage|prescri[a-z]*|symptoms?|diagnos(e|es|ed|is)|blood pressure|diabet[a-z]*|cancer|painkillers?|antibiotics?|ointment|remed(y|ies)|medical (advice|treatment|opinion|condition|problem)|health advice|treatment (plan|for)|dawa|dawai|dawaai|invest[a-z]*|mutual funds?|stock market|share market|crypto[a-z]*|bitcoin|(share|day|online) trading|forex|insurance (policy|policies|premium|plan|claim)|premiums?|interest rates?|interest (free|on your|on the)|guaranteed returns?|double your money|savings? (scheme|plan)|fixed deposit|tax (saving|advice|planning)|credit score|cibil)($|[^a-z0-9])|(ఓటీపీ|ఓటిపి|ఒటిపి|ఓ టి పి|కోడ్ చెప్పండి|వెరిఫికేషన్ కోడ్|సెక్యూరిటీ కోడ్|ఎస్ఎంఎస్ కోడ్|పిన్ నంబర్|పిన్ చెప్పండి|ఏటీఎం పిన్|యూపీఐ పిన్|పాస్వర్డ్|సీవీవీ|బ్యాంక్|బ్యాంకు|ఖాతా|అకౌంట్|ఆధార్|పాన్ కార్డ్|పాన్ నంబర్|కార్డ్ నంబర్|కార్డు నంబర్|డెబిట్ కార్డ్|క్రెడిట్ కార్డ్|యూపీఐ|ఐఎఫ్ఎస్సీ|క్యూఆర్|పుట్టిన తేదీ|గుర్తింపు కార్డ్|ओटीपी|ओ टी पी|कोड बताइए|कोड बताओ|कोड बताएं|कोड भेज|वेरिफिकेशन कोड|सिक्योरिटी कोड|एसएमएस कोड|पिन नंबर|पिन बताइए|पिन बताओ|एटीएम पिन|पासवर्ड|सीवीवी|बैंक|खाता|अकाउंट|आधार([^ि]|$)|पैन कार्ड|पैन नंबर|कार्ड नंबर|डेबिट कार्ड|क्रेडिट कार्ड|यूपीआई|जन्म तिथि|वन टाइम|ಓಟಿಪಿ|ಕೋಡ್ ಹೇಳಿ|ವೆರಿಫಿಕೇಶನ್ ಕೋಡ್|ಸೆಕ್ಯೂರಿಟಿ ಕೋಡ್|ಎಸ್ಎಂಎಸ್ ಕೋಡ್|ಪಿನ್ ನಂಬರ್|ಪಿನ್ ಹೇಳಿ|ಎಟಿಎಂ ಪಿನ್|ಪಾಸ್ವರ್ಡ್|ಸಿವಿವಿ|ಬ್ಯಾಂಕ್|ಖಾತೆ|ಅಕೌಂಟ್|ಆಧಾರ್|ಪಾನ್ ಕಾರ್ಡ್|ಕಾರ್ಡ್ ನಂಬರ್|ಡೆಬಿಟ್ ಕಾರ್ಡ್|ಕ್ರೆಡಿಟ್ ಕಾರ್ಡ್|ಯುಪಿಐ|ಹುಟ್ಟಿದ ದಿನಾಂಕ|పోలీస్|పోలీసు|కోర్టు|కోర్ట్|లాయర్|న్యాయవాది|అరెస్ట్|కేసు|జైలు|బెదిరి|వసూలు|पुलिस|कोर्ट|वकील|गिरफ्तार|केस दर्ज|केस करू|जेल|धमकी|कानूनी|वसूली|ಪೊಲೀಸ್|ಪೋಲೀಸ್|ನ್ಯಾಯಾಲಯ|ಕೋರ್ಟ್|ವಕೀಲ|ಬಂಧನ|ಕೇಸ್|ಜೈಲು|ಬೆದರಿಕೆ|ವಸೂಲಿ|బాకీ|అప్పు([^డ]|$)|చెల్లించాల్సిన|రావాల్సిన|రావలసిన|బకాయి|बकाया|उधार|कर्ज|कर्जा|किश्त|किस्त|ಬಾಕಿ|ಸಾಲ([^ುಾ]|$)|ಕಂತು|(^| )ధర|కీమత|రేటు|రేట్|ఖరీదు|డబ్బు|చెల్లించ|చెల్లింపు|రూపాయ|రూ\.|తగ్గింపు|డిస్కౌంట్|ఆఫర్|ఫీజు|బిల్లు|అడ్వాన్స్|పేమెంట్|ఎంత అవుతుంది|ఎంత ఖర్చు|కొటేషన్|कीमत|दाम([^ा]|$)|रेट([^िी]|$)|भाव (क्या|बताइए|बताओ)|छूट|डिस्काउंट|ऑफर|पैसे|पैसा|रुपये|रुपया|भुगतान|पेमेंट|सस्ता|फीस|बिल([^क]|$)|एडवांस|रिफंड|कितने का|कोटेशन|ಬೆಲೆ|(^| )ದರ|ಹಣ([^್]|$)|ರೂಪಾಯಿ|ರಿಯಾಯಿತಿ|ಡಿಸ್ಕೌಂಟ್|ಆಫರ್|ಪಾವತಿ|ಶುಲ್ಕ|ಬಿಲ್|ಅಡ್ವಾನ್ಸ್|ಬಡ್ಡಿ|ಕೊಟೇಶನ್|ಎಷ್ಟು ಆಗುತ್ತದೆ|₹|మందు|మాత్ర|ఇంజెక్షన్|డోస్|లక్షణాలు|ఔషధ|మధుమేహం|షుగర్ వ్యాధి|दवा|दवाई|गोली|इंजेक्शन|खुराक|डोज|लक्षण|इलाज|ಔಷಧ|ಮಾತ್ರೆ|ಇಂಜೆಕ್ಷನ್|ಡೋಸ್|ಚಿಕಿತ್ಸೆ|ಲಕ್ಷಣ|పెట్టుబడి|బీమా|వడ్డీ|निवेश|बीमा|ब्याज|म्यूचुअल|ಹೂಡಿಕೆ|ವಿಮೆ)$re$
$f$;
revoke all on function app.goal_refused(text) from public, anon, authenticated;

create table public.employee_call_goals (
  id          uuid not null default gen_random_uuid() unique,
  tenant_id   uuid not null references public.tenants (id) on delete restrict,
  employee_id uuid not null,
  goal        text not null check (char_length(btrim(goal)) between 3 and 300 and app.text_is_clean(goal)),
  updated_by  uuid,
  updated_at  timestamptz not null default now(),
  primary key (tenant_id, employee_id),
  foreign key (tenant_id, employee_id) references public.ai_employees (tenant_id, id)
);
comment on column public.employee_call_goals.goal is 'SAFE: the owner''s instruction to the employee in their own words (what to ask or say); app.text_is_clean checked; the API refuses prices, threats, debt collection, medical or money advice, and any ask for OTP, ID or bank details.';
alter table public.employee_call_goals enable row level security;
alter table public.employee_call_goals force row level security;
revoke all on public.employee_call_goals from public, anon, authenticated, service_role;
grant select on public.employee_call_goals to authenticated;
create policy employee_call_goals_select on public.employee_call_goals for select to authenticated
  using (tenant_id = any (((select app.my_tenant_ids_with_role(array['owner', 'admin']::public.app_role[])))::uuid[]));
create trigger employee_call_goals_forbid_tenant_id_change before update on public.employee_call_goals for each row execute function app.forbid_tenant_id_change();
create trigger audit_employee_call_goals after insert or update or delete on public.employee_call_goals for each row execute function app.audit_row_change('employee_call_goal', '');

create table public.employee_call_people (
  id           uuid primary key default gen_random_uuid(),
  tenant_id    uuid not null references public.tenants (id) on delete restrict,
  employee_id  uuid not null,
  contact_id   uuid,
  name         text check (name is null or (char_length(btrim(name)) between 1 and 80 and app.text_is_clean(name))),
  phone        text check (phone is null or phone ~ '^\+91[6-9][0-9]{9}$' or phone ~ 'erased'),
  phone_key    text check (phone_key is null or phone_key ~ '^[0-9a-f]{64}$'),
  agreed_how   text check (agreed_how is null or agreed_how in ('in_person', 'phone', 'message', 'form')),
  agreed_on    date,
  agreed_words text check (agreed_words is null or (char_length(agreed_words) <= 300 and app.text_is_clean(agreed_words))),
  result_state text check (result_state is null or result_state in ('waiting', 'called', 'no_answer')),
  result_reply text check (result_reply is null or result_reply in ('yes', 'no', 'maybe', 'unclear')),
  result_note  text check (result_note is null or (char_length(result_note) <= 200 and app.text_is_clean(result_note))),
  result_at    timestamptz,
  created_by   uuid,
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now(),
  foreign key (tenant_id, employee_id) references public.ai_employees (tenant_id, id),
  foreign key (tenant_id, contact_id) references public.contacts (tenant_id, id)
);
create unique index employee_call_people_phone_idx on public.employee_call_people (tenant_id, employee_id, phone) where phone is not null;
create index employee_call_people_list_idx on public.employee_call_people (tenant_id, employee_id, created_at, id);
create index employee_call_people_contact_idx on public.employee_call_people (tenant_id, contact_id);
comment on table public.employee_call_people is '2 Dec 2026: the owner''s call list for one employee: a person, their agreement to be phoned, the result of the call. Written only by the functions; removed by the owner, erased with the workspace, removed after 180 days.';
comment on column public.employee_call_people.name is 'PII: the person''s name as the owner typed it or took it from a contact. Erased with the workspace.';
comment on column public.employee_call_people.phone is 'PII: an Indian mobile number, +91 and ten digits. Erased with the workspace. CLEAN-EXEMPT: a strict +91 pattern, written only through the functions';
comment on column public.employee_call_people.phone_key is 'SAFE: a keyed one-way hash of the number (the do-not-call list''s own key), never the number. CLEAN-EXEMPT: a 64-character hash';
comment on column public.employee_call_people.agreed_how is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column public.employee_call_people.agreed_words is 'PII: what the person said when they agreed, as the owner wrote it. Erased with the workspace.';
comment on column public.employee_call_people.result_state is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column public.employee_call_people.result_reply is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column public.employee_call_people.result_note is 'PII: one line the call produced. Erased with the workspace.';
alter table public.employee_call_people enable row level security;
alter table public.employee_call_people force row level security;
revoke all on public.employee_call_people from public, anon, authenticated, service_role;
grant select on public.employee_call_people to authenticated;
create policy employee_call_people_select on public.employee_call_people for select to authenticated
  using (tenant_id = any (((select app.my_tenant_ids_with_role(array['owner', 'admin']::public.app_role[])))::uuid[]));
create trigger employee_call_people_forbid_tenant_id_change before update on public.employee_call_people for each row execute function app.forbid_tenant_id_change();
create trigger audit_employee_call_people after insert or update or delete on public.employee_call_people for each row execute function app.audit_row_change('employee_call_person', 'name,phone,agreed_words,result_note');

insert into erasure.registry (table_name, column_name, scope, strategy, replacement) values
  ('employee_call_people', 'name',         'tenant', 'null', 'erased:1'),
  ('employee_call_people', 'phone',        'tenant', 'null', 'erased:1'),
  ('employee_call_people', 'agreed_words', 'tenant', 'null', 'erased:1'),
  ('employee_call_people', 'result_note',  'tenant', 'null', 'erased:1'),
  ('employee_call_people', 'name',         'sweep',  'substring', 'erased:1'),
  ('employee_call_people', 'phone',        'sweep',  'substring', 'erased:1'),
  ('employee_call_people', 'agreed_words', 'sweep',  'substring', 'erased:1'),
  ('employee_call_people', 'result_note',  'sweep',  'substring', 'erased:1');

-- the goal
create function public.employee_goal_get(p_tenant_id uuid, p_employee_id uuid) returns text
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or p_employee_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return (select g.goal from public.employee_call_goals g where g.tenant_id = p_tenant_id and g.employee_id = p_employee_id);
end;
$$;
revoke all on function public.employee_goal_get(uuid, uuid) from public, anon;
grant execute on function public.employee_goal_get(uuid, uuid) to authenticated;

create function public.employee_goal_set(p_tenant_id uuid, p_employee_id uuid, p_goal text) returns text
language plpgsql
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or p_employee_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if not exists (select 1 from public.ai_employees e where e.tenant_id = p_tenant_id and e.id = p_employee_id) then
    raise exception 'unknown employee' using errcode = '23503';
  end if;
  if p_goal is null then
    delete from public.employee_call_goals where tenant_id = p_tenant_id and employee_id = p_employee_id;
    return null;
  end if;
  if app.goal_refused(p_goal) then
    raise exception 'invalid input' using errcode = '22023';   -- the same best-effort word list as the API (prices, threats, debt, medical or money advice, OTP/ID/bank)
  end if;
  begin
    insert into public.employee_call_goals as g (tenant_id, employee_id, goal, updated_by) values (p_tenant_id, p_employee_id, btrim(p_goal), auth.uid())
    on conflict (tenant_id, employee_id) do update set goal = excluded.goal, updated_by = excluded.updated_by, updated_at = now();
  exception when check_violation then
    raise exception 'invalid input' using errcode = '22023';
  end;
  return btrim(p_goal);
end;
$$;
revoke all on function public.employee_goal_set(uuid, uuid, text) from public, anon;
grant execute on function public.employee_goal_set(uuid, uuid, text) to authenticated;

-- the list (the person's number is shown only as its last four digits)
create function app.employee_call_person_json(p public.employee_call_people) returns jsonb
language sql
stable
set search_path = ''
as $$
  select jsonb_build_object(
    'id', p.id, 'contact_id', p.contact_id, 'name', p.name,
    'phone_hint', case when p.phone ~ '^\+91[6-9][0-9]{9}$' then '••••' || right(p.phone, 4) else null end,
    'agreement', case when p.agreed_how is null and p.agreed_on is null and p.agreed_words is null then null
                      else jsonb_build_object('how', p.agreed_how, 'agreed_on', p.agreed_on, 'words', p.agreed_words) end,
    'do_not_call', p.phone_key is null or app.key_active(p.tenant_id, 'phone', p.phone_key),   -- a number whose key was never checked counts as NOT callable
    'no_phone', p.phone is null,
    'result', case when p.result_state is null then null else jsonb_build_object('state', p.result_state, 'reply', p.result_reply, 'note', p.result_note, 'at', p.result_at) end);
$$;
revoke all on function app.employee_call_person_json(public.employee_call_people) from public, anon, authenticated;

create function public.employee_call_people_list(p_tenant_id uuid, p_employee_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or p_employee_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return coalesce((select jsonb_agg(app.employee_call_person_json(p) order by p.created_at, p.id) from public.employee_call_people p where p.tenant_id = p_tenant_id and p.employee_id = p_employee_id), '[]'::jsonb);
end;
$$;
revoke all on function public.employee_call_people_list(uuid, uuid) from public, anon;
grant execute on function public.employee_call_people_list(uuid, uuid) to authenticated;

-- add one person (a name and an Indian mobile; `p_phone_key` is the keyed hash of the number, which the API computes; a contact may be named so the person is linked to it)
create function public.employee_call_person_add(p_tenant_id uuid, p_employee_id uuid, p_id uuid, p_contact_id uuid, p_name text, p_phone text, p_phone_key text, p_how text, p_agreed_on date, p_words text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v public.employee_call_people;
begin
  if auth.uid() is null or p_tenant_id is null or p_employee_id is null or p_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if not exists (select 1 from public.ai_employees e where e.tenant_id = p_tenant_id and e.id = p_employee_id) then
    raise exception 'unknown employee' using errcode = '23503';
  end if;
  if p_phone is null or p_phone !~ '^\+91[6-9][0-9]{9}$' then
    raise exception 'not an Indian mobile' using errcode = '22023';
  end if;
  if p_phone_key is null or p_phone_key !~ '^[0-9a-f]{64}$' then
    raise exception 'the do-not-call check needs the number''s key' using errcode = '22023';   -- a person with no key would read as "not on the list"
  end if;
  if p_agreed_on is not null and (p_agreed_on > current_date + 1 or p_agreed_on < current_date - 365) then
    raise exception 'the agreement date is in the future or older than a year' using errcode = '22023';
  end if;
  if (select count(*) from public.employee_call_people x where x.tenant_id = p_tenant_id and x.employee_id = p_employee_id) >= 50 then
    raise exception 'too many people' using errcode = '53400';
  end if;
  if p_contact_id is not null and not exists (select 1 from public.contacts c where c.tenant_id = p_tenant_id and c.id = p_contact_id) then
    raise exception 'unknown contact' using errcode = '23503';
  end if;
  begin
    insert into public.employee_call_people (id, tenant_id, employee_id, contact_id, name, phone, phone_key, agreed_how, agreed_on, agreed_words, created_by)
    values (p_id, p_tenant_id, p_employee_id, p_contact_id, btrim(p_name), p_phone, p_phone_key, p_how, p_agreed_on, nullif(btrim(coalesce(p_words, '')), ''), auth.uid())
    returning * into v;
  exception
    when unique_violation then raise exception 'already on the list' using errcode = '23505';
    when check_violation or not_null_violation then raise exception 'invalid input' using errcode = '22023';
  end;
  return app.employee_call_person_json(v);
end;
$$;
revoke all on function public.employee_call_person_add(uuid, uuid, uuid, uuid, text, text, text, text, date, text) from public, anon;
grant execute on function public.employee_call_person_add(uuid, uuid, uuid, uuid, text, text, text, text, date, text) to authenticated;

create function public.employee_call_person_agree(p_tenant_id uuid, p_employee_id uuid, p_id uuid, p_how text, p_agreed_on date, p_words text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v public.employee_call_people;
begin
  if auth.uid() is null or p_tenant_id is null or p_employee_id is null or p_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_agreed_on is not null and (p_agreed_on > current_date + 1 or p_agreed_on < current_date - 365) then
    raise exception 'the agreement date is in the future or older than a year' using errcode = '22023';
  end if;
  begin
    update public.employee_call_people set agreed_how = p_how, agreed_on = p_agreed_on, agreed_words = nullif(btrim(coalesce(p_words, '')), ''), updated_at = now()
     where tenant_id = p_tenant_id and employee_id = p_employee_id and id = p_id returning * into v;
  exception when check_violation then
    raise exception 'invalid input' using errcode = '22023';
  end;
  if not found then
    raise exception 'unknown person' using errcode = '23503';
  end if;
  return app.employee_call_person_json(v);
end;
$$;
revoke all on function public.employee_call_person_agree(uuid, uuid, uuid, text, date, text) from public, anon;
grant execute on function public.employee_call_person_agree(uuid, uuid, uuid, text, date, text) to authenticated;

create function public.employee_call_person_remove(p_tenant_id uuid, p_employee_id uuid, p_id uuid) returns boolean
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_n integer;
begin
  if auth.uid() is null or p_tenant_id is null or p_employee_id is null or p_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  delete from public.employee_call_people where tenant_id = p_tenant_id and employee_id = p_employee_id and id = p_id;
  get diagnostics v_n = row_count;
  return v_n > 0;
end;
$$;
revoke all on function public.employee_call_person_remove(uuid, uuid, uuid) from public, anon;
grant execute on function public.employee_call_person_remove(uuid, uuid, uuid) to authenticated;

-- the worker: nothing stays on a call list past 180 days
create function public.scheduler_purge_call_lists() returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_n integer;
begin
  if auth.uid() is null or not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  delete from public.employee_call_people where created_at < now() - interval '180 days';
  get diagnostics v_n = row_count;
  return jsonb_build_object('call_list_people', v_n);
end;
$$;
revoke all on function public.scheduler_purge_call_lists() from public, anon;
grant execute on function public.scheduler_purge_call_lists() to authenticated;
