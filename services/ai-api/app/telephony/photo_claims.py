"""No photo is said to be sent when none was (25 Dec 2026, the review of CALL_SAMPLES: "Yes, I have sent the photos to your WhatsApp" was spoken and nothing had gone). An incoming call's model cannot send anything,
so what it says about photos is checked by code, whatever the business is and whatever the switches are:

  * `claims(sentence, about)`: "ours" (photos were sent, are being sent, will be sent or are on their way) is never spoken: the voice's guard says the real state instead;
    "theirs" ("the team will send you the photos") may be said only once the business's to-do is written, like every other promise that somebody follows up;
  * `asks_if_sent(text, about)`: the caller asks whether the photos were sent or say that they did not come: the code answers, not the model.

`about`: photos were spoken of a moment ago, so "yes, I have sent them" is about photos too. An offer or a question is no claim. Pure functions for English, Telugu, Hindi and Kannada (also in Latin letters where
people write so); no words are kept or logged. No native speaker has read the Telugu, Hindi and Kannada forms."""

# ruff: noqa: E501

from __future__ import annotations

import re
import unicodedata

from app.borrowed_words import in_its_letters, without_hyphens
from app.telephony.whatsapp_word import one_way

_TE, _HI, _KN = r"\u0c00-\u0c7f", r"\u0900-\u0963\u0966-\u097f", r"\u0c80-\u0cff"
_F = re.IGNORECASE | re.DOTALL


def _norm(text: str) -> str:
    text = in_its_letters(without_hyphens(unicodedata.normalize("NFC", text))).replace("\u200c", "").replace("\u200d", "").replace("\u2019", "'")
    return " ".join(unicodedata.normalize("NFD", text).replace("\u093c", "").split()) if re.search(f"[{_HI}]", text) else " ".join(text.split())   # (a Hindi dot below is written or left out)


_PHOTO = re.compile(
    rf"\b(?:photo(?:s|es|graphs?)?|pics?|pictures?|images?|catalogues?|catalogs?|brochures?)\b|(?:ఫోటో|ఫొటో|ఫోటొ|పిక్చర్|కేటలాగ్|క్యాటలాగ్|బ్రోచర్)[{_TE}]*|(?:फोटो|तस्वीर|पिक्चर|कैटलॉग|कैटलोग|ब्रोशर)[{_HI}]*|(?:ಫೋಟೋ|ಫೊಟೋ|ಫೋಟೊ|ಪಿಕ್ಚರ್|ಕ್ಯಾಟಲಾಗ್|ಬ್ರೋಷರ್)[{_KN}]*", _F)
# shown in photos too, but only when WhatsApp is named in the same sentence (a sample may be a sample of blood)
_SHOWN = re.compile(rf"\b(?:samples?|designs?|models?|collections?|menu(?:\s+card)?|videos?)\b|(?:శాంపిల్|సాంపిల్|డిజైన్|మెనూ|వీడియో)[{_TE}]*|(?:सैंपल|सैम्पल|डिजाइन|मेन्यू|मेनू|वीडियो)[{_HI}]*|(?:ಸ್ಯಾಂಪಲ್|ಡಿಸೈನ್|ಮೆನು|ವಿಡಿಯೋ|ವೀಡಿಯೊ)[{_KN}]*", _F)
_WHATSAPP = re.compile(r"whats?\s?app|వాట్సాప్|వాట్సప్|वॉट्सऐप|वॉट्सएप|वाट्सएप|वाट्सऐप|व्हाट्सएप|व्हाट्सऐप|ವಾಟ್ಸಾಪ್|ವಾಟ್ಸಪ್|ವಾಟ್ಸ್ಆಪ್", _F)
# something else is what was sent ("I will send you the address")
_OTHER = re.compile(
    r"\b(?:address|location|map|link|price\s*list|prices?|rates?|quote|quotation|estimate|bill|invoice|receipt|details|message|number|payment|parcel|order|courier|report)\b|అడ్రస్|లొకేషన్|లింక్|ధర|రేటు|బిల్|వివరాలు|డిటైల్స్|మెసేజ్|ఆర్డర్|పార్సెల్|రిపోర్ట్"
    r"|एड्रेस|पता|लोकेशन|लिंक|दाम|रेट|बिल|जानकारी|डिटेल्स|मैसेज|ऑर्डर|पार्सल|रिपोर्ट|ಅಡ್ರೆಸ್|ವಿಳಾಸ|ಲೊಕೇಶನ್|ಲಿಂಕ್|ಬೆಲೆ|ರೇಟ್|ಬಿಲ್|ವಿವರ|ಡೀಟೇಲ್ಸ್|ಮೆಸೇಜ್|ಆರ್ಡರ್|ಪಾರ್ಸೆಲ್|ರಿಪೋರ್ಟ್", _F)

_SEND_EN = r"(?:send|share|forward|whatsapp|mail|deliver)"
_SENT_EN = r"(?:sent|shared|forwarded|whatsapped|mailed|delivered|sending|sharing|forwarding)"
_THEM_EN = r"(?:photos?|photographs?|pics?|pictures?|images?|catalogues?|catalogs?|brochures?|samples?|designs?|menu|videos?|them|they|it)"
_ADV_EN = r"(?:(?:just|already|now|also|have|has|been|being|be|to|you|definitely|surely|quickly|right\s+away|go\s+ahead\s+and)\s+){0,4}"
_OURS = tuple(re.compile(rx, _F) for rx in (
    rf"\b{_SENT_EN}\b",
    rf"(?:\b(?:will|shall|can|going\s+to|gonna|let\s+me|about\s+to)|'ll)\s+{_ADV_EN}(?:{_SEND_EN}|put|drop)\b",
    r"\bon\s+(?:the|their|its)\s+way\b",
    rf"\byou(?:(?:'ll|\s+will|\s+should)\s+(?:\w+\s+){{0,2}}(?:get|receive|have)|(?:'ve|\s+have)\s+(?:already\s+)?(?:received|got))\s+(?:(?:the|some|all|these|those|your|our|a|few|more|new|clear|good)\s+){{0,3}}{_THEM_EN}\b",
    rf"\b{_THEM_EN}\b[^.?!,]{{0,30}}(?:\b(?:will|should|going\s+to)|'ll)\s+(?:\w+\s+){{0,2}}(?:come|reach|arrive|be\s+(?:there|with\s+you|on\s+your))\b(?!\s+(?:out|up)\b)",
    r"\b(?:check|see|look\s+at|open)\s+(?:your|the)\s+whats?\s?app\b",
    r"\bi(?:'ve|\s+have)?\s+(?:just\s+)?put\b",
    rf"\b{_THEM_EN}\s+(?:(?:are|is|went|came|have\s+gone|have\s+reached|reached)\s+)(?:(?:already|now|there|in|on|to)\s+){{1,3}}(?:your|the)\s+(?:whats?\s?app|number|phone)\b",
    # Telugu
    rf"పంప[{_TE}]*?(?:ాను|ానండీ|ానండి|ాం|ాము|ామండీ|ామండి|బడ్డాయి|బడింది|ిస్తా|ుతా|ేశా|ించా)(?![{_TE}])",
    rf"(?:పెట్ట|పెడ|పెట్టేశ)[{_TE}]*?(?:ాను|ానండీ|ానండి|ాం|ాము|ామండీ)(?![{_TE}])",
    rf"(?:షేర్|సెండ్|ఫార్వర్డ్|share|send|forward|whatsapp|వాట్సాప్)\s*(?:చేశా|చేసా|చేస్తా|చేస్తున్నా|చేసేశా)(?:ను|నండీ|నండి|ం|ము|మండీ)?(?![{_TE}])",
    rf"(?:వస్తాయి|వస్తుంది|వచ్చేస్తాయి|వచ్చాయి|వచ్చేశాయి|వస్తున్నాయి|చేరతాయి|చేరాయి)(?:\s*(?:అండీ|అండి))?(?![{_TE}])|వెళ్ళాయి|వెళ్లాయి",
    r"\b(?:pamp(?:anu|incanu|inchanu|esanu|istanu|isthanu|istunnanu|isthunnanu|utanu|uthanu|ista|istha)|pettanu|pedatanu|pedutunnanu|vastayi|vasthayi|vachayi|vachchayi)\b",
    # Hindi
    rf"भेज(?:\s*(?:दिए|दिये|दिया|दी|दूँगी|दूंगी|दूँगा|दूंगा|देती|देता|देते|देंगे|रही|रहा|रहे|चुकी|चुके)|े|ा|ी|ूँगी|ूंगी|ूँगा|ूंगा|ती|ते|ेंगे)(?![{_HI}])",
    rf"(?:डाल|शेयर\s*कर|सेंड\s*कर|फॉरवर्ड\s*कर|share\s*कर|send\s*कर|forward\s*कर)\s*(?:दिए|दिये|दिया|दी|दूँगी|दूंगी|दूँगा|दूंगा|देती|देता|देते|देंगे|रही|रहा|रहे|ती|ते|ूँगी|ूंगी)(?![{_HI}])",
    rf"(?:आ|मिल|पहुँच|पहुंच)\s*(?:जाएँगे|जाएंगे|जायेंगे|जाएँगी|जाएंगी|जाएगा|जाएगी|जायेगा|गए|गये|गई|गया|रहे|रही|चुके)(?![{_HI}])|(?<![{_HI}])(?:आएँगे|आएंगे|आएँगी|आएंगी|मिलेंगे|मिलेंगी)(?![{_HI}])",
    r"\b(?:bhej\s*(?:diya|diye|di|dungi|doongi|dunga|deti|dete|rahi|raha|rahe)|bheja|bheje|bhejungi|bhejunga|bhejenge|aa\s*(?:jayenge|jaenge|gaye|rahe)|mil\s*jayenge)\b",
    # Kannada
    rf"(?:ಕಳಿಸ|ಕಳುಹಿಸ|ಕಳಿಹಿಸ|ಕಳ್ಸ|ಹಾಕ)[{_KN}]*?(?:ೀನಿ|ೇನೆ|ೀವಿ|ೇವೆ|ಲಾಗಿದೆ|ಲಾಗಿವೆ|ಲಾಗುತ್ತದೆ|ಿದೆ|ಿದೆವು)(?![{_KN}])",
    rf"(?:ಶೇರ್|ಸೆಂಡ್|ಫಾರ್ವರ್ಡ್|share|send|forward)\s*ಮಾಡ[{_KN}]*?(?:ೀನಿ|ೇನೆ|ೀವಿ|ೇವೆ|ಿದೆ)(?![{_KN}])",
    rf"(?:ಬರುತ್ತೆ|ಬರುತ್ತದೆ|ಬರುತ್ತವೆ|ಬರ್ತವೆ|ಬರ್ತಿದೆ|ಬರ್ತಿವೆ|ಬಂದಿದೆ|ಬಂದಿವೆ|ಬಂತು)(?![{_KN}])",
    r"\b(?:kal(?:i|u)?h?is(?:iddini|iddeeni|iddene|ide|tini|teeni|tene|tiddini)|baruthe|barutte|bandide)\b",
))
# "arrive", "come", "get": only for photos that are named or were just asked for, with WhatsApp or a number beside them, or on the way: "the photos will come out well" is about the work of a studio
_COMES = re.compile(r"\b(?:get|receive|have|come|reach|arrive|there|with\s+you)\b|వస్త|వచ్చ|వెళ్|చేర|vast|vach|आ\s*(?:जा|ग|र|ए)|मिल|पहु|ಬರ|ಬಂ|bar[ut]|bandide|\baa\s|\bmil\s", _F)
_PLACE = re.compile(r"\b(?:number|phone|mobile|you|way)\b|నంబర్|నెంబర్|ఫోన్|మీకు|नंबर|नम्बर|फोन|आपको|आपके|ನಂಬರ್|ಫೋನ್|ನಿಮಗೆ|ನಿಮ್ಮ", _F)
_PUT = re.compile(r"\bput\b|\bdrop\b|పెట్ట|పెడ|\bped|\bpett|डाल|ಹಾಕ", _F)

# whoever sends it, it is the caller ("you can send us a photo", "the photo you sent"), or it is said that it does not go
_CALLER_SENDS = re.compile(
    rf"\bthank(?:s|\s+you)\s+for\b|\b(?:sent|shared|forwarded|send|share|forward)\s+(?:on\s+)?(?:your|the|this)\s+(?:request|wish)\b|\byou(?:\s+(?:can|could|may|have|had|just|already|should|will|must|also|want\s+to))*\s+(?:{_SEND_EN}|sent|shared|forwarded|put)\b|\byou(?:'ve|'ll)\s+(?:sent|shared|send|share)\b|\b(?:{_SEND_EN}|sent|shared)\b[^.?!]{{0,40}}\b(?:to\s+)?(?:us|me)\b"
    r"|మీరు[^.?!]{0,30}(?:పంప|పెట్ట|షేర్|send|share)|आप(?:ने|की\s*भेजी|के\s*भेजे)[^.?!।]{0,30}(?:भेज|डाल|शेयर|send|share)|आप[^.?!।]{0,30}(?:भेज|डाल)\s*(?:सकते|सकती|दीजिए|दें(?![\u0900-\u0963\u0966-\u097f]))|ನೀವು[^.?!]{0,30}(?:ಕಳಿಸ|ಕಳುಹಿಸ|ಹಾಕ)", _F)
_NOT_SENT = re.compile(
    r"\b(?:not|never|unable|cannot|no)\b|n't\b|(?<![\u0900-\u097f])(?:नहीं|नही|ना)(?![\u0900-\u0963\u0966-\u097f])|లేదు|లేను|లేము|లేవు|లేం|రావు|రాలేదు|ಇಲ್ಲ|ಿಲ್ಲ|ಲ್ಲ(?![\u0c80-\u0cff])|ಆಗಲ್ಲ|\bnahi\b|\bledu\b|\billa\b", _F)
# only when something happens first ("if you message us on WhatsApp we will share the photos"): the caller writes first, the shop answers there
_IF_THEY_WRITE = re.compile(r"\b(?:if|when|once|after)\s+you\s+(?:\w+\s+)?(?:message|write|text|whatsapp|ping|send|reply)|message\s*(?:పెడితే|చేస్తే)|మెసేజ్\s*(?:పెడితే|చేస్తే)|(?:message|मैसेज)\s*(?:करेंगे\s*तो|करें\s*तो|करने\s*पर)|(?:message|ಮೆಸೇಜ್)\s*(?:ಮಾಡಿದರೆ|ಮಾಡಿದ್ರೆ|ಕಳಿಸಿದ್ರೆ)", _F)
# how the business works, not this call: "we deliver the edited photos within two weeks"
_IN_TIME = re.compile(r"\b(?:within|in|after)\b[^.?!]{0,25}\b(?:days?|weeks?|months?|shoots?|events?|weddings?|functions?|delivery|payment|booking)\b|రోజుల్లో|రోజులలో|వారాల్లో|వారంలో|(?:दिन|दिनों|हफ्ते|हफ्तों|महीने)\s*(?:में|के)|ದಿನದಲ್ಲಿ|ದಿನಗಳಲ್ಲಿ|ವಾರದಲ್ಲಿ", _F)
# shown somewhere else, which the business may have said itself
_ELSEWHERE = re.compile(r"\b(?:instagram|insta|facebook|website|web\s?site|page|google|youtube|online)\b|వెబ్‌?సైట్|ఇన్‌?స్టా|वेबसाइट|इंस्टा|ವೆಬ್‌?ಸೈಟ್|ಇನ್‌?ಸ್ಟಾ", _F)
_THEY = re.compile(r"\b(?:team|owner|staff|manager|shop|store|someone|somebody|they)\b|టీమ్|ఓనర్|యజమాని|స్టాఫ్|వాళ్ళు|వాళ్లు|గారు|టీం|टीम|ओनर|मालिक|स्टाफ|दुकान|(?<![\u0900-\u097f])(?:वो|वे)(?![\u0900-\u0963\u0966-\u097f])|ಟೀಮ್|ಓನರ್|ಮಾಲೀಕ|ಅವರು|ಶಾಪ್\s*ನವರು", _F)
_THEY_WILL = re.compile(
    rf"(?:\b(?:will|can|shall)|'ll)\s+(?:\w+\s+){{0,3}}(?:{_SEND_EN}|put)\b|(?:పంప|పెడ|పెట్ట|షేర్\s*చేస్|send\s*చేస్|share\s*చేస్)[{_TE}]*?(?:తారు|తుంది|స్తారు)(?:\s*అండీ)?|(?:भेज|डाल|शेयर\s*कर|send\s*कर|share\s*कर)\s*(?:देंगे|देगी|देगा|ेंगे|ेगी|ेगा)|भेजेंगे|भेजेगी|भेजेगा"
    rf"|(?:ಕಳಿಸ|ಕಳುಹಿಸ|ಹಾಕ|ಶೇರ್\s*ಮಾಡ)[{_KN}]*?(?:ತಾರೆ|ತ್ತಾರೆ|ತ್ತದೆ|ುತ್ತೆ)", _F)
_THEY_DID = re.compile(rf"\b(?:sent|shared|forwarded)\b|పంప[{_TE}]*?(?:ారు|ాడు|ింది)(?![{_TE}])|भेज\s*(?:दिए|दिया|दी|े\s|ी\s)|(?:ಕಳಿಸಿ|ಕಳುಹಿಸಿ)(?:ದ್ದಾರೆ|ದರು|ದ್ರು)", _F)
_WE_EN = re.compile(r"\b(?:i|we)\b", re.IGNORECASE)
_OFFER = re.compile(r"\b(?:shall|should|may|can)\s+(?:i|we)\b|\b(?:do|would)\s+you\s+(?:want|like)\b|\bif\s+you\s+(?:want|like|wish)\b", re.IGNORECASE)
# what may stand beside the sending when the photos are not named: "yes, I have already sent them to your WhatsApp". Any other word names another thing ("we will send the saree home")
_SMALL = frozenset(
    "yes yeah ok okay sure i i've i'll i'm we we've we'll we're you you'll your have has had just already now them it those these that this they they're they'll are is was were been be being on the way their its to whats app whatsapp number same phone right away over "
    "a moment ago few minutes few please check see look at open of course will shall can let me also definitely surely again all both everything there here and so then am get receive should do did "
    "అవును అవునండీ అవునండి అండీ అండి సరే సరేనండీ నేను మేము మీకు మీ ఈ ఇప్పుడే ఇప్పటికే ఇప్పుడు అవి అది అన్నీ కి కే లో లోనే నంబర్ నెంబర్ నంబర్‌కి "
    "जी हाँ हां मैंने मैं हमने हम आपको आपके आपका पर अभी वो वे वह सब इस इसी उसी नंबर हैं है हूँ हूं तो ही भी में पहले ठीक "
    "ಹೌದು ರೀ ಸರಿ ನಾನು ನಾವು ನಿಮಗೆ ನಿಮ್ಮ ಈಗ ಈಗಲೇ ಈಗಾಗಲೇ ಅದನ್ನು ಅವನ್ನು ಅದು ಅವು ಗೆ ಈ ಇದೇ ನಂಬರ್ ನಲ್ಲಿ ಎಲ್ಲಾ చూడండి చూసుకోండి ఒకసారి देखिए देख लीजिए लीजिये बार एक ನೋಡಿ ಒಂದ್ಸಲ".split()
)
_TITLE = re.compile(r"sir|madam|सर|मैडम")   # may stand in the reply that is read here; our own lines never hold it


def _nothing_else_named(line: str) -> bool:
    """Is the sentence about sending and nothing but the photos spoken of before?"""
    if re.search(r"\bdeliver", line, re.IGNORECASE):
        return False
    for rx in (_WHATSAPP, *_OURS):
        line = rx.sub(" ", line)
    return all(w in _SMALL or _TITLE.fullmatch(w) for w in re.sub(r"[^\w'\u0900-\u0963\u0c00-\u0c7f\u0c80-\u0cff]+", " ", line.casefold()).split())


def names_photos(text: str) -> bool:
    line = _norm(text)
    return bool(_PHOTO.search(line) or (_SHOWN.search(line) and _WHATSAPP.search(line)))


def claims(sentence: str, *, about: bool = False) -> str | None:
    """"ours" | "theirs" | None for ONE sentence of the assistant."""
    line = _norm(sentence)
    named = names_photos(line)
    if not (named or about) or line.rstrip(" \"')").endswith("?") or _OFFER.search(line) or _IF_THEY_WRITE.search(line) or _CALLER_SENDS.search(line):
        return None
    if not named and _OTHER.search(line) or (_ELSEWHERE.search(line) and not _WHATSAPP.search(line)):
        return None
    if _IN_TIME.search(line) and not _WHATSAPP.search(line) and not about:
        return None
    if _THEY.search(line) and not _WE_EN.search(line):
        if _NOT_SENT.search(line):
            return None
        if _THEY_WILL.search(line):
            return "theirs"
        if _THEY_DID.search(line):
            return "ours"
    if not named and not _nothing_else_named(line):
        return None
    parts = [p for p in re.split(r"\s*(?:[,;:\u2014]|\bbut\b|కానీ|लेकिन|ಆದರೆ)\s*", line) if p]
    on_whatsapp = bool(_WHATSAPP.search(line))
    for part in parts:
        if _NOT_SENT.search(re.sub(r"\bno\s+(?:problem|worries|issue)\b", " ", part, flags=re.IGNORECASE)):
            continue
        for rx in _OURS:
            for found in rx.finditer(part):
                if not on_whatsapp and (_PUT.search(found[0]) or (_COMES.search(found[0]) and not (named and (about or _PLACE.search(line))))):
                    continue
                return "ours"
    return None


# "the photos go to this number", "photos వెళ్తాయి" (26 Dec 2026, a real call: nothing went). Read only in a call that can send photos, and only with WhatsApp or a number in the same sentence: photos also go to a printer or well with an album
_GO = re.compile(
    rf"\b{_THEM_EN}\s+(?:(?:will|are|is|should)\s+)?(?:(?:now|all|also)\s+)?(?:go|goes|going)\s+(?:out\s+)?(?:to|on|straight\s+to)\s+(?:your|the|this|that|same|whats)|వెళ[{_TE}]*?(?:తాయి|తాయ్|తుంది|తున్నాయి|పోతాయి)(?:అండీ|అండి|ండి|ండీ)?(?![{_TE}])|\bvel(?:t|th|lut|lth)h?a?ayi\b"
    rf"|(?<![{_HI}])(?:जाएँगे|जाएंगे|जायेंगे|जाएँगी|जाएंगी|पहुँचेंगे|पहुंचेंगे|(?:जा|पहुँच|पहुंच)\s*रहे)(?![{_HI}])|\bjaa?y?enge\b|(?:ಹೋಗ|ತಲುಪ|ಸಿಗ)[{_KN}]*?(?:ತ್ತೆ|ತ್ತದೆ|ತ್ತವೆ|ತವೆ|ತಿದೆ|ತಿವೆ)(?![{_KN}])", _F)
_TO_THEM = re.compile(r"whats?\s?app|\bnumber\b|\bphone\b|నంబర్|నెంబర్|नंबर|नम्बर|ನಂಬರ್", _F)
_IF = re.compile(r"\b(?:if|once|when|after)\b|(?:చెబితే|చెప్తే|చెప్పాక|ఇస్తే|చేస్తే|పెడితే)|(?<![\u0900-\u097f])(?:अगर|जब)(?![\u0900-\u097f])|(?:ಮಾಡಿದ್ರೆ|ಮಾಡಿದರೆ|ಹೇಳಿದ್ರೆ|ಹೇಳಿದರೆ)", _F)


def question_after(sentence: str) -> str:
    """The question behind the last comma ("I will send the photos, is it for a wedding?"); "" when there is none."""
    head, comma, tail = sentence.strip().rpartition(",")
    return tail.strip() if comma and head.strip() and tail.rstrip(" \"')").endswith("?") else ""


def says_they_go(sentence: str) -> bool:
    """For a call that can send photos: what `claims` does not know. The photos are named and "go" to WhatsApp or a number, or the promise stands before a question in the same sentence."""
    text = one_way(sentence.strip())
    asks = question_after(text)
    if text.rstrip(" \"')").endswith("?") and (not asks or _OFFER.search(text)):
        return False
    line = one_way(_norm(text[: len(text) - len(asks)].rstrip(" ,") if asks else text))
    if not names_photos(line) or any(rx.search(line) for rx in (_OFFER, _IF, _IF_THEY_WRITE, _CALLER_SENDS, _NOT_SENT)):
        return False
    return (_GO.search(line) is not None and _TO_THEM.search(line) is not None) or (asks != "" and claims(line) == "ours")


_SENTENCE = re.compile(r"(?<=[.?!\u0964\n])\s+")


def sentences(text: str) -> list[str]:
    return [s for s in _SENTENCE.split(text.strip()) if s]


def unfinished(piece: str, *, about: bool = False) -> bool:
    """Must these first words of a reply wait for the end of their sentence? They speak of photos or of sending, or they are the "yes" to a question about photos."""
    line = _norm(piece)
    if line.endswith((".", "?", "!", "\u0964")):
        return False
    return about or names_photos(line) or bool(re.search(rf"\b(?:{_SEND_EN}|{_SENT_EN})\b", line, _F) and _WE_EN.search(line))


# ---- the caller asks whether they were sent ---------------------------------------------------------------------------------------------------------------------
_ASKS_SENT = re.compile(
    rf"\b(?:have|has|did|was|were|are|is)\s+(?:you|it|they|the|those|these|that|my|your|u|any|all)\b[^.?!]{{0,30}}\b(?:{_SENT_EN}|send|share|forward|come|came|arrived?|reach(?:ed)?)\b|^\W*(?:already\s+)?sent(?:\s+(?:it|them))?\W*$|\byou\s+sent\b[^.?!]{{0,20}}\?|\bwhere\s+(?:is|are)\s+(?:the|my|those)\b"
    rf"|\b(?:have\s*n't|has\s*n't|did\s*n't|did\s+not|have\s+not|has\s+not|not\s+yet|not|never)\s+(?:\w+\s+){{0,2}}(?:got|get|gotten|received?|come|came|arrived?|reached|sent)\b|\bnothing\s+(?:has\s+)?(?:came|come|arrived|received)\b"
    rf"|(?:పంప|పెట్ట)[{_TE}]*?(?:ారా|ారాండీ|ావా)(?![{_TE}])|(?:షేర్|సెండ్|send|share)\s*చేశారా|(?:వచ్చాయా|వచ్చిందా|వెళ్ళాయా|వెళ్లాయా|రాలేదు|రాలా(?![{_TE}])|రాలేవు)"
    rf"|(?:भेज\s*(?:दिए|दिये|दिया|दी)|भेजे|भेजा|भेजी|शेयर\s*(?:किया|किए|की))(?:\s*(?:हैं|है|था|थे))?\s*(?:क्या|ना|न)?\s*(?:\?|$)|क्या[^.?!।]{{0,25}}(?:भेज|शेयर)|(?:आया|आए|आये|आई|मिला|मिले|मिली|आ\s*गए|आ\s*गया|आ\s*गई)\s*(?:हैं|है)?\s*(?:क्या|नहीं)|(?:नहीं|नही)\s*(?:आया|आए|आये|आई|मिला|मिले|मिली|भेजा|भेजे|भेजी)"
    rf"|(?:ಕಳಿಸಿ|ಕಳುಹಿಸಿ|ಹಾಕಿ)(?:ದ್ರಾ|ದಿರಾ|ದ್ದೀರಾ|ದೀರಾ|ಆಯ್ತಾ)|(?:ಸೆಂಡ್|ಶೇರ್|send|share)\s*ಮಾಡಿ(?:ದ್ರಾ|ದ್ದೀರಾ)|ಬಂತಾ|ಬಂದಿದೆಯಾ|ಬಂದಿವೆಯಾ|ಬಂದಿಲ್ಲ|ಬರಲಿಲ್ಲ|ಬಂದೇ\s*ಇಲ್ಲ"
    r"|\b(?:pamp(?:ara|aara|incara|inchara|incharaa|esara)|vachaya|vachchaya|vachinda|raledu|ralevu|bhej\s*(?:diya|diye|di)|bheja\s*kya|bheje\s*kya|(?:aaya|aaye|mila|mile)\s*(?:kya|nahi)|nahi\s*(?:aaya|aaye|mila|mile)|kalisidra|kalsidra|kalisiddira|banta|bantha|bandilla|baralilla)\b", _F)
_THEY_SENT_US = re.compile(
    rf"\b(?:i|we)(?:'ve|\s+have|\s+had)?\s+(?:already\s+|just\s+)?(?:{_SENT_EN})\b|\bdid\s+you\s+(?:get|receive|see)\b|\bhave\s+you\s+(?:got|received|seen)\b|నేను[^.?!]{{0,30}}(?:పంప|పెట్ట)|मैंने[^.?!।]{{0,30}}(?:भेज|शेयर)|हमने[^.?!।]{{0,30}}भेज|\bmaine\b|\bnenu\b|ನಾನು[^.?!]{{0,30}}(?:ಕಳಿಸ|ಕಳುಹಿಸ)|\bnaanu\b", _F)


def asks_if_sent(text: str, *, about: bool = False) -> bool:
    """Does the caller ask whether the photos were sent, or say that they did not come?"""
    for part in sentences(_norm(text)):
        named = names_photos(part)
        if (named or about) and not _THEY_SENT_US.search(part) and (named or not _OTHER.search(part)) and _ASKS_SENT.search(part):
            return True
    return False
