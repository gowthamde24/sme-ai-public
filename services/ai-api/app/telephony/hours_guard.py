"""What a call says about opening hours, made safe (24 Dec 2026, third version after two independent reviews: word lists of WRONG sentences are never complete).

A. The caller asks about the hours or a day and EVERY word of the turn is in a small known set ("are you open at 9 PM?", "ఆదివారం ఓపెన్ ఉంటుందా?"): CODE answers (`answer`), worked out from the saved week and the closed dates. "Yes" only
   when the day and the time asked for were read and lie inside the hours, "no" only when they surely do not, else the plain hours. One unknown word ("is the PARCEL open?") and the model answers, judged by B.
B. Every other turn is distrusted: a clock time in a clause must be a saved opening or closing time in its right place and half of the day, a free time of the calendar, a time of the notes beside its own label (lunch, a festival), or lie
   inside the open hours where it is a visit or the caller's own time. A day called open or closed must be so. A clause that names ANOTHER subject itself (the tailor, a delivery, another branch, an order) is left alone; a harmless word
   elsewhere never switches the check off. A bare "yes" after a question about the hours, also one that was split over two turns, is judged like a whole sentence. A festival whose date moves (Diwali) gets neither yes nor no from anyone:
   the line that names who will find out, unless the owner's notes speak of it.

Only the wrong clause is replaced, the rest is kept, and nothing is joined onto a half-spoken sentence. Pure, except for the clock. The te, hi and kn sentences are DRAFTS for a native reader."""

# ruff: noqa: E501
from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from itertools import groupby
from typing import Any

from app.telephony import clock_words, visit_week
from app.telephony.clock_words import Time, nfc
from app.telephony.heard_script import own_letters
from app.telephony.shop_hours import (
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
_EVERY_DAY = _rx(r"every\s*day|all (?:the )?days|all week|seven days|7 days|24/7|daily|any day|every weekend|throughout the week", "ప్రతి\\s*రోజ|రోజూ|అన్ని రోజులు|ఏ రోజైనా|వారమంతా|డైలీ|ఏడు రోజుల", "(?<![\u0900-\u097f])हर (?:दिन|रोज)|रोज़|रोज\\b|रोजाना|सातों दिन|हफ्ते के सात दिन|किसी भी दिन|डेली", "ಪ್ರತಿದಿನ|ಪ್ರತಿ ದಿನ|ದಿನಾ|ಎಲ್ಲಾ ದಿನ|ಯಾವ ದಿನ ಬೇಕಾದ|ಏಳ[ುೂ] ದಿನ")
_MANY = _rx(r"(?:mon|tues|wednes|thurs|fri|satur|sun)days\b|\bevery\b|\beach\b", "ప్రతి", "(?<![\u0900-\u097f])हर\\s", "ಪ್ರತಿ")   # "on Fridays": the day in general, not the next one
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
_STATE = _rx(r"\bopen\b|\b(?:timings?|opening hours|business hours|working hours|shop hours|hours)\b|\b(?:we|shop|store)\s+(?:also\s+)?(?:work|run|operate)\b|\bwe(?:'re|’re| are| will be|'ll be)\s+(?:here|there|available|working)\b|round the clock|\b(?:seven|7) days (?:a|in a|of the) week\b",
             "వారంలో ఏడు రోజులు|తెరిచ|తెరచి|తీసి (?:ఉంట|ఉంది)|ఓపెన|టైమింగ్|(?:షాప్|షాపు|దుకాణం|shop)\\s+(?:కూడా\\s+)?(?:ఉంటుంది|ఉంటది|ఉంది|ఉంటాం)|(?:వారం|డే|day|రేపు|ఈ రోజు|రోజూ|కూడా)\\s+(?:కూడా\\s+)?(?:మేము\\s+|మేం\\s+)?ఉంటాం|మేము?ం?\\s+ఉంటాం|పని చేస్తాం",
             f"सातों दिन|हफ्ते के सात(?:ों)? दिन|{_B}खुल(?:ा|ी|े){_E}|ओपन|टाइमिंग|(?:दुकान|शॉप)\\s+(?:भी\\s+)?(?:रहती|रहेगी|चालू)|(?:को|भी|हम)\\s+(?:भी\\s+)?(?:रहते हैं|रहेंगे|मिलेंगे)", "ವಾರದ ಏಳ[ುೂ] ದಿನ|ತೆರೆದಿ|ತೆರೆದೇ|ತೆಗೆದಿರ|ತೆಗೆದಿದ|ಓಪನ|ಟೈಮಿಂಗ್|(?:ಅಂಗಡಿ|ಶಾಪ್)\\s+(?:ಇರುತ್ತ|ಇದೆ)|(?:ವಾರ|ವಾರವೂ|ವಾರನೂ|ನಾಳೆ|ಕೂಡ|ಸಹ)\\s+(?:ಕೂಡ\\s+)?(?:ನಾವು\\s+)?(?:ಇರ್ತೀವಿ|ಇರುತ್ತೇವೆ)")
_CLOSES = _rx(r"\bcloses\b|\b(?:we|shop|store|showroom|to|will|we'll|we’ll|usually|always|normally|generally|and|then)\s+(?:also |usually |normally |always )?(?:close|shut)\b|^\W*(?:close|shut)\b|\bclosing\b|\bshuts\b|\bclosed by\b",
              "మూస్తా|మూసేస్తా|(?:క్లోజ్|close|బంద్)\\s*(?:చేస్తా|చేసేస్తా|అవుతు|అయిపో)", "(?:बंद|क्लोज|close)\\s*(?:होत|होग|करत|कर दें|हो जात|हो जाए|कर देत)", "ಮುಚ್ಚುತ್ತ|ಮುಚ್ತ|(?:ಬಂದ್|ಕ್ಲೋಸ್|close)\\s*(?:ಮಾಡ|ಆಗ)")
_SHUT = _rx(r"\bclosed\b|\bshut\b|\bholiday\b|\bday off\b|\bweekly off\b|\b(?:is|are|on) (?:an? )?off\b", "మూసి|మూసే|సెలవ|క్లోజ్|బంద్|హాలిడే", "बंद|छुट्टी|क्लोज", "ಮುಚ್ಚಿ|ಬಂದ್(?!ರ)|ರಜೆ|ಕ್ಲೋಸ್")
_OPEN = _rx(_OPENS.pattern, _STATE.pattern)
_CLAIM = _rx(_OPENS.pattern, _STATE.pattern, _CLOSES.pattern, _SHUT.pattern)
_SHOP = _rx(r"\bshop\b|\bstore\b|\bshowroom\b|\bwe\b|\bwe['’]", "షాప్|షాపు|దుకాణం|మేము|మేం", "दुकान|शॉप|शोरूम|हम", "ಅಂಗಡಿ|ಶಾಪ್|ನಾವು")
_ALL_HOURS = _rx(r"\b(?:24|twenty[- ]four) ?(?:hours|hrs|x ?7|/ ?7)|round the clock|day and night|all night|even at night|\bnever close|\balways open\b(?! to)|\bopen always\b", f"(?:24|ఇరవై నాలుగు) గంటలు|రోజంతా|(?:ఎప్పుడూ|ఎల్లప్పుడూ)\\s+(?:{_L}+\\s+)?(?:ఓపెన|తెరిచ)", f"(?:24|चौबीस|२४) घंटे|दिन रात|हमेशा\\s+(?:{_L}+\\s+)?(?:खुल|ओपन)", f"(?:24|ಇಪ್ಪತ್ತನಾಲ್ಕು) ಗಂಟೆ|ಯಾವಾಗಲೂ\\s+(?:{_L}+\\s+)?(?:ಓಪನ|ತೆರೆ|ತೆಗೆ)")
_NO_HOLIDAY = _rx(r"\bno holidays?\b|\b(?:a |an )?(?:(?:normal|regular|usual|full) )*working day\b", "సెలవు (?:లేదు|ఉండదు|కాదు)|పని దినం|వర్కింగ్ డే", "कामकाजी दिन|वर्किंग डे|छुट्टी नहीं(?: है| रहती| होती)?|काम चालू", "ರಜೆ (?:ಇಲ್ಲ|ಇರಲ್ಲ)|ಕೆಲಸದ ದಿನ|ವರ್ಕಿಂಗ್ ಡೇ")   # another way to say "open"
_ALSO = _rx(r"\balso\b|\btoo\b|\bas well\b", "కూడా", f"{_B}भी{_E}", "ಕೂಡ|ಸಹ")
_STILL = _rx(_NOW.pattern, r"\bstill\b", "ఇంకా|ఇప్పటికీ", "अब भी", "ಇನ್ನೂ|ಇನ್ನು")
_NOT = _rx(r"\bnot\b|n['’]t\b|\bnever\b|\bcannot\b", "కాదు|ఉండదు|ఉండం|ఉండరు|తెరవ(?:ం|రు|ము|దు)|కుదరదు|వద్దు|రాకండి", f"{_B}(?:नहीं|मत){_E}", "ಇಲ್ಲ|ರಲ್ಲ|ಯಲ್ಲ|ವುದಿಲ್ಲ|ಬೇಡ")
_QUOTED = _rx(r"\byou said\b|\byou asked\b|\byou told\b|\bif you\b.*\bknow\b|\bwant to know\b", "అన్నారు|అడిగారు", "आपने कहा|आपने पूछा", "ಅಂದ್ರಿ|ಹೇಳಿದ್ರಿ|ಕೇಳಿದ್ರಿ")
_BY = re.compile(r"\b(?:by|before)\s*$", re.IGNORECASE)
# "closed at the time you asked for", without saying which: judged by the hour the caller named
_THAT_TIME = _rx(r"\b(?:at|by|during|around) (?:that|this|the|your) (?:time|hour)\b|\b(?:time|hour) (?:that )?you(?:'ve| have)? (?:asked|mentioned|said|want|named)|\bthat (?:time|hour|late|early)\b|\bby then\b|\bthen\W*$",
                 "(?:ఆ|అడిగిన|చెప్పిన|అన్న|కోరిన|అనుకున్న)\\s*(?:సమయ|టైమ|టైం|గంట|వేళ)|ఈ (?:సమయ|టైమ|టైం)|అప్పుడు|అప్పటికి", f"उस (?:समय|वक्त|वक़्त|टाइम)|(?:पूछ|बता|कह){_L}*(?:\\s+(?:हुए|गए|गया|है|था))?\\s+(?:समय|वक्त|टाइम)|{_B}तब{_E}(?! तक)",
                 f"(?:ಆ|ಕೇಳಿದ|ಹೇಳಿದ|ಅಂದ)\\s*(?:ಸಮಯ|ಟೈಮ|ಹೊತ್ತ|ಗಂಟೆ)|{_B}(?:ಆಗ|ಅವಾಗ){_E}")
_THAT_DAY = _rx(r"\b(?:that|this) day\b", "ఆ\\s*(?:రోజు|నాడు)", f"उस दिन|{_B}उस रोज", "ಆ\\s*ದಿನ|ಅವತ್ತು|ಅಂದು")
_ON_A_DAY = re.compile(nfc(rf"({_L}+)\s+(?:को|కో|ಕೋ|రోజు|నాడు|(?:के )?दिन|ದಿನ|day){_E}|\bon\s+({_L}+)"), re.IGNORECASE)   # an unknown word here may be a day
# the notes of owners who type Telugu, Hindi or Kannada in English letters ("Ee roju shop undadu", "Aaj dukaan band hai"), as the words the rules below know
_TODAY_LATIN, _SHOP_LATIN = r"(?:ee?\s?roju|i\s?roju|ivv?ala|aaj|aj|ivattu|today)", r"(?:shop|store|duk+aa?n(?:am)?|dukh?an(?:am)?|angadi)"
_LATIN: tuple[tuple[re.Pattern[str], str], ...] = tuple((re.compile(rf"\b(?:{a})\b", re.IGNORECASE), b) for a, b in (
    (_TODAY_LATIN, "today"), (r"r[ae]pu|repati|kal|naale", "tomorrow"), ("aadivaa?ram|adivaa?ram|ravivaa?r|itvaa?r|bh?aanuvaa?ra|bhanuvaa?ra", "sunday"), ("somavaa?ram?|somvaa?r", "monday"), ("mangalavaa?ram?|mangalvaa?r", "tuesday"), ("budh?avaa?ram?|budhvaa?r", "wednesday"),
    ("guruvaa?ram?|guruvaa?r", "thursday"), ("sh?ukravaa?ram?|sh?ukravaa?r", "friday"), ("sh?anivaa?ram?|sh?anivaa?r", "saturday"), ("tarikh|tareekh|taareekh|tedi|tariku", "తేదీ"), (r"tak|varaku|daaka|varege|tanaka", "తక్"),
    (r"nahi(?:n|m)? (?:khul\w*|khol\w*)|(?:khul\w*|khol\w*) nahi\w*|terava(?:m|mu|ru|du)|teriyalla|teg[ei]yalla", "closed"), (r"selavu|ch?hutt?i|raje|avkash|(?<=day )off(?! ?(?:season|\d))", "closed"), (r"(?<!\S)bandh?(?= on )|(?<!hair )(?<!wrist )(?<!rubber )(?<!wedding )(?<!shop )(?<!day )(?<!tomorrow )bandh?(?=\W*$)", "closed"), (r"bandh?(?= (?:hai|he|rah\w*|hoga|hogi|unt\w*|undi|ir\w*|ide|today|tomorrow)\b)", "closed"),
    (rf"(?:(?<=shop )|(?<=day )|(?<=tomorrow ))bandh?(?! ?gala)|{_SHOP_LATIN}\s+(?:(?:today|tomorrow|\w+day)\s+)?(?:band|bandh|und[ae]du|undamu?|ledu|lem[ui]?|nahi(?:n|m)? hai|irall?a|irolla|illa)", "shop closed"), (r"(?:memu|mem|hum|ham|naavu|navu)\s+(?:(?:today|tomorrow|\w+day)\s+)?(?:und[ae]mu?|undam|lemu?|nahi\w* (?:hai|hain|rahenge)|irall?a|irolla)", "we are closed"),
    (r"theru\w*stha?a?mu?|teru\w*sta+mu?|teristamu?|khuleg[ai]|kholenge|khulega|tereyu\w+|tegey\w+|tegitivi", "opens"), (r"nunch?i|nundi|se|inda", "from"), (r"tarv[ao]a?ta|tharuvatha|ke baad|nantara", "after"), (r"malli|mall[ie]|phir|fir|matte", "again"), (_SHOP_LATIN, "shop")))


def _in_known_words(text: str) -> str:
    for rx, word in _LATIN:
        text = rx.sub(word, text)
    return text.replace("తక్", "till").replace("రేపటి", "రేపు ")


_AGAIN_SAID = _rx(r"\bagain\b|\bre-?open|\bback (?:on|from|by|at)\b|\bresum", "మళ్ళీ|మళ్లీ|తిరిగి", f"{_B}(?:फिर|फिर से|दोबारा|वापस){_E}", "ಮತ್ತೆ|ಪುನಃ")
_FROM_THEN = _rx(r"\bfrom\b|\bafter\b|\bonly on\b", "నుంచి|నుండి|తర్వాత|తరువాత", f"{_B}से{_E}|के बाद", "ಯಿಂದ|ದಿಂದ|ರಿಂದ|ನಂತರ|ಆಮೇಲೆ")
_IN_MONTH = re.compile(rf"\b(?:in|from|till|until|whole|all|during)\s+(?:{'|'.join(w for words in clock_words._MONTH_WORDS for w in words if w.isascii())})\b|{_B}(?:{'|'.join(w for words in clock_words._MONTH_WORDS for w in words if not w.isascii() and len(w) > 3)})", re.IGNORECASE)
_TILL_THE = re.compile(r"\b(?:till|until|upto|up to)\s+(?:the\s+)?(?P<a>1[3-9]|2\d|3[01])(?:st|nd|rd|th)?\b(?![:.]\d)|(?<![\d:.])(?P<b>1[3-9]|2\d|3[01])\s*(?:तक|వరకు|దాకా|ವರೆಗೆ|ತನಕ|till\b(?!\s*\d))", re.IGNORECASE)   # a day of the month
# what a line of the notes says: the shop (we) is shut or not there; or it is about another thing (a price, an item, the parking gate)
_CLOSING_NOTED = _rx(_SHUT.pattern, _CLOSES.pattern, r"\bholidays\b|\bon leave\b|\bleave on\b|\bvacation\b|\brenovat|\bno work\b|\bout of (?:station|town)\b|\b(?:we|i|am|are|is|be|owner|family)\s+away\b(?! from)|\b(?:family|our|owner'?s|house) (?:wedding|function|marriage)\b",
                     f"{_B}లీవ్|ఇంట్లో పెళ్[లళ]ి|రెనొవేష|ఊర(?:ికి|్లో|ిలో|ు)\\s+(?:వెళ|లే|ఉండ)|(?:మేము|మేం)\\s+(?:{_L}+\\s+){{0,3}}(?:ఉండం|ఉండము|లేము|లేం)", f"अवकाश|{_B}लीव{_E}|घर में शादी|रेनोवेश|मरम्मत|शहर से बाहर|बाहर गए|गाँव गए|{_B}हम\\s+(?:{_L}+\\s+){{0,3}}नहीं (?:हैं|रहेंगे|मिलेंगे)", f"ಮನೆಯಲ್ಲಿ ಮದುವೆ|ನವೀಕರಣ|ರಜಾ|ಊರಿಗೆ ಹೋಗ|ಊರಲ್ಲಿ ಇ[ರಲ]|{_B}ನಾವು\\s+(?:{_L}+\\s+){{0,3}}(?:ಇರಲ್ಲ|ಇರೋದಿಲ್ಲ|ಇರುವುದಿಲ್ಲ)")
_NO_SHOP_THEN = _rx(r"\bno (?:shop|store|business)\b(?! (?:is|like|has|can)\b)|\b(?:shop|store|showroom|we)\b[^,.]*(?:\bnot|n['’]t)\s+(?:be\s+)?(?:there|here)\b|\b(?:shop|store|showroom|we)\b[^,.]*\b(?:not |un)available\b|\b(?:not |un)available (?:on|till|until|from|today|tomorrow)\b", f"(?:షాప్|షాపు|దుకాణం|అంగడి)\\s+(?:{_L}+\\s+){{0,3}}(?:ఉండదు|లేదు)", f"(?:दुकान|शॉप|शोरूम)\\s+(?!में|पर)(?:{_L}+\\s+){{0,3}}नहीं{_E}(?!\\s+(?:बंद|छुट्टी))", f"(?:ಅಂಗಡಿ|ಶಾಪ್)\\s+(?:{_L}+\\s+){{0,3}}(?:ಇರಲ್ಲ|ಇಲ್ಲ|ಇರೋದಿಲ್ಲ|ಇರುವುದಿಲ್ಲ)")
_NO_CLOSING = _rx(r"\bclosed?[- ](?:neck|collar|toe|to|by)\b|\bclosing (?:sale|stock|offer|price)|\b(?:our |family )?(?:wedding|marriage|function)s? (?!(?:on|at|in|today|tomorrow|this|from|till|until|for|is|of)\b)[a-z]+", "బంద్\\s?గ[లళ]ా?|క్లోజ్డ్? నెక్", "बंद\\s?गल[ाेि]|क्लोज्?ड? नेक", "ಬಂದ್\\s?ಗ[ಲಳ]ಾ?|ಕ್ಲೋಸ್ಡ್? ನೆಕ್")
_A_THING = _rx(r"\bsaree|\bsari\b|\bsuits?\b|\bdress|\bkurt|\bdiscount|\bdesign|\bexchange|\breturns?\b|\brefund|\bgate\b|\blift\b|\bfloor\b|\bshopping\b|\bprice|\brates?\b|\boffers?\b|\bcollections?\b|\bstock\b|\bsales?\b|\barrivals?\b|\bpopular\b|\bpattu\b", "చీర|పట్టు|సూట్|డ్రెస్|డిజైన్|డిస్కౌంట్|ఎక్స్\u200c?చేంజ్|గేట్|లిఫ్ట్|ధర|ఆఫర్|కలెక్షన్|స్టాక్|సేల్", "साड़|पट्टू|सूट|ड्रेस|डिज़ाइन|डिजाइन|डिस्काउंट|छूट|एक्सचेंज|वापसी|गेट|लिफ्ट|ऑफर|ऑफ़र|कलेक्शन|स्टॉक|सेल", "ಸೀರೆ|ಪಟ್ಟು|ಸೂಟ್|ಡ್ರೆಸ್|ಡಿಸೈನ್|ಡಿಸ್ಕೌಂಟ್|ರಿಯಾಯಿತಿ|ಎಕ್ಸ್\u200c?ಚೇಂಜ್|ಗೇಟ್|ಲಿಫ್ಟ್|ಆಫರ್|ಕಲೆಕ್ಷನ್|ಸ್ಟಾಕ್|ಸೇಲ್")
_STOCK_TAKING = _rx(r"\b(?:stock|inventory)[- ]?(?:taking|check\w*|count\w*|audit)", "స్టాక్\\s?(?:చెక|లెక్క|టేకింగ్|కౌంట)", "स्टॉक\\s?(?:चेक|टेकिंग|गिन|की गिन|काउंट)", "ಸ್ಟಾಕ್\\s?(?:ಚೆಕ್|ಟೇಕಿಂಗ್|ಲೆಕ್ಕ|ಎಣಿ|ಕೌಂಟ್)")   # a day for it is a closed one, or may be
_AT_HOME = _rx(r"\bwedding\b|\bmarriage\b|\bfunction\b|\bevent\b|\bowner\b|\bteam\b|\bstaff\b", "పెళ్లి|పెళ్ళి|ఫంక్షన్|ఓనర్", "शादी|फंक्शन|ओनर", "ಮದುವೆ|ಫಂಕ್ಷನ್|ಓನರ್")   # a reason to close, and no other subject
_TILL = _rx(r"\b(?:till|until|upto|up to|only)\b", "వరకు|వరకూ|దాకా|మాత్రమే", f"{_B}(?:तक|सिर्फ|केवल){_E}", "ವರೆಗೆ|ವರೆಗೂ|ತನಕ|ಮಾತ್ರ")
_DO_NOT_OPEN = _rx(r"(?:\bnot|n['’]t|\bnever)\s+(?:be\s+)?(?:open|working)\b", "తెరవ(?:ం|ము|రు|దు)|తీయ(?:ం|ము|రు)|తెరిచి ఉండ[దం]", "नहीं (?:खुल|खोल)|खुल\\S* नहीं", "ತೆರೆಯುವುದಿಲ್ಲ|ತೆರೆಯಲ್ಲ|ತೆಗೆಯಲ್ಲ|ತೆಗೆಯುವುದಿಲ್ಲ")
_NOT_THERE = _rx("ఉండదు|ఉండం", "नहीं (?:रहती|रहेगी|खुल)", "ಇರಲ್ಲ|ಇರೋದಿಲ್ಲ|ಇರುವುದಿಲ್ಲ|ತೆರೆದಿರ")
_IF_SHUT = _rx(r"\b(?:if|when|before|after|once|unless)\b", "ఉంటే|ఉన్నప్పుడు|అయితే|ముందు", f"{_B}(?:अगर|यदि|जब){_E}|से पहले", "ಇದ್ದರೆ|ಇದ್ರೆ|ಇದ್ದಾಗ|ಮೊದಲು|ಮುಂಚೆ")
_A_NUMBER = re.compile(r"(?<![\d.,:])(?:1[0-2]|0?[1-9])(?![\d.,:]*\d)")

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
_FESTIVALS: tuple[re.Pattern[str], ...] = tuple(_rx(x) for x in (   # one line per festival: what the notes say about one says nothing about another
    "diwali|deepa[vw]ali|divali|దీపావళి|ది(?:వా|వ్వా)[ళల]ి|దీవా[ళల]ి|दिवाली|दीवाली|द[ीि]पावली|ದೀಪಾವಳಿ|ದ[ಿೀ]ವಾಳಿ", f"dasa?ra\\b|dus+h?era|dussehra|dasera|vijaya ?dash?ami|దసరా|దశరా|విజయదశమి|{_B}దశమి|दशहरा|दसहरा|दसरा|विजय\\s?दशमी|ದಸರ|ದಶರಾ|ವಿಜಯದಶಮಿ|{_B}ದಶಮಿ",
    "\\by?uga+di|ఉగాది|యుగాది|उगाद[िी]|युगाद[िी]|ಯುಗಾದಿ|ಉಗಾದಿ|telugu new year|తెలుగు కొత్త సంవత్సరం", "sankranth?i|pongal|bhogi|kanuma|సంక్రాంతి|పొంగల్|భోగి|కనుమ|संक्रांत[िी]|संक्रान्त[िी]|पोंगल|ಸಂಕ್ರಾಂತಿ|ಪೊಂಗಲ್",
    f"\\bholi\\b|హోలీ|{_B}హోలి|{_B}హోళి|{_B}होली{_E}|ಹೋಳಿ|{_B}ಹೋಲಿ", f"\\beid\\b|ramza+n|ramadh?an|bakrid|m[uo]harram|{_B}ఈద్|రంజాన్|రమజాన్|రమదాన్|బక్రీద్|మొహర్రం|ముహర్రం|{_B}ईद{_E}|रमज़ान|रमजान|रमदान|बकरीद|बक़रीद|मुहर्रम|मोहर्रम|{_B}ಈದ್|ರಂಜಾನ್|ರಮಜಾನ್|ರಮ್ಜಾನ್|ಬಕ್ರೀದ್|ಮೊಹರಂ|ಮೊಹರ್ರಂ|ಮುಹರ್ರಂ",
    "good friday|గుడ్[\\s\u200c]*ఫ్రైడ[ేె]|गुड\\s*फ्राइडे|ಗುಡ್[\\s\u200c]*ಫ್ರೈಡ[ೇೆ]", "easter|ఈస్టర్|ईस्टर|ಈಸ್ಟರ್",
    "vinayaka? cha\\w+|ganesha? cha\\w+|వినాయక\\s?చ(?:వి|తు)|గణే[షశ]్?\\s?చ(?:వి|తు)|(?:गणेश|विनायक)\\s?चतुर्थी|(?:ಗಣೇಶ|ವಿನಾಯಕ)\\s?(?:ಚತುರ್ಥಿ|ಚೌತಿ|ಹಬ್ಬ)|ಗಣಪತಿ ಹಬ್ಬ", "nava?rath?ri|నవరాత్ర|नवरात्र|ನವರಾತ್ರ", "sh?iva?rat+h?ri|శివరాత్రి|शिवरात्र[िी]|ಶಿವರಾತ್ರಿ", "\\b(?:sri ?)?rama? ?navami|రామ\\s?నవమి|राम\\s?नवमी|ರಾಮ\\s?ನವಮಿ",
    "janmashtami|krishna ?ashtami|krishnashtami|gokulashtami|కృష్ణాష్టమి|జన్మాష్టమి|जन्माष्टमी|कृष्णाष्टमी|ಜನ್ಮಾಷ್ಟಮಿ|ಕೃಷ್ಣಾಷ್ಟಮಿ",
    f"rakhi|raksha ?bandhan|రాఖ[ీి]|రక్షా\\s?బంధన్|{_B}राखी|रक्षा\\s?बंधन|रक्षा\\s?बन्धन|ರಾಖಿ|ರಕ್ಷಾ\\s?ಬಂಧನ", f"\\bonam\\b|ఓణం|{_B}ఓనం|ओणम|{_B}ओनम|ಓಣಂ|{_B}ಓನಂ", "varalaksh?mi (?:vrat|pooja|puja)|varamahalaksh?mi|వరలక్ష్మ[ిీ]\\s?(?:వ్రతం|పూజ)|वरलक्ष्मी\\s?व्रत|ವರಮಹಾಲಕ್ಷ್ಮ[ಿೀ]|ವರಲಕ್ಷ್ಮ[ಿೀ]\\s?(?:ವ್ರತ|ಹಬ್ಬ|ಪೂಜೆ)",
    "akshaya? t|అక్షయ\\s?(?:తృతీయ|తదియ)|अक्षय\\s?तृतीया|ಅಕ್ಷಯ\\s?(?:ತೃತೀಯ|ತದಿಗೆ)", "christmas|x-?mas|క్రిస్\u200c?మస్|క్రిస్టమస్|క్రిష్మస్|क्रिसमस|क्रिस्मस|ಕ್ರಿಸ್\u200c?ಮಸ್", "new year|న్యూ\\s?ఇయర్|కొత్త సంవత్సరం|नया साल|नए साल|नये साल|न्यू\\s?ईयर|न्यू\\s?इयर|ನ್ಯೂ\\s?ಇಯರ್|ಹೊಸ\\s?ವರ್ಷ",
    "festivals?(?: days?)?|\\bpuja\\b|పండగ|పండుగ|త్యోహార్|त्योहार|त्यौहार|ಹಬ್ಬ"))
_FESTIVAL = _rx(*(rx.pattern for rx in _FESTIVALS))   # (Christmas and the new year stand in clock_words.dates as well: here only their eve, week or season is left)
_ON_FESTIVAL = _rx(rf"\b(?:on|for|during|this|at)\s+(?:the\s+|this\s+)?(?:{_FESTIVAL.pattern})", rf"(?:{_FESTIVAL.pattern}){_L}*\s*(?:day\b|రోజు|నాడు|కి{_E}|కూడా|के दिन|को{_E}|पर{_E}|में{_E}|भी{_E}|ದಿನ|ದಂದು|ಗೆ{_E}|ಕ್ಕೆ{_E})", rf"(?:{_FESTIVAL.pattern})(?:కి|కు|ಗೆ|ಕ್ಕೆ|ದಿನ|ದಂದು)")
_LUNCH = _rx(r"\blunch|\bbreak\b", "లంచ్|భోజన", "लंच|खाने का", "ಊಟ|ಲಂಚ್")
# a break in the day (a reply that speaks of one, and a note that gives only its length: "prayer break of one hour")
_BREAK = _rx(r"\blunch|\bbreak\b|\bprayers?\b|\bnamaa?z\b|\bpoo?ja\b", "లంచ్|భోజన|విరామ|బ్రేక్|నమాజ్|ప్రార్థన|పూజ", "लंच|ब्रेक|खाने|खाना|भोजन|विराम|नमाज|पूजा|प्रार्थना", "ಊಟ|ಲಂಚ್|ಬ್ರೇಕ್|ವಿರಾಮ|ನಮಾಜ್|ಪೂಜೆ|ಪ್ರಾರ್ಥನೆ")
_A_WHILE = _rx(r"\bhours?\b|\bminutes?\b|\bmins?\b", "గంట|నిమి", "घंट|मिनट", "ಗಂಟೆ|ನಿಮಿಷ")
_MIDDAY = _rx(r"\bnoon\b|\bafternoons?\b", "మధ్యాహ్న", "दोपहर", "ಮಧ್ಯಾಹ್ನ")
# numbers in a note that are no times: "1 to 5 kg", "sizes 6 to 12"
_THING_AFTER = _rx(r"^[\s-]*(?:(?:lunch|pooja|puja)\s+(?:box|bag|hall|set|item|piece|plate|saree)|(?!(?:is|closes|opens|always|afternoons|evenings|mornings|[a-z]+days)\b)[a-z]+s\b|days\b|kgs?\b|kilo|gram|lit(?:er|re)|met(?:er|re)|cm\b|inch|feet|ft\b|people|percent|%|floor|cross|main|street|road|block|standard|std\b|yard|piece|saree|size|colou?r)",
                   "^\\s*(?:కేజీ|కిలో|గ్రా|లీటర్|మీటర్|గజ|పీస్|చీర|సైజ|రంగు|కలర్|మంది|రోజు|నెల|వారా|సంవత్స|ఏళ్|అంగుళ|ఇంచ్|సెట్|అంతస్తు|ఫ్లోర్|శాతం|పర్సెంట్|డిజైన్|రకా|తులా|ఐటమ్|నిమి|గంటలు)", "^\\s*(?:किलो|केजी|ग्राम|लीटर|मीटर|गज|पीस|साड़|साइज|रंग|कलर|लोग|दिन|महीन|हफ्त|साल|इंच|फुट|सेट|मंज़िल|मंजिल|फ्लोर|प्रतिशत|परसेंट|डिज़ाइन|डिजाइन|तरह|आइटम|तोला|मिनट|घंट)",
                   "^\\s*(?:ಕೆಜಿ|ಕಿಲೋ|ಗ್ರಾಂ|ಲೀಟರ್|ಮೀಟರ್|ಗಜ|ಪೀಸ್|ಸೀರೆ|ಸೈಜ್|ಬಣ್ಣ|ಕಲರ್|ಜನ|ದಿನ|ತಿಂಗಳ|ವಾರ|ವರ್ಷ|ಇಂಚ್|ಅಡಿ|ಸೆಟ್|ಮಹಡಿ|ಫ್ಲೋರ್|ಶೇಕಡ|ಪರ್ಸೆಂಟ್|ಡಿಸೈನ್|ಬಗೆ|ಐಟಂ|ತೊಲ|ನಿಮಿಷ|ಗಂಟೆಗಳು)", f"^\\s*(?:{clock_words._MONEY.pattern})")
_THING_BEFORE = _rx(r"(?:\bsizes?|\bages?|\baged|\bclass(?:es)?|\bstd|\bstandard|\bno|\bnumbers?|\brs|\bbuy|₹|సైజు?లు?|వయసు|రూ|साइज़?|उम्र|रु|ಸೈಜ್|ವಯಸ್ಸು|ರೂ)[\s.:]*(?:from\s+)?$")
_SAYS_NO = _rx(r"^\W*(?:sorry\W+)?no\b", "^\\W*(?:లేదు|లేదండ)", "^\\W*(?:जी\\s+)?नहीं", "^\\W*ಇಲ್ಲ")
_AGAIN_OPEN = _rx(r"\bopen(?:s|ing)?\s+(?:up\s+)?again\b|\bagain\s+open|\breopen|\bback (?:at|by|in)\b", "(?:మళ్ళీ|మళ్లీ|తిరిగి)[^,.]*(?:తెర|తీస|ఓపెన)", "(?:फिर|दोबारा|वापस)[^,।]*(?:खुल|खोल|ओपन)", "(?:ಮತ್ತೆ|ಪುನಃ)[^,.]*(?:ತೆರೆ|ತೆಗ|ಓಪನ)")
_HALF_DAY = _rx(r"\bhalf[- ]?day\b", "హాఫ్ డే|సగం రోజు|ఒంటిపూట|ఒంటి పూట", "हाफ डे|हाफ़ डे|आधा दिन|आधे दिन", "ಹಾಫ್ ಡೇ|ಅರ್ಧ ದಿನ")
_LABELS = (*_FESTIVALS, _LUNCH, _HALF_DAY, _rx("season|సీజన్|सीज|ಸೀಸನ್|wedding|పెళ్లి|పెళ్ళి|शादी|ಮದುವೆ"), _rx("special|స్పెషల్|स्पेशल|ಸ್ಪೆಷಲ್"), _rx(r"\beve\b"), _rx("appointment|request|అపాయింట్|अपॉइंट|ಅಪಾಯಿಂಟ್"),
           _rx(r"\bfirst\b|మొదటి|पहला|पहले|ಮೊದಲ"), _rx(r"\blast\b|చివరి|आखिरी|ಕೊನೆಯ"), _rx(r"\bsecond\b|\bthird\b|\bfourth\b|alternate|every other|రెండో"))   # words that name a day unlike the others: they count only when the notes hold the same one
_SPECIAL = _rx(*(rx.pattern for rx in _LABELS))
_LATE = _rx(r"\b(?:open|here|there|work|working|run)\s+(?:till |until |very |quite )?late\b|\bopen (?:till |until )?late\b|\blate (?:at |in the )?(?:night|evening|hours)\b", "లేట్ (?:నైట్ )?వరకు|లేట్‌?గా|ఆలస్యంగా|చాలా రాత్రి వరకు", "देर (?:रात )?तक|देर रात", "ತಡರಾತ್ರಿ|ತಡ ರಾತ್ರಿ|ಲೇಟ್ ವರೆಗೆ|ಲೇಟ್ ನೈಟ್")
_EARLY = _rx(r"\b(?:open|opens|here|there|start|starts)\s+(?:very |quite |pretty )?early\b|\bearly (?:in the )?morning\b", "పొద్దున్నే తెర|తెల్లవారు|తొందరగా తెర|ఎర్లీ", "जल्दी खुल|सुबह[- ]सुबह|सवेरे ही|सुबह जल्दी", "ಬೆಳಗ್ಗೆ ಬೇಗ|ಬೆಳಿಗ್ಗೆ ಬೇಗ|ಬೇಗ ತೆ|ಬೇಗ ಓಪನ್|ಮುಂಜಾನೆ")
_ANY_TIME = _rx(r"\b(?:any ?time|whenever)\b", "ఎప్పుడైనా|ఏ టైమ్‌?\\s?(?:లో|కి)?\\s?అయినా|ఏ టైం\\s?(?:కి|లో)?\\s?అయినా|ఎప్పుడు కావాలన్నా", "कभी भी|किसी भी (?:समय|टाइम|वक्त)|जब चाहें|जब मर्जी", "ಯಾವಾಗ ಬೇಕಾದ|ಯಾವಾಗಲಾದರೂ|ಯಾವಾಗ ಬೇಕಿದ್ರ|ಯಾವ ಟೈಮ್")
_IN_HOURS = _rx(r"\b(?:during|within|when we are open|while we are open|in our|between)\b", "ఉన్నప్పుడు|మధ్య", "के बीच|खुले रहने", "ಮಧ್ಯ|ಇದ್ದಾಗ")
_N_DAYS = re.compile(r"\bopen\s+(?:for\s+|on\s+)?(?:only\s+)?(?P<n>one|two|three|four|five|six|[1-6])\s+days\b|\b(?P<m>five|six|[56])\s+days\s+(?:a|in a|per)\s+week\b", re.IGNORECASE)

# ------------------------------------------------------------------------------------------------ a visit
_COMES = _rx(r"\bvisit|\bcom(?:e|ing)\b|\bwalk in\b|\bdrop (?:in|by)\b|\bstop by\b|\breach\b|\bsee you\b|\bwelcome\b", "విజిట్|రండి|వచ్చేయ|రావచ్చ|రావడ|రావాల|రాగల|రావొచ్చ|వస్తా|వచ్చే|వస్తే|రమ్మ",
             f"विज़िट|विजिट|{_B}आ(?:इए|इये|इएगा|ना|जाइए|ने|एँ|एं|ओ|ते|ती|ऊँ|ऊंगा|ऊंगी|ऊँगा|ऊँगी|एंगे|एँगे|\\s+सकत\\S*|\\s+जाइए|\\s+जाऊँ|\\s+जाना){_E}", "ವಿಸಿಟ್|ಬನ್ನಿ|ಬನ್ರಿ|ಬಂದ್ಬಿಡಿ|ಬಂದುಬಿಡಿ|ಬರಬಹು|ಬರ್ತ|ಬರುತ್ತ|ಬರೋ|ಬರಲು|ಬರಬೇಕು|ಬಂದ್ರೆ|ಬಂದರೆ")
_MAY_COME = _rx(r"\b(?:you can|please|do|yes,?|sure,?|you may|you could) (?:come|visit|drop)\b|^\W*(?:come|visit)\b|\bwelcome\b|\bsee you\b", "రావచ్చు|రావొచ్చు|రండి|వచ్చేయండి|వచ్చేయొచ్చు", f"{_B}(?:आइए|आइये|आइएगा|आ सकते|आ सकती|आ जाइए|आ जाइएगा|आ जाओ|चले आइए){_E}", "ಬನ್ನಿ|ಬನ್ರಿ|ಬಂದ್ಬಿಡಿ|ಬಂದುಬಿಡಿ|ಬರಬಹುದು")
# the caller says that they come themselves ("I will come on Sunday", "can I come at nine at night"), and nothing that may mean another place, another person, a no or the past (26 Dec 2026)
_I_COME = _rx(r"\b(?:i|we)(?:['’](?:ll|m|re|d))?(?:\s+(?:will|can|shall|am|are|may|might|would|could|want|wanted|like|plan|planning|to|be|just|also|then|please|definitely|think|have|need)){0,5}\s+(?:come|coming|visit|visiting|drop\s+(?:in|by)|stop\s+by|walk\s+in)\b",
              f"{_B}(?:వస్తాను|వస్తా|వస్తానండీ|వస్తానండి|వస్తాం|వస్తాము|వస్తున్నాను|వస్తున్నాం|వద్దామనుకుంటున్న{_L}*|రావాలనుకుంటున్న{_L}*|రావచ్చా|రావొచ్చా){_E}",
              f"{_B}(?:(?:आ|चला|चली|आ\\s+जा)?(?:ऊंगा|ऊंगी|ऊँगा|ऊँगी)|आएंगे|आएँगे|आयेंगे|आ\\s+जाएंगे|आ\\s+रहा\\s+हूँ|आ\\s+रही\\s+हूँ|आ\\s+रहे\\s+हैं|आ\\s+सकता\\s+हूँ|आ\\s+सकती\\s+हूँ|आ\\s+सकते\\s+हैं|आना\\s+(?:है|चाहता|चाहती|चाहते)){_E}",
              f"{_B}(?:ಬರ್ತೀನಿ|ಬರ್ತೀವಿ|ಬರ್ತೇನೆ|ಬರ್ತೇವೆ|ಬರುತ್ತೇನೆ|ಬರುತ್ತೇವೆ|ಬರ್ತಾ\\s+ಇದ್ದೀನಿ|ಬರಬಹುದಾ){_E}")
_NOT_TO_THE_SHOP = _rx(_NOT.pattern, _EXCEPT.pattern, r"\bno\b|\bbefore\b|\bafter\b|\bby\b|\btill\b|\buntil\b|\bbut\b|\bsince\b|\bbought\b|\btook\b|\bcame\b|\bif\b|\bwas\b|\bwere\b|\blast\b|\bhome\b|\bhouse\b|\bback\b|\bfrom\b|\btown\b|\bvillage\b|\bcity\b|\bto\s+(?!(?:come|visit|drop|stop|walk|your|the|see|buy|take|collect|shop|store|showroom)\b)", "ఇంటి|ఇంట్లో|ఊరి|ఊర్లో|ఊరు|నుంచి|నుండి|గత|పోయిన|లోపు|లోగా|లోపల|తర్వాత|తరువాత|ముందు|తీసుకున్నా|కొన్నా|లేను|లేదు|ఒకవేళ",
                       f"{_B}(?:घर|बाद|पहले|तक|लिया|ली|खरीदा|खरीदी|गाँव|गांव|शहर|से|पिछले|अगर|वापस|मायके){_E}", "ಮನೆ|ನಂತರ|ಆದ್ಮೇಲೆ|ಮೇಲೆ|ಮುಂಚೆ|ಮೊದಲು|ಒಳಗೆ|ಊರಿ|ಊರು|ಇಂದ|ಕಳೆದ")
# ... and we go on as if that were all right: we ask for their name or number, or which time, or write it down
_ASKS_WHO = _rx(r"\b(?:your|the)\s+(?:good\s+|full\s+)?(?:name|(?:phone\s+|mobile\s+|contact\s+)?number)\b", "మీ\\s+(?:పేరు|ఫోన్|మొబైల్|నంబర్|నెంబర్|name|number|phone)", "आपका\\s+(?:शुभ\\s+)?(?:नाम|नंबर|फोन|मोबाइल|name|number)", "ನಿಮ್ಮ\\s+(?:ಹೆಸರು|ನಂಬರ್|ಫೋನ್|ಮೊಬೈಲ್|name|number)")
_WHICH_TIME_MIXED = _rx("(?:ఏ|ಯಾವ) time")   # (the word in Latin letters)
_WRITES_DOWN = _rx(r"\bnoted\b|\bnoted\s+down\b|\bbooked\b|\b(?:i|we)(?:['’]ll| will| have|['’]ve)\s+(?:note|noted|book|booked)\b", "(?:నోట్|note|బుక్|book)\\s+(?:చేసుకున్న|చేసుకుంట|చేశా|చేస్త)|రాసుకున్న", "(?:नोट|note|बुक|book)\\s+कर|लिख\\s+लिया", "(?:ನೋಟ್|note|ಬುಕ್|book)\\s+ಮಾಡ|ಬರ್ಕೊಂಡ")
# our own question which time they will come; the times offered behind it ("at ten, or at twelve?") are about that visit
_WHICH_TIME = _rx(r"\b(?:what|which) time\b|\bwhen (?:would|will|can|do|are) you\b", "ఏ (?:సమయ|టైమ్|టైం)|ఎన్ని గంటలకి|ఎన్ని గంటలకు|ఎప్పుడు", "(?:कौन|कौनसा|कौन-सा)(?: सा| से)? (?:time|टाइम|समय|वक्त)|कितने बजे|किस (?:समय|टाइम|time)|कब", "ಯಾವ (?:ಸಮಯ|ಟೈಮ್)|ಎಷ್ಟು ಗಂಟೆಗೆ|ಎಷ್ಟೊತ್ತಿಗೆ|ಯಾವಾಗ")
_OR_ELSE = _rx(r"\b(?:or|and|at|in|the|maybe|around|about|say|perhaps|otherwise|o'clock)\b", f"లేక|లేదా|లేకపోతే|గంటలకా|గంటలకి|గంటలకు|{_B}(?:కా|కి|కు){_E}", f"{_B}(?:या|फिर|तो|को|बजे){_E}", "ಅಥವಾ|ಇಲ್ಲಾ|ಇಲ್ಲವಾ|ಗಂಟೆಗಾ|ಗಂಟೆಗೆ")
_COMES_FOR = _rx(r"\byou\s+(?:\w+\s+){0,2}(?:com(?:e|ing)|visit|drop|stop|reach|pick|collect)", f"{_B}మీరు{_E}|కోసం|తీసుకో|దగ్గరికి|దగ్గరకు", f"{_B}आप{_E}|के लिए|लेने|के पास|मिलने", f"{_B}ನೀವು{_E}|ಗೋಸ್ಕರ|ಗಾಗಿ|ತಗೊ|ತೆಗೆದುಕೊ|ಹತ್ತಿರ")   # "for the blouse", "to the tailor": they come, not the tailor
_NOT_A_VISIT = _rx(r"\bneed\b|\bfree\b", "కావాలి|ఫ్రీ|ఖాళీ", "चाहिए|फ्री|खाली|फ़्री", "ಬೇಕು|ಬೇಕಾ|ಫ್ರೀ|ಬಿಡುವ")   # "when do you need the saree?", "when are you free?"
# the owner's notes let people in outside the hours, or may do so: no offered time is changed then
_EARLIER = _rx(r"\bearl(?:y|ier)\b|\bbefore (?:we )?open|\brequest|\bappointment|\barrange|\bprior\b|\bin advance\b|\bcall (?:us )?(?:first|before)", "త్వరగా|తొందరగా|ముందుగా|ముందే|అపాయింట్|అడిగితే", "जल्दी|पहले|अपॉइंट|अपाइंट|अनुरोध", "ಬೇಗ|ಮೊದಲೇ|ಮುಂಚೆ|ಮುಂಚಿತ|ಅಪಾಯಿಂಟ್|ಕೇಳಿದರೆ")
# somebody or something ELSE comes, reaches or is ready ("your parcel will reach you at 5"): told by the form of the verb, never by a list of things. Such a clause is not about the shop's hours
_COMES_ITSELF = _rx(r"\b(?:reach(?:es)?|arrives?|arriving|comes)\b|\b(?:will|'ll|’ll|should|may|might|can)\s+(?:also\s+)?(?:come|be ready|be done|be delivered|be sent|be finished|get (?:it|them|there))\b|\b(?:is|are) (?:ready|coming|arriving)\b",
                    "వస్తుంది|వస్తుందా|వస్తది|వస్తాయి|వస్తాడు|వచ్చేస్తుంది|వచ్చేస్తాయి|చేరుతు|చేరుకుం|అందుతు|రెడీ|తయార", f"{_B}(?:आ\\s*जाए?ग[ाी]|आ\\s*जाती|आएग[ाी]|आयेग[ाी]|आएँ?गी|आता है|आती है|आ रह[ाी] है){_E}|पहुँच|पहुंच|मिल जाए|तैयार", "ಬರುತ್ತ(?!ೀ|ೇ|ಾರ)|ಬರತ್ತ|ಬರ್ತದೆ|ಬರ್ತವೆ|ಬರ್ತಾನೆ|ಬರ್ತಾಳೆ|ತಲುಪ|ಸಿಗುತ್ತ|ರೆಡಿ|ತಯಾರ")
_THEY_COME = _rx("వస్తారు|వచ్చేస్తారు", f"{_B}(?:आएंगे|आएँगे|आयेंगे|आते हैं){_E}", "ಬರ್ತಾರೆ|ಬರುತ್ತಾರೆ")   # they, or "you" when it is said
_WE_COME = _rx(r"\b(?:i|we)(?:'ll|’ll| will| can) (?:come|reach)\b", "వస్తాం|వస్తాను", f"{_B}(?:आऊँग|आऊंग)", "ಬರ್ತೀವಿ|ಬರ್ತೀನಿ|ಬರುತ್ತೇವೆ|ಬರುತ್ತೇನೆ")
_YOU_COME = _rx(r"\b(?:you|u|anyone|everyone)(?:'ll|’ll)?\s+(?:(?:will|can|may|should|could|also|please)\s+)*(?:come|reach|visit)\b|\b(?:i|we)\s+(?:come|reach|visit)\b")
_YOU = _rx("మీరు", f"{_B}आप{_E}", "ನೀವು")
_WE_STAY = _rx("ఉంటాం|ఉంటాము", "रहते हैं|रहेंगे", "ಇರ್ತೀವಿ|ಇರುತ್ತೇವೆ")   # "we are here till ten"
_THING_ASKED = _rx(r"\b(?:will|does|do|is|are|has|when|can)\s+(?:my|the|your|it|this|that|these|those|new|any)\b[^?]*\b(?:come|coming|reach|arrive|arriving|ready)\b")   # "will my parcel come tomorrow?"


def _comes_itself(clause: str, *, caller: bool = False) -> bool:
    if caller:
        return bool(_THING_ASKED.search(clause)) or bool(_COMES_ITSELF.search(clause)) and not clause.isascii()
    return bool(_COMES_ITSELF.search(clause) or _WE_COME.search(clause)) and not _YOU_COME.search(clause) or bool(_THEY_COME.search(clause)) and not _YOU.search(clause)


_YES = re.compile(nfc(r"^\W*(?:yes|yeah|yep|sure|okay|ok|of course|certainly|great|fine|perfect|no problem|absolutely|please come|you can|అవున|సరే|ఓకే|తప్పకుండా|రావచ్చు|రండి|అలాగే|ఖచ్చితంగా|जी|हाँ|हां|ज़रूर|जरूर|बिल्कुल|ठीक|आइए|आप आ सकते|ಹೌದು|ಖಂಡಿತ|ಸರಿ|ಓಕೆ|ಬನ್ನಿ|ಬರಬಹುದು|ಆಯ್ತು)"), re.IGNORECASE)
_NO_OR_ONLY = _rx(_NOT.pattern, r"\bno\b|\bsorry\b|\bclosed\b|\bonly\b", "లేదు|లేదండీ|సెలవు|మూసి|మాత్రమే|సారీ", f"{_B}(?:बंद|सिर्फ|केवल|माफ){_E}", "ರಜೆ|ಮುಚ್ಚಿ|ಬಂದ್ ಇ|ಮಾತ್ರ|ಕ್ಷಮಿಸಿ")
# a clause that is only yes, no, hello or "all right?"
_FILLER = re.compile(nfc(r"^\W*(?:(?:yes|yeah|no|nope|sure|okay|ok|hello|hi|of course|certainly|absolutely|sorry|good morning|good evening|good afternoon|sir|madam|ma'am|please|well|right|alright|all right|అవును|అవునండీ|అవునండి|లేదు|లేదండీ|లేదండి|సరే|సరేనా|సరేనండీ|హలో|నమస్కారం|అండీ|అండి|సార్|మేడం|సారీ|जी|हाँ|हां|नहीं|जी हाँ|ठीक|है|ना|नमस्ते|सर|मैडम|"
                         r"बिल्कुल|ज़रूर|माफ|कीजिए|ಹೌದು|ಇಲ್ಲ|ಸರಿ|ಸರಿನಾ|ರೀ|ಹಲೋ|ನಮಸ್ಕಾರ|ಖಂಡಿತ|ಸಾರ್|ಮೇಡಂ|ಓಕೆ|ఓకే|ఓకేనా|ओके|तो)\W*)+$"), re.IGNORECASE)
_STUB = re.compile(nfc(r"^\W*(?:(?:yes|yeah|no|sure|sir|madam|and|but|so|also)\W+)*(?:it|we|they|you|i|that|there|the shop|shop)(?:'ll|’ll|'re|’re|\s+(?:will|is|are|do|does|can|would|won't|isn't|aren't|don't|doesn't))(?:\s+(?:be|not|sir|madam|too|also|then|definitely|always))*\W*$"), re.IGNORECASE)   # "It will.", "Yes, we are."
_BARE_NO = re.compile(nfc(rf"^\W*(?:no|nope|sorry,? no|not|లేదు|లేదండీ|లేదండి|కాదు|కాదండీ|ఉండదు|ఉండం|नहीं|जी नहीं|ಇಲ್ಲ){_E}"), re.IGNORECASE)
_WE_ARE_OPEN = re.compile(nfc(r"^\W*(?:(?:yes|yeah|sure|అవును|అవునండీ|जी|हाँ|जी हाँ|ಹೌದು|ಹೌದು ರೀ)\W+)*(?:we(?:'re|’re| are) (?:still |now )?open|ఓపెన్(?:గా)? ఉన్నాం|ఓపెన్(?:గా)?నే? ఉంది|తెరిచే? ఉంది|तो खुला है|खुला है|खुले हैं|हम खुले हैं|ಓಪನ್ ಇದೆ|ಓಪನ್ ಇದ್ದೀವಿ|ತೆರೆದಿದೆ)(?: అండీ| जी| ರೀ| sir| madam)?\W*$"), re.IGNORECASE)   # said of this moment
_TIMINGS = _rx(r"\btimings?\b|\bhours\b", "టైమింగ్", "टाइमिंग", "ಟೈಮಿಂಗ್")
_AGREES = _rx(r"\bthat(?:'s|’s| is) (?:right|correct|true)\b|^\W*(?:right|correct|exactly|true)\b|\b(?:we|i|you|they|it|someone)(?:'ll| will| would) (?:definitely |surely )?be (?:here|there|open|around)\b|\b(?:is|that's|that is|be|works) (?:fine|ok|okay|good|perfect)\b|\bworks\b|\bno problem\b|\bsee you\b|\bwelcome\b|\bnoted\b|\bwill be waiting\b", "^\\W*(?:ఉంటాం|ఉంటాము|ఉంటారు|ఉంటుంది|ఉన్నాం|తీస్తాం|తెరుస్తాం|కరెక్ట్|నిజమే)|పర్లేదు|పర్వాలేదు|వెల్కమ్|స్వాగతం|నోట్ చేస", "ठीक है|ठीक रहेगा|चलेगा|स्वागत|^\\W*(?:सही|रहेंगे|रहते हैं|खुला रहेगा|मिलेंगे)", "^\\W*(?:ಇರ್ತೀವಿ|ಇರುತ್ತೇವೆ|ಇರುತ್ತೆ|ತೆಗೀತೀವಿ|ತೆಗೆಯುತ್ತೇವೆ|ಕರೆಕ್ಟ್|ನಿಜ)|ಸರಿ ಹೋಗುತ್ತೆ|ಪರವಾಗಿಲ್ಲ|ಸ್ವಾಗತ")
_AND_FIRST = re.compile(nfc(rf"^\W*(?:and|but|also|so|మరియు|और|लेकिन|ಮತ್ತು|ಆದರೆ){_E}\s*"), re.IGNORECASE)

# ------------------------------------------------------------------------------------------------ the caller's question
_HOW_ASKED = _rx(r"\bwhat\b(?!\s+about)|\bwhen\b|\bhow (?:late|long|early)\b|\btill when\b|\buntil when\b|\bwhich\b|\btimings?\b|\bhours\b|\btell me\b", "ఎప్పుడు|ఎప్పటి|ఎన్ని|ఎంత|ఏ\\s|ఏంటి|ఏమిటి|టైమింగ్|చెప్ప", "कब|कितने|किस|कौन|क्या टाइम|क्या समय|(?:टाइम|समय) क्या|टाइमिंग|बताइ", "ಎಷ್ಟು|ಎಷ್ಟೊತ್ತಿ|ಎಷ್ಟೊತ್ತು|ಯಾವಾಗ|ಯಾವ|ಏನು|ಟೈಮಿಂಗ್|ಹೇಳಿ")
_YES_NO = _rx(r"\?|\b(?:are|is|will|do|does|can|could|would|right|correct)\b", f"ా(?:\\s*(?:అండీ|అండి|సార్|మేడం|మేడమ్|షాప్|షాపు|దుకాణం))?\\W*(?:$|{_B}(?=\\w))|కదా", "क्या|(?:है|हैं|रहती|रहेगी|रहेगा|रहेंगे|रहता|रहते|होगी|होगा|ना|खुला|बंद)\\W*$", "(?:ಾ|ೇ|ಯಾ)(?:\\s*(?:ರೀ|ಸಾರ್|ಮೇಡಂ))?\\W*$|ಅಲ್ವಾ")
_PAST = _rx(r"\bwhy\b|\bwhere\b|\bwere\b|\bwas\b|\byesterday\b|\bdid\b|\bnext month\b|\bopened\b|permanent|for good\b|forever", "ఎందుకు|ఎక్కడ|నిన్న|మొన్న|పర్మనెంట్|శాశ్వత", "हमेशा के लिए|क्यों|कहाँ|कहां|थी\\b|थे\\b|था\\b", "ಯಾಕೆ|ಎಲ್ಲಿ(?!ವರೆಗೆ)|ನಿನ್ನೆ|ಶಾಶ್ವತ")
_OPEN_A_THING = re.compile(r"\b(?:open|close)(?:ing)?\s+(?:a|an|it|up|new|my|this (?!week|month|(?:mon|tues|wednes|thurs|fri|satur|sun)day|morning|evening|afternoon)|this$|that|these|those|one|the (?!shop|store|showroom|place|day|whole|\d))\b|\b(?:open|close)\s+to\b(?!\s*(?:\d|public))|\bclose\s+by\b(?!\s*\d)|\b(?:are|is) (?:you|it|the shop|your shop|shop) close\b(?! (?:at|by|on)\b)", re.IGNORECASE)
_WEEKEND = _rx("\\bweek(?:end|day)s?\\b|\\b(?:next|this) week\\b", "వీకెండ్", "वीकेंड", "ವೀಕೆಂಡ್")
_SHOP_WORD = r"(?:shop|store|showroom|షాప్|షాపు|దుకాణం|అంగడి|दुकान|शॉप|शोरूम|ಅಂಗಡಿ|ಶಾಪ್)"
_ITS_NAME = re.compile(rf"({_L}+)\s+{_SHOP_WORD}", re.IGNORECASE)   # "the bangalore showroom": the word before it is known, or it is another shop
_WAY_THERE = re.compile(r"\b(?:to|near|behind|opposite|outside|beside|next to|in front of)\s+(?:your\s+|the\s+)?(?:shop|store|showroom)\b[^?]*\b(?:open|closed)", re.IGNORECASE)
_NOT_THE_SHOP = _rx(r"\b(?:road|street|parcel|packet|link|app|website|account|job|jobs|kurtis?|pallu|gate)\b", "రోడ్|దారి|పార్సెల్|లింక్", "रास्ता|सड़क|रोड|पार्सल|लिंक", "ರಸ್ತೆ|ರೋಡ್|ದಾರಿ|ಪಾರ್ಸೆಲ್|ಲಿಂಕ್")
_OF_SAREES = _rx("saree|sari|silk|cloth|textile|garment|dress|handloom|whole|entire|main|చీర|బట్టల|శారీ|సిల్క్|साड़ी|कपड़|सिल्क|ಸೀರೆ|ಬಟ್ಟೆ|ಸಿಲ್ಕ್")

# asked in the shop's sense. en: the shop or "you" is the subject; te, hi, kn: a word of opening beside the shop, "you", a day or a time
_ASKS_EN = _rx(
    r"\b(?:are|r|will|is|would|if|when|so)\s+(?:you|u|the shop|your shop|shop|store|the store|your store|the showroom|your showroom|showroom|it)(?:\s+(?:guys|people|all|still|also|even|be|is|are|will|normally|usually|going to|gonna))*\s+(?:open|closed)\b",
    r"\b(?<!to )(?<!near )(?<!of )(?<!behind )(?<!in )(?<!at )(?:you|the shop|(?<!the )(?<!your )shop|(?<!the )(?<!your )store|your shop|the store|your store|(?<!the )(?<!your )showroom|the showroom|it)\s+(?:guys\s+|people\s+|also\s+|still\s+|usually\s+|normally\s+|will\s+|be\s+)*(?:opens?|closes?|closed)\b", r"\b(?:shop|store|showroom)\s+(?:timings?|hours|open|opening|closing|closed|time)\b", r"\b(?:your|opening|closing|working|business|store|shop) (?:timings?|hours|time)\b|\bwhat (?:are the|are|is the) timings?\b|^\W*timings?\W*$|\b(?:the )?timings? (?:please|of the shop|today|tomorrow|on)\b",
    r"^\W*(?:still\s+|also\s+)?(?:open|closed|holiday|working)\s+(?:on|at|till|until|by|from|now|today|tomorrow|tonight|every|all)\b", r"\b(?:a holiday|holiday)\b(?!\s+(?:sale|offer|collection|package|trip))")
_ASKS_EN_WHEN = _rx(r"\b(?:will|are|do|would|can)\s+(?:you|u)(?:\s+(?:guys|people|all|still|also|be))*\s+(?:there|here|available|work|working)\b")   # only beside a day or a time
_STATE_ASKED = _rx("తెరి|తెరు|తెరవ|ఓపెన|మూస|బంద్|క్లోజ|సెలవ|టైమింగ్|హాలిడే", f"खुल|ओपन|{_B}बंद{_E}(?! गला)|छुट्टी|टाइमिंग|क्लोज", "ತೆರೆ|ತೆರೀ|ಓಪನ|ಮುಚ್ಚ|ಮುಚ್ತ|ಬಂದ್(?!ರ)|ರಜೆ|ಟೈಮಿಂಗ್|ಕ್ಲೋಸ")
_ITS_TIME = _rx(rf"{_SHOP_WORD}\s*(?:టైమ్|టైం|సమయం|का समय|का टाइम|की टाइमिंग|ಸಮಯ|ಟೈಮ್)|(?:మీ|आपका|आपकी|ನಿಮ್ಮ)\s+(?:టైమ్|టైం|సమయం|समय|टाइम|ಸಮಯ|ಟೈಮ್)")
_WEAK_ASKED = _rx("తీస్తార|తీసి ఉంట|తీస్తున్నార|ఉంటార|పని చేస్తార|ఉన్నారా", "(?:आप|दुकान|शॉप)[^?]*(?:रहते|रहेंगे|रहती|रहेगी|मिलेंगे|चालू|खोलते)|खोलते हैं|(?:तक|को|भी)\\s+(?:रहते|रहेंगे|खोलते|मिलेंगे)", "ತೆಗೆಯುತ್ತ|ತೆಗೆಯೋದ|ತೆಗೀತ|ತೆಗಿತ|ತೆಗಿಯ|ತೆಗೆದಿರ|ತೆಗೆದಿದ|ಇರ್ತೀರ|ಇರುತ್ತೀರ|ಇರ್ತಾರ")
_THERE = _rx("(?:షాప్|షాపు|దుకాణం)(?!\\s*లో)[^?]*ఉంటుంద|ఉంటుందా\\s+(?:షాప్|దుకాణం)", "(?:दुकान|शॉप)(?!\\s*(?:में|पर))[^?]*(?:रहती|रहेगी|चालू)", "(?:ಅಂಗಡಿ|ಶಾಪ್)(?!\\s*ಯಲ್ಲಿ)[^?]*(?:ಇರುತ್ತ|ಇರತ್ತ)")
_DOING = _rx(r"\b(?:can|do|does|will|could)\b[^?]*\b(?:open|close)\b", "చేస్తార|చేసి|చేయ|మూసి|మూసే", "करते|करो|करना|कर दें|खोलिए|खोलो", "ಮಾಡ್ತ|ಮಾಡಿ|ಮಾಡಬ|ಮುಚ್ಚಿ\\W*$")   # opening or closing SOMETHING: the shop's only beside the shop, a day or a time
_UNTIL_WHEN = _rx(r"\buntil when\b|\btill when\b|\bhow late\b", "ఎంత వరకు|ఎప్పటి వరకు|ఎప్పటి దాకా|ఎంత దాకా|ఎన్నింటి వరకు|ఎన్నింటి దాకా|ఎన్ని గంటల", "कब तक|कितने बजे", "ಎಷ್ಟೊತ್ತಿ|ಎಷ್ಟು ಗಂಟೆ|ಎಲ್ಲಿವರೆಗೆ|ಎಷ್ಟೊತ್ತು")
_WHEN = _rx(_UNTIL_WHEN.pattern, r"\bwhen\b|\bwhat time\b", "ఎప్పుడు|ఎప్పటి", "कब", "ಯಾವಾಗ")
_SHOP_OR_OPEN = _rx(_SHOP_WORD, r"\bopen", "ఓపెన|తెరి|తెరు|తెరవ", "खुल|खोल|ओपन", "ಓಪನ|ತೆರೆ|ತೆರೀ")
_ASKS_SHUT = _rx(_SHUT.pattern, r"\bclos", "మూస", "ಮುಚ್ಚ|ಮುಚ್ತ")
_OUR_SHOP = _rx(_SHOP_WORD, r"\byou\b|\byour\b", "మీరు", f"{_B}आप", "ನೀವು|ನಿಮ್ಮ")

# parts of the day (from, to): a yes only when the whole part lies inside the hours. The night in English and Hindi begins at eight as well
_PARTS_OF_DAY = ((540, 720, _rx(r"\bmorning\b", "ఉదయం|పొద్దున|మార్నింగ్", "सुबह|सवेरे|मॉर्निंग", "ಬೆಳಿಗ್ಗೆ|ಬೆಳಗ್ಗೆ|ಮಾರ್ನಿಂಗ್")), (780, 960, _rx(r"\bafternoon\b", "మధ్యాహ్నం|ఆఫ్టర్", "दोपहर|आफ्टर", "ಮಧ್ಯಾಹ್ನ|ಆಫ್ಟರ್")),
                 (1020, 1200, _rx(r"\bevening\b", "సాయంత్రం|ఈవెనింగ్|ఈవినింగ్", "शाम|ईवनिंग|इवनिंग", "ಸಂಜೆ|ಈವ್ನಿಂಗ್|ಈವನಿಂಗ್")), (1200, 1320, _rx(r"\bnight\b|\btonight\b", "రాత్రి|నైట్", f"{_B}रात|नाइट", "ರಾತ್ರಿ|ನೈಟ್")))
_BEFORE = _rx(r"\b(?:before|earlier than)\b", "కంటే ముందు|కన్నా ముందు|లోపు|ముందు", "से पहले", "ಮುಂಚೆ|ಮೊದಲು|ಒಳಗೆ")
_AFTER = _rx(r"\b(?:after|later than|past)\b(?! tomorrow)", "తర్వాత|తరువాత|దాటాక|అయ్యాక", "के बाद", "ನಂತರ|ಆಮೇಲೆ|ಮೇಲೆ")
_WHOLE = _rx("రోజంతా|రాత్రంతా|లేట్", "पूरे दिन|पूरी रात|देर", "ದಿನವಿಡೀ|ಇಡೀ ದಿನ|ಲೇಟ್")
_AROUND = _rx(_WHOLE.pattern, r"\b(?:by|around|about|early|late|all day|all night|whole day|full day|next week|this week)\b", "సుమారు|పొద్దున్నే", "के आसपास|करीब", "ಸುಮಾರು")
# from now on: "in half an hour", "for another hour", "అరగంటలో", "आधे घंटे में", "ಅರ್ಧ ಗಂಟೆಯಲ್ಲಿ"
_N_EN = r"an|a|one|two|three|four|five|\d{1,2}"
_IN_A_WHILE = re.compile(nfc(rf"\b(?:in|after|for|within)\s+(?:about\s+)?(?:another\s+|the next\s+|next\s+)?(?:(?P<en_half>half\s+an?\s+hour|half\s+hour)|(?P<en_n>{_N_EN})?\s*(?P<en_u>hours?|minutes?|mins?)(?P<en_plus>\s+and\s+a\s+half)?)(?:\s+(?:more|from now|time))?\b"
                             rf"|{_B}(?P<te_half>అరగంట|అర్ధగంట|హాఫ్ అవర్){_L}*|{_B}(?P<te_n>ఒక|ఓ|రెండు|మూడు|\d{{1,2}}|పది|పదిహేను|ఇరవై|ముప్పై)\s*(?P<te_u>గంట(?:లో|ల్లో|లోపు| తర్వాత| తరువాత)|గంటల(?:్లో|లో| తర్వాత)|నిమిషా(?:ల్లో|లలో|ల తర్వాత))"
                             rf"|{_B}(?P<hi_half>आधे घंटे|आधा घंटा)(?:\s*(?:में|बाद|के बाद|और|तक))?|{_B}(?P<hi_n>एक|दो|तीन|दस|पंद्रह|बीस|तीस|\d{{1,2}})\s*(?P<hi_u>घंटे|घंटा|मिनट)(?:\s*(?:में|बाद|के बाद|और|तक))"
                             rf"|{_B}(?P<kn_half>ಅರ್ಧ ಗಂಟೆ|ಅರ್ಧಗಂಟೆ){_L}*(?:\s*(?:ಬಿಟ್ಟು|ನಂತರ))?|{_B}(?P<kn_n>ಒಂದು|ಎರಡು|ಮೂರು|ಹತ್ತು|\d{{1,2}})\s*(?P<kn_u>ಗಂಟೆಯಲ್ಲಿ|ಗಂಟೆ ಬಿಟ್ಟು|ಗಂಟೆ ನಂತರ|ನಿಮಿಷದಲ್ಲಿ|ನಿಮಿಷ ಬಿಟ್ಟು)"), re.IGNORECASE)
_COUNT = {"an": 1, "a": 1, "ఒక": 1, "ఓ": 1, "एक": 1, "ಒಂದು": 1} | {clock_words.number(n, language): n for language in clock_words.LANGUAGES for n in (1, 2, 3, 4, 5, 10, 15, 20, 30)}


def _from_now(text: str) -> tuple[list[int], str]:
    """The minutes from now a text names, and the text without them."""
    out: list[int] = []

    def take(m: re.Match[str]) -> str:
        g = {k: v for k, v in m.groupdict().items() if v}
        if any(k.endswith("half") for k in g):
            out.append(30)
        else:
            word = next((v for k, v in g.items() if k.endswith("_n")), "1").casefold()
            unit = next(v for k, v in g.items() if k.endswith("_u"))
            n = int(word) if word.isdecimal() else _COUNT[word]
            if re.match("for", m[0], re.IGNORECASE) or re.search("और|तक", m[0]):
                out.append(0)   # "for another hour": from this moment on
            out.append(n * (1 if re.match("min|నిమి|मिनट|ನಿಮಿ", unit, re.IGNORECASE) else 60) + (30 if "en_plus" in g else 0))
        return " "

    return out, _IN_A_WHILE.sub(take, text)


@dataclass
class Asked:
    """The caller's last words as far as hours and visits go (never the words themselves)."""

    clear: bool = False                 # a question about the hours in which every word is known: code answers it
    about: bool = False                 # a question about the shop's hours or an open day, whatever else is in it: a bare "yes" is judged
    hours: bool = False                 # opening or closing was named, clear or not
    visit: bool = False                 # they want to come
    other: bool = False                 # another subject was named (a call-back, a delivery)
    yes_no: bool = False
    shut: bool = False                  # they ask whether it is CLOSED, or closes
    holiday: bool = False               # a word of closing or of a holiday is in the question: the code says what is so, never yes or no ("is there a holiday tomorrow?": "yes" and "no" can both be misheard)
    shop: bool = False                  # the shop, or opening, was named, however the rest was said
    opens_at: bool = False              # "do you open at 11?": the time of opening
    now: bool = False
    days: tuple[date, ...] = ()         # the days they named, each as its next date
    by_name: bool = False               # ... named as a day of the week or a date, not as today or tomorrow
    many: bool = False                  # a day in general ("on Fridays"), every day, next week: no single date
    times: tuple[Time, ...] = ()
    parts: tuple[tuple[int, int], ...] = ()   # "in the evening", without a time
    ahead: tuple[int, ...] = ()         # minutes from now
    before: bool = False                # "before 10": not the time itself
    after: bool = False
    vague: bool = False                 # "around 9": no yes and no no
    festival: bool = False              # a festival whose date is not known
    unknown_day: bool = False           # a word that may be a day nobody could read ("పర్సో కో")
    unread: bool = False                # a number that may be an hour stands there, and no time could be read

    @property
    def named(self) -> bool:
        return bool(self.days or self.many or self.times or self.parts or self.ahead or self.festival or self.now)

    @property
    def day(self) -> date | None:
        return self.days[0] if len(self.days) == 1 and not self.many else None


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


_GOOD_FRIDAY = _rx("good friday|గుడ్ ఫ్రైడే|गुड फ्राइडे|ಗುಡ್ ಫ್ರೈಡೇ")   # no Friday like the others, and its date moves


def _days_named(text: str) -> set[int]:
    """The days of the week a clause names; "Monday to Saturday" is the six of them."""
    text = _GOOD_FRIDAY.sub(" ", text)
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
    text = _GOOD_FRIDAY.sub(" ", text)
    named = clock_words.dates(text, today)
    if named:
        return list(dict.fromkeys(d for _, _, d in named))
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


def _moving(text: str, today: date) -> bool:
    """A festival whose date is not known here (also the eve or the week of one that is)."""
    return bool(_FESTIVAL.search(_no_dates(text, today)))


def _shop_sense(c: str, today: date) -> bool:
    """Does this clause ask whether, or when, the SHOP is open?"""
    if _OTHERS.search(c) or _OPEN_A_THING.search(c) or _PAST.search(c) or _LUNCH.search(c) or _OTHER_CITY.search(c):
        return False
    if any(not (_known(m[1]) or _OF_SAREES.search(m[1])) for m in _ITS_NAME.finditer(" ".join(_words(c, today)))):
        return False   # "is the bangalore showroom open?"
    if _WAY_THERE.search(c) or _NOT_THE_SHOP.search(c):
        return False   # "is the road to your shop open?"
    placed = bool(_dates_in(c, today) or _DAY.search(c) or _EVERY_DAY.search(c) or _WEEKEND.search(c) or clock_words.read(_no_dates(c, today)) or any(rx.search(c) for _, _, rx in _PARTS_OF_DAY) or _NOW.search(c) or _from_now(c)[0] or _FESTIVAL.search(c) or _WHEN.search(c))
    if _ASKS_EN.search(c) or _ITS_TIME.search(c):
        return True
    if _ASKS_EN_WHEN.search(c) or _THERE.search(c) or _WEAK_ASKED.search(c):
        return placed or bool(_WEAK_ASKED.search(c) and re.search(_SHOP_WORD, c))
    if _STATE_ASKED.search(c):
        return placed or bool(_OUR_SHOP.search(c)) or (not _DOING.search(c) and all(map(_known, _words(c, today))))
    return bool(re.search(r"\b(?:open|closed?|opens|closes)\b", c, re.IGNORECASE)) and placed and all(map(_known, _words(c, today)))


def _words(text: str, today: date) -> list[str]:
    """The words that are left when dates, times, lengths of time and festivals are taken out."""
    rest = _from_now(_no_dates(text, today).replace("·", " "))[1]
    for t in reversed(clock_words.read(rest)):
        rest = rest[: t.start] + " " + rest[t.end:]
    return re.findall(rf"{_L}+", re.sub(rf"(?:{_FESTIVAL.pattern})", " ", rest, flags=re.IGNORECASE).replace("\u200c", ""))


def _known(word: str) -> bool:
    from app.agents.register.address import gendered_words

    return bool(_HOURS_WORDS.match(word) or _FILLER.match(word) or _DAY.fullmatch(word) or gendered_words(word))


_HOURS_IN_WORDS = {nfc(w): str(n) for w, n in (clock_words._TE_H | clock_words._KN_H | clock_words._HI_H).items()} | {nfc(w): f"{m // 60}:{m % 60:02d}" for w, m in (clock_words._KN_PARTS | clock_words._TE_HALVES).items() if m % 60}


def _may_be_an_hour(text: str) -> bool:
    """A number up to twelve that counts nothing ("6 బజ్జే", not "2 sarees")."""
    return any(not _THING_AFTER.search(text[m.end():]) for m in _A_NUMBER.finditer(text))


def _heard(text: str) -> str:
    """NFC, with a question about the hours in its own letters ("శాం 6 బజే దుకాన్": शाम 6 बजे दुकान)."""
    return own_letters(nfc(text), _HOURS_IN_WORDS, _known)


def asked(text: str, now: datetime) -> Asked:
    today = now.astimezone(IST).date()
    said = _heard(text)
    clauses = [c for s in _sentences(said) for c in _clauses(s)]
    about = [c for c in clauses if _shop_sense(c, today)] or ([said] if len(clauses) > 1 and _shop_sense(said, today) else [])
    out = Asked(about=bool(about), other=bool(_OTHERS.search(said)) and not about, now=bool(_NOW.search(said)))
    out.shop, out.holiday = bool(_SHOP_OR_OPEN.search(said)), bool(_ASKS_SHUT.search(said))
    out.other = out.other or not about and any(_comes_itself(c, caller=True) for c in clauses)
    out.hours = out.about or bool(_TIMINGS.search(said))
    out.visit = any(_COMES.search(c) and not _OTHERS.search(c) and not _comes_itself(c, caller=True) for c in clauses)
    mine = " ".join(about)
    whole = " ".join(c for c in clauses if not _OTHERS.search(c))

    def places(c: str) -> bool:
        return bool(_dates_in(c, today) or clock_words.read(_no_dates(c, today)) or any(rx.search(c) for _, _, rx in _PARTS_OF_DAY) or _from_now(c)[0] or _EVERY_DAY.search(c) or _WEEKEND.search(c) or _moving(c, today))

    source = whole if places(whole) else said if about and places(said) else mine   # "my train comes at 10, will you be open?"
    out.ahead = tuple(_from_now(source)[0])
    source = _from_now(source)[1]
    out.days = tuple(_dates_in(source, today))
    if out.days and not clock_words.dates(source, today):   # "tomorrow or Saturday"
        out.days = tuple(dict.fromkeys([*out.days, *(_coming(d, today) for d in sorted(_days_named(source)))]))
    plain = _no_dates(source, today)
    next_week = bool(_NEXT_WEEK.search(source) and _days_named(source))
    out.many = bool(_MANY.search(plain) or _EVERY_DAY.search(plain) or _WEEKEND.search(plain) or next_week)
    out.by_name = bool(out.days) and _by_name(source)
    out.times = tuple(_parted(plain))
    out.parts = () if out.times else tuple((a, b) for a, b, rx in _PARTS_OF_DAY if rx.search(plain))
    out.before, out.after, out.vague = bool(out.times and _BEFORE.search(plain)), bool(out.times and _AFTER.search(plain)), next_week or bool(_AROUND.search(plain))
    out.festival = _moving(source, today) and not out.days
    out.unread = not (out.times or out.parts or out.ahead) and _may_be_an_hour(clock_words.plain(_no_dates(said, today)))
    out.unknown_day = not (out.days or out.many or out.festival) and any(not _known(w) and not clock_words.read(w) for m in _ON_A_DAY.finditer(_no_dates(said, today)) if (w := m[1] or m[2]))
    if not about:
        return out
    how = bool(_HOW_ASKED.search(mine))
    out.yes_no = bool(_YES_NO.search(mine.strip())) and not how
    out.shut = out.holiday and not _rx(r"\bopens?\b", "ఓపెన|తెరి|తెరు|తెరవ|తీస్త", "खुल|ओपन", "ಓಪನ|ತೆರೆ|ತೆಗೆ").search(mine)
    out.opens_at = len(out.times) == 1 and out.times[0].role in ("at", "from") and bool(_rx(r"\b(?:do|does|will)\b[^?]*\bopen (?:at|by|from)\b|\bopens (?:at|by|from)\b", "ఓపెన్ (?:అవు|చేస్త)|తెరుస్త|తీస్త", "खुलत|खोलत|खुलेग", "ತೆರೆಯುತ್ತ|ತೆಗೆಯುತ್ತ|ತೆಗೀತ|ಓಪನ್ (?:ಆಗ|ಮಾಡ)").search(mine))
    known = all(map(_known, _words(said, today)))
    order = re.match(r"\W*(?:(?:ok|okay|yes|no|please|just|can you|will you|could you)\W+)*(?:close|closed|open)\W*(?:it|please|now)?\W*$", mine, re.IGNORECASE)   # "ok close" is no question
    out.clear = known and not _OTHERS.search(said) and not order
    out.yes_no = out.yes_no or (out.clear and not how and out.named and not _HOW_ASKED.search(said))   # "Sunday open": a question without its mark
    return out


_AND_WHAT = _rx(r"^\W*(?:and|what about|how about|then|or|so)\b", f"^\\W*(?:మరి|అయితే|ఇంకా){_E}|కూడా", f"^\\W*(?:और|तो){_E}|{_B}भी{_E}", f"^\\W*(?:ಮತ್ತೆ|ಮತ್ತು|ಹಾಗಾದ್ರೆ){_E}|ಕೂಡ|ಸಹ")


def follows(q: Asked, before: Asked, text: str, last: str, now: datetime) -> Asked:
    """A question split over two turns: "Are you open" + "on Sunday?", "open tomorrow?" + "And Sunday?". Not the answer to a question of ours ("which day will you come?" "On Sunday")."""
    if q.about or not (before.about or before.clear) or q.other or q.visit or not (q.days or q.many or q.times or q.parts or q.ahead or q.festival or q.now):
        return q
    text = _heard(text)
    leads = bool(_AND_WHAT.search(text))
    if not leads and "?" in last:
        return q
    known = all(_known(w) or _rx("^(?:about|same|then|also|too|కూడా|భీ|भी|ಕೂಡ|ಸಹ|అయితే|तो)$").match(w) for w in _words(text, now.astimezone(IST).date()))
    return replace(q, about=True, hours=True, yes_no=before.yes_no or not before.clear, shut=before.shut, holiday=before.holiday, clear=known)


# every word a question about nothing but the hours may hold (beginnings of words)
_HOURS_WORDS = re.compile(nfc(
    r"^(?:open|opens|opening|close|closes|closed|closing|working|work|timings?|times?|hours?|business|holidays?|shop|store|showroom|your|yours|you|u|the|a|is|are|do|does|will|be|there|it|on|at|in|by|of|for|from|till|until|to|and|or|what|when|which|day|days|today|tomorrow|tonight|now|still|also|too|morning|afternoon|evening|night|tell|me|know|may|i|"
    r"please|can|could|hello|hi|ok|okay|s|week|weekends?|weekdays?|every\w*|all|late|early|how|long|before|after|around|next|this|both|usually|normally|guys|sundays|mondays|tuesdays|wednesdays|thursdays|fridays|saturdays|"
    r"షాప్|షాప్‌?కి|షాపు|దుకాణం|అంగడి|మీ|మీది|మీరు|ఎప్పుడు|ఎప్పటి|ఎన్ని|ఎన్నింటికి|ఎన్నింటి|ఎన్నిటికి|ఎంత|ఏ|ఏంటి|ఏమిటి|టైమ్|టైం|టైముకి|టైమ్‌?కి|టైంకి|టైమింగ్స్|టైమింగ్|సమయం|గంటల|గంటలకు|గంటలకి|గంటల వరకు|గంటలు|రోజు|రోజూ|రోజులు|రోజున|ఈ|ఇవాళ|ఇవ్వాళ|ఈరోజు|రేపు|ఎల్లుండి|ఇప్పుడు|ఉదయం|పొద్దున|పొద్దున్నే|సాయంత్రం|రాత్రి|మధ్యాహ్నం|ఉంటుంద(?:ా|ి|ండీ|ాండీ)|ఉంటార(?:ా|ు|ండీ|ాండీ)|ఉందా|ఉన్నారా|"
    r"తెరిచి|తెరిచే|తెరుస్తార(?:ా|ు|ండీ|ాండీ)|తెరుస్తార|తెరవరా|తెరుచుకుంటుందా?|తెరుచుకుంటుంది|తీస్తార(?:ా|ు|ండీ)|తీసి|మూసి|మూస్తార(?:ా|ు|ండీ)|మూసేస్తార(?:ా|ు|ండీ)|మూసేది|తెరిచేది|ఓపెన్|ఓపెన్‌?గా|ఓపెనా|ఓపెనేనా|క్లోజ్|క్లోజా|అవుతుంద(?:ా|ి)|చేస్తార(?:ా|ు|ండీ)|బంద్|బంద్‌?ఆ|బందా|సెలవ(?:ు|ా|ే|ేనా)?|సెలవులు|హాలిడే|హాలిడేనా|వరకు|వరకూ|నుంచి|నుండి|దాకా|కి|కు|లో|న|అండీ|అండి|చెప్పండి|చెప్తారా|చెప్పగలరా|హలో|మరి|కూడా|ముందు|తర్వాత|తరువాత|వీకెండ్|వీకెండ్స్|ప్రతి|అన్ని|పని|మామూలుగా|వచ్చే|నెక్స్ట్|వారం|"
    r"दुकान|शॉप|शोरूम|आपकी|आपका|आप|आपके|आपलोग|लोग|की|का|के|को|क्या|कब|कितने|बजे|किस|कौन|से|तक|दिन|समय|टाइम|टाइमिंग|टाइमिंग्स|खुला|खुली|खुले|खुलती|खुलता|खुलते|खुलेगी|खुलेगा|खुलने|खोलते|खोलती|बंद|छुट्टी|ओपन|क्लोज|होती|होता|होते|होगी|होगा|होने|है|हैं|रहती|रहता|रहते|रहेगी|रहेगा|रहेंगे|हो|करते|आज|कल|परसों|अभी|सुबह|शाम|रात|दोपहर|जी|बताइए|बताइये|बता|दीजिए|हेलो|हैलो|नमस्ते|और|में|भी|पर|पहले|बाद|हर|अगले|नेक्स्ट|हफ्ते|रोज|रोज़|वीकेंड|"
    r"ಅಂಗಡಿ|ಅಂಗಡಿಯ|ಅಂಗಡಿಯನ್ನು|ಶಾಪ್|ನಿಮ್ಮ|ನೀವು|ಎಷ್ಟು|ಎಷ್ಟೊತ್ತಿಗೆ|ಎಷ್ಟೊತ್ತಿನವರೆಗೆ|ಎಷ್ಟೊತ್ತಿನ|ಎಷ್ಟೊತ್ತು|ಎಲ್ಲಿವರೆಗೆ|ಯಾವಾಗ|ಯಾವ|ಗಂಟೆ|ಗಂಟೆಗೆ|ಗಂಟೆಯವರೆಗೆ|ಗಂಟೆವರೆಗೆ|ಗಂಟೆಯಿಂದ|ಸಮಯ|ಸಮಯಕ್ಕೆ|ಟೈಮ್|ಟೈಮ್‌?ಗೆ|ಟೈಮಿಗೆ|ಟೈಮಿಂಗ್ಸ್|ಟೈಮಿಂಗ್|ದಿನ|ದಿನವೂ|ಇವತ್ತು|ಇಂದು|ನಾಳೆ|ನಾಡಿದ್ದು|ಈಗ|ಇವಾಗ|ಬೆಳಿಗ್ಗೆ|ಬೆಳಗ್ಗೆ|ಸಂಜೆ|ರಾತ್ರಿ|ಮಧ್ಯಾಹ್ನ|"
    r"ತೆರೆದಿರುತ್ತ(?:ಾ|ದಾ|ೆ|ದೆ|ೀರಾ)|ತೆರೆದಿರತ್ತಾ|ತೆರೆದಿದೆಯಾ|ತೆರೆದಿದ್ಯಾ|ತೆರೆಯುತ್ತ(?:ಾ|ದಾ|ೆ|ದೆ|ೀರಾ|ೀರಿ|ೀರ)|ತೆರೀತೀರಾ|ತೆರೆಯೋದು|ತೆಗೆಯುತ್ತ(?:ೀರಾ|ೀರಿ|ೀರ|ಾರೆ|ಾರಾ)|ತೆಗೀತೀರ(?:ಾ|ಿ)?|ತೆಗಿತೀರ(?:ಾ|ಿ)?|ತೆಗೆಯೋದು|ತೆಗೆದಿರುತ್ತ(?:ಾ|ದಾ|ೆ|ದೆ|ೀರಾ)|ತೆಗೆದಿದೆಯಾ|ಮುಚ್ಚುತ್ತ(?:ೀರಾ|ೀರಿ|ೀರ|ದೆ|ೆ|ಾ|ದಾ)|ಮುಚ್ಚೋದು|ಮುಚ್ತೀರ(?:ಾ|ಿ)?|ಮುಚ್ಚಿರುತ್ತ(?:ಾ|ದಾ|ೆ)|ಮುಚ್ಚಿದೆಯಾ|"
    r"ಬಂದ್|ಬಂದಾ|ಓಪನ್|ಓಪನ್ನಾ|ಕ್ಲೋಸ್|ರಜೆ|ರಜೆನಾ|ರಜೆಯಾ|ರಜಾ|ರಜಾನಾ|ಇರುತ್ತ(?:ಾ|ದಾ|ೆ|ದೆ|ೀರಾ|ೀರ)|ಇರತ್ತಾ|ಇರ್ತೀರ(?:ಾ|ಿ)?|ಇರ್ತಾರಾ|ಇದೆಯಾ|ಇದ್ಯಾ|ಇದೆ|ಆಗುತ್ತ(?:ಾ|ದಾ|ೆ|ದೆ)|ಆಗತ್ತಾ|ಮಾಡ್ತೀರ(?:ಾ|ಿ)?|ಮಾಡುತ್ತೀರ(?:ಾ|ಿ)?|ವರೆಗೆ|ವರೆಗೂ|ತನಕ|ಇಂದ|ರೀ|ಹೇಳಿ|ಹಲೋ|ಮತ್ತೆ|ಏನು|ಕೂಡ|ಮೊದಲು|ಮುಂಚೆ|ನಂತರ|ಪ್ರತಿದಿನ|ವೀಕೆಂಡ್|ಮುಂದಿನ|ವಾರ|"
    r"(?:ಸೋಮವಾರ|ಮಂಗಳವಾರ|ಬುಧವಾರ|ಗುರುವಾರ|ಶುಕ್ರವಾರ|ಶನಿವಾರ|ಭಾನುವಾರ)(?:ದಂದು|ವೂ|ನೂ|ಗಳು)?|ಸಂಡೇ|ಆ|మా|ఆ|కదా|ನಾ|ಅಲ್ವಾ|కదండీ|right|correct|so|ಗೆ|ಕ್ಕೆ|ದ|ಯ|టు|టూ|टु|टू|ಟು|ಟೂ|ఏంటండీ|ఏమిటండీ|ఎప్పుడండీ)$"), re.IGNORECASE)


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


def _shut_now(hours: ShopHours, now: datetime, language: str, *, no: bool = False) -> str:
    """"We are closed now. We are open tomorrow from ...": what is true after today's closing."""
    local = now.astimezone(IST)
    today, span = local.date(), hours.span_on(local.date())
    ahead = today if span is not None and local.hour * 60 + local.minute < span[0] else next((d for d in (today + timedelta(days=n) for n in range(1, 60)) if hours.span_on(d) is not None), today)
    closed = _joined(_NO_SAID[language], _CLOSED_NOW[language]) if no else _CLOSED_NOW[language][0].upper() + _CLOSED_NOW[language][1:]
    return f"{closed} {about_day(hours, ahead, now, language)}"


def _over(hours: ShopHours, day: date, now: datetime) -> bool:
    """Is this day today, and the shop already closed for the night?"""
    local = now.astimezone(IST)
    span = hours.span_on(day)
    return day == local.date() and span is not None and local.hour * 60 + local.minute >= span[1]


def _asked_spans(q: Asked, hours: ShopHours) -> set[tuple[int, int] | None]:
    if q.many or len(q.days) > 1:
        return {hours.spans[d.weekday()] if q.many else hours.span_on(d) for d in q.days} or set(hours.spans)
    return {hours.span_on(q.days[0])} if q.days else {s for s in hours.spans if s is not None}


def truth(q: Asked, hours: ShopHours, now: datetime) -> bool | None:
    """The answer to what they asked: yes, no, or None when nobody can be sure (eight in the morning or in the evening? the whole evening or a part of it?)."""
    local = now.astimezone(IST)
    minute = local.hour * 60 + local.minute
    spans = _asked_spans(q, hours)
    open_spans = {s for s in spans if s is not None}
    if q.festival or q.vague or q.holiday and not q.shut:   # "open or closed tomorrow?"
        return None
    if q.shut:
        if q.times:
            closing = [any(s[1] in t.on_the_day() for t in q.times) for s in open_spans]
            return True if closing and all(closing) and None not in spans else False if not any(closing) else None
        if q.parts or q.ahead:
            return None
        if q.days or q.many:
            return True if spans == {None} else False if None not in spans else None
        return not hours.is_open(local)
    if spans == {None}:
        return False
    if None in spans:
        return False if q.many and _all_week(q) else None
    if q.day is not None and _over(hours, q.day, now):
        return False
    if q.ahead:
        today = hours.span_on(local.date())
        if today is None:
            return False
        inside = [today[0] <= minute + n < today[1] for n in q.ahead]
        return True if all(inside) else False if 0 in q.ahead or not any(inside) else None   # ("for another hour": all of it)
    found: list[bool | None] = []
    for a, b in open_spans:
        for t in q.times:
            fits: list[bool | None] = []
            for m in t.on_the_day():
                if q.before or q.after:
                    fits.append(None if (a < m if q.before else m < b) else False)
                else:
                    fits.append(a < m <= b if t.role == "to" else a <= m < b)
            found.append(fits[0] if len(set(fits)) == 1 else None)
        found += [True if a <= x and y <= b else False if y <= a or x >= b else None for x, y in q.parts]
    if not found:
        return hours.is_open(local) if q.now or not q.days and not q.many else True
    return False if False in found and (len(open_spans) == 1 or set(found) == {False}) else None if None in found or False in found else True


def _all_week(q: Asked) -> bool:
    return not q.days


def answer(q: Asked, hours: ShopHours, now: datetime, language: str) -> str:
    """The answer to a clear question about the hours, worked out from the saved week and the closed dates. Never a yes or a no that is not sure."""
    local = now.astimezone(IST)
    today, minute = local.date(), local.hour * 60 + local.minute
    day, sure = q.day, truth(q, hours, now)
    asks = q.yes_no and not q.holiday
    base = about_day(hours, day, now, language, q.by_name) if day is not None else hours.week(language, today)
    if day is None and q.many and q.days:   # "next Friday", "on Fridays": a closed date among them is said as well
        far = [d for d in (x + timedelta(days=n) for x in q.days for n in (0, 7)) if d.isoformat() in hours.closed_dates and hours.spans[d.weekday()] is not None and d > today + timedelta(days=6)]
        base += f" {hours.closed_on(far, language)}" if far else ""
    if day is not None and hours.span_on(day) is None:
        said = _no(base, language) if asks else base
        return f"{said} {hours.week(language, only_open=True)}" if hours.spans[day.weekday()] is None else said
    nothing = not q.vague and not q.days and not q.many and not q.times and not q.parts
    if day is not None and _over(hours, day, now):
        return _shut_now(hours, now, language, no=asks)
    if q.ahead and asks:
        if sure is None or sure:
            return _joined(_YES_SAID[language], hours.one_day(today, _TODAY[language], language)) if sure else hours.one_day(today, _TODAY[language], language)
        span = hours.span_on(today)
        if span is None or minute >= span[1]:
            return _shut_now(hours, now, language, no=True)
        opens = minute < span[0]
        return _joined(_NO_SAID[language], _opens_or_closes(span[0] if opens else span[1], opens, "", language))
    if nothing and (q.now or asks):
        if not hours.is_open(local):
            return _shut_now(hours, now, language, no=asks)
        said = hours.one_day(today, _TODAY[language], language)
        return _joined(_YES_SAID[language], said) if asks else said
    if not asks or sure is None:
        return base
    spans = {s for s in _asked_spans(q, hours) if s is not None}
    if sure:
        a = next(iter(spans))[0]
        return base if q.opens_at and a not in q.times[0].on_the_day() else _joined(_YES_SAID[language], base)
    if len(spans) != 1 or not (q.times or q.parts):
        return base if q.many else _joined(_NO_SAID[language], base)
    a, b = next(iter(spans))
    word = _word(day, today, language, q.by_name) if day is not None else ""
    minutes = [m for t in q.times for m in t.on_the_day()] or [m for part in q.parts for m in part]
    if q.before or all(m <= a if q.parts else m < a for m in minutes):
        return _joined(_NO_SAID[language], _opens_or_closes(a, True, word, language))
    if q.after or all(m >= b for m in minutes):
        return _joined(_NO_SAID[language], _opens_or_closes(b, False, word, language))
    return _joined(_NO_SAID[language], base)


# ------------------------------------------------------------------------------------------------ B. everything else
_THIS_WEEK = _rx(r"\b(?:this|next) (?:week|month)\b|\bthese days\b|\btemporar|\brenovat", "ఈ (?:వారం|నెల)|వచ్చే (?:వారం|నెల)", "(?:इस|अगले) (?:हफ्ते|महीने)", "ಈ (?:ವಾರ|ತಿಂಗಳು)|ಮುಂದಿನ (?:ವಾರ|ತಿಂಗಳು)")


_BEST_TIME = _rx(r"\bquiet|\bbest time\b|\bgood time\b|\b(?:less|no|low|little) (?:rush|crowd)|\bfew(?:er)? (?:people|customers)\b|\bpeaceful", "రద్దీ|రష్|ఖాళీగా|ప్రశాంత|మంచి (?:సమయం|టైమ్)", "भीड़|रश|शांत|अच्छा (?:समय|टाइम)", "ರಶ್|ಗದ್ದಲ|ಜನ ಕಡಿಮೆ|ಪ್ರಶಾಂತ|ಶಾಂತ|ಒಳ್ಳೆ(?:ಯ)? (?:ಸಮಯ|ಟೈಮ್)")   # "mornings are quiet, 10:30 to 12:30": when to come, no break


def _note_times(line: str, today: date) -> list[Time]:
    """The clock times of a line of the notes. A span counts whatever word stands behind it ("1 నుంచి 3 మూత", "1 to 3 bandh"), unless that word is a thing that is counted ("1 to 5 kg"): in doubt it is a time, and the model answers."""
    text = _no_dates(line, today)
    for m in reversed(list(clock_words._SECOND.finditer(text))):
        if not _THING_AFTER.search(text[m.end():]):
            text = text[: m.end()] + "," + text[m.end():]   # (the reader takes a bare number before a word for a count)
    money = clock_words._MONEY.search(text) and not (_BREAK.search(text) or _CLAIM.search(text))
    out: list[Time] = []
    at: int | None = None
    for t in _parted(text):
        at = at if t.role == "to" and at is not None else t.start   # "sizes 6 to 12": the word before the pair
        if t.clear or not (money or _THING_BEFORE.search(text[:at]) or _THING_AFTER.search(text[t.end:])):
            out.append(t)
    return out


def _more_than_the_hours(lines: Sequence[str], today: date, spans: Sequence[tuple[int, int]]) -> tuple[bool, frozenset[int], tuple[tuple[int, int], ...] | None]:
    """Do the notes hold any clock time or span that is not simply the saved hours, or a break without its time? And the times of the shop itself that lie inside the saved hours. A festival, a date or a special day is not meant.
    Last: the breaks from and to, on the twelve-hour clock; None when one of them could not be read whole."""
    ends = {m for s in spans for m in s}
    extra, within = False, set[int]()
    breaks: list[tuple[int, int]] | None = []
    for line, following in zip(lines, [*lines[1:], ""], strict=False):
        if _SHUT.search(line) and _MONTH_DAY.search(clock_words.plain(line)) and not _BREAK.search(line):
            continue   # "17 to 19 closed": days, not hours
        if (_SPECIAL.search(line) or clock_words.dates(line, today)) and not _LUNCH.search(line) or _BEST_TIME.search(line) and not (_BREAK.search(line) or _CLAIM.search(line)):
            continue
        spoken = _note_times(line, today)
        times = [t for t in spoken if not ends & set(t.on_the_day())]
        near = f"{line} {following}" if len(line.split()) <= 3 else line   # "Lunch break." and then "Half an hour."
        more = bool(times) or bool(_BREAK.search(line) and _A_WHILE.search(near)) or bool((_BREAK.search(line) or _SHUT.search(line) or _A_WHILE.search(line)) and _MIDDAY.search(near))
        extra = extra or more
        if _BREAK.search(line) or more and (not times or any(x < m < y for t in times for m in t.on_the_day() for x, y in spans)):   # (a time outside the saved hours is no break: "the parking gate closes at 9 pm")
            if len(times) == 1 and len(spoken) == 2 and spoken[1].role == "to":   # "mornings are quiet, 10:30 to 12:30": from the opening on, and read whole
                times = spoken
            pair = len(times) == 2 and times[1].role == "to"
            alone = len(times) == 1 and times[0].role == "from" and bool(_BREAK.search(line))   # "lunch from 1", "లంచ్ ఒకటి నుంచి రెండు": three hours at the most
            breaks = [*breaks, (times[0].minute, times[1].minute if pair else (times[0].minute + 180) % 720)] if breaks is not None and (pair or alone) else None
        if not _OTHERS.search(line):
            within |= {t.minute for t in times if any(a < m < b for m in t.on_the_day() for a, b in spans)}
    return extra, frozenset(within), tuple(breaks) if breaks is not None else None


def _says_closed(said: str) -> bool:
    return any(rx.search(said) for rx in (_CLOSING_NOTED, _DO_NOT_OPEN, _NO_SHOP_THEN))


def _closings_noted(lines: Sequence[str], today: date, spans: Sequence[tuple[int, int] | None], saved: frozenset[str]) -> list[tuple[str, bool | None]]:
    """The sentences of the notes that speak of a closing beyond the saved closed days, the saved hours and a break in the day ("closed today for a wedding", "24 to 27 December closed", "Closed for Diwali"), with a date or without; and whether it is a closing until a day ("Shop reopens on Monday."), which is one now; None when it cannot be read ("17 to 19 closed": days or hours?)."""
    open_spans = [s for s in spans if s is not None]
    found: list[tuple[str, bool | None]] = []
    ends, longest = {m for s in open_spans for m in s}, max((b - a for a, b in open_spans), default=0)

    def weekly(days: set[int]) -> bool:
        return bool(days) and all(spans[d] is None for d in days)

    def passing(text: str) -> bool:   # a date, today, this week, a festival
        return bool(_IS_TODAY.search(text) or _IS_TOMORROW.search(text) or _IS_DAY_AFTER.search(text) or _THIS_WEEK.search(text) or _FESTIVAL.search(text) or clock_words.dates(text, today) or _IN_MONTH.search(text))

    def opens_then(text: str) -> bool:
        """It says only when the shop opens again, or when to come ("Shop reopens on Monday.", "28న మళ్ళీ తెరుస్తాం"): until then it is shut."""
        days, dated = _days_named(text), passing(text)
        again, on = bool(_AGAIN_SAID.search(text)), len(days) == 1 and not weekly(days)
        if _ALSO.search(text) or _EVERY_DAY.search(text) or not (_OPEN.search(text) or _COMES.search(text) or again) or any(spans[d] is None for d in days) and not dated:
            return False
        return again and (dated or bool(days)) or bool(_FROM_THEN.search(text)) and (dated or on) or bool(_OPENS.search(text)) and (bool(clock_words.dates(text, today)) or on and not clock_words.read(_no_dates(text, today)))

    for sentence in (s for line in lines for s in _sentences(nfc(line))):
        said = _NO_CLOSING.sub(" ", _NO_HOLIDAY.sub(" ", _in_known_words(sentence)))
        counted = bool(_STOCK_TAKING.search(said))
        said = _STOCK_TAKING.sub(" ", said)
        named = {d for _, _, d in clock_words.dates(said, today)}
        if named and all(d.isoformat() in saved for d in named) and not re.search(r"\d", clock_words.plain(_no_dates(said, today))):
            continue   # the saved closed date once more
        thing = bool(clock_words._MONEY.search(said) or _A_THING.search(said) or _OTHERS.search(_AT_HOME.sub(" ", said)))
        ours = bool(_SHOP.search(said) or _SHUT.match(said.strip())) and bool(_AGAIN_SAID.search(said))   # "Closed for new collection arrival, reopens on 30 December"
        if (not thing or ours) and (opens_then(said) or any(not _OPEN.search(said) or int(m["a"] or m["b"]) > 24 for m in _TILL_THE.finditer(said))):
            found.append((said, True))
            continue
        thing = thing or bool(_COMES.search(said))
        till = bool(_TILL.search(_no_dates(said, today)))
        bare = _FESTIVAL.sub(" ", said)   # a festival's name alone closes nothing: "For festivals, Pochampally is popular." (gate C, 25 Dec 2026)
        if not thing and (passing(bare) or till and bool(_days_named(said))) and (not _OPEN.search(said) or till and passing(bare)):
            found.append((said, False if counted or _says_closed(said) else None))   # (a) a line about a certain date, today or this week with a word of closing; without one it may mean anything ("House warming on 24 December.")
            continue
        for clause in _clauses(said):   # (b) the shop is shut or not there
            special, days = passing(clause), _days_named(clause)
            opened = [m.end() for m in _OPEN.finditer(clause)]
            days = opened and _days_named(clause[opened[-1]:]) or days   # "Monday to Saturday open Sunday closed"
            not_there = bool(_DO_NOT_OPEN.search(clause) or _NO_SHOP_THEN.search(clause))
            half = bool(_HALF_DAY.search(clause)) and (special or not days or any(s is not None and s[1] - s[0] >= longest for s in (spans[d] for d in days)))
            if not (_CLOSING_NOTED.search(clause) or not_there or half or counted and (days or special)) or thing and not (_SHOP.search(clause) or special and _SHUT.search(clause)):
                continue
            if _NOT.search(clause) and _SHUT.search(clause) and not not_there:
                continue   # "never closed"
            if not special and (weekly(days) or not days and weekly(_days_named(said))):
                continue   # "Sunday closed", "Weekly holiday: Sunday"
            times = _note_times(clause, today)
            if not special and not half and not days and (times and (all(ends & set(t.on_the_day()) for t in times) or times[0].role == "from" and any(a < m < b for m in times[0].on_the_day() for a, b in open_spans)) or _BREAK.search(clause) or _MIDDAY.search(clause)):
                if _MONTH_DAY.search(clock_words.plain(clause)) and not _BREAK.search(clause):
                    found.append((said, None))
                    break
                continue   # the saved hours, or a break
            found.append((said, False))
            break
    return found


_MONTH_DAY = re.compile(r"(?<![\d:.])(?:1[3-9]|2\d|3[01])(?![\d:.]\d|\d)")
_HOLIDAYS = _rx(r"\bholidays\b|\b(?:public|government|govt|bank|national) holiday", "సెలవు ?రోజు|సెలవుల", "छुट्टियों|छुट्टी के दिन", "ರಜಾ ?ದಿನ|ರಜೆ ?ದಿನ|ರಜೆಗಳ")   # not the bare "holiday": in our languages it is the word for "closed"


_HOW_MANY = r"(?:\d+|one|two|three|four|five|six|seven|ten|a|few|ఒక|రెండు|మూడు|నాలుగు|ఐదు|ఆరు|ఏడు|పది|కొన్ని|एक|दो|तीन|चार|पाँच|पांच|छह|सात|दस|कुछ|ಒಂದು|ಎರಡು|ಮೂರು|ನಾಲ್ಕು|ಐದು|ಆರು|ಏಳು|ಹತ್ತು|ಕೆಲವು)"
_SO_LONG = re.compile(nfc(rf"{_B}{_HOW_MANY}\s*(?:days?|weeks?|months?|nights?|రోజు|వార|నెల|दिन|हफ्त|हफ़्त|सप्ताह|महीन|ದಿನ|ವಾರ|ತಿಂಗಳ)"), re.IGNORECASE)   # "from 17 December for 3 days": a length, no day of the month


def _closed_dates_of(said: str, today: date) -> frozenset[date] | None:
    """The days a dated closing is about ("8 to 10 November": three), None when they cannot be read whole: it may then be any day."""
    named = [d for _, _, d in clock_words.dates(said, today)]
    rest = clock_words.plain(_no_dates(said, today))
    loose = [int(n) for n in re.findall(r"\d+", rest)]
    if _AGAIN_SAID.search(said) or _SO_LONG.search(rest) or len(loose) > 1 or loose and (len(named) != 1 or not 1 <= loose[0] <= 31) or not loose and len(named) < 2 and (_TILL.search(rest) or _FROM_THEN.search(rest)):
        return None
    if loose:
        try:
            day = named[0]
            start, end, _ = clock_words.dates(said, today)[0]
            if loose[0] < day.day and re.search(r"\d", clock_words.plain(said[end:])):   # "30 December to 2"
                day = day.replace(day=28) + timedelta(days=7)
            elif loose[0] > day.day and re.search(r"\d", clock_words.plain(said[:start])):   # "30 to 2 January"
                day = day.replace(day=1) - timedelta(days=1)
            named.append(day.replace(day=loose[0]))
        except ValueError:
            return None
    far = (today.replace(day=1) + timedelta(days=70)).replace(day=1)   # read from there, a date without a month falls in another month
    if len(named) > 1 and (re.search(r"\bsince\b", said, re.IGNORECASE) or _OPEN.search(said) and not _DO_NOT_OPEN.search(said) or [d.month for _, _, d in clock_words.dates(said, today)] != [d.month for _, _, d in clock_words.dates(said, far)]):
        return None   # "from 16th till 19th": on the 18th the next 16th is in January; "since 15th, open from 20th"
    if len(named) == 2 and not loose and named[0] > named[1]:
        named[0] -= timedelta(days=365)   # "16 December to 19 December", on the 18th: it has begun
    first, last = min(named), max(named)
    if (last - first).days > 60:
        return None
    # (a day that has just passed is read as next year's: the days of last year's reading count too)
    return frozenset(d + timedelta(days=n - back) for d in (first,) for n in range((last - first).days + 1) for back in (0, 365, 366))


@dataclass
class _Notes:
    """What the owner wrote about days that are not like the others. A time counts only beside its own label."""

    times: frozenset[int] = frozenset()
    lunch: tuple[tuple[int, int], ...] = ()   # from, to on the twelve-hour clock
    open_days: frozenset[int] = frozenset()
    shut_days: frozenset[int] = frozenset()
    dates: frozenset[date] = frozenset()      # single dates the notes speak of
    labels: frozenset[int] = frozenset()      # which of _LABELS they hold
    clocked: bool = False                     # a time stands beside a word of opening or closing ("Closed every afternoon from 1 to 4."): the code cannot know the day better than the notes, the model answers from them
    extra: bool = False                       # they hold a clock time that is not simply the saved hours, or a break: the code knows nothing sure about today, now or an hour
    within: frozenset[int] = frozenset()      # ... those times that lie inside the saved hours, on the twelve-hour clock: a break. (Times outside are old hours, and the saved ones win.)
    breaks: tuple[tuple[int, int], ...] | None = ()   # the breaks from and to, None when one could not be read whole

    closing: bool = False                     # they speak of a closing the saved week does not hold: the code says no "yes, open", and a "closed" of the model, which has read them, stands where one of these can be meant:
    closed_any: bool = False                  # ... on any day ("closed today for a wedding", "closed till Monday", or days that could not be read)
    closed_on: frozenset[date] = frozenset()  # ... on these dates only
    closed_weekly: frozenset[int] = frozenset()   # ... on these days of the week only
    closed_festive: bool = False              # ... on a festival or on holidays: where one is spoken of
    closed_perhaps: bool = False              # ... on days nobody can read from them ("Closed on festivals", "17 to 19 closed"): a "closed" of the model may be right, so the owner tells the caller, and nobody says "open"

    @classmethod
    def of(cls, lines: Sequence[str], today: date, spans: Sequence[tuple[int, int] | None] = (), saved: frozenset[str] = frozenset()) -> _Notes:
        open_spans = [s for s in spans if s is not None]
        beside = [t for line in lines if _CLAIM.search(line) and not (_SPECIAL.search(line) and not _LUNCH.search(line)) for t in _parted(_no_dates(line, today))]
        beside = [t for t in beside if not any(m in s for m in t.on_the_day() for s in open_spans)]   # the saved hours once more say nothing new
        extra, within, breaks = _more_than_the_hours(lines, today, open_spans)
        within |= {t.minute for t in beside if any(a < m < b for m in t.on_the_day() for a, b in open_spans)}
        special = [line for line in lines if _SPECIAL.search(line) or clock_words.dates(line, today)]
        times = {line: clock_words.read(_no_dates(line, today)) for line in special}
        closings = _closings_noted(lines, today, spans, saved) if spans else []
        anyway, dates, weekly, festive, perhaps = False, set[date](), set[int](), False, False
        for said, until in closings:
            named = bool(clock_words.dates(said, today))
            passing = bool(until is not False or _IS_TODAY.search(said) or _IS_TOMORROW.search(said) or _IS_DAY_AFTER.search(said) or _THIS_WEEK.search(said) or _MANY.search(said))
            feast = bool(_FESTIVAL.search(said) or _HOLIDAYS.search(said))
            festive = festive or feast
            dated = _closed_dates_of(said, today) if named and _says_closed(said) else None
            loose = passing or named or _IN_MONTH.search(said) or _TILL.search(said) or _FROM_THEN.search(said) or _AGAIN_SAID.search(said)
            if dated is not None:
                dates |= dated
            elif not loose and (feast or _days_named(said)):
                weekly |= _days_named(said)
                perhaps = perhaps or feast
            elif until is None or named or _MONTH_DAY.search(clock_words.plain(said)):
                perhaps = True   # half read: "17 December for 3 days", "from 30 December, reopens on 4 January"
            else:
                anyway = True
        return cls(frozenset(t.minute for ts in times.values() for t in ts), tuple((a.minute, b.minute) for line, ts in times.items() if _LUNCH.search(line) for a, b in zip(ts, ts[1:], strict=False) if b.role == "to"),
                   frozenset(d for line in special if _OPEN.search(line) and not _SHUT.search(line) for d in _days_named(line)), frozenset(d for line in special if _SHUT.search(line) for d in _days_named(line)),
                   frozenset(d for line in special for _, _, d in clock_words.dates(line, today)), frozenset(i for line in special for i, rx in enumerate(_LABELS) if rx.search(line)), bool(beside), extra, within, breaks, bool(closings), bool(anyway), frozenset(dates), frozenset(weekly), festive, perhaps)

    def speaks_of(self, text: str) -> bool:
        """The same special word stands in the notes ("Diwali" for Diwali; "festivals" there covers every one)."""
        if any(rx.search(text) for rx in _FESTIVALS):
            return any(i in self.labels and (rx.search(text) or i == len(_FESTIVALS) - 1) for i, rx in enumerate(_FESTIVALS))
        return any(i in self.labels and rx.search(text) for i, rx in enumerate(_LABELS))


@dataclass
class _Slots:
    """The free visit times of the calendar ("Tue 3 Nov 10:00"): valid whatever the hours say."""

    taken: tuple[tuple[int, int], ...] = ()   # (day of the week, minute of the day)
    theirs: tuple[tuple[int, int], ...] = ()   # the visits this caller has already (CALL_VISIT_CHANGES): said as they stand, never offered

    @classmethod
    def of(cls, labels: Sequence[str]) -> _Slots:
        keys = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
        first: dict[str, str] = {}   # a whole week names the weekday of today twice: here a day of the week means the coming one, so only its first date counts (its time next week lies in the open hours anyway)
        labels = [label for label in labels if (day := visit_week.day_of(str(label))) is None or first.setdefault(day[:3], day) == day]
        return cls(tuple((keys.index(str(label)[:3].lower()), int(m[1]) * 60 + int(m[2])) for label in labels if (m := re.search(r"(\d{1,2}):(\d{2})\s*$", str(label))) and str(label)[:3].lower() in keys))

    def has(self, t: Time, days: set[int]) -> bool:
        return any(m in t.on_the_day() and (not days or d in days) for d, m in (*self.taken, *self.theirs))

    @property
    def days(self) -> set[int]:
        return {d for d, _ in (*self.taken, *self.theirs)}


# "after seven it may be difficult", said of an hour at which the shop is open (gate C, 24 Dec 2026)
_HARD_THEN = _rx(r"\b(?:difficult|hard|tough|not possible|not be possible|won't be possible|can't come|cannot come)\b", "కష్టం|కుదరదు|కుదరక|వీలు కాదు|వీలుకాదు|వీలు పడదు", "मुश्किल|मुमकिन नहीं|संभव नहीं|नहीं हो पा|नहीं आ सक", "ಕಷ್ಟ|ಆಗಲ್ಲ|ಆಗೋದಿಲ್ಲ|ಆಗುವುದಿಲ್ಲ|ಸಾಧ್ಯವಿಲ್ಲ|ಸಾಧ್ಯ ಇಲ್ಲ")
# "not at six", "ఆరు గంటలకి కాదు": a no to the hour itself, with no other word in it
_NO_THEN = _rx(r"\bnot\b|\bno\b|\bcan(?:not|['’]t)\b", f"{_B}(?:కాదు|కాదండీ|కాదండి|లేదు|లేదండీ|లేదండి|ఉండదు|ఉండదండీ|ఉండం|కుదరదు|కుదరదండీ|వీలుకాదు|వద్దు){_E}", f"{_B}नहीं{_E}", f"{_B}(?:ಇಲ್ಲ|ಅಲ್ಲ|ಇರಲ್ಲ|ಆಗಲ್ಲ|ಆಗೋದಿಲ್ಲ|ಬೇಡ){_E}")
_AROUND_NO = _rx(r"\b(?:at|in|the|but|and|possible|we|are|is|it|it's|we're|shop|sorry|then|evening|morning|afternoon|today|tomorrow|o'clock)\b", f"{_B}(?:కానీ|అయితే|మేము|షాప్|దుకాణం|క్షమించండి|సారీ|అప్పుడు|వీలు|అయితే){_E}", f"{_B}(?:लेकिन|पर|तो|हम|दुकान|माफ़|माफ|कीजिए|को|के|संभव|मुमकिन|है|हैं){_E}", f"{_B}(?:ಆದ್ರೆ|ಆದರೆ|ನಾವು|ಅಂಗಡಿ|ಶಾಪ್|ಕ್ಷಮಿಸಿ|ಸಾಧ್ಯ){_E}")
_REASON = _rx(r"\b(?:because|since|as (?:we|our|the|i))\b", "ఎందుకంటే|కాబట్టి|కనుక", "क्योंकि|इसलिए|चूँकि", "ಯಾಕಂದ್ರೆ|ಏಕೆಂದರೆ|ಅದಕ್ಕೆ")
# somebody's own coming or going, in the answer ("she leaves at five") or in the question ("can somebody come to my house at 6 pm?"): that is not about the shop's hours
_SOMEBODY = _rx(r"\b(?:he|she|they|somebody|someone|anybody|anyone|madam|sir)\b|\b(?:my|our|your) (?:house|home|place|flat|office|address)\b|\bat home\b|\b(?:can|could|will|would) (?:you|your \w+)(?: \w+)? (?:come|visit|send|call|be there)\b|\bsend\b|\bmeasure",
                f"{_B}(?:ఆయన|ఆవిడ|ఆమె|అతను|వాళ్ళు|వాళ్లు|వారు|మేడం|మేడమ్|సార్|ఎవరైనా|ఎవరన్నా)|{_L}+\\s+(?:గారు|అక్క|అన్న)\\s.*(?:ఉంటారా|వస్తారా|ఉన్నారా)|ఇంటికి|ఇంట్లో|(?:మీరు|ఎవరు)\\s.*వస్తారా|పంపిస్తారా|పంపగలరా|కొలత",
                f"{_B}(?:वो|वह|वे|उनका|मैडम|सर|कोई|किसी){_E}|घर (?:पर|आ|में)|आप\\s.*(?:आएंगे|आएँगे|आ सकते|आ सकती|आ जाएंगे|भेज)|जी\\s.*(?:रहेंगे|रहेंगी|मिलेंगे|मिलेंगी|होंगे|होंगी)|भेज|नाप",
                f"{_B}(?:ಅವರು|ಅವಳು|ಅವನು|ಇವರು|ಮೇಡಂ|ಮೇಡಮ್|ಸರ್|ಯಾರಾದರೂ|ಯಾರಾದ್ರೂ)|ಮನೆಗೆ|ಮನೆಯಲ್ಲಿ|(?:ನೀವು|ಯಾರು)\\s.*(?:ಬರ್ತೀರಾ|ಬರುತ್ತೀರಾ)|ಇರ್ತಾರಾ|ಇರುತ್ತಾರಾ|ಕಳಿಸ್ತೀರಾ|ಅಳತೆ")
_AFTER_T = _rx(r"\b(?:after|past|beyond|later than)\b", "తర్వాత|తరువాత|దాటితే|దాటాక|దాటిన", "के बाद|बाद में", "ನಂತರ|ಆದ್ಮೇಲೆ|ಆದಮೇಲೆ|ಮೇಲೆ|ಬಳಿಕ|ದಾಟಿದ")


# Does what is left of a sentence, once a part of it was taken out, still say something of its own? A verb as people end a sentence with it; days, times and a topic without one are a torso ("the shop's usual time, Monday to Saturday.")
_PARTICLE = re.compile(nfc(rf"{_B}(?:అండీ|అండి|గారు|ರೀ|जी){_E}"))
_VERB = _rx(r"\b(?:is|are|am|was|were|be|have|has|had|do|does|did|will|would|can|could|may|might|must|should|shall|let|please|call|come|tell|ask|send|give|take|see|visit|bring|check|know|want|need|like|sell|make|offer|get|got|thank|thanks|welcome|start|starts|cost|costs|hope|think|wait|try|keep|deliver|accept|depends?|stitch(?:es)?|speaks?|comes|works|includes?|stays?|leaves?|makes|sells|takes|gives)\b|\w['’](?:s|re|ll|ve|m|d)\b|n['’]t\b",
            rf"{_L}*(?:ంది|ాయి|ాయ్|ారు|ాం|ాము|ాను|దు|దా|వు|వచ్చు|ాలి|ందా|ారా|ామా|నా|స్తా|{_L}{_L}ం?డి|{_L}{_L}ం?డీ){_E}",
            rf"{_B}(?:है|हैं|हूँ|हूं|हो|था|थी|थे|नहीं|चाहिए|करें|लें|दें|आएँ|आएं|जाएँ|जाएं|बताएँ|बताएं|रहें|आओ|बताओ|जाओ|{_L}+(?:गा|गी|गे|इए|िए|िये|ता|ती|ते)){_E}",
            rf"(?:ಇದೆ|ಇವೆ|ಿದೆ|ತ್ತೆ|ತ್ತದೆ|ತ್ತವೆ|ಾರೆ|ೇವೆ|ೇನೆ|ೀರಾ|ೀರಿ|ೀವಿ|ೀನಿ|ಹುದು|ಹುದಾ|ಲ್ಲ|ಬೇಕು|ಬೇಡ|ತ್ತಾ|ನೋಡಿ|ಬನ್ನಿ|ಹೇಳಿ|ಮಾಡಿ|ಕೊಡಿ|ಕಳಿಸಿ|ಇದ್ಯಾ|ಆಯ್ತು|ಮಾಡೋಣ|ತಗೊಳ್ಳಿ|ಿವೆ){_E}")


def _says_something(text: str) -> bool:
    text = nfc(text)
    if _FILLER.match(text):
        return True
    rest = _NOT.sub(" ", _PARTICLE.sub(" ", re.sub(nfc("కాదండ[ీి]"), "కాదు", text)))
    for rx in (_IS_TODAY, _IS_TOMORROW, _IS_DAY_AFTER, _DAY, _NOW):
        rest = rx.sub(" ", rest)
    return bool(re.search(_L, rest)) and bool(_VERB.search(_PARTICLE.sub(" ", text)))   # ("not today," in front of our own sentence says nothing either)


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
    on_break: bool = False    # it speaks of the break the notes name
    mute: bool = False        # the rest of a sentence that named a wrong present time
    told: bool = False        # the opening hours, both ends, were said and are right
    time_gone: bool = False   # such a sentence was left out
    first: bool = True        # nothing but fillers was said yet
    turned: bool = False      # it said closed, a no, or another day than theirs
    which: str = ""           # our question which time they will come, while only offered times follow it


def _without_torsos(parts: list[tuple[str, bool]]) -> list[tuple[str, bool]]:
    """What is left of a cut sentence: neighbouring clauses of the model stay together, and only with a verb among them."""
    out: list[tuple[str, bool]] = []
    for ours, group in groupby(parts, key=lambda p: p[1]):
        run = list(group)
        if ours or _says_something(" ".join(t for t, _ in run)):
            out += run
    return out


class Guard:
    """One per call; `heard` is told the caller's words before each reply, `check` gets every piece the voice is about to say."""

    def __init__(self, hours: ShopHours, clock: Callable[[], datetime] = lambda: datetime.now(IST), *, slots: Sequence[str] = ()) -> None:
        self._hours, self._clock = hours, clock
        self._slots = _Slots.of(slots)
        self._notes = _Notes.of(hours.noted, clock().astimezone(IST).date(), hours.spans, frozenset(hours.closed_dates))
        self._asked = Asked()
        self._reply = _Reply()
        self._listening = False   # nobody has spoken yet: the opening line is the owner's own and is never looked at
        self._last = ""           # the last clause we said: "what time shall we call?" makes "at 9" a call-back
        self._topic_other = False
        self._before: tuple[date, ...] | None = None   # they named a day one turn ago and none now: these, or () when it could not be read
        self.wrong_times = 0      # counts only, never the words
        self.dodges = 0
        self.answers = 0
        self.owner_line: Callable[[str], str] = _somebody_finds_out   # said about a festival nobody knows: the voice puts the line that names who follows up here (it opens the business's to-do)
        self._festive = False     # a festival or a holiday was spoken of, by the caller now or a turn ago or in this reply
        self._festive_said = False
        self._visiting = False    # they spoke of a visit, now or in an earlier turn, and of nothing else since
        self._said = ""           # the caller's last words, for the festival they named; never kept longer than the turn

    def own_visits(self, times: Sequence[datetime]) -> None:
        """The caller's own visits: their day and time are true whatever the hours or the free times say now."""
        local = [t.astimezone(IST) for t in times]
        self._slots.theirs = tuple((t.weekday(), t.hour * 60 + t.minute) for t in local)

    def _today(self) -> date:
        return self._clock().astimezone(IST).date()

    def heard(self, text: str) -> None:
        self._topic_other = bool(_OTHERS.search(self._last))
        now, last = self._clock(), self._asked
        self._asked, self._reply, self._listening = follows(asked(text, now), self._asked, text, self._last, now), _Reply(), True
        q = self._asked
        self._visiting = q.visit or self._visiting and not (q.other or _OTHERS.search(_heard(text)))
        self._before = last.days if (last.days or last.unknown_day) and not (q.days or q.many or q.now or q.festival) else None
        self._said = _heard(text)
        spoken = bool(_FESTIVAL.search(self._said) or _HOLIDAYS.search(self._said) or q.holiday)
        self._festive, self._festive_said = spoken or self._festive_said, spoken
        self._last = ""

    # ---- A
    def ready_answer(self, language: str) -> str:
        """The code's own answer to the caller's question about the hours, "" when they did not clearly ask, or when the owner's notes say something special about that time or day."""
        q = self._asked
        if not (self._listening and q.clear and language in _DAYS) or self._notes.clocked:
            return ""
        if {d.weekday() for d in q.days} & (self._notes.open_days | self._notes.shut_days) or any(d in self._notes.dates and d.isoformat() not in self._hours.closed_dates for d in q.days):
            return ""
        shut = q.days and _asked_spans(q, self._hours) == {None} or not q.named and self._hours.span_on(self._today()) is None or q.now and not q.days and self._hours.span_on(self._today()) is None
        if self._notes.extra and not shut and (self._today() in q.days or q.now or q.times or q.parts or q.ahead or not q.named and q.yes_no):
            return ""   # today, now or an hour: the model answers, with the notes
        if self._notes.closing and not shut:
            return ""   # the model has read them
        if self._before is not None and q.yes_no:
            return ""   # "I want to come on Sunday." "Are you open at 6?"
        if not (q.days or q.many or q.ahead or q.festival) and (q.times or q.parts) and self._hours.span_on(self._today()) is None:
            q = replace(q, days=(self._today(),))   # "at six?", asked on a closed day: "closed today", and the week
        if q.festival:
            return "" if self._notes.speaks_of(self._said) else self.owner_line(language)
        local = self._clock().astimezone(IST)
        minutes = [t.minute for t in q.times] or ([(local.hour * 60 + local.minute + n) % 720 for n in q.ahead or (0,)] if q.now or q.ahead or not q.days and q.yes_no else [])
        if self._notes.lunch and any((m - a) % 720 < (b - a) % 720 for m in minutes for a, b in self._notes.lunch):   # the shop may be shut over lunch
            return ""
        return answer(q, self._hours, self._clock(), language)

    def hours_line(self, language: str) -> str:
        """For a reply of which nothing is left: the saved hours as one ready sentence when the caller's last turn was about the hours or a visit, also when it was not clear enough for `ready_answer`. "" when it was about something else or when
        the owner's notes say more than the saved hours. Changes nothing."""
        q = self._asked
        if not self._listening or language not in _DAYS or not (q.hours or q.visit or q.festival or not q.other and (q.times or q.days)):
            return ""
        if q.festival:
            return "" if self._notes.speaks_of(self._said) else self.owner_line(language)
        n = self._notes
        if self._reply.time_gone and not n.closing and not self._break_now():
            return self._ready("", language)   # the sentence with the wrong time was the whole answer
        if n.closing or n.extra or n.clocked or {d.weekday() for d in q.days} & (n.open_days | n.shut_days) or any(d in n.dates and d.isoformat() not in self._hours.closed_dates for d in q.days):
            return ""
        return self.ready_answer(language) or self._ready("", language)

    # ---- the voice
    def holds(self, piece: str) -> bool:
        """Must these FIRST words, cut before the end of their sentence, wait for the rest? When they hold a time nobody can judge yet, or, after a question about the hours or a visit, a bare yes or a day without its verb."""
        if not self._listening or re.search(r"[.!?।]\s*$", piece):
            return False
        if self.ready_answer("en"):
            return True   # the code answers: what the model says is looked at as whole sentences
        if _HARD_THEN.search(nfc(piece)) and _AFTER_T.search(nfc(piece)) or any(self._not_at(c) for c in _clauses(nfc(piece))):
            return True   # "after 7 pm it is not possible,": the reason may stand behind the comma
        clauses = _clauses(nfc(piece))
        last = clauses[-1] if clauses else ""
        if not _WHOLE_END.search(piece) and re.search(r"\b(?:will|be|is|are|has|have|already|the shop|we)\W*$", last, re.IGNORECASE):
            return True   # "the shop will already be": no verdict can come behind half a verb
        if any(self._wrong_now(c) for c in clauses) or _NOW.search(last) and not _OTHERS.search(last) and not _WHOLE_END.search(piece) and not _CLAIM.search(last):
            return True   # "Right now it's about ...", "the shop is now ...": what follows decides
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
        if not times and (_IS_TODAY.search(last) or _IS_TOMORROW.search(last) or _DAY.search(last)) and _NOT.search(last) and not _says_something(last):
            return True   # "not today,": what stands behind it decides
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
        self._festive = self._festive or bool(_FESTIVAL.search(nfc(piece)) or _HOLIDAYS.search(nfc(piece)))
        reply.on_break = reply.on_break or self._notes.extra and bool(_BREAK.search(nfc(piece)) or _AGAIN_OPEN.search(nfc(piece)) or reply.first and self._about_now() and self._may_be_the_break() and self._asked.yes_no and _SAYS_NO.search(nfc(piece)))
        out_already = bool(reply.context)   # days and times that belong to what comes now are already spoken
        ours = self.ready_answer(language)
        out: list[tuple[str, bool]] = []   # (clause, ours)
        changed = False
        if ours and not reply.answered:   # once in a reply, in whatever language: the model may answer in another one than the call's
            reply.answered.add(ours)
            self.answers += 1
            if nfc(piece.strip()) == nfc(ours):
                return piece   # the pipeline said it before the model wrote a word
            out.append((ours, True))
            changed = True
        for sentence in _sentences(piece):
            if reply.mute or any(self._wrong_now(c) for c in _clauses(nfc(f"{reply.part} {sentence}".strip()))):
                reply.mute = not re.search(r"[.!?।]\s*$", sentence)
                reply.time_gone = changed = True
                reply.part, reply.context, reply.skip = "", "", False
                continue
            if not reply.part and nfc(sentence.strip()) in {nfc(a) for a in reply.answered}:
                changed = True
                continue   # the model's own copy of the ready sentence that was just said
            clauses = _clauses(sentence)
            if ours and self._asked.festival and self._usual_hours(sentence):
                out.append((sentence, False))   # nobody knows the festival, and the usual week is right
                reply.first = False
                continue
            units = self._units(clauses)
            start, cut = len(out), reply.dropped
            for n, unit in enumerate(units):
                if _SHUT.search(nfc(unit)) and not _OPEN.search(nfc(unit)):
                    reply.context = ""   # "Monday to Saturday, 10:30 to 8:30, Sunday closed": those times are not the closed day's
                whole = nfc(" ".join(x for x in (reply.context, reply.part, unit) if x))
                ended = bool(_WHOLE_END.search(unit)) or n + 1 < len(units)
                if reply.skip:
                    reply.skip, changed = not ended, True
                    continue
                passed_over = "" if ours else self._passed_over(whole, piece)
                if passed_over == "who":   # "Sunday is a holiday. Your name, please?"
                    ready = self._ready("", language)
                    reply.answered.add(ready)
                    reply.refused = changed = True
                    self.wrong_times += 1
                    out.append((ready, True))
                verdict = "wrong" if passed_over == "when" else self._answered(whole) if ours else self._judge(whole)
                if not verdict and not ours and reply.which and self._offered_outside(whole):
                    verdict, whole = "wrong", f"{reply.which} {whole}"   # with the day of the question
                if not verdict and self._asks_when_they_come(whole, nfc(piece)):
                    reply.which = whole
                elif not self._only_offers(whole):
                    reply.which = ""
                spoken_part = reply.part or (out_already and reply.context)
                reply.part = "" if ended else nfc(f"{reply.part} {unit}".strip())
                out_already = False
                reply.context = whole if ended and self._bare(whole) and not verdict and not re.search(r"[.!?।]\s*$", unit) else ""
                if verdict == "not then":   # "not at six": our hours, unless the sentence gives a reason
                    verdict = "" if any(_OTHERS.search(nfc(u)) or _REASON.search(nfc(u)) or _SOMEBODY.search(nfc(u)) for u in units) else "wrong"
                if verdict == "hard":   # an invented "after seven it is difficult": it goes, unless the sentence gives a reason; our hours when it was the whole answer
                    verdict = "" if any(_OTHERS.search(nfc(u)) or _REASON.search(nfc(u)) for u in units) else "wrong" if reply.first else "drop"
                if verdict == "wrong" and self._may_be_shut(whole):   # neither "closed" nor "open" is sure: the owner answers, our code never says "open"
                    verdict = "festival"
                if verdict == "wrong" and reply.told and _SHUT.search(nfc(unit)) and _NOW.search(whole) and not clock_words.read(nfc(unit)):
                    verdict = "drop"   # "we are open from 10:30 to 8:30, but closed right now": the hours are said already
                if verdict == "wrong" and reply.dropped and self._bare(nfc(unit)):
                    verdict = "drop"
                if not verdict and reply.dropped and _MAY_COME.search(whole) and not clock_words.read(whole) and len(whole.split()) < 4:
                    verdict = "drop"   # "We are closed tomorrow." and no "Come." behind it
                if not verdict and reply.dropped and not ours and (self._bare(nfc(unit)) or (_CLAIM.search(unit) and not _OTHERS.search(unit))):
                    verdict = "drop"   # what is left of a statement whose other half was replaced: the ready sentence said it all
                if not verdict:
                    reply.told = reply.told or bool(_OPEN.search(whole)) and {t.role for t in clock_words.read(whole)} >= {"from", "to"}
                    text = unit
                    if out and out[-1][1] or reply.dropped and not out:
                        text = unit[joined.end():] if (joined := _AND_FIRST.match(unit)) else unit
                        text = text[:1].upper() + text[1:]
                        changed = True
                    out.append((text, False))
                    reply.first = reply.first and bool(_FILLER.match(nfc(unit)))
                    self._last = unit
                    continue
                changed = cut = True
                reply.dropped, reply.first = True, False
                reply.skip, reply.part, reply.context = not ended, "", ""
                if len(out) > start and not out[-1][1] and not _says_something(out[-1][0]) and not self._bare(nfc(out[-1][0])):
                    out.pop()   # "not today," in front of it
                if out and not out[-1][1] and _FILLER.match(nfc(out[-1][0])):
                    out.pop()   # the "yes" of the wrong sentence
                if verdict == "drop":
                    continue
                self.wrong_times += 1
                ready = self.owner_line(language) if verdict == "festival" else self._ready(whole, language)
                if ready not in reply.answered:
                    reply.answered.add(ready)
                    if spoken_part:   # half of it is already out: never joined onto that half
                        out.append((_AGAIN[language], True))
                    out.append((ready, True))
            if cut:   # a sentence is said whole, or its whole clauses are: never what is left without a verb
                out[start:] = _without_torsos(out[start:])
            if re.search(r"[.!?।]\s*$", sentence):
                reply.dropped, reply.context, reply.dodged = False, "", False
                if out and not out[-1][1] and changed:   # its last clause is gone: the one before it ends the sentence
                    out[-1] = (re.sub(r"[,;:—]\s*$", sentence.strip()[-1], out[-1][0]), False)
        if not changed:
            return piece
        said = " ".join(text for text, _ in out).strip()
        return re.sub(r"[,;:—]\s*$", ".", said) if _WHOLE_END.search(piece) and not re.search(r"[,;:—]\s*$", piece) else said

    def _usual_hours(self, sentence: str) -> bool:
        """A whole sentence about the days of the week and nothing else, and every part of it is right."""
        whole = nfc(sentence)
        if not re.search(r"[.!।]\s*$", whole) or not _DAY.search(whole) or _FESTIVAL.search(whole) or _DODGE.search(whole) or not _says_something(whole) or not clock_words.read(whole):
            return False
        before = ""
        for unit in self._units(_clauses(whole)):
            if self._judge(f"{before} {unit}".strip()):
                return False
            before = "" if _says_something(unit) else f"{before} {unit}".strip()   # "Monday to Saturday," belongs to the times behind it
        return True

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
            if self._bare(plain) and nxt and not _FILLER.match(plain) and (self._bare(nxt) or (_OPEN.search(nxt) or _CLOSES.search(nxt) or _SHUT.search(nxt) and not _dates_in(nxt, self._today())) and not (_AND_FIRST.match(nxt) or _OTHERS.search(nxt))):
                held = f"{held} {clause}".strip()
                continue
            if out and not held and clause.isascii() and self._bare(plain) and clock_words.read(plain) and not _SHUT.search(plain) and _OPEN.search(out[-1]) and not _parted(out[-1]) and not _OTHERS.search(out[-1]):
                out[-1] = f"{out[-1]} {clause}"
                continue
            out.append(f"{held} {clause}".strip())
            held = ""
        return [*out, held] if held else out

    def _unknown_festival(self, whole: str) -> bool:
        """Something is said about a festival whose date moves, and the notes do not speak of it. "Come today, we are open" beside its name is about today."""
        return _moving(whole, self._today()) and not self._notes.speaks_of(whole) and not (_IS_TODAY.search(whole) or _IS_TOMORROW.search(whole))

    def _bare(self, clause: str) -> bool:
        """"Monday to Saturday,", "from 10 to 8": days and times and hardly a word of their own."""
        text = _no_dates(clause, self._today())
        times = clock_words.read(text)
        if not times and not _DAY.search(text) and "·" not in text and not _ON_FESTIVAL.search(text) or _CLAIM.search(clause) or _COMES.search(clause) or _OTHERS.search(clause):
            return False
        for t in reversed(times):
            text = text[: t.start] + " " + text[t.end:]
        return len(re.findall(rf"{_L}+", _FESTIVAL.sub(" ", _DAY.sub(" ", text)))) <= 4

    # ---- judging
    def _answered(self, whole: str) -> str:
        """After the code's own answer: "drop" for the model's words about the hours (and the yes, the hello and the "I will ask" that went with them)."""
        if _FILLER.match(whole):
            return "drop" if self._reply.first or self._reply.dropped else ""
        if self._told_of_the_break(whole):
            return ""
        if self._reply.dodged or _STUB.match(whole) or (self._reply.first or self._reply.dropped) and _AGREES.search(whole) and not _OTHERS.search(whole):
            return "drop"
        if _DODGE.search(whole):
            self.dodges += 1
            self._reply.dodged = True
            return "drop"
        if _OTHERS.search(whole) or _OTHER_CITY.search(whole) or not _CLAIM.search(whole) and _comes_itself(whole):
            return ""
        if self._labelled(whole):
            return ""
        if _COMES.search(whole) and not _CLAIM.search(whole):
            return "drop" if self._judge(whole) else ""
        return "drop" if _CLAIM.search(whole) or clock_words.read(_no_dates(whole, self._today())) or self._bare(whole) or _ALL_HOURS.search(whole) else ""

    def _labelled(self, whole: str) -> bool:
        """A festival, lunch or a special day: right when the notes hold the same label, and these times beside such a one."""
        times = clock_words.read(_no_dates(whole, self._today()))
        dated = set(_dates_in(whole, self._today()) or self._asked.days) & self._notes.dates
        return (bool(_SPECIAL.search(whole)) and self._notes.speaks_of(whole) or bool(dated) and not any(d.isoformat() in self._hours.closed_dates for d in dated)) and all(t.minute in self._notes.times for t in times)

    def _about_now(self) -> bool:
        """Inside the saved hours, and the caller asked about no other day, no holiday and no festival."""
        return self._hours.is_open(self._clock()) and not (self._asked.many or self._asked.holiday or self._asked.festival) and all(d == self._today() for d in self._asked.days)

    def _break_now(self) -> bool:
        """May a break of the notes be going on at this moment (half an hour more on both sides)? "We are closed right now" is believed only then."""
        local = self._clock().astimezone(IST)
        minute = local.hour * 60 + local.minute
        return self._notes.breaks is None or any((minute - a + 30) % 720 <= (b - a) % 720 + 60 for a, b in self._notes.breaks)

    def _wrong_now(self, clause: str) -> bool:
        return self._time_now(clause) is False

    def _time_now(self, clause: str) -> bool | None:
        """"Right now it's about 4:46 in the afternoon": is that the present time? False with the wrong half of the day, or more than fifteen minutes off; None when the clause does not say what time it is."""
        if "?" in clause or _COMES.search(clause) or _IS_TOMORROW.search(clause) or not (_NOW.search(clause) or _TIME_HAS_COME.search(clause)):
            return None
        text = _no_dates(clause, self._today())
        for t in clock_words.read(text):
            before, after = text[: t.start], text[t.end:]
            only_now = _NOW.search(before) and not re.search(_L, _NOW.sub(" ", _DAY.sub(" ", before)) + after)   # "Right now, 4:46 in the afternoon."
            if t.role != "at" or not (_IT_IS_THEN.search(before) and _NOW.search(clause) or _TIME_HAS_COME.match(after) or only_now):
                continue
            local = self._clock().astimezone(IST)
            now = local.hour * 60 + local.minute
            meant = {t.minute, *t.on_the_day()} if t.half == "night" else set(t.on_the_day())
            return any(min((m - now) % 1440, (now - m) % 1440) <= 15 for m in meant)
        return None

    def _told_of_the_break(self, whole: str) -> bool:
        """The notes hold more times than the saved hours, and the reply says that the shop is shut just now or speaks of a break ("we are closed right now, we open at 2"): never replaced. A closed day called open, a time outside the
        saved hours and another time of closing stay wrong."""
        if self._notes.extra and _SHUT.search(whole) and not _OPEN.search(whole) and self._about_now() and self._may_be_the_break() and not (_FESTIVAL.search(whole) or _days_named(whole) or _dates_in(whole, self._today()) and not _NOW.search(whole)):
            self._reply.on_break = True
        if self._notes.breaks is not None and _SHUT.search(whole) and not (self._break_now() if _NOW.search(whole) else self._may_be_the_break()) and not _BREAK.search(whole):
            return False   # the break is not now, nor at the hour they asked about
        if not self._reply.on_break or _CLOSES.search(whole) and self._times(whole) and not _BREAK.search(whole) or _OPEN.search(whole) and None in self._span_choices(whole) and not _NOT.search(whole):
            return False
        if self._notes.breaks is not None and (_SHUT.search(whole) or _NOT.search(whole)):   # its own hours, and the end of the day
            if not self._times(whole) and _dates_in(whole, self._today()) and not _NOW.search(whole):
                return False   # "closed today" is more than a break
            ends = {m for s in self._hours.spans if s is not None for m in s}
            return all(t.minute in self._notes.within or set(t.on_the_day()) & ends for t in self._times(whole))
        return all(any(s[0] <= m <= s[1] for s in self._hours.spans if s is not None for m in t.on_the_day()) for t in self._times(whole))

    def _as_noted(self, whole: str, times: Sequence[Time]) -> bool:
        """What the notes say about a break in the day: their times (with the saved ones), or that the shop is shut just now. Never about a closed day."""
        if not self._notes.within or None in self._span_choices(whole) or _FESTIVAL.search(whole):
            return False
        ends = {m for s in self._hours.spans if s is not None for m in s}
        if not times:
            return bool(_SHUT.search(whole)) and not _OPEN.search(whole) and (self._break_now() if _NOW.search(whole) else self._may_be_the_break()) and not (_days_named(whole) or _dates_in(whole, self._today()) and not _NOW.search(whole))
        return any(t.minute in self._notes.within for t in times) and all(t.minute in self._notes.within or set(t.on_the_day()) & ends for t in times)

    def _times(self, whole: str) -> list[Time]:
        """The clock times of a clause. "From 5 to 10" without a clock word is one only in a clause about opening or a visit, in answer to such a question, or when the clause holds nothing else: it may be sizes, rows or thousands."""
        times = _parted(_no_dates(whole, self._today()))
        if clock_words._MONEY.search(whole):
            return [t for t in times if t.clear]
        if _CLAIM.search(whole) or _COMES.search(whole) or _SHOP.search(whole) or self._asked.hours or self._asked.visit:
            return times
        return times if self._alone(whole, times) else [t for t in times if t.clear or t.role == "at"]

    @staticmethod
    def _alone(whole: str, times: Sequence[Time]) -> bool:
        """"10 AM.", "From 9 to 9.": nothing else in it."""
        rest = whole
        for t in reversed(times):
            rest = rest[: t.start] + " " + rest[t.end:]
        return all(_HOURS_WORDS.match(w) or _FILLER.match(w) or _DAY.fullmatch(w) for w in re.findall(rf"{_L}+", rest))

    def _judge(self, whole: str) -> str:
        """"wrong" when the clause may not be said, else ""."""
        whole = _NO_HOLIDAY.sub("open", whole)
        if _OTHERS.search(whole) or _OTHER_CITY.search(whole) or _QUOTED.search(whole) and not (_THAT_TIME.search(whole) and _SHUT.search(whole)) or self._labelled(whole):
            return ""
        times = self._times(whole)
        claim, visit, negated = bool(_CLAIM.search(whole)), bool(_COMES.search(whole)), bool(_NOT.search(whole))
        if len(times) == 1 and _HARD_THEN.search(whole) and _AFTER_T.search(whole) and "?" not in whole and (visit or self._asked.visit) and self._free_then(times[0], whole):
            return "hard"
        if self._shut_stands(whole, times) or not claim and not visit and self._time_now(whole):
            return ""
        far = _SHUT.search(whole) and (_THAT_TIME.search(whole) or times and {t.minute for t in times} == {t.minute for t in self._asked.times}) and not self._may_be_the_break()   # "closed at that time", said of six o'clock, is no lunch break
        if not claim and _comes_itself(whole) or not far and (self._told_of_the_break(whole) or self._as_noted(whole, times)):
            return ""
        if claim and "?" not in whole and self._unknown_festival(whole):
            return "festival"
        if self._reply.first and self._bare_answer(whole, times):
            self._reply.refused = True
            return "festival" if self._asked.festival else "wrong"
        if (self._reply.refused or self._reply.answered) and _STUB.match(whole):
            return "drop"   # "It will.", left over from a sentence that was put right
        if self._reply.refused and "?" not in whole and not _NO_OR_ONLY.search(whole) and (_FILLER.match(whole) and _YES.search(whole) or self._asked.days and _asked_spans(self._asked, self._hours) == {None} and _dates_in(whole, self._today()) == list(self._asked.days)):
            return "drop"   # "We are closed tomorrow." and then "Sure." or "Tomorrow morning is a good time."
        if self._reply.refused and not times and (_AGREES.search(whole) or _MAY_COME.search(whole) or claim and not _dates_in(whole, self._today())) and not (_NO_OR_ONLY.search(whole) and claim):
            return "drop"
        if _LUNCH.search(whole) and not _OPENS.search(whole):
            return "wrong" if "?" not in whole and not negated and (claim or times and _SHOP.search(whole)) else ""   # a lunch break the notes do not know
        if not negated and "?" not in whole and self._wrong_words(whole, claim, visit, times):
            return "wrong"
        if _ALL_HOURS.search(whole) and (claim or visit or _SHOP.search(whole) or self._asked.hours) and (not negated or "never close" in whole.casefold()) and (0, 1440) not in self._hours.spans:
            return "wrong"
        if "?" not in whole and any(self._not_at(c) for c in _clauses(whole)):
            return "not then"
        if negated and self._closing_meant(whole):
            return ""
        if negated and "?" not in whole and not _SHUT.search(whole) and not _CLOSES.search(whole) and (self._not_open_then(whole, times) or self._open_after_all(whole, times)):
            return "wrong"
        if negated or (claim and not visit and "?" in whole):
            return ""
        if (claim and _OPEN.search(whole) or self._asked.hours and self._bare(whole)) and self._too_few_days(whole):
            return "wrong"
        if claim and not visit:
            return "wrong" if self._wrong_claim(whole, times) else ""
        if not times:
            return "wrong" if visit and self._wrong_visit_day(whole) or claim and self._wrong_claim(whole, times) else ""
        if claim and self._wrong_claim(whole, times):
            return "wrong"
        if not visit and (self._topic_other or self._asked.other) and not self._asked.hours and not self._asked.visit:
            return ""   # "at 9", in answer to "when will the courier come?" or after "what time shall we call?"
        if not (claim or visit or self._asked.hours or self._alone(whole, times) or _WE_STAY.search(whole) or self._asked.visit):
            return ""   # in doubt it is about something else
        pair = len(times) == 2 and times[1].role == "to"
        if pair and not visit and self._asked.hours and self._bare(whole):
            return "wrong" if not self._is_span(whole, times[0], times[1]) else ""
        return "" if all(self._inside([t], self._day_part(whole, times, t)) for t in times) else "wrong"

    def _asks_when_they_come(self, whole: str, piece: str) -> bool:
        """Our question which time the caller will come. With a tailor, a blouse or a parcel in it only when it says that the caller comes."""
        if not _WHICH_TIME.search(whole):
            return False
        comes = _COMES.search(whole) is not None
        if _OTHERS.search(whole):
            return _COMES_FOR.search(whole) is not None and (comes or whole.isascii())
        return comes or not _NOT_A_VISIT.search(whole) and (self._visiting or _COMES.search(piece) is not None)

    def _only_offers(self, whole: str) -> bool:
        """"In the morning at ten, at twelve, or at five in the evening?": times, and not one word that is not read."""
        rest = _no_dates(whole, self._today())
        times = clock_words.read(rest)
        for t in reversed(times):
            rest = rest[: t.start] + " " + rest[t.end:]
        for rx in (_OR_ELSE, _PARTICLE, _DAY, _IS_TODAY, _IS_TOMORROW, *(p for _, _, p in _PARTS_OF_DAY)):
            rest = rx.sub(" ", rest)
        return bool(times) and all(t.role == "at" for t in times) and not re.search(_L, rest)

    def _offered_outside(self, whole: str) -> bool:
        """After our question which time they will come: a time is offered at which the shop is surely shut. Not a time the caller named, and not when the notes speak of other hours: in doubt the model's words stay."""
        n = self._notes
        if n.extra or n.clocked or n.closing or n.open_days or self._topic_other or self._asked.other or not self._only_offers(whole):
            return False
        opening = min((s[0] for s in self._hours.spans if s is not None), default=0)
        noted = nfc("\n".join(self._hours.noted))
        if _EARLIER.search(noted) or any(t.half != "pm" and t.role != "to" and 360 <= t.minute < opening for t in clock_words.read(noted)):
            return False   # "early visits by appointment", "from nine on request"
        known = {t.minute for t in self._asked.times} | set(n.times)   # "on request we open at 10"
        return any(t.minute not in known and not self._inside([t], f"{self._reply.which} {whole}") for t in clock_words.read(_no_dates(whole, self._today())))

    def _free_then(self, t: Time, whole: str) -> bool:
        """An hour at least half an hour before closing; the notes say nothing else, and the calendar, when it gives the visit times, still has one from then on."""
        n, days = self._notes, {d.weekday() for d in _dates_in(whole, self._today()) or self._asked.days}
        if n.extra or n.closing or n.clocked or self._slots.taken and not any(m >= min(t.on_the_day(), key=lambda x: x < 720) and (not days or d in days) for d, m in self._slots.taken):
            return False
        return all(any(a <= m <= b - 30 for m in t.on_the_day()) for a, b in [s for s in self._span_choices(whole) or self._hours.spans if s is not None])

    def _too_few_days(self, whole: str) -> bool:
        """"We are open Monday to Friday", when Saturday has the same hours. Not when the caller named the days."""
        if self._asked.days or self._asked.many or _SHUT.search(whole) or _EXCEPT.search(whole) or _ALSO.search(whole):
            return False
        named = [(m.end(), next(i for i in range(7) if m.group(f"d{i}"))) for m in _DAY.finditer(whole)]
        if len(named) != 2 or not _DAY_RANGE.match(whole[named[0][0]: next(m.start() for m in list(_DAY.finditer(whole))[1:])]):
            return False
        days = _days_named(whole)
        said = {self._hours.spans[d] for d in days}
        return any(s is not None and s in said and d not in days for d, s in enumerate(self._hours.spans))

    def _wrong_words(self, whole: str, claim: bool, visit: bool, times: list[Time]) -> bool:
        """Said without a clock time: "half day on Saturday", "we are open late", "come any time", "open five days"."""
        choices = [s for s in self._span_choices(whole) or self._hours.spans if s is not None]
        longest = max((b - a for s in self._hours.spans if s is not None for a, b in [s]), default=0)
        if _HALF_DAY.search(whole):
            return not choices or any(b - a >= longest for a, b in choices)
        if (m := _N_DAYS.search(whole)) and (word := (m["n"] or m["m"]).casefold()):
            n = int(word) if word.isdecimal() else clock_words._EN_H[word]
            return n != sum(s is not None for s in self._hours.spans)
        if times or not (claim or visit or _SHOP.search(whole) or self._asked.hours):
            return False
        if _LATE.search(whole):
            return not choices or any(b < 22 * 60 for _, b in choices)
        if _EARLY.search(whole):
            return not choices or any(a > 9 * 60 for a, _ in choices)
        return bool(_ANY_TIME.search(whole)) and (visit or claim) and not _IN_HOURS.search(whole) and not _dates_in(whole, self._today())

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
        if (_STILL.search(whole) or _WE_ARE_OPEN.match(whole) and not self._asked.days) and not times and not self._hours.is_open(self._clock()):
            return True
        if _IS_TODAY.search(whole) and not times and _over(self._hours, self._today(), self._clock()):
            return True   # "yes, we are open today", after closing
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
        times = [self._as_asked(t) for t in times]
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
        if (wrong := self._wrong_shut_then(whole)) is not None:
            return wrong
        days = _days_named(whole)
        if clock_words.dates(whole, local.date()) or _IS_TODAY.search(whole) or _IS_TOMORROW.search(whole) or _IS_DAY_AFTER.search(whole):
            for day in _dates_in(whole, local.date()):
                span = self._hours.span_on(day)
                if span is not None and day.weekday() not in self._notes.shut_days and not (day == local.date() and local.hour * 60 + local.minute >= span[1]):
                    return True
            return False
        dated = set() if _rx(r"weekly off|\b(?:is|are) (?:an? )?off\b|\bdays\b").search(whole) else {date.fromisoformat(d).weekday() for d in self._hours.closed_dates}   # "closed on Friday" may mean the closed date that is a Friday
        return any(self._hours.spans[d] is not None and d not in dated and d not in self._notes.shut_days for d in days)

    def _as_asked(self, t: Time) -> Time:
        """"Closed at 6", after "are you open at 6 in the evening?", is that six."""
        same = {a.half for a in self._asked.times if a.minute == t.minute and a.half} if not t.half else set()
        return replace(t, half=same.pop()) if len(same) == 1 else t

    def _closing_meant(self, whole: str) -> bool:
        """Can a closing of the owner's notes be about this clause, or about what the caller asked? A festival without a date only where a festival is spoken of, a dated one only on its days: never "closed at seven this evening" on a working day
        because the notes say "closed on Diwali" (gate C, 25 Dec 2026)."""
        n, q, today = self._notes, self._asked, self._today()
        if not n.closing or n.closed_any or q.many or q.vague or q.unknown_day:
            return n.closing
        if n.closed_festive and (q.festival or q.holiday or self._festive or _FESTIVAL.search(whole) or _HOLIDAYS.search(whole)):
            return True
        named = _days_named(whole)
        days = {*_dates_in(whole, today), *q.days} or ({today} if not named else set())
        return bool(days & n.closed_on or {d.weekday() for d in days} & n.closed_weekly or named & (n.closed_weekly | {d.weekday() for d in n.closed_on}))

    def _may_be_shut(self, whole: str) -> bool:
        """May the notes close the shop on the day that is meant? On days nobody can read: any day; with its dates: those days."""
        n, today = self._notes, self._today()
        days = {*_dates_in(whole, today), *self._asked.days} or {today}
        return n.closed_perhaps or n.closed_any or bool(n.closed_on & days or n.closed_weekly & {d.weekday() for d in days})

    def _shut_stands(self, whole: str, times: Sequence[Time]) -> bool:
        """A "closed" (or a bare "no") that is never taken away: the notes speak of a closing that can be meant here."""
        if not self._closing_meant(whole) or _OPEN.search(whole) and not _NOT.search(whole):
            return False
        return bool(_SHUT.search(whole)) or bool(_CLOSES.search(whole)) and all(t.minute in self._notes.within for t in times) or bool(_BARE_NO.search(whole)) and not times

    def _day_unknown(self, whole: str) -> bool:
        """They named a day we could not read, or named it a turn ago: "closed" may be right."""
        q = self._asked
        return not (q.days or q.many) and (q.unknown_day or self._before is not None or bool(_THAT_DAY.search(whole)))

    def _may_be_the_break(self) -> bool:
        """Do the notes hold a break in which the hour they asked about may lie (half an hour more on both sides)? Yes when the break or the hour could not be read."""
        notes, q = self._notes, self._asked
        if not (notes.extra or notes.within):
            return False
        if notes.breaks is not None and not (q.times or q.parts or q.ahead or q.unread):
            return self._break_now()
        return notes.breaks is None or not q.times or any((t.minute - a + 30) % 720 <= (b - a) % 720 + 60 for t in q.times for a, b in notes.breaks)

    def _wrong_shut_then(self, whole: str) -> bool | None:
        """"The shop is closed at the time you asked for", "we are closed", "today it will be closed" to who asked about six o'clock: judged by the hour and the day the caller named, and never let through on an open day when
        their hour could not be read. None: the clause is about its own day, or nobody asked."""
        q, now = replace(self._asked, shut=False, holiday=False, vague=False), self._clock()
        today, that = self._today(), bool(_THAT_TIME.search(whole))
        own = set(_dates_in(whole, today))
        if q.festival or q.many or len(q.days) > 1 or _IF_SHUT.search(whole) or _FESTIVAL.search(whole) or _EVERY_DAY.search(whole) or self._day_unknown(whole) or _PARTS_OF_DAY[3][2].search(whole) and not that or own and own != (set(q.days) or {today}):
            return None
        day = q.day or today
        span, hour = self._hours.span_on(day), bool(q.times or q.parts or q.ahead)
        if span is None or day.weekday() in self._notes.shut_days:
            return False
        if own and not that and not _over(self._hours, day, now):
            return None   # "closed today", before closing: wrong whatever the hour
        if (that or hour or q.unread) and self._may_be_the_break():
            return None
        if hour:
            return truth(q, self._hours, now) is not False
        if that or q.unread and (q.about or q.shop or own):   # an hour nobody could read
            if not q.unread and not (q.about or q.shop):
                return None   # nobody asked about an hour just now
            return self._hours.is_open(now) if not q.unread and not q.days else not (q.day is not None and _over(self._hours, day, now))
        if own:
            return None
        if q.about:
            return truth(q, self._hours, now) is True
        return True if _SHOP.search(whole) and not q.days and self._hours.is_open(now) else None

    def _not_open_then(self, whole: str, times: Sequence[Time]) -> bool:
        """"The shop is not open at that time" (or at the very hour they asked about), when it is."""
        q = self._asked
        same = bool(times) and {t.minute for t in times} == {t.minute for t in q.times}
        return bool(_STATE.search(whole) or _SHOP.search(whole) and _NOT_THERE.search(whole)) and not _OPENS.search(whole) and (same or not times and bool(_THAT_TIME.search(whole))) and self._wrong_shut_then(whole) is True

    def _open_after_all(self, whole: str, times: Sequence[Time]) -> bool:
        """"We are not open at seven", whoever asked what: the shop is open at that hour on every day that can be meant."""
        no = _NOT.search(whole)
        if no is None or not times or times[0].role != "at" or not whole.isascii() and times[0].start > no.start() or not (_OPEN.search(whole) or _DO_NOT_OPEN.search(whole) or _SHOP.search(whole) and (_NOT_THERE.search(whole) or not re.search(_L, whole[no.end():]))):
            return False
        t, notes, local = self._as_asked(times[0]), self._notes, self._clock().astimezone(IST)
        if notes.breaks is None or any((t.minute - a + 30) % 720 <= (b - a) % 720 + 60 for a, b in notes.breaks) or self._slots.taken or _IF_SHUT.search(whole) or self._day_unknown(whole):
            return False
        spans = self._span_choices(whole) or [s for s in self._hours.spans if s is not None]
        if self._hours.span_on(local.date()) is None and not self._asked.days and not _days_named(whole) and not _dates_in(whole, local.date()):
            return False   # said on a closed day
        if None in spans or not self._asked.days and not _dates_in(whole, local.date()) and any(m <= local.hour * 60 + local.minute for m in t.on_the_day() if any(a <= m < b for a, b in (s for s in spans if s))):
            return False   # (an hour of today that is over)
        return all(any(s[0] <= m < s[1] for m in t.on_the_day()) for s in spans if s is not None)

    def _not_at(self, clause: str) -> bool:
        """"Not at six," to who asked about six (or about an hour we could not read), when the shop is open at six that day. Not when the notes speak of a closing or a break then, nor in answer to "do you close at six?".
        In doubt the model's no stands: a visit calendar where that hour is not free, an hour that is over, somebody's own coming or going (review, 24 Dec 2026)."""
        q, no = self._asked, _NO_THEN.search(clause)
        times = _parted(_no_dates(clause, self._today()))
        if no is None or not times or times[0].role not in ("at", "") or self._closing_meant(clause) or q.opens_at or q.shut or _CLOSES.search(self._said) or _OPENS.search(self._said) and not q.yes_no:
            return False
        t = self._as_asked(times[0])
        if not (q.hours or q.visit) or not (t.minute in {a.minute for a in q.times} if q.times else q.parts or q.unread):
            return False
        if _SOMEBODY.search(self._said) or q.visit and self._slots.taken and not (q.days and self._slots.has(t, {d.weekday() for d in q.days})):
            return False
        local = self._clock().astimezone(IST)
        if (not q.days or local.date() in q.days) and any(m <= local.hour * 60 + local.minute for m in t.on_the_day() if any(a <= m < b for a, b in (s for s in self._hours.spans if s is not None))):
            return False
        rest = clause[: min(no.start(), t.start)] + " " + clause[min(no.end(), t.end): max(no.start(), t.start)]   # up to the no: "ఆరు గంటలకి కాదు ఉదయం పదిన్నర నుంచి" goes on
        for rx in (_AROUND_NO, _PARTICLE, _DAY, _IS_TODAY, _IS_TOMORROW, *(p for _, _, p in _PARTS_OF_DAY)):
            rest = rx.sub(" ", rest)
        if any(not _FILLER.match(w) for w in re.findall(rf"{_L}+", rest)):
            return False
        spans = [s for s in self._span_choices(clause) or self._hours.spans if s is not None]
        return bool(spans) and all(any(a <= m < b for m in t.on_the_day()) for a, b in spans) and self._wrong_shut_then(clause) is True

    def _wrong_visit_day(self, whole: str) -> bool:
        """"You can come on Sunday"."""
        if not _MAY_COME.search(whole) or "?" in whole or _NO_OR_ONLY.search(whole):
            return False
        if _NOW.search(whole) and not self._hours.is_open(self._clock()) or _IS_TODAY.search(whole) and _over(self._hours, self._today(), self._clock()):
            return True
        named = _days_named(whole) or _dates_in(whole, self._today()) or _EVERY_DAY.search(whole)
        if not named or (_days_named(whole) & self._slots.days):
            return False
        return None in self._span_choices(whole) and not self._open_anyway(whole)

    def _passed_over(self, whole: str, piece: str) -> str:
        """The caller says that they will come on a day or at an hour at which the shop is surely closed, and the reply goes on without a word about it, also without a yes: "who" when it asks for their name or number, "when" when it asks
        for the time or writes the visit down (26 Dec 2026). Anything else it may say is left alone, and so is a visit that may be somewhere else, one on a day of the notes, and a reply that said closed, no or another day before."""
        q, reply, text = self._asked, self._reply, nfc(piece)
        if not q.visit or q.other or q.festival or self._festive or not (q.days or q.times or q.parts) or self._before is not None:
            return ""
        reply.turned = reply.turned or bool(_NO_OR_ONLY.search(text) or _SHUT.search(text) or _DODGE.search(text) or q.days and set(_dates_in(text, self._today())) - set(q.days) or not q.days and _parted(_no_dates(text, self._today())))
        if reply.turned or reply.refused or reply.answered or reply.part or not _I_COME.search(self._said) or _NOT_TO_THE_SHOP.search(self._said) or _OTHERS.search(self._said) or _OTHER_CITY.search(self._said):
            return ""
        kind = "who" if _ASKS_WHO.search(whole) else "when" if (_WHICH_TIME.search(whole) or _WHICH_TIME_MIXED.search(whole)) and "?" in whole or _WRITES_DOWN.search(whole) else ""
        if not kind or not q.times and truth(replace(q, shut=False), self._hours, self._clock()) is not False or not self._bare_answer("Yes.", ()) or self._may_be_shut(whole):
            return ""
        reply.refused = True
        return kind

    def _bare_answer(self, whole: str, times: Sequence[Time]) -> bool:
        """`_bare_wrong`; with a break in the notes only a yes that is wrong whatever the break is: the saved hours say closed."""
        q = self._asked
        if not self._bare_wrong(whole, times):
            return False
        other = q.days and self._today() not in q.days and not (q.times or q.parts or q.ahead)   # "open on Saturday?": no is wrong there, whatever the break
        if not (self._notes.extra or self._notes.within) or q.festival or other or q.days and _asked_spans(q, self._hours) == {None}:
            return True
        return not q.holiday and not _NO_OR_ONLY.search(whole) and truth(replace(q, shut=False), self._hours, self._clock()) is False

    def _bare_wrong(self, whole: str, times: Sequence[Time]) -> bool:
        """The reply begins with a yes, or a no, that says no hours itself, and it is not the true answer to what the caller asked, or to when they want to come."""
        q = self._asked
        yes = bool(_YES.search(whole) or _AGREES.search(whole) or _STUB.match(whole)) and not _NO_OR_ONLY.search(whole)
        no = bool(_BARE_NO.search(whole)) and not times
        if yes and self._notes.closing and re.match(nfc(r"^\W*जी\W*,\W*$"), whole):
            return False   # only polite: "जी, आज दुकान बंद है।"
        if q.other or not (yes or no) or (_CLAIM.search(whole) and times):
            return False
        days = {d.weekday() for d in q.days}
        if days & self._slots.days and (not q.times or all(self._slots.has(t, days) for t in q.times)):
            return False
        if days and days <= self._notes.open_days or set(q.days) & self._notes.dates and not any(d.isoformat() in self._hours.closed_dates for d in q.days):
            return False
        if q.festival and (q.about or any(_COMES.search(c) and _ON_FESTIVAL.search(c) for c in _clauses(self._said))):
            return not self._notes.speaks_of(self._said)
        if yes and self._before and (q.about or q.visit) and all(self._hours.span_on(d) is None for d in self._before):
            return True
        if no and self._before is not None:
            return False
        if q.about and q.yes_no and not (q.visit and not q.named):
            sure = truth(q, self._hours, self._clock())
            return sure is not True if yes else sure is not False if q.holiday else sure is True
        if yes and q.shop and q.named and not q.holiday and truth(q, self._hours, self._clock()) is False:
            return True   # however they said it: the shop, and a day or an hour at which it is closed
        if not q.visit or not yes or not (q.now or q.days or q.times or q.parts or q.ahead):
            return False
        if q.times and not q.days:
            return not self._inside(q.times, "")
        if q.day is not None and self._hours.span_on(q.day) is not None and q.times and not _over(self._hours, q.day, self._clock()):
            return not self._inside(q.times, "")
        return truth(replace(q, shut=False), self._hours, self._clock()) is False

    def _ready(self, whole: str, language: str) -> str:
        """The ready sentence in place of a wrong one: about the one day the caller named, else the one in the clause, else the week."""
        now = self._clock()
        today = now.astimezone(IST).date()
        q = self._asked
        if (_over(self._hours, today, now) or not self._hours.is_open(now)) and self._hours.span_on(today) is not None and (q.day == today and _over(self._hours, today, now) or not q.days and not q.many and not q.times and (
                q.now or _STILL.search(whole) or _WE_ARE_OPEN.match(whole) or _IS_TODAY.search(whole) and _over(self._hours, today, now) or q.about and q.yes_no and not q.named)):
            return _shut_now(self._hours, now, language)
        clause_days = [] if q.times and not q.days and _over(self._hours, today, now) else _dates_in(whole, today)   # "at six?", asked at night: any day, not today
        day = self._asked.days[0] if len(self._asked.days) == 1 and not self._asked.many else clause_days[0] if len(clause_days) == 1 and not _MANY.search(whole) and not _EXCEPT.search(whole) else None
        if day is None:
            return self._hours.week(language, today)
        if self._hours.span_on(day) is None and self._hours.spans[day.weekday()] is None and not self._asked.days:
            return self._hours.week(language, today)   # "yes, open on Sunday": the week says the closed day and the open ones
        return about_day(self._hours, day, now, language, self._asked.by_name if self._asked.days else _by_name(whole))


_FEW = r"(?:\s+(?:about|around|almost|nearly|only|just|already|still|now|currently|roughly|past))*"
_IT_IS_THEN = re.compile(rf"(?:\bit\s?['’]?s|\bit is|\btime(?:\s+(?:right now|now))? is){_FEW}\s*$", re.IGNORECASE)
_TIME_HAS_COME = _rx("^ు?\\s*(?:నిమిషాలు?\\s*)?(?:అయింది|అయ్యింది|అయిపోయింది|అవుతోంది|అవుతుంది|అవుతున్న)|గంటల?ు?\\s*(?:అయింది|అయ్యింది|అవుతోంది)", "^\\s*(?:मिनट\\s*)?(?:हैं|हुए|हुआ|हो (?:गए|गया|रहे|चुके)|बज)", "^\\s*(?:ನಿಮಿಷ\\s*)?(?:ಆಗಿದೆ|ಆಯ್ತು|ಆಗ್ತಿದೆ|ಆಗುತ್ತಿದೆ|ಆಗ್ತಾ)|ಗಂಟೆ\\s*(?:ಆಗಿದೆ|ಆಯ್ತು|ಆಗ್ತಿದೆ)")


def _somebody_finds_out(language: str) -> str:
    from app.talk_training.guard import SAFE

    return SAFE[language]


def guard_for(pack: Any, slots: Sequence[str] = ()) -> Guard | None:
    """The guard of a call or a practice with this fact pack; None when the shop saved no hours. `slots`: the free visit times the call may offer."""
    hours = getattr(pack, "shop_hours", None)
    return Guard(hours, slots=slots) if hours is not None else None
