-- A list about PEOPLE stays out of calls and WhatsApp replies (25 Dec 2026). The names of every list of a shop are given to the assistant as things it sells (20261231998809); a school's "10th class students" or a shop's "Udhaar list" would be
-- offered to any caller. Now nothing of such a list is read: no name, item, price or range. Nothing new is told, and for every other list the pack is what it was.
-- A list is about people only when
--   (a) its title is: it ENDS in a word for people ("VIP customers", "Hostel students list 2026", "Udhaar book"). "Guest rooms", "Gifts for customers", "Meals 100 members" and "Fees - new students" are goods or prices; "Staff" or
--       "Admissions 2026-27" is about people only without filled prices; or
--   (b) two of its columns are: a person's record (father's name, admission no.; marks, date of birth ...) or a phone beside who it is, or what is owed beside a phone or a name. One column alone never does it.
-- In doubt the list stays.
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

-- Does a title say that the list is about people? 'yes'; 'unless_priced' ("Staff", "Admissions 2026-27": about people, but with filled prices a price list); null: it does not, or it is in doubt. In doubt the list stays:
-- a price list that vanishes from the calls is worse than an odd title that is missed.
create function app.sell_title_of_people(p_name text) returns text
language plpgsql
immutable
set search_path = ''
as $$
declare
  -- one of them: only as the whole title or before a word like "list" ("Customer list"; "Extra guest" is a price)
  c_one    constant text[] := string_to_array('student|pupil|patient|customer|client|member|guest|tenant|applicant|parent|subscriber|resident|inmate|devotee|beneficiary|passenger|vendor|supplier|borrower|debtor|defaulter|vidyarthi|grahak|sadasya|kirayedar|'
                           || 'విద్యార్థి|స్టూడెంట్|రోగి|పేషెంట్|కస్టమర్|ఖాతాదారు|మెంబర్|సభ్యుడు|గెస్ట్|అతిథి|వెండర్|సప్లయర్|ವಿದ್ಯಾರ್ಥಿ|ಸ್ಟೂಡೆಂಟ್|ರೋಗಿ|ಪೇಷೆಂಟ್|ಪೇಷಂಟ್|ಗ್ರಾಹಕ|ಕಸ್ಟಮರ್|ಸದಸ್ಯ|ಮೆಂಬರ್|ಅತಿಥಿ|ಗೆಸ್ಟ್|ಬಾಡಿಗೆದಾರ|ವೆಂಡರ್|ಸಪ್ಲೈಯರ್|स्टूडेंट|पेशेंट|कस्टमर|मेंबर|वेंडर|सप्लायर', '|');
  c_many   constant text[] := string_to_array('vidyarthula|vidyarthigala|customerlu|patientlu|rogula|grahakulu|grahakaru|grahakara|students|pupils|patients|customers|clients|members|guests|tenants|applicants|parents|subscribers|residents|inmates|devotees|beneficiaries|passengers|vendors|suppliers|'
                           || 'vidyarthulu|vidyarthigalu|rogulu|sabhyulu|nivasulu|bhaktulu|prayanikulu|'
                           || 'విద్యార్థులు|విద్యార్థుల|విద్యార్ధులు|విద్యార్ధుల|స్టూడెంట్స్|రోగులు|రోగుల|పేషెంట్లు|పేషెంట్ల|పేషెంట్స్|కస్టమర్లు|కస్టమర్ల|కస్టమర్స్|ఖాతాదారులు|ఖాతాదారుల|సభ్యులు|సభ్యుల|మెంబర్లు|మెంబర్స్|అతిథులు|అతిథుల|గెస్ట్స్|అద్దెదారులు|అద్దెదారుల|తల్లిదండ్రులు|తల్లిదండ్రుల|నివాసులు|నివాసుల|భక్తులు|భక్తుల|లబ్ధిదారులు|లబ్ధిదారుల|ప్రయాణికులు|ప్రయాణికుల|వెండర్లు|వెండర్స్|సప్లయర్లు|సప్లయర్స్|సరఫరాదారులు|సరఫరాదారుల|'
                           || 'छात्र|छात्रा|छात्रों|छात्राओं|छात्राएं|विद्यार्थी|विद्यार्थियों|स्टूडेंट्स|मरीज|मरीज़|मरीजों|मरीज़ों|पेशेंट्स|रोगी|रोगियों|ग्राहक|ग्राहकों|कस्टमर्स|सदस्य|सदस्यों|मेंबर्स|मेहमान|मेहमानों|किरायेदार|किरायेदारों|किराएदार|अभिभावक|अभिभावकों|निवासी|निवासियों|भक्त|भक्तों|लाभार्थी|लाभार्थियों|यात्री|यात्रियों|वेंडर्स|विक्रेता|विक्रेताओं|सप्लायर्स|आपूर्तिकर्ता|'
                           || 'ವಿದ್ಯಾರ್ಥಿಗಳು|ವಿದ್ಯಾರ್ಥಿಗಳ|ಸ್ಟೂಡೆಂಟ್ಸ್|ರೋಗಿಗಳು|ರೋಗಿಗಳ|ಪೇಷೆಂಟ್ಸ್|ಪೇಷಂಟ್ಸ್|ಗ್ರಾಹಕರು|ಗ್ರಾಹಕರ|ಕಸ್ಟಮರ್ಸ್|ಸದಸ್ಯರು|ಸದಸ್ಯರ|ಮೆಂಬರ್ಸ್|ಅತಿಥಿಗಳು|ಅತಿಥಿಗಳ|ಬಾಡಿಗೆದಾರರು|ಬಾಡಿಗೆದಾರರ|ಪೋಷಕರು|ಪೋಷಕರ|ನಿವಾಸಿಗಳು|ನಿವಾಸಿಗಳ|ಭಕ್ತರು|ಭಕ್ತರ|ಫಲಾನುಭವಿಗಳು|ಫಲಾನುಭವಿಗಳ|ಪ್ರಯಾಣಿಕರು|ಪ್ರಯಾಣಿಕರ|ವೆಂಡರ್ಸ್|ಸಪ್ಲೈಯರ್ಸ್|ಪೂರೈಕೆದಾರರು|ಪೂರೈಕೆದಾರರ', '|');
  -- who owes money: a fee word may stand before it ("Fees due", "Fee defaulters")
  c_owes   constant text[] := string_to_array('uddera|udhara|baaki|bakilu|udri|ఉధార్|कर्जदार|लेनदार|देनदार|बकायेदार|defaulters|debtors|borrowers|dues|due|udhaar|udhar|udhari|baki|bakaya|ఉద్దెర|అరువు|బాకీ|బాకీలు|బకాయి|బకాయిలు|బకాయిల|उधार|उधारी|बकाया|बाकी|ಉದ್ರಿ|ಬಾಕಿ', '|');
  -- people, or a thing that is sold: only as the whole title without filled prices, or right behind the words of c_whose
  c_unsure constant text[] := string_to_array('employee|employees|candidate|candidates|trainee|trainees|enquiry|enquiries|inquiries|karmachari|udyogulu|appulu|karz|saala|ఉద్యోగి|ఉద్యోగులు|ఉద్యోగుల|ఎంక్వైరీలు|అప్పుల|कर्मचारी|कर्मचारियों|पूछताछ|ಉದ್ಯೋಗಿ|ಉದ್ಯೋಗಿಗಳು|ಉದ್ಯೋಗಿಗಳ|ಸಾಲದ|leads|khata|khatabook|staff|workers|appointment|appointments|admission|admissions|visitor|visitors|contacts|appu|'
                           || 'సిబ్బంది|స్టాఫ్|లీడ్స్|ఖాతా|అడ్మిషన్|అడ్మిషన్లు|అడ్మిషన్స్|అపాయింట్మెంట్|అపాయింట్మెంట్లు|అపాయింట్మెంట్స్|సందర్శకులు|కాంటాక్ట్స్|అప్పు|అప్పులు|'
                           || 'स्टाफ|लीड्स|खाता|दाखिले|एडमिशन|अपॉइंटमेंट|अपॉइंटमेंट्स|कॉन्टैक्ट्स|कर्ज|कर्ज़|ಸಿಬ್ಬಂದಿ|ಸ್ಟಾಫ್|ಲೀಡ್ಸ್|ಖಾತೆ|ಅಡ್ಮಿಷನ್|ಅಡ್ಮಿಷನ್ಸ್|ಅಪಾಯಿಂಟ್ಮೆಂಟ್|ಅಪಾಯಿಂಟ್ಮೆಂಟ್ಸ್|ಕಾಂಟ್ಯಾಕ್ಟ್ಸ್|ಸಾಲ', '|');
  c_whose  constant text[] := string_to_array('customer|customers|client|clients|udhaar|udhar|udhari|appu|credit|facebook|కస్టమర్|కస్టమర్ల|ఉద్దెర|అప్పు|ग्राहक|ग्राहकों|कस्टमर|उधार|ಗ್ರಾಹಕ|ಗ್ರಾಹಕರ|ಕಸ್ಟಮರ್|ಉದ್ರಿ', '|');
  -- words that say "written down here" or when, and never what is sold: they may follow the word for people
  c_after  constant text[] := string_to_array('list|lists|detail|details|data|database|register|record|records|name|names|info|information|contact|contacts|number|numbers|no|nos|sheet|directory|batch|class|section|new|old|all|current|'
                           || 'jan|january|feb|february|mar|march|apr|april|may|jun|june|jul|july|aug|august|sep|sept|september|oct|october|nov|november|dec|december|'
                           || 'జాబితా|లిస్ట్|లిస్టు|పట్టిక|వివరాలు|పేర్లు|పేరు|నంబర్|నంబర్లు|నెంబర్లు|డేటా|జనవరి|ఫిబ్రవరి|మార్చి|ఏప్రిల్|మే|జూన్|జూలై|ఆగస్టు|ఆగస్ట్|సెప్టెంబర్|అక్టోబర్|నవంబర్|డిసెంబర్|'
                           || 'का|के|की|सूची|लिस्ट|नाम|विवरण|जानकारी|नंबर|डेटा|जनवरी|फरवरी|फ़रवरी|मार्च|अप्रैल|मई|जून|जुलाई|अगस्त|सितंबर|अक्टूबर|अक्तूबर|नवंबर|दिसंबर|'
                           || 'ಪಟ್ಟಿ|ಲಿಸ್ಟ್|ವಿವರ|ವಿವರಗಳು|ಹೆಸರು|ಹೆಸರುಗಳು|ಸಂಖ್ಯೆ|ಸಂಖ್ಯೆಗಳು|ನಂಬರ್|ನಂಬರ್ಗಳು|ಡೇಟಾ|ಜನವರಿ|ಫೆಬ್ರವರಿ|ಮಾರ್ಚ್|ಏಪ್ರಿಲ್|ಮೇ|ಜೂನ್|ಜುಲೈ|ಆಗಸ್ಟ್|ಸೆಪ್ಟೆಂಬರ್|ಅಕ್ಟೋಬರ್|ನವೆಂಬರ್|ಡಿಸೆಂಬರ್', '|');
  c_phone  constant text[] := string_to_array('phone|mobile|whatsapp|ఫోన్|మొబైల్|వాట్సాప్|फोन|फ़ोन|मोबाइल|व्हाट्सएप|ಫೋನ್|ಮೊಬೈಲ್|ವಾಟ್ಸಾಪ್', '|');   -- only before "numbers"
  c_book   constant text[] := string_to_array('book|బుక్|పుస్తకం|बुक|ಬುಕ್', '|');   -- only behind what is owed ("Udhaar book"; "Student book" is a book)
  -- a word of a price table before the word for people ("New members", "Couple members", "Out patients"): with filled prices the list stays
  c_tariff constant text[] := string_to_array('new|old|non|couple|senior|junior|single|double|adult|out|in|day|daily|monthly|yearly|annual|personal|training|trained|temporary|rental|commercial|residential|wholesale|retail|corporate|group|family|wedding|party|కొత్త|పాత|పెళ్లి|హోల్సేల్|नए|नये|पुराने|शादी|थोक|ಹೊಸ|ಹಳೆ|ಮದುವೆ', '|');
  c_fee    constant text[] := string_to_array('fee|fees|payment|payments|ఫీజు|ఫీజులు|ఫీజుల|फीस|फ़ीस|शुल्क|ಶುಲ್ಕ|ಫೀಸ್|ಫೀಸು', '|');
  -- a money or service word before the word for people makes a price list ("Fees - new students", "Health packages patients"), and so do "for" and "extra"
  c_goods  constant text[] := string_to_array('kids|children|for|to|per|by|with|loved|extra|additional|max|maximum|upto|price|prices|pricing|rate|rates|tariff|charge|charges|cost|offer|offers|discount|discounts|deal|deals|scheme|schemes|combo|combos|package|packages|pack|packs|plan|plans|membership|memberships|course|courses|classes|book|books|'
                           || 'uniform|uniforms|kit|kits|room|rooms|hall|halls|stay|meal|meals|catering|food|thali|tiffin|lunch|dinner|breakfast|buffet|menu|ticket|tickets|pass|passes|services|treatments|tests|tours|trips|gifts|bags|shoes|dress|dresses|shirts|wear|products|items|goods|accessories|'
                           || 'ధర|ధరలు|రేటు|రేట్|రేట్లు|ఆఫర్|ఆఫర్లు|డిస్కౌంట్|డిస్కౌంట్లు|తగ్గింపు|ప్యాకేజీ|ప్యాకేజీలు|ప్యాకేజ్|కోర్సులు|క్లాసులు|తరగతులు|పుస్తకాలు|బుక్స్|యూనిఫాం|యూనిఫాంలు|గది|గదులు|రూమ్|రూమ్స్|రూములు|భోజనం|భోజనాలు|మీల్స్|థాలీ|టికెట్లు|సేవలు|కోసం|కు|కి|'
                           || 'दाम|कीमत|क़ीमत|रेट|ऑफर|ऑफ़र|छूट|डिस्काउंट|पैकेज|कोर्स|कोर्सेज|कक्षाएं|क्लासेस|किताब|किताबें|पुस्तकें|यूनिफॉर्म|यूनिफार्म|कमरा|कमरे|रूम|थाली|भोजन|खाना|टिकट|सेवाएं|'
                           || 'ಬೆಲೆ|ಬೆಲೆಗಳು|ದರ|ದರಗಳು|ರೇಟ್|ಆಫರ್|ಆಫರ್ಗಳು|ರಿಯಾಯಿತಿ|ಡಿಸ್ಕೌಂಟ್|ಪ್ಯಾಕೇಜ್|ಪ್ಯಾಕೇಜ್ಗಳು|ಕೋರ್ಸ್ಗಳು|ತರಗತಿಗಳು|ಪುಸ್ತಕ|ಪುಸ್ತಕಗಳು|ಯೂನಿಫಾರ್ಮ್|ಸಮವಸ್ತ್ರ|ಕೊಠಡಿ|ಕೊಠಡಿಗಳು|ರೂಮ್|ರೂಮ್ಗಳು|ಊಟ|ಥಾಲಿ|ಟಿಕೆಟ್|ಸೇವೆಗಳು', '|');
  t text[] := app.sell_words(regexp_replace(p_name, '\([^()]*\)', ' ', 'g'));   -- what is in brackets only narrows it
  i integer := cardinality(t);
  v_listed boolean := false;   -- a word like "list" follows
  v_before text[];
begin
  if array_to_string(t, ' ') ~ '^((all|our|my|new) )?(phone|mobile|whatsapp|contact) (numbers|nos|no|number|list)( list)?$' or array_to_string(t, ' ') in ('whatsapp contacts', 'phone contacts', 'phone book', 'ఫోన్ నంబర్లు', 'ఫోన్ నంబర్', 'కాంటాక్ట్ లిస్ట్', 'फोन नंबर', 'फ़ोन नंबर', 'संपर्क सूची', 'ಫೋನ್ ನಂಬರ್', 'ಫೋನ್ ನಂಬರ್ಗಳು') then
    return 'unless_priced';   -- (a shop may sell fancy numbers)
  end if;
  if array_to_string(t, ' ') ~ '\m((fee|fees|payment|payments) pending|pending (fee|fees|payment|payments))( list)?$' then
    return 'yes';
  end if;
  for k in 2 .. i - 1 loop   -- "Students of 10th class", "Customers from the village": what follows only narrows it
    if t[k] in ('of', 'from', 'in', 'at', 'who') and (t[k - 1] = any (c_many) or t[k - 1] = any (c_owes)) then
      i := k - 1;
      exit;
    end if;
  end loop;
  while i > 1 and (t[i] = any (c_after) or t[i] ~ '^[0-9०-९౦-౯೦-೯]+(st|nd|rd|th)?$' or (v_listed or t[i - 1] = any (c_many)) and t[i] = any (c_phone) or t[i] = any (c_book) and t[i - 1] = any (c_owes || c_unsure || array['credit', 'customer']))
        and not (t[i] = 'contacts' and t[i - 1] <> all (c_one || c_many)) loop
    v_listed := v_listed or t[i] !~ '^[0-9०-९౦-౯೦-೯]' and t[i] not in ('new', 'old', 'all', 'current', 'class', 'section', 'batch');
    i := i - 1;
  end loop;
  v_before := t[1:i - 1];
  if t[i] = 'credit' and i = 1 and v_listed then
    return 'yes';   -- "Credit list": who owes money; "Credit cards" are a thing
  end if;
  if i > 1 and t[i - 1] ~ '^[0-9०-९౦-౯೦-೯]+$' and not (i > 2 and t[i - 2] in ('class', 'std', 'standard', 'grade', 'batch', 'section', 'group', 'year', 'తరగతి', 'క్లాస్', 'బ్యాచ్', 'कक्षा', 'क्लास', 'बैच', 'ತರಗತಿ', 'ಕ್ಲಾಸ್', 'ಬ್ಯಾಚ್')) then
    return null;   -- "Meals 100 members", "Rooms 2 guests": a size
  end if;
  if v_before && c_goods or i > 1 and t[i - 1] ~ '^[a-z]{3,}s$' and t[i - 1] <> all (c_many || c_fee) and t[i - 1] not in ('class', 'sales', 'business', 'previous') then
    return null;   -- (also "Laptops students", "Flats tenants": things in the plural stand right before)
  end if;
  if i = 1 and t[i] in ('baki', 'baaki', 'बाकी') then
    return 'unless_priced';   -- (also "the rest")
  end if;
  if t[i] = any (c_owes) then
    return case when t[i] <> 'due' or v_listed or v_before && c_fee or v_before && array['amount', 'balance'] then 'yes' end;
  end if;
  if v_before && c_fee then
    return null;
  end if;
  if t[i] = any (c_many) or t[i] = any (c_one) and (i = 1 or v_listed) then
    return case when v_before && c_tariff then 'unless_priced' else 'yes' end;
  end if;
  if t[i] = any (c_unsure) or t[i] = 'lead' and v_listed then
    return case when i = 1 then 'unless_priced' when i = 2 and (t[1] = any (c_whose) or t[2] = 'contacts' and t[1] = any (c_one || c_many)) then 'yes' end;
  end if;
  return null;
end;
$$;
revoke all on function app.sell_title_of_people(text) from public, anon, authenticated, service_role;

-- What a column says about a person: 'parent' (father's name: many forms ask for both parents, so the two together say nothing), 'id' (admission no., roll no., patient id), 'who' (a person's name or number), 'reach' (a phone number of nobody in particular), 'record' (marks, attendance,
-- date of birth ...), 'owes' (what a person still has to pay), 'name' (a plain "Name"),
-- 'gov' (Aadhaar, PAN, passport number), 'card' (the same without "number": many services ask for it), 'rx' (a prescription), 'pay' (salary), 'wage' (wages, or a salary per day) or null.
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
  c_parent constant text[] := string_to_array('father name|fathers name|mother name|mothers name|guardian name|parent name|parents name|తండ్రి పేరు|తల్లి పేరు|पिता का नाम|माता का नाम|पिता नाम|ತಂದೆಯ ಹೆಸರು|ತಾಯಿಯ ಹೆಸರು|ತಂದೆ ಹೆಸರು', '|');
  c_id     constant text[] := string_to_array('admission no|admission number|admission id|roll no|roll number|enrollment no|enrolment no|uhid|op no|ip no|'
                           || 'patient id|membership no|membership number|అడ్మిషన్ నంబర్|రోల్ నంబర్|एडमिशन नंबर|रोल नंबर|ಅಡ್ಮಿಷನ್ ನಂಬರ್|ರೋಲ್ ನಂಬರ್', '|');
  c_record constant text[] := string_to_array('marks|marks obtained|attendance|date of birth|birth date|dob|d o b|diagnosis|medical history|fee paid|fees paid|last visit|home address|'
                           || 'మార్కులు|హాజరు|పుట్టిన తేదీ|अंक|मार्क्स|हाजिरी|हाज़िरी|उपस्थिति|जन्म तिथि|जन्मतिथि|जन्म तारीख|ಅಂಕಗಳು|ಹಾಜರಾತಿ|ಹುಟ್ಟಿದ ದಿನಾಂಕ|ಜನ್ಮ ದಿನಾಂಕ', '|');
  c_owes   constant text[] := string_to_array('due|dues|fee pending|fees pending|pending amount|pending fee|pending fees|udhaar|udhar|udhari|baki|bakaya|credit amount|బకాయి|బాకీ|ఉద్దెర|बकाया|बाकी|उधार|उधारी|ಬಾಕಿ|ಉದ್ರಿ', '|');
  -- nobody sells these: beside a person's name they close a list, also one with prices
  c_gov    constant text[] := string_to_array('aadhaar no|aadhaar number|aadhar no|aadhar number|aadhaar card no|aadhaar card number|pan no|pan number|pan card no|pan card number|passport no|passport number|voter id no|voter id number|ఆధార్ నంబర్|పాన్ నంబర్|పాస్పోర్ట్ నంబర్|आधार नंबर|पैन नंबर|पासपोर्ट नंबर|ಆಧಾರ್ ನಂಬರ್|ಆಧಾರ್ ಸಂಖ್ಯೆ|ಪ್ಯಾನ್ ನಂಬರ್|ಪಾಸ್ಪೋರ್ಟ್ ನಂಬರ್', '|');
  c_pay    constant text[] := string_to_array('salary|salaries|జీతం|జీతాలు|వేతనం|वेतन|सैलरी|तनख्वाह|तनख़्वाह|ಸಂಬಳ|ವೇತನ', '|');
  c_wage   constant text[] := string_to_array('wage|wages|కూలీ|मजदूरी|ಕೂಲಿ', '|');
  c_rx     constant text[] := string_to_array('prescription|prescriptions|ప్రిస్క్రిప్షన్|प्रिस्क्रिप्शन|ಪ್ರಿಸ್ಕ್ರಿಪ್ಷನ್', '|');
begin
  if g && array['proof', 'proofs', 'document', 'documents'] or g && array['date'] and not g && array['date of birth', 'birth date'] then
    return null;   -- (what to bring, and "Due date")
  end if;
  if g && c_owes and p_type in ('text', 'number', 'rupees') and not g && array['per', 'required', 'max', 'maximum', 'min', 'minimum'] then
    return 'owes';   -- (also "Total due")
  end if;
  if p_type in ('text', 'number', 'rupees') and not g && array['required', 'needed', 'accepted', 'min', 'minimum', 'max', 'maximum', 'range', 'limit', 'type', 'loan', 'expected', 'service', 'fee', 'fees', 'charge', 'charges'] then
    if g && c_gov then
      return 'gov';
    elsif array_to_string(t, ' ') in ('aadhaar', 'aadhar', 'aadhaar card', 'aadhar card', 'pan card', 'passport', 'voter id', 'ఆధార్', 'ఆధార్ కార్డ్', 'పాన్ కార్డ్', 'పాస్పోర్ట్', 'आधार', 'आधार कार्ड', 'पैन कार्ड', 'पासपोर्ट', 'ಆಧಾರ್', 'ಆಧಾರ್ ಕಾರ್ಡ್', 'ಪ್ಯಾನ್ ಕಾರ್ಡ್', 'ಪಾಸ್ಪೋರ್ಟ್') then
      return 'card';
    elsif g && c_wage or g && c_pay then
      return case when g && c_wage or g && array['day', 'daily', 'per', 'hour', 'hourly', 'రోజు', 'दिन', 'दैनिक', 'ದಿನ'] then 'wage' else 'pay' end;
    elsif g && c_rx and p_type = 'text' then
      return 'rx';
    end if;
  end if;
  if g && c_not then
    return null;
  end if;
  if p_type in ('text', 'number') then
    if g && c_parent or array_to_string(t, ' ') in ('father', 'mother', 'తండ్రి', 'తల్లి', 'पिता', 'माता', 'ತಂದೆ', 'ತಾಯಿ') then
      return 'parent';
    end if;
    if g && c_id then
      return 'id';
    end if;
    if g && c_person and g && c_name then   -- ("Customer" alone may say whom it was made for)
      return 'who';
    end if;
  end if;
  if g && c_record and p_type not in ('photo', 'link') then
    return 'record';
  end if;
  if p_type = 'text' and array_to_string(t, ' ') in ('name', 'full name', 'పేరు', 'नाम', 'पूरा नाम', 'ಹೆಸರು') then
    return 'name';
  end if;
  if p_type in ('text', 'number') and g && array['phone', 'mobile', 'whatsapp', 'contact no', 'contact number', 'ఫోన్', 'మొబైల్', 'फोन', 'फ़ोन', 'मोबाइल', 'ಫೋನ್', 'ಮೊಬೈಲ್'] then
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
   cross join lateral (select app.sell_title_of_people(l.name) as title offset 0) x
   cross join lateral (select count(*) filter (where k.k = 'id') as ids, count(*) filter (where k.k = 'parent') as parents, count(*) filter (where k.k = 'who') as who, count(*) filter (where k.k = 'reach') as reach, count(*) filter (where k.k = 'record') as records, count(*) filter (where k.k = 'owes') as owes, count(*) filter (where k.k = 'name') as names, count(*) filter (where k.k = 'gov') as gov, count(*) filter (where k.k = 'card') as cards, count(*) filter (where k.k = 'pay') as pay, count(*) filter (where k.k = 'wage') as wages, count(*) filter (where k.k = 'rx') as rx
                         from (select app.sell_column_of_person(c.label, c.type) as k from public.sell_list_columns c where c.tenant_id = p_tenant and c.list_id = l.id and c.removed_at is null offset 0) k) n   -- (offset 0: the rule runs once per column, not once per count)
   where l.tenant_id = p_tenant and l.removed_at is null
     and (x.title = 'yes'
          or x.title = 'unless_priced' and not exists (select 1 from public.sell_list_columns c join public.sell_list_rows r on r.tenant_id = p_tenant and r.list_id = l.id and r.removed_at is null and r.active
                                                        where c.tenant_id = p_tenant and c.list_id = l.id and c.removed_at is null and c.role = 'price' and (r.cells ->> c.key) ~ '[1-9]')
          or n.ids >= 2 or n.ids + least(n.parents, 1) > 0 and n.who + n.reach + n.records + n.owes > 0 or n.ids > 0 and n.parents > 0 or n.who > 0 and n.reach + n.records + n.owes > 0 or n.owes > 0 and n.reach + n.names > 0
          or n.who > 0 and n.gov + n.cards + n.pay + n.wages + n.rx > 0 or n.names > 0 and n.gov > 0
          -- the whole title is our own staff: "Security staff" and "Skilled workers" are what an agency offers
          or n.pay > 0 and array_to_string(app.sell_words(l.name), ' ') ~ '^((our|my|మా|हमारे|हमारा|ನಮ್ಮ) )?(staff|employees?|సిబ్బంది|స్టాఫ్|ఉద్యోగులు|ఉద్యోగుల|स्टाफ|कर्मचारी|कर्मचारियों|ಸಿಬ್ಬಂದಿ|ಸ್ಟಾಫ್|ಉದ್ಯೋಗಿಗಳು|ಉದ್ಯೋಗಿಗಳ)( (की|के|का))?( (list|details|salary|salaries|జాబితా|లిస్ట్|లిస్టు|వివరాలు|జీతం|జీతాలు|सूची|लिस्ट|विवरण|वेतन|सैलरी|ಪಟ್ಟಿ|ಲಿಸ್ಟ್|ವಿವರ|ವಿವರಗಳು|ಸಂಬಳ|ವೇತನ))*( [0-9]+)*$')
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
