-- A list about PEOPLE stays out of calls and WhatsApp replies (25 Dec 2026). The names of every list of a shop are given to the assistant as things it sells (20261231998809); a school's "10th class students" or a shop's "Udhaar list" would be
-- offered to any caller. Now nothing of such a list is read: no name, item, price or range. Nothing new is told, and for every other list the pack is what it was.
-- A list is about people only when
--   (a) its title is: the title ENDS in a word for people ("VIP customers", "Hostel students list 2026", "Students (hostel)"); "Guest rooms", "Student kits" and "Gifts for customers" do not; or
--   (b) a column that records a person (father's name, admission no., patient id; marks, attendance, amount due, date of birth ...) stands beside ANOTHER column that says who: a person's name, number or id. One column alone never does it.
-- PATCHES of the live definitions of the four readers: each stops unless its line is there exactly once. No table, row or right changes. Way back: the reverse replaces, then drop the functions.

-- a title or label as single lower-case words; "father's" is "father", joiners and punctuation go, the vowel signs of the Indian scripts stay (the word lists of this file are written in NFC)
create function app.sell_words(p text) returns text[]
language sql
immutable
set search_path = ''
as $$
  select string_to_array(btrim(regexp_replace(regexp_replace(regexp_replace(replace(replace(lower(normalize(coalesce(p, ''), NFC)), U&'\200C', ''), U&'\200D', ''), '[''’`]s?\M', '', 'g'), '[][(){}<>.,;:/\\|_*#&+"''’`~!?=@%–—-]+', ' ', 'g'), '\s+', ' ', 'g')), ' ')
$$;
revoke all on function app.sell_words(text) from public, anon, authenticated, service_role;

create function app.sell_title_is_people(p_name text) returns boolean
language plpgsql
immutable
set search_path = ''
as $$
declare
  c_people constant text[] := string_to_array('student|students|pupil|pupils|patient|patients|customer|customers|client|clients|member|members|guest|guests|tenant|tenants|staff|employee|employees|worker|workers|candidate|candidates|applicant|applicants|trainee|trainees|parent|parents|'
                           || 'subscriber|subscribers|visitor|visitors|lead|leads|enquiry|enquiries|inquiries|admission|admissions|appointments|contacts|debtors|defaulters|dues|udhaar|udhar|udhari|khata|baki|bakaya|'
                           || 'vidyarthi|vidyarthulu|vidyarthigalu|rogulu|mareez|grahak|sabhyulu|sadasya|udyogulu|karmachari|kirayedar|'
                           || 'విద్యార్థి|విద్యార్థులు|విద్యార్థుల|విద్యార్ధులు|విద్యార్ధుల|స్టూడెంట్|స్టూడెంట్స్|రోగులు|రోగుల|పేషెంట్లు|పేషెంట్ల|పేషెంట్స్|కస్టమర్లు|కస్టమర్ల|కస్టమర్స్|ఖాతాదారులు|ఖాతాదారుల|సభ్యులు|సభ్యుల|మెంబర్లు|మెంబర్స్|అతిథులు|అతిథుల|గెస్ట్స్|అద్దెదారులు|అద్దెదారుల|సిబ్బంది|స్టాఫ్|ఉద్యోగులు|ఉద్యోగుల|సందర్శకులు|లీడ్స్|అడ్మిషన్లు|అడ్మిషన్స్|అపాయింట్‌మెంట్లు|అపాయింట్మెంట్లు|అపాయింట్మెంట్స్|కాంటాక్ట్స్|తల్లిదండ్రులు|తల్లిదండ్రుల|ఉద్దెర|అరువు|బకాయిలు|బకాయిల|ఖాతా|'
                           || 'छात्र|छात्रा|छात्रों|छात्राओं|छात्राएं|विद्यार्थी|विद्यार्थियों|स्टूडेंट|स्टूडेंट्स|मरीज|मरीज़|मरीजों|मरीज़ों|पेशेंट|पेशेंट्स|रोगी|रोगियों|ग्राहक|ग्राहकों|कस्टमर|कस्टमर्स|सदस्य|सदस्यों|मेंबर|मेंबर्स|मेहमान|मेहमानों|किरायेदार|किरायेदारों|किराएदार|कर्मचारी|कर्मचारियों|स्टाफ|लीड्स|दाखिले|एडमिशन|अपॉइंटमेंट|अपॉइंटमेंट्स|कॉन्टैक्ट्स|अभिभावक|अभिभावकों|उधार|उधारी|खाता|बकाया|'
                           || 'ವಿದ್ಯಾರ್ಥಿ|ವಿದ್ಯಾರ್ಥಿಗಳು|ವಿದ್ಯಾರ್ಥಿಗಳ|ಸ್ಟೂಡೆಂಟ್ಸ್|ರೋಗಿಗಳು|ರೋಗಿಗಳ|ಪೇಷೆಂಟ್ಸ್|ಪೇಷಂಟ್ಸ್|ಗ್ರಾಹಕರು|ಗ್ರಾಹಕರ|ಕಸ್ಟಮರ್ಸ್|ಸದಸ್ಯರು|ಸದಸ್ಯರ|ಮೆಂಬರ್ಸ್|ಅತಿಥಿಗಳು|ಅತಿಥಿಗಳ|ಬಾಡಿಗೆದಾರರು|ಬಾಡಿಗೆದಾರರ|ಸಿಬ್ಬಂದಿ|ಸ್ಟಾಫ್|ಉದ್ಯೋಗಿಗಳು|ಉದ್ಯೋಗಿಗಳ|ಲೀಡ್ಸ್|ಅಡ್ಮಿಷನ್ಸ್|ಅಪಾಯಿಂಟ್ಮೆಂಟ್ಸ್|ಕಾಂಟ್ಯಾಕ್ಟ್ಸ್|ಪೋಷಕರು|ಪೋಷಕರ|ಉದ್ರಿ|ಬಾಕಿ|ಖಾತೆ', '|');
  -- words that say "written down here" and never what is sold: they may follow the word for people
  c_after  constant text[] := string_to_array('list|lists|detail|details|data|database|register|record|records|name|names|info|information|contact|contacts|number|numbers|phone|no|nos|sheet|directory|batch|class|section|new|old|all|current|'
                           || 'జాబితా|లిస్ట్|లిస్టు|పట్టిక|వివరాలు|పేర్లు|నంబర్లు|డేటా|का|के|की|सूची|लिस्ट|नाम|विवरण|जानकारी|नंबर|डेटा|ಪಟ್ಟಿ|ಲಿಸ್ಟ್|ವಿವರ|ವಿವರಗಳು|ಹೆಸರು|ಹೆಸರುಗಳು|ಸಂಖ್ಯೆ|ಡೇಟಾ', '|');
  c_for    constant text[] := string_to_array('for|to|per|by|with|loved', '|');   -- "Gifts for customers", "Courses for students": something for them
  t text[];
  i integer;
begin
  t := app.sell_words(regexp_replace(p_name, '\([^()]*\)', ' ', 'g'));   -- what is in brackets only narrows it
  i := cardinality(t);
  -- "Students of 10th class", "Customers from the village": what follows only narrows it too
  for k in 2 .. i - 1 loop
    if t[k] in ('of', 'from', 'in', 'at', 'who') and t[k - 1] = any (c_people) then
      i := k - 1;
      exit;
    end if;
  end loop;
  if i >= 2 and (t[i - 1] = 'credit' and t[i] in ('list', 'register', 'book') or t[i - 1] in ('contact', 'appointment') and t[i] in ('list', 'register')) then
    return true;   -- who owes money, whom to call, who comes when; "Credit cards" and "Contact lenses" are things
  end if;
  while i > 1 and (t[i] = any (c_after) or t[i] ~ '^[0-9]+(st|nd|rd|th)?$') and not (t[i] = any (c_people) and t[i - 1] <> all (c_people)) loop
    i := i - 1;
  end loop;
  return i >= 1 and t[i] = any (c_people) and not t[1:i] && c_for;
end;
$$;
revoke all on function app.sell_title_is_people(text) from public, anon, authenticated, service_role;

-- What a column says about a person: 'id' (is itself a person's record AND says who: father's name, admission no., patient id), 'who' (a person's name or number), 'reach' (a phone number of nobody in particular), 'record' (marks, attendance,
-- amount due, date of birth ...) or null.
create function app.sell_column_of_person(p_label text, p_type text) returns text
language plpgsql
immutable
set search_path = ''
as $$
declare
  t text[] := app.sell_words(p_label);
  g text[] := array(select array_to_string(t[i:i + n], ' ') from generate_subscripts(t, 1) i, generate_series(0, 2) n where i + n <= cardinality(t));   -- every word, and every two and three in a row
  -- "Customer care number", "Student discount code", "Max marks", "Attendance required": not about one person
  c_not    constant text[] := string_to_array('care|support|service|helpline|review|reviews|rating|discount|offer|price|max|maximum|min|minimum|total|passing|pass|cut off|required|per|type|types|limit|allowed|capacity|favourite|only|entry|కేర్|సపోర్ట్|గరిష్ట|केयर|सपोर्ट|अधिकतम|कुल|ಕೇರ್|ಗರಿಷ್ಠ|ಒಟ್ಟು', '|');
  c_person constant text[] := string_to_array('student|patient|customer|client|member|guest|tenant|employee|candidate|applicant|trainee|pupil|subscriber|visitor|విద్యార్థి|స్టూడెంట్|రోగి|పేషెంట్|కస్టమర్|సభ్యుని|మెంబర్|छात्र|विद्यार्थी|स्टूडेंट|मरीज|मरीज़|पेशेंट|ग्राहक|कस्टमर|सदस्य|मेंबर|किरायेदार|ವಿದ್ಯಾರ್ಥಿ|ಸ್ಟೂಡೆಂಟ್|ರೋಗಿ|ಪೇಷೆಂಟ್|ಗ್ರಾಹಕ|ಗ್ರಾಹಕರ|ಕಸ್ಟಮರ್|ಸದಸ್ಯ|ಸದಸ್ಯರ|ಮೆಂಬರ್', '|');
  c_name   constant text[] := string_to_array('name|names|number|no|phone|mobile|contact|whatsapp|పేరు|నంబర్|ఫోన్|మొబైల్|नाम|नंबर|फोन|फ़ोन|मोबाइल|ಹೆಸರು|ನಂಬರ್|ಸಂಖ್ಯೆ|ಫೋನ್|ಮೊಬೈಲ್', '|');
  c_id     constant text[] := string_to_array('father name|fathers name|mother name|mothers name|guardian name|parent name|parents name|husband name|admission no|admission number|admission id|roll no|roll number|enrollment no|enrolment no|uhid|op no|ip no|aadhaar|aadhaar no|aadhaar number|aadhar no|aadhar number|'
                           || 'student id|patient id|customer id|member id|membership no|membership number|employee id|tenant id|తండ్రి పేరు|తల్లి పేరు|అడ్మిషన్ నంబర్|రోల్ నంబర్|ఆధార్|ఆధార్ నంబర్|पिता का नाम|माता का नाम|पिता नाम|एडमिशन नंबर|रोल नंबर|आधार|आधार नंबर|ತಂದೆಯ ಹೆಸರು|ತಾಯಿಯ ಹೆಸರು|ತಂದೆ ಹೆಸರು|ಅಡ್ಮಿಷನ್ ನಂಬರ್|ರೋಲ್ ನಂಬರ್|ಆಧಾರ್|ಆಧಾರ್ ಸಂಖ್ಯೆ', '|');
  c_record constant text[] := string_to_array('marks|marks obtained|attendance|date of birth|birth date|dob|d o b|diagnosis|prescription|medical history|due|dues|due amount|amount due|fee due|fees due|fee pending|fees pending|fee paid|fees paid|pending amount|balance|balance amount|balance due|udhaar|udhar|credit amount|last visit|home address|'
                           || 'మార్కులు|హాజరు|పుట్టిన తేదీ|బకాయి|బాకీ|ఉద్దెర|अंक|मार्क्स|हाजिरी|हाज़िरी|उपस्थिति|जन्म तिथि|जन्मतिथि|जन्म तारीख|बकाया|उधार|ಅಂಕಗಳು|ಹಾಜರಾತಿ|ಹುಟ್ಟಿದ ದಿನಾಂಕ|ಜನ್ಮ ದಿನಾಂಕ|ಬಾಕಿ|ಉದ್ರಿ', '|');
begin
  if g && c_not then
    return null;
  end if;
  if p_type in ('text', 'number') then
    if g && c_id then
      return 'id';
    end if;
    if g && c_person and (g && c_name or cardinality(t) = 1 and p_type = 'text') then
      return 'who';
    end if;
  end if;
  if g && c_record and p_type not in ('photo', 'link') then
    return 'record';
  end if;
  if p_type in ('text', 'number') and g && array['phone', 'mobile', 'whatsapp', 'ఫోన్', 'మొబైల్', 'फोन', 'फ़ोन', 'मोबाइल', 'ಫೋನ್', 'ಮೊಬೈಲ್'] then
    return 'reach';
  end if;
  return null;
end;
$$;
revoke all on function app.sell_column_of_person(text, text) from public, anon, authenticated, service_role;

create function app.sell_people_lists(p_tenant uuid) returns uuid[]
language sql
stable
security definer
set search_path = ''
as $$
  select coalesce(array_agg(l.id), '{}'::uuid[])
    from public.sell_lists l
   cross join lateral (select count(*) filter (where k = 'id') as ids, count(*) filter (where k = 'who') as who, count(*) filter (where k = 'reach') as reach, count(*) filter (where k = 'record') as records
                         from (select app.sell_column_of_person(c.label, c.type) as k from public.sell_list_columns c where c.tenant_id = p_tenant and c.list_id = l.id and c.removed_at is null) x) n
   where l.tenant_id = p_tenant and l.removed_at is null
     and (app.sell_title_is_people(l.name) or n.ids >= 2 or n.ids = 1 and n.who + n.reach + n.records > 0 or n.records > 0 and n.who > 0)
$$;
revoke all on function app.sell_people_lists(uuid) from public, anon, authenticated, service_role;

do $patch$
declare
  p record;
  v_def text;
begin
  for p in select * from (values
    ('app.phone_exact_prices(uuid,integer)', 'l.id = r.list_id and l.removed_at is null'),
    ('app.phone_price_ranges(uuid,integer)', 'l.id = r.list_id and l.removed_at is null'),
    ('app.phone_list_names(uuid,integer)', 'l.id = i.list_id and l.removed_at is null'),
    ('public.phone_fact_pack(uuid)', 'l.id = r.list_id and l.removed_at is null')) t (fn, was)
  loop
    v_def := pg_get_functiondef(p.fn::regprocedure);
    if (length(v_def) - length(replace(v_def, p.was, ''))) / length(p.was) <> 1 then
      raise exception '% has changed: the people-list patch no longer fits', p.fn;
    end if;
    execute replace(v_def, p.was, p.was || ' and l.id <> all ((select app.sell_people_lists(p_tenant_id))::uuid[])');   -- (worked out once a call, not once a row)
  end loop;
end;
$patch$;
