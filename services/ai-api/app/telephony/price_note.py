"""Prices wait for the question: does the model read the rule once more in THIS turn (25 Dec 2026)? The rule stands in the call's instructions (persona.PRICE_WHEN_ASKED), but a Telugu caller who only named one listed saree was told its price at once.
So the rule rides beside the caller's words (conversation/owner_note.with_price_check), and the MODEL judges whether they are about cost: no word list can know every way to ask. This file only leaves the note out where it is sure that a
price is due (then the call is as before); it cuts nothing out of a reply.
The voice's guard keeps its own check (fact_pack.asks_price): the wider words here must not make it take more numbers for prices."""

# ruff: noqa: E501
from __future__ import annotations

import re
from collections.abc import Iterable, Sequence

from app.conversation import owner_note
from app.telephony import persona
from app.telephony.clock_words import nfc, without_how_late
from app.telephony.fact_pack import REMOVED, all_amounts_paise, asks_price, strip_amounts
from app.telephony.spoken_amounts import bare_paise

TURNS_BACK = 2   # the caller's turns before this one in which a price question still counts ("and the green one?")
TOLD_BACK = 4    # our own lines in which a price that was told still counts


def _words(pattern: str) -> re.Pattern[str]:
    return re.compile(nfc(pattern), re.IGNORECASE)


# "how many", "how long", "how far", "how nice": the word for "how much" is in them, a price is not. ("ధరించడానికి": to wear)
_HOW_MANY = _words(
    r"(?:ఎంత|యెంత)\s*(?:మంది|సేపు|సేప|టైమ్|టైం|సమయ|కాల|దూర|పొడవ|పొడుగ|వెడల్ప|పెద్ద|చిన్న|త్వరగా|బాగ|అంద|మంచి)|ధరించ"
    r"|कितन[ाेी]\s*(?:समय|टाइम|वक्त|वक़्त|देर|दूर|बड़|लंब|लम्ब|चौड़|दिन|लोग|बजे|घंट|साल|जल्दी|अच्छ|सुंदर|साड़|रंग|कलर|पीस)"
    r"|ಎಷ್ಟು\s*(?:ಜನ|ಹೊತ್ತ|ಸಮಯ|ಟೈಮ|ಗಂಟೆ|ದಿನ|ದೂರ|ಉದ್ದ|ಅಗಲ|ದೊಡ್ಡ|ಚಿಕ್ಕ|ಬೇಗ|ಚೆನ್ನಾಗ|ಚಂದ|ವರ್ಷ|ಸೀರೆ|ಬಣ್ಣ|ಕಲರ್|ಪೀಸ್|ಇವೆ)"
    r"|\bhow much (?:time|longer|notice)\b|\bkitn[aei] (?:log|din|baje|ghante|time|der|door|dur)\b|\by?enth?a (?:mandi|sepu|time|dooram)\b|\beshtu (?:jana|hottu|dina|time)\b")
# what fact_pack.asks_price does not know: fees, a range, a discount, a budget, cheap or dear, money words, other spellings
_MONEY = _words(
    r"\bfees?\b|\btariffs?\b|\bemis?\b|\bmrp\b|\bquot(?:e|es|ation|ations)\b|\bestimates?\b|\bprice\w*|\bbudgets?\b|\brange\b|\bdiscounts?\b|\bconcessions?\b|\bany (?:\w+ )?offers?\b|\bcheap\w*|\bexpensive\b|\bcostl(?:y|ier)\b|\baffordable\b|\brupees?\b|\brs\b|₹"
    r"|\bmoney\b|\b(?:have|need) to pay\b|\bto pay for\b|\bhow (?:much|expensive)\b|\by[ae]nth?a\b|\bdhara entha?\b|\bbele\b|\brate\w*|\brent(?:al|als|s)?\b|\bdeposits?\b|\bpackages?\b|\bamounts?\b"
    r"|యెంత|రేట|హౌ మచ్|అద్దె|డిపాజిట్|ప్యాకేజ|అమౌంట్|ఈఎంఐ|ఫీ(?![\u0c00-\u0c7f])|ఖరీద|ఫీజ|ఫీస|చార్జ|ఛార్జ|బడ్జెట్|రేంజ్|డిస్కౌంట్|తగ్గింపు|తగ్గిస్త|తగ్గించ|ఆఫర్|రూపాయ|డబ్బు|చవక|చౌక|ప్రైజ్|ఎస్టిమేట్|వెల ఎంత"
    r"|क़ीमत|किमत|हाउ मच|डिपॉज़िट|डिपॉजिट|पैकेज|अमाउंट|ईएमआई|(?<![\u0900-\u097f])फी(?![\u0900-\u097f])|फीस|फ़ीस|शुल्क|मूल्य|बजट|रेंज|डिस्काउंट|छूट|ऑफर|ऑफ़र|रुपय|रुपए|रुपये|पैसे|पैसा|सस्त|महंग|महँग|प्राइज़|प्राइज|किराया"
    r"|ರೇಟ|ಹೌ ಮಚ್|ಬಾಡಿಗೆ|ಡೆಪಾಸಿಟ್|ಪ್ಯಾಕೇಜ್|ಅಮೌಂಟ್|ಇಎಂಐ|ಫೀ(?![\u0c80-\u0cff])|ಎಷ್ಟಾ|ಎಷ್ಟಕ್ಕ|ಎಷ್ಟಿದ|ಎಷ್ಟಂತ|ಫೀಸ್|ಫೀಸು|ಫೀಜು|ಶುಲ್ಕ|ಚಾರ್ಜ್|ಬಜೆಟ್|ರೇಂಜ್|ಡಿಸ್ಕೌಂಟ್|ರಿಯಾಯಿತಿ|ಆಫರ್|ರೂಪಾಯಿ|ದುಡ್ಡ|ಅಗ್ಗ|ದುಬಾರಿ|ಪ್ರೈಜ್")
# their own order, parcel or payment: the amount in it is what they ask about ("I want to order a saree" is a wish, not an order)
_OWN_ORDER = _words(
    r"\b(?:my|our) (?:\w+ ){0,2}(?:orders?|parcel|package|payment|bill|invoice|advance|balance|refund|booking|dues?)\b|\b(?:i|we)(?: have| had|'ve)?(?: already)? (?:ordered|paid|booked|bought|purchased)\b|\borders? (?:number|no|id|status)\b|\brefund|\bbalance\b|\bowe\b"
    r"|(?:నా|మా) (?:\S+ ){0,2}?(?:ఆర్డర్|పార్సిల్|పార్శిల్|పేమెంట్|బిల్లు|అడ్వాన్స్|బ్యాలెన్స్|బుకింగ్)|ఆర్డర్ ?(?:చేశా|చేసా|చేసి|ఇచ్చా|పెట్టా|నంబర్|నెంబర్|స్టేటస్|ఎక్కడ|ఎప్పుడు|వచ్చ|రాలే)|బుక్ చేశా|కట్టాను|రీఫండ్|బ్యాలెన్స్|బాకీ"
    r"|(?:मेर[ाेी]|हमार[ाेी]) (?:\S+ ){0,2}?(?:ऑर्डर|आर्डर|पार्सल|पेमेंट|बिल|एडवांस|बैलेंस|बुकिंग)|(?:ऑर्डर|आर्डर) ?(?:किया|दिया|नंबर|स्टेटस|कहाँ|कहां|कब|आया|नहीं)|रिफंड|बैलेंस|बकाया"
    r"|(?:ನನ್ನ|ನಮ್ಮ) (?:\S+ ){0,2}?(?:ಆರ್ಡರ್|ಪಾರ್ಸೆಲ್|ಪಾರ್ಸಲ್|ಪೇಮೆಂಟ್|ಬಿಲ್|ಅಡ್ವಾನ್ಸ್|ಬ್ಯಾಲೆನ್ಸ್|ಬುಕಿಂಗ್)|ಆರ್ಡರ್ ?(?:ಮಾಡಿದ|ಕೊಟ್ಟ|ನಂಬರ್|ಸ್ಟೇಟಸ್|ಎಲ್ಲಿ|ಯಾವಾಗ|ಬಂದ|ಬರಲಿಲ್ಲ)|ರೀಫಂಡ್|ಬ್ಯಾಲೆನ್ಸ್|ಬಾಕಿ")


def of_money(text: str) -> bool:
    """Did the caller ask for a price, fee, range or discount, name a budget or an amount, or speak of their own order?"""
    text = _HOW_MANY.sub(" ", without_how_late(text))
    return asks_price(text) or _MONEY.search(text) is not None or _OWN_ORDER.search(text) is not None or bool(all_amounts_paise(text))


# in OUR lines these are no money: "a wide range", "we offer"
_NOT_IN_OURS = _words(r"\brange\b|రేంజ్|रेंज|ರೇಂಜ್|\bpackages?\b")


def we_spoke_of_money(line: str) -> bool:
    """Our last line offered the price or asked the budget: "shall I tell you the price?" -> "yes please"."""
    text = _NOT_IN_OURS.sub(" ", _HOW_MANY.sub(" ", without_how_late(line)))
    return asks_price(text) or _MONEY.search(text) is not None or told(line)


def told(line: str) -> bool:
    """A price stands in this line of ours."""
    return bool(all_amounts_paise(line)) or bool(bare_paise(line, price_context=False))


# the owner's own words "tell the price first" (notes, answers, training, the employee's instructions): one sentence that names a price, says "first" or "at once", says "tell", and does not say no
_PRICE = _words(r"\b(?:prices?|fees?|rates?|costs?|charges?)\b|ధర(?!్)|రేట|ఫీజ|ఫీస|ఖరీద|ప్రైస్|कीमत|क़ीमत|दाम|रेट|फीस|फ़ीस|भाव|ಬೆಲೆ|ದರ(?!್)|ರೇಟ್|ಫೀಸ್|ಶುಲ್ಕ")
_FIRST = _words(r"\bfirst\b|\bup ?-?front\b|\bat once\b|\bstraight ?away\b|\bright away\b|\bimmediately\b|\bbefore (?:they|the \w+|any\w+) asks?\b|\bwithout (?:being asked|waiting)\b|\beven (?:if|when) (?:they|the \w+) (?:do|does|did|have|has)(?: not|n't)\b"
                r"|ముందు|ముందే|మొదట|మొదటే|వెంటనే|पहले|तुरंत|ಮೊದಲ|ಮೊದಲು|ತಕ್ಷಣ")
_TELL = _words(r"\b(?:tell|say|give|mention|state|quote|share|start with|begin with|open with|include)\b|చెప్ప|చెప్తు|ఇవ్వ|बता|बोल|कह|ಹೇಳ|ತಿಳಿಸ")
_NOT_SO = _words(r"\b(?:never|not|don'?t|only|until|unless|then|after)\b(?! (?:asked|waiting))|\bask\w* (?:for |about |what )?(?:the |a |its |our )?(?:price|cost|fee|rate|charge)|\bfirst ask\b"
                 r"|చెప్పవద్దు|చెప్పొద్దు|చెప్పకండి|చెప్పకూడదు|చెప్పకు|తర్వాత|తరువాత|(?:ధర|రేటు|ఫీజు)\S* అడిగి|नहीं|(?<![\u0900-\u097f])(?:मत |ना? बता)|बाद|फिर|(?:कीमत|दाम|रेट|फीस) पूछ|ಹೇಳಬೇಡ|ಹೇಳಬಾರದು|ನಂತರ|ಆಮೇಲೆ|(?:ಬೆಲೆ|ರೇಟ್|ಫೀಸ್) ಕೇಳಿದ")
_EVEN_UNASKED = _words(r"\beven (?:if|when) (?:they|the \w+) (?:do|does|did|have|has)(?: not|n't) ask\w*(?: for| about)?(?: it| the \w+)?")
_SENTENCES = re.compile(r"[.!?।;\n]+")


def owner_tells_first(system: str) -> bool:
    """Do the owner's words in these instructions say to tell prices before anybody asks?"""
    for sentence in _SENTENCES.split(nfc(system.replace(persona.PRICE_WHEN_ASKED, " "))):
        if _PRICE.search(sentence) and _FIRST.search(sentence) and _TELL.search(sentence) and not _NOT_SO.search(_EVEN_UNASKED.sub(" ", sentence)):
            return True
    return False


_BRACKETS = re.compile(r'[\[\](){}"\u201c\u201d]+')
OWNER_ROOM = 200


def owner_words(texts: Iterable[str]) -> str:
    """The owner's own sentences that speak of a price, fee, rate or cost at all ("Always say the price along with the item", "Exact price is told in the shop"), in their order, about 200 characters: the model reads them beside the caller's words
    and judges what they ask for. A line under a heading of the notes ("## Never tell") keeps the heading: without it the line can say the opposite. Amounts the owner typed are out (a price comes from the price list only)."""
    found: list[str] = []
    for text in texts:
        heading = ""
        for line in nfc(text).splitlines():
            if line.lstrip().startswith("#"):
                heading = line.strip(" #:")
                continue
            for sentence in _SENTENCES.split(strip_amounts(line).replace(REMOVED, " ")):
                sentence = " ".join(_BRACKETS.sub(" ", sentence).split()).strip(" -*,:")
                if len(sentence.split()) < 2 or not (_PRICE.search(sentence) or asks_price(_HOW_MANY.sub(" ", sentence))):
                    continue
                said = f"{heading}: {sentence}." if heading else f"{sentence}."
                if said not in found:
                    found.append(said)
    out = ""
    for said in found:
        if out and len(out) + 1 + len(said) > OWNER_ROOM:
            break
        out = f"{out} {said}".strip()
    return out if len(out) <= OWNER_ROOM else out[: out.rfind(" ", 0, OWNER_ROOM)]   # (one sentence longer than the room: its beginning)


_OWNER_LINE = re.compile("^" + re.escape(persona.OWNER_ON_PRICES) + '"([^"\\n]+)"$', re.MULTILINE)


def owner_quote(system: str) -> str:
    """The sentences of `owner_words` out of a call's instructions (persona.system_prompt writes them there); "" when the owner wrote none."""
    m = _OWNER_LINE.search(system)
    return m[1] if m else ""


def waits(system: str) -> bool:
    """Do prices wait for the question on this call? Only where its instructions hold the rule: not on a goal call (its amount is in the goal), not for an employee that may not state prices, not without listed prices."""
    return persona.PRICE_WHEN_ASKED in system and (bool(owner_quote(system)) or not owner_tells_first(system))


def wanted(messages: Sequence[dict[str, str]], heard: Sequence[str] = (), owner: str = "") -> bool:
    """Is the rule given in this turn? Not where a price is surely due: the caller spoke of money in one of their last turns, our last line did, or we told a price a moment ago ("and the Kanchi one?"). `heard`: this turn as another recogniser wrote it. `owner`: they wrote about prices themselves ("never tell fees on the phone"): then in every turn, also when a price was asked. Not beside an instruction the owner whispered for this very reply ("tell them it is 9,000")."""
    turns = [m.get("content", "") for m in messages if m.get("role") == "user"][-1 - TURNS_BACK :]
    if not turns or messages[-1].get("role") != "user" or owner_note.MARK in turns[-1]:
        return False
    if owner:
        return True
    ours = [m.get("content", "") for m in messages if m.get("role") == "assistant"]
    if (len(messages) > 1 and messages[-2].get("role") == "assistant" and we_spoke_of_money(ours[-1])) or any(told(line) for line in ours[-TOLD_BACK:]):
        return False
    return not any(of_money(text) for text in (*(owner_note.caller_text(t) for t in turns), *heard))
