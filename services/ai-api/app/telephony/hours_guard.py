"""What a call says about opening hours, made safe (24 Dec 2026, second version after an independent review: word lists of WRONG sentences are never complete).

A. The caller clearly asks about the hours or a day ("are you open at 9 PM?", "ఆదివారం ఓపెన్ ఉంటుందా?"): CODE answers (`answer`), worked out from the saved week and the closed dates, yes or no first. The model's own sentences about the
   hours are not judged, they are left out; its other sentences (price, stock, a visit) stay.
B. Every other turn is distrusted: a clock time in a clause must be a saved opening or closing time in its right place and half of the day, a free time of the calendar, a time of the notes beside its own label (lunch, a festival), or lie
   inside the open hours where it is a visit or the caller's own time. A day called open or closed must be so. A clause that names ANOTHER subject itself (the tailor, a delivery, another branch, an order) is left alone; a harmless word
   elsewhere never switches the check off.

Only the wrong clause is replaced, the rest is kept, and nothing is joined onto a half-spoken sentence. Pure, except for the clock. The te, hi and kn sentences are DRAFTS for a native reader."""

# ruff: noqa: E501
from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from typing import Any

from app.telephony import clock_words
from app.telephony.clock_words import Time, nfc
from app.telephony.shop_hours import (
    _ASKS,
    _DAYS,
    _DODGE,
    _TODAY,
    _TOMORROW,
    IST,
    ShopHours,
    _sentences,
    on_date,
    on_day,
)

_L = clock_words._LET
_B, _E = rf"(?<!{_L})", rf"(?!{_L})"


def _rx(*parts: str) -> re.Pattern[str]:
    return re.compile(nfc("|".join(parts)), re.IGNORECASE)


# ------------------------------------------------------------------------------------------------ days
_DAY_WORDS: tuple[tuple[str, ...], ...] = (
    ("monday", "సోమవారం", "మండే", "सोमवार", "मंडे", "ಸೋಮವಾರ", "ಮಂಡೇ"), ("tuesday", "మంగళవారం", "ట్యూస్డే", "ట్యూజ్డే", "मंगलवार", "ट्यूसडे", "ಮಂಗಳವಾರ"), ("wednesday", "బుధవారం", "వెడ్నెస్డే", "बुधवार", "ಬುಧವಾರ"),
    ("thursday", "గురువారం", "థర్స్డే", "गुरुवार", "गुरूवार", "बृहस्पतिवार", "ಗುರುವಾರ"), ("friday", "శుక్రవారం", "ఫ్రైడే", "शुक्रवार", "फ्राइडे", "ಶುಕ್ರವಾರ", "ಫ್ರೈಡೇ"), ("saturday", "శనివారం", "సాటర్డే", "शनिवार", "सैटरडे", "ಶನಿವಾರ", "ಸ್ಯಾಟರ್ಡೇ"),
    ("sunday", "ఆదివారం", "సండే", "रविवार", "इतवार", "संडे", "ಭಾನುವಾರ", "ಸಂಡೇ"),
)
_DAY = re.compile("|".join(f"(?P<d{i}>{'|'.join(words)})" for i, words in enumerate(_DAY_WORDS)), re.IGNORECASE)
_DAY_RANGE = re.compile(r"^(?:s|ల)?\s*(?:to|till|until|through|-|–|నుంచి|నుండి|से|ದಿಂದ|ರಿಂದ)\s*$", re.IGNORECASE)
_EVERY_DAY = _rx(r"every\s*day|all (?:the )?days|all week|seven days|7 days|24/7|daily|any day|every weekend|throughout the week", "ప్రతి\\s*రోజ|రోజూ|అన్ని రోజులు|ఏ రోజైనా|వారమంతా|డైలీ|ఏడు రోజుల", "हर दिन|हर रोज|रोज़|रोज\\b|रोजाना|सातों दिन|किसी भी दिन|डेली", "ಪ್ರತಿದಿನ|ಪ್ರತಿ ದಿನ|ದಿನಾ|ಎಲ್ಲಾ ದಿನ|ಯಾವ ದಿನ ಬೇಕಾದ|ಏಳು ದಿನ")
_MANY = _rx(r"(?:mon|tues|wednes|thurs|fri|satur|sun)days\b|\bevery\b|\beach\b", "ప్రతి", "हर\\s", "ಪ್ರತಿ")   # "on Fridays": the day in general, not the next one
_NEXT_WEEK = _rx(r"\bnext\b", "వచ్చే|నెక్స్ట్", "अगले|नेक्स्ट", "ಮುಂದಿನ|ನೆಕ್ಸ್ಟ್")
_IS_TODAY = _rx(r"\btoday\b|\btonight\b|this evening|this morning|this afternoon", "ఈ\\s*రోజు|ఇవాళ|ఇవ్వాళ|ఈరోజు", f"{_B}आज{_E}", "ಇವತ್ತು|ಇಂದು")
_IS_TOMORROW = _rx(r"(?<!day after )\btomorrow\b", "(?<!ఎల్లుం)రేపు", f"{_B}कल{_E}", "(?<!ನಾ)ನಾಳೆ")
_IS_DAY_AFTER = _rx(r"day after tomorrow", "ఎల్లుండి", f"{_B}परसों{_E}", "ನಾಡಿದ್ದು|ನಾಳಿದ್ದು")
_EXCEPT = _rx(r"\bexcept\b|\bother than\b|\bapart from\b|\bexcluding\b|\bbut (?:not |on )?(?=(?:mon|tues|wednes|thurs|fri|satur|sun)day)|\bbut not\b", "తప్ప|కాకుండా|మినహా", "छोड़कर|के अलावा|को छोड़", "ಬಿಟ್ಟು|ಹೊರತು")
_OTHER_DAYS = _rx(r"\bother\b|\brest\b|\bremaining\b", "మిగతా|మిగిలిన", "बाकी", "ಉಳಿದ|ಬೇರೆ")
_NOW = _rx(r"\b(?:right )?now\b|at the moment|currently", "ఇప్పుడు|ఇప్పటి", f"{_B}अभी{_E}|इस वक्त|इस समय", "ಈಗ|ಇವಾಗ")

# ------------------------------------------------------------------------------------------------ what a clause says about the shop
_OPENS = _rx(r"\bopens\b|\b(?:we|shop|store|showroom|to|will|we'll|we’ll|usually|always|only|normally|generally|doors)\s+(?:also |usually |normally |always |only )?open\b|\bopening\b|\b(?:shop|store|we|showroom|day)\s+(?:starts?|begins?)\b",
             "తెరుస్తా|తెరుచుకుం|తెరుచుకొ|తీస్తాం|తీస్తారు|(?:ఓపెన్|open)\\s*(?:చేస్తా|అవుతు|అవ్వు)", "खुलत|खुल जात|खोलत|खोल देत|खुलेग|खोलेंग|(?:ओपन|open)\\s*(?:होत|हो जात|करत)", "ತೆರೆಯು|ತೆರೀ|ತೆಗೆಯು|ತೆಗೀ|ತೆಗಿತ|ತೆಗಿಯ|(?:ಓಪನ್|open)\\s*(?:ಮಾಡ|ಆಗ)")
_STATE = _rx(r"\bopen\b|\b(?:timings?|opening hours|business hours|working hours|shop hours|hours)\b|\b(?:we|shop|store)\s+(?:also\s+)?(?:work|run|operate)\b|\bwe(?:'re|’re| are| will be|'ll be)\s+(?:here|there|available|working)\b|round the clock",
             "తెరిచ|తెరచి|ఓపెన|టైమింగ్|(?:షాప్|షాపు|దుకాణం|shop)\\s+(?:కూడా\\s+)?(?:ఉంటుంది|ఉంటది|ఉంది|ఉంటాం)|(?:వారం|డే|day|రేపు|ఈ రోజు|రోజూ|కూడా)\\s+(?:కూడా\\s+)?(?:మేము\\s+|మేం\\s+)?ఉంటాం|మేము?ం?\\s+ఉంటాం|పని చేస్తాం",
             f"{_B}खुल(?:ा|ी|े){_E}|ओपन|टाइमिंग|(?:दुकान|शॉप)\\s+(?:भी\\s+)?(?:रहती|रहेगी|चालू)|(?:को|भी|हम)\\s+(?:भी\\s+)?(?:रहते हैं|रहेंगे|मिलेंगे)", "ತೆರೆದಿ|ತೆರೆದೇ|ತೆಗೆದಿರ|ತೆಗೆದಿದ|ಓಪನ|ಟೈಮಿಂಗ್|(?:ಅಂಗಡಿ|ಶಾಪ್)\\s+(?:ಇರುತ್ತ|ಇದೆ)|(?:ವಾರ|ವಾರವೂ|ವಾರನೂ|ನಾಳೆ|ಕೂಡ|ಸಹ)\\s+(?:ಕೂಡ\\s+)?(?:ನಾವು\\s+)?(?:ಇರ್ತೀವಿ|ಇರುತ್ತೇವೆ)")
_CLOSES = _rx(r"\bcloses\b|\b(?:we|shop|store|showroom|to|will|we'll|we’ll|usually|always|normally|generally|and|then)\s+(?:also |usually |normally |always )?(?:close|shut)\b|^\W*(?:close|shut)\b|\bclosing\b|\bshuts\b|\bclosed by\b",
              "మూస్తా|మూసేస్తా|(?:క్లోజ్|close|బంద్)\\s*(?:చేస్తా|చేసేస్తా|అవుతు|అయిపో)", "(?:बंद|क्लोज|close)\\s*(?:होत|होग|करत|कर दें|हो जात|हो जाए|कर देत)", "ಮುಚ್ಚುತ್ತ|ಮುಚ್ತ|(?:ಬಂದ್|ಕ್ಲೋಸ್|close)\\s*(?:ಮಾಡ|ಆಗ)")
_SHUT = _rx(r"\bclosed\b|\bshut\b|\bholiday\b|\bday off\b|\bweekly off\b", "మూసి|మూసే|సెలవ|క్లోజ్|బంద్|హాలిడే", "बंद|छुट्टी|क्लोज", "ಮುಚ್ಚಿ|ಬಂದ್(?!ರ)|ರಜೆ|ಕ್ಲೋಸ್")
_OPEN = _rx(_OPENS.pattern, _STATE.pattern)
_CLAIM = _rx(_OPENS.pattern, _STATE.pattern, _CLOSES.pattern, _SHUT.pattern)
_SHOP = _rx(r"\bshop\b|\bstore\b|\bshowroom\b|\bwe\b|\bwe['’]", "షాప్|షాపు|దుకాణం|మేము|మేం", "दुकान|शॉप|शोरूम|हम", "ಅಂಗಡಿ|ಶಾಪ್|ನಾವು")
_ALL_HOURS = _rx(r"\b(?:24|twenty[- ]four) ?(?:hours|hrs|x ?7|/ ?7)|round the clock|day and night|all night|even at night|\bnever close|\balways open\b|\bopen always\b", "(?:24|ఇరవై నాలుగు) గంటలు|రోజంతా", "(?:24|चौबीस|२४) घंटे|दिन रात", "(?:24|ಇಪ್ಪತ್ತನಾಲ್ಕು) ಗಂಟೆ")
_NO_HOLIDAY = _rx(r"\bno holidays?\b|\ba working day\b", "సెలవు (?:లేదు|ఉండదు|కాదు)", "छुट्टी नहीं(?: है| रहती| होती)?|काम चालू", "ರಜೆ (?:ಇಲ್ಲ|ಇರಲ್ಲ)")   # another way to say "open"
_ALSO = _rx(r"\balso\b|\btoo\b|\bas well\b", "కూడా", f"{_B}भी{_E}", "ಕೂಡ|ಸಹ")
_NOT = _rx(r"\bnot\b|n['’]t\b|\bnever\b|\bcannot\b", "కాదు|ఉండదు|ఉండం|ఉండరు|తెరవ(?:ం|రు|ము|దు)|కుదరదు|వద్దు|రాకండి", f"{_B}(?:नहीं|मत){_E}", "ಇಲ್ಲ|ರಲ್ಲ|ಯಲ್ಲ|ಬೇಡ")
_QUOTED = _rx(r"\byou said\b|\byou asked\b|\byou told\b|\bif you\b.*\bknow\b|\bwant to know\b", "అన్నారు|అడిగారు", "आपने कहा|आपने पूछा", "ಅಂದ್ರಿ|ಹೇಳಿದ್ರಿ|ಕೇಳಿದ್ರಿ")
_BY = re.compile(r"\b(?:by|before)\s*$", re.IGNORECASE)

# another subject of the clause: its times are not the shop's
_CALLS = _rx(r"\bcall|\bphone|\bring\b|whats\s?app|\bmessage|\btext you", "కాల్|ఫోన్|వాట్సాప్|మెసేజ్", "कॉल|फोन|फ़ोन|व्हाट्सएप|मैसेज", "ಕಾಲ್|ಫೋನ್|ವಾಟ್ಸಾಪ್|ಮೆಸೇಜ್")
_OTHERS = _rx(
    _CALLS.pattern,
    r"\bbanks?\b|courier|deliver|dispatch|\bship|post office|\bmarket\b|\bmall\b|temple|\bschool|\bcollege|hospital|parking|\bbranch|\b(?:other|another|next|nearby) (?:shop|store|showroom)|their (?:shop|store)|neighbou?r|website|online|\bsale\b|\boffer|registration|admission"
    r"|\bdoctor|\bdr\b|exhibition|\bclass(?:es)?\b|\bbatch|\bkitchen|\bcounter|\bpick(?: it| them)? up|\bcollect|\bnew (?:shop|store|showroom)|tailor|\btrial|billing|\bbills?\b|\border|\bbox\b|\bstock|\bcollection|\barrival|\bpayment|\bservice|repair|stitch|\bfall\b|\bblouse|alteration|\bready\b"
    r"|\bbus\b|\btrain\b|\bfunction\b|\bwedding\b|\bmarriage\b|\bevent\b|\bshow\b|\bowner\b|\bmanager\b|\bteam\b|\bstaff\b|\btechnician|to your (?:house|home|place)|\btraining\b|\bworkshop\b|\bappointment (?:is|was)\b|\b(?:is|was|are) (?:already )?(?:booked|confirmed)\b|\bbooking (?:is|was)\b",
    "సేల్|ఆఫర్|రిజిస్ట్రేషన్|అడ్మిషన్|డాక్టర్|ఎగ్జిబిషన్|క్లాస్|కొత్త షాప్|బ్యాంక|కొరియర్|డెలివరీ|మార్కెట్|గుడి|దేవాలయ|స్కూల్|కాలేజ్|హాస్పిటల్|పార్కింగ్|బ్రాంచ్|పక్క|వేరే|ఇంకో|వాళ్ళ|వాళ్ల|బస్|టైలర్|ట్రయల్|బిల్|ఆర్డర్|స్టాక్|కలెక్షన్|పేమెంట్|సర్వీస్|కుట్ట|బ్లౌజ్|పెళ్లి|పెళ్ళి|ఫంక్షన్|ఓనర్|మేనేజర్|టీమ్|owner|team|స్టాఫ్|మీ ఇంటికి|బుక్ అయ|(?<!కా)బట్ట",
    "बैंक|कूरियर|डिलीवरी|डिलिवरी|मार्केट|बाज़ार|बाजार|मंदिर|स्कूल|कॉलेज|अस्पताल|पार्किंग|ब्रांच|सेल\\b|ऑफर|रजिस्ट्रेशन|एडमिशन|डॉक्टर|क्लास|नई दुकान|दूसर|बगल|पड़ोस|उनकी|टेलर|दर्जी|दर्ज़ी|ट्रायल|बिल\\b|बिलिंग|ऑर्डर|स्टॉक|कलेक्शन|पेमेंट|सर्विस|सिलाई|ब्लाउज|शादी|फंक्शन|ओनर|मैनेजर|टीम|स्टाफ|आपके घर|बुकिंग|बुक ह",
    "ಬ್ಯಾಂಕ್|ಕೊರಿಯರ್|ಡೆಲಿವರಿ|ಮಾರ್ಕೆಟ್|ಮಾರುಕಟ್ಟೆ|ದೇವಸ್ಥಾನ|ಶಾಲೆ|ಕಾಲೇಜ್|ಆಸ್ಪತ್ರೆ|ಪಾರ್ಕಿಂಗ್|ಬ್ರಾಂಚ್|ಸೇಲ್|ಆಫರ್|ರಿಜಿಸ್ಟ್ರೇಷನ್|ಅಡ್ಮಿಷನ್|ಡಾಕ್ಟರ್|ಕ್ಲಾಸ್|ಹೊಸ ಅಂಗಡಿ|ಪಕ್ಕ|ಬೇರೆ ಅಂಗಡಿ|ಅವರ ಅಂಗಡಿ|ಟೈಲರ್|ಟ್ರಯಲ್|ಬಿಲ್|ಆರ್ಡರ್|ಸ್ಟಾಕ್|ಕಲೆಕ್ಷನ್|ಪೇಮೆಂಟ್|ಸರ್ವೀಸ್|ಬ್ಲೌಸ್|ಮದುವೆ|ಫಂಕ್ಷನ್|ಓನರ್|ಮ್ಯಾನೇಜರ್|ಟೀಮ್|ಸ್ಟಾಫ್|ನಿಮ್ಮ ಮನೆ|ಬುಕ್ ಆಗ",
)
_OTHER_CITY = re.compile(r"\b[Oo]ur\s+(?!Shop|Store|Showroom|Saree|Silk|Cloth)[A-Z][a-z]+\s+(?:shop|store|showroom)\b")
_FESTIVAL = _rx(r"festival|diwali|deepavali|dasara|dussehra|ugadi|sankranti|pongal|\bholi\b|\beid\b|ramzan|christmas|new year|navratri|\bpuja\b", "పండగ|పండుగ|దీపావళి|దసరా|ఉగాది|సంక్రాంతి|క్రిస్మస్", "त्योहार|दिवाली|दीपावली|दशहरा|होली|ईद|क्रिसमस|नवरात्रि", "ಹಬ್ಬ|ದೀಪಾವಳಿ|ದಸರಾ|ಯುಗಾದಿ|ಸಂಕ್ರಾಂತಿ|ಕ್ರಿಸ್ಮಸ್")
_LUNCH = _rx(r"\blunch|\bbreak\b", "లంచ్|భోజన", "लंच|खाने का", "ಊಟ|ಲಂಚ್")
_SPECIAL = _rx(_FESTIVAL.pattern, _LUNCH.pattern, r"season|special|\beve\b|wedding|appointment|request|\bfirst\b|\blast\b|\bsecond\b|\bthird\b|\bfourth\b|alternate|every other", "సీజన్|పెళ్లి|పెళ్ళి|స్పెషల్|మొదటి|చివరి|రెండో|అపాయింట్", "सीज|शादी|स्पेशल|पहला|पहले|आखिरी|अपॉइंट", "ಸೀಸನ್|ಮದುವೆ|ಸ್ಪೆಷಲ್|ಮೊದಲ|ಕೊನೆಯ|ಅಪಾಯಿಂಟ್")

# ------------------------------------------------------------------------------------------------ a visit
_COMES = _rx(r"\bvisit|\bcom(?:e|ing)\b|\bwalk in\b|\bdrop (?:in|by)\b|\bstop by\b|\breach\b|\bsee you\b|\bwelcome\b", "విజిట్|రండి|రావచ్చ|రావడ|రావాల|రాగల|రావొచ్చ|వస్తా|వచ్చే|వస్తే|రమ్మ",
             f"विज़िट|विजिट|{_B}आ(?:इए|इये|ना|ने|एँ|एं|ओ|ते|ती|ऊँ|ऊंगा|ऊंगी|ऊँगा|ऊँगी|एंगे|एँगे|\\s+सकत\\S*|\\s+जाइए|\\s+जाऊँ|\\s+जाना){_E}", "ವಿಸಿಟ್|ಬನ್ನಿ|ಬರಬಹು|ಬರ್ತ|ಬರುತ್ತ|ಬರೋ|ಬರಲು|ಬರಬೇಕು|ಬಂದ್ರೆ|ಬಂದರೆ")
_MAY_COME = _rx(r"\b(?:you can|please|do|yes,?|sure,?|you may|you could) (?:come|visit|drop)\b|^\W*(?:come|visit)\b|\bwelcome\b|\bsee you\b", "రావచ్చు|రావొచ్చు|రండి", f"{_B}(?:आइए|आइये|आ सकते|आ सकती|आ जाइए){_E}", "ಬನ್ನಿ|ಬರಬಹುದು")
_YES = re.compile(nfc(r"^\W*(?:yes|yeah|yep|sure|okay|ok|of course|certainly|great|fine|perfect|no problem|absolutely|please come|you can|అవున|సరే|ఓకే|తప్పకుండా|రావచ్చు|రండి|అలాగే|ఖచ్చితంగా|जी|हाँ|हां|ज़रूर|जरूर|बिल्कुल|ठीक|आइए|आप आ सकते|ಹೌದು|ಖಂಡಿತ|ಸರಿ|ಓಕೆ|ಬನ್ನಿ|ಬರಬಹುದು|ಆಯ್ತು)"), re.IGNORECASE)
_NO_OR_ONLY = _rx(_NOT.pattern, r"\bno\b|\bsorry\b|\bclosed\b|\bonly\b", "లేదు|లేదండీ|సెలవు|మూసి|మాత్రమే|సారీ", f"{_B}(?:बंद|सिर्फ|केवल|माफ){_E}", "ರಜೆ|ಮುಚ್ಚಿ|ಬಂದ್ ಇ|ಮಾತ್ರ|ಕ್ಷಮಿಸಿ")
# a clause that is only yes, no, hello or "all right?"
_FILLER = re.compile(nfc(r"^\W*(?:(?:yes|yeah|no|nope|sure|okay|ok|hello|hi|of course|certainly|absolutely|sorry|good morning|good evening|good afternoon|sir|madam|ma'am|please|well|right|alright|all right|అవును|అవునండీ|అవునండి|లేదు|లేదండీ|లేదండి|సరే|సరేనా|సరేనండీ|హలో|నమస్కారం|అండీ|అండి|సార్|మేడం|సారీ|जी|हाँ|हां|नहीं|जी हाँ|ठीक|है|ना|नमस्ते|सर|मैडम|"
                         r"बिल्कुल|ज़रूर|माफ|कीजिए|ಹೌದು|ಇಲ್ಲ|ಸರಿ|ಸರಿನಾ|ರೀ|ಹಲೋ|ನಮಸ್ಕಾರ|ಖಂಡಿತ|ಸಾರ್|ಮೇಡಂ|ಓಕೆ|ఓకే|ఓకేనా|ओके|तो)\W*)+$"), re.IGNORECASE)
_TIMINGS = _rx(r"\btimings?\b|\bhours\b", "టైమింగ్", "टाइमिंग", "ಟೈಮಿಂಗ್")
_AGREES = _rx(r"\b(?:is|that's|that is|be|works) (?:fine|ok|okay|good|perfect)\b|\bworks\b|\bno problem\b|\bsee you\b|\bwelcome\b|\bnoted\b|\bwill be waiting\b", "^\\W*(?:ఉంటాం|ఉంటాము|ఉంటారు)|పర్లేదు|పర్వాలేదు|వెల్కమ్|స్వాగతం|నోట్ చేస", "ठीक है|ठीक रहेगा|चलेगा|स्वागत", "ಸರಿ ಹೋಗುತ್ತೆ|ಪರವಾಗಿಲ್ಲ|ಸ್ವಾಗತ")
_AND_FIRST = re.compile(nfc(rf"^\W*(?:and|but|also|so|మరియు|और|लेकिन|ಮತ್ತು|ಆದರೆ){_E}\s*"), re.IGNORECASE)

# ------------------------------------------------------------------------------------------------ the caller's question
_HOW_ASKED = _rx(r"\bwhat\b|\bwhen\b|\bhow (?:late|long|early)\b|\btill when\b|\buntil when\b|\bwhich\b|\btimings?\b|\bhours\b|\btell me\b", "ఎప్పుడు|ఎప్పటి|ఎన్ని|ఎంత|ఏ\\s|ఏంటి|ఏమిటి|టైమింగ్|చెప్ప", "कब|कितने|किस|कौन|क्या टाइम|क्या समय|टाइमिंग|बताइ", "ಎಷ್ಟು|ಎಷ್ಟೊತ್ತಿಗೆ|ಯಾವಾಗ|ಯಾವ|ಏನು|ಟೈಮಿಂಗ್|ಹೇಳಿ")
_YES_NO = _rx(r"\?|\b(?:are|is|will|do|does|can|could|would)\b", f"ా(?:\\s*(?:అండీ|అండి|సార్|మేడం|మేడమ్))?\\W*(?:$|{_B}(?=\\w))|కదా", "क्या|(?:है|हैं|रहती|रहेगी|रहेगा|रहेंगे|रहता|रहते|होगी|होगा|ना)\\W*$", "(?:ಾ|ೇ|ಯಾ)(?:\\s*(?:ರೀ|ಸಾರ್|ಮೇಡಂ))?\\W*$|ಅಲ್ವಾ")
_NOT_NOW = _rx(r"\bwhy\b|\bwhere\b|\bwere\b|\bwas\b|\byesterday\b|\bdid\b|\bnext month\b|\blast\b|\bif\b", "ఎందుకు|ఎక్కడ|నిన్న|మొన్న", "क्यों|कहाँ|कहां|थी\\b|थे\\b|था\\b", "ಯಾಕೆ|ಎಲ್ಲಿ|ನಿನ್ನೆ")
# asked without a word of opening: "do you work on Sunday?", "షాప్ రాత్రి ఎంత వరకు ఉంటుంది?" (only beside a day, a time or "until when")
_THERE = _rx(r"\b(?:do|will|are) you (?:guys |people )?(?:work|working|be there|there|available|here)\b", "(?:షాప్|షాపు|దుకాణం)(?!\\s*లో)[^?]*ఉంటుంద|ఉంటుందా\\s+(?:షాప్|దుకాణం)", "(?:दुकान|शॉप)(?!\\s*(?:में|पर))[^?]*(?:रहती|रहेगी|चालू)", "(?:ಅಂಗಡಿ|ಶಾಪ್)(?!\\s*ಯಲ್ಲಿ)[^?]*ಇರುತ್ತ")
_UNTIL_WHEN = _rx(r"\buntil when\b|\btill when\b|\bhow late\b", "ఎంత వరకు|ఎప్పటి వరకు|ఎన్నింటి వరకు", "कब तक|कितने बजे तक", "ಎಷ್ಟೊತ್ತಿನವರೆಗೆ|ಎಷ್ಟು ಗಂಟೆವರೆಗೆ|ಎಲ್ಲಿವರೆಗೆ")
_OPEN_A_THING = re.compile(r"\b(?:open|close)(?:ing)?\s+(?:a|an|it|up|new|my|this|that|these|those|one|the (?!shop|store|showroom|place))\b", re.IGNORECASE)
_PLURAL_SHOP = _rx("\\bweekends?\\b", "వీకెండ్", "वीकेंड", "ವೀಕೆಂಡ್")


@dataclass
class Asked:
    """The caller's last words as far as hours and visits go (never the words themselves)."""

    clear: bool = False                 # a clear question about the hours or an open day: code answers it
    only_hours: bool = False            # ... and about nothing else
    hours: bool = False                 # opening or closing was named, clear or not
    visit: bool = False                 # they want to come
    other: bool = False                 # another subject was named (a call-back, a delivery)
    yes_no: bool = False
    shut: bool = False                  # they ask whether it is CLOSED
    now: bool = False
    days: tuple[date, ...] = ()         # the days they named, each as its next date
    by_name: bool = False               # ... named as a day of the week or a date, not as today or tomorrow
    many: bool = False                  # several days, or a day in general ("on Fridays")
    times: tuple[Time, ...] = ()


def _parted(text: str) -> list[Time]:
    """The times of a clause; the first one takes a part of the day that stands earlier in the clause ("in the morning we open at 9")."""
    times = clock_words.read(text)
    if times and not times[0].half and times[0].role != "to":
        before = text[: times[0].start]
        for rx, half in ((clock_words._AM, "am"), (clock_words._PM, "pm"), (clock_words._NIGHT, "night")):
            if rx.search(before):
                times[0] = replace(times[0], half=half)
                break
    return times


def _days_named(text: str) -> set[int]:
    """The days of the week a clause names; "Monday to Saturday" is the six of them."""
    found = [(m.start(), m.end(), next(i for i in range(7) if m.group(f"d{i}"))) for m in _DAY.finditer(text)]
    days = {d for _, _, d in found}
    for (_, end, a), (start, _, b) in zip(found, found[1:], strict=False):
        if _DAY_RANGE.match(text[end:start]):
            days |= {(a + k) % 7 for k in range((b - a) % 7 + 1)}
    return days


def _coming(weekday: int, today: date) -> date:
    return today + timedelta(days=(weekday - today.weekday()) % 7)


def _dates_in(text: str, today: date) -> list[date]:
    """The single days a text is about, as dates: a calendar date, today, tomorrow, the day after, a day of the week (its next one)."""
    named = clock_words.dates(text, today)
    if named:
        return [d for _, _, d in named]
    out = [today + timedelta(days=n) for rx, n in ((_IS_TODAY, 0), (_IS_TOMORROW, 1), (_IS_DAY_AFTER, 2)) if rx.search(text)]
    return out or [_coming(d, today) for d in sorted(_days_named(text))]


def _by_name(text: str) -> bool:
    return not (_IS_TODAY.search(text) or _IS_TOMORROW.search(text) or _IS_DAY_AFTER.search(text))


def _no_dates(text: str, today: date) -> str:
    """The text with its calendar dates blanked ("25 December" is no clock time)."""
    for a, b, _ in clock_words.dates(text, today):
        text = text[:a] + "·" * (b - a) + text[b:]
    return text


def _clauses(sentence: str) -> list[str]:
    """Clauses with their marks: at a comma, and at an "and" or "but" that begins a new statement (not "Saturday and Sunday", "between 11 and 12")."""
    out: list[str] = []
    for part in re.split(r"(?<=[,;—])(?!\d)\s*|(?<=:)(?!\d)\s*", sentence):
        at = 0
        for m in _JOINED.finditer(part):
            out.append(part[at: m.start()].strip())
            at = m.start()
        out.append(part[at:].strip())
    return [c for c in out if c]


_NOT_NEW = r"\d|half\b|quarter\b|noon\b|midnight\b|" + "|".join(rf"{clock_words.number(n, 'en')}\b" for n in range(1, 13)) + "|" + "|".join(w for words in _DAY_WORDS for w in words)
_JOINED = re.compile(nfc(rf"\s(?=(?:and|but)\s+(?!{_NOT_NEW}|(?:all|public|national|other)\b))|\s(?=(?:और|ಮತ್ತು)\s+(?!{_NOT_NEW}|सुबह|शाम|रात|दोपहर|ಬೆಳಿಗ್ಗೆ|ಸಂಜೆ|ರಾತ್ರಿ))"), re.IGNORECASE)


def asked(text: str, today: date) -> Asked:
    from app.agents.register.address import gendered_words

    said = nfc(text)
    out = Asked(hours=bool(_ASKS.search(said)), other=bool(_OTHERS.search(said)), now=bool(_NOW.search(said)))
    clauses = [c for s in _sentences(said) for c in _clauses(s)]

    def names_hours(c: str) -> bool:
        return bool(_ASKS.search(c) or (_THERE.search(c) and (_UNTIL_WHEN.search(c) or _dates_in(c, today) or clock_words.read(c))))

    out.hours = out.hours or any(names_hours(c) for c in clauses)
    about = [c for c in clauses if names_hours(c) and not _OTHERS.search(c) and not _OPEN_A_THING.search(c) and not _FESTIVAL.search(c) and not _LUNCH.search(c) and not _NOT_NOW.search(c) and not _OTHER_CITY.search(c)]
    out.visit = any(_COMES.search(c) and not _OTHERS.search(c) for c in clauses)
    mine = " ".join(about)
    free = [c for c in clauses if not _OTHERS.search(c)]
    whole = " ".join(free)
    named = _dates_in(mine, today) or _dates_in(whole, today)
    source = mine if _dates_in(mine, today) else whole
    out.days = tuple(named)
    out.many = len(named) > 1 or bool(_MANY.search(source) or _EVERY_DAY.search(source) or _PLURAL_SHOP.search(source))
    out.by_name = bool(named) and _by_name(source)
    out.times = tuple(_parted(_no_dates(mine, today)) or _parted(_no_dates(whole, today)))
    if not about:
        return out
    rest = _no_dates(said, today)
    for t in reversed(clock_words.read(rest)):
        rest = rest[: t.start] + " " + rest[t.end:]
    words = [w for w in re.findall(rf"{_L}+", rest.replace("\u200c", "")) if w != "·"]
    out.only_hours = all(_HOURS_WORDS.match(w) or _FILLER.match(w) or gendered_words(w) or _DAY.fullmatch(w) for w in words)
    how, yes_no = bool(_HOW_ASKED.search(mine)), bool(_YES_NO.search(mine.strip()))
    bare = out.only_hours and not re.match(r"\W*(?:ok|okay|yes|no|please|just)?\W*(?:close|closed|open)\W*(?:it|please|now)?\W*$", mine, re.IGNORECASE)   # "Sunday open", "shop timings"; "ok close" is no question
    out.clear = how or yes_no or bare
    out.yes_no = yes_no and not how
    out.shut = bool(_rx(_SHUT.pattern, r"\bclos", "మూస", "ಮುಚ್ಚ").search(mine)) and not _rx(r"\bopen", "ఓపెన|తెరి|తెరు|ఉంటుందా", "खुल|ओपन", "ಓಪನ|ತೆರೆ|ತೆಗ").search(mine)
    return out


# every word a question about nothing but the hours may hold (beginnings of words)
_HOURS_WORDS = re.compile(
    r"^(?:open\w*|clos\w*|timings?|times?|hours?|holidays?|shop|store|showroom|your|you|the|a|is|are|do|does|will|be|it|on|at|in|of|for|from|till|until|to|and|or|what|when|which|day|days|today|tomorrow|tonight|now|morning|afternoon|evening|night|tell|me|please|can|could|hello|hi|ok|okay|"
    r"mon\w*|tue\w*|wed\w*|thu\w*|fri\w*|sat\w*|sun\w*|s|week\w*|every\w*|late|early|how|long|"
    r"షాప్\w*|షాపు|దుకాణం|అంగడి|మీ|మీరు|ఎప్పుడు|ఎప్పటి|ఎన్ని|ఎన్నింటికి|ఎంత|ఏ|ఏంటి|ఏమిటి|టైమ్|టైం|టైమింగ్స్|టైమింగ్|సమయం|గంటల.*|గంటలు|రోజు|రోజూ|రోజులు|ఈ|ఇవాళ|ఇవ్వాళ|రేపు|ఇప్పుడు|ఉదయం|సాయంత్రం|రాత్రి|మధ్యాహ్నం|ఉంటుంద.*|ఉంటుంది|ఉంటార.*|ఉంటారు|ఉందా|ఉంది|ఉంటాయి|ఉన్నారా|తెరి.*|తెరు.*|మూస.*|ఓపెన్|క్లోజ్|చేస్తార.*|బంద్|సెలవ.*|వరకు|నుంచి|నుండి|దాకా|కి|కు|లో|అండీ|అండి|చెప్పండి|చెప్తారా|హలో|మరి|కూడా|ఆ|"
    r"సోమవారం|మంగళవారం|బుధవారం|గురువారం|శుక్రవారం|శనివారం|ఆదివారం|సండే|సాటర్డే|మండే|"
    r"दुकान|शॉप|शोरूम|आपकी|आपका|आप|आपके|की|का|के|को|क्या|कब|कितने|बजे|किस|कौन|से|तक|दिन|समय|टाइम|टाइमिंग.*|खुल.*|खोल.*|बंद|छुट्टी|ओपन|क्लोज|होती|होता|होते|है|हैं|रहती|रहता|रहते|रहेगी|रहेगा|हो|करते|आज|कल|अभी|सुबह|शाम|रात|दोपहर|जी|बताइए|बताइये|हेलो|नमस्ते|और|में|सोमवार|मंगलवार|बुधवार|गुरुवार|शुक्रवार|शनिवार|रविवार|इतवार|संडे|"
    r"ಅಂಗಡಿ.*|ಶಾಪ್|ನಿಮ್ಮ|ನೀವು|ಎಷ್ಟು|ಎಷ್ಟೊತ್ತಿಗೆ|ಯಾವಾಗ|ಯಾವ|ಗಂಟೆ.*|ಸಮಯ.*|ಟೈಮ್.*|ಟೈಮಿಂಗ್.*|ದಿನ|ಇವತ್ತು|ಇಂದು|ನಾಳೆ|ಈಗ|ಬೆಳಿಗ್ಗೆ|ಬೆಳಗ್ಗೆ|ಸಂಜೆ|ರಾತ್ರಿ|ಮಧ್ಯಾಹ್ನ|ತೆರೆ.*|ತೆರೀ.*|ತೆಗೆ.*|ತೆಗಿ.*|ಮುಚ್ಚ.*|ಮುಚ್ತ.*|ಬಂದ್(?!ರ)|ಓಪನ್|ಕ್ಲೋಸ್|ರಜೆ.*|ಇರುತ್ತ.*|ಇರ್ತ.*|ಇದೆಯಾ|ಇದೆ|ಆಗುತ್ತ.*|ಮಾಡ್ತ.*|ವರೆಗೆ|ಇಂದ|ರೀ|ಹೇಳಿ|ಹಲೋ|ಮತ್ತೆ|ಏನು|"
    r"ಸೋಮವಾರ.*|ಮಂಗಳವಾರ.*|ಬುಧವಾರ.*|ಗುರುವಾರ.*|ಶುಕ್ರವಾರ.*|ಶನಿವಾರ.*|ಭಾನುವಾರ.*|ಸಂಡೇ)$", re.IGNORECASE)


# ------------------------------------------------------------------------------------------------ A. the answer of the code
_YES_SAID = {"en": "Yes, ", "te": "అవునండీ, ", "hi": "जी हाँ, ", "kn": "ಹೌದು ರೀ, "}
_NO_SAID = {"en": "No, ", "te": "లేదండీ, ", "hi": "जी नहीं, ", "kn": "ಇಲ್ಲ ರೀ, "}
_CLOSED_NOW = {"en": "we are closed now.", "te": "ఇప్పుడు మూసి ఉంది.", "hi": "अभी बंद है।", "kn": "ಈಗ ಮುಚ್ಚಿದೆ."}
_AGAIN = {"en": "sorry, let me say that again.", "te": "సారీ అండీ, మళ్ళీ చెప్తాను.", "hi": "माफ़ कीजिए, एक बार फिर।", "kn": "ಸಾರಿ ರೀ, ಮತ್ತೆ ಹೇಳ್ತೀನಿ."}   # after a sentence that was cut half way


def _joined(first: str, rest: str) -> str:
    return first + (rest[0].lower() + rest[1:] if rest.startswith("We ") else rest)


def _no(base: str, language: str) -> str:
    """"No, we are closed tomorrow." In Telugu అండీ only once: "లేదండీ, రేపు సెలవు." (the owner, 24 Dec 2026)."""
    return _joined(_NO_SAID[language], base.replace("సెలవు అండీ.", "సెలవు."))


def _opens_or_closes(minute: int, opens: bool, word: str, language: str) -> str:
    """"on Saturday we close at 2 in the afternoon.\""""
    at = clock_words.at(minute, language)
    day = f"{word} " if word else ""
    return nfc({
        "en": f"{day}we {'open' if opens else 'close'} {at}.", "te": f"{day}{at} {'తెరుస్తాం' if opens else 'మూసేస్తాం'}.",
        "hi": f"{day}{at} {'खुलता' if opens else 'बंद होता'} है।", "kn": f"{day}{at} {'ತೆರೆಯುತ್ತೇವೆ' if opens else 'ಮುಚ್ಚುತ್ತೇವೆ'}.",
    }[language])


def _word(day: date, today: date, language: str, by_name: bool) -> str:
    if not by_name and day == today:
        return _TODAY[language]
    if not by_name and day == today + timedelta(days=1):
        return _TOMORROW[language]
    return on_date(day, language) if day > today + timedelta(days=6) else on_day(day.weekday(), language)


def about_day(hours: ShopHours, day: date, now: datetime, language: str, by_name: bool = False) -> str:
    """The sentence about one day, in the way it was named: "tomorrow", "on Friday"; a day of the week that is closed only this time is named with its date."""
    today = now.astimezone(IST).date()
    if hours.span_on(day) is None and hours.spans[day.weekday()] is not None and (by_name or day > today + timedelta(days=1)):
        return hours.one_day(day, f"{on_day(day.weekday(), 'en') if language == 'en' else _DAYS[language][day.weekday()]}, {on_date(day, language).removeprefix('on ')}", language)   # "on Friday, 25 December"
    return hours.one_day(day, _word(day, today, language, by_name), language)


def answer(q: Asked, hours: ShopHours, now: datetime, language: str) -> str:
    """The answer to a clear question about the hours, worked out from the saved week and the closed dates."""
    local = now.astimezone(IST)
    today, minute = local.date(), local.hour * 60 + local.minute
    yes, no = _YES_SAID[language], _NO_SAID[language]
    week = hours.week(language, today)
    day = q.days[0] if len(q.days) == 1 and not q.many else None
    spans = {hours.span_on(day)} if day is not None else {s for s in hours.spans if s is not None}
    base = about_day(hours, day, now, language, q.by_name) if day is not None else week
    if day is not None and None in spans:
        said = base if not q.yes_no or q.shut else _no(base, language)
        return f"{said} {hours.week(language, only_open=True)}" if hours.spans[day.weekday()] is None else said
    if q.now and not q.times and (day is None or day == today):
        if hours.is_open(local):
            return _joined(yes, hours.one_day(today, _TODAY[language], language)) if q.yes_no and not q.shut else hours.one_day(today, _TODAY[language], language)
        span = hours.span_on(today)
        ahead = today if span is not None and minute < span[0] else next((d for d in (today + timedelta(days=n) for n in range(1, 8)) if hours.span_on(d) is not None), today)
        closed = _joined(no, _CLOSED_NOW[language]) if q.yes_no and not q.shut else _CLOSED_NOW[language][0].upper() + _CLOSED_NOW[language][1:]
        return f"{closed} {about_day(hours, ahead, now, language)}"
    if q.shut or not q.yes_no:
        return base
    if q.times:
        if len(spans) != 1:
            return base
        a, b = next(iter(s for s in spans if s is not None))
        minutes = [m for t in q.times for m in t.on_the_day()]
        inside = [a <= m < b for m in minutes]
        if all(inside):
            return _joined(yes, base)
        if any(inside):
            return base   # "are you open at 8?": in the morning or in the evening? the hours say it without a yes
        word = _word(day, today, language, q.by_name) if day is not None else ""
        if all(m >= b for m in minutes):
            return _joined(no, _opens_or_closes(b, False, word, language))
        if all(m < a for m in minutes):
            return _joined(no, _opens_or_closes(a, True, word, language))
        return _joined(no, base)
    if day is not None:
        return _joined(yes, base)
    if q.days or q.many:
        return base   # several days: the week says which are open
    # "are you open?"
    if hours.is_open(local):
        return _joined(yes, hours.one_day(today, _TODAY[language], language))
    return f"{_joined(no, _CLOSED_NOW[language])} {week}"


# ------------------------------------------------------------------------------------------------ B. everything else
@dataclass
class _Notes:
    """What the owner wrote about days that are not like the others. A time counts only beside its own label."""

    times: frozenset[int] = frozenset()
    lunch: tuple[tuple[int, int], ...] = ()   # from, to on the twelve-hour clock
    open_days: frozenset[int] = frozenset()
    shut_days: frozenset[int] = frozenset()

    @classmethod
    def of(cls, lines: Sequence[str], today: date) -> _Notes:
        special = [line for line in lines if _SPECIAL.search(line) or clock_words.dates(line, today)]
        times = {line: clock_words.read(_no_dates(line, today)) for line in special}
        return cls(frozenset(t.minute for ts in times.values() for t in ts), tuple((a.minute, b.minute) for line, ts in times.items() if _LUNCH.search(line) for a, b in zip(ts, ts[1:], strict=False) if b.role == "to"),
                   frozenset(d for line in special if _OPEN.search(line) and not _SHUT.search(line) for d in _days_named(line)), frozenset(d for line in special if _SHUT.search(line) for d in _days_named(line)))


@dataclass
class _Slots:
    """The free visit times of the calendar ("Tue 3 Nov 10:00"): valid whatever the hours say."""

    taken: tuple[tuple[int, int], ...] = ()   # (day of the week, minute of the day)

    @classmethod
    def of(cls, labels: Sequence[str]) -> _Slots:
        keys = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
        return cls(tuple((keys.index(str(label)[:3].lower()), int(m[1]) * 60 + int(m[2])) for label in labels if (m := re.search(r"(\d{1,2}):(\d{2})\s*$", str(label))) and str(label)[:3].lower() in keys))

    def has(self, t: Time, days: set[int]) -> bool:
        return any(m in t.on_the_day() and (not days or d in days) for d, m in self.taken)

    @property
    def days(self) -> set[int]:
        return {d for d, _ in self.taken}


_WHOLE_END = re.compile(r"[.!?।,;:—]\s*$")


@dataclass
class _Reply:
    """Where the reply that is being spoken stands."""

    answered: set[str] = field(default_factory=set)   # the ready sentences already said
    part: str = ""            # what was already spoken of a clause that is not finished
    context: str = ""         # a clause of days and times before it that waits for its verb
    skip: bool = False        # the rest of a replaced clause
    dropped: bool = False     # a clause of this sentence was replaced or left out
    dodged: bool = False      # "the team will call you with the timings, shall they use this number?": the whole sentence goes
    refused: bool = False     # the visit they asked for does not fit the hours: no "see you then" behind it
    first: bool = True        # nothing but fillers was said yet


class Guard:
    """One per call; `heard` is told the caller's words before each reply, `check` gets every piece the voice is about to say."""

    def __init__(self, hours: ShopHours, clock: Callable[[], datetime] = lambda: datetime.now(IST), *, slots: Sequence[str] = ()) -> None:
        self._hours, self._clock = hours, clock
        self._slots = _Slots.of(slots)
        self._notes = _Notes.of(hours.noted, clock().astimezone(IST).date())
        self._asked = Asked()
        self._reply = _Reply()
        self._listening = False   # nobody has spoken yet: the opening line is the owner's own and is never looked at
        self._last = ""           # the last clause we said: "what time shall we call?" makes "at 9" a call-back
        self._topic_other = False
        self.wrong_times = 0      # counts only, never the words
        self.dodges = 0
        self.answers = 0

    def _today(self) -> date:
        return self._clock().astimezone(IST).date()

    def heard(self, text: str) -> None:
        self._topic_other = bool(_OTHERS.search(self._last))
        self._asked, self._reply, self._listening = asked(text, self._today()), _Reply(), True
        self._last = ""

    # ---- A
    def ready_answer(self, language: str) -> str:
        """The code's own answer to the caller's question about the hours, "" when they did not clearly ask, or when the owner's notes say something special about that time or day."""
        q = self._asked
        if not (self._listening and q.clear and language in _DAYS):
            return ""
        if {d.weekday() for d in q.days} & (self._notes.open_days | self._notes.shut_days):
            return ""
        local = self._clock().astimezone(IST)
        minutes = [t.minute for t in q.times] or ([(local.hour * 60 + local.minute) % 720] if q.now or not q.days and q.yes_no else [])
        if any((m - a) % 720 < (b - a) % 720 for m in minutes for a, b in self._notes.lunch):   # the shop may be shut over lunch
            return ""
        return answer(q, self._hours, self._clock(), language)

    # ---- the voice
    def holds(self, piece: str) -> bool:
        """Must these FIRST words, cut before the end of their sentence, wait for the rest? When they hold a time nobody can judge yet, or, after a question about the hours or a visit, a bare yes or a day without its verb."""
        if not self._listening or re.search(r"[.!?।]\s*$", piece):
            return False
        clauses = _clauses(nfc(piece))
        last = clauses[-1] if clauses else ""
        ended = bool(_WHOLE_END.search(piece))
        if _OTHERS.search(last):
            return False
        times = _parted(_no_dates(last, self._today()))
        bare = self._bare(last)
        ends = [m for span in self._hours.spans if span is not None for m in span]
        if (bare or not ended) and any(not set(t.on_the_day()) & set(ends) and not self._slots.has(t, set()) for t in times):
            return True
        if not ended and _CLAIM.search(last):
            return True   # "We are open": from when?
        if bare and not times:
            return True   # "On Friday, 25 December,": a day that waits for what is said about it
        if not (self._asked.hours or self._asked.visit):
            return False
        return bool(_FILLER.match(last) and _YES.search(last)) or (not ended and bool(times or _DAY.search(last) or _IS_TODAY.search(last) or _IS_TOMORROW.search(last) or _CLAIM.search(last)))

    def check(self, piece: str, language: str) -> str:
        """The piece as it may be spoken: the same text, or with its wrong clauses replaced by the ready sentence ("" when nothing is left to say)."""
        if language not in _DAYS or not self._listening or not piece.strip():
            return piece
        reply = self._reply
        out_already = bool(reply.context)   # days and times that belong to what comes now are already spoken
        ours = self.ready_answer(language)
        out: list[tuple[str, bool]] = []   # (clause, ours)
        changed = False
        if ours and ours not in reply.answered:
            reply.answered.add(ours)
            self.answers += 1
            if nfc(piece.strip()) == nfc(ours):
                return piece   # the pipeline said it before the model wrote a word
            out.append((ours, True))
            changed = True
        for sentence in _sentences(piece):
            clauses = _clauses(sentence)
            units = self._units(clauses)
            for n, unit in enumerate(units):
                if _SHUT.search(nfc(unit)) and not _OPEN.search(nfc(unit)):
                    reply.context = ""   # "Monday to Saturday, 10:30 to 8:30, Sunday closed": those times are not the closed day's
                whole = nfc(" ".join(x for x in (reply.context, reply.part, unit) if x))
                ended = bool(_WHOLE_END.search(unit)) or n + 1 < len(units)
                if reply.skip:
                    reply.skip, changed = not ended, True
                    continue
                verdict = self._answered(whole) if ours else self._judge(whole)
                spoken_part = reply.part or (out_already and reply.context)
                reply.part = "" if ended else nfc(f"{reply.part} {unit}".strip())
                out_already = False
                reply.context = whole if ended and self._bare(whole) and not verdict and not re.search(r"[.!?।]\s*$", unit) else ""
                if not verdict and reply.dropped and not ours and (self._bare(nfc(unit)) or (_CLAIM.search(unit) and not _OTHERS.search(unit))):
                    verdict = "drop"   # what is left of a statement whose other half was replaced: the ready sentence said it all
                if not verdict:
                    text = unit
                    if reply.dropped or (out and out[-1][1]):
                        text = unit[joined.end():] if (joined := _AND_FIRST.match(unit)) else unit
                        text = text[:1].upper() + text[1:]
                        changed = True
                    out.append((text, False))
                    reply.first = reply.first and bool(_FILLER.match(nfc(unit)))
                    self._last = unit
                    continue
                changed = True
                reply.dropped, reply.first = True, False
                reply.skip, reply.part, reply.context = not ended, "", ""
                if out and not out[-1][1] and _FILLER.match(nfc(out[-1][0])):
                    out.pop()   # the "yes" of the wrong sentence
                if verdict == "drop":
                    continue
                self.wrong_times += 1
                ready = self._ready(whole, language)
                if ready not in reply.answered:
                    reply.answered.add(ready)
                    if spoken_part:   # half of it is already out: never joined onto that half
                        out.append((_AGAIN[language], True))
                    out.append((ready, True))
            if re.search(r"[.!?।]\s*$", sentence):
                reply.dropped, reply.context, reply.dodged = False, "", False
                if out and not out[-1][1] and changed:   # its last clause is gone: the one before it ends the sentence
                    out[-1] = (re.sub(r"[,;:—]\s*$", sentence.strip()[-1], out[-1][0]), False)
        if not changed:
            return piece
        said = " ".join(text for text, _ in out).strip()
        return re.sub(r"[,;:—]\s*$", ".", said) if _WHOLE_END.search(piece) and not re.search(r"[,;:—]\s*$", piece) else said

    def _units(self, clauses: list[str]) -> list[str]:
        """Clauses with the days and times before (or, in English, behind) them that have no verb of their own."""
        out: list[str] = []
        held = ""
        for i, clause in enumerate(clauses):
            nxt = nfc(clauses[i + 1]) if i + 1 < len(clauses) else ""
            plain = nfc(clause)
            if i == 0 and self._bare(plain) and nxt and _OTHERS.search(nxt) and not _CLAIM.search(nxt):
                held = clause   # "from 9 in the morning, the courier takes parcels"
                continue
            if self._bare(plain) and nxt and not _FILLER.match(plain) and (self._bare(nxt) or (_OPEN.search(nxt) or _CLOSES.search(nxt)) and not (_AND_FIRST.match(nxt) or _OTHERS.search(nxt))):
                held = f"{held} {clause}".strip()
                continue
            if out and not held and clause.isascii() and self._bare(plain) and clock_words.read(plain) and not _SHUT.search(plain) and _OPEN.search(out[-1]) and not _parted(out[-1]) and not _OTHERS.search(out[-1]):
                out[-1] = f"{out[-1]} {clause}"
                continue
            out.append(f"{held} {clause}".strip())
            held = ""
        return [*out, held] if held else out

    def _bare(self, clause: str) -> bool:
        """"Monday to Saturday,", "from 10 to 8": days and times and hardly a word of their own."""
        text = _no_dates(clause, self._today())
        times = clock_words.read(text)
        if not times and not _DAY.search(text) and "·" not in text or _CLAIM.search(clause) or _COMES.search(clause) or _OTHERS.search(clause):
            return False
        for t in reversed(times):
            text = text[: t.start] + " " + text[t.end:]
        return len(re.findall(rf"{_L}+", _DAY.sub(" ", text))) <= 4

    # ---- judging
    def _answered(self, whole: str) -> str:
        """After the code's own answer: "drop" for the model's words about the hours (and the yes, the hello and the "I will ask" that went with them)."""
        if _FILLER.match(whole):
            return "drop" if self._reply.first or self._reply.dropped else ""
        if self._reply.dodged:
            return "drop"
        if _DODGE.search(whole) and (self._asked.only_hours or _TIMINGS.search(whole)):
            self.dodges += 1
            self._reply.dodged = True
            return "drop"
        if _OTHERS.search(whole) or _OTHER_CITY.search(whole):
            return ""
        if self._labelled(whole):
            return ""
        if _COMES.search(whole) and not _CLAIM.search(whole):
            return "drop" if self._judge(whole) else ""
        return "drop" if _CLAIM.search(whole) or clock_words.read(_no_dates(whole, self._today())) or self._bare(whole) or _ALL_HOURS.search(whole) else ""

    def _labelled(self, whole: str) -> bool:
        """A festival, lunch or a special day: right when the notes hold these times beside such a label."""
        return bool(_SPECIAL.search(whole)) and all(t.minute in self._notes.times for t in clock_words.read(_no_dates(whole, self._today()))) and (bool(self._notes.times) or not clock_words.read(whole))

    def _times(self, whole: str) -> list[Time]:
        """The clock times of a clause. "From 5 to 10" without a clock word is one only in a clause about opening or a visit, in answer to such a question, or when the clause holds nothing else: it may be sizes, rows or thousands."""
        times = _parted(_no_dates(whole, self._today()))
        if clock_words._MONEY.search(whole):
            return [t for t in times if t.clear]
        if _CLAIM.search(whole) or _COMES.search(whole) or _SHOP.search(whole) or self._asked.hours or self._asked.visit:
            return times
        rest = whole
        for t in reversed(times):
            rest = rest[: t.start] + " " + rest[t.end:]
        alone = all(_HOURS_WORDS.match(w) or _FILLER.match(w) or _DAY.fullmatch(w) for w in re.findall(rf"{_L}+", rest))
        return times if alone else [t for t in times if t.clear or t.role == "at"]

    def _judge(self, whole: str) -> str:
        """"wrong" when the clause may not be said, else ""."""
        whole = _NO_HOLIDAY.sub("open", whole)
        if _OTHERS.search(whole) or _OTHER_CITY.search(whole) or _QUOTED.search(whole) or self._labelled(whole) or (_LUNCH.search(whole) and not _OPENS.search(whole)):
            return ""
        times = self._times(whole)
        claim, visit, negated = bool(_CLAIM.search(whole)), bool(_COMES.search(whole)), bool(_NOT.search(whole))
        if self._reply.first and self._plain_yes(whole, times):
            self._reply.refused = True
            return "wrong"
        if self._reply.refused and (_AGREES.search(whole) or _MAY_COME.search(whole)) and not times and not claim:
            return "drop"
        if _ALL_HOURS.search(whole) and (claim or visit or _SHOP.search(whole) or self._asked.hours) and (not negated or "never close" in whole.casefold()) and (0, 1440) not in self._hours.spans:
            return "wrong"
        if negated or (claim and not visit and "?" in whole):
            return ""
        if claim and not visit:
            return "wrong" if self._wrong_claim(whole, times) else ""
        if not times:
            return "wrong" if visit and self._wrong_visit_day(whole) else ""
        if claim and self._wrong_claim(whole, times):
            return "wrong"
        if not visit and (self._topic_other or self._asked.other) and not self._asked.hours and not self._asked.visit:
            return ""   # "at 9", in answer to "when will the courier come?" or after "what time shall we call?"
        pair = len(times) == 2 and times[1].role == "to"
        if pair and not visit and self._asked.hours and self._bare(whole):
            return "wrong" if not self._is_span(whole, times[0], times[1]) else ""
        return "" if all(self._inside([t], self._day_part(whole, times, t)) for t in times) else "wrong"

    def _span_choices(self, whole: str) -> list[tuple[int, int] | None]:
        """The saved spans a clause must fit: of EACH day it names (None: that day is closed), else of the day the caller asked about, else any day's (empty list: no day is known)."""
        today = self._today()
        if _EXCEPT.search(whole):
            left = set(range(7)) - _days_named(whole)
            return [self._hours.spans[d] for d in sorted(left)]
        if clock_words.dates(whole, today) or _IS_TODAY.search(whole) or _IS_TOMORROW.search(whole) or _IS_DAY_AFTER.search(whole):
            return [self._hours.span_on(d) for d in _dates_in(whole, today)]
        days = _days_named(whole)
        if len(days) == 1 and not _MANY.search(whole) and not _EVERY_DAY.search(whole):
            return [self._hours.span_on(_coming(next(iter(days)), today))]
        if days:
            return [self._hours.spans[d] for d in sorted(days)]
        if _EVERY_DAY.search(whole) and not _OTHER_DAYS.search(whole):
            return list(self._hours.spans)
        if len(self._asked.days) == 1 and not self._asked.many:
            return [self._hours.span_on(self._asked.days[0])]
        return []

    def _open_anyway(self, whole: str) -> bool:
        """The notes, or a free time of the calendar, open a day the week closes."""
        days = _days_named(whole) or {d.weekday() for d in self._asked.days} or {self._today().weekday()}
        shut = {d for d in days if self._hours.spans[d] is None}
        return bool(shut) and shut <= self._notes.open_days

    def _fits(self, whole: str, test: Callable[[tuple[int, int]], bool]) -> bool:
        """Is it right for every open day the clause is about, or, when no day is known, for any?"""
        choices = [s for s in self._span_choices(whole) if s is not None]
        return all(map(test, choices)) if choices else any(test(s) for s in self._hours.spans if s is not None)

    def _is_span(self, whole: str, a: Time, b: Time) -> bool:
        return self._fits(whole, lambda s: s[0] in a.on_the_day() and s[1] in b.on_the_day())

    def _inside(self, times: Sequence[Time], whole: str, *, before_close: bool = False) -> bool:
        """Every time lies in the open hours (or is a free time of the calendar) of the day it is about."""
        days = _days_named(whole) or {d.weekday() for d in _dates_in(whole, self._today())} or ({d.weekday() for d in self._asked.days} if not self._asked.many else set())
        if times and all(self._slots.has(t, days) for t in times):
            return True
        if None in self._span_choices(whole) and not self._open_anyway(whole):
            return False
        return all(self._slots.has(t, days) or self._fits(whole, lambda s, t=t: any(s[0] <= m and (m < s[1] if before_close else m <= s[1]) for m in t.on_the_day())) for t in times)   # type: ignore[misc]

    def _wrong_claim(self, whole: str, times: list[Time]) -> bool:
        opened, closed = _OPEN.search(whole), _rx(_CLOSES.pattern, _SHUT.pattern).search(whole)
        if opened and closed and times and not whole[: max(opened.end(), closed.end())].strip().isascii():   # "పదిన్నరకి తెరిచి రాత్రి తొమ్మిదికి మూసేస్తాం": each time before its own verb
            end = min(opened.end(), closed.end())
            while end < len(whole) and not whole[end].isspace():
                end += 1
            if 0 < end < len(whole.rstrip(" .!।,")):
                return self._wrong_claim(whole[:end], _parted(whole[:end])) or self._wrong_claim(whole[end:], _parted(whole[end:]))
        if opened and closed and times:
            cut = max(opened.start(), closed.start())
            return self._wrong_claim(whole[:cut], _parted(whole[:cut])) or self._wrong_claim(whole[cut:], _parted(whole[cut:]))
        if closed and not opened:
            return self._wrong_closing(whole, times)
        if not opened:
            return not self._inside(times, whole) if times else False
        choices = self._span_choices(whole)
        if None in choices and not self._open_anyway(whole):
            return True   # a closed day called open
        if _NOW.search(whole) and not times and not self._hours.is_open(self._clock()):
            return True
        if not times:
            return False
        for i, t in enumerate(times):
            part = self._day_part(whole, times, t)   # "Monday to Friday 10 to 8, Saturday 10 to 2": each pair with its own days
            before = times[i - 1] if i else None
            if t.role == "to" and before is not None and before.role in ("from", "at"):
                own = all(any(x.minute == y.minute for y in self._asked.times) for x in (before, t)) or bool(_ALSO.search(whole)) or bool(_COMES.search(whole))
                if not self._is_span(part, before, t) and not (own and self._inside([before, t], part)):
                    return True
            elif i + 1 < len(times) and times[i + 1].role == "to":
                continue
            elif t.role == "to":
                if not self._fits(part, lambda s, t=t: s[1] in t.on_the_day()):   # type: ignore[misc]
                    return True
            elif t.role == "from" or self._says_opening(whole, t):
                fits = self._fits(part, lambda s, t=t: s[0] in t.on_the_day())   # type: ignore[misc]
                if not fits and not (t.role == "from" and _COMES.search(whole) and self._inside([t], part)):
                    return True
            elif not self._inside([t], part, before_close=True):
                return True
        return False

    @staticmethod
    def _day_part(whole: str, times: Sequence[Time], t: Time) -> str:
        """The part of a clause that a time belongs to when several groups of days have their own times."""
        cuts = [0]
        for m in _DAY.finditer(whole):
            if any(cuts[-1] <= x.start and x.end <= m.start() for x in times):
                cuts.append(m.start())
        return next(whole[a:b] for a, b in zip(cuts, [*cuts[1:], len(whole)], strict=True) if a <= t.start < b)

    @staticmethod
    def _says_opening(whole: str, t: Time) -> bool:
        """"we open at 10", "పది గంటలకి ఓపెన్ అండీ": the time of opening, not "we are open at 4"."""
        return bool(_OPENS.search(whole)) or (not whole.isascii() and bool(_rx("ఓపెన", "ಓಪನ").search(whole[t.end:])) and not _rx("ఉంట|ఉంది|ఉన్న", "ಇರ|ಇದೆ").search(whole))

    def _wrong_closing(self, whole: str, times: list[Time]) -> bool:
        """"we close at 9", "closed by 9", "closed on Saturday"."""
        if times:
            for t in times:
                ends = bool(_CLOSES.search(whole)) or bool(_BY.search(whole[: t.start])) or t.role == "from"
                if t.role == "to" and not _CLOSES.search(whole):
                    right = self._fits(whole, lambda s, t=t: s[0] in t.on_the_day())   # type: ignore[misc]
                elif ends:
                    right = self._fits(whole, lambda s, t=t: s[1] in t.on_the_day())   # type: ignore[misc]
                else:
                    right = None in self._span_choices(whole) or self._fits(whole, lambda s, t=t: any(not s[0] <= m < s[1] for m in t.on_the_day()))   # type: ignore[misc]
                if not right:
                    return True
            return False
        local = self._clock().astimezone(IST)
        if _NOW.search(whole):
            return self._hours.is_open(local)
        if _EXCEPT.search(whole) or _OTHER_DAYS.search(whole) or not _SHUT.search(whole):
            return False
        days = _days_named(whole)
        if clock_words.dates(whole, local.date()) or _IS_TODAY.search(whole) or _IS_TOMORROW.search(whole) or _IS_DAY_AFTER.search(whole):
            for day in _dates_in(whole, local.date()):
                span = self._hours.span_on(day)
                if span is not None and day.weekday() not in self._notes.shut_days and not (day == local.date() and local.hour * 60 + local.minute >= span[1]):
                    return True
            return False
        dated = {date.fromisoformat(d).weekday() for d in self._hours.closed_dates}   # "closed on Friday" may mean the closed date that is a Friday
        return any(self._hours.spans[d] is not None and d not in dated and d not in self._notes.shut_days for d in days)

    def _wrong_visit_day(self, whole: str) -> bool:
        """"You can come on Sunday"."""
        if not _MAY_COME.search(whole) or "?" in whole or _NO_OR_ONLY.search(whole):
            return False
        named = _days_named(whole) or _dates_in(whole, self._today()) or _EVERY_DAY.search(whole)
        if not named or (_days_named(whole) & self._slots.days):
            return False
        return None in self._span_choices(whole) and not self._open_anyway(whole)

    def _plain_yes(self, whole: str, times: Sequence[Time]) -> bool:
        """The caller wants to come when the shop is closed, and the reply begins with a yes that names no hours."""
        q = self._asked
        if not q.visit or q.other or not (_YES.search(whole) or _AGREES.search(whole)) or _NO_OR_ONLY.search(whole) or (_CLAIM.search(whole) and times):
            return False
        days = {d.weekday() for d in q.days}
        if days & self._slots.days and (not q.times or all(self._slots.has(t, days) for t in q.times)):
            return False
        if q.now and not q.times and not q.days:
            return not self._hours.is_open(self._clock())
        if len(q.days) == 1 and not q.many and self._hours.span_on(q.days[0]) is None:
            return not days <= self._notes.open_days
        return bool(q.times) and not self._inside(q.times, "")

    def _ready(self, whole: str, language: str) -> str:
        """The ready sentence in place of a wrong one: about the one day the caller named, else the one in the clause, else the week."""
        now = self._clock()
        today = now.astimezone(IST).date()
        clause_days = _dates_in(whole, today)
        day = self._asked.days[0] if len(self._asked.days) == 1 and not self._asked.many else clause_days[0] if len(clause_days) == 1 and not _MANY.search(whole) and not _EXCEPT.search(whole) else None
        if day is None:
            return self._hours.week(language, today)
        if self._hours.span_on(day) is None and self._hours.spans[day.weekday()] is None and not self._asked.days:
            return self._hours.week(language, today)   # "yes, open on Sunday": the week says the closed day and the open ones
        return about_day(self._hours, day, now, language, self._asked.by_name if self._asked.days else _by_name(whole))


def guard_for(pack: Any, slots: Sequence[str] = ()) -> Guard | None:
    """The guard of a call or a practice with this fact pack; None when the shop saved no hours. `slots`: the free visit times the call may offer."""
    hours = getattr(pack, "shop_hours", None)
    return Guard(hours, slots=slots) if hours is not None else None
