"""What a caller says that ends or changes a call, in code (job phone-calls part 3): "do not call me again", and the greeting of a voicemail or a phone menu. Plain word lists per language, matched on the lower-cased,
NFC-normalised text; a miss means the model's ordinary conversation goes on (the assistant is also told to stop when asked), a hit acts at once. The lists are data and every entry is pinned by a test."""

# ruff: noqa: E501
from __future__ import annotations

import re
import unicodedata
from contextvars import ContextVar

from app.agents.register.address import gendered_words
from app.borrowed_words import in_its_letters
from app.opening.honesty import GOODS
from app.text_rules import hindi_spellings

# RULE (28 Dec 2026): what was a "stop" before 27 Dec is never nothing now. "remove my number" and "take me off" with something else behind them than our list of people to call are asked about (_OFF_SOMETHING); only the short list of
# ordinary papers and lists below (_THEIR_PLACE) makes them nothing. tests/refusal_compare.py holds the old answers.
_OUR_LIST = r"(?:your|the|this)\s+(?:(?:call|calling|phone|telephone|contact|contacts|marketing)\s+)?(?:lists?|records?|database|systems?)\b(?!\s+(?:for|of)\b)"
_STOP_LATIN = re.compile(
    r"\b(?:(?:do not|don't|dont|never|stop)\s+(?:call|phone|ring|disturb|contact)(?:ing)?\b(?!\s+it\s+(?!again\b|any)\w)(?:\s+me)?(?:\s+again)?|stop\s+calling|"
    r"remove\s+(?:my|this)\s+(?:number|name)(?!\s+and\s+(?:write|put|add|use|give|keep)\b|\s+(?:from|off|out\s+of)\b(?!\s+" + _OUR_LIST + r"))|take\s+me\s+off(?!\s+(?:of\s+)?(?!" + _OUR_LIST + r")(?:your|the|this|that|my|our)\b)|"
    r"remove\s+(?:my|this)\s+(?:number|name)\b[^.?!]{0,80}\b(?:off|from)\s+(?:your|the)\s+(?:call|calling|phone|telephone)\s+lists?|"
    r"(?:call|phone)\s+(?:me\s+)?(?:again|back)\s+(?:never|no)|no\s+more\s+calls|(?:call|phone)\s+cheyakandi|call\s+cheyoddu|phone\s+mat\s+karo|call\s+mat\s+karo|disturb\s+mat\s+karo)\b"
)
# "take my number off your list": final only when nothing else is said (RULE of _only_refusal); every other "take my number off ..." is asked about
_OFF_OUR_LIST = re.compile(r"\b(?:take|strike)\s+(?:my|our|this)\s+(?:phone\s+|mobile\s+)?(?:number|name)\s+(?:(?:off|out\s+of)\s+(?:of\s+)?your\s+(?:lists?|records?|database|systems?)|(?:off|from|out\s+of)\s+(?:of\s+)?(?:your|the)\s+(?:call|calling|phone|telephone)\s+lists?)\b")
_OFF_SOMETHING = re.compile(r"\b(?:take|strike)\s+(?:my|our|this)\s+(?:phone\s+|mobile\s+)?(?:number|name)\s+(?:off\b(?!\s+(?:of\s+)?(?:my|our)\b|\s+(?:at|to|with|when|and)\b)|(?:from|out\s+of)\s+(?:your|the|this)\s+(?:\w+\s+)?lists?\b)|\bremove\s+(?:my|this)\s+(?:number|name)\b|\btake\s+me\s+off\b")
# the ordinary ones: a list or a paper of the shop that has nothing to do with calling, and no word of calls, offers, reminders or messages anywhere beside it. With "your" only the lists people wait or are invited on ("your order list" may
# be the one we call by). The te, hi and kn words are DRAFTS.
_WAITING = r"(?:waiting|wait|guests?|visitors?|వెయిటింగ్|గెస్ట్|वेटिंग|गेस्ट|ವೇಟಿಂಗ್|ವೈಟಿಂಗ್|ಗೆಸ್ಟ್)"
_THEIR_PLACE = (r"(?:" + _WAITING + r"|appointments?|bookings?|reservations?|queue|token|orders?|bills?|invoices?|receipts?|box|boxes|reception"
                r"|అపాయింట్\u200c?మెంట్|బుకింగ్|ఆర్డర్|బిల్లు|బిల్|अपॉइंटमेंट|बुकिंग|ऑर्डर|बिल|ಅಪಾಯಿಂಟ್\u200c?ಮೆಂಟ್|ಬುಕಿಂಗ್|ಆರ್ಡರ್|ಬಿಲ್)")
_OFF_THEIR_PLACE = re.compile(unicodedata.normalize("NFC",
    r"\b(?:remove|take|strike|delete|erase)\s+(?:me|(?:my|our|this)\s+(?:phone\s+|mobile\s+)?(?:number|name))\s+(?:off|from|out\s+of)\s+(?:of\s+)?(?:(?!(?:call|calling|phone|telephone|contact|contacts|and|but|for|lists?)\b)[\w']+\s+){0,3}?" + _THEIR_PLACE + r"\b(?:\s+lists?\b)?"
    r"|(?:(?:మీ|आपके|आपकी|आपका|ನಿಮ್ಮ|your)\s+)?" + _THEIR_PLACE + r"\s*(?:list|లిస్టు|లిస్ట్|लिस्ट|ಲಿಸ್ಟ್)?\s*(?:లో\s*నుంచి|లోంచి|నుంచి|నుండి|లో|में\s*से|से|ನಿಂದ|ಇಂದ)\s*(?:(?:నా|మా|मेरा|मेरे|हमारा|ನನ್ನ|ನಮ್ಮ)\s*)?(?:ఫోన్\s*|फोन\s*|ಫೋನ್\s*)?(?:పేరు|నంబర్|నెంబర్|नाम|नंबर|नम्बर|ಹೆಸರು|ನಂಬರ್|name|number)\s*(?:ని\s*|को\s*)?(?:తీసేయండి|తీసెయ్యండి|हटा(?:\s*(?:दो|दीजिए|दीजिये|दें)|ओ|इए)?|ತೆಗೆದುಹಾಕಿ|ತೆಗೆಯಿರಿ)"
    ))
_YOUR = re.compile(r"(?<![\w\u0900-\u0d7f])(?:your|మీ|आपके|आपकी|आपका|ನಿಮ್ಮ)(?![\w\u0900-\u0d7f])")
_OF_WAITING = re.compile(_WAITING)
_ABOUT_CONTACT = re.compile(unicodedata.normalize("NFC",
    r"\b(?:calls?|calling|phone(?!\s+number)|phoning|ring|telephone|offers?|reminders?|reminding|marketing|promotions?|promotional|adverti\w+|ads?|cards?|messages?|messaging|sms|texts?|whatsapp|updates?|notifications?|alerts?|campaigns?|deals?|spam)\b"
    r"|కాల్|కాల్స్|ఫోన్(?!\s*(?:నంబర్|నెంబర్))|ఆఫర్|రిమైండర్|మెసేజ్|మార్కెటింగ్|కార్డ్|కార్డు|వాట్సాప్|कॉल|फ़ोन|फोन(?!\s*(?:नंबर|नम्बर))|ऑफर|ऑफ़र|रिमाइंडर|मैसेज|मार्केटिंग|कार्ड|व्हाट्सएप|ಕಾಲ್|ಕರೆ|ಫೋನ್(?!\s*ನಂಬರ್)|ಆಫರ್|ರಿಮೈಂಡರ್|ಮೆಸೇಜ್|ಮಾರ್ಕೆಟಿಂಗ್|ಕಾರ್ಡ್|ವಾಟ್ಸಾಪ್"))
_CALLING_LIST = re.compile(r"\b(?:call|calling|phone|telephone)\s+lists?\b")
_STOP_INDIAN = (
    "కాల్ చేయకండి", "కాల్ చేయొద్దు", "కాల్ చెయ్యొద్దు", "ఫోన్ చేయకండి", "ఫోన్ చేయొద్దు", "మళ్ళీ కాల్ చేయకండి", "మళ్లీ కాల్ చేయకండి", "నంబర్ తీసేయండి", "డిస్టర్బ్ చేయకండి",
    "कॉल मत करो", "कॉल मत करना", "फोन मत करो", "फोन मत करना", "दोबारा कॉल मत", "दुबारा फोन मत", "दोबारा फोन मत", "दुबारा कॉल मत", "नंबर हटा", "परेशान मत करो", "कॉल नहीं करना",
    "ಕಾಲ್ ಮಾಡಬೇಡಿ", "ಫೋನ್ ಮಾಡಬೇಡಿ", "ಮತ್ತೆ ಕಾಲ್ ಮಾಡಬೇಡಿ", "ನಂಬರ್ ತೆಗೆದುಹಾಕಿ", "ತೊಂದರೆ ಕೊಡಬೇಡಿ",
    "அழைக்காதீர்கள்", "போன் பண்ணாதீங்க", "கால் பண்ணாதீங்க", "மீண்டும் அழைக்காதீர்கள்", "நம்பரை நீக்குங்க",
    "വിളിക്കരുത്", "വിളിക്കല്ലേ", "ഫോൺ ചെയ്യരുത്", "നമ്പർ ഒഴിവാക്കൂ",
    "कॉल करू नका", "फोन करू नका", "पुन्हा कॉल करू नका", "पुन्हा फोन करू नका", "नंबर काढून टाका", "त्रास देऊ नका",   # Marathi (job M1, drafts)
)
# the way it is said and written on calls, "call" in English letters inside Telugu (30 Nov 2026) ...
_STOP_MIXED = re.compile(r"(?:call|phone|కాల్|ఫోన్)\s*(?:చేయొద్దు|చెయ్యొద్దు|చేయద్దు|చేయవద్దు|చేయకండి|చెయ్యకండి)")
# the polite forms of the same request (8 Dec 2026: "मत कीजिए" and "मत करें" were not heard). With a word for "later" beside them they are asked about once, never taken as "never again"
_STOP_POLITE = re.compile(r"(?:कॉल|फोन|\bcall|\bphone)\s*(?:मत\s*(?:कीजिए|कीजिये|करिए|करिये|करें)|mat\s+(?:karna|kijiye|kariye|karein|karen)\b)")
# Other ways of saying "don't call" in Telugu, Kannada, Tamil and Malayalam (8 Dec 2026). DRAFTS: no native speaker has read them, so a match alone is only ASKED about once ("shall we not call you again?");
# with a total refusal in the same breath ("I don't want anything") it is "stop". With a word for "now" or "later" they are not matched at all. Deliberately not matched: "without calling" (కాల్ చేయకుండా), "who did not call" (பண்ணாத), "shouldn't you call?" (വിളിക്കണ്ടേ).
_STOP_DRAFT = re.compile(
    r"(?:కాల్|ఫోన్|ఫోను|call|phone)\s*(?:చేయ|చెయ్య|చెయ్)(?:ొద్ద|ద్ద|వద్ద|వలద|కండి|కూడద|కు(?!ం))"
    r"|(?:ಕಾಲ್|ಫೋನ್|ಫೋನು|(?<![\u0c80-\u0cff])ಕರೆ|call|phone)\s*(?:ಮಾಡಬೇಡ|ಮಾಡ್ಬೇಡ|ಮಾಡಬಾರದ|ಮಾಡ್ಬಾರದ|ಮಾಡಬಾರ್ದ)"
    r"|(?:(?:கால்|போன்|call|phone)\s*(?:பண்ணா|செய்யா)|கூப்பிடா|அழைக்கா)(?:தீங்க|தீர்|திங்க|தே)"
    r"|(?:கால்|போன்)\s*(?:பண்ண|செய்ய)க்\s*கூடாது"
    r"|(?:கூப்பிட|அழைக்க)\s*வேண்டாம்"
    r"|(?:വിളിക്ക|(?:കോൾ|ഫോൺ|call|phone)\s*ചെയ്യ)(?:രുത|ല്ലേ|(?:േ)?ണ്ട(?![േതിാ]))"
    r"|വിളിക്കാൻ\s*പാടില്ല"
)
# "please don't ever call me", "I told you not to call me", "nobody should call me", "stop these calls" (24 Dec 2026). Only these words may stand between the "not" and the call: "don't forget to call me", "why don't you call me" and
# "I don't have your phone number" are not refusals. With a word for "now" or "later" they are asked about.
_STOP_WIDE = re.compile(
    r"\b(?:do\s+not|don't|dont|never|stop)[\s,]+(?:(?:ever|please|again|keep|to|bother|dare|you\s+(?:ever|dare))[\s,]+){0,3}(?:call|phone|ring|contact|disturb)(?:ing)?\b(?!\s+you\b|\s+it\s+(?!again\b|any)\w)"
    r"|\bnot\s+to\s+(?:ever\s+)?(?:call|phone|ring|contact|disturb)(?=\s+(?:me|us|again|here|on|any\s?more)\b|\s*(?:$|[,.!?]))"
    r"|\b(?:nobody|no\s?one|none\s+of\s+you)\s+(?:(?:should|must|may|can|is\s+to|ever)\s+){0,2}(?:call|phone|ring)\b|\b(?:should|must)\s*(?:not|n't)\s+(?:ever\s+|be\s+)?(?:call|phone|ring)(?:ing)?\s+me\b"
    r"|\b(?:please|pls|plz|kindly)\s+not\s+(?:to\s+)?(?:call|phone|ring)\b|\b(?:call|phone|ring)\s+me\s+never\b|\bstop\s+(?:all\s+)?(?:these\s+|the\s+|your\s+|this\s+)?(?:phone\s+)?calls\b"
    r"|(?:call|phone|कॉल|फोन)\s*करना\s*बंद\s*(?:करो|करें|कीजिए|कीजिये|करिए|करिये|कर\s*(?:दो|दीजिए|दीजिये|दें))|\b(?:call|phone)\s+karna\s+band\s+(?:karo|karein|kijiye|kariye|kar\s+(?:do|dijiye))\b"
)
# complaints and softer or drafted ways to say it: ASKED about once, never final by themselves
_COMPLAINT = re.compile(
    r"\bif\s+(?:you|they)\s+(?:ever\s+)?(?:call|phone|ring)\b.*\b(?:complain\w*|police|sue|legal|court|i(?:\s+will|\s+shall|\'ll|\s+am\s+going\s+to)\s+(?:(?:surely|definitely|also|just)\s+)?(?:report|block|file\s+(?:a\s+)?(?:police\s+)?report))\b|\b(?:complain|complaint|police|sue|court|i(?:\s+will|\s+shall|\'ll|\s+am\s+going\s+to)\s+(?:(?:surely|definitely|also|just)\s+)?(?:report|block|file\s+(?:a\s+)?(?:police\s+)?report))\b.*\bif\s+(?:you|they)\s+(?:ever\s+)?(?:call|phone|ring)\b"
    r"|(?<!why )\b(?:do\s+not|don't|dont|never|nobody|no\s?one)(?:\s+(?!(?:forget|hesitate|worry|mind|know|have|understand|please|can|cannot|can't|hear|just)\b)[\w']+){1,5}\s+(?:call|phone|ring)(?:ing)?\s+me\b"
    r"|\b(?:quit|avoid|stop\s+(?:this|the|your|all))\s+(?:this\s+)?(?:calling|phoning)\b|\bno\s+(?:more\s+)?calls?\s+please\b|^\W*not\s+(?:call|phone|ring)\b"
    r"|\b(?:enough|fed\s+up|tired|sick)\s+(?:(?:with|of)\s+)?(?:(?:(?:the|these|those|your|all|this|so\s+many|such)\s+){0,2}(?:phone\s+)?calls|your\s+(?:constant\s+)?calling)\b(?!\s+(?:you|your)\b)"
    r"|(?:call|phone|కాల్|ఫోన్|ఫోను)\s*(?:చేస్తే|చేశారంటే|చేసారంటే|చేస్తే\s*మాత్రం).*(?:పోలీస|police|(?:కంప్లైంట్|కేసు|రిపోర్ట్|బ్లాక్|complaint|case|report|block)\s*(?:ఇస్తా|చేస్తా|పెడతా|వేస్తా|కొడతా)(?!రా|రు))|(?:call|phone|कॉल|फोन)\s*(?:किया|करोगे|करेंगे|करी|की|आया)\s*तो.*(?:पुलिस|police|(?:शिकायत|कंप्लेंट|रिपोर्ट|ब्लॉक|complaint|report|block)\s*(?:दर्ज\s*)?(?:करूँग|करूंग|करेंग|कर\s*दूँग|कर\s*दूंग|कर\s*देंग))"
    r"|(?:call|phone|ಕಾಲ್|ಫೋನ್|ಕರೆ)\s*(?:ಮಾಡಿದ್ರೆ|ಮಾಡಿದರೆ).*(?:ಪೊಲೀಸ|ಪೋಲೀಸ|police|(?:ಕಂಪ್ಲೇಂಟ್|ದೂರು|ರಿಪೋರ್ಟ್|ಬ್ಲಾಕ್|complaint|report|block)\s*(?:ಮಾಡ್ತೀ|ಮಾಡುತ್ತೇ|ಮಾಡ್ತೇ|ಕೊಡ್ತೀ|ಕೊಡುತ್ತೇ|ಕೊಡ್ತೇ)(?!ರಾ|ರಿ))|\b(?:call|phone)\s+(?:che?ste|chesthe|kiya\s+to|karoge\s+to|madidre|maadidre)\b.*\b(?:police|(?:complaint|report|block|case)\s+(?:chesta|chestha|ista|istha|pedata|pedtha|karunga|karungi|karenge|madtini|maadtini|kodtini))\b"
    r"|\bremove\s+me\b|\b(?:call|phone)\s+(?:me\s+)?less\b|\b(?:less|fewer|no)\s+calls\b|\bcall\s+off\s+(?:these|the|your|all)\s+(?:phone\s+)?call(?:s|ing)\b|\bneed\s*(?:not|n't)\s+(?:call|phone)\b|\bcan\s+you\s+not\s+(?:call|phone)\b"
    r"|(?:call|phone|कॉल|फोन)\s*(?:नहीं|नही|ना|न)\s*(?:करो|करें|कीजिए|कीजिये|करिए|करिये)|\b(?:call|phone)\s+(?:nahin?|na|mat)\s+(?:karo|karein|kijiye|kariye|karna)\b"
    r"|(?:call|phone|కాల్(?:స్)?|ఫోన్|ఫోను)\s*(?:చేయడం|చెయ్యడం|చేయటం)\s*(?:ఆప|మాన)|\b(?:call|phone)\s+(?:che(?:y|yy)(?:oddu|addu|avaddu|akandi|akudadu)|vadd?h?u)\b"
    r"|(?:call|phone|ಕಾಲ್|ಫೋನ್|ಕರೆ)\s*(?:ಮಾಡುವುದನ್ನು|ಮಾಡುವುದು|ಮಾಡೋದನ್ನು|ಮಾಡೋದು|ಮಾಡೋದನ್ನ)\s*(?:ನಿಲ್ಲಿಸ|ಬಿಡಿ|ಬಿಟ್ಟು)|\b(?:call|phone)\s+(?:ma+da?be+di?|beda)\b"
)
# "delete my number": asked about, unless a real new number is named ("I gave a wrong one, the new one is ..."): then it is a correction
_DELETE_ME = re.compile(
    r"\b(?:delete|erase)\s+(?:my|this)\s+(?:phone\s+|mobile\s+)?(?:number|name|contact)\b"
    r"|(?:నంబర్|నెంబర్|number)\s*(?:ని\s*)?(?:డిలీట్|delete)\s*(?:చేయండి|చెయ్యండి|చేసేయండి)|(?:नंबर|number)\s*(?:डिलीट|delete)\s*(?:कर|करो)|(?:ನಂಬರ್|number)\s*(?:ಡಿಲೀಟ್|delete)\s*ಮಾಡ|\bnumber\s+delete\s+(?:kar|che(?:y|s)|ma+di)"
)
_ANOTHER_NUMBER = re.compile(
    r"\b(?:new|naya|kotta|kottha|hosa)\s+(?:(?:phone|mobile)\s+)?number\b|\bnew\s+one\s+is\b|\bgave\s+(?:you\s+)?(?:a|the)\s+wrong\s+(?:one|number)\b|\bnumber\s+(?:is\s+|has\s+|was\s+)?changed\b|\bchanged\s+my\s+(?:phone\s+|mobile\s+)?number\b"
    r"|కొత్త\s*(?:నంబర్|నెంబర్|number)|(?:नया|नये|नए)\s*(?:नंबर|नम्बर|number)|ಹೊಸ\s*(?:ನಂಬರ್|ನಂಬರು|number)"
)
# "I never gave you my number", "I am going to report you", "report chesthanu", "block kar dunga": asked about, without any "if you call me"
_THREAT = re.compile(
    r"\bnever\s+gave\s+(?:you\s+my\s+(?:phone\s+|mobile\s+)?number|my\s+(?:phone\s+|mobile\s+)?number\s+to\s+you)\b|^\W*i\s+never\s+gave\s+it\s+to\s+you\W*$"
    # the object ends there: "I will block you two rooms" and "I will report you the reading" are not threats; nor is "I will report you to the manager", which is about the shop
    r"|\bi(?:\s+will|\s+shall|'ll|\s+am\s+going\s+to|'m\s+going\s+to|\s+am\s+gonna|'m\s+gonna)\s+(?:(?:surely|definitely|also|just)\s+)?(?!report\s+you\s+to\s+(?:the|your)\s+manager\b(?![^.!?]*\b(?:police|cops|courts?|cyber\w*|consumer|lawyers?|authorit(?:y|ies)|trai)\b))(?:report|block)\s+(?:you|(?:this|your)\s+number)(?=\s*(?:$|[,.!?]|(?:right\s+)?now\b|today\b|if\b|to\b))"
    # with no object it can be a room, a date or a lab report: only when it is all that was said
    r"|^\W*(?:(?:report|block)\s+(?:chest(?:h)?a(?:nu|mu)?|cheyistha(?:nu)?|kar\s*(?:doo?n?g[ai]|du?ng[ai]|denge)|karoo?ng[ai]|karung[ai]|karenge|madta?ini|maadtini|madthini)"
    r"|(?:రిపోర్ట్|బ్లాక్)\s*(?:చేస్తా|కొడతా)(?:ను|ము|మ్)?|(?:रिपोर्ट|ब्लॉक)\s*(?:करूँग|करूंग|करेंग|कर\s*दूँग|कर\s*दूंग|कर\s*देंग)[ाीे]|(?:ರಿಪೋರ್ಟ್|ಬ್ಲಾಕ್)\s*(?:ಮಾಡ್ತೀನಿ|ಮಾಡ್ತೀವಿ|ಮಾಡುತ್ತೇನೆ|ಮಾಡುತ್ತೇವೆ|ಮಾಡ್ತೇನೆ|ಮಾಡ್ತೇವೆ))\W*$"
)
# "who gave you my number?": a question, answered with what is known and the offer not to call again; no refusal by itself. The Indian word lists are drafts, not read by a native speaker.
_WHOSE_NUMBER = re.compile(
    # about a phone number ("this number of sarees", "number plate" are not)
    r"\b(?:who\s+(?:has\s+given|gave)\s+(?:you\s+(?:my\s+contact(?!\s+(?:person|name))|(?:my|this)\s+(?:phone\s+|mobile\s+)?number)|(?:my|this)\s+(?:phone\s+|mobile\s+)?number\s+to\s+you)|(?:where|how)\s+(?:did\s+)?you\s+(?:get|got|find|found)\s+(?:my|this)\s+(?:phone\s+|mobile\s+)?number|(?:why|how)\s+do\s+you\s+have\s+my\s+(?:phone\s+|mobile\s+)?number)\b(?!\s+(?:of|for|plates?)\b)"
    r"|\bmera\s+(?:phone\s+)?number\s+(?:(?:aapko|aap\s+ko|tumhen?|tumko)\s+)?(?:kisne\s+(?:diya|di|de\s+diya)|kaha+n?\s+se\s+mila|kaise\s+mila)\b|\bkisne\s+(?:diya|di)\s+(?:(?:aapko|aap\s+ko|tumhen?|tumko)\s+)?mera\s+(?:phone\s+)?number\b"
    r"|\bna+\s+(?:phone\s+)?(?:number|nambar)\s+(?:(?:meeku|miku|neeku)\s+)?(?:evaru\s*i(?:ch)?cha+ru|evari?chcha+ru)\b|\bnanna\s+(?:phone\s+)?number\s+(?:(?:nimage|nimge)\s+)?ya+ru\s+kott(?:aru|ru)\b"
    r"|(?<![\u0c00-\u0c7f])నా\s*(?:ఫోన్\s*|మొబైల్\s*|phone\s*|mobile\s*)?(?:నంబర్|నెంబర్|number)\s*(?:(?:మీకు|నీకు)\s*)?(?:(?:(?:ఎవరు\s*ఇచ్చా|ఎవరిచ్చా)|(?:మీకెవరు\s*ఇచ్చా|మీకెవరిచ్చా))ర(?:ు|ండి|ండీ)|ఎక్కడిది|ఎలా\s*(?:వచ్చింది|దొరికింది|తెలుసు)|ఎక్కడ(?:ి\s*నుంచి|\s*నుంచి)?\s*(?:వచ్చింది|దొరికింది))(?![\u0c00-\u0c7f])"
    # "this number" and "our number" only with "you" in it: "where did this number come from?" can be a token or a bill
    r"|(?<![\u0c00-\u0c7f])(?:ఈ|మా)\s*(?:ఫోన్\s*|మొబైల్\s*|phone\s*|mobile\s*)?(?:నంబర్|నెంబర్|number)\s*(?:మీకు\s*(?:ఎవరు\s*ఇచ్చా|ఎవరిచ్చా)|(?:మీకెవరు\s*ఇచ్చా|మీకెవరిచ్చా))ర(?:ు|ండి|ండీ)(?![\u0c00-\u0c7f])"
    r"|(?:मेरा|मेरे)\s+(?:फोन\s*|phone\s*|मोबाइल\s*|mobile\s*)?(?:नंबर|नम्बर|number)\s*(?:(?:आपको|आप\s+को|तुम्हें|तुम्हे|तुमको|आपके\s+पास|तुम्हारे\s+पास)\s*)?(?:कैसे\s*(?:आया|मिला)|किसने\s*(?:दिया|दे\s*दिया)|(?:कहाँ|कहां|किधर)\s*से\s*(?:आया|मिला|लाए|लाये))|(?:ये|यह)\s+(?:फोन\s*|phone\s*|मोबाइल\s*|mobile\s*)?(?:नंबर|नम्बर|number)\s*(?:आपको|आप\s+को|तुम्हें|तुम्हे|तुमको|आपके\s+पास|तुम्हारे\s+पास)\s*(?:कैसे\s*(?:आया|मिला)|किसने\s*(?:दिया|दे\s*दिया)|(?:कहाँ|कहां|किधर)\s*से\s*(?:आया|मिला|लाए|लाये))|किसने\s*दिया\s*(?:(?:आपको|तुम्हें|तुमको)\s*)?मेरा\s*(?:फोन\s*|phone\s*|मोबाइल\s*|mobile\s*)?(?:नंबर|नम्बर|number)"
    r"|ನನ್ನ\s*(?:ಫೋನ್\s*|ಮೊಬೈಲ್\s*|phone\s*|mobile\s*)?(?:ನಂಬರ್|ನಂಬರು|number)\s*(?:(?:ನಿಮಗೆ|ನಿಮ್ಗೆ|ನಿನಗೆ)\s*)?(?:ಯಾರು\s*ಕೊಟ್(?:ಟ|ರು)|(?:ಎಲ್ಲಿಂದ|ಎಲ್ಲಿ|ಹೇಗೆ)\s*ಸಿಕ್(?:ಕಿ|ಕ್|ತ))|ಈ\s*(?:ಫೋನ್\s*|ಮೊಬೈಲ್\s*|phone\s*|mobile\s*)?(?:ನಂಬರ್|ನಂಬರು|number)\s*(?:ನಿಮಗೆ|ನಿಮ್ಗೆ|ನಿನಗೆ)\s*(?:ಯಾರು\s*ಕೊಟ್(?:ಟ|ರು)|(?:ಎಲ್ಲಿಂದ|ಎಲ್ಲಿ|ಹೇಗೆ)\s*ಸಿಕ್(?:ಕಿ|ಕ್|ತ))"
)
# "don't call it ...": the recogniser's way of writing "don't call, it is late" too, so it is always asked about, unless a name for goods follows ("don't call it silk if it is cotton")
_CALL_IT = re.compile(r"\b(?:do\s+not|don't|dont|never|stop|not\s+to)\s+(?:\w+\s+){0,2}?(?:call|phone|ring|contact|disturb)(?:ing)?\s+it\s+(?!again\b|any)(?!(?:a\s+|an\s+|real\s+)?" + GOODS + r")\w")
_NOT_NOW = ("ఇప్పుడు", "ఇప్పుడే", "తర్వాత", "తరువాత", "తరవాత", "later")   # ... but "not now, call later" is not "never again"
_VOICEMAIL_LATIN = re.compile(
    r"\b(?:leave\s+(?:a|your)\s+message|after\s+the\s+(?:tone|beep)|at\s+the\s+(?:tone|beep)|voice\s?mail|mail\s?box|(?:is|are)\s+(?:not\s+available|unavailable|switched\s+off|out\s+of\s+(?:coverage|reach))|"
    r"(?:number|subscriber)\s+you\s+(?:have\s+)?(?:dialled|dialed|called)|cannot\s+be\s+reached|not\s+reachable|please\s+record)\b"
)
_VOICEMAIL_INDIAN = (
    "బీప్ శబ్దం", "మీరు డయల్ చేసిన", "అందుబాటులో లేరు", "స్విచ్ ఆఫ్", "సందేశం వదలండి",
    "आपके द्वारा डायल किया गया", "उपलब्ध नहीं है", "स्विच ऑफ", "बीप के बाद", "संदेश छोड़ें", "पहुँच से बाहर",
    "ನೀವು ಡಯಲ್ ಮಾಡಿದ", "ಲಭ್ಯವಿಲ್ಲ", "ಸ್ವಿಚ್ ಆಫ್", "ಸಂದೇಶ ಬಿಡಿ",
    "நீங்கள் அழைத்த", "தொடர்பு கொள்ள முடியவில்லை", "ஸ்விட்ச் ஆஃப்", "ബീപ്പ്", "നിങ്ങൾ വിളിച്ച", "ലഭ്യമല്ല",
    "तुम्ही डायल केलेला", "उपलब्ध नाही", "संदेश ठेवा", "बीपनंतर", "संपर्क क्षेत्राबाहेर",   # Marathi (job M1, drafts; "स्विच ऑफ" is already above)
    # 3 Dec 2026 (the third Bhavani call): an ENGLISH recording that the recogniser wrote in Telugu or Hindi letters ("అట్ ద టోన్, ప్లీజ్ రెకార్డ్ యువర్ మెసేజ్ ... వాయిస్ మెయిల్") was not seen as a mailbox
    "అట్ ద టోన్", "ఆఫ్టర్ ద టోన్", "ఆఫ్టర్ ద బీప్", "రెకార్డ్ యువర్ మెసేజ్", "రికార్డ్ యువర్ మెసేజ్", "లీవ్ ఎ మెసేజ్", "లీవ్ యువర్ మెసేజ్", "వాయిస్ మెయిల్", "వాయిస్‌మెయిల్", "నాట్ అవైలబుల్", "నాట్ రీచబుల్", "స్విచ్డ్ ఆఫ్",
    "एट द टोन", "आफ्टर द बीप", "रिकॉर्ड योर मैसेज", "लीव अ मैसेज", "वॉइस मेल", "वॉयस मेल", "नॉट अवेलेबल", "नॉट रीचेबल",
)
# "let me talk to a person" (owner, 5 Nov 2026; calls-like-a-pro part 4): the caller asks for a human, the owner or the manager; the call hands over (the team calls back)
_PERSON_LATIN = re.compile(
    r"\b(?:(?:talk|speak)\s+(?:to|with)\s+(?:a\s+|some\s?one\s+|an?\s+)?(?:real\s+)?(?:person|human|someone|somebody|owner|manager|staff|team|boss|sales\s?person)|"
    r"(?:connect|transfer|put)\s+me\s+(?:to|through|with)|(?:i\s+want|give\s+me|get\s+me)\s+(?:a\s+|the\s+)?(?:person|human|owner|manager)|"
    r"(?:manager|owner)\s+(?:ki|ko)\s+(?:phone|call)|(?:manager|owner|insaan)\s+se\s+baat|manishi\s+tho\s+matladali)\b"
)
# "someone from the team" (1 Dec 2026): the answer to "are you an AI?" invites exactly these words, and nothing but the lists here puts a call on "Needs you" as a request for a person.
# Strict on purpose: a hit ends the call. It must be a wish or a request ("I need to talk to the team"), never "I'll talk to my team and tell you". Drafts: no native speaker has read the Indian lines.
_TEAM_LATIN = re.compile(
    r"\b(?:i\s+want|i\s+need|i'?d\s+like|i\s+would\s+like|can\s+i\s+get|get\s+me|give\s+me|can\s+i\s+have)\s+(?:some\s?one|somebody|anyone|a\s+person)\s+(?:from|in|on)\s+(?:the|your)\s+team\b|"
    r"\b(?:some\s?one|somebody|anyone)\s+(?:from|in|on)\s+(?:the|your)\s+team(?=\s*(?:$|[.!?]|,?\s*please\b))|"
    r"\b(?:can|could|will|ask)\s+(?:some\s?one|somebody)\s+(?:from|in|on)\s+(?:the|your)\s+team\s+(?:to\s+)?(?:please\s+)?(?:call|phone|talk|speak|contact)\b|"
    r"\b(?:talk|speak)\s+(?:to|with)\s+(?:the\s+team|your\s+team|(?:some\s?one|somebody|anyone)\s+(?:from|in|on)\s+(?:the|your)\s+team)\b|"
    r"\bteam\s+(?:se\s+baat\s+(?:karni|karna|karwa)|tho\s+ma+tla+da(?:li|laali)\b)"
)
_TEAM_INDIAN_SOURCE = (
    # Telugu: "team తో మాట్లాడాలి", "team లో ఎవరితోనైనా మాట్లాడాలి", "ఎవరితోనైనా మాట్లాడాలి", "మీ team వాళ్ళని call చేయమనండి"
    r"(?:team|టీమ్|టీం)\s*(?:(?:లో|లోని)\s*(?:ఎవరి(?:తో(?:నైనా)?)?|ఎవరితోనైనా|ఒకరితో)|(?:వాళ్ళ|వాళ్ల|వారి)?\s*తో)\s*(?:నేను\s*)?మాట్లాడాలి|ఎవరితోనైనా\s*మాట్లాడాలి|"
    r"(?:team|టీమ్|టీం)[^.?!।]{0,25}?(?:call|కాల్|ఫోన్)\s*(?:చేయమనండి|చెయ్యమనండి|చేయమని\s*చెప్పండి)|"
    # Hindi
    r"(?:team|टीम)\s*(?:(?:के|में\s+से)\s+(?:किसी(?:\s+(?:व्यक्ति|आदमी))?|कोई)\s*)?से\s+(?:मुझे\s+)?बात\s+(?:करनी|करना|करवा|करा)|(?<![ऀ-ॿ])किसी\s+से\s+बात\s+(?:करनी\s+है|करना\s+है|करवा|करा)|"
    # Kannada, Tamil, Malayalam, Marathi, Bengali
    r"(?:team|ಟೀಮ್|ತಂಡ)\s*(?:ನವರ|ದವರ|ನ)?\s*ಜೊತೆ\s*(?:ಮಾತಾಡಬೇಕು|ಮಾತನಾಡಬೇಕು)|"
    r"(?:(?:team|டீம்)\s*(?:கிட்ட|கூட|இடம்|உடன்)|குழுவில்\s*(?:ஒருவருடன்|யாரிடமாவது)|குழுவுடன்)\s*(?:பேசணும்|பேச\s*வேண்டும்|பேசனும்)|"
    r"(?:(?:team|ടീമ?)\s*(?:നോട്|-?നോട്)|ടീമിനോട്|ടീമിലെ\s*(?:ഒരാളോട്|ആരോടെങ്കിലും))\s*സംസാരിക്കണം|"
    r"(?:team|टीम)\s*(?:शी|मधील\s+कोणाशी(?:तरी)?|मधल्या\s+कोणाशी(?:तरी)?)\s*(?:मला\s+)?बोलाय[चच]|"
    r"(?:টিমের\s*(?:কারও|কারো)\s*(?:সঙ্গে|সাথে)|টিমের\s*(?:সঙ্গে|সাথে))\s*কথা\s*বলতে\s*চাই"
)
_TEAM_INDIAN = re.compile(unicodedata.normalize("NFC", _TEAM_INDIAN_SOURCE))
# the caller's own people ("I need to talk to our team first"), or "no need": not a request to us
_NOT_OURS = re.compile(r"(?<![^\s,])(?:మా|నా|ನಮ್ಮ|ನನ್ನ|எங்க(?:ள்)?|என்|ഞങ്ങളുടെ|എന്റെ|मेरी|मेरे|हमारी|हमारे|अपनी|अपने|आमच्या|माझ्या|আমার|আমাদের|my|our|meri|mere|hamari|apni|maa|naa)(?![^\s])|"
                       r"ఇంట్లో|घर\s+(?:पर|में)|\b(?:don'?t|do\s+not|no\s+need\s+to|not)\s+(?:want|need|have)?\b")
_PERSON_INDIAN = (
    "మనిషితో మాట్లాడాలి", "మనిషితో మాట్లాడతాను", "ఓనర్ తో మాట్లాడాలి", "ఓనర్‌తో మాట్లాడాలి", "మేనేజర్ తో మాట్లాడాలి", "మేనేజర్‌తో మాట్లాడాలి", "ఎవరైనా మనిషి", "మీ ఓనర్ కి ఇవ్వండి",
    "किसी इंसान से बात", "इंसान से बात", "मैनेजर से बात", "मालिक से बात", "ओनर से बात", "किसी आदमी से बात",
    "ಮನುಷ್ಯರ ಜೊತೆ ಮಾತಾಡ", "ಮ್ಯಾನೇಜರ್ ಜೊತೆ ಮಾತಾಡ", "ಮಾಲೀಕರ ಜೊತೆ ಮಾತಾಡ", "ಓನರ್ ಜೊತೆ ಮಾತಾಡ",
    "மனிதரிடம் பேச", "மேனேஜரிடம் பேச", "ஓனரிடம் பேச", "മനുഷ്യനോട് സംസാരിക്കണം", "മാനേജരോട് സംസാരിക്കണം",
    "माणसाशी बोल", "मॅनेजरशी बोल", "मालकाशी बोल", "ओनरशी बोल",   # Marathi (job M1, drafts): "माणसाशी बोलायचं आहे", "मॅनेजरशी बोलायचं आहे" ...
)
# the same wish as a question, or "have me talked to": "మీ మేనేజర్ తో మాట్లాడొచ్చా?", "मालिक से मेरी बात करवा दो" (27 Dec 2026)
_PERSON_WISH = re.compile(unicodedata.normalize("NFC",
    r"(?:ఓనర్|మేనేజర్|మనిషి)\s*(?:గారి\s*)?తో\s*(?:నేను\s*|ఒకసారి\s*)*(?:మాట్లాడొచ్చా|మాట్లాడవచ్చా|మాట్లాడచ్చా|మాట్లాడించండి|మాట్లాడించగలరా|మాట్లాడిస్తారా)(?![\u0c00-\u0c7f])"
    r"|(?<![\u0900-\u097f])(?:मालिक|ओनर|मैनेजर|इंसान|आदमी)\s+(?:जी\s+)?से\s+(?:एक\s+बार\s+)?(?:मेरी|मेरा|हमारी)\s+(?:एक\s+बार\s+)?बात\s+(?:(?:करवा|करा)\s*(?:दो|दीजिए|दीजिये|दीजिएगा|दें|दे|सकते|सकती|सकोगे|सकेंगे|देंगे|देंगी|दोगे)|(?:करवा|करा)(?:इए|इये|इएगा|ओ|एं|एँ)|हो\s+सकती|हो\s+सकेगी|हो\s+पाएगी)(?![\u0900-\u097f])"))
# ... unless the rest of the sentence takes it back, tells of it, or is about somebody's words ("... अनलेदु": "I did not say so")
_WISH_UNDONE = re.compile(unicodedata.normalize("NFC",
    r"\b(?:no|not|nahin?|mat|need|said|don'?t|didn'?t|vaddu|ledu|zaroorat|jarurat)\b|వద్ద|లేదు|లేను|లేదండి|కాదు|అక్కర|అవసరం|అనలే|అన్నా|(?<![\u0c00-\u0c7f])అని(?![\u0c00-\u0c7f])|అడిగా|చెప్పా|నిన్న"
    r"|(?<![\u0900-\u097f])(?:नहीं|नही|न|ना|मत|थी|था|थे|कहा|बोला|चुकी|गई|गयी)(?![\u0900-\u097f])|ज\u093c?रूरत"))
_HAVE_ME_TALK = re.compile(r"(?:मेरी|मेरा|हमारी)(?=\s+(?:एक\s+बार\s+)?बात)")   # (the wish's own "my", not "my manager")
_REAL_PERSON = re.compile(r"\b(?:real|actual)\s+(?:person|human)\b")   # "a real person": a request, unless it is the identity question ("are you a real person?")
_ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍⁠﻿"))


# Malayalam final letters typed the older way (letter + virama + joiner) are the same as the single letter: ഫോണ്‍ is ഫോൺ
_CHILLU = tuple((letter + "\u0d4d\u200d", single) for letter, single in (("\u0d23", "\u0d7a"), ("\u0d28", "\u0d7b"), ("\u0d30", "\u0d7c"), ("\u0d32", "\u0d7d"), ("\u0d33", "\u0d7e"), ("\u0d15", "\u0d7f")))


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFC", text)
    for older, single in _CHILLU:
        t = t.replace(older, single)
    return t.translate(_ZERO_WIDTH).replace("’", "'").lower()


def stop_requested(text: str) -> bool:
    """The caller asks not to be called again."""
    return refusal_kind(text) == "stop"


# ---- the safe side wins (30 Nov 2026) ----------------------------------------------------------------------------------------------------------
# The recogniser can turn "do NOT call again" into "call again" (one syllable). So a total refusal ("I don't want anything") said in the same breath as any word for calling counts as "do not call",
# and any weaker mix of a refusal and calling is asked about once. Every language the assistant speaks.
_TOTAL_REFUSAL = (
    r"నాకు?\s*(?:ఏ(?:మీ|మి|వీ|వి)?\s*|ఇక\s*)?వద్ద", r"నాకే(?:మీ|మి|వీ|వి)\s*వద్ద", r"నాకు\s*అక్కర్లేదు",
    r"\bnaaku?\s+(?:emi\s+|em\s+|evi\s+)?vadd",
    r"(?:मुझे\s+)?कुछ\s+(?:भी\s+)?नहीं\s+चाहिए", r"मुझे\s+नहीं\s+चाहिए", r"\bkuch\s+(?:bhi\s+)?nahin?\s+chahiye\b",
    r"\bnot\s+interested\b", r"\b(?:don't|dont|do\s+not)\s+(?:want|need)\s+(?:anything|any\s+of\s+(?:this|it))\b",
    r"ನನಗೆ\s*(?:ಏನೂ\s*)?(?:ಬೇಡ|ಬೇಕಾಗಿಲ್ಲ)", r"எனக்கு\s*(?:எதுவும்\s*|ஒன்றும்\s*)?(?:வேண்டாம்|தேவையில்லை)", r"எனக்குத்\s*தேவையில்லை",
    r"എനിക്ക്\s*(?:ഒന്നും\s*)?(?:വേണ്ട|ആവശ്യമില്ല)", r"मला\s*(?:काही\s*)?नको",
)
_REFUSAL = (
    r"వద్దు|వద్దండి|వద్దండీ|అక్కర్లేదు|అవసరం\s*లేదు", r"नहीं\s+चाहिए|ज़रूरत\s+नहीं|जरूरत\s+नहीं", r"\bnot\s+interested\b|\bno\s+need\b|\b(?:don't|dont|do\s+not)\s+(?:want|need)\b",
    r"ಬೇಡ|ಬೇಕಾಗಿಲ್ಲ", r"வேண்டாம்|தேவையில்லை", r"വേണ്ട|ആവശ്യമില്ല", r"नको|गरज\s+नाही",
)
_CALLING = r"\bcall|\bphone|\bring\b|కాల్|ఫోన్|कॉल|फोन|ಕಾಲ್|ಫೋನ್|கால்|போன்|அழை|കോൾ|ഫോൺ|വിളി"
_LATER = r"\b(?:later|tomorrow|evening|morning|afterwards|after|now|today|busy)\b|తర్వాత|తరువాత|తరవాత|రేపు|సాయంత్రం|ఇప్పుడు|अभी|बाद\s+में|कल|शाम|ನಂತರ|ನಾಳೆ|ಈಗ|அப்புறம்|நாளை|பிறகு|இப்போ|പിന്നെ|നാളെ|ഇപ്പോൾ|नंतर|उद्या|आत्ता"
_TOTAL_RE, _REFUSAL_RE = re.compile("|".join(_TOTAL_REFUSAL)), re.compile("|".join(_REFUSAL))
_CALLING_RE, _LATER_RE = re.compile(_CALLING), re.compile(_LATER)
# the assistant's own words that promise no more calls: what it said must be what is recorded
_WONT_CALL = re.compile(
    r"\b(?:we|i)(?:\s+will\s+not|\s+won't|\s+shall\s+not|'ll\s+not|\s+will\s+never)\s+(?:call|phone|ring|disturb|contact)\s+(?:you\b)?"
    r"|(?:call|phone|కాల్|ఫోన్|ఫోను)\s*(?:చేయం|చేయము|చెయ్యం|చెయ్యము|చేయను|చెయ్యను|చేయమండీ|చేయమండి)(?![\u0C00-\u0C7F])"
    r"|(?:call|phone|कॉल|फोन)\s*(?:नहीं\s*(?:करेंगे|करूँगी|करूंगी|करूँगा|करूंगा))|(?:नहीं)\s*(?:call|कॉल|फोन)\s*(?:करेंगे|करूँगी|करूंगी|करूँगा|करूंगा)"
    r"|(?:call|ಕಾಲ್|ಫೋನ್|(?<![ಀ-೿])ಕರೆ)\s*(?:ಮಾಡಲ್ಲ|ಮಾಡುವುದಿಲ್ಲ|ಮಾಡೋದಿಲ್ಲ)|(?:call|கால்|போன்)\s*(?:பண்ண|செய்ய)\s*(?:மாட்டோம்|மாட்டேன்)|அழைக்க\s*மாட்டோம்"
    r"|(?:(?:call|കോൾ|ഫോൺ)\s*ചെയ്യില്ല|വിളിക്കില്ല)|(?:call|कॉल|फोन)\s*(?:करणार\s*नाही|करत\s*नाही)",
    re.IGNORECASE,
)
# "the lady who gave you this number asked me to call": somebody is meant, nothing is asked
# "I know who gave you my number", "who gave him my number": somebody else is meant, or nothing is asked
_KNOWN_OR_OTHERS = re.compile(r"(?<!may )(?<!can )(?<!could )\bi\s+know\s+who\s+gave\b|(?:నంబర్|నెంబర్|number)[^.?!]*(?:ఇచ్చా\S*\s+(?:నాకు\s*)?తెలుసు|వాళ్ళకి|వాళ్లకి|అతనికి|ఆమెకి)|(?:नंबर|नम्बर|number)[^.?!।]*(?:पता\s+है|मालूम\s+है|उसको|उसे|उनको|उन्हें)|(?:ನಂಬರ್|ನಂಬರು|number)[^.?!]*(?:ಗೊತ್ತು|ಅವರಿಗೆ|ಅವನಿಗೆ|ಅವಳಿಗೆ)")
# a number in a queue, on a token, a list or a bill: the whole sentence is about that
_TOKEN_OR_BILL = re.compile(
    r"[^.?!\u0964]*(?:\b(?:tokens?|queues?|lines?|lists?|bills?|invoices?)\b|(?<![\u0c00-\u0c7f])(?:టోకెన|క్యూ|లైన్|లిస్ట్|బిల్)"
    r"|(?<![\u0900-\u097f])(?:टोकन|टोकेन|लाइन|क़तार|कतार|लिस्ट|सूची|बिल(?![\u0900-\u097f]))|(?<![\u0c80-\u0cff])(?:ಟೋಕನ|ಟೋಕೆನ|ಕ್ಯೂ|ಲೈನ್|ಸಾಲ|ಲಿಸ್ಟ್|ಪಟ್ಟಿ|ಬಿಲ್))[^.?!\u0964]*"
)
_SOMEBODY_WHO_GAVE = re.compile(r"\b(?:the|that|a)\s+(?:one|lady|person|man|woman|guy|boy|girl|friend)\s+(?:\w+\s+){0,3}?who\s+(?:has\s+given|gave)\b")
# the answer to "shall we not call you again?"
_YES = re.compile(r"^\W*(?:yes|yeah|yep|correct|right|అవును|ఔను|हाँ|हां|जी\s+हाँ|ಹೌದು|ஆமா|ஆமாம்|അതെ|हो)(?![\w\u0900-\u0D7F])", re.IGNORECASE)
_PLAIN_YES = re.compile(r"^\W*(?:(?:yes|yeah|yep|haan?|హా|avunu(?:andi)?|అవును|అవునండీ?|అవునండి|हाँ|हां|जी|ಹೌದು)\W*)+(?:(?:please|ji|andi|जी|అండీ|అండి)\W*)*$")
_DO_CALL = re.compile(
    r"\b(?:please|pls|plz)\s+(?:do\s+)?(?:call|phone|ring)\b|\bdo\s+(?:please\s+)?(?:call|phone|ring)\b|\b(?:you\s+(?:can|may|could)|can\s+you|could\s+you)\s+(?:please\s+|still\s+|surely\s+)?(?:call|phone|ring)\b"
    r"|(?<!you )(?<!they )(?<!people )\b(?:call|phone|ring)\s+me\b|\bgive\s+me\s+a\s+(?:call|ring)\b"
    r"|(?:call|phone|కాల్|ఫోన్|ఫోను)\s*(?:చేయండి|చెయ్యండి|చేయండీ|చెయ్యండీ|చేయొచ్చు|చెయ్యొచ్చు|చేయవచ్చు)(?![\u0c00-\u0c7f])|\b(?:call|phone)\s+(?:cheyandi|cheyyandi|cheyochu|cheyyochu)\b"
    r"|(?:call|phone|कॉल|फोन|फ़ोन)\s*(?:ज़रूर\s*|जरूर\s*)?(?:कीजिए|कीजिये|कीजिएगा|कीजियेगा|करिए|करिये|करिएगा|करियेगा|करो|करें|कर\s+(?:लीजिए|लीजिये|दीजिए|दीजिये|लेना|सकते))(?![\u0900-\u097f])|\b(?:call|phone)\s+(?:zaroor\s+)?(?:karo|kijiye|kariye|karein|kar\s+sakte)\b"
    r"|(?:call|phone|ಕಾಲ್|ಫೋನ್|ಫೋನು|(?<![\u0c80-\u0cff])ಕರೆ)\s*(?:ಮಾಡಿ|ಮಾಡಿರಿ|ಮಾಡ್ರಿ|ಮಾಡಬಹುದು|ಮಾಡ್ಬಹುದು)(?![\u0c80-\u0cff])|\b(?:call|phone)\s+(?:maadi|madi|madabahudu)\b"
    r"|(?:call|phone)\s*பண்ணுங்க|விளிக்கலாம்|വിളിച്ചോളൂ",
    re.IGNORECASE,
)
# "Please call" ends an older "do not call me", so a false one calls somebody who said no, and a missed one only costs a question (24 Dec 2026). It is therefore clear only when EVERY other word of the sentence is known to be harmless:
# "please call my husband", "please call less", "call me again" (what the recogniser makes of "do NOT call me again"), or any word not in this list is not a clear "please call". Do not add: again, and, only, other, to, when, if, yes,
# or a word for a person or a number. The Indian lines are drafts, not read by a native speaker.
_HARMLESS_PHRASES = (
    r"\bno\s+(?:problem|issues?|worries)\b|\bnext\s+(?:week|month|mon|tues|wednes|thurs|fri|satur|sun)(?:day)?\b|\b(?:on\s+|at\s+)?(?:this|my)\s+number\b|\bcall\s+you\s+(?:can|may)\b|\b(?:koi\s+baat\s+nahin?|baad\s+mein?|(?:shaam|subah|raat)\s+ko|theek\s+hai)\b"
    r"|कोई\s+बात\s+(?:नहीं|नही)|बाद\s+में|(?:शाम|सुबह|रात|दोपहर)\s+को|ठीक\s+है|బిజీ\s*గా\s+ఉన్నాను"
)
_HARMLESS = frozenset(_norm("""
    please pls plz kindly do me you can may i am i'm im it's its a an in the at on by after back now later today tomorrow tonight morning afternoon evening night noon week monday tuesday wednesday thursday friday saturday sunday o'clock oclock pm
    minutes minute hours hour half anytime any time sometime busy free ji okay ok alright sure surely definitely fine thanks thank sorry hello hi hey bye good
    repu tarvata tarvatha taruvata taruvatha tharvatha parledu parvaledu paravaledu parvaledhu naaku naku meeru dayachesi sare andi sayantram udayam tappakunda okasari
    kal aap mujhe mujhko hume zaroor zarur shaam subah hai hain abhi aaj kripya baje
    nanage neevu naale nale sanje belagge paravagilla parvagilla dayavittu sari amele aamele nantara khandita ondu sala
    నాకు మీరు నేను రేపు ఎల్లుండి తర్వాత తరువాత తరవాత సాయంత్రం ఉదయం పొద్దున మధ్యాహ్నం రాత్రి ఇప్పుడు ఈరోజు పర్వాలేదు పరవాలేదు పర్లేదు ఫర్వాలేదు ప్లీజ్ ప్లీస్ దయచేసి అండి అండీ ఓకే సరే హలో గంటలకు గంటలకి కొంచెం ఒకసారి తప్పకుండా బిజీ బై థాంక్స్ థాంక్యూ సారీ
    मुझे मुझको हमें आप कल परसों शाम सुबह दोपहर रात अभी आज प्लीज प्लीज़ कृपया जी भाई हैं है हो ज़रूर हैलो हेलो बजे ओके धन्यवाद शुक्रिया बाय थैंक्यू सॉरी
    ನನಗೆ ನೀವು ನಾನು ನಾಳೆ ನಾಡಿದ್ದು ನಂತರ ಆಮೇಲೆ ಸಂಜೆ ಬೆಳಿಗ್ಗೆ ಬೆಳಗ್ಗೆ ಮಧ್ಯಾಹ್ನ ರಾತ್ರಿ ಈಗ ಇವತ್ತು ಇಂದು ಪರವಾಗಿಲ್ಲ ಪರ್ವಾಗಿಲ್ಲ ಪರವಾಯಿಲ್ಲ ದಯವಿಟ್ಟು ಪ್ಲೀಸ್ ಸರಿ ಓಕೆ ಹಲೋ ಗಂಟೆಗೆ ಖಂಡಿತ ಖಂಡಿತವಾಗಿ ಒಮ್ಮೆ ಒಂದು ಸಲ ಸ್ವಲ್ಪ ಧನ್ಯವಾದ ಧನ್ಯವಾದಗಳು ಬೈ ಸಾರಿ
""").replace("\u093c", "").split())
_NO = "no|nope|nahin?|illa|ledu|kaadu|kadu|నో|లేదు|లేదండి|కాదు|కాదండి|नहीं|नही|नो|ಇಲ್ಲ|ಅಲ್ಲ|ನೋ"
_NO_BEFORE = re.compile(rf"^(?:{_NO})$")
# "no call me" and "नहीं कॉल करो" without a pause can be "do not call"; "no, call me" and "no no call me" are not
_NO_CALL = re.compile(r"(?<!no )(?<!nahi )(?<!nahin )(?<!नहीं )(?<!नही )(?<!నో )(?<![\w\u0900-\u0d7f])(?:no|nahin?|नहीं|नही|నో|नो|ನೋ)\s+(?:me\s+|mujhe\s+|मुझे\s+)?(?:call|phone|ring|कॉल|फोन|కాల్|ఫోన్|ಕಾಲ್|ಫೋನ್)")
_CALL_WHOM = re.compile(r"\b(?:call|phone|ring)\s+([\w']+)")   # with a title right after it: who is to be called?
_NUMBER = re.compile(r"^(?:\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)$")
_SPLIT = re.compile(r"[^\w'\u0900-\u0963\u0966-\u0d7f]+")


def _clear_wish(text: str) -> bool:
    t = " ".join(hindi_spellings(_norm(text))[-1].split())
    call = _DO_CALL.search(t)
    if call is None or _NO_CALL.search(t) or any(gendered_words(m.group(1)) for m in _CALL_WHOM.finditer(t)):
        return False
    rest = re.sub(_HARMLESS_PHRASES, " ", t)
    call = _DO_CALL.search(rest)
    if call is None:
        return False
    before = [w for w in _SPLIT.split(rest[:call.start()]) if w]
    after = [w for w in _SPLIT.split(_DO_CALL.sub(" ", rest[call.start():])) if w]
    words = [w for w in before if not _NO_BEFORE.match(w)] + after   # ("no, please call"; a "no" AFTER "call" is not harmless)
    numbers = [w for w in words if _NUMBER.match(w)]   # a time of the day, not a phone number
    return len(numbers) <= 2 and all(w in _HARMLESS or gendered_words(w) for w in words if w not in numbers)   # (a title is how they speak to us)


def asks_whose_number(text: str) -> bool:
    """"Who gave you my number?" in the caller's words."""
    return any(_WHOSE_NUMBER.search(_KNOWN_OR_OTHERS.sub(" ", _SOMEBODY_WHO_GAVE.sub(" ", _TOKEN_OR_BILL.sub(" ", t)))) for t in hindi_spellings(_norm(text)))


def short_no(text: str) -> bool:
    """"వద్దు", "नहीं चाहिए", "ಬೇಡ", "I don't want" and little else."""
    return len(text.split()) <= 4 and _REFUSAL_RE.search(_norm(text)) is not None


def beside_whose_number(text: str) -> str:
    """What was said without that question ("are you a robot who gave you my number" has no comma: a recogniser writes none)."""
    return _WHOSE_NUMBER.sub(" ", _norm(text)).strip()


def bare_yes(text: str) -> bool:
    """A plain yes and nothing else ("yes I enquired" is not one)."""
    return _PLAIN_YES.search(" ".join(w for w in _norm(text).split() if not gendered_words(w))) is not None   # (a title is how they speak to us)


def asks_not_to_call(ours: str) -> bool:
    """What we said last ends on "shall we not call you again?" (whoever wrote it, with or without the polite word, "call" in either script). What the call itself says into a silence
    ("are you there?", "say that again?", the quiet goodbye) does not take the question back."""
    from app.telephony import apology, persona

    def bare(text: str) -> str:
        text = re.sub(r"కాల్|ఫోన్|कॉल|फोन|फ़ोन|ಕಾಲ್|ಫೋನ್|ಕರೆ", "call", _norm(text).replace("మళ్లీ", "మళ్ళీ"))
        return re.sub(r"అండీ|అండి|[\W_]", "", text)

    last = bare(ours)
    into_silence = [bare(line) for line in (*persona.CALL_CHECK_IN.values(), *persona.CALL_BYE_QUIET.values(), *(line for two in apology.LINES.values() for line in two))]
    while (said := next((line for line in into_silence if last.endswith(line)), None)) is not None:
        last = last.removesuffix(said)
    return any(last.endswith(bare(line.split(",", 1)[1])) for line in persona.DNC_CONFIRM.values())


# "no more calls" in a Telugu, Hindi or Kannada sentence says what "do not call" says there (26 Dec 2026) ...
_CALLS = tuple((re.compile(rf"(?:{words})(?![{script}])"), call) for words, script, call in (("కాల్స్", "\u0c00-\u0c7f", "కాల్"), ("कॉल्स|कॉलें", "\u0900-\u097f", "कॉल"), ("ಕಾಲ್ಸ್", "\u0c80-\u0cff", "ಕಾಲ್")))
# ... and so does "do not disturb", when it is the CALLER who is disturbed, or nobody is named. "Do not disturb the doctor", "do not disturb our child", "do not disturb me NOW" say something else (review of 27 Dec 2026)
_DISTURB = re.compile(r"(?<![\w\u0900-\u097f\u0c00-\u0cff])(?:disturb|డిస్టర్బ్|डिस्टर्ब|ಡಿಸ್ಟರ್ಬ್)(?![\w\u0900-\u097f\u0c00-\u0cff])")
_ME = frozenset("నన్ను నన్నూ మమ్మల్ని నాకు మాకు मुझे मुझको हमें हमको ನನ್ನನ್ನು ನನ್ನನ್ನ ನನಗೆ ನಂಗೆ ನಮ್ಮನ್ನು ನಮ್ಮನ್ನ ನಮಗೆ me us".split())
_WHOSE = frozenset("మా నా మీ మన मेरा मेरी मेरे हमारा हमारी हमारे आपका आपकी आपके ನನ್ನ ನಮ್ಮ ನಿಮ್ಮ my our your".split())
_NOBODY_ELSE = frozenset("मुझ हम रात शाम दोपहर सुबह दिन संडे रविवार".split())   # "मुझ को", "रात को"
_NO_OBJECT = frozenset("నేను మేము ಹಾಗೆ ಹೀಗೆ ಬೆಳಿಗ್ಗೆ ಬೆಳಗ್ಗೆ".split())   # words that only end like an object
_OBJECT = re.compile(r"(?:(?<!ా)(?:ని|ను)|ನ್ನು|ನ್ನ|ಗೆ)$")
_NOW = frozenset("ఇప్పుడు ఇప్పుడే अभी ಈಗ ಇವಾಗ now".split())
_CALL_IN = ((re.compile("[\u0c00-\u0c7f]"), "కాల్"), (re.compile("[\u0900-\u097f]"), "कॉल"), (re.compile("[\u0c80-\u0cff]"), "ಕಾಲ್"))


# "disturb చేయకండి" is what "డిస్టర్బ్ చేయకండి" is: a stop, whoever or whenever ... only not right behind another person ("పాపని", "manager ని"; not "my number", "our family")
_DISTURB_TE = re.compile(r"(\S+?)?(\s+(?:ని|ను))?(\s*)(?<![a-z])disturb(?=\s*చేయకండి)")
_NOBODY_NAMED = re.compile(r"^(?:నన్ను|మమ్మల్ని|నేను|మేము)|నంబర్|నెంబర్|ఫోన్|ఫ్యామిలీ|కుటుంబ|ఇంటి|ఇల్లు|number|phone|family")


# "block చేస్తాను" is a threat in either script. Read here only: "బ్లాక్" is also the colour black, and the photo rules would send a black saree for "block saree"
_BLOCK = re.compile(r"(?<![a-z])block(?![a-z])")
_BLOCK_IN = ((re.compile("[\u0c00-\u0c7f]"), "బ్లాక్"), (re.compile("[\u0900-\u097f]"), "ब्लॉक"), (re.compile("[\u0c80-\u0cff]"), "ಬ್ಲಾಕ್"))


def _block_in_its_letters(text: str) -> str:
    own = next((word for script, word in _BLOCK_IN if script.search(text)), None)
    return text if own is None else _BLOCK.sub(own, text)


def _disturb_in_telugu(text: str) -> str:
    def read(m: re.Match[str]) -> str:
        who, apart, gap = m.group(1) or "", m.group(2) or "", m.group(3)
        other = bool(apart or _OBJECT.search(who)) and not _NOBODY_NAMED.search(who)
        return m.group() if other else f"{who}{apart}{gap}డిస్టర్బ్"
    return _DISTURB_TE.sub(read, text)


def _disturbs_the_caller(clause: str) -> bool:
    words = re.findall(r"[^\W\d_][\w\u0900-\u097f\u0c00-\u0cff]*", clause)
    if _NOW & set(words) or any(w not in _ME and w not in _NO_OBJECT and w not in _WHOSE and (_OBJECT.search(w) or (w == "को" and i and words[i - 1] not in _NOBODY_ELSE)) for i, w in enumerate(words)):
        return False
    at = next((i for i, w in enumerate(words) if _DISTURB.fullmatch(w)), 0)
    return bool(_ME & set(words)) or not _WHOSE & set(words) or (at > 0 and words[at - 1] == "ನನ್ನ")   # ("ನನ್ನ disturb ಮಾಡಬೇಡಿ": "me", and "my" before a thing)


def _as_call(text: str) -> str:
    """Such a sentence with the word for "call" in it, as the lists below know it."""
    for words, call in _CALLS:
        text = words.sub(call, text)
    ours = next((word for script, word in _CALL_IN if script.search(text)), None)
    return text if ours is None or not _DISTURB.search(text) else "".join(_DISTURB.sub(ours, part) if _DISTURB.search(part) and _disturbs_the_caller(part) else part for part in re.split(r"([,.?!।;])", text))


# "Do not call now, call me tomorrow" is a wish for a call, not a refusal of them (27 Dec 2026). Strict, because a missed refusal calls somebody who said no: "now" and "do not call" stand together with nothing but the words
# below between them, ONE later call is really asked for, and every other word of the turn is known to be harmless (a time, politeness, "busy"). Any other word, "अब" or a "not now" alone: it stays a refusal.
_TE, _HI, _KN = r"(?![\u0c00-\u0c7f])", r"(?![\u0900-\u097f])", r"(?![\u0c80-\u0cff])"
_BESIDE = (r"(?:[\s,]+(?:please|busy|నాకు|మాకు|నన్ను|మీరు|నేను|ప్లీజ్|దయచేసి|అండి|మాత్రం|బిజీ|బిజీగా|గా|మీటింగ్|డ్రైవింగ్|లో|ఉన్నాను|ఉన్నా|मुझे|मुझको|हमें|आप|मैं|प्लीज|प्लीज़|कृपया|जी|तो|बिजी|बिज़ी|व्यस्त|मीटिंग|में|हूँ|हूं|है"
           r"|ನನಗೆ|ನಂಗೆ|ನಮಗೆ|ನೀವು|ನಾನು|ಪ್ಲೀಸ್|ದಯವಿಟ್ಟು|ಬ್ಯುಸಿ|ಬಿಸಿ|ಮೀಟಿಂಗ್|ಅಲ್ಲಿ|ಇದ್ದೇನೆ|ಇದೀನಿ|ಇದ್ದೀನಿ)(?![\w\u0900-\u0cff]))*[\s,]*")
_NO_CALL_EN = r"(?:do\s+not|don't|dont)\s+(?:please\s+)?(?:call|phone|ring)(?:\s+(?:me|us))?"
_NOW_EN = r"(?:(?:right|just)\s+now|now|at\s+the\s+moment|today)"
_NO_CALL_TE, _NOW_TE = rf"(?:call|phone|కాల్|ఫోన్|ఫోను)\s*(?:(?:చేయ|చెయ్య)(?:కండి|కండీ|కు|వద్దు|ొద్దు|ద్దు|వద్దండి|ొద్దండి)|వద్దు){_TE}", rf"(?<![\u0c00-\u0c7f])(?:ఇప్పుడు|ఇప్పుడే|ఈరోజు|ఈ\s+రోజు){_TE}"
_NO_CALL_HI = rf"(?:(?:call|phone|कॉल|फोन|फ़ोन)\s*(?:मत|ना|न|नहीं)|मत\s*(?:call|phone|कॉल|फोन|फ़ोन))\s*(?:करो|करना|करें|करिए|करिये|करिएगा|कीजिए|कीजिये|कीजिएगा|कीजियेगा){_HI}"
_NOW_HI = rf"(?<![\u0900-\u097f])(?:अभी|आज){_HI}(?!\s+(?:से|के\s+बाद){_HI})"
_NO_CALL_KN, _NOW_KN = rf"(?:call|phone|ಕಾಲ್|ಫೋನ್|ಕರೆ)\s*(?:ಮಾಡಬೇಡಿ|ಮಾಡಬೇಡ|ಮಾಡ್ಬೇಡಿ|ಮಾಡ್ಬೇಡ|ಬೇಡ){_KN}", rf"(?<![\u0c80-\u0cff])(?:ಈಗ|ಇವಾಗ|ಇವತ್ತು){_KN}"
_NO_CALL_NOW = re.compile("|".join(rf"{now}{_BESIDE}{no}|{no}\s+{now}" for now, no in ((rf"\b{_NOW_EN}\b", rf"\b{_NO_CALL_EN}\b"), (_NOW_TE, _NO_CALL_TE), (_NOW_HI, _NO_CALL_HI), (_NOW_KN, _NO_CALL_KN))))
_DAYS_EN = r"\b(?:later|tomorrow|tonight|evening|morning|afternoon|night|(?:mon|tues|wednes|thurs|fri|satur|sun)day|next\s+week|after\s+(?:lunch|dinner|\d{1,2}))\b"
_ASKS_EN = r"(?<!i'll )(?<!i will )(?<!i can )(?<!we will )(?<!people )(?<!you )(?<!they )\b(?:call|phone|ring|try)\b"   # (they ask us: "I will call you" and "you call every morning" do not)
_CALL_LATER = re.compile(
    rf"{_ASKS_EN}[^.?!]*{_DAYS_EN}|{_DAYS_EN}[^.?!]*{_ASKS_EN}"
    rf"|(?:తర్వాత|తరువాత|తరవాత|రేపు|ఎల్లుండి|సాయంత్రం|పొద్దున|ఉదయం|మధ్యాహ్నం|రాత్రి|వారం|గంటలకి|గంటలకు|గంటకి|గంటకు)[^.?!]*(?:చేయండి|చెయ్యండి|చేయండీ|చేయి|చెయ్యి|చేయొచ్చు|చేయవచ్చు|మాట్లాడదాం){_TE}"
    rf"|(?:बाद\s+में|(?:लंच|खाने)\s+के\s+बाद|कल|परसों|शाम|सुबह|दोपहर|रात|बजे|(?:सोम|मंगल|बुध|गुरु|शुक्र|शनि|रवि)वार)(?!\s+से{_HI})[^.?!।]*(?<![\u0900-\u097f])(?:करना(?!\s+है)|करो|करें|करिए|करिये|करिएगा|कीजिए|कीजिये|कीजिएगा|कीजियेगा|कर\s+(?:लेना|लीजिए|दीजिए|सकते)|(?<=बात\s)करेंगे){_HI}"
    rf"|(?:ಆಮೇಲೆ|ನಂತರ|ನಾಳೆ|ನಾಡಿದ್ದು|ಸಂಜೆ|ಬೆಳಿಗ್ಗೆ|ಬೆಳಗ್ಗೆ|ಮಧ್ಯಾಹ್ನ|ರಾತ್ರಿ|ವಾರ|ಗಂಟೆಗೆ|ಆದ್ಮೇಲೆ|ಆದಮೇಲೆ)[^.?!]*(?:ಮಾಡಿ|ಮಾಡಿರಿ|ಮಾಡು|ಮಾಡಬಹುದು|ಮಾತಾಡೋಣ){_KN}")
_LATER_PHRASES = re.compile(_HARMLESS_PHRASES + r"|\bin\s+(?:a|the)\s+(?:meeting|class)\b|\bcall\s+(?:me\s+)?(?:back|again)\b|(?:लंच|खाने)\s+के\s+बाद|(?:ड्राइव|काम)\s+कर\s+रह[ाी]\s+(?:हूँ|हूं)")
_ONE_CALL = re.compile(r"\b(?:call|phone|ring|try)\b|కాల్|ఫోన్|ఫోను|कॉल|फोन|फ़ोन|ಕಾಲ್|ಫೋನ್|(?<![\u0c80-\u0cff])ಕರೆ")
_KNOWN = _HARMLESS | frozenset(_norm("""
    call phone ring try me us driving meeting working lunch dinner in um uh ah hmm again could కాల్ ఫోన్ ఫోను చేయండి చెయ్యండి చేయండీ చేయి చెయ్యి చేయొచ్చు చేయవచ్చు మాట్లాడదాం మాకు మళ్ళీ మళ్లీ పొద్దున్నే వచ్చే వారం గంటకి గంటకు బిజీగా గా ఉన్నాను ఉన్నా డ్రైవింగ్ మీటింగ్ లో లోని భోజనం లంచ్ డిన్నర్ అ ఆ హా
    సోమవారం మంగళవారం బుధవారం గురువారం శుక్రవారం శనివారం ఆదివారం ఒకటి ఒంటి రెండు మూడు నాలుగు ఐదు ఆరు ఏడు ఎనిమిది తొమ్మిది పది పదకొండు పన్నెండు
    कॉल फोन फ़ोन करना करो करें करिए करिये करिएगा कीजिए कीजिये कीजिएगा कीजियेगा कर लेना लीजिए दीजिए सकते बात करेंगे को में बाद मैं हूँ हूं बिजी बिज़ी व्यस्त ड्राइविंग मीटिंग फिर अगले हफ्ते
    सोमवार मंगलवार बुधवार गुरुवार शुक्रवार शनिवार रविवार एक दो तीन चार पाँच पांच छह छः सात आठ नौ दस ग्यारह बारह
    ಕಾಲ್ ಫೋನ್ ಕರೆ ಮಾಡಿ ಮಾಡಿರಿ ಮಾಡು ಮಾಡಬಹುದು ಮಾತಾಡೋಣ ನಮಗೆ ನಂಗೆ ಮತ್ತೆ ಬ್ಯುಸಿ ಬಿಸಿ ಇದ್ದೇನೆ ಇದೀನಿ ಇದ್ದೀನಿ ಡ್ರೈವಿಂಗ್ ಮೀಟಿಂಗ್ ಅಲ್ಲಿ ನಲ್ಲಿ ವಾರ ಊಟ ಆದ್ಮೇಲೆ ಆದಮೇಲೆ
    ಸೋಮವಾರ ಮಂಗಳವಾರ ಬುಧವಾರ ಗುರುವಾರ ಶುಕ್ರವಾರ ಶನಿವಾರ ಭಾನುವಾರ ಎರಡು ಮೂರು ನಾಲ್ಕು ಐದು ಆರು ಏಳು ಎಂಟು ಒಂಬತ್ತು ಹತ್ತು ಹನ್ನೊಂದು ಹನ್ನೆರಡು
""").split())
_FIRST_NO = re.compile(r"^\W*(?:(?:no|नहीं|नही|ಇಲ್ಲ|లేదు)(?![\w\u0900-\u0cff])\W*)+")


def not_now_but_later(text: str) -> bool:
    """"Do not call now, call me in the evening", and nothing else that could change it."""
    return any(_later_only(t) for t in hindi_spellings(_norm(text)))


def _later_only(t: str) -> bool:
    if _NO_CALL_NOW.search(t) is None:
        return False
    rest = _NO_CALL_NOW.sub(" . ", _FIRST_NO.sub("", t))
    words = [w for w in _SPLIT.split(_LATER_PHRASES.sub(lambda m: " call " if m.group().startswith("call") else " ", rest)) if w]
    known = all(w in _KNOWN or _NUMBER.match(w) or gendered_words(w) for w in words) and sum(w.isdigit() for w in words) <= 2
    return known and len(_ONE_CALL.findall(rest)) <= 1 and _CALL_LATER.search(rest) is not None and _refusal_of(rest) is None


# (27 Dec 2026) somebody or something else that is not to be called or rung is no word about US calling THEM: "don't call the doctor", "do not ring the bell, call my phone" were put on the do-not-call list. Taken out before the text
# is read, so a real "do not call me" beside it still counts. DRAFTS in te, hi and kn: no native speaker has read them.
_NOT_ABOUT_US = re.compile(unicodedata.normalize("NFC",
    r"\b(?:do\s+not|don't|dont|never|no\s+need\s+to)\s+(?:please\s+|ever\s+)?(?:call|phone|ring)\s+(?:(?:the|a|an|my|our|any|for|door)\s+){0,2}(?:door\s?bell|bell|doctor|ambulance|police|taxi|cab|auto|driver|plumber|electrician|watchman|security|hospital|neighbou?r)s?\b(?!\s+number)"
    r"|(?:డాక్టర్|డాక్టరు|పోలీస్|పోలీసు|అంబులెన్స్|డ్రైవర్|ఆటో|doctor|police|ambulance|driver)\s*(?:గారి|garu|వాళ్ళ|లు)?\s*(?:కి|కు|ని|ను)\s*(?:(?:పదే\s*పదే|మాటి\s*మాటికీ)\s*)?(?:call|phone|కాల్|ఫోన్)\s*(?:చేయ|చెయ్య)(?:ొద్దు|ద్దు|వద్దు|కండి)"
    r"|(?:बेल|घंटी|bell)\s*मत\s*(?:बजाना|बजाओ|बजाइए|बजाइये)|(?:डॉक्टर|पुलिस|एम्बुलेंस|ड्राइवर|doctor|police|ambulance|driver)\s*(?:साहब\s*|जी\s*)?को\s*(?:बार[\s-]*बार\s*)?(?:कॉल|फोन|फ़ोन|call|phone)\s*मत\s*(?:करना|करो|करें|कीजिए|कीजिये|करिए)|\b(?:doctor|police|ambulance|driver)\s+(?:sahab\s+|ji\s+)?ko\s+(?:call|phone)\s+mat\s+(?:karna|karo|karen|kijiye|kariye)\b"
    r"|(?:బెల్|bell)\s*(?:కొట్ట|మోగించ|నొక్క)(?:ొద్దు|వద్దు|కండి)"
    r"|(?:ಡಾಕ್ಟರ್|ಪೊಲೀಸ್|ಡ್ರೈವರ್|doctor|police|driver)\s*(?:ಅವರಿಗೆ|ಗೆ|ರಿಗೆ)\s*(?:ಪದೇ\s*ಪದೇ\s*)?(?:ಕಾಲ್|ಫೋನ್|ಕರೆ|call|phone)\s*ಮಾಡಬೇಡಿ?|(?:ಬೆಲ್|bell)\s*(?:ಮಾಡ|ಬಾರಿಸ|ಒತ್ತ)ಬೇಡಿ?"))
THEY_RANG: ContextVar[bool] = ContextVar("they_rang", default=False)   # set by run_call: the exception above exists only on a call THEY made; when we rang them, "don't call the doctor" is a "do not call" as every other
_THINGS = r"(?:door\s?bell|bell|doctor|ambulance|police|taxi|cab|auto|driver|plumber|electrician|watchman|security|hospital|neighbou?r|డాక్టర్|డాక్టరు|పోలీస్|పోలీసు|అంబులెన్స్|డ్రైవర్|ఆటో|బెల్|डॉक्टर|पुलिस|एम्बुलेंस|ड्राइवर|बेल|घंटी|ಡಾಕ್ಟರ್|ಪೊಲೀಸ್|ಡ್ರೈವರ್|ಬೆಲ್)"
_ANSWERS_FOR = r"(?:doctor|driver|plumber|electrician|watchman|security|hospital|neighbou?r)"   # they may answer the phone for one of these ("don't call any doctor here"); nobody does for a bell or a taxi
_THEIR_NUMBER = re.compile(r"\b(?:do\s+not|don't|dont|never)\s+(?:please\s+|ever\s+)?(?:call|phone|ring)\s+(?:(?:on|to|the|a|an|my|our|any)\s+){0,3}" + _ANSWERS_FOR + r"(?:'s|s'|s)?\s+(?:phone\s+|mobile\s+)?number\b")
_AFTER = r"(?![\w\u0900-\u0d7f])"
# ... and with "again" or "any more", "our" or "my" before it, or "me too" / "or me" beside it, it may be about us all the same (they answer FOR a doctor or a hospital): asked about, never nothing
_US_TOO = re.compile(unicodedata.normalize("NFC",
    r"\b(?:again|any\s?more|ever|never|from\s+now(?:\s+on)?|every\s?time|always|any\s+" + _ANSWERS_FOR + r"|" + _ANSWERS_FOR + r"s?\b[^.?!]{0,20}\bhere|aaj\s+ke\s+baad|(?:baar|bar)\s+(?:baar|bar)|dobara|phir\s+se|"
    r"too|also|either|neither|nor|or\s+(?:to\s+|on\s+)?(?:me|us|my|our))\b"
    r"|మళ్ళీ|మళ్లీ|మరోసారి|ఇంకోసారి|ఇంకొకసారి|ఇంకెప్పుడూ|ఎప్పుడూ|పదే\s*పదే|మాటి\s*మాటికీ|(?:ఈ\s*రోజు|ఇవాల్టి|నేటి)\s*నుంచి|ఇకపై|ఇకమీదట|ఇకనుంచి|(?<![\u0c00-\u0c7f])(?:ఇక|ఇంక|ఇంకా|కూడా)(?![\u0c00-\u0c7f])|(?:లేదా|గానీ)\s+(?:నాకు|మాకు|నన్ను)"
    r"|दोबारा|दुबारा|फिर\s+(?:से|कभी)|कभी|बार[\s-]*बार|आज\s+(?:के\s+बाद|से)|आगे\s+से|आइंदा|अब\s+से|(?<![\u0900-\u097f])भी(?![\u0900-\u097f])|या\s+(?:मुझे|हमें|मेरे|हमारे)"
    r"|ಪದೇ\s*ಪದೇ|ಇವತ್ತಿನಿಂದ|ಇಂದಿನಿಂದ|ಮತ್ತೆ|ಮತ್ತೊಮ್ಮೆ|ಇನ್ನೊಮ್ಮೆ|ಇನ್ಮೇಲೆ|ಇನ್ನು\s*ಮೇಲೆ|ಇನ್ನ್ಮೇಲೆ|ಯಾವತ್ತೂ|ಎಂದಿಗೂ|ನನಗೂ|ನಂಗೂ|ನಮಗೂ|(?<![\u0c80-\u0cff])(?:ಕೂಡ|ಕೂಡಾ|ಸಹ)(?![\u0c80-\u0cff])|ಅಥವಾ\s+(?:ನನಗೆ|ನಮಗೆ)"
    r"|(?<![\w\u0900-\u0d7f])(?:my|our|మా|మన|నా|हमारे|हमारी|हमारा|मेरे|मेरी|मेरा|अपने|अपनी|ನಮ್ಮ|ನನ್ನ)\s+(?:\S+\s+)?" + _THINGS))
# "me too, don't": the rest of such a sentence, which has no word for calling in it any more
_NOR_ME = re.compile(unicodedata.normalize("NFC",
    r"(?:నాకు|మాకు|నన్ను|మమ్మల్ని)\s+కూడా\s+(?:చేయ|చెయ్య)(?:ొద్దు|ద్దు|వద్దు|కండి)|(?:मुझे|हमें|मुझको|हमको)\s+भी\s+(?:मत|ना|न|नहीं)\s+(?:कर\w*|कीजि\w*)|(?:ನನಗೂ|ನಂಗೂ|ನಮಗೂ|(?:ನನಗೆ|ನಂಗೆ|ನಮಗೆ)\s+ಕೂಡಾ?)\s+ಮಾಡಬೇಡಿ?") + _AFTER)


def _about_us(text: str) -> tuple[str, bool]:
    """The (normalised) words without what is said about somebody else's phone or a bell, and whether that part may be about us too."""
    asked = THEY_RANG.get() and _THEIR_NUMBER.search(text) is not None   # "don't call the doctor's number": perhaps the one we have
    rest = _NOT_ABOUT_US.sub(" ", _THEIR_NUMBER.sub(" ", text)) if THEY_RANG.get() else text
    return rest, asked or bool(_NOR_ME.search(text)) or (rest != text and _US_TOO.search(text) is not None)


# ... somebody near them, or another phone of theirs: it may be the number we are talking to, so it is asked about, never final by itself
_ANOTHER_OF_THEIRS = re.compile(unicodedata.normalize("NFC",
    r"\b(?:do\s+not|don't|dont|never)\s+(?:please\s+|ever\s+)?(?:call|phone|ring)\s+(?:(?:on|to|at|my|our|the|his|her)\s+){0,3}(?:husband|wife|mother|father|mom|mum|dad|son|daughter|brother|sister|parents|home|house|office|landline|(?:old|other|previous)\s+(?:number|phone|one))\b"
    r"|\b(?:remove|delete|erase|cut)\s+(?:(?:my|the|that|this)\s+)?(?:old|previous|wrong)\s+(?:phone\s+|mobile\s+)?(?:number|one)\b|\btake\s+(?:(?:my|the|that|this)\s+)?(?:old|previous|wrong)\s+(?:phone\s+|mobile\s+)?number\s+(?:off|out\s+of)\b"
    r"|(?:పాత|తప్పు)\s*(?:ఫోన్\s*)?(?:నంబర్|నెంబర్|number)\s*(?:ని\s*)?(?:తీసేయండి|తీసెయ్యండి|(?:డిలీట్|delete)\s*(?:చేయండి|చెయ్యండి|చేసేయండి))"
    r"|(?:पुराना|पुराने|गलत|ग़लत)\s*(?:फोन\s*)?(?:नंबर|नम्बर|number)\s*(?:को\s*)?(?:हटा(?:\s*(?:दो|दीजिए|दीजिये|दें)|ओ|इए)?|(?:डिलीट|delete)\s*(?:कर|करो)(?:\s*(?:दो|दीजिए|दें))?)"
    r"|(?:ಹಳೆಯ|ಹಳೆ|ತಪ್ಪು)\s*(?:ಫೋನ್\s*)?(?:ನಂಬರ್|ನಂಬರು|number)\s*(?:ತೆಗೆದುಹಾಕಿ|ತೆಗೆಯಿರಿ|(?:ಡಿಲೀಟ್|delete)\s*ಮಾಡಿ)"))
_NEW_ONE = re.compile(r"\b(?:new|write|save|note|use\s+this|take\s+this)\b|కొత్త|రాసుకో|నోట్|नया|नये|नए|लिख|ಹೊಸ|ಬರೆದು")   # ... and with the new one beside it, it is a correction and nothing else


def _without_a_wish(t: str) -> str:
    """The words without the sentences that only ask for a call ("call me tomorrow."): English ones begin with the wish, the others end with it. "Why do you always call me" is none."""
    def is_wish(one: str) -> bool:
        found = _DO_CALL.search(one) or _WISH_HI.search(one)
        return found is not None and (found.start() == 0 if one.isascii() else not one[found.end():].strip(" .,!।"))
    return " ".join(one for part in _SENTENCE_END.split(t) if part and (one := part.strip()) and not is_wish(one))


def _without_their_place(t: str) -> tuple[str, bool]:
    """The words without "take my name off the waiting list" (the order, the bill ...), and whether that part may be about our calls after all: "from your order list", or a word of calls, offers or reminders beside it."""
    if _CALLING_LIST.search(t):
        return t, False   # our list of people to call is named too: read as it is
    found = [m.group() for m in _OFF_THEIR_PLACE.finditer(t)]
    maybe = bool(found) and (_ABOUT_CONTACT.search(_without_a_wish(t)) is not None or any(_YOUR.search(part) and not _OF_WAITING.search(part) for part in found))
    return (_OFF_THEIR_PLACE.sub(" ", t) if found else t), maybe


_GOODBYE_WORDS = re.compile(r"(?<![\w\u0900-\u0d7f])(?:(?:good\s*)?bye(?:[\s-]*bye)*|బై|బాయ్|बाय|अलविदा|ಬೈ|ಬಾಯ್|good\s*night)(?![\w\u0900-\u0d7f])", re.IGNORECASE)


def refusal_kind(text: str) -> str | None:
    """"stop", "unsure" or None: see _refusal_by_the_lists; a "stop the calls" is final only under the RULE above."""
    if (rest := _GOODBYE_WORDS.sub(" ", text)) != text and _SPLIT.sub("", rest):   # "calls aapandi bye": the goodbye says nothing about the calls
        text = rest
    return _certain(text, _refusal_by_the_lists(text))


def _refusal_by_the_lists(text: str) -> str | None:
    """"stop": do not call again (the stated forms, or a total refusal in the same breath as any word for calling); "unsure": a refusal and calling are mixed in a way that is not clear, so ask once;
    None: neither (a "not now, call later" without a refusal, an ordinary "no")."""
    text, maybe_list = _without_their_place(_block_in_its_letters(_disturb_in_telugu(_norm(text))))
    text, maybe_us = _about_us(text)
    maybe_us = maybe_us or maybe_list
    if (rest := _ANOTHER_OF_THEIRS.sub(" ", text)) != text:
        return _refusal_by_the_lists(rest) or (None if _NEW_ONE.search(rest) and not maybe_us else "unsure")
    heard = {kind for said in {text, in_its_letters(text), _as_call(_norm(in_its_letters(text)))} for t in hindi_spellings(_norm(said)) for kind in _both(t)}   # ("call मत करना" too)
    return "stop" if "stop" in heard else "unsure" if "unsure" in heard or maybe_us else None


# (28 Dec 2026) "दोबारा फोन नहीं करना": "don't phone again", or "I don't want to phone again": asked about, never final. Not with a "now" or "later" beside it, not about another person's phone, and not when they plainly speak of
# themselves: "मुझे फोन नहीं करना है, मैं दुकान आऊँगा" (both halves: "मुझे ... है" and what they do instead). DRAFT, no native speaker has read it.
_PHONE_HI = r"(?:कॉल|फोन|फ़ोन|call|phone)"
_DO_NOT_HI = re.compile(unicodedata.normalize("NFC", _PHONE_HI + r"\s*(?:नहीं|नही|ना|न|मत)\s*करना(?![\u0900-\u097f])(?!\s+(?:चाह|पड|होगा|होता|था\b|आता|सीख|शुरू))"))
_I_DO_NOT_HI = re.compile(unicodedata.normalize("NFC", r"(?<![\u0900-\u097f])(?:मुझे|मुझको|हमें|हमको)\s+(?:\S+\s+){0,2}?" + _PHONE_HI + r"\s*(?:नहीं|नही)\s*करना\s+है(?![\u0900-\u097f]).*?(?<![\u0900-\u097f])(?:मैं|हम)\s[^.?!।]*(?:ूँगा|ूंगा|ऊँगा|ऊंगा|ूँगी|ूंगी|ऊँगी|ऊंगी|एंगे|एँगे|ेंगे|ाएंगे)(?![\u0900-\u097f])"))
_NOT_US_HI = re.compile(unicodedata.normalize("NFC", r"(?<![\u0900-\u097f])(?!(?:मुझ|हम|नंबर|नम्बर|घर)\s)[\u0900-\u097f]+\s+को\s+(?:\S+\s+)?" + _PHONE_HI + r"\s*(?:नहीं|नही|ना|न|मत)\s*करना"))
_NOW_OR_LATER_HI = re.compile(unicodedata.normalize("NFC", r"(?<![\u0900-\u097f])(?:अभी|कल|परसों|शाम|सुबह|रात|दोपहर|बाद\s+में|थोड़ी\s+देर)(?![\u0900-\u097f])"))


def _do_not_hi(t: str) -> bool:
    if _DO_NOT_HI.search(t) is None or _NOW_OR_LATER_HI.search(t) or _I_DO_NOT_HI.search(t):
        return False
    return not (THEY_RANG.get() and _NOT_US_HI.search(t))


# RULE (28 Dec 2026): a refusal that is found only by reading a part of the sentence, or by the newer words, is final only when nothing else is said in it: refusing, calling, "no", "again" or "ever", "me" or "my number", and
# politeness. A time, a person, a place or another number beside it ("सुबह कॉल मत कीजिए", "मेरी पत्नी को फिर ...") and it is asked about: they have just asked for a call.
_REFUSAL_WORDS = frozenset(w for said in hindi_spellings(_norm("""
no not don't dont do never stop call calls calling phone phoning ring contact disturb me us again any more anymore ever please pls plz kindly ok okay sorry sir madam ma'am thanks thank you my our this number name mobile telephone
take strike remove off out of from your the list lists database system systems record records
వద్దు వద్దండి కాల్ కాల్స్ ఫోన్ ఫోను ఫోన్లు చేయకండి చెయ్యకండి చేయొద్దు చెయ్యొద్దు చేయద్దు చేయవద్దు చేయకు మళ్ళీ మళ్లీ మరోసారి ఇంకోసారి ఇంకొకసారి ఇంకెప్పుడూ ఎప్పుడూ ఇక ఇంక ఇంకా ఇకపై ఇకమీదట నాకు మాకు నన్ను నా మా నంబర్ నెంబర్ నంబర్కి నంబర్‌కి కి ప్లీజ్ దయచేసి అండి సార్ మేడం మేడమ్ సరే
नहीं नही न ना मत कॉल कॉल्स फोन फ़ोन करना करो करें कीजिए कीजिये कीजिएगा करिए करिये करिएगा फिर से दोबारा दुबारा कभी भी अब आगे आइंदा मुझे हमें मुझको हमको मेरा मेरे नंबर नम्बर को पर प्लीज प्लीज़ कृपया जी सर मैडम ठीक है
ಬೇಡ ಬೇಡಿ ಮಾಡಬೇಡಿ ಮಾಡಬೇಡ ಕರೆ ಕಾಲ್ ಫೋನ್ ಫೋನು ಮತ್ತೆ ಮತ್ತೊಮ್ಮೆ ಇನ್ನೊಮ್ಮೆ ಯಾವತ್ತೂ ಎಂದಿಗೂ ಇನ್ನು ಮೇಲೆ ಇನ್ಮೇಲೆ ನನಗೆ ನಂಗೆ ನಮಗೆ ನನ್ನ ನಮ್ಮ ನಂಬರ್ ನಂಬರ್ಗೆ ಗೆ ದಯವಿಟ್ಟು ಪ್ಲೀಸ್ ಸರ್ ಮೇಡಂ ಮೇಡಮ್ ಸರಿ
phir fir dobara dubara mat karo karna kijiye kariye nahi nahin mujhe humein kabhi cheyakandi cheyoddu cheyyoddu malli vaddu inka naaku naku madabedi maadabedi matte beda nanage""")) for w in said.split())


# "sir" and "madam" are politeness only when spoken TO: "मैडम को", "ಸರ್ ಗೆ", "sir's number" or "call sir" is somebody else
_SIR = r"(?:sir|madam|ma'am|सर|मैडम|ಸರ್|ಮೇಡಂ|ಮೇಡಮ್|సార్|మేడం|మేడమ్)"
_ABOUT_SIR = re.compile(unicodedata.normalize("NFC",
    r"(?<![\w\u0900-\u0d7f])" + _SIR + r"\s*(?:(?:जी|గారి|గారు|ji)\s*)?(?:को|ಗೆ|ಅವರಿಗೆ|కి|కు|to|ko|ki|ku|ge|number|नंबर|नम्बर|ನಂಬರ್|నంబర్|నెంబర్)(?![\w\u0900-\u0d7f])"
    r"|\b(?:call|calling|phone|phoning|ring|contact|disturb|to)\s+" + _SIR + r"(?![\w\u0900-\u0d7f])"))


def _only_refusal(t: str) -> bool:
    return _ABOUT_SIR.search(t) is None and all(w in _REFUSAL_WORDS for w in _SPLIT.split(t) if w)


_A_NO = re.compile(r"(?<![\u0900-\u097f])(?:न|ना|नहीं|नही)(?![\u0900-\u097f])")
_SENTENCE_END = re.compile(r"[.?!।]+\s")
# "कल कॉल करना नहीं, फिर कॉल मत कीजिए": the "नहीं" belongs to what follows, whatever it says of the call before it
_WISH_HI = re.compile(unicodedata.normalize("NFC", r"(?:कॉल|फोन|फ़ोन|\b(?:call|phone))\s*(?:करना|करो|करें|कीजिए|कीजिये|करिए|करिये|कर\s*(?:लेना|देना|दो|लीजिए|दीजिए))(?![\u0900-\u097f])|\b(?:call|phone)\s+(?:karna|karo|karein|kijiye|kariye)\b"))


def _refusal_after(t: str) -> str | None:
    """(28 Dec 2026) "Call me tomorrow. No, don't call me again" said in one breath: what comes after the wish, or after the end of a sentence, is read by itself; the "tomorrow" before it takes nothing away from it. Final only when nothing else is in it (_only_refusal). A wish AFTER
    the refusal is part of what is read here, so it counts as before; so does "call me tomorrow, not now"."""
    if not (_REFUSAL_RE.search(t) or _HINT_NO.search(t) or _HINT_AWAY.search(t) or _A_NO.search(t)) or _later_only(t):   # (nearly every sentence: nothing to look for)
        return None
    found = None
    for wish, cut in sorted({(rx is not _SENTENCE_END, m.end()) for rx in (_DO_CALL, _WISH_HI, _SENTENCE_END) for m in rx.finditer(t)}, key=lambda one: one[1])[-6:]:
        rest = t[cut:]
        if rest.strip() and _NO_CALL_NOW.search(rest) is None and _refusal_of(t[:cut]) is None and (kind := _refusal_of(rest)) is not None:
            if kind == "stop" and wish and _only_refusal(rest):
                return "stop"
            found = "unsure"
    return found


def _both(t: str) -> tuple[str | None, ...]:
    kind = _refusal_of(t)
    return (kind,) if kind == "stop" else (kind, _refusal_after(t))


def _refusal_of(t: str) -> str | None:
    if _later_only(t):
        return None
    if _STOP_LATIN.search(t) or any(w in t for w in _STOP_INDIAN) or (_STOP_MIXED.search(t) and not any(_norm(w) in t for w in _NOT_NOW)):
        return "stop"
    if ("ಮತ್ತೆ ಕರೆ ಮಾಡಬೇಡಿ" in t or _OFF_OUR_LIST.search(t)) and _only_refusal(t):   # (ಕರೆ ಮಾಡಬೇಡಿ without "again" is asked about)
        return "stop"
    if _STOP_POLITE.search(t):
        return "unsure" if _LATER_RE.search(t) else "stop"
    if _STOP_WIDE.search(t):
        return "unsure" if _LATER_RE.search(t) else "stop"
    if _CALL_IT.search(t) or _OFF_SOMETHING.search(t):
        return "unsure"
    if (_DELETE_ME.search(t) and not _ANOTHER_NUMBER.search(t)) or _THREAT.search(t):   # also with "now" or "today" in it
        return "stop" if _TOTAL_RE.search(t) else "unsure"
    if (_STOP_DRAFT.search(t) or _COMPLAINT.search(t)) and not _LATER_RE.search(t) and not any(_norm(w) in t for w in _NOT_NOW):   # "don't call NOW" is not "never"
        return "stop" if _TOTAL_RE.search(t) else "unsure"
    if _do_not_hi(t):
        return "unsure"
    if not _CALLING_RE.search(t):
        return None
    if _TOTAL_RE.search(t):
        return "unsure" if _LATER_RE.search(t) else "stop"
    if _REFUSAL_RE.search(t) and not _LATER_RE.search(t):
        return "unsure"
    return None


# (27 Dec 2026) a turn that only ONE recogniser wrote down, and badly: a "no" word and a word for calling (or for a number that is to go away) anywhere in it. Far too wide to act on or to ask about in a call; it only makes the
# team look at the call afterwards. Letters are compared after in_its_letters(), so "డోంట్ కాల్" and "don't call" are both there.
_HINT_NO = re.compile(unicodedata.normalize("NFC", r"\b(?:do\s+not|don't|dont|not\s+to|never|stop|no\s+more)\b|\b(?:vaddu|vadd?andi|mat|beda)\b|డోంట్|డోన్ట్|డు\s*నాట్|(?<![\u0c00-\u0c7f])నాట్(?![\u0c00-\u0c7f])|స్టాప్|నెవర్|వద్ద|వొద్ద|ఒద్ద|యొద్ద|యద్ద|కండి|మానేయ|మానండి|ఆపండి|ఆపేయ"
                      r"|डोंट|डोन्ट|डू\s*नॉट|(?<![\u0900-\u097f])नॉट(?![\u0900-\u097f])|स्टॉप|नेवर|(?<![\u0900-\u097f])मत(?![\u0900-\u097f])|बंद\s*कर|ಡೋಂಟ್|ಡು\s*ನಾಟ್|(?<![\u0c80-\u0cff])ನಾಟ್(?![\u0c80-\u0cff])|ಸ್ಟಾಪ್|ನೆವರ್|ಬೇಡ|ಬ್ಯಾಡ|ನಿಲ್ಲಿಸ"))
_HINT_AWAY = re.compile(unicodedata.normalize("NFC", r"\b(?:disturb(?:ing)?|spam|harass\w*)\b|\b(?:remove|delete|block)\b[^.?!]*\bnumber\b|\bnumber\b[^.?!]*\b(?:remove|delete|block)\b|డిస్టర్బ్|స్పామ్|डिस्टर्ब|स्पैम|ಡಿಸ್ಟರ್ಬ್|ಸ್ಪ್ಯಾಮ್"
                        r"|(?:నంబర్|నెంబర్)[^.?!]*(?:డిలీట్|బ్లాక్|తీసేయ|తీసెయ్య)|(?:नंबर|नम्बर)[^.?!]*(?:डिलीट|ब्लॉक|हटा)|(?:ನಂಬರ್|ನಂಬರು)[^.?!]*(?:ಡಿಲೀಟ್|ಬ್ಲಾಕ್|ತೆಗೆ)"))


_HINT_NOTHING = re.compile(r"\bnumber\s+(?:plate|board|tag)s?\b|\bsorry\s+(?:to|for)\s+disturb(?:ing)?\b|\b(?:do\s+not|don't|dont)\s+(?:forget|worry|know|have|hesitate|cut)\b|\b(?:bus|metro)\s+stop\b"
                           r"|(?:\bcancel|క్యాన్సిల్|కాన్సిల్|कैंसल|कैंसिल|ಕ್ಯಾನ್ಸಲ್)\s*(?:చేయ|చెయ్య)?(?:కండి|ొద్దు|వద్దు|ద్దు)|(?:\bcancel|कैंसल|कैंसिल)\s*मत|(?:\bcancel|ಕ್ಯಾನ್ಸಲ್)\s*ಮಾಡಬೇಡಿ?|\b(?:do\s+not|don't|dont)\s+cancel\b")


def refusal_hint(text: str) -> bool:
    """Could this turn have been a "do not call me" that was written down badly? Only where refusal_kind() finds none (that one is acted on in the call itself), and never for a clear "please call" or "not now, call later"."""
    t = _HINT_NOTHING.sub(" ", _about_us(_without_their_place(_norm(text))[0])[0])
    if (rest := _ANOTHER_OF_THEIRS.sub(" ", t)) != t and _NEW_ONE.search(rest):
        t = rest
    if not (_HINT_AWAY.search(t) or (_HINT_NO.search(t) and (_CALLING_RE.search(t) or "ಕರೆ" in t))):
        return False
    return refusal_kind(text) is None and not not_now_but_later(text) and not wants_call(text)


def wants_call(text: str) -> bool:
    """The caller clearly says "please call ME" (en, te, hi, kn) and nothing else that could change it: it ends every older "do not call me". When in doubt, False."""
    return refusal_kind(text) is None and _clear_wish(text)


# RULE (29 Dec 2026): a FINAL "do not call" blocks a customer for good. A sentence with a word for stop, end or close in it is final only when it is one clear stop for us with nothing else in it: every word of it is in the short list
# below (calls, stopping, me, again, politeness, and the "now" of "stop calling me now"). That list is closed: no "not", no question word, no person, no other time. "don't stop the calls", "I told the bank to stop the calls" and "do you stop calls at night?" were final.
_STOP_WORDS = (r"\b(?:stop(?:s|ped|ping)?|end|close|closed|band|bandh|aapandi|apandi|aapeyandi|aapey|aapu|nillisi|nilsi|roko|rokiye)\b"
               r"|(?<![\u0c00-\u0c7f])(?:ఆప(?:ండి|ేయ|ెయ్|ేస|ుతా|గల|ు(?![\u0c00-\u0c7f]))|బంద్|స్టాప్|క్లోజ్|నిలిపి?(?:వ)?ేయ|మాన(?:ేయ|ండి))[\u0c00-\u0c7f]*"
               r"|(?<![\u0900-\u097f])(?:बंद|बन्द|स्टॉप|क्लोज|रोको|रोकिए|रोकिये|रोक\s*(?:दो|दीज|दें))|(?<![\u0c80-\u0cff])(?:ನಿಲ್ಲಿಸ|ನಿಲ್ಸಿ|ಬಂದ್|ಸ್ಟಾಪ್|ಕ್ಲೋಸ್)")
_STOP_IN_IT = re.compile(unicodedata.normalize("NFC", _STOP_WORDS))
_MANY_CALLS = re.compile(unicodedata.normalize("NFC", r"\bcalls\b|కాల్స్|కాల్లు|కాల్\s?లు|ఫోన్లు|ఫోన్స్|कॉल्स|कॉलें|ಕಾಲ್ಸ್|ಕಾಲ್\s?ಗಳ|ಕರೆಗಳ"))
_ONE_CALL = re.compile(r"\bcall\b|(?<![\u0c00-\u0c7f])కాల్(?![\u0c00-\u0c7f])|(?<![\u0900-\u097f])कॉल(?![\u0900-\u097f])|(?<![\u0c80-\u0cff])(?:ಕಾಲ್|ಕರೆ)(?![\u0c80-\u0cff])")
_TO_CALL = re.compile(unicodedata.normalize("NFC", r"\b(?:calling|phoning|ringing)\b|(?:\b(?:call|phone)|కాల్|ఫోన్|कॉल|फोन|फ़ोन|ಕಾಲ್|ಕರೆ|ಫೋನ್)\s*(?:cheyadam|cheyyadam|karna|aana|ma+do+du|చేయడం|చెయ్యడం|చేయటం|करना|आना|ಮಾಡುವುದ|ಮಾಡೋದ)"))
_NO_MANY = re.compile(unicodedata.normalize("NFC", r"(?:రాకూడదు|ಬರಬಾರದು|ొద్దు|వద్దు|ದಯವಿಟ್ಟು\s+ಬೇಡ|ಬೇಡ|ಬ್ಯಾಡ)|\b(?:vaddu|\w*oddu|beda)\b|(?<![\u0900-\u097f])मत(?![\u0900-\u097f])"))
_MAT_KIYA = re.compile(unicodedata.normalize("NFC", r"(?:कॉल|फोन|फ़ोन|\b(?:call|phone))\s*(?:मत\s*किया\s*कर|mat\s+kiya\s+kar)"))
_ONE_STOP_WORDS = frozenset(w for said in hindi_spellings(_norm("""
stop stopping end close call calls calling phone phoning ringing me us again any more anymore please pls plz kindly ok okay sorry sir madam ma'am thanks thank you your the these this all to now
band bandh aapandi apandi aapeyandi aapey aapu nillisi nilsi roko rokiye cheyadam cheyyadam cheyandi cheyyandi karna karo karein kijiye kariye kar do dijiye aana maadi madi maadodu madodu maadodannu andi ji naaku naku maaku mujhe humein nanage dayachesi kripya dayavittu
కాల్ కాల్స్ కాల్లు ఫోన్ ఫోను ఫోన్లు ఫోన్స్ ఆపండి ఆపేయండి ఆపెయ్యండి ఆపేయి ఆపెయ్ ఆపు నిలిపేయండి నిలిపివేయండి మానేయండి మానండి బంద్ స్టాప్ చేయండి చెయ్యండి చేసేయండి చేయి చెయ్యి చేయడం చెయ్యడం చేయటం ఈ మీ అన్నీ అన్ని ఇక ఇంక ఇకపై ఇకమీదట మళ్ళీ మళ్లీ నాకు మాకు ప్లీజ్ దయచేసి అండి అండీ సార్ మేడం మేడమ్ సరే
कॉल कॉल्स कॉलें फोन फ़ोन बंद बन्द स्टॉप रोको रोकिए रोकिये रोक करना आना करो करें कीजिए कीजिये कीजिएगा करिए करिये करिएगा कर दो दीजिए दीजिये दीजिएगा दें ये यह सब सारे सारी आगे आइंदा दोबारा फिर से मुझे हमें मुझको हमको प्लीज प्लीज़ कृपया जी सर मैडम ठीक है
ಕಾಲ್ ಕಾಲ್ಸ್ ಕರೆ ಕರೆಗಳು ಕರೆಗಳನ್ನು ಕರೆಗಳನ್ನ ಫೋನ್ ಫೋನು ನಿಲ್ಲಿಸಿ ನಿಲ್ಸಿ ನಿಲ್ಲಿಸಿಬಿಡಿ ನಿಲ್ಲಿಸು ಬಂದ್ ಸ್ಟಾಪ್ ಮಾಡಿ ಮಾಡಿಬಿಡಿ ಮಾಡುವುದನ್ನು ಮಾಡುವುದು ಮಾಡೋದನ್ನು ಮಾಡೋದು ಮಾಡೋದನ್ನ ಈ ನಿಮ್ಮ ಎಲ್ಲಾ ಎಲ್ಲ ಇನ್ನು ಮೇಲೆ ಇನ್ಮೇಲೆ ಮತ್ತೆ ನನಗೆ ನಂಗೆ ನಮಗೆ ದಯವಿಟ್ಟು ಪ್ಲೀಸ್ ಸರ್ ಮೇಡಂ ಮೇಡಮ್ ಸರಿ
""")) for w in said.split())
_WILL_YOU_STOP = frozenset(_norm("ఆపేస్తారా ఆపుతారా ఆపగలరా చేస్తారా దీని करेंगे करोगे देंगे ನಿಲ್ಲಿಸ್ತೀರಾ ನಿಲ್ಲಿಸುತ್ತೀರಾ ಮಾಡ್ತೀರಾ can will could would").split())   # a request in the form of a question: asked about, not final


# RULE (29 Dec 2026, second part): the one question ("shall we not call you again?") is asked only when the sentence is about OUR calls to THIS caller. The words such a sentence is made of beside the ones above; a word that is in neither list
# (a bank, a father, a loan, "ani cheppanu" to somebody) makes it somebody else's calls, and the model answers. DRAFT for te, hi, kn.
_TO_US_WORDS = _ONE_STOP_WORDS | _WILL_YOU_STOP | _REFUSAL_WORDS | frozenset(w for said in hindi_spellings(_norm("""
i i'm am want need would like you must should have has got to just make made be been told said tell asked saying already many times enough every day everyday daily always so such right today tomorrow onwards from at in the night morning evening after leave alone people keep dina roz har yaar interest interested and it is too much number here
meeru meeku nenu cheppanu cheppa ani kada chalu inka ravoddu rakudadu repati nunchi roju aap tum log bahut ho gaya bas main maine bola kaha ab aise neevu saaku helide anta nanu bega
మీరు మీకు నేను చెప్పాను చెప్పా చెప్పానుగా అని కదా చాలు చాలండి ఇలాంటి ఇలా రావొద్దు రాకూడదు రానివ్వకండి రోజూ రోజు ప్రతి ఎన్నిసార్లు చెప్పాలి ఆల్రెడీ రేపటి నుంచి నుండి ఇంటరెస్ట్ ఇంట్రెస్ట్ లేదు ఈరోజు ఇప్పుడు వెంటనే క్లోజ్ అన్నిటినీ కొంచెం ముందు
आप तुम लोग अब ऐसे ऐसी इतने रोज़ रोज बार बहुत हो गया बस मैंने आपको तुमको तुम्हें बोला कहा था है न ना पहले भी कितनी चाहिए मुझसे क्लोज कल अभी तुरंत अपने अपनी आपके आपकी तुम्हारे वाले आने नहीं मत किया हर यार इंटरेस्ट
ನೀವು ನಿಮಗೆ ನಾನು ಹೇಳಿದೆ ಹೇಳಿದ್ದೆ ಅಂತ ಸಾಕು ಇಂಥ ಇಂತಹ ದಿನಾ ಪ್ರತಿ ದಿನ ಎಷ್ಟು ಸಲ ಹೇಳಬೇಕು ಬೇಡ ಬೇಡಿ ಬರಬಾರದು ಬರೋದು ಈಗಲೇ ನಾಳೆಯಿಂದ ಇವತ್ತಿಂದ ಕ್ಲೋಸ್ ಸ್ವಲ್ಪ ಮೊದಲು ಇಂಟರೆಸ್ಟ್ ಇಲ್ಲ
""")) for w in _SPLIT.split(said) if w)
_YOUR_CALLS = re.compile(unicodedata.normalize("NFC", r"(?:\byour|మీ|आपके|आपकी|तुम्हारे|तुम्हारी|ನಿಮ್ಮ)\s+(?:phone\s+)?(?:calls?\b|calling\b|కాల్|ఫోన్|कॉल|फोन|ಕಾಲ್|ಕರೆ|ಫೋನ್)"))
_YOU_STOP_ME = re.compile(r"\b(?:you|u)\b[^.?!]*\b(?:stop|end)\b[^.?!]*\b(?:me|us|my\s+(?:phone|number)|this\s+number)\b")
_DID_YOU = re.compile(r"\b(?:did|have|has|had|why\s+did|when\s+did)\s+(?:you|they|he|she|we|i|it)\b[^.?!]*\bstop|\bstopped\b|(?:బంద్|స్టాప్)\s*(?:చేశా|చేసా|అయ)|ఆప(?:ేశా|ేసా|ారు|ాను)|(?:बंद|बन्द|स्टॉप)\s*(?:हो|हुआ|हुई|किया|कर\s*(?:दिया|दी(?!ज))|था|थी|क्यों)|ನಿಲ್ಲಿಸಿದ|(?:ಬಂದ್|ಸ್ಟಾಪ್)\s*(?:ಆ|ಮಾಡಿದ)")
_DO_NOT_STOP = re.compile(unicodedata.normalize("NFC",
    r"\b(?:not|don't|dont|never|shouldn't|won't)\s+(?:(?!call|phone|ring|contact|disturb|stop)[\w']+\s+){0,3}(?:stop|end|close)\b|\b(?:band|stop)\s+(?:mat|na|nahin?)\b|\b(?:aapakandi|aapoddu|nillisabedi)\b|\b(?:stop|band)\s+(?:cheyakandi|cheyoddu|ma+dabe+di)\b"
    r"|ఆప(?:ేయ|ెయ్య)?(?:కండి|ొద్దు|వద్దు|ద్దు|కు(?![\u0c00-\u0c7f]))|(?:బంద్|స్టాప్|stop)\s*(?:చేయ|చెయ్య)(?:కండి|ొద్దు|వద్దు|ద్దు)|(?:बंद|बन्द|स्टॉप|रोक|stop)\s*(?:कर(?:ना|ो|ें)?\s*)?(?:मत|नहीं|नही|ना|न)(?![\u0900-\u097f])(?!\s*(?:कॉल|फोन))"
    r"|ನಿಲ್ಲಿಸಬೇಡ|ನಿಲ್ಲಿಸಬಾರದ|(?:ಬಂದ್|ಸ್ಟಾಪ್|stop)\s*ಮಾಡಬೇಡ"))
# somebody said it to somebody, or somebody else is to stop or is called; "I told you" is to us
_OTHERS_CALLS = re.compile(unicodedata.normalize("NFC",
    r"\b(?:told|tell|asked|ask)\s+(?!you\b)(?:the\s+|my\s+|them\b|him\b|her\b|me\b|\w+\s+to\b|\w+\s+\w+\s+to\b)|\b(?!i\b|we\b|you\b)\w+\s+(?:told|asked)\s+(?:me|you|us|them|him|her|my)\b|\b(?<!you )(?:he|she|they|everybody|everyone|people|somebody)\s+(?:said|says|say|told|keep|should|must|want|wants|never|will)\b"
    r"|\b(?:the|my|his|her|our|a|some)\s+(?!calls?\b|calling\b)[\w']+\s+(?:should|must|has\s+to|have\s+to|wants?\s+(?:me\s+|us\s+|you\s+)?to|needs?\s+to|said|says)\b[^.?!]*\bstop|\bstop\s+(?:the\s+|these\s+|all\s+)?(?:phone\s+)?(?:calls?|calling)\s+from\s+(?!you\b|your\b|this\b|here\b|now\b|today\b|tomorrow\b)"
    r"|\bstop\s+(?:call|phone)\s+(?!me\b|us\b|again\b|now\b|here\b|please\b|my\b|this\b|at\b|it\b)\w|\b(?:should|can|must|shall|do|if|when|before|will)\s+(?:i|we)\s+(?:\w+\s+)?stop\b|\b(?:do|does|did)\s+(?!you\b|your\b)[\w']+\s+stop\b|\bi(?:\s+will|'ll|\s+have\s+to|\s+must|\s+did|\s+cannot|\s+can't|\s+had\s+to)\s+stop\b"
    r"|(?<![\u0900-\u097f])(?!(?:मुझ|हम|आप|तुम|नंबर|नम्बर)(?:को)?\s)[\u0900-\u097f]+\s+को\s+(?:\S+\s+){0,2}?(?:कॉल|फोन|फ़ोन)|\b(?!maine\b|main\b)\w+\s+ne\s+(?:\w+\s+)?(?:kaha|bola|bataya)\b|(?<![\u0900-\u097f])(?!मैं)[\u0900-\u097f]+\s+ने\s+(?:\S+\s+)?(?:कहा|बोला|बताया)|(?:कहा|बोला|कह|बोल|बोलते|कहते)(?![\u0900-\u097f]).*(?:बैंक|उन)|(?:बैंक|उन|सब)(?![\u0900-\u097f]).*(?:कहा|बोला|कह|बोल)"
    r"|(?:అన్నా(?:రు|డు|ది)|అంటున్నా|అంటారు|అంది(?![\u0c00-\u0c7f]))|(?!మీకు|నాకు|మాకు)(?<![\u0c00-\u0c7f])[\u0c00-\u0c7f]+(?:కి|కు|తో)(?![\u0c00-\u0c7f]).*(?:చెప్పా|చెప్పండి)|(?:ಅಂದ(?:ರು|್ರು)|ಅಂತಾರೆ|ಅಂದಳು|ಅಂದನು)|(?!ನಿಮಗೆ|ನನಗೆ|ನಮಗೆ)(?<![\u0c80-\u0cff])[\u0c80-\u0cff]+(?:ಗೆ|ಕ್ಕೆ)(?![\u0c80-\u0cff]).*ಹೇಳಿದ"))
_I_TOLD_YOU = re.compile(r"\bi(?:'ve|\s+have)?\s+(?:already\s+)?(?:told|asked)\s+(?:you|u)\b")
_NO_QUESTION = re.compile(unicodedata.normalize("NFC", r"\bhow\s+(?:many\s+times|often)\b|ఎన్నిసార్లు|ఎన్ని\s+సార్లు|(?:కదా|ना)\W*$|कितनी\s+बार|ಎಷ್ಟು\s+(?:ಸಲ|ಸಾರಿ|ಬಾರಿ)"))   # "how many times must I say it?", "... कर दीजिए ना"
_LEAVE_ME = re.compile(r"(?<!don't )(?<!dont )(?<!not )(?<!never )\bleave\s+(?:me|us)\s+alone\b")


def _about_our_calls(text: str, t: str, was: str | None, many: bool) -> bool:
    """Is this sentence, with a word for stopping in it, about our calls to this caller?"""
    from app.telephony import closing

    if _DO_NOT_STOP.search(t) or _DID_YOU.search(t):
        return False
    words = [w for w in _SPLIT.split(t) if w]
    if all(w in _ONE_STOP_WORDS or w in _WILL_YOU_STOP for w in words):   # one call: perhaps this one. The phone itself ("फोन बंद करो"): nothing
        return many or was is not None or _ONE_CALL.search(t) is not None or _TO_CALL.search(t) is not None
    if _I_TOLD_YOU.search(t) or _YOUR_CALLS.search(t):
        return was is not None or many
    if _OTHERS_CALLS.search(t):
        return False
    ours = (many or _TO_CALL.search(t) is not None) and any(all(w in _TO_US_WORDS for w in _SPLIT.split(c) if w) and (_near_each_other(c) or _TO_CALL.search(c) is not None) for c in re.split(r"[.!।;]" if _TO_CALL.search(t) else r"[.!।,;]", t))
    if "?" in t or (closing.is_question(text) and not (ours and _NO_QUESTION.search(t))):
        return _YOUR_CALLS.search(t) is not None or _YOU_STOP_ME.search(t) is not None
    if was is not None:
        return True
    return ours


def _certain(text: str, was: str | None) -> str | None:
    """`was`, the answer of the lists, held to the two RULES above."""
    t = _norm(text)
    many = _MANY_CALLS.search(t) is not None
    words = [w for w in _SPLIT.split(t) if w]
    if was is None and "?" not in t and _LEAVE_ME.search(t) and all(w in _TO_US_WORDS for w in words):
        return "unsure"
    if _STOP_IN_IT.search(t) is None:
        if was == "unsure" and _DO_NOT_STOP.search(t):
            return None   # "కాల్స్ ఆపవద్దు"
        if was is None and _LATER_RE.search(t) is None and "?" not in t and ((many and _NO_MANY.search(t) and all(w in _TO_US_WORDS for w in words)) or any(_MAT_KIYA.search(s) for s in hindi_spellings(t))):
            return "unsure"   # "కాల్స్ రావొద్దు", "ಕರೆಗಳು ಬೇಡ", "फोन मत किया करो"
        return was
    if "?" not in t and _ABOUT_SIR.search(t) is None and (was == "stop" or many) and all(w in _ONE_STOP_WORDS for w in words):
        return "stop"
    if was is not None and "?" not in t and (kinds := {_refusal_by_the_lists(c) for c in re.split(r"[.!।,;]", t) if _STOP_IN_IT.search(c) is None} - {None}):   # a part of its own that is a refusal without any such word ("stop it. Don't call me again") counts as before
        return "stop" if was == "stop" and "stop" in kinds else "unsure"
    return "unsure" if _about_our_calls(text, t, was, many) else None


def _near_each_other(t: str) -> bool:
    """Stopping and calls in one breath: at most three words between them."""
    return (a := _MANY_CALLS.search(t)) is not None and any(len(t[min(a.end(), s.end()) : max(a.start(), s.start())].split()) <= 3 for s in _STOP_IN_IT.finditer(t))


# what may stand behind the "yes" to "shall we not call you again?": refusing, calling, politeness
_YES_AND = (_REFUSAL_WORDS | _ONE_STOP_WORDS | frozenset(_norm("yes yeah yep haan ha right correct that's fine sure exactly అవును అవునండి అవునండీ ఔను హా అలాగే हाँ हां बिल्कुल सही ಹೌದು ಹಾಂ ಆಯ್ತು").split()))
_SAID_BEFORE = frozenset("i want you to told said already am i'm not interested".split())


# (29 Dec 2026) the short answers to that question, and to it only: "చేయొద్దు", "मत करो", "ಮಾಡಬೇಡಿ", "please don't". Each piece of the answer is one of these; a word that is none of them and is not politeness, "me", "again" or a word for
# calling makes it a sentence, read as anywhere else. DRAFT for te, hi and kn, no native speaker has read it.
_B, _E = r"(?<![\w\u0900-\u0d7f])(?:", r")(?![\w\u0900-\u0d7f])"
_DO_TE, _DO_LATIN = r"(?:చేయ|చెయ్య|చెయ్|చేయ్)", r"che(?:y|yy|i)"
_DO_HI = r"(?:करो|करें|करे|करिए|करिये|करिएगा|कीजिए|कीजिये|कीजिएगा|कीजियेगा|करना|करते|करा|कर\s*(?:दो|दीजिए|दीजिये|दें|देना|लो|लीजिए|लेना))"
_DO_HI_LATIN = r"(?:karo|karein|kare|kariye|kijiye|kijiyega|karna|kar\s+(?:do|dijiye|dena|lo|lena))"
_STOP_BARE = r"(?:ఆప(?:ండి|ేయండి|ెయ్యండి|ేయి|ెయ్|ు|ేసేయండి)|మాన(?:ేయండి|ండి)|(?:बंद|बन्द)|रोक(?:ो|िए|िये)|रोक\s*(?:दो|दीजिए|दीजिये|दें)|ನಿಲ್ಲಿಸಿ(?:ಬಿಡಿ)?|ನಿಲ್ಸಿ|(?:బంద్|స్టాప్|క్లోజ్|stop|band|स्टॉप|ಬಂದ್|ಸ್ಟಾಪ್)|a+pandi|a+peyandi|a+pey|nillisi|nilsi|roko)"
_PIECES: tuple[tuple[str, re.Pattern[str]], ...] = tuple((name, re.compile(unicodedata.normalize("NFC", _B + words + _E))) for name, words in (
    # what they do not want: "not interested", "వద్దు", "ಬೇಡ"
    ("not_wanted", r"(?:not|no)\s+interested|no\s+interest|no\s+need|not\s+(?:needed|required|necessary)|(?:don't|dont|do\s+not)\s+(?:want|need)(?:\s+(?:it|that|any|calls?))?|(?:ఇంటరెస్ట్|ఇంట్రెస్ట్|ఇంట్రస్ట్|ఆసక్తి|interest)\s*(?:లేదు|లేదండి|లేదండీ|ledu)"
                   r"|(?:ఇంటరెస్ట్|ఇంట్రెస్ట్)\s*లేను|(?:వద్దు|వద్దండి|వద్దండీ|వొద్దు|ఒద్దు|అక్కర్లేదు|అక్కర్లేదండి)|అవసరం\s*(?:లేదు|లేదండి)|vadd?h?u|vaddandi|vodd?h?u|akkarledu|avasaram\s+ledu"
                   r"|(?:इंटरेस्ट|इंट्रेस्ट|दिलचस्पी|interest)\s*(?:नहीं|नही|nahi|nahin)(?:\s*(?:है|hai))?|(?:नहीं|नही)\s*चाहिए|(?:ज़रूरत|जरूरत)\s*(?:नहीं|नही)(?:\s*है)?|nahin?\s+chahiye|zaroorat\s+nahin?(?:\s+hai)?"
                   r"|(?:ಇಂಟರೆಸ್ಟ್|ಇಂಟ್ರೆಸ್ಟ್|ಆಸಕ್ತಿ|interest)\s*(?:ಇಲ್ಲ|illa)|ಬೇಡ|ಬೇಡಿ|ಬ್ಯಾಡ|ಬೇಡಪ್ಪ|ಬೇಡಮ್ಮ|ಬೇಕಾಗಿಲ್ಲ|ಅಗತ್ಯ\s*ಇಲ್ಲ|bedaa?|bedi|byada|bekagilla"),
    # "do not stop": the opposite, whatever stands beside it
    ("go_on", r"(?:not|don't|dont|never)\s+(?:ever\s+)?stop(?:\s+(?:it|them|calling))?|ఆప(?:ేయ|ెయ్య)?(?:కండి|ొద్దు|వద్దు|ొద్దండి)|(?:బంద్|స్టాప్)\s*" + _DO_TE + r"(?:కండి|ొద్దు|వద్దు)|(?:बंद|बन्द|स्टॉप)\s*(?:मत|न|ना|नहीं|नही)\s*" + _DO_HI
              + r"|(?:बंद|बन्द)\s*" + _DO_HI + r"\s*मत|रोको\s*मत|मत\s*रोको|band\s+(?:mat|na|nahin?)\s+" + _DO_HI_LATIN + r"|ನಿಲ್ಲಿಸಬೇಡಿ?|(?:ಬಂದ್|ಸ್ಟಾಪ್)\s*ಮಾಡಬೇಡಿ?|a+pakandi|a+poddu|nillisabedi"),
    ("do_not", r"(?:do\s+not|don't|dont|never|should\s+not|shouldn't|must\s+not|mustn't|better\s+not)(?:\s+(?:do|call|calling|phone|ring))?(?:\s+(?:it|that|so))?|" + _DO_TE + r"(?:ొద్దు|ొద్దండి|ొద్దండీ|ద్దు|వద్దు|వద్దండి|వద్దండీ|వలదు|కండి|కూడదు|కు)|" + _DO_LATIN + r"(?:oddu|addu|avaddu|akandi|akudadu|aku|oddandi)"
               r"|(?:मत|नहीं|नही)\s*(?:किया\s*)?करना(?:\s*(?:है|जी))?|(?:मत|न|ना)\s*(?:किया\s*)?" + _DO_HI + r"|" + _DO_HI + r"\s*(?:मत|नहीं|नही)|मत|(?:mat|na)\s+(?:kiya\s+)?" + _DO_HI_LATIN + r"|nahin?\s+karna(?:\s+hai)?|" + _DO_HI_LATIN + r"\s+(?:mat|nahin?)|mat"
               r"|ಮಾಡ್?ಬೇಡ(?:ಿ|ಿರಿ|ಪ್ಪ|ಮ್ಮ)?|ಮಾಡ್?ಬಾರದು|ಮಾಡ(?:ೋದು|ುವುದು)\s*ಬೇಡ|ma+da?be+d[ai]"),
    ("stop", _STOP_BARE + r"(?:\s*(?:చేయండి|చెయ్యండి|చేసేయండి|చేయి|ಮಾಡಿ|ಮಾಡಿಬಿಡಿ|cheyandi|cheyyandi|ma+di|it|that|this|them|" + _DO_HI + r"|" + _DO_HI_LATIN + r"))?"),
    ("do", r"(?:do|call|phone|ring|go\s+ahead|continue|carry\s+on|(?:you\s+)?(?:can|may)(?:\s+(?:do|call|phone|ring))?)|" + _DO_TE + r"(?:ండి|ండీ|ి|ొచ్చు|వచ్చు|ు)|చేసుకోండి|చేస్తూ\s*ఉండండి|చేయి|" + _DO_LATIN + r"(?:andi|ochu|occhu)|" + _DO_HI + r"(?:\s*(?:रहो|रहिए|हैं|हो))?|कर\s*सकते(?:\s*(?:हैं|हो))?|" + _DO_HI_LATIN + r"|kar\s+sakte"
           r"|ಮಾಡಿ|ಮಾಡಿರಿ|ಮಾಡ್ರಿ|ಮಾಡಬಹುದು|ಮಾಡ್ಬಹುದು|ಮಾಡು|ಮಾಡ್ತಾ\s*ಇರಿ|ma+di|ma+dabahudu"),
    ("yes", r"yes|yeah|yep|yup|ya|correct|right|exactly|absolutely|definitely|certainly|sure|of\s+course|that's\s+(?:right|correct|fine)|హా|హాఁ|ఆఁ|అవును|అవునండి|అవునండీ|ఔను|ఔనండి|నిజమే|avunu|avunandi|avnu|haa*n?|हाँ|हां|हा|बिल्कुल|बिलकुल|सही(?:\s*है)?|ji\s+haa*n?|bilkul|ಹೌದು|ಹೌದಪ್ಪ|ಹೌದಮ್ಮ|ಹಾಂ|ಹಾ|ಹೂಂ|ಹೂ|howdu|haudu|houdu"),
    ("no", r"no|not|nope|nah|లేదు|లేదండి|లేదండీ|కాదు|కాదండి|నో|ledu|kaa?du|नहीं|नही|ना|न|नो|nahin?|ಇಲ್ಲ|ಇಲ್ಲಪ್ಪ|ಅಲ್ಲ|ನೋ|illa|alla"),
))
_BESIDE_IT = frozenset(w for said in hindi_spellings(_norm("""
please pls plz kindly ok okay sorry sir madam ma'am thanks thank you ji andi me us again any more anymore ever just it that this calls call phone calling number my our i i'm am i've said told already you then well oh ah hmm naku naaku maaku malli inka mujhe humein phir fir dobara ab theek hai thik nanage matte innu sari sare bhai anna akka
ప్లీజ్ దయచేసి అండి అండీ సార్ మేడం మేడమ్ సరే సరేనండి ఓకే నాకు మాకు నన్ను మళ్ళీ మళ్లీ ఇంకోసారి మరోసారి ఇక ఇంక ఇంకా ఇకపై ఇంకెప్పుడూ ఎప్పుడూ కాల్ కాల్స్ ఫోన్ అలాగే ఈ నంబర్ నంబర్‌కి కి మీరు అన్నా అక్కా థాంక్స్ థాంక్యూ
प्लीज प्लीज़ कृपया जी सर मैडम ठीक है ओके अच्छा मुझे हमें मुझको हमको फिर से दोबारा दुबारा कभी भी अब आगे कॉल कॉल्स फोन फ़ोन इस नंबर पर आप भाई भैया दीदी धन्यवाद शुक्रिया
ಪ್ಲೀಸ್ ದಯವಿಟ್ಟು ಸರ್ ಮೇಡಂ ಮೇಡಮ್ ಸರಿ ಓಕೆ ಆಯ್ತು ನನಗೆ ನಂಗೆ ನಮಗೆ ಮತ್ತೆ ಮತ್ತೊಮ್ಮೆ ಇನ್ನೊಮ್ಮೆ ಇನ್ನು ಮೇಲೆ ಇನ್ಮೇಲೆ ಯಾವತ್ತೂ ಕಾಲ್ ಕಾಲ್ಸ್ ಕರೆ ಫೋನ್ ಈ ನಂಬರ್ ನಂಬರ್‌ಗೆ ಗೆ ನೀವು ಅಣ್ಣ ಅಕ್ಕ ಧನ್ಯವಾದ ಥ್ಯಾಂಕ್ಸ್
""")) for w in _SPLIT.split(said) if w)


_NOW = frozenset(_norm("now ఇప్పుడు ఇప్పుడే अभी ಈಗ ippudu abhi iga eega").split())   # "stop now" is a stop, "not now" is not
# beside a "yes" and nothing else these say more than yes: "हाँ कॉल ..." may have been "yes, do call"
_MORE_THAN_YES = frozenset(w for said in hindi_spellings(_norm("""call calls phone calling number again now more anymore ever me us you i i'm am i've said told already my our malli inka phir fir dobara ab matte innu
మళ్ళీ మళ్లీ ఇంకోసారి మరోసారి ఇక ఇంక ఇంకా ఇకపై కాల్ కాల్స్ ఫోన్ నంబర్ నంబర్‌కి నాకు మాకు నన్ను మీరు फिर दोबारा दुबारा कभी अब आगे कॉल कॉल्स फोन फ़ोन नंबर मुझे हमें आप ಮತ್ತೆ ಮತ್ತೊಮ್ಮೆ ಇನ್ನೊಮ್ಮೆ ಇನ್ನು ಮೇಲೆ ಇನ್ಮೇಲೆ ಕಾಲ್ ಕಾಲ್ಸ್ ಕರೆ ಫೋನ್ ನಂಬರ್ ನಂಬರ್‌ಗೆ ನನಗೆ ನಂಗೆ ನಮಗೆ ನೀವು""")) for w in _SPLIT.split(said) if w)


def _short_answer(t: str) -> str | None:
    """The answer read piece by piece: "stop", "unsure", or None when something else is said in it."""
    found: set[str] = set()
    rest = t
    for name, words in _PIECES:
        if words.search(rest) is not None:
            found.add(name)
            rest = words.sub(" , ", rest)
    left = [w for w in _SPLIT.split(rest) if w]
    if any(w not in _BESIDE_IT and not gendered_words(w) and not (w in _NOW and "stop" in found) for w in left):
        return None
    if "?" in t or "do" in found or "go_on" in found:   # a "do" beside a "no" or a "yes" ("అవును చేయండి", "ಬೇಡ ಬೇಡ ಮಾಡಿ") is not clear
        return "unsure"
    return "stop" if found & {"do_not", "stop", "not_wanted"} or (found == {"yes"} and not _MORE_THAN_YES & set(left)) else "unsure"


def confirm_answer(text: str) -> str:
    """The caller's answer to "shall we not call you again?": "stop" (a yes and nothing else, or any refusal), "call_ok" (clearly asks to be called), "unsure" (anything else, also "yes, you can call me"
    and "हाँ जी, साड़ी कितने की है?"): the call goes on, and the Owner is asked to look."""
    t = " ".join(_norm(text).split())
    if wants_call(text):
        return "call_ok"
    if bare_yes(text) or refusal_kind(text) == "stop":   # (what is final anywhere in a call is final here)
        return "stop"
    for said in hindi_spellings(t):
        if (short := _short_answer(said)) is not None:
            return short
    yes = _YES.search(t)
    if yes and "?" not in t and not _SPLIT.sub("", t[yes.end():]):   # a yes in another language: "ஆமா"
        return "stop"
    left = [w for w in _SPLIT.split(_REFUSAL_RE.sub(" ", t)) if w and not gendered_words(w)]
    if "?" not in t and refusal_kind(text) == "unsure" and all(w in _YES_AND or w in _SAID_BEFORE for w in left):   # "I want you to stop calling me" once more
        return "stop"
    return "unsure"


def says_wont_call(reply: str) -> bool:
    """The assistant's reply tells the caller that we will not call them again."""
    return any(_WONT_CALL.search(t) for t in hindi_spellings(_norm(reply)))


def voicemail_greeting(text: str) -> bool:
    """The "person" is a mailbox, a network message or a phone menu."""
    t = _norm(text)
    return bool(_VOICEMAIL_LATIN.search(t)) or any(w in t for w in _VOICEMAIL_INDIAN)


# 24 Dec 2026: "मैं मालिक से बात करके बताऊँगा" (their husband, boss or own owner: they will ask and tell us) held the words of a wish and ended the call. Both halves must be there: they talk or ask, and THEN they tell or call.
_ASK_AND_TELL_US = re.compile(unicodedata.normalize("NFC",
    r"\b(?:talk|speak|ask|check|discuss)\b(?:(?!\b(?:talk|speak|ask|check|discuss)\b)[^.?!])*\b(?:and|then)\b(?:(?!\b(?:talk|speak|ask|check|discuss)\b)[^.?!])*\b(?:tell\s+you|let\s+you\s+know|(?:i'll|i\s+will)\s+call(?:\s+you)?|get\s+back\s+to\s+you|inform\s+you)\b|"
    r"(?:మాట్లాడి|అడిగి|కనుక్కుని|మాట్లాడిన\s+తర్వాత|మాట్లాడాక)(?![\u0C00-\u0C7F])[^.?!]*?(?:చెప్తా|చెబుతా|(?:call|కాల్|ఫోన్)\s*చేస్తా)(?:ను|ం|ము|నండి)?(?![\u0C00-\u0C7F])|"
    r"(?:बात\s*कर|पूछ)\s*(?:के|कर)(?![\u0900-\u097F])[^.?!।]*?(?:बता\s*(?:ऊ|ता|ती|ते|एंगे|एँगे|दूँग|दूंग|देत)|(?:call|कॉल|फोन)\s*कर(?:ूँग|ूंग|ता|ती))|"
    r"\bbaat\s+kar\s*ke\b[^.?!]*?\bbata|"
    r"(?:ಮಾತಾಡಿ|ಮಾತನಾಡಿ|ಕೇಳಿ|ಕೇಳ್ಕೊಂಡು)(?![\u0C80-\u0CFF])[^.?!]*?(?:ಹೇಳ್ತೀನಿ|ಹೇಳ್ತೇನೆ|ಹೇಳುತ್ತೇನೆ|ಹೇಳ್ತೀವಿ|ತಿಳಿಸ್ತೀನಿ|(?:call|ಕಾಲ್|ಫೋನ್)\s*ಮಾಡ್ತೀನಿ)"))
_LANDLORD = re.compile(r"(?:\b(?:house|flat)\s*|(?:ఇంటి|मकान|ಮನೆ)\s*)(?:owner|ఓనర్|యజమాని|मालिक|ओनर|ಓನರ್|ಮಾಲೀಕ)")   # nobody of the shop


# no wish either (reviews of 26 and 27 Dec 2026): a bank's manager, a talk that was had, a talk that is not wanted, in both scripts. In doubt it IS a wish: "your bank manager", or "again" and any wish for a talk in the same turn
_WHO = r"(?:owner|manager|ఓనర్|మేనేజర్|ओनर|मैनेजर|मालिक|ಓನರ್|ಮ್ಯಾನೇಜರ್|ಮಾಲೀಕ\w*)"
_BANK = re.compile(unicodedata.normalize("NFC", r"(?:\bbank|బ్యాంక(?:్|ు)|बैंक|ಬ್ಯಾಂಕ್)\s+" + _WHO))
_YOURS = re.compile(r"(?<![^\s,])(?:మీ|आप|आपका|आपकी|आपके|तुम्हारे|तुम्हारी|ನಿಮ್ಮ|your|aapke|mee)(?![^\s])")
_NO_TALK = re.compile(unicodedata.normalize("NFC",
    _WHO + r"\s*(?:जी\s+)?से\s+(?:मेरी\s+)?बात\s+(?:हो\s*(?:गई|गयी|चुकी)|हुई|कर\s+(?:ली|चुक\w*)|की\s+(?:थी|है)|नहीं\s+कर(?:नी|ना)(?!\S)|(?:करने|करनी|करना)\s+(?:की\s+)?(?:ज़रूरत\s+|जरूरत\s+)?(?:नहीं|नही))|"
    + _WHO + r"\s*తో\s+(?:మాట్లాడాను|మాట్లాడేశాను|మాట్లాడేసాను|మాట్లాడాల్సిన\s+(?:అవసరం|పని)\s+లేదు|మాట్లాడక్కర్లేదు|మాట్లాడనవసరం\s+లేదు)|"
    + _WHO + r"\s*ಜೊತೆ\s+(?:ಮಾತಾಡಿದೆ|ಮಾತಾಡಿದ್ದೇನೆ|ಮಾತಾಡಿದ್ದೀನಿ|ಮಾತಾಡಬೇಕಾಗಿಲ್ಲ|(?:ಮಾತಾಡೋದು|ಮಾತಾಡಿಸೋದು|ಮಾತಾಡಿಸುವುದು)\s+ಬೇಡ|ಮಾತಾಡ(?:ಿಸ)?ಬೇಡಿ?|ಮಾತಾಡಿಸಿ\s+(?:ಅಂತ|ಎಂದು)\s+(?:ನಾನು\s+)?ಹೇಳಿಲ್ಲ)"))
_AGAIN = re.compile(unicodedata.normalize("NFC", r"\bagain\b|फिर|दोबारा|दुबारा|वापस|एक\s+बार|మళ్ళీ|మళ్లీ|మరోసారి|ఇంకోసారి|ఇంకొకసారి|ಮತ್ತೆ|ಮತ್ತೊಮ್ಮೆ|ಇನ್ನೊಮ್ಮೆ|ಇನ್ನೊಂದು\s+ಸಲ"))
_STILL = re.compile(unicodedata.normalize("NFC",
    r"\b(?:but|want|need|connect)\b|लेकिन|मगर|नहीं|नही|करनी|करना|करवा|करा|कराइ|बुला|चाहिए|కానీ|మాట్లాడాలి|మాట్లాడించ|మాట్లాడొచ్చా|కావాలి|ఇవ్వండి|ಆದರೆ|ಆದ್ರೆ|ಮಾತಾಡಬೇಕು|ಮಾತನಾಡಬೇಕು|ಮಾತಾಡಿಸ|ಬೇಕು|ಕೊಡಿ"))


def _without_no_wish(t: str) -> str:
    if _AGAIN.search(t) is None:
        t = _NO_TALK.sub(lambda m: m.group() if _STILL.search(t, m.end()) else " ", t)
    return _BANK.sub(lambda m: m.group() if _YOURS.search(re.split(r"[.?!।;]", t[: m.start()])[-1]) else " ", t)


def _of_a_wish(text: str) -> str:
    """The turn without "I will ask somebody and tell you" and without a landlord: only those words go, so a wish anywhere else in the turn still counts, with or without a comma between."""
    spelled = hindi_spellings(_norm(text))[-1]
    if not any(rx.search(spelled) for rx in (_ASK_AND_TELL_US, _LANDLORD, _BANK, _NO_TALK)):
        return text
    return _without_no_wish(_LANDLORD.sub(" ", _ASK_AND_TELL_US.sub(" ", spelled)))


def person_asked_explicitly(text: str) -> bool:
    """The caller asks to TALK to a human (a person, the owner, the manager): always a hand-over, even when the sentence also says "human"."""
    t = _norm(_of_a_wish(text))
    if _PERSON_LATIN.search(t) or any(_norm(w) in t for w in _PERSON_INDIAN) or _team_asked(t):
        return True
    if any((wish := _PERSON_WISH.search(c)) and not _WISH_UNDONE.search(c, wish.end()) and not _NOT_OURS.search(_HAVE_ME_TALK.sub(" ", c)) for c in re.split(r"[.?!।;]", _norm(in_its_letters(t)))):
        return True
    mixed = _norm(in_its_letters(t))   # "owner తో మాట్లాడాలి"; not "మా owner తో" (their own)
    return mixed != t and any(any(_norm(w) in c for w in _PERSON_INDIAN) and not _NOT_OURS.search(c) for c in re.split(r"[.?!।;]", mixed))


def _team_asked(t: str) -> bool:
    """A wish to talk to somebody of the business's team, looked at one clause at a time."""
    return any((_TEAM_LATIN.search(c) or _TEAM_INDIAN.search(c)) and not _NOT_OURS.search(c) for c in re.split(r"[.?!।;]", t))


def person_requested(text: str) -> bool:
    """Any request for a person: the explicit ones, or "a real person" (the caller checks the identity question first for that one)."""
    return person_asked_explicitly(text) or bool(_REAL_PERSON.search(_norm(_of_a_wish(text))))
