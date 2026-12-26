"""The words the speech recogniser of a call is told before the caller speaks (STT_WORD_HINTS, off by default): Sarvam's `prompt` on
saaras:v3-realtime. saaras:v4 is sent none on a call (measured 26 Dec 2026); its `keyterms` limits are kept, because `prompt` has none documented (docs.sarvam.ai, "Keyterm prompting", read 26 Dec 2026: at most 50 terms of
64 characters, a JSON list, "they do not guarantee that a term will appear"). For any kind of business: the words in the names of what it offers (kinds, colours, materials) one by one, its own name, the assistant's and the town,
the days and the hours, and a few words that stand around them. Real calls of 26 Dec 2026: "green sarees" was written "beans" and "pingo", "Monday eleven" "Monday level".

In the call's own letters first, because that is what the recogniser writes ("transcribe": English words too), then in Latin letters. A word that is not in WORDS stays as the business wrote it: nothing is transliterated by guess.
Read are only list, category and item names, fabrics and colours of the approved fact pack: no price, note, answer, order, sold item or street, and no name with a phone number, an e-mail address, a person's title or a word
of respect in it ("Dr Rao", "Ramesh garu"). A person's name WITHOUT one ("Stitching for Ramesh") cannot be told from the name of a product: if the owner wrote it into an item's name, it is sent.
Pure. The words are never logged."""

# ruff: noqa: E501
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Iterator
from itertools import zip_longest
from typing import Any
from urllib.parse import quote

from app.telephony.fact_pack import catalogue_words, list_name

MOST = 50            # Sarvam's limit
LONGEST = 64         # Sarvam's limit, characters
ROOM = 4000          # bytes of all words as they stand in the address of the connection (a Telugu letter takes nine): an address has no documented limit there, and many servers stop at 8,000
OFFERED, COLOURS, TIMES, AROUND = 22, 8, 12, 3   # how many of each at least, when there are so many (the names of the business come on top); what is left over goes to the rest
_SCRIPTS = ("te", "hi", "kn")

# the everyday English words of shops and services, as Telugu, Hindi and Kannada callers' words are written. Two in one cell ("/"): the English word in their letters, then their own word (both are said). DRAFTS for a native reader:
# they only help the recogniser, nothing here is ever spoken or shown.
_COLOUR_ROWS = """
green|గ్రీన్/ఆకుపచ్చ|ग्रीन/हरा|ಗ್ರೀನ್/ಹಸಿರು
red|రెడ్/ఎరుపు|रेड/लाल|ರೆಡ್/ಕೆಂಪು
blue|బ్లూ/నీలం|ब्लू/नीला|ಬ್ಲೂ/ನೀಲಿ
yellow|ఎల్లో/పసుపు|येलो/पीला|ಯೆಲ್ಲೋ/ಹಳದಿ
black|బ్లాక్/నలుపు|ब्लैक/काला|ಬ್ಲ್ಯಾಕ್/ಕಪ್ಪು
white|వైట్/తెలుపు|व्हाइट/सफेद|ವೈಟ್/ಬಿಳಿ
pink|పింక్/గులాబీ|पिंक/गुलाबी|ಪಿಂಕ್/ಗುಲಾಬಿ
maroon|మెరూన్|मैरून|ಮರೂನ್
orange|ఆరెంజ్|ऑरेंज/नारंगी|ಆರೆಂಜ್
purple|పర్పుల్|पर्पल/बैंगनी|ಪರ್ಪಲ್
gold|గోల్డ్/బంగారం|गोल्ड/सोना|ಗೋಲ್ಡ್/ಚಿನ್ನ
silver|సిల్వర్/వెండి|सिल्वर/चांदी|ಸಿಲ್ವರ್/ಬೆಳ್ಳಿ
cream|క్రీమ్|क्रीम|ಕ್ರೀಮ್
grey|గ్రే|ग्रे|ಗ್ರೇ
brown|బ్రౌన్|ब्राउन/भूरा|ಬ್ರೌನ್
navy|నేవీ|नेवी|ನೇವಿ
"""
# things that are asked for by colour: a business with one of these gets the colours, also when its own list names none
_COLOURED_ROWS = """
saree|సారీస్/చీరలు|साड़ी/साड़ियां|ಸಾರೀಸ್/ಸೀರೆ
dupatta|దుపట్టా|दुपट्टा|ದುಪಟ್ಟಾ
lehenga|లెహంగా|लहंगा|ಲೆಹೆಂಗಾ
kurti|కుర్తీ|कुर्ती|ಕುರ್ತಿ
kurta|కుర్తా|कुर्ता|ಕುರ್ತಾ
blouse|బ్లౌజ్|ब्लाउज|ಬ್ಲೌಸ್
dress|డ్రెస్|ड्रेस|ಡ್ರೆಸ್
gown|గౌన్|गाउन|ಗೌನ್
frock|ఫ్రాక్|फ्रॉक|ಫ್ರಾಕ್
shirt|షర్ట్|शर्ट|ಶರ್ಟ್
pant|ప్యాంట్|पैंट|ಪ್ಯಾಂಟ್
jean|జీన్స్|जींस|ಜೀನ್ಸ್
suit|సూట్|सूट|ಸೂಟ್
uniform|యూనిఫామ్|यूनिफॉर्म|ಯೂನಿಫಾರ್ಮ್
silk|సిల్క్/పట్టు|सिल्क/रेशम|ಸಿಲ್ಕ್/ರೇಷ್ಮೆ
cotton|కాటన్|कॉटन|ಕಾಟನ್
pattu|పట్టు|पट्टू|ಪಟ್ಟು
kanchi|కంచి|कांची|ಕಂಚಿ
banarasi|బెనారసీ|बनारसी|ಬನಾರಸಿ
georgette|జార్జెట్|जॉर्जेट|ಜಾರ್ಜೆಟ್
chiffon|షిఫాన్|शिफॉन|ಶಿಫಾನ್
linen|లినెన్|लिनन|ಲಿನನ್
bangle|బ్యాంగిల్స్/గాజులు|चूड़ियां|ಬ್ಯಾಂಗಲ್ಸ್/ಬಳೆ
shoe|షూస్|शूज/जूते|ಶೂಸ್
sandal|శాండల్స్|सैंडल|ಸ್ಯಾಂಡಲ್ಸ್
bag|బ్యాగ్|बैग|ಬ್ಯಾಗ್
curtain|కర్టెన్స్|कर्टन/पर्दे|ಕರ್ಟನ್ಸ್
sofa|సోఫా|सोफा|ಸೋಫಾ
paint|పెయింట్|पेंट|ಪೇಂಟ್
tile|టైల్స్|टाइल्स|ಟೈಲ್ಸ್
paver|పేవర్|पेवर|ಪೇವರ್
helmet|హెల్మెట్|हेलमेट|ಹೆಲ್ಮೆಟ್
"""
_OTHER_ROWS = """
car|కారు|कार|ಕಾರು
bike|బైక్|बाइक|ಬೈಕ್
scooter|స్కూటర్|स्कूटर|ಸ್ಕೂಟರ್
cycle|సైకిల్|साइकिल|ಸೈಕಲ್
necklace|నెక్లెస్|नेकलेस|ನೆಕ್ಲೇಸ್
ring|రింగ్/ఉంగరం|रिंग/अंगूठी|ರಿಂಗ್/ಉಂಗುರ
chain|చైన్|चेन|ಚೈನ್
earring|ఇయర్ రింగ్స్|ईयररिंग्स|ಇಯರಿಂಗ್ಸ್
diamond|డైమండ్|डायमंड|ಡೈಮಂಡ್
bridal|బ్రైడల్|ब्राइडल|ಬ್ರೈಡಲ್
wedding|వెడ్డింగ్|वेडिंग|ವೆಡ್ಡಿಂಗ್
steel|స్టీల్|स्टील|ಸ್ಟೀಲ್
wood|వుడ్|वुड|ವುಡ್
glass|గ్లాస్|ग्लास|ಗ್ಲಾಸ್
leather|లెదర్|लेदर|ಲೆದರ್
marble|మార్బుల్|मार्बल|ಮಾರ್ಬಲ್
granite|గ్రానైట్|ग्रेनाइट|ಗ್ರಾನೈಟ್
cement|సిమెంట్|सीमेंट|ಸಿಮೆಂಟ್
brick|బ్రిక్స్|ब्रिक्स/ईंट|ಬ್ರಿಕ್ಸ್
block|బ్లాక్స్|ब्लॉक्स|ಬ್ಲಾಕ್ಸ್
pipe|పైప్స్|पाइप|ಪೈಪ್ಸ್
flat|ఫ్లాట్స్|फ्लैट|ಫ್ಲ್ಯಾಟ್ಸ್
plot|ప్లాట్స్|प्लॉट|ಪ್ಲಾಟ್ಸ್
villa|విల్లా|विला|ವಿಲ್ಲಾ
apartment|అపార్ట్‌మెంట్|अपार्टमेंट|ಅಪಾರ್ಟ್‌ಮೆಂಟ್
bedroom|బెడ్‌రూమ్|बेडरूम|ಬೆಡ್‌ರೂಮ್
site|సైట్|साइट|ಸೈಟ್
room|రూమ్|रूम|ರೂಮ್
consultation|కన్సల్టేషన్|कंसल्टेशन|ಕನ್ಸಲ್ಟೇಷನ್
scan|స్కాన్|स्कैन|ಸ್ಕ್ಯಾನ್
x-ray|ఎక్స్‌రే|एक्स-रे|ಎಕ್ಸ್-ರೇ
test|టెస్ట్|टेस्ट|ಟೆಸ್ಟ್
dental|డెంటల్|डेंटल|ಡೆಂಟಲ್
tooth|టూత్/పళ్ళు|टूथ/दांत|ಟೂತ್/ಹಲ್ಲು
teeth|టీత్/పళ్ళు|टीथ/दांत|ಟೀತ್/ಹಲ್ಲು
cleaning|క్లీనింగ్|क्लीनिंग|ಕ್ಲೀನಿಂಗ್
whitening|వైటెనింగ్|व्हाइटनिंग|ವೈಟೆನಿಂಗ್
filling|ఫిల్లింగ్|फिलिंग|ಫಿಲ್ಲಿಂಗ್
root|రూట్|रूट|ರೂಟ್
canal|కెనాల్|कैनाल|ಕೆನಾಲ್
brace|బ్రేసెస్|ब्रेसेस|ಬ್ರೇಸಸ್
treatment|ట్రీట్‌మెంట్|ट्रीटमेंट|ಟ್ರೀಟ್‌ಮೆಂಟ್
physiotherapy|ఫిజియోథెరపీ|फिजियोथेरेपी|ಫಿಸಿಯೋಥೆರಪಿ
hair|హెయిర్|हेयर|ಹೇರ್
haircut|హెయిర్ కట్|हेयरकट|ಹೇರ್ ಕಟ್
facial|ఫేషియల్|फेशियल|ಫೇಶಿಯಲ್
makeup|మేకప్|मेकअप|ಮೇಕಪ್
spa|స్పా|स्पा|ಸ್ಪಾ
course|కోర్స్|कोर्स|ಕೋರ್ಸ್
class|క్లాస్|क्लास|ಕ್ಲಾಸ್
tuition|ట్యూషన్|ट्यूशन|ಟ್ಯೂಷನ್
coaching|కోచింగ్|कोचिंग|ಕೋಚಿಂಗ್
admission|అడ్మిషన్|एडमिशन|ಅಡ್ಮಿಷನ್
batch|బ్యాచ్|बैच|ಬ್ಯಾಚ್
english|ఇంగ్లీష్|इंग्लिश|ಇಂಗ್ಲಿಷ್
math|మ్యాథ్స్|मैथ्स|ಮ್ಯಾಥ್ಸ್
science|సైన్స్|साइंस|ಸೈನ್ಸ್
computer|కంప్యూటర్|कंप्यूटर|ಕಂಪ್ಯೂಟರ್
biryani|బిర్యానీ|बिरयानी|ಬಿರಿಯಾನಿ
chicken|చికెన్|चिकन|ಚಿಕನ್
mutton|మటన్|मटन|ಮಟನ್
paneer|పన్నీర్|पनीर|ಪನೀರ್
veg|వెజ్|वेज|ವೆಜ್
meal|మీల్స్|मील्स|ಮೀಲ್ಸ್
cake|కేక్|केक|ಕೇಕ್
chocolate|చాక్లెట్|चॉकलेट|ಚಾಕೊಲೇಟ್
sweet|స్వీట్స్|स्वीट्स/मिठाई|ಸ್ವೀಟ್ಸ್
service|సర్వీస్|सर्विस|ಸರ್ವಿಸ್
repair|రిపేర్|रिपेयर|ರಿಪೇರಿ
oil|ఆయిల్|ऑयल|ಆಯಿಲ್
tyre|టైర్|टायर|ಟೈರ್
battery|బ్యాటరీ|बैटरी|ಬ್ಯಾಟರಿ
mobile|మొబైల్|मोबाइल|ಮೊಬೈಲ್
laptop|ల్యాప్‌టాప్|लैपटॉप|ಲ್ಯಾಪ್‌ಟಾಪ್
gym|జిమ్|जिम|ಜಿಮ್
yoga|యోగా|योगा|ಯೋಗ
membership|మెంబర్‌షిప్|मेंबरशिप|ಮೆಂಬರ್‌ಶಿಪ್
insurance|ఇన్సూరెన్స్|इंश्योरेंस|ಇನ್ಶೂರೆನ್ಸ್
loan|లోన్|लोन|ಲೋನ್
photo|ఫోటో|फोटो|ಫೋಟೋ
"""
_DAY_ROWS = """
monday|మండే/సోమవారం|मंडे/सोमवार|ಮಂಡೇ/ಸೋಮವಾರ
tuesday|ట్యూస్‌డే/మంగళవారం|ट्यूसडे/मंगलवार|ಟ್ಯೂಸ್‌ಡೇ/ಮಂಗಳವಾರ
wednesday|వెడ్నెస్‌డే/బుధవారం|वेडनेसडे/बुधवार|ವೆಡ್ನೆಸ್‌ಡೇ/ಬುಧವಾರ
thursday|థర్స్‌డే/గురువారం|थर्सडे/गुरुवार|ಥರ್ಸ್‌ಡೇ/ಗುರುವಾರ
friday|ఫ్రైడే/శుక్రవారం|फ्राइडे/शुक्रवार|ಫ್ರೈಡೇ/ಶುಕ್ರವಾರ
saturday|సాటర్‌డే/శనివారం|सैटरडे/शनिवार|ಸ್ಯಾಟರ್‌ಡೇ/ಶನಿವಾರ
sunday|సండే/ఆదివారం|संडे/रविवार|ಸಂಡೇ/ಭಾನುವಾರ
"""
# the hours of a working day, the ones that were or are most easily misheard first. One and two are left out: as short as they are, they would be "heard" in other words
_HOUR_ROWS = """
eleven|ఎలెవెన్/పదకొండు|इलेवन/ग्यारह|ಇಲೆವೆನ್/ಹನ್ನೊಂದು
ten|టెన్/పది|टेन/दस|ಟೆನ್/ಹತ್ತು
twelve|ట్వెల్వ్/పన్నెండు|ट्वेल्व/बारह|ಟ್ವೆಲ್ವ್/ಹನ್ನೆರಡು
five|ఫైవ్/ఐదు|फाइव/पांच|ಫೈವ್/ಐದು
seven|సెవెన్/ఏడు|सेवन/सात|ಸೆವೆನ್/ಏಳು
four|ఫోర్/నాలుగు|फोर/चार|ಫೋರ್/ನಾಲ್ಕು
six|సిక్స్/ఆరు|सिक्स/छह|ಸಿಕ್ಸ್/ಆರು
nine|నైన్/తొమ్మిది|नाइन/नौ|ನೈನ್/ಒಂಬತ್ತು
eight|ఎయిట్/ఎనిమిది|एट/आठ|ಎಯ್ಟ್/ಎಂಟು
three|త్రీ/మూడు|थ्री/तीन|ತ್ರೀ/ಮೂರು
"""
# what goods are bought for (a call of 26 Dec 2026: "marriage" was written "map"); only where things are sold that are worn or given
_OCCASION_ROWS = """
marriage|మ్యారేజ్/పెళ్లి|मैरिज/शादी|ಮ್ಯಾರೇಜ್/ಮದುವೆ
function|ఫంక్షన్|फंक्शन|ಫಂಕ್ಷನ್
gift|గిఫ్ట్|गिफ्ट|ಗಿಫ್ಟ್
festival|ఫెస్టివల్/పండుగ|फेस्टिवल/त्योहार|ಫೆಸ್ಟಿವಲ್/ಹಬ್ಬ
"""
_EVERYWHERE_ROWS = """
appointment|అపాయింట్‌మెంట్|अपॉइंटमेंट|ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್
price|ప్రైస్/ధర|प्राइस/कीमत|ಪ್ರೈಸ್/ಬೆಲೆ
available|అవైలబుల్|अवेलेबल|ಅವೈಲಬಲ್
address|అడ్రస్|एड्रेस|ಅಡ್ರೆಸ್
"""
# only where things are sold by colour and size
_AROUND_ROWS = """
colour|కలర్/రంగు|कलर/रंग|ಕಲರ್/ಬಣ್ಣ
price|ప్రైస్/ధర|प्राइस/कीमत|ಪ್ರೈಸ್/ಬೆಲೆ
available|అవైలబుల్|अवेलेबल|ಅವೈಲಬಲ್
model|మోడల్|मॉडल|ಮಾಡೆಲ್
size|సైజ్|साइज|ಸೈಜ್
design|డిజైన్|डिजाइन|ಡಿಸೈನ್
delivery|డెలివరీ|डिलीवरी|ಡೆಲಿವರಿ
"""


def _table(rows: str) -> dict[str, tuple[tuple[str, ...], ...]]:
    out: dict[str, tuple[tuple[str, ...], ...]] = {}
    for row in rows.strip().splitlines():
        latin, *cells = row.split("|")
        out[latin] = tuple(tuple(cell.split("/")) for cell in cells)
    return out


_COLOUR, _COLOURED, _DAYS, _HOURS, _OCCASIONS, _EVERYWHERE, _AROUND = (_table(rows) for rows in (_COLOUR_ROWS, _COLOURED_ROWS, _DAY_ROWS, _HOUR_ROWS, _OCCASION_ROWS, _EVERYWHERE_ROWS, _AROUND_ROWS))
WORDS = {**_COLOUR, **_COLOURED, **_table(_OTHER_ROWS), **_DAYS, **_HOURS, **_OCCASIONS, **_EVERYWHERE, **_AROUND}
_KNOWN = {form.casefold(): latin for latin, cells in WORDS.items() for cell in cells for form in cell}   # చీరలు -> saree
_SAME = {"sari": "saree", "color": "colour", "gray": "grey", "golden": "gold", "colours": "colour", "sarees": "saree", "maths": "math", "tire": "tyre", "jeans": "jean", "kanjivaram": "kanchi"}
_NOT_WORDS = frozenset("a all an and any at best both by each etc for from in is item items kg list lists more new no of off old on or other others our per piece pieces pcs product products rs set sets sq ft sft gst the to type types with without your yes "
                       "అన్ని మరియు और के का की सभी ಎಲ್ಲಾ ಮತ್ತು".split())
# a cloth alone may be anything ("silk facial"); two of them, or one thing made of it, is a shop that sells by colour
_CLOTHS = frozenset({"silk", "cotton", "pattu", "kanchi", "banarasi", "georgette", "chiffon", "linen"})
_BUILT = frozenset({"paint", "tile", "paver", "helmet"})   # sold by colour, but not for an occasion
_GIVEN = frozenset({"necklace", "ring", "chain", "earring", "diamond", "bridal", "cake", "sweet", "chocolate"})   # the other way round
_REST = re.compile(r"\s*[(\[;:|].*$", re.DOTALL)   # "Kanchi silk (red)" -> "Kanchi silk"
# ---- names of people ("Dr Rao visit", "Ramesh garu blouse") against products that only look like one ("Dr Fixit", "Anna Nagar flat", "బంగారు గాజులు")
_BEFORE = frozenset("dr mr mrs miss shri smt prof doctor డా డాక్టర్ శ్రీమతి डॉ डॉक्टर श्रीमती ಡಾ ಡಾಕ್ಟರ್ ಶ್ರೀಮತಿ".split())   # a name follows
_AFTER = frozenset("garu gaaru gari sir madam mam maam ji anna akka amma ayya bhai bhaiya bhaiyya didi uncle aunty auntie saheb sahib sahab avaru avare గారు గారి సార్ మేడం మేడమ్ అన్న అక్క అమ్మ జీ सर मैडम जी भाई भैया दीदी साहब अंकल आंटी "
                   "ಸರ್ ಮೇಡಂ ಮೇಡಮ್ ಅಣ್ಣ ಅಕ್ಕ ಅಮ್ಮ ಅವರು ಅವರ ರವರು".split())   # a name stands before it
_PLACE = frozenset("nagar salai colony road canteen university dooj duj".split())   # "2BHK near Anna Nagar"
_NO_NAME = frozenset("fixit martens pepper ortho morepen india universe world visit fee fees coat kit appointment special best fresh homemade home near happy".split())
_GLUED = re.compile(r"(?!banga+ru$)[a-z]{3,}ga+ru|[a-z]{4,}(?:sir|madam)")   # "Rameshgaru", "Sureshsir"
_DATES = re.compile(r"\b(?:19|20)\d\d\s*[-–/]\s*(?:(?:19|20)\d\d|\d\d)\b|\b\d{1,2}[-./]\d{1,2}[-./](?:19|20)\d\d\b")
_NUMBERS = re.compile(r"@|https?:|www\.|\d(?:[\s.-]*\d){7}")   # a phone number (eight digits or more) or an address: also never in the name of the business itself


def known(word: str) -> str:
    """The one name of a word in WORDS, whatever letters and number it is written in ("sarees", "Saree", "చీరలు" -> "saree"); any other word is itself, in small letters."""
    small = word.casefold()
    small = _KNOWN.get(small, _SAME.get(small, small))
    if small in WORDS:
        return small
    for end, instead in (("ies", "y"), ("es", ""), ("s", "")):
        if small.isascii() and small.endswith(end) and (one := small[: -len(end)] + instead) in WORDS:
            return one
    return small


def _like_a_name(word: str) -> bool:
    small = word.casefold()
    return len(word) > 1 and word[0].isalpha() and not re.search(r"\d", word) and known(word) not in WORDS and small not in _NOT_WORDS and small not in _NO_NAME


def _has_number(name: str) -> bool:
    return bool(_NUMBERS.search(_DATES.sub(" ", name)))


def _personal(name: str) -> bool:
    """A phone number, an address, or a person's title or word of respect WITH a word beside it that can be a name."""
    if _has_number(name):
        return True
    text = re.sub("[\u200c\u200d](?=గారు|గారి)", " ", re.sub(r"(?i)\bma['’]am\b", "madam", name))
    said = [w for w in re.split(r"[\s,;:()\[\]\-–/|.&+*_\"'’]+", text) if w]
    for at, word in enumerate(said):
        small = word.casefold()
        before, after = said[at - 1] if at else "", next((w for w in said[at + 1 :] if len(w) > 1), "")
        # ("MS pipe" is mild steel, "Ms Padma" a person; "Sri Rama" is a god or a shop, "Sri. Rama" a person)
        if (small in _BEFORE or word == "Ms" or (small in ("ms", "sri") and re.search(rf"\b{word}\.\s", text))) and _like_a_name(after):
            return True
        if small in _AFTER and _like_a_name(before) and after.casefold() not in _PLACE:
            return True
        if _GLUED.fullmatch(small):
            return True
    return False


def _by_colour(raw: dict[str, Any], count: Iterable[str]) -> bool:
    """Does the business sell things that are asked for by colour, size or design? Its catalogue says so, or what it offers does; a colour in a name alone does not ("Black forest cake")."""
    kinds = {k for k in count if k in _COLOURED}
    return any(any(catalogue_words(r)) for r in _rows(raw, "catalogue")) or bool(kinds - _CLOTHS) or len(kinds) > 1


def _rows(raw: dict[str, Any], key: str) -> list[dict[str, Any]]:
    rows = raw.get(key)
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def _names(raw: dict[str, Any]) -> Iterator[Any]:
    """The names the business gave what it offers: the kinds first, then every list in turns, so that a long one leaves room for the others."""
    lists = _rows(raw, "list_names")
    yield from (r.get("list") for r in lists)
    yield from (r.get("category") for r in _rows(raw, "items"))
    for fabric, colours in (catalogue_words(r) for r in _rows(raw, "catalogue")):
        yield from (fabric, *colours)
    sources = [[r.get("name") for r in _rows(raw, key)] for key in ("catalogue", "prices", "price_ranges", "items")]
    sources += [names for r in lists if isinstance(names := r.get("names"), list)]
    for turn in zip_longest(*sources):
        yield from turn


def _split(name: str) -> list[str]:
    """The words of a name that a recogniser can be told: no numbers ("3BHK" -> "BHK"), no little words."""
    found = (re.sub(r"\d+", "", part) for part in re.split(r"[\s,;:/&+().\[\]|\"'’*_]+", name))
    return [w for w in found if 2 < len(w) <= LONGEST and w.casefold() not in _NOT_WORDS]


def _forms(word: str, at: int | None) -> tuple[list[str], str | None]:
    """(how the call's letters write it, best first; the Latin form where it is another one)."""
    cells = WORDS.get(known(word))
    if cells is None or at is None:
        return [word.capitalize() if word in _DAYS else word], None
    return list(cells[at]), known(word) if not word.isascii() else word


def _town(raw: dict[str, Any]) -> str:
    place = raw.get("place")
    return str(place.get("town") or "") if isinstance(place, dict) else ""


def words(raw: Any, language: str, *, business: str = "", assistant: str = "") -> tuple[str, ...]:
    """At most MOST words for a call in `language`, the most useful first. A language without a column in WORDS (Tamil, English ...) gets the business's own words as written and the English ones."""
    raw = raw if isinstance(raw, dict) else {}
    at = _SCRIPTS.index(language) if language in _SCRIPTS else None
    count: Counter[str] = Counter()
    written: dict[str, str] = {}
    phrases: list[str] = []
    for found in _names(raw):
        if not isinstance(found, str) or _personal(found):
            continue
        name = _REST.sub("", list_name(found)).strip(" ,")
        parts = _split(name)
        for part in parts:
            written.setdefault(known(part), part)
            count[known(part)] += 1
        if 1 < len(name.split()) <= 3 and not re.search(r"\d", name):
            phrases.append(name)
    offered = [written[key] for key, _ in count.most_common()]   # (equal counts: in the order of _names)
    by_colour = _by_colour(raw, count)
    colours = [c for c in _COLOUR if c not in count] if by_colour else []
    around = [*_AROUND, *(k for k in _EVERYWHERE if k not in _AROUND)] if by_colour else [*_EVERYWHERE]
    given = any(k in _GIVEN for k in count) or (by_colour and not (any(k in _BUILT for k in count) and all(k in _BUILT for k in count if k in _COLOURED)))
    own = [" ".join(w.split()) for w in (business, assistant, _town(raw)) if w and not _has_number(w)]

    def first(names: Iterable[str]) -> list[str]:
        return [_forms(w, at)[0][0] for w in names]

    def second(names: Iterable[str]) -> list[str]:
        return [form for w in names for form in _forms(w, at)[0][1:]]

    def latin(names: Iterable[str]) -> list[str]:
        return [other for w in names if (other := _forms(w, at)[1])]

    hours = first(_HOURS)
    # "marriage" in the caller's own word too, then the Latin letters
    occasions = [*first(_OCCASIONS), *second(["marriage"])] if given else []
    latin_first, latin_later = (["marriage", "wedding"], ["function", "gift", "festival"]) if given else ([], [])
    most = OFFERED - len(occasions)   # (what is left out here comes again in the rest: "colour" and the first item's other name must not fall out of a large shop's list)
    # ("colour" before the colours: a caller's "maroon colour sarees" was written "maroon black sarees", 26 Dec 2026)
    lead = [*first(offered)[:most], *occasions, *first(["colour"] if by_colour else []), *first(colours)[:COLOURS], *own, *[*first(_DAYS), *hours][:TIMES], *first(around)[:AROUND]]
    # what they are also called; then the same in Latin letters; then whatever is left of each
    rest = [*second(offered[:1]), *latin_first, *second(offered[1:OFFERED]), *second([*_DAYS][:1]), *second([*_HOURS][:3]), *latin_later, *latin(offered[:8]), *first(offered)[most:], *hours, *phrases, *second(colours[:4]), *first(around), *first(colours)]
    out: dict[str, str] = {}
    room = ROOM
    for word in (*lead, *rest):
        size = len(quote(word)) + 9   # the quotes and the comma around it
        if not 2 < len(word) <= LONGEST or word.casefold() in out or size > room:
            continue
        out[word.casefold()] = word
        room -= size
        if len(out) == MOST:
            break
    return tuple(out.values())
