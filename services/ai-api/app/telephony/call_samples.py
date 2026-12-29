"""Photos on WhatsApp while the caller is still on the phone (25 Dec 2026; CALL_SAMPLES, off by default; docs/contracts/send-on-request.md "Asked for on a call"). For every business that has items with photos.

Who decides what:
  * whether anything may be sent at all: the business ("When a caller asks for photos": a to-do, the default, or WhatsApp). With a to-do nothing here acts and the call is what it was before this file existed;
  * a business without published photos offers nothing and is asked nothing: `on` stays off, and the call is the usual one;
  * whether THIS person may get a message, and which message can go first: the database (migration 20261231998826), in one call that answers with one closed word;
  * that the caller asked, which photos they mean, and what the call says: this file, by code. The model never decides that something is sent and never says so.

What the call says is always true: a neutral line at once ("let me look"), so the database is not waited for in silence, then the line of what really happened. No line says "sent": at best the photos are on their way.
When the photos cannot go, or it is not clear which ones are meant, the business gets a to-do with the caller's item and colour, and no line ever says that the business does not have something.

Telugu, Hindi and Kannada lines are drafts until a native speaker has heard them. The number of the caller lives only in this object and is never logged."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import logging
import re
import unicodedata
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Collection, Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from app.borrowed_words import in_its_letters, without_hyphens
from app.opening import honesty
from app.outgoing import goal as goal_rules
from app.send_on_request import matcher
from app.telephony import photo_claims, triggers
from app.telephony.whatsapp_word import a_paper, one_way, something_else, to_a_number

log = logging.getLogger("app.telephony.call_samples")

MAX_PHOTOS = matcher.MAX_PHOTOS
SEND_WAIT_S = 2.5   # how long the caller waits for the database after the first line; the sending goes on behind it
TO_DO_WAIT_S = 3.0

LINES: dict[str, dict[str, str]] = {
    "en": {
        "ask": "Shall I send photos on WhatsApp?",
        "not_yet": "No photos have gone to you yet. Shall I send photos on WhatsApp?",
        "first": "One moment, let me look at the photos.",
        "sending": "I am putting the photos on WhatsApp for you now, on the number you are calling from.",
        "later": "The photos will come to you on WhatsApp in the morning, on the number you are calling from.",
        "greeting": "A short WhatsApp message is coming to you now, on the number you are calling from. Please reply to it, and the photos will follow.",
        "greeting_later": "In the morning a short WhatsApp message comes to the number you are calling from. Please reply to it, and the photos will follow.",
        "greeted": "Please reply to our WhatsApp message on this number, and the photos will follow.",
        "already": "Those photos are already on their way to you on WhatsApp.",
        "held": "We have your request for the photos now.",
        "todo": "I cannot put the photos on WhatsApp myself just now. We have your request.",
        "noted": "We now know which photos you want.",
        "slow": "I am trying to put the photos on WhatsApp for you now.",
        "hidden": "I cannot see your number on this call. Please write to us on WhatsApp and ask for the photos there.",
        "cannot": "I cannot put photos on WhatsApp just now. Please write to us on WhatsApp and ask for them there.",
    },
    "te": {
        "ask": "Photos WhatsApp లో పంపమంటారా అండీ?",
        "not_yet": "Photos ఇంకా మీకు వెళ్ళలేదు అండీ. WhatsApp లో photos పంపమంటారా?",
        "first": "ఒక్క నిమిషం అండీ, photos చూస్తాను.",
        "sending": "మీరు call చేస్తున్న ఈ number కి, WhatsApp లో photos ఇప్పుడే పెడుతున్నాను అండీ.",
        "later": "Photos రేపు పొద్దున మీ WhatsApp కి వస్తాయి అండీ, ఈ number కే.",
        "greeting": "ఈ number కి WhatsApp లో ఒక చిన్న message ఇప్పుడు వస్తుంది అండీ. దానికి reply ఇవ్వండి, photos వస్తాయి.",
        "greeting_later": "రేపు పొద్దున ఈ number కి WhatsApp లో ఒక చిన్న message వస్తుంది అండీ. దానికి reply ఇవ్వండి, photos వస్తాయి.",
        "greeted": "ఈ number కి వచ్చే మా WhatsApp message కి reply ఇవ్వండి అండీ, photos వస్తాయి.",
        "already": "ఆ photos ఇప్పటికే మీ WhatsApp కి వస్తున్నాయి అండీ.",
        "held": "Photos కావాలని మీరు అడిగింది మా వాళ్ళకి చేరింది అండీ.",
        "todo": "ఇప్పుడు photos నేను WhatsApp లో పెట్టలేకపోతున్నాను అండీ. మీరు అడిగింది మా వాళ్ళకి చేరింది.",
        "noted": "మీకు ఏ photos కావాలో మా వాళ్ళకి చేరింది అండీ.",
        "slow": "Photos మీ WhatsApp లో పెట్టడానికి try చేస్తున్నాను అండీ.",
        "hidden": "ఈ call లో మీ number నాకు కనిపించడం లేదు అండీ. మా WhatsApp కి message పెట్టి photos అడగండి.",
        "cannot": "ఇప్పుడు photos WhatsApp లో పెట్టలేకపోతున్నాను అండీ. మా WhatsApp కి message పెట్టి అడగండి.",
    },
    "hi": {
        "ask": "क्या मैं photos WhatsApp पर भेज दूँ?",
        "not_yet": "Photos अभी तक आपको नहीं गए हैं। क्या मैं photos WhatsApp पर भेज दूँ?",
        "first": "एक मिनट, मैं photos देखती हूँ।",
        "sending": "जिस number से आप call कर रहे हैं, उसी के WhatsApp पर photos अभी डाल रही हूँ।",
        "later": "Photos सुबह आपके WhatsApp पर आ जाएँगे, इसी number पर।",
        "greeting": "इसी number पर WhatsApp में अभी एक छोटा सा message आएगा। उसका reply कर दीजिए, फिर photos आ जाएँगे।",
        "greeting_later": "सुबह इसी number पर WhatsApp में एक छोटा सा message आएगा। उसका reply कर दीजिए, फिर photos आ जाएँगे।",
        "greeted": "इस number पर हमारे WhatsApp message का reply कर दीजिए, फिर photos आ जाएँगे।",
        "already": "वो photos आपके WhatsApp पर पहले से आ रहे हैं।",
        "held": "Photos की आपकी request हम तक पहुँच गई है।",
        "todo": "अभी मैं photos WhatsApp पर नहीं डाल पा रही हूँ। आपकी request हम तक पहुँच गई है।",
        "noted": "आपको कौन से photos चाहिए, ये हम तक पहुँच गया है।",
        "slow": "मैं photos आपके WhatsApp पर डालने की कोशिश कर रही हूँ।",
        "hidden": "इस call पर मुझे आपका number नहीं दिख रहा। हमारे WhatsApp पर message करके photos माँग लीजिए।",
        "cannot": "अभी photos WhatsApp पर नहीं डाल पा रही हूँ। हमारे WhatsApp पर message करके माँग लीजिए।",
    },
    "kn": {   # Kannada letters for every word, technical ones too (the owner's rule of 14 Dec 2026)
        "ask": "ಫೋಟೋಸ್ ವಾಟ್ಸಾಪ್ ನಲ್ಲಿ ಕಳಿಸಲಾ?",
        "not_yet": "ಫೋಟೋಸ್ ಇನ್ನೂ ನಿಮಗೆ ಬಂದಿಲ್ಲ. ವಾಟ್ಸಾಪ್ ನಲ್ಲಿ ಫೋಟೋಸ್ ಕಳಿಸಲಾ?",
        "first": "ಒಂದು ನಿಮಿಷ, ಫೋಟೋಸ್ ನೋಡ್ತೀನಿ.",
        "sending": "ನೀವು ಕಾಲ್ ಮಾಡ್ತಿರೋ ಇದೇ ನಂಬರ್ ಗೆ, ವಾಟ್ಸಾಪ್ ನಲ್ಲಿ ಫೋಟೋಸ್ ಈಗ ಹಾಕ್ತಿದ್ದೀನಿ.",
        "later": "ಫೋಟೋಸ್ ಬೆಳಿಗ್ಗೆ ನಿಮ್ಮ ವಾಟ್ಸಾಪ್ ಗೆ ಬರುತ್ತೆ, ಇದೇ ನಂಬರ್ ಗೆ.",
        "greeting": "ಇದೇ ನಂಬರ್ ಗೆ ವಾಟ್ಸಾಪ್ ನಲ್ಲಿ ಈಗ ಒಂದು ಚಿಕ್ಕ ಮೆಸೇಜ್ ಬರುತ್ತೆ. ಅದಕ್ಕೆ ರಿಪ್ಲೈ ಮಾಡಿ, ಫೋಟೋಸ್ ಬರುತ್ತೆ.",
        "greeting_later": "ಬೆಳಿಗ್ಗೆ ಇದೇ ನಂಬರ್ ಗೆ ವಾಟ್ಸಾಪ್ ನಲ್ಲಿ ಒಂದು ಚಿಕ್ಕ ಮೆಸೇಜ್ ಬರುತ್ತೆ. ಅದಕ್ಕೆ ರಿಪ್ಲೈ ಮಾಡಿ, ಫೋಟೋಸ್ ಬರುತ್ತೆ.",
        "greeted": "ಈ ನಂಬರ್ ಗೆ ಬರುವ ನಮ್ಮ ವಾಟ್ಸಾಪ್ ಮೆಸೇಜ್ ಗೆ ರಿಪ್ಲೈ ಮಾಡಿ, ಫೋಟೋಸ್ ಬರುತ್ತೆ.",
        "already": "ಆ ಫೋಟೋಸ್ ಈಗಾಗಲೇ ನಿಮ್ಮ ವಾಟ್ಸಾಪ್ ಗೆ ಬರ್ತಿದೆ.",
        "held": "ಫೋಟೋಸ್ ಬೇಕು ಅಂತ ನೀವು ಕೇಳಿದ್ದು ನಮ್ಮವರಿಗೆ ತಲುಪಿದೆ.",
        "todo": "ಈಗ ಫೋಟೋಸ್ ನಾನು ವಾಟ್ಸಾಪ್ ನಲ್ಲಿ ಹಾಕೋಕೆ ಆಗ್ತಿಲ್ಲ. ನೀವು ಕೇಳಿದ್ದು ನಮ್ಮವರಿಗೆ ತಲುಪಿದೆ.",
        "noted": "ನಿಮಗೆ ಯಾವ ಫೋಟೋಸ್ ಬೇಕು ಅನ್ನೋದು ನಮ್ಮವರಿಗೆ ತಲುಪಿದೆ.",
        "slow": "ಫೋಟೋಸ್ ನಿಮ್ಮ ವಾಟ್ಸಾಪ್ ನಲ್ಲಿ ಹಾಕೋಕೆ ಪ್ರಯತ್ನ ಮಾಡ್ತಿದ್ದೀನಿ.",
        "hidden": "ಈ ಕಾಲ್ ನಲ್ಲಿ ನಿಮ್ಮ ನಂಬರ್ ನನಗೆ ಕಾಣ್ತಿಲ್ಲ. ನಮ್ಮ ವಾಟ್ಸಾಪ್ ಗೆ ಮೆಸೇಜ್ ಮಾಡಿ ಫೋಟೋಸ್ ಕೇಳಿ.",
        "cannot": "ಈಗ ಫೋಟೋಸ್ ವಾಟ್ಸಾಪ್ ನಲ್ಲಿ ಹಾಕೋಕೆ ಆಗ್ತಿಲ್ಲ. ನಮ್ಮ ವಾಟ್ಸಾಪ್ ಗೆ ಮೆಸೇಜ್ ಮಾಡಿ ಕೇಳಿ.",
    },
}
# above the item names in the WhatsApp message (the names and nothing else come from the business's own list; no price)
INTRO = {
    "en": "Here are the photos you asked for on the phone:",
    "te": "మీరు phone లో అడిగిన photos పంపిస్తున్నాం అండీ:",
    "hi": "आपने phone पर जो photos माँगे थे, ये रहे:",
    "kn": "ನೀವು ಫೋನ್ ನಲ್ಲಿ ಕೇಳಿದ ಫೋಟೋಸ್ ಇಲ್ಲಿವೆ:",
}
# what the model is told while the business sends photos (only then): it must neither claim nor deny it
RULE = (
    "PHOTOS ON WHATSAPP: when the caller asks for photos, the phone system itself puts them on WhatsApp, to the number they call from, and says so; you never do it. So never say yourself that photos were sent, are sent, will be sent or cannot be sent. "
    "If seeing the items would help, you may ask once whether they want photos on WhatsApp. Photos go only to the number they call from."
)
# the same while the business cannot start a WhatsApp conversation (its first messages are refused, migration 20261231998841): nothing is offered
RULE_NO_OFFER = RULE[: RULE.index("If seeing the items")] + "Never offer photos on WhatsApp yourself."

def _words(text: str) -> frozenset[str]:
    """A list of words, each as it is said and as the matcher writes it (its signs of the nose and of silence)."""
    return frozenset(form for w in text.split() for form in (w, matcher._prep(w)))


# ---- does the caller ask to see photos? -----------------------------------------------------------------------------------------------------------------------
_NOUN = re.compile(
    r"photos?|photoes|photolu|photogalu|fotos?|pics?|pictures?|images?|photographs?|samples?|catalogues?|catalogs?|brochures?|"
    r"(?:ఫోటో|ఫొటో|ఫోటొ|ఫొటొ|పోటో|పిక్|పిక్చర్|ఇమేజ్|శాంపిల్|సాంపిల్|శ్యాంపిల్|శాంపుల్|సాంపుల్|కేటలాగ్|క్యాటలాగ్|కాటలాగ్|బ్రోచర్)[\u0c00-\u0c7f]*|"
    r"(?:फोटो|तस्वीर|पिक|पिक्चर|इमेज|सैंपल|सैम्पल|सेंपल|कैटलॉग|कैटलोग|कैटलाग|ब्रोशर)[\u0900-\u097f]*|"
    r"(?:ಫೋಟೋ|ಫೊಟೋ|ಫೋಟೊ|ಪಿಕ್|ಪಿಕ್ಚರ್|ಚಿತ್ರ|ಇಮೇಜ್|ಸ್ಯಾಂಪಲ್|ಸ್ಯಾಂಪಲ್ಸ್|ಕ್ಯಾಟಲಾಗ್|ಬ್ರೋಷರ್)[\u0c80-\u0cff]*"
)
# things that are shown as photos, but only when WhatsApp is named as well ("send me the menu on WhatsApp")
_SHOWN = frozenset("design designs model models collection collections variety varieties menu look looks style styles piece pieces option options item items product products".split())
_WHATSAPP = re.compile(r"whats?app|వాట్సాప్\S*|వాట్సప్\S*|వాట్సాప్|व्हाट्सएप|व्हाट्सऐप|वॉट्सऐप|वाट्सएप|वाट्सऐप|वॉट्सएप|ವಾಟ್ಸಾಪ್\S*|ವಾಟ್ಸಪ್\S*|ವಾಟ್ಸ್ಆಪ್\S*")
_SEND = re.compile(   # a request to send or show, however polite; never what the caller does or did ("పంపాను", "bhej raha hoon")
    r"send|share|forward|show|"
    r"pamp(?:andi|andee|u|ara|agalara|agalaru|utara|uthara|utaara|istara|isthara|istaara|isthaara|inchandi|inchandee|inchu|inchagalara|inchagalaru|amani|eyandi|iyandi)|chup(?:andi|inchandi|inchu|istara|isthara|inchagalara)|pett(?:andi|andee|u|agalara|eyandi)|ped(?:a|th|t)a?ara|"
    r"bhej(?:o|iye|ie|iyega|na|do|dijiye|dena|en|ein)?|bhijwa(?:o|iye|do|dijiye)?|dikh(?:ao|aiye|aiyega|ana|a|ado)|daal|daalo|daaliye|"
    r"kal(?:isi|si|uhisi|ihisi|istira|isteera|stira|steera|isu|isikodi|sikodi|isri|sri|isabahuda)|toris[iu]|tooris[iu]|haaki|haki|"
    r"(?:పంప|పంపించ|పంపిచ|పంపియ|చూప|చూపించ|పెట్ట|పెట్టించ)(?:ండి|ండీ|ండమ్మా|ు|ేయండి|ేయండీ|ేయ్|గలరా|గలరు|గలరాండి|గలరండి|గలుగుతారా|రా|మని|ండని)|(?:పంప|చూప|పెట్ట)(?:ుతారా|ుతారాండి|ిస్తారా|ిస్తారాండి|ిస్తరా|ుతరా)|పెడ(?:తారా|ుతారా|తారాండి)|షేర్|సెండ్|"
    r"भेज(?:िए|िये|िएगा|ो|ें|ना|दो|िएगा|ोगे)?|भि?े?जवा(?:ओ|इए|इये|ना|एं)?|दिखा(?:इए|इये|इएगा|ओ|एं|एँ|ना|दो)?|डाल(?:िए|िये|ो|ें|ना)?|शेयर|सेंड|"
    r"(?:ಕಳಿಸ|ಕಳುಹಿಸ|ಕಳಿಹಿಸ|ಕಳ್ಸ|ಕಳುಸ|ತೋರಿಸ|ತೋರ್ಸ|ಹಾಕ)(?:ಿ|ಿರಿ|್ರಿ|್ರೀ|ು|್ತೀರಾ|ುತ್ತೀರಾ|್ತೀರ|ಬಹುದಾ|್ಬಹುದಾ|ಿಕೊಡಿ|ಿಕೊಡ್ತೀರಾ|ಿಕೊಡಬಹುದಾ|ಿಬಿಡಿ)|ಸೆಂಡ್|ಶೇರ್"
)
_WANT = re.compile(
    r"want|wanna|need|get|see|looking|kavali|kaavali|kavalandi|kavaalandi|kaavaali|chudali|choodali|chudalani|chahiye|chahie|chaiye|dekhna|dekhni|dekhne|beku|bekku|bekittu|nodbeku|nodabeku|kodi|ivvandi|"
    r"కావాల(?:ి|ండి|ండీ|ని)|చూడాల(?:ి|ని)|ఇవ్వండి|चाहिए|चाहिये|देखना|देखनी|देखने|दीजिए|दीजिये|ಬೇಕು|ಬೇಕಿತ್ತು|ನೋಡಬೇಕು|ನೋಡ್ಬೇಕು|ಕೊಡಿ"
)
_MAY_I_HAVE = re.compile(r"\b(?:can|could|may) (?:i|we) have\b")
_NEVER = frozenset(
    "dont not never without vaddu vadu voddu mat nahi nahin nako beda bedi వద్దు వద్దండి ఒద్దు వద్దులే పంపకండి పంపకు పంపొద్దు పంపవద్దు मत नहीं नही ना ಬೇಡ ಬೇಡಿ ಬೇಡಪ್ಪ "
    # what the CALLER does with a photo ("bhej raha hoon", "भेज दिया")
    "raha rahi diya bheja bheji bhejunga bhejungi रहा रही दिया भेजा भेजी भेजूंगा भेजूंगी भेजूँगा भेजूँगी दूंगा दूंगी दूँगा दूँगी ಕೊಡ್ತೀನಿ".split()
)
_NOT_THIS = re.compile(   # the caller's own photo, or their sending it; a photo of theirs; photography; another way or another person's number; a piece of cloth
    r"\b(?:i|we)(?: (?:ll|ve|m|d|re|have|had|will|can|could|am|are|may|shall|should|already|just|also|want to|would like to|going to|need to))* (?:send|sent|sending|share|shared|sharing)\b|"
    r"\b(?:my|our) (?:photo|pic|picture|image|sample|design)|\b(?:take|taking|took|click) (?:\w+ )?(?:photo|pic|picture)|\b(?:in|from|like) (?:the |that |this )?(?:photo|pic|picture)|\bprint(?:ed|s|ing|out)?\b|\bwhy (?:did|do|are|have)\b|\bwant me to\b|"
    r"(?:^|\s)(?:pettina|petti na|pampina|pampinchina|chusina|choosina|పెట్టిన|పంపిన|పంపించిన|చూసిన|भेजी हुई|भेजे हुए|वाली फोटो देखी|ನೋಡಿದ|ಕಳಿಸಿದ)(?:\s|$)|"
    r"\b(?:e ?mail|gmail|telegram|instagram|insta|courier|post)\b|ఈమెయిల్|మెయిల్|ఇన్‌స్టా|ईमेल|मेल पर|ಇಮೇಲ್|"
    r"\b(?:another|other|different|husband s?|wife s?|friend s?|brother s?|sister s?|son s?|daughter s?|father s?|mother s?|his|her|their) (?:mobile |phone |whatsapp )?(?:number|mobile|phone|whatsapp)\b|"
    r"\bto (?:my|his|her|their) (?:\w+ )?(?:husband|wife|friend|brother|sister|son|daughter|father|mother)|వేరే నంబర్|వేరే నెంబర్|दूसरे नंबर|दूसरे नम्बर|ಬೇರೆ ನಂಬರ್|vere number|dusre number|bere number|"
    r"\bsamples? (?:piece|cloth|bit|fabric|material|swatch)|\d{5}"
)
_HERE = re.compile(r"\b(?:at|in|inside) (?:the |your |ur )?(?:shop|store|showroom|office)\b|షాప్ లో|షాపులో|दुकान में|ಶಾಪ್ ನಲ್ಲಿ|ಅಂಗಡಿಯಲ್ಲಿ|shop lo|dukan mein|angadiyalli")   # they want to SEE them there
_POLITE_IF = re.compile(r"if (?:you|u) (?:dont|do not) mind")
_SENTENCES = re.compile(r"[.?!\u0964\n]+")


_ONCE = re.compile(r"(?<!\S)(?:ఒక|ఒక్క) సారి(?!\S)|(?<!\S)ಒಂದು (?:ಸಾರಿ|ಸಲ)(?!\S)")   # "once" in two words: no number of things


# "photo-ಗಳು" comes in as "photo ಗಳು": a plural is no word of its own
_PLURAL = re.compile("(?<=[A-Za-z]) (?=(?:ಗಳನ್ನು|ಗಳನ್ನ|ಗಳಿಗೆ|ಗಳು|ಗಳ|లను|లు|ల)(?![\u0c00-\u0cff]))")
# "maroon Siri photos": a saree as a recogniser heard it, only between a colour and photos (it is also a person's name)
_SIRI = re.compile(r"\b([a-z]+) siri(?= (?:photo|pic|picture|image)s?\b)")


def _plain(text: str) -> str:
    """One line in lower case, the way the lists above are written: "don't" is "dont", "I'll" is "i ll", a joiner inside a word is dropped.
    English words of a mixed sentence stand in its letters ("photoలు పంపండి"); "once" is read before that, for a "saree" sounds like it in Kannada."""
    said = _PLURAL.sub("", without_hyphens(text))
    said = _ONCE.sub(lambda m: "ఒకసారి" if m[0][0] == "ఒ" else "ಒಂದ್ಸಲ", goal_rules.normalise(said))
    said = _SIRI.sub(lambda m: f"{m[1]} saree" if m[1] in ("colour", "color") or matcher.colour_of(m[1]) else m[0], said)
    out = in_its_letters(said).replace("\u093c", "").replace("\u200c", "").replace("\u200d", "")
    out = re.sub(r"n['\u2019]t\b", "nt", out)
    return one_way(" ".join(out.replace("'", " ").replace("\u2019", " ").split()))


# a compound that names a thing or a service, not photos to look at: taken out before the words are read ("send me photos of your photo frames" still asks for photos)
_COMPOUND = re.compile(
    r"\b(?:photo|picture|pic) ?(?:frame|album|book|shoot|graphy|grapher|studio|print|copy|copies|session|editing|lamination|mug|gift|tube|stat)\w*|\b(?:passport|visa|stamp|id|pan|aadhaar|aadhar)(?: card)?(?: ?size[ds]?)? (?:photo|pic|picture)\w*|"
    r"\bsamples? (?:flat|house|villa|apartment|home|paper|question|test)s?\b|"   # a show flat one visits, an exam paper
    r"\b(?:wedding|marriage|birthday|baby|pre ?wedding|engagement) (?:photo )?(?:album|shoot|video)\w*|"
    r"(?:ఫోటో|ఫొటో|photo) ?(?:ఫ్రేమ్|ఫ్రేము|ఆల్బమ్|షూట్|స్టూడియో|ప్రింట్|కాపీ)\S*|(?:పాస్ ?పోర్ట్|passport)\S*(?: సైజ్| size)? (?:ఫోటో|ఫొటో|photo)\S*|"
    r"(?:फोटो|photo) ?(?:फ्रेम|एल्बम|एलबम|शूट|स्टूडियो|प्रिंट|कॉपी)\S*|(?:पासपोर्ट|passport)\S*(?: साइज| size)?(?: की| का)? (?:फोटो|photo)\S*|"
    r"(?:ಫೋಟೋ|ಫೊಟೋ|photo) ?(?:ಫ್ರೇಮ್|ಆಲ್ಬಮ್|ಶೂಟ್|ಸ್ಟುಡಿಯೋ|ಪ್ರಿಂಟ್|ಕಾಪಿ)\S*|(?:ಪಾಸ್ ?ಪೋರ್ಟ್|passport)\S*(?: ಸೈಜ್| size)? (?:ಫೋಟೋ|ಫೊಟೋ|photo)\S*"
)
# a sample that is taken, not shown (a lab, a clinic, water, soil)
_SAMPLE = re.compile(r"samples?|(?:శాంపిల్|సాంపిల్|శ్యాంపిల్|శాంపుల్|సాంపుల్)[\u0c00-\u0c7f]*|(?:सैंपल|सैम्पल|सेंपल)[\u0900-\u097f]*|(?:ಸ್ಯಾಂಪಲ್)[\u0c80-\u0cff]*")
_LAB = re.compile(
    r"\b(?:blood|urine|stool|sputum|saliva|semen|swab|tissue|lab|laborator\w+|test|tests|testing|scan|report|reports|water|soil|milk|collect|collects|collected|collecting|collection|pick ?up|picked up|home visit|doctor|patient|fasting|sugar|thyroid|raktam|raktham|rakta|khoon|khun|peshab|mutram|mutra)\b|"
    r"బ్లడ్|రక్త|యూరిన్|మూత్ర|టెస్ట్|పరీక్ష|కలెక్|ల్యాబ్|రిపోర్ట్|తీసుకోవ|తీసుకెళ్|ब्लड|खून|यूरिन|पेशाब|टेस्ट|जांच|जाँच|कलेक्|लैब|रिपोर्ट|लेने|ಬ್ಲಡ್|ರಕ್ತ|ಯೂರಿನ್|ಮೂತ್ರ|ಟೆಸ್ಟ್|ಪರೀಕ್ಷೆ|ಕಲೆಕ್|ಲ್ಯಾಬ್|ರಿಪೋರ್ಟ್|ತಗೊಂಡು"
)
# a sample that is a thing: a piece of cloth, a bottle, something for a courier
_THING = re.compile(
    r"\b(?:courier|parcel|cloth|skin|perfume|bottle|packet|sachet|tester)\b|కొరియర్|పార్సిల్|క్లాత్|గుడ్డ|స్కిన్|చర్మ|పర్ఫ్యూమ్|సెంట్|బాటిల్|ప్యాకెట్|ఇంటికి|कूरियर|कुरियर|पार्सल|कपड़|कपड|स्किन|परफ्यूम|बोतल|पैकेट|घर पर|ಕೊರಿಯರ್|ಪಾರ್ಸೆಲ್|ಬಟ್ಟೆ|ಸ್ಕಿನ್|ಪರ್ಫ್ಯೂಮ್|ಬಾಟಲ್|ಪ್ಯಾಕೆಟ್|ಮನೆಗೆ"
)


def _is_photo(token: str) -> bool:
    return _NOUN.fullmatch(token) is not None


Names = Callable[..., bool]   # is this word one of an item of THIS business? With the words around it (and its place among them) also for a figure: `_Shop.names_item`


_LATER = _words(
    "later afterwards after tomorrow tonight evening night morning monday tuesday wednesday thursday friday saturday sunday repu tarvata tarwata taruvata sayantram kal baad shaam subah naale nale amele aamele sanje "
    "తర్వాత తరువాత తరవాత రేపు ఎల్లుండి సాయంత్రం రాత్రి రాత్రికి సాయంత్రానికి పొద్దున बाद कल परसों शाम सुबह रात ನಾಳೆ ನಾಡಿದ್ದು ಆಮೇಲೆ ನಂತರ ಸಂಜೆ ರಾತ್ರಿ ಬೆಳಿಗ್ಗೆ"
)
_BESIDE_LATER = _words("the a me us my please pls of on in by at some it them to all naaku nenu mein me ko ge ki నాకు నాకి అండి అండీ ప్లీజ్ కి कृपया प्लीज मुझे हमें को में ಗೆ ನನಗೆ ಪ್ಲೀಸ್ ರೀ")


_IS_SO = _words("is are was hai hain undi ide है हैं था थी ఉంది ఉన్నాయి ಇದೆ ಇವೆ")   # "tomorrow IS the function": another thing is tomorrow


def _later(clause: list[str], names: Names | None) -> bool:
    """"Send the photos tomorrow", "ఫోటోలు తర్వాత పంపండి": between the word of time and the photos or the sending stand only words that ask, or an item. Not "tomorrow is the function, send photos", nor "send photos, I will come tomorrow"."""
    toks = [t for t in clause if t not in _BESIDE_LATER]
    ours = [i for i, t in enumerate(toks) if _is_photo(t) or t in _SHOWN or _is_send(t)]
    for i, t in enumerate(toks):
        if t not in _LATER or (i and toks[i - 1] == "good"):   # ("good morning")
            continue
        behind, before = [j for j in ours if j > i], [j for j in ours if j < i]
        if behind and t != "after" and not _IS_SO & {*toks[:behind[0]]} and _clear([w for w in toks[i:behind[0]] if w not in _LATER], names):
            return True
        if before and _clear([w for w in toks[before[-1]:i] if w not in _LATER], names) and (t == "after" or all(w in _LATER or w.isdigit() for w in toks[i:])):
            return True
    return False


def wish(text: str, names: Names | None = None, before: Sequence[str] = ()) -> str | None:
    """"send": the caller asks US to show or send photos, or names WhatsApp with them. "ask": they only want photos ("I want to see photos"), so they are first asked whether to send them on WhatsApp. None: in doubt; then the
    model answers, as it always did. Decided per sentence. A sample counts only with a word of sending or showing, or with WhatsApp, and never where it is one that a lab takes.
    Items without a word for photos: `_items_on_whatsapp`. `names`: the words of the business's own items; `before`: the lines before this turn, the newest first."""
    plain = _COMPOUND.sub(" ", _POLITE_IF.sub(" ", _plain(text)))
    if not plain or _NOT_THIS.search(plain):
        return None
    asks: str | None = None
    for sentence in _SENTENCES.split(plain):
        clauses = [matcher.tokens(part) for part in sentence.split(",")]
        toks = [t for part in clauses for t in part]
        sample = any(_SAMPLE.fullmatch(t) for t in toks) and not _LAB.search(plain) and not _THING.search(plain)
        photo = any(_is_photo(t) and not _SAMPLE.fullmatch(t) for t in toks)
        whatsapp = any(_WHATSAPP.fullmatch(t) for t in toks)
        shown = whatsapp and any(t in _SHOWN for t in toks)
        if not (photo or sample or shown):
            continue
        if any(_later(part, names) for part in clauses):   # the model answers
            continue
        if any(_NEVER & set(part) or "no need" in " ".join(part) for part in clauses if any(_is_photo(t) or t in _SHOWN or _SEND.fullmatch(t) for t in part)):
            continue
        if any(_SEND.fullmatch(t) for t in toks) or "whatsapp me" in " ".join(toks) or _BY_WHATSAPP.search(sentence):
            return "send"
        if (photo or (sample and whatsapp)) and not _HERE.search(plain) and (any(_WANT.fullmatch(t) for t in toks) or _MAY_I_HAVE.search(sentence)):
            if whatsapp:
                return "send"
            asks = "ask"
    return asks or ("send" if _items_on_whatsapp(plain, names, before) else None)


# ---- items on WhatsApp, without a word for photos (a real call of 26 Dec 2026: "whatever you have, will you send it on WhatsApp once?") ----------------------------
_END = r"(?![\u0900-\u0963\u0c00-\u0c7f\u0c80-\u0cff\w])"
# WhatsApp as the verb: "వాట్సాప్ చేయండి", "whatsapp कर दीजिए", "ವಾಟ್ಸಾಪ್ ಮಾಡಿ", "please whatsapp them"
_BY_WHATSAPP = re.compile(
    r"\bwhatsapp (?:(?:లో|కి|కు|पर|पे|ನಲ್ಲಿ|ಗೆ|lo|ki|pe|par|nalli|ge) )?(?:"
    r"(?:చే|చెయ్|చేసి|చెయ్య)(?:యండి|యండీ|యండమ్మా|ండి|ండీ|స్తారా|స్తారాండి|యగలరా|గలరా|సేయండి|సెయ్యండి|యమని|పెట్టండి)|"
    r"(?:करो|करें|करिए|करिये|करिएगा|कीजिए|कीजिये|कीजिएगा|करना|करेंगे|करोगे)|कर (?:दो|दें|दीजिए|दीजिये|दीजिएगा|देना|देंगे|दोगे|सकते|सकती)|"
    r"ಮಾಡ(?:ಿ|ಿರಿ|್ರಿ|್ರೀ|ಿಕೊಡಿ|ಿಬಿಡಿ|್ತೀರಾ|ುತ್ತೀರಾ|ಬಹುದಾ|್ಬಹುದಾ)|"
    rf"che?yy?(?:andi|andee|agalara)|ches(?:t|th)aa?ra|karo|kariye|kijiye|karna|kar (?:do|dijiye|dena|denge|sakte)|maa?di(?:kodi|ri)?|maa?d(?:t|th)ee?ra|maa?dabahuda){_END}"
    r"|(?:^|\b(?:please|pls|kindly|you|u|just|and|also|ok|okay|yes|so|then) |, ?)whatsapp (?:me|us|it|them|those|these|some|any|all|the|your)\b"
)
# Every word such a turn, or a yes to our own offer, may hold besides the items. A word that is not here ("tomorrow", "address", "my brother", "ready", "order") may mean another thing: then the model answers. So there is no list of what must not be said
_CLEAR = _words(
    "please pls kindly just now also too so and the a an all any some few it them those these that this both one ones me us you u can could will would your have to on in over by via of for here if there are is do hello hi whatever which what available "
    "bhk wedding marriage photo photos whatsapp put drop "
    "kooda naaku naku nenu mee daggara meeru unna unnavi emaina edaina okasari andi andee anni avi adi ivi idi ade ave kuda koncham lo ki ku ni cheyandi "
    "mujhe humein aap aapke paas jo bhi hai hain ho koi ek baar woh wo ye sab zara par pe ko ka ki ke kar do dijiye sakte kya bhi "
    "nanage nimma hatra yavudadru ondu sala adu avu idu ella swalpa nalli ge anna ri "
    "నాకు మాకు మీ మీరు దగ్గర దగ్గరా ఉన్న ఉన్నవి ఉన్నవన్నీ ఉన్నాయా ఉంటే ఉందా ఏమైనా ఏదైనా ఏవైనా ఎమైనా ఏదున్నా ఏవున్నా ఏమున్నా ఏదుంటే ఏవుంటే ఒకసారి ఒక్కసారి ఒక అండి అండీ ఆ ఈ అన్నీ అన్ని అవన్నీ ఇవన్నీ అవి అది ఇవి ఇది అవే అదే ఇవే ఇదే వాటిని దాన్ని కూడా కొన్ని కొంచెం కొత్త కలర్ కలర్స్ కలర్లో రంగు లో లోనే కి కే కు ని వి ది కావాలి ప్లీజ్ పెళ్లి పెళ్ళి పెళ్లికి పెళ్ళికి ఇప్పుడు ఇప్పుడే "
    "मुझे हमें आप आपके पास जो भी है हैं हो कोई एक बार वो वह वही ये यह यही सब सभी उसे उन्हें इसे इन्हें जरा थोड़ा थोडा कुछ साडियां साडियाँ नई नए कलर रंग में पर पे को का की के वाली वाले वाला दो दें दीजिए दीजिये दीजिएगा देना देंगे सकते सकती क्या तो चाहिए चाहिये प्लीज कृपया शादी लिए अभी दोनों "
    "ಕೂಡ ಕೂಡಾ ಸಹ ನನಗೆ ನಮಗೆ ನಿಮ್ಮ ಹತ್ರ ಹತ್ತಿರ ಇರೋ ಇರೋದು ಇರುವ ಇದ್ರೆ ಇದ್ದರೆ ಇದೆಯಾ ಯಾವುದಾದರೂ ಯಾವುದಾದ್ರೂ ಏನಾದ್ರೂ ಏನಿದೆ ಒಂದು ಒಂದ್ಸಲ ಒಮ್ಮೆ ಅದು ಅವು ಇದು ಇವು ಅದೇ ಇದೇ ಅದನ್ನು ಅದನ್ನ ಅವನ್ನು ಎಲ್ಲಾ ಎಲ್ಲ ಕೆಲವು ಸ್ವಲ್ಪ ಹೊಸ ಕಲರ್ ಬಣ್ಣದ ನಲ್ಲಿ ಗೆ ಗೇ ಬೇಕು ದಯವಿಟ್ಟು ಪ್ಲೀಸ್ ಮದುವೆಗೆ ಈಗ ಎರಡೂ ರೀ"
)
_YES_WORDS = _words(
    "yes yeah yep yup sure ok okay fine alright right course definitely certainly go ahead haan haa ha han ji avunu avunandi sare sarle tappakunda howdu haudu sari hoon theek hai aa "
    "అవును అవునండి అవునండీ హా హాఁ ఆఁ ఓకే సరే సరేనండి సరేనండీ తప్పకుండా అలాగే అలాగేనండి అలాగేనండీ పర్లేదు పర్వాలేదు "
    "हाँ हां जी ठीक ओके बिल्कुल जरूर हूं हूँ ಹೌದು ಹೌದ್ರಿ ಸರಿ ಹೂಂ ಹಾಂ ಓಕೆ ಖಂಡಿತ ಆಯ್ತು alage aytu ayitu"
)
# "भेज दीजिए ना", "हाँ ना": it only asks nicely there. Anywhere else ना is a no
_NICELY = re.compile(r"((?<!\S)(?:(?:भेज|डाल|दिखा)(?:िए|िये|ो|ओ|इए|इये)?|whatsapp|bhej(?:o|iye)?)(?: (?:कर|करो|कीजिए|कीजिये|दो|दें|दीजिए|दीजिये|देना|kar|karo|do|dijiye|dena))*|(?<!\S)(?:हाँ|हां|haan)) (?:ना|na)(?!\S)")
_BOTH = _words("both రెండూ दोनों ಎರಡೂ rendu dono eradu")
_ONE = _words("one oka okka ek ondu ఒక ఒక్క एक ಒಂದು")
_ONE_BEHIND = _words("okati ఒకటి ఒక్కటి एक ಒಂದು")   # "చీర ఒకటి": one saree
_I_LOOK = _words("చూస్తాను చూస్తా చూసి చెప్తాను చెప్తా देखता देखती देखकर बताता बताती ನೋಡ್ತೀನಿ ನೋಡಿ ಹೇಳ್ತೀನಿ chustanu chusi cheptanu dekhta dekhti dekhkar batata batati nodtini nodi heltini")   # "send, I will look and tell you": with a word of sending only
_ASKS_PRICE = _words("how much is it price rate what entha dhara kitna kitne ka hai ధర రేటు ఎంత దాని కి కు कितना कितने का है दाम कीमत ಎಷ್ಟು ಬೆಲೆ")   # "yes send, how much is it" without the comma that recognisers leave out
_IF_SO = re.compile(r"\bif (?:so|yes|possible|any|available)\b")
_NOT_YOURS = re.compile(r"\b(?:your|ur|mee|nimma|aapke) whatsapp\b|(?:మీ|आपके|ನಿಮ್ಮ) whatsapp")
_PLACE_SAID = re.compile(r"\b(?:road|street|temple|shop|store|office|near|opposite|visit|bus|map)\b|రోడ్|షాప్|గుడి|పక్కన|ఎదురు|సెంటర్|रोड|दुकान|मंदिर|सामने|ರೋಡ್|ಅಂಗಡಿ|ಶಾಪ್|ದೇವಸ್ಥಾನ|ಎದುರು|ಎಲ್ಲಿ|ఎక్కడ|कहाँ|कहां|\bwhere\b")


_KIND_SHOWN = re.compile(r"(?:design|model|menu)s?|(?:డిజైన్|మోడల్|మెనూ|మెను)[\u0c00-\u0c7f]*|(?:डिजाइन|मॉडल|मेन्यू|मेनू)[\u0900-\u097f]*|(?:ಡಿಸೈನ್|ಮಾಡೆಲ್|ಮೆನು)[\u0c80-\u0cff]*")   # with WhatsApp as good as an item, as the English words of _SHOWN are


def _is_send(tok: str) -> bool:
    return _SEND.fullmatch(tok) is not None


def _clear(toks: Collection[str], names: Names | None) -> bool:
    """Only words that ask, point or name an item or a colour?"""
    said = list(toks)
    return all(t in _CLEAR or _is_send(t) or _is_photo(t) or t in _CLOTHES or _KIND_SHOWN.fullmatch(t) or (names is not None and names(t)) or _colour(t) is not None or t.isdigit() or (names is not None and names(t, said, i)) or matcher._is_gendered_title(t) for i, t in enumerate(said))


def _counts_items(toks: Sequence[str], names: Names | None) -> bool:
    """"One chicken biryani", "రెండు బిర్యానీ", "send 2": so many are ordered, not shown. Not "3 BHK", not "the maroon one", not the figure of a name ("iPhone 15"), not with a word for photos."""
    if any(_is_photo(t) for t in toks):
        return False
    for i, t in enumerate(toks):
        after = toks[i + 1] if i + 1 < len(toks) else ""
        if t.isdigit() and names is not None and names(t, toks, i):
            continue
        if _in_english(after) == "bhk" or after in _UNITS or (t == "दो" and i and (_is_send(toks[i - 1]) or toks[i - 1] in ("कर", "whatsapp"))):   # ("भेज दो": give, not two)
            continue
        if t.isdigit() or ((t in _NUMBERS or t in _ONE) and (after in _CLOTHES or _colour(after) is not None or (names is not None and names(after)))):
            return True
    return False


def _items_on_whatsapp(plain: str, names: Names | None, before: Sequence[str]) -> bool:
    """WhatsApp, a word of sending (or WhatsApp as the verb), and an item of this business in their own sentence or in the newest exchange, which was not about a place, a price or another thing. Nothing else in the sentence."""
    if names is None or _NOT_YOURS.search(plain):
        return False
    sentences = [matcher.tokens(_BY_WHATSAPP.sub(" whatsapp ", _IF_SO.sub(" ", _NICELY.sub(r"\1", to_a_number(s))))) for s in _SENTENCES.split(plain) if s.strip()]
    if not any("whatsapp" in s for s in sentences) or something_else(plain):
        return False
    for toks in sentences:
        if not _clear([t for t in toks if t not in _YES_WORDS], names) or _counts_items(toks, names):
            return False
    asked = next(s for s in sentences if "whatsapp" in s)
    if not (any(_is_send(t) for t in asked) or {"put", "drop"} & set(asked) or _BY_WHATSAPP.search(plain)):
        return False
    if any(names(t) or _KIND_SHOWN.fullmatch(t) for s in sentences for t in s):
        return True
    lines = [_plain(line) for line in before[:2]]
    return any(names(t) for line in lines for t in matcher.tokens(line)) and not any(something_else(line) or _PLACE_SAID.search(line) for line in lines)


def wanted(text: str) -> bool:
    return wish(text) is not None


_AND = re.compile(r"\s(?:and|also|plus|aur|mariyu|inka|alage|మరియు|ఇంకా|అలాగే|और|ಮತ್ತು|ಹಾಗೆ)\s")
_ASKS = frozenset(
    "what how when where which who much price prices cost costs rate rates timing timings time open address location discount delivery entha enta ela eppudu ekkada kitna kitne kitni kab kahan kaise daam dam eshtu yavaga elli hege bele dhara "
    "ధర ధరలు రేటు ఎంత ఎలా ఎప్పుడు ఎక్కడ ప్రైస్ అడ్రస్ कितना कितने कितनी कब कहां कहाँ कैसे दाम कीमत रेट प्राइस ಎಷ್ಟು ಯಾವಾಗ ಎಲ್ಲಿ ಹೇಗೆ ಬೆಲೆ ರೇಟ್ ಪ್ರೈಸ್".split()
)


# talk around a wish: it asks for nothing of its own
_POLITE = _words(
    "no bye thank thanks thankyou welcome bro hey namaste namaskar namaskaram dhanyavad dhanyavadalu great good nice super be so much very then well actually see look like looking interested i m s id my our mine if possible maa naa "
    "బై థాంక్స్ థాంక్యూ థ్యాంక్స్ థ్యాంక్యూ ధన్యవాదాలు నమస్తే నమస్కారం హలో మరి అయితే సూపర్ బాగుంది చాలా చూడాలని అనుకుంటున్నాను చూస్తున్నాను నేను మేము మా నా కోసం చేయండి "
    "बाय धन्यवाद शुक्रिया थैंक्यू थैंक्स नमस्ते हैलो बहुत अच्छा बढ़िया मैं हम हमको मुझको था थी थे करो कीजिए सकते सकती "
    "ಬೈ ಧನ್ಯವಾದ ಧನ್ಯವಾದಗಳು ಥ್ಯಾಂಕ್ಸ್ ಥ್ಯಾಂಕ್ಯೂ ನಮಸ್ಕಾರ ಹಲೋ ತುಂಬಾ ಚೆನ್ನಾಗಿದೆ ನಾನು ನಾವು ಮಾಡಿ ಇದೆ ಸರಿನಾ"
)
_NO_TALK = _words("price prices budget rate range phone number mobile call calling shop store work works time buy purchase ఫోన్ కాల్ నంబర్ నెంబర్ తర్వాత")   # in the lists of small words, but they are asked for


_GREETING = re.compile(r"\bgood (?:morning|afternoon|evening|night|day)\b")


def _so_many(part: str, names: Names | None) -> bool:
    """A number, or "one" before or behind an item: an order ("one biryani", "3 green sarees", "చీర రెండు"). Not "the maroon one", "3 BHK", "iPhone 15", nor so many photos."""
    toks = matcher.tokens(_plain(part))
    if any(_is_photo(t) for t in toks):
        return False
    items = [i for i, t in enumerate(toks) if t in _CLOTHES or t in _KINDS or (_colour(t) is None and names is not None and names(t))]
    for i, t in enumerate(toks):
        after = toks[i + 1] if i + 1 < len(toks) else ""
        if _in_english(after) == "bhk" or (t == "दो" and i and (_is_send(toks[i - 1]) or toks[i - 1] in ("कर", "whatsapp"))) or (t.isdigit() and names is not None and names(t, toks, i)):
            continue
        if (t.isdigit() or t in _NUMBERS) and (items or _colour(after) is not None or any(_colour(w) is not None for w in toks[i + 1:])):
            return True
        if (t in _ONE and any(i < j <= i + 3 for j in items)) or (t in _ONE_BEHIND and i - 1 in items):
            return True
        if (t.isdigit() or t in _NUMBERS or t in _ONE_BEHIND or t == "one") and after not in _TIMES and not (i and (toks[i - 1] in _POINTS or _colour(toks[i - 1]) is not None)) and _ORDERS & {*toks[:i], *toks[i + 1:]}:
            return True   # "send photos of the cake, I want one"
    return False


_TIMES = _words("baar bar sari saari sala बार సారి ಸಲ ಸಾರಿ more")
_POINTS = _words("the this that which any every each last first next new other ది వాలా वाला वाली वाले ye yeh wo woh ये यह वो वह ఈ ఆ ಈ ಆ")   # "this one", "मरून वाली एक": which, not how many
_ORDERS = _words(   # a word that orders. With a number beside it, or the number and an item
    "want need give order book parcel pack take buy kavali kaavali kavalandi ivvandi chahiye chahie chaiye beku bekku kodi "
    "కావాలి కావాలండి కావాలండీ కావాలని ఇవ్వండి ఇవ్వండీ ఇస్తారా చేయండి చేస్తాను చేయాలి తీసుకుంటాను పార్సెల్ ఆర్డర్ "
    "चाहिए चाहिये दीजिए दीजिये देना करना कीजिए दो लूंगा लूँगा लूंगी लूँगी पार्सल ऑर्डर पैक ಬೇಕು ಬೇಕಿತ್ತು ಕೊಡಿ ಮಾಡಿ ಮಾಡಬೇಕು ತಗೋತೀನಿ ಪಾರ್ಸೆಲ್ ಆರ್ಡರ್"
)
_AFTER_VERB = _words("andi andee ji jee ri hai please pls అండి అండీ ప్లీజ్ है हैं जी प्लीज कृपया ರೀ ಪ್ಲೀಸ್ థాంక్యూ")
_ASKING = _words("please pls kindly just can could will would you also and then")


def _order_ends(toks: list[str], i: int) -> bool:
    """Does an order end before word `i` of a turn without commas: "ఒక బిర్యానీ కావాలి | ఫోటోలు పంపండి", "I want one biryani | please send photos"?"""
    if toks[i] in _AFTER_VERB - _ASKING or toks[i] == "कर" or (toks[i] in _ORDERS and not toks[i].isascii()):   # ("పార్సెల్ | చేయండి": not over yet)
        return False
    end = next((t for t in reversed(toks[:i]) if t not in _AFTER_VERB), "")
    if end == "दो" and not (i > 1 and (toks[i - 2] == "कर" or _is_send(toks[i - 2]))):   # "दो ...": two
        return False
    if not end.isascii() or end in ("kavali", "kaavali", "kavalandi", "ivvandi", "chahiye", "chahie", "chaiye", "beku", "bekku", "kodi"):
        return end in _ORDERS or _is_send(end)
    if toks[i - 1] in _ASKING - {"please", "pls"}:
        return False
    return bool(_ORDERS & set(toks[:i]) or any(_is_send(t) for t in toks[:i])) and _is_send(next((t for t in toks[i:] if t not in _ASKING), ""))


_HAVE = re.compile(   # "do you have green", "గ్రీన్ ఉన్నాయా": asked without a question mark
    r"\b(?:do|did|dont) (?:you|u) (?:have|sell|get|keep)\b|\bhave (?:you|u) got\b|^(?:is|are) (?:there|the|any)\b|\b(?:unnaya|unnayaa|undaa?|hai kya|hain kya|ideya|idiya)$"
    r"|(?:ఉన్నాయా|ఉందా|ఉన్నాయాండి|ఉన్నాయాండీ|ఉంటాయా|దొరుకుతాయా)(?: అండి| అండీ)?$|(?:है|हैं|मिलेगी|मिलेगा) क्या(?: जी)?$|^क्या .*(?:है|हैं)$|(?:ಇದೆಯಾ|ಇದಿಯಾ|ಇದ್ಯಾ|ಇವೆಯಾ|ಸಿಗುತ್ತಾ)(?: ರೀ)?$"
)


def _asks_if_there(part: str, names: Names | None) -> bool:
    """Whether we have an item or a colour. Not whether we have photos, nor "whatever you have"."""
    line = _plain(part).strip(" ,.!?")
    toks = matcher.tokens(line)
    return _HAVE.search(line) is not None and not any(_is_photo(t) for t in toks) and any(t in _CLOTHES or t in _KINDS or _colour(t) is not None or (names is not None and names(t)) for t in toks)


def _only_talk(part: str, names: Names | None) -> bool:
    """Do these words ask for nothing but the photos: politeness, a yes, an item, who it is for? Any OTHER word is something else the caller said: no list of what that may be."""
    line = _NICELY.sub(r"\1", to_a_number(_GREETING.sub(" ", _POLITE_IF.sub(" ", _plain(part)))))
    toks = matcher.tokens(line)
    if _ASKS & set(toks) or something_else(line) or _so_many(part, names) or _asks_if_there(part, names) or (part.rstrip().endswith("?") and len(toks) > 1):
        return False
    return all(t not in _NO_TALK and (t in _POLITE or t in _YES_WORDS or t in _I_LOOK or t in _LITTLE or t in _GENERAL or t in _REACTIONS or _WANT.fullmatch(t) is not None or _clear([t], names)) for t in toks)


def _asks_else(part: str) -> bool:
    line = _plain(part)
    return something_else(line) or bool((_ASKS - {"what", "how", "which", "who"}) & set(matcher.tokens(line)))


_VERB_ENDS = re.compile(r"^(?:(?:दो|दें|दीजिए|दीजिये|दीजिएगा|देना|कर|do|dijiye|dena|चाहिए|ना|na|please|ప్లీజ్|అండి|అండీ|ರೀ)(?:\s+|$))+")   # of "भेज दो", behind the word of sending


_QUESTION = _words("what how when where which")   # begins a question of its own. Not "price", "address": "send a photo of the price list"
_UNFINISHED = _words("you u i we the a can could will would please")   # "when will you | send the photos" is one question


def _two_in_one(part: str, is_it: Callable[[str], bool], names: Names | None) -> str | None:
    """What stands beside the wish where the recogniser wrote no comma: "ఫోటోలు పంపండి లొకేషన్ పంపండి", "send photos where is your shop"."""
    words = part.split()
    toks = [matcher.tokens(_plain(w)) for w in words]
    for i in range(1, len(words)):
        left, right = " ".join(words[:i]), " ".join(words[i:])
        sent = any(_is_send(t) for t in toks[i - 1]) or _BY_WHATSAPP.search(_plain(left)) is not None
        if (sent or _QUESTION & set(toks[i])) and is_it(left) and not is_it(right) and not _only_talk(_VERB_ENDS.sub("", right).rstrip(" ?"), names) and (sent or _asks_else(right)):
            return _VERB_ENDS.sub("", right)
        if (sent or any(_is_send(t) for t in toks[i])) and is_it(right) and not is_it(left) and _asks_else(left) and not _UNFINISHED & set(toks[i - 1]):
            return left
        if is_it(right) and not is_it(left) and _so_many(left, names) and all(len(t) == 1 for t in toks) and _order_ends([t[0] for t in toks], i):
            return left
        if is_it(left) and not is_it(right) and re.match(r"(?:i|we)(?: (?:also|will|ll|would|d|like|to))* (?:want|need|take|order|buy)\b|give me\b", _plain(right)) and _so_many(right, names):   # "send photos I want one biryani"
            return right
    return None


def _of_the_wish(part: str, others: Sequence[str], names: Names | None) -> bool:
    """"Photos of chairs AND sofas", "kanchi AND dharmavaram saree photos": half of what the photos are of. Not "photos and the catalogue price"."""
    def item(line: str) -> bool:
        return any(t in _CLOTHES or t in _KINDS or t in _GENERAL or _colour(t) is not None or (names is not None and names(t)) for t in _tokens(line) if t not in _NO_TALK)

    toks = matcher.tokens(_plain(part))
    if _asks_else(part) or _so_many(part, names):
        return False
    return any(_is_photo(t) for t in toks) or (len(toks) <= 3 and not any(_is_send(t) for t in toks) and (item(part) or any(" of " in f" {_plain(o)} " or item(o) for o in others)))


def _pieces(text: str, is_it: Callable[[str], bool], names: Names | None) -> list[tuple[str, bool]]:
    """Everything the turn says besides its wish for photos, in the caller's words, and whether a question mark stands behind it."""
    kept: list[tuple[str, bool]] = []
    for found in honesty._CLAUSES.finditer(" ".join((text or "").split())):
        clause = found.group().strip()
        if not clause.strip(" .?!\u0964;,") or (_only_talk(clause, names) and not is_it(clause)) or honesty.is_identity_question(clause):   # ("is this a robot?" has its own answer)
            continue
        if not is_it(clause):
            kept.append((_YES.sub("", clause, count=1).lstrip(" ,.!") or clause, False))
            continue
        parts = [p.strip() for p in _AND.split(clause) if p.strip()]
        for n, part in enumerate(parts):
            if is_it(part):
                rest = _two_in_one(part, is_it, names)
            else:
                rest = None if _only_talk(part, names) or (len(parts) > 1 and _of_the_wish(part, parts[:n] + parts[n + 1:], names)) else part
            if rest:
                kept.append((rest.strip(" ,.?!"), clause.endswith("?") or bool(_ASKS & set(matcher.tokens(rest)))))
    return kept


def _left_over(text: str, is_it: Callable[[str], bool], names: Names | None) -> str | None:
    """These pieces as one line for the model."""
    out = " ".join(piece + "?" * asks for piece, asks in _pieces(text, is_it, names)).strip(" ,")
    return re.sub(r"^\W*(?:and|also|aur|mariyu|మరియు|और|ಮತ್ತು)\s+", "", out, flags=re.IGNORECASE) or None


def beside(text: str, names: Names | None = None, before: Sequence[str] = ()) -> str | None:
    """What else the turn says ("... and what is the price?", "..., send the location"), for the model to answer; None when it asks for photos only. Until 26 Dec 2026 two lists said what may stay over, and what they did not know was lost ("లొకేషన్ పంపండి")."""
    return _left_over(text, lambda part: wish(part, names, before) is not None, names)


_COMES = re.compile(r"(?:come|coming|visit|visiting|vasta|vastha|vastanu|vasthanu|vastamu|vastam|aaunga|aaungi|aunga|aungi|aayenge|bartini|bartivi|barteeni)|(?:వస్తా|వస్తున్నా|విజిట్)[\u0c00-\u0c7f]*|(?:आऊंगा|आऊंगी|आऊँगा|आऊँगी|आएंगे|आएँगे|आयेंगे|आना|विजिट)|(?:ಬರ್ತೀ|ಬರ್ತಿ|ಬರುತ್ತೇ|ವಿಸಿಟ್)[\u0c80-\u0cff]*")
_ABOUT_ELSE = _words(   # words around an order, a visit, a price that name no item
    "book make place want order ordering i ll we am come at am pm oclock monday tuesday wednesday thursday friday saturday sunday morning evening afternoon today tomorrow later cheyali cheyyali cheyandi karna karni hai madbeku madi there undi unda ideya "
    "బుక్ చేయాలి చెయ్యాలి చేయాలని చేస్తాను చేయండి ఇవ్వాలి ఉందా సోమవారం మంగళవారం బుధవారం గురువారం శుక్రవారం శనివారం ఆదివారం ఉదయం సాయంత్రం మధ్యాహ్నం రేపు ఈరోజు తర్వాత "
    "बुक करना करनी करवाना कर है सोमवार मंगलवार बुधवार गुरुवार शुक्रवार शनिवार रविवार सुबह शाम दोपहर कल आज बाद "
    "ಬುಕ್ ಮಾಡಬೇಕು ಮಾಡ್ಬೇಕು ಮಾಡಿ ಇದೆಯಾ ಸೋಮವಾರ ಮಂಗಳವಾರ ಬುಧವಾರ ಗುರುವಾರ ಶುಕ್ರವಾರ ಶನಿವಾರ ಭಾನುವಾರ ಬೆಳಿಗ್ಗೆ ಸಂಜೆ ನಾಳೆ ಇವತ್ತು ಆಮೇಲೆ"
)


def _no_item_in(piece: str, names: Names | None) -> bool:
    """Is this clearly about something else (a place, an order, a price, a visit), with no item in it, ours or one we do not know? One word that nobody knows ("the price of the paithani") and it is not clear."""
    toks = matcher.tokens(_plain(piece))
    other = [something_else(t) or t in _ASKS or _COMES.fullmatch(t) is not None for t in toks]
    return any(other) and all(o or t in _ABOUT_ELSE or (_only_talk(t, None) and t not in _CLOTHES and _colour(t) is None and not (names is not None and names(t))) for t, o in zip(toks, other, strict=True))


_AND_WORDS = _words("and also plus aur mariyu inka alage మరియు ఇంకా అలాగే और ಮತ್ತು ಹಾಗೆ")


def _of_something_else(text: str) -> bool:
    """"A photo of the price list", "price list ఫోటో", "ऑर्डर की फोटो": what the photo is OF is no item. Such a turn is never cut: without its own words it would be a wish for any photo."""
    for clause in re.split(r"[.?!,;\u0964\n]+", _plain(text)):
        toks = matcher.tokens(clause)
        for i, t in enumerate(toks):
            if not _is_photo(t):
                continue
            if toks[i + 1:i + 2] == ["of"] or toks[i + 1:i + 2] == ["for"]:
                behind = next((j for j in range(i + 2, len(toks)) if toks[j] in _AND_WORDS or toks[j] in _QUESTION or _is_send(toks[j])), len(toks))
                if something_else(" ".join(toks[i + 2:behind])):
                    return True
            near = toks[max(0, i - 2):i]
            if near and something_else(near[-1]):
                return True
            if len(near) == 2 and something_else(near[0]) and not (near[1] in _ASKS or near[1] in _AND_WORDS or near[1] in _ABOUT_ELSE or _is_send(near[1]) or _WANT.fullmatch(near[1]) or near[1] in _POLITE):
                return True
    return False


def _photos_only(text: str, names: Names | None, before: Sequence[str]) -> str:
    """The turn for `choose`, without its other request: "లొకేషన్" and "ऑर्डर" were read there as things the shop does not have, and no photo went."""
    out = " ".join((text or "").split())
    if _of_something_else(out):
        return out
    for piece, _ in _pieces(text, lambda part: wish(part, names, before) is not None, names):
        if _no_item_in(piece, names):
            out = out.replace(piece, " ", 1)
    return out


_YES = re.compile(r"^\W*(?:yes|yeah|yep|sure|ok|okay|haan|haa|ha|ji|avunu|avunandi|sare|howdu|haudu|sari|అవును\S*|అవునండ\S*|హా|హాఁ|సరే\S*|हाँ|हां|जी|ठीक|ಹೌದು|ಹೌದ್ರಿ|ಹೂಂ|ಸರಿ)(?![\w\u0900-\u0963\u0c00-\u0c7f\u0c80-\u0cff])", re.IGNORECASE)


def offered(ours_last: str) -> str | None:
    """Did our last turn ask whether to send photos on WhatsApp? "last": yes, and no other question stands behind it, whatever else does ("... shall I send photos? They come to this number.": a real call of 26 Dec 2026 lost the yes to that).
    "earlier": another question of ours follows, so a bare yes may be the answer to that one. None: not asked, or what follows offers to send something."""
    found: str | None = None
    for part in re.split(r"(?<=[.?!\u0964])\s+", (ours_last or "").strip()):
        if not part.rstrip().endswith("?"):
            continue
        toks = matcher.tokens(_plain(part))
        sends = any(_SEND.match(t) for t in toks)
        if any(_is_photo(t) for t in toks) and (sends or "whatsapp" in toks):
            found = "last"
        elif found is not None:
            found = None if sends or "whatsapp" in toks or _THING.search(_plain(part)) else "earlier"
    return found


def _without_how(line: str, names: Names | None) -> str:
    """Our line without what stands behind its offer and names no item ("they come to this number", "it is free"): `choose` read it as an item it does not know, and the yes became a to-do."""
    kept: list[str] = []
    for part in photo_claims.sentences(line):
        if not (names is not None and any(offered(k) for k in kept) and not any(names(t) for t in matcher.tokens(_plain(part)))):
            kept.append(part)
    return " ".join(kept)


def accepts(text: str, ours_last: str, names: Names | None = None) -> bool:
    """A clean yes to our own "shall I send photos on WhatsApp?": a plain one, "send", "yes, the maroon one"; with a question behind it only when it says "send", or for the price after a plain "yes" ("yes, and how much is it?"). Any other word in it (later, the address, "I will come", a "no") and it is none: the model answers.
    When we asked something else behind the offer, only a yes that says "send"."""
    how = offered(ours_last)
    if how is None:
        return False
    if how == "last" and triggers.bare_yes(text):
        return True
    plain = _NICELY.sub(r"\1", re.sub(r"\bof course\b", "yes", _plain(text)))
    if not plain or _NOT_THIS.search(plain) or a_paper(to_a_number(plain)) or _PLACE_SAID.search(plain) or _NEVER & set(matcher.tokens(plain)):
        return False
    says_yes = sends = asks = plainly = False
    for clause in re.split(r"[.?!,;\u0964\n]+|(?<!\S)(?:and|also|aur|mariyu|మరియు|और|ಮತ್ತು)(?!\S)", to_a_number(plain)):
        by = _BY_WHATSAPP.search(clause) is not None
        toks = matcher.tokens(_BY_WHATSAPP.sub(" whatsapp ", clause))
        if toks == ["please", "do"]:
            says_yes = True
        while toks and toks[0] in _YES_WORDS:
            says_yes, toks = True, toks[1:]
        plainly = plainly or triggers.bare_yes(clause)   # a "yes" that stands alone, not an "okay"
        send = by or any(_is_send(t) for t in toks)
        at = max((i for i, t in enumerate(toks) if _is_send(t)), default=-1)
        if at >= 0 and set(toks[at + 1:]) <= _ASKS_PRICE and _ASKS & set(toks[at + 1:]):
            toks = toks[: at + 1]
        if _ASKS & set(toks) and not send and says_yes:   # ("yes, and how much is it?": the model answers that. "Okay, what time do you open?" is no yes to our offer)
            asks = asks or not (plainly and set(toks) <= _ASKS_PRICE)
            continue
        if _counts_items(toks, names) or not _clear([t for t in toks if t not in _YES_WORDS and not (send and t in _I_LOOK)], names):
            return False
        sends = sends or send
    return sends or (says_yes and not asks and how == "last")


def _items_only(text: str, names: Names | None) -> str:
    """The words of a clear turn that say WHICH item: "yeah, sure, send the maroon one" is "maroon"."""
    toks = matcher.tokens(_plain(text))
    kept = [t for i, t in enumerate(toks) if t in _EVERY or t.isdigit() or _colour(t) is not None or t in _CLOTHES or (names is not None and (names(t) or names(t, toks, i)))]
    return " ".join(kept) or "photos"


def rest_of(text: str, names: Names | None = None, before: Sequence[str] = ()) -> str | None:
    """What the model still has to answer of a turn the photos were said to."""
    if wish(text, names, before) is not None:
        return beside(text, names, before)
    return _left_over(text, lambda part: any(_is_send(t) for t in matcher.tokens(_plain(part))) and not _asks_else(part), names)   # (a yes to our offer)


# ---- which photos ---------------------------------------------------------------------------------------------------------------------------------------------
_NUMBERS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "rendu": "2", "moodu": "3", "naalugu": "4", "రెండు": "2", "మూడు": "3", "నాలుగు": "4", "दो": "2", "तीन": "3", "चार": "4", "ಎರಡು": "2", "ಮೂರು": "3", "ನಾಲ್ಕು": "4"}
_SILK = frozenset("silk silks pattu paattu resham reshmi reshme పట్టు పట్టుచీర పట్టుచీరలు సిల్క్ रेशम रेशमी सिल्क ಸಿಲ್ಕ್ ರೇಷ್ಮೆ".split())
_SILK_FABRICS = frozenset({"kanchi_pattu", "dharmavaram_silk", "soft_silk", "cotton_silk", "banarasi", "mysore_silk", "uppada"})
# what a business sells in general, and who or what it is for: names no item, so it is looked for in the names but never missed there
_GENERAL = frozenset(
    "saree sarees sari saris cheera cheeralu chira chiralu sadi sadiya sadiyan seere seeregalu flat flats apartment apartments house houses villa villas plot plots property properties site sites room rooms home homes menu dish dishes food foods "
    "item items product products goods thing things stock varieties variety look looks hairstyle hairstyles style styles haircut cake cakes tile tiles jewellery jewelry dress dresses cloth clothes fabric material materials furniture "
    "wedding weddings marriage marriages function functions occasion party festival daughter daughters son sons wife mother sister sisters family pelli shaadi shadi maduve gift price prices budget rate range "
    "shop store work works few many different kinds kind types type best better nice beautiful interested buy purchase phone number mobile call calling first before then ok actually really there here what which how when where who whose about them it its they "
    "manchi kotha kottha naya nayi naye accha achha acche achhe acchi hosa olleya మంచి కొత్త మంచివి కొత్తవి नई नए नया नये अच्छा अच्छे अच्छी बढ़िया बढिया ಹೊಸ ಒಳ್ಳೆಯ ಒಳ್ಳೆ "
    "with your yours our ours us be was were been being will so but if because think know tell let lets us all every each other others side home konni konchem kuch thoda swalpa kelavu avi aa ee ఆ ఈ అవి మీ కొన్ని కొంచెం కొన్ని చీర చీరలు చీరల చీరలో పెళ్లి పెళ్ళి "
    "ఫ్లాట్ మెనూ రకాలు कुछ थोड़े थोडे साडी साडियां साडियाँ साडियों शादी मेन्यू मेनू वाली वाले वाला ये वो उस उसकी इस इसकी ಸೀರೆ ಸೀರೆಗಳು ಸೀರೆಗಳ ಕೆಲವು ಸ್ವಲ್ಪ ಮದುವೆ ಆ ಈ ಅದರ ಇದರ ಮೆನು".split()
)
# little words of a sentence around "photos" ("do you have any samples with you", "I am looking"): they name nothing either. Without them "మీతో ఏమైనా శాంపిల్స్" was read as the name of a thing the shop does not have, and a
# caller who asked for green sarees got a to-do instead of the photos (26 Dec 2026)
_LITTLE = frozenset(
    "having got am looking searching checking interested something anything again could would should still even much many more colour colours color colors "
    "kooda meetho mitho meeto daggara dagara emaina emayna edaina evaina unte untey unnaya unnayi unnai undha unda undi okasari oka okati gurinchi kosam ade adhe ave avi adi idi ivi anni ante aithe ayithe chustunna chustunnanu chusthunnanu choostunnanu ippudu "
    "aapke apke paas pass koi kuchh toh agar main mein mera mere meri hum dekh liye ek baar abhi iske uske inke unke wo woh ye yeh yahi wahi sab zara jara "
    "nimma nim hatra hattira enadru enadaru yavudadru idre iddare ideya idya ide ive naanu nanu nodta ondu sari bagge avu adu idu ella "
    "మీతో దగ్గర దగ్గరా వద్ద ఏమైనా ఏమన్నా ఏదైనా ఏవైనా ఎమైనా ఏదున్నా ఏవున్నా ఏమున్నా ఏదుంటే ఏవుంటే ఏమి ఏంటి ఉంటే ఉన్నాయా ఉన్నాయి ఉన్నవి ఉన్న ఉందా ఉంది ఒకసారి ఒక ఒకటి నా నాది నేను మా మేము అక్కడ అక్కడికి ఇక్కడ వచ్చి అయితే అంటే అయినా కాబట్టి కూడా తర్వాత ముందు ఇప్పుడు ఇంకా "
    "కలర్ కలర్స్ కలర్లో కలర్లు రంగు రంగులు రంగుల సారీ సారీస్ సారీలు సారీలో సారీల శారీ శారీస్ శారీలు శారీలో శారీల అదే అవే అది ఇది ఇవి ఇవే ఇదే అవన్నీ ఇవన్నీ అన్ని అన్నీ వాటి వాటివి దాని దానివి దీని గురించి కోసం ఓకే హా ఫోన్ కాల్ నంబర్ నెంబర్ "
    "आपके आपकी आपका पास कुछ कोई है हैं हो हों तो अगर मैं मेरे मेरी मेरा हम हमारे देख देखने देखते लिए एक बार अभी उसके इसके उनके इनके यही वही सब सभी जरा कलर कलर्स रंग रंगों साडीज भी में से पर हूं हूँ रहे "
    "ಕೂಡ ಕೂಡಾ ಸಹ ಸಾರಿಗಳು ಸಾರಿಗಳ ಸಾರಿಗಳನ್ನು ನಿಮ್ಮ ನಿಮ್ಮಲ್ಲಿ ಹತ್ರ ಹತ್ತಿರ ಏನಾದರೂ ಏನಾದ್ರೂ ಯಾವುದಾದರೂ ಯಾವುದಾದ್ರೂ ಇದ್ದರೆ ಇದ್ರೆ ಇದೆಯಾ ಇದ್ಯಾ ಇದೆ ಇವೆ ನಾನು ನನ್ನ ನಮ್ಮ ನಮಗೆ ನೋಡ್ತಾ ನೋಡುತ್ತಾ ಇದ್ದೀನಿ ಇದೀನಿ ಒಂದು ಒಂದ್ಸಲ ಬಗ್ಗೆ ಅವು ಅದು ಇದು ಅದೇ ಇದೇ ಎಲ್ಲಾ ಎಲ್ಲ ಕಲರ್ ಕಲರ್ಸ್ ಬಣ್ಣದ ಸ್ಯಾರಿ ಸ್ಯಾರೀಸ್ ಸೀರೆಯ ಸೀರೆಗಳನ್ನು".split()
)
_VERB = re.compile(r"[\u0c00-\u0c7f]+(?:తున్నాను|తున్నాం|తున్నాము|న్నాను|తాను|గలరా|తారా|మంటారా|ాలండి|ండి|ండీ)|[\u0c80-\u0cff]+(?:ತಿದ್ದೀನಿ|ತಿದ್ದೇನೆ|ತ್ತೇನೆ|ತೀನಿ|ತೀರಾ)")
_DESIGN = re.compile(r"design|model|డిజైన్|మోడల్|डिजाइन|डिज़ाइन|मॉडल|ಡಿಸೈನ್|ಮಾಡೆಲ್")
_NEAR = 3   # a word this close before "photos" (or behind "photos of") names what is meant; further away it may be anything
_SCRIPTS = ("TELUGU", "DEVANAGARI", "KANNADA")
_SOUNDS = {
    "KA": "k", "KHA": "k", "GA": "g", "GHA": "g", "CA": "c", "CHA": "c", "JA": "c", "JHA": "c", "TTA": "t", "TTHA": "t", "DDA": "d", "DDHA": "d", "NNA": "n", "TA": "t", "THA": "t", "DA": "d", "DHA": "d", "NA": "n", "NGA": "n", "NYA": "n",
    "PA": "p", "PHA": "p", "BA": "b", "BHA": "b", "MA": "n", "YA": "", "RA": "r", "RRA": "r", "LA": "l", "LLA": "l", "VA": "v", "SHA": "s", "SSA": "s", "SA": "s", "HA": "",
}


@lru_cache(maxsize=8192)
def sounds(word: str) -> str:
    """The consonants of a word, the same for "కంజీవరం", "कांजीवरम", "Kanjivaram" and "kanjeevaram" ("@" for a vowel at its start). Rough on purpose: only words of three or more of them are compared."""
    out, first = "", True
    if word.isascii():
        low = word.lower()
        for a, b in (("chh", "\t"), ("ch", "\t"), ("jh", "j"), ("sh", "s"), ("th", "t"), ("dh", "d"), ("kh", "k"), ("gh", "g"), ("bh", "b"), ("ph", "p"), ("x", "ks")):
            low = low.replace(a, b)
        low = re.sub(r"c(?![eiy])", "k", low).replace("\t", "c")   # "cotton", "maroon silk"; "ch" and "ce" stay
        for ch in low:
            if ch in "aeiou":
                out += "@" if first else ""
            elif ch not in "hy":
                out += {"f": "p", "w": "v", "z": "c", "j": "c", "q": "k", "m": "n"}.get(ch, ch)
            first = False
    else:
        for ch in word:
            name = unicodedata.name(ch, "")
            if not name.startswith(_SCRIPTS):
                return ""
            kind = name.split(" ", 1)[1]
            if kind.startswith("LETTER "):
                sound = _SOUNDS.get(kind[7:])
                out += sound if sound is not None else ("@" if first else "")
            elif kind == "SIGN ANUSVARA":
                out += "n"
            first = False
    return re.sub(r"(.)\1+", r"\1", out)


# words too short to be compared by their sounds, or that sound alike ("flat" and "plot")
_SHORT = {
    "flat": "ఫ్లాట్ फ्लैट फ्लेट ಫ್ಲಾಟ್ ಫ್ಲ್ಯಾಟ್", "plot": "ప్లాట్ प्लॉट प्लाट ಪ್ಲಾಟ್", "villa": "విల్లా విల్ల విల్లాస్ विला विल्ला ವಿಲ್ಲಾ ವಿಲ್ಲ", "sofa": "సోఫా సోఫ సోఫాస్ सोफा सोफे ಸೋಫಾ ಸೋಫ", "bed": "బెడ్ बेड ಬೆಡ್", "cake": "కేక్ केक ಕೇಕ್", "dosa": "దోశ దోస दोसा डोसा ದೋಸೆ",
    "idli": "ఇడ్లీ ఇడ్లి इडली ಇಡ್ಲಿ", "bhk": "బిహెచ్కే బీహెచ్కే బిహెచ్కె బీహెచ్కె बीएचके बीएच्के ಬಿಎಚ್ಕೆ ಬಿಹೆಚ್ಕೆ",
}
_SHORT_WORDS = {matcher._prep(w): name for name, spelled in _SHORT.items() for w in spelled.split()}
_ENDINGS = ("లు", "ల", "లో", "స్", "ని", "కి", "ों", "ಗಳು", "ಗಳ", "ಸ್", "")


def _in_english(word: str) -> str:
    return next((_SHORT_WORDS[stem] for end in _ENDINGS if word.endswith(end) and (stem := word[: len(word) - len(end)]) in _SHORT_WORDS), word)


@lru_cache(maxsize=8192)
def _same(said: str, name: str) -> bool:
    """Is the caller's word this word of an item's name, in whatever letters, with a plural or a case ending?"""
    said, name = _in_english(said), _in_english(name)
    if said == name or (said.isascii() and name.isascii() and said.rstrip("s") == name.rstrip("s") and len(name) > 3):
        return True
    if any(ch.isdigit() for ch in said + name):
        return False
    a, b = sounds(said), sounds(name)
    if len(b) < (4 if said.isascii() and name.isascii() else 3) or len(a) < 3:
        return False
    return a == b or (not said.isascii() and len(b) >= 4 and a.startswith(b))


# colours as callers say them: the English words in their own letters, beside the list of the WhatsApp reply (matcher), which stays as it is
_SAID_COLOURS = {
    "purple": "పర్పుల్ పర్పల్ पर्पल ಪರ್ಪಲ್", "orange": "ఆరెంజ్ ఆరంజ్ ಆರೆಂಜ್", "gold": "గోల్డ్ గోల్డెన్ गोल्ड गोल्डन ಗೋಲ್ಡ್ ಗೋಲ್ಡನ್", "silver": "సిల్వర్ सिल्वर ಸಿಲ್ವರ್", "brown": "బ్రౌన్ ब्राउन ಬ್ರೌನ್", "grey": "గ్రే ಗ್ರೇ",
    "white": "वाइट", "yellow": "యెల్లో यलो ಎಲ್ಲೋ", "red": "रेड ರೆಡ್", "maroon": "మరూన్ मरून", "cream": "క్రీమ్ क्रीम ಕ್ರೀಮ್", "teal": "టీల్ टील ಟೀಲ್", "navy": "నేవీ नेवी ನೇವಿ", "olive": "ఆలివ్ ऑलिव ಆಲಿವ್", "peach": "పీచ్ पीच ಪೀಚ್",
    "magenta": "మెజెంటా मैजेंटा ಮೆಜೆಂಟಾ", "violet": "వయొలెట్ వైలెట్ वायलेट ವೈಲೆಟ್",
}
_SAID = {matcher._prep(word): colour for colour, words in _SAID_COLOURS.items() for word in words.split()}


def _colour_word(token: str) -> str | None:
    return matcher.colour_of(token) or _SAID.get(token)


@lru_cache(maxsize=8192)
def _colour(token: str) -> str | None:
    """The colour a word names, also with a Telugu case ending on it."""
    got = _colour_word(token)
    if got is None and not token.isascii():
        got = next((c for end in ("లో", "వి", "ది", "ని", "కి") if token.endswith(end) and (c := _colour_word(token[: -len(end)])) is not None), None)
    return got


# a part of a thing: the colour beside it is not the colour of the thing ("teal green saree with purple border")
_PARTS = {
    "border": "border borders anchu anchulu kinari అంచు అంచుతో బార్డర్ బార్డర్తో బోర్డర్ बॉर्डर बार्डर बोर्डर किनारी ಬಾರ್ಡರ್ ಅಂಚು", "pallu": "pallu pallav పల్లు पल्लू ಪಲ್ಲು ಸೆರಗು", "zari": "zari jari జరీ जरी ಜರಿ",
    "motif": "motif motifs", "blouse": "blouse blouses బ్లౌజ్ ब्लाउज ಬ್ಲೌಸ್", "cushion": "cushion cushions", "handle": "handle handles", "piping": "piping",
}
_PART = {matcher._prep(w): part for part, words in _PARTS.items() for w in words.split()}
_WITH = _words("with having తో విత్ साथ ಜೊತೆ")
_JOINS = _words("and n మరియు और ಮತ್ತು aur mariyu")
_FILLER = _WITH | _JOINS | frozenset("a an the of in on for to by from or its our new".split())   # in an item's name: they name no item
_BUT = re.compile(r"\s(?:but|lekin|magar|kani|kaani|కానీ|కాని|लेकिन|मगर|ಆದರೆ|ಆದ್ರೆ)\s")
# one of several, but which? never guessed
_WHICH = _words(
    "other others another different second third next last former latter instead or inko inkoti vere rendodi modatidi dusra dusri dusre doosra doosri pehla pehli bere first "
    "ఇంకో ఇంకోటి ఇంకొకటి వేరే వేరేది ఇతర రెండోది రెండవది రెండో రెండవ మొదటిది మొదటి మూడోది చివరిది లేదా दूसरा दूसरी दूसरे पहला पहली पहले तीसरा तीसरी अलग आखिरी या ಬೇರೆ ಎರಡನೇದು ಎರಡನೇ ಎರಡನೆಯ ಮೊದಲನೇದು ಮೊದಲನೇ ಇನ್ನೊಂದು ಅಥವಾ"
)
# "red వద్దు": the refused thing stands before; "not red": behind
_REFUSED_BEFORE = _words("vaddu vadu voddu kadu kaadu kadhu ledu levu alla beda bedi illa nahi nahin nai nako వద్దు వద్దండి ఒద్దు వద్దులే కాదు కాదండి లేదు లేవు नहीं नही नको ಬೇಡ ಬೇಡಿ ಬೇಡಪ್ಪ ಅಲ್ಲ ಇಲ್ಲ")
_REFUSED_BEHIND = _words("not dont never without except excluding minus nor neither avoid than besides apart mat मत")
# in a sentence of ours: the thing is not there
_GONE = _REFUSED_BEFORE | _REFUSED_BEHIND | frozenset("no sold over finished unavailable out అయిపోయింది అయిపోయాయి అయిపోయినాయి खत्म खतम ಖಾಲಿ ಮುಗಿದಿದೆ ಮುಗಿದಿವೆ".split())
_PLACES = frozenset("shop store office showroom clinic hotel".split())   # "photos of your shop" are not the items
_CLOTHES = _words("saree sarees sari saris cheera cheeralu lehenga lehengas kurti kurtis kurta dress dresses gown sherwani dhoti blouse blouses dupatta చీర చీరలు సారీ సారీస్ లెహంగా साड़ी साड़ियां लहंगा ಸೀರೆ ಸೀರೆಗಳು ಲೆಹೆಂಗಾ")
_KINDS = frozenset("flat apartment house villa plot room cake tile jewellery jewelry dress haircut hairstyle".split())   # not there under this word: the shop looks
# words around an item that name nothing, in the caller's sentences and in ours
_AROUND = _words(
    "at up off is was very really so nice lovely beautiful good fresh popular available ready today now here there yes sure okay ok ma no said say tell told time open opens opened close closes closed till until from am pm nine ten eight seven clock day days week monday tuesday wednesday thursday friday saturday sunday "
    "rupees rupee rs thousand hundred each only starting starts comes come coming got just new arrived latest what whats which who how much many when where why do does did done shall will would can could may i we you they he she him her has have had get give take keep put see look show "
    "welcome thank thanks please hello hi if then than that this these those them it its both all any some few every about around next visit today tomorrow order book price prices cost costs one ones "
    "చాలా బాగా బాగుంది బాగుంటుంది బాగున్నాయి మంచిది ఈరోజు రేపు ధర రూపాయలు వేలు వేల వందలు వంద అవును అవునండి అవునండీ హా సరే మరి చెప్పండి ఏం ఏమీ కావాలి కావాలా పంపమంటారా పెట్టమంటారా పంపనా పంపాలా ఫొటోస్ "
    "बहुत अच्छा अच्छी आज कल अभी रुपये रुपए हजार सौ हाँ हां बताइए क्या दूँ दूं करूँ करूं भेजूँ भेजूं वाला वाली वाले उपलब्ध मिलेगा मिलेगी कौन सी सा "
    "ತುಂಬಾ ಚೆನ್ನಾಗಿದೆ ಇವತ್ತು ನಾಳೆ ರೂಪಾಯಿ ಸಾವಿರ ನೂರು ಹೌದು ಸರಿ ಹೇಳಿ ಏನು ಕಳಿಸಲಾ ಕಳುಹಿಸಲಾ ಬಗ್ಗೆ ಯಾವ ನಲ್ಲಿ ಗೆ "
    "కి కు లో తో ని ను నుండి ద్వారా లేక ko ka ki ke ho hoon hun na ne lo ni ku ge alli के की का को ने ने तक ಗೆ ಕ್ಕೆ ಅನ್ನು ದ haan ha haa avunu avunandi sare andi chala bagundi hai hain wala wali wale waali waala raha rahi howdu kya kitna bahut accha today photo "
    "better బెటర్ बेटर ಬೆಟರ್ పూర్తి పూర్తిగా ಪೂರ್ತಿ ಪೂರ್ತಿಯಾಗಿ మొత్తం మొత్తంగా కొనాలి కొనాలని కార్డు కార్డ్ ఇప్పుడే लूंगा लूंगी लूँगा लूँगी लेंगे"   # everyday words that only sound like an item (butter, curd, long)
)
# in front of an item these tell WHICH one ("wedding cake", "special biryani"); alone they name nothing. With clothes they only say what for
_SORTS = _words("special wedding weddings marriage party festival function family shaadi shadi pelli maduve స్పెషల్ పెళ్లి పెళ్ళి పార్టీ स्पेशल शादी पार्टी ಸ್ಪೆಷಲ್ ಮದುವೆ ಪಾರ್ಟಿ")
_OF = _words("ka ki ke का की के")
# what a detail is counted in: a line with only these beside a number names no item ("22 carat", "1 kg", "in 4 days")
_UNITS = _words("carat carats karat ct kg kgs kilo kilos gram grams gm gms litre litres liter ml km kms cm mm inch inches feet foot ft sq yards yard acre acres size sizes gb tb ram year years month months hour hours minute minutes percent emi model క్యారెట్ కిలో గ్రాము గ్రాములు కిలోమీటర్లు సైజ్ కేజీ कैरेट किलो ग्राम साइज ಕ್ಯಾರೆಟ್ ಕಿಲೋ ಗ್ರಾಂ ಸೈಜ್")
_BY_WEIGHT = _words("kg kgs kilo kilos gram grams gm gms litre litres liter ml కిలో గ్రాము గ్రాములు కేజీ किलो ग्राम ಕಿಲೋ ಗ್ರಾಂ")   # "1 kg mysore pak" is an order also where the name says so
_EVERY = _words("all any anything every everything whichever anni anne edaina evaina sab sabhi koi ella yavudadru అన్ని అన్నీ ఏదైనా ఏవైనా सब सभी कोई ಎಲ್ಲಾ ಎಲ್ಲ ಯಾವುದಾದರೂ colours colors కలర్స్ రంగులు कलर्स रंगों ಕಲರ್ಸ್")   # "in all colours": the colour said before no longer holds
_PREDICATE = re.compile(r"[\u0c00-\u0c7f]+(?:ున్నాయి|ుంటాయి|ుంటుంది|ింది|ాయి|ుంది)|[\u0c80-\u0cff]+(?:ುತ್ತೆ|ುತ್ತದೆ|ತ್ತೆ)")
_LIST_PRICE = 100   # a bare number from here on, in a sentence of ours, is a price


@lru_cache(maxsize=8192)
def _no_item(tok: str) -> bool:
    """A word that is never looked for in the names of the items. By its sound "ఫోటోలు" (photos) would be a "patola"."""
    return tok in matcher.ALLOWED or tok in _FILLER or tok in _LITTLE or tok in _AROUND or tok in _GONE or tok in _WHICH or _is_photo(tok) or _WHATSAPP.fullmatch(tok) is not None or _SEND.fullmatch(tok) is not None or _WANT.fullmatch(tok) is not None


@lru_cache(maxsize=8192)
def _names_nothing(tok: str) -> bool:
    return (
        tok in matcher.ALLOWED or tok in _GENERAL or tok in _LITTLE or tok in _AROUND or tok in _FILLER or tok in _NEVER or tok in _ASKS or tok in matcher._STOP or tok in _GONE or tok in _WHICH or tok in _SORTS or _is_photo(tok) or _WHATSAPP.fullmatch(tok) is not None
        or _SEND.fullmatch(tok) is not None or _WANT.fullmatch(tok) is not None or _VERB.fullmatch(tok) is not None or _PREDICATE.fullmatch(tok) is not None or matcher._ALLOWED_STEMS.fullmatch(tok) is not None or matcher._is_gendered_title(tok) or _DESIGN.match(tok) is not None
        or (len(tok) < 2 and not tok.isdigit())
    )


@dataclass(frozen=True)
class Choice:
    photo_ids: tuple[str, ...] = ()
    asked: str = ""   # the item and the colour in the caller's words, short and without numbers of a phone: for the to-do. "" when they named nothing


@dataclass(frozen=True)
class _Item:
    photo: str
    words: frozenset[str]            # what it is found by, besides its colours
    first: frozenset[str]            # its main colour ("teal green" is one colour of two words)
    body: frozenset[str]             # the colours of the thing itself ("maroon and purple")
    of_part: frozenset[str]          # those of a border, a motif, a pattern
    parts: frozenset[str]            # "border", "zari"
    colours: frozenset[str]          # every colour
    silk: bool
    worn: bool                       # a saree, a cloth
    joined: bool                     # "red and gold" is in its name
    full: tuple[str, ...]            # the words that must all be said for "named in full"; () when a colour is all there is


def _runs(toks: list[str]) -> list[tuple[int, int, frozenset[str]]]:
    """The colour words that stand together: (start, end, colours). "Rose gold" and "white gold" are colours of their own, not gold."""
    runs: list[tuple[int, int, list[str]]] = []
    for i, tok in enumerate(toks):
        if (colour := _colour(tok)) is not None:
            if runs and runs[-1][1] == i:
                runs[-1] = (runs[-1][0], i + 1, [*runs[-1][2], colour])
            else:
                runs.append((i, i + 1, [colour]))
    return [(a, b, frozenset({f"{c[-2]} gold"}) if len(c) > 1 and c[-1] == "gold" and c[-2] in ("rose", "white") else frozenset(c)) for a, b, c in runs]


def _part_at(toks: list[str], start: int, end: int) -> str | None:
    """The part a colour belongs to: "purple border", "border in red". Only gold and silver belong to zari: "maroon zari" is a maroon saree."""
    behind = _PART.get(toks[end]) if end < len(toks) else None
    if behind is None and start > 0:
        back = start - 2 if start > 1 and toks[start - 1] in ("in", "is") else start - 1
        behind = _PART.get(toks[back]) if back == start - 2 else None
    if behind == "zari" and not {_colour(t) for t in toks[start:end]} & {"gold", "silver"}:
        return None
    return behind


def _item(photo: str, name: str, fabric: str, saved: list[str]) -> _Item:
    toks = _tokens(name)
    runs = _runs(toks)
    cut = next((i for i, t in enumerate(toks) if t in _WITH and i > 0), len(toks))
    own = [r for r in runs if r[0] < cut and _part_at(toks, r[0], r[1]) is None]
    of_part = frozenset(c for r in runs if r not in own for c in r[2])
    kept = [c for c in dict.fromkeys(saved) if c not in of_part]
    first = own[0][2] if own else frozenset(kept[:1])
    beside = [r[2] for a, r in zip(own, own[1:], strict=False) if r[0] - a[1] == 1 and toks[a[1]] in _JOINS]
    words = {t for t in toks if _colour(t) is None and t not in _FILLER and t not in _PART} | {t for t in fabric.split("_") if t and t != "other"}
    full = tuple(dict.fromkeys(t for t in toks if t not in _FILLER and t not in matcher.ALLOWED and (t not in _GENERAL or t in _KINDS or t in ("party", "wedding"))))
    if all(_colour(t) is not None or t in _PART or _DESIGN.match(t) for t in full):
        full = ()
    return _Item(photo, frozenset(words), first, first.union(*beside), of_part, frozenset(_PART[t] for t in toks if t in _PART), of_part.union(first, saved, *(r[2] for r in runs)), fabric in _SILK_FABRICS or bool(words & _SILK), fabric not in ("", "other") or bool(words & (_SILK | _CLOTHES)), any(t in _JOINS for t in toks), full)


_GLUED = re.compile(r"\b(\d)(bhk)\b")


# "Really?", "okay": a whole line of these says nothing about what is wanted. Between the wish and the "yes" one of them made the wish unclear, twice in the owner's call of 26 Dec 2026. Only as a whole line: inside one
# they stand beside refusals ("వద్దు అని చెప్పాను కదా గ్రీన్"), sides ("right side") and things that sound alike (కదా, a kada)
_REACTIONS = frozenset(
    "really ok okay oh hmm alright yes yeah super wow great perfect nice avuna avunaa avunu sare andi "
    "అవునా అవును అవునండి అవునండీ ఓకే ఓకేనా సరే సరేనా అలాగా ఓహో నిజమా నిజంగా నిజంగానా సూపర్ అండి అండీ ఆ హా "
    "अच्छा अच्छी सच में ओके ठीक है हां हाँ जी सुपर ಹೌದಾ ಹೌದು ಓಕೆ ನಿಜವಾ ಸರಿ ಸೂಪರ್ ರೀ".split()
)

def _tokens(text: str) -> list[str]:
    return matcher.tokens(_GLUED.sub(r"\1 \2", _plain(text)))


@dataclass
class _Heard:
    """What one line names. `doubt`: it names something, but not clearly, or something no item has."""

    known: dict[str, frozenset[int]] = field(default_factory=dict)
    colours: list[str] = field(default_factory=list)
    joined: bool = False                                                   # "red and green": both kinds
    of_part: list[tuple[str, str]] = field(default_factory=list)           # ("purple", "border")
    parts: list[str] = field(default_factory=list)
    refused: list[tuple[frozenset[int], frozenset[str]]] = field(default_factory=list)   # what was refused: the items with all of its words, and its colours
    no: bool = False                                                       # something was refused, or a plain "no"
    doubt: bool = False
    odd: bool = False                                                      # one of its words is a thing that no item has
    every: bool = False                                                    # "all", "any", "in other colours"
    stray: bool = False                                                    # a word nobody knows, away from everything else
    limit: int = MAX_PHOTOS
    asked: list[str] = field(default_factory=list)

    def names(self) -> bool:
        return bool(self.known or self.colours or self.of_part or self.parts)

    def thing(self) -> bool:
        """Does it say WHAT is meant? Only a colour, a part, a number or a measure says nothing about that."""
        return any(not w.isdigit() and w not in _UNITS for w in self.known)


class _Shop:
    """The items of one business, each with the words it is found by. Made once per call."""

    def __init__(self, items: list[dict[str, Any]]) -> None:
        self.items: list[_Item] = []
        for item in items:
            photo = item.get("photo_id")
            if isinstance(photo, str):
                saved = [c for x in item.get("colours") or [] for t in matcher.tokens(str(x)) if (c := _colour(t)) is not None]
                self.items.append(_item(photo, str(item.get("name") or ""), str(item.get("fabric") or ""), saved))
        self._named = [_tokens(str(item.get("name") or "")) for item in items if isinstance(item.get("photo_id"), str)]
        self._with: dict[str, set[int]] = {}   # word of a name -> items
        for i, it in enumerate(self.items):
            for word in it.words:
                self._with.setdefault(word, set()).add(i)
        self._hits: dict[str, frozenset[int]] = {}

    def hits(self, word: str) -> frozenset[int]:
        if word not in self._hits:
            if _no_item(word):
                self._hits[word] = frozenset()
            elif word in _SILK:
                self._hits[word] = frozenset(i for i, item in enumerate(self.items) if item.silk)
            else:
                self._hits[word] = frozenset(i for name, having in self._with.items() if _same(word, name) for i in having)
        return self._hits[word]

    def names_item(self, tok: str, said: Sequence[str] = (), at: int = -1) -> bool:
        """Is this word one of an item here (its name, its kind, its colour), and not a word for anything ("new", "with", a number)? `said`, `at`: the words it stands among and its place, for a figure or its unit in a name."""
        if at >= 0 and (tok.isdigit() or tok in _UNITS):
            return tok not in _BY_WEIGHT and any(self._in_name(name, said, at) for name in self._named)
        if tok in _NUMBERS or tok.isdigit() or tok in _UNITS:
            return False
        kind = _in_english(tok)
        if (colour := _colour(tok)) is not None:
            return any(colour in item.colours for item in self.items)
        return (tok in _CLOTHES or kind.rstrip("s") in _KINDS or not _names_nothing(tok)) and bool(self.hits(tok))

    @staticmethod
    def _in_name(name: list[str], said: Sequence[str], at: int) -> bool:
        """"15" of "iPhone 15", "22" and "carat" of "Gold chain 22 carat": after the same word as in the name, or before its unit, and another word of that name is said too."""
        if not any(not t.isdigit() and t not in _UNITS and t not in _FILLER and any(_same(t, n) for n in name) for t in said):
            return False
        for i, n in enumerate(name):
            if n != said[at]:
                continue
            before = i > 0 and at > 0 and _same(said[at - 1], name[i - 1])
            behind = i + 1 < len(name) and at + 1 < len(said) and _same(said[at + 1], name[i + 1])
            if (before and not (behind and name[i + 1] in _BY_WEIGHT)) or (behind and name[i + 1] in _UNITS and name[i + 1] not in _BY_WEIGHT):   # ("send 6 cupcakes" is an order, also of a "box of 6 cupcakes")
                return True
        return False

    # ---- reading a line ----
    def _take(self, toks: list[str], out: _Heard, *, ours: bool, whole: bool) -> None:
        """The words of one positive piece of a sentence. `whole`: it stands in the line that asks, so an unknown word is something they want."""
        photo_at = [i for i, t in enumerate(toks) if _is_photo(t)]
        runs = _runs(toks)
        in_run = {i for a, b, _ in runs for i in range(a, b)}
        unknown: list[str] = []
        said = bool(runs)
        found: list[tuple[int, str]] = []
        for n, (a, b, colours) in enumerate(runs):
            after = runs[n + 1] if n + 1 < len(runs) else None
            part = _part_at(toks, a, b)
            if part is None and after is not None and after[0] - b == 1 and toks[b] in _JOINS:
                part = _part_at(toks, after[0], after[1])   # "red and gold border"
                out.joined = out.joined or part is None
            for colour in dict.fromkeys(c for t in toks[a:b] if (c := _colour(t)) in colours) or colours:
                if part is not None:
                    out.of_part.append((colour, part))
                elif colour not in out.colours:
                    out.colours.append(colour)
                found.append((a, colour))
        for i, tok in enumerate(toks):
            if i in in_run:
                continue
            word = _NUMBERS.get(tok, tok)
            before = toks[i - 1] if i else ""
            follows = toks[i + 1] if i + 1 < len(toks) else ""
            if word.isdigit():
                after_item = before != "" and not _names_nothing(before) and _colour(before) is None
                amount = len(word) == 1 and 1 <= int(word) <= MAX_PHOTOS and not after_item
                if amount and (i + 1 in photo_at or (i > 0 and i + 1 == len(toks) and _SEND.fullmatch(before) and not self.hits(word))):   # "send two photos", "yes, send two"
                    out.limit = int(word)
                    continue
                if tok == "one" and follows != "bhk":   # "the red one"
                    continue
                if amount and (i + 1 in in_run or (follows in matcher.ALLOWED and not self.hits(follows))) and not self.hits(word):   # "two green sarees"
                    out.limit = int(word)
                    continue
            if tok in _PART:
                out.parts.append(_PART[tok])
                found.append((i, tok))
                said = True
                continue
            hits = self.hits(word)
            if hits:
                out.known[word] = hits
                found.append((i, word))
                said = True
            elif word.isdigit():
                if len(word) < 5 and not (ours and int(word) >= _LIST_PRICE) and not (ours and follows in ("rupees", "am", "pm", "to")):
                    unknown.append(word)
                    found.append((i, word))
            elif not _names_nothing(tok) or tok in _PLACES or tok.rstrip("s") in _KINDS or _in_english(tok) in _KINDS:
                unknown.append(word)
                found.append((i, word))
        for i, tok in enumerate(toks[:-1]):
            behind = next((t for t in toks[i + 1:] if t not in _OF), "")
            if tok in _SORTS and not self.hits(tok) and any(not self.items[r].worn for r in self.hits(behind)):   # "wedding cake", and no item says so
                unknown.append(tok)
                found.append((i, tok))
        out.every = out.every or bool(_EVERY & set(toks))
        if ours and not said:
            unknown = [w for w in unknown if not w.isdigit()]   # "open till 9"
        if unknown:
            out.odd = out.odd or any(not w.isdigit() for w in unknown)
            if said or (whole and photo_at):
                out.doubt = True
            else:
                out.stray = True
                found = [f for f in found if f[1] not in unknown]
        out.asked += [w for _, w in sorted(found, key=lambda f: f[0])]

    def only_a_reaction(self, line: str) -> bool:
        toks = _tokens(line)
        return bool(toks) and all(t in _REACTIONS and not self.hits(t) for t in toks)

    def _refuse(self, toks: list[str], out: _Heard) -> None:
        words = [_NUMBERS.get(t, t) for t in toks if _colour(t) is None]
        having = [h for w in words if (h := self.hits(w))]
        colours = frozenset(c for t in toks if (c := _colour(t)) is not None)
        out.no = True
        if having or colours:
            out.refused.append((frozenset.intersection(*having) if having else frozenset(), colours))

    def _content(self, tok: str) -> bool:
        return _colour(tok) is not None or bool(self.hits(_NUMBERS.get(tok, tok))) or not _names_nothing(tok)

    def hear(self, text: str, *, ours: bool = False, whole: bool = False) -> _Heard:
        out = _Heard()
        for sentence in _SENTENCES.split(_POLITE_IF.sub(" ", _plain(text))):
            for clause in re.split(r"[,;]", _BUT.sub(" , ", f" {sentence} ")):
                toks = _tokens(clause)
                if ours:
                    if _GONE & set(toks):
                        self._refuse(toks, out)
                    else:
                        out.doubt = out.doubt or (bool(_WHICH & set(toks)) and any(self._content(t) for t in toks))
                        self._take(toks, out, ours=True, whole=False)
                    continue
                if _WHICH & set(toks):
                    out.doubt = True
                while toks:
                    at = next((i for i, t in enumerate(toks) if t in _REFUSED_BEFORE or t in _REFUSED_BEHIND or t == "no"), None)
                    if at is None:
                        self._take(toks, out, ours=False, whole=whole)
                        break
                    if toks[at] in _REFUSED_BEHIND:
                        if any(self._content(t) for t in toks[:at]) and not any(self._content(t) for t in toks[at + 1:]):
                            self._refuse(toks[:at], out)   # "green is not nice"
                            break
                        self._take(toks[:at], out, ours=False, whole=whole)
                        self._refuse(toks[at + 1:], out)
                        break
                    if toks[at] == "no" or at == 0:
                        if at + 1 < len(toks) and self._content(toks[at + 1]):   # "no blue": none in blue, or "no, the blue one"?
                            out.doubt = True
                        self._take(toks[:at], out, ours=False, whole=whole)
                        out.no = True
                    else:
                        self._refuse(toks[:at], out)
                    toks = toks[at + 1:]
        return out

    def named_in_full(self, line: str) -> tuple[list[int], bool]:
        """The items whose whole name stands in this line of ours, in the order they are said, and whether the rest of their sentence leaves a doubt ("2 BHK flat is there in Hebbal")."""
        spans: list[tuple[int, int, frozenset[tuple[int, int]]]] = []
        clauses = [_tokens(c) for s in _SENTENCES.split(_plain(line)) for c in re.split(r"[,;]", _BUT.sub(" , ", f" {s} "))]
        for n, toks in enumerate(clauses):
            if _GONE & set(toks):
                continue
            at: dict[str, list[int]] = {}
            having: dict[str, set[int]] = {}
            maybe: set[int] = set()
            for t in toks:
                if t not in having:
                    having[t] = set(self.hits(_NUMBERS.get(t, t))) if _colour(t) is None and t not in _PART else set()
                    maybe |= having[t]
            for i in sorted(maybe):
                item = self.items[i]
                for word in item.full:
                    if word not in at:
                        colour = _colour(word)
                        at[word] = [k for k, t in enumerate(toks) if t == word or (_colour(t) == colour if colour is not None else (t in _PART and _PART[t] == _PART.get(word)) or (_PART.get(word) is None and i in having[t] and _same(_NUMBERS.get(t, t), word)))]
                if not item.full or not all(at[w] for w in item.full):
                    continue
                for start in at[item.full[0]]:
                    places = [min(at[w], key=lambda k: (k < start, abs(k - start))) for w in item.full]
                    between = [toks[k] for k in range(min(places), max(places)) if k not in places]
                    if len(set(places)) == len(places) and all(_names_nothing(t) and (item.joined or t not in _JOINS) for t in between):
                        spans.append((n * 1000 + min(places), i, frozenset((n, k) for k in places)))
        whole = [f for f in spans if not any(f[2] < g[2] for g in spans)]   # "Biryani" inside "Chicken Biryani" is not named by it
        doubt = False
        for n in {f[0] // 1000 for f in whole}:
            toks = clauses[n]
            taken = {k for _, _, places in whole for m, k in places if m == n}
            inside = {k for _, _, places in whole if (ks := [k for m, k in places if m == n]) for k in range(min(ks), max(ks) + 1)}
            for k, t in enumerate(toks):
                if k in taken or t in _PART and k in inside:
                    continue
                if _colour(t) is not None or (t not in _GENERAL and self.hits(_NUMBERS.get(t, t))):
                    doubt = True
                beside = next((toks[b] for b in (k - 1, k + 1) if b in taken), None)
                if beside is not None and not _names_nothing(t) and t.isascii() == beside.isascii() and not (t.isdigit() and int(t) >= _LIST_PRICE):
                    doubt = True   # one more word at the name: another item, perhaps one without a photo
        return list(dict.fromkeys(i for _, i, _ in sorted(whole, key=lambda f: f[:2]))), doubt

    # ---- from words to items ----
    def not_refused(self, rows: list[int], heard: _Heard) -> list[int]:
        return [i for i in rows if not any(i in having and (not colours or self.items[i].first & colours) or (not having and colours & self.items[i].colours) for having, colours in heard.refused)]

    def of_the_thing(self, rows: list[int], older: list[tuple[str, bool]], *, strict: bool) -> list[int]:
        """`rows` come from a line that did not say WHAT is meant ("available in blue", "in 4 days"): only those that are the thing spoken about before it stay. `older`: the lines before it, the newest first.
        That is the thing in the caller's last wish that named one, and whatever we named after it (`strict`: one of those items; else, or after a "no", also another of their kind). It is not ours to sell: none."""
        for line, by_us in older:
            if by_us:
                about, _, named = self.of_ours(line)
                if named and about:
                    kind = frozenset(w for i in about for w in self.items[i].words)
                    rows = [i for i in rows if (i in about if strict else self.items[i].words & kind)]
                continue
            heard = self.hear(line)
            rows = self.not_refused(rows, heard)
            strict = strict and not heard.no
            if heard.odd:
                return []
            if heard.thing():
                return [i for i in rows if all(i in having for having in heard.known.values())]
        return rows

    def rows(self, heard: _Heard) -> list[int]:
        """The items that have EVERY word that was said, in the main colour that was said. None when the words are not clear."""
        if heard.doubt or not heard.names():
            return []
        rows = self.not_refused(list(range(len(self.items))), heard)
        for having in heard.known.values():
            rows = [i for i in rows if i in having]
        for colour, part in heard.of_part:
            rows = [i for i in rows if colour in self.items[i].of_part and part in self.items[i].parts]
        for part in heard.parts:
            rows = [i for i in rows if part in self.items[i].parts]
        if heard.colours:
            asked = set(heard.colours)
            both = [i for i in rows if asked <= self.items[i].body]
            if both and len(asked) > 1:
                rows = both
            elif len(asked) == 1:
                rows = [i for i in rows if self.items[i].first & asked]
            else:
                lists = [[i for i in rows if c in self.items[i].first] for c in heard.colours] if heard.joined else [[]]
                rows = list(dict.fromkeys(x[n] for n in range(max(map(len, lists))) for x in lists if n < len(x))) if all(lists) else []   # "red and green": of both
        exact = [i for i in rows if (full := self.items[i].full) and all(_colour(w) in heard.colours or (w in _PART and _PART[w] in (*heard.parts, *(p for _, p in heard.of_part))) or any(_same(k, w) for k in heard.known) or any(c == _colour(w) for c, _ in heard.of_part) for w in full)]
        return exact or rows   # "iPhone 15" is not the "iPhone 15 Pro"

    def of_ours(self, line: str) -> tuple[list[int], bool, bool]:
        """(the items this line of ours is about, does it name anything at all?, does it say what thing?). Something named and no items: not clear."""
        full, doubt = self.named_in_full(line)
        if full and not doubt:
            return full, True, True
        heard = self.hear(line, ours=True)
        pieces = [h for s in _SENTENCES.split(_plain(line)) for c in re.split(r"[,;]", _BUT.sub(" , ", f" {s} ")) if (h := self.hear(c, ours=True)).names()]
        if len(pieces) > 1 and heard.colours and not heard.joined and len(set(heard.colours)) > 1:
            return [], True, heard.thing()
        return self.rows(heard), heard.names() or heard.doubt or heard.stray or heard.no, heard.thing()

    def choice(self, rows: list[int], limit: int, asked: list[str]) -> Choice:
        return Choice(tuple(self.items[i].photo for i in rows[:limit]), _short(asked))


def _short(words: list[str]) -> str:
    out = ""
    for word in dict.fromkeys(w[:24] for w in words):
        if len(out) + len(word) + 1 > 60:
            break
        out = f"{out} {word}".strip()
    return out


def choose(texts: list[str], context: list[str], items: list[dict[str, Any]] | _Shop, ours: Collection[str] | None = None) -> Choice:
    """The photos of this turn (`texts`: the turn as each recogniser wrote it). `context`: the last lines of the call, the newest first; `ours`: those of them that the assistant said (not given: the newest is).
    A photo goes only when it is clear which item is meant; everything else is a to-do (no photos), never another item (the review of 26 Dec 2026). In this order:
      1. the caller names something in this turn: their words decide, together with our newest line when they fit an item named there;
      2. a plain yes: what our newest line names;
      3. that line names nothing: the caller's last wish. Nobody named anything: the newest items.
    A line that says only a colour, a part or a number is read with what was spoken about before it (`of_the_thing`); a colour said before narrows a kind named now."""
    shop = items if isinstance(items, _Shop) else _Shop(items)
    turns = [shop.hear(text, whole=True) for text in texts]
    lines = [(line, n == 0 if ours is None else line in ours) for n, line in enumerate(context)]
    lines = [(line, by_us) for n, (line, by_us) in enumerate(lines) if by_us or n == 0 or not shop.only_a_reaction(line)]
    newest = lines[0][0] if lines and lines[0][1] else None
    about, ours_names, ours_thing = shop.of_ours(newest) if newest is not None else ([], False, False)
    if about and not ours_thing:
        about = shop.of_the_thing(about, lines[1:], strict=True)
    named = [t for t in turns if t.names() or t.doubt]
    if named:
        picks = [_of_turn(shop, t, about, ours_thing, lines) for t in named]
        return picks[0] if all(p.photo_ids == picks[0].photo_ids for p in picks) else Choice((), picks[0].asked)
    turn = turns[0] if turns else _Heard()
    if turn.no or turn.stray:   # only a refusal, or words nobody knows
        return Choice()
    if ours_names:
        return shop.choice(about, turn.limit, [])
    before: list[int] = []   # what we named after the caller's last wish
    for n, (line, by_us) in enumerate(lines):
        if n == 0 and newest is not None:
            continue
        if by_us:
            before = before or shop.of_ours(line)[0]
            continue
        heard = shop.hear(line)
        if heard.names() or heard.doubt or heard.stray or heard.no:
            rows = shop.rows(heard)
            if not heard.thing():
                rows = shop.of_the_thing(rows, lines[n + 1:], strict=False)
            if before:
                rows = [i for i in before if i in rows]
            return shop.choice(rows, turn.limit, heard.asked)
    return Choice() if before else shop.choice(list(range(len(shop.items))), turn.limit, [])


def _of_turn(shop: _Shop, turn: _Heard, about: list[int], ours_thing: bool, lines: list[tuple[str, bool]]) -> Choice:
    rows = shop.rows(turn)
    fits = [i for i in about if i in rows]
    if fits and turn.thing():
        rows = fits   # "the elephant saree", of the one just named
    elif turn.thing():
        rows = _in_the_colour(shop, rows, turn, lines)
    else:   # "the white one", said of a sofa, is no wardrobe
        others = [i for i in rows if i not in fits]
        rows = [*(fits if ours_thing else shop.of_the_thing(fits, lines, strict=False)), *shop.of_the_thing(others, lines, strict=False)]
    return shop.choice(rows, turn.limit, turn.asked)


def _in_the_colour(shop: _Shop, rows: list[int], turn: _Heard, lines: list[tuple[str, bool]]) -> list[int]:
    """"Green", and then "send the checks saree": the green checks, if there are any. Not after a refusal, nor for "all" or "in any colour"."""
    wish = next((h for line, by_us in lines if not by_us and ((h := shop.hear(line)).names() or h.doubt or h.no)), None)
    if wish is None or wish.doubt or wish.no or turn.no or turn.every or turn.colours or turn.of_part or not wish.colours:
        return rows
    return [i for i in rows if shop.items[i].first & set(wish.colours)] or rows


# ---- one call -------------------------------------------------------------------------------------------------------------------------------------------------
class CallSamples:
    """One incoming call's photos. `store` is the phone server's database door (InboundStore): `call_samples` and `send_call_samples`."""

    def __init__(self, store: Any, tenant_id: uuid.UUID, phone: str | None, keys: Callable[[str], tuple[dict[str, Any], dict[str, Any]] | None]) -> None:
        self._store, self._tenant, self._phone, self._keys = store, tenant_id, phone, keys
        self.on = False                       # the business chose WhatsApp, and that is known
        self.asked_for: str | None = None     # a to-do was written: the item and colour the caller asked for ("" when they named none)
        self.starts = True                    # may this business's first WhatsApp message arrive? False: nothing on WhatsApp is offered (who asks is still answered by the database)
        self._items: list[dict[str, Any]] = []
        self._shop: _Shop | None = None
        self._call_id: Callable[[], Awaitable[uuid.UUID]] | None = None
        self._to_do: Callable[[], Awaitable[bool]] | None = None
        self._reading: asyncio.Future[None] | None = None
        self._work: asyncio.Future[str] | None = None
        self._noting = False
        self._before = "sending"              # what the last message of this call came to
        self._said: str | None = None         # the last outcome the caller was told; None: no photos were asked for yet

    def begin(self, call_id: Callable[[], Awaitable[uuid.UUID]], to_do: Callable[[], Awaitable[bool]]) -> None:
        """Reads the choice and the photos beside the greeting. Nothing waits for it: until it is read the call goes on as it always did."""
        self._call_id, self._to_do = call_id, to_do
        self._reading = asyncio.ensure_future(self._read())

    async def _read(self) -> None:
        try:
            got = await asyncio.to_thread(self._store.call_samples, self._tenant)
            self._items = [i for i in got.get("items") or [] if isinstance(i, dict)]
            self._shop = await asyncio.to_thread(_Shop, self._items)   # once per call, before anybody asks
            self.starts = got.get("starts") is not False
            self.on = got.get("samples") == "whatsapp" and any(isinstance(i.get("photo_id"), str) for i in self._items)   # a business with nothing to show (a lab, a school) offers nothing
        except Exception as exc:  # noqa: BLE001 - not readable (an older database too): the call is as before
            log.warning("call_samples not_read why=%s", exc.__class__.__name__)

    async def loaded(self) -> None:
        if self._reading is not None:
            await self._reading

    async def settle(self) -> None:
        """At the end of the call: what is still being written is waited for, briefly."""
        if self._reading is not None and not self._reading.done():
            self._reading.cancel()
        if self._work is not None and not self._work.done():
            with suppress(Exception):
                await asyncio.wait_for(asyncio.shield(self._work), TO_DO_WAIT_S)

    @property
    def names(self) -> Names | None:
        return self._shop.names_item if self._shop is not None else None

    def wish(self, text: str, before: Sequence[str] = ()) -> str | None:
        return wish(text, self.names, before)

    def accepts(self, text: str, ours_last: str) -> bool:
        return accepts(text, ours_last, self.names)

    def rest_of(self, text: str, before: Sequence[str] = ()) -> str | None:
        return rest_of(text, self.names, before)

    def _choice(self, texts: list[str], context: list[str], ours: Collection[str] | None) -> Choice:
        texts = [_photos_only(t, self.names, context) if wanted(t) else _items_only(t, self.names) for t in texts]   # (a yes or items on WhatsApp: `choose` would look for a thing called "tappakunda")
        plain = {line: _without_how(line, self.names) for line in ours or ()}
        context, ours = [plain.get(line, line) for line in context], None if ours is None else list(plain.values())
        try:
            return choose(texts, context, self._shop or self._items, ours)
        except Exception as exc:  # noqa: BLE001 - only the class: never the words. The caller hears the to-do line, never silence
            log.warning("call_samples not_chosen why=%s", exc.__class__.__name__)
            return Choice()

    def asked(self, texts: list[str], ours_last: str, language: str, before: Sequence[str] = (), ours: Collection[str] | None = None) -> str | None:
        """The text of this turn that asks for photos, or None: then nothing here acts. `before`: the lines before it, the newest first; `ours`: those of them that are ours."""
        if not self.on or language not in LINES:
            return None
        for t in texts:
            if self.accepts(t, ours_last) or (kind := self.wish(t, before)) == "send" or (kind == "ask" and beside(t, self.names, before) is None):   # ("I want to see photos, and what is the price?": the model answers and may offer the photos itself)
                if _BOTH & set(matcher.tokens(_plain(t))) and not wanted(t) and len(self._choice([t], list(before), ours).photo_ids) != 2:   # "yes, both", and it is not clear which two: the model answers
                    return None
                return t
        return None

    @property
    def rule(self) -> str:
        return RULE if self.starts else RULE_NO_OFFER

    def nothing_yet(self) -> bool:
        return self._said is None

    def state(self, language: str) -> str | None:
        """What really became of the photos, for "have you sent them?" and for a sentence of the model that claims more (app/telephony/photo_claims.py). None: this call cannot send any."""
        if not self.on or language not in LINES:
            return None
        if self._phone is None:
            return LINES[language]["hidden"]
        if self._said == "slow" and self._work is not None and self._work.done() and not self._work.cancelled() and self._work.exception() is None:
            self._said = self._work.result()   # it is known by now ("in the morning", not "now")
        if self._said is None and not self.starts:
            return re.split(r"(?<=[.\u0964])\s", LINES[language]["not_yet"], maxsplit=1)[0]   # "no photos have gone to you yet", without the offer behind it
        name = {None: "not_yet", "sending": "already", "slow": "slow", "greeting": "greeted"}.get(self._said, self._said)
        return LINES[language][str(name)]

    async def lines(self, texts: list[str], context: list[str], language: str, *, ask: bool = False, ours: Collection[str] | None = None) -> AsyncIterator[str]:
        """What the call says to the wish, line by line. `ours`: the lines of `context` the assistant said."""
        words = LINES.get(language, LINES["en"])
        if self._phone is None:
            log.info("call_samples outcome=hidden")
            yield words["hidden"]
            return
        if ask and self.starts:
            log.info("call_samples outcome=ask")
            yield words["ask"]
            return
        choice = self._choice(texts, context, ours)
        yield words["first"]
        self._work = asyncio.ensure_future(self._do(choice, language if language in INTRO else "en"))
        done, _ = await asyncio.wait({self._work}, timeout=SEND_WAIT_S)
        if not done and self._noting:
            done, _ = await asyncio.wait({self._work}, timeout=TO_DO_WAIT_S)
        outcome = self._work.result() if done else ("cannot" if self._noting else "slow")
        log.info("call_samples outcome=%s photos=%d", outcome, len(choice.photo_ids))   # a closed word and a count, never the words or the number
        self._said = outcome
        yield words[outcome]

    async def _do(self, choice: Choice, language: str) -> str:
        if not choice.photo_ids:
            return await self._note(choice, "noted" if choice.asked else "todo")
        outcome = "no"
        try:
            assert self._call_id is not None and self._phone is not None  # noqa: S101 - set by begin() and lines()
            made = self._keys(self._phone)
            if made is not None:
                call_id = await self._call_id()
                got = await asyncio.to_thread(self._store.send_call_samples, self._tenant, call_id, self._phone, made[0], made[1], list(choice.photo_ids), INTRO[language], language)
                outcome = str(got.get("outcome"))
                if outcome == "no":
                    log.info("call_samples refused why=%s", re.sub(r"[^a-z_]", "", str(got.get("reason")))[:40])
        except Exception as exc:  # noqa: BLE001 - only the class: never the number
            log.warning("call_samples not_sent why=%s", exc.__class__.__name__)
        if outcome == "already":
            return {"sending": "already", "later": "later", "held": "held"}.get(self._before, "greeted")
        if outcome not in ("sending", "later", "greeting", "greeting_later", "greeted", "held"):
            return await self._note(choice, "todo")
        self._before = outcome
        return outcome

    async def _note(self, choice: Choice, line: str) -> str:
        """The business gets a to-do; only when it is really written is the caller told so."""
        self._noting = True
        try:
            written = self._to_do is not None and await self._to_do()
        except Exception as exc:  # noqa: BLE001
            log.warning("call_samples to_do_not_written why=%s", exc.__class__.__name__)
            written = False
        finally:
            self._noting = False
        if not written:
            return "cannot"
        self.asked_for = ", ".join(dict.fromkeys(w for w in (self.asked_for, choice.asked) if w))[:120]
        return line
