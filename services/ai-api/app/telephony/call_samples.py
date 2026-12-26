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
from collections.abc import AsyncIterator, Awaitable, Callable, Collection
from contextlib import suppress
from dataclasses import dataclass, replace
from typing import Any

from app.opening.honesty import asked_beside
from app.outgoing import goal as goal_rules
from app.send_on_request import matcher
from app.telephony import triggers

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
    "te": "మీరు phone లో అడిగిన photos ఇవిగో అండీ:",
    "hi": "आपने phone पर जो photos माँगे थे, ये रहे:",
    "kn": "ನೀವು ಫೋನ್ ನಲ್ಲಿ ಕೇಳಿದ ಫೋಟೋಸ್ ಇಲ್ಲಿವೆ:",
}
# what the model is told while the business sends photos (only then): it must neither claim nor deny it
RULE = (
    "PHOTOS ON WHATSAPP: when the caller asks for photos, the phone system itself puts them on WhatsApp, to the number they call from, and says so; you never do it. So never say yourself that photos were sent, are sent or cannot be sent. "
    "If seeing the items would help, you may ask once whether they want photos on WhatsApp. Photos go only to the number they call from."
)

# ---- does the caller ask to see photos? -----------------------------------------------------------------------------------------------------------------------
_NOUN = re.compile(
    r"photos?|photoes|photolu|photogalu|fotos?|pics?|pictures?|images?|photographs?|samples?|catalogues?|catalogs?|brochures?|"
    r"(?:ఫోటో|ఫొటో|ఫోటొ|పిక్|పిక్చర్|ఇమేజ్|శాంపిల్|సాంపిల్|శ్యాంపిల్|శాంపుల్|సాంపుల్|కేటలాగ్|క్యాటలాగ్|కాటలాగ్|బ్రోచర్)[\u0c00-\u0c7f]*|"
    r"(?:फोटो|तस्वीर|पिक|पिक्चर|इमेज|सैंपल|सैम्पल|सेंपल|कैटलॉग|कैटलोग|कैटलाग|ब्रोशर)[\u0900-\u097f]*|"
    r"(?:ಫೋಟೋ|ಫೊಟೋ|ಫೋಟೊ|ಪಿಕ್|ಪಿಕ್ಚರ್|ಚಿತ್ರ|ಇಮೇಜ್|ಸ್ಯಾಂಪಲ್|ಸ್ಯಾಂಪಲ್ಸ್|ಕ್ಯಾಟಲಾಗ್|ಬ್ರೋಷರ್)[\u0c80-\u0cff]*"
)
# things that are shown as photos, but only when WhatsApp is named as well ("send me the menu on WhatsApp")
_SHOWN = frozenset("design designs model models collection collections variety varieties menu look looks style styles piece pieces option options item items product products".split())
_WHATSAPP = re.compile(r"whats?app|వాట్సాప్\S*|వాట్సప్\S*|వాట్సాప్|व्हाट्सएप|व्हाट्सऐप|वॉट्सऐप|वाट्सएप|वाट्सऐप|वॉट्सएप|ವಾಟ್ಸಾಪ್\S*|ವಾಟ್ಸಪ್\S*|ವಾಟ್ಸ್ಆಪ್\S*")
_SEND = re.compile(
    r"send|share|forward|show|"
    r"pamp(?:andi|andee|u|ara|agalara|agalaru|utara|istara|isthara|istaara|isthaara|inchandi|inchu|inchagalara|amani)|chup(?:andi|inchandi|inchu|istara|isthara|inchagalara)|pett(?:andi|u|agalara)|"
    r"bhej(?:o|iye|ie|iyega|na|do|dijiye)?|dikh(?:ao|aiye|aiyega|ana|a|ado)|daal|"
    r"kal(?:isi|si|uhisi|ihisi|istira|isteera|isu)|toris[iu]|tooris[iu]|haaki|haki|"
    r"పంప(?:ండి|ండీ|ు|రా|ుతారా|గలరా|గలరు|మని|ిస్తారా|ించండి|ించండీ|ించు|ించగలరా)|చూప(?:ండి|ించండి|ించు|ిస్తారా|ించగలరా|గలరా)|పెట్ట(?:ండి|ండీ|ు|గలరా)|పెడతారా|షేర్|సెండ్|"
    r"भेज(?:िए|िये|िएगा|ो|ें|ना|दो|िएगा)?|दिखा(?:इए|इये|इएगा|ओ|एं|एँ|ना|दो)?|डाल|शेयर|सेंड|"
    r"ಕಳಿಸ(?:ಿ|ು|್ತೀರಾ|ಬಹುದಾ|ಿಕೊಡಿ|ಿಕೊಡ್ತೀರಾ)|ಕಳುಹಿಸ(?:ಿ|ು|್ತೀರಾ|ಬಹುದಾ|ಿಕೊಡಿ)|ತೋರಿಸ(?:ಿ|ು|್ತೀರಾ|ಬಹುದಾ)|ಹಾಕ(?:ಿ|ು|್ತೀರಾ)|ಸೆಂಡ್|ಶೇರ್"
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


def _plain(text: str) -> str:
    """One line in lower case, the way the lists above are written: "don't" is "dont", "I'll" is "i ll", a joiner inside a word is dropped."""
    out = goal_rules.normalise(text).replace("\u093c", "").replace("\u200c", "").replace("\u200d", "")
    out = re.sub(r"n['\u2019]t\b", "nt", out)
    return " ".join(out.replace("'", " ").replace("\u2019", " ").split())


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


def _is_photo(token: str) -> bool:
    return _NOUN.fullmatch(token) is not None


def wish(text: str) -> str | None:
    """"send": the caller asks US to show or send photos, or names WhatsApp with them. "ask": they only want photos ("I want to see photos"), so they are first asked whether to send them on WhatsApp. None: in doubt; then the
    model answers, as it always did. Decided per sentence. A sample counts only with a word of sending or showing, or with WhatsApp, and never where it is one that a lab takes."""
    plain = _COMPOUND.sub(" ", _POLITE_IF.sub(" ", _plain(text)))
    if not plain or _NOT_THIS.search(plain):
        return None
    asks: str | None = None
    for sentence in _SENTENCES.split(plain):
        clauses = [matcher.tokens(part) for part in sentence.split(",")]
        toks = [t for part in clauses for t in part]
        sample = any(_SAMPLE.fullmatch(t) for t in toks) and not _LAB.search(plain)
        photo = any(_is_photo(t) and not _SAMPLE.fullmatch(t) for t in toks)
        whatsapp = any(_WHATSAPP.fullmatch(t) for t in toks)
        shown = whatsapp and any(t in _SHOWN for t in toks)
        if not (photo or sample or shown):
            continue
        if any(_NEVER & set(part) or "no need" in " ".join(part) for part in clauses if any(_is_photo(t) or t in _SHOWN or _SEND.fullmatch(t) for t in part)):
            continue
        if any(_SEND.fullmatch(t) for t in toks) or "whatsapp me" in " ".join(toks):
            return "send"
        if (photo or (sample and whatsapp)) and not _HERE.search(plain) and (any(_WANT.fullmatch(t) for t in toks) or _MAY_I_HAVE.search(sentence)):
            if whatsapp:
                return "send"
            asks = "ask"
    return asks


def wanted(text: str) -> bool:
    return wish(text) is not None


_AND = re.compile(r"\s(?:and|also|plus|aur|mariyu|inka|alage|మరియు|ఇంకా|అలాగే|और|ಮತ್ತು|ಹಾಗೆ)\s")
_ASKS = frozenset(
    "what how when where which who much price prices cost costs rate rates timing timings time open address location discount delivery entha enta ela eppudu ekkada kitna kitne kitni kab kahan kaise daam dam eshtu yavaga elli hege bele dhara "
    "ధర ధరలు రేటు ఎంత ఎలా ఎప్పుడు ఎక్కడ ప్రైస్ అడ్రస్ कितना कितने कितनी कब कहां कहाँ कैसे दाम कीमत रेट प्राइस ಎಷ್ಟು ಯಾವಾಗ ಎಲ್ಲಿ ಹೇಗೆ ಬೆಲೆ ರೇಟ್ ಪ್ರೈಸ್".split()
)


def beside(text: str) -> str | None:
    """What else the turn asks ("... and what is the price?"), for the model to answer; None when it asks for photos only."""
    rest = asked_beside(text, wanted)
    if rest is not None:
        return rest
    parts = [p.strip(" ,.?!") for p in _AND.split(" ".join((text or "").split()))]
    others = [p for p in parts if p and not wanted(p) and _ASKS & set(matcher.tokens(p))]
    return " ".join(others) + "?" if len(parts) > 1 and others else None


_YES = re.compile(r"^\W*(?:yes|yeah|yep|sure|ok|okay|haan|haa|ha|ji|avunu|sare|howdu|haudu|sari|అవును\S*|సరే\S*|हाँ|हां|जी|ठीक|ಹೌದು|ಸರಿ)(?![\w\u0900-\u0963\u0c00-\u0c7f\u0c80-\u0cff])", re.IGNORECASE)


def offered(ours_last: str) -> bool:
    """Did our last sentence ask whether to send photos on WhatsApp?"""
    parts = [p for p in re.split(r"(?<=[.?!\u0964])\s+", (ours_last or "").strip()) if p]
    if not parts or not parts[-1].rstrip().endswith("?"):
        return False
    toks = matcher.tokens(parts[-1])
    return any(_is_photo(t) for t in toks) and any(_WHATSAPP.fullmatch(t) or _SEND.match(t) for t in toks)


def accepts(text: str, ours_last: str) -> bool:
    """A yes to our own "shall I send photos on WhatsApp?": a plain one, "send", or a yes with more behind it ("yes, the maroon one", "yes, and how much is it?"), as long as no "no" is in it."""
    if not offered(ours_last):
        return False
    toks = matcher.tokens(_plain(text))
    return triggers.bare_yes(text) or (not _NEVER & set(toks) and "no" not in toks and (_YES.match(_plain(text)) is not None or any(_SEND.fullmatch(t) for t in toks)) and not _NOT_THIS.search(_plain(text)))


def rest_of(text: str) -> str | None:
    """What the model still has to answer of a turn the photos were said to."""
    if wanted(text):
        return beside(text)
    if not _ASKS & set(matcher.tokens(_plain(text))):
        return None
    return re.sub(r"^\W*(?:and|aur|mariyu|और)\s+", "", _YES.sub("", text, count=1).strip(" ,.!"), flags=re.IGNORECASE) or None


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
    "meetho mitho meeto daggara dagara emaina emayna edaina evaina unte untey unnaya unnayi unnai undha unda undi okasari oka okati gurinchi kosam ade adhe ave avi adi idi ivi anni ante aithe ayithe chustunna chustunnanu chusthunnanu choostunnanu ippudu "
    "aapke apke paas pass koi kuchh toh agar main mein mera mere meri hum dekh liye ek baar abhi iske uske inke unke wo woh ye yeh yahi wahi sab zara jara "
    "nimma nim hatra hattira enadru enadaru yavudadru idre iddare ideya idya ide ive naanu nanu nodta ondu sari bagge avu adu idu ella "
    "మీతో దగ్గర దగ్గరా వద్ద ఏమైనా ఏమన్నా ఏదైనా ఏవైనా ఎమైనా ఏమి ఏంటి ఉంటే ఉన్నాయా ఉన్నాయి ఉన్నవి ఉన్న ఉందా ఉంది ఒకసారి ఒక ఒకటి నా నాది నేను మా మేము అక్కడ అక్కడికి ఇక్కడ వచ్చి అయితే అంటే అయినా కాబట్టి కూడా తర్వాత ముందు ఇప్పుడు ఇంకా "
    "కలర్ కలర్స్ కలర్లో కలర్లు రంగు రంగులు రంగుల సారీ సారీస్ సారీలు సారీలో సారీల శారీ శారీస్ శారీలు అదే అవే అది ఇది ఇవి ఇవే ఇదే అవన్నీ ఇవన్నీ అన్ని అన్నీ వాటి వాటివి దాని దానివి దీని గురించి కోసం ఓకే హా ఫోన్ కాల్ నంబర్ నెంబర్ "
    "आपके आपकी आपका पास कुछ कोई है हैं हो हों तो अगर मैं मेरे मेरी मेरा हम हमारे देख देखने देखते लिए एक बार अभी उसके इसके उनके इनके यही वही सब सभी जरा कलर कलर्स रंग रंगों साडीज भी में से पर हूं हूँ रहे "
    "ನಿಮ್ಮ ನಿಮ್ಮಲ್ಲಿ ಹತ್ರ ಹತ್ತಿರ ಏನಾದರೂ ಏನಾದ್ರೂ ಯಾವುದಾದರೂ ಯಾವುದಾದ್ರೂ ಇದ್ದರೆ ಇದ್ರೆ ಇದೆಯಾ ಇದ್ಯಾ ಇದೆ ಇವೆ ನಾನು ನನ್ನ ನಮ್ಮ ನಮಗೆ ನೋಡ್ತಾ ನೋಡುತ್ತಾ ಇದ್ದೀನಿ ಇದೀನಿ ಒಂದು ಒಂದ್ಸಲ ಬಗ್ಗೆ ಅವು ಅದು ಇದು ಅದೇ ಇದೇ ಎಲ್ಲಾ ಎಲ್ಲ ಕಲರ್ ಕಲರ್ಸ್ ಬಣ್ಣದ ಸ್ಯಾರಿ ಸ್ಯಾರೀಸ್ ಸೀರೆಯ ಸೀರೆಗಳನ್ನು".split()
)
_VERB = re.compile(r"[\u0c00-\u0c7f]+(?:తున్నాను|తున్నాం|తున్నాము|న్నాను|తాను|గలరా|తారా|మంటారా|ాలండి|ండి|ండీ)|[\u0c80-\u0cff]+(?:ತಿದ್ದೀನಿ|ತಿದ್ದೇನೆ|ತ್ತೇನೆ|ತೀನಿ|ತೀರಾ)")
_DESIGN = re.compile(r"design|model|డిజైన్|మోడల్|डिजाइन|डिज़ाइन|मॉडल|ಡಿಸೈನ್|ಮಾಡೆಲ್")
_NEAR = 3   # a word this close before "photos" (or behind "photos of") names what is meant; further away it may be anything
_SCRIPTS = ("TELUGU", "DEVANAGARI", "KANNADA")
_SOUNDS = {
    "KA": "k", "KHA": "k", "GA": "g", "GHA": "g", "CA": "c", "CHA": "c", "JA": "c", "JHA": "c", "TTA": "t", "TTHA": "t", "DDA": "d", "DDHA": "d", "NNA": "n", "TA": "t", "THA": "t", "DA": "d", "DHA": "d", "NA": "n", "NGA": "n", "NYA": "n",
    "PA": "p", "PHA": "p", "BA": "b", "BHA": "b", "MA": "n", "YA": "", "RA": "r", "RRA": "r", "LA": "l", "LLA": "l", "VA": "v", "SHA": "s", "SSA": "s", "SA": "s", "HA": "",
}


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
    "idli": "ఇడ్లీ ఇడ్లి इडली ಇಡ್ಲಿ",
}
_SHORT_WORDS = {matcher._prep(w): name for name, spelled in _SHORT.items() for w in spelled.split()}
_ENDINGS = ("లు", "ల", "లో", "స్", "ని", "కి", "ों", "ಗಳು", "ಗಳ", "ಸ್", "")


def _in_english(word: str) -> str:
    return next((_SHORT_WORDS[stem] for end in _ENDINGS if word.endswith(end) and (stem := word[: len(word) - len(end)]) in _SHORT_WORDS), word)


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


def _colour(token: str) -> str | None:
    """The colour a word names, also with a Telugu case ending on it."""
    got = _colour_word(token)
    if got is None and not token.isascii():
        got = next((c for end in ("లో", "వి", "ది", "ని", "కి") if token.endswith(end) and (c := _colour_word(token[: -len(end)])) is not None), None)
    return got


# a part of a thing: the colour beside it is not the colour of the thing ("teal green saree with purple border")
_PART = frozenset("border borders pallu zari jari motif motifs blouse piping cushion cushions anchu అంచు బార్డర్ బోర్డర్ పల్లు జరీ బ్లౌజ్ बॉर्डर बार्डर बोर्डर पल्लू किनारी जरी ब्लाउज ಬಾರ್ಡರ್ ಅಂಚು ಸೆರಗು ಜರಿ ಬ್ಲೌಸ್".split())
_WITH = frozenset("with having plus తో साथ ಜೊತೆ".split())
_JOINS = frozenset("and n మరియు और व ಮತ್ತು".split())
_FILLER = _WITH | _JOINS | frozenset("a an the of in on for to by from or its our new".split())   # in an item's name: they name no item
_OTHER = frozenset("other others another different any all every inko veru anni dusra dusre alag sab bere ella వేరే ఇంకో ఇతర అన్ని అన్నీ दूसरे दूसरा दूसरी अलग सब सभी ಬೇರೆ ಎಲ್ಲಾ ಎಲ್ಲ".split())   # "in other colours": the colour said before no longer holds


@dataclass(frozen=True)
class Choice:
    photo_ids: tuple[str, ...] = ()
    asked: str = ""   # the item and the colour in the caller's words, short and without numbers of a phone: for the to-do. "" when they named nothing


@dataclass(frozen=True)
class _Item:
    photo: str
    names: frozenset[str]      # the words it is found by: no colour, no little word, no word for a part
    parts: frozenset[str]      # "border", "zari": they find it only when nothing else was said
    first: frozenset[str]      # its main colour ("teal green" is one colour of two words)
    main: frozenset[str]       # and its other colours, but for those of a part
    colours: frozenset[str]    # every colour
    silk: bool
    full: tuple[str, ...]      # the words that must all be said for "named in full"; () when a colour is all there is


def _colours_of(toks: list[str], saved: list[str]) -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
    """(the main colour, all colours that are not a part's, every colour). The name decides; the saved colours do where the name has none, and add to it where the name does not give them to a part."""
    runs: list[tuple[int, int, frozenset[str]]] = []   # the colour words that stand together
    for i, tok in enumerate(toks):
        if (colour := _colour(tok)) is not None:
            if runs and runs[-1][1] == i:
                runs[-1] = (runs[-1][0], i + 1, runs[-1][2] | {colour})
            else:
                runs.append((i, i + 1, frozenset({colour})))
    cut = next((i for i, t in enumerate(toks) if t in _WITH and i > 0), len(toks))
    body = [r for r in runs if r[0] < cut and not (r[1] < len(toks) and toks[r[1]] in _PART)] or runs[:1]
    everything = frozenset(c for r in runs for c in r[2]) | frozenset(saved)
    if not body:
        return frozenset(saved[:1]), frozenset(saved), everything
    first = body[0][2]
    beside = [r[2] for a, r in zip(body, body[1:], strict=False) if r[0] - a[1] == 1 and toks[a[1]] in _JOINS]
    of_part = frozenset(c for r in runs if r not in body for c in r[2])
    return first, first.union(*beside) | (frozenset(saved) - of_part), everything


@dataclass(frozen=True)
class _Wish:
    """What one line names."""

    known: tuple[tuple[str, frozenset[int]], ...] = ()
    parts: tuple[tuple[str, frozenset[int]], ...] = ()
    colours: tuple[str, ...] = ()
    of_part: tuple[str, ...] = ()       # "purple border"
    refused: frozenset[str] = frozenset()
    missing: bool = False
    limit: int = MAX_PHOTOS
    asked: tuple[str, ...] = ()
    other: bool = False                 # "in other colours"

    def says(self) -> bool:
        return bool(self.known or self.parts or self.colours or self.of_part or self.refused or self.missing)


class _Shop:
    """The items of one business, each with the words it is found by."""

    def __init__(self, items: list[dict[str, Any]]) -> None:
        self.items: list[_Item] = []
        for item in items:
            photo = item.get("photo_id")
            if not isinstance(photo, str):
                continue
            fabric = str(item.get("fabric") or "")
            toks = matcher.tokens(str(item.get("name") or ""))
            words = {t for t in toks if _colour(t) is None and t not in _FILLER}
            saved = [c for x in item.get("colours") or [] for t in matcher.tokens(str(x)) if (c := _colour(t)) is not None]
            first, main, every = _colours_of(toks, list(dict.fromkeys(saved)))
            names = {t for t in words if t not in _PART} | {t for t in fabric.split("_") if t and t != "other"}
            full = tuple(dict.fromkeys(t for t in toks if t not in _FILLER and t not in _GENERAL and t not in matcher.ALLOWED))
            if all(_colour(t) is not None or t in _PART or _DESIGN.match(t) for t in full):
                full = ()
            self.items.append(_Item(photo, frozenset(names), frozenset(words & _PART), first, main, every, fabric in _SILK_FABRICS or bool(names & _SILK), full))

    def hits(self, word: str) -> frozenset[int]:
        if word in _SILK:
            return frozenset(i for i, item in enumerate(self.items) if item.silk)
        return frozenset(i for i, item in enumerate(self.items) if any(_same(word, n) for n in item.names))

    def named_in_full(self, line: str) -> list[int]:
        """The items whose whole name stands in one sentence of this line, in the order they are said ("Teal green checks saree with purple border ఒకటి ఉంది"). "Green sarees" is a kind, never one item."""
        found: list[tuple[int, int, frozenset[tuple[int, int]]]] = []
        for part, sentence in enumerate(_SENTENCES.split(_plain(line))):
            toks = matcher.tokens(sentence)
            for i, item in enumerate(self.items):
                at = [[k for k, t in enumerate(toks) if t == word or (_colour(t) == _colour(word) if _colour(word) is not None else _same(t, word))] for word in item.full]
                if not at or not all(at):
                    continue
                for start in at[0]:
                    places = [min(ks, key=lambda k: abs(k - start)) for ks in at]
                    if len(set(places)) == len(places) and max(places) - min(places) < len(places) + 4:
                        found.append((part * 1000 + min(places), i, frozenset((part, k) for k in places)))
                        break
        whole = [f for f in found if not any(f[2] < g[2] for g in found)]   # "Biryani" inside "Chicken Biryani" is not named by it
        return list(dict.fromkeys(i for _, i, _ in sorted(whole, key=lambda f: f[:2])))

    def read(self, text: str) -> _Wish:
        toks = matcher.tokens(_plain(text))
        photo_at = [i for i, t in enumerate(toks) if _is_photo(t)]
        limit = MAX_PHOTOS
        colours: list[str] = []
        of_part: list[str] = []
        refused: set[str] = set()
        known: list[tuple[str, frozenset[int]]] = []
        parts: list[tuple[str, frozenset[int]]] = []
        missing = False
        asked: list[str] = []
        for i, tok in enumerate(toks):
            word = _NUMBERS.get(tok, tok)
            if word.isdigit() and i + 1 in photo_at:   # "send two photos"
                limit = max(1, min(MAX_PHOTOS, int(word[:2])))
                continue
            colour = _colour(tok)
            if colour is not None:
                if matcher._NEGATIONS_BEFORE & set(toks[max(0, i - 2): i]) or matcher._NEGATIONS_AFTER & set(toks[i + 1: i + 3]):
                    refused.add(colour)
                else:
                    (of_part if i + 1 < len(toks) and toks[i + 1] in _PART else colours).append(colour)
                    asked.append(colour)
                continue
            if tok in _PART:
                if having := frozenset(n for n, item in enumerate(self.items) if tok in item.parts):
                    parts.append((word, having))
                asked.append(word)
                continue
            if _is_photo(tok) or _WHATSAPP.fullmatch(tok) or _SEND.fullmatch(tok) or _WANT.fullmatch(tok) or (len(word) < 2 and not word.isdigit()):
                continue
            if (tok in matcher.ALLOWED or tok in _NEVER or tok in _FILLER or tok in matcher._NEGATIONS_BEFORE or tok in matcher._NEGATIONS_AFTER) and not word.isdigit():
                continue
            hits = self.hits(word)
            if hits:
                known.append((word, hits))
                asked.append(word)
            elif len(word) < 5 or not word.isdigit():
                near = any(0 < at - i <= _NEAR for at in photo_at) or any(at + 1 < len(toks) and toks[at + 1] in ("of", "for") and at + 1 < i <= at + 2 + _NEAR for at in photo_at)
                if (near and tok not in _GENERAL and tok not in _LITTLE and not _VERB.fullmatch(tok) and tok not in matcher._STOP and not matcher._is_gendered_title(tok) and not _DESIGN.match(tok)
                        and not (tok.isascii() and len(tok) < 3 and not word.isdigit())):
                    missing = True
                    asked.append(word)
        return _Wish(tuple(known), tuple(parts), tuple(dict.fromkeys(colours)), tuple(of_part), frozenset(refused), missing, limit, tuple(asked), bool(_OTHER & set(toks)))

    def find(self, wish: _Wish, before: list[int] | None = None) -> Choice:
        """The photos of what a line names; `before`: items to show first when they are among them."""
        note = _short(list(wish.asked))
        if not wish.says():
            return Choice(self._photos(range(len(self.items)), wish.limit))
        if wish.missing and (not wish.known or any(w.isdigit() for w in wish.asked)):
            return Choice((), note)
        rows = [i for i, item in enumerate(self.items) if not (item.colours & wish.refused) and (not wish.of_part or (item.colours - item.main) & set(wish.of_part)) and (not wish.colours or item.main & set(wish.colours))]
        known = wish.known or (() if wish.colours or wish.of_part else wish.parts)
        if known:
            count = {i: sum(1 for _, hits in known if i in hits) for i in rows}
            best = max(count.values(), default=0)
            rows = [i for i in rows if best and count[i] == best]
            if best < sum(1 for word, _ in known if word.isdigit()) + (1 if any(not word.isdigit() for word, _ in known) else 0):
                rows = []   # "3 bhk" and nothing has both
        elif not (wish.colours or wish.of_part or wish.refused):
            rows = []   # only a part was named, and nothing has it
        if wish.colours:
            rows = self._of_colours(rows, wish.colours)
        first = [i for i in before or [] if i in rows]
        return Choice(self._photos([*first, *(i for i in rows if i not in first)], wish.limit), note)

    def _of_colours(self, rows: list[int], colours: tuple[str, ...]) -> list[int]:
        """The rows whose MAIN colour was asked for. A colour of a border or a pattern never counts; a second colour of the thing itself ("purple and gold") only where nothing has it as its first."""
        if len(colours) > 1 and (every := [i for i in rows if set(colours) <= self.items[i].main]):
            return every
        lists = [[i for i in rows if c in self.items[i].first] or [i for i in rows if c in self.items[i].main] for c in colours]
        return list(dict.fromkeys(x[n] for n in range(max(map(len, lists), default=0)) for x in lists if n < len(x)))   # "maroon and green": of both

    def _photos(self, rows: Any, limit: int) -> tuple[str, ...]:
        return tuple(self.items[i].photo for i in list(rows)[:limit])


def _short(words: list[str]) -> str:
    out = ""
    for word in dict.fromkeys(w[:24] for w in words):
        if len(out) + len(word) + 1 > 60:
            break
        out = f"{out} {word}".strip()
    return out


def choose(texts: list[str], context: list[str], items: list[dict[str, Any]], ours: Collection[str] = ()) -> Choice:
    """The photos of this turn (`texts`: the turn as each recogniser wrote it). `context`: the last lines of the call, the newest first; `ours`: those of them that the assistant said.
    What the caller names in this turn decides, in the colour they asked for just before. When the turn names nothing ("yes, send it"), the newest of these decides: an item said by its whole name, or the caller's own words.
    The assistant's other words ("we have green sarees, and ...") count only when the caller named nothing at all. Nothing named by anybody: the newest items."""
    shop = _Shop(items)
    lines = [(line in ours, shop.read(line), shop.named_in_full(line)) for line in context]
    turns = [shop.read(text) for text in texts]
    named = [wish for wish in turns if wish.says()]
    before = next((full for we, _, full in lines if (we or not ours) and full), [])   # what we just named stands first among the matching ones
    if named:
        found = [shop.find(_with_colour(wish, [w for we, w, _ in lines if not we]), before) for wish in named]
        return next((c for c in found if c.photo_ids), found[0])
    limit = min((w.limit for w in turns), default=MAX_PHOTOS)
    for n, (we, wish, full) in enumerate(lines):
        if full:
            return Choice(shop._photos(full, limit))
        if not we and wish.says():
            return shop.find(replace(_with_colour(wish, [w for them, w, _ in lines[n + 1:] if not them]), limit=limit), before)
    for we, wish, _ in lines:
        if we and wish.says() and (choice := shop.find(replace(wish, limit=limit))).photo_ids:
            return choice
    return shop.find(turns[0]) if turns else Choice()


def _with_colour(wish: _Wish, older: list[_Wish]) -> _Wish:
    """The same wish in the colour the caller asked for a moment ago, unless they named one now, refused it, or want others."""
    if wish.colours or wish.of_part or wish.other or not wish.known:
        return wish
    colours = tuple(c for c in next((w.colours for w in older if w.colours), ()) if c not in wish.refused)
    return replace(wish, colours=colours, asked=(*wish.asked, *colours)) if colours else wish


# ---- one call -------------------------------------------------------------------------------------------------------------------------------------------------
class CallSamples:
    """One incoming call's photos. `store` is the phone server's database door (InboundStore): `call_samples` and `send_call_samples`."""

    def __init__(self, store: Any, tenant_id: uuid.UUID, phone: str | None, keys: Callable[[str], tuple[dict[str, Any], dict[str, Any]] | None]) -> None:
        self._store, self._tenant, self._phone, self._keys = store, tenant_id, phone, keys
        self.on = False                       # the business chose WhatsApp, and that is known
        self.asked_for: str | None = None     # a to-do was written: the item and colour the caller asked for ("" when they named none)
        self._items: list[dict[str, Any]] = []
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

    def asked(self, texts: list[str], ours_last: str, language: str) -> str | None:
        """The text of this turn that asks for photos, or None: then nothing here acts."""
        if not self.on or language not in LINES:
            return None
        for t in texts:
            if accepts(t, ours_last) or (kind := wish(t)) == "send" or (kind == "ask" and beside(t) is None):   # ("I want to see photos, and what is the price?": the model answers and may offer the photos itself)
                return t
        return None

    def nothing_yet(self) -> bool:
        return self._said is None

    def state(self, language: str) -> str | None:
        """What really became of the photos, for "have you sent them?" and for a sentence of the model that claims more (app/telephony/photo_claims.py). None: this call cannot send any."""
        if not self.on or language not in LINES:
            return None
        if self._phone is None:
            return LINES[language]["hidden"]
        name = {None: "not_yet", "sending": "already", "slow": "slow", "greeting": "greeted"}.get(self._said, self._said)
        return LINES[language][str(name)]

    async def lines(self, texts: list[str], context: list[str], language: str, *, ask: bool = False, ours: Collection[str] = ()) -> AsyncIterator[str]:
        """What the call says to the wish, line by line. `ours`: the lines of `context` the assistant said."""
        words = LINES.get(language, LINES["en"])
        if self._phone is None:
            log.info("call_samples outcome=hidden")
            yield words["hidden"]
            return
        if ask:
            log.info("call_samples outcome=ask")
            yield words["ask"]
            return
        choice = choose(texts, context, self._items, ours)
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
