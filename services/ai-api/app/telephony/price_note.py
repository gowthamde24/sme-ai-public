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


def own_order(text: str) -> bool:
    """Do they speak of their own order, parcel, payment or balance?"""
    return _OWN_ORDER.search(text) is not None


# in OUR lines these are no money: "a wide range", "we offer"
_NOT_IN_OURS = _words(r"\brange\b|రేంజ్|रेंज|ರೇಂಜ್|\bpackages?\b")


def we_spoke_of_money(line: str) -> bool:
    """Our last line offered the price or asked the budget: "shall I tell you the price?" -> "yes please"."""
    text = _NOT_IN_OURS.sub(" ", _HOW_MANY.sub(" ", without_how_late(line)))
    return asks_price(text) or _MONEY.search(text) is not None or told(line)


def told(line: str) -> bool:
    """A price stands in this line of ours."""
    return bool(all_amounts_paise(line)) or bool(bare_paise(line, price_context=False))


# the owner writes about a price, fee, rate or cost
_PRICE = _words(r"\b(?:prices?|fees?|rates?|costs?|charges?)\b|ధర(?!్)|రేట|ఫీజ|ఫీస|ఖరీద|ప్రైస్|कीमत|क़ीमत|दाम|रेट|फीस|फ़ीस|भाव|ಬೆಲೆ|ದರ(?!್)|ರೇಟ್|ಫೀಸ್|ಶುಲ್ಕ")
# ... and says what to do with it. A price list typed into the notes ("Kanchi rate Rs 15,000/-") has a price word and none of these: it is no rule
_TELL = _words(
    r"\b(?:tell(?:s|ing)?|told|say(?:s|ing)?|said|quot(?:e|es|ed|ing)|shar(?:e|es|ed|ing)|giv(?:e|es|en|ing)|mention\w*|inform\w*|disclos\w*|reveal\w*|stat(?:e|ed|ing)|speak\w*|talk\w*|discuss\w*|answer\w*|repl(?:y|ies|ied)|explain\w*)\b"
    r"|\bno (?:prices?|fees?|rates?|costs?|charges?)\b|\bchep\w+|\bbata\w*|\bbol(?:o|na|iye|do)\b|\bhel(?:i|\w*bed\w*)\b"
    r"|చెప్ప|చెప్త|చెప్పు|చెబ|తెలియజే|తెలప|తెలుప|ఇవ్వ|ఇచ్చ|बता|बोल|कह|मत द|नहीं द|न द|ಹೇಳ|ತಿಳಿಸ|ಕೊಡಬೇ|ಕೊಡಿ")
_BAN = _words(
    r"\bnever\b|\b(?:do|does|should|must|can|could|may|will|would|shall)\s?n(?:o|['\u2019])?t\b|\bcannot\b|\bnot (?:to )?(?:be )?(?:tell|told|say|said|give|given|quote|quoted|share|shared|mention)|\bavoid\b|\bno (?:prices?|fees?|rates?|costs?|charges?)\b"
    r"|\bchep\w*(?:oddu|vaddu|kandi|kudadu|koodadu|ku)\b|\bmat\b|\bnahi\w*|\bhel\w*bed\w*"
    r"|వద్దు|ొద్దు|కూడదు|(?:ప్ప|వ్వ|ప|య|చ్చ)కండి|(?:ప్ప|వ్వ|ప)కు(?![\u0c00-\u0c7f])|ప్పరాదు"
    r"|(?<!\S)(?:मत|नहीं|नही|ना|न)(?!\S)|ಬೇಡ|ಬಾರದು|ಕೂಡದು")
_SENTENCES = re.compile(r"(?<!\d)\.+|\.+(?!\d)|[!?।;\n]+")
_SHORT = _words(r"\b(?:e\.?\s?g|i\.?\s?e|rs|approx|incl|excl|min|max|dr|mr|mrs)\.|(?:రూ|रु|रू|ರೂ)\.")   # a dot that ends no sentence
_DOT = "\u2024"
# an amount that was cut out, with what clung to it: "Rs 15,000/-", "₹9,000లు"
_CUT = re.compile(r"\s*" + re.escape(REMOVED) + r"(?:/-|/=)?[\u0900-\u0dff]*(?:\s*(?:రూపాయ|रुपय|रुपए|ರೂಪಾಯ)[\u0900-\u0dff]*|\s*rupees?\b)?", re.IGNORECASE)
_BRACKETS = re.compile(r'[\[\](){}"\u201c\u201d]+')
OWNER_ROOM = 200
BAN_ROOM = 300   # ... when a "never tell" needs it


def _pieces(texts: Iterable[str]) -> list[tuple[str, bool, bool]]:
    """The owner's sentences about prices, in their order: (the sentence, is it a rule about telling them, does it forbid)."""
    found: list[tuple[str, bool, bool]] = []
    for text in texts:
        heading = ""
        for line in nfc(text).splitlines():
            if line.lstrip().startswith("#"):
                heading = line.strip(" #:")
                continue
            for part in _SENTENCES.split(_SHORT.sub(lambda m: m[0].replace(".", _DOT), strip_amounts(line))):
                listed = REMOVED in part
                sentence = " ".join(_BRACKETS.sub(" ", _CUT.sub(" ", part)).split()).strip(" -*,:/").replace(_DOT, ".")
                if len(sentence.split()) < 2 or not (_PRICE.search(sentence) or asks_price(_HOW_MANY.sub(" ", sentence))):
                    continue
                bans = _BAN.search(sentence) is not None or _BAN.search(heading) is not None
                # the heading's telling word counts for its lines, but a line of a price list under "What to tell about prices" stays a price list
                rule = _TELL.search(sentence) is not None or _TELL.search(heading) is not None and (bans or not listed)
                if rule and not bans and (all_amounts_paise(sentence) or bare_paise(sentence, price_context=True)):   # "కంచి ధర పదిహేను వేలు అని చెప్పండి": an amount in words
                    rule = False
                piece = (f"{heading}: {sentence}." if heading else f"{sentence}.", rule, bans)
                if piece[0] not in [said for said, _, _ in found]:
                    found.append(piece)
    return found


def _clipped(said: str) -> str:
    """The part of one very long sentence that holds the ban (in Telugu, Hindi and Kannada it stands at the end), else its beginning."""
    ban = _BAN.search(said)
    end = min(len(said), max(BAN_ROOM, ban.end() + 40 if ban else 0))
    start = max(0, end - BAN_ROOM)
    part = said[start:end]
    if start:
        part = part.partition(" ")[2]
    return part if end == len(said) else part.rpartition(" ")[0]


def owner_words(texts: Iterable[str]) -> str:
    """The owner's own rules about telling a price, fee, rate or cost ("Always say the price along with the item", "Exact price is told in the shop"), about 200 characters: the model reads them beside the caller's words and judges what they ask for.
    What forbids ("Never tell fees on the phone") is chosen first and stands first. A line under a heading of the notes ("## Never tell") keeps the heading: without it the line can say the opposite. Amounts the owner typed are out (a price comes from
    the price list only). Ends with `owner_note.MORE` when another sentence about prices was left out: the note then does not claim that these words are all."""
    found = _pieces(texts)
    bans, others = [said for said, rule, ban in found if rule and ban], [said for said, rule, ban in found if rule and not ban]
    taken: list[str] = []

    def take(said: str, room: int) -> None:
        if sum(len(t) + 1 for t in taken) + len(said) <= room:
            taken.append(said)

    for said in sorted(bans, key=len):   # the short ones first, so that a long one pushes none out
        take(said, BAN_ROOM)
    taken.sort(key=bans.index)
    for said in others:
        take(said, OWNER_ROOM)
    if not taken and (long := bans or others):   # each is longer than the room
        return _clipped(min(long, key=len)) + owner_note.MORE
    return " ".join(taken) + (owner_note.MORE if taken and len(taken) < len(found) else "")


_OWNER_LINE = re.compile("^" + re.escape(persona.OWNER_ON_PRICES) + '"([^"\\n]+)"$', re.MULTILINE)


def owner_quote(system: str) -> str:
    """The sentences of `owner_words` out of a call's instructions (persona.system_prompt writes them there); "" when the owner wrote none."""
    m = _OWNER_LINE.search(system)
    return m[1] if m else ""


def waits(system: str) -> bool:
    """Do prices wait for the question on this call? Only where its instructions hold the rule: not on a goal call (its amount is in the goal), not for an employee that may not state prices, not without listed prices."""
    return persona.PRICE_WHEN_ASKED in system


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
