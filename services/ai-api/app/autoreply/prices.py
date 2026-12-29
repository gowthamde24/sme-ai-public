# ruff: noqa: E501
"""Prices in the automatic WhatsApp reply (owner, 28 Dec 2026): when the customer ASKS what something costs, the reply gives the shop's OWN saved prices and ranges. Pure: no I/O, nothing is logged.

  * the only source is public.scheduler_price_reply_facts (migrations 20261231998864, 20261231998869): the price list, the items and what the shop sells. A name with one row that may not be told is not told at all.
  * GST (998869): a price is told only when its GST is answered. 'included' and 'none': the amount as it stands; 'extra': "Rs 120 per kg + 5% GST" (a range: behind both amounts); anything else is held, and
    the hold's reason (`HOLDS`, the database's word) goes with the held reply, so the app shows the right button ('gst_not_said': the shop's one GST question).
  * two readers must agree that this is a price question and nothing else: `asked` (code: no discount, sum, GST, bid, payment, return, complaint, dealer ...) and the model (`Pick`).
  * the model only POINTS at what the customer means (ids of the list it was given). Every word of the reply comes from price_texts.py, every name and amount from the shop: `Prices.reply`.
  * `Prices.right` reads the finished text once more; the database does it again (scheduler_price_reply_submit).
Whatever is not sure goes the ordinary way: a reply without a price, held for the owner."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from app.agents.register.address import clean
from app.assistant.language import detect_language, detect_owner_language
from app.autoreply import price_texts as texts
from app.autoreply.customer_words import TITLES
from app.outgoing.goal import normalise
from app.stock_words import cut
from app.telephony.fact_pack import PERIODS, UNITS, rupees_in

MAX_SHOWN = 30     # at most this many names reach the model, those that share words with the conversation first
MAX_PICKS = 5      # lines in one reply
MAX_ASKED = 200    # a longer message says more than "what does it cost"
MAX_AMOUNTS = 6    # the database's own limit for one reply
_IN = "\u0900-\u0d7f"   # the letters and signs of the Indian scripts (\b does not know them)
_W0, _W1 = rf"(?<![\w{_IN}])", rf"(?![\w{_IN}])"


def _rx(pattern: str) -> re.Pattern[str]:
    return re.compile(unicodedata.normalize("NFC", pattern).replace("\u093c", ""), re.IGNORECASE)


def _plain(text: str) -> str:
    return unicodedata.normalize("NFC", normalise(text)).replace("\u093c", "")


# ---------------------------------------------------------------- does the customer ask for a price, and only for that?
# a word for "price" (its endings too), and the "how much" words, which can also ask for a time, a distance or a number of things: they count only before what a price question goes on with
_NOUN = _rx(
    rf"{_W0}(?:prices?|pricing|rates?|costs?|mrp|fees?|charges?|rents?|rental|kiraya|kiraaya|bhada|baadige|dharalu|dhara|dharlu|ratelu|rateu|khareedu|keemat|kimat|qeemat|daam|bhaav|bhav|bele|beleyu|kimmat){_W1}"
    r"|ధర|రేటు|రేట్|ఖరీదు|ఫీజు|ఛార్జ్|చార్జ్|అద్దె|బాడుగ|किराया|ಬಾಡಿಗೆ|कीमत|(?<![\u0900-\u097f])दाम(?![\u0900-\u097f])|रेट|(?<![\u0900-\u097f])भाव(?![\u0900-\u097f])|फीस|चार्ज|शुल्क|किंमत|ಬೆಲೆ|ರೇಟ್|(?<![\u0c80-\u0cff])ದರ|ಫೀಸ್|ಶುಲ್ಕ|ಚಾರ್ಜ್|விலை|(?<![\u0d00-\u0d7f])വില(?![\u0d15-\u0d39])")
_END = r"\s*(?:[?.!,।]|$)"
_HOW_MUCH = _rx(
    rf"{_W0}how much(?:{_END}|\s+(?:is|are|for|does|do|will|would|it|this|that|the|these|those|per|one|each|please|pls)\b)"
    rf"|{_W0}(?:entha|enta|yentha|yenta)(?:{_END}|\s*(?:andi|undi|undhi|untundi|avuthundi|avutundi|ki|cheppandi|cheppu|rupayalu|idi|ee|ivi|nunchi|nundi|untayi|untadi|varaku|paduthundi)\b)"
    rf"|{_W0}kitn[aei](?:{_END}|\s+(?:ka|ki|ke|me|mein|mai|hai|hain|hoga|hogi|lagega|lagta|padega|padta|rupaye|rupay|rupees|rs|ji)\b)"
    rf"|{_W0}(?:eshtu|yeshtu|estu|eshta)(?:{_END}|\s+(?:ide|idhe|agutte|aagutte|agatte|aguthe|heli|rupayi)\b)"
    rf"|ఎంత(?:{_END}|\s*(?:అండి|అండీ|ండి|ండీ|కి|కు|ఉంది|ఉంటుంది|అవుతుంది|పడుతుంది|చెప్పండి|చెప్పు|రూపాయ|ఇది|ఈ){_W1})"
    rf"|{_W0}कितन[ाीे](?:{_END}|\s*(?:का|की|के|में|है|हैं|होगा|होगी|लगेगा|लगेंगे|लगता|पडेगा|पडता|रुपये|रुपए|जी){_W1})|{_W0}कितीला?(?:{_END}|\s*(?:आहे|रुपये|ला){_W1})"
    rf"|ಎಷ್ಟಕ್ಕೆ|ಎಷ್ಟು(?:{_END}|\s*(?:ಇದೆ|ಆಗುತ್ತೆ|ಆಗುತ್ತದೆ|ಆಗತ್ತೆ|ಹೇಳಿ|ರೂಪಾಯಿ|ಇದು|ಈ){_W1})|எவ்வளவு(?:{_END}|\s*(?:ஆகும்|இது))|എത്ര(?:യാ|യാണ്)?(?:{_END}|\s*(?:ആണ്|ആകും|രൂപ))")
_NO_PRICE_THING = _rx(
    rf"{_W0}(?:time|times|timing|long|stock|left|remaining|distance|far|km|size|length|width|weight|age|quantity|pieces|people|members|days?|hours?|minutes?|marks|samayam|dooram|duram|sepu|samay|doori|hottu|samaya|doora){_W1}"
    r"|టైమ్|టైం|సమయం|సేపు|దూరం|స్టాక్|సైజ్|సైజు|పొడవు|బరువు|వయసు|మంది|రోజులు|टाइम|समय|दूर|स्टॉक|साइज|लंबाई|वजन|उम्र|लोग|दिन|ಟೈಮ್|ಸಮಯ|ಹೊತ್ತು|ದೂರ|ಸ್ಟಾಕ್|ಸೈಜ್|ಉದ್ದ|ತೂಕ|ವಯಸ್ಸು|ಜನ|ದಿನ")
_NOT_ASKED = _rx(   # a price is named, but not asked for
    r"\b(?:not|don'?t|do not|didn'?t|no need|never|without)\b[^.?!]{0,30}\b(?:price|prices|rate|rates|cost|fees?)\b|\b(?:price|prices|rate|rates|cost|fees?|dhara|keemat|bele)\s+(?:(?:is|are|was|were|also)\s+)?(?:ok|okay|k|fine|good|nice|reasonable|noted|vaddu|voddu|nahi|beda|bagundi|theek)\b"
    r"|\b(?:saw|seen|know|knew|got|noted|thanks for|thank you for)\b[^.?!]{0,15}\b(?:price|prices|rate|rates|cost|fees?)\b"
    r"|(?:ధర|రేటు|రేట్|ఫీజు)\S*\s*(?:వద్దు|ఓకే|బాగుంది|తెలుసు|పర్వాలేదు|కాదు)|(?:कीमत|दाम|रेट|फीस)\s*(?:नहीं|मत|ठीक|ओके|अच्छ|पता है|मालूम है)|(?:ಬೆಲೆ|ರೇಟ್|ಫೀಸ್)\S*\s*(?:ಬೇಡ|ಸರಿ|ಓಕೆ|ಗೊತ್ತು|ಚೆನ್ನಾಗಿದೆ)")
# what makes it more than a price question (beside the money words of the gate): a sum, a quantity, tax, a bid, a complaint about the price
_MORE = _rx(
    r"(?<![a-z])g\.?\s?s\.?\s?t(?![a-z])|జి\s?ఎస్\s?టి|జీ\s?ఎస్\s?టీ|ట్యాక్స్|కలిపి|सहित|समेत|मिलाकर|जी\s?एस\s?टी|ಜಿ\s?ಎಸ್\s?ಟಿ|ಟ್ಯಾಕ್ಸ್|ಸೇರಿ|"   # GST glued to a word or spelled out ("GSTతో", "g.s.t", "जी एस टी"), tax, "with ... included" (#1854 review)
    rf"{_W0}(?:inclusive|exclusive|including|excluding|incl|excl|inclusive of)|"
    rf"{_W0}(?:best|last|final|lowest|least|minimum|special|cheap\w*|less|reduc\w*|totals?|altogether|gst|tax(?:es)?|wholesale|bulk|dozens?|percent|percentage|negotiable|fixed|difference|minimum order|moq|quantity|costly|expensive|high|higher|takkuva|thakkuva|tagginchandi|thagginchandi|ekkuva|kam|kum|mehenga|mahenga|zyada|kadime|kammi|jasti|jaasti"
    rf"|motham|mottham|kul|thok|ottu|both|two|three|four|five|six|seven|eight|nine|ten|twenty|fifty|hundred|thousand|lakh|lakhs|lac|k|crore|per ?cent|discount\w*|offers?|extra|delivery|shipping|courier|transport|deliver){_W1}|%"
    r"|బెస్ట్|చివరి|ఫైనల్|లాస్ట్|మొత్తం|హోల్\s?సేల్|టోకు|బల్క్|జీఎస్టీ|జిఎస్టి|టాక్స్|పన్ను|డజన్|ఎక్కువ|శాతం|రెండు|మూడు|నాలుగు|ఐదు|పది|డెలివరీ|కొరియర్|ఫిక్స్"
    rf"|(?<![\u0900-\u097f])(?:कुल|दोनों|तीन|चार|पांच|पाँच|दस){_W1}|बेस्ट|आखिरी|फाइनल|लास्ट|थोक|होलसेल|बल्क|जीएसटी|टैक्स|दर्जन|महंग|ज्यादा|प्रतिशत|डिलीवरी|कूरियर|फिक्स|ಬೆಸ್ಟ್|ಕೊನೆಯ|ಫೈನಲ್|ಲಾಸ್ಟ್|ಒಟ್ಟು|ಸಗಟು|ಹೋಲ್\s?ಸೇಲ್|ಬಲ್ಕ್|ಜಿಎಸ್\s?ಟಿ|ತೆರಿಗೆ|ಡಜನ್|ಜಾಸ್ತಿ|ದುಬಾರಿ|ಶೇಕಡ|ಎರಡು|ಮೂರು|ನಾಲ್ಕು|ಐದು|ಹತ್ತು|ಡೆಲಿವರಿ|ಕೊರಿಯರ್|ಫಿಕ್ಸ್")
# what makes it another matter than "what does it cost": something paid, bought or ordered before, a return, a fault, a trader, "do not send"
_OTHER = _rx(
    rf"{_W0}(?:paid|pay|paying|payment|receipts?|invoice|bills?|returns?|returned|returning|refund\w*|replace\w*|exchange\w*|torn|tear|damaged?|defect\w*|broken|faulty|wrong|mistake|complaint|dealers?|dealership|resell\w*|retailers?|distributors?|agents?|commission|franchise|margin"
    rf"|submit\w*|rate (?:us|you|me)|ratings?|reviews?|(?:go|come|went|goes|going|gone) down|drop|dropped|(?:ki|ku|ke) (?:ista?a?ra|istaara|isthara|isthaara|ivvandi)|(?:mein|me|mai) (?:doge|denge|dega|de do)|(?:ge|kke) (?:koda?thira|kodtira|kodthira|kodi)|vanda|vandala|velu|veyyi|sau|hazaa?r|nooru|savira|bought|purchased|ordered|already|yesterday|cancel\w*|too much|so much|not|don'?t|didn'?t|stop|never|why|other shops?|another shop|competitors?|increased?|changed?|match|instal\w*|credit|cod|(?:what|how much) (?:was|were|did)"
    rf"|katt?anu|kattesa\w*|chellinch\w*|raseedu|raseed|rasid|wapas|vapas|vaapas|chirig\w*|chinig\w*|paada?i\w*|tapp?u|thapp?u|march\w*|vaddu|voddu|\w+oddu|pampaku|konnanu|konnam|konna|tee?sukunna\w*|ninna|enduku"
    rf"|phata|phati|phat|fata|fati|kharab|galat|badal\w*|mat|nahi|nahin|nai|kharid\w*|liya tha|li thi|tha|thi|kyun|kyu|kyon|harid\w*|beda|bedi|\w+bedi|tagondid\w*|ninne|yaake|yake|vyapari){_W1}"
    r"|కట్టాను|కట్టేశ|కట్టేసా|సబ్మిట్|(?:కి|కు|కే)\s+ఇ(?:స్తారా|వ్వండి|స్తావా)|వందల|వెయ్యి|(?<![\u0c00-\u0c7f])వేల|కట్టాం|చెల్లించ|పేమెంట్|పే చేశ|రసీదు|రిసీట్|రిసిప్ట్|బిల్లు|బిల్|రిటర్న్|వాపస్|వాపసు|తిరిగి|చిరిగ|చినిగ|పాడై|పాడయ|డ్యామేజ్|తప్పు|మార్చ|ఎక్స్\s?చేంజ్|డీలర్|రీసెల్|రీ సెల్|ఏజెంట్|కమిషన్|వ్యాపారి|వద్దు|ొద్దు|పంపకండి|కొన్నా|కొన్నద|తీసుకున్న|ఆర్డర్ చేశ|నిన్న|మొన్న|ఎందుకు|క్యాన్సిల్|రద్దు|పెరిగ"
    rf"|भर दी|भर दिया|भर दिए|भरी है|जमा|सबमिट|में (?:दोगे|देंगे|दे दो|दीजिए)|{_W0}सौ{_W1}|हजार|भुगतान|पेमेंट|पेमेन्ट|रसीद|{_W0}(?:बिल|मत|था|थी|थे|कल|ना){_W1}|वापस|लौटा|रिटर्न|फट|खराब|टूट|गलत|बदल|एक्सचेंज|डीलर|रीसेल|एजेंट|कमीशन|व्यापारी|नहीं|खरीद|दुकानदार|क्यों|कैंसिल|शिकायत|दे दी|दे दिए"
    r"|ಸಬ್ಮಿಟ್|(?:ಗೆ|ಕ್ಕೆ)\s+ಕೊಡ(?:್ತೀರಾ|ುತ್ತೀರಾ|ಿ)|ನೂರು|ಸಾವಿರ|ಕಟ್ಟಿದ|ಕಟ್ಟಿದ್ದ|ಪಾವತಿ|ಪೇಮೆಂಟ್|ರಸೀದಿ|ರಸೀತಿ|ಬಿಲ್|ವಾಪಸ್|ವಾಪಾಸ್|ಹಿಂತಿರು|ಹಿಂದಿರು|ರಿಟರ್ನ್|ಹರಿದ|ಹಾಳಾ|ಡ್ಯಾಮೇಜ್|ತಪ್ಪು|ಬದಲಾ|ಬದಲಿ|ಎಕ್ಸ್\s?ಚೇಂಜ್|ಡೀಲರ್|ರೀಸೆಲ್|ಏಜೆಂಟ್|ಕಮಿಷನ್|ವ್ಯಾಪಾರಿ|ಬೇಡ|ಖರೀದಿ|ತಗೊಂಡ|ತಗೊಂಡಿ|ತೆಗೆದುಕೊಂಡ|ನಿನ್ನೆ|ಯಾಕೆ|ಏಕೆ|ಕ್ಯಾನ್ಸಲ್|ದೂರು")
# a price question about ONE piece the customer points at: a photo, a colour, "this one" / "that one" / "the one" (planner's rule, 29 Dec 2026): a list price is for a variety, never for the piece in the
# picture, so a person answers, whatever the model says. Read after the saved names are taken out, so a colour in a variety's own name ("Self gold") is no reason
_TIME = r"(?:today|roju|roj|day|month|week|year|season|time|festival|diwali|sankranti|ugadi|wedding|nela|mahine|mahina|saal|varsham|tingalu|vaara)"   # "this month", "ee nela": a time, not a piece
_COLOURS = (r"red|blue|green|pink|yellow|black|white|orange|purple|violet|maroon|grey|gray|brown|navy|cream|peach|magenta|beige|golden|gold|silver|mustard|rani|wine|teal|lavender|turquoise"
            r"|erupu|erra|errani|ernani|pachha|pacha|neelam|neeli|pasupu|nalupu|nalla|telupu|tella|gulabi|laal|lal|hara|hari|hare|neela|neele|peela|peeli|kala|kaala|kaali|safed|baingani"
            r"|kempu|hasiru|haladi|kappu|bili|bilee|nerale")
_POINTED = _rx(
    rf"{_W0}(?:this|that|ee|aa|ye|yeh|wo|woh)(?!\s+{_TIME}){_W1}"
    rf"|{_W0}(?:photos?|fotos?|pics?|pix|pictures?|images?|screenshots?|snaps?|these|those|the one|same one|colou?rs?|shades?|rang|rangu|idi|adi|ivi|avi|iska|iski|iske|uska|uski|uske|yah|wala|wali|wale|idu|adu|idara|adara|{_COLOURS}){_W1}"
    r"|(?<![\u0c00-\u0c7f])(?:ఫోటో|ఫొటో|ఫోటొ|పిక్|ఇమేజ్|చిత్రం|స్క్రీన్\s?షాట్|రంగు|కలర్|ఎరుపు|ఎర్ర|ఆకుపచ్చ|పచ్చ|నీలం|నీలి|పసుపు|నలుపు|నల్ల|తెలుపు|తెల్ల|గులాబీ|ఊదా|మెరూన్|రెడ్|బ్లూ|గ్రీన్|పింక్|ఎల్లో|బ్లాక్|వైట్|ఇది|అది|ఇవి|అవి)"
    r"|(?<![\u0c00-\u0c7f])(?:ఈ|ఆ)(?![\u0c00-\u0c7f])(?!\s*(?:రోజు|నెల|వారం|సంవత్సర|ఏడాది|సీజన్|పండగ|పండుగ|సారి))"
    r"|(?<![\u0900-\u097f])(?:फोटो|फ़ोटो|फोटू|तस्वीर|पिक|इमेज|स्क्रीनशॉट|रंग|कलर|लाल|हरा|हरी|हरे|नीला|नीली|नीले|पीला|पीली|पीले|काला|काली|काले|सफेद|सफ़ेद|गुलाबी|बैंगनी|मैरून|रेड|ब्लू|ग्रीन|पिंक|इसका|इसकी|इसके|उसका|उसकी|उसके|वाला|वाली|वाले)"
    r"|(?<![\u0900-\u097f])(?:यह|ये|वह|वो|इस|उस)(?![\u0900-\u097f])(?!\s*(?:महीन|हफ्त|साल|वर्ष|सीजन|सीज़न|त्योहार|बार|समय))"
    r"|(?<![\u0c80-\u0cff])(?:ಫೋಟೋ|ಫೊಟೊ|ಫೋಟೊ|ಪಿಕ್|ಇಮೇಜ್|ಚಿತ್ರ|ಸ್ಕ್ರೀನ್\s?ಶಾಟ್|ಬಣ್ಣ|ಕಲರ್|ಕೆಂಪು|ಹಸಿರು|ನೀಲಿ|ಹಳದಿ|ಕಪ್ಪು|ಬಿಳಿ|ಗುಲಾಬಿ|ನೇರಳೆ|ಮರೂನ್|ರೆಡ್|ಬ್ಲೂ|ಗ್ರೀನ್|ಪಿಂಕ್|ಇದು|ಅದು|ಇದರ|ಅದರ|ಇವು|ಅವು)"
    r"|(?<![\u0c80-\u0cff])(?:ಈ|ಆ)(?![\u0c80-\u0cff])(?!\s*(?:ದಿನ|ತಿಂಗಳ|ವಾರ|ವರ್ಷ|ಸೀಸನ್|ಹಬ್ಬ|ಸಲ|ಬಾರಿ))")


_HOW_MANY_RUPEES = _rx(rf"{_W0}kitn[aei]\s+(?:paise|paisa|rupaye|rupay|rupees|rs){_W1}|{_W0}entha\s+(?:rupayalu|dabbu|dabbulu){_W1}|ఎన్ని\s+రూపాయలు|ఎంత\s+డబ్బు|कितन[ाे]\s*(?:पैसे|पैसा|रुपये|रुपए)|ಎಷ್ಟು\s*(?:ಹಣ|ದುಡ್ಡು|ರೂಪಾಯಿ)")
_NUMBER = re.compile(r"\d(?:[\d,]*\d)?(?:\.\d+)?")


def _asking(text: str) -> str:
    return _plain(clean(text))   # (how they speak to us, a title, says nothing about what they ask)


def names_a_price(text: str) -> bool:
    """Does this message ask what something costs? In English, Telugu, Hindi and Kannada, in their own letters and in English ones."""
    t = _asking(text)
    if _NOT_ASKED.search(t):
        return False
    return _NOUN.search(t) is not None or _HOW_MANY_RUPEES.search(t) is not None or (_HOW_MUCH.search(t) is not None and _NO_PRICE_THING.search(t) is None)


def asked(text: str, prices: Prices) -> bool:
    """A price question that the saved prices may answer: nothing else about money or an earlier purchase is in it, and no number that is not in the name of something the shop sells ("Class 5", "2 BHK"; "10 sarees" is a sum, "for 3000" a bid)."""
    from app.send_on_request.gate import (
        money_needs_the_owner,  # (it reads the rules beside this module)
    )

    if not prices or len(text) > MAX_ASKED or not names_a_price(text) or prices.names_a_closed_one(_asking(text)) or gst_named(text):
        return False
    t = prices.respelled(_asking(text))
    rest = _HOW_MANY_RUPEES.sub(" ", t)
    for entry in prices.entries:
        rest = entry.name_rx.sub(" ", rest)
    if _OTHER.search(rest) or _POINTED.search(rest):   # (before the price words are taken out: "please rate us"); one piece pointed at: a person answers
        return False
    bare = _NOUN.sub(" ", rest)
    if _MORE.search(bare) is not None or money_needs_the_owner(bare):
        return False
    return prices.understood(rest, t)


# ---------------------------------------------------------------- every word understood (planner, 29 Dec 2026): a price is told by itself only when the reply code knows EVERY word of the question
# the words of a price question that the code knows, besides the shop's saved names and the general words for what shops sell (_KINDS); in en, te, hi, kn and those in English letters.
# A word that is not here (and not in a saved name) makes the question wait for a person: "దీని", "పంపిన", "same", "sent", "parcel", "booking", "టోటల్", "holesale".
_KNOWN = TITLES | frozenset(_plain("""
price prices pricing rate rates cost costs mrp fee fees charge charges amount range ranges details detail list
dhara dharalu dharlu dharalni ratelu rateu rate khareedu keemat kimat qeemat daam dam bhaav bhav bele beleyu belegalu kimmat
how much what whats which is are was the a an of for in on at to and or your you u ur yours our do does have has can could will would i we me us my need want know like see tell give share say send
hi hii hiii hello helo hey namaste namasthe namaskar namaskaram namaskara maa ma anna akka ji garu gaaru andi babu dear team
please pls plz kindly thanks thank thankyou ok okay good morning evening afternoon now today
entha enta yentha yenta enti emiti kitna kitne kitni kya kaisa kaise eshtu yeshtu estu eshta enu yenu
undi unnayi untundi untayi avuthundi avutundi cheppandi cheppu cheppagalara chepandi kavali kavalandi telusukovali pampandi
hai hain hoga hogi batao bataiye bataye batana bata dijiye chahiye mujhe hume humein ka ki ke ko se tak sab sabhi
ide idhe ive heli helri helthira beku kodi tilisi nimma nimmalli nanage namage
roju aaj ivattu ivaththu ee
charge charges school clinic hospital hotel restaurant lodge
dara dhaggara deggara daggara mi meeru unnaya unnayaa unnayi undha unda vunnaya vunnayi undaa untaya nunchi nundi varaku starting start starts range ranges minimum
milega milegi milta milti milenge hatra hattira ideya idiya idya ide idheya irutta irutte sigutta sigutte
rent rents rental bhada baadige bhaada kiraya kiraaya night nights room rooms per
ఉన్నాయా ఉందా ఉన్నాయ్ ఉంటాయా వరకు నుండి దొరుకుతుందా మిలేగా मिलेगा मिलेगी मिलता मिलती किराया ಇದೆಯಾ ಇವೆಯಾ ಸಿಗುತ್ತಾ ಸಿಗುತ್ತೆ ಬಾಡಿಗೆ అద్దె బాడుగ
నెల నెలలో వారం రోజు ఈరోజు महीने महीना हफ्ते आज ತಿಂಗಳು ತಿಂಗಳ ವಾರ ದಿನ ಇವತ್ತು
it its per each one lagega lagegi lagta lagti padega padta hoga milega undhi untadi avtundi aguthe agutte aagutte aagatte
ఎంతకి ఎంతకు ఇస్తారు ఏ ఏవి ఏమి ఏమేమి వాటి వాటికి రకాలు రకాల కౌన్ पास कौन कौनसी सी सा से और उनके उनका उनकी किस किसका ಯಾವ ಯಾವುದು ಯಾವ್ಯಾವ ಅವುಗಳ ಮತ್ತು and also लगेगा लगेगी पड़ेगा पडेगा मिलेगा ಎಷ್ಟಕ್ಕೆ ಎಷ್ಟಾಗುತ್ತೆ
ధర ధరలు ధరలో ధరను రేటు రేట్లు రేట్ ఖరీదు ఫీజు చార్జ్ ఛార్జ్ ప్రైస్ ఎంత ఎంతో ఏంటి ఏమిటి ఉంది ఉన్నాయి ఉంటుంది ఉంటాయి అవుతుంది చెప్పండి చెప్పు చెప్పగలరా కావాలి తెలుసుకోవాలి పంపండి
అండి అండీ గారు అన్న అక్క నమస్తే నమస్కారం హలో హాయ్ దయచేసి ప్లీజ్ మీ మీరు మాకు నాకు దగ్గర వద్ద లో కి కు ఈరోజు రోజు
कीमत दाम रेट भाव फीस चार्ज प्राइस कितना कितने कितनी क्या है हैं होगा होगी बताइए बताओ बताएं बताये बताना दीजिए चाहिए मुझे हमें जी नमस्ते नमस्कार हेलो हैलो प्लीज
आपके आपकी आपका आप का की के को से तक सब सभी में पर आज
ಬೆಲೆ ಬೆಲೆಗಳು ರೇಟ್ ದರ ಫೀಸ್ ಶುಲ್ಕ ಚಾರ್ಜ್ ಪ್ರೈಸ್ ಎಷ್ಟು ಎಷ್ಟಿದೆ ಏನು ಇದೆ ಇವೆ ಇರುತ್ತೆ ಆಗುತ್ತೆ ಆಗುತ್ತದೆ ಹೇಳಿ ಹೇಳ್ತೀರಾ ಬೇಕು ಕಳಿಸಿ ದಯವಿಟ್ಟು ಪ್ಲೀಸ್ ನಮಸ್ತೆ ನಮಸ್ಕಾರ ಹಲೋ ಅಣ್ಣ ಅಕ್ಕ ನಿಮ್ಮ ನಿಮ್ಮಲ್ಲಿ ನನಗೆ ನಮಗೆ ಗೆ ಇವತ್ತು""").split())
_RENT_ASKED = _rx(rf"{_W0}(?:rent|rents|rental|kiraya|kiraaya|bhada|bhaada|baadige|lease){_W1}|అద్దె|బాడుగ|किराया|किराये|भाड़ा|ಬಾಡಿಗೆ")
_RENT_SAVED = re.compile(r"\b(?:rent|rents|rental|lease|hire)\b|అద్దె|किराया|ಬಾಡಿಗೆ")
_STAY = re.compile(r"\b(?:room|rooms|lodge|lodging|hall|dorm|dormitory|suite|cottage|stay)\b")
_NIGHT_ASKED = _rx(rf"{_W0}(?:night|nights|raatri|raat|rathri){_W1}|రాత్రి|रात|ರಾತ್ರಿ")
_CHARGE_ASKED = _rx(rf"{_W0}(?:charge|charges|charj|chaarj){_W1}|చార్జ్|ఛార్జ్|చార్జి|चार्ज|ಚಾರ್ಜ್")
_SERVICE_SAVED = re.compile(r"\b(?:service|services|servicing|repair|repairs|fee|fees|charge|charges|consultation|visit|installation|cleaning|wash|washing|check|checkup|labour|fitting)\b")
_RANGE_ASKED = _rx(rf"{_W0}(?:starting|start|starts|range|ranges|minimum|nunchi|nundi|varaku|se shuru|inda){_W1}|నుంచి|నుండి|వరకు|से शुरू|रेंज|ರಿಂದ|ರೇಂಜ್")
_LESSER_SILK = frozenset({"semi", "art", "soft", "artificial", "synthetic", "fancy"})
# the only words of _KNOWN that may take a case ending ("ధరలు", "ధరకి", "ರೇಟ್‌ಗೆ"): the words for price and for a time; never a verb ("ಕಳಿಸಿ" is known, "ಕಳಿಸಿದ" (sent) is not)
_ENDING_STEMS = frozenset(_plain("ధర రేటు రేట్ ఖరీదు ఫీజు కీమత కీమత్ कीमत दाम रेट भाव फीस ಬೆಲೆ ರೇಟ್ ದರ ಫೀಸ್ ಶುಲ್ಕ నెల రోజు వారం महीन हफ्त ತಿಂಗಳ ವಾರ ದಿನ").split())
# a number word, or "is"/"us" said before a thing ("rendu cheeralu", "is saree ka price"): a quantity or one piece pointed at
_COUNT_WORDS = frozenset(_plain("two three four five six seven eight nine ten dozen rendu moodu mudu naalugu aidu padi teen char chaar paanch das eradu mooru naalku hattu రెండు మూడు నాలుగు ఐదు పది तीन चार पांच पाँच दस ಎರಡು ಮೂರು ನಾಲ್ಕು ಐದು ಹತ್ತು").split())
_THIS_BEFORE = frozenset({"do", "दो", "is", "iss", "us", "uss", "es", "yeh", "ye", "wo", "woh", "ee", "aa", "idu", "adu", "same", "that", "this"})
# the same shop word in the customer's language (only used when the English word stands in a saved name)
_SAME_WORDS = {_plain(k): v for k, v in {"pattu": "silk", "పట్టు": "silk", "resham": "silk", "reshmi": "silk", "रेशम": "silk", "रेशमी": "silk", "ರೇಷ್ಮೆ": "silk", "silku": "silk", "సిల్క్": "silk", "सिल्क": "silk", "ಸಿಲ್ಕ್": "silk",
                                         "chenetha": "handloom", "chenatha": "handloom", "చేనేత": "handloom", "हथकरघा": "handloom", "ಕೈಮಗ್ಗ": "handloom",
                                         "ధర్మవరం": "dharmavaram", "ధర్మవరము": "dharmavaram", "धर्मावरम": "dharmavaram", "ಧರ್ಮಾವರಂ": "dharmavaram", "ಧರ್ಮವರಂ": "dharmavaram",
                                         "కంచి": "kanchi", "కాంచి": "kanchi", "కాంచీపురం": "kanchipuram", "कांची": "kanchi", "काँची": "kanchi", "कांचीपुरम": "kanchipuram", "ಕಂಚಿ": "kanchi", "ಕಾಂಚಿ": "kanchi",
                                         "బనారసి": "banarasi", "బనారస్": "banarasi", "बनारसी": "banarasi", "ಬನಾರಸಿ": "banarasi", "పోచంపల్లి": "pochampally", "ఉప్పాడ": "uppada", "గద్వాల్": "gadwal",
                                         "మైసూర్": "mysore", "मैसूर": "mysore", "ಮೈಸೂರು": "mysore", "ಮೈಸೂರ್": "mysore", "ಇಳಕಲ್": "ilkal", "ఇల్కల్": "ilkal"}.items()}
_SAME_WORD = re.compile(rf"(?<![\w{_IN}])(?:{'|'.join(sorted(map(re.escape, _SAME_WORDS), key=len, reverse=True))})(?![\w{_IN}])")
_WORD = re.compile(rf"[{_IN}\u200c\u200d]+|\d+[^\W\d_]*|[^\W\d_]+")


def _words_of(text: str) -> list[str]:
    return [w.replace("\u200c", "").replace("\u200d", "") for w in _WORD.findall(text)]


def _known_word(word: str, names: frozenset[str]) -> bool:
    w = word.lower()
    if w in _FILLERS and w not in _THIS_BEFORE:   # (the words of a price question that name nothing, as Prices.meant reads them)
        return True
    if units_named(w):   # a unit or period ("per kg", "నెలకి"): known; Prices.in_unit decides whether a price saved for it may be told
        return True
    if w in _KNOWN or w in names or (w.endswith("s") and w[:-1] in (_KNOWN | names)) or any(rx.fullmatch(w) for rx in _KINDS.values()):
        return True
    if not w.isascii():   # a case ending after a known word ("ధరలు", "చీరకి", "ಸೀರೆಗೆ"), at most three signs
        return any(w.startswith(k) and 0 < len(w) - len(k) <= 3 for k in _ENDING_STEMS | names if len(k) >= 2 and not k.isascii())
    return _near_name(w, names) is not None   # "color" of a saved "Colour"


def _near_name(word: str, names: Iterable[str], stops: bool = False) -> str | None:
    """The ONE saved name word that is one letter apart from this word (English letters, both at least five long); None when there is none or more than one, and never for a word the
    reply code reads itself: a pointing, quantity, money or other stop word, or a known word ("photos", "these", "total" are never turned into a saved name)."""
    stop = word in _KNOWN or word in _COUNT_WORDS or bool(_POINTED.search(word) or _MORE.search(word) or _OTHER.search(word) or _REFUSED.search(word))
    if not word.isascii() or (stop and not stops) or word in names:
        return None
    near = {n for n in names if n != word and any(word in g and n in g for g in _SPELLINGS)}   # (a fixed list of spellings, not any word one letter apart)
    return next(iter(near)) if len(near) == 1 else None


def _number_fits(number: str, after: str, before: str, ordinal: bool, said: set[str], one: Entry) -> bool:
    """A number in the question is a word of this saved name: the word that follows it in the name follows it in the question ("4 cord"), and the word before it in the name, if any, stands in
    the question too ("pure silk 4 cord" needs "silk": "5 books" is no "Class 5 books"). A name with no word after its number lets the word before count ("class 5", "5th class")."""
    ws = [w.lower() for w in _words_of(_plain(f"{one.name} {one.category}"))]   # (the name, not the price's label: "Class 5 (Yearly fee)" is still "class 5")
    for k, w in enumerate(ws):
        if w != number and not (w.startswith(number) and not w[len(number):].isdigit() and w[len(number):] == after):
            continue
        glued_after = w[len(number):] if w != number else ""
        name_after = glued_after or (ws[k + 1] if k + 1 < len(ws) else "")
        name_before = ws[k - 1] if k else ""
        if name_after:
            if after == name_after and (not name_before or name_before in said):
                return True
            if ordinal and name_before and after == name_before and name_after in said:   # "5th class books" of a saved "Class 5 books"
                return True
        elif name_before and (before == name_before or (ordinal and after == name_before)):
            return True
    return False


# words that are no price question for a list: where it is sent, a repair, a shop of their own (a dealer), a sale, "starting", a model, "its" / "their" (one piece of the talk before)
_HOLD_WORD = re.compile(_plain(
    r"send|sending|sent|delivery|shipping|courier|parcel|repair|repairs|repairing|రిపేర్|రిపేరు|रिपेयर|ರಿಪೇರಿ|shop|shops|store|dukan|dukaan|दुकान|షాప్|షాపు|షాపులో|దుకాణం|ಅಂಗಡಿ|ಅಂಗಡಿಯಲ್ಲಿ|ಶಾಪ್"
    r"|sale|sales|सेल|సేల్|ಸೇಲ್|model|models|మోడల్|मॉडल|ಮಾಡೆಲ್|its|వాటి|వాటికి|దాని|उनका|उनकी|उनके|इसका|इसकी|ಅದರ|ಕಳಿಸಿದ|ಕಳುಹಿಸಿದ|పంపిన|भेजी|भेजा|भेजे"
    r""))
_CHARGE_WORDS = frozenset(_plain("charge charges charj chaarj చార్జ్ ఛార్జ్ చార్జి చార్జీలు चार्ज ಚಾರ್ಜ್").split())
_SENDING_WORDS = frozenset(_plain("send sending sent pampandi pampu pampinchandi pampistara bhejo bhejna bhejiye bhejoge kalisi kalsi kalisuttira పంపండి పంపు పంపిస్తారా भेजो भेजिए भेजना ಕಳಿಸಿ ಕಳುಹಿಸಿ delivery courier parcel transport").split())
# one spelling of a saved word for another (a fixed list: never any word one letter apart, "black" is no "Block", "mutton" no "Button")
_SPELLINGS = [frozenset(g.split()) for g in ("colour color colours colors", "saree sari saris sarees sarie", "grey gray", "centre center", "metre meter metres meters", "litre liter litres liters",
                                            "jewellery jewelry", "favourite favorite", "organza organja", "kanchi kanchipuram kanjeevaram kanjivaram", "banarasi benarasi banarsi", "lehenga lehnga lengha",
                                            "dupatta duppatta", "blouse blouses", "pattu pattu")]


def _one_apart(a: str, b: str) -> bool:
    """One letter added, left out or changed."""
    if abs(len(a) - len(b)) > 1 or a == b:
        return a == b
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b, strict=True)) == 1
    short, long_ = (a, b) if len(a) < len(b) else (b, a)
    return any(long_[:i] + long_[i + 1:] == short for i in range(len(long_)))


# ---------------------------------------------------------------- the saved prices
# the words the database refuses in such a reply (migration 20261231998864)
_REFUSED = _rx(
    rf"%|{_W0}(?:percent|percentage|discounts?|off|offers?|sale|deal|totals?|altogether|wholesale|bulk|dozens?|negotiable|negotiate|bargain|best price|lowest|last price|final price|special price|gst|tax(?:es)?|advance|emi){_W1}"
    r"|తగ్గింపు|డిస్కౌంట్|మొత్తం|హోల్\u200c?\s?సేల్|టోకు|ఆఫర్|జీఎస్టీ|అడ్వాన్స్|छूट|डिस्काउंट|कुल|थोक|होलसेल|ऑफर|जीएसटी|एडवांस|ರಿಯಾಯಿತಿ|ಡಿಸ್ಕೌಂಟ್|ಒಟ್ಟು|ಸಗಟು|ಆಫರ್|ಜಿಎಸ್ಟಿ|ಅಡ್ವಾನ್ಸ್|தள்ளுபடி|மொத்தம்|മൊത്തം|കിഴിവ്|सवलत|एकूण|घाऊक")
# what a saved name may not hold in such a reply: something for nothing, a link, a phone number
_NOT_IN_A_NAME = _rx(rf"{_W0}free{_W1}|ఉచిత|ఫ్రీ|फ्री|मुफ्त|मुफत|ಉಚಿತ|ಫ್ರೀ|://|{_W0}(?:https?|www|wa\.me){_W1}|[a-z0-9]\.(?:com|in|net|org|co|me|ly|shop|store|app|link|info|biz|io){_W1}|@|\d(?:[\s().+-]*\d){{5,}}")
_UNIT_WORDS: dict[str, str] = {
    "kg": rf"{_W0}(?:kgs?|kilos?|kilograms?){_W1}|కిలో|కేజీ|किलो|केजी|ಕಿಲೋ|ಕೆಜಿ|ಕೆ\.ಜಿ", "gram": rf"{_W0}(?:gms?|grams?){_W1}|గ్రామ|ग्राम|ಗ್ರಾಂ", "litre": rf"{_W0}(?:lit(?:re|er)s?|ltrs?){_W1}|లీటర్|लीटर|ಲೀಟರ್",
    "month": rf"{_W0}(?:months?|monthly|nelaki|nelaku|mahina|mahine|tingalige){_W1}|నెల|महीन|माह|मासिक|ತಿಂಗಳ", "year": rf"{_W0}(?:years?|yearly|annual|annually|samvatsaraniki|saal|varshakke){_W1}|సంవత్సర|ఏడాది|साल|वर्ष|ವರ್ಷ",
    "day": rf"{_W0}(?:per day|a day|daily|rojuki|din|dinakke){_W1}|రోజుకి|రోజుకు|(?<![\u0900-\u097f])दिन|ದಿನಕ್ಕೆ", "hour": rf"{_W0}(?:hours?|hourly|hrs?|gantaki|ghante|gantege){_W1}|గంటకు|గంటకి|घंट|ಗಂಟೆಗೆ",
    "person": rf"{_W0}(?:persons?|heads?|people){_W1}|మనిషికి|ఒక్కరికి|व्यक्ति|ಒಬ್ಬರಿಗೆ", "plate": rf"{_W0}plates?{_W1}|ప్లేట్|प्लेट|ಪ್ಲೇಟ್", "sqft": rf"{_W0}(?:sq\.? ?ft|square (?:feet|foot)|sft){_W1}|చదరపు అడుగు|वर्ग फुट|ಚದರ ಅಡಿ",
    "sqm": rf"{_W0}(?:sq\.? ?m|sq\.? ?met(?:re|er)|square met(?:re|er)s?){_W1}|वर्ग मीटर|ಚದರ ಮೀಟರ್", "metre": rf"{_W0}(?:met(?:re|er)s?|mtrs?){_W1}|మీటర్|मीटर|ಮೀಟರ್",
    "box": rf"{_W0}(?:box|boxes){_W1}|బాక్స్|बॉक्स|ಬಾಕ್ಸ್", "pack": rf"{_W0}(?:packs?|packets?){_W1}|ప్యాక్|పాకెట్|पैक|ಪ್ಯಾಕ್", "set": rf"{_W0}sets?{_W1}|సెట్|सेट|ಸೆಟ್", "pair": rf"{_W0}pairs?{_W1}|జత|जोड|ಜೋಡಿ|ಜೊತೆ",
    "bag": rf"{_W0}bags?{_W1}|బ్యాగ్|బస్తా|बैग|बोरी|ಬ್ಯಾಗ್|ಚೀಲ", "tonne": rf"{_W0}(?:tonnes?|tons?){_W1}|టన్ను|टन|ಟನ್", "truckload": rf"{_W0}(?:truckloads?|loads?){_W1}|లోడ్|लोड|ಲೋಡ್", "dozen": rf"{_W0}dozens?{_W1}|డజన్|दर्जन|ಡಜನ್", "cubic": rf"{_W0}(?:cubic foot|cubic feet|cft){_W1}",
}
_UNIT = {name: _rx(words) for name, words in _UNIT_WORDS.items()}
# ---- the unit or period a customer names in a price question (#1854 review): every common spelling, read on a normalised text, with word boundaries that work for the Indian scripts
_VIRAMAS = frozenset("\u094d\u0c4d\u0ccd")
_FOLD = str.maketrans({"\u0940": "\u093f", "\u0942": "\u0941", "\u0901": "\u0902",            # Devanagari: ी→ि, ू→ु, ँ→ं
                       "\u0c40": "\u0c3f", "\u0c42": "\u0c41", "\u0c47": "\u0c46", "\u0c4b": "\u0c4a",   # Telugu: long vowel signs as the short ones
                       "\u0cc0": "\u0cbf", "\u0cc2": "\u0cc1", "\u0cc7": "\u0cc6", "\u0ccb": "\u0cca",   # Kannada: the same
                       "\u093c": None, "\u200c": None, "\u200d": None})                              # the nukta and the joiners go


_SHORT_WORDS = frozenset(w.translate(_FOLD) for w in "का की के को से तो कि తో కి కు లో ఈ ಗೆ ಈ".split())   # short words that stand after a spelled-out word, never inside it ("के जी का" is "केजी का")


def _spelled(token: str) -> bool:
    """One letter of an Indian script said by itself: "జి", "ఎస్", "के", "ಟಿ" (a letter, maybe a vowel sign, maybe a consonant with a virama)."""
    if not token or not all("\u0900" <= c <= "\u0d7f" for c in token):
        return False
    shape = "".join("V" if c in _VIRAMAS else unicodedata.category(c)[0] for c in token)
    vowel = token[0] in "ऄअआइईउऊएऐओऔఅఆఇఈఉఊఎఏఐఒఓఔಅಆಇಈಉಊಎಏಐಒಓಔ"
    return shape in ("L", "LM", "LLV", "LMLV") or (shape == "LL" and vowel)   # "एस" (Hindi writes no virama)


def _normal(text: str) -> str:
    """The text as the unit and GST readers see it: small letters, long and short vowel signs alike, no nukta or joiners, and a word spelled letter by letter written together:
    with dots ("k.g." -> "kg", "जी.एस.टी." -> "जिएसटि") or, in the Indian scripts, with spaces ("కే జీ" -> "కెజి", "ಕೆ ಜಿ" -> "ಕೆಜಿ")."""
    t = unicodedata.normalize("NFC", text).lower().translate(_FOLD)
    t = re.sub(r"(?<!\S)((?:[^\s.]{1,4}\.)+[^\s.]{1,4})\.?(?!\S)", lambda m: m[1].replace(".", ""), t)
    words = re.sub(r"([?!,;:।|()\"'])", r" \1 ", t).split()   # (punctuation stands apart: "टी?" is "टी")
    out: list[str] = []
    run: list[str] = []
    for w in words:
        if _spelled(w) and not (run and w in _SHORT_WORDS):
            run.append(w)
            continue
        out.append("".join(run) if len(run) >= 2 else " ".join(run))
        run = []
        if _spelled(w):
            run.append(w)
        else:
            out.append(w)
    out.append("".join(run) if len(run) >= 2 else " ".join(run))
    return " ".join(x for x in out if x)


_IN_LETTER = r"a-z\u0900-\u0d7f"
# the words, as people write them (folded below like the text); Latin words may take an ending (kilolu, kiloki, nelaki), Telugu and Kannada words their case endings
_UNIT_SAID: dict[str, tuple[str, ...]] = {
    "kg": ("kg", "kgs", "kilo", "kilos", "kilogram", "kilograms", "keji", "kiloki", "kilolu", "కిలో", "కిలోలు", "కేజీ", "కేజి", "కెజి", "కిలోగ్రాము", "किलो", "केजी", "किग्रा", "किलोग्राम", "ಕಿಲೋ", "ಕೆಜಿ", "ಕೇಜಿ"),
    "gram": ("gram", "grams", "gm", "gms", "గ్రాము", "గ్రాం", "ग्राम", "ಗ್ರಾಂ", "ಗ್ರಾಮ್"),
    "litre": ("litre", "litres", "liter", "liters", "ltr", "ltrs", "లీటర్", "లీటరు", "लीटर", "ಲೀಟರ್"),
    "metre": ("metre", "metres", "meter", "meters", "mtr", "mtrs", "మీటర్", "మీటరు", "मीटर", "ಮೀಟರ್"),
    "box": ("box", "boxes", "dabba", "dabbaa", "బాక్స్", "బాక్సు", "పెట్టె", "డబ్బా", "डिब्बा", "डब्बा", "बॉक्स", "ಬಾಕ್ಸ್", "ಡಬ್ಬ", "ಡಬ್ಬಿ", "ಪೆಟ್ಟಿಗೆ"),
    "pack": ("pack", "packs", "packet", "packets", "ప్యాకెట్", "ప్యాక్", "పాకెట్", "पैकेट", "पैक", "ಪ್ಯಾಕೆಟ್", "ಪ್ಯಾಕ್"),
    "tray": ("tray", "trays", "ట్రే", "ट्रे", "ಟ್ರೇ"),
    "tin": ("tin", "tins", "టిన్", "टिन", "ಟಿನ್"),
    "quintal": ("quintal", "quintals", "క్వింటా", "క్వింటాల్", "क्विंटल", "ಕ್ವಿಂಟಾಲ್"),
    "tonne": ("tonne", "tonnes", "ton", "tons", "టన్ను", "टन", "ಟನ್"),
    "dozen": ("dozen", "dozens", "డజన్", "दर्जन", "ಡಜನ್"),
    "set": ("set", "sets", "సెట్", "सेट", "ಸೆಟ್"),
    "pair": ("pair", "pairs", "జత", "जोडी", "ಜೋಡಿ"),
    "bag": ("bag", "bags", "బ్యాగ్", "బస్తా", "సంచి", "बैग", "बोरी", "ಬ್ಯಾಗ್", "ಚೀಲ"),
    "plate": ("plate", "plates", "ప్లేట్", "प्लेट", "ಪ್ಲೇಟ್"),
    "sqft": ("sqft", "sft", "చదరపు అడుగు", "वर्ग फुट", "ಚದರ ಅಡಿ"),
    "month": ("month", "months", "monthly", "nela", "nelaki", "mahina", "mahine", "tingalige", "నెల", "నెలకు", "महीना", "महीने", "मासिक", "ತಿಂಗಳ"),
    "year": ("year", "years", "yearly", "annual", "annually", "saal", "samvatsaram", "సంవత్సరం", "సంవత్సరానికి", "ఏడాది", "साल", "वर्ष", "सालाना", "ವರ್ಷ"),
    "week": ("week", "weeks", "weekly", "వారం", "వారానికి", "हफ्ता", "हफ्ते", "सप्ताह", "ವಾರ"),
    "day": ("daily", "roju", "rojuki", "dinakke", "రోజు", "रोज", "रोजाना", "ದಿನ", "ರೋಜ"),
    "hour": ("hour", "hours", "hourly", "hr", "hrs", "ganta", "గంట", "घंटा", "घंटे", "ಗಂಟೆ"),
    "piece": ("piece", "pieces", "pc", "pcs", "పీస్", "ఒక్కటి", "पीस", "ಪೀಸ್"),
}
_ENDINGS = r"(?:కి|కు|లు|ల|కె|కొ|ఆ)?|(?:ಗೆ|ಕ್ಕೆ|ಕೆ|ದ|ು|ಿಗೆ|ಗಳು)?"   # (folded) Telugu and Kannada case endings: కిలోకి, ನೆಲಕಿ, ಕೆಜಿಗೆ, ತಿಂಗಳಿಗೆ
_LATIN_END = r"(?:s|lu|ki|ku|ge|ke)?"


def _said(word: str) -> str:
    w = re.escape(_normal(word))
    if word.isascii():
        return rf"(?<![a-z]){w}{_LATIN_END}(?![a-z])"
    return rf"(?<![{_IN_LETTER}]){w}(?:{_ENDINGS})(?![{_IN_LETTER}])"


_UNIT_RX = {kind: re.compile("|".join(_said(w) for w in sorted(words, key=len, reverse=True))) for kind, words in _UNIT_SAID.items()}
_THIS = re.compile(r"(?:this|is|ee|es|ఈ|ఇ|इस|इसी|ಈ)\s*$")   # "this month", "ఈ నెల", "इस महीने": a time, not a unit
_GST_SAID = re.compile(r"(?<![a-z])gst|" + "|".join(re.escape(_normal(w)) for w in ("జీఎస్టీ", "జిఎస్టి", "जीएसटी", "ಜಿಎಸ್ಟಿ")))


def units_named(text: str) -> set[str]:
    """The units and periods a question names, by kind ("laddu kg entha?" -> {"kg"}); not "this month" (a time), not a word inside another ("मसाला" holds no "साल")."""
    t = _normal(text)
    return {kind for kind, rx in _UNIT_RX.items() if any(not _THIS.search(t[: m.start()]) for m in rx.finditer(t))}


def _inside(name: str) -> set[str]:
    """The unit kinds whose word stands anywhere in a saved name, also inside a word ("Handbag" -> {"bag"}, "Gift box" -> {"box"})."""
    n = _normal(name)
    return {kind for kind, words in _UNIT_SAID.items() if any(len(w) > 2 and _normal(w) in n for w in words)}


def gst_named(text: str) -> bool:
    """GST in any letters: "GST", "g.s.t", "జి.ఎస్.టి.", "जी एस टी", "ಜಿ.ಎಸ್.ಟಿ" (#1854 review)."""
    return _GST_SAID.search(_normal(text)) is not None


_NEUTRAL = frozenset({"", "piece", "pieces", "pc", "pcs", "service", "course", "listing", "each", "unit", "item", "nos"})
_CATEGORY = re.compile(r"^(.*\S)\s*\(([^()]+)\)$")   # a row of the owner's lists: "Kanchi Pattu (Silk)", said without the brackets


def _tokens(words: str) -> str:
    parts = re.findall(rf"[\w{_IN}\u200c\u200d]+", _plain(words))
    each = [re.escape(p[:-1] if len(p) > 3 and p.endswith("s") and p.isascii() and not p.endswith("ss") else p) + ("s?" if p.isascii() and p.isalpha() and len(p) > 2 else "") for p in parts]
    return rf"[^\w{_IN}]{{1,3}}".join(each)


def _phrase(words: str, category: str) -> re.Pattern[str]:
    """The name as people write it: any space or dash between the words, capital or small, one or many ("saree", "sarees"); the category of a list row behind it may be left out."""
    behind = rf"(?:[^\w{_IN}]{{1,3}}{_tokens(category)})?" if category else ""
    return re.compile(_W0 + _tokens(words) + behind + _W1, re.IGNORECASE)


def _key(name: str) -> str:
    """One name, however it is written: "Silk Sarees" = "silk-saree"."""
    return " ".join(w[:-1] if len(w) > 3 and w.endswith("s") and w.isascii() and not w.endswith("ss") else w for w in re.findall(rf"[\w{_IN}]+", _plain(name)))


def _same(name: str) -> str:
    """One thing, however its words are ordered and bracketed: "Blouse (Silk)" = "Blouse Silk" = "Silk blouses"."""
    return " ".join(sorted(_key(name).split()))


def _split(row: Mapping[str, Any], is_range: bool = False) -> tuple[str, str] | None:
    """(name, category) of a row; the category is what stands in brackets at the end. A count the owner typed into the name ("Silk sarees - about 100 pieces", "100+ pcs", "20 in stock", and
    the same in te, hi, kn) is never said: the assistant never tells how many pieces the shop has (owner's rule, app/stock_words.py). A range row loses such a tail; an exact price only one that
    says it is a stock ("about", "+", "in stock"): "Bangles 12 pcs" is what is sold. None: a tail that cannot be cut cleanly, and the row is not told."""
    name = cut(" ".join(str(row.get("name") or "").split()), is_range)
    if name is None:
        return None
    found = _CATEGORY.match(name)
    return (found.group(1), " ".join(found.group(2).split())) if found else (name, "")


# why a row is not told, in the database's words (998869 'hold'), most to least: one the shop must answer itself, then the one GST question. A name closed for a reason of our own has none ("")
HOLDS = ("two_prices", "gst_unclear", "name_silenced", "wholesale", "gst_not_said")
# every reason a held price reply carries to the waiting message (998869's six-argument submit): the database's words, and two of the reply code's own: the customer asked for another unit
# or period than the saved price ('other_unit'), the prices changed between reading and sending ('changed')
HELD = (*HOLDS, "other_unit", "changed")
_GST = r"(?:GST\b|जीएसटी|ಜಿಎಸ್ಟಿ|ಜಿಎಸ್\u200cಟಿ)"
# what the database reads as an amount with GST on top (scheduler_price_reply_submit's c_range and c_plus, 998869): an amount, or a range, then up to 30 characters of words (a unit, the
# word that ends a range), then "+ <rate>% GST" ONCE; the rate whole or with one decimal. The words in between stay for every other check
_AMT = r"(\d(?:[\d,]*\d)?)(\.\d+)?(?:\s*/-)?"
_TAIL = r"([^0-9+%,:;\n]{0,30})"
_ADD = r"\+\s*(\d{1,3}(?:\.\d)?)\s*%\s*" + _GST
_TO = r"(\s*(?:(?:to|nunchi|se|inda)\b|-|–|నుంచి|నుండి|से|ರಿಂದ)\s*(?:rs\.?|₹)?\s*)"
_RANGE_PLUS = re.compile(_AMT + _TO + _AMT + _TAIL + _ADD, re.IGNORECASE)   # 1 low, 2 its decimals, 3 range word, 4 high, 5 its decimals, 6 words, 7 rate
_PLUS = re.compile(_AMT + _TAIL + _ADD, re.IGNORECASE)                      # 1 amount, 2 its decimals, 3 words, 4 rate
_GST_WORD = re.compile(_GST + r"|జీఎస్టీ", re.IGNORECASE)


@dataclass(frozen=True)
class Entry:
    name: str
    category: str     # of a list row, or ""
    label: str        # the name of the price column ("Yearly fee"), or ""
    unit: str | None  # what the price is for, as price_texts.PER names it ("kg", "month"); None: for one
    low: int          # rupees; an exact price, or where a range begins
    high: int | None  # the end of a range
    is_range: bool
    gst: str | None   # GST comes on top ('extra'): its rate as it is written ("5", "2.5"). None: the amount is told as it stands (GST 'included' or 'none')
    name_rx: re.Pattern[str]

    @property
    def title(self) -> str:
        return (f"{self.name}, {self.category}" if self.category else self.name) + (f" ({self.label})" if self.label else "")

    @property
    def amounts(self) -> int:
        return 1 if self.high is None else 2


@dataclass(frozen=True)
class Reply:
    text: str
    language: str   # the language of the message as the outbox knows it ("en" for Telugu in English letters)
    gloss_en: str


@dataclass(frozen=True)
class Pick:
    """What the model says about the customer's message, and all it may say."""

    asks_price: str                      # "yes", "no", "unsure"
    ids: tuple[str, ...] = ()            # of the list it was given
    general: bool = False                # no particular thing: "what are your prices?"
    other_topic: bool = True             # the message holds something else too
    not_saved: bool = True               # a thing is named that is not in the list
    kind: str = ""                       # set by code (Prices.meant): the general word they used ("saree"), whose things come first


def _whole(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and 0 < value < 10**12 else None


def _int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def held(row: Mapping[str, Any]) -> str | None:
    """Why this row may not be told, in the database's words (`HOLDS`; "" when the database gave no word for it); None: as far as the database and GST go, it may.
    The GST rule of 998869: 'included' or 'none' as it stands, 'extra' only with a rate the reply can write (a whole number or one decimal), nothing said: 'gst_not_said'."""
    hold = row.get("hold")
    if row.get("answerable") is False or hold is not None:
        return hold if hold in HOLDS else "two_prices" if row.get("two_prices") is True else ""
    if row.get("two_prices") is True:
        return "two_prices"
    if row.get("tier") is True:
        return ""
    gst, bps, tax = row.get("gst"), row.get("gst_bps"), row.get("tax_bps")
    if gst is None:
        return "gst_not_said" if bps is None else "gst_unclear"
    if gst == "extra":
        rate = _int(bps)
        if rate is None or not 0 < rate <= 10000 or rate % 10:
            return "gst_unclear"   # (12.25%: the database reads one decimal only)
    elif gst == "none":
        if bps is not None and _int(bps) != 0:
            return "gst_unclear"
    elif gst != "included":
        return "gst_unclear"
    if tax is not None and not (_int(tax) == 0 and gst == "none" or (_int(tax) or 0) > 0 and gst == "extra" and bps == tax):
        return "gst_unclear"   # a price-list item: its tax_bps decides (above 0: on top at that rate, 0: none), and the answer must say the same
    return None


# a row that is a remark and no variety: "Sarees, all collections - price depends on design, colour, threads and zari" is never said as the name of something the shop sells
_REMARK = _rx(
    rf"{_W0}(?:depends?|depending|dependent|varies|vary|varying|on request|ask for (?:the )?price|call for (?:the )?price|all (?:collections?|varieties|items|products|designs)){_W1}"
    r"|ఆధారపడి|బట్టి ఉంటుంది|అన్ని రకాలు|निर्भर|पर निर्भर|सभी कलेक्शन|सारी वैरायटी|ಅವಲಂಬಿಸಿ|ಮೇಲೆ ಅವಲಂಬಿತ|ಎಲ್ಲಾ ಕಲೆಕ್ಷನ್")


def _remark(name: str) -> bool:
    """A remark, not a variety: it says what a price depends on or that it stands for everything, or a word for price stands behind a dash or comma ("Sarees - rate on design")."""
    plain = _plain(name)
    return _REMARK.search(plain) is not None or any(_NOUN.search(part) for part in re.split(r"\s[-–—]\s|,", plain)[1:])


def _entry(row: Mapping[str, Any], is_range: bool) -> Entry | None:
    if held(row) is not None:
        return None
    gst = f"{row['gst_bps'] / 100:g}" if row.get("gst") == "extra" else None
    split = _split(row, is_range)
    if split is None:
        return None
    name, category = split
    if _remark(f"{name} {category}"):
        return None
    label = " ".join(str(row.get("label") or "").split())[:40]
    low, high = _whole(row.get("from_rupees" if is_range else "rupees")), _whole(row.get("up_to_rupees")) if is_range else None
    if low is None or not 2 <= len(name) <= 90 or not re.search(rf"[^\W\d_]|[{_IN}]", name) or (high is not None and high < low) or (is_range and row.get("up_to_rupees") is not None and high is None):
        return None
    period, raw_unit = str(row.get("period") or ""), str(row.get("unit") or "").strip()
    if period and period not in PERIODS:
        return None
    unit = re.sub(r"^(?:per|a|an)\s+", "", UNITS.get(raw_unit, raw_unit), flags=re.IGNORECASE)
    said = "" if unit.lower() in _NEUTRAL else unit
    kind = next((k for k, rx in _UNIT.items() if rx.fullmatch(_plain(said))), None)   # the whole unit: "25 kg bag" is no kg
    if period not in ("", "one_time", "per_unit"):
        said = kind = PERIODS[period].removeprefix(" per ")   # "month", "year", "day", "hour"
    every = _plain(f"{name} {category} {label}")
    if said and kind is None or _REFUSED.search(every) or _NOT_IN_A_NAME.search(_digits(every)) or any(float(n.replace(",", "")) >= 100 for n in _NUMBER.findall(_digits(every))):
        return None   # a unit we have no word for, a word the database refuses, "free", a link or a phone number, or a number of three digits in the name, which it reads as an amount
    if high == low:
        is_range, high = False, None
    return Entry(name, category, label, kind, low, high, is_range, gst, _phrase(name, category))


# the general words for what shops sell, in the languages and spellings customers use; one of them alone never means ONE item. te, hi and kn are drafts: a word that is missing leaves it to the model
_KINDS = {kind: _rx(words) for kind, words in {
    "saree": r"sar(?:ee|i|ie)s?|saadi\w*|sadi(?:yo\w*|yan|ya)|cheera\w*|cheeral\w*|chiral\w*|chire\w*|chira\w*|seere\w*|చీర.*|శారీ.*|సారీ.*|साड[ीि].*|ಸೀರೆ.*|ಸಾರಿ.*",
    "cloth": r"cloths?|clothes|fabrics?|materials?|battal\w*|batta|kapd[aeo]\w*|kapad[ae]|batte\w*|బట్ట.*|క్లాత్.*|ఫ్యాబ్రిక్.*|कपड.*|फैब्रिक.*|ಬಟ್ಟೆ.*|ಕ್ಲಾತ್.*|ಫ್ಯಾಬ್ರಿಕ್.*",
    "class": r"class(?:es)?|courses?|taragat\w*|తరగత.*|క్లాస్.*|క్లాసు.*|కోర్స.*|क्लास.*|कक्षा.*|कोर्स.*|ತರಗತಿ.*|ಕ್ಲಾಸ್.*|ಕೋರ್ಸ್.*",
    "treatment": r"treatments?|chikits\w*|ilaa?j|చికిత్స.*|ట్రీట్.*|इलाज|ट्रीटमेंट.*|ಚಿಕಿತ್ಸೆ.*|ಟ್ರೀಟ್.*",
    "service": r"services?|repairs?|repairing|సర్వీస.*|రిపేర.*|सर्विस.*|रिपेयर.*|ಸರ್ವಿಸ.*|ರಿಪೇರಿ.*",
    "dress": r"dress(?:es)?|డ్రెస్.*|ड्रेस.*|ಡ್ರೆಸ್.*",
    "item": r"items?|products?|things?|collections?|varieties|variety|models?|ఐటమ్.*|ఐటెమ్.*|వెరైటీ.*|కలెక్షన్.*|మోడల్.*|आइटम.*|चीज.*|कलेक्शन.*|मॉडल.*|ಐಟಂ.*|ಐಟಮ್.*|ಕಲೆಕ್ಷನ್.*|ಮಾಡೆಲ್.*",
}.items()}
# words of a price question that name nothing. Not here on purpose: "this", "that" (they mean a thing of the talk before)
_FILLERS = frozenset(_plain("""
a an the of for in on at to and or your you u ur yours our what whats which is are do does have has can could will would i we me us my need want know like see tell give share say send show please pls plz hi hii hello hey namaste dear good morning evening all any some
different various each per one range ranges start starting starts from details detail list much how price prices rate rates cost costs fee fees charge charges here there with now today shop
మీ మీది మీరు మాకు నాకు మన దగ్గర వద్ద లో అన్ని అన్నీ ఏంటి ఏమిటి ఎంత ఎంతో ఎలా ఉన్నాయి ఉంది ఉంటాయి ఉంటుంది ఉంటుందండి ఉన్నాయండి చెప్పండి చెప్పు చెప్పగలరా పంపండి పెట్టండి కావాలి తెలుసుకోవాలి అండి అండీ ప్లీజ్ దయచేసి నమస్తే నమస్కారం హలో హాయ్ కి కు నుంచి రేంజ్ లిస్ట్ ఒక ఒక్క ఒక్కో షాప్ షాపులో
आपके आपकी आपका यहाँ यहां पास में की का के को क्या है हैं हो कितने कितना कितनी से तक सब सभी सारे सारी बताइए बताओ बताएं बताये बताना दीजिए भेजिए भेजो चाहिए मुझे हमें जी प्लीज नमस्ते नमस्कार हेलो हैलो रेंज लिस्ट दुकान एक कैसे कौन सी सा
ನಿಮ್ಮ ನಿಮ್ಮಲ್ಲಿ ನನಗೆ ನಮಗೆ ಹತ್ತಿರ ಎಲ್ಲಾ ಎಲ್ಲ ಏನು ಎಷ್ಟು ಎಷ್ಟಿದೆ ಇದೆ ಇವೆ ಇರುತ್ತೆ ಆಗುತ್ತೆ ಹೇಳಿ ಹೇಳ್ತೀರಾ ಕಳಿಸಿ ಬೇಕು ದಯವಿಟ್ಟು ಪ್ಲೀಸ್ ನಮಸ್ತೆ ನಮಸ್ಕಾರ ಹಲೋ ರೇಂಜ್ ಲಿಸ್ಟ್ ಗೆ ಯಿಂದ ಅಂಗಡಿ ಅಂಗಡಿಯಲ್ಲಿ ಒಂದು ಹೇಗೆ
mee meeru meedi maaku naaku naku mana daggara dagara lo anni enti emiti entha enta yentha yenta ela unnayi undi untundi untayi cheppandi cheppu pampandi pettandi kavali andi namaskaram ki ku nunchi oka
aap aapke aapki aapka yahan yaha paas mein me ka ke ko kya hai hain ho kitne kitna kitni se tak sab sabhi saare saari batao bataiye bataye batana dijiye bhejo bhejiye chahiye mujhe hume ji ek kaise kaun si sa
nimma nimmalli nanage namage hattira ella yella enu yenu eshtu yeshtu estu ide idhe ive iratte agutte aagutte heli helri kalisi beku dayavittu ge inda angadi ondu hege""").split())


def _kinds(text: str) -> set[str]:
    """The words of a name or a text, the general ones as their one name ("చీరలు", "cheeralu" = "saree")."""
    return {next((kind for kind, rx in _KINDS.items() if rx.fullmatch(w)), w) for w in _key(text).split()}


def _last_word(name: str) -> str:
    return next((w for w in reversed(_key(name).split()) if not w.isdecimal()), "")


def _left_to_say(text: str) -> set[str]:
    """What a price question is about: its words without the price words and those that name nothing."""
    t = _HOW_MUCH.sub(" ", _HOW_MANY_RUPEES.sub(" ", _asking(text)))
    words = [w for w in _key(t).split() if not (m := _NOUN.search(w)) or m.start() > 0]
    return _kinds(" ".join(w for w in words if w not in _FILLERS))


def _rank(reason: str) -> int:
    """The stronger reason first: one of our own (""), then the database's order; the GST question last, as it is the only thing missing."""
    return HOLDS.index(reason) + 1 if reason in HOLDS else 0


def _thing(one: Entry) -> tuple[str, str, str | None]:
    return _same(f"{one.name} {one.category}"), _key(one.label), one.unit


@dataclass(frozen=True)
class Prices:
    entries: tuple[Entry, ...] = ()
    closed: tuple[str, ...] = ()   # names the shop has, of which no price may be told (as _same writes them)
    holds: tuple[tuple[str, str], ...] = ()   # (closed name, why: one of HOLDS, or "" for a reason of our own)

    def __bool__(self) -> bool:
        return bool(self.entries)

    @classmethod
    def read(cls, raw: Any) -> Prices:
        """What the database gave. When one row of a name may not be told (tax not clear, two amounts, something we cannot read), or when its rows do not agree, NO row and no range with that name is told: nobody could say which one is right."""
        if not isinstance(raw, Mapping):
            return cls()
        rows = [(row, key == "ranges") for key in ("ranges", "items") if isinstance(found := raw.get(key), list) for row in found if isinstance(row, Mapping)]
        why: dict[str, str] = {}   # closed name -> its reason, the strongest one
        wholesale: set[str] = set()
        kept: list[tuple[set[str], Entry]] = []
        alike: dict[str, list[Entry]] = {}   # the rows of one name, by the name alone and by the name with its category

        def close(names: set[str], reason: str) -> None:
            for name in names:
                if name not in why or _rank(reason) < _rank(why[name]):
                    why[name] = reason

        for row, is_range in rows:
            names = {_same((_split(row, is_range) or (str(row.get("name") or ""), ""))[0]), _same(str(row.get("name") or ""))}
            reason = held(row)
            if reason == "wholesale":   # a minimum order above 1: never told by itself, and it silences nobody (998869)
                wholesale |= names
                continue
            one = _entry(row, is_range)
            if one is None:
                close(names, "" if reason is None else reason)
                continue
            for name in names:
                others = alike.setdefault(name, [])
                if any((x.gst is None) != (one.gst is None) for x in others):   # GST on top in one and not in another
                    close(names, "gst_unclear")
                elif any(_thing(x) == _thing(one) and (x.low, x.high, x.is_range, x.gst) != (one.low, one.high, one.is_range, one.gst) for x in others):   # (a range and a price for one thing are two answers as well)
                    close(names, "two_prices")
                others.append(one)
            kept.append((names, one))
        told = {(_thing(one), one.is_range): one for names, one in reversed(kept) if not names & why.keys()}   # (the same row twice is one)
        close(wholesale - {n for one in told.values() for n in (_same(one.name), _same(f"{one.name} {one.category}"))}, "wholesale")   # a name with only wholesale prices: a question about it waits
        why.pop("", None)
        return cls(tuple(reversed(told.values())), tuple(sorted(why)), tuple(sorted(why.items())))

    def held_for(self, text: str) -> str | None:
        """Why a price question that this reply cannot answer waits, in the database's words (`HOLDS`), for the app's button: the strongest reason of the closed names it holds; when nothing at all may be
        told, that of every closed name. None: no such reason (it waits for the usual one, or it is answered)."""
        named = [reason for name, reason in self.holds if self._names(name, _asking(text))]
        reasons = named or ([reason for _, reason in self.holds] if not self.entries else [])
        best = min(reasons, key=_rank, default="")
        return best or None

    def in_unit(self, text: str, chosen: Sequence[Entry]) -> tuple[Entry, ...] | None:
        """When the question names a unit or period ("laddu kg entha?", "rate per box?", "Class 5 yearly fee?"), only the chosen prices saved in it; None when none is: that price
        may not be told for another unit, the reply waits for a person ('other_unit'). No unit named: all of them. Words inside a saved name ("25 kg bag") do not count."""
        rest = _asking(text)
        for one in self.entries:
            rest = one.name_rx.sub(" ", rest)
        named = units_named(rest)
        if not named:
            return tuple(chosen)
        kept = []
        for one in chosen:
            asked_for = named - _inside(f"{one.name} {one.category}")   # "School bag", "Gift box", "Handbag": that word is the thing, not a unit
            if not asked_for or (one.unit or "piece") in asked_for:
                kept.append(one)
        return tuple(kept) or None

    def names_a_closed_one(self, text: str) -> bool:
        """Is one of the closed names in this question? "Office chair price?" while only "Chair" may be told. A longer name that may be told ("Office Chair" while "Chair" is closed) is taken out first."""
        return any(self._names(name, text) for name in self.closed)

    def _names(self, name: str, text: str) -> bool:
        words, rest = set(name.split()), _plain(text)
        for one in self.entries:
            if words < set(_same(f"{one.name} {one.category}").split()):
                rest = one.name_rx.sub(" ", rest)
        return words <= set(_key(rest).split())

    def respelled(self, text: str) -> str:
        """A word one letter apart from a word of a saved name, written as the name writes it ("hair color" of a saved "Hair Colour"), so that the name is found and its words are no stop; a stop
        word ("color") only when the whole saved name then stands there. And the shop word of the customer's language for a saved English word ("pattu cheeralu" of saved "silk" sarees)."""
        names = {w.lower() for one in self.entries for w in _words_of(_plain(f"{one.name} {one.category}")) if w.isascii()}
        text = _SAME_WORD.sub(lambda m: _SAME_WORDS[m.group(0)] if _SAME_WORDS[m.group(0)] in names and m.group(0) not in names else m.group(0), text)
        long_names = {n for n in names if len(n) >= 5}
        text = re.sub(r"[a-z]{5,}", lambda m: _near_name(m.group(0), long_names) or m.group(0), text)
        for m in reversed(list(re.finditer(r"[a-z]{5,}", text))):
            near = _near_name(m.group(0), long_names, stops=True)
            if near and m.group(0) != near:
                tried = text[: m.start()] + near + text[m.end():]
                if any(x.start() <= m.start() < x.end() for one in self.entries for x in one.name_rx.finditer(tried)):
                    text = tried
        return text

    def _name_meant(self, word: str, said: set[str]) -> bool:
        """Is the saved name that holds this word meant? Another word of that very name stands in the question too ("for my shop" is not the saved "Shop cleaning")."""
        for one in self.entries:
            ws = {w.lower() for w in _words_of(_plain(f"{one.name} {one.category}"))}
            if word in ws and (ws - {word}) & said:
                return True
        return False

    def kind_asked_ok(self, text: str, chosen: Sequence[Entry]) -> bool:
        """A rent, a night or a charge is told only for a price saved as that (29 Dec 2026 review): a rent word only when EVERY chosen thing is saved as a rent (rent in its name, label or
        category, per day/month/hour/year, or a room, lodge or hall); "night" only for a room or lodge; a charge only for a service (its name says service, repair, fee ...). Otherwise a person answers:
        "2 BHK flat rent" never gets the sale price."""
        t = _asking(text)
        def blob(one: Entry) -> str:
            return _plain(f"{one.name} {one.category} {one.label}").lower()
        if _RENT_ASKED.search(t) and not all(_RENT_SAVED.search(blob(one)) or one.unit in ("month", "day", "hour", "year") or _STAY.search(blob(one)) for one in chosen):
            return False
        if _NIGHT_ASKED.search(t) and not all(_STAY.search(blob(one)) and not re.search(r"\bhall\b", blob(one)) for one in chosen):
            return False
        return not (_CHARGE_ASKED.search(t) and not all(_SERVICE_SAVED.search(blob(one)) for one in chosen))

    def range_asked_ok(self, text: str, chosen: Sequence[Entry]) -> bool:
        """"starting price", "range", "entha nunchi": true only when every thing chosen is a saved range with a from-amount ("from X" is then the true answer); a single price or a mix waits."""
        if not _RANGE_ASKED.search(_asking(text)):
            return True
        return bool(chosen) and all(one.is_range for one in chosen)

    def pure_silk(self, text: str, chosen: Sequence[Entry]) -> tuple[Entry, ...]:
        """A question about silk ("silk", "pattu", "సిల్క్" ...) without "semi", "art" or "soft": never a semi, art or soft silk variety in the answer."""
        words = set(_words_of(self.respelled(_asking(text)).lower()))
        if "silk" not in words or words & _LESSER_SILK:
            return tuple(chosen)
        return tuple(one for one in chosen if not set(_words_of(_plain(f"{one.name} {one.category}").lower())) & _LESSER_SILK)

    def understood(self, rest: str, whole: str = "") -> bool:
        """Is EVERY word of the question (the saved names already taken out) known? A number only beside its own word of a saved name ("4 cord", "class 5", "2bhk"), never a count ("2 sarees")."""
        names = frozenset(w.lower() for one in self.entries for w in _words_of(_plain(f"{one.name} {one.category} {one.label}")))
        words = _words_of(rest)
        said = {w.lower() for w in _words_of(whole)} if whole else {w.lower() for w in words}
        if said & _CHARGE_WORDS and (said & _SENDING_WORDS or not said & names):   # "pampandi charges": what sending costs; "చార్జ్ ఎంత" alone: which charge? A person answers ("AC service charges" is told)
            return False
        for i, w in enumerate(words):
            if w[0].isdigit():
                number, glued = re.match(r"(\d+)(.*)", w.lower()).groups()  # type: ignore[union-attr]
                after = glued if glued and glued not in ("st", "nd", "rd", "th") else (words[i + 1].lower() if i + 1 < len(words) else "")
                before = words[i - 1].lower() if i else ""
                if not any(_number_fits(number, after, before, glued in ("st", "nd", "rd", "th"), said, one) for one in self.entries):
                    return False
                continue
            if w.lower() in _COUNT_WORDS or (w.lower() in _THIS_BEFORE and i + 1 < len(words) and (words[i + 1].lower() in names or any(rx.fullmatch(words[i + 1].lower()) for rx in _KINDS.values()))):
                return False
            if (w.lower() in _THIS_BEFORE or w in ("ఈ", "ఆ", "इस", "उस", "ಈ", "ಆ")) and i + 1 < len(words) and re.fullmatch(_TIME + r".*|(?:రోజు|నెల|వారం|महीन|हफ्त|ತಿಂಗಳ|ವಾರ|ದಿನ).*", words[i + 1].lower()):   # "this month", "ee roju", "ఈ నెల": a time
                continue
            if w.lower() in names and self._name_meant(w.lower(), said):   # a word of a saved name is that name when another word of it is there too ("repair" of "Washing machine repair")
                continue
            if _HOLD_WORD.fullmatch(w.lower()) or (w.lower() in ("is", "iss", "us", "uss", "इस", "उस") and i + 1 < len(words) and words[i + 1].lower() in ("ka", "ki", "ke", "का", "की", "के")):
                return False   # ("is ka rate": the price of this one)
            if not _known_word(w, names):
                return False
        return True

    def offered(self, *said: str) -> dict[str, Entry]:
        """What the model may point at, at most MAX_SHOWN: what shares words with the conversation first, then the ranges, then the rest."""
        stems = set(_key(" ".join(said)).split())

        def near(one: Entry) -> int:
            return sum(1 for w in _key(one.title).split() if len(w) > 2 and w in stems)

        return {f"p{i}": one for i, one in enumerate(sorted(self.entries, key=lambda one: (-near(one), not one.is_range))[:MAX_SHOWN], 1)}

    def meant(self, pick: Pick | None, offered: Mapping[str, Entry], text: str, earlier: Iterable[str] = ()) -> Pick | None:
        """The model's answer, put right where a question has only the general word for what the shop sells ("mee cheerala dharalu", "class fees"): that is no single item, although one saved name may hold the word.
        A word that only several names share ("chair" of two chairs) means all of those. A word we do not know, "this one", or a thing the talk was already about: as the model said."""
        if pick is None or pick.general or not pick.ids or any(i not in offered for i in pick.ids):
            return pick
        words = _left_to_say(text)
        picked = [offered[i] for i in pick.ids]
        if not words or any(words in (_kinds(one.name), _kinds(f"{one.name} {one.category}")) for one in self.entries):   # "Consultation fee?": the whole name
            return pick
        before = _kinds(" ".join(earlier))
        if any((_kinds(one.name) - words) & before for one in picked):
            return pick
        if words <= _KINDS.keys():
            return replace(pick, ids=(), general=True, kind=min(words))
        if len(words) == 1 and len(pick.ids) == 1:
            word = next(iter(words))
            alike = tuple(i for i, one in offered.items() if _last_word(one.name) == word)
            if len({offered[i].name for i in alike}) > 1:
                return replace(pick, ids=alike[:MAX_PICKS])
        return pick

    def chosen(self, pick: Pick | None, offered: Mapping[str, Entry]) -> tuple[Entry, ...]:
        """What the reply names; empty: no price is told. Only a sure "yes", nothing else in the message, and only ids of the list."""
        if pick is None or pick.asks_price != "yes" or pick.other_topic or pick.not_saved or (pick.general == bool(pick.ids)):
            return ()
        if pick.general:
            some: list[Entry] = []
            for one in sorted(self.entries, key=lambda one: (not one.is_range, pick.kind not in _kinds(one.name))):
                if _db_unit_in(one):   # ("1 gram sarees": the database would refuse the whole reply)
                    continue
                if len(some) < MAX_PICKS and sum(x.amounts for x in some) + one.amounts <= MAX_AMOUNTS:
                    some.append(one)
            return tuple(some)
        if len(pick.ids) > MAX_PICKS or any(i not in offered for i in pick.ids):
            return ()
        ones = tuple(offered[i] for i in dict.fromkeys(pick.ids))
        return ones if sum(one.amounts for one in ones) <= MAX_AMOUNTS else ()

    def reply(self, asked_in: str, chosen: Sequence[Entry], *, general: bool = False, photos: bool = False) -> Reply | None:
        """The whole reply, from the fixed texts. None: no text for this language, or the finished text is not right."""
        lang = language_of(asked_in)
        if lang is None or not chosen:
            return None
        some = general and len(chosen) < len(self.entries)
        text, gloss = _written(chosen, lang, some, photos), _written(chosen, "en", some, photos)
        return Reply(text, lang if lang in ("te", "hi", "kn") else "en", gloss) if self.right(text, chosen) else None

    def right(self, text: str, chosen: Sequence[Entry]) -> bool:
        """The last look at the finished text, read as the database reads it: a line for each chosen thing that begins with its name and holds exactly its amounts and nothing else that is a number; an amount
        with GST on top only as "Rs <amount>[ per <unit>] + <rate>% GST" at its own rate, never as it stands, and no GST word anywhere else; no number in any other line."""
        first, *lines, last = text.split("\n") if "\n" in text else ("", "")
        together = _same_price(chosen)
        rows = [(chosen[0], ", ".join(one.title for one in chosen))] if together else [(one, one.title) for one in chosen]
        if len(lines) != len(rows) or any(one not in self.entries for one in chosen) or not 1 <= sum(one.amounts for one, _ in rows) <= MAX_AMOUNTS or any(_db_unit_in(one) for one in chosen):
            return False
        for (one, title), line in zip(rows, lines, strict=True):
            start = f"{title}: "
            behind = line[len(start):]
            want = [rupees_in(x * 100).removeprefix("Rs ") for x in (one.low, one.high) if x is not None]
            plus = [x for m in _RANGE_PLUS.finditer(behind) for x in ((m[1], m[2], m[7]), (m[4], m[5], m[7]))]
            bare = _RANGE_PLUS.sub(lambda m: f" {m[3]} {m[6]} ", behind)
            plus += [(m[1], m[2], m[4]) for m in _PLUS.finditer(bare)]
            bare = _PLUS.sub(lambda m: f" {m[3]} ", bare)
            want_plus = [(amount, None, one.gst) for amount in want] if one.gst is not None else []
            if not line.startswith(start) or plus != want_plus or _NUMBER.findall(bare) != ([] if one.gst is not None else want) or _GST_WORD.search(bare) or behind.count("Rs ") != one.amounts:
                return False
        return not any(c.isdecimal() for c in first + (last.replace(chosen[0].name, "") if len(chosen) == 1 else last))


def _same_price(chosen: Sequence[Entry]) -> bool:
    """Several things with exactly the same saved price (amounts, unit, GST): said ONCE, behind all their names (planner, 29 Dec 2026). Prices that differ keep a line each; no price is ever made up."""
    return len(chosen) > 1 and len({(one.low, one.high, one.is_range, one.unit, one.gst) for one in chosen}) == 1


def _lines(chosen: Sequence[Entry], lang: str) -> list[str]:
    if _same_price(chosen):
        return [f"{', '.join(one.title for one in chosen)}: {_price(chosen[0], lang)}"]
    return [f"{one.title}: {_price(one, lang)}" for one in chosen]


# the unit words the database reads in a price reply (app.price_unit_words, 998869); in a NAME it would ask for a saved price in that unit and refuse the reply
_DB_UNITS = re.compile(r"(?<![a-z0-9_])(?:metres?|meters?|mtr|kgs?|kilo|grams?|dozens?|sets?|pairs?|litres?|box|packet)(?![a-z0-9_])")


def _db_unit_in(one: Entry) -> bool:
    """A unit word in the name itself (not in the price's label, which the database reads as that price's unit)."""
    return _DB_UNITS.search(f"{one.name} {one.category}".lower()) is not None


def _written(chosen: Sequence[Entry], lang: str, some: bool, photos: bool) -> str:
    first = texts.SOME if some else texts.ONE if len(chosen) == 1 else texts.MANY
    one_thing = len({(one.name, one.category) for one in chosen}) == 1
    last = texts.WHICH if not one_thing else texts.PHOTOS if photos else texts.MORE
    return "\n".join([first[lang], *_lines(chosen, lang), last[lang].replace("{words}", texts.PHOTO_WORDS.replace("{name}", chosen[0].name))])


def _price(one: Entry, lang: str) -> str:
    """ "Rs 4,500", "Rs 90 per kg", "కిలోకి Rs 90"; GST on top ONCE at the end: "Rs 90 per kg + 5% GST", "Rs 5,000 to Rs 20,000 per kg + 18% GST", "కిలోకి Rs 5,000 నుంచి Rs 20,000 వరకు + 18% GST"
    (what scheduler_price_reply_submit reads, 998869)."""
    low = rupees_in(one.low * 100)
    if not one.is_range:
        said = low
    else:
        said = (texts.RANGE[lang].replace("{high}", rupees_in(one.high * 100)) if one.high is not None else texts.FROM[lang]).replace("{low}", low)
    return (texts.PER[lang][one.unit] if one.unit else "{price}").replace("{price}", said) + ("" if one.gst is None else f" + {one.gst}% {texts.GST[lang]}")


# words that tell Telugu, Hindi and Kannada in English letters apart in a short price question ("dhara entha")
_ROMAN = {
    "te-en": re.compile(rf"{_W0}(?:entha|enta|yentha|yenta|dhara|dharalu|dharlu|ratelu|andi|cheppandi|cheppu|undi|kavali|naaku|naku|ee|meeru|mee){_W1}", re.IGNORECASE),
    "hi-en": re.compile(rf"{_W0}(?:kitn[aei]|keemat|kimat|qeemat|daam|bhaav|hai|hain|kya|batao|bataiye|batana|chahiye|ka|ki|ke){_W1}", re.IGNORECASE),
    "kn-en": re.compile(rf"{_W0}(?:eshtu|yeshtu|estu|eshta|bele|beleyu|heli|helri|idhe|ide|beku|nimma|agutte|aagutte){_W1}", re.IGNORECASE),
}


def language_of(text: str) -> str | None:
    """Which of the fixed texts answers this message; None: a language we have no text for."""
    lang = detect_language(text)
    if lang != "en":
        return lang if lang in texts.LANGUAGES else None
    found = {key: len(rx.findall(text)) for key, rx in _ROMAN.items()}
    best = max(found, key=lambda key: found[key])
    if found[best]:
        return best if list(found.values()).count(found[best]) == 1 else None
    owner = detect_owner_language(text)
    return "en" if owner == "en" else f"{owner}-en" if f"{owner}-en" in texts.LANGUAGES else None


def _digits(text: str) -> str:
    """The text with every digit as 0-9 (a name can hold ౧ or १)."""
    return "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in unicodedata.normalize("NFC", text))


# ---------------------------------------------------------------- the model's part
def pick_prompt(business: str, offered: Mapping[str, Entry], notes: Iterable[str], closed: Iterable[str] = ()) -> str:
    """What the model is asked. It sees the names, never an amount."""
    return "\n".join([
        f"A customer of {business} wrote on WhatsApp. You do NOT answer the customer. You only sort the LAST message, for a program that writes the answer.",
        "What the shop has a saved price for (id: name):",
        *(f"{i}: {one.title} (the saved price is {'per ' + one.unit if one.unit else 'for one'})" for i, one in offered.items()),
        *(["What the shop has, but tells no price of (not in the list, so not_saved is true for them): " + ", ".join(closed)] if (closed := [n for n in closed if not re.search(r"\d{3}", n)][:MAX_SHOWN]) else []),
        *(["The owner's notes:", *(f"- {n}" for n in notes)] if (notes := list(notes)) else []),
        'Answer with ONLY a JSON object: {"asks_price": "yes" | "no" | "unsure", "means": a list of ids | "general", "not_saved": true | false, "other_topic": true | false}.',
        '"asks_price": "yes" only when the customer asks NOW what something costs because they may want it. "no" when a price, a fee or a rate is only mentioned: they paid it, they want a receipt, they return or complain about something, they say not to send prices, they say the price is fine or too high. '
        '"unsure" for everything else, for a dealer or another shop that asks, and when the owner\'s notes say that prices are not told.',
        '"means": the ids of what they ask about, at most 5; look at the earlier messages to understand "this one". A narrower word that several names hold ("cotton") means all of those. Only when the list has exactly what they ask for: "Silk Dupatta" or "Soft Silk" is NOT "Silk". '
        'A thing with several prices ("admission fee", "yearly fee"): the one they name, or all of them. "general" when no particular thing is asked for ("what are your prices?"), and ALSO when they use only the general word for what the shop sells, one or many: "saree prices", "mee cheerala dharalu", "साड़ियों के रेट", "ತರಗತಿ ಫೀಸ್", "treatment cost". That is "general" even when one name of the list holds that word: "sarees" is NOT "Cotton Saree". An empty list when it is not in the list or you do not know.',
        '"not_saved": true when the customer names ANY thing, now or as "this one" in the earlier messages, that is not in the list, in whatever language or spelling ("Laptop price?" to a tea shop, "root canal price?" when only a consultation is listed). Never point at something else instead. False only when everything they name is in the list, or they name nothing.',
        '"other_topic": true when the last message holds anything besides a greeting and the question what it costs: a discount, a quantity, tax or GST, delivery, a day or a visit, stock, photos, colours, a complaint, an order, any second question. '
        'Also true when they ask the price for another unit or period than the saved price (per kg, per box, per month, while the list says "for one" or another unit).',
    ])


# the same shape for the API (output_config.format, https://platform.claude.com/docs/en/build-with-claude/structured-outputs)
PICK_SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False, "required": ["asks_price", "means", "not_saved", "other_topic"],
    "properties": {"asks_price": {"type": "string", "enum": ["yes", "no", "unsure"]}, "means": {"anyOf": [{"type": "array", "items": {"type": "string"}}, {"type": "string", "enum": ["general"]}]}, "not_saved": {"type": "boolean"}, "other_topic": {"type": "boolean"}},
}


def read_pick(data: Any) -> Pick | None:
    """The model's JSON as a Pick; None when it is anything else than what was asked for."""
    if not isinstance(data, Mapping) or data.get("asks_price") not in ("yes", "no", "unsure") or not isinstance(data.get("other_topic"), bool) or not isinstance(data.get("not_saved"), bool):
        return None
    means = data.get("means")
    if means == "general":
        return Pick(data["asks_price"], (), True, data["other_topic"], data["not_saved"])
    if not isinstance(means, list) or not all(isinstance(i, str) for i in means):
        return None
    return Pick(data["asks_price"], tuple(means), False, data["other_topic"], data["not_saved"])
